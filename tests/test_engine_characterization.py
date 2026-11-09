import json
import math
from pathlib import Path
import pandas as pd
import pytest
from scripts.make_golden import GOLDEN_CASES
from u2algo.engine.core import RunConfig, hours_to_bars, required_intervals, run_symbol
from u2algo.recipe import load_recipe

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "golden"
DATA = ROOT / "tests" / "data"
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}


def _data(symbol, intervals):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


@pytest.mark.parametrize("name, symbol", GOLDEN_CASES)
def test_engine_equals_legacy(name, symbol):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    res = run_symbol(rec, cfg, _data(symbol, required_intervals(rec, cfg.entry_tf)))
    want = json.loads((GOLD / f"{name}__{symbol}.json").read_text())
    got = [{"open_t": t.open_t, "dir": t.dir, "entry": t.entry, "sl": t.sl, "tp1": t.tp1,
            "tp2": None if math.isnan(t.tp2) else t.tp2, "r": t.r, "why": t.why, "close_i_t": t.close_t}
           for t in res.trades]
    assert got == want["trades"]
    for k, v in want["funnel"].items():
        assert res.funnel.get(k, 0) == v, k
    # no extra non-zero funnel key either: the funnels are equal up to legacy's zero-valued entries
    assert {k: v for k, v in res.funnel.items() if v} == {k: v for k, v in want["funnel"].items() if v}


@pytest.mark.parametrize("hours, tf, bars", [(12, "15m", 48), (24, "15m", 96), (4, "5m", 48), (24, "5m", 288),
                                             (24, "3m", 480)])
def test_durations_convert_to_the_legacy_bar_constants(hours, tf, bars):
    # legacy Params: sweep choch_bars 48 / timeout 96 @15m; pin CHOCH_BARS 48 / PRM.timeout 288 @5m
    assert hours_to_bars(hours, tf) == bars


def test_required_intervals():
    rec = {n: load_recipe(ROOT / "recipes" / f"{n}.yaml") for n in LEGACY_TF}
    assert required_intervals(rec["wick_4h"], "15m") == ["15m", "4h", "1d"]
    assert required_intervals(rec["sweep_1h"], "5m") == ["5m", "1h", "1d"]
    assert required_intervals(rec["pin_fvg_ce"], "5m") == ["5m", "1h", "15m"]
    assert required_intervals(rec["pin_fvg_touch"], "15m") == ["15m", "1h"]


def test_run_config_rejects_unknown_values():
    for bad in ({"entry_tf": "1h"}, {"entry_tf": "15m", "costs": "zero"}, {"entry_tf": "15m", "fill_rule": "near"}):
        with pytest.raises(ValueError):
            RunConfig(**bad)


def test_missing_interval_is_reported():
    rec = load_recipe(ROOT / "recipes" / "wick_4h.yaml")
    with pytest.raises(ValueError, match="1d"):
        run_symbol(rec, RunConfig(entry_tf="15m"), _data("SOLUSDT", ["15m", "4h"]))
