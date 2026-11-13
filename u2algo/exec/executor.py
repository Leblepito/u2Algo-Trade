"""Testnet executor (Plan D, Task 4): turns the paper runner's events into Binance USD-M orders and keeps every trade in
step with the exchange, which is the source of truth for fills. State: ``ExecStore`` (``state/exec.sqlite``).

- ``on_events`` takes the paper events the runner hands on, all kinds: every event a wake recorded and, after a
  restart or a failure, the older ones not handed on yet (``u2algo.runner.__main__``). That is at least once, so an
  event can come again: an ARMED is handled once per trade id, and a CANCELLED retires only an entry still active.
  ``ARMED`` → the risk gates, then ``prepare`` (isolated, leverage 5, one-way) and a LIMIT GTC entry at the limit (on
  the tick) for ``size``: 0.5 % of the USDT wallet balance on the entry → stop distance. A skip is recorded with its
  reason: ``STALE`` (the engine's limit no longer rests: the same list holds its CANCELLED, or a FILLED of its symbol
  and direction at its limit on a later bar, as a catch-up wake after a restart or a failed wake does; or it is past
  the expiry backstop), ``KILL_SWITCH``, ``MAX_CONCURRENT`` (2 trades resting or open), ``SYMBOL_BUSY`` (a trade of
  this store, or any position, on the symbol), ``SIZE_TOO_SMALL``, ``EXCHANGE_ERROR`` (alerted). An older ARMED with
  no end in the list still rests on the engine and is placed. ``CANCELLED`` → cancel the entry of exactly its ARMED
  (that ARMED's event id and the same limit); a fill already taken stays and is protected. Other kinds are ignored:
  the exchange, not the engine, says what filled.
- ``reconcile`` (every wake), per trade resting / open / tp1:
  - entry: sent again only after a definite refusal, then read back at once (it may fill on placement). One that was
    sent and not refused (``OutcomeUnknown`` included: it may sit in Binance's queue while lookups answer -2013) is
    never sent again: it reads as working, keeps its slot, is protected if it shows and cancelled by id at the expiry
    backstop if it does not. A fill → protection for the filled qty: STOP_MARKET reduceOnly at the stop, then TP1 /
    TP2 LIMIT reduceOnly (``split_tp``; one TP for a single target, sizes compared exactly). The stop goes first, never
    held up by the targets, and the targets follow only once it stands (one of unknown outcome is sent again only
    after ``UNKNOWN_GRACE_MS``). A larger fill replaces them under new client ids (a new generation, ``ExecStore``),
    the old stop cancelled only once the new one stands. A position with no stop standing for its whole size for
    ``UNPROTECTED_CLOSE_S`` (an older stop that still covers it holds the clock off) is closed at market, alerted.
  - an entry with a fill is never sent again. A lookup of it that comes back empty, or below the stored fill (Binance
    never lowers a fill), keeps the stored fill while the position confirms the trade's direction; otherwise nothing
    is touched and it is alerted, retried on the next wake. A booking never counts less than the stored fill either.
  - TP1 filled → the rest of the entry is cancelled and, with ``move_sl_to_be``, a STOP_MARKET reduceOnly at the entry
    replaces the stop (placed before the old one is cancelled). A TP2 the exchange does not have is still sent after
    TP1; TP1 never again. A target that is not placed is alerted.
  - a stop the price already crossed (``StopWouldTrigger``: Binance -2021 "would immediately trigger", by its code) and
    max hold (``max_hold_h`` after the executor first saw the fill) → MARKET reduceOnly close (leg ``mh``), sent before
    the children are cancelled. A failed lookup of a standing stop is alerted ``UNPROTECTED`` and the stop is kept.
  - flat after a fill → every child cancelled, the record closed with its realized PnL: the exit fills against the
    entry's average, no fees. A flat read the trade's own exit fills do not explain (a close by hand, a liquidation,
    or a position read that lags a fill or comes back empty) cancels nothing and is alerted; the trade is booked only
    if the position still reads flat ``FLAT_CONFIRM_MS`` later, with the unexplained quantity valued at the last stop,
    and alerted again. A position that reads again in between clears it (alerted).
  - an entry that is done with nothing filled → ``cancelled``. An entry still working ``expiry_h`` + 1 h after its
    ARMED's bar is cancelled, and one that never landed is not sent again from then on: a backstop for a CANCELLED that
    never came (the engine's limit lives ``expiry_h`` + two entry bars, at most 30 min on ``ENTRY_TFS``).
  - kill switch: once the trades closed this UTC day have lost 2 % of the day's start balance (the wallet balance at its
    first wake), no new entries until 00:00 UTC and the working entries are cancelled; open positions keep their
    stops; one alert.
  - orphan sweep: every open ``u2a-`` order of a known symbol (the store's, plus ``symbols``) that is not an active
    order of this store is cancelled, except a stop that still protects a position no trade of this store holds (a
    lost state file): that one is kept and alerted. Such a position with no ``u2a-`` stop is alerted ``UNPROTECTED``
    on every wake.
  It returns the actions taken, as text for the log. It is safe to call often (Task 5: right after ``on_events`` and
  on a sub-bar poll): with nothing to do it only looks things up.
- Failures: an event or a trade that fails is logged, alerted and retried on the next wake; it never stops the others.
  ``on_events`` returns the ids of the events that failed, and the runner hands them on again (an ``ExchangeError``
  while an ARMED is checked is not a failure: that ARMED is skipped for good, ``EXCHANGE_ERROR``).
  A stop that cannot be placed is alerted (``UNPROTECTED``) on every wake until it stands. An order the executor sent
  before is looked up before it is sent again (``Exchange``: a client id names one order, and a reduce-only order that
  is done would be placed twice).
- Alerts go to ``notifier.send`` (``[u2Algo testnet <recipe>] ...``); a failing notifier is only logged. The returned
  actions include the alerts, so the caller logs them and need not send them again.
- A recipe with lifecycle exits these orders do not follow (``be_at_r``, ``close_at_utc_h``, ``runner_trail_swing``,
  ``be_long_at_r``) or
  with ``entry.retest`` (its fill waits for a rejection close) is refused.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from fractions import Fraction
from typing import Callable, Iterable, Optional

from u2algo.exec.exchange import CID_PREFIX, Exchange, ExchangeError, OutcomeUnknown, StopWouldTrigger, is_stop_id
from u2algo.exec.sizing import round_price, size, split_tp
from u2algo.exec.store import ExecStore
from u2algo.parts.tp import fill_targets
from u2algo.recipe import Recipe
from u2algo.runner.state import event_id

log = logging.getLogger("u2algo.exec")
HOUR_MS, DAY_MS = 3_600_000, 86_400_000
RISK_FRAC = 0.005                   # of the USDT wallet balance, per trade
MAX_CONCURRENT = 2                  # trades resting or open
DAILY_LOSS_FRAC = 0.02              # of the UTC day's start balance
EXPIRY_SLACK_MS = HOUR_MS           # the entry backstop: this long after lifecycle.expiry_h from the ARMED's bar
FLAT_CONFIRM_MS = 30_000            # a flat read the trade's exits do not explain is booked on one this long after it
UNKNOWN_GRACE_MS = 60_000           # a target whose send outcome is unknown is not sent again before this
UNPROTECTED_CLOSE_S = 300           # a position with no standing stop this long is closed at market
ACTIVE = ("resting", "open", "tp1")
UNSUPPORTED = ("be_at_r", "close_at_utc_h", "runner_trail_swing", "be_long_at_r")
NO_ORDER = {"status": "canceled", "filled": 0.0, "avg": 0.0}
WORKING = {"status": "open", "filled": 0.0, "avg": 0.0}       # just sent, or an entry that may be on the exchange
SIDE = {1: "LONG", -1: "SHORT"}
TAG = "[u2Algo testnet {}]"         # the alerts' prefix, with the recipe name (the runner's too)


def _exact(q: float) -> Fraction:
    """``q`` as the decimal it stands for: float sums of step multiples can land 1 ulp off (0.01 + 0.011 < 0.021)."""
    return Fraction(repr(float(q)))


def _exit_side(d: int) -> str:
    return "sell" if d == 1 else "buy"


def _log(acts: list[str]) -> None:
    for a in acts:
        (log.warning if a.startswith("ALERT ") else log.info)("exec: %s", a)


def _ended(a: dict, events: list[dict]) -> bool:
    """Whether ``events`` (one wake) also hold the engine's end of ARMED ``a``: its CANCELLED (``armed_t``, ``limit``)
    or a FILLED of its symbol and direction at its limit on a later bar. A FILLED names no ARMED, so it ends every
    earlier ARMED at that limit (at worst a live one is skipped)."""
    sym, d, t, px = a["symbol"], int(a["dir"]), int(a["t"]), a["limit"]
    return any(e.get("symbol") == sym and int(e.get("dir", 0)) == d and (
        (e.get("kind") == "CANCELLED" and int(e["armed_t"]) == t and e["limit"] == px) or
        (e.get("kind") == "FILLED" and int(e["t"]) > t and e["entry"] == px)) for e in events)


class Executor:
    def __init__(self, exchange: Exchange, store: ExecStore, recipe: Recipe, notifier, now_ms: Callable[[], int], *,
                 symbols: Iterable[str] = ()):
        bad = [k for k in UNSUPPORTED if getattr(recipe.lifecycle, k) is not None]
        if bad:
            raise ValueError(f"recipe {recipe.name!r} sets lifecycle {', '.join(bad)}: an exit the executor's orders "
                             f"do not follow; refusing to trade it")
        if recipe.entry.retest:
            raise ValueError(f"recipe {recipe.name!r} sets entry.retest: its fill waits for a rejection close, which a "
                             "resting exchange limit does not; refusing to trade it")
        self.x, self.store, self.recipe, self.notifier, self.now_ms = exchange, store, recipe, notifier, now_ms
        self.symbols = tuple(symbols)
        self.tag = TAG.format(recipe.name)

    # --- events ------------------------------------------------------------------------------------------------------

    def on_events(self, events: list[dict]) -> list[str]:
        """Handle ``events`` in order; the ids of those that failed (alerted; the caller hands them on again)."""
        failed = []
        for ev in events:
            kind = ev.get("kind")
            try:
                acts = (self._armed(ev, events) if kind == "ARMED" else self._cancelled(ev) if kind == "CANCELLED"
                        else [])
            except Exception as e:  # noqa: BLE001 — one event must not stop the others; alerted, handed on again
                log.exception("exec: event %s failed", ev.get("id"))
                failed.append(ev.get("id"))
                acts = [self._alert(f"{ev.get('symbol')} {kind} {ev.get('id')}: {type(e).__name__}: {e}; retried on "
                                    f"the next wake")]
            _log(acts)
        return failed

    def _armed(self, ev: dict, events: list[dict]) -> list[str]:
        sym, d, at = ev["symbol"], int(ev["dir"]), int(ev["t"])
        tid = event_id(sym, "ARMED", at, d)
        if self.store.trade(tid) is not None:
            return [f"{sym}: ARMED {tid} already handled"]
        now, what = self.now_ms(), f"{sym} {SIDE[d]} ARMED limit {ev['limit']}"
        stale = ("its engine FILLED / CANCELLED is in the same wake" if _ended(ev, events) else
                 "past the expiry backstop" if now >= self._deadline(at) else None)
        if stale:
            self.store.skip(tid, sym, d, ev["limit"], at, now, "STALE")
            return [f"{what} skipped (STALE: {stale})"]
        try:
            acts = self._kill_check()
            reason = self._gate(sym)
            if reason is None:
                qty, entry, stop, tp1, tp2 = self._plan(sym, d, ev)
                reason = None if qty > 0 else "SIZE_TOO_SMALL"
            if reason is None:
                self.x.prepare(sym)
        except ExchangeError as e:
            self.store.skip(tid, sym, d, ev["limit"], at, now, "EXCHANGE_ERROR")
            return [self._alert(f"{what} skipped (EXCHANGE_ERROR): {e}")]
        if reason is not None:
            self.store.skip(tid, sym, d, ev["limit"], at, now, reason)
            return acts + [f"{what} skipped ({reason})"]
        o = self.store.open_trade(tid, sym, d, qty, entry, stop, tp1, tp2, ev["limit"], at, now)
        acts.append(f"{what}: entry {o['cid']} LIMIT {qty} @ {entry} (SL {stop}, TP1 {tp1}, TP2 {tp2})")
        try:
            self._send(sym, o)
        except OutcomeUnknown as e:
            acts.append(self._alert(f"{sym}: entry {o['cid']} outcome unknown ({e}); looked up, never sent again: "
                                    f"protected if it shows, cancelled by id at the expiry backstop if it does not"))
        except ExchangeError as e:
            acts.append(f"{sym}: entry {o['cid']} refused; sent again on the next wake: {e}")
        return acts

    def _gate(self, sym: str) -> Optional[str]:
        if self._day()["halted_at"] is not None:
            return "KILL_SWITCH"
        active = self.store.trades(ACTIVE)
        if len(active) >= MAX_CONCURRENT:
            return "MAX_CONCURRENT"
        if any(t["symbol"] == sym for t in active) or self.x.position(sym)[0] != 0:
            return "SYMBOL_BUSY"
        return None

    def _plan(self, sym: str, d: int, ev: dict) -> tuple:
        """(qty, entry, stop, tp1, tp2) on the tick, qty 0.0 = too small; TP1 / TP2 as the engine sets them on fill."""
        rules = self.x.rules(sym)
        tp1, tp2 = fill_targets(self.recipe.lifecycle.tp1_at_r, d, ev["limit"], ev["sl"], ev["tp1"],
                                math.nan if ev["tp2"] is None else ev["tp2"])
        entry, stop = round_price(ev["limit"], rules.tick), round_price(ev["sl"], rules.tick)
        qty = size(self.x.balance_usdt(), entry, stop, rules, RISK_FRAC)
        return qty, entry, stop, round_price(tp1, rules.tick), None if math.isnan(tp2) else round_price(tp2, rules.tick)

    def _deadline(self, armed_t: int) -> float:
        """The entry backstop of the ARMED of bar ``armed_t``: from then on its entry is not sent and, still working,
        is cancelled."""
        return armed_t + self.recipe.lifecycle.expiry_h * HOUR_MS + EXPIRY_SLACK_MS

    def _cancelled(self, ev: dict) -> list[str]:
        sym = ev["symbol"]
        t = self.store.trade(event_id(sym, "ARMED", int(ev["armed_t"]), int(ev["dir"])))
        if t is None or t["limit_px"] != ev["limit"]:
            return []                                       # its ARMED is not a trade of this store
        return [self._retire(sym, o, f"CANCELLED {ev['reason']}")
                for o in self.store.orders(t["id"], ("e",), active_only=True)]

    # --- reconcile ---------------------------------------------------------------------------------------------------

    def reconcile(self) -> list[str]:
        acts: list[str] = []
        try:
            self._day()                                     # the start balance, before this wake closes anything
        except ExchangeError as e:
            acts.append(f"day start balance unavailable, retried on the next wake: {e}")
        for t in self.store.trades(ACTIVE):
            try:
                acts += self._trade(t)
            except Exception as e:  # noqa: BLE001 — one trade must not stop the others; alerted, retried next wake
                log.exception("exec: trade %s failed", t["id"])
                acts.append(self._alert(f"{t['symbol']} trade {t['id']}: {type(e).__name__}: {e}; retried on the "
                                        f"next wake"))
        for step in (self._kill_check, self._sweep):
            try:
                acts += step()
            except Exception as e:  # noqa: BLE001 — logged and alerted, retried next wake
                log.exception("exec: %s failed", step.__name__)
                acts.append(self._alert(f"{step.__name__.strip('_')} failed: {type(e).__name__}: {e}"))
        _log(acts)
        return acts

    def _trade(self, t: dict) -> list[str]:
        sym, d, now, lc = t["symbol"], t["dir"], self.now_ms(), self.recipe.lifecycle
        e_row = self.store.orders(t["id"], ("e",))[0]
        expired, acts = now >= self._deadline(t["armed_t"]), []
        if e_row["active"] and not expired and not t["filled_qty"]:
            e = self._ensure(sym, e_row, read_back=True)
        else:                                   # not wanted, past the backstop, or it filled: looked up, never sent
            e = self.x.order(sym, e_row["cid"]) if e_row["sent"] else None
            if t["filled_qty"] and (e is None or e["filled"] < t["filled_qty"]):
                e, acts = self._lost_entry(t, e_row, e)
                if e is None:
                    return acts
            if e is None and e_row["sent"] and e_row["active"]:     # past the backstop and not seen: it may still
                acts.append(self._retire(sym, e_row, "expiry backstop, by id"))   # be queued, so cancel it by id
            e = e or NO_ORDER
        working, filled = e["status"] == "open", e["filled"]
        if not working and e_row["active"]:
            self.store.set_order(e_row["cid"], active=0)
            e_row["active"] = 0
        if filled > t["filled_qty"]:
            t = self._filled(t, filled, now)
            acts.append(f"{sym} {SIDE[d]}: entry filled {filled} of {t['qty']} @ {e['avg']}")
        if filled == 0:
            if not working:
                self.store.set_trade(t["id"], status="cancelled", closed_at=now)
                return acts + [f"{sym} {SIDE[d]}: entry {e_row['cid']} done unfilled, trade cancelled"]
            return acts + ([self._retire(sym, e_row, "expiry backstop")] if expired and e_row["active"] else [])
        pos = self.x.position(sym)[0]
        if pos * d < 0:
            return acts + [self._alert(f"{sym}: position {pos} is against trade {t['id']} ({SIDE[d]}); not touched, "
                                       f"check it by hand")]
        if pos == 0:
            if working and e_row["active"]:
                acts.append(self._retire(sym, e_row, "flat"))
                if (self.x.order(sym, e_row["cid"]) or NO_ORDER)["filled"] > filled:
                    return acts                             # it filled more meanwhile: protected on the next wake
            return acts + self._close(t)
        if t["flat_at"] is not None:                        # an earlier flat read was wrong (it lagged or failed)
            self.store.set_trade(t["id"], flat_at=None)
            acts.append(self._alert(f"{sym}: position {pos} reads again after a flat read; trade {t['id']} goes on, "
                                    f"its protection kept"))
        if working and e_row["active"] and expired:
            acts.append(self._retire(sym, e_row, "expiry backstop"))
        if now >= t["opened_at"] + lc.max_hold_h * HOUR_MS:
            return acts + self._market_close(t, "max hold")
        return acts + self._protect(t, pos, filled, e_row if working and e_row["active"] else None)

    def _lost_entry(self, t: dict, e_row: dict, e: Optional[dict]) -> tuple[Optional[dict], list[str]]:
        """The entry's lookup came back empty, or with less than the fill it reported before (Binance never lowers a
        fill): the stored fill stands while the position confirms it (the entry state to go on with); otherwise
        nothing is touched and it is alerted (``None``)."""
        sym, d = t["symbol"], t["dir"]
        pos = self.x.position(sym)[0]
        what = (f"{sym}: entry {e_row['cid']} looked up with {'nothing' if e is None else e['filled']}, below its "
                f"fill {t['filled_qty']}")
        if pos * d <= 0:
            return None, [self._alert(f"{what}; position {pos} does not confirm trade {t['id']} ({SIDE[d]}): nothing "
                                      f"touched, retried on the next wake")]
        state = {"status": "open" if e_row["active"] else "closed", "filled": t["filled_qty"], "avg": t["entry"]}
        return state, [f"{what}; position {pos} confirms it: the stored fill stands"]

    def _filled(self, t: dict, filled: float, now: int) -> dict:
        fields = {"filled_qty": filled}
        if t["opened_at"] is None:
            fields["opened_at"] = now
        if t["status"] == "resting":
            fields["status"] = "open"
        self.store.set_trade(t["id"], **fields)
        return {**t, **fields}

    def _protect(self, t: dict, pos: float, filled: float, working_entry: Optional[dict]) -> list[str]:
        """The stop for the whole position first, never held up by the targets (a failed target lookup only defers
        TP1 / BE and the targets to the next wake); the targets only once it stands; TP1 filled → BE. No stop standing
        for ``UNPROTECTED_CLOSE_S`` → closed at market (``_unprotected``)."""
        sym, acts = t["symbol"], []
        tps = self.store.orders(t["id"], ("t1", "t2"), active_only=True)
        try:
            states = {o["cid"]: self.x.order(sym, o["cid"]) if o["sent"] else None for o in tps}
        except ExchangeError as e:
            states = None
            acts.append(self._alert(f"{sym}: targets not looked up, retried on the next wake: {e}"))
        if states is not None and t["status"] != "tp1" and any(
                o["leg"] == "t1" and (states[o["cid"]] or NO_ORDER)["status"] == "closed" for o in tps):
            self.store.set_trade(t["id"], status="tp1")
            t = {**t, "status": "tp1"}
            acts.append(f"{sym} {SIDE[t['dir']]}: TP1 {t['tp1']} filled")
            if working_entry is not None:
                acts.append(self._retire(sym, working_entry, "TP1 filled"))
        be = t["status"] == "tp1" and self.recipe.lifecycle.move_sl_to_be
        try:
            stop_acts, stands = self._stop(t, abs(pos), "be" if be else "sl", t["entry"] if be else t["sl"])
        except Exception as e:  # noqa: BLE001 — alerted as unprotected; the clock below runs; retried next wake
            log.exception("exec: trade %s: the stop step failed", t["id"])
            stop_acts, stands = [self._alert(f"{sym} UNPROTECTED: the stop step failed: {type(e).__name__}: {e}; "
                                             f"retried on the next wake")], False
        acts += stop_acts
        if not stands:
            return acts + self._unprotected(t, abs(pos))
        if t["naked_at"] is not None:
            self.store.set_trade(t["id"], naked_at=None)
        if states is not None:
            try:
                acts += self._targets(t, filled, tps, states)
            except Exception as e:  # noqa: BLE001 — the targets never hold up the stop; alerted, retried next wake
                log.exception("exec: trade %s: the targets failed", t["id"])
                acts.append(self._alert(f"{sym}: targets failed: {type(e).__name__}: {e}; retried on the next wake"))
        return acts

    def _unprotected(self, t: dict, qty: float) -> list[str]:
        """No stop for the whole position stands. Unless an older stop of the trade still covers ``qty``, the clock
        runs from the first such wake (``naked_at``). ``UNPROTECTED_CLOSE_S`` on, the open orders are listed first (a
        stop's own lookups can fail while it stands): an active stop of the trade listed open for ``qty`` restarts the
        clock, a listing that fails defers the close (alerted). Otherwise the position is closed at market (a new
        ``mh`` order), alerted, and the record closed once flat. A stop that was refused or never sent is never
        listed, so it still ends in the close."""
        t = self.store.trade(t["id"])
        if t["status"] not in ACTIVE:                       # closed meanwhile (a stop already crossed)
            return []
        sym, now = t["symbol"], self.now_ms()
        if self._covered(t, qty):
            if t["naked_at"] is not None:
                self.store.set_trade(t["id"], naked_at=None)
            return []
        if t["naked_at"] is None:
            self.store.set_trade(t["id"], naked_at=now)
            return []
        if now < t["naked_at"] + UNPROTECTED_CLOSE_S * 1000:
            return []
        try:
            listed = self.x.open_orders(sym)
        except ExchangeError as e:
            return [self._alert(f"{sym} UNPROTECTED for {UNPROTECTED_CLOSE_S} s, but its open orders cannot be listed "
                                f"to confirm it: not closed this wake: {e}")]
        stops = {o["cid"] for o in self.store.orders(t["id"], ("sl", "be"), active_only=True)}
        if any(o["client_id"] in stops and o["qty"] >= qty for o in listed):
            self.store.set_trade(t["id"], naked_at=None)
            return [f"{sym}: its stop is listed open though its lookups fail; not closed, the clock restarts"]
        return ([self._alert(f"{sym} UNPROTECTED: no stop has stood for {UNPROTECTED_CLOSE_S} s; closing at market")]
                + self._market_close(t, "no standing stop"))

    def _covered(self, t: dict, qty: float) -> bool:
        """Whether an active stop of the trade is confirmed open for at least ``qty``. A lookup that fails confirms
        nothing (the stop step has alerted it)."""
        for o in self.store.orders(t["id"], ("sl", "be"), active_only=True):
            if not (o["sent"] and o["qty"] >= qty):
                continue
            try:
                if (self.x.order(t["symbol"], o["cid"]) or NO_ORDER)["status"] == "open":
                    return True
            except ExchangeError:
                continue
        return False

    def _stop(self, t: dict, qty: float, leg: str, px: float) -> tuple[list[str], bool]:
        """Make an open stop of ``leg`` at ``px`` for at least ``qty`` stand, then cancel the older stops; (actions,
        whether it stands)."""
        sym = t["symbol"]
        stops = self.store.orders(t["id"], ("sl", "be"), active_only=True)
        cur = stops[-1] if stops else None
        if cur is not None and cur["leg"] == leg and cur["qty"] >= qty:
            try:
                if self._ensure(sym, cur)["status"] == "open":
                    return [self._retire(sym, o, "replaced") for o in stops[:-1]], True
            except ExchangeError as e:
                return self._stop_failed(t, cur, e), False
        new = self.store.add_order(t["id"], leg, _exit_side(t["dir"]), qty, px)   # none yet, replaced, or done
        try:
            self._send(sym, new)
        except ExchangeError as e:
            return self._stop_failed(t, new, e), False
        acts = [f"{sym}: stop {new['cid']} STOP_MARKET reduceOnly {qty} @ {px}"]
        return acts + [self._retire(sym, o, "replaced") for o in stops], True

    def _stop_failed(self, t: dict, o: dict, err: ExchangeError) -> list[str]:
        sym = t["symbol"]
        if isinstance(err, StopWouldTrigger):               # a placement refused as crossed, never a failed lookup
            acts = [self._alert(f"{sym}: stop {o['price']} already crossed ({err}); closing at market")]
            self.store.set_order(o["cid"], active=0)
            return acts + self._market_close(t, "stop crossed")
        return [self._alert(f"{sym} UNPROTECTED: stop {o['cid']} ({o['qty']} @ {o['price']}) not placed: {err}; "
                            f"retried on the next wake")]

    def _targets(self, t: dict, filled: float, tps: list[dict], states: dict) -> list[str]:
        """TP1 / TP2 for the filled qty; rebuilt under new ids while the fill grows and no target has filled. After TP1
        only a TP2 the exchange does not have is sent (again), never TP1. A target not placed is alerted. One whose
        send's outcome is unknown gets ``UNKNOWN_GRACE_MS`` to show before it goes out again: a second TP limit could
        only close early (reduce-only never opens or flips), but the runner would be gone. Sizes compare exactly."""
        sym, acts, after_tp1 = t["symbol"], [], t["status"] == "tp1"
        if not after_tp1 and _exact(filled) > sum(_exact(o["qty"]) for o in tps) and not any(
                (s or NO_ORDER)["filled"] for s in states.values()):
            acts += [self._retire(sym, o, "resized") for o in tps]
            q1, q2 = split_tp(filled, self.recipe.lifecycle.tp1_close_pct, self.x.rules(sym), t["tp2"] is None)
            side = _exit_side(t["dir"])
            tps = [self.store.add_order(t["id"], "t1", side, q1, t["tp1"])]
            if q2 > 0:
                tps.append(self.store.add_order(t["id"], "t2", side, q2, t["tp2"]))
            states = {}
        for o in tps:
            if states.get(o["cid"]) is not None or (after_tp1 and o["leg"] == "t1"):
                continue                                    # on the exchange (looked up this wake), or TP1 is done
            if o["sent"] and o["unknown_at"] is not None and self.now_ms() < o["unknown_at"] + UNKNOWN_GRACE_MS:
                continue                                    # may still show up
            try:
                self._send(sym, o)
                acts.append(f"{sym}: target {o['cid']} LIMIT reduceOnly {o['qty']} @ {o['price']}")
            except ExchangeError as e:
                acts.append(self._alert(f"{sym}: target {o['cid']} ({o['qty']} @ {o['price']}) not confirmed; looked "
                                        f"up and retried on the next wake: {e}"))
        return acts

    def _market_close(self, t: dict, why: str) -> list[str]:
        """MARKET reduceOnly close of the whole position (leg ``mh``), then the record when flat."""
        sym, acts = t["symbol"], []
        pos = self.x.position(sym)[0]
        rows = self.store.orders(t["id"], ("mh",), active_only=True)
        if pos != 0 and (not rows or self._ensure(sym, rows[-1])["status"] != "open"):
            o = self.store.add_order(t["id"], "mh", _exit_side(t["dir"]), abs(pos), None)
            self._send(sym, o)
            acts.append(f"{sym} {SIDE[t['dir']]}: {why}: {o['cid']} MARKET reduceOnly {abs(pos)}")
        if self.x.position(sym)[0] == 0:
            acts += self._close(t)
        return acts

    def _close(self, t: dict) -> list[str]:
        """Flat: cancel every child, then book the realized PnL of the exit fills (no fees). A flat read that the
        trade's own exit fills do not explain (a close by hand or a liquidation, or a read that lags a fill or comes
        back empty) cancels nothing and is alerted; it is booked, and alerted again, only if the position still reads
        flat ``FLAT_CONFIRM_MS`` after that first read."""
        sym, d, now = t["symbol"], t["dir"], self.now_ms()
        rows = self.store.orders(t["id"])
        state = self._states(sym, rows)
        unexplained = self._fills(t, rows, state)[3]
        if unexplained and t["flat_at"] is None:
            self.store.set_trade(t["id"], flat_at=now)
            return [self._alert(f"{sym} {SIDE[d]}: the position reads flat, but the trade's orders did not close "
                                f"{unexplained} of its fill; nothing cancelled, booked only if it still reads flat "
                                f"{FLAT_CONFIRM_MS // 1000} s from now")]
        if unexplained and now < t["flat_at"] + FLAT_CONFIRM_MS:
            return [f"{sym}: still reads flat; booked if it does {FLAT_CONFIRM_MS // 1000} s after the first flat read"]
        acts = [self._retire(sym, o, "trade closed") for o in rows if o["active"]]
        state.update(self._states(sym, [o for o in rows if state[o["cid"]]["status"] == "open"]))  # only these could
        filled, avg, pnl, rest = self._fills(t, rows, state)     # fill since; after the cancels nothing fills any more
        note = None
        if rest:                                            # left by an order that is not the trade's: at the stop
            stop = ([o["price"] for o in rows if o["leg"] in ("sl", "be")] or [t["sl"]])[-1]
            pnl += d * rest * (stop - avg)
            note = f"{rest} closed outside the trade's orders, valued at the stop {stop}"
        self.store.set_trade(t["id"], status="closed", closed_at=now, pnl_usdt=pnl, filled_qty=filled, note=note)
        done = f"{sym} {SIDE[d]}: trade closed, {filled} @ {avg}, pnl {pnl:+.2f} USDT"
        return acts + [self._alert(f"{done} ({note}); its stop and targets are cancelled, check the account") if note
                       else done]

    def _states(self, sym: str, rows: list[dict]) -> dict:
        """Each order's state as the exchange reports it (``NO_ORDER``: never sent, or unknown to it)."""
        return {o["cid"]: (self.x.order(sym, o["cid"]) if o["sent"] else None) or NO_ORDER for o in rows}

    def _fills(self, t: dict, rows: list[dict], state: dict) -> tuple[float, float, float, float]:
        """The trade's fills from the orders' ``state``: (entry filled, entry average, the exit fills' PnL against it,
        the filled qty no exit order accounts for or 0.0)."""
        d = t["dir"]
        entry = state[t["entry_cid"]]
        filled, avg = max(entry["filled"], t["filled_qty"]), entry["avg"] or t["entry"]   # a lookup never lowers it
        exits = [state[o["cid"]] for o in rows if o["leg"] != "e"]
        pnl = d * sum(s["filled"] * (s["avg"] - avg) for s in exits if s["filled"])
        rest = filled - sum(s["filled"] for s in exits)
        return filled, avg, pnl, rest if rest > filled * 1e-9 else 0.0

    # --- orders ------------------------------------------------------------------------------------------------------

    def _send(self, sym: str, o: dict) -> None:
        """Send order ``o``, marked sent first: a request that fails may still land. A definite refusal marks it unsent
        again (nothing to look up or cancel, and it may be sent again); an outcome the exchange left unknown is
        recorded (``unknown_at``)."""
        self.store.set_order(o["cid"], sent=1)
        o["sent"] = 1
        leg, cid = o["leg"], o["cid"]
        try:
            if leg in ("sl", "be"):
                self.x.place_stop_market(sym, o["side"], o["price"], o["qty"], cid)
            elif leg == "mh":
                self.x.place_market_reduce(sym, o["side"], o["qty"], cid)
            else:
                self.x.place_limit(sym, o["side"], o["qty"], o["price"], cid, reduce_only=leg != "e")
        except OutcomeUnknown:
            o["unknown_at"] = self.now_ms()
            self.store.set_order(cid, unknown_at=o["unknown_at"])
            raise
        except ExchangeError:
            o["sent"] = 0
            self.store.set_order(cid, sent=0)
            raise

    def _ensure(self, sym: str, o: dict, read_back: bool = False) -> dict:
        """Order ``o``'s state, sending it when the exchange does not have it: an order sent before is looked up first
        and sent again only when the exchange does not know it. Except the entry: once sent and not refused, it may be
        on the exchange whatever its lookup says (a send of unknown outcome can sit in Binance's queue, and Binance
        takes a filled entry's id again), so it reads as working and is never sent twice. Just sent: reported open with
        nothing filled, or with ``read_back`` as the exchange reports it right after (a limit the price already crossed
        fills on placement)."""
        if o["sent"]:
            st = self.x.order(sym, o["cid"])
            if st is not None:
                return st
            if o["leg"] == "e":
                return WORKING
        self._send(sym, o)
        return (self.x.order(sym, o["cid"]) if read_back else None) or WORKING

    def _retire(self, sym: str, o: dict, why: str) -> str:
        """Stop wanting order ``o`` and cancel it; a cancel that fails is retried by the orphan sweep."""
        self.store.set_order(o["cid"], active=0)
        o["active"] = 0
        if not o["sent"]:
            return f"{sym}: {o['cid']} dropped before it was sent ({why})"
        try:
            self.x.cancel(sym, o["cid"])
        except ExchangeError as e:
            return f"{sym}: {o['cid']} cancel failed ({why}); the orphan sweep retries it: {e}"
        return f"{sym}: {o['cid']} cancelled ({why})"

    def _sweep(self) -> list[str]:
        acts, tracked = [], self.store.active_cids()
        held = {t["symbol"] for t in self.store.trades(ACTIVE)}
        for sym in sorted(set(self.symbols) | self.store.symbols()):
            try:
                pos, kept = (0.0 if sym in held else self.x.position(sym)[0]), False   # held: the trade guards it
                for o in self.x.open_orders(sym):
                    c = o.get("client_id") or ""
                    if not c.startswith(CID_PREFIX) or c in tracked:
                        continue
                    if is_stop_id(c) and pos != 0:
                        kept = True
                        acts.append(self._alert(f"{sym}: untracked position protected by stop {c} @ {o['price']} "
                                                f"(not in this state file); stop kept, manage the position by hand"))
                        continue
                    self.x.cancel(sym, c)
                    acts.append(f"{sym}: orphan {c} cancelled")
                if pos != 0 and not kept:
                    acts.append(self._alert(f"{sym} UNPROTECTED: position {pos} is held by no trade of this store and "
                                            f"has no u2a- stop; protect or close it by hand"))
            except ExchangeError as e:
                acts.append(f"{sym}: orphan sweep failed, retried on the next wake: {e}")
        return acts

    # --- the UTC day and the kill switch -----------------------------------------------------------------------------

    def _today(self) -> tuple[str, int]:
        start = self.now_ms() // DAY_MS * DAY_MS
        return datetime.fromtimestamp(start / 1000, tz=timezone.utc).strftime("%Y-%m-%d"), start

    def _day(self) -> dict:
        """Today's row, started with the wallet balance at the day's first wake (``ExchangeError`` without it)."""
        key = self._today()[0]
        return self.store.day(key) or self.store.start_day(key, self.x.balance_usdt())

    def _kill_check(self) -> list[str]:
        """Sum today's realized PnL; at -2 % of the start balance halt new entries for the day (once, alerted) and
        cancel the working entries."""
        (key, start), day = self._today(), self._day()
        realized = self.store.realized(start, start + DAY_MS)
        self.store.set_day(key, realized=realized)
        if day["halted_at"] is not None or realized > -DAILY_LOSS_FRAC * day["start_balance"]:
            return []
        self.store.set_day(key, halted_at=self.now_ms())
        acts = [self._alert(f"KILL SWITCH: realized {realized:+.2f} USDT today, at or below "
                            f"-{DAILY_LOSS_FRAC * 100:g} % of the day's start balance {day['start_balance']:.2f}: "
                            f"no new entries until 00:00 UTC; open positions keep their stops")]
        for t in self.store.trades(ACTIVE):
            acts += [self._retire(t["symbol"], o, "kill switch")
                     for o in self.store.orders(t["id"], ("e",), active_only=True)]
        return acts

    def _alert(self, text: str) -> str:
        """Send ``text`` to the notifier; the action ``ALERT text`` (logged by the caller, as a warning)."""
        msg = f"{self.tag} {text}"
        try:
            self.notifier.send(msg)
        except Exception as e:  # noqa: BLE001 — the store is the record; a lost alert is only logged
            log.warning("exec: alert not sent: %s: %s", type(e).__name__, e)
        return f"ALERT {text}"
