"""The cost meter: every answer booked once, half price first, never above the limit."""
import json
from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

from src.analysis.batch_client import run_batch
from src.config import HAIKU_MODEL, SONNET_MODEL
from src.weekly import cost, run
from src.weekly.cost import LimitReached, Meter


def answer(text="ok", model=HAIKU_MODEL, tokens=(1_000_000, 100_000)):
    return NS(model=model, stop_reason="end_turn", content=[NS(type="text", text=text)],
              usage=NS(input_tokens=tokens[0], output_tokens=tokens[1]))


class AI:
    """Answers every question. `lost` ids fail in the batch, `errors` come first when asked directly."""

    def __init__(self, lost=(), errors=(), refuses_batches=False, never_ends=False, tokens=(1000, 100)):
        self.lost, self.errors, self.tokens = set(lost), list(errors), tokens
        self.refuses_batches, self.never_ends = refuses_batches, never_ends
        self.direct, self.sent = [], {}
        self.messages = NS(create=self._create, batches=NS(
            create=self._submit, retrieve=self._retrieve, results=self._results, cancel=self._cancel))

    def _create(self, **question):
        self.direct.append(question)
        if self.errors:
            raise self.errors.pop(0)
        return answer("direct", tokens=self.tokens)

    def _submit(self, requests):
        if self.refuses_batches:
            raise RuntimeError("no batches today")
        self.sent["b1"] = requests
        return NS(id="b1", processing_status="in_progress")

    def _retrieve(self, batch):
        return NS(id=batch, processing_status="in_progress" if self.never_ends else "ended",
                  request_counts=NS(processing=0, succeeded=1, errored=0, canceled=0, expired=0))

    def _results(self, batch):
        for r in self.sent[batch]:
            if r["custom_id"] in self.lost:
                yield NS(custom_id=r["custom_id"], result=NS(type="errored", error="x"))
            else:
                yield NS(custom_id=r["custom_id"],
                         result=NS(type="succeeded", message=answer("batch", tokens=self.tokens)))

    def _cancel(self, batch):
        return NS(id=batch)


class Clock:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def meter(ai, limit=1.0):
    clock = Clock()
    return Meter(ai, limit, sleep=clock.sleep, clock=clock), clock


def asked(*ids, length=500):
    return [{"custom_id": i, "params": {"model": HAIKU_MODEL, "max_tokens": length,
                                        "messages": [{"role": "user", "content": "?"}]}} for i in ids]


def test_prices_per_model_and_half_price():
    assert cost.cost_usd(answer(), half=False) == pytest.approx(1.0 + 0.5)
    assert cost.cost_usd(answer(), half=True) == pytest.approx(0.75)
    assert cost.cost_usd(answer(model=SONNET_MODEL), half=False) == pytest.approx(3.0 + 1.5)
    assert cost.cost_usd(answer(model="something-new"), half=False) == pytest.approx(4.5)


def test_a_web_search_has_a_price_of_its_own_also_before_it_is_made():
    reply = answer()
    reply.usage.server_tool_use = NS(web_search_requests=2)
    assert cost.cost_usd(reply, half=False) == pytest.approx(1.5 + 2 * cost.SEARCH)
    plain = asked("a")[0]["params"]
    searching = {**plain, "tools": [{"type": "web_search", "name": "web_search", "max_uses": 2}]}
    more = cost.worst_case_usd([searching], half=False) - cost.worst_case_usd([plain], half=False)
    assert more == pytest.approx(2 * (cost.SEARCH + cost.PAGES * 1.0 / 1e6), abs=1e-4)


def test_answers_at_half_price_and_only_the_missing_one_directly():
    ai = AI(lost={"b"})
    m, _ = meter(ai)
    got = m.ask("news", asked("a", "b", "c"))
    assert {k: cost.text_of(v) for k, v in got.items()} == {"a": "batch", "b": "direct", "c": "batch"}
    assert len(ai.direct) == 1
    one = 1000 / 1e6 + 100 * 5 / 1e6
    assert m.bill == {"news": pytest.approx(2 * one / 2 + one)}


def test_without_batches_everything_is_asked_directly():
    ai = AI(refuses_batches=True)
    m, _ = meter(ai)
    assert set(m.ask("news", asked("a", "b"))) == {"a", "b"} and len(ai.direct) == 2


REQUEST = httpx.Request("POST", "https://example.com")
LOST = anthropic.APIConnectionError(request=REQUEST)


def refused(status, kind=anthropic.APIStatusError):
    return kind("no", response=httpx.Response(status, request=REQUEST), body=None)


@pytest.mark.parametrize("error", [LOST, refused(529), refused(503), refused(429, anthropic.RateLimitError)])
def test_a_short_outage_is_waited_out_and_a_long_one_ends_the_run(error):
    ai = AI(refuses_batches=True, errors=[error, error])
    m, clock = meter(ai)
    assert set(m.ask("news", asked("a"))) == {"a"} and clock.slept[-2:] == [30, 90]
    m, _ = meter(AI(refuses_batches=True, errors=[error] * 9))
    with pytest.raises(anthropic.APIError) as last:
        m.ask("news", asked("a"))
    assert cost.is_outage(last.value)


def test_a_refused_question_is_not_repeated():
    empty = refused(400, anthropic.BadRequestError)         # for example: no credit left
    ai = AI(refuses_batches=True, errors=[empty, empty])
    m, clock = meter(ai)
    with pytest.raises(anthropic.BadRequestError):
        m.ask("news", asked("a"))
    assert len(ai.direct) == 1 and not clock.slept and not cost.is_outage(empty)


def test_a_form_the_service_refuses_is_described_instead_of_enforced():
    """As in the third preview, 28 December 2026. Without this every further try would have paid for the news again."""
    too_large = anthropic.BadRequestError("The compiled grammar is too large, which would cause performance issues.",
                                          response=httpx.Response(400, request=REQUEST), body=None)
    form = {"format": {"type": "json_schema", "schema": {"type": "object", "properties": {"a": {"type": "string"}}}}}
    question = asked("a")[0]
    question["params"]["output_config"] = form
    ai = AI(refuses_batches=True, errors=[too_large])
    m, clock = meter(ai)
    assert set(m.ask("writing", [question])) == {"a"} and not clock.slept
    first, second = ai.direct
    assert first["output_config"] == form and "output_config" not in second
    before, after = (q["messages"][-1]["content"] for q in (first, second))
    assert after.startswith(before) and json.dumps(form["format"]["schema"]) in after
    with pytest.raises(anthropic.BadRequestError):                                  # twice refused: another reason
        meter(AI(refuses_batches=True, errors=[too_large, too_large]))[0].ask("writing", [question])


def test_the_limit_stops_a_question_before_it_is_asked():
    ai = AI()
    m, _ = meter(ai, limit=0.001)
    with pytest.raises(LimitReached):
        m.ask("news", asked("a", length=5000))
    assert not ai.sent and not ai.direct and m.total == 0


def test_money_kept_for_later_steps_is_not_spent():
    m, _ = meter(AI(), limit=0.10)
    m.keep = 0.0999
    with pytest.raises(LimitReached):
        m.ask("documents", asked("a"))
    m.keep = 0.0
    assert m.ask("text", asked("a"))


def test_slow_batches_use_up_the_patience_once():
    ai = AI(never_ends=True)
    m, clock = meter(ai)
    assert cost.text_of(m.ask("news", asked("a"))["a"]) == "direct"
    assert cost.STEP_WAIT <= m.waited < cost.STEP_WAIT + 60 and m.late > 0
    assert m.patience() < cost.STEP_WAIT
    m.ask("signals", asked("b"))
    begun = clock.now
    m.ask("text", asked("c"))           # no patience left: asked directly at once
    assert clock.now == begun and m.patience() < 60


def test_all_waiting_together_leaves_time_for_the_rest_of_the_run():
    """The workflow stops a run after 150 minutes. The document step waits for two batches of its own."""
    m, clock = meter(AI(never_ends=True))
    for _ in range(2):
        run_batch(m.client, asked("a"), poll_cap_seconds=run.DOCUMENT_WAIT, _sleep=clock.sleep, _monotonic=clock)
    assert m.waited == pytest.approx(2 * run.DOCUMENT_WAIT, abs=60)
    for step in ("news", "signals", "text"):
        m.ask(step, asked(step))
    assert clock.now <= 95 * 60 and m.waited <= cost.RUN_WAIT + 60
