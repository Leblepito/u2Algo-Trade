"""Part ``tp.single_target`` (H-e1-i8-5m-1): arm only setups whose picked TP2 does not exist.

In ``core._Run.arm`` on the closed arming bar i, right after ``Targets.pick`` returned a TP1 without a miss (so after
RR_LT_MIN / NO_TARGET) and before RR_GT_MAX and the Kronos check: when ``tp.single_target`` is true and the picked TP2
is not nan (nearest_strict: the nearest pool level strictly past TP1 in the trade direction among the levels past
max/min(limit, close); first_meeting_rr: legacy ``pick_targets`` tp2) -> funnel ``TP2_PRESENT``, not armed (no ARMED
count or event, no slot in ``cands``, the forecaster is never asked). Every armed setup then has tp2 = nan, so every
fill is single-target and exits 100 % at TP1 / SL / BE / MAX_HOLD. Absent, null or false it is off and left out of
``recipe_hash``."""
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
from u2algo.engine.core import RunConfig, hours_to_bars, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts import entry as entry_part
from u2algo.parts import tp as tp_part
from u2algo.parts.entry import Zone
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.tp import RR_GT_MAX, TP2_PRESENT, Targets, fill_targets, tp2_present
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
    "e1-i6-s3-regime-1": "97cc0c02167c", "e1-i6-s3-regime-2": "de3f5dd33897",
    "e1-i7-comparator-3": "d2d7b48492bf", "e1-i7-e2-trade-mgmt-1": "422126d4fe6c",
    "e1-i7-e2-trade-mgmt-2": "a8a3e5756aa6", "e1-i7-s2-levels-1": "cef189379fff",
    "e1-i7-s2-levels-2": "e8824856568a", "e1-i7-s3-regime-1": "476373d801e0", "e1-i7-s3-regime-2": "4b2b7f44675f"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
CHAMPION = "e1-i2-e1-sizing-2"                          # the 5m champion (nearest_strict) = base of challenger 1
# the request's two challengers = their bases + tp.single_target true
BASES = {"e1-i8-s2-levels-1": GEN / f"{CHAMPION}.yaml", "e1-i8-s2-levels-2": GEN / "e1-i7-comparator-3.yaml"}
BASE_HASHES = {"e1-i8-s2-levels-1": "39b39faeef6a", "e1-i8-s2-levels-2": "d2d7b48492bf"}
TF = "5m"
H, M15 = TF_MS["1h"], TF_MS["15m"]
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC: Kronos forecasts allowed from here
KRONOS = {"tf": "1h", "lookback": 48, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}
ABSENT = object()                                       # _recipe: leave the key out of the tp block
LIQ = ("HTF_LIQ", "LIQ", "EQ")                          # the champion's pool
OB_BB_FVG = ("OB", "BB", "FVG")                         # wick_4h's pool


def _path(name):
    return GEN / f"{name}.yaml" if name.startswith("e1-") else ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    if value is ABSENT:
        raw["tp"].pop("single_target", None)
    else:
        raw["tp"]["single_target"] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_single_target_loads_from_the_tp_block():
    assert parse_recipe(_with(_path("wick_4h"), True)).tp.single_target is True
    assert parse_recipe(_with(_path("wick_4h"), False)).tp.single_target is False
    r = parse_recipe(_with(_path(CHAMPION), True)).tp
    assert (r.pick, r.pool, r.min_rr, r.single_target) == ("nearest_strict", LIQ, 1.8, True)


def test_single_target_is_keyword_only_and_defaults_to_off():
    """The earlier fields keep their positions (``max_rr`` stays the last field and the fifth positional argument)."""
    assert TakeProfit(pick="nearest_strict", pool=("LIQ",), source_tf="entry", min_rr=1.8).single_target is None
    tp = TakeProfit("nearest_strict", ("LIQ",), "entry", 1.8, 3.0, single_target=True)
    assert (tp.max_rr, tp.single_target) == (3.0, True)
    with pytest.raises(TypeError):
        TakeProfit("nearest_strict", ("LIQ",), "entry", 1.8, 3.0, True)
    assert [f.name for f in dataclasses.fields(TakeProfit)] == ["pick", "pool", "source_tf", "min_rr", "single_target",
                                                                "max_rr"]


@pytest.mark.parametrize("name", RECIPES + [CHAMPION])
def test_absent_and_null_key_load_as_none(name):
    raw = _raw(_path(name))
    assert "single_target" not in raw["tp"]
    assert parse_recipe(raw).tp.single_target is None
    assert parse_recipe(_with(_path(name), None)).tp.single_target is None


@pytest.mark.parametrize("bad", ["yes", "true", 1, 0, 1.0, [True], {"on": True}])
def test_non_bool_single_target_rejected(bad):
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path("wick_4h"), bad))
    assert f"tp.single_target: expected true/false, got {bad!r}" in str(e.value)


def test_invalid_single_target_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), "yes")
    raw["lifecycle"]["max_pending"] = True
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "tp.single_target: expected true/false" in str(e.value) and "lifecycle.max_pending" in str(e.value)


def test_the_other_tp_keys_stay_required_and_unknown_keys_rejected():
    raw = _with(_path("wick_4h"), True)
    del raw["tp"]["min_rr"]
    with pytest.raises(ValueError, match=r"tp\.min_rr: missing key"):
        parse_recipe(raw)
    raw = _with(_path("wick_4h"), True)
    raw["tp"]["single_targets"] = True
    with pytest.raises(ValueError, match=r"tp\.single_targets: unknown key"):
        parse_recipe(raw)


@pytest.mark.parametrize("name", RECIPES)
def test_unset_single_target_keeps_the_pinned_hash(name):
    absent, null, false = (parse_recipe(_with(_path(name), v)) for v in (ABSENT, None, False))
    assert recipe_hash(load_recipe(_path(name))) == PINNED_HASHES[name]
    assert recipe_hash(absent) == recipe_hash(null) == recipe_hash(false) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.tp == null.tp


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    path = GEN / f"{name}.yaml"
    assert recipe_hash(load_recipe(path)) == GEN_HASHES[name]
    assert {recipe_hash(parse_recipe(_with(path, v))) for v in (ABSENT, None, False)} == {GEN_HASHES[name]}


@pytest.mark.parametrize("path", sorted((ROOT / "recipes").glob("*.yaml")) + sorted(GEN.glob("*.yaml")),
                         ids=lambda p: p.stem)
def test_every_recipe_on_disk_hashes_as_without_the_key(path):
    """Also the uncommitted ones of this iteration; a file that does not load yet (it waits for another part) or that
    sets the key (it changes the logic) is skipped."""
    raw = _raw(path)
    if (raw.get("tp") or {}).get("single_target") is True:
        pytest.skip(f"{path.name} sets tp.single_target")
    try:
        r = load_recipe(path)
    except ValueError as e:
        pytest.skip(f"{path.name} does not load here: {e}")
    assert {recipe_hash(parse_recipe(_with(path, v))) for v in (ABSENT, None, False)} == {recipe_hash(r)}


@pytest.mark.parametrize("name", RECIPES + [CHAMPION, "e1-i7-comparator-3"])
def test_set_single_target_is_logic_for_the_hash_and_the_diff(name):
    base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), True))
    assert recipe_hash(on) != recipe_hash(base)
    assert diff_recipes(base, on) == [("tp.single_target", None, True)]
    assert diff_recipes(on, base) == [("tp.single_target", True, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), True))) == recipe_hash(on)


def test_single_target_needs_no_extra_interval():
    for name in RECIPES:
        base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), True))
        assert required_intervals(on, LEGACY_TF[name]) == required_intervals(base, LEGACY_TF[name])


def test_single_target_works_with_max_rr_and_tp1_at_r():
    raw = _with(_path("wick_4h"), True)
    raw["tp"]["max_rr"] = 2.0
    raw["lifecycle"]["tp1_at_r"] = 1.0
    r = parse_recipe(raw)
    assert (r.tp.single_target, r.tp.max_rr, r.lifecycle.tp1_at_r) == (True, 2.0, 1.0)


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_single_target(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base, rec = load_recipe(BASES[name]), load_recipe(path)
    assert recipe_hash(base) == BASE_HASHES[name] and rec.tp.single_target is True
    assert diff_recipes(base, rec) == [("name", base.name, name), ("tp.single_target", None, True)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [f'name: "{base.name}" -> "{name}"',
                                                        "tp.single_target: null -> true"]


# ---- the part ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("single_target", [None, False])
@pytest.mark.parametrize("tp2", [107.0, 93.0, math.nan])
def test_off_never_rejects(single_target, tp2):
    assert tp2_present(single_target, tp2) is None


@pytest.mark.parametrize("tp2, want", [(107.0, TP2_PRESENT), (93.0, TP2_PRESENT), (0.5101, TP2_PRESENT),
                                       (math.nan, None), (float("nan"), None)])
def test_on_rejects_exactly_a_picked_tp2(tp2, want):
    assert tp2_present(True, tp2) == want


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


def _recipe(single_target=True, pick="nearest_strict", pool=LIQ, min_rr=1.8, max_rr=None, max_pending=6,
            tp1_at_r=None, **filters):
    """wick_4h with the given tp block; the stop is the setup extreme exactly (anchor ext, 0 %)."""
    raw = _raw(_path("wick_4h"))
    raw["sl"] = {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["tp"].update(pick=pick, pool=list(pool), min_rr=min_rr)
    if single_target is not ABSENT:
        raw["tp"]["single_target"] = single_target
    if max_rr is not None:
        raw["tp"]["max_rr"] = max_rr
    if tp1_at_r is not None:
        raw["lifecycle"]["tp1_at_r"] = tp1_at_r
    raw["lifecycle"]["max_pending"] = max_pending
    raw["filters"] = dict(filters)
    return parse_recipe(raw)


def _targets(monkeypatch, recipe, pools):
    """A real ``Targets`` of ``recipe`` whose (price, tag) pool is the next of ``pools`` on each ``pick``."""
    it = iter(pools)
    monkeypatch.setattr(tp_part, "tp_levels", lambda ch, j, d, with_liq, bsl, ssl: list(next(it)))
    tg = Targets.__new__(Targets)
    tg.cfg, tg.pool, tg.with_liq, tg.src, tg.j = recipe.tp, set(recipe.tp.pool), False, None, None
    tg.bsl = tg.ssl = np.full(8, math.nan)
    return tg


def _run(monkeypatch, recipe, pools, d=1, n=1, close=None, kronos=None, cands=()):
    """A stub run on n closed 15m bars; zone limit 100, close 100.5 (long) / 99.5 (short) unless given."""
    zone = Zone(100.0, 99.9, 100.0) if d == 1 else Zone(100.1, 100.0, 100.0)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M15, kronos
    cl = 100.0 + 0.5 * d if close is None else close
    run.ch = SimpleNamespace(t=T0 + 80 * H + np.arange(n, dtype=np.int64) * M15, c=np.full(n, cl), atr14=np.ones(n))
    run.funnel, run.cands, run.pending, run.events = Counter(), list(cands), [], []
    run.targets = _targets(monkeypatch, recipe, pools)
    return run


def _setup(d=1, key=7):
    return Setup(dir=d, key=key, ext=100.0 - d, anchor_t=0, reg_i=0, act_i=0, win_i=0)    # stop 99 / 101: risk 1


def _arm(monkeypatch, recipe, levels, d=1, close=None, kronos=None):
    run = _run(monkeypatch, recipe, [levels], d, close=close, kronos=kronos)
    run.arm(0, _setup(d), None)
    return run


def _armed(run):
    [cd] = run.cands
    [ev] = run.events
    return cd, ev


def _rejected(run):
    return dict(run.funnel) == {TP2_PRESENT: 1} and run.cands == [] and run.events == []


def test_case1_long_nearest_strict_tp2_present_does_not_arm(monkeypatch):
    run = _arm(monkeypatch, _recipe(), [(104.0, "LIQ"), (107.0, "HTF_LIQ")])
    assert _rejected(run)
    assert run.funnel["ARMED"] == 0


def test_case2_long_without_tp2_arms_and_closes_all_at_tp1(monkeypatch):
    run = _arm(monkeypatch, _recipe(), [(104.0, "LIQ")])
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1}
    assert (cd.dir, cd.limit, cd.sl, cd.tp1, cd.created, cd.trig_t) == (1, 100.0, 99.0, 104.0, 0, 7)
    assert math.isnan(cd.tp2)
    assert ev == {"kind": "ARMED", "t": T0 + 80 * H, "dir": 1, "limit": 100.0, "sl": 99.0, "tp1": 104.0,
                  "tp2": None, "src": "break_window_ob_bb"}


@pytest.mark.parametrize("d", [1, -1])
def test_case2_fill_closes_100_pct_at_tp1(monkeypatch, d):
    """The full bar loop: arm on bar 0, fill on bar 1 (through the limit, stop untouched), TP1 traded on bar 2."""
    tp1 = 100.0 + 4.0 * d
    run = _run(monkeypatch, _recipe(), [[(tp1, "LIQ")]], d, n=4)
    hi, lo = np.array([100.6, 99.8, 104.5, 104.6]), np.array([100.3, 99.2, 100.2, 104.1])     # the long path
    run.ch.h, run.ch.l = (hi, lo) if d == 1 else (200.0 - lo, 200.0 - hi)                    # short: mirrored at 100
    run.ch.c = 100.0 + d * np.array([0.5, -0.2, 4.2, 4.4])
    run.setups, run.bias, run.session = [_setup(d)], None, None
    run.expiry, run.window = hours_to_bars(24, "15m"), 0.0
    res = run.run("SOLUSDT")
    [t] = res.trades
    assert (t.dir, t.entry, t.sl, t.tp1, t.why, t.r, t.legs, t.bars_held) == (d, 100.0, 100.0 - d, tp1, "TP1", 4.0,
                                                                              [(1.0, "maker")], 1)
    assert math.isnan(t.tp2)
    assert [e["kind"] for e in res.events] == ["ARMED", "FILLED", "CLOSED"]          # no partial TP1 event
    assert res.events[1]["tp2"] is None and res.events[2]["tp2"] is None and res.events[2]["why"] == "TP1"
    assert {k: res.funnel[k] for k in ("ARMED", "FILLED")} == {"ARMED": 1, "FILLED": 1}
    assert TP2_PRESENT not in res.funnel


@pytest.mark.parametrize("off", [ABSENT, None, False])
def test_case3_off_arms_the_picked_pair_as_today(monkeypatch, off):
    levels = [(104.0, "LIQ"), (107.0, "HTF_LIQ")]
    run = _arm(monkeypatch, _recipe(single_target=off), levels)
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1} and (cd.tp1, cd.tp2) == (104.0, 107.0)
    assert (ev["tp1"], ev["tp2"]) == (104.0, 107.0)
    absent = _arm(monkeypatch, _recipe(single_target=ABSENT), levels)
    assert run.cands == absent.cands and run.events == absent.events and run.funnel == absent.funnel


def test_case4_short_nearest_strict(monkeypatch):
    run = _arm(monkeypatch, _recipe(), [(96.0, "LIQ"), (93.0, "EQ")], -1, close=99.5)
    assert _rejected(run)
    run = _arm(monkeypatch, _recipe(), [(96.0, "LIQ"), (102.0, "LIQ")], -1, close=99.5)   # 102 is not below the ref
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1}
    assert (cd.dir, cd.limit, cd.sl, cd.tp1) == (-1, 100.0, 101.0, 96.0) and math.isnan(cd.tp2) and ev["tp2"] is None


def test_case5_first_meeting_rr(monkeypatch):
    rec = _recipe(pick="first_meeting_rr", pool=OB_BB_FVG, min_rr=1.5)
    run = _arm(monkeypatch, rec, [(101.0, "OB"), (102.0, "FVG"), (103.0, "BB")], close=100.2)
    assert _rejected(run)
    off = _arm(monkeypatch, _recipe(single_target=ABSENT, pick="first_meeting_rr", pool=OB_BB_FVG, min_rr=1.5),
               [(101.0, "OB"), (102.0, "FVG"), (103.0, "BB")], close=100.2)
    cd, _ = _armed(off)
    assert (cd.tp1, cd.tp2) == (102.0, 103.0)                         # control: the picked pair
    run = _arm(monkeypatch, rec, [(101.0, "OB"), (102.0, "FVG")], close=100.2)          # 101 lies before TP1
    cd, ev = _armed(run)
    assert dict(run.funnel) == {"ARMED": 1} and cd.tp1 == 102.0 and math.isnan(cd.tp2) and ev["tp2"] is None


def test_first_meeting_rr_short(monkeypatch):
    rec = _recipe(pick="first_meeting_rr", pool=OB_BB_FVG, min_rr=1.5)
    run = _arm(monkeypatch, rec, [(99.0, "OB"), (98.0, "FVG"), (97.0, "BB")], -1, close=99.8)
    assert _rejected(run)
    run = _arm(monkeypatch, rec, [(99.0, "OB"), (98.0, "FVG"), (101.0, "BB")], -1, close=99.8)
    cd, _ = _armed(run)
    assert (cd.tp1, math.isnan(cd.tp2)) == (98.0, True)


@pytest.mark.parametrize("d", [1, -1])
def test_case6_funnel_order(monkeypatch, d):
    def lv(*rs):
        return [(100.0 + d * r, "LIQ") for r in rs]

    for pick in ("nearest_strict", "first_meeting_rr"):                # no level >= min_rr: RR_LT_MIN
        run = _arm(monkeypatch, _recipe(pick=pick), lv(1.0, 1.5), d)
        assert dict(run.funnel) == {"RR_LT_MIN": 1} and run.cands == []
    run = _arm(monkeypatch, _recipe(), lv(-0.5, 0.3), d)               # no level past the ref (close 100 +/- 0.5)
    assert dict(run.funnel) == {"NO_TARGET": 1} and run.cands == []
    run = _arm(monkeypatch, _recipe(), [], d)
    assert dict(run.funnel) == {"NO_TARGET": 1}
    run = _arm(monkeypatch, _recipe(max_rr=3.0), lv(4.0, 7.0), d)      # TP2 present and TP1 beyond max_rr: once
    assert _rejected(run) and run.funnel[RR_GT_MAX] == 0
    run = _arm(monkeypatch, _recipe(max_rr=3.0), lv(4.0), d)           # TP2 nan and TP1 beyond max_rr
    assert dict(run.funnel) == {RR_GT_MAX: 1} and run.cands == []
    run = _arm(monkeypatch, _recipe(max_rr=5.0), lv(4.0), d)           # TP2 nan and TP1 within max_rr: arms
    assert dict(run.funnel) == {"ARMED": 1}


def test_case7_tp2_present_never_reaches_kronos(monkeypatch):
    recipe = _recipe(kronos=dict(KRONOS))
    calls = []
    check = KronosFilter.check

    def spy(self, at_ms, d):
        calls.append((at_ms, d))
        return check(self, at_ms, d)

    monkeypatch.setattr(KronosFilter, "check", spy)
    fake = _Fake()
    kf = KronosFilter(Kronos(**KRONOS), _hourly(), "SOLUSDT", fake)
    run = _arm(monkeypatch, recipe, [(104.0, "LIQ"), (107.0, "HTF_LIQ")], kronos=kf)
    assert _rejected(run) and calls == [] and fake.calls == []
    assert not any(k.startswith("KRONOS") for k in run.funnel)
    ok = _arm(monkeypatch, recipe, [(104.0, "LIQ")], kronos=kf)          # control: without a TP2 the model is asked
    assert dict(ok.funnel) == {"ARMED": 1} and calls == [(T0 + 80 * H + M15, 1)] and len(fake.calls) == 1


def test_earlier_vetoes_still_come_first(monkeypatch):
    full = [Cand(1, k, 100.0, 99.0, 104.0, math.nan, 0, "x") for k in range(6)]        # max_pending 6
    run = _run(monkeypatch, _recipe(), [[(104.0, "LIQ"), (107.0, "LIQ")]], cands=full)
    run.arm(0, _setup(), None)
    assert dict(run.funnel) == {"DUP_OR_CAP": 1} and len(run.cands) == 6
    run = _run(monkeypatch, _recipe(min_risk_pct=1.5), [[(104.0, "LIQ"), (107.0, "LIQ")]])   # risk 1 % < 1.5 %
    run.arm(0, _setup(), None)
    assert dict(run.funnel) == {"RISK_LT_MIN": 1}


@pytest.mark.parametrize("n", [1, 2])                                 # the later setup on the same / the next bar
def test_a_rejected_setup_frees_its_slot(monkeypatch, n):
    pools = [[(104.0, "LIQ"), (107.0, "LIQ")], [(104.0, "LIQ")]]
    run = _run(monkeypatch, _recipe(max_pending=1), pools, n=n)
    run.arm(0, _setup(key=7), None)
    run.arm(n - 1, _setup(key=8), None)
    assert dict(run.funnel) == {TP2_PRESENT: 1, "ARMED": 1}
    [cd] = run.cands
    assert (cd.trig_t, cd.tp1, cd.created) == (8, 104.0, n - 1) and math.isnan(cd.tp2)
    off = _run(monkeypatch, _recipe(single_target=ABSENT, max_pending=1), pools, n=n)  # control: the slot is taken
    off.arm(0, _setup(key=7), None)
    off.arm(n - 1, _setup(key=8), None)
    assert dict(off.funnel) == {"ARMED": 1, "DUP_OR_CAP": 1}
    [cd] = off.cands
    assert (cd.trig_t, cd.tp1, cd.tp2) == (7, 104.0, 107.0)


def test_an_armed_setup_fills_as_before_with_tp1_at_r(monkeypatch):
    run = _arm(monkeypatch, _recipe(tp1_at_r=1.0), [(104.0, "LIQ")])
    cd, ev = _armed(run)
    assert (ev["tp1"], ev["tp2"]) == (104.0, None)                    # ARMED: the picked TP1, no TP2
    assert fill_targets(1.0, cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2) == (101.0, 104.0)
    assert _rejected(_arm(monkeypatch, _recipe(tp1_at_r=1.0), [(104.0, "LIQ"), (107.0, "LIQ")]))


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path(CHAMPION), True))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, TF, "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf=TF), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {} and res.events == []


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_warm_up_bars_give_no_arming(symbol):
    rec = parse_recipe(_with(_path(CHAMPION), True))
    data = _data(rec, TF, symbol)
    cut = int(data[TF].index[20]) + TF_MS[TF]                         # 21 entry bars: no setup has formed yet
    res = run_symbol(rec, RunConfig(entry_tf=TF), _truncate(data, cut), symbol)
    assert res.trades == [] and res.events == []
    assert res.funnel.get("ARMED", 0) == res.funnel.get(TP2_PRESENT, 0) == 0


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES + [CHAMPION, "e1-i7-comparator-3"])
@pytest.mark.parametrize("off", [None, False])
def test_off_runs_as_the_recipe_without_the_key(name, symbol, off):
    base, rec = load_recipe(_path(name)), parse_recipe(_with(_path(name), off))
    tf = LEGACY_TF.get(name, TF)
    cfg = RunConfig(entry_tf=tf)
    data = _data(base, tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(rec, cfg, data, symbol)
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events and TP2_PRESENT not in b.funnel


# the request bases at the hypothesis TF (5m), the nearest_strict champion family and the first_meeting_rr families
ENGINE = [(CHAMPION, "5m"), ("wick_4h", "5m"), ("wick_4h", "15m"), ("sweep_1h", "15m"), ("pin_fvg_touch", "5m")]
_AFTER_ARMING = {"ARMED", TP2_PRESENT, "FILLED", "EXPIRED", "MISSED", "BIAS_FLIP", "SKIPPED", "OFF_SESSION"}


@pytest.mark.parametrize("name, tf", ENGINE)
def test_on_removes_exactly_the_two_target_arms(name, tf):
    base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), True))
    seen = Counter()
    for symbol in SYMBOLS:
        cfg = RunConfig(entry_tf=tf)
        data = _data(base, tf, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        arm_a = [e for e in a.events if e["kind"] == "ARMED"]
        arm_b = [e for e in b.events if e["kind"] == "ARMED"]
        assert a.funnel.get("DUP_OR_CAP", 0) == a.funnel.get("CAP", 0) == 0, symbol     # no slot freed changes it
        assert arm_b == [e for e in arm_a if e["tp2"] is None], symbol
        assert b.funnel.get("ARMED", 0) == len(arm_b) and a.funnel["SEEN"] == b.funnel["SEEN"], symbol
        assert b.funnel.get(TP2_PRESENT, 0) == sum(e["tp2"] is not None for e in arm_a), symbol
        assert {k: v for k, v in a.funnel.items() if k not in _AFTER_ARMING} == \
            {k: v for k, v in b.funnel.items() if k not in _AFTER_ARMING}, symbol
        assert all(math.isnan(t.tp2) and t.why in ("TP1", "SL", "BE", "MAX_HOLD") and len(t.legs) == 1
                   for t in b.trades), symbol
        assert all(e["tp2"] is None for e in b.events if e["kind"] == "FILLED"), symbol
        assert not any(e["kind"] == "TP1" for e in b.events), symbol                 # no partial exits
        seen[TP2_PRESENT] += b.funnel.get(TP2_PRESENT, 0)
        seen["armed"] += len(arm_b)
        seen.update(f"dir{e['dir']}" for e in arm_a if e["tp2"] is not None)
    assert seen[TP2_PRESENT] > 0, seen
    if (name, tf) != ("pin_fvg_touch", "5m"):                    # its fixture arms carry a TP2 only
        assert seen["armed"] > 0, seen
    if name == CHAMPION:                                         # the request base at the hypothesis TF
        assert seen["dir1"] > 0 and seen["dir-1"] > 0, seen      # both directions rejected


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per recipe and fixture
LOOKAHEAD = [(CHAMPION, "5m"), ("wick_4h", "15m")]              # nearest_strict at the hypothesis TF; first_meeting_rr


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
    """Per ``_Run.arm`` call: (arming bar, dir, setup key, (picked tp2 or None, part output) or None, funnel key), and
    the run's ARMED events."""
    log, seen = [], {}
    with monkeypatch.context() as m:
        arm, part = core._Run.arm, core.tp2_present

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, seen.get("tp2"), key))

        def part_spy(single_target, tp2):
            out = part(single_target, tp2)
            seen["tp2"] = (None if math.isnan(tp2) else float(tp2), out)
            return out

        m.setattr(core._Run, "arm", arm_spy)
        m.setattr(core, "tp2_present", part_spy)
        res = run_symbol(rec, cfg, data, symbol)
    return log, [e for e in res.events if e["kind"] == "ARMED"]


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_tp2_decision_does_not_depend_on_later_bars(monkeypatch, name, tf):
    """Cut right after the close of deciding bars (and a grid): every arming decision up to the cut is unchanged."""
    rec = parse_recipe(_with(_path(name), True))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full, armed = _decisions(monkeypatch, rec, cfg, data, symbol)
        decided = sorted({d[0] for d in full if d[4] in (TP2_PRESENT, "ARMED")})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        assert all((d[3] is not None) == (d[4] in (TP2_PRESENT, "ARMED")) for d in full), symbol
        assert all((d[3][1] == TP2_PRESENT) == (d[4] == TP2_PRESENT) for d in full if d[3] is not None), symbol
        for k in cuts:
            part, part_armed = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            assert part == [d for d in full if d[0] <= k], (symbol, k)
            assert part_armed == [e for e in armed if e["t"] <= int(t[k])], (symbol, k)
            on_cut.update(d[4] for d in full if d[0] == k)
    assert on_cut[TP2_PRESENT] > 0 and on_cut["ARMED"] > 0, on_cut      # decided on the cut bar itself
