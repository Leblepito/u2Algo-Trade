"""u2Algo Trade CLI: ``python -m u2algo {backtest,validate,batch,finish-iteration,new-epoch,losses,diff,gate,fetch} ...``

- ``backtest --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--costs fills|flat] [--fill-rule through|touch]
  [--out PATH] [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--open-holdout --reason TEXT]``: one worker subprocess per
  symbol (``python -m u2algo.engine.worker``, at most 4 at a time), ranked across symbols by a set
  ``filters.rel_strength`` (``u2algo.parts.portfolio.rel_strength``), then capped across symbols by a set
  ``lifecycle.max_open_same_dir`` (``u2algo.parts.portfolio.cap_same_dir``), pooled into the run JSON (default
  ``research/runs/<recipe>__<hash>__<tf>.json``; ``research/runs-kronos/...`` for a recipe with ``filters.kronos``).
  Validation trades are never written; holdout metrics only with ``--open-holdout``, which also appends the opening
  to ``research/ledger/holdout.jsonl`` and writes to its own file (default ``...__<tf>__holdout.json``; the
  ``__holdout.json`` suffix is reserved for such runs, so an opened run never overwrites the masked one). A masked
  Kronos run loads bars only up to the holdout start (``--end`` is cut there), so no forecast reads a holdout bar; a
  holdout opening runs the window asked for. Every Kronos run JSON also gets its gate-only sidecar
  ``<run dir>/private/<run stem>.gate.json`` = ``{run, hash, entry_tf, search_net_r}`` (search trades' net R in
  open-time order; ``u2algo.research.gate``), written first.
- ``validate PATH...``: load each recipe (``name`` must equal the file stem); prints ``ok <path> <name> <hash>`` per
  valid file, every error on stderr, exit 1 when one is invalid.
- ``batch --recipes CSV --tfs CSV [--out-dir research/runs] [--kronos-out-dir research/runs-kronos]``: each (recipe,
  TF), recipes in order, through the backtest's worker stage with the gate model (costs ``fills``, fill rule
  ``through``), all ``SYMBOLS``, the default window (a Kronos recipe's ends at the holdout start), holdout masked; one
  summary line per run; run JSONs ``<out-dir>/<recipe>__<hash>__<tf>.json`` (a Kronos recipe's in
  ``<kronos-out-dir>``, with its gate sidecar in ``<kronos-out-dir>/private/``) and the batch JSON
  ``<out-dir>/batch-<first recipe>-<number of runs>.json`` = ``{recipes, tfs, costs, fill_rule, symbols, start, end,
  runs: [{recipe (path), name, hash, tf, run (path), end (the run's exclusive end day)}], failures: [{recipe, name,
  hash, tf, failed_symbols}]}``. Invalid recipes: exit 2 before any run; a failed run is listed under ``failures``
  (exit 1, the others still run).
- ``finish-iteration --epoch E --iteration I --batch BATCH.json --verdicts VERDICTS.json --rationale RATIONALE.md``:
  gate, ledger, champions, report ``docs/reports/research/e{E}-i{I}.md``, state (``u2algo.research.iterate``); exit 2
  without writing anything when (E, I) is not the iteration after ``research/state.json`` or an input is invalid.
- ``new-epoch``: ``research/state.json`` → ``{"epoch": E + 1, "iteration": 0}``.
- ``losses RUN.json``: loss facts of the run's search trades as JSON (``u2algo.research.losses``; a Kronos run has
  none, ``u2algo.engine.metrics``).
- ``diff A.yaml B.yaml``: differing recipe fields.
- ``gate --challenger RUN.json [--champion RUN.json] [--auditor OK|WARN|BLOCK]``: prints
  ``{"promote": bool, "reasons": [...]}``; a Kronos run's bootstrap reads the gate sidecar beside its run JSON.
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
from u2algo.engine.metrics import run_result, search_net_r
from u2algo.engine.positions import FILL_RULES
from u2algo.parts import portfolio
from u2algo.recipe import diff_recipes, load_recipe, recipe_hash
from u2algo.research import gate, iterate, ledger, losses
from u2algo.research.bootstrap import lower_bound
from u2algo.research.splits import SPLITS, assign, recipe_uses_kronos
from u2algo.timeframes import TF_MS

SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "DOGEUSDT", "SOLUSDT", "BNBUSDT", "TRXUSDT", "LINKUSDT", "BCHUSDT",
           "ADAUSDT")
DEFAULT_START = "2022-10-01"     # three months of warm-up before the search split (spec: >= 10 days)
DEFAULT_END = "2026-11-08"       # end of the holdout split
RUNS_DIR = Path("research/runs")
RUNS_KRONOS_DIR = Path("research/runs-kronos")   # Kronos runs: pooled numbers only (u2algo.engine.metrics)
HOLDOUT_SUFFIX = "__holdout.json"   # reserved for --open-holdout runs; masked runs never use it
HOLDOUT_LEDGER = Path("research/ledger/holdout.jsonl")
HOLDOUT_ALPHA = 0.10             # spec §2.6: holdout lower bound at confidence 1 - 0.10 / k


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat()


def _data_end(recipe, end_ms: int, open_holdout: bool) -> int:
    """Exclusive end of the bars a run loads: a masked Kronos run stops at the holdout start, so no forecast reads a
    holdout bar (RUNBOOK "Kronos recipes"); any other run, and a holdout opening, keeps ``end_ms``."""
    if recipe_uses_kronos(recipe) and not open_holdout:
        return min(end_ms, SPLITS["holdout"][0])
    return end_ms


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


def _pct(x) -> str:
    return "n/a" if x is None or x != x else f"{100 * x:.0f}%"


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(ledger.json_safe(obj), indent=1, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _write_run(out: Path, res: dict, recipe, cfg: RunConfig, results: dict) -> None:
    """The run JSON ``res`` at ``out``; a Kronos run's gate-only sidecar first (``gate.sidecar_path(out)``: its masked
    search trades' net R, which only the gate reads), so no Kronos run JSON exists without one."""
    if res["uses_kronos"]:
        _write_json(gate.sidecar_path(out), {"run": out.as_posix(), "hash": res["hash"], "entry_tf": res["entry_tf"],
                                             "search_net_r": search_net_r(recipe, cfg, results)})
    _write_json(out, res)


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


def _run_symbols(recipe_path, tf: str, symbols: list, fill_rule: str, start: int, end: int
                 ) -> tuple[Optional[dict], list]:
    """The backtest's worker stage: one ``u2algo.engine.worker`` subprocess per symbol (at most 4 at a time; feature
    cache ``U2ALGO_FEATURES``, default ``data/features``) → ({symbol: SymbolResult}, []), or (None, failed symbols) after
    printing each failed worker's stderr tail. The recipe's ``filters.rel_strength`` (None = off) then ranks the
    workers' outputs across the symbols on their 1h closes (``klines.load`` from ``start`` - (lookback_h + 1) h to
    ``end``; ``portfolio.rel_strength``), and its ``lifecycle.max_open_same_dir`` (None = off) caps them
    (``portfolio.cap_same_dir``), in that order, before ``run_result``, the Kronos gate sidecar and a holdout opening
    read them."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.setdefault(features.ENV, str(features.DEFAULT_ROOT))
    with tempfile.TemporaryDirectory(prefix="u2algo-run-") as tmp:
        outs = {s: Path(tmp) / f"{s}.json" for s in symbols}
        done = worker.run_workers({s: worker.worker_cmd(recipe_path, tf, s, fill_rule, start, end, outs[s])
                                   for s in symbols}, env)
        failed = [s for s in symbols if done[s].returncode != 0]
        for s in failed:
            print(f"worker {s} failed (exit {done[s].returncode}):\n{done[s].stderr[-4000:]}", file=sys.stderr)
        if failed:
            return None, failed
        results = {s: worker.read_output(outs[s]) for s in symbols}
    recipe = load_recipe(Path(recipe_path))
    rs = recipe.filters.rel_strength
    if rs is not None:                               # rank first, then cap: a WEAK_RS-dropped fill takes no slot
        lo = start - (rs.lookback_h + 1) * TF_MS["1h"]
        closes = {s: klines.load(s, "1h", lo, end, cache_root=klines.DEFAULT_CACHE)["close"] for s in symbols}
        results = portfolio.rel_strength(results, rs, closes)
    return portfolio.cap_same_dir(results, recipe.lifecycle.max_open_same_dir), []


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
    runs_dir = RUNS_KRONOS_DIR if recipe_uses_kronos(recipe) else RUNS_DIR
    out = Path(args.out) if args.out else runs_dir / f"{recipe.name}__{recipe_hash(recipe)}__{args.tf}{suffix}"
    if out.name.endswith(HOLDOUT_SUFFIX) != args.open_holdout:
        p.error(f"--out {out.as_posix()}: names ending in {HOLDOUT_SUFFIX!r} are reserved for --open-holdout runs "
                f"(an opened run must use it, a masked run must not)")
    end = _data_end(recipe, args.end, args.open_holdout)
    if end <= args.start:
        p.error(f"--start {_day(args.start)}: a masked Kronos run ends at the holdout start {_day(end)}")
    t0 = time.monotonic()
    results, failed = _run_symbols(args.recipe, args.tf, args.symbols, args.fill_rule, args.start, end)
    if failed:
        print(f"backtest aborted: {len(failed)} worker(s) failed ({', '.join(failed)}); no run written",
              file=sys.stderr)
        return 1
    res = run_result(recipe, cfg, results, open_holdout=args.open_holdout)
    if args.open_holdout:            # logged before any holdout number is written or shown
        rec = _record_holdout_opening(recipe, cfg, args.symbols, results, res, out, args.reason)
    _write_run(out, res, recipe, cfg, results)
    print(f"{recipe.name} {res['hash']} {args.tf} {cfg.costs}/{cfg.fill_rule}: {len(args.symbols)} symbol(s) in "
          f"{time.monotonic() - t0:.1f} s -> {out.as_posix()}"
          + (f" (masked Kronos run: bars end at the holdout start {_day(end)})" if end != args.end else ""))
    for name, s in res["splits"].items():
        print(f"  {name:<10} n {s['n']:>5}  avg R {_r(s['avg_r'])}  net avg R {_r(s['net_avg_r'])}")
    if args.open_holdout:
        print(f"  holdout opening #{rec['opening']} logged to {HOLDOUT_LEDGER.as_posix()}: bootstrap lower bound "
              f"(q {rec['q']:.4f}) {_r(rec['boot_lb'])}")
    return 0


def _load_named(path: Path):
    """The recipe at ``path``; ``ValueError`` also when its ``name`` is not the file stem (generated recipes are named
    ``e{E}-i{I}-{agent}-{k}.yaml`` with ``name`` = stem, and run files, the ledger and champions refer to that name)."""
    recipe = load_recipe(path)
    if recipe.name != path.stem:
        raise ValueError(f"{path}: name {recipe.name!r} must equal the file stem {path.stem!r}")
    return recipe


def cmd_validate(args: argparse.Namespace) -> int:
    errors = 0
    for raw in args.paths:
        try:
            recipe = _load_named(Path(raw))
        except (OSError, ValueError) as e:
            print(f"INVALID {e}", file=sys.stderr)
            errors += 1
            continue
        print(f"ok {Path(raw).as_posix()} {recipe.name} {recipe_hash(recipe)}")
    if errors:
        print(f"{errors} of {len(args.paths)} recipe(s) invalid", file=sys.stderr)
    return 1 if errors else 0


def cmd_batch(args: argparse.Namespace) -> int:
    """Every (recipe, TF) through the backtest's worker stage with the gate model (fills / through), over all symbols
    and the default window; one summary line per run; the batch JSON lists the run paths."""
    p = args.parser
    bad = [tf for tf in args.tfs if tf not in ENTRY_TFS]
    if bad:
        p.error(f"--tfs: unknown entry TF(s) {bad}; expected from {list(ENTRY_TFS)}")
    recipes, errors = [], []
    for raw in args.recipes:
        try:
            recipes.append((Path(raw), _load_named(Path(raw))))
        except (OSError, ValueError) as e:
            errors.append(str(e))
    if errors:
        p.error("invalid recipe(s), nothing run:\n" + "\n".join(errors))
    cfg_of = {tf: RunConfig(entry_tf=tf, costs=gate.GATE_COSTS, fill_rule=gate.GATE_FILL_RULE) for tf in args.tfs}
    start, symbols = _date_ms(DEFAULT_START), list(SYMBOLS)
    out_dir = Path(args.out_dir)
    runs, failures = [], []
    for path, recipe in recipes:                       # sequential over recipes; per-symbol workers inside
        h = recipe_hash(recipe)
        end = _data_end(recipe, _date_ms(DEFAULT_END), False)
        run_dir = Path(args.kronos_out_dir) if recipe_uses_kronos(recipe) else out_dir
        for tf in args.tfs:
            cfg, t0 = cfg_of[tf], time.monotonic()
            results, failed = _run_symbols(path, tf, symbols, cfg.fill_rule, start, end)
            if failed:
                failures.append({"recipe": path.as_posix(), "name": recipe.name, "hash": h, "tf": tf,
                                 "failed_symbols": failed})
                print(f"{recipe.name} {h} {tf}: FAILED ({len(failed)} worker(s): {', '.join(failed)}); no run written")
                continue
            res = run_result(recipe, cfg, results)
            out = run_dir / f"{recipe.name}__{h}__{tf}.json"
            _write_run(out, res, recipe, cfg, results)
            s, v = res["splits"]["search"], res["splits"]["validation"]
            print(f"{recipe.name} {h} {tf}: search n {s['n']} win {_pct(s['win_rate'])} net avg R {_r(s['net_avg_r'])} "
                  f"| validation n {v['n']} net avg R {_r(v['net_avg_r'])} | {time.monotonic() - t0:.0f} s "
                  f"-> {out.as_posix()}", flush=True)
            runs.append({"recipe": path.as_posix(), "name": recipe.name, "hash": h, "tf": tf, "run": out.as_posix(),
                         "end": _day(end)})
    batch = out_dir / f"batch-{recipes[0][1].name}-{len(recipes) * len(args.tfs)}.json"
    _write_json(batch, {"recipes": [p_.as_posix() for p_, _ in recipes], "tfs": args.tfs, "costs": gate.GATE_COSTS,
                        "fill_rule": gate.GATE_FILL_RULE, "symbols": symbols, "start": DEFAULT_START,
                        "end": DEFAULT_END, "runs": runs, "failures": failures})
    print(f"batch: {len(runs)} run(s) written, {len(failures)} failed -> {batch.as_posix()}")
    return 1 if failures else 0


def cmd_finish_iteration(args: argparse.Namespace) -> int:
    try:
        out = iterate.finish(args.epoch, args.iteration, Path(args.batch), Path(args.verdicts), Path(args.rationale))
    except iterate.Refused as e:
        args.parser.error(str(e))
    for r in out["rows"]:
        print(f"{r['recipe'].name} {r['track']}: auditor {r['verdict'] or '-'} promote {r['promote']}"
              + (" (new champion)" if r["selected"] else ""))
    print(f"report {out['report'].as_posix()}; champions after e{args.epoch}-i{args.iteration}:")
    print("\n".join(iterate.champion_table(out["champions"], out["old"])))
    return 0


def cmd_new_epoch(args: argparse.Namespace) -> int:
    try:
        st = iterate.new_epoch()
    except iterate.Refused as e:
        args.parser.error(str(e))
    print(f"new epoch: {iterate.STATE.as_posix()} = {json.dumps(st)}")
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
        promote, reasons = gate.decide(ch, champ, args.auditor, ch_path=args.challenger, champ_path=args.champion)
    except (KeyError, TypeError, ValueError) as e:     # a field the gate reads is missing or of the wrong type
        files = " / ".join(f"{flag} {path}" for flag, path in (("--challenger", args.challenger),
                                                               ("--champion", args.champion)) if path)
        p.error(f"{files}: not a run result ({type(e).__name__}: {e})")
    print(json.dumps({"promote": promote, "reasons": reasons}))
    return 0


def cmd_losses(args: argparse.Namespace) -> int:
    run = _read_run(args.parser, "RUN", args.run)
    try:
        out = losses.facts(run)
    except (KeyError, TypeError, ValueError) as e:
        args.parser.error(f"RUN {args.run}: {e}")
    print(json.dumps(ledger.json_safe(out), indent=1, allow_nan=False))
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

    v = sub.add_parser("validate", help="load recipes; exit 1 listing every error when one is invalid")
    v.add_argument("paths", nargs="+", metavar="PATH")
    v.set_defaults(func=cmd_validate, parser=v)

    d = sub.add_parser("diff", help="differing fields of two recipes")
    d.add_argument("a")
    d.add_argument("b")
    d.set_defaults(func=cmd_diff, parser=d)

    g = sub.add_parser("gate", help="promotion decision for a challenger run")
    g.add_argument("--challenger", required=True)
    g.add_argument("--champion")
    g.add_argument("--auditor", choices=gate.AUDITOR_VERDICTS, default="OK")
    g.set_defaults(func=cmd_gate, parser=g)

    ba = sub.add_parser("batch", help="backtest several recipes on several entry TFs (gate model) + a batch JSON")
    ba.add_argument("--recipes", type=_csv, required=True, metavar="CSV")
    ba.add_argument("--tfs", type=_csv, required=True, metavar="CSV")
    ba.add_argument("--out-dir", default=RUNS_DIR.as_posix())
    ba.add_argument("--kronos-out-dir", default=RUNS_KRONOS_DIR.as_posix(), help="run JSONs of Kronos recipes")
    ba.set_defaults(func=cmd_batch, parser=ba)

    fi = sub.add_parser("finish-iteration", help="gate a batch, append the ledger, update champions, write the report")
    fi.add_argument("--epoch", type=int, required=True)
    fi.add_argument("--iteration", type=int, required=True)
    fi.add_argument("--batch", required=True, metavar="BATCH.json")
    fi.add_argument("--verdicts", required=True, metavar="VERDICTS.json")
    fi.add_argument("--rationale", required=True, metavar="RATIONALE.md")
    fi.set_defaults(func=cmd_finish_iteration, parser=fi)

    ne = sub.add_parser("new-epoch", help="start the next epoch (research/state.json: epoch + 1, iteration 0)")
    ne.set_defaults(func=cmd_new_epoch, parser=ne)

    lo = sub.add_parser("losses", help="loss facts of a run's search trades as JSON")
    lo.add_argument("run", metavar="RUN.json")
    lo.set_defaults(func=cmd_losses, parser=lo)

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
