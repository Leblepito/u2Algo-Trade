"""Part ``filters.rel_strength`` (H-e3-i1-seed-3, e3-guardian): cross-sectional relative-strength selection.

``{lookback_h, top_k, bottom_k}``: all three keys required, integers >= 1 (bool rejected), no other key; absent / null =
off and left out of ``recipe_hash``. Not a step of the per-symbol bar loop: ``u2algo.parts.portfolio.rel_strength(
results, cfg, closes_1h)`` post-processes every symbol's ``SymbolResult`` once in ``u2algo.__main__._run_symbols``,
BEFORE ``cap_same_dir`` (rank first, then cap: a dropped fill takes no ``max_open_same_dir`` slot), from the 1h closes
of every symbol of the run (``u2algo.data.klines.load``: the run window plus lookback_h + 1 h of warm-up). Candidates
are the positions cap_same_dir walks (closed trades and the still-open FILLED). For a fill at open_t: L = floor(open_t /
1h) * 1h - 1h (the last 1h bar closed by open_t); ret = close[L] / close[L - lookback_h h] - 1 for every symbol with
both bars; symbols ranked by (ret desc, name asc); a long is kept iff its symbol is among the first top_k, a short iff
among the last bottom_k; otherwise (also when its own symbol has no ret: fail closed) it is dropped, counted under its
symbol's funnel key ``WEAK_RS``, and its FILLED / TP1 / CLOSED events are removed. The paper runner (per symbol)
refuses a recipe that sets it."""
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
from u2algo.data import klines
from u2algo.engine import worker
from u2algo.engine.core import RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.engine.metrics import run_result
from u2algo.engine.positions import Trade
from u2algo.parts.portfolio import CONCENTRATED, WEAK_RS, cap_same_dir, per_symbol_only, rel_strength, still_open
from u2algo.recipe import Filters, RelStrength, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.research import ledger
from u2algo.runner import __main__ as runner_cli
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KEY = "rel_strength"
H, M5 = TF_MS["1h"], TF_MS["5m"]
T0 = 1704067200000                                      # 2024-01-01 00:00 UTC
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}                 # before this part existed (tests/test_recipe.py)
BASE_HASHES = {"gen/e1-i2-e1-sizing-2": "39b39faeef6a", "gen/e2-i8-e3-guardian-2": "11d3c1a03c8b"}
REQUEST = {"e3-i1-e3-guardian-1": "gen/e1-i2-e1-sizing-2", "e3-i1-e3-guardian-2": "gen/e2-i8-e3-guardian-2"}
BLOCK = {"lookback_h": 168, "top_k": 5, "bottom_k": 5}  # the request recipes' setting
# `python -m u2algo validate` of every tracked recipe before this part existed (the 4 ported ones and recipes/gen)
PINNED_HASHES = {"gen/e1-i1-c2-fvg-ob-1": "6257b5250826", "gen/e1-i1-c2-fvg-ob-2": "1280269ec1f5",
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
    "gen/e2-i1-c3-po3-1": "a9d1e94cd6d9", "gen/e2-i1-c3-po3-2": "d8218be67ba0",
    "gen/e2-i1-e3-guardian-1": "5555bbdb609d", "gen/e2-i1-e3-guardian-2": "20b447761faf",
    "gen/e2-i1-s3-regime-1": "de35968eadf8", "gen/e2-i1-s3-regime-2": "55f4c65d3ced",
    "gen/e2-i10-c1-patterns-1": "6b25f991cf9c", "gen/e2-i10-c1-patterns-2": "55bd71f21a02",
    "gen/e2-i10-comparator-1": "55bd71f21a02", "gen/e2-i10-e2-trade-mgmt-1": "1acd42bf8735",
    "gen/e2-i10-e2-trade-mgmt-2": "3574755ed03b", "gen/e2-i10-s3-regime-1": "4b8c03bad458",
    "gen/e2-i10-s3-regime-2": "0ddbd2fee0b7", "gen/e2-i2-c2-fvg-ob-1": "cd73fa379134",
    "gen/e2-i2-c2-fvg-ob-2": "e9f820bfa5bb", "gen/e2-i2-comparator-3": "fe08d0a273d7",
    "gen/e2-i2-e1-sizing-1": "a8c5f0efe7ab", "gen/e2-i2-e1-sizing-2": "3ef1ab7edea1",
    "gen/e2-i2-s2-levels-1": "da2945cc205a", "gen/e2-i2-s2-levels-2": "a911f84e32ca",
    "gen/e2-i3-c1-patterns-1": "63e9ad40e8de", "gen/e2-i3-c1-patterns-2": "1dc9f171e8e0",
    "gen/e2-i3-comparator-2": "96894ab9f518", "gen/e2-i3-e2-trade-mgmt-1": "6092e2e59f13",
    "gen/e2-i3-e2-trade-mgmt-2": "354d067f846d", "gen/e2-i3-s2-levels-1": "710425fde861",
    "gen/e2-i4-c2-fvg-ob-1": "f41af93b9b6b", "gen/e2-i4-c2-fvg-ob-2": "27936cadf3ae",
    "gen/e2-i4-e1-sizing-1": "f03a18cd2189", "gen/e2-i4-e1-sizing-2": "a3c8b3f131d3",
    "gen/e2-i4-s1-structure-1": "68a0e8640b43", "gen/e2-i5-c1-patterns-1": "a590a6c42429",
    "gen/e2-i5-c1-patterns-2": "797349553058", "gen/e2-i5-s1-structure-1": "b8ccd6a0c309",
    "gen/e2-i5-s1-structure-2": "2ab2e48a3bf7", "gen/e2-i6-c3-po3-1": "77ad265d4e18",
    "gen/e2-i6-c3-po3-2": "25c34d4243dc", "gen/e2-i6-comparator-1": "9acfa4ccdcef",
    "gen/e2-i6-comparator-3": "49b08c2ae04d", "gen/e2-i6-e2-trade-mgmt-1": "a385aae1e1c0",
    "gen/e2-i6-e2-trade-mgmt-2": "6ed634a5f1dc", "gen/e2-i6-s3-regime-1": "c785ae6fd6cb",
    "gen/e2-i6-s3-regime-2": "17edf9006a5e", "gen/e2-i7-c1-patterns-1": "1950d7327ab9",
    "gen/e2-i7-c1-patterns-2": "a40d80210af4", "gen/e2-i7-c2-fvg-ob-1": "f5f74b7b3e05",
    "gen/e2-i7-c2-fvg-ob-2": "2b4d65a4abff", "gen/e2-i7-s2-levels-1": "4e90eeec0e98",
    "gen/e2-i7-s2-levels-2": "77d15af9cf2c", "gen/e2-i8-comparator-3": "7fbaac90c726",
    "gen/e2-i8-e3-guardian-1": "53fa6df65e17", "gen/e2-i8-e3-guardian-2": "11d3c1a03c8b",
    "gen/e2-i8-s2-levels-1": "8bb3b6259e75", "gen/e2-i8-s3-regime-1": "30b209439c62",
    "gen/e2-i9-c2-fvg-ob-1": "10b1ddc7dda9", "gen/e2-i9-c2-fvg-ob-2": "5347de78edc1",
    "gen/e2-i9-comparator-2": "1112da2b61c5", "gen/e2-i9-s1-structure-1": "7ee35324d157",
    "gen/e2-i9-s2-levels-1": "4d59a4b2a1d9", "gen/e2-i9-s2-levels-2": "7a0aa0389d58", "pin_fvg_ce": "afa1e4be0f4b",
    "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675", "wick_4h": "2f7ff8bf04e4"}
ARMED = {"kind": "ARMED", "t": T0, "dir": 1, "limit": 100.0, "sl": 99.0, "tp1": 102.0, "tp2": None, "src": "x"}
CFG = RelStrength(lookback_h=2, top_k=1, bottom_k=1)
TEN = ["ADAUSDT", "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "ETHUSDT", "LINKUSDT", "SOLUSDT", "TRXUSDT", "XRPUSDT"]


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["filters"][KEY] = copy.deepcopy(value)
    return raw


def _without(path):
    raw = copy.deepcopy(_raw(path))
    raw["filters"].pop(KEY, None)
    return raw


def _write(tmp_path, raw, stem):
    raw = {**raw, "name": stem}
    p = tmp_path / f"{stem}.yaml"
    p.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return p


# ---- synthetic positions and 1h closes ------------------------------------------------------------------------------

def _at(h, m=0):
    """Open time (ms) of hh:mm on 2024-01-01 UTC (h may pass 23)."""
    return T0 + h * H + m * 60_000


def _tr(symbol, d, open_t, close_t, r=1.0):
    return Trade(symbol, d, open_t, close_t, 100.0, 100.0 - d, 100.0 + 2 * d, math.nan, r, "TP1" if r > 0 else "SL",
                 [(1.0, "maker" if r > 0 else "taker")], "pre_choch_fvg", -0.5, max(r, 0.0), (close_t - open_t) // M5,
                 0, (open_t // H) % 24)


def _filled(d, open_t):
    return {"kind": "FILLED", "t": open_t, "dir": d, "open_t": open_t, "entry": 100.0, "sl": 100.0 - d,
            "tp1": 100.0 + 2 * d, "tp2": None, "src": "pre_choch_fvg"}


def _results(spec, order=None):
    """{symbol: SymbolResult} in the in-memory replay's shape from {symbol: [(dir, open_t, close_t)]}: an ARMED event,
    then per position its FILLED, TP1 and CLOSED events (close_t None = still open at the last bar: its FILLED only)."""
    out = {}
    for sym in (order or list(spec)):
        trades, events = [], [dict(ARMED)]
        for d, o, c in spec[sym]:
            events.append(_filled(d, o))
            if c is not None:
                t = _tr(sym, d, o, c)
                trades.append(t)
                events += [{"kind": "TP1", "t": o, "dir": d, "open_t": o, "tp1": 100.0 + 2 * d, "sl": 100.0},
                           {"kind": "CLOSED", "t": c, **t.to_dict()}]
        out[sym] = SymbolResult(trades, {"ARMED": len(spec[sym]) + 1, "FILLED": len(spec[sym])}, events)
    return out


def _worker_shape(res):
    """The backtest worker's shape: events = only the FILLED of the position still open at the last bar."""
    return {s: SymbolResult(list(r.trades), dict(r.funnel), still_open(r.events)) for s, r in res.items()}


def _series(values, first_h=0):
    idx = pd.Index([_at(first_h + h) for h in range(len(values))], dtype="int64", name="t")
    return pd.Series([float(v) for v in values], index=idx, name="close")


def _closes(rets, l_h=9, hours=24, base=100.0):
    """{symbol: 1h closes} on hours 0 .. hours - 1: ``base`` everywhere except close[l_h] = base * (1 + ret)."""
    return {s: _series([base * (1 + r) if h == l_h else base for h in range(hours)]) for s, r in rets.items()}


def _set(closes, sym, t, v):
    """A copy of ``closes`` with ``sym``'s close at open time ``t`` set to ``v``."""
    out = {s: c.copy() for s, c in closes.items()}
    out[sym].loc[t] = v
    return out


def _positions(res):
    """(dir, open_t, close_t or None) of a SymbolResult's positions: its trades, then its still-open one."""
    return ([(t.dir, t.open_t, t.close_t) for t in res.trades]
            + [(e["dir"], e["open_t"], None) for e in still_open(res.events)])


def _kept(out):
    return {s: _positions(r) for s, r in out.items()}


def _weak(out):
    return {s: r.funnel[WEAK_RS] for s, r in out.items() if WEAK_RS in r.funnel}


def _decisions(results, cfg, closes):
    """{(symbol, open_t, dir): kept} for every position of ``results``; positions of one symbol sharing (open_t, dir)
    share the decision, and WEAK_RS counts the dropped positions (absent when 0)."""
    out = rel_strength(results, cfg, closes)
    dec = {}
    for s, r in results.items():
        kept = Counter((d, o) for d, o, _ in _positions(out[s]))
        mine = Counter((d, o) for d, o, _ in _positions(r))
        dropped = 0
        for (d, o), n in mine.items():
            assert kept[(d, o)] in (0, n), (s, o, d)
            dec[(s, o, d)] = kept[(d, o)] == n
            dropped += 0 if kept[(d, o)] else n
        assert out[s].funnel.get(WEAK_RS, 0) == dropped and (WEAK_RS in out[s].funnel) == (dropped > 0), s
    return dec


# ---- the rule: the request's cases ---------------------------------------------------------------------------------

CASE = {"A": [(1, _at(10), _at(10, 30)), (-1, _at(10, 45), _at(11, 30))],
        "B": [(1, _at(10, 15), _at(11))],
        "C": [(-1, _at(10, 30), _at(12))]}
RETS = {"A": 0.05, "B": 0.01, "C": -0.03}               # at L = 09:00 over lookback 2 h (close[07:00] = 100)


def test_the_strongest_symbol_keeps_its_long_and_the_weakest_its_short():
    res = _results(CASE)
    out = rel_strength(res, CFG, _closes(RETS))
    assert _kept(out) == {"A": [(1, _at(10), _at(10, 30))], "B": [], "C": [(-1, _at(10, 30), _at(12))]}
    assert _weak(out) == {"A": 1, "B": 1}
    assert out["B"].funnel == {"ARMED": 2, "FILLED": 1, WEAK_RS: 1} and out["B"].events == [ARMED]
    assert out["A"].events == res["A"].events[:4]        # ARMED + the long's FILLED / TP1 / CLOSED; the short's gone
    assert out["A"].funnel == {"ARMED": 3, "FILLED": 2, WEAK_RS: 1}
    assert (out["C"].trades, out["C"].funnel, out["C"].events) == (res["C"].trades, res["C"].funnel, res["C"].events)
    assert list(out) == ["A", "B", "C"]


def test_close_l_and_close_l_minus_lookback_are_the_bars_read():
    res, closes = _results(CASE), _closes(RETS)
    base = _decisions(res, CFG, closes)
    assert base == {("A", _at(10), 1): True, ("A", _at(10, 45), -1): False, ("B", _at(10, 15), 1): False,
                    ("C", _at(10, 30), -1): True}
    # B's close[L] 110: B (+10 %) now leads, so A's long is dropped and B's kept
    got = _decisions(res, CFG, _set(closes, "B", _at(9), 110.0))
    assert got == {**base, ("A", _at(10), 1): False, ("B", _at(10, 15), 1): True}
    # A's close[L - 2 h] 120: A (105 / 120 - 1 = -12.5 %) now trails: its short is kept, C's dropped, B's long kept
    got = _decisions(res, CFG, _set(closes, "A", _at(7), 120.0))
    assert got == {("A", _at(10), 1): False, ("A", _at(10, 45), -1): True, ("B", _at(10, 15), 1): True,
                   ("C", _at(10, 30), -1): False}
    # the bars between and before them are not read
    for h in (5, 6, 8):
        for s in "ABC":
            assert _decisions(res, CFG, _set(closes, s, _at(h), 1000.0)) == base, (s, h)
            assert _decisions(res, CFG, _set(closes, s, _at(h), 1.0)) == base, (s, h)


def test_no_1h_bar_from_the_fill_hour_on_is_read():
    """Changing or removing the close of the 1h bar that contains the fill (10:00) and every later bar, on every
    symbol, changes no decision."""
    res, closes = _results(CASE), _closes(RETS)
    base = _decisions(res, CFG, closes)
    rng = np.random.default_rng(0)
    for _ in range(5):
        noisy = {s: c.where(c.index < _at(10), rng.uniform(1.0, 1000.0, len(c))) for s, c in closes.items()}
        assert _decisions(res, CFG, noisy) == base
    assert _decisions(res, CFG, {s: c[c.index < _at(10)] for s, c in closes.items()}) == base


def test_fills_on_the_hour_and_inside_it_read_the_bar_that_closed_at_the_hour():
    """10:00:00 and 10:45:00 both read L = 09:00 (closed at 10:00); an 11:00:00 fill reads L = 10:00."""
    spec = {"A": [(1, _at(10), _at(10, 30)), (1, _at(10, 45), _at(10, 55)), (1, _at(11), _at(11, 30))],
            "B": [(-1, _at(10), _at(10, 15)), (-1, _at(10, 45), _at(11))], "C": []}
    res, closes = _results(spec), _closes({"A": 0.05, "B": -0.04, "C": 0.0})
    base = _decisions(res, CFG, closes)
    assert all(base.values())          # A leads at 09:00; at 10:00 every ret is 0 and A is first by name
    for v in (1.0, 50.0, 100.0, 150.0, 1e6):
        for s in "ABC":
            got = _decisions(res, CFG, _set(closes, s, _at(10), v))
            assert {x: ok for x, ok in got.items() if x[1] < _at(11)} == {x: ok for x, ok in base.items()
                                                                         if x[1] < _at(11)}, (s, v)
    # the 09:00 bar flips both fills of hour 10, not the 11:00 one
    got = _decisions(res, CFG, _set(_set(closes, "A", _at(9), 90.0), "B", _at(9), 110.0))
    assert got == {("A", _at(10), 1): False, ("A", _at(10, 45), 1): False, ("A", _at(11), 1): True,
                   ("B", _at(10), -1): False, ("B", _at(10, 45), -1): False}
    # the 10:00 bar flips the 11:00 fill
    got = _decisions(res, CFG, _set(closes, "A", _at(10), 90.0))
    assert got == {**base, ("A", _at(11), 1): False}


@pytest.mark.parametrize("order", [["A", "B", "C"], ["B", "A", "C"], ["C", "B", "A"]])
def test_a_tie_goes_to_the_first_symbol_name(order):
    spec = {"A": [(1, _at(10), _at(11))], "B": [(1, _at(10), _at(11))], "C": [(-1, _at(10, 15), _at(11))]}
    closes = _closes({"A": 0.02, "B": 0.02, "C": -0.01})
    closes = {s: closes[s] for s in reversed(order)}
    for _ in range(3):
        out = rel_strength(_results(spec, order), CFG, closes)
        assert list(out) == order
        assert _kept(out) == {"A": [(1, _at(10), _at(11))], "B": [], "C": [(-1, _at(10, 15), _at(11))]}
        assert _weak(out) == {"B": 1}
    # tied at the bottom: ranked C, A, B, so B is the last one and keeps its short
    spec = {"A": [(-1, _at(10), _at(11))], "B": [(-1, _at(10), _at(11))], "C": []}
    out = rel_strength(_results(spec, order), CFG, _closes({"A": -0.02, "B": -0.02, "C": 0.01}))
    assert _kept(out) == {"A": [], "B": [(-1, _at(10), _at(11))], "C": []} and _weak(out) == {"A": 1}


def test_a_symbol_without_its_lookback_bar_is_left_out_and_its_own_trades_dropped():
    spec = {"A": [(1, _at(10), _at(11))], "B": [], "C": [(-1, _at(10, 15), _at(11))],
            "D": [(1, _at(10, 30), _at(10, 40)), (-1, _at(10, 40), None)]}
    closes = _closes({"A": 0.05, "B": 0.01, "C": -0.03, "D": -0.5})
    # with every bar, D (-50 %) is the weakest: C's short is dropped, D keeps its short
    out = rel_strength(_results(spec), CFG, closes)
    assert _kept(out) == {"A": [(1, _at(10), _at(11))], "B": [], "C": [], "D": [(-1, _at(10, 40), None)]}
    assert _weak(out) == {"C": 1, "D": 1}
    # D without its bar at L - 2 h: left out of the ranking (C is now the last one), both its positions dropped
    for gap in (_at(7), _at(9)):                          # the lookback bar, then L itself
        miss = {**closes, "D": closes["D"].drop(gap)}
        out = rel_strength(_results(spec), CFG, miss)
        assert _kept(out) == {"A": [(1, _at(10), _at(11))], "B": [], "C": [(-1, _at(10, 15), _at(11))], "D": []}
        assert _weak(out) == {"D": 2} and out["D"].events == [ARMED]
    # a symbol with no 1h closes at all, or a NaN close: the same
    for miss in ({s: c for s, c in closes.items() if s != "D"}, _set(closes, "D", _at(7), math.nan),
                 _set(closes, "D", _at(9), math.nan)):
        out = rel_strength(_results(spec), CFG, miss)
        assert _kept(out)["C"] == [(-1, _at(10, 15), _at(11))] and _kept(out)["D"] == [] and _weak(out) == {"D": 2}


def test_fills_before_the_lookback_window_are_dropped():
    """Warm-up: a fill whose L - lookback_h h precedes the first 1h close has no ret on any symbol (fail closed)."""
    spec = {"A": [(1, _at(2), _at(3)), (1, _at(3), _at(4))], "B": [(-1, _at(2, 30), _at(4))]}
    closes = {"A": _series(range(100, 124)), "B": _series(range(200, 176, -1))}
    out = rel_strength(_results(spec), CFG, closes)
    # 02:00 / 02:30 read L 01:00 and 23:00 of the day before (absent); 03:00 reads L 02:00 and 00:00
    assert _kept(out) == {"A": [(1, _at(3), _at(4))], "B": []} and _weak(out) == {"A": 1, "B": 1}


@pytest.mark.parametrize("shape", ["memory", "worker"])
def test_a_still_open_long_on_a_weak_symbol_is_dropped(shape):
    spec = {"A": [(1, _at(10), _at(10, 30))], "B": [], "C": [(-1, _at(9, 15), _at(10)), (1, _at(10, 45), None)]}
    res = _results(spec) if shape == "memory" else _worker_shape(_results(spec))
    out = rel_strength(res, CFG, _closes(RETS))
    # C's short at 09:15 reads L = 08:00 where every ret is 0: ranked A, B, C by name, C is the last one
    assert _kept(out) == {"A": [(1, _at(10), _at(10, 30))], "B": [], "C": [(-1, _at(9, 15), _at(10))]}
    assert _weak(out) == {"C": 1} and still_open(out["C"].events) == []
    if shape == "memory":
        assert out["C"].events == res["C"].events[:4]
    else:
        assert res["C"].events == [_filled(1, _at(10, 45))] and out["C"].events == []


def test_rel_strength_runs_before_the_cap(tmp_path, monkeypatch):
    """max_open_same_dir 1 + top_k 1: the weak X's long (t0 .. t2) is dropped first, so the strong Y's long at t1 takes
    the slot; without the filter the cap keeps X and refuses Y."""
    res = _worker_shape(_results({"XUSDT": [(1, _at(10), _at(12))], "YUSDT": [(1, _at(11), _at(13))]}))
    closes = {"XUSDT": _series(range(100, 76, -1)), "YUSDT": _series(range(100, 124))}
    calls = _stage(monkeypatch, res, closes)
    start, end, syms = _at(6), _at(20), ["XUSDT", "YUSDT"]
    base = _path("gen/e2-i8-e3-guardian-2")              # lifecycle.max_open_same_dir 1
    p = _write(tmp_path, _with(base, {"lookback_h": 2, "top_k": 1, "bottom_k": 1}), "ranked")
    out, failed = M._run_symbols(p, "15m", syms, "through", start, end)
    assert failed == [] and _kept(out) == {"XUSDT": [], "YUSDT": [(1, _at(11), _at(13))]}
    assert _weak(out) == {"XUSDT": 1} and all(CONCENTRATED not in r.funnel for r in out.values())
    assert calls == [(s, "1h", start - 3 * H, end) for s in syms]
    assert _kept(out) == _kept(cap_same_dir(rel_strength(res, CFG, closes), 1))
    calls.clear()
    out, failed = M._run_symbols(_write(tmp_path, _without(base), "plain"), "15m", syms, "through", start, end)
    assert failed == [] and _kept(out) == {"XUSDT": [(1, _at(10), _at(12))], "YUSDT": []}
    assert {s: r.funnel.get(CONCENTRATED) for s, r in out.items()} == {"XUSDT": None, "YUSDT": 1}
    assert _weak(out) == {} and calls == []                # off: no 1h load


def test_the_1h_window_covers_the_first_fill(tmp_path, monkeypatch):
    """A fill on the run's first bar reads L = start - 1 h and L - lookback_h h = start - (lookback_h + 1) h, the first
    bar the 1h load asks for; one bar less of warm-up would drop it."""
    start = _at(6)
    res = _worker_shape(_results({"XUSDT": [(1, start, start + H)], "YUSDT": [(-1, start, start + H)]}))
    closes = {"XUSDT": _series(range(100, 124)), "YUSDT": _series(range(100, 76, -1))}
    _stage(monkeypatch, res, closes)
    p = _write(tmp_path, _with(_path("gen/e1-i2-e1-sizing-2"), {"lookback_h": 2, "top_k": 1, "bottom_k": 1}), "ranked")
    out, failed = M._run_symbols(p, "5m", ["XUSDT", "YUSDT"], "through", start, _at(20))
    assert failed == [] and _kept(out) == _kept(res) and _weak(out) == {}
    short = {s: c[c.index >= start - 2 * H] for s, c in closes.items()}
    assert _weak(rel_strength(res, CFG, short)) == {"XUSDT": 1, "YUSDT": 1}


def test_unset_returns_the_results_unchanged():
    res = _results(CASE)
    before = {s: (copy.deepcopy(r.trades), dict(r.funnel), copy.deepcopy(r.events)) for s, r in res.items()}
    assert rel_strength(res, None, _closes(RETS)) is res and rel_strength(res, None, {}) is res
    assert {s: (r.trades, r.funnel, r.events) for s, r in res.items()} == before


def test_inputs_are_not_mutated():
    res, closes = _results(CASE), _closes(RETS)
    before = {s: (copy.deepcopy(r.trades), dict(r.funnel), copy.deepcopy(r.events)) for s, r in res.items()}
    copies = {s: c.copy() for s, c in closes.items()}
    out = rel_strength(res, CFG, closes)
    assert _weak(out) == {"A": 1, "B": 1}
    for s, r in res.items():
        assert (r.trades, r.funnel, r.events) == before[s], s
        assert out[s] is not r and out[s].trades is not r.trades and out[s].funnel is not r.funnel, s
        assert out[s].events is not r.events, s
        assert closes[s].equals(copies[s]), s


# ---- the rule: edge cases ------------------------------------------------------------------------------------------

def test_no_data():
    assert rel_strength({}, CFG, {}) == {}
    out = rel_strength({"A": SymbolResult(), "B": SymbolResult([], {"SEEN": 3})}, CFG, _closes(RETS))
    assert [(r.trades, r.funnel, r.events) for r in out.values()] == [([], {}, []), ([], {"SEEN": 3}, [])]
    # no 1h closes at all: every position is dropped (fail closed)
    out = rel_strength(_results(CASE), CFG, {})
    assert _kept(out) == {"A": [], "B": [], "C": []} and _weak(out) == {"A": 2, "B": 1, "C": 1}


def test_a_k_at_least_the_number_of_ranked_symbols_keeps_every_position():
    res = _results(CASE)
    out = rel_strength(res, RelStrength(lookback_h=2, top_k=3, bottom_k=3), _closes(RETS))
    assert _kept(out) == _kept(res) and _weak(out) == {}
    assert all(out[s].funnel == r.funnel and out[s] is not r for s, r in res.items())
    # top_k and bottom_k are independent: top 3 keeps every long, bottom 1 only C's short
    out = rel_strength(res, RelStrength(lookback_h=2, top_k=3, bottom_k=1), _closes(RETS))
    assert _weak(out) == {"A": 1}


def test_positions_sharing_open_t_and_dir_are_each_counted():
    """A position stopped on its fill bar and a refill on that bar share (open_t, dir): both go, WEAK_RS 2."""
    spec = {"A": [(1, _at(10), _at(10))], "B": [(1, _at(10), _at(10)), (1, _at(10), _at(10, 30))]}
    out = rel_strength(_results(spec), CFG, _closes({"A": 0.05, "B": 0.01}))
    assert _kept(out) == {"A": [(1, _at(10), _at(10))], "B": []} and _weak(out) == {"B": 2}
    assert out["B"].events == [ARMED]


@pytest.mark.parametrize("d", [1, -1])
def test_both_directions_mirror(d):
    """Mirrored returns and directions give mirrored decisions."""
    spec = {s: [(d, _at(10), _at(11))] for s in "ABCD"}
    rets = {"A": 0.04, "B": 0.02, "C": -0.02, "D": -0.04}
    cfg = RelStrength(lookback_h=2, top_k=2, bottom_k=1)
    out = rel_strength(_results(spec), cfg, _closes(rets if d == 1 else {s: -r for s, r in rets.items()}))
    want = {"A", "B"} if d == 1 else {"A"}
    assert {s for s, ps in _kept(out).items() if ps} == want


# ---- look-ahead on synthetic data ----------------------------------------------------------------------------------

def _walk(rng, symbols, hours):
    return {s: _series(100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, hours)))) for s in symbols}


def _random_spec(rng, symbols, n_bars):
    """Per symbol, consecutive positions on a 5m grid from T0 with random direction, length (0 = closed on the fill
    bar) and gap (0 = the next fills on the closing bar); the last one may still be open (close None)."""
    spec = {}
    for s in symbols:
        ps, b = [], int(rng.integers(0, 24))
        while b < n_bars:
            d, c = int(rng.choice([1, -1])), b + int(rng.choice([0, 1, 3, 6, 12, 24, 48]))
            if c >= n_bars:
                ps.append((d, _at(0) + b * M5, None))
                break
            ps.append((d, _at(0) + b * M5, _at(0) + c * M5))
            b = c + int(rng.choice([0, 1, 5, 12, 30]))
        spec[s] = ps
    return spec


@pytest.mark.parametrize("cfg", [RelStrength(24, 3, 3), RelStrength(6, 1, 2), RelStrength(168, 5, 5)])
@pytest.mark.parametrize("seed", range(3))
def test_synthetic_decisions_do_not_depend_on_later_bars(seed, cfg):
    """10 symbols, random-walk 1h closes, random positions: for >= 20 hour boundaries c, replacing or removing every
    1h close with open >= c on every symbol leaves the decision of every fill opening before c + 1 h unchanged (the
    removal drops every later fill: their bar L is gone); raising / sinking a fill's own close[L] flips it."""
    rng = np.random.default_rng(seed)
    hours = 24 * 12
    closes = _walk(rng, TEN, hours)
    res = _results(_random_spec(rng, TEN, hours * 12), list(rng.permutation(TEN)))
    full = _decisions(res, cfg, closes)
    assert any(full.values()) and not all(full.values())
    lo = cfg.lookback_h + 1
    marks = {(o - T0) // H for (_, o, _), ok in full.items() if ok and o >= _at(lo)}
    cuts = sorted({*np.linspace(lo, hours - 1, 20).astype(int).tolist(), *sorted(marks)[:: max(1, len(marks) // 8)]})
    assert len(cuts) >= 20
    for h in cuts:
        c = _at(h)
        mine = {x: ok for x, ok in full.items() if x[1] < c + H}
        noisy = {s: v.where(v.index < c, rng.uniform(1.0, 1000.0, len(v))) for s, v in closes.items()}
        got = _decisions(res, cfg, noisy)
        assert {x: ok for x, ok in got.items() if x[1] < c + H} == mine, h
        got = _decisions(res, cfg, {s: v[v.index < c] for s, v in closes.items()})
        assert {x: ok for x, ok in got.items() if x[1] < c + H} == mine, h
        assert not any(ok for x, ok in got.items() if x[1] >= c + H), h
    for (s, o, d) in list(full)[:: max(1, len(full) // 30)]:
        L = o // H * H - H
        if o < _at(lo):
            continue
        assert _decisions(res, cfg, _set(closes, s, L, 1e9))[(s, o, d)] is (d == 1), (s, o, d)
        assert _decisions(res, cfg, _set(closes, s, L, 1e-9))[(s, o, d)] is (d == -1), (s, o, d)


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_rel_strength_loads_from_the_filters_block():
    r = parse_recipe(_with(_path("sweep_1h"), BLOCK))
    assert r.filters.rel_strength == RelStrength(lookback_h=168, top_k=5, bottom_k=5)
    assert all(isinstance(getattr(r.filters.rel_strength, k), int) for k in BLOCK)
    assert [f.name for f in dataclasses.fields(RelStrength)] == ["lookback_h", "top_k", "bottom_k"]
    small = parse_recipe(_with(_path("sweep_1h"), {"lookback_h": 1, "top_k": 1, "bottom_k": 1}))
    assert small.filters.rel_strength == RelStrength(1, 1, 1)


def test_rel_strength_is_keyword_only_and_session_utc_stays_the_last_filters_field():
    assert Filters().rel_strength is None
    names = [f.name for f in dataclasses.fields(Filters)]
    assert names[-1] == "session_utc" and KEY in names
    f = Filters(None, None, 0.5)                          # the earlier keys keep their positional order
    assert (f.min_risk_pct, f.rel_strength) == (0.5, None)
    assert Filters(rel_strength=RelStrength(2, 1, 1)).rel_strength.top_k == 1


@pytest.mark.parametrize("name", sorted(PORTED) + sorted(BASE_HASHES))
def test_unset_rel_strength_is_off_and_keeps_the_pinned_hash(name):
    absent, null = parse_recipe(_without(_path(name))), parse_recipe(_with(_path(name), None))
    assert absent.filters.rel_strength is None and null.filters.rel_strength is None
    assert recipe_hash(absent) == recipe_hash(null) == recipe_hash(load_recipe(_path(name)))
    assert recipe_hash(absent) == {**PORTED, **BASE_HASHES}[name]
    assert diff_recipes(absent, null) == [] and absent.filters == null.filters


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


def test_every_recipe_without_the_key_hashes_as_with_a_null_key():
    n = 0
    for p in sorted(ROOT.glob("recipes/*.yaml")) + sorted(GEN.glob("*.yaml")):
        raw = _raw(p)
        if KEY in raw["filters"]:
            continue
        try:
            r = parse_recipe(raw)
        except ValueError:                              # waits for another part request
            continue
        assert recipe_hash(parse_recipe(_with(p, None))) == recipe_hash(r), p.name
        n += 1
    assert n >= len(PINNED_HASHES)


@pytest.mark.parametrize("name", sorted(PORTED) + sorted(BASE_HASHES))
def test_set_rel_strength_is_one_diff_entry_and_logic_for_the_hash(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), BLOCK))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.rel_strength", None, BLOCK)]
    assert diff_recipes(r, base) == [("filters.rel_strength", BLOCK, None)]
    hashes = {recipe_hash(base), recipe_hash(r)}
    for k in BLOCK:
        h = recipe_hash(parse_recipe(_with(_path(name), {**BLOCK, k: BLOCK[k] + 1})))
        assert h not in hashes, k
        hashes.add(h)
    assert recipe_hash(parse_recipe(_with(_path(name), dict(BLOCK)))) == recipe_hash(r)


@pytest.mark.parametrize("bad, msg", [
    ({"lookback_h": 168, "top_k": 5}, r"filters\.rel_strength\.bottom_k: missing key"),
    ({"top_k": 5, "bottom_k": 5}, r"filters\.rel_strength\.lookback_h: missing key"),
    ({**BLOCK, "universe": 10}, r"filters\.rel_strength\.universe: unknown key"),
    ({**BLOCK, "lookback_h": 0}, r"filters\.rel_strength\.lookback_h: must be > 0"),
    ({**BLOCK, "top_k": 0}, r"filters\.rel_strength\.top_k: must be > 0"),
    ({**BLOCK, "bottom_k": -1}, r"filters\.rel_strength\.bottom_k: must be > 0"),
    ({**BLOCK, "top_k": True}, r"filters\.rel_strength\.top_k: expected an integer"),
    ({**BLOCK, "lookback_h": False}, r"filters\.rel_strength\.lookback_h: expected an integer"),
    ({**BLOCK, "bottom_k": 1.5}, r"filters\.rel_strength\.bottom_k: expected an integer"),
    ({**BLOCK, "bottom_k": 5.0}, r"filters\.rel_strength\.bottom_k: expected an integer"),
    ({**BLOCK, "lookback_h": "168"}, r"filters\.rel_strength\.lookback_h: expected an integer"),
    (5, r"filters\.rel_strength: expected a mapping"),
    ([168, 5, 5], r"filters\.rel_strength: expected a mapping"),
])
def test_a_bad_block_is_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_with(_path("sweep_1h"), bad))


def test_rel_strength_needs_no_extra_interval():
    base = load_recipe(_path("sweep_1h"))
    for tf in ("3m", "5m", "15m"):
        assert required_intervals(parse_recipe(_with(_path("sweep_1h"), BLOCK)), tf) == required_intervals(base, tf)


def test_the_request_recipes_validate_and_change_only_rel_strength(capsys):
    paths = [GEN / f"{n}.yaml" for n in sorted(REQUEST)]
    if not all(p.exists() for p in paths):
        pytest.skip("the request recipes are not in this checkout")
    assert M.main(["validate", *map(str, paths)]) == 0
    for name, base_name in sorted(REQUEST.items()):
        r, base = load_recipe(GEN / f"{name}.yaml"), load_recipe(_path(base_name))
        assert r.filters.rel_strength == RelStrength(**BLOCK)
        assert diff_recipes(base, r) == [("filters.rel_strength", None, BLOCK), ("name", base.name, name)]
        assert recipe_hash(r) == recipe_hash(parse_recipe(_with(_path(base_name), BLOCK)))
        capsys.readouterr()
        assert M.main(["diff", str(_path(base_name)), str(GEN / f"{name}.yaml")]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines[1:] == ['filters.rel_strength: null -> {"lookback_h": 168, "top_k": 5, "bottom_k": 5}',
                             f'name: "{base.name}" -> "{name}"']


def test_cli_validate_rejects_a_bad_block(tmp_path):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    for bad in ({**BLOCK, "top_k": True}, {**BLOCK, "bottom_k": 1.5}, {**BLOCK, "lookback_h": 0},
                {"lookback_h": 1, "top_k": 1}, {**BLOCK, "x": 1}):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), bad), sort_keys=False), encoding="utf-8")
        assert M.main(["validate", str(p)]) == 1, bad
    for ok in (BLOCK, None):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), ok), sort_keys=False), encoding="utf-8")
        assert M.main(["validate", str(p)]) == 0, ok


# ---- the per-symbol replay ignores the key; _run_symbols ranks, then caps ------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _closes_1h(symbol):
    return pd.read_parquet(DATA / f"{symbol}_1h.parquet")["close"]


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def _stage(monkeypatch, res, closes):
    """``_run_symbols`` on synthetic worker outputs: every worker succeeds with ``res[symbol]`` and the 1h loader
    returns ``closes[symbol]`` cut to the asked window; returns the loader's calls."""
    calls = []

    def run_workers(jobs, env, max_workers=worker.MAX_WORKERS):
        return {name: subprocess.CompletedProcess(cmd, 0, "", "") for name, cmd in jobs.items()}

    def read_output(path):
        r = res[Path(path).stem]
        return SymbolResult(list(r.trades), dict(r.funnel), list(r.events))

    monkeypatch.setattr(worker, "run_workers", run_workers)
    monkeypatch.setattr(worker, "read_output", read_output)
    monkeypatch.setattr(klines, "load", _loader(closes, calls))
    return calls


def _loader(closes, calls):
    def load(symbol, interval, start_ms, end_ms, cache_root=None, fetch=True):
        assert interval == "1h"
        calls.append((symbol, interval, start_ms, end_ms))
        c = closes[symbol]
        return c[(c.index >= start_ms) & (c.index < end_ms)].to_frame("close")
    return load


def _in_process(monkeypatch):
    """``worker.run_workers`` running each job's ``worker.main`` in this process on the fixture bars instead of a
    subprocess on the kline cache, and the 1h loader on the fixture 1h closes."""
    def load_data(recipe, tf, symbol, start, end, cache_root=None):
        return _data(recipe, tf, symbol)

    def run_workers(jobs, env, max_workers=worker.MAX_WORKERS):
        done = {}
        for name, cmd in jobs.items():
            assert cmd[1:3] == ["-m", "u2algo.engine.worker"]
            done[name] = subprocess.CompletedProcess(cmd, worker.main(cmd[3:]), "", "")
        return done

    calls = []
    monkeypatch.setattr(worker, "load_data", load_data)
    monkeypatch.setattr(worker, "run_workers", run_workers)
    monkeypatch.setattr(klines, "load", _loader({s: _closes_1h(s) for s in SYMBOLS}, calls))
    return calls


def _replay(rec, tf, cut=None):
    out = {}
    for s in SYMBOLS:
        data = _data(rec, tf, s)
        out[s] = run_symbol(rec, RunConfig(entry_tf=tf), data if cut is None else _truncate(data, cut), s)
    return out


FIXTURE = {"lookback_h": 24, "top_k": 1, "bottom_k": 1}  # 2 fixture symbols: a long needs the stronger one
LOOKAHEAD = [("gen/e1-i2-e1-sizing-2", "5m"), ("gen/e2-i8-e3-guardian-2", "15m")]     # the request recipes' bases


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_run_symbol_does_not_read_rel_strength(symbol):
    name, tf = LOOKAHEAD[0]
    base, ranked = load_recipe(_path(name)), parse_recipe(_with(_path(name), FIXTURE))
    data = _data(base, tf, symbol)
    a, b = run_symbol(base, RunConfig(entry_tf=tf), data, symbol), run_symbol(ranked, RunConfig(entry_tf=tf), data,
                                                                               symbol)
    assert a.trades and [_key(t) for t in a.trades] == [_key(t) for t in b.trades]
    assert a.funnel == b.funnel and a.events == b.events and WEAK_RS not in b.funnel


def test_run_symbols_ranks_then_caps_the_workers_outputs(tmp_path, monkeypatch):
    name, tf = LOOKAHEAD[0]
    raw = _with(_path(name), FIXTURE)
    raw["lifecycle"]["max_open_same_dir"] = 1
    p = _write(tmp_path, raw, "ranked")
    rec = parse_recipe(raw)
    calls = _in_process(monkeypatch)
    closes = {s: _closes_1h(s) for s in SYMBOLS}
    t = _data(rec, tf, "SOLUSDT")[tf].index
    start, end = int(t[0]), int(t[-1]) + TF_MS[tf]
    results, failed = M._run_symbols(p, tf, SYMBOLS, "through", start, end)
    assert failed == [] and calls == [(s, "1h", start - 25 * H, end) for s in SYMBOLS]
    window = {s: c[(c.index >= start - 25 * H) & (c.index < end)] for s, c in closes.items()}
    want = cap_same_dir(rel_strength(_replay(rec, tf), rec.filters.rel_strength, window), 1)
    assert sum(r.funnel.get(WEAK_RS, 0) for r in results.values()) > 0
    for s in SYMBOLS:
        assert [_key(t) for t in results[s].trades] == [_key(t) for t in want[s].trades], s
        assert results[s].funnel == want[s].funnel and results[s].events == still_open(want[s].events), s


def test_backtest_writes_the_ranked_run(tmp_path, monkeypatch):
    name, tf = LOOKAHEAD[0]
    p = _write(tmp_path, _with(_path(name), FIXTURE), "ranked")
    rec = load_recipe(p)
    calls = _in_process(monkeypatch)
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "run.json"
    assert M.main(["backtest", "--recipe", str(p), "--tf", tf, "--symbols", ",".join(SYMBOLS),
                   "--out", str(out)]) == 0
    got = json.loads(out.read_text(encoding="utf-8"))
    (_, _, lo, end), = {c for c in calls if c[0] == "SOLUSDT"}
    window = {s: c[(c.index >= lo) & (c.index < end)] for s, c in ((s, _closes_1h(s)) for s in SYMBOLS)}
    ranked = rel_strength(_replay(rec, tf), rec.filters.rel_strength, window)
    want = json.loads(json.dumps(ledger.json_safe(run_result(rec, RunConfig(tf), ranked))))
    assert got == want
    assert got["funnel"][WEAK_RS] == sum(r.funnel.get(WEAK_RS, 0) for r in ranked.values()) > 0


# ---- look-ahead on the fixtures ------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_fixture_decisions_do_not_depend_on_later_bars(name, tf):
    """SOLUSDT + XRPUSDT replayed with run_symbol on every interval, and their 1h closes, truncated to the bars closed
    by each cut: every decision for a position opened before the cut is the full-data one."""
    rec = parse_recipe(_with(_path(name), FIXTURE))
    rs, ms = rec.filters.rel_strength, TF_MS[tf]
    datas = {s: _data(rec, tf, s) for s in SYMBOLS}
    closes = {s: _closes_1h(s) for s in SYMBOLS}
    t = datas["SOLUSDT"][tf].index.to_numpy(dtype=np.int64)
    assert all((d[tf].index.to_numpy(dtype=np.int64) == t).all() for d in datas.values())
    full = {s: run_symbol(rec, RunConfig(entry_tf=tf), datas[s], s) for s in SYMBOLS}
    dec = _decisions(full, rs, closes)
    assert any(dec.values()) and not all(dec.values()), "a vacuous check: every decision is the same"
    fills = sorted({o for (_, o, _) in dec})
    marks = [int(np.searchsorted(t, o)) for o in fills[:: max(1, len(fills) // 6)]]
    grid = {int(k) for k in np.linspace(len(t) // 10, len(t) - 2, 20).astype(int)}
    cuts = sorted(grid | set(marks) | {k - 1 for k in marks})
    assert len(cuts) >= 20
    seen = Counter()
    for k in cuts:
        cut = int(t[k]) + ms
        part = {s: run_symbol(rec, RunConfig(entry_tf=tf), _truncate(datas[s], cut), s) for s in SYMBOLS}
        known = {s: c[c.index + H <= cut] for s, c in closes.items()}
        got = _decisions(part, rs, known)
        assert got == {x: ok for x, ok in dec.items() if x[1] < cut}, k
        seen["kept"] += sum(got.values())
        seen["dropped"] += sum(not ok for ok in got.values())
        seen["open_at_cut"] += sum(c is None for s in SYMBOLS for _, _, c in _positions(part[s]))
    assert seen["kept"] > 0 and seen["dropped"] > 0, seen


# ---- the paper runner replays per symbol: it refuses the key (fail closed) -----------------------------------------

def test_per_symbol_only_refuses_rel_strength():
    with pytest.raises(ValueError, match=r"filters\.rel_strength"):
        per_symbol_only(parse_recipe(_with(_path("sweep_1h"), BLOCK)))
    per_symbol_only(parse_recipe(_with(_path("sweep_1h"), None)))
    per_symbol_only(load_recipe(_path("sweep_1h")))


def test_the_paper_runner_refuses_a_ranked_recipe(tmp_path, monkeypatch, capsys):
    p = _write(tmp_path, _with(_path("sweep_1h"), BLOCK), "ranked")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner_cli.paper, "step", lambda *a: pytest.fail("a ranked recipe must not run unfiltered"))
    with pytest.raises(SystemExit) as e:
        runner_cli.main(["--recipe", str(p), "--tf", "15m", "--once"])
    assert e.value.code == 2 and "filters.rel_strength" in capsys.readouterr().err
    assert not (tmp_path / "state").exists()


def test_the_drift_report_refuses_a_ranked_recipe(tmp_path, monkeypatch, capsys):
    p = _write(tmp_path, _with(_path("sweep_1h"), BLOCK), "ranked")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        runner_cli.main(["report", "--drift", "--recipe", str(p), "--tf", "15m"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and "filters.rel_strength" in err and "no paper state" not in err


def test_the_paper_runner_still_runs_an_unranked_recipe(tmp_path, monkeypatch):
    p = _write(tmp_path, _with(_path("sweep_1h"), None), "plain")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    calls = []
    monkeypatch.setattr(runner_cli.paper, "step", lambda recipe, *a: calls.append(recipe.name) or [])
    assert runner_cli.main(["--recipe", str(p), "--tf", "15m", "--once"]) == 0 and calls == ["plain"]
