"""The record of every change since May 2026."""
from pathlib import Path

import weekly_world as world
from src.weekly import cycle, history
from src.weekly.catalog import CATALOG, TIER, WATCH_ONLY
from src.weekly.model import FIRED, RANK
from weekly_world import D, WEEK

REPO = Path(__file__).resolve().parent.parent


def test_the_record_says_what_was_on_at_the_peak(monkeypatch):
    """The owner's question of 28 December: Tier 3 was meant to turn on at the peak, and none of it was."""
    monkeypatch.setattr(history, "FILE", REPO / history.FILE)
    rows = history.read()
    assert rows[0][0] == D("2026-05-17") and {i for _, i, _ in rows} == set(CATALOG) and {s for *_, s in rows} == set(RANK)
    on = lambda day: [sum(s == FIRED and TIER[i] == tier and i not in WATCH_ONLY for i, s in history.on(rows, D(day)).items())
                      for tier in (1, 2, 3, 4)]
    assert on("2026-06-22") == [4, 5, 0, 0] and on("2026-08-08") == [4, 7, 2, 0]
    assert all(count >= least for count, least in zip(on("2026-06-22"), cycle.RIPE.values()))


def test_a_report_adds_what_changed_and_nothing_twice(tmp_path, monkeypatch):
    page, _ = world.finished(tmp_path, monkeypatch)
    assert history.read() == []
    history.add(page)
    first = history.read()
    assert history.on(first, WEEK.after) == {s.id: s.before for s in page.signals}
    assert history.on(first, WEEK.end) == {s.id: s.status for s in page.signals}
    assert first[-1] == (D("2027-01-07"), "t4_capex_slashed", FIRED)
    page.moves = []
    page.signals = [s for s in page.signals if s.before == s.status]
    history.add(page)
    assert history.read() == first
