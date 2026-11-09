#!/usr/bin/env python3
"""Freeze the vendored legacy evaluators into golden trade fixtures (Plan A, Task 2).

1. Reads OHLC slices of SOLUSDT / XRPUSDT from the legacy efloud-bot CSV kline cache (``load_legacy`` with the slice
   bounds; SOLUSDT holds two fetch ranges per interval there, only the long one covers these slices) and writes them to
   ``tests/data/{SYMBOL}_{interval}.parquet``.
2. Runs the exact legacy calls (``run_legacy``) on those parquet slices — no open-time filter, all trades — and writes
   ``tests/golden/{recipe}__{SYMBOL}.json`` (sorted keys, floats as Python repr via ``json``, ``tp2`` null when NaN,
   ``close_i_t`` = open time of the closing bar). ``tests/test_golden_fixtures.py`` re-runs ``run_legacy`` on
   ``tests/data`` and compares with the stored JSON.

Final slice bounds (UTC, ``[start, end)``) — the plan's first bounds; no widening was needed because every recipe has
trades on at least one symbol (SOLUSDT / XRPUSDT: wick_4h 2 / 0, sweep_1h 15 / 7, pin_fvg_touch 1 / 2, pin_fvg_ce 2 / 2):
  5m / 15m  2026-03-01 -> 2026-07-01
  1h / 4h   2026-01-01 -> 2026-07-01
  1d        2025-06-01 -> 2026-07-01

usage: python scripts/make_golden.py --cache C:/tmp/ict_cache
"""
from __future__ import annotations

import argparse
import functools
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from u2algo.data.legacy_csv import load_legacy
from u2algo.legacy import ict_pin_fvg_eval as pe
from u2algo.legacy import ict_sweep_eval as ev

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "tests" / "data"
GOLDEN_DIR = ROOT / "tests" / "golden"

RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
SWEEP_RECIPES = {"wick_4h": ("wick", "4h"), "sweep_1h": ("sweep", "1h")}   # ict_sweep_eval simulate mode, struct_tf
PIN_RECIPES = {"pin_fvg_touch": "touch", "pin_fvg_ce": "ce"}               # ict_pin_fvg_eval simulate entry


def _ms(day: str) -> int:
    """UTC midnight of ``YYYY-MM-DD`` in epoch ms."""
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


SLICES = {                                     # interval -> [start_ms, end_ms)
    "5m": (_ms("2026-03-01"), _ms("2026-07-01")),
    "15m": (_ms("2026-03-01"), _ms("2026-07-01")),
    "1h": (_ms("2026-01-01"), _ms("2026-07-01")),
    "4h": (_ms("2026-01-01"), _ms("2026-07-01")),
    "1d": (_ms("2025-06-01"), _ms("2026-07-01")),
}


def _trade(p: ev.Pos, bar_t: np.ndarray) -> dict:
    return {"open_t": int(p.open_t), "dir": int(p.dir), "entry": float(p.entry), "sl": float(p.sl), "tp1": float(p.tp1),
            "tp2": None if math.isnan(p.tp2) else float(p.tp2), "r": float(p.r), "why": p.why,
            "close_i_t": int(bar_t[p.close_i])}


def _frame(data_dir: Path, symbol: str, interval: str) -> pd.DataFrame:
    return pd.read_parquet(Path(data_dir) / f"{symbol}_{interval}.parquet")


@functools.lru_cache(maxsize=len(SYMBOLS))
def _pin_prepared(symbol: str, data_dir: str) -> tuple:
    """Legacy pin ``prepare(df1h, df15, df5)`` once per symbol, shared by touch and ce as in ``ict_pin_fvg_eval.main``
    (``simulate`` only reads it). Keyed by path; ``write_slices`` clears it."""
    return pe.prepare(*(_frame(Path(data_dir), symbol, iv) for iv in ("1h", "15m", "5m")))


def run_legacy(recipe: str, symbol: str, data_dir: Path) -> dict:
    """Golden record of the legacy evaluator run for ``recipe`` on ``{data_dir}/{symbol}_{interval}.parquet``."""
    def frame(interval: str) -> pd.DataFrame:
        return _frame(data_dir, symbol, interval)

    if recipe in SWEEP_RECIPES:                  # ict_sweep_eval.main, one variant, without its open_t >= start filter
        mode, struct_tf = SWEEP_RECIPES[recipe]
        df15, d1, dfh = frame("15m"), frame("1d"), frame(struct_tf)
        chart = ev.build_chart(df15)
        day = np.searchsorted(d1.index.to_numpy(dtype=np.int64), chart.t, side="right") - 1
        bias = np.where(day >= 0, ev.swing_trend(d1, ev.Params().bias_len)[np.clip(day, 0, None)], 0)
        prm = ev.Params(struct_tf=struct_tf)
        tf_ms = ev.TF_MS[prm.struct_tf]
        sweeps, levels = ev.htf_sweeps(dfh, prm.swing_len, tf_ms)
        wicks = ev.htf_wicks(dfh, prm.swing_len, tf_ms, prm.wick_wait, prm.body_max, prm.wick_mult, prm.wick_min)
        trades, funnel = ev.simulate(chart, mode, prm, sweeps, levels, wicks, bias)
        entry_tf, bar_t = "15m", chart.t
    elif recipe in PIN_RECIPES:                  # ict_pin_fvg_eval.main: setup funnel + simulate funnel
        b5, obs15, t15, setups, setup_funnel = _pin_prepared(symbol, str(Path(data_dir).resolve()))
        trades, sim_funnel = pe.simulate(b5, setups, obs15, t15, PIN_RECIPES[recipe])
        funnel = Counter()
        funnel.update(setup_funnel)
        funnel.update(sim_funnel)
        entry_tf, bar_t = "5m", b5.t
    else:
        raise ValueError(f"unknown recipe {recipe!r}; expected one of {RECIPES}")
    return {"recipe": recipe, "symbol": symbol, "entry_tf": entry_tf, "trades": [_trade(p, bar_t) for p in trades],
            "funnel": {k: int(v) for k, v in sorted(funnel.items())}}


def write_slices(cache: Path, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for symbol in SYMBOLS:
        for interval, (start, end) in SLICES.items():
            df = load_legacy(cache, symbol, interval, start, end)
            df.to_parquet(data_dir / f"{symbol}_{interval}.parquet")
            print(f"{symbol:8s} {interval:4s} {len(df):6d} bars", flush=True)
    _pin_prepared.cache_clear()                  # the memo is keyed by path; the files just changed


def write_golden(data_dir: Path, golden_dir: Path) -> dict:
    """Writes every golden JSON; returns {recipe: {symbol: trade count}}."""
    golden_dir.mkdir(parents=True, exist_ok=True)
    counts: dict = {}
    for recipe in RECIPES:
        for symbol in SYMBOLS:
            rec = run_legacy(recipe, symbol, data_dir)
            text = json.dumps(rec, sort_keys=True, indent=1, allow_nan=False) + "\n"
            (golden_dir / f"{recipe}__{symbol}.json").write_text(text, encoding="utf-8", newline="\n")
            counts.setdefault(recipe, {})[symbol] = len(rec["trades"])
            print(f"{recipe:14s} {symbol:8s} {len(rec['trades']):4d} trades  {rec['funnel']}", flush=True)
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, required=True, help="legacy CSV kline cache, e.g. C:/tmp/ict_cache")
    args = ap.parse_args(argv)
    write_slices(args.cache, DATA_DIR)
    counts = write_golden(DATA_DIR, GOLDEN_DIR)
    empty = [r for r, per_symbol in counts.items() if not any(per_symbol.values())]
    if empty:
        print(f"no trades on any symbol for {empty}: widen the 5m/15m slice start (plan: 2025-12-01) and re-run")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
