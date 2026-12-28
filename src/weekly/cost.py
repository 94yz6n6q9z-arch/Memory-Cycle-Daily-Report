"""What the AI costs, booked in one place, with a limit no run can pass.

Every question of a weekly run goes through a Meter. It asks at half price and
waits for the answers; only what is still missing then is asked directly.
Shared steps that ask the AI themselves get `meter.client`. It looks like the
normal client, but books every answer and refuses a question that the limit no
longer covers.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterable

import anthropic

from src.analysis.batch_client import run_batch
from src.config import HAIKU_MODEL, SONNET_MODEL

logger = logging.getLogger(__name__)

SMALL, LARGE = (1.0, 5.0), (3.0, 15.0)      # USD per million tokens, in and out
RUN_LIMIT = 1.00                # USD for one run
REPORT_LIMIT = 2.00             # USD for all attempts at one report
STEP_WAIT = 60 * 60             # seconds to wait for the half-price answers of one step
RUN_WAIT = 90 * 60              # and in the whole run
PAUSES = (30, 90, 240)          # seconds before a direct question is repeated
FILE = Path("state/weekly/cost.jsonl")


class LimitReached(RuntimeError):
    """The next question could cost more than this run may still spend."""


def _price(model: str) -> tuple[float, float]:
    """An unknown model counts as the expensive one."""
    return SMALL if model.startswith(HAIKU_MODEL) and not model.startswith(SONNET_MODEL) else LARGE


def cost_usd(answer: Any, half: bool) -> float:
    usage = answer.usage
    count = {k: getattr(usage, k, None) or 0 for k in (
        "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    price_in, price_out = _price(answer.model)
    usd = (price_in * (count["input_tokens"] + 1.25 * count["cache_creation_input_tokens"]
                       + 0.1 * count["cache_read_input_tokens"])
           + price_out * count["output_tokens"]) / 1e6
    return usd / 2 if half else usd


def worst_case_usd(questions: Iterable[dict], half: bool) -> float:
    """If every answer used its full length. Three bytes per token is on the safe side."""
    usd = 0.0
    for q in questions:
        price_in, price_out = _price(q["model"])
        size = len(json.dumps(q, ensure_ascii=False).encode())
        usd += (size / 3 * price_in + q["max_tokens"] * price_out) / 1e6
    return usd / 2 if half else usd


def text_of(answer: Any) -> str:
    return "".join(part.text for part in answer.content if getattr(part, "type", "text") == "text")


class Meter:
    def __init__(self, client: Any, limit: float = RUN_LIMIT,
                 sleep: Callable = time.sleep, clock: Callable = time.monotonic):
        self._real, self.limit = client, limit
        self._sleep, self._clock = sleep, clock
        self.step = "other"
        self.keep = 0.0                     # USD that must be left for later steps
        self.bill: dict[str, float] = {}    # step → USD
        self.waited = 0.0
        self.late = 0.0                     # USD that a cancelled batch may still cost
        self.client = SimpleNamespace(messages=_Messages(self))

    @property
    def total(self) -> float:
        return sum(self.bill.values())

    def allow(self, questions: list[dict], half: bool) -> float:
        most = worst_case_usd(questions, half)
        if self.total + self.late + most + self.keep > self.limit:
            raise LimitReached(f"{self.step}: ${self.total:.2f} spent, the next step could cost "
                               f"${most:.2f}, ${self.keep:.2f} are kept back, limit ${self.limit:.2f}")
        return most

    def book(self, answer: Any, half: bool) -> None:
        self.bill[self.step] = self.bill.get(self.step, 0.0) + cost_usd(answer, half)

    def patience(self) -> int:
        """Seconds the next step may wait for half-price answers."""
        return int(max(0, min(STEP_WAIT, RUN_WAIT - self.waited)))

    def ask(self, step: str, requests: list[dict]) -> dict[str, Any]:
        """The answer to every request, by custom_id. Raises if one stays without."""
        self.step = step
        answers: dict[str, Any] = {}
        missing = [r["custom_id"] for r in requests]
        if requests and self.patience() >= 60:
            begun = self._clock()
            answers, missing = run_batch(self.client, requests, label=step,
                                         poll_cap_seconds=self.patience(),
                                         _sleep=self._sleep, _monotonic=self._clock)
            self.waited += self._clock() - begun
        for request in requests:
            if request["custom_id"] in missing:
                answers[request["custom_id"]] = self._directly(request["params"])
        return answers

    def _directly(self, question: dict) -> Any:
        for pause in (*PAUSES, None):
            try:
                return self.client.messages.create(**question)
            except (anthropic.APIConnectionError, anthropic.RateLimitError,
                    anthropic.InternalServerError) as error:
                if pause is None:
                    raise
                logger.warning(f"{self.step}: no answer ({error!r}), again in {pause} seconds")
                self._sleep(pause)

    def ask_through(self, step: str, jobs: dict[str, Callable[[Any], Any]]) -> dict[str, Any]:
        """Results of shared functions that take a client and ask it one question.

        Each runs twice: first with a stand-in that only notes the question, then
        with one that hands over the answer. So they get the half price unchanged.
        """
        questions: dict[str, dict] = {}
        for key, job in jobs.items():
            def note(_key=key, **question):
                questions[_key] = question
                return SimpleNamespace(content=[], usage=None, stop_reason=None)
            job(_stand_in(note))
        answers = self.ask(step, [{"custom_id": k, "params": q} for k, q in questions.items()])
        return {key: job(_stand_in(lambda _key=key, **_: answers[_key]))
                for key, job in jobs.items() if key in answers}


def _stand_in(create: Callable) -> Any:
    return SimpleNamespace(messages=SimpleNamespace(create=create))


class _Messages:
    """client.messages with a price tag."""

    def __init__(self, meter: Meter):
        self._meter = meter
        self._open: dict[str, float] = {}
        self.batches = SimpleNamespace(create=self._submit, results=self._results, cancel=self._cancel,
                                       retrieve=lambda batch: meter._real.messages.batches.retrieve(batch))

    def create(self, **question: Any) -> Any:
        self._meter.allow([question], half=False)
        answer = self._meter._real.messages.create(**question)
        self._meter.book(answer, half=False)
        return answer

    def _submit(self, requests: list[dict]) -> Any:
        most = self._meter.allow([r["params"] for r in requests], half=True)
        batch = self._meter._real.messages.batches.create(requests=requests)
        self._open[batch.id] = most
        return batch

    def _results(self, batch: str) -> Iterable[Any]:
        for entry in self._meter._real.messages.batches.results(batch):
            if entry.result.type == "succeeded":
                self._meter.book(entry.result.message, half=True)
            yield entry

    def _cancel(self, batch: str) -> Any:
        self._meter.late += self._open.get(batch, 0.0)
        return self._meter._real.messages.batches.cancel(batch)


# ------------------------------------------------------------------- records

def rows(path: Path = FILE) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def note(meter: Meter, report: str, mode: str, outcome: str, now: datetime, path: Path = FILE) -> None:
    """One line per attempt, also for one that ended without a report. Kept for a year."""
    line = {"at": now.isoformat(timespec="seconds"), "report": report, "mode": mode, "outcome": outcome,
            "usd": round(meter.total, 4), "steps": {k: round(v, 4) for k, v in meter.bill.items()}}
    if meter.late:
        line["perhaps_more"] = round(meter.late, 4)
    oldest = (now - timedelta(days=366)).isoformat()
    kept = [r for r in rows(path) if r["at"] >= oldest] + [line]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in kept), encoding="utf-8")


def spent(now: datetime, days: int = 30, path: Path = FILE) -> float:
    first = (now - timedelta(days=days)).isoformat()
    return sum(r["usd"] for r in rows(path) if r["at"] >= first)


def spent_on(report: str, path: Path = FILE) -> float:
    """All attempts at one report. Hourly tries must not add up without end."""
    return sum(r["usd"] for r in rows(path) if r["report"] == report)
