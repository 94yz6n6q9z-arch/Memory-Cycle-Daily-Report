"""DRAM prices: windows by date, the newest forecast for the running quarter, every article once."""
import shutil
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from src.analysis import llm_summarizer
from src.data.news import NewsItem
from src.weekly import dram
from src.weekly.collect import Log
from src.weekly.period import Period

D = date.fromisoformat
WEEK = Period(D("2026-12-18"), D("2026-12-25"))


@pytest.fixture
def files(tmp_path, monkeypatch):
    """The saved data of the daily report, as copies that a test may change."""
    for name in ("SPOT", "FORECASTS", "SIGNALS", "CONTRACTS"):
        copy = tmp_path / getattr(dram, name).name
        shutil.copy(getattr(dram, name), copy)
        monkeypatch.setattr(dram, name, copy)
    spot = pd.read_csv(dram.SPOT)
    spot[spot["date"] <= "2026-12-25"].to_csv(dram.SPOT, index=False)
    forecasts = pd.read_csv(dram.FORECASTS)
    forecasts[forecasts["published_date"] <= "2026-03-31"].to_csv(dram.FORECASTS, index=False)
    return tmp_path


def forecast(quarter, low, high, day, segment="conventional_dram_aggregate", notes=""):
    return {"quarter": quarter, "segment": segment, "low_pct": low, "high_pct": high, "central_pct": (low + high) / 2,
            "source": "trendforce_press_release", "source_url": f"https://x/{day}/{segment}/{quarter}",
            "published_date": day, "supersedes_id": None, "notes": notes}


def test_the_december_week_as_in_the_daily_report(files):
    d = dram.picture(WEEK.end, WEEK.after)
    assert (d.spot, d.spot_before, d.cell, d.cell_before) == (49.167, 51.333, (1, 4), (1, 4))
    assert d.fall == pytest.approx(-17.74, abs=0.01) and d.high_week == D("2026-11-29")
    assert d.contract_source == "a TrendForce forecast of 31 Mar" and d.contract_age_days == 269
    assert {s.status for s in dram.steps(WEEK)} == {"Partially fired"}


def test_a_newer_forecast_replaces_the_old_one_and_changes_the_status(files):
    from src.data.news import upsert_contract_forecasts
    last = dram.picture(WEEK.after, WEEK.after)
    upsert_contract_forecasts([
        forecast("Q3_2026", 13, 18, "2026-07-09", "server_ddr5"),
        forecast("Q1_2027", 3, 8, "2026-11-27"), forecast("Q4_2026", 10, 15, "2026-11-27")], dram.FORECASTS)
    d = dram.picture(WEEK.end, WEEK.after, last)
    assert d.contract_source == "a TrendForce forecast of 27 Nov" and d.growth == pytest.approx(12.5, abs=5)
    steps = dram.steps(WEEK, last)
    assert steps[-1].status == "Fired" and "before from a TrendForce forecast of 31 Mar" in steps[-1].reason
    # In January the same release answers for the new quarter.
    assert dram.judge(D("2027-01-04")).contract.anchor_quarter == "Q1_2027"
    # On the day before the release nothing of it is known.
    assert dram.judge(D("2026-11-26")).contract.anchor_quarter == "Q3_2026"


def test_a_revised_figure_wins_within_one_release(files):
    rows = pd.DataFrame([forecast("Q4_2026", 55, 60, "2026-11-27", notes="old"),
                         forecast("Q4_2026", 90, 95, "2026-11-27", notes="REVISION: up")])
    rows["published_date"] = D("2026-11-27")
    assert dram.in_force(rows, WEEK.end)["low_pct"].tolist() == [90]


def test_the_high_goes_back_twelve_weeks_by_date_not_by_rows(files):
    spot = pd.read_csv(dram.SPOT)
    old = spot[spot["sku"] == dram.PRIMARY_SPOT_SKU].iloc[[0]].assign(date="2026-09-28", session_avg=90.0)
    pd.concat([spot, old]).to_csv(dram.SPOT, index=False)
    assert dram.first_day(WEEK.end) == D("2026-10-05")
    assert dram.judge(D("2026-12-18")).spot.rolling_peak_date == D("2026-10-04")      # its twelfth week
    assert dram.judge(WEEK.end).spot.rolling_peak_date == D("2026-11-29")
    assert dram.gaps(WEEK.end).startswith("DRAM spot prices: no data for 4 of the last 12 weeks (from 12 Oct")


def test_a_week_without_spot_prices_is_still_judged(files):
    spot = pd.read_csv(dram.SPOT)
    spot[spot["date"] <= "2026-12-18"].to_csv(dram.SPOT, index=False)
    assert [s.day for s in dram.steps(WEEK)] == [WEEK.end] and dram.story(WEEK) is None


def test_the_price_story_is_kept_without_a_score(files):
    from src.analysis.lean_news import split_by_keywords
    story = dram.story(WEEK)
    kept, scored, dropped = split_by_keywords([story])
    assert kept == [story] and "51.333 to 49.167 USD (−4.2%)" in story.summary
    assert story.published.date() == D("2026-12-24")


def test_quarters_around_a_date_replace_those_of_2026():
    asked = {}
    client = NS(messages=NS(create=lambda **q: asked.update(q) or NS(content=[], usage=None)))
    body = "Contract prices of conventional DRAM will rise 3-8% QoQ in 1Q27. " * 5
    assert dram.extract_dram_forecasts_from_press_release(
        dram._asking_for(client, D("2026-11-27")), "t", body, "https://x/presscenter/1", D("2026-11-27")) == []
    assert '"Q3_2026" | "Q4_2026" | "Q1_2027" | "Q2_2027" | "Q3_2027" | "Q4_2027"' in asked["system"]
    assert dram.OLD_QUARTERS in llm_summarizer.FORECAST_EXTRACTION_SYSTEM_PROMPT_V3397


class Reader:
    """A meter that answers price questions at once."""

    def __init__(self):
        self.asked = []

    def ask_through(self, step, jobs):
        def answer(**q):
            self.asked.append(q)
            text = ('{"forecasts": [{"quarter": "Q4_2026", "segment": "conventional_dram_aggregate", "low_pct": 10, '
                    '"high_pct": 15, "is_revision": false, "exact_quote": "x"}]}' if "forecasts" in q["system"]
                    else '{"tone_direction": "rising", "tone_keywords": [], "segment_mentioned": "general", '
                         '"qoq_pct_mentioned": null, "supplier_mentioned": "", "is_quarterly_forecast": false}')
            return NS(content=[NS(type="text", text=text)], usage=NS(input_tokens=1, output_tokens=1), model="x")
        client = NS(messages=NS(create=answer))
        return {k: job(client) for k, job in jobs.items()}


def test_new_articles_are_read_once_newest_first(files, monkeypatch):
    fetched = []
    monkeypatch.setattr(dram.news, "fetch_article_body", lambda url: fetched.append(url) or "DRAM prices rise. " * 20)

    def story(n, day, url=None):
        return NewsItem(f"DRAM contract price {n}", url or f"https://a.com/{n}", "x",
                        datetime(2026, 12, day, tzinfo=timezone.utc))
    stories = [story(1, 21), story(2, 23), story(3, 24, "https://news.google.com/rss/articles/abc"),
               NewsItem("Weather", "https://a.com/w", "x", datetime(2026, 12, 24, tzinfo=timezone.utc))]
    reader = Reader()
    assert dram.read_articles(stories, reader) == 5             # three missed releases and two articles
    assert fetched[-2:] == ["https://a.com/2", "https://a.com/1"] and not any("google" in u for u in fetched)
    rows = pd.read_csv(dram.FORECASTS)
    assert rows["published_date"].tolist()[-1] == "2026-11-27"  # its date comes from the address
    assert dram.judge(WEEK.end).contract.anchor_quarter == "Q4_2026"
    fetched.clear()
    assert dram.read_articles(stories, reader) == 0 and not fetched


def test_a_dead_page_is_named_and_the_others_are_saved(files, monkeypatch):
    kept = []

    def broken(collector):
        raise RuntimeError("503")
    monkeypatch.setattr(dram.news, "scrape_trendforce_spot_structured", broken)
    monkeypatch.setattr(dram.news, "scrape_trendforce_contract", lambda collector: NS(rows=[1]))
    monkeypatch.setattr(dram.news, "persist_contract_to_history", lambda table, path: kept.append(path))
    monkeypatch.setattr(dram.news, "scrape_trendforce_lpddr_contract",
                        lambda collector: NS(signals=[1], latest_signal=NS(direction="up")))
    monkeypatch.setattr(dram.news, "persist_lpddr_contract_to_history", lambda result: kept.append("lpddr"))
    log = Log()
    assert dram.fetch_prices(log) == "up"
    assert log.down == ["DRAM spot prices"] and kept == [dram.CONTRACTS, "lpddr"]
