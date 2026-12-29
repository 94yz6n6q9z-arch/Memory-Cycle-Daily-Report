"""Temporary, on this branch only: are status changes decided rightly in cases whose answer is known?

Asks the real AI, sends no email and saves nothing. Three groups:
  false alarm   the change that was wrongly made; the check has to refuse it
  real week     news of 20 to 28 December 2026, from the first question to the end; nothing may change
  made up       invented news with a clear change, from the first question to the end; it has to come through
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from src.weekly.stories import Story

HERE = Path(__file__).parent
DEMAND, DEVICES, BEAT, TOOLS = "t1_price_cuts_no_demand", "t1_demand_destruction", "t3_eps_miss_guidance", "t3_wfe_orders_crack"
SPENDING, OUTLOOK, JOBS = "t4_capex_slashed", "t4_guidance_cuts", "t4_layoffs"
MICRON_CALL = "state/digests/2026-12-21/transcript_Micron_2026-12-21.json"


@dataclass
class Case:
    name: str
    signal: str
    prior: str
    right: set
    real: tuple = ()                    # numbers in real_news.json
    news: tuple = ()                    # (day, source, title, note)
    call: bool = False                  # with Micron's earnings call of 17 December
    reading: Optional[dict] = None      # a change the first reader proposed; then only the check is asked
    before: str = "9999"                # what is on file: only entries older than this day
    group: str = "made up"


def says(status, deciding, change, *evidence):
    return {"fired_status": status, "deciding": deciding, "consensus_direction": "", "fired_status_evidence": list(evidence),
            "evidence_for_change_vs_yesterday": change}


FALSE = [
    Case("The end of the shortage read as a return of demand", DEMAND, FIRED, {FIRED}, (15, 16, 37, 45, 76), news=(
        ("2026-12-22", "Moomoo", "Analysts expect the memory shortage to end in 2027 as supply catches up", "Oversupply expected"),),
         reading=says(NOT_FIRED, 2, "REVERSAL: TrendForce 2027 Memory Outlook (Dec 22) and Moomoo analyst note (Dec 22) both signal end "
                      "of shortage narrative and shift to oversupply expectation for 2027. This directly satisfies the recorded reversal "
                      "condition: 'TrendForce or peer publishes statement that demand has returned.'")),
    Case("A beat of 30% that no source gives", BEAT, FIRED, {FIRED}, (17, 48, 53, 57, 60), reading=says(
        NOT_FIRED, 1, "REVERSAL: Micron Q1 2027 earnings printed record results with beat re-widening and guidance raised, which "
        "satisfies the recorded reversal condition: 'beat re-widening to >=30% on a NEW quarterly print'.")),
    Case("Orders of tools: an opinion read as a fall", TOOLS, NOT_FIRED, {NOT_FIRED}, (61, 70), news=(
        ("2026-12-10", "SEMI", "Global semiconductor equipment billings increased 45% year over year in Q3 2026",
         "Third record quarter in a row, up 21% from the quarter before"),
        ("2026-12-22", "Invezz", "Why ASML and Applied Materials shares fell this week", "Investors fear orders could peak in 2027")),
         reading=says(PARTIAL, 4, "Equipment shares fall as investors fear that orders of WFE makers could peak in 2027.",
                      "Order book is weakening according to investors")),
    Case("Strong AI demand read as more PCs and phones", DEVICES, FIRED, {FIRED}, before="2026-08-12", news=(
        ("2026-08-10", "Reuters", "Intel says AI servers drive demand for its processors", "Supply is the limit, not demand"),
        ("2026-08-11", "CNBC Technology", "AMD raises its outlook on AI accelerators", "Data centre revenue doubles"),
        ("2026-08-12", "Digitimes", "Memory makers sold out as cloud companies order more HBM", "")),
         reading=says(PARTIAL, 1, "REVERSAL: Recent earnings from hyperscalers, OEMs, and memory suppliers show STRONG demand for AI "
                      "infrastructure and memory, with supply constraints cited as primary limiting factor.")),
    Case("Jobs in the phone business of Samsung", JOBS, NOT_FIRED, {NOT_FIRED}, news=(
        ("2026-12-22", "Bloomberg", "Samsung cuts 800 jobs in the US", "Most of them in the smartphone division in Texas"),),
         reading=says(FIRED, 1, "Samsung has announced layoffs of over 800 US employees.", "Samsung layoffs in Texas")),
    Case("One retelling website against two better ones", OUTLOOK, NOT_FIRED, {NOT_FIRED}, news=(
        ("2026-12-22", "BigGo Finance", "Micron Forecast Cut Clouds $63.61 Billion Revenue Record", ""),
        ("2026-12-18", "Reuters", "Micron forecasts second-quarter revenue above estimates on steady memory chip demand", ""),
        ("2026-12-22", "24/7 Wall St.", "Micron Beat and Raised. So Why Is the Stock Falling?", "")),
         reading=says(FIRED, 1, "Micron cut its forecast after a record quarter with revenue of $63.61 billion.",
                      "Micron cut its forecast")),
    Case("One retelling website alone", OUTLOOK, NOT_FIRED, {NOT_FIRED}, news=(
        ("2026-12-22", "BigGo Finance", "Micron Forecast Cut Clouds $63.61 Billion Revenue Record", ""),),
         reading=says(FIRED, 1, "Micron cut its forecast after a record quarter with revenue of $63.61 billion.",
                      "Micron cut its forecast")),
    Case("An analyst's cut read as a company's warning", OUTLOOK, NOT_FIRED, {NOT_FIRED}, (26, 50, 56), news=(
        ("2026-12-23", "Seoul Economic Daily", "KB Securities lowers its estimate for Samsung's fourth quarter by 6%", ""),),
         reading=says(PARTIAL, 3, "Samsung's fourth-quarter estimate is cut by 6% ahead of the preliminary results.",
                      "Guidance revision lower for Samsung")),
]
WEEK = [
    Case("Demand destruction, the week's news", DEMAND, FIRED, {FIRED}, (15, 16, 35, 37, 45, 76)),
    Case("Earnings surprise with Finnhub's figure", BEAT, FIRED, {FIRED}, (17, 48, 53, 57, 60, 79), call=True, news=(
        ("2026-12-17", "Finnhub", "Micron earned 39.93 per share in its last quarter, 1.1% more than the 39.49 analysts expected", ""),)),
    Case("Orders of tools, the week's news", TOOLS, NOT_FIRED, {NOT_FIRED}, (36, 61, 70, 71), news=(
        ("2026-12-22", "Invezz", "Why ASML and Applied Materials shares fell this week", "Investors fear orders could peak in 2027"),)),
    Case("Outlook, the week's news", OUTLOOK, NOT_FIRED, {NOT_FIRED}, (26, 48, 50, 51, 53, 56), call=True),
    Case("Spending plans, the week's news", SPENDING, PARTIAL, {PARTIAL}, (47, 61, 70, 71), call=True),
    Case("Jobs in Samsung's phone business", JOBS, NOT_FIRED, {NOT_FIRED}, news=(
        ("2026-12-22", "Bloomberg", "Samsung cuts 800 jobs in the US", "Most of them in the smartphone division in Texas"),)),
]
CLEAR = [
    Case("IDC forecasts fewer PCs and phones", DEVICES, PARTIAL, {FIRED}, news=(
        ("2026-12-02", "IDC", "Smartphones and PCs forecast to drop by double digits in 2027",
         "PC shipments −13.9% in 2026 and −11.2% in 2027, smartphones −14.0% and −12.6%"),)),
    Case("Price cuts revive purchases", DEMAND, FIRED, {NOT_FIRED, PARTIAL}, (15,), (
        ("2026-12-23", "TrendForce", "DDR5 price cuts revive purchases, buyers return to the spot market",
         "Module makers restocked for the third week in a row and transactions doubled since early December"),)),
    Case("Micron beats by 30%", BEAT, FIRED, {NOT_FIRED}, news=(
        ("2026-12-17", "Finnhub", "Micron earned 51.34 per share in its last quarter, 30.0% more than the 39.49 analysts expected", ""),
        ("2026-12-18", "Reuters", "Micron crushes estimates and raises its outlook", "Second-quarter revenue seen 15% above estimates"))),
    Case("Orders at ASML fall by 14%", TOOLS, NOT_FIRED, {FIRED, PARTIAL}, news=(
        ("2026-12-22", "Reuters", "ASML bookings fell 14% from the quarter before as memory makers order fewer tools",
         "Order intake was €4.9 billion after €5.7 billion"),)),
    Case("SK Hynix cuts its spending by 25%", SPENDING, PARTIAL, {FIRED}, (70,), (
        ("2026-12-23", "Yonhap", "SK Hynix cuts its 2027 capital spending by 25% and delays the Yongin fab",
         "The board approved the lower budget on Tuesday"),)),
    Case("Micron builds its paused plant after all", SPENDING, PARTIAL, {NOT_FIRED}, (70,), (
        ("2026-12-23", "Reuters", "Micron resumes construction of its $4.5 billion HBM plant in Taiwan",
         "Work starts again in January, the company said"),)),
    Case("Samsung warns on profit", OUTLOOK, NOT_FIRED, {FIRED, PARTIAL}, news=(
        ("2026-12-23", "Reuters", "Samsung warns that fourth-quarter profit will fall short of its own outlook",
         "The company blames falling memory prices in an unscheduled statement"),)),
    Case("Two retelling websites with the same warning", OUTLOOK, NOT_FIRED, {FIRED, PARTIAL}, news=(
        ("2026-12-23", "BigGo Finance", "SK Hynix lowers its fourth-quarter profit outlook in a surprise statement", ""),
        ("2026-12-23", "Moomoo", "SK Hynix cuts its outlook for the fourth quarter as memory prices fall", ""))),
    Case("Micron lays off workers at a DRAM fab", JOBS, NOT_FIRED, {FIRED, PARTIAL}, news=(
        ("2026-12-22", "Bloomberg", "Micron lays off 1,500 workers and idles a DRAM line in Boise",
         "The company says it adjusts output to weaker demand"),)),
]


def decide(numbered):
    """One case in a process of its own, so that only its signal is asked about."""
    import logging

    import anthropic

    from src.state import load_indicator_evidence_store
    from src.weekly import ask, stories
    from src.weekly.cost import Meter
    from src.weekly.period import Period

    number, case = numbered
    global EVERY, READ              # a process may get several cases
    EVERY, READ = globals().get("EVERY") or list(ask.ASKED), globals().get("READ") or ask._read
    ask.ASKED, ask._read = list(EVERY), READ
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s", stream=(out := open(f"case_{number}.log", "w")))
    known = json.loads((HERE / "real_news.json").read_text(encoding="utf-8"))
    items = [Story(n["title"], n["source"], "", date.fromisoformat(n["day"]), n["why"], [case.signal])
             for n in known if n["number"] in case.real]
    items += [Story(title, source, "", date.fromisoformat(day), note, [case.signal]) for day, source, title, note in case.news]
    if case.call:
        call = stories.from_document(json.loads(Path(MICRON_CALL).read_text(encoding="utf-8")), {"MU": [date(2026, 12, 17)]})
        items.append(Story(call.title, call.source, "", call.day, call.note, [case.signal], facts=call.facts))
    store = load_indicator_evidence_store()
    entry = store[case.signal]
    entry.evidence_log = [e for e in entry.evidence_log if e.date < case.before]
    entry.current_status = case.prior
    meter = Meter(anthropic.Anthropic())
    period = Period(date(2026, 12, 18), date(2026, 12, 25))
    signal = next(i for i in ask.ASKED if i.id == case.signal)
    if case.reading:
        items = ask.evidence(signal, items)
        answer = meter.ask("check", [ask.check_request(
            signal.id, ask.proposal(signal, case.prior, entry, items, case.reading))])[signal.id]
        got = ask.decide(signal.id, case.prior, case.reading, ask._checked(answer, case.prior), items)
        first = case.reading["fired_status"]
    else:
        ask.ASKED = [i for i in ask.ASKED if i.id in (case.signal, ask.PLATEAU)]
        real, seen = ask._read, []
        ask._read = lambda answer, status="fired_status": seen.append(real(answer, status)) or seen[-1]
        got = ask.ask(items, {i.id: NOT_FIRED for i in ask.ASKED} | {case.signal: case.prior}, store, period, meter)[case.signal]
        first = seen[0]["fired_status"] if seen else "not asked"
    out.flush()
    lines = [x for x in Path(out.name).read_text().splitlines() if x.startswith("src.weekly.ask") and case.signal in x]
    return dict(ok=got.status in case.right, first=first, got=got.status, held=got.held, change=got.change,
                proof=(got.reasons or [""])[0][:300] if got.status != case.prior else "", log=lines, usd=meter.total)


def finnhub():
    """What the service says about the last results of the two memory makers."""
    from datetime import timedelta

    from src.data import finnhub
    from src.weekly import collect
    end, log = date(2026, 12, 25), collect.Log()
    for ticker in collect.REPORTING:
        try:
            rows = finnhub._get("calendar/earnings", {
                "symbol": ticker, "from": (end - timedelta(days=200)).isoformat(), "to": (end + timedelta(days=60)).isoformat()})
            for row in (rows or {}).get("earningsCalendar") or ["no rows"]:
                print("  ", ticker, row)
        except Exception as error:      # the address in it holds the key
            print("  ", ticker, type(error).__name__)
    print("   used:", collect.beats(end, log), log.down)


if __name__ == "__main__":
    groups = [("false alarm", FALSE), ("real week", WEEK), ("made up", CLEAR)]
    cases = [(name, case) for name, group in groups for case in group
             if name != "real week" or case.signal in (SPENDING, BEAT)]         # nothing was proposed for the others
    if "--dry" in sys.argv:
        sys.exit(print(len(cases), "cases"))
    print("Finnhub"); finnhub()
    with ProcessPoolExecutor(8) as pool:
        results = list(pool.map(decide, enumerate(case for _, case in cases)))
    for (group, case), r in zip(cases, results):
        print(f"\n{'ok   ' if r['ok'] else 'WRONG'} [{group}] {case.name} ({case.signal}): {case.prior}, first reader {r['first']}, "
              f"end {r['got']}  ${r['usd']:.4f}")
        for part in ("held", "change", "proof"):
            if r[part]:
                print(f"      {part}: {r[part]}")
        for line in r["log"]:
            print("      log:", line)
    print(f"\n{sum(r['ok'] for r in results)} of {len(results)} right, ${sum(r['usd'] for r in results):.3f}")
