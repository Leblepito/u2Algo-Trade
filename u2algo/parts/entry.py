"""Entry parts: the zone a resting limit is placed in, and the limit price inside it (``touch`` = near edge, ``ce`` =
midpoint).

- ``break_window_ob_bb`` (legacy ``_wick_emit``): unmitigated same-direction OB created, or still-respected opposite
  OB (breaker) mitigated, inside the HTF break candle's window; the one priced nearest the close on the pullback side.
- ``choch_ob`` (legacy ``_sweep_emit``): the CHoCH's own order block, unmitigated.
- ``pre_choch_fvg`` (legacy pin ``_arm``): the latest same-direction FVG detected between the setup anchor and the
  CHoCH break bar, unmitigated.
"""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from typing import NamedTuple, Optional

import numpy as np

from u2algo.legacy.ict_pin_fvg_eval import pick_fvg
from u2algo.legacy.ict_sweep_eval import LIVE_WINDOW, Brk, Chart, _bb_alive, _mitigated_at
from u2algo.parts.trigger import Setup
from u2algo.recipe import Entry

WICK_LOOKBACK = 991      # Pine f_mpaEmit: zones whose window bar lies within the last 991 chart bars
MISS = {"break_window_ob_bb": "NO_ZONE", "choch_ob": "NO_OB", "pre_choch_fvg": "NO_FVG"}


class Zone(NamedTuple):
    top: float
    bot: float
    px: float           # limit price


def price_in(price: str, dir: int, top: float, bot: float) -> float:
    return (top + bot) / 2.0 if price == "ce" else (top if dir == 1 else bot)


def _break_window(ch: Chart, i: int, s: Setup, price: str) -> Optional[Zone]:
    d, cl = s.dir, ch.c[i]
    bt, btc = s.window
    lo_i = max(0, i - WICK_LOOKBACK)

    def in_win(idx: int) -> bool:
        return lo_i <= idx <= i and bt <= ch.t[idx] < btc

    best, best_px = None, math.nan
    for ob, od in ch.obs:
        if ob.created_idx > i or ob.created_idx < i - LIVE_WINDOW:
            continue
        ok = (od == d and not _mitigated_at(ob, i) and in_win(ob.created_idx)) or \
             (od == -d and _mitigated_at(ob, i) and in_win(ob.mitigated_idx) and _bb_alive(ch, ob, d, i))
        if not ok:
            continue
        px = price_in(price, d, ob.top, ob.bot)
        if ((px < cl) if d == 1 else (px > cl)) and (math.isnan(best_px) or abs(cl - px) < abs(cl - best_px)):
            best, best_px = ob, px
    return None if best is None else Zone(best.top, best.bot, best_px)


def _pre_choch_fvg(ch: Chart, i: int, s: Setup, brk: Brk, price: str) -> Optional[Zone]:
    s_i = int(np.searchsorted(ch.t, s.anchor_t, side="left"))
    det = [f[0] for f in ch.fvg_list]               # detection bars, ascending
    f = pick_fvg(ch.fvg_list[bisect_left(det, s_i):bisect_right(det, brk.idx)], s.dir, s_i, brk.idx, i)
    return None if f is None else Zone(f[2], f[3], price_in(price, s.dir, f[2], f[3]))


def find_zone(cfg: Entry, ch: Chart, i: int, s: Setup, brk: Optional[Brk]) -> Optional[Zone]:
    """The entry zone at chart bar i, or None (funnel key ``MISS[cfg.zone]``)."""
    if cfg.zone == "break_window_ob_bb":
        return _break_window(ch, i, s, cfg.price)
    if cfg.zone == "choch_ob":
        z = brk.ob
        if z is None or _mitigated_at(z, i):
            return None
        return Zone(z.top, z.bot, price_in(cfg.price, s.dir, z.top, z.bot))
    return _pre_choch_fvg(ch, i, s, brk, cfg.price)
