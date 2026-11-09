import math
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.parts.filters import bias_1d
from u2algo.parts.trigger import build_setups
from u2algo.recipe import load_recipe
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
CUTS = 40               # cut points per part-level check (cheap: no SMC analyze)


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cuts(n):
    return np.linspace(n // 10, n - 2, CUTS).astype(int)


@pytest.mark.parametrize("symbol", ["SOLUSDT", "XRPUSDT"])
def test_bias_filter_reads_only_closed_days(symbol):
    # 15m bar times over the whole 1d fixture (the 15m slice itself only sees a bearish 1d bias); cuts on every
    # bias-flip bar and mid-day after it (where a filter reading the unclosed day's row would differ), plus a grid
    d1 = pd.read_parquet(DATA / f"{symbol}_1d.parquet")
    t = np.arange(d1.index[0], d1.index[-1] + TF_MS["1d"], TF_MS["15m"], dtype=np.int64)
    full = bias_1d(d1, 25, t)
    flips = np.flatnonzero(np.diff(full)) + 1
    assert len(flips) >= 1                                       # SOLUSDT: undefined -> bear; XRPUSDT: several
    for k in sorted(k for k in {*_cuts(len(t)), *flips, *(flips + 40)} if k < len(t) - 1):
        cut = t[k] + TF_MS["15m"]
        assert (bias_1d(d1[d1.index + TF_MS["1d"] <= cut], 25, t[:k + 1]) == full[:k + 1]).all(), k


@pytest.mark.parametrize("name", sorted(LEGACY_TF))
def test_trigger_setups_do_not_depend_on_later_bars(name):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    tf = LEGACY_TF[name]
    data = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in required_intervals(rec, tf)}
    t = data[tf].index.to_numpy(dtype=np.int64)
    full, _ = build_setups(rec.trigger, tf, t, data)
    assert full
    for k in _cuts(len(t)):
        part, _ = build_setups(rec.trigger, tf, t[:k + 1], _truncate(data, int(t[k]) + TF_MS[tf]))
        # a setup whose outcome is known by bar k is the same; the truncated run may only decide an open pin
        # displacement window early as NO_15M_FVG (data end, legacy fvg_displacement) — never arm anything new
        decided = [s for s in full if s.reg_i <= k and ((s.fail_i if s.fail else s.act_i) <= k)]
        assert all(s in part for s in decided), k
        assert all(s in full for s in part if not s.fail), k
        assert all(s.fail == "NO_15M_FVG" for s in part if s not in full), k


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("name", sorted(LEGACY_TF))
def test_truncating_future_bars_leaves_closed_trades_unchanged(name):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in required_intervals(rec, cfg.entry_tf)}
    entry = data[cfg.entry_tf]
    k = len(entry) // 2
    t_k = int(entry.index[k])
    truncated = _truncate(data, t_k + TF_MS[cfg.entry_tf])      # every interval: only bars closed by bar k's close
    full = [_key(t) for t in run_symbol(rec, cfg, data).trades if t.close_t < t_k]
    part = [_key(t) for t in run_symbol(rec, cfg, truncated).trades if t.close_t < t_k]
    assert full, "no trade closes before the cut: the check would be vacuous"
    assert all(t in full for t in part)                          # the plan's check: no truncated-only trade
    assert part == full                                          # and nothing before the cut depends on later bars
