#!/usr/bin/env python3
"""Freeze the vendored legacy evaluators into golden trade fixtures (Plan A, Task 2).

1. Reads OHLC slices of SOLUSDT / XRPUSDT from the legacy efloud-bot CSV kline cache (``load_legacy`` with the slice
   bounds; SOLUSDT holds two fetch ranges per interval there, only the long one covers these slices) and writes them to
   ``tests/data/{SYMBOL}_{interval}.parquet``.
2. Runs the exact legacy calls (``run_legacy``) on those parquet slices — no open-time filter, all trades — and writes
   ``tests/golden/{recipe}__{SYMBOL}.json`` (sorted keys, floats as Python repr via ``json``, ``tp2`` null when NaN,
   ``close_i_t`` = open time of the closing bar). ``tests/test_golden_fixtures.py`` re-runs ``run_legacy`` on
   ``tests/data`` and compares with the stored JSON.
3. Covers lifecycle paths the real slices miss (Task 2 review, fix round 1). In the real slices every wick/sweep trade
   is a short (the 1d bias is bearish) and no trade exits BE or TP1-only. The bounds stay as they are, and two extra
   golden sets are written:
   - ``{SYMBOL}-MIRROR``: the 15m / 1h / 4h / 1d slices price-mirrored (``mirror``: p -> k - p, high/low swapped) and
     run through wick_4h / sweep_1h (``GOLDEN_CASES``). This gives long-side setups and a TP1-only exit
     (XRPUSDT-MIRROR sweep).
   - ``tests/golden/lifecycle.json``: legacy ``position_step`` on hand-made bars (``LIFECYCLE_LONG`` plus its short
     mirror). It covers SL / BE / TP1 / TP2 / MAX_HOLD in both directions, the fill bar (stop only), same-bar SL
     first, and ``move_sl_to_be`` off.
   Widening the 5m/15m start to 2025-12-01 (the plan's fallback) was tried. It adds longs but no BE or TP1-only exit,
   and it triples the pin ``prepare`` time (~15 s -> ~65 s per symbol).

Final slice bounds (UTC, ``[start, end)``) — the plan's first bounds; no widening was needed because every recipe has
trades on at least one symbol (SOLUSDT / XRPUSDT: wick_4h 2 / 0, sweep_1h 15 / 7, pin_fvg_touch 1 / 2, pin_fvg_ce 2 / 2;
-MIRROR: wick_4h 2 / 0, sweep_1h 12 / 10):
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
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "tests" / "data"
GOLDEN_DIR = ROOT / "tests" / "golden"

RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
SWEEP_RECIPES = {"wick_4h": ("wick", "4h"), "sweep_1h": ("sweep", "1h")}   # ict_sweep_eval simulate mode, struct_tf
PIN_RECIPES = {"pin_fvg_touch": "touch", "pin_fvg_ce": "ce"}               # ict_pin_fvg_eval simulate entry
MIRRORS = {"SOLUSDT-MIRROR": "SOLUSDT", "XRPUSDT-MIRROR": "XRPUSDT"}         # price-mirrored copy -> real symbol
MIRROR_INTERVALS = ("15m", "1h", "4h", "1d")                                # what the wick/sweep runs read
GOLDEN_CASES = [(r, s) for r in RECIPES for s in SYMBOLS] + [(r, m) for r in SWEEP_RECIPES for m in MIRRORS]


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


# Long lifecycle cases for legacy ``position_step``: entry 100, sl 98, tp1 103 (1.5 R), tp2 106 (3 R) or None (single
# target), tp1_close_pct 50, max hold 36 h. name -> (tp2, move_sl_to_be, bars as (hours after the fill, high, low,
# close)); bars[0] is the fill bar (stop checked only). ``lifecycle_golden`` adds each case's short mirror
# (p -> 200 - p).
_FILL = (0, 100.5, 99.6, 100.2)                 # fill bar that neither stops nor reaches TP1
_TP1 = (1, 103.5, 100.5, 103.0)                 # TP1 hit one hour later
LIFECYCLE_LONG = {
    "fill_bar_sl": (106.0, True, [(0, 100.4, 97.8, 98.2)]),
    "sl": (106.0, True, [_FILL, (1, 101.0, 97.9, 98.3)]),
    "fill_bar_takes_no_tp": (106.0, True, [(0, 104.0, 99.0, 103.0), (1, 102.0, 99.0, 101.0), (2, 100.5, 97.5, 98.0)]),
    "same_bar_sl_first": (106.0, True, [_FILL, (1, 104.0, 97.9, 100.0)]),
    "tp1_then_be": (106.0, True, [_FILL, _TP1, (2, 101.0, 99.9, 100.5)]),
    "tp1_then_sl_without_be": (106.0, False, [_FILL, _TP1, (2, 101.0, 97.5, 98.0)]),
    "tp1_only_exact_touch": (None, True, [_FILL, (1, 103.0, 100.4, 102.8)]),
    "tp1_then_tp2": (106.0, True, [_FILL, _TP1, (2, 106.5, 101.0, 106.0)]),
    "max_hold": (106.0, True, [_FILL, (12, 101.5, 99.0, 100.8), (36, 101.0, 99.5, 100.4)]),
    "tp1_then_max_hold": (106.0, True, [_FILL, _TP1, (36, 104.0, 100.5, 103.5)]),
}
LIFECYCLE_T0 = _ms("2026-03-01")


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


def run_lifecycle(case: dict) -> dict:
    """Legacy ``position_step`` over ``case["bars"]`` (``[t, high, low, close]``, bars[0] = fill bar) until it
    closes."""
    prm = ev.Params(tp1_close_pct=case["tp1_close_pct"], move_sl_to_be=case["move_sl_to_be"],
                    max_hold_hours=case["max_hold_h"])
    tp2 = math.nan if case["tp2"] is None else case["tp2"]
    p = ev.Pos(case["dir"], case["entry"], case["sl"], case["tp1"], tp2, 0, case["bars"][0][0])
    for k, (t, high, low, close) in enumerate(case["bars"]):
        if ev.position_step(p, high, low, close, t, k == 0, prm):
            return {"r": float(p.r), "why": p.why, "close_k": k}
    raise ValueError(f"lifecycle case {case['name']!r} never closes")


def lifecycle_golden() -> list:
    """``LIFECYCLE_LONG`` and its short mirror (p -> 200 - p, high/low swapped), each with the legacy outcome in
    ``want``."""
    cases = []
    for d, side in ((1, "long"), (-1, "short")):
        for name, (tp2, be, bars) in LIFECYCLE_LONG.items():
            case = {"name": f"{side}_{name}", "dir": d, "entry": 100.0, "sl": _side_px(d, 98.0),
                    "tp1": _side_px(d, 103.0), "tp2": None if tp2 is None else _side_px(d, tp2), "tp1_close_pct": 50.0,
                    "move_sl_to_be": be, "max_hold_h": 36,
                    "bars": [[LIFECYCLE_T0 + h * TF_MS["1h"], *_side_hlc(d, hi, lo, c)] for h, hi, lo, c in bars]}
            case["want"] = run_lifecycle(case)
            cases.append(case)
    return cases


def _side_px(d: int, p: float) -> float:
    """A ``LIFECYCLE_LONG`` price on side ``d``: as is for longs, mirrored (200 - p) for shorts."""
    return p if d == 1 else 200.0 - p


def _side_hlc(d: int, high: float, low: float, close: float) -> tuple:
    """A ``LIFECYCLE_LONG`` bar on side ``d``; the short mirror swaps high and low."""
    return (high, low, close) if d == 1 else (200.0 - low, 200.0 - high, 200.0 - close)


def mirror(frames: dict) -> dict:
    """Price mirror p -> k - p (high/low swapped), k = max high + min low over all ``frames``: bear legs become bull
    legs on the same price range."""
    k = max(f["high"].max() for f in frames.values()) + min(f["low"].min() for f in frames.values())
    return {iv: pd.DataFrame({"open": k - f["open"], "high": k - f["low"], "low": k - f["high"],
                              "close": k - f["close"]}, index=f.index) for iv, f in frames.items()}


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, sort_keys=True, indent=1, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def write_slices(cache: Path, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for symbol in SYMBOLS:
        for interval, (start, end) in SLICES.items():
            df = load_legacy(cache, symbol, interval, start, end)
            df.to_parquet(data_dir / f"{symbol}_{interval}.parquet")
            print(f"{symbol:8s} {interval:4s} {len(df):6d} bars", flush=True)
    for mirrored, symbol in MIRRORS.items():
        frames = mirror({iv: _frame(data_dir, symbol, iv) for iv in MIRROR_INTERVALS})
        for interval, df in frames.items():
            df.to_parquet(data_dir / f"{mirrored}_{interval}.parquet")
    _pin_prepared.cache_clear()                  # the memo is keyed by path; the files just changed


def write_golden(data_dir: Path, golden_dir: Path) -> dict:
    """Writes every golden JSON (``GOLDEN_CASES`` and ``lifecycle.json``); returns {recipe: {symbol: trade count}}."""
    golden_dir.mkdir(parents=True, exist_ok=True)
    counts: dict = {}
    for recipe, symbol in GOLDEN_CASES:
        rec = run_legacy(recipe, symbol, data_dir)
        _write_json(golden_dir / f"{recipe}__{symbol}.json", rec)
        counts.setdefault(recipe, {})[symbol] = len(rec["trades"])
        print(f"{recipe:14s} {symbol:14s} {len(rec['trades']):4d} trades  {rec['funnel']}", flush=True)
    _write_json(golden_dir / "lifecycle.json", lifecycle_golden())
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, required=True, help="legacy CSV kline cache, e.g. C:/tmp/ict_cache")
    args = ap.parse_args(argv)
    write_slices(args.cache, DATA_DIR)
    counts = write_golden(DATA_DIR, GOLDEN_DIR)
    empty = [r for r, per_symbol in counts.items() if not any(per_symbol[s] for s in SYMBOLS)]
    if empty:
        print(f"no trades on any symbol for {empty}: widen the 5m/15m slice start (plan: 2025-12-01) and re-run")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
