"""Split metrics and the run result (spec §2.3–§2.5).

``summarize`` mirrors legacy ``summarize`` (wins = gross r > 0.05; ``total_r`` 0 and averages NaN when empty) with the
cost model of ``u2algo.engine.costs``. ``run_result`` is the run JSON: pooled and per-symbol summaries per split and the
SEARCH trades only — validation and holdout trades never leave memory; holdout summaries appear only when opened.
A Kronos run (``uses_kronos``) keeps pooled numbers only: ``search_trades`` and ``per_symbol`` are empty, because its
search split lies inside every other recipe's validation split (spec §2.1), which agents see pooled only. The gate's
bootstrap still needs its search trades' net R: ``search_net_r`` gives that list (floats only) for the gate-only sidecar
that ``u2algo.__main__`` writes beside the run (``u2algo.research.gate.sidecar_path``).
"""
from __future__ import annotations

import math
from collections import Counter

from u2algo.engine.core import RunConfig
from u2algo.engine.costs import cost_r
from u2algo.recipe import Recipe, recipe_hash
from u2algo.research.splits import assign, recipe_uses_kronos

WIN_R = 0.05


def summarize(trades: list, model: str) -> dict:
    n = len(trades)
    rs = [t.r for t in trades]
    net = [t.r - cost_r(t, model) for t in trades]
    wins = sum(1 for r in rs if r > WIN_R)
    return {"n": n, "wins": wins, "win_rate": wins / n if n else math.nan, "total_r": sum(rs),
            "avg_r": sum(rs) / n if n else math.nan, "net_avg_r": sum(net) / n if n else math.nan,
            "net_total_r": sum(net)}


def search_net_r(recipe: Recipe, cfg: RunConfig, results: dict) -> list[float]:
    """Net R of the search-split trades of ``results`` in open-time order (the order of ``run_result``'s
    ``search_trades``): the gate's bootstrap input, no symbol and no timestamp."""
    kronos = recipe_uses_kronos(recipe)
    search = [t for sym in sorted(results) for t in assign(results[sym].trades, kronos, False)["search"]]
    return [float(t.r - cost_r(t, cfg.costs)) for t in sorted(search, key=lambda t: (t.open_t, t.symbol))]


def run_result(recipe: Recipe, cfg: RunConfig, results: dict, open_holdout: bool = False) -> dict:
    """Run JSON for ``results`` (symbol -> ``SymbolResult``) of ``recipe`` under ``cfg``."""
    kronos = recipe_uses_kronos(recipe)
    pooled = assign([], kronos, open_holdout)
    per_symbol: dict[str, dict] = {}
    funnel: Counter = Counter()
    for sym in sorted(results):
        parts = assign(results[sym].trades, kronos, open_holdout)
        per_symbol[sym] = {k: summarize(v, cfg.costs) for k, v in parts.items()}
        for k, v in parts.items():
            pooled[k].extend(v)
        funnel.update(results[sym].funnel)
    search = [] if kronos else sorted(pooled["search"], key=lambda t: (t.open_t, t.symbol))
    return {"recipe": recipe.name, "hash": recipe_hash(recipe), "entry_tf": cfg.entry_tf, "costs": cfg.costs,
            "fill_rule": cfg.fill_rule, "uses_kronos": kronos,
            "splits": {k: summarize(v, cfg.costs) for k, v in pooled.items()},
            "search_trades": [{**t.to_dict(), "net_r": t.r - cost_r(t, cfg.costs)} for t in search],
            "per_symbol": {} if kronos else per_symbol, "funnel": dict(sorted(funnel.items()))}
