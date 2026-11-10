"""Part ``tp.max_rr`` (H-e1-i7-15m-1): a ceiling on the picked TP1's R:R at arming.

In ``core._Run.arm`` on the closed entry bar i, right after ``Targets.pick`` returned a TP1 without a miss (so after
RR_LT_MIN / NO_TARGET) and before the Kronos check, with the same limit, stop and picked TP1 that ``tp.min_rr`` uses:
|tp1 - limit| strictly above max_rr * |limit - stop| -> funnel ``RR_GT_MAX``, not armed (no ARMED count or event, no
slot in ``cands``); otherwise arming is unchanged (the same tp1 / tp2; ``fill_targets`` and ``lifecycle.tp1_at_r`` as
before). Both picks: under first_meeting_rr a reject means the pool has no level between min_rr and max_rr R; under
nearest_strict the nearest level must lie in (min_rr, max_rr]. Unset (absent or null) it is off and left out of
``recipe_hash``; set, it needs max_rr > 0 and max_rr > tp.min_rr."""
import copy
import dataclasses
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
from u2algo.parts import tp as tp_part
from u2algo.parts.entry import Zone
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.tp import RR_GT_MAX, Targets, fill_targets, rr_gt_max
from u2algo.parts.trigger import Setup
from u2algo.recipe import Kronos, TakeProfit, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
GEN_HASHES = {                                          # `python -m u2algo validate` of every committed gen recipe
    "e1-i1-c2-fvg-ob-1": "6257b5250826", "e1-i1-c2-fvg-ob-2": "1280269ec1f5", "e1-i1-e1-sizing-1": "418cd18c0cb2",
    "e1-i1-e1-sizing-2": "a002af099332", "e1-i1-s2-levels-1": "1e6e43e4edee", "e1-i1-s2-levels-2": "2068b611c311",
    "e1-i2-c1-patterns-1": "e7366c9d4b6f", "e1-i2-c1-patterns-2": "9e70df3a2882",
    "e1-i2-comparator-1": "91285028e8f5", "e1-i2-comparator-2": "91285028e8f5",
    "e1-i2-e1-sizing-1": "b08932acb30f", "e1-i2-e1-sizing-2": "39b39faeef6a", "e1-i2-s2-levels-1": "75f9a3661029",
    "e1-i3-comparator-3": "7fcda03c9d18", "e1-i3-e1-sizing-1": "d0d81dde2b26", "e1-i3-e1-sizing-2": "779e29e41139",
    "e1-i3-e2-trade-mgmt-1": "65fe21c4b30d", "e1-i3-e2-trade-mgmt-2": "1ed166e16070",
    "e1-i3-s1-structure-1": "504890bcbd21", "e1-i3-s1-structure-2": "eebdca1dff10",
    "e1-i4-c2-fvg-ob-1": "481751f933ec", "e1-i4-c2-fvg-ob-2": "355ca653411f",
    "e1-i4-e2-trade-mgmt-1": "153e3790e1e5", "e1-i4-e2-trade-mgmt-2": "ffa0d290b185",
    "e1-i5-c1-patterns-1": "b469f0baeb63", "e1-i5-c1-patterns-2": "65f345641ff0",
    "e1-i5-comparator-1": "9d695ebed141", "e1-i5-comparator-3": "9d695ebed141",
    "e1-i5-e2-trade-mgmt-1": "1f04b6c7c7f3", "e1-i5-e2-trade-mgmt-2": "5760103b9dab",
    "e1-i6-c3-po3-1": "9497ec18d747", "e1-i6-c3-po3-2": "0a2c53a0f777", "e1-i6-comparator-3": "2d7724ee66d6",
    "e1-i6-e1-sizing-1": "3935bc9bbc89", "e1-i6-e1-sizing-2": "448e3ef43ee0",
    "e1-i6-s3-regime-1": "97cc0c02167c", "e1-i6-s3-regime-2": "de3f5dd33897"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + tp.max_rr 2.0
BASES = {"e1-i7-s2-levels-1": ROOT / "recipes" / "wick_4h.yaml", "e1-i7-s2-levels-2": GEN / "e1-i6-comparator-3.yaml"}
BASE_HASHES = {"e1-i7-s2-levels-1": "2f7ff8bf04e4", "e1-i7-s2-levels-2": "2d7724ee66d6"}
MAX_RR = 2.0
TF = "15m"
H, M15 = TF_MS["1h"], TF_MS["15m"]
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC: Kronos forecasts allowed from here
KRONOS = {"tf": "1h", "lookback": 48, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value, **tp):
    raw = copy.deepcopy(_raw(path))
    raw["tp"]["max_rr"] = value
    raw["tp"].update(tp)
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_max_rr_loads_from_the_tp_block():
    r = parse_recipe(_with(_path("wick_4h"), MAX_RR))
    assert r.tp.max_rr == 2.0 and r.tp.min_rr == 1.5 and r.tp.pick == "first_meeting_rr"
    two = parse_recipe(_with(_path("wick_4h"), 2)).tp.max_rr
    assert two == 2.0 and isinstance(two, float)                                   # an integer is a number
    p = parse_recipe(_with(_path("pin_fvg_touch"), 2.5)).tp
    assert (p.pick, p.min_rr, p.max_rr) == ("nearest_strict", 1.8, 2.5)


def test_max_rr_is_the_last_tp_field_and_defaults_to_off():
    assert TakeProfit(pick="first_meeting_rr", pool=("OB",), source_tf="entry", min_rr=1.5).max_rr is None
    assert TakeProfit("first_meeting_rr", ("OB",), "entry", 1.5, 2.0).max_rr == 2.0
    assert [f.name for f in dataclasses.fields(TakeProfit)][-1] == "max_rr"


def test_absent_key_loads():
    raw = _raw(_path("wick_4h"))
    assert "max_rr" not in raw["tp"]
    assert parse_recipe(raw).tp.max_rr is None


@pytest.mark.parametrize("name", RECIPES)
def test_unset_max_rr_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.tp.max_rr is None and null.tp.max_rr is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.tp == null.tp


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    path = GEN / f"{name}.yaml"
    assert recipe_hash(load_recipe(path)) == recipe_hash(parse_recipe(_with(path, None))) == GEN_HASHES[name]


@pytest.mark.parametrize("path", [_path(n) for n in RECIPES] + [GEN / "e1-i6-comparator-3.yaml"])
def test_set_max_rr_is_logic_for_the_hash_and_the_diff(path):
    base, r = load_recipe(path), parse_recipe(_with(path, MAX_RR))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("tp.max_rr", None, 2.0)]
    assert diff_recipes(r, base) == [("tp.max_rr", 2.0, None)]
    assert recipe_hash(parse_recipe(_with(path, 2.5))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(path, 2.0))) == recipe_hash(r)


@pytest.mark.parametrize("name, value, min_rr", [("wick_4h", 1.5, None), ("wick_4h", 1.0, None),
                                                  ("wick_4h", 2, 2.0), ("wick_4h", 2.0, 2.5),
                                                  ("pin_fvg_touch", 1.8, None), ("pin_fvg_touch", 1.5, None)])
def test_max_rr_at_or_below_min_rr_rejected(name, value, min_rr):
    raw = _with(_path(name), value)
    if min_rr is not None:
        raw["tp"]["min_rr"] = min_rr
    with pytest.raises(ValueError, match=r"tp\.max_rr: must be > tp\.min_rr"):
        parse_recipe(raw)


def test_max_rr_error_text():
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path("wick_4h"), 1.5))
    assert "tp.max_rr: must be > tp.min_rr (1.5), got 1.5" in str(e.value)
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path("pin_fvg_touch"), 1.2))
    assert "tp.max_rr: must be > tp.min_rr (1.8), got 1.2" in str(e.value)


@pytest.mark.parametrize("value, min_rr", [(1.51, 1.5), (2.0, 1.5), (1.81, 1.8), (10, 1.8)])
def test_max_rr_above_min_rr_accepted(value, min_rr):
    raw = _with(_path("wick_4h"), value)
    raw["tp"]["min_rr"] = min_rr
    assert parse_recipe(raw).tp.max_rr == value


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.5])
def test_non_positive_max_rr_rejected(bad):
    with pytest.raises(ValueError, match=r"tp\.max_rr: must be > 0"):
        parse_recipe(_with(_path("wick_4h"), bad))


@pytest.mark.parametrize("bad", ["2", "x", True, False, [2.0], {"r": 2.0}])
def test_non_number_max_rr_rejected(bad):
    with pytest.raises(ValueError, match=r"tp\.max_rr: expected a number"):
        parse_recipe(_with(_path("wick_4h"), bad))


def test_invalid_max_rr_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), "2")
    raw["lifecycle"]["max_pending"] = True
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "tp.max_rr: expected a number" in str(e.value) and "lifecycle.max_pending" in str(e.value)
    raw = _with(_path("wick_4h"), 1.2)
    raw["lifecycle"]["expiry_h"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "tp.max_rr: must be > tp.min_rr" in str(e.value) and "lifecycle.expiry_h" in str(e.value)


def test_the_other_tp_keys_stay_required():
    raw = _with(_path("wick_4h"), MAX_RR)
    del raw["tp"]["min_rr"]
    with pytest.raises(ValueError, match=r"tp\.min_rr: missing key"):
        parse_recipe(raw)
    raw = _with(_path("wick_4h"), MAX_RR)
    raw["tp"]["max_r"] = 2.0
    with pytest.raises(ValueError, match=r"tp\.max_r: unknown key"):
        parse_recipe(raw)


def test_max_rr_works_with_tp1_at_r():
    raw = _with(_path("wick_4h"), MAX_RR)
    raw["lifecycle"]["tp1_at_r"] = 1.0
    r = parse_recipe(raw)
    assert (r.tp.max_rr, r.lifecycle.tp1_at_r) == (2.0, 1.0)


def test_max_rr_needs_no_extra_interval():
    for name in RECIPES:
        base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), MAX_RR))
        assert required_intervals(r, LEGACY_TF[name]) == required_intervals(base, LEGACY_TF[name])


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_max_rr(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base = load_recipe(BASES[name])
    assert recipe_hash(base) == BASE_HASHES[name]
    assert diff_recipes(base, load_recipe(path)) == [("name", base.name, name), ("tp.max_rr", None, 2.0)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [f'name: "{base.name}" -> "{name}"',
                                                        "tp.max_rr: null -> 2.0"]


def test_cli_diff_lists_max_rr(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("wick_4h"), MAX_RR), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("wick_4h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["tp.max_rr: null -> 2.0"]


# ---- the part ------------------------------------------------------------------------------------------------------

def test_off_never_caps():
    assert rr_gt_max(None, 100.0, 99.0, 1000.0) is None and rr_gt_max(None, 100.0, 101.0, 1.0) is None


@pytest.mark.parametrize("max_rr, limit, stop, tp1, want", [
    (2.0, 100.0, 99.0, 102.5, RR_GT_MAX), (2.0, 100.0, 99.0, 101.8, None), (2.0, 100.0, 99.0, 102.0, None),   # long
    (2.0, 100.0, 99.0, 102.001, RR_GT_MAX), (3.0, 100.0, 99.0, 102.5, None),
    (2.0, 100.0, 101.0, 97.5, RR_GT_MAX), (2.0, 100.0, 101.0, 98.2, None), (2.0, 100.0, 101.0, 98.0, None),  # short
    (2.0, 100.0, 101.0, 97.999, RR_GT_MAX),
    (2.0, 100.0, 98.0, 104.0, None), (2.0, 100.0, 98.0, 104.01, RR_GT_MAX),       # R of the original risk (2.0)
    (2.5, 0.5123, 0.5101, 0.5123 + 2.4 * 0.0022, None), (2.5, 0.5123, 0.5101, 0.5123 + 2.6 * 0.0022, RR_GT_MAX),
])
def test_rr_gt_max_rejects_only_a_reward_strictly_above_max_rr_risk(max_rr, limit, stop, tp1, want):
    assert rr_gt_max(max_rr, limit, stop, tp1) == want


# ---- the engine hook (_Run.arm on a stub run with a real Targets on a stubbed pool) ----------------------------------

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


def _recipe(max_rr=MAX_RR, pick="first_meeting_rr", max_pending=6, **filters):
    """wick_4h with ``tp.max_rr``, min_rr 1.5, ``pick``; the stop is the setup extreme exactly (anchor ext, 0 %)."""
    raw = _raw(_path("wick_4h"))
    raw["sl"] = {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["tp"].update(pick=pick, min_rr=1.5, max_rr=max_rr)
    raw["lifecycle"]["max_pending"] = max_pending
    raw["filters"] = dict(filters)
    return parse_recipe(raw)


def _targets(monkeypatch, recipe, pools):
    """A real ``Targets`` of ``recipe`` whose pool is the next of ``pools`` (prices, tagged OB) on each ``pick``."""
    it = iter(pools)
    monkeypatch.setattr(tp_part, "tp_levels",
                        lambda ch, j, d, with_liq, bsl, ssl: [(p, "OB") for p in next(it)])
    tg = Targets.__new__(Targets)
    tg.cfg, tg.pool, tg.with_liq, tg.src, tg.j = recipe.tp, set(recipe.tp.pool), False, None, None
    tg.bsl = tg.ssl = np.full(4, math.nan)
    return tg


def _run(monkeypatch, recipe, pools, d=1, n=1, kronos=None, cands=()):
    """A stub run on n closed 15m bars; zone limit 100, close 100.5 (long) / 99.5 (short)."""
    zone = Zone(100.0, 99.9, 100.0) if d == 1 else Zone(100.1, 100.0, 100.0)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M15, kronos
    run.ch = SimpleNamespace(t=T0 + 80 * H + np.arange(n, dtype=np.int64) * M15, c=np.full(n, 100.0 + 0.5 * d),
                             atr14=np.ones(n))
    run.funnel, run.cands, run.pending, run.events = Counter(), list(cands), [], []
    run.targets = _targets(monkeypatch, recipe, pools)
    return run


def _setup(d=1, key=7):
    return Setup(dir=d, key=key, ext=100.0 - d, anchor_t=0, reg_i=0, act_i=0, win_i=0)    # stop 99 / 101: risk 1


def _arm(monkeypatch, recipe, levels, d=1, kronos=None):
    run = _run(monkeypatch, recipe, [levels], d, kronos=kronos)
    run.arm(0, _setup(d), None)
    return run


def _armed(run):
    [cd] = run.cands
    [ev] = run.events
    return cd, ev


@pytest.mark.parametrize("levels", [[101.2, 102.5], [102.5, 101.2], [102.5, 104.0]])
def test_long_first_meeting_tp1_beyond_max_rr_does_not_arm(monkeypatch, levels):
    run = _arm(monkeypatch, _recipe(), levels)                        # TP1 = 102.5: 2.5R (101.2 is below 1.5R)
    assert dict(run.funnel) == {RR_GT_MAX: 1} and run.cands == [] and run.events == []
    off = _arm(monkeypatch, _recipe(max_rr=None), levels)              # control: the same pick arms without the cap
    cd, _ = _armed(off)
    assert dict(off.funnel) == {"ARMED": 1} and cd.tp1 == 102.5


def test_long_tp1_within_max_rr_arms_as_without_the_key(monkeypatch):
    on, off = (_arm(monkeypatch, _recipe(max_rr=v), [101.8, 103.0]) for v in (MAX_RR, None))
    assert dict(on.funnel) == dict(off.funnel) == {"ARMED": 1}
    cd, ev = _armed(on)
    assert (cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2, cd.created, cd.trig_t) == (1, 100.0, 99.0, 101.8, 103.0, 0, 7)
    assert on.cands == off.cands and on.events == off.events
    assert ev == {"kind": "ARMED", "t": T0 + 80 * H, "dir": 1, "limit": 100.0, "sl": 99.0, "tp1": 101.8,
                  "tp2": 103.0, "src": "break_window_ob_bb"}


@pytest.mark.parametrize("d, levels, tp1, tp2", [(1, [102.0, 103.0], 102.0, 103.0), (1, [102.0], 102.0, None),
                                                  (-1, [98.0, 97.0], 98.0, 97.0)])
def test_tp1_exactly_at_max_rr_arms(monkeypatch, d, levels, tp1, tp2):
    run = _arm(monkeypatch, _recipe(), levels, d)                     # 2.0R: only strictly greater is rejected
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1} and (cd.tp1, ev["tp1"], ev["tp2"]) == (tp1, tp1, tp2)


def test_short_mirror(monkeypatch):
    run = _arm(monkeypatch, _recipe(), [97.5, 96.0], -1)              # TP1 97.5: 2.5R
    assert dict(run.funnel) == {RR_GT_MAX: 1} and run.cands == [] and run.events == []
    run = _arm(monkeypatch, _recipe(), [98.2, 97.0], -1)              # TP1 98.2: 1.8R
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1}
    assert (cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2) == (-1, 100.0, 101.0, 98.2, 97.0) and ev["tp2"] == 97.0


def test_rr_lt_min_comes_first(monkeypatch):
    run = _arm(monkeypatch, _recipe(), [101.2, 101.4])                # no level >= 1.5R
    assert dict(run.funnel) == {"RR_LT_MIN": 1} and run.cands == []
    run = _arm(monkeypatch, _recipe(), [])                            # first_meeting_rr: an empty pool is RR_LT_MIN
    assert dict(run.funnel) == {"RR_LT_MIN": 1}


def test_no_target_comes_first(monkeypatch):
    run = _arm(monkeypatch, _recipe(pick="nearest_strict"), [])
    assert dict(run.funnel) == {"NO_TARGET": 1} and run.cands == []
    run = _arm(monkeypatch, _recipe(pick="nearest_strict"), [99.0, 100.2])   # none beyond the limit and the close
    assert dict(run.funnel) == {"NO_TARGET": 1}


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("r_nearest, r_far, want", [(2.5, 4.0, RR_GT_MAX), (1.4, 2.5, "RR_LT_MIN"),
                                                     (1.5, 1.8, "RR_LT_MIN"), (1.8, 3.0, "ARMED"),
                                                     (2.0, 3.0, "ARMED"), (1.6, 1.9, "ARMED")])
def test_nearest_strict_needs_the_nearest_level_in_min_rr_to_max_rr(monkeypatch, d, r_nearest, r_far, want):
    levels = [100.0 + d * r_far, 100.0 + d * r_nearest]
    run = _arm(monkeypatch, _recipe(pick="nearest_strict"), levels, d)
    assert dict(run.funnel) == {want: 1}
    if want == "ARMED":
        cd, _ = _armed(run)
        assert (cd.tp1, cd.tp2) == (100.0 + d * r_nearest, 100.0 + d * r_far)
    else:
        assert run.cands == [] and run.events == []


def test_capped_setup_never_reaches_kronos(monkeypatch):
    recipe = _recipe(kronos=dict(KRONOS))
    calls = []
    check = KronosFilter.check

    def spy(self, at_ms, d):
        calls.append((at_ms, d))
        return check(self, at_ms, d)

    monkeypatch.setattr(KronosFilter, "check", spy)
    fake = _Fake()
    kf = KronosFilter(Kronos(**KRONOS), _hourly(), "SOLUSDT", fake)
    run = _arm(monkeypatch, recipe, [101.2, 102.5], kronos=kf)
    assert dict(run.funnel) == {RR_GT_MAX: 1} and calls == [] and fake.calls == []
    ok = _arm(monkeypatch, recipe, [101.8, 103.0], kronos=kf)         # control: within the cap the model is asked
    assert dict(ok.funnel) == {"ARMED": 1} and calls == [(T0 + 80 * H + M15, 1)] and len(fake.calls) == 1


def test_earlier_vetoes_still_come_first(monkeypatch):
    full = [Cand(1, k, 100.0, 99.0, 101.8, 103.0, 0, "x") for k in range(6)]          # max_pending 6
    run = _run(monkeypatch, _recipe(), [[102.5]], cands=full)
    run.arm(0, _setup(), None)
    assert dict(run.funnel) == {"DUP_OR_CAP": 1} and len(run.cands) == 6
    run = _run(monkeypatch, _recipe(min_risk_pct=1.5), [[102.5]])                       # risk 1 % < 1.5 %
    run.arm(0, _setup(), None)
    assert dict(run.funnel) == {"RISK_LT_MIN": 1}


@pytest.mark.parametrize("n", [1, 2])                                 # the later setup on the same / the next bar
def test_a_capped_setup_frees_its_slot(monkeypatch, n):
    pools = [[102.5], [101.8, 103.0]]
    run = _run(monkeypatch, _recipe(max_pending=1), pools, n=n)
    run.arm(0, _setup(key=7), None)
    run.arm(n - 1, _setup(key=8), None)
    assert dict(run.funnel) == {RR_GT_MAX: 1, "ARMED": 1}
    [cd] = run.cands
    assert (cd.trig_t, cd.tp1, cd.tp2, cd.created) == (8, 101.8, 103.0, n - 1)
    assert [e["t"] for e in run.events] == [T0 + 80 * H + (n - 1) * M15]
    off = _run(monkeypatch, _recipe(max_rr=None, max_pending=1), pools, n=n)          # control: the slot is taken
    off.arm(0, _setup(key=7), None)
    off.arm(n - 1, _setup(key=8), None)
    assert dict(off.funnel) == {"ARMED": 1, "DUP_OR_CAP": 1}
    [cd] = off.cands
    assert (cd.trig_t, cd.tp1) == (7, 102.5)


def test_an_armed_setup_fills_as_before_with_tp1_at_r(monkeypatch):
    raw = _raw(_path("wick_4h"))
    raw["sl"] = {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["tp"]["max_rr"] = MAX_RR
    raw["lifecycle"]["tp1_at_r"] = 1.0
    raw["filters"] = {}
    run = _arm(monkeypatch, parse_recipe(raw), [101.8, 103.0])
    cd, ev = _armed(run)
    assert (ev["tp1"], ev["tp2"]) == (101.8, 103.0)                                     # ARMED: the picked pair
    assert fill_targets(1.0, cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2) == (101.0, 101.8)


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def _beyond(e, max_rr=MAX_RR):
    """An ARMED event's picked TP1 lies strictly beyond max_rr R of its limit."""
    return abs(e["tp1"] - e["limit"]) > max_rr * abs(e["limit"] - e["sl"])


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path("wick_4h"), MAX_RR))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, TF, "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf=TF), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {} and res.events == []


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_max_rr_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events and RR_GT_MAX not in b.funnel


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", sorted(BASES))
def test_null_max_rr_runs_as_the_request_base(name, symbol):
    base, off = load_recipe(BASES[name]), parse_recipe(_with(BASES[name], None))
    assert recipe_hash(base) == recipe_hash(off) == BASE_HASHES[name]
    cfg = RunConfig(entry_tf=TF)
    data = _data(base, TF, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events and RR_GT_MAX not in b.funnel


# the request base at the hypothesis TF and at 5m, a CHoCH family and a nearest_strict family (no base DUP_OR_CAP /
# CAP on these slices, so no slot is freed and the cap removes exactly the base's arms beyond it)
ENGINE = [("wick_4h", "15m"), ("wick_4h", "5m"), ("sweep_1h", "15m"), ("pin_fvg_touch", "5m")]
_AFTER_ARMING = {"ARMED", RR_GT_MAX, "FILLED", "EXPIRED", "MISSED", "BIAS_FLIP", "SKIPPED", "OFF_SESSION"}


@pytest.mark.parametrize("name, tf", ENGINE)
def test_the_cap_removes_exactly_the_arms_beyond_it(name, tf):
    base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), MAX_RR))
    seen = Counter()
    for symbol in SYMBOLS:
        cfg = RunConfig(entry_tf=tf)
        data = _data(base, tf, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        arm_a = [e for e in a.events if e["kind"] == "ARMED"]
        arm_b = [e for e in b.events if e["kind"] == "ARMED"]
        assert not any(_beyond(e) for e in arm_b), symbol
        assert b.funnel.get("ARMED", 0) == len(arm_b) and a.funnel["SEEN"] == b.funnel["SEEN"], symbol
        assert a.funnel.get("DUP_OR_CAP", 0) == a.funnel.get("CAP", 0) == 0, symbol
        assert arm_b == [e for e in arm_a if not _beyond(e)], symbol
        assert b.funnel.get(RR_GT_MAX, 0) == sum(_beyond(e) for e in arm_a), symbol
        assert {k: v for k, v in a.funnel.items() if k not in _AFTER_ARMING} == \
            {k: v for k, v in b.funnel.items() if k not in _AFTER_ARMING}, symbol
        assert all(abs(t.tp1 - t.entry) <= MAX_RR * abs(t.entry - t.sl) for t in b.trades), symbol
        seen["capped"] += b.funnel.get(RR_GT_MAX, 0)
        seen["armed"] += len(arm_b)
    assert seen["capped"] > 0 and seen["armed"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per recipe and fixture
LOOKAHEAD = [("wick_4h", "15m"), ("sweep_1h", "15m")]           # the request family at the hypothesis TF; a CHoCH one


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


def _decisions(monkeypatch, rec, cfg, data, symbol):
    """Per ``_Run.arm`` call: (arming bar, dir, setup key, (limit, stop, tp1, part output) or None, funnel key)."""
    log, seen = [], {}
    with monkeypatch.context() as m:
        arm, part = core._Run.arm, core.rr_gt_max

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, seen.get("cap"), key))

        def part_spy(max_rr, limit, stop, tp1):
            out = part(max_rr, limit, stop, tp1)
            seen["cap"] = (float(limit), float(stop), float(tp1), out)
            return out

        m.setattr(core._Run, "arm", arm_spy)
        m.setattr(core, "rr_gt_max", part_spy)
        run_symbol(rec, cfg, data, symbol)
    return log


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_cap_decision_does_not_depend_on_later_bars(monkeypatch, name, tf):
    """Cut right after the close of arming bars (and a grid): every arming decision up to the cut is unchanged."""
    rec = parse_recipe(_with(_path(name), MAX_RR))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = _decisions(monkeypatch, rec, cfg, data, symbol)
        decided = sorted({d[0] for d in full if d[4] in (RR_GT_MAX, "ARMED")})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        assert all((d[3] is not None) == (d[4] in (RR_GT_MAX, "ARMED")) for d in full), symbol
        for k in cuts:
            part = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update(d[4] for d in want if d[0] == k)
    assert on_cut[RR_GT_MAX] > 0 and on_cut["ARMED"] > 0, on_cut      # decided on the cut bar itself
