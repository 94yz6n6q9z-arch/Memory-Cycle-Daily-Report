"""Collection for a week: every story once, dates from the period, failures named."""
import json
import re
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS

import pandas as pd
import pytest

import weekly_world as world
from src import state
from src.analysis import signal_scoring
from src.config import ALL_TICKERS, GOOGLE_NEWS_QUERIES
from src.data.news import NewsItem
from src.diagnostics import SourceFetchStatus
from src.weekly import analysts, collect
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


def test_an_error_is_shown_without_addresses_and_keys():
    shown = collect._safe("HTTPError: 503 for https://api.example.com/v1?token=abc123 client=weekly_reader (retry)")
    assert shown == "HTTPError: 503 for …  (retry)"
    assert collect._safe("bad apikey=XYZ") == "bad …" and collect._safe(None) == "" and len(collect._safe("x" * 500)) == 160


def test_publisher_of_a_search_result():
    assert collect.headline(item("Memory - what next - Reuters", source="Google News (dram)")) \
        == ("Memory - what next", "Reuters")
    assert collect.headline(item("SK hynix boosts output - 매일경제", source="Google News (hbm)")) \
        == ("SK hynix boosts output", "Maeil Business")
    assert collect.headline(item("DDR5 - a guide", source="Tom's Hardware RAM")) \
        == ("DDR5 - a guide", "Tom's Hardware RAM")


@pytest.fixture
def searches(monkeypatch):
    calls, bad = [], {}
    monkeypatch.setattr(collect, "SEARCHES", ["one", "two", "three"])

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


def test_a_machine_that_google_blocks_gives_up_early(searches, monkeypatch):
    """Each refusal takes 38 seconds. With 75 searches in two rounds the fourth preview of a morning waited for 95 minutes."""
    calls, bad = searches
    names = [f"search {n}" for n in range(20)]
    monkeypatch.setattr(collect, "SEARCHES", names)
    bad.update(dict.fromkeys(names, 9))
    log = Log()
    assert collect.google(SINCE, NOW, log, lambda s: None) == ([], 0)
    assert [c[0] for c in calls] == 2 * names[:collect.BLOCKED] and "20 of 20" in log.health[0]

    calls.clear(), bad.clear()
    bad.update(dict.fromkeys(names[5:11], 1))                   # a pause in the middle: the second round brings the rest
    items, answered = collect.google(SINCE, NOW, Log(), lambda s: None)
    assert answered == len(items) == 20 and [c[0] for c in calls] == names[:11] + names[5:]

    calls.clear(), bad.clear()
    bad.update(dict.fromkeys(names[::2], 9))                    # every second one: no block
    assert collect.google(SINCE, NOW, Log(), lambda s: None)[1] == 10


def test_a_report_waits_until_half_of_the_searches_are_answered(monkeypatch):
    closes = pd.DataFrame({collect.MAIN: 1.0, collect.BENCHMARK: 1.0}, index=[pd.Timestamp("2027-01-08")])
    monkeypatch.setattr(collect, "SEARCHES", list("abcdefghij"))
    missing = lambda answered: collect.not_ready(closes, answered, world.WEEK)
    assert missing(5) == missing(10) == "" and missing(0) == "no Google search was answered"
    assert missing(4) == "only 4 of 10 Google searches were answered"


FEED = """<rss version="2.0"><channel><title>x</title>
<item><title>모건스탠리, SK하이닉스 목표가 160만원으로 하향 - 매일경제</title><link>https://news.google.com/rss/articles/{0}1</link>
<pubDate>Tue, 05 Jan 2027 02:00:00 GMT</pubDate><source url="https://www.mk.co.kr">매일경제</source></item>
<item><title>Price Target Cut to $950.00 by Analysts at Bank of America - Defense World</title>
<link>https://news.google.com/rss/articles/{0}2</link><pubDate>Mon, 04 Jan 2027 02:00:00 GMT</pubDate></item></channel></rss>"""


@pytest.fixture
def google_news(monkeypatch):
    """Google News itself. The list notes each question, `bad` names the words it refuses and how often."""
    asked, bad = [], {}

    def get(url, params, **more):
        asked.append((url, params))
        words = params["q"].partition(" when:")[0]
        bad[words] = bad.get(words, 0) - 1
        if bad[words] >= 0:
            raise collect.requests.HTTPError("503 for " + url)
        return NS(content=FEED.format(len(asked)).encode(), raise_for_status=lambda: None)
    monkeypatch.setattr(collect.requests, "get", get)
    return asked, bad


def test_steps_of_analyst_houses_are_searched_in_korean_too(google_news):
    asked, _ = google_news
    log = Log()
    found = collect.analyst_calls(SINCE, NOW, log, lambda s: None)
    assert len(asked) == len(collect.CALLS) and len(found) == 2 * len(asked) and not log.health and not log.down
    assert {p["ceid"] for _, p in asked} == {"US:en", "KR:ko"} and all(p["q"].endswith(" when:7d") for _, p in asked)
    assert [collect.headline(i) for i in found[:2]] == [
        ("모건스탠리, SK하이닉스 목표가 160만원으로 하향", "Maeil Business"),
        ("Price Target Cut to $950.00 by Analysts at Bank of America", "Defense World")]
    assert found[0].published == datetime(2027, 1, 5, 2, tzinfo=timezone.utc)
    assert {s.health for s in log.sources} == {"ok"} and len(log.sources) == len(collect.CALLS)


def test_a_refused_search_for_analyst_houses_never_stops_the_report(google_news):
    asked, bad = google_news
    first, second = collect.CALLS[0][0], collect.CALLS[1][0]
    bad.update({first: 1, second: 2})
    log = Log()
    found = collect.analyst_calls(SINCE, NOW, log, lambda s: None)
    assert len(asked) == len(collect.CALLS) + 2 and len(found) == 2 * (len(collect.CALLS) - 1)
    assert log.health == [f"Analyst houses: 1 of {len(collect.CALLS)} searches for their steps were refused twice."]


def test_headlines_for_the_analyst_houses_are_kept_apart(sources, monkeypatch):
    """They would cost money if they were sorted as news, and a story found twice is read once. What an unknown website
    says is no news, but can be the second word on a step."""
    story = lambda title, site: item(f"{title} - {site}", f"https://news.google.com/{title}", "Google News (Micron price target)")
    monkeypatch.setattr(collect, "google", lambda *a: ([
        story("UBS cuts Micron target", "Reuters"), story("Micron Forecast Cut Clouds Record", "JournalArta")], len(collect.SEARCHES)))
    monkeypatch.setattr(collect, "analyst_calls", lambda *a: [
        story("UBS cuts Micron target", "Reuters"), story("Citi cuts Micron target", "AOL"), story("Known cut", "Reuters")])
    got = collect.collect(WEEK, SINCE, NOW, Log(), known={"t:known cut"}, saved_calls=[
        story("Mizuho cuts Micron target", "Moomoo"), story("Citi cuts Micron target", "AOL")])
    assert [collect.headline(i)[0] for i in got.news] == ["UBS cuts Micron target"]
    assert sorted(collect.headline(i)[0] for i in got.calls) == [
        "Citi cuts Micron target", "Micron Forecast Cut Clouds Record", "Mizuho cuts Micron target"]


def test_only_the_searches_for_the_us_listing_are_left_out():
    """If the daily report renames one of them, it must not come back unnoticed."""
    assert len(collect.LISTING) == 3 and collect.LISTING <= set(GOOGLE_NEWS_QUERIES)
    assert collect.SEARCHES == [q for q in GOOGLE_NEWS_QUERIES if q not in collect.LISTING]
    assert not any(re.search(r"hynix.*\b(adr|f-1|listing|nasdaq|nyse)\b", q, re.I) for q in collect.SEARCHES)


# ------------------------------------------------- share sales of the managers

@pytest.fixture
def insiders(monkeypatch, tmp_path):
    """What Finnhub answers. The list notes each question."""
    asked, answer = [], {"data": []}

    def get(endpoint, params):
        asked.append((endpoint, params))
        if isinstance(answer["data"], Exception):
            raise answer["data"]
        return answer
    monkeypatch.setattr(collect.finnhub, "_get", get)
    monkeypatch.setattr(state.time, "sleep", lambda s: None)
    monkeypatch.setattr(state, "CACHE_DIR", tmp_path / "cache")
    return asked, answer


def lot(name="DEBOER SCOTT J", day="2026-10-16", shares=28_545, price=900.0, filed="2026-10-20", code="S"):
    """One line of a Form 4, as Finnhub gives it. A sale in several parts has one line for each."""
    return dict(name=name, transactionDate=day, filingDate=filed, change=-shares, transactionPrice=price,
                transactionCode=code, share=100_000)


def test_large_share_sales_have_a_name_a_day_and_an_amount(insiders):
    asked, answer = insiders
    answer["data"] = [
        lot(), lot("Mehrotra Sanjay", "2026-07-24", 31_000, 935.0, "2026-07-28"),
        lot("Mehrotra Sanjay", "2026-07-24", 9_000, 920.0, "2026-07-28"),          # the same sale in two parts
        lot("Small Seller", "2026-12-01", 1_000, 900.0), lot("Gift Giver", "2026-12-02", 50_000, 900.0, code="G"),
        lot("Tax Payer", "2026-12-03", 50_000, 900.0, code="F"), lot("New Director", "2026-12-04", -5_000, 0.0, code="A")]
    log = Log()
    first, second = collect.share_sales(NOW, log)
    assert (first.name, first.day, first.filed, first.shares, first.price) == (
        "Scott Deboer", date(2026, 10, 16), date(2026, 10, 20), 28_545, "$25.7M")
    assert (second.name, second.shares, second.price) == ("Sanjay Mehrotra", 40_000, "$37.3M")
    assert asked == [("stock/insider-transactions", {"symbol": "MU", "from": "2026-07-12", "to": "2027-01-08"})]
    assert log.down == [] and [(s.health, s.items) for s in log.sources] == [("ok", 7)]


def test_a_corrected_form_does_not_count_twice(insiders):
    insiders[1]["data"] = [lot(shares=20_000), lot(filed="2026-10-22")]
    sale, = collect.share_sales(NOW, Log())
    assert sale.shares == 28_545 and sale.filed == date(2026, 10, 22)


def test_no_large_sale_is_an_answer_and_no_failure(insiders):
    log = Log()
    assert collect.share_sales(NOW, log) == [] and log.down == [] and log.sources[0].health == "warn"


def test_a_refused_question_is_named_without_the_key(insiders, caplog):
    """The service puts the key into the address, and an error quotes the address."""
    asked, answer = insiders
    answer["data"] = RuntimeError("403 Client Error: Forbidden for url: https://finnhub.example/api?symbol=MU&token=secret")
    log = Log()
    assert collect.share_sales(NOW, log) == [] and len(asked) > 1            # asked again before it is given up
    source, = log.sources
    assert log.down == [collect.SALES] and source.health == "fail" and "403" in source.detail
    assert "secret" not in caplog.text + source.detail


# --------------------------------------------------- results against estimates

def test_the_last_results_are_measured_against_the_estimates(insiders, monkeypatch):
    asked, _ = insiders
    row = lambda day, earned, expected, revenue=None, awaited=None: {
        "date": day, "epsActual": earned, "epsEstimate": expected, "revenueActual": revenue, "revenueEstimate": awaited}
    answers = {"MU": [row("2027-03-18", None, 41.0, None, 68.4e9), row("2026-12-17", 39.93, 38.5, 63.61e9, 62.3e9),
                      row("2026-10-05", 24.0, 25.0, 50.1e9, 50.0e9)],
               "SKHY": [row("2026-10-28", 7.6, None)]}
    monkeypatch.setattr(collect.finnhub, "_get", lambda endpoint, params: (
        asked.append((endpoint, params)), {"earningsCalendar": answers[params["symbol"]]})[1])
    log = Log()
    last, = collect.beats(WEEK.end, log)                    # nothing is said about a company without an estimate
    assert (last.company, last.day, round(last.percent, 1)) == ("Micron", date(2026, 12, 17), 3.7) and log.down == []
    assert (last.revenue, last.awaited, last.ahead) == (63.61e9, 62.3e9, 68.4e9)
    assert [(e, p["symbol"], p["from"], p["to"]) for e, p in asked] == [
        ("calendar/earnings", "MU", "2026-09-30", "2027-04-18"), ("calendar/earnings", "SKHY", "2026-09-30", "2027-04-18")]


def test_results_without_a_revenue_or_a_next_date_still_count(insiders, monkeypatch):
    monkeypatch.setattr(collect.finnhub, "_get", lambda endpoint, params: {"earningsCalendar": [
        {"date": "2026-12-17", "epsActual": 39.93, "epsEstimate": 38.5}]})
    last, _ = collect.beats(WEEK.end, Log())
    assert (last.earned, last.revenue, last.awaited, last.ahead) == (39.93, None, None, None)


def test_results_that_could_not_be_read_are_named(insiders):
    insiders[1]["data"] = RuntimeError("503 Server Error")
    log = Log()
    assert collect.beats(WEEK.end, log) == [] and log.down == ["results against estimates (Finnhub)"]


def test_the_three_indices_are_fetched():
    assert collect.PRICES["Nasdaq 100"] == "^NDX" and {"^SOX", "^GSPC"} <= set(collect.PRICES.values())
    assert collect.PRICES.items() >= ALL_TICKERS.items()


def test_a_made_up_holiday_price_is_removed_and_a_real_one_kept(monkeypatch):
    days = pd.to_datetime(["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28"])
    monkeypatch.setattr(collect.prices, "fetch_price_history", lambda *a, **k: pd.DataFrame(
        {"SK Hynix": [1204.0, 1178.0, 1178.0, 1190.0], "Micron": [760.0, 760.0, 760.0, 770.0],
         "TSMC": [300.0, 301.0, 302.0, 303.0], "S&P 500": [6900.0, 6910.0, 6910.0, 6920.0]}, index=days))
    log = Log()
    got = collect.closing_prices(date(2026, 12, 25), log)
    assert got.index[-1].date() == date(2026, 12, 25)           # nothing after the period
    assert got["SK Hynix"].dropna().index[-1].date() == date(2026, 12, 24)
    assert got["Micron"].notna().tolist() == [True, True, False]        # an unchanged real close stays
    assert got["TSMC"].notna().all()                            # moved on a listed holiday: real


def test_the_prices_that_came_are_counted(monkeypatch):
    """The shared step notes 0 for every run, because it counts before the prices are there."""
    days = pd.to_datetime(["2027-01-07", "2027-01-08"])

    def fetch(tickers, period, collector=None, fmp_api_key=None):
        if collector:
            collector.record(SourceFetchStatus("Yahoo Finance batch", "yfinance", True, 0, 900))
        return pd.DataFrame({"SK Hynix": [1.0, 2.0], "S&P 500": [1.0, 2.0], "ASML": [None, None]}, index=days)
    monkeypatch.setattr(collect.prices, "fetch_price_history", fetch)
    log = Log()
    collect.closing_prices(WEEK.end, log)
    assert [(s.name, s.health, s.items) for s in log.sources] == [("Yahoo Finance batch", "ok", 2)]


def test_a_price_that_got_lost_is_asked_again(monkeypatch):
    days, asked = pd.to_datetime(["2027-01-07", "2027-01-08"]), []
    first = pd.DataFrame({name: [1.0, 2.0] for name in collect.PRICES if name != "Micron"}
                         | {"TSMC": [None, None]}, index=days)      # one without a value, one without a column

    def fetch(tickers, period, **more):
        asked.append(list(tickers))
        return first if more else pd.DataFrame({name: [7.0, 8.0] for name in tickers}, index=days)
    monkeypatch.setattr(collect.prices, "fetch_price_history", fetch)
    got = collect.closing_prices(WEEK.end, Log())
    assert sorted(asked[1]) == ["Micron", "Nasdaq 100", "S&P 500", "TSMC"] and len(asked) == 2
    assert got["TSMC"].tolist() == got["Micron"].tolist() == [7.0, 8.0]
    assert got["S&P 500"].tolist() == [1.0, 2.0]                # what was there stays

    def once(tickers, period, **more):
        if not more:
            raise OSError("refused")
        return first
    monkeypatch.setattr(collect.prices, "fetch_price_history", once)
    got = collect.closing_prices(WEEK.end, Log())               # the page names the missing ones
    assert "Micron" not in got and got["S&P 500"].tolist() == [1.0, 2.0]


def test_no_prices_or_no_volume_data_stop_the_report(monkeypatch):
    def refused(*a, **k):
        raise OSError("refused")
    for answer in (refused, lambda *a, **k: pd.DataFrame(), lambda *a, **k: pd.DataFrame({"SK Hynix": [1.0]})):
        monkeypatch.setattr(collect.prices, "fetch_price_history", answer)
        with pytest.raises(collect.NotYet):
            collect.closing_prices(WEEK.end, Log())
    monkeypatch.setattr(collect.tape_circuit_breaker, "fetch_tcb_ohlcv", lambda period: None)
    with pytest.raises(collect.NotYet):
        collect.tape(WEEK.end)


def test_what_a_report_waits_for():
    days = pd.to_datetime(["2027-01-07", "2027-01-08"])
    full = pd.DataFrame({"SK Hynix": [1.0, 2.0], "S&P 500": [1.0, 2.0]}, index=days)
    late = full.assign(**{"S&P 500": [1.0, None]})
    assert collect.not_ready(full, 50, WEEK) == ""
    assert collect.not_ready(full, 0, WEEK) == "no Google search was answered"
    assert collect.not_ready(late, 50, WEEK) == "the last close of S&P 500 is of Thu 7 Jan, not of Fri 8 Jan"
    christmas = Period(date(2026, 12, 18), date(2026, 12, 25))
    quiet = full.set_axis(pd.to_datetime(["2026-12-23", "2026-12-24"]))
    assert collect.not_ready(quiet, 50, christmas) == ""


@pytest.fixture
def sources(monkeypatch):
    """Every source answers; `calls` notes the paid step."""
    calls = []
    days = pd.to_datetime(["2027-01-07", "2027-01-08"])
    closes = pd.DataFrame({"SK Hynix": [1.0, 2.0], "S&P 500": [1.0, 2.0]}, index=days)
    for name, value in dict(
            closing_prices=closes, tape=(closes, closes["S&P 500"]), long_closes=None, direct_feeds=[], google=([], 50),
            analyst_calls=[],
            results_dates={}, missing_calls="", share_sales=[], analyst_steps=[], averages={}, price_earnings={}, cash_flow={},
            read_documents=[], beats=[]).items():
        monkeypatch.setattr(collect, name, lambda *a, value=value, **k: value)
    monkeypatch.setattr(collect, "fetch_documents", lambda period, log, notes: calls.append(period))
    monkeypatch.setattr(collect.dart, "fetch_dart_with_retry", lambda days_back: ({}, {"status": "ok"}))
    return calls


def test_nothing_is_paid_while_a_report_has_to_wait(sources, monkeypatch):
    collect.collect(WEEK, SINCE, NOW, Log())
    assert sources == [WEEK]
    monkeypatch.setattr(collect, "google", lambda *a, **k: ([], 0))
    with pytest.raises(collect.NotYet):
        collect.collect(WEEK, SINCE, NOW, Log())
    assert sources == [WEEK]
    collect.collect(WEEK, SINCE, WEEK.opens + collect.PATIENCE, Log())      # long enough
    assert sources == [WEEK, WEEK]


def test_values_are_found_by_company_name(monkeypatch):
    class Snap:
        def __init__(self, pe):
            self.forward_pe = pe
    monkeypatch.setattr(collect.estimates, "fetch_all_estimates", lambda *a, **k: {
        "SK Hynix": Snap(2.214), "Micron": Snap(None), "Samsung Electronics": Snap(2.44)})
    log = Log()
    assert collect.price_earnings(log) == {"SK Hynix": 2.21, "Samsung": 2.44}
    assert log.down == ["P/E values"]


def test_sites_that_bring_old_stories_under_a_new_date_are_left_out(sources, monkeypatch):
    """Sixth preview: the lawsuit of June 2026 over DRAM prices, published by scanx.trade on 26 December."""
    found = [item(f"Makers sued over prices - {site}", f"https://news.google.com/{site}", "Google News (dram)")
             for site in ("scanx.trade", "Stocktwits", "TradingKey", "Reuters")]
    found[-1].title = "Another story - Reuters"
    monkeypatch.setattr(collect, "google", lambda *a: (found, len(collect.SEARCHES)))
    titles = {collect.headline(i) for i in collect.collect(WEEK, SINCE, NOW, Log()).news}
    assert ("Another story", "Reuters") in titles and not any("sued" in title for title, _ in titles)


@pytest.fixture
def no_older_targets(monkeypatch):
    saved = signal_scoring.EpsRevisionsState([])
    monkeypatch.setattr(signal_scoring, "load_running_state", lambda: saved)
    monkeypatch.setattr(signal_scoring, "save_running_state", lambda state: None)
    monkeypatch.setattr(signal_scoring, "ingest_and_evaluate", lambda *a, **k: {})


def test_two_cuts_by_one_broker_are_each_measured_against_the_one_before(monkeypatch, no_older_targets, tmp_path):
    monkeypatch.setattr(analysts, "FILE", tmp_path / "analysts.tsv")
    rows = [{"broker_korean": "미래에셋증권", "target_price_krw": t, "published_date_iso": d, "rating_english": "Buy"}
            for d, t in (("2027-01-07", 700_000), ("2026-12-20", 1_000_000), ("2027-01-05", 800_000))]
    payload = {"tickers": {"SK Hynix": {"code": "000660", "actions": rows}}}
    monkeypatch.setattr(collect.naver_finance, "fetch_naver_with_retry", lambda: (payload, {"status": "ok"}))
    monkeypatch.setattr(collect.finnhub, "fetch_finnhub_with_retry", lambda: (None, {"status": "failed"}))
    log = Log()
    got = analysts.add([a for a in collect.analyst_steps([], log) if a.what == "target"], log)
    assert [(a.day.isoformat(), a.house, a.before, a.after) for a in got] == [
        ("2026-12-20", "Mirae Asset", "", "₩1,000,000"), ("2027-01-05", "Mirae Asset", "₩1,000,000", "₩800,000"),
        ("2027-01-07", "Mirae Asset", "₩800,000", "₩700,000")]
    fed = signal_scoring.load_running_state().actions           # the list of the daily report, for a way back to it
    assert [(a.action_date_iso, a.target_price_prior, a.target_price_new) for a in fed] == [
        ("2026-12-20", None, 1_000_000), ("2027-01-05", 1_000_000, 800_000), ("2027-01-07", 800_000, 700_000)]
    assert log.down == ["US analyst ratings (Finnhub)"]


def test_stocks_whose_targets_did_not_load_are_named(monkeypatch, no_older_targets):
    """The page of one stock fails, the fetcher still says “ok”: without a word, no news would look like no change."""
    page = lambda error=None: {"actions": [], "error": error}
    payload = {"tickers": {"SK Hynix": page(), "Samsung Electronics": page("ReadTimeout"), "SK Square": page("ReadTimeout")}}
    monkeypatch.setattr(collect.naver_finance, "fetch_naver_with_retry", lambda: (payload, {"status": "ok"}))
    monkeypatch.setattr(collect.finnhub, "fetch_finnhub_with_retry", lambda: ({"tickers": {}}, {"status": "ok"}))
    log = Log()
    collect.analyst_steps([], log)
    assert log.down == ["Korean analyst targets (Samsung, SK Square)"]
    assert (log.sources[0].health, log.sources[0].detail) == ("fail", "ReadTimeout; ReadTimeout")


def test_averages_of_all_analysts(monkeypatch):
    """The average profit estimate and the share of Buy ratings, each against three months ago."""
    columns = ["period", "strongBuy", "buy", "hold", "sell", "strongSell"]

    def yahoo(ticker):
        if ticker == "MU":
            raise ConnectionError("no answer")
        now = {"000660.KS": 85.0, "005930.KS": float("nan")}[ticker]
        trend = pd.DataFrame({"current": [1.0, now], "90daysAgo": [1.0, 100.0]}, index=["0y", "+1y"])
        rows = [["0m", 10, 20, 8, 1, 1], ["-1m", 0, 0, 0, 0, 0], ["-3m", 12, 24, 4, 0, 0]]
        return NS(eps_trend=trend, recommendations=pd.DataFrame(rows, columns=columns))
    monkeypatch.setattr(collect.yfinance, "Ticker", yahoo)
    log = Log()
    found = collect.averages(log)
    assert found == {("SK Hynix", "profit"): pytest.approx(-15), ("SK Hynix", "buys"): -15.0, ("Samsung", "buys"): -15.0}
    assert (log.sources[0].health, log.sources[0].detail, log.down) == ("warn", "no answer for Micron", [])
    monkeypatch.setattr(collect.yfinance, "Ticker", lambda ticker: yahoo("MU"))
    assert collect.averages(log) == {} and log.down == ["averages of all analysts (Yahoo)"]


def test_on_the_first_of_a_month_the_ratings_go_back_two_months(monkeypatch):
    """1 January 2027: Yahoo listed 0m, -1m and -2m only, and the share of Buy ratings was not measured."""
    rows = pd.DataFrame([["0m", 10, 20, 8, 1, 1], ["-1m", 0, 0, 0, 0, 0], ["-2m", 12, 24, 4, 0, 0]],
                        columns=["period", "strongBuy", "buy", "hold", "sell", "strongSell"])
    trend = pd.DataFrame({"current": [95.0], "90daysAgo": [100.0]}, index=["+1y"])
    monkeypatch.setattr(collect.yfinance, "Ticker", lambda ticker: NS(eps_trend=trend, recommendations=rows))
    log = Log()
    found = collect.averages(log)
    assert found["Micron", "buys"] == -15.0 and len(found) == 6 and log.sources[0].health == "ok"


def document(title, day, at, address=None, relevance=("t1_lead_times",), **more):
    return {"title": title, "published_date_iso": day, "digested_at_iso": at, "raw_url": address,
            "signal_relevance": list(relevance), **more}


def test_documents_first_read_since_the_last_report(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "DIGESTS_DIR", tmp_path)
    note = "https://broker.example/?messageId=1"
    general = "https://maker.example/results"
    for n, d in enumerate([
            document("before", "2027-01-01", "2027-01-01T20:00:00.1"),
            document("same day, later", "2027-01-01", "2027-01-01T23:30:00.1"),
            document("placeholder", "2027-01-05", "2027-01-05T07:00:00.1", relevance=()),
            document("a new note", "2027-01-04", "2027-01-04T07:00:00.1", note + "2"),
            document("the note again", "2027-01-05", "2027-01-05T07:00:00.1", note + "2"),
            document("an old note", "2027-01-01", "2027-01-01T07:00:00.1", note),
            document("the old one again", "2027-01-04", "2027-01-04T07:00:00.1", note),
            document("October results", "2026-10-07", "2026-10-07T07:00:00.1", general),
            document("January results", "2027-01-07", "2027-01-07T07:00:00.1", general)]):
        folder = tmp_path / d["digested_at_iso"][:10]
        folder.mkdir(exist_ok=True)
        (folder / f"{n}.json").write_text(json.dumps(d))
    assert [d["title"] for d in collect.read_documents(SINCE)] == [
        "same day, later", "a new note", "January results"]


def test_new_documents_are_read_once_and_dated_by_their_list(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "DIGESTS_DIR", tmp_path)
    (tmp_path / "2027-01-04").mkdir()
    (tmp_path / "2027-01-04" / "old.json").write_text(json.dumps(
        document("read", "2027-01-04", "2027-01-04T07:00:00.1", "https://b/1", source_type="korean_broker_pdf")))
    (tmp_path / "2027-01-04" / "transcript_Micron_2027-01-04_GAP.json").write_text("{}")
    calls = {"results": [
        {"company": "Micron", "availability": "full_transcript", "source_url": "https://t/micron"},
        {"company": "TSMC", "availability": "full_transcript", "source_url": "https://t/tsmc"},
        {"company": "Dell", "availability": "nothing", "source_url": None}]}
    seen = {"https://t/old", "https://t/micron", "https://t/tsmc"}

    def digest_calls(payload):                  # the AI fails on TSMC; a placeholder is left for it
        (tmp_path / "2027-01-04" / "transcript_TSMC_2027-01-08_GAP.json").write_text("{}")
        return [NS(raw_url="https://t/micron", source_id="A / Micron"),
                NS(raw_url="https://t/tsmc", source_id="A / TSMC [GAP: materials_only]")]
    monkeypatch.setattr(collect.transcript_sources, "fetch_transcripts_with_retry", lambda *a, **k: (calls, {}))
    monkeypatch.setattr(collect.transcript_sources, "_load_seen_urls", lambda: set(seen))
    monkeypatch.setattr(collect.transcript_sources, "_save_seen_urls", lambda urls: (seen.clear(), seen.update(urls)))
    monkeypatch.setattr(collect.digester, "digest_transcript_results", digest_calls)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(state, "DIGESTS_DIR", tmp_path)
    note = {"title": "SK Hynix (000660 KS/Buy)", "published_date_iso": "2027-01-06", "source_type": "korean_broker_pdf",
            "source_id": "Mirae Asset Securities / 2027-01-06 / SK Hynix", "char_count_input": 900,
            "digested_at_iso": "2027-01-06T01:20:00", **world.DOCUMENT}
    log = Log()
    collect.fetch_documents(WEEK, log, [{"notes": [{**note, "raw_url": "https://b/1"}, {**note, "raw_url": "https://b/2"}]},
                                        {"notes": [{**note, "raw_url": "https://b/2"}]}, {"notes": []}])
    assert seen == {"https://t/old", "https://t/micron"}
    assert log.health == ["The earnings call of TSMC could not be read. The next report tries again."]
    assert [p.name for p in tmp_path.glob("*/*_GAP.json")] == ["transcript_Micron_2027-01-04_GAP.json"]
    new, = tmp_path.glob("*/broker_*.json")         # as if the overnight job had read it now
    assert new.name == "broker_Mirae_Asset_Securities_2027-01-06_SK_Hynix__000660_KS_Buy_.json"
    filed = json.loads(new.read_text())
    assert {**filed, "digested_at_iso": ""} == {**note, "raw_url": "https://b/2", "digested_at_iso": ""}
    assert filed["digested_at_iso"] != note["digested_at_iso"]      # new to this report, whenever the saver read it
    rivals, = (json.loads(line) for path in tmp_path.glob("state/extraction_log_*.jsonl") for line in path.read_text().splitlines())
    assert (rivals["source"], rivals["competitor_signals"]) == ("mirae_asset", {"samsung_hbm4_share_pct": 30})
    assert log.down == [] and (log.sources[-1].name, log.sources[-1].items) == ("Broker notes of Mirae Asset", 2)

    log = Log()
    collect.fetch_documents(WEEK, log)              # the page was never open when the saver came by
    assert log.down == ["broker notes (Mirae Asset)"] and log.sources[-1].health == "fail"
    assert log.health[-1].startswith("The notes of Mirae Asset could not be read. Since 23 December 2026")


def test_a_missing_earnings_call_is_named(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "DIGESTS_DIR", tmp_path)
    results = {"MU": [date(2026, 12, 29), date(2027, 3, 18)], "MSFT": [date(2027, 1, 28)]}
    assert collect.missing_calls(WEEK.end, results) == "No text yet of the earnings call of Micron (29 Dec)."
    (tmp_path / "2026-12-31").mkdir()
    (tmp_path / "2026-12-31" / "transcript_Micron_2026-12-31.json").write_text("{}")
    assert collect.missing_calls(WEEK.end, results) == ""
