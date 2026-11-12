"""``python -m u2algo.runner --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--once] [--exec {off,testnet}]``: the paper
runner, optionally with the testnet executor.

Wakes at start, then at each entry-TF close + 15 s (UTC-aligned); each wake is one ``paper.step`` over the symbols
(default: the 10 research coins) on live closed klines (``u2algo.data.klines.load``: cached past months read, the
current month fetched), with the state in ``state/paper.sqlite`` under the working directory and Telegram notifications
when ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID`` are set (log-only otherwise; see ``.env.example``). ``--once``: one
wake, then exit. Ctrl+C stops the loop. A recipe that sets the cross-symbol ``lifecycle.max_open_same_dir`` is refused
(exit 2): the per-symbol replay cannot apply it (``u2algo.parts.portfolio.per_symbol_only``).

``--exec off`` (the default): no exchange keys, no orders. ``--exec testnet`` (plan D, Task 5) also trades the events
on the Binance USD-M testnet (``u2algo.exec``; ``pip install .[exec]``): ``connect("testnet")`` with the keys from
``BINANCE_TESTNET_API_KEY`` / ``BINANCE_TESTNET_API_SECRET`` (either unset: exit 2 naming them, before any state is
touched), an ``Executor`` on ``state/exec.sqlite``. Every wake hands its new events to ``Executor.on_events`` and then,
at once, calls ``reconcile``, so an entry that fills on placement is protected in the same wake. Between wakes the
runner sleeps in steps of at most ``EXEC_POLL_S`` and reconciles after each step that ends before the next wake (a
mid-bar fill gets its stop within ~30 s, not at the next bar); a failing poll is logged and retried on the next step.
The executor's alerts go through ``notify.OncePer``: a text repeated on every poll is sent once per
``ALERT_REPEAT_MS`` (the executor logs every one). Mainnet is not a choice (``u2algo.exec.exchange``: Phase 3, locked).

``python -m u2algo.runner report {--daily,--drift} ...``: the paper reports (``u2algo.runner.report``). Running the
runner continuously and switching champion: ``docs/runner.md``; the testnet service: ``docs/deploy-vps.md``.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Callable, Optional

from u2algo.__main__ import SYMBOLS, _csv
from u2algo.data import klines
from u2algo.engine.core import ENTRY_TFS
from u2algo.exec.exchange import ExchangeError, MainnetLocked, MissingCredentials, connect
from u2algo.exec.executor import Executor
from u2algo.exec.store import DEFAULT_PATH as EXEC_STATE
from u2algo.exec.store import ExecStore
from u2algo.parts.portfolio import per_symbol_only
from u2algo.recipe import load_recipe
from u2algo.runner import notify, paper, report
from u2algo.runner.state import DEFAULT_PATH, Store

STATE = DEFAULT_PATH
EXEC_MODES = ("off", "testnet")
EXEC_POLL_S = 30                        # --exec testnet: reconcile at least this often between wakes
ALERT_REPEAT_MS = 15 * 60_000           # --exec testnet: one executor alert text at most once per 15 min
log = logging.getLogger("u2algo.runner")


def now_ms() -> int:
    return int(time.time() * 1000)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m u2algo.runner", description=__doc__.split("\n\n")[0],
                                 epilog="python -m u2algo.runner report --help: the daily and drift reports")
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


def _poll_until(wake_ms: int, executor: Executor) -> None:
    """Sleep up to ``wake_ms`` in steps of at most ``EXEC_POLL_S``, reconciling after each step that ends before it
    (the wake reconciles itself)."""
    while (left := wake_ms - now_ms()) > 0:
        time.sleep(min(left, EXEC_POLL_S * 1000) / 1000)
        if now_ms() < wake_ms:
            _guarded("exec poll", executor.reconcile)


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["report"]:
        return report.main(argv[1:])
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        recipe = load_recipe(Path(args.recipe))
        per_symbol_only(recipe)
    except (OSError, ValueError) as e:
        ap.error(str(e))
    exchange = None
    if args.exec == "testnet":
        try:
            exchange = connect("testnet")
        except (MissingCredentials, MainnetLocked, ExchangeError, ImportError) as e:
            ap.error(f"--exec testnet: {e}")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    notifier = notify.from_env()
    executor, exec_store = None, None
    if exchange is not None:
        exec_store = ExecStore(EXEC_STATE)
        try:
            executor = Executor(exchange, exec_store, recipe, notify.OncePer(notifier, now_ms, ALERT_REPEAT_MS),
                                now_ms, symbols=args.symbols)
        except ValueError as e:
            exec_store.close()
            ap.error(f"--exec testnet: {e}")
    store = Store(STATE)
    log.info("paper runner: %s %s on %s; state %s; notifier %s; exec %s", recipe.name, args.tf,
             ",".join(args.symbols), STATE.as_posix(), type(notifier).__name__,
             args.exec if executor is None else f"{args.exec} ({exchange!r}, state {EXEC_STATE.as_posix()})")
    try:
        while True:
            new: list[dict] = []
            try:
                new = paper.step(recipe, args.tf, args.symbols, now_ms(), store, notifier, klines.load)
                log.info("wake done: %d new event(s)", len(new))
            except Exception:  # noqa: BLE001 — e.g. the state file is locked: logged, the next wake retries
                log.exception("wake failed")
            if executor is not None:
                _guarded("exec events", executor.on_events, new)
                _guarded("exec reconcile", executor.reconcile)
            if args.once:
                return 0
            now = now_ms()
            if executor is None:
                time.sleep((paper.next_wake(now, args.tf) - now) / 1000)
            else:
                _poll_until(paper.next_wake(now, args.tf), executor)
    except KeyboardInterrupt:
        log.info("paper runner stopped")
        return 0
    finally:
        store.close()
        if exec_store is not None:
            exec_store.close()


if __name__ == "__main__":
    sys.exit(main())
