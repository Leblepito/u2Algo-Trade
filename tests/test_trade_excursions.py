"""Plan B Task 2: per-trade excursion / timing facts written by the engine (mae_r, mfe_r, bars_held, bias_1d, hour_utc)
on the characterization fixture runs (the golden comparison itself ignores these fields)."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from scripts.make_golden import GOLDEN_CASES
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.engine.positions import Trade
from u2algo.parts.filters import bias_1d
from u2algo.recipe import load_recipe
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}


def _run(name, symbol, fill_rule):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    cfg = RunConfig(entry_tf=LEGACY_TF[name], fill_rule=fill_rule)
    data = {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, cfg.entry_tf)}
    return rec, cfg, data, run_symbol(rec, cfg, data, symbol).trades


def _first_leg_r(t: Trade) -> float:
    """R of the first exit leg: TP1 when it filled (two legs), else the whole trade's R."""
    return (t.tp1 - t.entry) * t.dir / abs(t.entry - t.sl) if len(t.legs) == 2 else t.r


CASES = [(n, s, rule) for n, s in GOLDEN_CASES for rule in ("touch", "through")]


@pytest.mark.parametrize("name, symbol, fill_rule", CASES)
def test_excursions_bound_the_realised_r(name, symbol, fill_rule):
    _, _, _, trades = _run(name, symbol, fill_rule)
    for t in trades:
        assert t.mae_r <= min(0.0, t.r) + 1e-12, t
        assert t.mfe_r >= max(0.0, _first_leg_r(t)) - 1e-12, t


@pytest.mark.parametrize("name, symbol, fill_rule", CASES)
def test_trade_facts_match_the_bars_between_fill_and_close(name, symbol, fill_rule):
    rec, cfg, data, trades = _run(name, symbol, fill_rule)
    df = data[cfg.entry_tf]
    t_idx = df.index.to_numpy(dtype=np.int64)
    bias = bias_1d(data["1d"], rec.filters.bias_1d.len, t_idx) if rec.filters.bias_1d else None
    for t in trades:
        i, j = (int(np.searchsorted(t_idx, x)) for x in (t.open_t, t.close_t))
        assert (t_idx[i], t_idx[j]) == (t.open_t, t.close_t)
        assert t.bars_held == j - i >= 0
        assert t.hour_utc == (t.open_t // 3_600_000) % 24
        assert t.bias_1d == (0 if bias is None else int(bias[i]))
        risk = abs(t.entry - t.sl)
        lo, hi = df["low"].to_numpy(), df["high"].to_numpy()
        # adverse side from the fill bar on; favourable side only after it (the fill bar's favourable extreme may
        # precede the fill, as the engine's own fill-bar rule assumes); both measured from the fill price (0 R)
        adverse = [(lo if t.dir == 1 else hi)[k] for k in range(i, j + 1)]
        favour = [(hi if t.dir == 1 else lo)[k] for k in range(i + 1, j + 1)]
        want_mae = min([0.0] + [(x - t.entry) * t.dir / risk for x in adverse])
        want_mfe = max([0.0] + [(x - t.entry) * t.dir / risk for x in favour])
        assert t.mae_r == pytest.approx(want_mae, abs=1e-12) and t.mfe_r == pytest.approx(want_mfe, abs=1e-12)


def test_bias_recipes_record_a_nonzero_bias_and_the_others_zero():
    seen = {}
    for name, symbol in GOLDEN_CASES:
        rec, _, _, trades = _run(name, symbol, "touch")
        seen.setdefault(rec.filters.bias_1d is not None, set()).update(t.bias_1d for t in trades)
    assert seen[False] == {0}
    assert seen[True] <= {-1, 0, 1} and seen[True] - {0}


def test_trade_round_trips_with_the_new_fields():
    _, _, _, trades = _run("sweep_1h", "SOLUSDT", "through")
    assert trades
    for t in trades:
        d = t.to_dict()
        assert {"mae_r", "mfe_r", "bars_held", "bias_1d", "hour_utc"} <= set(d)
        assert isinstance(d["bars_held"], int) and isinstance(d["bias_1d"], int) and isinstance(d["hour_utc"], int)
        back = Trade.from_dict(d)
        assert (back.mae_r, back.mfe_r, back.bars_held, back.bias_1d, back.hour_utc) == \
            (t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)
        assert math.isfinite(t.mae_r) and math.isfinite(t.mfe_r)
