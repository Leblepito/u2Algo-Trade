"""``python -m u2algo.runner --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--once]``: the paper runner.

Wakes at start, then at each entry-TF close + 15 s (UTC-aligned); each wake is one ``paper.step`` over the symbols
(default: the 10 research coins) on live closed klines (``u2algo.data.klines.load``: cached past months read, the
current month fetched), with the state in ``state/paper.sqlite`` under the working directory and Telegram notifications
when ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID`` are set (log-only otherwise; see ``.env.example``). ``--once``: one
wake, then exit. Ctrl+C stops the loop. No exchange keys, no orders. A recipe that sets the cross-symbol
``lifecycle.max_open_same_dir`` or ``filters.rel_strength`` is refused (exit 2): the per-symbol replay cannot apply it
(``u2algo.parts.portfolio.per_symbol_only``).

``python -m u2algo.runner report {--daily,--drift} ...``: the paper reports (``u2algo.runner.report``). Running the
runner continuously and switching champion: ``docs/runner.md``.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Optional

from u2algo.__main__ import SYMBOLS, _csv
from u2algo.data import klines
from u2algo.engine.core import ENTRY_TFS
from u2algo.parts.portfolio import per_symbol_only
from u2algo.recipe import load_recipe
from u2algo.runner import notify, paper, report
from u2algo.runner.state import DEFAULT_PATH, Store

STATE = DEFAULT_PATH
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
    return ap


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
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    notifier = notify.from_env()
    store = Store(STATE)
    log.info("paper runner: %s %s on %s; state %s; notifier %s", recipe.name, args.tf, ",".join(args.symbols),
             STATE.as_posix(), type(notifier).__name__)
    try:
        while True:
            try:
                new = paper.step(recipe, args.tf, args.symbols, now_ms(), store, notifier, klines.load)
                log.info("wake done: %d new event(s)", len(new))
            except Exception:  # noqa: BLE001 — e.g. the state file is locked: logged, the next wake retries
                log.exception("wake failed")
            if args.once:
                return 0
            now = now_ms()
            time.sleep((paper.next_wake(now, args.tf) - now) / 1000)
    except KeyboardInterrupt:
        log.info("paper runner stopped")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
