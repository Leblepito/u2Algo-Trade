#!/usr/bin/env python3
"""Parity of the recipe engine with the committed legacy 10-coin reports (Plan A, Task 5, Step 2).

Runs the four ported recipes through ``run_symbol`` (``costs=flat``, ``fill_rule=touch``) on the legacy CSV kline cache
(``load_legacy``) with the exact frames the legacy ``main()`` functions read on the report day, keeps trades with
``open_t >= LEGACY_START`` (as ``main()`` does) and compares pooled n / avg R / net avg R with the committed reports
(efloud-bot ``docs/superpowers/reports/2026-11-08-ict-sweep-eval.md`` and ``2026-11-08-pin-sweep-fvg-eval.md``).
Tolerance: n exact, avg R and net avg R within ``AVG_TOL``. Per-coin n / avg R are printed against the reports' per-coin
tables; ``--legacy`` also re-runs the vendored legacy evaluators (``scripts/make_golden.run_legacy``) on the same frames
and compares every trade (all trades, before the open-time filter).

Legacy ``main()`` window: ``end`` = the report day's UTC midnight (2026-11-08, also the end of every cache file name),
``start = end - 12 * 30 days`` = 2025-11-13. Fetch starts per interval (days before ``start``): ict_sweep_eval 15m 10,
1d 200, structure TF (4h / 1h) 60; ict_pin_fvg_eval 1h 60, 15m 10, 5m 10.

usage: python scripts/parity_legacy.py [--cache C:/tmp/ict_cache] [--symbols CSV] [--recipes CSV] [--legacy]
                                       [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

from u2algo.data.legacy_csv import load_legacy
from u2algo.engine.core import RunConfig, run_symbol
from u2algo.engine.metrics import summarize
from u2algo.recipe import load_recipe
from u2algo.research.ledger import json_safe

ROOT = Path(__file__).resolve().parents[1]
DAY = 86_400_000
LEGACY_END = 1794096000000          # 2026-11-08 00:00 UTC
LEGACY_START = LEGACY_END - 360 * DAY   # 1762992000000 = 2025-11-13
AVG_TOL = 0.005
SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "DOGEUSDT", "SOLUSDT", "BNBUSDT", "TRXUSDT", "LINKUSDT", "BCHUSDT",
           "ADAUSDT")
RECIPES = ("wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce")
ENTRY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
WARMUP_DAYS = {"wick_4h": {"15m": 10, "4h": 60, "1d": 200}, "sweep_1h": {"15m": 10, "1h": 60, "1d": 200},
               "pin_fvg_touch": {"1h": 60, "15m": 10, "5m": 10}, "pin_fvg_ce": {"1h": 60, "15m": 10, "5m": 10}}

# Committed reports: pooled (n, avg R, net avg R) and per coin (n, avg R; None when the coin had no trades).
REPORTED = {"wick_4h": (70, 0.130, -0.089), "sweep_1h": (256, 0.069, -0.094),
            "pin_fvg_touch": (27, -0.166, -0.319), "pin_fvg_ce": (35, -0.029, -0.203)}
REPORTED_PER_COIN = {
    "wick_4h": {"BTCUSDT": (4, 1.014), "ETHUSDT": (8, 0.882), "XRPUSDT": (7, 0.595), "DOGEUSDT": (6, 0.257),
                "SOLUSDT": (12, -0.183), "BNBUSDT": (9, 0.253), "TRXUSDT": (5, -1.000), "LINKUSDT": (7, -0.233),
                "BCHUSDT": (6, 0.124), "ADAUSDT": (6, -0.325)},
    "sweep_1h": {"BTCUSDT": (30, -0.350), "ETHUSDT": (27, 0.171), "XRPUSDT": (17, -0.201), "DOGEUSDT": (26, 0.114),
                 "SOLUSDT": (33, 0.029), "BNBUSDT": (21, 0.418), "TRXUSDT": (19, 0.693), "LINKUSDT": (29, 0.564),
                 "BCHUSDT": (33, -0.162), "ADAUSDT": (21, -0.465)},
    "pin_fvg_touch": {"BTCUSDT": (2, -1.000), "ETHUSDT": (2, 0.863), "XRPUSDT": (3, 1.401), "DOGEUSDT": (3, -1.000),
                      "SOLUSDT": (4, -1.000), "BNBUSDT": (3, -0.222), "TRXUSDT": (1, -1.000), "LINKUSDT": (7, -0.170),
                      "BCHUSDT": (0, None), "ADAUSDT": (2, 0.723)},
    "pin_fvg_ce": {"BTCUSDT": (2, -1.000), "ETHUSDT": (4, -0.038), "XRPUSDT": (3, 1.567), "DOGEUSDT": (3, -1.000),
                   "SOLUSDT": (5, -1.000), "BNBUSDT": (5, -0.398), "TRXUSDT": (1, -1.000), "LINKUSDT": (9, 0.401),
                   "BCHUSDT": (0, None), "ADAUSDT": (3, 1.278)},
}


def legacy_bounds(recipe: str) -> dict[str, tuple[int, int]]:
    """interval -> ``[start, end)`` the legacy ``main()`` fetched for ``recipe``."""
    return {iv: (LEGACY_START - days * DAY, LEGACY_END) for iv, days in WARMUP_DAYS[recipe].items()}


def legacy_frames(cache: Path, recipe: str, symbol: str) -> dict[str, pd.DataFrame]:
    return {iv: load_legacy(cache, symbol, iv, lo, hi) for iv, (lo, hi) in legacy_bounds(recipe).items()}


def engine_trades(recipe: str, symbol: str, frames: dict[str, pd.DataFrame]) -> list:
    rec = load_recipe(ROOT / "recipes" / f"{recipe}.yaml")
    return run_symbol(rec, RunConfig(ENTRY_TF[recipe], costs="flat", fill_rule="touch"), frames, symbol).trades


def as_golden(t) -> dict:
    """An engine ``Trade`` in the golden-fixture trade format of ``scripts/make_golden.run_legacy``."""
    return {"open_t": t.open_t, "dir": t.dir, "entry": t.entry, "sl": t.sl, "tp1": t.tp1,
            "tp2": None if math.isnan(t.tp2) else t.tp2, "r": t.r, "why": t.why, "close_i_t": t.close_t}


def legacy_trades(recipe: str, symbol: str, frames: dict[str, pd.DataFrame]) -> list[dict]:
    """The vendored legacy evaluator's trades on ``frames`` (via ``make_golden.run_legacy``, no open-time filter)."""
    from scripts import make_golden          # imported lazily: only ``--legacy`` needs it
    with tempfile.TemporaryDirectory(prefix="u2algo-parity-") as tmp:
        for iv, df in frames.items():
            df.to_parquet(Path(tmp) / f"{symbol}_{iv}.parquet")
        make_golden._pin_prepared.cache_clear()
        return make_golden.run_legacy(recipe, symbol, Path(tmp))["trades"]


def check(s: dict, reported: tuple) -> tuple[bool, list[str]]:
    """Pooled engine summary vs the report: n exact, avg R and net avg R within ``AVG_TOL``."""
    n, avg, net = reported
    bad = []
    if s["n"] != n:
        bad.append(f"n {s['n']} != {n}")
    for key, want in (("avg_r", avg), ("net_avg_r", net)):
        got = s[key]
        if math.isnan(got) or abs(got - want) > AVG_TOL:
            bad.append(f"{key} {got:+.4f} vs {want:+.3f} (tol {AVG_TOL})")
    return not bad, bad


def _r(x) -> str:
    return "  n/a " if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:+.3f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cache", type=Path, default=Path("C:/tmp/ict_cache"))
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--recipes", default=",".join(RECIPES))
    ap.add_argument("--legacy", action="store_true", help="also re-run the legacy evaluators and compare every trade")
    ap.add_argument("--out", type=Path, help="write the parity result JSON here")
    args = ap.parse_args(argv)
    symbols, recipes = args.symbols.split(","), args.recipes.split(",")
    pooled = {r: [] for r in recipes}
    per_coin: dict = {r: {} for r in recipes}
    t0 = time.monotonic()
    for sym in symbols:
        for recipe in recipes:
            ts = time.monotonic()
            frames = legacy_frames(args.cache, recipe, sym)
            trades = engine_trades(recipe, sym, frames)
            kept = [t for t in trades if t.open_t >= LEGACY_START]
            pooled[recipe] += kept
            s = summarize(kept, "flat")
            rep = REPORTED_PER_COIN.get(recipe, {}).get(sym)
            row = {"engine": {k: s[k] for k in ("n", "avg_r", "net_avg_r")},
                   "reported": None if rep is None else {"n": rep[0], "avg_r": rep[1]},
                   "bars": {iv: len(df) for iv, df in frames.items()}}
            line = (f"{sym:9s} {recipe:14s} engine n {s['n']:3d} avg {_r(s['avg_r'])} net {_r(s['net_avg_r'])}"
                    + ("" if rep is None else f" | report n {rep[0]:3d} avg {_r(rep[1])}"))
            if args.legacy:
                want = legacy_trades(recipe, sym, frames)
                row["legacy_equal"] = [as_golden(t) for t in trades] == want
                row["legacy_n"] = sum(1 for d in want if d["open_t"] >= LEGACY_START)
                line += f" | legacy n {row['legacy_n']:3d} trades_equal={row['legacy_equal']}"
            per_coin[recipe][sym] = row
            print(f"{line}  ({time.monotonic() - ts:.0f}s)", flush=True)
    result = {"window": {"start": LEGACY_START, "end": LEGACY_END}, "costs": "flat", "fill_rule": "touch",
              "symbols": symbols, "pooled": {}, "per_coin": per_coin, "wall_s": round(time.monotonic() - t0, 1)}
    ok_all = True
    print("\n| Recipe | Entry TF | Engine n | Engine avg R | Engine net avg R | Report n | Report avg R | "
          "Report net avg R | Result |\n|---|---|---|---|---|---|---|---|---|")
    for recipe in recipes:
        s = summarize(pooled[recipe], "flat")
        rep = REPORTED[recipe]
        ok, bad = check(s, rep) if set(symbols) == set(SYMBOLS) else (None, ["partial symbol set: not compared"])
        ok_all = ok_all and bool(ok)
        result["pooled"][recipe] = {"engine": {k: s[k] for k in ("n", "wins", "avg_r", "net_avg_r")},
                                    "reported": {"n": rep[0], "avg_r": rep[1], "net_avg_r": rep[2]},
                                    "pass": ok, "problems": bad}
        verdict = "PASS" if ok else ("n/a" if ok is None else "FAIL: " + "; ".join(bad))
        print(f"| {recipe} | {ENTRY_TF[recipe]} | {s['n']} | {_r(s['avg_r'])} | {_r(s['net_avg_r'])} | {rep[0]} | "
              f"{rep[1]:+.3f} | {rep[2]:+.3f} | {verdict} |")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(json_safe(result), indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(f"\nwall time {result['wall_s']:.0f} s")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
