"""Part ``lifecycle.max_open_same_dir`` (H-e2-i1-seed-3): a cross-symbol cap on open positions per direction.

An optional integer >= 1 (bool / float / string rejected); absent / null = off and left out of ``recipe_hash``. Not a
step of the per-symbol bar loop (``core.py`` / ``positions.py`` stay per symbol): ``u2algo.parts.portfolio.cap_same_dir``
post-processes every symbol's ``SymbolResult`` once in ``u2algo.__main__._run_symbols`` (the worker stage that
``backtest`` and ``batch`` share), before ``run_result``, the Kronos gate sidecar and a holdout opening read them. All
symbols' positions — closed trades [open_t, close_t) and the position still open at a symbol's last bar (a ``FILLED``
without ``CLOSED``, carried by the worker payload; end = +inf) — are walked once in (open_t, symbol) order; a candidate
is refused when the ACCEPTED positions of its direction with open_t <= its open_t < end already number >= cap. A
refused position holds no slot; its trade (and its FILLED / TP1 / CLOSED events) is dropped and it counts under its
symbol's funnel key ``CONCENTRATED``. The paper runner replays per symbol and refuses a recipe that sets the key."""
import copy
import dataclasses
import json
import math
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo import __main__ as M
from u2algo.engine import worker
from u2algo.engine.core import RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.engine.metrics import run_result, search_net_r
from u2algo.engine.positions import Trade
from u2algo.parts.portfolio import CONCENTRATED, cap_same_dir, still_open
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.research import ledger
from u2algo.research.splits import SPLITS
from u2algo.runner import __main__ as runner_cli
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KEY = "max_open_same_dir"
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}                 # before this part existed (tests/test_recipe.py)
BASE = "e1-i2-e1-sizing-2"                              # the 5m champion the request recipes change
BASE_HASH = "39b39faeef6a"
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
REQUEST = {"e2-i1-e3-guardian-1": 2, "e2-i1-e3-guardian-2": 1}
H = 3_600_000


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["lifecycle"][KEY] = value
    return raw


# ---- synthetic positions -------------------------------------------------------------------------------------------

def _tr(symbol, d, open_t, close_t, r=1.0):
    return Trade(symbol, d, open_t, close_t, 100.0, 100.0 - d, 100.0 + 2 * d, math.nan, r, "TP1" if r > 0 else "SL",
                 [(1.0, "maker" if r > 0 else "taker")], "pre_choch_fvg", -0.5, max(r, 0.0), close_t - open_t, 0,
                 (open_t // H) % 24)


def _filled(d, open_t):
    return {"kind": "FILLED", "t": open_t, "dir": d, "open_t": open_t, "entry": 100.0, "sl": 100.0 - d,
            "tp1": 100.0 + 2 * d, "tp2": None, "src": "pre_choch_fvg"}


def _results(spec, order=None, r=1.0):
    """{symbol: SymbolResult} in the backtest worker's shape from {symbol: [(dir, open_t, close_t)]}: close_t None =
    the position still open at the symbol's last bar (only its FILLED event, as the worker payload carries it)."""
    out = {}
    for sym in (order or list(spec)):
        ps = spec[sym]
        out[sym] = SymbolResult([_tr(sym, d, o, c, r) for d, o, c in ps if c is not None],
                                {"ARMED": len(ps) + 1, "FILLED": len(ps), "SKIPPED": 1},
                                [_filled(d, o) for d, o, c in ps if c is None])
    return out


def _positions(res):
    """(dir, open_t, close_t or None) of a SymbolResult's positions: its trades, then its still-open one."""
    return ([(t.dir, t.open_t, t.close_t) for t in res.trades]
            + [(e["dir"], e["open_t"], None) for e in still_open(res.events)])


def _kept(out):
    return {s: _positions(r) for s, r in out.items()}


def _conc(out):
    return {s: r.funnel[CONCENTRATED] for s, r in out.items() if CONCENTRATED in r.funnel}


def _decisions(results, cap):
    """{(symbol, open_t, dir): accepted} for every position of ``results`` under ``cap``; positions of one symbol that
    share (open_t, dir) (a fill-bar stop, then another fill on that bar) must share the decision."""
    out = cap_same_dir(results, cap)
    dec = {}
    for s, r in results.items():
        kept = Counter((d, o) for d, o, _ in _positions(out[s]))
        mine = Counter((d, o) for d, o, _ in _positions(r))
        refused = 0
        for (d, o), n in mine.items():
            assert kept[(d, o)] in (0, n), (s, o, d)
            dec[(s, o, d)] = kept[(d, o)] == n
            refused += 0 if kept[(d, o)] else n
        assert out[s].funnel.get(CONCENTRATED, 0) == refused, s
        assert CONCENTRATED in out[s].funnel or refused == 0, s
    return dec


# ---- the rule: the request's cases ---------------------------------------------------------------------------------

def test_third_long_is_refused_at_cap_2():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12)], "SOLUSDT": [(1, 2, 5)]})
    out = cap_same_dir(res, 2)
    assert _kept(out) == {"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12)], "SOLUSDT": []}
    assert _conc(out) == {"SOLUSDT": 1}
    assert out["SOLUSDT"].funnel == {"ARMED": 2, "FILLED": 1, "SKIPPED": 1, "CONCENTRATED": 1}
    assert out["BTCUSDT"].funnel == res["BTCUSDT"].funnel and CONCENTRATED not in out["ETHUSDT"].funnel


def test_the_cap_is_per_direction():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12)], "SOLUSDT": [(-1, 2, 5)]})
    out = cap_same_dir(res, 2)
    assert _kept(out) == _kept(res) and _conc(out) == {}


def test_a_long_does_not_count_against_shorts():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(-1, 1, 4)], "SOLUSDT": [(-1, 2, 6)]})
    out = cap_same_dir(res, 1)
    assert _kept(out) == {"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(-1, 1, 4)], "SOLUSDT": []}
    assert _conc(out) == {"SOLUSDT": 1}


@pytest.mark.parametrize("d", [1, -1])
def test_close_t_is_exclusive(d):
    out = cap_same_dir(_results({"BTCUSDT": [(d, 0, 5)], "ETHUSDT": [(d, 5, 9)]}), 1)
    assert _kept(out) == {"BTCUSDT": [(d, 0, 5)], "ETHUSDT": [(d, 5, 9)]} and _conc(out) == {}
    out = cap_same_dir(_results({"BTCUSDT": [(d, 0, 5)], "ETHUSDT": [(d, 4, 9)]}), 1)    # one bar earlier: refused
    assert _kept(out) == {"BTCUSDT": [(d, 0, 5)], "ETHUSDT": []} and _conc(out) == {"ETHUSDT": 1}


@pytest.mark.parametrize("d", [1, -1])
def test_a_tie_on_open_t_goes_to_the_first_symbol_name(d):
    spec = {"BTCUSDT": [(d, 7, 9)], "ETHUSDT": [(d, 7, 9)]}
    for order in (["BTCUSDT", "ETHUSDT"], ["ETHUSDT", "BTCUSDT"]):
        out = cap_same_dir(_results(spec, order), 1)
        assert list(out) == order                                          # the input's symbol order is kept
        assert _kept(out) == {"BTCUSDT": [(d, 7, 9)], "ETHUSDT": []} and _conc(out) == {"ETHUSDT": 1}


def test_a_refused_position_holds_no_slot():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 2, 20)], "SOLUSDT": [(1, 12, 15)]})
    out = cap_same_dir(res, 1)
    assert _kept(out) == {"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [], "SOLUSDT": [(1, 12, 15)]}
    assert _conc(out) == {"ETHUSDT": 1}


def test_a_zero_length_position_blocks_nobody():
    res = _results({"ADAUSDT": [(1, 5, 5)], "BCHUSDT": [(1, 5, 8)]})
    out = cap_same_dir(res, 1)
    assert _kept(out) == _kept(res) and _conc(out) == {}
    assert out["ADAUSDT"].trades[0].bars_held == 0
    # but it is a candidate like any other: inside an accepted interval it is refused
    out = cap_same_dir(_results({"ADAUSDT": [(1, 5, 5)], "AAAUSDT": [(1, 0, 10)]}), 1)
    assert _kept(out) == {"ADAUSDT": [], "AAAUSDT": [(1, 0, 10)]} and _conc(out) == {"ADAUSDT": 1}


def test_a_position_still_open_at_the_last_bar_blocks_to_the_end():
    res = _results({"BTCUSDT": [(1, 100, None)], "ETHUSDT": [(1, 150, 160)]})
    out = cap_same_dir(res, 1)
    assert _kept(out) == {"BTCUSDT": [(1, 100, None)], "ETHUSDT": []} and _conc(out) == {"ETHUSDT": 1}
    assert out["BTCUSDT"].events == res["BTCUSDT"].events


def test_a_refused_still_open_position_counts_under_concentrated():
    res = _results({"BTCUSDT": [(1, 0, 200)], "ETHUSDT": [(-1, 20, 40), (1, 150, None)]})
    out = cap_same_dir(res, 1)
    assert _kept(out) == {"BTCUSDT": [(1, 0, 200)], "ETHUSDT": [(-1, 20, 40)]} and _conc(out) == {"ETHUSDT": 1}
    assert out["ETHUSDT"].events == [] and still_open(out["ETHUSDT"].events) == []


def test_inputs_are_not_mutated():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12), (1, 12, None)], "SOLUSDT": [(1, 2, 5)]})
    before = {s: (copy.deepcopy(r.trades), dict(r.funnel), copy.deepcopy(r.events)) for s, r in res.items()}
    out = cap_same_dir(res, 1)
    assert _conc(out) == {"ETHUSDT": 1, "SOLUSDT": 1}
    for s, r in res.items():
        assert (r.trades, r.funnel, r.events) == before[s], s
        assert out[s] is not r and out[s].trades is not r.trades and out[s].funnel is not r.funnel, s
        assert out[s].events is not r.events, s


def test_unset_cap_returns_the_results_unchanged():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12)], "SOLUSDT": [(1, 2, None)]})
    before = {s: (copy.deepcopy(r.trades), dict(r.funnel), copy.deepcopy(r.events)) for s, r in res.items()}
    assert cap_same_dir(res, None) is res
    assert {s: (r.trades, r.funnel, r.events) for s, r in res.items()} == before


# ---- the rule: edge cases ------------------------------------------------------------------------------------------

def test_no_data():
    assert cap_same_dir({}, 1) == {}
    out = cap_same_dir({"BTCUSDT": SymbolResult(), "ETHUSDT": SymbolResult([], {"SEEN": 3})}, 1)
    assert [(r.trades, r.funnel, r.events) for r in out.values()] == [([], {}, []), ([], {"SEEN": 3}, [])]


def test_a_cap_never_reached_keeps_every_position_in_new_objects():
    res = _results({"BTCUSDT": [(1, 0, 10)], "ETHUSDT": [(1, 1, 12)], "SOLUSDT": [(1, 2, None)]})
    out = cap_same_dir(res, 3)
    assert _kept(out) == _kept(res) and _conc(out) == {}
    assert all(out[s].trades == r.trades and out[s].funnel == r.funnel and out[s] is not r for s, r in res.items())


def test_both_directions_are_capped_independently():
    spec = {"AAAUSDT": [(1, 0, 10)], "BBBUSDT": [(-1, 0, 10)], "CCCUSDT": [(1, 1, 10)], "DDDUSDT": [(-1, 1, 10)],
            "EEEUSDT": [(1, 2, 10)], "FFFUSDT": [(-1, 2, 10)], "GGGUSDT": [(1, 10, 11)], "HHHUSDT": [(-1, 9, 11)]}
    out = cap_same_dir(_results(spec), 2)
    assert _conc(out) == {"EEEUSDT": 1, "FFFUSDT": 1, "HHHUSDT": 1}
    assert _kept(out)["GGGUSDT"] == [(1, 10, 11)]                          # both longs closed on bar 10


def test_every_refused_position_of_a_symbol_is_counted():
    res = _results({"BTCUSDT": [(1, 0, 100)], "ETHUSDT": [(1, 5, 10), (-1, 20, 30), (1, 40, 50), (1, 60, None)]})
    out = cap_same_dir(res, 1)
    assert _kept(out)["ETHUSDT"] == [(-1, 20, 30)] and _conc(out) == {"ETHUSDT": 3}
    assert out["ETHUSDT"].funnel["FILLED"] == 4                           # FILLED stays as the replay counted it


def test_a_symbol_does_not_block_its_own_next_position():
    """A symbol's positions never overlap; one closing on bar T and the next filling on T both stand at cap 1."""
    res = _results({"BTCUSDT": [(1, 0, 5), (1, 5, 5), (1, 5, 9), (1, 9, None)]})
    assert _kept(cap_same_dir(res, 1)) == _kept(res)


def test_the_events_of_refused_positions_are_removed():
    """In-memory replays (run_symbol) log every event: the FILLED / TP1 / CLOSED of a refused position go, its ARMED
    (the limit did rest) and every other position's events stay, in order."""
    a, b, c = _tr("BTCUSDT", 1, 0, 10), _tr("ETHUSDT", 1, 2, 8), _tr("ETHUSDT", -1, 9, 12)
    armed = {"kind": "ARMED", "t": 1, "dir": 1, "limit": 100.0, "sl": 99.0, "tp1": 102.0, "tp2": None, "src": "x"}
    eth = [armed, _filled(1, 2), {"kind": "TP1", "t": 4, "dir": 1, "open_t": 2, "tp1": 102.0, "sl": 100.0},
           {"kind": "CLOSED", "t": 8, **b.to_dict()}, _filled(-1, 9), {"kind": "CLOSED", "t": 12, **c.to_dict()}]
    btc = [_filled(1, 0), {"kind": "CLOSED", "t": 10, **a.to_dict()}]
    res = {"BTCUSDT": SymbolResult([a], {"FILLED": 1}, btc), "ETHUSDT": SymbolResult([b, c], {"FILLED": 2}, eth)}
    out = cap_same_dir(res, 1)
    assert out["ETHUSDT"].trades == [c] and out["ETHUSDT"].funnel == {"FILLED": 2, "CONCENTRATED": 1}
    assert out["ETHUSDT"].events == [armed, eth[4], eth[5]]
    assert out["BTCUSDT"].events == btc and out["BTCUSDT"].trades == [a]


def test_still_open_is_the_filled_without_a_closed():
    a = _tr("BTCUSDT", 1, 5, 5)
    ev = [_filled(1, 0), {"kind": "CLOSED", "t": 3, **_tr("BTCUSDT", 1, 0, 3).to_dict()},
          _filled(1, 5), {"kind": "CLOSED", "t": 5, **a.to_dict()}, _filled(1, 5)]   # stopped on its fill bar, refilled
    assert still_open(ev) == [ev[4]]
    assert still_open(ev[:4]) == [] and still_open([]) == []
    assert still_open(ev[:1]) == [ev[0]]


# ---- recipe schema -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cap", [1, 2, 3, 10])
def test_max_open_same_dir_loads_from_the_lifecycle_block(cap):
    r = parse_recipe(_with(_path(f"gen/{BASE}"), cap))
    assert r.lifecycle.max_open_same_dir == cap and isinstance(r.lifecycle.max_open_same_dir, int)
    assert r.lifecycle.close_at_utc_h is None and r.lifecycle.be_at_r is None and r.lifecycle.tp1_at_r is None


def test_max_open_same_dir_is_keyword_only_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.max_open_same_dir is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, 1.5).be_at_r == 1.5                 # positional order unchanged
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, None, 1.0).tp1_at_r == 1.0
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, max_open_same_dir=2).max_open_same_dir == 2
    with pytest.raises(TypeError):
        Lifecycle(24.0, 36.0, 50.0, True, 6, None, None, 2)
    names = [f.name for f in dataclasses.fields(Lifecycle)]
    assert KEY in names and names[-2:] == ["be_at_r", "tp1_at_r"]


@pytest.mark.parametrize("name", sorted(PORTED) + [f"gen/{BASE}"])
def test_unset_max_open_same_dir_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.max_open_same_dir is None and null.lifecycle.max_open_same_dir is None
    assert recipe_hash(absent) == recipe_hash(null) == {**PORTED, f"gen/{BASE}": BASE_HASH}[name]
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


@pytest.mark.parametrize("name", sorted(PORTED) + [f"gen/{BASE}"])
def test_set_max_open_same_dir_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), 2))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.max_open_same_dir", None, 2)]
    assert diff_recipes(r, base) == [("lifecycle.max_open_same_dir", 2, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), 1))) not in (recipe_hash(r), recipe_hash(base))
    assert recipe_hash(parse_recipe(_with(_path(name), 2))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [0, -1, -5])
def test_a_cap_below_1_is_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.max_open_same_dir: must be > 0"):
        parse_recipe(_with(_path("sweep_1h"), bad))


@pytest.mark.parametrize("bad", [1.5, 2.0, 1.0, True, False, "2", [2], {"n": 2}])
def test_a_non_integer_cap_is_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.max_open_same_dir: expected an integer"):
        parse_recipe(_with(_path("sweep_1h"), bad))


def test_an_invalid_cap_is_listed_with_the_other_errors():
    raw = _with(_path("sweep_1h"), 0)
    raw["lifecycle"]["tp1_close_pct"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.max_open_same_dir" in str(e.value) and "lifecycle.tp1_close_pct" in str(e.value)


def test_the_other_lifecycle_keys_stay_required_and_no_max_open_total():
    raw = _with(_path("sweep_1h"), 2)
    del raw["lifecycle"]["max_pending"]
    with pytest.raises(ValueError, match=r"lifecycle\.max_pending: missing key"):
        parse_recipe(raw)
    raw = _with(_path("sweep_1h"), 2)
    raw["lifecycle"]["max_open_total"] = 3
    with pytest.raises(ValueError, match=r"lifecycle\.max_open_total: unknown key"):
        parse_recipe(raw)


def test_max_open_same_dir_needs_no_extra_interval():
    base = load_recipe(_path("sweep_1h"))
    for tf in ("3m", "5m", "15m"):
        assert required_intervals(parse_recipe(_with(_path("sweep_1h"), 1)), tf) == required_intervals(base, tf)


@pytest.mark.parametrize("name", sorted(REQUEST))
def test_request_recipes_validate_and_change_only_the_cap(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert M.main(["validate", str(path)]) == 0
    r, base = load_recipe(path), load_recipe(_path(f"gen/{BASE}"))
    assert r.lifecycle.max_open_same_dir == REQUEST[name]
    assert recipe_hash(r) == recipe_hash(parse_recipe(_with(_path(f"gen/{BASE}"), REQUEST[name])))
    assert diff_recipes(base, r) == [("lifecycle.max_open_same_dir", None, REQUEST[name]), ("name", BASE, name)]
    capsys.readouterr()
    assert M.main(["diff", str(_path(f"gen/{BASE}")), str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1:] == [f"lifecycle.max_open_same_dir: null -> {REQUEST[name]}", f'name: "{BASE}" -> "{name}"']


def test_both_request_recipes_validate_in_one_call():
    paths = [GEN / f"{n}.yaml" for n in sorted(REQUEST)]
    if not all(p.exists() for p in paths):
        pytest.skip("the request recipes are not in this checkout")
    assert M.main(["validate", *map(str, paths)]) == 0


def test_cli_validate_rejects_a_bad_cap(tmp_path):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    for bad in (0, -1, 1.5, True, "2"):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), bad), sort_keys=False), encoding="utf-8")
        assert M.main(["validate", str(p)]) == 1, bad
    for ok in (1, 2):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), ok), sort_keys=False), encoding="utf-8")
        assert M.main(["validate", str(p)]) == 0, ok


# ---- the per-symbol replay ignores the key -------------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name, tf", [("sweep_1h", "15m"), (f"gen/{BASE}", "5m")])
def test_run_symbol_does_not_read_the_cap(name, tf, symbol):
    base, capped = load_recipe(_path(name)), parse_recipe(_with(_path(name), 1))
    cfg = RunConfig(entry_tf=tf)
    data = _data(base, tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(capped, cfg, data, symbol)
    assert a.trades and [_key(t) for t in a.trades] == [_key(t) for t in b.trades]
    assert a.funnel == b.funnel and a.events == b.events and CONCENTRATED not in b.funnel


# ---- the worker carries the still-open position; _run_symbols applies the cap --------------------------------------

def _in_process(monkeypatch, cut=None):
    """``worker.run_workers`` running each job's ``worker.main`` in this process on the fixture bars (closed by
    ``cut`` when given) instead of a subprocess on the kline cache."""
    def load_data(recipe, tf, symbol, start, end, cache_root=None):
        data = _data(recipe, tf, symbol)
        return data if cut is None else _truncate(data, cut)

    def run_workers(jobs, env, max_workers=worker.MAX_WORKERS):
        done = {}
        for name, cmd in jobs.items():
            assert cmd[1:3] == ["-m", "u2algo.engine.worker"]
            done[name] = subprocess.CompletedProcess(cmd, worker.main(cmd[3:]), "", "")
        return done

    monkeypatch.setattr(worker, "load_data", load_data)
    monkeypatch.setattr(worker, "run_workers", run_workers)


def _write(tmp_path, raw, stem):
    raw = {**raw, "name": stem}
    p = tmp_path / f"{stem}.yaml"
    p.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return p


def _replay(rec, tf, cut=None):
    out = {}
    for s in SYMBOLS:
        data = _data(rec, tf, s)
        out[s] = run_symbol(rec, RunConfig(entry_tf=tf), data if cut is None else _truncate(data, cut), s)
    return out


def _crossing(rec, tf):
    """(symbol, open_t, dir) of the first cap-1 refusal on the fixtures and (symbol, open_t) of its accepted blocker,
    which closes on a later bar."""
    full = _replay(rec, tf)
    dec = _decisions(full, 1)
    for (s, o, d), ok in sorted(dec.items(), key=lambda x: x[0][1]):
        if not ok:
            for s2, r in full.items():
                for d2, o2, c2 in _positions(r):
                    if s2 != s and d2 == d and dec[(s2, o2, d2)] and o2 <= o < (math.inf if c2 is None else c2):
                        return (s, o, d), (s2, o2)
    raise AssertionError("no cap-1 refusal on the fixtures")


def test_the_worker_payload_carries_the_position_still_open_at_the_last_bar(tmp_path, monkeypatch):
    rec_path, tf = _path("sweep_1h"), "5m"
    rec = load_recipe(rec_path)
    (s, o, d), (s2, o2) = _crossing(rec, tf)
    cut = o + TF_MS[tf]                                  # the refused fill bar closed; the blocker still open
    _in_process(monkeypatch, cut)
    out = tmp_path / "w.json"
    assert worker.main(["--recipe", str(rec_path), "--tf", tf, "--symbol", s2, "--fill-rule", "through",
                        "--start", "0", "--end", "1", "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    want = run_symbol(rec, RunConfig(entry_tf=tf), _truncate(_data(rec, tf, s2), cut), s2)
    assert set(payload) == {"symbol", "entry_tf", "trades", "funnel", "open"}
    assert [e["open_t"] for e in payload["open"]] == [o2] and payload["open"] == still_open(want.events)
    got = worker.read_output(out)
    assert got.events == still_open(want.events) and got.funnel == want.funnel
    assert [_key(t) for t in got.trades] == [_key(t) for t in want.trades]
    # a replay with nothing open at its last bar carries an empty list
    monkeypatch.setattr(worker, "load_data", lambda recipe, tf, symbol, start, end, cache_root=None:
                        _truncate(_data(recipe, tf, symbol), o2))
    assert worker.main(["--recipe", str(rec_path), "--tf", tf, "--symbol", s2, "--fill-rule", "through",
                        "--start", "0", "--end", "1", "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["open"] == [] and worker.read_output(out).events == []


@pytest.mark.parametrize("name, tf", [("sweep_1h", "5m"), (f"gen/{BASE}", "5m")])
def test_run_symbols_caps_the_workers_outputs(name, tf, tmp_path, monkeypatch):
    raw = _with(_path(name), 1)
    p = _write(tmp_path, raw, "capped")
    rec = parse_recipe(raw)
    _in_process(monkeypatch)
    results, failed = M._run_symbols(p, tf, SYMBOLS, "through", 0, 1)
    assert failed == []
    want = cap_same_dir(_replay(rec, tf), 1)
    assert sum(r.funnel.get(CONCENTRATED, 0) for r in results.values()) > 0
    for s in SYMBOLS:
        assert [_key(t) for t in results[s].trades] == [_key(t) for t in want[s].trades], s
        assert results[s].funnel == want[s].funnel and results[s].events == still_open(want[s].events), s


def test_run_symbols_without_the_key_returns_the_workers_outputs(tmp_path, monkeypatch):
    p = _write(tmp_path, _raw(_path("sweep_1h")), "plain")
    rec = load_recipe(p)
    _in_process(monkeypatch)
    results, failed = M._run_symbols(p, "5m", SYMBOLS, "through", 0, 1)
    raw = _replay(rec, "5m")
    assert failed == [] and _decisions(raw, 1) and not all(_decisions(raw, 1).values())    # cap 1 would bind
    for s in SYMBOLS:
        assert [_key(t) for t in results[s].trades] == [_key(t) for t in raw[s].trades], s
        assert results[s].funnel == raw[s].funnel and CONCENTRATED not in results[s].funnel, s


def test_a_position_open_at_the_cut_blocks_through_the_worker_payload(tmp_path, monkeypatch):
    """Truncated at the refused fill's bar, its blocker is still open at the last bar: only the payload's open position
    keeps the refusal (without it the crossing position would be nothing and the earlier decision would change)."""
    raw = _with(_path("sweep_1h"), 1)
    p = _write(tmp_path, raw, "capped")
    rec = parse_recipe(raw)
    (s, o, d), (s2, o2) = _crossing(rec, "5m")
    cut = o + TF_MS["5m"]
    _in_process(monkeypatch, cut)
    results, failed = M._run_symbols(p, "5m", SYMBOLS, "through", 0, 1)
    assert failed == [] and [e["open_t"] for e in results[s2].events] == [o2]       # the blocker is open at the cut
    full = _decisions(_replay(rec, "5m"), 1)
    assert results[s].funnel.get(CONCENTRATED, 0) == sum(not ok for x, ok in full.items() if x[0] == s and x[1] < cut)
    assert (d, o) not in [(x[0], x[1]) for x in _positions(results[s])]               # refused, as with all the data
    part = _replay(rec, "5m", cut)
    blind = {**part, s2: SymbolResult(part[s2].trades, part[s2].funnel, [])}      # the blocker's FILLED not carried
    assert _decisions(part, 1)[(s, o, d)] is False and _decisions(blind, 1)[(s, o, d)] is True


def test_backtest_writes_the_capped_run(tmp_path, monkeypatch, capsys):
    p = _write(tmp_path, _with(_path("sweep_1h"), 1), "capped")
    rec = load_recipe(p)
    _in_process(monkeypatch)
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "run.json"
    assert M.main(["backtest", "--recipe", str(p), "--tf", "5m", "--symbols", ",".join(SYMBOLS),
                   "--out", str(out)]) == 0
    got = json.loads(out.read_text(encoding="utf-8"))
    capped = cap_same_dir(_replay(rec, "5m"), 1)
    want = json.loads(json.dumps(ledger.json_safe(run_result(rec, RunConfig("5m"), capped))))
    assert got == want
    assert got["funnel"][CONCENTRATED] == sum(r.funnel.get(CONCENTRATED, 0) for r in capped.values()) > 0


# ---- end to end: run_result on the capped results ------------------------------------------------------------------

def test_run_result_scores_only_the_accepted_trades_and_pools_concentrated():
    s0, v0 = SPLITS["search"][0], SPLITS["validation"][0]
    spec = {"BTCUSDT": [(1, s0 - 10 * H, s0 + 2 * H), (1, v0 + H, v0 + 3 * H)],   # warm-up long crossing the start
            "ETHUSDT": [(1, s0 + H, s0 + 3 * H), (-1, s0 + 3 * H, s0 + 5 * H)],
            "SOLUSDT": [(1, s0 + 2 * H, s0 + 4 * H)],
            "XRPUSDT": [(-1, s0 + 4 * H, s0 + 6 * H), (-1, v0 + 2 * H, None)]}
    res = _results(spec, r=-1.0)
    capped = cap_same_dir(res, 1)
    assert _conc(capped) == {"ETHUSDT": 1, "XRPUSDT": 1}
    assert _kept(capped)["ETHUSDT"] == [(-1, s0 + 3 * H, s0 + 5 * H)] and _kept(capped)["XRPUSDT"] == [
        (-1, v0 + 2 * H, None)]
    rec = parse_recipe(_with(_path(f"gen/{BASE}"), 1))
    cfg = RunConfig("5m")
    full, got = run_result(rec, cfg, res), run_result(rec, cfg, capped)
    assert full["splits"]["search"]["n"] == 4 and got["splits"]["search"]["n"] == 2
    assert [(t["symbol"], t["open_t"]) for t in got["search_trades"]] == [("SOLUSDT", s0 + 2 * H),
                                                                         ("ETHUSDT", s0 + 3 * H)]
    assert got["per_symbol"]["ETHUSDT"]["search"]["n"] == 1 and got["per_symbol"]["XRPUSDT"]["search"]["n"] == 0
    assert got["funnel"][CONCENTRATED] == 2 and CONCENTRATED not in full["funnel"]
    assert got["funnel"]["FILLED"] == full["funnel"]["FILLED"] == 7
    assert len(search_net_r(rec, cfg, capped)) == 2                     # the Kronos sidecar reads the same trades


# ---- look-ahead ----------------------------------------------------------------------------------------------------

def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _random_spec(rng, n_bars, symbols):
    """Per symbol, consecutive positions on a bar grid [0, n_bars): random direction, length (0 = closed on the fill
    bar) and gap (0 = the next fills on the closing bar); the last one may still be open (close None)."""
    spec = {}
    for s in symbols:
        ps, t = [], int(rng.integers(0, 12))
        while t < n_bars:
            d, c = int(rng.choice([1, -1])), t + int(rng.choice([0, 1, 2, 3, 5, 8, 13, 21, 34]))
            if c >= n_bars:
                ps.append((d, t, None))
                break
            ps.append((d, t, c))
            t = c + int(rng.choice([0, 0, 1, 2, 4, 9]))
        spec[s] = ps
    return spec


def _cut_spec(spec, k):
    """The positions known by the close of bar k: opened by k; closed only when their closing bar is <= k."""
    return {s: [(d, o, c if c is not None and c <= k else None) for d, o, c in ps if o <= k] for s, ps in spec.items()}


@pytest.mark.parametrize("cap", [1, 2, 3])
@pytest.mark.parametrize("seed", range(6))
def test_synthetic_decisions_do_not_depend_on_later_bars(seed, cap):
    rng = np.random.default_rng(seed)
    spec = _random_spec(rng, 300, ["ADAUSDT", "BCHUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"])
    full = _decisions(_results(spec, list(rng.permutation(sorted(spec)))), cap)
    assert not all(full.values()) and any(full.values())
    cuts = sorted({*range(0, 300, 11), *(o for (_, o, _), ok in full.items() if not ok)})
    assert len(cuts) >= 20
    for k in cuts:
        part = _decisions(_results(_cut_spec(spec, k)), cap)
        assert part == {x: ok for x, ok in full.items() if x[1] <= k}, k


LOOKAHEAD = [(f"gen/{BASE}", "5m"), ("sweep_1h", "5m")]     # the request recipe; sweep_1h: more refusals


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_fixture_decisions_do_not_depend_on_later_bars(name, tf):
    """SOLUSDT + XRPUSDT replayed with run_symbol on every interval truncated to the bars closed by each cut: every
    decision for a position opened before the cut is the full-data one; positions not closed by the cut are still open
    (FILLED without CLOSED), positions opened after it are gone."""
    rec = parse_recipe(_with(_path(name), 1))
    ms = TF_MS[tf]
    datas = {s: _data(rec, tf, s) for s in SYMBOLS}
    t = datas["SOLUSDT"][tf].index.to_numpy(dtype=np.int64)
    assert all((d[tf].index.to_numpy(dtype=np.int64) == t).all() for d in datas.values())
    full = {s: run_symbol(rec, RunConfig(entry_tf=tf), datas[s], s) for s in SYMBOLS}
    dec = _decisions(full, 1)
    refused = sorted(o for (_, o, _), ok in dec.items() if not ok)
    assert refused, "no cap-1 refusal on the fixtures: the check would be vacuous"
    marks = [int(np.searchsorted(t, o)) for o in refused]
    grid = {int(k) for k in np.linspace(len(t) // 10, len(t) - 2, 20).astype(int)}
    cuts = sorted(grid | set(marks) | {k - 1 for k in marks})
    assert len(cuts) >= 20
    seen = Counter()
    for k in cuts:
        cut = int(t[k]) + ms
        part = {s: run_symbol(rec, RunConfig(entry_tf=tf), _truncate(datas[s], cut), s) for s in SYMBOLS}
        for s in SYMBOLS:
            want = [(d, o, c if c is not None and c + ms <= cut else None) for d, o, c in _positions(full[s]) if o < cut]
            assert _positions(part[s]) == want, (s, k)
            seen["open_at_cut"] += sum(c is None for _, _, c in want)
        got = _decisions(part, 1)
        assert got == {x: ok for x, ok in dec.items() if x[1] < cut}, k
        seen["refused"] += sum(not ok for ok in got.values())
        live = {(s, d) for s in SYMBOLS for d, _, c in _positions(cap_same_dir(part, 1)[s]) if c is None}
        seen["refused_by_open"] += sum(not ok and any((s2, d) in live for s2 in SYMBOLS if s2 != s)
                                       for (s, o, d), ok in got.items() if o == int(t[k]))
    assert seen["open_at_cut"] > 0 and seen["refused"] > 0 and seen["refused_by_open"] > 0, seen


# ---- the paper runner replays per symbol: it refuses the key (fail closed) -----------------------------------------

def test_the_paper_runner_refuses_a_capped_recipe(tmp_path, monkeypatch, capsys):
    p = _write(tmp_path, _with(_path("sweep_1h"), 2), "capped")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner_cli.paper, "step", lambda *a: pytest.fail("a capped recipe must not run uncapped"))
    with pytest.raises(SystemExit) as e:
        runner_cli.main(["--recipe", str(p), "--tf", "15m", "--once"])
    assert e.value.code == 2 and "lifecycle.max_open_same_dir" in capsys.readouterr().err
    assert not (tmp_path / "state").exists()


def test_the_drift_report_refuses_a_capped_recipe(tmp_path, monkeypatch, capsys):
    p = _write(tmp_path, _with(_path("sweep_1h"), 1), "capped")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        runner_cli.main(["report", "--drift", "--recipe", str(p), "--tf", "15m"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and "lifecycle.max_open_same_dir" in err and "no paper state" not in err


def test_the_paper_runner_still_runs_an_uncapped_recipe(tmp_path, monkeypatch):
    p = _write(tmp_path, _with(_path("sweep_1h"), None), "plain")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    calls = []
    monkeypatch.setattr(runner_cli.paper, "step", lambda recipe, *a: calls.append(recipe.name) or [])
    assert runner_cli.main(["--recipe", str(p), "--tf", "15m", "--once"]) == 0 and calls == ["plain"]
