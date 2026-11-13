"""Part ``filters.max_risk_pct`` (H-e3-i4-5m-1, e1-sizing): skip a setup at arming when its stop is too wide; the mirror
of ``filters.min_risk_pct``.

risk_pct = |limit - stop| * 100 / limit (the ``losses`` risk_pct, ``u2algo.parts.filters.risk_pct``), both fixed on the
closed arming bar i; set and strictly above ``max_risk_pct`` -> funnel ``RISK_GT_MAX``, checked right after RISK_LT_MIN
and before NO_PULLBACK (so before CAP, RR_LT_MIN / NO_TARGET, TP2_PRESENT, RR_GT_MAX, NOT_DISCOUNT, VOL_REGIME and
Kronos). Schema: a number > 0 (an int loads as float, bool / str rejected); with ``filters.min_risk_pct`` set it must be
strictly greater than it. Unset (absent or null) it is off and left out of ``recipe_hash`` and ``diff_recipes``."""
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts import entry as entry_part
from u2algo.parts.entry import Zone
from u2algo.parts.filters import RISK_GT_MAX, RISK_LT_MIN, max_risk, risk_pct
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.trigger import Setup
from u2algo.recipe import AtrRegime, Kronos, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
BASE = "gen/e1-i2-e1-sizing-2"                          # the request recipe's base (5m champion)
REQUEST = GEN / "e3-i4-e1-sizing-1.yaml"
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b", BASE: "39b39faeef6a"}    # before this part existed
REQUEST_HASH = "34ee57dc56eb"
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m", BASE: "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
H, M5 = TF_MS["1h"], TF_MS["5m"]
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC: Kronos forecasts allowed from here
KRONOS = {"tf": "1h", "lookback": 48, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(name):
    return yaml.safe_load(_path(name).read_text(encoding="utf-8"))


def _with(name, value, min_pct=None):
    """``name`` with ``filters.max_risk_pct`` = ``value`` (and ``filters.min_risk_pct`` = ``min_pct`` when given)."""
    raw = _raw(name)
    raw["filters"]["max_risk_pct"] = value
    if min_pct is not None:
        raw["filters"]["min_risk_pct"] = min_pct
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_max_risk_pct_loads_from_the_filters_block_as_a_float():
    r = parse_recipe(_with("pin_fvg_touch", 1))
    assert r.filters.max_risk_pct == 1.0 and isinstance(r.filters.max_risk_pct, float)
    r = parse_recipe(_with("wick_4h", 1.25))
    assert r.filters.max_risk_pct == 1.25 and r.filters.bias_1d.len == 25 and r.filters.min_risk_pct is None


@pytest.mark.parametrize("name", [*RECIPES, BASE])
def test_unset_max_risk_pct_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(name, None))
    assert absent.filters.max_risk_pct is None and null.filters.max_risk_pct is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == []


@pytest.mark.parametrize("name", [*RECIPES, BASE])
def test_set_max_risk_pct_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(name, 1.0))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.max_risk_pct", None, 1.0)]
    assert diff_recipes(r, base) == [("filters.max_risk_pct", 1.0, None)]
    assert recipe_hash(parse_recipe(_with(name, 1.5))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(name, 1))) == recipe_hash(r)          # 1 loads as 1.0


def test_max_risk_pct_is_not_min_risk_pct_for_the_hash():
    cap = parse_recipe(_with("wick_4h", 1.0))
    raw = _raw("wick_4h")
    raw["filters"]["min_risk_pct"] = 1.0
    floor = parse_recipe(raw)
    assert recipe_hash(cap) != recipe_hash(floor)
    assert diff_recipes(cap, floor) == [("filters.max_risk_pct", 1.0, None), ("filters.min_risk_pct", None, 1.0)]


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.5, True, False, "1.0", [1.0], {"pct": 1.0}])
def test_invalid_max_risk_pct_rejected(bad):
    with pytest.raises(ValueError, match="filters.max_risk_pct"):
        parse_recipe(_with("wick_4h", bad))


def test_invalid_max_risk_pct_is_listed_with_the_other_errors():
    raw = _with("wick_4h", "1.0")                       # a load error, next to another load error
    raw["filters"]["bias_1d"] = {"len": "25"}
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "filters.max_risk_pct" in str(e.value) and "filters.bias_1d.len" in str(e.value)
    raw = _with("wick_4h", 0)                           # a range error, next to another range error
    raw["tp"]["max_rr"] = 1.0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "filters.max_risk_pct: must be > 0" in str(e.value) and "tp.max_rr" in str(e.value)


@pytest.mark.parametrize("hi", [0.5, 0.4])
def test_max_risk_pct_at_or_below_min_risk_pct_rejected(hi):
    with pytest.raises(ValueError, match=r"filters\.max_risk_pct: must be > filters\.min_risk_pct") as e:
        parse_recipe(_with("pin_fvg_touch", hi, min_pct=0.5))
    assert "(0.5)" in str(e.value) and f"got {hi!r}" in str(e.value)


def test_max_risk_pct_above_min_risk_pct_or_alone_is_valid():
    r = parse_recipe(_with("pin_fvg_touch", 1.0, min_pct=0.5))
    assert (r.filters.min_risk_pct, r.filters.max_risk_pct) == (0.5, 1.0)
    r = parse_recipe(_with("pin_fvg_touch", 0.1))
    assert (r.filters.min_risk_pct, r.filters.max_risk_pct) == (None, 0.1)


def test_request_recipe_validates_and_differs_from_its_base_only_by_the_key(capsys):
    if not REQUEST.exists():
        pytest.skip(f"{REQUEST.name} is not in this checkout")
    assert main(["validate", str(REQUEST)]) == 0
    assert REQUEST_HASH in capsys.readouterr().out
    r, base = load_recipe(REQUEST), load_recipe(_path(BASE))
    assert recipe_hash(r) == REQUEST_HASH and recipe_hash(base) == PINNED_HASHES[BASE]
    assert (r.filters.min_risk_pct, r.filters.max_risk_pct) == (0.5, 1.0)
    assert recipe_hash(r) == recipe_hash(parse_recipe(_with(BASE, 1.0)))
    assert [d for d in diff_recipes(base, r) if d[0] != "name"] == [("filters.max_risk_pct", None, 1.0)]
    assert main(["diff", str(_path(BASE)), str(REQUEST)]) == 0
    lines = capsys.readouterr().out.splitlines()[1:]
    assert [x for x in lines if not x.startswith("name:")] == ["filters.max_risk_pct: null -> 1.0"]


def test_cli_validate_rejects_a_cap_at_the_floor(tmp_path):
    p = tmp_path / "pin_fvg_touch.yaml"                 # validate wants name == file stem
    p.write_text(yaml.safe_dump(_with("pin_fvg_touch", 1.0, min_pct=0.5), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    for hi, lo in ((0.5, 0.5), (0.4, 0.5), (0, None), (True, None), ("1.0", None)):
        p.write_text(yaml.safe_dump(_with("pin_fvg_touch", hi, min_pct=lo), sort_keys=False), encoding="utf-8")
        assert main(["validate", str(p)]) == 1, (hi, lo)


def test_max_risk_pct_needs_no_extra_interval():
    for name in RECIPES:
        base, on = load_recipe(_path(name)), parse_recipe(_with(name, 1.0))
        for tf in ("3m", "5m", "15m"):
            assert required_intervals(on, tf) == required_intervals(base, tf)


# ---- the part ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("max_pct, px, stop, want", [
    (None, 100.0, 50.0, None),                                                                # off
    (1.0, 100.0, 99.0, None),                                                                 # risk exactly 1.0
    (1.0, 100.0, 98.5, RISK_GT_MAX),                                                          # long, risk 1.5
    (1.0, 100.0, 102.0, RISK_GT_MAX),                                                         # short, risk 2.0
    (1.5, 100.0, 98.5, None),                                                                 # a higher cap
    (1.0, 100.0, 101.0, None), (1.0, 100.0, 99.5, None), (1.0, 100.0, 100.5, None),           # at / below the cap
    (0.5, 0.5123, 0.5101, None), (0.4, 0.5123, 0.5101, RISK_GT_MAX),                          # risk ~0.429
    (None, 100.0, 100.0, None), (1.0, 100.0, 100.0, None),                                    # zero risk passes
])
def test_max_risk_vetoes_only_a_risk_strictly_above_the_cap(max_pct, px, stop, want):
    assert max_risk(max_pct, px, stop) == want
    assert (want == RISK_GT_MAX) == (max_pct is not None and risk_pct(px, stop) > max_pct)


# ---- the engine hook (_Run.arm on a stub run: one setup, one zone, one closed bar) -----------------------------------

class _Targets:
    """TP stub: ``miss`` or a 3R / 5R target pair; counts its calls."""

    def __init__(self, miss=""):
        self.miss, self.calls = miss, 0

    def pick(self, i, d, px, risk, cl, rng=None):          # rng: the setup's prior-day range (unused)
        self.calls += 1
        return (math.nan, math.nan, self.miss) if self.miss else (px + d * 3 * risk, px + d * 5 * risk, "")


class _Fake:
    """Forecaster stub (agrees with longs); records every call."""

    def __init__(self):
        self.calls = []

    def predict_close(self, symbol, tf, ctx_df, pred_len, sample_count, seed):
        self.calls.append(ctx_df)
        return float(ctx_df["close"].iloc[-1]) * 1.01


def _hourly(n=100):
    k = np.arange(n)
    close = 100.0 + 0.01 * k
    idx = pd.Index(T0 + k.astype(np.int64) * H, name="t")
    return pd.DataFrame({"open": close, "high": close + 0.2, "low": close - 0.2, "close": close, "volume": 1.0},
                        index=idx)


def _recipe(name="wick_4h", max_pct=1.0, min_pct=None, sl=None, tp=None, **filters):
    """``name`` with ``filters`` = {max_risk_pct, min_risk_pct, **filters}; the stop is the setup extreme exactly
    (anchor ext, 0 % buffer) unless ``sl`` is given; ``tp`` updates the tp block."""
    raw = _raw(name)
    raw["sl"] = sl or {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["tp"].update(tp or {})
    raw["filters"] = {"max_risk_pct": max_pct, "min_risk_pct": min_pct, **filters}
    return parse_recipe(raw)


def _arm(monkeypatch, recipe, d, px, ext, close, cands=(), targets=None, kronos=None, atr=1.0, regime=None):
    """Arm one setup of direction ``d`` (extreme ``ext``) on entry bar 0 (close ``close``), zone limit ``px``."""
    zone = Zone(px, px - 0.1, px) if d == 1 else Zone(px + 0.1, px, px)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos, run.regime = recipe, "through", M5, kronos, regime
    run.ch = SimpleNamespace(t=np.array([T0 + 80 * H], dtype=np.int64), c=np.array([close]), atr14=np.array([atr]))
    run.funnel, run.cands, run.pending, run.targets = Counter(), list(cands), [], targets or _Targets()
    run.events = []                                                   # paper-runner lifecycle log (Plan C)
    run.arm(0, Setup(dir=d, key=7, ext=ext, anchor_t=0, reg_i=0, act_i=0, win_i=0), None)
    return run


def test_long_wide_stop_does_not_arm(monkeypatch):
    run = _arm(monkeypatch, _recipe(), 1, 100.0, 98.5, 101.0)          # risk 1.5 % > 1.0
    assert dict(run.funnel) == {RISK_GT_MAX: 1} and run.cands == [] and run.events == []
    assert run.targets.calls == 0 and run.pending == []


def test_long_risk_equal_to_the_cap_arms(monkeypatch):
    run = _arm(monkeypatch, _recipe(max_pct=1.5), 1, 100.0, 98.5, 101.0)     # risk exactly 1.5 %: strict >
    assert dict(run.funnel) == {"ARMED": 1} and run.targets.calls == 1
    [cd] = run.cands
    assert (cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2) == (1, 100.0, 98.5, 104.5, 107.5)
    assert [e["kind"] for e in run.events] == ["ARMED"]


def test_short_wide_stop_does_not_arm_and_a_tighter_one_does(monkeypatch):
    wide = _arm(monkeypatch, _recipe(), -1, 100.0, 102.0, 99.0)       # risk 2 %
    assert dict(wide.funnel) == {RISK_GT_MAX: 1} and wide.cands == [] and wide.targets.calls == 0
    tight = _arm(monkeypatch, _recipe(), -1, 100.0, 100.5, 99.0)      # risk 0.5 %
    assert dict(tight.funnel) == {"ARMED": 1}
    [cd] = tight.cands
    assert (cd.dir, cd.limit, cd.sl) == (-1, 100.0, 100.5)
    at_cap = _arm(monkeypatch, _recipe(), -1, 100.0, 101.0, 99.0)     # risk exactly 1 %
    assert dict(at_cap.funnel) == {"ARMED": 1}


@pytest.mark.parametrize("d, px, ext, close", [(1, 100.0, 98.5, 101.0), (-1, 100.0, 102.0, 99.0)])
def test_off_or_a_wider_cap_arms_the_wide_setup(monkeypatch, d, px, ext, close):
    for recipe in (_recipe(max_pct=None), _recipe(max_pct=2.0), _recipe(max_pct=None, min_pct=0.5)):
        run = _arm(monkeypatch, recipe, d, px, ext, close)
        assert dict(run.funnel) == {"ARMED": 1} and len(run.cands) == 1


@pytest.mark.parametrize("d, px, ext, close", [(1, 100.0, 101.5, 101.0), (-1, 100.0, 98.5, 99.0)])
def test_stop_on_the_wrong_side_is_sl_invalid_not_risk_gt_max(monkeypatch, d, px, ext, close):
    run = _arm(monkeypatch, _recipe(), d, px, ext, close)               # |risk| 1.5 % > 1.0, but SL_INVALID first
    assert dict(run.funnel) == {"SL_INVALID": 1} and run.cands == []


@pytest.mark.parametrize("d, px, tight, wide, ok, close", [(1, 100.0, 99.7, 98.5, 99.2, 101.0),
                                                           (-1, 100.0, 100.3, 101.5, 100.8, 99.0)])
def test_both_bounds_set_keep_the_band(monkeypatch, d, px, tight, wide, ok, close):
    recipe = _recipe(min_pct=0.5)
    assert dict(_arm(monkeypatch, recipe, d, px, tight, close).funnel) == {RISK_LT_MIN: 1}     # risk 0.3 %
    assert dict(_arm(monkeypatch, recipe, d, px, wide, close).funnel) == {RISK_GT_MAX: 1}      # risk 1.5 %
    assert dict(_arm(monkeypatch, recipe, d, px, ok, close).funnel) == {"ARMED": 1}            # risk 0.8 %


@pytest.mark.parametrize("d, px, wide, ok, close", [(1, 100.0, 98.5, 99.2, 99.8), (-1, 100.0, 102.0, 100.8, 100.3)])
def test_wide_setup_without_a_pullback_is_risk_gt_max_not_no_pullback(monkeypatch, d, px, wide, ok, close):
    run = _arm(monkeypatch, _recipe(), d, px, wide, close)              # the limit lies beyond the close
    assert dict(run.funnel) == {RISK_GT_MAX: 1}
    assert dict(_arm(monkeypatch, _recipe(), d, px, ok, close).funnel) == {"NO_PULLBACK": 1}


def test_wide_setup_never_reaches_the_targets(monkeypatch):
    for miss in ("RR_LT_MIN", "NO_TARGET"):
        run = _arm(monkeypatch, _recipe(), 1, 100.0, 98.5, 101.0, targets=_Targets(miss))
        assert dict(run.funnel) == {RISK_GT_MAX: 1} and run.targets.calls == 0
        ok = _arm(monkeypatch, _recipe(), 1, 100.0, 99.2, 101.0, targets=_Targets(miss))
        assert dict(ok.funnel) == {miss: 1} and ok.targets.calls == 1


@pytest.mark.parametrize("tp, key", [({"single_target": True}, "TP2_PRESENT"), ({"max_rr": 2.5}, "RR_GT_MAX")])
def test_risk_gt_max_comes_before_the_target_vetoes(monkeypatch, tp, key):
    recipe = _recipe(tp=tp)                                             # the stub picks a 3R / 5R pair
    assert dict(_arm(monkeypatch, recipe, 1, 100.0, 98.5, 101.0).funnel) == {RISK_GT_MAX: 1}
    assert dict(_arm(monkeypatch, recipe, 1, 100.0, 99.2, 101.0).funnel) == {key: 1}


def test_risk_gt_max_comes_before_vol_regime(monkeypatch):
    regime = (AtrRegime("1h", 14, 20, 0.8, 1.25), np.array([5.0]), np.array([T0], dtype=np.int64))   # ratio 5: out
    assert dict(_arm(monkeypatch, _recipe(), 1, 100.0, 98.5, 101.0, regime=regime).funnel) == {RISK_GT_MAX: 1}
    assert dict(_arm(monkeypatch, _recipe(), 1, 100.0, 99.2, 101.0, regime=regime).funnel) == {"VOL_REGIME": 1}


def test_wide_setup_never_calls_the_forecaster(monkeypatch):
    recipe = _recipe(kronos=dict(KRONOS))
    fake = _Fake()
    kf = KronosFilter(Kronos(**KRONOS), _hourly(), "SOLUSDT", fake)
    run = _arm(monkeypatch, recipe, 1, 100.0, 98.5, 101.0, kronos=kf)
    assert dict(run.funnel) == {RISK_GT_MAX: 1} and fake.calls == [] and run.targets.calls == 0
    ok = _arm(monkeypatch, recipe, 1, 100.0, 99.2, 101.0, kronos=kf)     # control: a 0.8 % stop reaches the model
    assert dict(ok.funnel) == {"ARMED": 1} and len(fake.calls) == 1


def test_dup_or_cap_still_comes_first_for_structure_none(monkeypatch):
    full = [Cand(1, k, 100.0, 99.0, 103.0, 105.0, 0, "x") for k in range(6)]          # max_pending 6
    run = _arm(monkeypatch, _recipe(), 1, 100.0, 98.5, 101.0, cands=full)
    assert dict(run.funnel) == {"DUP_OR_CAP": 1} and len(run.cands) == 6
    dup = [Cand(1, 7, 100.0, 99.0, 103.0, 105.0, 0, "x")]                              # same trigger key
    assert dict(_arm(monkeypatch, _recipe(), 1, 100.0, 98.5, 101.0, cands=dup).funnel) == {"DUP_OR_CAP": 1}


def test_cap_comes_after_for_structure_choch(monkeypatch):
    full = [Cand(-1, k, 100.0, 101.0, 97.0, 95.0, 0, "x") for k in range(6)]
    recipe = _recipe("sweep_1h")
    run = _arm(monkeypatch, recipe, 1, 100.0, 98.5, 101.0, cands=full)
    assert dict(run.funnel) == {RISK_GT_MAX: 1} and len(run.cands) == 6
    assert dict(_arm(monkeypatch, recipe, 1, 100.0, 99.2, 101.0, cands=full).funnel) == {"CAP": 1}


def test_atr_warm_up_comes_first(monkeypatch):
    recipe = _recipe(sl={"anchor": "min_ext_zone", "buffer_pct": None, "buffer_atr": 0.5})
    run = _arm(monkeypatch, recipe, 1, 100.0, 98.5, 101.0, atr=math.nan)     # ATR(14) not warmed up yet
    assert dict(run.funnel) == {"ATR_NA": 1}
    run = _arm(monkeypatch, recipe, 1, 100.0, 98.5, 101.0, atr=0.4)          # stop 98.5 - 0.2 = 98.3: 1.7 %
    assert dict(run.funnel) == {RISK_GT_MAX: 1}
    run = _arm(monkeypatch, recipe, 1, 100.0, 99.5, 101.0, atr=0.4)          # stop 99.5 - 0.2 = 99.3: 0.7 %
    assert dict(run.funnel) == {"ARMED": 1}


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with("pin_fvg_touch", 1.0))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "5m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="5m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", [*RECIPES, BASE])
def test_null_max_risk_pct_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(name, None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades]
    assert a.funnel == b.funnel and a.events == b.events and RISK_GT_MAX not in b.funnel


# (recipe, entry TF, max_risk_pct, min_risk_pct): every family with a veto on the fixtures; the request recipe last
INVARIANT = [("pin_fvg_touch", "5m", 1.0, None), ("sweep_1h", "15m", 1.0, None), ("wick_4h", "15m", 0.6, None),
             (BASE, "5m", 1.0, 0.5)]


@pytest.mark.parametrize("name, tf, hi, lo", INVARIANT)
def test_every_trade_risks_at_most_max_risk_pct(name, tf, hi, lo):
    base, on = load_recipe(_path(name)), parse_recipe(_with(name, hi, min_pct=lo))
    lo = on.filters.min_risk_pct                        # the base's own floor counts too
    cfg = RunConfig(entry_tf=tf, costs="flat", fill_rule="touch")
    vetoed, traded = 0, 0
    for symbol in SYMBOLS:
        data = _data(base, cfg.entry_tf, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert all(abs(t.entry - t.sl) * 100 / t.entry <= hi for t in b.trades), symbol
        if lo is not None:
            assert all(abs(t.entry - t.sl) * 100 / t.entry >= lo for t in b.trades), symbol
        armed = [abs(e["limit"] - e["sl"]) * 100 / e["limit"] for e in b.events if e["kind"] == "ARMED"]
        assert all(x <= hi for x in armed), symbol
        assert b.funnel["SEEN"] == a.funnel["SEEN"], symbol                # the same setups reach the funnel
        vetoed += b.funnel.get(RISK_GT_MAX, 0)
        traded += len(b.trades)
    assert vetoed > 0 and traded > 0


# ---- look-ahead ----------------------------------------------------------------------------------------------------

# both structure kinds, each with RISK_GT_MAX vetoes on the fixtures; the request recipe (base + 1.0) at its
# hypothesis TF
LOOKAHEAD = [("wick_4h", "15m", 0.6, None), ("sweep_1h", "15m", 1.0, None), (BASE, "5m", 1.0, None)]
CUTS = 20                                                       # per recipe and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _decisions(monkeypatch, rec, cfg, data, symbol):
    """Per ``_Run.arm`` call: (arming bar, dir, setup key, (limit, stop, part output) or None, funnel key)."""
    log, seen = [], {}
    with monkeypatch.context() as m:
        arm, part = core._Run.arm, core.max_risk

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, seen.get("risk"), key))

        def part_spy(max_pct, px, stop):
            out = part(max_pct, px, stop)
            seen["risk"] = (float(px), float(stop), out)
            return out

        m.setattr(core._Run, "arm", arm_spy)
        m.setattr(core, "max_risk", part_spy)
        run_symbol(rec, cfg, data, symbol)
    return log


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the arming bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("name, tf, hi, lo", LOOKAHEAD)
def test_risk_gt_max_decision_does_not_depend_on_later_bars(monkeypatch, name, tf, hi, lo):
    """Cut right after the close of arming bars (and a grid): every arming decision up to the cut is unchanged."""
    rec = parse_recipe(_with(name, hi, min_pct=lo))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = _decisions(monkeypatch, rec, cfg, data, symbol)
        assert any(d[3] is not None for d in full), symbol                 # the part ran
        decided = sorted({d[0] for d in full if d[4] in (RISK_GT_MAX, "ARMED")})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        for k in cuts:
            part = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update(d[4] for d in want if d[0] == k)
    assert on_cut[RISK_GT_MAX] > 0 and on_cut["ARMED"] > 0, on_cut      # decided on the cut bar itself
