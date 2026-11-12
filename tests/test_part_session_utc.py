"""Part ``filters.session_utc`` (H-e1-i6-15m-2): a resting limit fills only on an entry bar opening inside a UTC window.

``{start_h, end_h}`` (integers, 0 <= start_h < end_h <= 24, no wrap past midnight): the entry bar i opening at ``t``
(ms UTC) is in session when start_h <= (t // HOUR_MS) % 24 < end_h — the hour of ``Trade.hour_utc``. In
``core._Run.advance_cands``, fill branch only: a limit reached on bar i (created < i) on an off-session bar is cancelled
(funnel ``OFF_SESSION``, not fired: no FILLED count, no FILLED event, no trade, and not SKIPPED while a position is
open); an in-window touch fills as before. Expiry, MISSED and BIAS_FLIP of untouched limits, arming, registration, the
pending stage and the position are unchanged. Unset (absent or null) it is off and left out of ``recipe_hash``."""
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
from u2algo.engine.positions import HOUR_MS, reached
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts.filters import OFF_SESSION, off_session
from u2algo.recipe import Filters, Lifecycle, SessionUtc, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.runner.state import id_of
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
    "e1-i5-e2-trade-mgmt-1": "1f04b6c7c7f3", "e1-i5-e2-trade-mgmt-2": "5760103b9dab"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + filters.session_utc {8, 17}
BASES = {"e1-i6-c3-po3-1": ROOT / "recipes" / "wick_4h.yaml", "e1-i6-c3-po3-2": GEN / "e1-i5-comparator-3.yaml"}
BASE_HASHES = {"e1-i6-c3-po3-1": "2f7ff8bf04e4", "e1-i6-c3-po3-2": "9d695ebed141"}
WIN = {"start_h": 8, "end_h": 17}
# engine checks on the fixtures: the 15m slices arm no e1-i5-comparator-3 setup (0 ARMED on both symbols) and the
# wick recipe fills nothing on the XRPUSDT slice, so the bases run at 15m and 5m; {0, 13} is a second window that
# cancels fills of the wick recipe (its {8, 17} fills on the SOLUSDT slice all lie inside the window)
ENGINE_TFS = ("15m", "5m")
WINDOWS = (WIN, {"start_h": 0, "end_h": 13})
RULES = ["touch", "through"]
D0 = 1756684800000                                      # 2025-09-01 00:00 UTC
MIN = 60_000


def _at(hh, mm=0, day=0):
    return D0 + day * 24 * HOUR_MS + hh * HOUR_MS + mm * MIN


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["filters"]["session_utc"] = copy.deepcopy(value)
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_session_utc_loads_from_the_filters_block():
    r = parse_recipe(_with(_path("wick_4h"), WIN))
    assert r.filters.session_utc == SessionUtc(start_h=8, end_h=17) and r.filters.bias_1d.len == 25
    assert r.filters.kronos is None and r.filters.min_risk_pct is None
    p = parse_recipe(_with(_path("pin_fvg_touch"), {"start_h": 0, "end_h": 24})).filters.session_utc
    assert (p.start_h, p.end_h) == (0, 24) and isinstance(p.start_h, int) and isinstance(p.end_h, int)


def test_session_utc_is_the_last_filters_field_and_defaults_to_off():
    assert Filters().session_utc is None
    assert [f.name for f in dataclasses.fields(Filters)][-1] == "session_utc"
    assert [f.name for f in dataclasses.fields(SessionUtc)] == ["start_h", "end_h"]


@pytest.mark.parametrize("name", RECIPES)
def test_unset_session_utc_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.filters.session_utc is None and null.filters.session_utc is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.filters == null.filters


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    path = GEN / f"{name}.yaml"
    assert recipe_hash(load_recipe(path)) == recipe_hash(parse_recipe(_with(path, None))) == GEN_HASHES[name]


@pytest.mark.parametrize("path", [_path(n) for n in RECIPES] + [GEN / "e1-i5-comparator-3.yaml"])
def test_set_session_utc_is_logic_for_the_hash_and_the_diff(path):
    base, r = load_recipe(path), parse_recipe(_with(path, WIN))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.session_utc", None, WIN)]
    assert diff_recipes(r, base) == [("filters.session_utc", WIN, None)]
    assert recipe_hash(parse_recipe(_with(path, {"start_h": 8, "end_h": 16}))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(path, {"start_h": 7, "end_h": 17}))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(path, dict(WIN)))) == recipe_hash(r)


@pytest.mark.parametrize("path", [_path(n) for n in RECIPES] + [GEN / "e1-i5-comparator-3.yaml"])
def test_full_day_window_is_set_for_the_hash_and_the_diff(path):
    base, r = load_recipe(path), parse_recipe(_with(path, {"start_h": 0, "end_h": 24}))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.session_utc", None, {"start_h": 0, "end_h": 24})]


def test_session_utc_sits_next_to_the_other_filters():
    raw = _with(_path("wick_4h"), WIN)
    raw["filters"]["min_risk_pct"] = 0.5
    r = parse_recipe(raw)
    assert (r.filters.session_utc, r.filters.min_risk_pct, r.filters.bias_1d.len) == (SessionUtc(8, 17), 0.5, 25)
    assert diff_recipes(parse_recipe(_with(_path("wick_4h"), WIN)), r) == [("filters.min_risk_pct", None, 0.5)]


@pytest.mark.parametrize("value", [{"start_h": 0, "end_h": 24}, {"start_h": 0, "end_h": 1},
                                   {"start_h": 23, "end_h": 24}, {"start_h": 8, "end_h": 9},
                                   {"start_h": 13, "end_h": 22}])
def test_window_edges_accepted(value):
    s = parse_recipe(_with(_path("wick_4h"), value)).filters.session_utc
    assert (s.start_h, s.end_h) == (value["start_h"], value["end_h"])


@pytest.mark.parametrize("value, msg", [
    ({"start_h": 17, "end_h": 8}, r"filters\.session_utc: start_h must be < end_h"),
    ({"start_h": 8, "end_h": 8}, r"filters\.session_utc: start_h must be < end_h"),
    ({"start_h": 24, "end_h": 24}, r"filters\.session_utc: start_h must be < end_h"),
    ({"start_h": -1, "end_h": 17}, r"filters\.session_utc\.start_h: must be >= 0"),
    ({"start_h": 8, "end_h": 25}, r"filters\.session_utc\.end_h: must be <= 24"),
    ({"start_h": 8.5, "end_h": 17}, r"filters\.session_utc\.start_h: expected an integer"),
    ({"start_h": 8, "end_h": 17.0}, r"filters\.session_utc\.end_h: expected an integer"),
    ({"start_h": True, "end_h": 17}, r"filters\.session_utc\.start_h: expected an integer"),
    ({"start_h": "8", "end_h": 17}, r"filters\.session_utc\.start_h: expected an integer"),
    ({"start_h": 8, "end_h": None}, r"filters\.session_utc\.end_h: expected an integer"),
    ({"start_h": 8}, r"filters\.session_utc\.end_h: missing key"),
    ({"end_h": 17}, r"filters\.session_utc\.start_h: missing key"),
    ({}, r"filters\.session_utc\.end_h: missing key"),
    ({"start_h": 8, "end_h": 17, "tz": "UTC"}, r"filters\.session_utc\.tz: unknown key"),
    ([8, 17], r"filters\.session_utc: expected a mapping"),
    (8, r"filters\.session_utc: expected a mapping"),
    ("08-17", r"filters\.session_utc: expected a mapping"),
])
def test_invalid_session_utc_rejected(value, msg):
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_with(_path("wick_4h"), value))


def test_invalid_session_utc_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), {"start_h": 8.5, "end_h": 17, "tz": "UTC"})
    raw["filters"]["min_risk_pct"] = "0.5"
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    assert "filters.session_utc.start_h: expected an integer" in msg and "filters.session_utc.tz: unknown key" in msg
    assert "filters.min_risk_pct" in msg
    raw = _with(_path("wick_4h"), {"start_h": -1, "end_h": 25})
    raw["lifecycle"]["expiry_h"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    assert "filters.session_utc.start_h: must be >= 0" in msg and "filters.session_utc.end_h: must be <= 24" in msg
    assert "lifecycle.expiry_h" in msg


def test_session_utc_needs_no_extra_interval():
    for name in RECIPES:
        base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), WIN))
        assert required_intervals(r, LEGACY_TF[name]) == required_intervals(base, LEGACY_TF[name])


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_session_utc(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base = load_recipe(BASES[name])
    assert recipe_hash(base) == BASE_HASHES[name]
    assert diff_recipes(base, load_recipe(path)) == [("filters.session_utc", None, WIN), ("name", base.name, name)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['filters.session_utc: null -> {"start_h": 8, "end_h": 17}',
                                                        f'name: "{base.name}" -> "{name}"']


def test_cli_diff_lists_session_utc(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("wick_4h"), {"start_h": 0, "end_h": 24}), sort_keys=False),
                 encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("wick_4h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['filters.session_utc: null -> {"start_h": 0, "end_h": 24}']


# ---- the part ------------------------------------------------------------------------------------------------------

def test_off_is_never_off_session():
    assert all(off_session(None, _at(h, m)) is None for h in range(24) for m in (0, 59))


@pytest.mark.parametrize("day", [0, 1, 37])
def test_window_8_17_by_hour(day):
    w = SessionUtc(8, 17)
    for h in range(24):
        for t in (_at(h, 0, day), _at(h, 59, day) + 59_999):          # the hour's first and last ms
            want = None if 8 <= h < 17 else OFF_SESSION
            assert off_session(w, t) == want, (h, t)


@pytest.mark.parametrize("start, end", [(0, 24), (0, 1), (23, 24), (0, 8), (13, 22), (8, 9)])
def test_generic_window_by_hour(start, end):
    w = SessionUtc(start, end)
    for h in range(24):
        assert off_session(w, _at(h, 30, 3)) == (None if start <= h < end else OFF_SESSION), h


def test_the_hour_is_the_trade_hour_utc():
    w = SessionUtc(8, 17)
    for t in np.arange(D0 - 3 * HOUR_MS, D0 + 3 * 24 * HOUR_MS, 7 * MIN, dtype=np.int64):
        h = (int(t) // HOUR_MS) % 24                                   # core._Run.run done(): Trade.hour_utc
        assert off_session(w, int(t)) == (None if 8 <= h < 17 else OFF_SESSION)
        assert off_session(w, t) == off_session(w, int(t))           # a numpy int64 open time gives the same


# ---- the hook: core._Run.advance_cands / run on a stub chart -------------------------------------------------------

LC = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
NEUTRAL = {1: (101.5, 100.5, 101.0), -1: (99.5, 98.5, 99.0)}    # limit 100 not reached, nor stop / TP1
TOUCH = {1: (100.8, 99.5, 100.2), -1: (100.5, 99.2, 99.8)}      # limit 100 reached under both fill rules
STOP = {1: (100.5, 97.5, 98.0), -1: (102.5, 99.5, 102.0)}       # the position's stop (98 / 102)
TP1 = {1: (105.5, 100.5, 105.0), -1: (99.5, 94.5, 95.0)}        # TP1 105 / 95 reached, limit not


def _cand(d=1, created=0, limit=100.0):
    return Cand(d, 0, limit, limit - 2.0 * d, limit + 5.0 * d, limit + 8.0 * d, created, "zone")


def _stub_run(t, bars, cands, session, rule="through", tf="15m", expiry_bars=1e9, bias=None):
    """``core._Run.run`` on entry bars at open times ``t`` with ``bars`` [(high, low, close)] and resting ``cands``."""
    run = object.__new__(core._Run)
    h, l, c = (np.array([b[k] for b in bars], dtype=float) for k in range(3))
    run.r, run.rule = SimpleNamespace(lifecycle=LC), rule
    run.ch = SimpleNamespace(t=np.asarray(t, dtype=np.int64), h=h, l=l, c=c)
    run.bias = None if bias is None else np.asarray(bias)
    run.kronos = run.targets = None
    run.session = None if session is None else SessionUtc(**session)
    run.entry_ms, run.setups, run.funnel = TF_MS[tf], [], Counter()
    run.expiry, run.window = expiry_bars, 0.0
    run.cands, run.pending, run.events = list(cands), [], []
    return run.run("TESTUSDT")


def _scenario(d, arm, bars, session=WIN, tf="15m", cands=None, **kw):
    """Entry bars every ``tf`` from the arming bar ``arm`` (index 0) to the last time in ``bars`` (open time ->
    (high, low, close); every other bar neutral); one limit of direction ``d`` armed on bar 0 unless ``cands``."""
    step = TF_MS[tf]
    t = list(range(arm, max([arm, *bars]) + step, step))
    return _stub_run(t, [bars.get(x, NEUTRAL[d]) for x in t], [_cand(d)] if cands is None else cands, session,
                     tf=tf, **kw)


def _counts(res):
    return {k: v for k, v in res.funnel.items() if v}


def _kinds(res):
    return [e["kind"] for e in res.events]


def _cancels(res):
    return [(e["t"], e["reason"]) for e in res.events if e["kind"] == "CANCELLED"]


@pytest.mark.parametrize("rule", RULES)
def test_long_first_touch_in_the_window_fills(rule):
    res = _scenario(1, _at(7, 15), {_at(8): TOUCH[1], _at(8, 15): STOP[1]}, rule=rule)
    assert _counts(res) == {"FILLED": 1} and OFF_SESSION not in res.funnel
    (t,) = res.trades
    assert (t.open_t, t.hour_utc, t.why, t.dir) == (_at(8), 8, "SL", 1)
    assert _kinds(res) == ["FILLED", "CLOSED"] and res.events[0]["t"] == _at(8)


@pytest.mark.parametrize("rule", RULES)
def test_long_first_touch_before_the_window_cancels_the_limit(rule):
    bars = {_at(7, 45): TOUCH[1], _at(9): TOUCH[1], _at(9, 15): STOP[1]}
    res = _scenario(1, _at(7, 15), bars, rule=rule)
    assert _counts(res) == {OFF_SESSION: 1} and "FILLED" not in res.funnel
    assert _cancels(res) == [(_at(7, 45), OFF_SESSION)] and _kinds(res) == ["CANCELLED"]
    assert res.trades == []                                       # the 09:00 return fills nothing: cancelled
    off = _scenario(1, _at(7, 15), bars, session=None, rule=rule)  # control: without the key the 07:45 touch fills
    assert _counts(off) == {"FILLED": 1} and [(t.open_t, t.hour_utc) for t in off.trades] == [(_at(7, 45), 7)]


@pytest.mark.parametrize("tf, arm, touch, filled", [
    ("15m", _at(16), _at(16, 45), True), ("15m", _at(16, 15), _at(17), False),
    ("15m", _at(7, 30), _at(7, 45), False), ("15m", _at(7, 45), _at(8), True),
    ("3m", _at(16, 51), _at(16, 57), True), ("3m", _at(16, 54), _at(17), False),
    ("3m", _at(7, 54), _at(7, 57), False), ("3m", _at(7, 57), _at(8), True),
    ("5m", _at(16, 50), _at(16, 55), True), ("5m", _at(16, 50), _at(17), False),
])
@pytest.mark.parametrize("rule", RULES)
def test_window_edges(tf, arm, touch, filled, rule):
    step = TF_MS[tf]
    res = _scenario(1, arm, {touch: TOUCH[1], touch + step: STOP[1]}, tf=tf, rule=rule)
    if filled:
        assert _counts(res) == {"FILLED": 1}
        (t,) = res.trades
        assert t.open_t == touch and t.hour_utc == (touch // HOUR_MS) % 24
        assert _kinds(res) == ["FILLED", "CLOSED"]
    else:
        assert _counts(res) == {OFF_SESSION: 1} and _cancels(res) == [(touch, OFF_SESSION)] and res.trades == []
        assert _kinds(res) == ["CANCELLED"]


@pytest.mark.parametrize("arm, touch, filled", [(_at(2, 45), _at(3), False), (_at(9, 45), _at(10), True),
                                                (_at(16, 30), _at(16, 45), True), (_at(16, 45), _at(17), False)])
@pytest.mark.parametrize("rule", RULES)
def test_short_mirror(arm, touch, filled, rule):
    res = _scenario(-1, arm, {touch: TOUCH[-1], touch + TF_MS["15m"]: STOP[-1]}, rule=rule)
    if filled:
        assert _counts(res) == {"FILLED": 1}
        (t,) = res.trades
        assert (t.dir, t.open_t, t.why) == (-1, touch, "SL")
    else:
        assert _counts(res) == {OFF_SESSION: 1} and _cancels(res) == [(touch, OFF_SESSION)] and res.trades == []
        assert _kinds(res) == ["CANCELLED"]


@pytest.mark.parametrize("start, end", [(0, 8), (13, 22), (0, 24), (23, 24), (0, 1)])
def test_hook_window_is_generic(start, end):
    for h in range(24):
        touch = _at(h, 0, 1)
        res = _scenario(1, touch - TF_MS["15m"], {touch: TOUCH[1]}, session={"start_h": start, "end_h": end})
        assert _counts(res) == ({"FILLED": 1} if start <= h < end else {OFF_SESSION: 1}), h


@pytest.mark.parametrize("session", [WIN, None])
@pytest.mark.parametrize("d", [1, -1])
def test_off_session_tp1_without_a_touch_is_missed(session, d):
    res = _scenario(d, _at(5, 45), {_at(6): TP1[d]}, session=session)
    assert _counts(res) == {"MISSED": 1} and _cancels(res) == [(_at(6), "MISSED")] and _kinds(res) == ["CANCELLED"]


@pytest.mark.parametrize("session", [WIN, None])
def test_untouched_limit_expires_off_session(session):
    res = _scenario(1, _at(2), {_at(2, 45): NEUTRAL[1]}, session=session, expiry_bars=2)
    assert _counts(res) == {"EXPIRED": 1} and _cancels(res) == [(_at(2, 30), "EXPIRED")]
    assert _kinds(res) == ["CANCELLED"]


@pytest.mark.parametrize("session", [WIN, None])
def test_bias_flip_off_session_without_a_touch(session):
    res = _scenario(1, _at(4), {_at(4, 30): NEUTRAL[1]}, session=session, bias=[1, 1, -1])
    assert _counts(res) == {"BIAS_FLIP": 1} and _cancels(res) == [(_at(4, 30), "BIAS_FLIP")]
    assert _kinds(res) == ["CANCELLED"]


def test_off_session_bar_without_a_touch_leaves_the_limit_resting():
    res = _scenario(1, _at(5), {_at(5, 15): NEUTRAL[1], _at(8): TOUCH[1]})
    assert _counts(res) == {"FILLED": 1} and res.events[0]["t"] == _at(8)


@pytest.mark.parametrize("touch, bar, extra", [
    (_at(2, 30), TOUCH[1], {"expiry_bars": 2}),         # touched on the bar it would expire (waited 3 > 2)
    (_at(2, 45), (105.5, 99.5, 104.0), {}),             # touch and TP1 on one bar
    (_at(2, 45), TOUCH[1], {"bias": [1, 1, 1, -1]}),    # touch on a bias-flip bar
])
def test_an_off_session_touch_is_decided_in_the_fill_branch(touch, bar, extra):
    on = _scenario(1, _at(2), {touch: bar}, **extra)
    assert _counts(on) == {OFF_SESSION: 1} and _cancels(on) == [(touch, OFF_SESSION)] and _kinds(on) == ["CANCELLED"]
    off = _scenario(1, _at(2), {touch: bar}, session=None, **extra)     # control: the fill branch comes first
    assert _counts(off) == {"FILLED": 1}


def _two_longs():
    """A (limit 100, stop 98) and B (limit 99): B is reached only by a bar trading below 99."""
    return [_cand(1), _cand(1, limit=99.0)]


B_TOUCH = (100.0, 98.8, 99.5)                           # reaches B (99), not A's stop 98


def test_off_session_touch_while_a_position_is_open_is_off_session_not_skipped():
    bars = {_at(16, 30): TOUCH[1], _at(17): B_TOUCH}    # A fills 16:30 and stays open; B touched at 17:00
    res = _scenario(1, _at(16, 15), bars, cands=_two_longs())
    assert _counts(res) == {"FILLED": 1, OFF_SESSION: 1}
    assert res.funnel["SKIPPED"] == 0 and _kinds(res) == ["FILLED", "CANCELLED"]
    assert _cancels(res) == [(_at(17), OFF_SESSION)]
    off = _scenario(1, _at(16, 15), bars, cands=_two_longs(), session=None)
    assert _counts(off) == {"FILLED": 2, "SKIPPED": 1}


def test_in_window_touch_while_a_position_is_open_is_skipped():
    res = _scenario(1, _at(8, 15), {_at(8, 30): TOUCH[1], _at(9): B_TOUCH}, cands=_two_longs())
    assert _counts(res) == {"FILLED": 2, "SKIPPED": 1} and _kinds(res) == ["FILLED", "CANCELLED"]
    assert _cancels(res) == [(_at(9), "SKIPPED")]


def test_every_limit_touched_on_one_off_session_bar_counts():
    res = _scenario(1, _at(7), {_at(7, 30): (100.0, 98.5, 99.5)}, cands=_two_longs())
    assert _counts(res) == {OFF_SESSION: 2} and _cancels(res) == [(_at(7, 30), OFF_SESSION)] * 2
    assert _kinds(res) == ["CANCELLED"] * 2
    assert len({id_of("TESTUSDT", e) for e in res.events}) == 2        # one runner id each (limits 100 / 99)
    off = _scenario(1, _at(7), {_at(7, 30): (100.0, 98.5, 99.5)}, cands=_two_longs(), session=None)
    assert _counts(off) == {"FILLED": 2, "SKIPPED": 1}


@pytest.mark.parametrize("touch, filled", [(_at(3), False), (_at(12), True)])
def test_first_bar_of_the_data_needs_no_history(touch, filled):
    res = _stub_run([touch], [TOUCH[1]], [_cand(1, created=-1)], WIN)    # resting from before bar 0
    assert _counts(res) == ({"FILLED": 1} if filled else {OFF_SESSION: 1})


def test_a_limit_is_never_decided_on_its_arming_bar():
    res = _scenario(1, _at(3), {_at(3): TOUCH[1]})
    assert _counts(res) == {} and res.events == []


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path("wick_4h"), WIN))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "15m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="15m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_and_full_day_session_run_as_the_recipe_without_the_key(name, symbol):
    base = load_recipe(_path(name))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a = run_symbol(base, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    for value in (None, {"start_h": 0, "end_h": 24}):
        b = run_symbol(parse_recipe(_with(_path(name), value)), cfg, data, symbol)
        assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
        assert a.events == b.events and OFF_SESSION not in b.funnel


@pytest.mark.parametrize("tf", ENGINE_TFS)
@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", sorted(BASES))
def test_null_and_full_day_session_run_as_the_request_base(name, symbol, tf):
    base = load_recipe(BASES[name])
    assert recipe_hash(base) == recipe_hash(parse_recipe(_with(BASES[name], None))) == BASE_HASHES[name]
    cfg = RunConfig(entry_tf=tf)
    data = _data(base, tf, symbol)
    a = run_symbol(base, cfg, data, symbol)
    for value in (None, {"start_h": 0, "end_h": 24}):
        b = run_symbol(parse_recipe(_with(BASES[name], value)), cfg, data, symbol)
        assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
        assert a.events == b.events and OFF_SESSION not in b.funnel


def _hour(t):
    return (t // HOUR_MS) % 24


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("name", sorted(BASES))
def test_the_window_cancels_exactly_the_off_session_fills(name, rule):
    """Arming, the resting limits and every other funnel key are those of the base; each base fill is a fill or an
    OFF_SESSION; every fill and trade lies in the window; without base SKIPPED the trades are the in-window ones."""
    base = load_recipe(BASES[name])
    seen = Counter()
    for window in WINDOWS:
        on = parse_recipe(_with(BASES[name], window))
        s, e = window["start_h"], window["end_h"]
        for tf, symbol in [(tf, symbol) for tf in ENGINE_TFS for symbol in SYMBOLS]:
            cfg = RunConfig(entry_tf=tf, fill_rule=rule)
            data = _data(base, tf, symbol)
            a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
            other = ("FILLED", OFF_SESSION, "SKIPPED")
            assert {k: v for k, v in a.funnel.items() if k not in other} == \
                {k: v for k, v in b.funnel.items() if k not in other}, (window, tf, symbol)
            assert a.funnel.get("FILLED", 0) == b.funnel.get("FILLED", 0) + b.funnel.get(OFF_SESSION, 0)
            assert [x for x in a.events if x["kind"] == "ARMED"] == [x for x in b.events if x["kind"] == "ARMED"]
            fills_a = [x["t"] for x in a.events if x["kind"] == "FILLED"]
            fills_b = [x["t"] for x in b.events if x["kind"] == "FILLED"]
            assert all(s <= _hour(t) < e for t in fills_b) and all(s <= t.hour_utc < e for t in b.trades)
            assert all(t.hour_utc == _hour(t.open_t) for t in b.trades)
            if not a.funnel.get("SKIPPED", 0):
                assert fills_b == [t for t in fills_a if s <= _hour(t) < e], (window, tf, symbol)
                assert [_key(t) for t in b.trades] == [_key(t) for t in a.trades if s <= t.hour_utc < e]
            seen["off"] += b.funnel.get(OFF_SESSION, 0)
            seen["filled"] += b.funnel.get("FILLED", 0)
    assert seen["off"] > 0 and seen["filled"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per (recipe, TF, window) and fixture
# (request recipe, entry TF, window): the comparator lineage decides both ways on both slices at 5m; the wick lineage
# touches limits on the SOLUSDT slice only, all inside {8, 17} at 15m, so {0, 13} at 5m adds its OFF_SESSION cancels
LOOKAHEAD = [("e1-i6-c3-po3-2", "5m", WIN, ("FILLED", OFF_SESSION)), ("e1-i6-c3-po3-1", "15m", WIN, ("FILLED",)),
             ("e1-i6-c3-po3-1", "5m", {"start_h": 0, "end_h": 13}, ("FILLED", OFF_SESSION))]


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
    """Per resting limit reached on entry bar i: (i, dir, arming bar, limit, stop, FILLED or OFF_SESSION)."""
    log = []
    with monkeypatch.context() as m:
        advance = core._Run.advance_cands

        def spy(self, i):
            touched = [cd for cd in self.cands
                       if cd.created < i and reached(cd.dir == -1, self.ch.h[i], self.ch.l[i], cd.limit, self.rule)]
            off_before = self.funnel[OFF_SESSION]
            fired = advance(self, i)
            out = [(i, cd.dir, cd.created, float(cd.limit), float(cd.sl),
                    "FILLED" if any(cd is x for x in fired) else OFF_SESSION) for cd in touched]
            assert self.funnel[OFF_SESSION] - off_before == sum(d[5] == OFF_SESSION for d in out)
            log.extend(out)
            return fired

        m.setattr(core._Run, "advance_cands", spy)
        run_symbol(rec, cfg, data, symbol)
    return log


@pytest.mark.parametrize("name, tf, window, kinds", LOOKAHEAD)
def test_session_decisions_do_not_depend_on_later_bars(monkeypatch, name, tf, window, kinds):
    """Cuts right after the close of decision bars (and a grid): every FILLED / OFF_SESSION decision up to the cut
    is unchanged."""
    rec = parse_recipe(_with(BASES[name], window))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = _decisions(monkeypatch, rec, cfg, data, symbol)
        decided = sorted({d[0] for d in full})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update(d[5] for d in want if d[0] == k)
    assert all(on_cut[k] > 0 for k in kinds), on_cut                     # decided on the cut bar itself
