"""Collection for a week: every story once, dates from the period, failures named."""
import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from src.data.news import NewsItem
from src.diagnostics import SourceFetchStatus
from src.weekly import collect
from src.weekly.collect import Log
from src.weekly.period import Period

UTC = timezone.utc
NOW = datetime(2027, 1, 8, 22, 5, tzinfo=UTC)
SINCE = datetime(2027, 1, 1, 22, 10, tzinfo=UTC)
WEEK = Period(date(2027, 1, 1), date(2027, 1, 8))


def item(title, url="https://a.com/x", source="CNBC Technology", day=5, **more):
    when = datetime(2027, 1, day, 9, tzinfo=UTC) if day else None
    return NewsItem(title=title, url=url, source=source, published=when, **more)


def test_the_same_story_from_feed_and_search_counts_once():
    got = collect.each_once([
        item("SK Hynix raises output", "https://cnbc.com/1.html"),
        item("SK Hynix raises output - CNBC", "https://news.google.com/rss/a/1", "Google News (SK Hynix)"),
        item("SK hynix raises output!", "https://other.com/2"),
        item("A different headline", "https://www.cnbc.com/1.html?from=rss#top"),
        item("Micron sells more", "https://cnbc.com/3.html"),
    ], SINCE, NOW)
    assert [i.title for i in got] == ["SK Hynix raises output", "Micron sells more"]


def test_stories_of_the_last_report_and_from_outside_the_period_are_left_out():
    known = collect.keys("Known already", "https://a.com/known")
    got = collect.each_once([
        item("Known already", "https://b.com/1"), item("New title", "https://a.com/known"),
        item("Too old", "https://a.com/old", day=1), item("New", "https://a.com/new")], SINCE, NOW, known)
    assert [i.title for i in got] == ["New"]


def test_an_undated_story_gets_its_date_from_the_address_or_is_left_out():
    got = collect.each_once([
        item("Press note", "https://trendforce.com/presscenter/news/20270105-13401.html", day=None),
        item("Seoul", "https://koreatimes.co.kr/economy/2027/01/06/one", day=None),
        item("No date", "https://a.com/post/12345678901", day=None),
        item("Wrong date", "https://a.com/20271399-1.html", day=None)], SINCE, NOW)
    assert [(i.title, i.published.date().isoformat()) for i in got] == [
        ("Seoul", "2027-01-06"), ("Press note", "2027-01-05")]


def test_publisher_of_a_search_result():
    assert collect.headline(item("Memory - what next - Reuters", source="Google News (dram)")) \
        == ("Memory - what next", "Reuters")
    assert collect.headline(item("DDR5 - a guide", source="Tom's Hardware RAM")) \
        == ("DDR5 - a guide", "Tom's Hardware RAM")


@pytest.fixture
def searches(monkeypatch):
    calls, bad = [], {}
    monkeypatch.setattr(collect, "GOOGLE_NEWS_QUERIES", ["one", "two", "three"])

    def fetch(queries, hours, collector, watch_queries, per_query, window):
        query = queries[0]
        calls.append((query, hours, per_query, window))
        failed = bad.get(query, 0) > 0
        bad[query] = bad.get(query, 0) - 1
        collector.record(SourceFetchStatus(query, "google_news", not failed, 0 if failed else 1, 5))
        return [] if failed else [item(f"about {query}")]
    monkeypatch.setattr(collect.news, "fetch_google_news", fetch)
    return calls, bad


def test_a_refused_search_is_repeated_at_the_end(searches):
    calls, bad = searches
    bad["one"] = 1
    log, slept = Log(), []
    items, answered = collect.google(SINCE, NOW, log, slept.append)
    assert [c[0] for c in calls] == ["one", "two", "three", "one"] and answered == 3 and len(items) == 3
    assert calls[0][1:] == (168, 50, "7d") and collect.LONG_PAUSE in slept and not log.health


def test_searches_refused_twice_are_named(searches):
    _, bad = searches
    bad.update(one=2, three=2)
    log = Log()
    _, answered = collect.google(SINCE, NOW, log, lambda s: None)
    assert answered == 1 and log.health == ["News: 2 of 3 Google searches were refused twice (one; three)."]


def test_a_made_up_holiday_price_is_removed_and_a_real_one_kept(monkeypatch):
    days = pd.to_datetime(["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28"])
    monkeypatch.setattr(collect.prices, "fetch_price_history", lambda *a, **k: pd.DataFrame(
        {"SK Hynix": [1204.0, 1178.0, 1178.0, 1190.0], "Micron": [760.0, 760.0, 760.0, 770.0],
         "TSMC": [300.0, 301.0, 302.0, 303.0]}, index=days))
    got = collect.closing_prices(date(2026, 12, 25), Log())
    assert got.index[-1].date() == date(2026, 12, 25)           # nothing after the period
    assert got["SK Hynix"].dropna().index[-1].date() == date(2026, 12, 24)
    assert got["Micron"].notna().tolist() == [True, True, False]        # an unchanged real close stays
    assert got["TSMC"].notna().all()                            # moved on a listed holiday: real


def test_no_volume_data_stops_the_report(monkeypatch):
    monkeypatch.setattr(collect.tape_circuit_breaker, "fetch_tcb_ohlcv", lambda period: None)
    with pytest.raises(RuntimeError):
        collect.tape(WEEK.end)


def test_values_are_found_by_company_name(monkeypatch):
    class Snap:
        def __init__(self, pe):
            self.forward_pe = pe
    monkeypatch.setattr(collect.estimates, "fetch_all_estimates", lambda *a, **k: {
        "SK Hynix": Snap(2.214), "Micron": Snap(None), "Samsung Electronics": Snap(2.44)})
    log = Log()
    assert collect.price_earnings(log) == {"SK Hynix": 2.21, "Samsung": 2.44}
    assert log.down == ["P/E values"]


def test_two_cuts_by_one_broker_are_each_measured_against_the_one_before(monkeypatch, tmp_path):
    from src.analysis import signal_scoring
    monkeypatch.setattr(signal_scoring, "STATE_FILE", tmp_path / "running.json", raising=False)
    saved = signal_scoring.EpsRevisionsState([])
    monkeypatch.setattr(signal_scoring, "load_running_state", lambda: saved)
    monkeypatch.setattr(signal_scoring, "save_running_state", lambda state: None)
    monkeypatch.setattr(signal_scoring, "ingest_and_evaluate", lambda *a, **k: {})
    rows = [{"broker_korean": "미래에셋증권", "target_price_krw": t, "published_date_iso": d, "rating_english": "Buy"}
            for d, t in (("2027-01-07", 700_000), ("2026-12-20", 1_000_000), ("2027-01-05", 800_000))]
    payload = {"tickers": {"SK Hynix": {"code": "000660", "actions": rows}}}
    monkeypatch.setattr(collect.naver_finance, "fetch_naver_with_retry", lambda: (payload, {"status": "ok"}))
    monkeypatch.setattr(collect.finnhub, "fetch_finnhub_with_retry", lambda: (None, {"status": "failed"}))
    log = Log()
    got = collect.analyst_actions([], log)
    assert [(a.action_date_iso, a.target_price_prior, a.target_price_new) for a in got] == [
        ("2026-12-20", None, 1_000_000), ("2027-01-05", 1_000_000, 800_000), ("2027-01-07", 800_000, 700_000)]
    assert log.down == ["US analyst ratings (Finnhub)"]


def test_documents_since_the_last_report_whatever_their_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "DIGESTS_DIR", tmp_path)

    def put(folder, name, at, relevance):
        (tmp_path / folder).mkdir(exist_ok=True)
        (tmp_path / folder / name).write_text(json.dumps(
            {"digested_at_iso": at, "signal_relevance": relevance, "title": name}))
    put("2027-01-01", "before.json", "2027-01-01T20:00:00.1", ["t1"])
    put("2027-01-01", "same_day_later.json", "2027-01-01T23:30:00.1", ["t1"])
    put("2027-01-04", "monday.json", "2027-01-04T07:00:00.1", ["t1"])
    put("2027-01-05", "transcript_Micron_2027-01-05_GAP.json", "2027-01-05T07:00:00.1", [])
    assert [d["title"] for d in collect.read_documents(SINCE)] == ["same_day_later.json", "monday.json"]


def test_a_missing_earnings_call_is_named(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "DIGESTS_DIR", tmp_path)
    results = {"MU": [date(2026, 12, 29), date(2027, 3, 18)], "MSFT": [date(2027, 1, 28)]}
    assert collect.missing_calls(WEEK.end, results) == "No text yet of the earnings call of Micron (29 Dec)."
    (tmp_path / "2026-12-31").mkdir()
    (tmp_path / "2026-12-31" / "transcript_Micron_2026-12-31.json").write_text("{}")
    assert collect.missing_calls(WEEK.end, results) == ""
