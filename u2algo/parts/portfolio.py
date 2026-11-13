"""Parts ``filters.rel_strength`` and ``lifecycle.max_open_same_dir``: cross-symbol post-passes.

Not steps of the per-symbol bar loop (``u2algo.engine.core`` and ``positions`` stay per symbol, and ignore both keys):
post-passes over every symbol's ``SymbolResult`` of one (recipe, entry TF) run, applied once in
``u2algo.__main__._run_symbols`` (the worker stage of ``backtest`` and ``batch``) in a fixed order, ``rel_strength``
first, then ``cap_same_dir`` (rank, then cap: a WEAK_RS-dropped fill takes no slot), so every split, the Kronos gate
sidecar and a holdout opening see the same trades.

``rel_strength(results, cfg, closes_1h)``: ``closes_1h`` = {symbol: 1h close Series indexed by bar open time, ms} of
every symbol of the run (``u2algo.data.klines.load``: the run window plus lookback_h + 1 h of warm-up). The candidates
are the positions cap_same_dir walks: each symbol's closed trades and its still-open ``FILLED`` (``still_open``), keyed
by (open_t, dir). For a candidate opening at open_t, L = floor(open_t / 1h) * 1h - 1h, the open time of the last 1h bar
closed at or before open_t (the 1h bar containing the fill and every later bar are never read); every symbol of
``closes_1h`` with closes at both L and L - lookback_h h gets ret = close[L] / close[L - lookback_h h] - 1 (a missing
bar, a NaN close or an earlier close <= 0 leaves the symbol out), and those symbols are ranked by (ret desc, symbol name
asc). A long is KEPT iff its symbol is among the first ``top_k``, a short iff among the last ``bottom_k``; otherwise it
is DROPPED, also when its own symbol has no ret (fail closed).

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
``results`` is returned unchanged. ``rel_strength`` outputs the same way: kept trades in their order, the funnel plus
``WEAK_RS`` = the symbol's dropped positions (a dropped still-open one included; absent when 0; every other key as the
per-symbol replay counted it), events without those of dropped positions; ``cfg`` None returns ``results`` itself.

Slot-effect approximation (both passes): the per-symbol simulation is NOT re-run. A refused or dropped fill's symbol
stays busy in its own replay while that position would have been open, so the limits it SKIPPED, or fills it could have
taken, in that time are not simulated.

The paper runner (``u2algo.runner``) replays one symbol at a time and can apply neither pass: ``per_symbol_only``
refuses a recipe that sets either key (fail closed) rather than running it uncapped or unfiltered.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Optional

from u2algo.engine.core import SymbolResult
from u2algo.recipe import Recipe, RelStrength
from u2algo.timeframes import TF_MS

CONCENTRATED = "CONCENTRATED"
WEAK_RS = "WEAK_RS"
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


def _ret(closes: dict, t: int, lookback_ms: int) -> Optional[float]:
    """close[t] / close[t - lookback_ms] - 1 from one symbol's {open time: close}; None when a bar is missing, a close
    is NaN or the earlier close is <= 0."""
    a, b = closes.get(t), closes.get(t - lookback_ms)
    if a is None or b is None or not b > 0:
        return None
    r = a / b - 1.0
    return r if math.isfinite(r) else None


def rel_strength(results: dict, cfg: Optional[RelStrength], closes_1h: dict) -> dict:
    """``results`` (symbol -> ``SymbolResult``) without the positions whose symbol is not among the ``cfg.top_k``
    strongest (longs) / ``cfg.bottom_k`` weakest (shorts) over the 1h closes before their fill hour (module docstring);
    ``cfg`` None returns ``results`` itself."""
    if cfg is None:
        return results
    hour, lookback = TF_MS["1h"], cfg.lookback_h * TF_MS["1h"]
    closes = {s: dict(zip(c.index.astype("int64").tolist(), c.astype("float64").tolist()))
              for s, c in closes_1h.items()}
    ranks: dict[int, dict] = {}                      # L -> {symbol: rank}, 0 = the strongest

    def kept(sym: str, open_t: int, d: int) -> bool:
        last = open_t // hour * hour - hour          # L: the last 1h bar closed at or before open_t
        if last not in ranks:
            rets = [(r, s) for s in closes if (r := _ret(closes[s], last, lookback)) is not None]
            ranks[last] = {s: k for k, (_, s) in enumerate(sorted(rets, key=lambda x: (-x[0], x[1])))}
        rank = ranks[last]
        if sym not in rank:                          # no ret of its own: fail closed
            return False
        return rank[sym] < cfg.top_k if d == 1 else rank[sym] >= len(rank) - cfg.bottom_k

    out = {}
    for sym, res in results.items():
        opened = still_open(res.events)
        gone = {(p.open_t, p.dir) for p in res.trades if not kept(sym, p.open_t, p.dir)}
        gone |= {(e["open_t"], e["dir"]) for e in opened if not kept(sym, e["open_t"], e["dir"])}
        trades = [t for t in res.trades if (t.open_t, t.dir) not in gone]
        dropped = len(res.trades) - len(trades) + sum((e["open_t"], e["dir"]) in gone for e in opened)
        funnel = dict(res.funnel)
        if dropped:
            funnel[WEAK_RS] = dropped
        out[sym] = SymbolResult(trades, funnel, [e for e in res.events if not (
            e["kind"] in _POSITION_EVENTS and (e["open_t"], e["dir"]) in gone)])
    return out


def per_symbol_only(recipe: Recipe) -> None:
    """``ValueError`` when ``recipe`` sets ``lifecycle.max_open_same_dir`` or ``filters.rel_strength``: a per-symbol
    replay (the paper runner, its drift report) cannot apply a cross-symbol pass and must not run the recipe without
    it."""
    cap = recipe.lifecycle.max_open_same_dir
    if cap is not None:
        raise ValueError(f"recipe {recipe.name!r} sets lifecycle.max_open_same_dir = {cap}, a cross-symbol cap that "
                         f"the per-symbol paper replay cannot apply; refusing to run it uncapped")
    if recipe.filters.rel_strength is not None:
        raise ValueError(f"recipe {recipe.name!r} sets filters.rel_strength, a cross-symbol ranking that the "
                         f"per-symbol paper replay cannot apply; refusing to run it unfiltered")
