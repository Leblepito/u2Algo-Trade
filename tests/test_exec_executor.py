"""Plan D, Task 4: the testnet executor on ``FakeExchange``.

One scenario per test: the plan's (a)–(m), then the choices the plan leaves open (a stop the price already crossed,
the entry expiry backstop, an orphan stop that still protects an untracked position, recipes the executor cannot
follow, per-trade failure isolation).
"""
from __future__ import annotations

import dataclasses
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pytest
from u2algo.exec.exchange import ExchangeError, OutcomeUnknown, client_id
from u2algo.exec.executor import UNKNOWN_GRACE_MS, UNPROTECTED_CLOSE_S, Executor
from u2algo.exec.fake import FakeExchange
from u2algo.exec.store import DEFAULT_PATH, ExecStore
from u2algo.recipe import load_recipe
from u2algo.runner.state import event_id

ROOT = Path(__file__).resolve().parents[1]
RECIPE = load_recipe(ROOT / "recipes" / "gen" / "e2-i8-s2-levels-1.yaml")   # TP1 50 %, BE after TP1, 36 h, 24 h
SYM, SYM2, SYM3 = "BTCUSDT", "ETHUSDT", "SOLUSDT"
SEC, MIN, HOUR, DAY = 1_000, 60_000, 3_600_000, 86_400_000
T0 = int(datetime(2026, 11, 12, 10, tzinfo=timezone.utc).timestamp() * 1000)


class Clock:
    def __init__(self, t: int):
        self.t = t

    def __call__(self) -> int:
        return self.t


class Outbox:
    def __init__(self):
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


class Flaky:
    """``FakeExchange`` that logs every ``place_*`` / ``order`` / ``cancel`` call and can fail the next placement of a
    leg. Timeouts raise ``OutcomeUnknown``: ``"lost"`` (nothing lands), ``"landed"`` (the order lands, the answer is
    lost) or ``"queued"`` (Binance's 503 "execution status unknown": lookups do not see it until ``land(cid)``, and a
    send of the same id meanwhile lands it and is taken as a second order, since Binance refuses an id only while its
    order is open). ``"rejected"`` is a definite refusal (``ExchangeError``, nothing lands). ``rejects`` (leg →
    Binance message) rejects every placement of a leg until it is removed."""

    def __init__(self, fx: FakeExchange):
        self.fx, self.calls, self.failures, self.rejects, self.queued = fx, [], {}, {}, {}

    def __getattr__(self, name):
        return getattr(self.fx, name)

    def fail_next(self, leg: str, how: str) -> None:
        self.failures[leg] = how

    def sent(self, cid: str) -> int:
        return self.calls.count(("place", cid))

    def land(self, cid: str) -> None:
        self.queued.pop(cid)()

    def _place(self, cid, call):
        self.calls.append(("place", cid))
        leg = cid.rsplit("-", 1)[-1]
        if leg in self.rejects:
            raise ExchangeError(f"place {cid}: {self.rejects[leg]}")
        if cid in self.queued:                                # the queued original lands as the retry goes out ...
            self.land(cid)
            self.fx.orders[f"{cid}#original"] = self.fx.orders.pop(cid)   # ... and the retry is a new order
        how = self.failures.pop(leg, None)
        if how == "queued":
            self.queued[cid] = call
            raise OutcomeUnknown(f"place {cid}: ExchangeNotAvailable: 503 Unknown error, please check your request "
                                 f"or try again later.")
        if how == "rejected":
            raise ExchangeError(f"place {cid}: InsufficientFunds: -2019 Margin is insufficient.")
        if how == "landed":
            call()
        if how:
            raise OutcomeUnknown(f"place {cid}: RequestTimeout: read timed out")
        return call()

    def cancel(self, symbol, client_id):
        self.calls.append(("cancel", client_id))
        self.queued.pop(client_id, None)                      # a cancel by id reaches a queued order too
        return self.fx.cancel(symbol, client_id)

    def place_limit(self, symbol, side, qty, price, client_id, reduce_only=False):
        return self._place(client_id, lambda: self.fx.place_limit(symbol, side, qty, price, client_id, reduce_only))

    def place_stop_market(self, symbol, side, stop_price, qty, client_id):
        return self._place(client_id, lambda: self.fx.place_stop_market(symbol, side, stop_price, qty, client_id))

    def place_market_reduce(self, symbol, side, qty, client_id):
        return self._place(client_id, lambda: self.fx.place_market_reduce(symbol, side, qty, client_id))

    def order(self, symbol, client_id):
        self.calls.append(("order", client_id))
        return None if client_id in self.queued else self.fx.order(symbol, client_id)


class Env:
    def __init__(self, path, recipe=RECIPE, balance=10_000.0, hedge_mode=False, symbols=(), notifier=None):
        self.fx = FakeExchange(balance, hedge_mode=hedge_mode)
        self.x = Flaky(self.fx)
        self.path, self.recipe, self.symbols = path, recipe, symbols
        self.out = Outbox() if notifier is None else notifier
        self.clock = Clock(T0)
        self.store = None
        self.restart()

    def restart(self) -> None:
        """A new Executor on a new connection to the same state file: what a container restart sees."""
        if self.store is not None:
            self.store.close()
        self.store = ExecStore(self.path)
        self.ex = Executor(self.x, self.store, self.recipe, self.out, self.clock, symbols=self.symbols)

    def trade(self, ev: dict) -> dict:
        return self.store.trade(tid(ev))

    def close(self) -> None:
        self.store.close()


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path / "exec.sqlite")
    yield e
    e.close()


@pytest.fixture
def make(tmp_path):
    made = []

    def build(**kw):
        made.append(Env(tmp_path / f"exec{len(made)}.sqlite", **kw))
        return made[-1]
    yield build
    for e in made:
        e.close()


def with_lifecycle(**kw):
    return dataclasses.replace(RECIPE, lifecycle=dataclasses.replace(RECIPE.lifecycle, **kw))


def armed(symbol=SYM, t=T0 - 15 * MIN, dir=1, limit=100.0, sl=99.0, tp1=101.5, tp2=102.0) -> dict:
    """An ARMED as the paper runner hands it on (``paper.step``: its id, the symbol, then the engine fields)."""
    return {"id": event_id(symbol, "ARMED", t, dir), "symbol": symbol, "kind": "ARMED", "t": t, "dir": dir,
            "limit": limit, "sl": sl, "tp1": tp1, "tp2": tp2, "src": "break_window_ob_bb"}


def cancelled(a: dict, reason="EXPIRED", **over) -> dict:
    ev = {"symbol": a["symbol"], "kind": "CANCELLED", "t": a["t"] + HOUR, "dir": a["dir"], "limit": a["limit"],
          "reason": reason, "src": a["src"], "armed_t": a["t"], **over}
    ev["id"] = f"{event_id(ev['symbol'], 'CANCELLED', ev['t'], ev['dir'])}:{ev['armed_t']}:{ev['limit']!r}"
    return ev


def engine_filled(a: dict, t: int, **over) -> dict:
    """The engine's FILLED of ARMED ``a`` on bar ``t``: it names no ARMED, only the direction and ``entry`` = the
    limit."""
    ev = {"symbol": a["symbol"], "kind": "FILLED", "t": t, "dir": a["dir"], "open_t": t, "entry": a["limit"],
          "sl": a["sl"], "tp1": a["tp1"], "tp2": a["tp2"], "src": a["src"], **over}
    ev["id"] = event_id(ev["symbol"], "FILLED", ev["t"], ev["dir"])
    return ev


def engine_closed(a: dict, open_t: int, t: int) -> dict:
    """The engine's CLOSED (``Trade.to_dict``) of the position ARMED ``a`` opened on bar ``open_t``."""
    return {"id": event_id(a["symbol"], "CLOSED", t, a["dir"]), "symbol": a["symbol"], "kind": "CLOSED", "t": t,
            "dir": a["dir"], "open_t": open_t, "close_t": t, "entry": a["limit"], "sl": a["sl"], "tp1": a["tp1"],
            "tp2": a["tp2"], "r": 1.25, "why": "TP2", "legs": [[0.5, "TP1"], [0.5, "TP2"]], "src": a["src"]}


def tid(a: dict) -> str:
    return event_id(a["symbol"], "ARMED", a["t"], a["dir"])


def cid(a: dict, leg: str, seq: int = 0) -> str:
    """The client id of the ``seq``-th order of ``leg`` of the trade of ARMED ``a``."""
    return client_id(tid(a) if seq == 0 else f"{tid(a)}#{seq}", leg)


def terms(env: Env, c: str) -> tuple:
    o = env.fx.orders[c]
    return (o.side, o.type, float(o.qty), None if o.price is None else float(o.price), o.reduce_only, o.status)


def status(env: Env, c: str) -> str:
    return env.fx.orders[c].status


def filled(env: Env, a: dict | None = None) -> dict:
    """ARMED → entry placed → the mark reaches the limit (it fills) → the next wake (15 min later) reconciles."""
    a = armed() if a is None else a
    env.ex.on_events([a])
    env.fx.set_mark(a["symbol"], a["limit"])
    env.clock.t += 15 * MIN
    env.ex.reconcile()
    return a


def alerts(env: Env, word: str) -> list[str]:
    return [m for m in env.out.sent if word in m]


# --- (a) ARMED → entry --------------------------------------------------------------------------------------------

def test_armed_places_the_sized_entry(env):
    a = armed()
    env.ex.on_events([a])
    assert terms(env, cid(a, "e")) == ("buy", "LIMIT", 50.0, 100.0, False, "open")   # 0.5 % of 10 000 / 1.0
    assert env.fx.prepared[SYM] == ("isolated", 5)
    t = env.trade(a)
    assert (t["status"], t["qty"], t["entry"], t["sl"], t["tp1"], t["tp2"], t["entry_cid"], t["filled_qty"]) == \
        ("resting", 50.0, 100.0, 99.0, 101.5, 102.0, cid(a, "e"), 0.0)


def test_prices_are_rounded_to_the_tick_before_sizing(env):
    a = armed(limit=100.004, sl=98.996, tp1=101.503, tp2=102.006)
    env.ex.on_events([a])
    assert terms(env, cid(a, "e"))[:4] == ("buy", "LIMIT", 50.0, 100.0)
    t = env.trade(a)
    assert (t["entry"], t["sl"], t["tp1"], t["tp2"]) == (100.0, 99.0, 101.5, 102.01)


def test_too_small_a_size_is_skipped(make):
    env = make(balance=1.0)                                   # risk 0.005 → qty 0.005, notional 0.5 < 5
    a = armed()
    env.ex.on_events([a])
    assert cid(a, "e") not in env.fx.orders
    assert (env.trade(a)["status"], env.trade(a)["note"]) == ("skipped", "SIZE_TOO_SMALL")


def test_hedge_mode_skips_the_armed_and_alerts(make):
    env = make(hedge_mode=True)
    a = armed()
    env.ex.on_events([a])
    assert cid(a, "e") not in env.fx.orders
    assert (env.trade(a)["status"], env.trade(a)["note"]) == ("skipped", "EXCHANGE_ERROR")
    assert alerts(env, "hedge")


# --- (b) fill → protection -------------------------------------------------------------------------------------------

def test_fill_places_reduce_only_stop_and_targets(env):
    a = filled(env)
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")
    assert terms(env, cid(a, "t1")) == ("sell", "LIMIT", 25.0, 101.5, True, "open")
    assert terms(env, cid(a, "t2")) == ("sell", "LIMIT", 25.0, 102.0, True, "open")
    t = env.trade(a)
    assert (t["status"], t["filled_qty"], t["opened_at"]) == ("open", 50.0, T0 + 15 * MIN)


def test_a_short_is_mirrored(env):
    a = filled(env, armed(dir=-1, limit=100.0, sl=101.0, tp1=98.5, tp2=98.0))
    assert terms(env, cid(a, "e"))[:5] == ("sell", "LIMIT", 50.0, 100.0, False)
    assert terms(env, cid(a, "sl")) == ("buy", "STOP_MARKET", 50.0, 101.0, True, "open")
    assert terms(env, cid(a, "t1")) == ("buy", "LIMIT", 25.0, 98.5, True, "open")
    assert terms(env, cid(a, "t2")) == ("buy", "LIMIT", 25.0, 98.0, True, "open")
    assert env.fx.position(SYM) == (-50.0, 100.0)
    env.fx.set_mark(SYM, 101.2)                               # the buy stop triggers at the mark
    env.ex.reconcile()
    assert env.trade(a)["pnl_usdt"] == pytest.approx(-50 * 1.2)


def test_a_single_target_trade_has_one_tp_for_the_whole_qty(env):
    a = filled(env, armed(tp2=None))
    assert terms(env, cid(a, "t1"))[2:] == (50.0, 101.5, True, "open")
    assert cid(a, "t2") not in env.fx.orders
    env.fx.set_mark(SYM, 101.5)
    env.ex.reconcile()
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(75.0)
    assert status(env, cid(a, "sl")) == "canceled"


def test_targets_follow_tp1_at_r(make):
    env = make(recipe=with_lifecycle(tp1_at_r=1.0))
    a = filled(env)
    assert terms(env, cid(a, "t1"))[2:4] == (25.0, 101.0)     # the entry + 1.0 R
    assert terms(env, cid(a, "t2"))[2:4] == (25.0, 101.5)     # the picked TP1 (the picked TP2 is dropped)


# --- (c) TP1 → break-even stop ---------------------------------------------------------------------------------------

def test_tp1_fill_moves_the_stop_to_the_entry(env):
    a = filled(env)
    env.fx.set_mark(SYM, 101.5)                               # TP1 fills: 25 left
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "canceled"
    assert terms(env, cid(a, "be")) == ("sell", "STOP_MARKET", 25.0, 100.0, True, "open")
    assert status(env, cid(a, "t2")) == "open"
    assert env.trade(a)["status"] == "tp1"
    env.fx.set_mark(SYM, 100.0)                               # back to the entry: the BE stop closes the rest
    env.ex.reconcile()
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(25 * 1.5)
    assert status(env, cid(a, "t2")) == "canceled"


def test_the_old_stop_stays_until_the_be_stop_stands(env):
    a = filled(env)
    env.fx.set_mark(SYM, 101.5)
    env.x.fail_next("be", "lost")
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "open" and cid(a, "be") not in env.fx.orders
    assert [m for m in alerts(env, "UNPROTECTED") if SYM in m]
    env.ex.reconcile()
    assert status(env, cid(a, "be")) == "open" and status(env, cid(a, "sl")) == "canceled"


def test_without_move_sl_to_be_the_stop_stays_after_tp1(make):
    env = make(recipe=with_lifecycle(move_sl_to_be=False))
    a = filled(env)
    env.fx.set_mark(SYM, 101.5)
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "open" and cid(a, "be") not in env.fx.orders
    assert env.trade(a)["status"] == "tp1"


# --- (d) stop hit ----------------------------------------------------------------------------------------------------

def test_stop_hit_cancels_the_targets_and_closes_with_a_loss(env):
    a = filled(env)
    env.fx.set_mark(SYM, 98.9)                                # the stop triggers, filled at the mark
    acts = env.ex.reconcile()
    t = env.trade(a)
    assert (t["status"], t["closed_at"]) == ("closed", env.clock.t)
    assert t["pnl_usdt"] == pytest.approx(50 * (98.9 - 100.0)) and t["pnl_usdt"] < 0
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "canceled"
    assert env.fx.open_orders(SYM) == []
    assert any(SYM in s and "closed" in s for s in acts)


# --- (e) CANCELLED ---------------------------------------------------------------------------------------------------

def test_cancelled_before_the_fill_cancels_the_entry(env):
    a = armed()
    env.ex.on_events([a])
    env.ex.on_events([cancelled(a)])
    assert status(env, cid(a, "e")) == "canceled"
    env.ex.reconcile()
    t = env.trade(a)
    assert (t["status"], t["closed_at"]) == ("cancelled", env.clock.t)


@pytest.mark.parametrize("other", [{"armed_t": T0 - 30 * MIN}, {"limit": 99.5}], ids=["armed_t", "limit"])
def test_a_cancelled_of_another_armed_leaves_the_entry_resting(env, other):
    a = armed()
    env.ex.on_events([a])
    env.ex.on_events([cancelled(a, **other)])
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "open"
    assert env.trade(a)["status"] == "resting"


# --- (f) partial fills -----------------------------------------------------------------------------------------------

def test_partial_fill_then_cancelled_protects_only_the_filled_qty(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.on_events([cancelled(a)])
    env.ex.reconcile()
    e = env.fx.orders[cid(a, "e")]
    assert (e.status, float(e.filled)) == ("canceled", 20.0)
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 20.0, 99.0, True, "open")
    assert terms(env, cid(a, "t1"))[2:] == (10.0, 101.5, True, "open")
    assert terms(env, cid(a, "t2"))[2:] == (10.0, 102.0, True, "open")
    assert (env.trade(a)["status"], env.trade(a)["filled_qty"]) == ("open", 20.0)


def test_a_growing_fill_resizes_the_protection_under_new_ids(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()                                        # protects 20 while the rest still rests
    assert terms(env, cid(a, "sl"))[2] == 20.0
    env.fx.fill(cid(a, "e"), 30.0, 100.0)                     # the rest fills: 50
    env.x.fail_next("sl", "lost")
    env.ex.reconcile()                                        # the bigger stop fails: the old one keeps its 20
    assert status(env, cid(a, "sl")) == "open" and cid(a, "sl", 1) not in env.fx.orders
    env.ex.reconcile()
    assert terms(env, cid(a, "sl", 1)) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")
    assert terms(env, cid(a, "t1", 1))[2:] == (25.0, 101.5, True, "open")
    assert terms(env, cid(a, "t2", 1))[2:] == (25.0, 102.0, True, "open")
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["canceled"] * 3
    assert env.trade(a)["filled_qty"] == 50.0


# --- (g) / (h) concurrency -------------------------------------------------------------------------------------------

def test_a_third_concurrent_trade_is_skipped(env):
    a, b, c = armed(SYM), armed(SYM2), armed(SYM3)
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)                               # one filled position ...
    env.ex.reconcile()
    env.ex.on_events([b, c])                                  # ... and one resting entry: the third is skipped
    assert status(env, cid(b, "e")) == "open" and cid(c, "e") not in env.fx.orders
    assert (env.trade(c)["status"], env.trade(c)["note"]) == ("skipped", "MAX_CONCURRENT")


def test_two_resting_entries_fill_the_slots(env):
    a, b, c = armed(SYM), armed(SYM2), armed(SYM3)
    env.ex.on_events([a, b, c])
    assert cid(c, "e") not in env.fx.orders and env.trade(c)["note"] == "MAX_CONCURRENT"


def test_a_busy_symbol_is_skipped(env):
    a = armed()
    b = armed(t=a["t"] + 15 * MIN, dir=-1, limit=101.0, sl=102.0, tp1=99.5, tp2=99.0)
    env.ex.on_events([a, b])
    assert cid(b, "e") not in env.fx.orders
    assert (env.trade(b)["status"], env.trade(b)["note"]) == ("skipped", "SYMBOL_BUSY")


def test_an_untracked_position_makes_the_symbol_busy(env):
    env.fx.place_limit(SYM, "buy", 1.0, 100.0, "manual-e")    # opened by hand
    env.fx.set_mark(SYM, 100.0)
    a = armed()
    env.ex.on_events([a])
    assert cid(a, "e") not in env.fx.orders and env.trade(a)["note"] == "SYMBOL_BUSY"


# --- (i) daily loss kill-switch --------------------------------------------------------------------------------------

def test_daily_loss_kill_switch(env):
    a, b = armed(SYM), armed(SYM2)
    env.ex.on_events([a, b])
    env.fx.set_mark(SYM, 100.0)
    env.fx.set_mark(SYM2, 100.0)
    env.ex.reconcile()                                        # both filled and protected
    env.fx.set_mark(SYM, 95.0)                                # a gaps through its stop: -250 = -2.5 % of 10 000
    env.clock.t += HOUR
    env.ex.reconcile()
    assert env.trade(a)["pnl_usdt"] == pytest.approx(-250.0)
    assert len(alerts(env, "KILL SWITCH")) == 1
    assert [status(env, cid(b, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3   # b keeps its protection
    c = armed(SYM3, t=a["t"] + HOUR)
    env.ex.on_events([c])
    assert cid(c, "e") not in env.fx.orders
    assert (env.trade(c)["status"], env.trade(c)["note"]) == ("skipped", "KILL_SWITCH")
    env.clock.t += HOUR
    env.ex.reconcile()
    assert len(alerts(env, "KILL SWITCH")) == 1               # one alert per day
    env.clock.t = T0 // DAY * DAY + DAY + 15 * SEC            # the next UTC day resumes
    env.ex.reconcile()
    d = armed(SYM3, t=env.clock.t - 15 * MIN - 15 * SEC)
    env.ex.on_events([d])
    assert status(env, cid(d, "e")) == "open"
    assert env.store.day("2026-11-12")["realized"] == pytest.approx(-250.0)
    assert env.store.day("2026-11-13")["start_balance"] == pytest.approx(9_750.0)


@pytest.mark.parametrize("before_midnight", range(1, 9))
def test_an_armed_handled_across_midnight_is_placed(env, before_midnight):
    class Ticking:                                            # 1 ms per call: midnight falls between two of them
        t = (T0 // DAY + 1) * DAY - before_midnight

        def __call__(self):
            self.t += 1
            return self.t
    env.ex.now_ms = Ticking()
    a = armed()
    env.ex.on_events([a])
    assert status(env, cid(a, "e")) == "open" and env.out.sent == []


def test_the_kill_switch_cancels_resting_entries(env):
    a, b = armed(SYM), armed(SYM2)
    env.ex.on_events([a, b])
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()
    env.fx.set_mark(SYM, 95.0)
    env.ex.reconcile()                                        # -250: kill switch; b only rests
    assert status(env, cid(b, "e")) == "canceled"
    env.ex.reconcile()
    assert env.trade(b)["status"] == "cancelled"


# --- (j) orphan sweep ------------------------------------------------------------------------------------------------

def test_orphan_orders_are_cancelled_and_others_kept(make):
    env = make(symbols=(SYM, SYM2))
    a = filled(env)                                           # tracked orders on SYM
    orphan = "u2a-0123456789abcdef-e"
    env.fx.place_limit(SYM2, "buy", 1.0, 50.0, orphan)        # left by a lost state file, say
    env.fx.place_limit(SYM2, "buy", 1.0, 50.0, "manual-e")    # not ours
    acts = env.ex.reconcile()
    assert status(env, orphan) == "canceled" and status(env, "manual-e") == "open"
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    assert any(orphan in s for s in acts)


def test_orphans_on_a_symbol_the_store_knows_are_swept_without_a_symbol_list(env):
    a = filled(env)
    orphan = "u2a-fedcba9876543210-e"
    env.fx.place_limit(SYM, "buy", 1.0, 50.0, orphan)
    env.ex.reconcile()
    assert status(env, orphan) == "canceled" and status(env, cid(a, "sl")) == "open"


def test_an_orphan_stop_that_protects_an_untracked_position_is_kept_and_alerted(make):
    env = make(symbols=(SYM,))
    env.fx.place_limit(SYM, "buy", 1.0, 100.0, "u2a-0123456789abcdef-e")
    env.fx.set_mark(SYM, 100.0)                               # a position the store does not know (state lost)
    stop, tp = "u2a-0123456789abcdef-sl", "u2a-0123456789abcdef-t1"
    env.fx.place_stop_market(SYM, "sell", 90.0, 1.0, stop)
    env.fx.place_limit(SYM, "sell", 1.0, 110.0, tp, reduce_only=True)
    env.ex.reconcile()
    assert status(env, stop) == "open" and status(env, tp) == "canceled"
    assert [m for m in alerts(env, "untracked") if SYM in m] and not alerts(env, "UNPROTECTED")


# --- (k) restart idempotency -----------------------------------------------------------------------------------------

def test_a_restart_places_nothing_twice(env):
    a = filled(env)
    placed = [c for c in env.x.calls if c[0] == "place"]
    before = {c: (o.status, o.qty) for c, o in env.fx.orders.items()}
    env.restart()
    env.ex.on_events([a])                                     # the same ARMED handed on again
    env.ex.reconcile()
    assert [c for c in env.x.calls if c[0] == "place"] == placed
    assert {c: (o.status, o.qty) for c, o in env.fx.orders.items()} == before


def test_an_entry_that_landed_despite_an_error_is_not_sent_again_after_its_fill(env):
    a = armed()
    env.x.fail_next("e", "landed")
    env.ex.on_events([a])                                     # the answer is lost; the order rests ...
    env.fx.set_mark(SYM, 100.0)                               # ... and fills
    env.restart()
    env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == 1
    assert env.fx.position(SYM) == (50.0, 100.0)
    assert status(env, cid(a, "sl")) == "open"


def test_an_entry_that_was_refused_is_placed_on_the_next_wake(env):
    a = armed()
    env.x.fail_next("e", "rejected")                          # a definite refusal: nothing on the exchange
    env.ex.on_events([a])
    assert cid(a, "e") not in env.fx.orders and env.trade(a)["status"] == "resting"
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "open" and env.x.sent(cid(a, "e")) == 2


@pytest.mark.parametrize("then", ["rests", "triggered"])
def test_a_stop_that_landed_despite_an_error_is_looked_up_not_sent_again(env, then):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)
    env.x.fail_next("sl", "landed")
    env.ex.reconcile()
    assert alerts(env, "UNPROTECTED")
    if then == "triggered":
        env.fx.set_mark(SYM, 98.0)                            # the stop that landed fires before the next wake
    env.restart()
    env.ex.reconcile()
    assert env.x.sent(cid(a, "sl")) == 1
    if then == "rests":
        assert status(env, cid(a, "sl")) == "open"
        assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "open"
    else:
        assert env.trade(a)["status"] == "closed" and env.trade(a)["pnl_usdt"] == pytest.approx(-100.0)


def test_a_target_that_landed_despite_an_error_is_not_sent_again(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)
    env.x.fail_next("t1", "landed")
    env.ex.reconcile()
    env.restart()
    env.ex.reconcile()
    assert env.x.sent(cid(a, "t1")) == 1 and status(env, cid(a, "t1")) == "open"
    assert ("order", cid(a, "t1")) in env.x.calls


# --- (l) max hold ----------------------------------------------------------------------------------------------------

def test_max_hold_closes_at_market(env):
    a = filled(env)                                           # opened at T0 + 15 min
    env.fx.set_mark(SYM, 100.5)
    env.clock.t += 36 * HOUR - 1
    env.ex.reconcile()
    assert env.fx.position(SYM) == (50.0, 100.0) and cid(a, "mh") not in env.fx.orders
    env.clock.t += 1
    env.ex.reconcile()
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(25.0)
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["canceled"] * 3


# --- (m) stop placement errors ---------------------------------------------------------------------------------------

def test_a_failed_stop_is_alerted_and_retried_on_the_next_wake(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)
    env.x.fail_next("sl", "lost")
    env.ex.reconcile()
    assert cid(a, "sl") not in env.fx.orders
    assert cid(a, "t1") not in env.fx.orders and cid(a, "t2") not in env.fx.orders   # the targets wait for the stop
    assert [m for m in alerts(env, "UNPROTECTED") if SYM in m]
    env.ex.reconcile()
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")
    first, second = [i for i, c in enumerate(env.x.calls) if c == ("place", cid(a, "sl"))]
    assert ("order", cid(a, "sl")) in env.x.calls[first + 1:second]      # looked up before the retry
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "open"


def test_a_stop_the_price_already_crossed_closes_at_market(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)
    env.fx.set_mark(SYM, 98.5)                                # through the stop before the executor saw the fill
    env.ex.reconcile()
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(-75.0)
    assert [m for m in alerts(env, "crossed") if SYM in m]


# --- a flat read the trade's own orders do not explain (never left unprotected silently) -----------------------------

def blind(env: Env, monkeypatch) -> set:
    """``position`` reads flat (0.0, 0.0) for the symbols put in the returned set, as a read that lags a fill or comes
    back empty does; the exchange keeps the real position."""
    flat, real = set(), env.fx.position
    monkeypatch.setattr(env.fx, "position", lambda s: (0.0, 0.0) if s in flat else real(s))
    return flat


def test_one_flat_read_the_trades_orders_do_not_explain_cancels_nothing(env, monkeypatch):
    a = filled(env)                                           # long 50 @ 100: SL 50 @ 99, TP1 / TP2 25 each
    flat = blind(env, monkeypatch)
    flat.add(SYM)                                             # one read only
    env.clock.t += 15 * MIN
    env.ex.reconcile()
    flat.clear()
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    t = env.trade(a)
    assert (t["status"], t["closed_at"], t["pnl_usdt"], t["flat_at"]) == ("open", None, None, env.clock.t)
    assert len([m for m in alerts(env, "reads flat") if SYM in m]) == 1
    env.clock.t += 15 * MIN
    env.ex.reconcile()                                        # it reads 50 again: the trade goes on, still protected
    assert (env.trade(a)["status"], env.trade(a)["flat_at"]) == ("open", None)
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    assert [m for m in alerts(env, "reads again") if SYM in m]
    env.fx.set_mark(SYM, 98.9)                                # its own stop closes it, booked at once as before
    env.ex.reconcile()
    assert env.trade(a)["status"] == "closed" and env.trade(a)["pnl_usdt"] == pytest.approx(-55.0)


def test_a_closure_outside_the_trades_orders_is_booked_on_a_flat_read_30_s_later_and_alerted(env):
    a = filled(env)
    env.fx.place_market_reduce(SYM, "sell", 50.0, "manual-mh")   # closed by hand (or liquidated) at the mark 100
    env.clock.t += 15 * MIN
    env.ex.reconcile()
    assert env.trade(a)["status"] == "open"
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    first = len(env.out.sent)
    assert first == 1
    env.clock.t += 30 * SEC - 1
    env.ex.reconcile()                                        # too soon to confirm; not alerted again
    assert env.trade(a)["status"] == "open" and len(env.out.sent) == first
    env.clock.t += 1
    env.ex.reconcile()
    t = env.trade(a)
    assert (t["status"], t["closed_at"]) == ("closed", env.clock.t)
    assert t["pnl_usdt"] == pytest.approx(50 * (99.0 - 100.0)) and "closed outside" in t["note"]   # at the stop
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["canceled"] * 3
    assert [m for m in env.out.sent[first:] if SYM in m and "closed outside" in m]


def test_flat_reads_that_persist_while_the_position_stands_end_in_alerts_not_silence(env, monkeypatch):
    a = filled(env)
    flat = blind(env, monkeypatch)
    flat.add(SYM)
    env.clock.t += 15 * MIN
    env.ex.reconcile()
    env.clock.t += 30 * SEC
    env.ex.reconcile()                                        # confirmed: booked, its orders cancelled, alerted
    assert env.trade(a)["status"] == "closed"
    assert [m for m in alerts(env, "closed outside") if SYM in m]
    flat.clear()                                              # the reads come back: the position is still there
    for n in (1, 2):
        env.clock.t += 30 * SEC
        env.ex.reconcile()                                    # the sweep: naked, alerted on every wake
        assert len([m for m in alerts(env, "UNPROTECTED") if SYM in m]) == n


def test_the_sweep_alerts_an_untracked_position_with_no_u2a_stop_on_every_wake(make):
    env = make(symbols=(SYM, SYM2))
    env.fx.place_limit(SYM2, "buy", 1.0, 100.0, "manual-e")   # a position no trade of this store holds
    env.fx.set_mark(SYM2, 100.0)
    filled(env)                                               # SYM: a trade's own position (not the sweep's)
    env.ex.reconcile()
    unprotected = alerts(env, "UNPROTECTED")
    assert len(unprotected) == 2 and all(SYM2 in m and SYM not in m for m in unprotected)


def test_an_entry_resent_by_reconcile_that_fills_on_placement_is_protected_at_once(env):
    a = armed()
    env.x.fail_next("e", "rejected")
    env.ex.on_events([a])                                     # the entry was refused
    env.fx.set_mark(SYM, 99.5)                                # below the long limit: it fills when it is sent again
    env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == 2 and env.fx.position(SYM) == (50.0, 100.0)
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")   # the same reconcile
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "open"


def test_reconcile_right_after_on_events_protects_an_entry_that_filled_on_placement(env):
    a = armed()
    env.fx.set_mark(SYM, 99.5)
    env.ex.on_events([a])
    env.ex.reconcile()                                        # Task 5: in the same wake, after on_events
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")


def test_reconcile_on_a_sub_bar_poll_protects_a_mid_bar_fill_and_sends_nothing_twice(env):
    a = armed()
    env.fx.set_mark(SYM, 100.5)
    env.ex.on_events([a])
    for _ in range(10):                                       # Task 5: a 30 s poll between bar wakes, nothing to do
        env.clock.t += 30 * SEC
        env.ex.reconcile()
    assert [c for c in env.x.calls if c[0] == "place"] == [("place", cid(a, "e"))]
    env.fx.set_mark(SYM, 100.0)                               # the limit fills mid-bar
    env.clock.t += 30 * SEC
    env.ex.reconcile()                                        # protected on the next poll, not on the next bar
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    placed = [c for c in env.x.calls if c[0] == "place"]
    for _ in range(20):
        env.clock.t += 30 * SEC
        env.ex.reconcile()
    assert [c for c in env.x.calls if c[0] == "place"] == placed and env.out.sent == []


# --- choices the plan leaves open ------------------------------------------------------------------------------------

def test_an_entry_resting_past_the_expiry_is_cancelled(env):
    a = armed(t=T0 - 10 * HOUR)                               # handed on 10 h late (a catch-up wake), still resting
    env.ex.on_events([a])                                     # on the engine; its CANCELLED never comes
    assert status(env, cid(a, "e")) == "open"
    env.clock.t = a["t"] + 25 * HOUR - 1                      # expiry_h 24 + 1 h of slack after the ARMED's bar,
    env.ex.reconcile()                                        # not after the wake that handled it
    assert status(env, cid(a, "e")) == "open"
    env.clock.t += 1
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "canceled"
    env.ex.reconcile()
    assert env.trade(a)["status"] == "cancelled"


def test_an_entry_that_never_lands_is_not_sent_again_past_the_expiry(env):
    a = armed()
    env.x.rejects["e"] = "binance {\"code\":-2019,\"msg\":\"Margin is insufficient.\"}"
    env.ex.on_events([a])
    deadline = a["t"] + 25 * HOUR
    while env.clock.t + 15 * MIN < deadline:                  # retried every wake while the engine's limit may rest
        env.clock.t += 15 * MIN
        env.ex.reconcile()
    sent, alerted = env.x.sent(cid(a, "e")), len(env.out.sent)
    assert sent > 90 and env.trade(a)["status"] == "resting"
    env.clock.t = deadline
    acts = env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == sent                    # past the deadline: looked up, not sent again
    assert (env.trade(a)["status"], env.trade(a)["closed_at"]) == ("cancelled", deadline)
    assert len(env.out.sent) == alerted and any(cid(a, "e") in s for s in acts)
    del env.x.rejects["e"]                                    # the rejection clears later: still nothing is sent
    for _ in range(8):
        env.clock.t += 15 * MIN
        env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == sent and cid(a, "e") not in env.fx.orders
    assert env.fx.position(SYM) == (0.0, 0.0) and len(env.out.sent) == alerted
    b, c = armed(SYM2, t=env.clock.t - 15 * MIN), armed(SYM3, t=env.clock.t - 15 * MIN)
    env.ex.on_events([b, c])                                  # both slots are free again
    assert status(env, cid(b, "e")) == status(env, cid(c, "e")) == "open"


# --- stale ARMED: a catch-up wake hands on old events together with their engine ends ---------------------------------

def test_an_armed_whose_fill_and_close_are_in_the_same_batch_is_stale(env):
    a = armed(t=T0 - 10 * HOUR)                               # a restart: 10 h of events in one batch
    opened = a["t"] + 2 * HOUR
    env.ex.on_events([a, engine_filled(a, opened), engine_closed(a, opened, a["t"] + 5 * HOUR)])
    assert env.fx.orders == {} and not [c for c in env.x.calls if c[0] == "place"]
    assert (env.trade(a)["status"], env.trade(a)["note"]) == ("skipped", "STALE")
    env.ex.reconcile()
    assert env.fx.orders == {} and env.out.sent == []


def test_an_armed_cancelled_in_the_same_batch_is_not_placed(env):
    a = armed(t=T0 - 2 * HOUR)
    env.fx.set_mark(SYM, 99.5)                                # below the long limit: an entry would fill on placement
    env.ex.on_events([a, cancelled(a, "BIAS_FLIP")])
    assert env.fx.orders == {} and env.fx.position(SYM) == (0.0, 0.0)
    assert (env.trade(a)["status"], env.trade(a)["note"]) == ("skipped", "STALE")


def test_a_stale_armed_handed_on_again_stays_skipped(env):
    a = armed(t=T0 - 2 * HOUR)
    env.ex.on_events([a, cancelled(a, "MISSED")])
    env.restart()
    env.ex.on_events([a])                                     # alone this time
    assert env.fx.orders == {} and env.trade(a)["note"] == "STALE"


@pytest.mark.parametrize("other", [
    lambda a: cancelled(a, armed_t=a["t"] - 15 * MIN),        # another ARMED's CANCELLED, same limit
    lambda a: cancelled(a, limit=99.5),
    lambda a: cancelled(a, dir=-1),
    lambda a: cancelled(a, symbol=SYM2),
    lambda a: engine_filled(a, a["t"] + HOUR, entry=99.5),    # a fill at another limit
    lambda a: engine_filled(a, a["t"]),                       # a fill on its own bar: an older ARMED's (a limit rests
    lambda a: engine_filled(a, a["t"] + HOUR, dir=-1),        # from the bar after its ARMED)
    lambda a: engine_filled(a, a["t"] + HOUR, symbol=SYM2),
], ids=["c-armed_t", "c-limit", "c-dir", "c-symbol", "f-entry", "f-own-bar", "f-dir", "f-symbol"])
def test_an_event_of_another_armed_in_the_batch_leaves_it_live(env, other):
    a = armed(t=T0 - 2 * HOUR)
    env.ex.on_events([other(a), a])
    assert status(env, cid(a, "e")) == "open" and env.trade(a)["status"] == "resting"


def test_an_armed_past_the_expiry_backstop_is_stale(env):
    a = armed(t=T0 - 25 * HOUR)                               # no engine end in the batch, but no live limit either
    env.ex.on_events([a])
    assert env.fx.orders == {} and env.trade(a)["note"] == "STALE"
    b = armed(SYM2, t=T0 - 25 * HOUR + 1)
    env.ex.on_events([b])
    assert status(env, cid(b, "e")) == "open"


@pytest.mark.parametrize("kw", [{"be_at_r": 1.0}, {"close_at_utc_h": 20}, {"runner_trail_swing": 5}])
def test_lifecycle_exits_the_executor_cannot_follow_are_refused(tmp_path, kw):
    store = ExecStore(tmp_path / "exec.sqlite")
    with pytest.raises(ValueError, match=next(iter(kw))):
        Executor(FakeExchange(), store, with_lifecycle(**kw), Outbox(), Clock(T0))
    store.close()


def test_an_entry_held_for_a_retest_is_refused(tmp_path):
    """``entry.retest`` holds the fill until a rejection close; a resting exchange limit would fill on the first
    touch, so the executor refuses the recipe."""
    store = ExecStore(tmp_path / "exec.sqlite")
    recipe = dataclasses.replace(RECIPE, entry=dataclasses.replace(RECIPE.entry, retest=True))
    with pytest.raises(ValueError, match="retest"):
        Executor(FakeExchange(), store, recipe, Outbox(), Clock(T0))
    store.close()


def test_one_failing_trade_does_not_stop_the_others(env, monkeypatch):
    a, b = armed(SYM), armed(SYM2)
    env.ex.on_events([a, b])
    env.fx.set_mark(SYM, 100.0)
    env.fx.set_mark(SYM2, 100.0)
    real = env.fx.position

    def position(symbol):
        if symbol == SYM:
            raise ExchangeError("position BTCUSDT: NetworkError")
        return real(symbol)
    monkeypatch.setattr(env.fx, "position", position)
    env.ex.reconcile()
    assert status(env, cid(b, "sl")) == "open" and cid(a, "sl") not in env.fx.orders
    assert [m for m in env.out.sent if SYM in m and "NetworkError" in m]


def test_a_failing_notifier_does_not_stop_the_executor(make):
    class Down:
        def send(self, text):
            raise RuntimeError("telegram down")
    env = make(notifier=Down())
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)
    env.x.fail_next("sl", "lost")
    env.ex.reconcile()                                        # the alert fails; the next wake still retries
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "open"


def test_store_has_the_planned_tables_and_default_path(tmp_path):
    store = ExecStore(tmp_path / "exec.sqlite")
    cols = {tbl: [r[1] for r in store.db.execute(f"PRAGMA table_info({tbl})")] for tbl in ("trades", "days")}
    store.close()
    assert cols["trades"][:14] == ["id", "symbol", "dir", "status", "entry_cid", "qty", "entry", "sl", "tp1", "tp2",
                                   "filled_qty", "opened_at", "closed_at", "pnl_usdt"]
    assert cols["days"][:3] == ["utc_day", "start_balance", "realized"]
    assert DEFAULT_PATH == Path("state/exec.sqlite")


# --- review fixes (2026-11-12) ----------------------------------------------------------------------------------------

T2021 = 1_790_319_600_000                   # an ARMED bar whose BTCUSDT long ids read u2a-2021abdb2cd11cd8-{leg}


def at_2021(env: Env) -> dict:
    """The ARMED of bar ``T2021``, the clock one bar later: its error texts carry "-2021" by way of the client id."""
    a = armed(t=T2021)
    assert cid(a, "sl") == "u2a-2021abdb2cd11cd8-sl"
    env.clock.t = T2021 + 15 * MIN
    return a


def failing(real, cid_: str, err: Exception):
    """``real`` (an ``order`` / ``cancel``), but raising ``err`` for client id ``cid_``."""
    def call(symbol, c):
        if c == cid_:
            raise err
        return real(symbol, c)
    return call


# stop generations: a growing fill gets a bigger stop under a new client id, never a used one

def test_every_growth_of_the_fill_gets_a_stop_of_a_new_generation_and_no_id_is_reused(env):
    a = armed()
    env.ex.on_events([a])
    for n, (more, total) in enumerate([(20.0, 20.0), (15.0, 35.0), (15.0, 50.0)]):
        env.fx.fill(cid(a, "e"), more, 100.0)
        env.ex.reconcile()
        assert terms(env, cid(a, "sl", n)) == ("sell", "STOP_MARKET", total, 99.0, True, "open")
        assert [status(env, cid(a, "sl", k)) for k in range(n)] == ["canceled"] * n
        assert [o["cid"] for o in env.store.orders(tid(a), ("sl", "be"), active_only=True)] == [cid(a, "sl", n)]
    placed = [c for k, c in env.x.calls if k == "place"]
    assert len(placed) == len(set(placed))                    # each client id sent once: none reused
    assert all(c.startswith("u2a-") and len(c) <= 36 for c in env.fx.orders)
    env.restart()
    env.ex.reconcile()                                        # the current generation is looked up, not sent again
    assert [c for k, c in env.x.calls if k == "place"] == placed


def test_an_old_stop_generation_whose_cancel_fails_is_swept_and_the_current_one_kept(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()
    env.fx.fill(cid(a, "e"), 30.0, 100.0)
    real = env.fx.cancel
    monkeypatch.setattr(env.fx, "cancel", failing(real, cid(a, "sl"), ExchangeError("cancel: NetworkError")))
    acts = env.ex.reconcile()                                 # the new stop stands; the old one's cancel fails
    assert any("cancel failed" in s and cid(a, "sl") in s for s in acts)
    assert status(env, cid(a, "sl")) == "open" and status(env, cid(a, "sl", 1)) == "open"
    monkeypatch.setattr(env.fx, "cancel", real)
    acts = env.ex.reconcile()                                 # the sweep cancels it, not the current generation
    assert any(f"orphan {cid(a, 'sl')} cancelled" in s for s in acts)
    assert status(env, cid(a, "sl")) == "canceled" and status(env, cid(a, "sl", 1)) == "open"


# an entry lookup that comes back empty (or lower) after a fill never abandons the position

@pytest.mark.parametrize("lost", [None, {"status": "canceled", "filled": 0.0, "avg": 0.0}], ids=["none", "no-fill"])
def test_a_lost_entry_lookup_after_the_fill_keeps_the_trade_and_its_protection(env, monkeypatch, lost):
    a = filled(env)                                           # long 50 @ 100, protected; the entry is done
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", lambda s, c: lost if c == cid(a, "e") else real(s, c))
    for _ in range(2):
        env.clock.t += 30 * SEC
        env.ex.reconcile()                                    # the position confirms the stored fill
    t = env.trade(a)
    assert (t["status"], t["filled_qty"], t["closed_at"]) == ("open", 50.0, None)
    assert [status(env, cid(a, leg)) for leg in ("sl", "t1", "t2")] == ["open"] * 3
    assert {cid(a, leg) for leg in ("sl", "t1", "t2")} <= env.store.active_cids()
    assert env.out.sent == []
    monkeypatch.setattr(env.fx, "order", real)
    env.fx.set_mark(SYM, 98.9)                                # its stop closes it: booked, so the kill switch sees it
    env.ex.reconcile()
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(-55.0)
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "canceled"


def test_a_lost_entry_lookup_never_sends_a_partly_filled_entry_again(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)                     # 20 of 50; the rest still rests
    env.ex.reconcile()
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", lambda s, c: None if c == cid(a, "e") else real(s, c))
    env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == 1                       # an entry with a fill is never sent again
    t = env.trade(a)
    assert (t["status"], t["filled_qty"]) == ("open", 20.0)
    assert status(env, cid(a, "e")) == "open" and status(env, cid(a, "sl")) == "open"
    assert env.store.orders(tid(a), ("e",))[0]["active"] == 1


def test_a_lost_entry_lookup_with_a_flat_position_alerts_and_touches_nothing(env, monkeypatch):
    a = filled(env)
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", lambda s, c: None if c == cid(a, "e") else real(s, c))
    env.fx.set_mark(SYM, 98.9)                                # the stop fills while the entry lookup comes back empty
    env.ex.reconcile()
    t = env.trade(a)
    assert (t["status"], t["filled_qty"]) == ("open", 50.0)
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "open"   # nothing cancelled on a guess
    assert [m for m in alerts(env, "does not confirm") if SYM in m]
    monkeypatch.setattr(env.fx, "order", real)
    env.ex.reconcile()                                        # the lookup is back: booked as usual
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(-55.0)
    assert status(env, cid(a, "t1")) == status(env, cid(a, "t2")) == "canceled"


def test_a_lost_entry_lookup_while_booking_never_books_less_than_the_fill(env, monkeypatch):
    a = filled(env)
    env.fx.place_market_reduce(SYM, "sell", 50.0, "manual-mh")   # closed by hand at the mark 100
    env.clock.t += 15 * MIN
    env.ex.reconcile()                                        # flat, unexplained: alerted, not booked yet
    env.clock.t += 30 * SEC
    real, seen = env.fx.order, []

    def order(s, c):
        if c == cid(a, "e"):
            seen.append(c)
            if len(seen) > 1:                                 # the trade's own lookup works, the booking's do not
                return None
        return real(s, c)
    monkeypatch.setattr(env.fx, "order", order)
    env.ex.reconcile()
    t = env.trade(a)
    assert (t["status"], t["filled_qty"]) == ("closed", 50.0)
    assert t["pnl_usdt"] == pytest.approx(-50.0)              # the 50 closed outside the trade, valued at the stop 99


# Binance -2021 ("would immediately trigger") by its code, never by a substring of the error text

def test_a_plain_stop_error_is_not_read_as_crossed_when_the_id_hash_starts_with_2021(env):
    a = at_2021(env)
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)                               # filled; the stop at 99 is not crossed
    env.x.fail_next("sl", "lost")                             # "place u2a-2021abdb2cd11cd8-sl: RequestTimeout: ..."
    env.ex.reconcile()
    assert cid(a, "mh") not in env.fx.orders and env.fx.position(SYM) == (50.0, 100.0)
    assert [m for m in alerts(env, "UNPROTECTED") if SYM in m] and not alerts(env, "crossed")
    env.ex.reconcile()
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")


def test_a_failed_lookup_of_a_standing_stop_keeps_it(env, monkeypatch):
    a = at_2021(env)
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 50.0, 100.0)                     # no mark price: a market close would fail here
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "open"
    monkeypatch.setattr(env.fx, "order", failing(env.fx.order, cid(a, "sl"),
                                                 ExchangeError(f"order {cid(a, 'sl')}: NetworkError: reset")))
    env.ex.reconcile()
    assert status(env, cid(a, "sl")) == "open" and cid(a, "sl") in env.store.active_cids()
    assert cid(a, "mh") not in env.fx.orders and not alerts(env, "crossed")
    assert [m for m in alerts(env, "UNPROTECTED") if SYM in m]


# TP2 after TP1; a target that cannot be placed is alerted

def test_a_tp2_missing_when_tp1_fills_is_placed_after_tp1_and_its_failures_are_alerted(env):
    a = armed()
    env.ex.on_events([a])
    env.x.rejects["t2"] = 'binance {"code":-4016,"msg":"Limit price can\'t be higher than 101.9."}'
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()                                        # SL and TP1 stand, TP2 is refused
    assert [m for m in alerts(env, cid(a, "t2")) if "-4016" in m]
    env.fx.set_mark(SYM, 101.5)                               # TP1 fills: BE
    env.ex.reconcile()
    assert env.trade(a)["status"] == "tp1" and status(env, cid(a, "be")) == "open"
    del env.x.rejects["t2"]
    env.clock.t += 15 * MIN
    env.ex.reconcile()                                        # TP2 goes out after TP1; TP1 never again
    assert terms(env, cid(a, "t2")) == ("sell", "LIMIT", 25.0, 102.0, True, "open")
    assert env.x.sent(cid(a, "t1")) == 1
    env.fx.set_mark(SYM, 102.5)
    env.ex.reconcile()
    t = env.trade(a)
    assert t["status"] == "closed" and t["pnl_usdt"] == pytest.approx(25 * 1.5 + 25 * 2.0)


def test_tp1_is_never_sent_again_after_it_filled(env, monkeypatch):
    a = filled(env)
    env.fx.set_mark(SYM, 101.5)                               # TP1 fills
    env.ex.reconcile()
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", lambda s, c: None if c == cid(a, "t1") else real(s, c))
    env.ex.reconcile()                                        # its lookup comes back empty: still not placed again
    assert env.x.sent(cid(a, "t1")) == 1 and env.x.sent(cid(a, "t2")) == 1


def test_the_targets_are_not_rebuilt_after_tp1_when_the_fill_grows(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()                                        # SL 20, TP1 10, TP2 10
    env.fx.set_mark(SYM, 101.5)                               # TP1 fills; the rest of the entry is cancelled ...
    real_cancel, real_order = env.fx.cancel, env.fx.order

    def cancel(symbol, c):
        if c == cid(a, "e"):
            env.fx.fill(c, 10.0, 100.0)                       # ... once 10 more filled
        real_cancel(symbol, c)
    monkeypatch.setattr(env.fx, "cancel", cancel)
    env.ex.reconcile()
    monkeypatch.setattr(env.fx, "cancel", real_cancel)
    monkeypatch.setattr(env.fx, "order", lambda s, c: None if c == cid(a, "t1") else real_order(s, c))
    env.ex.reconcile()                                        # the fill grew to 30, TP1's lookup comes back empty
    assert env.trade(a)["filled_qty"] == 30.0 and env.fx.position(SYM) == (20.0, 100.0)
    assert cid(a, "t1", 1) not in env.fx.orders and env.x.sent(cid(a, "t1")) == 1
    assert status(env, cid(a, "t2")) == "open" and cid(a, "t2", 1) not in env.fx.orders
    assert [o["cid"] for o in env.store.orders(tid(a), ("t1", "t2"), active_only=True)] == [cid(a, "t1"), cid(a, "t2")]
    assert terms(env, cid(a, "be", 1)) == ("sell", "STOP_MARKET", 20.0, 100.0, True, "open")


# the money-safety branches of reconcile, one scenario each

def test_a_position_against_the_trade_is_alerted_and_not_touched(env):
    a = filled(env)                                           # long 50 @ 100, protected
    env.fx.place_limit(SYM, "sell", 60.0, 100.0, "manual-e")  # by hand: fills at the mark, short 10
    before = {c: (o.status, float(o.qty)) for c, o in env.fx.orders.items()}
    placed = [c for c in env.x.calls if c[0] == "place"]
    env.ex.reconcile()
    assert env.fx.position(SYM)[0] == -10.0 and env.trade(a)["status"] == "open"
    assert {c: (o.status, float(o.qty)) for c, o in env.fx.orders.items()} == before
    assert [c for c in env.x.calls if c[0] == "place"] == placed
    assert [m for m in alerts(env, "against") if SYM in m]


def test_a_flat_position_cancels_the_working_rest_of_the_entry_and_closes(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()                                        # protects 20; the rest of the entry still rests
    env.fx.fill(cid(a, "sl"), 20.0, 98.9)                     # the stop closes the 20
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "canceled"             # it cannot reopen the stopped-out position
    t = env.trade(a)
    assert (t["status"], t["filled_qty"]) == ("closed", 20.0)
    assert t["pnl_usdt"] == pytest.approx(20 * (98.9 - 100.0))


def test_a_fill_that_races_the_cancel_of_the_rest_is_protected_not_closed(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()
    env.fx.fill(cid(a, "sl"), 20.0, 98.9)                     # flat: the rest of the entry is cancelled ...
    real = env.fx.cancel

    def cancel(symbol, c):
        if c == cid(a, "e"):
            env.fx.fill(c, 10.0, 100.0)                       # ... but 10 more fill before the cancel lands
        real(symbol, c)
    monkeypatch.setattr(env.fx, "cancel", cancel)
    env.ex.reconcile()
    assert env.trade(a)["status"] == "open" and env.fx.position(SYM) == (10.0, 100.0)
    monkeypatch.setattr(env.fx, "cancel", real)
    env.ex.reconcile()                                        # the next wake protects the 10
    assert terms(env, cid(a, "sl", 1)) == ("sell", "STOP_MARKET", 10.0, 99.0, True, "open")
    assert env.trade(a)["filled_qty"] == 30.0


def test_the_rest_of_a_partly_filled_entry_is_cancelled_at_the_expiry_backstop(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()
    env.clock.t = a["t"] + 25 * HOUR                          # expiry_h 24 + 1 h after the ARMED's bar
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "canceled"
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 20.0, 99.0, True, "open")
    assert (env.trade(a)["status"], env.trade(a)["filled_qty"]) == ("open", 20.0)


def test_tp1_retires_the_working_rest_of_the_entry(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()                                        # SL 20, TP1 10, TP2 10; the rest of the entry rests
    env.fx.set_mark(SYM, 101.5)                               # TP1 fills
    env.ex.reconcile()
    assert status(env, cid(a, "e")) == "canceled" and env.trade(a)["status"] == "tp1"
    assert terms(env, cid(a, "be")) == ("sell", "STOP_MARKET", 10.0, 100.0, True, "open")


def test_an_event_that_fails_is_returned_and_alerted_and_the_others_go_on(env, monkeypatch):
    a, b = armed(SYM), armed(SYM2)
    real = env.fx.rules

    def rules(symbol):
        if symbol == SYM:
            raise RuntimeError("rules: a bug")
        return real(symbol)
    monkeypatch.setattr(env.fx, "rules", rules)
    assert env.ex.on_events([a, b]) == [a["id"]]
    assert env.trade(a) is None and status(env, cid(b, "e")) == "open"
    assert [m for m in env.out.sent if SYM in m and "RuntimeError" in m and "retried" in m]
    monkeypatch.setattr(env.fx, "rules", real)
    assert env.ex.on_events([a]) == []                        # handed on again: placed
    assert status(env, cid(a, "e")) == "open"


def test_reconcile_protects_trades_while_the_day_start_balance_is_unavailable(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)                               # fills
    env.clock.t = (T0 // DAY + 1) * DAY + 15 * SEC            # a new UTC day: its start balance is read first ...

    def down():
        raise ExchangeError("balance: NetworkError")
    monkeypatch.setattr(env.fx, "balance_usdt", down)
    acts = env.ex.reconcile()                                 # ... and fails: the trade is protected all the same
    assert any("day start balance unavailable" in s for s in acts)
    assert status(env, cid(a, "sl")) == "open"
    assert [m for m in alerts(env, "kill_check failed") if "NetworkError" in m]
    assert env.store.day("2026-11-13") is None


def test_a_failing_sweep_of_one_symbol_does_not_stop_the_others(make, monkeypatch):
    env = make(symbols=(SYM, SYM2))
    o1, o2 = "u2a-0123456789abcdef-e", "u2a-fedcba9876543210-e"
    env.fx.place_limit(SYM, "buy", 1.0, 50.0, o1)
    env.fx.place_limit(SYM2, "buy", 1.0, 50.0, o2)
    real = env.fx.open_orders

    def open_orders(symbol):
        if symbol == SYM:
            raise ExchangeError("open orders BTCUSDT: NetworkError")
        return real(symbol)
    monkeypatch.setattr(env.fx, "open_orders", open_orders)
    acts = env.ex.reconcile()
    assert any(SYM in s and "orphan sweep failed" in s for s in acts)
    assert status(env, o1) == "open" and status(env, o2) == "canceled"


def test_a_sweep_that_raises_is_alerted_and_reconcile_still_returns(make, monkeypatch):
    env = make(symbols=(SYM,))

    def position(symbol):
        raise RuntimeError("position: a bug")
    monkeypatch.setattr(env.fx, "position", position)
    acts = env.ex.reconcile()
    assert any("sweep failed" in s for s in acts)
    assert [m for m in alerts(env, "sweep failed") if "RuntimeError" in m]


def test_an_entry_recorded_but_never_sent_is_dropped_by_its_cancelled(env):
    a = armed()                                               # a crash between the trade's record and its send
    env.store.open_trade(tid(a), SYM, 1, 50.0, 100.0, 99.0, 101.5, 102.0, 100.0, a["t"], env.clock.t)
    env.ex.on_events([cancelled(a)])
    env.ex.reconcile()
    assert cid(a, "e") not in env.fx.orders and ("place", cid(a, "e")) not in env.x.calls
    assert env.trade(a)["status"] == "cancelled"


# --- review fixes, round 2 (2026-11-13) ------------------------------------------------------------------------------

# an entry is sent again only after a definite refusal: one of unknown outcome (or sent fine) is only looked up

def test_an_entry_of_unknown_outcome_is_not_sent_again_and_is_protected_once_it_shows(env):
    a = armed()
    env.fx.set_mark(SYM, 99.5)                                # the long limit at 100 fills as soon as it lands
    env.x.fail_next("e", "queued")                            # 503 "execution status unknown"; lookups: -2013
    env.ex.on_events([a])
    for _ in range(3):                                        # the same wake's reconcile, then 30 s polls
        env.ex.reconcile()
        env.clock.t += 30 * SEC
    assert env.x.sent(cid(a, "e")) == 1 and env.fx.position(SYM) == (0.0, 0.0)   # never 2 x the risk
    assert env.trade(a)["status"] == "resting"
    assert [m for m in alerts(env, "unknown") if cid(a, "e") in m]
    env.x.land(cid(a, "e"))                                   # it shows, and fills
    env.ex.reconcile()
    assert env.fx.position(SYM) == (50.0, 100.0) and env.x.sent(cid(a, "e")) == 1
    assert terms(env, cid(a, "sl")) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")


def test_an_entry_of_unknown_outcome_holds_its_slot_and_is_cancelled_by_id_at_the_backstop(env):
    a = armed()
    env.x.fail_next("e", "queued")
    env.ex.on_events([a])
    env.ex.reconcile()
    b = armed(t=a["t"] + 15 * MIN, limit=99.0, sl=98.0, tp1=100.5, tp2=101.0)
    c, d = armed(SYM2), armed(SYM3)
    env.ex.on_events([b, c, d])                               # it may be working: it keeps its symbol and its slot
    assert env.trade(b)["note"] == "SYMBOL_BUSY" and env.trade(d)["note"] == "MAX_CONCURRENT"
    env.clock.t = a["t"] + 25 * HOUR                          # the backstop: cancelled by id, never sent again
    env.ex.reconcile()
    assert ("cancel", cid(a, "e")) in env.x.calls and env.x.sent(cid(a, "e")) == 1
    assert env.trade(a)["status"] == "cancelled" and cid(a, "e") not in env.x.queued


def test_an_entry_sent_without_error_is_not_sent_again_when_its_lookup_comes_back_empty(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", lambda s, c: None if c == cid(a, "e") else real(s, c))
    for _ in range(3):
        env.clock.t += 30 * SEC
        env.ex.reconcile()
    assert env.x.sent(cid(a, "e")) == 1 and env.trade(a)["status"] == "resting"


def test_a_target_of_unknown_outcome_waits_a_grace_period_before_it_is_sent_again(env):
    a = armed()
    env.ex.on_events([a])
    env.x.fail_next("t2", "lost")                             # a timeout: maybe placed, the lookups do not show it
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()
    env.clock.t += UNKNOWN_GRACE_MS - 1
    env.ex.reconcile()
    assert env.x.sent(cid(a, "t2")) == 1 and cid(a, "t2") not in env.fx.orders
    env.clock.t += 1
    env.ex.reconcile()                                        # still not seen after the grace: sent again
    assert env.x.sent(cid(a, "t2")) == 2 and status(env, cid(a, "t2")) == "open"


# exact target sums; bounded lookups when a trade closes

def test_a_fill_whose_target_split_sums_below_it_in_floats_is_not_rebuilt(env):
    a = armed(limit=100_000.0, sl=97_620.0, tp1=103_000.0, tp2=104_000.0)   # 50 USDT risk / 2 380: 0.021
    env.fx.set_mark(SYM, 100_500.0)
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 0.021, 100_000.0)                # TP1 0.01 + TP2 0.011 = 0.020999... in floats
    env.ex.reconcile()
    placed = [c for c in env.x.calls if c[0] == "place"]
    for _ in range(20):
        env.clock.t += 30 * SEC
        env.ex.reconcile()
    assert [c for c in env.x.calls if c[0] == "place"] == placed
    assert len(env.store.orders(tid(a), ("t1", "t2"))) == 2


def test_the_closing_reconcile_looks_each_order_up_at_most_twice(env):
    a = filled(env)                                           # SL, TP1, TP2
    env.fx.set_mark(SYM, 98.9)                                # the stop fires
    start = len(env.x.calls)
    env.ex.reconcile()
    assert env.trade(a)["status"] == "closed"
    looked = Counter(c for k, c in env.x.calls[start:] if k == "order")
    assert max(looked.values()) <= 2 and looked[cid(a, "sl")] == 1     # a done order is read once


# a position whose stop does not stand for UNPROTECTED_CLOSE_S is closed at market

REFUSED = 'binance {"code":-2019,"msg":"Margin is insufficient."}'


def test_a_position_whose_stop_keeps_failing_is_closed_at_market(env):
    a = armed()
    env.ex.on_events([a])
    env.x.rejects["sl"] = REFUSED                             # refused on every try
    env.fx.set_mark(SYM, 100.0)                               # filled
    start = env.clock.t
    env.ex.reconcile()
    assert env.trade(a)["naked_at"] == start
    env.clock.t = start + UNPROTECTED_CLOSE_S * SEC - 1
    env.ex.reconcile()
    assert cid(a, "mh") not in env.fx.orders and env.fx.position(SYM) == (50.0, 100.0)
    env.clock.t += 1
    env.ex.reconcile()
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")
    assert env.fx.position(SYM) == (0.0, 0.0) and env.trade(a)["status"] == "closed"
    assert [m for m in alerts(env, "closing at market") if SYM in m and "UNPROTECTED" in m]


def test_a_stop_that_stands_again_resets_the_unprotected_clock(env):
    a = armed()
    env.ex.on_events([a])
    env.x.rejects["sl"] = REFUSED
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()
    del env.x.rejects["sl"]
    env.clock.t += 200 * SEC
    env.ex.reconcile()
    assert env.trade(a)["naked_at"] is None and status(env, cid(a, "sl")) == "open"


def test_an_older_stop_that_still_covers_the_position_holds_off_the_market_close(env):
    a = filled(env)
    env.x.rejects["be"] = REFUSED                             # the BE stop never goes ...
    env.fx.set_mark(SYM, 101.5)                               # ... after TP1; the old stop (50 @ 99) covers the 25 left
    for _ in range(25):
        env.ex.reconcile()
        env.clock.t += 30 * SEC
    assert cid(a, "mh") not in env.fx.orders and env.trade(a)["status"] == "tp1"
    assert status(env, cid(a, "sl")) == "open"


# the stop never waits on the targets

def test_a_target_lookup_error_never_holds_up_the_stop_resize(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()
    monkeypatch.setattr(env.fx, "order", failing(env.fx.order, cid(a, "t1"), ExchangeError("order: RequestTimeout")))
    env.fx.fill(cid(a, "e"), 30.0, 100.0)
    env.ex.reconcile()
    assert terms(env, cid(a, "sl", 1)) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")
    assert status(env, cid(a, "sl")) == "canceled"
    assert not [m for m in env.out.sent if f"trade {tid(a)}" in m]


def test_a_stop_step_that_raises_is_alerted_unprotected(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.set_mark(SYM, 100.0)

    def broken(*args):
        raise RuntimeError("stop: a bug")
    monkeypatch.setattr(env.fx, "place_stop_market", broken)
    env.ex.reconcile()
    assert [m for m in alerts(env, "UNPROTECTED") if SYM in m and "RuntimeError" in m]
    assert cid(a, "t1") not in env.fx.orders


def test_an_older_stop_seen_again_resets_the_unprotected_clock(env, monkeypatch):
    a = filled(env)
    env.x.rejects["be"] = REFUSED
    env.fx.set_mark(SYM, 101.5)                               # TP1; the BE stop is refused
    real = env.fx.order
    monkeypatch.setattr(env.fx, "order", failing(real, cid(a, "sl"), ExchangeError("order: NetworkError")))
    env.ex.reconcile()                                        # the old stop cannot be confirmed: the clock runs
    assert env.trade(a)["naked_at"] == env.clock.t
    monkeypatch.setattr(env.fx, "order", real)
    env.clock.t += 30 * SEC
    env.ex.reconcile()                                        # it is seen again and covers the 25 left
    assert env.trade(a)["naked_at"] is None and status(env, cid(a, "sl")) == "open"


def test_a_target_step_that_raises_is_alerted_and_the_stop_stands(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()
    env.fx.fill(cid(a, "e"), 30.0, 100.0)

    def rules(symbol):
        raise RuntimeError("rules: a bug")
    monkeypatch.setattr(env.fx, "rules", rules)
    env.ex.reconcile()                                        # the targets cannot be rebuilt; the bigger stop stands
    assert terms(env, cid(a, "sl", 1)) == ("sell", "STOP_MARKET", 50.0, 99.0, True, "open")
    assert [m for m in alerts(env, "targets failed") if "RuntimeError" in m]


# --- review fixes, round 3 (2026-11-13) ------------------------------------------------------------------------------

def test_a_standing_stop_whose_lookups_fail_is_not_closed_at_market(env, monkeypatch):
    a = filled(env)                                           # SL 50 @ 99 stands
    monkeypatch.setattr(env.fx, "order", failing(env.fx.order, cid(a, "sl"),
                                                 ExchangeError("order: ExchangeNotAvailable 503")))
    for _ in range(2 * UNPROTECTED_CLOSE_S // 30 + 2):        # over 10 min of 30 s polls: the listing shows it open
        env.clock.t += 30 * SEC
        env.ex.reconcile()
    assert cid(a, "mh") not in env.fx.orders and env.fx.position(SYM) == (50.0, 100.0)
    assert status(env, cid(a, "sl")) == "open" and env.trade(a)["status"] == "open"


def test_no_market_close_while_the_open_orders_cannot_be_listed(env, monkeypatch):
    a = armed()
    env.ex.on_events([a])
    env.x.rejects["sl"] = REFUSED
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()                                        # filled, no stop: the clock starts
    real = env.fx.open_orders

    def down(symbol):
        raise ExchangeError("open orders BTCUSDT: NetworkError")
    monkeypatch.setattr(env.fx, "open_orders", down)
    env.clock.t += UNPROTECTED_CLOSE_S * SEC
    env.ex.reconcile()                                        # due, but nothing confirms the stop is missing
    assert cid(a, "mh") not in env.fx.orders
    assert [m for m in alerts(env, "cannot be listed") if SYM in m]
    monkeypatch.setattr(env.fx, "open_orders", real)
    env.clock.t += 30 * SEC
    env.ex.reconcile()                                        # listed: no stop of the trade stands (it was refused)
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")


def test_a_listed_stop_smaller_than_the_position_does_not_hold_off_the_market_close(env):
    a = armed()
    env.ex.on_events([a])
    env.fx.fill(cid(a, "e"), 20.0, 100.0)
    env.ex.reconcile()                                        # SL 20 stands
    env.x.rejects["sl"] = REFUSED                             # the stop for 50 is refused ...
    env.fx.fill(cid(a, "e"), 30.0, 100.0)
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()                                        # ... and the clock starts: 20 of 50 covered
    env.clock.t += UNPROTECTED_CLOSE_S * SEC
    env.ex.reconcile()
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")
    assert env.trade(a)["status"] == "closed"


def test_only_a_stop_of_the_trade_listed_open_holds_off_the_market_close(env):
    a = armed()
    env.ex.on_events([a])
    env.x.rejects["sl"] = REFUSED
    env.fx.set_mark(SYM, 100.0)
    env.ex.reconcile()                                        # filled, its stop refused: the clock starts
    env.fx.place_stop_market(SYM, "sell", 90.0, 50.0, "manual-sl")   # someone else's stop, listed open
    env.clock.t += UNPROTECTED_CLOSE_S * SEC
    env.ex.reconcile()
    assert terms(env, cid(a, "mh")) == ("sell", "MARKET", 50.0, None, True, "closed")


TASK4_SCHEMA = """
CREATE TABLE trades (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, dir INTEGER NOT NULL, status TEXT NOT NULL,
                     entry_cid TEXT, qty REAL, entry REAL, sl REAL, tp1 REAL, tp2 REAL,
                     filled_qty REAL NOT NULL DEFAULT 0, opened_at INTEGER, closed_at INTEGER, pnl_usdt REAL,
                     limit_px REAL NOT NULL, created_at INTEGER NOT NULL, note TEXT);
CREATE TABLE orders (cid TEXT PRIMARY KEY, trade_id TEXT NOT NULL, leg TEXT NOT NULL, side TEXT NOT NULL,
                     qty REAL NOT NULL, price REAL, active INTEGER NOT NULL DEFAULT 1, sent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE days (utc_day TEXT PRIMARY KEY, start_balance REAL NOT NULL, realized REAL NOT NULL DEFAULT 0,
                   halted_at INTEGER);
"""                                                           # the store as Task 4 (afea23b) first wrote it


def test_a_state_file_of_an_older_schema_gets_the_columns_added_since(tmp_path):
    path, a = tmp_path / "exec.sqlite", armed()
    db = sqlite3.connect(path)
    db.executescript(TASK4_SCHEMA)
    db.execute("INSERT INTO trades (id, symbol, dir, status, entry_cid, qty, entry, sl, tp1, tp2, limit_px, "
               "created_at) VALUES (?, ?, 1, 'resting', ?, 50, 100, 99, 101.5, 102, 100, ?)",
               (tid(a), SYM, cid(a, "e"), T0))
    db.execute("INSERT INTO orders (cid, trade_id, leg, side, qty, price, sent) VALUES (?, ?, 'e', 'buy', 50, 100, 1)",
               (cid(a, "e"), tid(a)))
    db.commit()
    db.close()
    store = ExecStore(path)
    t = store.trade(tid(a))
    assert (t["armed_t"], t["flat_at"], t["naked_at"], t["status"]) == (a["t"], None, None, "resting")
    assert store.orders(tid(a))[0]["unknown_at"] is None
    store.set_trade(tid(a), naked_at=1)
    store.set_order(cid(a, "e"), unknown_at=2)
    store.close()
    store = ExecStore(path)                                   # opened again: nothing left to add
    assert (store.trade(tid(a))["naked_at"], store.orders(tid(a))[0]["unknown_at"]) == (1, 2)
    store.close()


def test_a_state_file_missing_a_column_that_cannot_be_filled_in_is_refused(tmp_path):
    path = tmp_path / "exec.sqlite"
    db = sqlite3.connect(path)
    db.executescript(TASK4_SCHEMA.replace(" limit_px REAL NOT NULL,", ""))
    db.close()
    with pytest.raises(RuntimeError, match="limit_px"):
        ExecStore(path)
