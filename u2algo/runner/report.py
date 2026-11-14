"""Paper reports (spec §3; plan C Task 2), read from the runner's state (``state/paper.sqlite``):

``python -m u2algo.runner report --daily [--date YYYY-MM-DD]`` — the paper trades closed on a UTC day (default: the
current one): n, wins, avg R and net R under the ``fills`` cost model (the gate's), then one line per trade. A trade
belongs to the day of its exit bar (``close_t``, the open time of the closing entry-TF bar): an exit happens inside that
bar, and a 3m / 5m / 15m bar never spans two UTC days. The exits of a day's last bar are emitted by the wake at
00:00:15 UTC the next day, so report a finished day after that. On the runner's first day the summary also counts
the trades of that day which its baseline wake replayed as history.

``python -m u2algo.runner report --forward --since YYYY-MM-DDTHH:MM`` — every closed paper trade whose fill bar
opened at or after ``--since`` (UTC; the time the arm started), summed like ``--daily``, with the forward-test bar
(design 2026-11-13: >= 30 closed trades with net avg R > 0, then above the control arm). ``--since`` excludes the
trades the baseline wake replayed as history: their fills lie before the runner started.

``python -m u2algo.runner report --drift [--days 7] --recipe PATH --tf TF [--symbols CSV]`` — the paper positions of
the last ``days`` days against a backtest replay of the same days, per symbol:

- Window: ``[end - days, end)``, ``end`` = the close of the symbol's last paper bar (its mark), so a stopped runner is
  compared on what it replayed; the window is printed. A symbol without a mark has no paper state.
- Backtest: ``run_symbol`` (``fills`` / ``through``, as the runner) on the bars closed by ``end`` from the research
  backtests' first day (``u2algo.__main__.DEFAULT_START``; 1d with ``worker.D1_WARMUP_MS`` more), loaded like
  ``python -m u2algo backtest`` loads them, i.e. the continuous history a backtest has and no paper window has. Its
  events in the window are projected onto positions by the same ``Store`` code as the runner's.
- Matching: positions opened in the window, by ``open_t`` (and symbol). Each mismatch is listed: ``paper only``,
  ``backtest only``, or ``differs`` with the fields that differ (``dir``, ``entry``, ``sl``, ``tp1``, ``tp2``,
  ``status``, ``r``, ``close_t``; floats within a relative 1e-9). A paper position left ``open`` whose backtest twin
  closed shows as ``differs`` on ``status``.
- Exit 1 when a symbol's replay failed (the others are still reported), else 0, mismatches or not.
- A recipe that sets the cross-symbol ``lifecycle.max_open_same_dir`` or ``filters.rel_strength`` is refused (exit 2):
  the per-symbol replay cannot apply it (``u2algo.parts.portfolio.per_symbol_only``).

The recipe and TF are arguments because the state does not record which champion wrote it (``docs/runner.md``).
"""
from __future__ import annotations

import argparse
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from u2algo.__main__ import DEFAULT_START, SYMBOLS, _csv, _date_ms
from u2algo.data import klines
from u2algo.engine.core import ENTRY_TFS, RunConfig, required_intervals, run_symbol
from u2algo.engine.costs import cost_r
from u2algo.engine.metrics import summarize
from u2algo.engine.positions import Trade
from u2algo.engine.worker import D1_WARMUP_MS
from u2algo.kronos.http import forecaster_for
from u2algo.parts.portfolio import per_symbol_only
from u2algo.recipe import Recipe, load_recipe
from u2algo.runner.paper import DAY_MS, Loader, _px, _utc
from u2algo.runner.state import DEFAULT_PATH, Store, id_of
from u2algo.timeframes import TF_MS

STATE = DEFAULT_PATH
COSTS = "fills"
DRIFT_DAYS = 7
FIELDS = ("dir", "entry", "sl", "tp1", "tp2", "status", "r", "close_t")
REL_TOL, ABS_TOL = 1e-9, 1e-12                     # float fields equal up to rounding (r can be 0.0)
log = logging.getLogger("u2algo.runner")


def now_ms() -> int:
    return int(time.time() * 1000)


def _r(x: Optional[float]) -> str:
    return "-" if x is None or x != x else f"{x:+.4f}"


def _side(d: int) -> str:
    return "LONG" if d == 1 else "SHORT"


# --- daily summary -----------------------------------------------------------------------------------------------

def daily(store: Store, day_ms: int) -> dict:
    """The paper trades whose exit bar opened in the UTC day ``[day_ms, day_ms + 1 day)``: ``{"day", "trades"
    (Trade, by exit bar then symbol)}`` plus ``u2algo.engine.metrics.summarize(trades, "fills")``."""
    trades = sorted((Trade.from_dict(e) for e in store.events()
                     if e["kind"] == "CLOSED" and day_ms <= e["t"] < day_ms + DAY_MS),
                    key=lambda t: (t.close_t, t.symbol))
    return {"day": day_ms, "trades": trades, **summarize(trades, COSTS)}


FORWARD_MIN_TRADES = 30


def forward(store: Store, since_ms: int) -> dict:
    """The closed paper trades whose fill bar opened at or after ``since_ms``: ``{"since", "trades" (by exit bar then
    symbol)}`` plus ``summarize(trades, "fills")``."""
    trades = sorted((Trade.from_dict(e) for e in store.events()
                     if e["kind"] == "CLOSED" and e["open_t"] >= since_ms),
                    key=lambda t: (t.close_t, t.symbol))
    return {"since": since_ms, "trades": trades, **summarize(trades, COSTS)}


def forward_verdict(n: int, net_avg_r: float) -> str:
    if n < FORWARD_MIN_TRADES:
        return f"WAIT (n {n}/{FORWARD_MIN_TRADES})"
    if net_avg_r > 0:
        return f"net avg R > 0 at n >= {FORWARD_MIN_TRADES}: compare with the control arm"
    return f"FAIL: net avg R <= 0 at n >= {FORWARD_MIN_TRADES}"


def forward_text(rep: dict) -> str:
    head = f"paper forward since {_utc(rep['since'])} UTC"
    if not rep["n"]:
        return f"{head}: no closed paper trades; {forward_verdict(0, 0.0)}"
    lines = [f"{head}: n {rep['n']}, wins {rep['wins']} ({100 * rep['win_rate']:.0f}%), avg R {_r(rep['avg_r'])}, "
             f"net avg R {_r(rep['net_avg_r'])} ({COSTS}); {forward_verdict(rep['n'], rep['net_avg_r'])}"]
    for t in rep["trades"]:
        lines.append(f"  {t.symbol} {_side(t.dir)} fill bar {_utc(t.open_t)}, exit bar {_utc(t.close_t)} UTC: "
                     f"{_r(t.r)} R ({t.why}), net {_r(t.r - cost_r(t, COSTS))} R")
    return "\n".join(lines)


def daily_text(rep: dict) -> str:
    day = _utc(rep["day"])[:10]
    if not rep["n"]:
        return f"paper daily {day} UTC: no closed paper trades"
    lines = [f"paper daily {day} UTC: n {rep['n']}, wins {rep['wins']} ({100 * rep['win_rate']:.0f}%), avg R "
             f"{_r(rep['avg_r'])}, net R {_r(rep['net_total_r'])} ({COSTS}; net avg R {_r(rep['net_avg_r'])})"]
    for t in rep["trades"]:
        lines.append(f"  {t.symbol} {_side(t.dir)} fill bar {_utc(t.open_t)}, exit bar {_utc(t.close_t)} UTC: "
                     f"{_r(t.r)} R ({t.why}), net {_r(t.r - cost_r(t, COSTS))} R")
    return "\n".join(lines)


# --- drift report ------------------------------------------------------------------------------------------------

def _backtest_positions(recipe: Recipe, cfg: RunConfig, symbol: str, start: int, end: int,
                        loader: Loader) -> list[dict]:
    """The positions opened in ``[start, end)`` of a backtest replay of ``symbol`` (module docstring)."""
    first = _date_ms(DEFAULT_START)
    data = {}
    for iv in required_intervals(recipe, cfg.entry_tf):
        lo = first - D1_WARMUP_MS if iv == "1d" else first
        df = loader(symbol, iv, lo, end)
        data[iv] = df[(df.index >= lo) & (df.index + TF_MS[iv] <= end)]
        if data[iv].empty:
            raise RuntimeError(f"no closed {iv} bars in [{_utc(lo)}, {_utc(end)}) UTC")
    events = [{"id": id_of(symbol, e), "symbol": symbol, **e}
              for e in run_symbol(recipe, cfg, data, symbol, forecaster=forecaster_for(recipe)).events
              if e["t"] >= start]
    replay = Store(":memory:")
    try:
        replay.record(symbol, events, end - TF_MS[cfg.entry_tf])
        return [p for p in replay.positions() if p["open_t"] >= start]
    finally:
        replay.close()


def _same(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    return a == b


def _compare(symbol: str, paper: list[dict], backtest: list[dict]) -> tuple[int, list[dict]]:
    """(matched, mismatches by open time) of two position lists of one symbol, matched by ``open_t``."""
    p, b = {x["open_t"]: x for x in paper}, {x["open_t"]: x for x in backtest}
    matched, mismatches = 0, []
    for t in sorted(p.keys() | b.keys()):
        if t not in b:
            what, fields, row = "paper only", {}, p[t]
        elif t not in p:
            what, fields, row = "backtest only", {}, b[t]
        else:
            fields = {f: (p[t][f], b[t][f]) for f in FIELDS if not _same(p[t][f], b[t][f])}
            if not fields:
                matched += 1
                continue
            what, row = "differs", p[t]
        mismatches.append({"symbol": symbol, "open_t": t, "dir": row["dir"], "what": what, "fields": fields,
                           "position": row})
    return matched, mismatches


def drift(recipe: Recipe, entry_tf: str, symbols: list[str], days: int, store: Store, loader: Loader) -> list[dict]:
    """Per symbol, in order: ``{"symbol", "mark", "error"}`` (``mark`` None: no paper state; ``error``: the replay
    failed) plus, when compared, ``start``, ``end``, ``paper`` / ``backtest`` (positions in the window), ``matched``
    and ``mismatches`` (``{"symbol", "open_t", "dir", "what", "fields": {field: (paper, backtest)}, "position"}``)."""
    cfg, rows = RunConfig(entry_tf=entry_tf), []
    for symbol in symbols:
        mark = store.mark(symbol)
        row = {"symbol": symbol, "mark": mark, "error": None}
        rows.append(row)
        if mark is None:
            continue
        end = mark + TF_MS[entry_tf]
        start = end - days * DAY_MS
        try:
            backtest = _backtest_positions(recipe, cfg, symbol, start, end, loader)
        except Exception as e:  # noqa: BLE001 — one symbol must not stop the report; listed and exit 1
            log.error("%s: drift replay failed: %s: %s", symbol, type(e).__name__, e, exc_info=True)
            row["error"] = f"{type(e).__name__}: {e}"
            continue
        paper = [p for p in store.positions() if p["symbol"] == symbol and p["open_t"] >= start]
        matched, mismatches = _compare(symbol, paper, backtest)
        row.update(start=start, end=end, paper=len(paper), backtest=len(backtest), matched=matched,
                   mismatches=mismatches)
    return rows


def _value(field: str, v) -> str:
    if v is None:
        return "-"
    if field == "r":
        return _r(v)
    if field == "close_t":
        return _utc(v)
    if field == "dir":
        return _side(v)
    return v if isinstance(v, str) else _px(v)


def _mismatch_text(m: dict) -> str:
    head = f"  {m['symbol']} {_utc(m['open_t'])} {_side(m['dir'])} {m['what']}"
    if m["what"] == "differs":
        return head + ": " + "; ".join(f"{f} {_value(f, a)} / {_value(f, b)}" for f, (a, b) in m["fields"].items())
    p = m["position"]
    return head + f": {p['status']}, entry {_value('entry', p['entry'])}, r {_value('r', p['r'])}"


def drift_text(rows: list[dict], recipe_name: str, entry_tf: str, days: int) -> str:
    lines = [f"paper vs backtest drift: {recipe_name} {entry_tf}, the last {days} days of each symbol's paper state; "
             f"backtest = run_symbol ({COSTS} / through) from {DEFAULT_START}; fields as paper / backtest"]
    matched = mismatched = 0
    for row in rows:
        s = row["symbol"]
        if row["mark"] is None:
            lines.append(f"{s}: no paper state (the runner never replayed it)")
        elif row["error"] is not None:
            lines.append(f"{s}: backtest replay failed: {row['error']}")
        else:
            lines.append(f"{s} [{_utc(row['start'])}, {_utc(row['end'])}) UTC: paper {row['paper']}, backtest "
                         f"{row['backtest']}, matched {row['matched']}, mismatches {len(row['mismatches'])}")
            lines += [_mismatch_text(m) for m in row["mismatches"]]
            matched, mismatched = matched + row["matched"], mismatched + len(row["mismatches"])
    lines.append(f"total: matched {matched}, mismatches {mismatched}")
    return "\n".join(lines)


# --- CLI ---------------------------------------------------------------------------------------------------------

def _days(s: str) -> int:
    try:
        n = int(s)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"expected a whole number of days >= 1, got {s!r}")
    return n


def _since_ms(s: str) -> int:
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return int(datetime.strptime(s, fmt).replace(tzinfo=timezone.utc).timestamp() * 1000)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"expected YYYY-MM-DDTHH:MM or YYYY-MM-DD (UTC), got {s!r}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m u2algo.runner report", description=__doc__.split("\n\n")[0])
    kind = ap.add_mutually_exclusive_group(required=True)
    kind.add_argument("--daily", action="store_true", help="closed paper trades of a UTC day")
    kind.add_argument("--drift", action="store_true", help="paper positions vs a backtest replay of the same days")
    kind.add_argument("--forward", action="store_true", help="closed paper trades filled since --since, vs the bar")
    ap.add_argument("--since", type=_since_ms, metavar="YYYY-MM-DDTHH:MM", help="--forward: the arm's start (UTC)")
    ap.add_argument("--date", type=_date_ms, metavar="YYYY-MM-DD", help="--daily: the UTC day (default: today)")
    ap.add_argument("--days", type=_days, default=DRIFT_DAYS, help=f"--drift: window length (default {DRIFT_DAYS})")
    ap.add_argument("--recipe", help="--drift: the recipe the runner ran")
    ap.add_argument("--tf", choices=ENTRY_TFS, help="--drift: the runner's entry TF")
    ap.add_argument("--symbols", type=_csv, default=list(SYMBOLS), metavar="CSV",
                    help="--drift (default: the runner's 10 coins)")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    recipe = None
    if args.forward and args.since is None:
        ap.error("--forward needs --since (the arm's start, UTC)")
    if args.drift:
        if not (args.recipe and args.tf):
            ap.error("--drift needs --recipe and --tf (the champion the runner ran)")
        try:
            recipe = load_recipe(Path(args.recipe))
            per_symbol_only(recipe)                  # the drift replay is per symbol: a capped recipe fails closed
        except (OSError, ValueError) as e:
            ap.error(str(e))
    if not STATE.is_file():
        ap.error(f"no paper state at {STATE.as_posix()}: run the paper runner from this directory first")
    store = Store(STATE)
    try:
        if args.daily:
            day = args.date if args.date is not None else now_ms() // DAY_MS * DAY_MS
            print(daily_text(daily(store, day)))
            return 0
        if args.forward:
            print(forward_text(forward(store, args.since)))
            return 0
        rows = drift(recipe, args.tf, args.symbols, args.days, store, klines.load)
    finally:
        store.close()
    print(drift_text(rows, recipe.name, args.tf, args.days))
    return 1 if any(r["error"] for r in rows) else 0
