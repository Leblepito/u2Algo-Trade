"""Part ``filters.min_risk_pct`` (H-e1-i2-5m-1): skip a setup at arming when its stop is too tight for the fixed costs.

risk_pct = |limit - stop| * 100 / limit (the ``losses`` risk_pct), both fixed on the closed arming bar; set and strictly
below ``min_risk_pct`` -> funnel ``RISK_LT_MIN``, checked right after SL_INVALID (so before NO_PULLBACK, CAP,
RR_LT_MIN / NO_TARGET and Kronos). Unset (absent or null) it is off and left out of ``recipe_hash``."""
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts import entry as entry_part
from u2algo.parts.entry import Zone
from u2algo.parts.filters import RISK_LT_MIN, min_risk, risk_pct
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.trigger import Setup
from u2algo.recipe import Kronos, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
H, M5 = TF_MS["1h"], TF_MS["5m"]
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC: Kronos forecasts allowed from here
KRONOS = {"tf": "1h", "lookback": 48, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}


def _raw(name):
    return yaml.safe_load((ROOT / "recipes" / f"{name}.yaml").read_text(encoding="utf-8"))


def _with(name, value):
    raw = _raw(name)
    raw["filters"]["min_risk_pct"] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_min_risk_pct_loads_from_the_filters_block():
    r = parse_recipe(_with("wick_4h", 0.5))
    assert r.filters.min_risk_pct == 0.5 and r.filters.bias_1d.len == 25 and r.filters.kronos is None
    assert parse_recipe(_with("pin_fvg_touch", 1)).filters.min_risk_pct == 1.0       # an integer is a number
    assert isinstance(parse_recipe(_with("pin_fvg_touch", 1)).filters.min_risk_pct, float)


@pytest.mark.parametrize("name", RECIPES)
def test_unset_min_risk_pct_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(ROOT / "recipes" / f"{name}.yaml"), parse_recipe(_with(name, None))
    assert absent.filters.min_risk_pct is None and null.filters.min_risk_pct is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == []


@pytest.mark.parametrize("name", RECIPES)
def test_set_min_risk_pct_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(ROOT / "recipes" / f"{name}.yaml"), parse_recipe(_with(name, 0.5))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.min_risk_pct", None, 0.5)]
    assert diff_recipes(r, base) == [("filters.min_risk_pct", 0.5, None)]
    assert recipe_hash(parse_recipe(_with(name, 0.6))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(name, 0.5))) == recipe_hash(r)


def test_min_risk_pct_sits_next_to_the_other_filters():
    raw = _with("wick_4h", 0.5)
    raw["filters"]["kronos"] = dict(KRONOS)
    r = parse_recipe(raw)
    assert (r.filters.min_risk_pct, r.filters.bias_1d.len, r.filters.kronos.lookback) == (0.5, 25, 48)
    assert diff_recipes(parse_recipe(_with("wick_4h", 0.5)), r) == [("filters.kronos", None, KRONOS)]


@pytest.mark.parametrize("bad", [0, 0.0, -0.1, True, False, "0.5", [0.5], {"pct": 0.5}])
def test_invalid_min_risk_pct_rejected(bad):
    with pytest.raises(ValueError, match="filters.min_risk_pct"):
        parse_recipe(_with("wick_4h", bad))


def test_invalid_min_risk_pct_is_listed_with_the_other_errors():
    raw = _with("wick_4h", "0.5")
    raw["filters"]["bias_1d"] = {"len": "25"}
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "filters.min_risk_pct" in str(e.value) and "filters.bias_1d.len" in str(e.value)


# ---- the part ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("px, stop", [(100.0, 99.6), (200.0, 200.6), (0.5123, 0.5101), (65000.0, 64321.5)])
def test_risk_pct_is_the_losses_risk_pct(px, stop):
    assert risk_pct(px, stop) == abs(px - stop) * 100 / px


@pytest.mark.parametrize("px, stop, min_pct, want", [
    (100.0, 99.6, 0.5, RISK_LT_MIN), (100.0, 99.5, 0.5, None), (100.0, 99.0, 0.5, None),     # long
    (200.0, 200.6, 0.5, RISK_LT_MIN), (200.0, 201.0, 0.5, None), (200.0, 201.2, 0.5, None),  # short (0.5 % at 201)
    (100.0, 99.6, None, None), (200.0, 200.0, None, None),                                    # off
    (100.0, 99.6, 0.3, None),                                                                 # a lower threshold
])
def test_min_risk_vetoes_only_a_risk_strictly_below_the_threshold(px, stop, min_pct, want):
    assert min_risk(min_pct, px, stop) == want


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


def _recipe(name="wick_4h", min_pct=0.5, sl=None, **filters):
    """``name`` with ``filters.min_risk_pct`` = ``min_pct``; the stop is the setup extreme exactly (anchor ext, 0 %
    buffer) unless ``sl`` is given."""
    raw = _raw(name)
    raw["sl"] = sl or {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["filters"] = {"min_risk_pct": min_pct, **filters}
    return parse_recipe(raw)


def _arm(monkeypatch, recipe, d, px, ext, close, cands=(), targets=None, kronos=None, atr=1.0):
    """Arm one setup of direction ``d`` (extreme ``ext``) on entry bar 0 (close ``close``), zone limit ``px``."""
    zone = Zone(px, px - 0.1, px) if d == 1 else Zone(px + 0.1, px, px)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M5, kronos
    run.ch = SimpleNamespace(t=np.array([T0 + 80 * H], dtype=np.int64), c=np.array([close]), atr14=np.array([atr]))
    run.funnel, run.cands, run.pending, run.targets = Counter(), list(cands), [], targets or _Targets()
    run.events = []                                                   # paper-runner lifecycle log (Plan C)
    run.arm(0, Setup(dir=d, key=7, ext=ext, anchor_t=0, reg_i=0, act_i=0, win_i=0), None)
    return run


def test_long_tight_stop_does_not_arm(monkeypatch):
    run = _arm(monkeypatch, _recipe(), 1, 100.0, 99.6, 101.0)          # risk 0.4 %
    assert run.cands == [] and run.funnel[RISK_LT_MIN] == 1 and run.funnel["ARMED"] == 0
    assert dict(run.funnel) == {RISK_LT_MIN: 1} and run.targets.calls == 0 and run.pending == []


def test_long_risk_equal_to_the_threshold_arms(monkeypatch):
    run = _arm(monkeypatch, _recipe(), 1, 100.0, 99.5, 101.0)          # risk exactly 0.5 %: strict <
    assert dict(run.funnel) == {"ARMED": 1}
    [cd] = run.cands
    assert (cd.dir, cd.limit, cd.sl, cd.tp1) == (1, 100.0, 99.5, 101.5)


def test_short_tight_stop_does_not_arm_and_a_wider_one_does(monkeypatch):
    tight = _arm(monkeypatch, _recipe(), -1, 200.0, 200.6, 199.0)      # risk 0.3 %
    assert tight.cands == [] and dict(tight.funnel) == {RISK_LT_MIN: 1}
    wide = _arm(monkeypatch, _recipe(), -1, 200.0, 201.2, 199.0)       # risk 0.6 %
    assert dict(wide.funnel) == {"ARMED": 1}
    [cd] = wide.cands
    assert (cd.dir, cd.limit, cd.sl) == (-1, 200.0, 201.2)


@pytest.mark.parametrize("d, px, ext, close", [(1, 100.0, 99.6, 101.0), (-1, 200.0, 200.6, 199.0)])
def test_off_arms_the_tight_setup(monkeypatch, d, px, ext, close):
    for recipe in (_recipe(min_pct=None), _recipe(min_pct=0.25)):
        run = _arm(monkeypatch, recipe, d, px, ext, close)
        assert dict(run.funnel) == {"ARMED": 1} and len(run.cands) == 1


@pytest.mark.parametrize("d, px, ext, close", [(1, 100.0, 100.3, 101.0), (-1, 200.0, 199.4, 199.0)])
def test_stop_on_the_wrong_side_is_sl_invalid_not_risk_lt_min(monkeypatch, d, px, ext, close):
    run = _arm(monkeypatch, _recipe(), d, px, ext, close)               # |risk| 0.3 % < 0.5, but SL_INVALID first
    assert dict(run.funnel) == {"SL_INVALID": 1} and run.cands == []


@pytest.mark.parametrize("d, px, ext, close", [(1, 100.0, 99.6, 99.8), (-1, 200.0, 200.6, 200.3)])
def test_tight_setup_without_a_pullback_is_risk_lt_min_not_no_pullback(monkeypatch, d, px, ext, close):
    run = _arm(monkeypatch, _recipe(), d, px, ext, close)               # the limit lies beyond the close
    assert dict(run.funnel) == {RISK_LT_MIN: 1}
    wide = _arm(monkeypatch, _recipe(), d, px, 99.0 if d == 1 else 201.2, close)
    assert dict(wide.funnel) == {"NO_PULLBACK": 1}


def test_tight_setup_never_reaches_the_targets(monkeypatch):
    for miss in ("RR_LT_MIN", "NO_TARGET"):
        run = _arm(monkeypatch, _recipe(), 1, 100.0, 99.6, 101.0, targets=_Targets(miss))
        assert dict(run.funnel) == {RISK_LT_MIN: 1} and run.targets.calls == 0
        wide = _arm(monkeypatch, _recipe(), 1, 100.0, 99.0, 101.0, targets=_Targets(miss))
        assert dict(wide.funnel) == {miss: 1} and wide.targets.calls == 1


def test_tight_setup_never_calls_the_forecaster(monkeypatch):
    recipe = _recipe(kronos=dict(KRONOS))
    fake = _Fake()
    kf = KronosFilter(Kronos(**KRONOS), _hourly(), "SOLUSDT", fake)
    run = _arm(monkeypatch, recipe, 1, 100.0, 99.6, 101.0, kronos=kf)
    assert dict(run.funnel) == {RISK_LT_MIN: 1} and fake.calls == []
    wide = _arm(monkeypatch, recipe, 1, 100.0, 99.0, 101.0, kronos=kf)  # control: a wide stop reaches the model
    assert dict(wide.funnel) == {"ARMED": 1} and len(fake.calls) == 1


def test_dup_or_cap_still_comes_first_for_structure_none(monkeypatch):
    full = [Cand(1, k, 100.0, 99.0, 103.0, 105.0, 0, "x") for k in range(6)]          # max_pending 6
    run = _arm(monkeypatch, _recipe(), 1, 100.0, 99.6, 101.0, cands=full)
    assert dict(run.funnel) == {"DUP_OR_CAP": 1} and len(run.cands) == 6
    dup = [Cand(1, 7, 100.0, 99.0, 103.0, 105.0, 0, "x")]                              # same trigger key
    assert dict(_arm(monkeypatch, _recipe(), 1, 100.0, 99.6, 101.0, cands=dup).funnel) == {"DUP_OR_CAP": 1}


def test_cap_comes_after_for_structure_choch(monkeypatch):
    full = [Cand(-1, k, 100.0, 101.0, 97.0, 95.0, 0, "x") for k in range(6)]
    recipe = _recipe("sweep_1h")
    run = _arm(monkeypatch, recipe, 1, 100.0, 99.6, 101.0, cands=full)
    assert dict(run.funnel) == {RISK_LT_MIN: 1} and len(run.cands) == 6
    assert dict(_arm(monkeypatch, recipe, 1, 100.0, 99.0, 101.0, cands=full).funnel) == {"CAP": 1}


def test_atr_warm_up_comes_first(monkeypatch):
    recipe = _recipe(sl={"anchor": "min_ext_zone", "buffer_pct": None, "buffer_atr": 0.5})
    run = _arm(monkeypatch, recipe, 1, 100.0, 99.6, 101.0, atr=math.nan)     # ATR(14) not warmed up yet
    assert dict(run.funnel) == {"ATR_NA": 1}
    run = _arm(monkeypatch, recipe, 1, 100.0, 99.9, 101.0, atr=0.4)          # stop 99.9 - 0.2 = 99.7: 0.3 %
    assert dict(run.funnel) == {RISK_LT_MIN: 1}


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with("wick_4h", 0.5))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "5m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="5m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_min_risk_pct_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(ROOT / "recipes" / f"{name}.yaml"), parse_recipe(_with(name, None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert RISK_LT_MIN not in b.funnel


@pytest.mark.parametrize("name", RECIPES)
def test_every_trade_risks_at_least_min_risk_pct(name):
    base, on = load_recipe(ROOT / "recipes" / f"{name}.yaml"), parse_recipe(_with(name, 0.5))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    vetoed = 0
    for symbol in SYMBOLS:                      # on the pin recipes only one of the two slices has a tight setup
        data = _data(base, cfg.entry_tf, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert all(abs(t.entry - t.sl) * 100 / t.entry >= 0.5 for t in b.trades), symbol
        assert b.funnel["SEEN"] == a.funnel["SEEN"], symbol                # the same setups reach the funnel
        vetoed += b.funnel.get(RISK_LT_MIN, 0)
    assert vetoed > 0


# ---- look-ahead ----------------------------------------------------------------------------------------------------

LOOKAHEAD = [("wick_4h", "5m"), ("pin_fvg_touch", "5m")]       # the request's two families, at the hypothesis TF
CUTS = 20                                                       # per recipe and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _decisions(monkeypatch, rec, cfg, data, symbol):
    """Per ``_Run.arm`` call: (arming bar, dir, setup key, (limit, stop, part output) or None, funnel key)."""
    log, seen = [], {}
    with monkeypatch.context() as m:
        arm, part = core._Run.arm, core.min_risk

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, seen.get("risk"), key))

        def part_spy(min_pct, px, stop):
            out = part(min_pct, px, stop)
            seen["risk"] = (float(px), float(stop), out)
            return out

        m.setattr(core._Run, "arm", arm_spy)
        m.setattr(core, "min_risk", part_spy)
        run_symbol(rec, cfg, data, symbol)
    return log


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the arming bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_risk_decision_does_not_depend_on_later_bars(monkeypatch, name, tf):
    """Cut right after the close of arming bars (and a grid): every arming decision up to the cut is unchanged."""
    rec = parse_recipe(_with(name, 0.5))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = _decisions(monkeypatch, rec, cfg, data, symbol)
        decided = sorted({d[0] for d in full if d[4] in (RISK_LT_MIN, "ARMED")})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        for k in cuts:
            part = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update(d[4] for d in want if d[0] == k)
    assert on_cut[RISK_LT_MIN] > 0 and on_cut["ARMED"] > 0, on_cut      # decided on the cut bar itself
