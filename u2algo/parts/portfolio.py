"""Part ``lifecycle.max_open_same_dir``: a cross-symbol cap on open positions per direction.

Not a step of the per-symbol bar loop (``u2algo.engine.core`` and ``positions`` stay per symbol, and ignore the key): a
post-pass over every symbol's ``SymbolResult`` of one (recipe, entry TF) run, applied once in
``u2algo.__main__._run_symbols`` (the worker stage of ``backtest`` and ``batch``), so every split, the Kronos gate
sidecar and a holdout opening see the same capped trades.

``cap_same_dir(results, cap)``: a symbol's positions are its closed trades, [``Trade.open_t``, ``Trade.close_t``)
(``close_t`` = open time of the closing entry bar), and its position still open at its last bar (``still_open``: the
``FILLED`` event without a ``CLOSED``; the backtest worker carries that one), [open_t, +inf). Every symbol's positions
are walked once, ordered by (open_t, symbol name) (a symbol's own order kept); candidate c is REFUSED when the ACCEPTED
positions a with a.dir == c.dir and a.open_t <= c.open_t < a.end already number >= cap, else ACCEPTED. A refused
position takes no slot. The end is exclusive: a position closing on bar T frees its slot for a fill on bar T, and a
zero-length one (``bars_held`` 0, close_t == open_t) blocks nobody. A decision for a fill opening at t reads only the
positions opened by t and whether they had closed by t (times of closed bars), never a later bar.

Output: new ``SymbolResult`` objects (the inputs are not mutated): ``trades`` = the symbol's accepted trades in their
order; ``funnel`` = its funnel plus ``CONCENTRATED`` = its refused positions (a refused still-open one included; the key
is absent when 0; ``FILLED``, ``SKIPPED`` and every other key stay as the per-symbol replay counted them); ``events`` =
its events without the ``FILLED`` / ``TP1`` / ``CLOSED`` of refused positions (same open_t and dir). ``cap`` None:
``results`` is returned unchanged.

Slot-effect approximation: the per-symbol simulation is NOT re-run. A refused fill's symbol stays busy in its own replay
while the refused position would have been open, so the limits it SKIPPED, or fills it could have taken, in that time
are not simulated.

The paper runner (``u2algo.runner``) replays one symbol at a time and cannot apply the cap: ``per_symbol_only`` refuses
a recipe that sets it (fail closed) rather than running it uncapped.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Optional

from u2algo.engine.core import SymbolResult
from u2algo.recipe import Recipe

CONCENTRATED = "CONCENTRATED"
_POSITION_EVENTS = ("FILLED", "TP1", "CLOSED")


def still_open(events: list) -> list:
    """The ``FILLED`` events without a ``CLOSED`` of the same (open_t, dir), in order: the position still open at the
    replay's last bar (at most one; a position stopped on its fill bar and a refill on that bar share the key, and the
    earlier ``FILLED`` is the closed one)."""
    closed = Counter((e["open_t"], e["dir"]) for e in events if e["kind"] == "CLOSED")
    out = []
    for e in events:
        if e["kind"] == "FILLED":
            k = (e["open_t"], e["dir"])
            if closed[k]:
                closed[k] -= 1
            else:
                out.append(e)
    return out


def cap_same_dir(results: dict, cap: Optional[int]) -> dict:
    """``results`` (symbol -> ``SymbolResult``) with at most ``cap`` accepted positions open per direction across the
    symbols (module docstring); ``cap`` None returns ``results`` itself."""
    if cap is None:
        return results
    walk = []                                        # (open_t, symbol, dir, end, trade index or None = still open)
    for sym, res in results.items():
        walk += [(t.open_t, sym, t.dir, t.close_t, k) for k, t in enumerate(res.trades)]
        walk += [(e["open_t"], sym, e["dir"], math.inf, None) for e in still_open(res.events)]
    walk.sort(key=lambda p: (p[0], p[1]))            # stable: a symbol's own order kept on a tie
    ends: dict[int, list] = {}                       # per dir: ends of the accepted positions still open
    gone = {sym: set() for sym in results}           # refused (open_t, dir)
    dropped = {sym: set() for sym in results}        # refused trade indices
    refused: Counter = Counter()
    for open_t, sym, d, end, k in walk:
        live = [x for x in ends.get(d, ()) if x > open_t]      # walk times only grow: an ended slot stays free
        if len(live) >= cap:
            refused[sym] += 1
            gone[sym].add((open_t, d))
            if k is not None:
                dropped[sym].add(k)
        else:
            live.append(end)
        ends[d] = live
    out = {}
    for sym, res in results.items():
        funnel = dict(res.funnel)
        if refused[sym]:
            funnel[CONCENTRATED] = refused[sym]
        out[sym] = SymbolResult([t for k, t in enumerate(res.trades) if k not in dropped[sym]], funnel,
                                [e for e in res.events
                                 if not (e["kind"] in _POSITION_EVENTS and (e["open_t"], e["dir"]) in gone[sym])])
    return out


def per_symbol_only(recipe: Recipe) -> None:
    """``ValueError`` when ``recipe`` sets ``lifecycle.max_open_same_dir``: a per-symbol replay (the paper runner, its
    drift report) cannot apply a cross-symbol cap and must not run the recipe uncapped."""
    cap = recipe.lifecycle.max_open_same_dir
    if cap is not None:
        raise ValueError(f"recipe {recipe.name!r} sets lifecycle.max_open_same_dir = {cap}, a cross-symbol cap that "
                         f"the per-symbol paper replay cannot apply; refusing to run it uncapped")
