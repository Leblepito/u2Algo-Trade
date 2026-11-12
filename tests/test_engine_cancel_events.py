"""CANCELLED events (plan D Task 1): every resting limit that leaves the book without filling is logged, so a live
executor can pull its exchange order. Logging only: trades and funnels are the characterization tests' business.
A CANCELLED names its ARMED (``armed_t``, its bar) and gets an id of its own (``state.id_of``), even when several
limits of one direction leave the book on the same bar (review fix: such ids collided and the store kept one)."""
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
KEYS = {"kind", "t", "dir", "limit", "reason", "src", "armed_t"}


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
    """Walk the events in order: (pairs of (ARMED, FILLED | CANCELLED), ARMED left resting, unmatched resolutions).
    A CANCELLED pairs with the resting ARMED of its ``armed_t`` exactly; a FILLED (no ``armed_t``) with the oldest
    resting ARMED of its dir / limit / src (the engine fires resting limits oldest first)."""
    resting, pairs, orphans = [], [], []
    for e in events:
        if e["kind"] == "ARMED":
            resting.append(e)
        elif e["kind"] in ("FILLED", "CANCELLED"):
            px = e["entry"] if e["kind"] == "FILLED" else e["limit"]
            hit = next((a for a in resting if a["dir"] == e["dir"] and a["limit"] == px and a["src"] == e["src"]
                        and a["t"] < e["t"] and (e["kind"] == "FILLED" or a["t"] == e["armed_t"])), None)
            if hit is None:
                orphans.append(e)
            else:
                resting.remove(hit)
                pairs.append((hit, e))
    return pairs, resting, orphans


def _check_pairing(res, rec, symbol, tf=TF):
    ev = res.events
    pairs, resting, orphans = _resolve(ev)
    assert orphans == []                                            # no FILLED / CANCELLED without its ARMED
    assert len(pairs) + len(resting) == len(_kind(ev, "ARMED")) == res.funnel["ARMED"]
    assert len(_kind(ev, "FILLED")) == res.funnel.get("FILLED", 0) - res.funnel.get("SKIPPED", 0)  # fired, not skipped
    # the rest still rests at the last bar: not expired yet, at most max_pending of them
    last_t = int(_frame(symbol, tf).index[-1])
    assert len(resting) <= rec.lifecycle.max_pending
    assert all((last_t - a["t"]) // TF_MS[tf] <= hours_to_bars(rec.lifecycle.expiry_h, tf) for a in resting)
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
            "src": a["src"], "armed_t": a["t"]} in flips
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
        assert type(e["armed_t"]) is int and e["armed_t"] in bars and e["armed_t"] < e["t"]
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

CANCEL = {"kind": "CANCELLED", "t": 1772323200000, "dir": -1, "limit": 1.4225, "reason": "EXPIRED", "src": "choch_ob",
          "armed_t": 1772236800000}


def _row(symbol, e):
    return {"id": state.id_of(symbol, e), "symbol": symbol, **e}


def test_store_records_a_cancelled_event_without_a_position(tmp_path):
    st = state.Store(tmp_path / "paper.sqlite")
    ev = _row("XRPUSDT", CANCEL)
    assert ev["id"] == "XRPUSDT:CANCELLED:1772323200000:-1:1772236800000:1.4225"
    assert st.record("XRPUSDT", [ev], CANCEL["t"]) == [ev]
    assert st.events("XRPUSDT") == [ev] and st.positions() == []
    assert st.record("XRPUSDT", [ev], CANCEL["t"]) == []            # once stored, never again
    st.close()


def test_cancelled_text_names_the_limit_and_the_reason():
    msg = paper.text({"symbol": "XRPUSDT", **CANCEL}, "sweep_1h", TF)
    assert all(s in msg for s in ("sweep_1h", "15m", "XRPUSDT", "SHORT", "CANCELLED", "1.4225", "EXPIRED",
                                  "2026-03-01 00:15"))


# --- several limits of one direction leaving the book on one bar ----------------------------------------------------

def test_the_id_of_the_other_kinds_is_unchanged():
    armed = {"kind": "ARMED", "t": CANCEL["armed_t"], "dir": -1, "limit": 1.4225}
    assert state.id_of("XRPUSDT", armed) == state.event_id("XRPUSDT", "ARMED", CANCEL["armed_t"], -1) \
        == "XRPUSDT:ARMED:1772236800000:-1"


def test_store_records_every_cancel_of_one_bar(tmp_path):
    # same bar and dir: one limit armed on two bars (as e2-i1-c3-po3-1, 15m XRP), and two limits armed on one bar
    # (as the two longs of test_part_session_utc)
    t, a = CANCEL["t"], CANCEL["armed_t"]
    evs = [_row("XRPUSDT", e) for e in (CANCEL, {**CANCEL, "armed_t": a + TF15},
                                        {**CANCEL, "armed_t": a + TF15, "limit": 1.4498})]
    assert len({e["id"] for e in evs}) == 3
    st = state.Store(tmp_path / "paper.sqlite")
    assert st.record("XRPUSDT", evs, t) == evs
    assert st.events("XRPUSDT") == evs and st.positions() == []
    st.close()


# fixture runs where two limits of one direction leave the book on the same bar, both MISSED: e2-i7-s2-levels-1 (5m
# XRP, bar 1775957400000: limits 1.371 and 1.3655, armed on different bars) and e2-i1-c3-po3-1 (15m XRP, bar
# 1774865700000: limit 1.3603 armed on two bars). The store kept one of each pair before the fix.
COLLIDE = {"e2-i7-s2-levels-1": ("5m", "XRPUSDT"), "e2-i1-c3-po3-1": ("15m", "XRPUSDT")}
LEVELS_BAR = 1775957400000


@lru_cache(maxsize=None)
def _gen(name):
    return load_recipe(ROOT / "recipes" / "gen" / f"{name}.yaml")


@lru_cache(maxsize=None)
def _run_at(name, tf, symbol):
    rec = _gen(name)
    return run_symbol(rec, RunConfig(entry_tf=tf), {iv: _frame(symbol, iv) for iv in required_intervals(rec, tf)},
                      symbol)


@pytest.mark.parametrize("name", COLLIDE)
def test_cancels_of_one_bar_resolve_their_own_armed_and_ids(name):
    tf, symbol = COLLIDE[name]
    res = _run_at(name, tf, symbol)
    per_bar = Counter((e["t"], e["dir"]) for e in _kind(res.events, "CANCELLED"))
    assert max(per_bar.values()) >= 2                               # the case exists on the fixture
    _check_pairing(res, _gen(name), symbol, tf)                     # each pairs with its own ARMED (armed_t)
    _check_funnel(res)
    ids = [state.id_of(symbol, e) for e in res.events]
    assert len(ids) == len(set(ids))                                # every event gets an id of its own


def _loader(now_ms):
    """Fake ``klines.load``: the fixture bars in [start, end) closed by ``now_ms``."""
    def load(symbol, interval, start_ms, end_ms):
        df = _frame(symbol, interval)
        return df[(df.index >= start_ms) & (df.index < end_ms) & (df.index + TF_MS[interval] <= now_ms)]
    return load


class _Inbox:
    def __init__(self):
        self.texts = []

    def send(self, text):
        self.texts.append(text)


def test_paper_step_records_and_notifies_every_cancel_of_one_bar(tmp_path):
    rec, (tf, symbol) = _gen("e2-i7-s2-levels-1"), COLLIDE["e2-i7-s2-levels-1"]
    store, inbox = state.Store(tmp_path / "paper.sqlite"), _Inbox()
    for now in (LEVELS_BAR - 86_400_000, LEVELS_BAR + TF_MS[tf] + paper.WAKE_DELAY_MS):   # baseline, then that bar
        out = paper.step(rec, tf, [symbol], now, store, inbox, _loader(now))
    got = [e for e in out if e["kind"] == "CANCELLED" and e["t"] == LEVELS_BAR]
    assert sorted((e["dir"], e["limit"], e["reason"]) for e in got) == [(-1, 1.3655, "MISSED"), (-1, 1.371, "MISSED")]
    armed = {(e["t"], e["dir"]): e for e in out if e["kind"] == "ARMED"}
    assert all(armed[e["armed_t"], e["dir"]]["limit"] == e["limit"] for e in got)  # each names the ARMED it resolves
    assert inbox.texts == [paper.text(e, rec.name, tf) for e in out]  # baseline silent, then one message per event
    assert [e for e in store.events(symbol) if e["kind"] == "CANCELLED" and e["t"] == LEVELS_BAR] == got
    store.close()
