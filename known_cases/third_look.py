"""Temporary, on this branch only: does the third look find what is wrong, and does it leave alone what is right?

Asks the real AI, sends no email and saves nothing. First single sentences, then all texts of the thirteenth preview as they
were before the third look.
"""
import json
import logging
import re
from datetime import date
from pathlib import Path

import anthropic

from src.weekly import proof, seen, store, writer
from src.weekly.cost import Meter, text_of
from src.weekly.editor import places
from src.weekly.model import News
from src.weekly.words import Said, plain

HERE = Path(__file__).parent
CONTRACT = ["DDR5 contract price of December: $46.00, −9.8% in a month, −4.2% in three, the first fall after at least 13 monthly rises"]
# place → what must be gone, what must be there
PAGE = {"headline": ("", r"refus|not buy|too high|expensive"), "points/3": (r"easing", r"Pentagon"), "oracle": (r"hyperscaler dependence", r"Broadcom"),
        "plants": ("", r"upgrade"), "lines/t1_efficiency_shock": (r"ran at 284", r"KV|HBM4"), "lines/t1_oem_inventory": ("", r"14\.5"),
        "lines/t1_price_cuts_no_demand": ("", r"expensive|not buying|too high"), "lines/t1_spot_decline": (r"next year", r"2027"),
        "lines/t2_capex_parabolic": ("", r"68 cents.*2027"), "lines/t2_ltas_signed": (r"next year|75% of global supply", r"75%"),
        "lines/t3_contract_decline": ("", r"\$51.*\$46"), "lines/t2_hyperscaler_capex_revenue": (r"Amazon is resisting", r"financing")}


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    seen.FILE = HERE / "seen.tsv"
    headlines = seen.recent(date(2027, 1, 1))
    cases, asked, old = json.loads((HERE / "cases.json").read_text(encoding="utf-8")), {}, {}
    for case in cases:
        news = [News(n, i["title"], i["source"], i["url"], date.fromisoformat(i["day"]), own=i["own"]) for n, i in enumerate(case["items"], 1)]
        said = Said(case["text"], [n.number for n in news])
        given, titles = proof.sources(said, news, CONTRACT if case["id"] == "nine" else ()), {plain(n.title) for n in news}
        others = [f"{day} | {proof.dated(words, int(day[:4]))}" for day, words in seen.about(said.text, headlines) if words not in titles]
        asked[f"c-{case['id']}"], old[f"c-{case['id']}"] = (proof.request(said, given, others), given + others), case["text"]
    page, words, _ = store.load(HERE / "report13.json")
    texts = places(words)
    for n, (place, question) in enumerate(proof.requests(words, page, writer.material(page, {}, "", news=False), headlines,
                                                         writer.material(page, {}, "", own=True)).items()):
        asked[f"p-{n}"], old[f"p-{n}"] = question, texts[place].text
    names = [place for place in proof.requests(words, page, writer.material(page, {}, "", news=False), headlines, "")]
    meter = Meter(anthropic.Anthropic(), 0.60)
    answers = meter.ask("proof", [{"custom_id": n, "params": q} for n, (q, _) in asked.items()])
    new = {n: proof.settled(old[n], text_of(answers[n]), asked[n][1]) for n in asked}
    print("=" * 30, "SENTENCES")
    right = 0
    for case in cases:
        got = new[f"c-{case['id']}"]
        good = not (case["gone"] and re.search(case["gone"], got)) and bool(re.search(case["kept"], got)) if case["wrong"] else got == case["text"]
        right += good
        print(f"{'good' if good else 'BAD '} | {'wrong' if case['wrong'] else 'right'} | {case['id']} | {case['text']}\n       → {got or '(nothing)'}")
        if not good:
            print(f"       {text_of(answers['c-' + case['id']])[:1500]}")
    print("SENTENCES RIGHT", right, "of", len(cases))
    print("=" * 30, "PAGE")
    for n, place in enumerate(list(proof.requests(words, page, writer.material(page, {}, "", news=False), headlines, writer.material(page, {}, "", own=True)))):
        was, got = old[f"p-{n}"], new[f"p-{n}"]
        key = "oracle" if was.startswith("Oracle") else "plants" if "China plants" in was else place
        if key in PAGE:
            gone, kept = PAGE[key]
            good = not (gone and re.search(gone, got)) and bool(re.search(kept, got))
        else:
            good = got == was
        print(f"{'good' if good else 'LOOK'} | {place} | {was}" + (f"\n       → {got or '(nothing)'}" if got != was else ""))
        if got != was or not good:
            print(f"       {text_of(answers[f'p-{n}'])[:1700]}")
    print("COST", round(meter.total, 4), "for", len(asked), "texts;", len(names), "of the page")


if __name__ == "__main__":
    main()
