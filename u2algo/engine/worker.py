"""Per-symbol backtest worker (child process) and the parent's process runner.

Child: ``python -m u2algo.engine.worker --recipe PATH --tf TF --symbol SYM --fill-rule RULE --start MS --end MS
--out PATH`` loads the symbol's klines through the monthly cache (``u2algo.data.klines.load``: cached months are read,
missing ones — in practice the current month — are fetched), runs ``run_symbol`` and writes
``{"symbol", "entry_tf", "trades", "funnel", "open"}`` JSON (``open``: the ``FILLED`` event of the position still open
at the last bar, a list of at most one, ``u2algo.parts.portfolio.still_open``; the cross-symbol
``lifecycle.max_open_same_dir`` cap needs it). It writes ALL trades, so ``--out`` must be a private temp file of the
parent, which keeps only what ``u2algo.engine.metrics.run_result`` exposes.

Parent: ``run_workers`` runs one subprocess per symbol, at most ``MAX_WORKERS`` at a time, waiting on them from
threads — never ``multiprocessing.Pool`` (it hangs on the research machine).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import pandas as pd

from u2algo.data import klines
from u2algo.engine.core import ENTRY_TFS, RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.engine.positions import FILL_RULES, Trade
from u2algo.parts.portfolio import still_open
from u2algo.recipe import Recipe, load_recipe
from u2algo.research.ledger import json_safe

MAX_WORKERS = 4
DAY_MS = 86_400_000
D1_WARMUP_MS = 122 * DAY_MS      # 1d bias warm-up: plan Task 5 loads 1d from 2022-06-01 for a 2022-10-01 start


def load_data(recipe: Recipe, entry_tf: str, symbol: str, start_ms: int, end_ms: int,
              cache_root: Optional[Path] = None) -> dict[str, pd.DataFrame]:
    """Every interval the recipe needs, bars in ``[start_ms, end_ms)`` (1d from ``start_ms - D1_WARMUP_MS``);
    RuntimeError when an interval has no bars (never a silently empty run)."""
    root = klines.DEFAULT_CACHE if cache_root is None else Path(cache_root)
    data = {}
    for iv in required_intervals(recipe, entry_tf):
        lo = start_ms - D1_WARMUP_MS if iv == "1d" else start_ms
        df = klines.load(symbol, iv, lo, end_ms, cache_root=root)
        if df.empty:
            raise RuntimeError(f"{symbol} {iv}: no bars in [{lo}, {end_ms}) under {root}; "
                               f"run `python -m u2algo fetch` first")
        data[iv] = df
    return data


def worker_cmd(recipe_path, entry_tf: str, symbol: str, fill_rule: str, start_ms: int, end_ms: int,
               out: Path) -> list[str]:
    return [sys.executable, "-m", "u2algo.engine.worker", "--recipe", str(recipe_path), "--tf", entry_tf,
            "--symbol", symbol, "--fill-rule", fill_rule, "--start", str(start_ms), "--end", str(end_ms),
            "--out", str(out)]


def run_workers(jobs: dict[str, list[str]], env: dict, max_workers: int = MAX_WORKERS
                ) -> dict[str, subprocess.CompletedProcess]:
    """Run each command as a subprocess, at most ``max_workers`` concurrently; {job name: completed process}."""
    def one(cmd: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {name: pool.submit(one, cmd) for name, cmd in jobs.items()}
        return {name: f.result() for name, f in futures.items()}


def read_output(path: Path) -> SymbolResult:
    """The worker's ``SymbolResult``: its trades, its funnel and, as ``events``, only the ``FILLED`` of the position
    still open at its last bar (if any)."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return SymbolResult([Trade.from_dict(d) for d in payload["trades"]], payload["funnel"], payload["open"])


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m u2algo.engine.worker", description=__doc__.split("\n\n")[0])
    ap.add_argument("--recipe", required=True)
    ap.add_argument("--tf", required=True, choices=ENTRY_TFS)
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--fill-rule", required=True, choices=FILL_RULES)
    ap.add_argument("--start", required=True, type=int, help="first bar open time, ms")
    ap.add_argument("--end", required=True, type=int, help="end (exclusive) open time, ms")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    recipe = load_recipe(Path(args.recipe))
    res = run_symbol(recipe, RunConfig(entry_tf=args.tf, fill_rule=args.fill_rule),
                     load_data(recipe, args.tf, args.symbol, args.start, args.end), args.symbol)
    payload = {"symbol": args.symbol, "entry_tf": args.tf, "trades": [t.to_dict() for t in res.trades],
               "funnel": res.funnel, "open": still_open(res.events)}
    out = Path(args.out)
    tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(json_safe(payload), allow_nan=False), encoding="utf-8")
    os.replace(tmp, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
