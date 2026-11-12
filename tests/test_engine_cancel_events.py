"""CANCELLED events (plan D Task 1): every resting limit that leaves the book without filling is logged, so a live
executor can pull its exchange order. Logging only: trades and funnels are the characterization tests' business."""
import json
import math
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from u2algo.engine import core
from u2algo.engine.core import RunConfig, hours_to_bars, required_intervals, run_symbol
from u2algo.engine.positions import reached
from u2algo.recipe import SessionUtc, load_recipe
from u2algo.runner import paper, state
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
TF = "15m"
TF15 = TF_MS[TF]
CFG = RunConfig(entry_tf=TF)                          # the runner's model: fills / through
SYMS = ("SOLUSDT", "XRPUSDT")
SWEEP = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
# sweep_1h is the plan's case: on the 15m fixture its limits leave the book only MISSED or SKIPPED (none rests 24 h,
# the 1d bias never flips under one). Two one-field variants add EXPIRED and OFF_SESSION; BIAS_FLIP is forced below;
# e2-i8-s2-levels-1 is the testnet recipe (structure none).
RECIPES = {
    "sweep_1h": SWEEP,
    "sweep_1h+expiry_2h": replace(SWEEP, lifecycle=replace(SWEEP.lifecycle, expiry_h=2)),
    "sweep_1h+session_8_17": replace(SWEEP, filters=replace(SWEEP.filters, session_utc=SessionUtc(8, 17))),
    "e2-i8-s2-levels-1": load_recipe(ROOT / "recipes" / "gen" / "e2-i8-s2-levels-1.yaml"),
}
CASES = [(name, sym) for name in RECIPES for sym in SYMS]
REASONS = ("EXPIRED", "MISSED", "BIAS_FLIP", "OFF_SESSION", "SKIPPED")
KEYS = {"kind", "t", "dir", "limit", "reason", "src"}


def _recipe(name):
    return RECIPES[name]


@lru_cache(maxsize=None)
def _frame(symbol, iv):
    return pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")


def _data(rec, symbol):
    return {iv: _frame(symbol, iv) for iv in required_intervals(rec, TF)}


@lru_cache(maxsize=None)
def _run(name, symbol):
    return run_symbol(_recipe(name), CFG, _data(_recipe(name), symbol), symbol)


def _kind(events, kind):
    return [e for e in events if e["kind"] == kind]


def _resolve(events):
    """Walk the events in order: (pairs of (ARMED, FILLED | CANCELLED), ARMED left resting, unmatched resolutions)."""
    resting, pairs, orphans = [], [], []
    for e in events:
        if e["kind"] == "ARMED":
            resting.append(e)
        elif e["kind"] in ("FILLED", "CANCELLED"):
            px = e["entry"] if e["kind"] == "FILLED" else e["limit"]
            hit = next((a for a in resting if a["dir"] == e["dir"] and a["limit"] == px and a["src"] == e["src"]
                        and a["t"] < e["t"]), None)
            if hit is None:
                orphans.append(e)
            else:
                resting.remove(hit)
                pairs.append((hit, e))
    return pairs, resting, orphans


def _check_pairing(res, rec, symbol):
    ev = res.events
    pairs, resting, orphans = _resolve(ev)
    assert orphans == []                                            # no FILLED / CANCELLED without its ARMED
    assert len(pairs) + len(resting) == len(_kind(ev, "ARMED")) == res.funnel["ARMED"]
    assert len(_kind(ev, "FILLED")) == res.funnel.get("FILLED", 0) - res.funnel.get("SKIPPED", 0)  # fired, not skipped
    # the rest still rests at the last bar: not expired yet, at most max_pending of them
    last_t = int(_frame(symbol, TF).index[-1])
    assert len(resting) <= rec.lifecycle.max_pending
    assert all((last_t - a["t"]) // TF15 <= hours_to_bars(rec.lifecycle.expiry_h, TF) for a in resting)
    assert [e["t"] for e in ev] == sorted(e["t"] for e in ev)       # engine order: by bar


def _check_funnel(res):
    got = Counter(e["reason"] for e in _kind(res.events, "CANCELLED"))
    assert set(got) <= set(REASONS)
    assert got == Counter({k: res.funnel[k] for k in REASONS if res.funnel.get(k)})


@pytest.mark.parametrize("name, symbol", CASES)
def test_every_armed_limit_is_filled_or_cancelled_exactly_once(name, symbol):
    res = _run(name, symbol)
    assert _kind(res.events, "ARMED")
    _check_pairing(res, _recipe(name), symbol)


@pytest.mark.parametrize("name, symbol", CASES)
def test_cancelled_count_per_reason_equals_the_funnel(name, symbol):
    _check_funnel(_run(name, symbol))


def test_the_fixture_covers_every_reason():
    seen = Counter(e["reason"] for name, sym in CASES for e in _kind(_run(name, sym).events, "CANCELLED"))
    assert set(seen) == set(REASONS) - {"BIAS_FLIP"}, seen          # BIAS_FLIP: forced below


def test_a_bias_flip_under_a_resting_limit_cancels_it(monkeypatch):
    # the fixture's 1d bias never flips under a resting limit: flip it for one bar, the bar after an arming whose
    # limit rests at least two bars
    res = _run("sweep_1h", "SOLUSDT")
    a, _ = next((a, e) for a, e in _resolve(res.events)[0] if e["t"] - a["t"] >= 2 * TF15)
    k = int(np.searchsorted(_frame("SOLUSDT", TF).index.to_numpy(), a["t"] + TF15))
    real = core.bias_1d

    def flipped(*args):
        b = np.array(real(*args), copy=True)
        b[k] = -a["dir"]
        return b

    monkeypatch.setattr(core, "bias_1d", flipped)
    out = run_symbol(SWEEP, CFG, _data(SWEEP, "SOLUSDT"), "SOLUSDT")
    flips = [e for e in _kind(out.events, "CANCELLED") if e["reason"] == "BIAS_FLIP"]
    assert {"kind": "CANCELLED", "t": a["t"] + TF15, "dir": a["dir"], "limit": a["limit"], "reason": "BIAS_FLIP",
            "src": a["src"]} in flips
    assert out.funnel["BIAS_FLIP"] == len(flips) >= 1
    _check_pairing(out, SWEEP, "SOLUSDT")
    _check_funnel(out)


@pytest.mark.parametrize("name, symbol", CASES)
def test_cancelled_event_shape(name, symbol):
    res = _run(name, symbol)
    bars = set(_frame(symbol, TF).index.astype(int))
    for e in _kind(res.events, "CANCELLED"):
        assert set(e) == KEYS
        assert type(e["t"]) is int and type(e["dir"]) is int and type(e["limit"]) is float
        assert e["dir"] in (1, -1) and e["t"] in bars and math.isfinite(e["limit"])
        assert e["reason"] in REASONS and e["src"] == _recipe(name).entry.zone
    json.dumps(res.events, allow_nan=False)


@pytest.mark.parametrize("name, symbol", CASES)
def test_cancelled_is_logged_on_the_bar_on_whose_close_it_is_known(name, symbol):
    rec, df = _recipe(name), _frame(symbol, TF)
    expiry = hours_to_bars(rec.lifecycle.expiry_h, TF)
    pairs, _, _ = _resolve(_run(name, symbol).events)
    for a, e in pairs:
        if e["kind"] != "CANCELLED":
            continue
        bar = df.loc[e["t"]]
        hit = reached(e["dir"] == -1, bar["high"], bar["low"], e["limit"], CFG.fill_rule)
        if e["reason"] == "EXPIRED":                                # waited > expiry bars, not filled on that bar
            assert (e["t"] - a["t"]) // TF15 == math.floor(expiry) + 1 and not hit
        elif e["reason"] == "MISSED":                               # TP1 reached first, the limit untouched
            assert reached(e["dir"] == 1, bar["high"], bar["low"], a["tp1"], CFG.fill_rule) and not hit
        elif e["reason"] in ("OFF_SESSION", "SKIPPED"):             # the limit was reached on that bar, not filled
            assert hit
        if e["reason"] == "OFF_SESSION":
            s = rec.filters.session_utc
            assert not s.start_h <= (e["t"] // TF_MS["1h"]) % 24 < s.end_h
        assert e["t"] > a["t"]


# --- the paper runner stores and notifies it like the other kinds ---------------------------------------------------

CANCEL = {"kind": "CANCELLED", "t": 1772323200000, "dir": -1, "limit": 1.4225, "reason": "EXPIRED", "src": "choch_ob"}


def test_store_records_a_cancelled_event_without_a_position(tmp_path):
    st = state.Store(tmp_path / "paper.sqlite")
    ev = {"id": state.event_id("XRPUSDT", "CANCELLED", CANCEL["t"], CANCEL["dir"]), "symbol": "XRPUSDT", **CANCEL}
    assert ev["id"] == "XRPUSDT:CANCELLED:1772323200000:-1"
    assert st.record("XRPUSDT", [ev], CANCEL["t"]) == [ev]
    assert st.events("XRPUSDT") == [ev] and st.positions() == []
    assert st.record("XRPUSDT", [ev], CANCEL["t"]) == []            # once stored, never again
    st.close()


def test_cancelled_text_names_the_limit_and_the_reason():
    msg = paper.text({"symbol": "XRPUSDT", **CANCEL}, "sweep_1h", TF)
    assert all(s in msg for s in ("sweep_1h", "15m", "XRPUSDT", "SHORT", "CANCELLED", "1.4225", "EXPIRED",
                                  "2026-03-01 00:15"))
