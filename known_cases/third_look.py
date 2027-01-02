"""Temporary, on this branch only: does the third look find what is wrong, and does it leave alone what is right?

Asks the real AI, sends no email and saves nothing. Each sentence is asked about twice, with the small and the large model.
"""
import json
import logging
import re
from datetime import date
from pathlib import Path

import anthropic

from src.config import HAIKU_MODEL, SONNET_MODEL
from src.weekly import proof, seen
from src.weekly.cost import Meter, text_of
from src.weekly.model import News
from src.weekly.words import Said, plain

HERE = Path(__file__).parent
CONTRACT = ["DDR5 contract price of December: $46.00, −9.8% in a month, −4.2% in three, the first fall after at least 13 monthly rises"]
MODELS = {"small": HAIKU_MODEL, "large": SONNET_MODEL}


def main():
    logging.basicConfig(level=logging.WARNING)
    seen.FILE = HERE / "seen.tsv"
    cases, headlines = json.loads((HERE / "cases.json").read_text(encoding="utf-8")), seen.recent(date(2027, 1, 1))
    asked, lines = [], {}
    for case in cases:
        news = [News(n, i["title"], i["source"], i["url"], date.fromisoformat(i["day"]), own=i["own"]) for n, i in enumerate(case["items"], 1)]
        said = Said(case["text"], [n.number for n in news])
        given, titles = proof.sources(said, news, CONTRACT if case["id"] == "nine" else ()), {plain(n.title) for n in news}
        others = [f"{day} | {words}" for day, words in seen.about(said.text, headlines) if words not in titles]
        lines[case["id"]] = given + others
        asked += [{"custom_id": f"{case['id']}-{name}", "params": proof.request(said, given, others, model)} for name, model in MODELS.items()]
    meters = {name: Meter(anthropic.Anthropic(), 0.40) for name in MODELS}
    answers = {}
    for name, meter in meters.items():
        answers |= meter.ask(name, [q for q in asked if q["custom_id"].endswith(name)])
    right = dict.fromkeys(MODELS, 0)
    for case in cases:
        for name in MODELS:
            answer = text_of(answers[f"{case['id']}-{name}"])
            new = proof.settled(case["text"], answer, lines[case["id"]])
            good = not (case["gone"] and re.search(case["gone"], new)) and bool(re.search(case["kept"], new)) if case["wrong"] else new == case["text"]
            near = not case["wrong"] and not good and bool(re.search(case["kept"], new))
            right[name] += good
            print(f"{'good' if good else 'NEAR' if near else 'BAD '} | {name} | {'wrong' if case['wrong'] else 'right'} | {case['id']} | {case['text']}\n       → {new or '(nothing)'}")
            if not good:
                print(f"       {answer[:1500]}")
            whole = plain(" ".join(lines[case["id"]]))
            for s in json.loads(answer).get("statements", []):
                if s["verdict"] == "said" and plain(s["proof"]) not in whole:
                    print(f"       no literal proof: {s}")
                if s["verdict"] == "said" and s["source_who"] and not set(plain(s["who"]).split()) & set(plain(s["source_who"]).split()):
                    print(f"       other subject: {s}")
    print("RIGHT", right, "of", len(cases), "| cost", {name: round(m.total, 4) for name, m in meters.items()})


if __name__ == "__main__":
    main()
