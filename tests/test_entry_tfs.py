from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.recipe import load_recipe

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
EXITS = {"SL", "BE", "TP1", "TP2", "MAX_HOLD"}
SYN_DAYS = 30           # synthetic 3m span: analyze is superlinear (all 11.7k 15m bars -> 58.6k 3m bars take ~2 min)


def _fixture(interval):
    return pd.read_parquet(DATA / f"SOLUSDT_{interval}.parquet")


def synthetic_3m(df15: pd.DataFrame) -> pd.DataFrame:
    """Each 15m bar split into 5 3m bars along open -> low -> high -> close (bear: open -> high -> low -> close), linear
    in between, so the 15m open / high / low / close are preserved exactly."""
    o, h, l, c = (df15[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    a, b = np.where(c >= o, l, h), np.where(c >= o, h, l)               # first and second extreme visited
    closes = np.stack([a, (a + b) / 2, b, (b + c) / 2, c], axis=1)
    opens = np.concatenate([o[:, None], closes[:, :4]], axis=1)
    t = (df15.index.to_numpy(dtype=np.int64)[:, None] + np.arange(5, dtype=np.int64) * 180_000).ravel()
    return pd.DataFrame({"open": opens.ravel(), "high": np.maximum(opens, closes).ravel(),
                         "low": np.minimum(opens, closes).ravel(), "close": closes.ravel()},
                        index=pd.Index(t, name="t"))


def _check(res):
    assert res.funnel.get("FILLED", 0) >= len(res.trades)
    for t in res.trades:
        assert abs(t.entry - t.sl) > 0 and t.why in EXITS and t.dir in (1, -1) and t.close_t >= t.open_t
        assert abs(sum(w for w, _ in t.legs) - 1.0) < 1e-12 and {k for _, k in t.legs} <= {"maker", "taker"}


def test_synthetic_3m_preserves_15m_ohlc():
    df15 = _fixture("15m").iloc[-50:]
    df3 = synthetic_3m(df15)
    back = df3.groupby(np.arange(len(df3)) // 5).agg(open=("open", "first"), high=("high", "max"),
                                                      low=("low", "min"), close=("close", "last"))
    assert (back.to_numpy() == df15[["open", "high", "low", "close"]].to_numpy()).all()
    assert (df3["high"] >= df3[["open", "close"]].max(axis=1)).all()
    assert (df3["low"] <= df3[["open", "close"]].min(axis=1)).all()


@pytest.mark.parametrize("name", RECIPES)
@pytest.mark.parametrize("tf", ["5m", "15m"])
def test_recipe_runs_on_fixture_entry_tf(name, tf):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    res = run_symbol(rec, RunConfig(entry_tf=tf), {iv: _fixture(iv) for iv in required_intervals(rec, tf)})
    _check(res)


@pytest.mark.parametrize("name", RECIPES)
def test_recipe_runs_on_synthetic_3m(name):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    df15 = _fixture("15m")
    df3 = synthetic_3m(df15[df15.index >= df15.index[-1] - SYN_DAYS * 86_400_000])
    data = {iv: (df3 if iv == "3m" else _fixture(iv)) for iv in required_intervals(rec, "3m")}
    _check(run_symbol(rec, RunConfig(entry_tf="3m"), data))
