"""v3.47.2 — keeps a copy of what one run saw and answered.

Used by the silent test of the leaner news steps (src/news_shadow.py). It does
nothing unless NEWS_SHADOW_DIR is set. It never raises and never changes what
it is given, so the report comes out the same with and without it.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

ENV_DIR = "NEWS_SHADOW_DIR"
FILE_NAME = "run.jsonl"


def record(kind: str, build: Callable[[], dict]) -> None:
    """Append one record. `build` only runs when recording is switched on."""
    folder = os.environ.get(ENV_DIR)
    if not folder:
        return
    try:
        row = {"kind": kind, "at": datetime.now(timezone.utc).isoformat(), **build()}
        line = json.dumps(row, default=str)
        path = Path(folder)
        path.mkdir(parents=True, exist_ok=True)
        with open(path / FILE_NAME, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception as e:
        logger.warning(f"[recorder] '{kind}' not recorded (report unaffected): {e}")


def usage_of(response: Any) -> dict:
    """What one AI answer consumed, as reported by the service itself."""
    usage = getattr(response, "usage", None)
    counts = {name: getattr(usage, name, None) or 0 for name in (
        "input_tokens", "output_tokens",
        "cache_creation_input_tokens", "cache_read_input_tokens")}
    return {**counts,
            "half_price": getattr(usage, "service_tier", None) == "batch",
            "stop_reason": getattr(response, "stop_reason", None)}
