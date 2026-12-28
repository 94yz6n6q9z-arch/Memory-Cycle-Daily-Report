"""Saves reports as JSON and reads them back.

One file per report in state/weekly/, the latest nine are kept. It has three
parts: the report, its sentences, and what the next run has to know. The next
report compares itself with the file of the last one that was sent, so there is
no second record of "how things stood last time" that could disagree with it.
"""
from __future__ import annotations

import dataclasses
import json
import types
import typing
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from src.weekly.model import Carry, Report
from src.weekly.records import FOLDER
from src.weekly.words import Words

KEEP = 9


def dump(thing: Any) -> str:
    def plain(value):
        if dataclasses.is_dataclass(value):
            return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, dict):
            return {str(k): plain(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [plain(v) for v in value]
        return value.item() if hasattr(value, "item") else value
    return json.dumps(plain(thing), ensure_ascii=False, indent=1)


def build(kind: Any, value: Any) -> Any:
    """`value` from JSON as the type `kind`, for the types the model uses."""
    if value is None or kind is Any:
        return value
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin in (typing.Union, types.UnionType):
        return build(next(a for a in args if a is not type(None)), value)
    if origin is list:
        return [build(args[0], v) for v in value]
    if origin is tuple:
        return tuple(build(a, v) for a, v in zip(args, value))
    if origin is dict:
        return {k: build(args[1], v) for k, v in value.items()}
    if dataclasses.is_dataclass(kind):
        types_of = typing.get_type_hints(kind)
        return kind(**{k: build(types_of[k], v) for k, v in value.items() if k in types_of})
    if kind in (date, datetime):
        return kind.fromisoformat(value)
    if kind is dict:            # big_days: name, day, pct
        return {k: date.fromisoformat(v) if k == "day" else v for k, v in value.items()}
    return kind(value) if kind in (int, float, str, bool) else value


def path_of(key: str, folder: Path = FOLDER) -> Path:
    return folder / f"report_{key}.json"


def save(report: Report, words: Words, carry: Carry, folder: Path = FOLDER) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = path_of(report.period.key, folder)
    path.write_text(f'{{"report": {dump(report)},\n"words": {dump(words)},\n"carry": {dump(carry)}}}\n',
                    encoding="utf-8")
    for old in reports(folder)[:-KEEP]:
        old.unlink()
    return path


def load(path: Path) -> tuple[Report, Words, Carry]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return build(Report, raw["report"]), build(Words, raw["words"]), build(Carry, raw["carry"])


def reports(folder: Path = FOLDER) -> list[Path]:
    """Saved reports, oldest first."""
    return sorted(folder.glob("report_*.json"))
