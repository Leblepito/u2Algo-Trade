"""Part ``lifecycle.close_at_utc_h`` (H-e2-i1-seed-2): a clock exit at the Po3 distribution end (the NY close).

An optional integer in [0, 23] (bool rejected); absent / null = off and left out of ``recipe_hash``. The deadline of a
position is the first instant strictly after its fill bar's open time ``open_t`` whose UTC clock reads
close_at_utc_h:00 (``positions.session_deadline``). In ``positions.step``, on a post-fill closed bar (the fill bar
never exits by clock, as for MAX_HOLD), after the stop / TP1 / TP2 checks and before the MAX_HOLD check: a bar whose
open time t >= the deadline closes the position at its close, ``pos.r = live(close)``, why ``SESSION_END``; the
not-yet-closed part is a taker leg. Not a veto: no funnel key, no new event kind; the exit is a ``CLOSED`` event /
``Trade.why`` ``SESSION_END`` and a ``by_why`` bucket of ``python -m u2algo losses``."""
import copy
import dataclasses
import json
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
from u2algo.engine.costs import cost_r
from u2algo.engine.positions import HOUR_MS, Position, legs, session_deadline, step
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.research.losses import facts
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}                 # before this part existed (tests/test_recipe.py)
# `python -m u2algo validate` of every tracked recipe before this part existed (the 4 ported ones and recipes/gen)
PINNED_HASHES = {
    "gen/e1-i1-c2-fvg-ob-1": "6257b5250826", "gen/e1-i1-c2-fvg-ob-2": "1280269ec1f5",
    "gen/e1-i1-e1-sizing-1": "418cd18c0cb2", "gen/e1-i1-e1-sizing-2": "a002af099332",
    "gen/e1-i1-s2-levels-1": "1e6e43e4edee", "gen/e1-i1-s2-levels-2": "2068b611c311",
    "gen/e1-i10-c2-fvg-ob-1": "bb260270142f", "gen/e1-i10-c2-fvg-ob-2": "4cb9ed141d1d",
    "gen/e1-i10-c3-po3-1": "150fc28b12c2", "gen/e1-i10-s2-levels-1": "17f1ac2caabd",
    "gen/e1-i10-s2-levels-2": "26cf4f86c187", "gen/e1-i2-c1-patterns-1": "e7366c9d4b6f",
    "gen/e1-i2-c1-patterns-2": "9e70df3a2882", "gen/e1-i2-comparator-1": "91285028e8f5",
    "gen/e1-i2-comparator-2": "91285028e8f5", "gen/e1-i2-e1-sizing-1": "b08932acb30f",
    "gen/e1-i2-e1-sizing-2": "39b39faeef6a", "gen/e1-i2-s2-levels-1": "75f9a3661029",
    "gen/e1-i3-comparator-3": "7fcda03c9d18", "gen/e1-i3-e1-sizing-1": "d0d81dde2b26",
    "gen/e1-i3-e1-sizing-2": "779e29e41139", "gen/e1-i3-e2-trade-mgmt-1": "65fe21c4b30d",
    "gen/e1-i3-e2-trade-mgmt-2": "1ed166e16070", "gen/e1-i3-s1-structure-1": "504890bcbd21",
    "gen/e1-i3-s1-structure-2": "eebdca1dff10", "gen/e1-i4-c2-fvg-ob-1": "481751f933ec",
    "gen/e1-i4-c2-fvg-ob-2": "355ca653411f", "gen/e1-i4-e2-trade-mgmt-1": "153e3790e1e5",
    "gen/e1-i4-e2-trade-mgmt-2": "ffa0d290b185", "gen/e1-i5-c1-patterns-1": "b469f0baeb63",
    "gen/e1-i5-c1-patterns-2": "65f345641ff0", "gen/e1-i5-comparator-1": "9d695ebed141",
    "gen/e1-i5-comparator-3": "9d695ebed141", "gen/e1-i5-e2-trade-mgmt-1": "1f04b6c7c7f3",
    "gen/e1-i5-e2-trade-mgmt-2": "5760103b9dab", "gen/e1-i6-c3-po3-1": "9497ec18d747",
    "gen/e1-i6-c3-po3-2": "0a2c53a0f777", "gen/e1-i6-comparator-3": "2d7724ee66d6",
    "gen/e1-i6-e1-sizing-1": "3935bc9bbc89", "gen/e1-i6-e1-sizing-2": "448e3ef43ee0",
    "gen/e1-i6-s3-regime-1": "97cc0c02167c", "gen/e1-i6-s3-regime-2": "de3f5dd33897",
    "gen/e1-i7-comparator-3": "d2d7b48492bf", "gen/e1-i7-e2-trade-mgmt-1": "422126d4fe6c",
    "gen/e1-i7-e2-trade-mgmt-2": "a8a3e5756aa6", "gen/e1-i7-s2-levels-1": "cef189379fff",
    "gen/e1-i7-s2-levels-2": "e8824856568a", "gen/e1-i7-s3-regime-1": "476373d801e0",
    "gen/e1-i7-s3-regime-2": "4b2b7f44675f", "gen/e1-i8-c1-patterns-1": "7e0ab77db1d1",
    "gen/e1-i8-c1-patterns-2": "549371dcb56e", "gen/e1-i8-c2-fvg-ob-1": "78aedd6ab907",
    "gen/e1-i8-comparator-1": "ad607d3c6b61", "gen/e1-i8-comparator-2": "97890a3c8c56",
    "gen/e1-i8-s2-levels-1": "0d7615a26729", "gen/e1-i8-s2-levels-2": "226ecb1daa17",
    "gen/e1-i9-c1-patterns-1": "fb3e2aebe9d5", "gen/e1-i9-c1-patterns-2": "4b7fdccf8fb1",
    "gen/e1-i9-comparator-1": "3b6d3cd24440", "gen/e1-i9-comparator-3": "bda92af9cfab",
    "gen/e1-i9-e1-sizing-1": "fd6dff4e6a62", "gen/e1-i9-e1-sizing-2": "de2ce5c14c5b",
    "gen/e1-i9-e2-trade-mgmt-1": "5c451a812a68", "gen/e1-i9-e2-trade-mgmt-2": "d2a2c4125e58",
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675",
    "wick_4h": "2f7ff8bf04e4"}
KEY = "close_at_utc_h"
D0 = 1704067200000                                      # 2024-01-01 00:00 UTC (search split)
MIN, DAY = 60_000, TF_MS["1d"]
RULES = ["through", "touch"]


def _at(hh, mm=0, day=0):
    return D0 + day * DAY + hh * HOUR_MS + mm * MIN


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["lifecycle"][KEY] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_close_at_utc_h_loads_from_the_lifecycle_block():
    r = parse_recipe(_with(_path("sweep_1h"), 21))
    assert r.lifecycle.close_at_utc_h == 21 and isinstance(r.lifecycle.close_at_utc_h, int)
    assert r.lifecycle.max_hold_h == 36.0 and r.lifecycle.be_at_r is None and r.lifecycle.tp1_at_r is None
    for h in (0, 1, 13, 23):
        assert parse_recipe(_with(_path("wick_4h"), h)).lifecycle.close_at_utc_h == h


def test_close_at_utc_h_is_keyword_only_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.close_at_utc_h is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, 1.5).be_at_r == 1.5                 # positional order unchanged
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, None, 1.0).tp1_at_r == 1.0
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, close_at_utc_h=21).close_at_utc_h == 21
    with pytest.raises(TypeError):
        Lifecycle(24.0, 36.0, 50.0, True, 6, None, None, 21)
    names = [f.name for f in dataclasses.fields(Lifecycle)]
    assert KEY in names and names[-2:] == ["be_at_r", "tp1_at_r"]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_unset_close_at_utc_h_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.close_at_utc_h is None and null.lifecycle.close_at_utc_h is None
    assert recipe_hash(absent) == recipe_hash(null) == PORTED[name]
    assert diff_recipes(absent, null) == [] and absent.lifecycle == null.lifecycle


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


def test_every_recipe_without_the_key_hashes_as_with_a_null_key():
    """Every recipes/*.yaml and recipes/gen/*.yaml that loads and does not set the key: a null key changes nothing."""
    n = 0
    for p in sorted(ROOT.glob("recipes/*.yaml")) + sorted(GEN.glob("*.yaml")):
        raw = _raw(p)
        if KEY in raw["lifecycle"]:
            continue
        try:
            r = parse_recipe(raw)
        except ValueError:                              # waits for another part request
            continue
        assert recipe_hash(parse_recipe(_with(p, None))) == recipe_hash(r), p.name
        n += 1
    assert n >= len(PINNED_HASHES)


@pytest.mark.parametrize("name", sorted(PORTED))
def test_set_close_at_utc_h_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), 21))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.close_at_utc_h", None, 21)]
    assert diff_recipes(r, base) == [("lifecycle.close_at_utc_h", 21, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), 0))) not in (recipe_hash(r), recipe_hash(base))
    assert recipe_hash(parse_recipe(_with(_path(name), 21))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [24, -1, 25, 100])
def test_out_of_range_close_at_utc_h_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.close_at_utc_h: must be in \[0, 23\]"):
        parse_recipe(_with(_path("sweep_1h"), bad))


@pytest.mark.parametrize("bad", [21.5, 21.0, 0.0, True, False, "21", [21], {"h": 21}])
def test_non_integer_close_at_utc_h_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.close_at_utc_h: expected an integer"):
        parse_recipe(_with(_path("sweep_1h"), bad))


def test_invalid_close_at_utc_h_is_listed_with_the_other_errors():
    raw = _with(_path("sweep_1h"), 24)
    raw["lifecycle"]["tp1_close_pct"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.close_at_utc_h" in str(e.value) and "lifecycle.tp1_close_pct" in str(e.value)
    raw = _with(_path("sweep_1h"), True)
    raw["lifecycle"]["max_pending"] = "x"
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.close_at_utc_h" in str(e.value) and "lifecycle.max_pending" in str(e.value)


def test_the_other_lifecycle_keys_stay_required():
    raw = _with(_path("sweep_1h"), 21)
    del raw["lifecycle"]["max_hold_h"]
    with pytest.raises(ValueError, match=r"lifecycle\.max_hold_h: missing key"):
        parse_recipe(raw)
    raw = _with(_path("sweep_1h"), 21)
    raw["lifecycle"]["close_at_utc"] = 21
    with pytest.raises(ValueError, match=r"lifecycle\.close_at_utc: unknown key"):
        parse_recipe(raw)


def test_close_at_utc_h_needs_no_extra_interval():
    base = load_recipe(_path("sweep_1h"))
    for tf in ("3m", "5m", "15m"):
        assert required_intervals(parse_recipe(_with(_path("sweep_1h"), 21)), tf) == required_intervals(base, tf)


REQUEST = {"e2-i1-c3-po3-1": "1h", "e2-i1-c3-po3-2": "15m"}
REQUEST_WIN = {"start_h": 8, "end_h": 21}


def _request(trig_tf, close_at=21):
    """The request recipe for ``trig_tf`` built from sweep_1h (as e2-i1-c3-po3-1 / -2; checked below)."""
    raw = _with(_path("sweep_1h"), close_at)
    raw["trigger"].update(kind="asian_range_sweep", tf=trig_tf)
    raw["filters"]["session_utc"] = dict(REQUEST_WIN)
    return parse_recipe(raw)


@pytest.mark.parametrize("name", sorted(REQUEST))
def test_request_recipes_validate(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    r, base = load_recipe(path), load_recipe(_path("sweep_1h"))
    assert r.lifecycle.close_at_utc_h == 21 and r.lifecycle.max_hold_h == 36.0
    assert recipe_hash(r) == recipe_hash(_request(REQUEST[name]))
    want = [("filters.session_utc", None, REQUEST_WIN), ("lifecycle.close_at_utc_h", None, 21),
            ("name", "sweep_1h", name), ("trigger.kind", "htf_sweep", "asian_range_sweep")]
    assert diff_recipes(base, r) == want + ([("trigger.tf", "1h", "15m")] if REQUEST[name] == "15m" else [])
    capsys.readouterr()
    assert main(["diff", str(_path("sweep_1h")), str(path)]) == 0
    assert "lifecycle.close_at_utc_h: null -> 21" in capsys.readouterr().out.splitlines()


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), 21), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("sweep_1h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.close_at_utc_h: null -> 21"]
    for bad in (24, -1, 21.5, True):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), bad), sort_keys=False), encoding="utf-8")
        assert main(["validate", str(p)]) == 1, bad
    for ok in (0, 21):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), ok), sort_keys=False), encoding="utf-8")
        assert main(["validate", str(p)]) == 0, ok


# ---- the deadline --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("open_t, h, want", [
    (_at(10), 21, _at(21)), (_at(20, 45), 21, _at(21)), (_at(20, 57), 21, _at(21)), (_at(0), 21, _at(21)),
    (_at(21), 21, _at(21, day=1)), (_at(21, 3), 21, _at(21, day=1)), (_at(22), 21, _at(21, day=1)),
    (_at(23, 45), 21, _at(21, day=1)), (_at(0), 0, _at(0, day=1)), (_at(23, 57), 0, _at(0, day=1)),
    (_at(12), 0, _at(0, day=1)), (_at(22, 45), 23, _at(23)), (_at(23), 23, _at(23, day=1)),
    (_at(8, day=30), 13, _at(13, day=30)), (0, 21, 21 * HOUR_MS), (0, 0, DAY)])
def test_deadline_is_the_first_h_00_strictly_after_the_fill_bar_open(open_t, h, want):
    assert session_deadline(open_t, h) == want
    assert session_deadline(np.int64(open_t), h) == want


def test_deadline_lies_within_a_day_after_the_open():
    for open_t in range(_at(0), _at(0, day=2), 7 * MIN):
        for h in (0, 8, 13, 21, 23):
            dl = session_deadline(open_t, h)
            assert open_t < dl <= open_t + DAY and dl % DAY == h * HOUR_MS, (open_t, h)


# ---- the part: positions.step --------------------------------------------------------------------------------------

def _lc(close_at=21, max_hold_h=36.0, be_at_r=None, move_sl_to_be=True):
    return Lifecycle(expiry_h=24.0, max_hold_h=max_hold_h, tp1_close_pct=50.0, move_sl_to_be=move_sl_to_be,
                     max_pending=6, be_at_r=be_at_r, close_at_utc_h=close_at)


QUIET = (101.5, 100.5, 101.0)           # long case: above the entry 100 (so above a BE stop), below TP1 103


def _mirror(d, bar):
    """A long-case bar (high, low, close) around the entry 100 as the bar of direction ``d``."""
    h, l, c = bar
    return bar if d == 1 else (200.0 - l, 200.0 - h, 200.0 - c)


def _walk(d, lc, bars, open_t=_at(10), tf="15m", rule="through", tp2=105.0, days=3, skip=()):
    """A position (entry 100, sl 99, tp1 103, tp2 105; mirrored for a short) filled on the ``tf`` bar opening at
    ``open_t``, stepped on every ``tf`` bar from the fill bar on (``bars``: open time -> long-case (high, low, close),
    every other bar QUIET; ``skip``: open times missing from the data). Returns (position, open time of the closing
    bar or None)."""
    pos = Position(d, 100.0, 100.0 - d, 100.0 + 3 * d, 100.0 + 5 * d if not math.isnan(tp2) else math.nan, open_t)
    ms = TF_MS[tf]
    for t in range(open_t, open_t + days * DAY, ms):
        if t in skip:
            continue
        h, l, c = _mirror(d, bars.get(t, QUIET))
        if step(pos, h, l, c, t, t == open_t, lc, rule):
            return pos, t
    return pos, None


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("d", [1, -1])
def test_closes_at_the_close_of_the_bar_opening_21_00(d, rule):
    pos, t = _walk(d, _lc(), {_at(21): (101.5, 100.5, 101.2)}, rule=rule)
    assert t == _at(21) and pos.why == "SESSION_END" and not pos.tp1_hit
    assert pos.r == pytest.approx(1.2) and legs(pos, _lc()) == [(1.0, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_the_stop_on_the_21_00_bar_wins(d):
    pos, t = _walk(d, _lc(), {_at(21): (101.5, 98.9, 100.0)})
    assert t == _at(21) and (pos.why, pos.r) == ("SL", -1.0) and legs(pos, _lc()) == [(1.0, "taker")]


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("d", [1, -1])
def test_after_tp1_the_rest_closes_at_the_21_00_close(d, rule):
    pos, t = _walk(d, _lc(), {_at(15): (103.2, 100.5, 103.0), _at(21): (104.5, 100.5, 104.0)}, rule=rule)
    assert t == _at(21) and pos.tp1_hit and pos.sl_now == 100.0
    assert (pos.why, pos.r) == ("SESSION_END", 0.5 * 3 + 0.5 * 4) and pos.r == 3.5
    assert legs(pos, _lc()) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_tp2_on_the_21_00_bar_wins(d):
    pos, t = _walk(d, _lc(), {_at(15): (103.2, 100.5, 103.0), _at(21): (105.5, 100.5, 104.0)})
    assert t == _at(21) and (pos.why, pos.r) == ("TP2", 0.5 * 3 + 0.5 * 5)
    assert legs(pos, _lc()) == [(0.5, "maker"), (0.5, "maker")]


@pytest.mark.parametrize("d", [1, -1])
def test_tp1_on_the_21_00_bar_then_the_rest_closes_there(d):
    pos, t = _walk(d, _lc(), {_at(21): (103.5, 100.5, 102.0)})
    assert t == _at(21) and pos.tp1_hit and (pos.why, pos.r) == ("SESSION_END", 0.5 * 3 + 0.5 * 2)
    assert legs(pos, _lc()) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_single_target(d):
    lc = _lc()
    pos, t = _walk(d, lc, {_at(21): (101.5, 100.5, 100.6)}, tp2=math.nan)
    assert t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(0.6)
    assert legs(pos, lc) == [(1.0, "taker")]
    pos, t = _walk(d, lc, {_at(21): (103.5, 100.5, 102.0)}, tp2=math.nan)        # TP1 on the 21:00 bar wins
    assert t == _at(21) and (pos.why, pos.r) == ("TP1", 3.0) and legs(pos, lc) == [(1.0, "maker")]


@pytest.mark.parametrize("d", [1, -1])
def test_a_fill_bar_opening_20_45_is_not_closed_and_the_next_bar_closes(d):
    pos, t = _walk(d, _lc(), {_at(21): (101.5, 100.5, 100.4)}, open_t=_at(20, 45))
    assert t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(0.4)


def test_the_fill_bar_never_exits_by_the_clock():
    lc = _lc()
    for open_t, t in ((_at(20, 45), _at(21)), (_at(21), _at(21, day=1))):
        pos = Position(1, 100.0, 99.0, 103.0, 105.0, open_t)
        assert not step(pos, *QUIET, t, True, lc, "through")          # even at or past the deadline
        assert pos.r is None and pos.why == ""


@pytest.mark.parametrize("open_t", [_at(22), _at(21), _at(23, 45)])
@pytest.mark.parametrize("d", [1, -1])
def test_a_fill_at_or_after_21_00_closes_at_21_00_of_the_next_day(d, open_t):
    pos, t = _walk(d, _lc(), {_at(21, day=1): (101.5, 100.5, 101.3)}, open_t=open_t)
    assert t == _at(21, day=1) and pos.why == "SESSION_END" and pos.r == pytest.approx(1.3)


def test_max_hold_before_the_deadline_and_the_clock_first_on_the_same_bar():
    pos, t = _walk(1, _lc(max_hold_h=2.0), {})
    assert t == _at(12) and (pos.why, pos.r) == ("MAX_HOLD", 1.0)
    pos, t = _walk(1, _lc(max_hold_h=2.0), {_at(21): (101.5, 100.5, 101.1)}, open_t=_at(19))
    assert t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(1.1)
    pos, t = _walk(1, _lc(close_at=None, max_hold_h=2.0), {_at(21): (101.5, 100.5, 101.1)}, open_t=_at(19))
    assert t == _at(21) and pos.why == "MAX_HOLD"                       # control: the same bar without the key


def test_off_holds_overnight_until_max_hold():
    pos, t = _walk(1, _lc(close_at=None), {_at(21): (101.5, 100.5, 101.2)})
    assert t == _at(22, day=1) and (pos.why, pos.r) == ("MAX_HOLD", 1.0)          # 10:00 + 36 h


@pytest.mark.parametrize("tf", ["3m", "5m", "15m"])
def test_every_entry_tf_closes_on_the_bar_opening_at_the_deadline(tf):
    pos, t = _walk(-1, _lc(), {_at(21): (101.5, 100.5, 101.2)}, open_t=_at(10, 30), tf=tf)
    assert t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(1.2)


def test_a_missing_deadline_bar_closes_on_the_first_bar_after_it():
    pos, t = _walk(1, _lc(), {_at(21, 15): (101.5, 100.5, 101.2)}, skip={_at(21)})
    assert t == _at(21, 15) and pos.why == "SESSION_END" and pos.r == pytest.approx(1.2)


@pytest.mark.parametrize("h, open_t, want", [(0, _at(23), _at(0, day=1)), (0, _at(0), _at(0, day=1)),
                                             (13, _at(10), _at(13)), (8, _at(10), _at(8, day=1)),
                                             (23, _at(22, 45), _at(23))])
def test_any_hour(h, open_t, want):
    pos, t = _walk(1, _lc(close_at=h), {}, open_t=open_t)
    assert t == want and (pos.why, pos.r) == ("SESSION_END", 1.0)


def test_with_be_at_r_the_clock_exit_is_session_end_not_be():
    lc = _lc(be_at_r=2.0)                                                         # QUIET bars reach +1.5R only
    pos, t = _walk(1, lc, {_at(12): (102.0, 100.5, 101.0), _at(21): (101.5, 100.5, 100.8)})
    assert pos.be_armed and pos.sl_now == 100.0
    assert t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(0.8)
    assert legs(pos, lc) == [(1.0, "taker")]
    pos, t = _walk(1, lc, {_at(21): (102.5, 100.5, 101.5)})                       # +2.5R on the deadline bar
    assert not pos.be_armed and t == _at(21) and pos.why == "SESSION_END" and pos.r == pytest.approx(1.5)


# ---- the hook: core._Run.run on a stub chart -----------------------------------------------------------------------

def _stub_run(t, bars, cands, lc, rule="through", tf="15m"):
    """``core._Run.run`` on entry bars at open times ``t`` with ``bars`` [(high, low, close)] and resting ``cands``."""
    run = object.__new__(core._Run)
    h, l, c = (np.array([b[k] for b in bars], dtype=float) for k in range(3))
    run.r, run.rule = SimpleNamespace(lifecycle=lc), rule
    run.ch = SimpleNamespace(t=np.asarray(t, dtype=np.int64), h=h, l=l, c=c)
    run.bias, run.kronos, run.targets, run.session = None, None, None, None
    run.entry_ms, run.setups, run.funnel = TF_MS[tf], [], Counter()
    run.expiry, run.window = 1e9, 0.0
    run.cands, run.pending, run.events = list(cands), [], []
    return run.run("TESTUSDT")


def _scenario(lc, bars, d=1, arm=_at(9, 45), until=_at(23, 45), rule="through"):
    """A limit of direction ``d`` (100, stop 99, tp1 103, tp2 105; mirrored) armed on the bar ``arm``, touched on
    the next bar (10:00); every other bar QUIET (long-case ``bars`` mirrored)."""
    ms = TF_MS["15m"]
    t = list(range(arm, until + ms, ms))
    touch = {arm + ms: (101.0, 99.8, 100.5)}
    rows = [_mirror(d, {**touch, **bars}.get(x, QUIET)) for x in t]
    cand = Cand(d, 0, 100.0, 100.0 - d, 100.0 + 3 * d, 100.0 + 5 * d, 0, "choch_ob")
    return _stub_run(t, rows, [cand], lc, rule)


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("d", [1, -1])
def test_engine_closes_the_position_at_21_00_as_a_closed_event(d, rule):
    res = _scenario(_lc(), {_at(21): (101.5, 100.5, 101.2)}, d=d, rule=rule)
    (tr,) = res.trades
    assert (tr.open_t, tr.close_t, tr.hour_utc, tr.why, tr.dir) == (_at(10), _at(21), 10, "SESSION_END", d)
    assert tr.r == pytest.approx(1.2) and tr.legs == [(1.0, "taker")] and tr.bars_held == 44
    assert {k: v for k, v in res.funnel.items() if v} == {"FILLED": 1}              # no funnel key of its own
    assert [e["kind"] for e in res.events] == ["FILLED", "CLOSED"]
    closed = res.events[-1]
    assert (closed["t"], closed["close_t"], closed["why"]) == (_at(21), _at(21), "SESSION_END")


def test_engine_tp1_then_session_end():
    res = _scenario(_lc(), {_at(15): (103.2, 100.5, 103.0), _at(21): (104.5, 100.5, 104.0)})
    (tr,) = res.trades
    assert (tr.close_t, tr.why, tr.r, tr.legs) == (_at(21), "SESSION_END", 3.5, [(0.5, "maker"), (0.5, "taker")])
    assert [e["kind"] for e in res.events] == ["FILLED", "TP1", "CLOSED"]


def test_engine_off_keeps_the_position_open_overnight():
    res = _scenario(_lc(close_at=None), {_at(21): (101.5, 100.5, 101.2)})
    assert res.trades == [] and [e["kind"] for e in res.events] == ["FILLED"]       # still open at the last bar


def test_losses_lists_session_end(tmp_path, capsys):
    res = _scenario(_lc(), {_at(21): (101.5, 100.5, 101.2)})
    res2 = _scenario(_lc(), {_at(12, day=1): (101.5, 98.5, 99.0)}, arm=_at(9, 45, day=1), until=_at(23, 45, day=1))
    trades = res.trades + res2.trades
    assert [t.why for t in trades] == ["SESSION_END", "SL"]
    run = {"recipe": "e2-i1-c3-po3-1", "hash": "000000000000", "entry_tf": "15m", "costs": "fills",
           "fill_rule": "through", "uses_kronos": False, "splits": {"search": {"n": 2}},
           "search_trades": [{**t.to_dict(), "net_r": t.r - cost_r(t, "fills")} for t in trades],
           "per_symbol": {}, "funnel": {"FILLED": 2}}
    f = facts(run)
    assert list(f["by_why"]) == ["SESSION_END", "SL"]
    assert f["by_why"]["SESSION_END"]["n"] == 1 and f["by_why"]["SESSION_END"]["winners"] == 1
    p = tmp_path / "run.json"
    p.write_text(json.dumps(run), encoding="utf-8")
    capsys.readouterr()
    assert main(["losses", str(p)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["by_why"]["SESSION_END"]["n"] == 1 and out["by_why"]["SL"]["n"] == 1


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = _request("1h")
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "15m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="15m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_close_at_utc_h_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


ENGINE = [("1h", "15m"), ("15m", "15m"), ("1h", "5m"), ("15m", "5m"), ("sweep_1h", "15m"), ("sweep_1h", "5m")]


def _engine_recipe(which):
    """A request recipe (asian_range_sweep at trigger.tf ``which``) or sweep_1h + close_at_utc_h 21 (fills at every
    hour, so also after 21:00)."""
    return parse_recipe(_with(_path("sweep_1h"), 21)) if which == "sweep_1h" else _request(which)


def _without_skipped(funnel):
    return {k: v for k, v in funnel.items() if k != "SKIPPED"}


@pytest.mark.parametrize("which, tf", ENGINE)
def test_no_position_outlives_its_deadline_and_nothing_else_changes(which, tf):
    on = _engine_recipe(which)
    raw = _with(_path("sweep_1h"), None) if which == "sweep_1h" else None
    off = parse_recipe(raw) if raw else _request(which, close_at=None)
    cfg = RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(on, tf, symbol)
        t, c = data[tf].index.to_numpy(dtype=np.int64), data[tf]["close"].to_numpy(dtype=float)
        a, b = run_symbol(off, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert _without_skipped(b.funnel) == _without_skipped(a.funnel), symbol        # not a veto: arming unchanged
        assert {e["kind"] for e in b.events} <= {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}, symbol
        assert not any(x.why == "SESSION_END" for x in a.trades), symbol
        seen["off_crossing"] += sum(x.close_t >= session_deadline(x.open_t, 21) for x in a.trades)
        for x in b.trades:
            dl = session_deadline(x.open_t, 21)
            k = int(np.searchsorted(t, dl))                    # the first entry bar opening at or after the deadline
            kc = int(np.searchsorted(t, x.close_t))
            assert t[kc] == x.close_t and kc <= k, (symbol, x)     # no position outlives the deadline bar
            seen["late_fill"] += x.hour_utc >= 21
            if x.why != "SESSION_END":
                if kc == k:                                    # a stop / TP on the deadline bar is checked first
                    assert x.why in ("SL", "BE", "TP1", "TP2"), (symbol, x)
                    seen["stop_or_tp_on_deadline_bar"] += 1
                continue
            assert kc == k and x.bars_held >= 1, (symbol, x)
            risk, w = abs(x.entry - x.sl), 0.5
            rest = (c[k] - x.entry) * x.dir / risk
            if x.legs == [(1.0, "taker")]:
                assert x.r == pytest.approx(rest), (symbol, x)
            else:
                assert x.legs == [(w, "maker"), (w, "taker")], (symbol, x)
                assert x.r == pytest.approx(w * (x.tp1 - x.entry) * x.dir / risk + w * rest), (symbol, x)
            seen["session_end"] += 1
            seen["next_day"] += x.close_t // DAY > x.open_t // DAY
        seen["trades"] += len(b.trades)
    assert seen["trades"] > 0 and seen["off_crossing"] > 0 and seen["session_end"] > 0, seen
    if which == "sweep_1h":
        assert seen["late_fill"] > 0, seen                     # fills at 21:00 or later: deadline on the next day
    else:
        assert seen["late_fill"] == seen["next_day"] == 0, seen    # session_utc {8, 21}: fills before 21:00


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (recipe, entry TF) and fixture
LOOKAHEAD = [("1h", "15m"), ("15m", "15m"), ("15m", "5m"), ("sweep_1h", "15m")]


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


@pytest.mark.parametrize("which, tf", LOOKAHEAD)
def test_clock_exits_do_not_depend_on_later_bars(which, tf):
    """Cuts on clock-exit bars, the bar before each (the position still open) and a grid: every trade closed by the
    cut is unchanged and none closes after it."""
    rec, cfg = _engine_recipe(which), RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        trades = run_symbol(rec, cfg, data, symbol).trades
        exits = [int(np.searchsorted(t, x.close_t)) for x in trades if x.why == "SESSION_END"]
        cuts = _cut_bars(sorted({*exits, *(k - 1 for k in exits)}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            tk = int(t[k])
            part = run_symbol(rec, cfg, _truncate(data, tk + TF_MS[tf]), symbol).trades
            assert [_key(x) for x in part] == [_key(x) for x in trades if x.close_t <= tk], (symbol, k)
            seen["on_cut"] += sum(x.why == "SESSION_END" and x.close_t == tk for x in part)
            seen["before_cut"] += sum(x.why == "SESSION_END" for x in part)
    assert seen["on_cut"] > 0 and seen["before_cut"] > 0, seen
