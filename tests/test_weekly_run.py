"""A whole run in a repository of its own: saved before sent, sent once, and nothing left behind by a failed try."""
import json
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

import weekly_world as world
from src.weekly import charts, mail, records, repo, run, seen, store
from src.weekly.collect import NotYet
from weekly_world import NOW, WEEK

KEY = WEEK.key
DOWN = anthropic.APIConnectionError(request=httpx.Request("POST", "https://example.com"))


def git(folder, *command):
    return subprocess.run(["git", "-C", str(folder), *command], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A checkout with the saved data of the daily report, its server, a clock and a mailbox."""
    server, folder = tmp_path / "server.git", tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", server], check=True)
    subprocess.run(["git", "clone", "-q", server, folder], check=True, capture_output=True)
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "checkout", "-q", "-B", "main")
    world.enter(folder, monkeypatch)
    (folder / "state" / "prior_state.json").write_text(json.dumps(world.daily_state("2026-12-31")))
    git(folder, "add", "-A")
    git(folder, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "-m", "daily report")
    git(folder, "push", "-q", "origin", "main")

    here = NS(folder=folder, server=server, mails=[], time=NOW, harvest=world.harvest(), start=git(server, "rev-parse", "main").strip())

    def saved(path):
        return json.loads(git(server, "show", f"main:{path}"))

    def send(message):
        here.at_sending = saved("state/weekly/sent.json")[KEY]["state"], bool(saved(f"state/weekly/report_{KEY}.json"))
        here.mails.append(message)

    def collected(*given):
        here.known = given[4]
        if isinstance(here.harvest, BaseException):
            raise here.harvest
        (folder / "state" / "digests" / "2027-01-08").mkdir(parents=True, exist_ok=True)
        (folder / "state" / "digests" / "2027-01-08" / "note.json").write_text("{}")
        return here.harvest
    here.saved, here.send = saved, send
    here.changed = lambda: git(server, "diff", "--name-only", here.start, "main").split()
    here.history = lambda: git(server, "log", "--reverse", "--format=%s", f"{here.start}..main").splitlines()
    monkeypatch.setattr(run, "now", lambda: here.time)
    monkeypatch.setattr(run.collect, "collect", collected)
    monkeypatch.setattr(run.dram, "fetch_prices", lambda log: "flat")
    monkeypatch.setattr(run.last_report, "last", lambda after: world.before())
    monkeypatch.setattr(run.mail, "send", lambda message: here.send(message))
    monkeypatch.setattr(repo, "PAUSES", ())
    for name in ("matrix_chart", "spot_chart", "captive_chart", "spectrum_chart", "houses_chart"):      # tested elsewhere
        monkeypatch.setattr(charts, name, lambda report: b"\x89PNG")
    return here


def test_the_report_is_saved_before_it_is_sent_and_sent_once(home):
    assert run.make(WEEK, world.AI()) == "sent"
    assert home.at_sending == ("sending", True) and len(home.mails) == 1
    assert home.history() == [f"Weekly report {KEY}: begun", f"Weekly report {KEY}", f"Weekly report {KEY}: sent"]
    entry = home.saved("state/weekly/sent.json")[KEY]
    assert (entry["state"], entry["tries"], entry["trial"]) == ("sent", 1, False)
    changed = home.changed()
    assert "state/digests/2027-01-08/note.json" in changed and {f"state/{name}.json" for name in (
        "indicator_evidence", "prior_state", "tcb_state", "phase_state", "rel_strength_state")} <= set(changed)
    assert git(home.folder, "status", "--porcelain") == ""
    page, words, carry = store.load(store.path_of(KEY))
    assert page.cost_usd == page.cost_month == pytest.approx(records.costs()[0]["usd"], abs=1e-4) and page.cost_usd > 0
    assert carry.collected_at == home.time and page.sample == run.FIRST


def test_only_the_first_report_for_everybody_says_that_it_replaces_the_daily_one(home):
    """The second reader got no trial."""
    records.mark("2026-12-25", "sent", NOW - timedelta(days=7), trial=True)
    assert run.make(WEEK, world.AI()) == "sent"
    page = home.mails[0].get_body(("html",)).get_content()
    assert run.FIRST in page and run.banner_of("weekly") == "" and "Trial" in run.banner_of("trial")


def test_a_trial_saves_only_its_own_files(home):
    assert run.make(WEEK, world.AI(), trial=True) == "sent"
    assert {name.split("/")[1] for name in home.changed()} == {"weekly"}
    assert home.mails[0]["Subject"].startswith("TRIAL") and "Trial." in store.load(store.path_of(KEY))[0].sample
    assert git(home.folder, "status", "--porcelain") == ""


@pytest.mark.parametrize("trial", [True, False])
def test_a_broker_note_of_a_weekday_reaches_the_report_without_its_text(home, monkeypatch, trial):
    text, page = "The text belongs to the broker. " * 10, home.folder / "state" / "cache" / "page.html"

    def fetch(**_):
        page.parent.mkdir(exist_ok=True)
        page.write_text(text)
        return {"broker": "Mirae Asset Securities", "notes": [{
            "title": "SK Hynix", "url": "https://b/1", "listed_date_iso": "2027-01-04", "extracted_text": text, "html_path": str(page)}]}
    monkeypatch.setattr(run.saver.korean_brokers, "fetch_mirae_notes", fetch)
    monkeypatch.setattr(anthropic, "Anthropic", lambda **_: world.AI())
    monkeypatch.setattr(run.collect.transcript_sources, "fetch_transcripts_with_retry", lambda *a, **k: ({"results": []}, {}))
    home.time = datetime(2027, 1, 4, 1, 17, tzinfo=timezone.utc)            # Monday, 10:17 in Seoul
    run.save_day(trial)

    names = home.changed()
    assert "state/weekly/saver/notes/2027-01-04.json" in names and not [n for n in names if n.endswith(".html")]
    assert {name.split("/")[1] for name in names} == ({"weekly"} if trial else {"weekly", "digests", names[1].split("/")[1]})
    assert subprocess.run(["git", "-C", str(home.server), "grep", "-q", text[:30], "main"]).returncode == 1
    assert git(home.folder, "status", "--porcelain") == ""

    line, = records.costs()
    assert (line["report"], line["mode"]) == (KEY, "notes") and 0 < line["usd"] < 0.02
    assert records.spent_on(KEY) == [] and records.spent_on_notes(KEY) == line["usd"] and records.may_try(KEY)

    since = datetime(2026, 12, 1, tzinfo=timezone.utc)                      # the shared step stamps the real time
    run.collect.fetch_documents(WEEK, run.Log(), run.saver.notes(since))    # on Saturday
    document, = run.collect.read_documents(since)
    assert (document["raw_url"], document["published_date_iso"]) == ("https://b/1", "2027-01-04")


def test_a_weekday_without_a_new_note_costs_nothing(home, monkeypatch):
    monkeypatch.setattr(run.saver.korean_brokers, "fetch_mirae_notes", lambda **_: {"broker": "Mirae Asset Securities", "notes": []})
    monkeypatch.setattr(anthropic, "Anthropic", lambda **_: world.AI())
    home.time = datetime(2027, 1, 4, 1, 17, tzinfo=timezone.utc)
    run.save_day(trial=True)
    assert home.changed() == ["state/weekly/saver/notes/2027-01-04.json"] and records.costs() == []


def test_a_new_contract_price_is_looked_up_used_and_saved(home, monkeypatch):
    """As on the first of a month. Also in a trial, although that saves nothing the daily report reads."""
    world.contract_prices({m: usd for m, usd in world.PRICES_BY_MONTH.items() if m != "2026-12"})
    monkeypatch.setattr(run.contracts, "press", lambda month: ["[https://press.example/1] DDR5(16Gb) 52달러, 11월 50달러"])
    ai = world.AI(price={"prices": {"2026-12": 52.0, "2026-11": 50.0}, "source": "https://press.example/1"})
    assert run.make(WEEK, ai, trial=True) == "sent" and ai.kinds().count("price") == 1
    saved = git(home.server, "show", "main:state/weekly/contract_prices.csv")
    assert saved.endswith("2026-12,52,2027-01-01,https://press.example/1\n")
    page = store.load(store.path_of(KEY))[0]
    assert (page.dram.contract.usd, page.dram.contract.growth) == (52.0, 30.0)
    assert not any("contract price" in line for line in page.health)


@pytest.mark.parametrize("trial, wish", [(True, ""), (True, run.PREVIEW), (False, "")])
def test_a_found_contract_price_outlives_a_run_that_fails(home, monkeypatch, trial, wish):
    world.contract_prices({m: usd for m, usd in world.PRICES_BY_MONTH.items() if m != "2026-12"})
    monkeypatch.setattr(run.contracts, "press", lambda month: [])
    monkeypatch.setattr(run.signals, "judge", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        run.make(WEEK, world.AI(price={"prices": {"2026-12": 52.0, "2026-11": 50.0}, "source": ""}), trial, wish)
    assert "\n2026-12,52," in git(home.server, "show", "main:state/weekly/contract_prices.csv") and not home.mails


def test_without_a_saved_state_no_email_goes_out(home, monkeypatch):
    push, calls = repo.push, []

    def refused(paths, message):
        calls.append(message)
        if len(calls) == 2:
            raise RuntimeError("push refused")
        push(paths, message)
    monkeypatch.setattr(repo, "push", refused)
    with pytest.raises(RuntimeError, match="refused"):
        run.make(WEEK, world.AI())
    assert not home.mails and home.saved("state/weekly/sent.json")[KEY]["state"] == "building"


def test_if_even_the_first_note_cannot_be_saved_nothing_is_paid(home):
    git(home.server, "config", "receive.denyCurrentBranch", "refuse")
    (home.server / "hooks" / "pre-receive").write_text("#!/bin/sh\nexit 1\n")
    (home.server / "hooks" / "pre-receive").chmod(0o755)
    ai = world.AI()
    with pytest.raises(RuntimeError, match="git push"):
        run.make(WEEK, ai)
    assert not ai.asked and not home.mails


@pytest.mark.parametrize("reason, why", [(NotYet("no Google search was answered"), "no Google search was answered"),
                                         (DOWN, "APIConnectionError")])
def test_a_report_that_has_to_wait_leaves_no_trace_but_its_state(home, reason, why):
    home.harvest = reason
    assert run.make(WEEK, world.AI()) == "waiting"
    entry = home.saved("state/weekly/sent.json")[KEY]
    assert (entry["state"], entry["why"]) == ("waiting", why) and not home.mails
    assert set(home.changed()) == {"state/weekly/sent.json", "state/weekly/cost.jsonl"}
    home.harvest = world.harvest()
    assert run.make(WEEK, world.AI()) == "sent"
    assert home.saved("state/weekly/sent.json")[KEY]["tries"] == 2


def test_an_outage_in_the_middle_keeps_the_documents_that_were_paid_for(home, monkeypatch):
    monkeypatch.setattr("src.weekly.cost.PAUSES", ())
    ai = world.AI(fails=["SIGNAL:"])
    ai_create = ai._create

    def create(**question):
        try:
            return ai_create(**question)
        except ConnectionError:
            raise DOWN
    ai.messages.create = create
    assert run.make(WEEK, ai) == "waiting"
    changed = home.changed()
    assert "state/digests/2027-01-08/note.json" in changed
    assert {n.split("/")[1] for n in changed} == {"weekly", "digests"}      # no half-changed state
    assert records.costs()[-1]["usd"] > 0 and git(home.folder, "status", "--porcelain") == ""


def test_an_error_never_saves_the_text_of_a_source(home):
    home.harvest = ValueError("https://api.example/v3?apikey=SECRET")
    with pytest.raises(ValueError):
        run.make(WEEK, world.AI())
    assert home.saved("state/weekly/sent.json")[KEY]["why"] == "ValueError"
    assert "SECRET" not in git(home.server, "log", "-p", f"{home.start}..main")


def test_a_refused_email_is_sent_later_without_asking_the_ai_again(home):
    def refuse(message):
        raise mail.NotSent("no connection to the mail server (OSError)")
    home.send, take = refuse, home.send
    with pytest.raises(mail.NotSent):
        run.make(WEEK, world.AI())
    assert home.saved("state/weekly/sent.json")[KEY]["state"] == "failed"
    home.send, ai = take, world.AI()
    assert run.make(WEEK, ai) == "sent" and not ai.asked and len(home.mails) == 1


def test_a_chart_that_fails_is_an_error_and_not_an_email_on_its_way(home, monkeypatch):
    def broken(report):
        raise ValueError("no such colour")
    monkeypatch.setattr(charts, "cycle_chart", broken)
    with pytest.raises(ValueError):
        run.make(WEEK, world.AI())
    assert home.saved("state/weekly/sent.json")[KEY]["state"] == "error" and not home.mails
    assert records.costs()[-1]["usd"] > 0 and git(home.folder, "status", "--porcelain") == ""


def test_an_unclear_end_stays_unclear(home):
    def broken(message):
        raise TimeoutError("no reply")
    home.send = broken
    with pytest.raises(TimeoutError):
        run.make(WEEK, world.AI())
    assert home.saved("state/weekly/sent.json")[KEY]["state"] == "sending"


def test_a_preview_sends_nothing_and_saves_only_its_cost_and_the_headlines_it_read(home):
    assert run.make(WEEK, world.AI(), trial=True, wish="preview") == "preview"
    assert not home.mails and home.changed() == ["state/weekly/analysts.tsv", "state/weekly/cost.jsonl", "state/weekly/seen.tsv"]
    page = run.PREVIEW_PAGE.read_text()
    assert "Preview. Nothing was sent" in page and page.count("data:image/png;base64,") == 6


@pytest.mark.parametrize("trial", [True, False])
def test_headlines_from_before_the_period_are_known_and_new_ones_are_noted(home, trial):
    old, recent = (f"a story of the {week} week about memory prices in seoul" for week in ("old", "new"))
    seen.add([(world.D("2026-11-13"), old), (WEEK.end, recent)], NOW.date())
    run.make(WEEK, world.AI(), trial=trial)
    assert f"t:{old}" in home.known and f"t:{recent}" not in home.known
    listed = git(home.server, "show", "main:state/weekly/seen.tsv")
    assert old in listed and recent in listed and "2027-01-06\tdram spot prices slip again as buyers wait\n" in listed


def test_a_second_run_stays_away_from_a_running_one(home):
    records.mark(KEY, "building", NOW)
    home.time = NOW + timedelta(hours=1)
    ai = world.AI()
    with pytest.raises(RuntimeError, match="another run"):
        run.make(WEEK, ai)
    assert not ai.asked


def test_sent_again_by_hand_costs_nothing(home):
    run.make(WEEK, world.AI())
    ai = world.AI()
    assert run.make(WEEK, ai, wish="send") == "sent" and len(home.mails) == 2 and not ai.asked


def test_work_pushed_by_others_meanwhile_stays(home, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", home.server, other], check=True)
    git(other, "config", "commit.gpgsign", "false")
    newer = world.daily_state("2027-01-08")
    (other / "state" / "prior_state.json").write_text(json.dumps(newer))
    git(other, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qam", "daily, a minute later")
    git(other, "push", "-q", "origin", "main")
    assert run.make(WEEK, world.AI(), trial=True) == "sent"
    assert home.saved("state/prior_state.json") == newer


def test_the_report_goes_out_even_if_the_way_back_to_daily_is_broken(home):
    (home.folder / "state" / "prior_state.json").write_text("{}")
    repo.push(repo.DATA, "a broken file")
    assert run.make(WEEK, world.AI()) == "sent"
    assert any("way back to the daily report" in line for line in store.load(store.path_of(KEY))[0].health)


def test_shared_document_steps_are_booked(home):
    meter = run.Meter(world.AI())
    old = run.digester.client
    with run.booked(meter):
        assert run.digester.client is meter.client and anthropic.Anthropic(api_key="x") is meter.client
        assert run.config.BATCH_POLL_CAP_SECONDS == run.DOCUMENT_WAIT
    assert run.digester.client is old and anthropic.Anthropic is not None
