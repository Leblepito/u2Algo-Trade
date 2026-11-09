"""u2Algo Trade CLI: ``python -m u2algo {backtest,diff,gate,fetch} ...``

- ``backtest --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--costs fills|flat] [--fill-rule through|touch]
  [--out PATH] [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--open-holdout --reason TEXT]``: one worker subprocess per
  symbol (``python -m u2algo.engine.worker``, at most 4 at a time), pooled into the run JSON (default
  ``research/runs/<recipe>__<hash>__<tf>.json``). Validation trades are never written; holdout metrics only with
  ``--open-holdout``, which also appends the opening to ``research/ledger/holdout.jsonl`` and writes to its own file
  (default ``...__<tf>__holdout.json``; the ``__holdout.json`` suffix is reserved for such runs, so an opened run
  never overwrites the masked one).
- ``diff A.yaml B.yaml``: differing recipe fields.
- ``gate --challenger RUN.json [--champion RUN.json] [--auditor OK|WARN|BLOCK]``: prints
  ``{"promote": bool, "reasons": [...]}``.
- ``fetch --symbols CSV --intervals CSV --start YYYY-MM-DD --end YYYY-MM-DD``: fill the kline cache.
Dates are UTC days; ``--end`` is exclusive.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from u2algo.data import klines
from u2algo.engine import features, worker
from u2algo.engine.core import COST_MODELS, ENTRY_TFS, RunConfig
from u2algo.engine.costs import cost_r
from u2algo.engine.metrics import run_result
from u2algo.engine.positions import FILL_RULES
from u2algo.recipe import diff_recipes, load_recipe, recipe_hash
from u2algo.research import gate, ledger
from u2algo.research.bootstrap import lower_bound
from u2algo.research.splits import assign, recipe_uses_kronos
from u2algo.timeframes import TF_MS

SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "DOGEUSDT", "SOLUSDT", "BNBUSDT", "TRXUSDT", "LINKUSDT", "BCHUSDT",
           "ADAUSDT")
DEFAULT_START = "2022-10-01"     # three months of warm-up before the search split (spec: >= 10 days)
DEFAULT_END = "2026-11-08"       # end of the holdout split
RUNS_DIR = Path("research/runs")
HOLDOUT_SUFFIX = "__holdout.json"   # reserved for --open-holdout runs; masked runs never use it
HOLDOUT_LEDGER = Path("research/ledger/holdout.jsonl")
HOLDOUT_ALPHA = 0.10             # spec §2.6: holdout lower bound at confidence 1 - 0.10 / k


def _date_ms(s: str) -> int:
    try:
        return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {s!r}") from None


def _csv(s: str) -> list[str]:
    items = list(dict.fromkeys(x.strip() for x in s.split(",") if x.strip()))      # order kept, duplicates dropped
    if not items:
        raise argparse.ArgumentTypeError("expected a non-empty comma-separated list")
    return items


def _r(x) -> str:
    return "n/a" if x is None or x != x else f"{x:+.4f}"


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(ledger.json_safe(obj), indent=1, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _record_holdout_opening(recipe, cfg: RunConfig, symbols: list, results: dict, res: dict, out: Path,
                            reason: str) -> dict:
    """Append the opening to the holdout ledger with its bootstrap lower bound at confidence 1 - 0.10 / k."""
    k = ledger.trial_count(HOLDOUT_LEDGER) + 1
    q = HOLDOUT_ALPHA / k
    kronos = recipe_uses_kronos(recipe)
    hold = sorted((t for s in sorted(results) for t in assign(results[s].trades, kronos, True)["holdout"]),
                  key=lambda t: (t.open_t, t.symbol))
    rec = {"recipe": recipe.name, "hash": res["hash"], "entry_tf": cfg.entry_tf, "costs": cfg.costs,
           "fill_rule": cfg.fill_rule, "symbols": symbols, "reason": reason, "opening": k, "q": q,
           "holdout": res["splits"]["holdout"], "boot_lb": lower_bound([t.r - cost_r(t, cfg.costs) for t in hold], q=q),
           "run": out.as_posix()}
    ledger.append(HOLDOUT_LEDGER, rec)
    return rec


def cmd_backtest(args: argparse.Namespace) -> int:
    p = args.parser
    if args.open_holdout and not args.reason:
        p.error("--open-holdout requires --reason TEXT")
    if args.end <= args.start:
        p.error("--end must be after --start")
    try:
        recipe = load_recipe(Path(args.recipe))
    except (OSError, ValueError) as e:
        p.error(str(e))
    cfg = RunConfig(entry_tf=args.tf, costs=args.costs, fill_rule=args.fill_rule)
    suffix = HOLDOUT_SUFFIX if args.open_holdout else ".json"
    out = Path(args.out) if args.out else RUNS_DIR / f"{recipe.name}__{recipe_hash(recipe)}__{args.tf}{suffix}"
    if out.name.endswith(HOLDOUT_SUFFIX) != args.open_holdout:
        p.error(f"--out {out.as_posix()}: names ending in {HOLDOUT_SUFFIX!r} are reserved for --open-holdout runs "
                f"(an opened run must use it, a masked run must not)")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.setdefault(features.ENV, str(features.DEFAULT_ROOT))
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="u2algo-run-") as tmp:
        outs = {s: Path(tmp) / f"{s}.json" for s in args.symbols}
        done = worker.run_workers({s: worker.worker_cmd(args.recipe, args.tf, s, args.fill_rule, args.start, args.end,
                                                        outs[s]) for s in args.symbols}, env)
        failed = [s for s in args.symbols if done[s].returncode != 0]
        for s in failed:
            print(f"worker {s} failed (exit {done[s].returncode}):\n{done[s].stderr[-4000:]}", file=sys.stderr)
        if failed:
            print(f"backtest aborted: {len(failed)} worker(s) failed ({', '.join(failed)}); no run written",
                  file=sys.stderr)
            return 1
        results = {s: worker.read_output(outs[s]) for s in args.symbols}
    res = run_result(recipe, cfg, results, open_holdout=args.open_holdout)
    if args.open_holdout:            # logged before any holdout number is written or shown
        rec = _record_holdout_opening(recipe, cfg, args.symbols, results, res, out, args.reason)
    _write_json(out, res)
    print(f"{recipe.name} {res['hash']} {args.tf} {cfg.costs}/{cfg.fill_rule}: {len(args.symbols)} symbol(s) in "
          f"{time.monotonic() - t0:.1f} s -> {out.as_posix()}")
    for name, s in res["splits"].items():
        print(f"  {name:<10} n {s['n']:>5}  avg R {_r(s['avg_r'])}  net avg R {_r(s['net_avg_r'])}")
    if args.open_holdout:
        print(f"  holdout opening #{rec['opening']} logged to {HOLDOUT_LEDGER.as_posix()}: bootstrap lower bound "
              f"(q {rec['q']:.4f}) {_r(rec['boot_lb'])}")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    try:
        a, b = load_recipe(Path(args.a)), load_recipe(Path(args.b))
    except (OSError, ValueError) as e:
        args.parser.error(str(e))
    rows = diff_recipes(a, b)
    print(f"# {a.name} ({recipe_hash(a)}) vs {b.name} ({recipe_hash(b)}): {len(rows)} difference(s)")
    for path, x, y in rows:
        print(f"{path}: {json.dumps(x)} -> {json.dumps(y)}")
    return 0


def _read_run(p: argparse.ArgumentParser, flag: str, path: str) -> dict:
    """A run JSON object; a usage error (exit 2) when the file is missing, unreadable or not a JSON object."""
    try:
        run = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:          # ValueError: JSONDecodeError, UnicodeDecodeError
        p.error(f"{flag} {path}: {e}")
    if not isinstance(run, dict):
        p.error(f"{flag} {path}: expected a run JSON object, got {type(run).__name__}")
    return run


def cmd_gate(args: argparse.Namespace) -> int:
    p = args.parser
    ch = _read_run(p, "--challenger", args.challenger)
    champ = _read_run(p, "--champion", args.champion) if args.champion else None
    try:
        promote, reasons = gate.decide(ch, champ, args.auditor)
    except (KeyError, TypeError, ValueError) as e:     # a field the gate reads is missing or of the wrong type
        files = " / ".join(f"{flag} {path}" for flag, path in (("--challenger", args.challenger),
                                                               ("--champion", args.champion)) if path)
        p.error(f"{files}: not a run result ({type(e).__name__}: {e})")
    print(json.dumps({"promote": promote, "reasons": reasons}))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    bad = [iv for iv in args.intervals if iv not in TF_MS]
    if bad:
        args.parser.error(f"unknown interval(s) {bad}; expected from {list(TF_MS)}")
    if args.end <= args.start:
        args.parser.error("--end must be after --start")
    for s in args.symbols:
        for iv in args.intervals:
            df = klines.load(s, iv, args.start, args.end)
            span = f" {int(df.index[0])}..{int(df.index[-1])}" if len(df) else ""
            print(f"{s} {iv}: {len(df)} bars{span}", flush=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m u2algo", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backtest", help="run a recipe on one entry TF over all symbols")
    b.add_argument("--recipe", required=True)
    b.add_argument("--tf", required=True, choices=ENTRY_TFS)
    b.add_argument("--symbols", type=_csv, default=list(SYMBOLS))
    b.add_argument("--costs", choices=COST_MODELS, default="fills")
    b.add_argument("--fill-rule", choices=FILL_RULES, default="through")
    b.add_argument("--out")
    b.add_argument("--start", type=_date_ms, default=DEFAULT_START, help=f"first day loaded (default {DEFAULT_START})")
    b.add_argument("--end", type=_date_ms, default=DEFAULT_END, help=f"exclusive end day (default {DEFAULT_END})")
    b.add_argument("--open-holdout", action="store_true", help="score the holdout split (logged; needs --reason)")
    b.add_argument("--reason")
    b.set_defaults(func=cmd_backtest, parser=b)

    d = sub.add_parser("diff", help="differing fields of two recipes")
    d.add_argument("a")
    d.add_argument("b")
    d.set_defaults(func=cmd_diff, parser=d)

    g = sub.add_parser("gate", help="promotion decision for a challenger run")
    g.add_argument("--challenger", required=True)
    g.add_argument("--champion")
    g.add_argument("--auditor", choices=gate.AUDITOR_VERDICTS, default="OK")
    g.set_defaults(func=cmd_gate, parser=g)

    f = sub.add_parser("fetch", help="download klines into the monthly cache")
    f.add_argument("--symbols", type=_csv, required=True)
    f.add_argument("--intervals", type=_csv, required=True)
    f.add_argument("--start", type=_date_ms, required=True)
    f.add_argument("--end", type=_date_ms, required=True)
    f.set_defaults(func=cmd_fetch, parser=f)
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
