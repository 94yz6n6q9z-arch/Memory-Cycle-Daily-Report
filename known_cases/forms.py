"""Does the AI service accept the forms of the weekly report? Less than a cent. Nothing is saved or sent."""
import json
from dataclasses import replace

import anthropic

from src.config import SONNET_MODEL
from src.weekly import store, writer
from src.weekly.model import FIRED, PARTIAL, Move

report = store.load("tests/weekly_samples/2026-12-25.json")[0]
news = [replace(report.news[0], number=n, signals=[s.id]) for n, s in enumerate(report.signals, 1)]
moves = [Move(s.id, FIRED, PARTIAL, report.period.end, "R", "E") for s in report.signals]
bare = [replace(s, stand="", reading="") for s in report.signals]
busy = replace(report, news=news, moves=moves, signals=bare)


def fixed_places(r):
    """The form of the third preview."""
    needed = writer.per_signal(r)
    said, text = writer.SAID, writer.TEXT
    return writer._object(headline=text, points=writer._list(said), next=said, news=writer._list(said),
                          moves=writer._object(**{i: said for i in needed["moves"]}),
                          stands=writer._object(**{i: text for i in needed["stands"]}),
                          lines=writer._object(**{i: said for i in needed["lines"]}))


client, bill = anthropic.Anthropic(), 0.0
for name, form in (("the sample of December", writer.schema(report)), ("the busiest week possible", writer.schema(busy)),
                   ("busiest week, form of the third preview", fixed_places(busy))):
    try:
        answer = client.messages.create(
            model=SONNET_MODEL, max_tokens=400, temperature=0.0,
            messages=[{"role": "user", "content": "A test of the form only. Use “x” for every text and one entry per list."}],
            output_config={"format": {"type": "json_schema", "schema": form}})
        cost = (answer.usage.input_tokens * 3 + answer.usage.output_tokens * 15) / 1e6
        bill += cost
        print(f"ACCEPTED  {name}: {len(json.dumps(form))} characters, {answer.stop_reason}, ${cost:.4f}\n"
              f"          {answer.content[0].text[:300]!r}")
    except anthropic.BadRequestError as error:
        print(f"REFUSED   {name}: {len(json.dumps(form))} characters\n          {error}")
print(f"${bill:.4f} in all; signals in the busiest week:", {k: len(v) for k, v in writer.per_signal(busy).items()})
