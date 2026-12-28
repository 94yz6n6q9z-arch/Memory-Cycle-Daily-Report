"""The memory of headlines: an old story that comes back under a new date is no news."""
from datetime import date, timedelta

import pytest

from src.weekly import collect, seen

TODAY = date(2027, 1, 9)
OLD = "Micron Guides to $50 Billion Revenue as AI Memory Booms - Can MU Break $1,034?"
NEW = "Micron starts its new HBM packaging plant in New York"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_a_headline_counts_from_the_first_day_on_which_it_came_up():
    assert seen.before(TODAY) == set()
    seen.add([(date(2026, 12, 27), OLD), (date(2026, 11, 13), OLD.upper()), (date(2026, 12, 28), NEW)], TODAY)
    seen.add([(date(2027, 1, 8), NEW), (date(2027, 1, 8), OLD)], TODAY)
    assert seen.FILE.read_text().splitlines() == [
        "2026-11-13\tmicron guides to 50 billion revenue as ai memory booms can mu break 1 034",
        "2026-12-28\tmicron starts its new hbm packaging plant in new york"]
    assert seen.before(date(2026, 12, 28)) == {f"t:{collect.plain(OLD)}"} and len(seen.before(date(2026, 12, 29))) == 2


def test_what_was_known_before_is_found_again_in_the_news():
    """Known headlines have the form in which the collection compares stories."""
    seen.add([(date(2026, 11, 13), OLD)], TODAY)
    known = seen.before(date(2026, 12, 19))
    assert known & collect.keys(OLD, "https://news.google.com/rss/articles/new") and not known & collect.keys(NEW, "")


def test_short_headlines_and_very_old_ones_are_not_kept():
    seen.add([(date(2026, 12, 27), "Micron stock today"), (TODAY - timedelta(days=500), OLD), (date(2026, 12, 28), NEW),
              (date(2026, 12, 28), "SK하이닉스 메모리 가격 하락 전망")], TODAY)
    assert [line.split("\t")[1] for line in seen.FILE.read_text().splitlines()] == [
        "micron starts its new hbm packaging plant in new york", "sk하이닉스 메모리 가격 하락 전망"]
