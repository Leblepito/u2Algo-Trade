"""``python -m u2algo.runner --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--once] [--exec {off,testnet}]``: the paper
runner, optionally with the testnet executor.

Wakes at start, then at each entry-TF close + 15 s (UTC-aligned); each wake is one ``paper.step`` over the symbols
(default: the 10 research coins) on live closed klines (``u2algo.data.klines.load``: cached past months read, the
current month fetched), with the state in ``state/paper.sqlite`` under the working directory and Telegram notifications
when ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID`` are set (log-only otherwise; see ``.env.example``). ``--once``: one
wake, then exit. Ctrl+C stops the loop. A recipe that sets the cross-symbol ``lifecycle.max_open_same_dir`` or
``filters.rel_strength`` is refused (exit 2): the per-symbol replay cannot apply it
(``u2algo.parts.portfolio.per_symbol_only``).

``--exec off`` (the default): no exchange keys, no orders. ``--exec testnet`` (plan D, Task 5) also trades the events
on the Binance USD-M testnet (``u2algo.exec``; ``pip install .[exec]``). Mainnet is not a choice
(``u2algo.exec.exchange``: Phase 3, locked).

- Start: ``connect("testnet")`` with the keys from ``BINANCE_TESTNET_API_KEY`` / ``BINANCE_TESTNET_API_SECRET``, then
  one wallet-balance read (the keys work) and ``prepare`` of every symbol (isolated, leverage 5). What holds for the
  whole account exits 2 before any state is touched: missing keys (naming them), keys the exchange refuses, an
  exchange out of reach, an account in hedge mode (``HedgeMode``). The reason goes to the notifier too, and a recipe
  the ``Executor`` refuses goes the same way. Any other ``prepare`` failure (Binance -4048 on one symbol, a symbol
  demo-fapi does not list) is that symbol's: logged and alerted, and the runner starts, because the trades of the
  other symbols need it. The per-trade ``prepare`` before each entry tries it again. Then an ``Executor`` on
  ``state/exec.sqlite``.
- Hand-over, at least once: per symbol, ``state/paper.sqlite`` keeps the rowid of the last event handed on to
  ``Executor.on_events`` (``handed``). Every wake hands on all the events after it, so the events of a wake that died
  after its paper commit (killed mid-wake, or a wake that raised), and an event ``on_events`` failed on, come again at
  the next wake. A cursor moves past the events handled and stops before the first that failed. A symbol with paper
  history but no cursor yet starts at its last event: a baseline wake's history (or a paper-only run's) is never handed
  on.
- Reconcile: every wake reconciles before its ``paper.step`` and, at once, after handing on its events, so an entry
  that fills on placement is protected in the same wake. During the step, a kline load and a notification reconcile
  first once ``EXEC_POLL_S`` has passed since the last reconcile, so a slow wake (kline retries on a busy API, a dead
  Telegram) holds the stops back by at most that plus one such call. Between wakes the runner sleeps in steps of at
  most ``EXEC_POLL_S`` and reconciles after each step that ends before the next wake (a mid-bar fill gets its stop
  within ~30 s, not at the next bar). A failing reconcile is logged and the next one tries again.
- The executor's alerts go through ``notify.OncePer``: a text repeated on every poll is sent once per
  ``ALERT_REPEAT_MS`` (the executor logs every one).

``python -m u2algo.runner cancel-entries [--symbols CSV]``: cancel every open entry order (``u2a-…-e``) on the testnet
account, on the symbols and those of ``state/exec.sqlite``, and list each open position with its ``u2a-`` stops. Run it
once the ``--exec testnet`` runner is stopped for longer than a restart: a resting entry can fill while nothing places
its stop (``docs/deploy-vps.md``). A later start books those trades as cancelled. Exit 1 if a symbol failed (run it
again).

``python -m u2algo.runner report {--daily,--drift} ...``: the paper reports (``u2algo.runner.report``). Running the
runner continuously and switching champion: ``docs/runner.md``; the testnet service: ``docs/deploy-vps.md``.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Callable, NoReturn, Optional

from u2algo.__main__ import SYMBOLS, _csv
from u2algo.data import klines
from u2algo.engine.core import ENTRY_TFS
from u2algo.exec.exchange import (CID_PREFIX, ENTRY_LEG, Exchange, ExchangeError, HedgeMode, MainnetLocked,
                                  MissingCredentials, connect, is_stop_id)
from u2algo.exec.executor import TAG, Executor
from u2algo.exec.store import DEFAULT_PATH as EXEC_STATE
from u2algo.exec.store import ExecStore
from u2algo.kronos.http import MissingKronosUrl, forecaster_for
from u2algo.parts.portfolio import per_symbol_only
from u2algo.recipe import load_recipe
from u2algo.runner import notify, paper, report
from u2algo.runner.state import DEFAULT_PATH, Store

STATE = DEFAULT_PATH
EXEC_MODES = ("off", "testnet")
EXEC_POLL_S = 30                        # --exec testnet: reconcile at least this often between wakes
ALERT_REPEAT_MS = 15 * 60_000           # --exec testnet: one executor alert text at most once per 15 min
CONNECT_ERRORS = (MissingCredentials, MainnetLocked, ExchangeError, ImportError)
log = logging.getLogger("u2algo.runner")


def now_ms() -> int:
    return int(time.time() * 1000)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m u2algo.runner", description=__doc__.split("\n\n")[0],
                                 epilog="python -m u2algo.runner report --help: the daily and drift reports; "
                                        "python -m u2algo.runner cancel-entries --help: clear the testnet entries")
    ap.add_argument("--recipe", required=True, help="the champion recipe YAML")
    ap.add_argument("--tf", required=True, choices=ENTRY_TFS, help="entry timeframe (wake cadence)")
    ap.add_argument("--symbols", type=_csv, default=list(SYMBOLS), metavar="CSV")
    ap.add_argument("--once", action="store_true", help="one wake, then exit")
    ap.add_argument("--exec", choices=EXEC_MODES, default="off",
                    help="testnet: also trade the events on the Binance USD-M testnet (keys from "
                         "BINANCE_TESTNET_API_KEY / BINANCE_TESTNET_API_SECRET); default off: no orders")
    return ap


def _guarded(what: str, fn: Callable, *args) -> None:
    try:
        fn(*args)
    except Exception:  # noqa: BLE001 — logged; the next step / wake retries
        log.exception("%s failed", what)


class _Reconcile:
    """``executor.reconcile`` for the loop, guarded and timed: ``due`` reconciles only once ``EXEC_POLL_S`` has passed
    since the last one ended; ``load`` is ``klines.load`` behind ``due`` (``paper.step``'s loader)."""

    def __init__(self, executor: Executor):
        self.executor, self.last = executor, None

    def __call__(self, what: str = "exec reconcile") -> None:
        _guarded(what, self.executor.reconcile)
        self.last = now_ms()

    def due(self) -> None:
        if self.last is None or now_ms() - self.last >= EXEC_POLL_S * 1000:
            self("exec poll")

    def load(self, *args):
        self.due()
        return klines.load(*args)


class _DueFirst:
    """``paper.step``'s notifier behind ``_Reconcile.due``: a dead Telegram takes 15 s a message."""

    def __init__(self, notifier, rec: _Reconcile):
        self.notifier, self.rec = notifier, rec

    def send(self, text: str) -> None:
        self.rec.due()
        self.notifier.send(text)


def _poll_until(wake_ms: int, rec: _Reconcile) -> None:
    """Sleep up to ``wake_ms`` in steps of at most ``EXEC_POLL_S``, reconciling after each step that ends before it
    (the wake reconciles itself)."""
    while (left := wake_ms - now_ms()) > 0:
        time.sleep(min(left, EXEC_POLL_S * 1000) / 1000)
        if now_ms() < wake_ms:
            rec("exec poll")


def _start_cursors(store: Store, symbols: list[str]) -> None:
    """A symbol with paper history but no hand-over cursor yet starts at its last event: that history (a baseline
    wake's, a paper-only run's) is never handed on. Run before each step (the step's new events are handed on) and
    after it (a baseline of this step gets its cursor at once: the next wake's events are handed on even if that wake
    dies after its paper commit)."""
    for sym in symbols:
        if store.handed(sym) is None and store.mark(sym) is not None:
            store.set_handed(sym, store.last_rowid(sym))


def _hand_over(store: Store, executor: Executor, symbols: list[str]) -> None:
    """Hand every paper event after its symbol's cursor to ``on_events``, then move each cursor past the events
    handled, up to the first that failed (handed on again at the next wake)."""
    _start_cursors(store, symbols)                      # a baseline of this step stays behind its new cursor
    pending = sorted((p for sym in symbols if (at := store.handed(sym)) is not None
                      for p in store.events_after(sym, at)), key=lambda p: p[0])
    failed = set(executor.on_events([ev for _, ev in pending]))
    done, stuck = {}, set()
    for rowid, ev in pending:
        if ev["id"] in failed:
            stuck.add(ev["symbol"])
        elif ev["symbol"] not in stuck:
            done[ev["symbol"]] = rowid
    for sym, rowid in done.items():
        store.set_handed(sym, rowid)


def _clear_entries(x: Exchange, sym: str) -> list[str]:
    """Cancel the symbol's open entries (``u2a-…-e``); its position, if any, with the ``u2a-`` stops left for it."""
    orders, out = x.open_orders(sym), []
    for o in orders:
        c = o.get("client_id") or ""
        if c.startswith(CID_PREFIX) and c.endswith(f"-{ENTRY_LEG}"):
            x.cancel(sym, c)
            out.append(f"{sym}: entry {c} cancelled ({o['side']} {o['qty']} @ {o['price']})")
    pos = x.position(sym)[0]
    if pos:
        stops = [o for o in orders if (o.get("client_id") or "").startswith(CID_PREFIX) and is_stop_id(o["client_id"])]
        held = sum(o["qty"] for o in stops)
        listed = ", ".join("{} @ {}".format(o["qty"], o["price"]) for o in stops) or "none"
        out.append(f"{sym}: position {pos} stays open; u2a- stops: {listed}"
                   + ("" if held >= abs(pos) * (1 - 1e-9) else
                      f"; UNPROTECTED: the stops cover {held} of {abs(pos)}, protect or close it by hand"))
    return out


def cancel_entries(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m u2algo.runner cancel-entries",
                                 description="Cancel every open entry order (u2a-...-e) on the Binance USD-M testnet "
                                             "account and list the open positions with their u2a- stops. Run it "
                                             "after stopping the --exec testnet runner for longer than a restart.")
    ap.add_argument("--symbols", type=_csv, default=list(SYMBOLS), metavar="CSV",
                    help="besides the symbols of state/exec.sqlite (default: the runner's 10 coins)")
    args = ap.parse_args(argv)
    try:
        x = connect("testnet")
    except CONNECT_ERRORS as e:
        ap.error(f"testnet: {e}")
    symbols = set(args.symbols)
    if EXEC_STATE.is_file():
        st = ExecStore(EXEC_STATE)
        symbols |= st.symbols()
        st.close()
    failed = 0
    for sym in sorted(symbols):
        try:
            for line in _clear_entries(x, sym):
                print(line)
        except (ExchangeError, ValueError) as e:
            failed += 1
            print(f"{sym}: FAILED, run it again: {e}")
    return 1 if failed else 0


def _send(notifier, text: str) -> None:
    try:
        notifier.send(text)
    except Exception as e:  # noqa: BLE001 — an alert that cannot go out is only logged
        log.warning("exec: alert not sent: %s: %s", type(e).__name__, e)


def _refuse(ap: argparse.ArgumentParser, notifier, tag: str, reason: object) -> NoReturn:
    """Exit 2 with ``reason``, sent to the notifier first: a container that restarts on it is silent otherwise."""
    _send(notifier, f"{tag} refused to start: {reason}")
    ap.error(f"--exec testnet: {reason}")


def _start(ap: argparse.ArgumentParser, notifier, tag: str, symbols: list[str]) -> Exchange:
    """Connect, read the wallet balance (the keys work) and ``prepare`` every symbol. Only what holds for the whole
    account refuses the start: missing or refused keys, an exchange out of reach, hedge mode. Any other ``prepare``
    failure is one symbol's: alerted, and left to the per-trade ``prepare``. The trades of the other symbols need the
    runner: a resting entry that fills while it is down gets no stop."""
    try:
        x = connect("testnet")
        x.balance_usdt()
    except CONNECT_ERRORS as e:
        _refuse(ap, notifier, tag, e)
    for sym in symbols:
        try:
            x.prepare(sym)                              # isolated, leverage 5
        except HedgeMode as e:
            _refuse(ap, notifier, tag, e)
        except (ExchangeError, ValueError) as e:
            log.warning("exec: %s: prepare failed at start: %s", sym, e)
            _send(notifier, f"{tag} {sym}: prepare failed at start: {e}. The runner starts anyway; a new entry on "
                            f"{sym} is prepared first, and skipped (alerted) while this fails")
    return x


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["report"]:
        return report.main(argv[1:])
    if argv[:1] == ["cancel-entries"]:
        return cancel_entries(argv[1:])
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        recipe = load_recipe(Path(args.recipe))
        per_symbol_only(recipe)
        forecaster = forecaster_for(recipe)
    except (OSError, ValueError, MissingKronosUrl) as e:
        ap.error(str(e))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    notifier = notify.from_env()
    exchange, tag = None, TAG.format(recipe.name)
    if args.exec == "testnet":
        exchange = _start(ap, notifier, tag, args.symbols)
    executor, exec_store, rec = None, None, None
    if exchange is not None:
        exec_store = ExecStore(EXEC_STATE)
        try:
            executor = Executor(exchange, exec_store, recipe, notify.OncePer(notifier, now_ms, ALERT_REPEAT_MS),
                                now_ms, symbols=args.symbols)
        except ValueError as e:
            exec_store.close()
            _refuse(ap, notifier, tag, e)
        rec = _Reconcile(executor)
    store = Store(STATE)
    log.info("paper runner: %s %s on %s; state %s; notifier %s; exec %s", recipe.name, args.tf,
             ",".join(args.symbols), STATE.as_posix(), type(notifier).__name__,
             args.exec if executor is None else f"{args.exec} ({exchange!r}, state {EXEC_STATE.as_posix()})")
    try:
        while True:
            load, step_notifier = klines.load, notifier
            if rec is not None:
                rec()                                   # before the step too: a slow step must not starve the stops
                _guarded("exec hand-over", _start_cursors, store, args.symbols)
                load, step_notifier = rec.load, _DueFirst(notifier, rec)
            new: list[dict] = []
            try:
                kw = {} if forecaster is None else {"forecaster": forecaster}     # only a filters.kronos recipe
                new = paper.step(recipe, args.tf, args.symbols, now_ms(), store, step_notifier, load, **kw)
                log.info("wake done: %d new event(s)", len(new))
            except Exception:  # noqa: BLE001 — e.g. the state file is locked: logged, the next wake retries
                log.exception("wake failed")
            if rec is not None:
                _guarded("exec events", _hand_over, store, executor, args.symbols)
                rec()
            if args.once:
                return 0
            now = now_ms()
            if rec is None:
                time.sleep((paper.next_wake(now, args.tf) - now) / 1000)
            else:
                _poll_until(paper.next_wake(now, args.tf), rec)
    except KeyboardInterrupt:
        log.info("paper runner stopped")
        return 0
    finally:
        store.close()
        if exec_store is not None:
            exec_store.close()


if __name__ == "__main__":
    sys.exit(main())
