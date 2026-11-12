"""Loss facts of one run (``python -m u2algo losses RUN.json``): the evidence the ``loss-analyst`` turns into loss
categories and hypotheses, and the ``orchestrator`` ranks by ``loss_share`` (``.claude/agents/``, ``docs/agents.md``).

Only ``search_trades`` are read (the run JSON never holds validation or holdout trades); a run whose ``splits`` has a
``holdout`` key (a holdout opening) is refused, as is a run written before the trade facts existed.

Definitions (also printed under ``definitions``):
- winner: gross ``r`` > 0.05 (``u2algo.engine.metrics.WIN_R``, the run JSON's ``wins``); loser: every other trade.
- ``loss_share``: losers in the group / all losers of the search split (null when the split has no loser).
- ``net_r``: gross ``r`` minus the run's cost model in R (``fills`` for gate runs); ``avg_cost_r`` = mean(r − net_r).
- risk % = |entry − sl| · 100 / entry (the stop distance; cost in R grows as it shrinks).

Output keys (JSON; undefined averages / medians / shares are null):
- ``run``: {recipe, hash, entry_tf, costs, fill_rule, uses_kronos} copied from the run.
- ``definitions``: the definitions above as text.
- ``all`` and every value of the ``by_*`` maps is a group:
  {n, winners, losers, loss_share, avg_r, avg_net_r, avg_cost_r, net_total_r}.
- ``by_why``: exit reason (SL, BE, TP1, TP2, TRAIL, SESSION_END, MAX_HOLD; those present, sorted).
- ``by_dir``: ``long`` / ``short``.
- ``by_hour_utc``: ``00-08`` / ``08-16`` / ``16-24`` from the trade's ``hour_utc`` (UTC hour of the fill bar's open).
- ``by_bias_1d``: ``with`` (bias_1d == dir) / ``against`` (bias_1d == −dir) / ``none`` (bias 0: undefined, or the recipe
  has no 1d bias filter).
- ``by_symbol``: symbol, sorted. ``by_month``: UTC ``YYYY-MM`` of ``open_t``, sorted.
- ``by_risk_pct``: ``<0.25`` / ``0.25-0.5`` / ``0.5-1`` / ``1-2`` / ``>=2`` (each bucket includes its lower edge).
- ``reached_1r_then_lost``: {losers, loss_share} of losers with ``mfe_r`` >= 1.0.
- ``never_worked``: {losers, loss_share} of losers with ``mfe_r`` < 0.3.
- ``median_bars_held``: {winners, losers}.
- ``same_day_multi_symbol_losers``: {groups, losers, loss_share}: (UTC day of ``open_t``, dir) groups whose losers sit on
  >= 2 symbols, and the losers in them.
- ``funnel``: the run's arming funnel, copied (SEEN, ARMED, RR_LT_MIN, NO_TARGET, MISSED, EXPIRED, CHOCH_TIMEOUT, ...).

Trade fields used (written by the engine, ``u2algo.engine.positions.Trade``): symbol, dir, open_t, entry, sl, r, net_r,
why, mfe_r, bars_held, bias_1d, hour_utc (mae_r is checked for presence: it is part of the same per-trade facts).
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime, timezone

from u2algo.engine.metrics import WIN_R

REACHED_1R = 1.0
NEVER_WORKED = 0.3
HOUR_BUCKETS = (("00-08", 8), ("08-16", 16), ("16-24", 24))
RISK_BUCKETS = (("<0.25", 0.25), ("0.25-0.5", 0.5), ("0.5-1", 1.0), ("1-2", 2.0), (">=2", float("inf")))
HEADER = ("recipe", "hash", "entry_tf", "costs", "fill_rule", "uses_kronos")
TRADE_KEYS = ("symbol", "dir", "open_t", "entry", "sl", "r", "net_r", "why", "mae_r", "mfe_r", "bars_held", "bias_1d",
              "hour_utc")
DAY_MS = 86_400_000
DEFINITIONS = {
    "winner": f"gross r > {WIN_R} (the run JSON's wins)",
    "loser": f"gross r <= {WIN_R} (every trade that is not a winner)",
    "loss_share": "losers in the group / all losers of the search split",
    "avg_cost_r": "mean of r - net_r (cost model of the run, in R)",
    "risk_pct": "|entry - sl| * 100 / entry",
    "reached_1r_then_lost": f"losers with mfe_r >= {REACHED_1R}",
    "never_worked": f"losers with mfe_r < {NEVER_WORKED}",
    "same_day_multi_symbol_losers": "(UTC day of open_t, dir) groups whose losers are on >= 2 symbols",
}


def _is_win(t: dict) -> bool:
    return t["r"] > WIN_R


def _mean(xs: list):
    return sum(xs) / len(xs) if xs else None


def _share(k: int, total: int):
    return k / total if total else None


def _group(trades: list, all_losers: int) -> dict:
    losers = sum(1 for t in trades if not _is_win(t))
    return {"n": len(trades), "winners": len(trades) - losers, "losers": losers,
            "loss_share": _share(losers, all_losers), "avg_r": _mean([t["r"] for t in trades]),
            "avg_net_r": _mean([t["net_r"] for t in trades]),
            "avg_cost_r": _mean([t["r"] - t["net_r"] for t in trades]),
            "net_total_r": sum(t["net_r"] for t in trades)}


def _by(trades: list, key, all_losers: int, order=None) -> dict:
    groups = defaultdict(list)
    for t in trades:
        groups[key(t)].append(t)
    names = order if order is not None else sorted(groups)
    return {k: _group(groups.get(k, []), all_losers) for k in names}


def _hour_bucket(t: dict) -> str:
    return next(name for name, hi in HOUR_BUCKETS if t["hour_utc"] < hi)


def _bias(t: dict) -> str:
    return "none" if t["bias_1d"] == 0 else ("with" if t["bias_1d"] == t["dir"] else "against")


def _risk_bucket(t: dict) -> str:
    pct = abs(t["entry"] - t["sl"]) * 100 / t["entry"]
    return next(name for name, hi in RISK_BUCKETS if pct < hi)


def _month(t: dict) -> str:
    return datetime.fromtimestamp(t["open_t"] / 1000, timezone.utc).strftime("%Y-%m")


def _median(xs: list):
    return statistics.median(xs) if xs else None


def _check(run: dict) -> list:
    if "holdout" in run.get("splits", {}):
        raise ValueError("run has a holdout split (a holdout opening): agents never read those runs")
    missing = [k for k in (*HEADER, "search_trades", "funnel") if k not in run]
    if missing:
        raise ValueError(f"not a run JSON: missing key(s) {missing}")
    trades = run["search_trades"]
    lacking = sorted({k for t in trades for k in TRADE_KEYS if k not in t}, key=TRADE_KEYS.index)
    if lacking:
        raise ValueError(f"search_trades lack {lacking}: the run predates the per-trade facts; re-run "
                         f"`python -m u2algo backtest` (or `batch`) for this recipe and TF")
    return trades


def facts(run: dict) -> dict:
    """Loss facts over ``run["search_trades"]`` (module docstring); ``ValueError`` for holdout or pre-facts runs."""
    trades = _check(run)
    losers = [t for t in trades if not _is_win(t)]
    n_l = len(losers)
    clusters = defaultdict(list)
    for t in losers:
        clusters[(t["open_t"] // DAY_MS, t["dir"])].append(t)
    multi = [g for g in clusters.values() if len({t["symbol"] for t in g}) >= 2]
    reached = sum(1 for t in losers if t["mfe_r"] >= REACHED_1R)
    never = sum(1 for t in losers if t["mfe_r"] < NEVER_WORKED)
    return {
        "run": {k: run[k] for k in HEADER},
        "definitions": dict(DEFINITIONS),
        "all": _group(trades, n_l),
        "by_why": _by(trades, lambda t: t["why"], n_l),
        "by_dir": _by(trades, lambda t: "long" if t["dir"] == 1 else "short", n_l, ("long", "short")),
        "by_hour_utc": _by(trades, _hour_bucket, n_l, [name for name, _ in HOUR_BUCKETS]),
        "by_bias_1d": _by(trades, _bias, n_l, ("with", "against", "none")),
        "by_symbol": _by(trades, lambda t: t["symbol"], n_l),
        "by_month": _by(trades, _month, n_l),
        "by_risk_pct": _by(trades, _risk_bucket, n_l, [name for name, _ in RISK_BUCKETS]),
        "reached_1r_then_lost": {"losers": reached, "loss_share": _share(reached, n_l)},
        "never_worked": {"losers": never, "loss_share": _share(never, n_l)},
        "median_bars_held": {"winners": _median([t["bars_held"] for t in trades if _is_win(t)]),
                             "losers": _median([t["bars_held"] for t in losers])},
        "same_day_multi_symbol_losers": {"groups": len(multi), "losers": sum(len(g) for g in multi),
                                         "loss_share": _share(sum(len(g) for g in multi), n_l)},
        "funnel": dict(run["funnel"]),
    }
