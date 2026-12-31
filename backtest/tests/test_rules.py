"""Rule-replay tests: constructed price paths must reproduce the exact
behaviors agreed in the rulebook discussion (NVDA-2022 style double stop,
trim-once, gap precedence, fast-lane guards). Run: python tests/test_rules.py
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config  # noqa: E402
from engine.simulator import run_backtest  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok  " if cond else "  FAIL") + f" {name} {detail}")


def build(paths: dict, qqq_path, start="2018-01-02"):
    n = len(next(iter(paths.values())))
    dates = pd.bdate_range(start, periods=n)
    w = pd.DataFrame({k: np.asarray(v, float) for k, v in paths.items()},
                     index=dates)
    qqq = pd.Series(np.asarray(qqq_path, float), index=dates)
    return w, qqq


def stub_scores(w, held, dates_every=21, rev_z=1.0, qua_z=1.0):
    """Monthly panels marking `held` as entry-band candidates."""
    out = {}
    idx = w.index
    for i in range(50, len(idx), dates_every):
        d = idx[i]
        df = pd.DataFrame(index=w.columns)
        df.index.name = "symbol"
        df["sector"] = "Technology"
        df["ann_vol"] = 0.3
        df["eligible"] = True
        df["screen_ok"] = True
        df["rank_pct"] = [0.01 if t in held else 0.5 for t in w.columns]
        df["score"] = [1.0 if t in held else 0.0 for t in w.columns]
        df["revisions_z"] = rev_z
        df["quality_z"] = qua_z
        df["momentum_z"] = 1.0
        out[d] = df
    return out


def flat(n, lvl=100.0):
    return np.full(n, lvl)


def seg(*parts):
    return np.concatenate(parts)


cfg0 = dict(tax_enabled=False, gate_enabled=False)

# ------------------------------------------------------------------ T1
print("T1: Rule 1 absolute exit at -35% from anchor (daily)")
n = 400
up = np.linspace(100, 160, 120)                       # entry ~100, runs to 160
down = np.linspace(160, 88, 60)                       # -45% from anchor
path = seg(up, down, flat(n - 180, 88))
qqq_path = seg(np.linspace(100, 110, 120), np.linspace(110, 72, 60),
               flat(n - 180, 72))        # QQQ -35% too: market event
w, qqq = build({"AAA": path, "PAD": flat(n)}, qqq_path)
cfg = Config(**cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t1")
ex = res["trades"].query("symbol=='AAA' and side=='sell'")
check("exit happened", len(ex) == 1)
if len(ex):
    px = ex.iloc[0]["px"]
    check("exit via rule1 near -35% level", ex.iloc[0]["reason"] == "rule1_abs"
          and 0.60 * 160 <= px <= 0.66 * 160, f"px={px:.1f} reason={ex.iloc[0]['reason']}")

# ------------------------------------------------------------------ T2
print("T2: rider trims HALF once at -25%, not repeatedly (weight gate + disarm)")
n = 600
up = np.linspace(100, 500, 300)          # fill ~134 -> +270% = rider
dip = np.linspace(500, 368, 40)          # -26.4% from anchor
rec = np.linspace(368, 560, 100)         # recovers to new high (re-arms)
path = seg(up, dip, rec, flat(n - 440, 560))
w, qqq = build({"AAA": path, "PAD": flat(n)}, flat(n, 100))
cfg = Config(entry_weight=0.30, entry_cap=0.30, **cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t2")
tr = res["trades"].query("symbol=='AAA'")
trims = tr.query("reason=='trim'")
check("exactly one trim", len(trims) == 1, f"n={len(trims)}")
check("no full exit", len(tr.query("side=='sell' and reason!='trim'")) == 0)
check("still holding", "AAA" in res["positions"])

# ------------------------------------------------------------------ T3
print("T3: gap-down through both thresholds -> EXIT, no trim")
n = 400
up = np.linspace(100, 300, 300)
gap = flat(99, 140)                                    # one-day -53%
path = seg(up, gap, flat(1, 140))
w, qqq = build({"AAA": path, "PAD": flat(n)}, flat(n, 100))
cfg = Config(**cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t3")
tr = res["trades"].query("symbol=='AAA' and side=='sell'")
check("single sale", len(tr) == 1)
check("reason is rule1 (exit beats trim)", len(tr) and tr.iloc[0]["reason"] == "rule1_abs")

# ------------------------------------------------------------------ T4
print("T4: fast lane — reclaim 3 closes within 45d, pillars ok -> re-entry;"
      " blocked when QQQ under its 200DMA")
n = 500
up = np.linspace(100, 200, 250)
crash = np.linspace(200, 128, 15)                     # -36%
reclaim = np.linspace(132, 170, 60)                   # back above trigger 130
path = seg(up, crash, reclaim, flat(n - 325, 170))
qqq_up = flat(n, 100)                                 # QQQ flat (>=200DMA)
w, qqq = build({"AAA": path, "PAD": flat(n)}, qqq_up)
cfg = Config(**cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t4a")
tr = res["trades"].query("symbol=='AAA'")
fl = tr.query("reason=='fastlane'")
check("rule exit then fastlane re-entry", len(fl) == 1,
      f"reasons={tr['reason'].tolist()}")

qqq_dn = np.linspace(140, 80, n)                      # QQQ in downtrend
w, qqq = build({"AAA": path, "PAD": flat(n)}, qqq_dn)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t4b")
fl = res["trades"].query("symbol=='AAA' and reason=='fastlane'")
check("fastlane blocked in broken market", len(fl) == 0, f"n={len(fl)}")

w, qqq = build({"AAA": path, "PAD": flat(n)}, qqq_up)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"], rev_z=-1.0), cfg, label="t4c")
fl = res["trades"].query("symbol=='AAA' and reason=='fastlane'")
check("fastlane blocked when pillars rot", len(fl) == 0, f"n={len(fl)}")

# ------------------------------------------------------------------ T5
print("T5: Rule 2 rot exit — stock -32% alone while QQQ at highs (Friday)")
n = 400
up = np.linspace(100, 200, 200)
slide = np.linspace(200, 134, 120)                    # -33%, slow bleed
path = seg(up, slide, flat(n - 320, 134))
w, qqq = build({"AAA": path, "PAD": flat(n)}, flat(n, 100))
cfg = Config(**cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t5")
tr = res["trades"].query("symbol=='AAA' and side=='sell'")
check("exits via rule2 before rule1", len(tr) == 1
      and tr.iloc[0]["reason"] == "rule2_rot",
      f"reason={tr.iloc[0]['reason'] if len(tr) else None}")

# ------------------------------------------------------------------ T6
print("T6: Rule 3 alpha stop — flat stock, QQQ +35% (initial phase, Friday)")
n = 400
w, qqq = build({"AAA": seg(np.linspace(100, 97, n))}, np.linspace(100, 140, n))
cfg = Config(**cfg0)
res = run_backtest(w, qqq, stub_scores(w, ["AAA"]), cfg, label="t6")
tr = res["trades"].query("symbol=='AAA' and side=='sell'")
check("alpha stop fires", len(tr) == 1 and tr.iloc[0]["reason"] == "rule3_alpha",
      f"got={tr['reason'].tolist()}")

print(f"\n{len(PASS)} passed, {len(FAIL)} failed"
      + (f" -> {FAIL}" if FAIL else ""))
sys.exit(1 if FAIL else 0)
