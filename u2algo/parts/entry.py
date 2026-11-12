"""Entry parts: the zone a resting limit is placed in, and the limit price inside it (``touch`` = near edge, ``ce`` =
midpoint).

- ``break_window_ob_bb`` (legacy ``_wick_emit``): unmitigated same-direction OB created, or still-respected opposite
  OB (breaker) mitigated, inside the HTF break candle's window; the one priced nearest the close on the pullback side.
- ``choch_ob`` (legacy ``_sweep_emit``): the CHoCH's own order block, unmitigated.
- ``pre_choch_fvg`` (legacy pin ``_arm``): the latest same-direction FVG detected between the setup anchor and the
  CHoCH break bar, unmitigated. With ``entry.fvg_body_min`` v set, that picked FVG is then checked: its middle candle m
  (``fvg_list`` [5], known at m + 1 <= break bar <= i, so closed) needs high - low > 0 and |close - open| >=
  v * (high - low), else no zone (``FVG_BODY_LT_MIN``; no fallback to an older FVG, a passing zone is unchanged).
- ``box_edge`` (H-e3-i1-seed-1; trigger ``squeeze_breakout``, structure ``none``): the setup's box, Zone(top =
  ``Setup.box_hi``, bot = ``Setup.box_lo``) — ``touch`` = the broken edge (box_hi for a long, box_lo for a short),
  ``ce`` = the box mid. Fixed when the trigger bar closed, so neither the chart nor bar i is read; no zone
  (``NO_BOX``) only for a setup carrying no box (nan), which a squeeze_breakout setup never is.
- ``level_reclaim`` (H-e3-i1-seed-2; trigger ``open_level_reclaim``, structure ``none``): the reclaimed open level to
  the deviation-wick extreme, long Zone(top = ``Setup.level``, bot = ``Setup.ext``), short Zone(top = ``Setup.ext``,
  bot = ``Setup.level``) — ``touch`` = the limit AT the reclaimed level, ``ce`` = the midpoint of level and wick
  extreme. Fixed when the trigger bar closed, so neither the chart nor bar i is read; no zone (``NO_LEVEL``) only for a
  setup whose level is nan, which an open_level_reclaim setup never is (kept so ``find_zone`` / ``miss_key`` stay
  total).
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
MISS = {"break_window_ob_bb": "NO_ZONE", "choch_ob": "NO_OB", "pre_choch_fvg": "NO_FVG", "box_edge": "NO_BOX",
        "level_reclaim": "NO_LEVEL"}
FVG_BODY_LT_MIN = "FVG_BODY_LT_MIN"     # pre_choch_fvg picked, but its middle candle fails entry.fvg_body_min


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


def _pick_fvg(ch: Chart, i: int, s: Setup, brk: Brk) -> Optional[tuple]:
    s_i = int(np.searchsorted(ch.t, s.anchor_t, side="left"))
    det = [f[0] for f in ch.fvg_list]               # detection bars, ascending
    return pick_fvg(ch.fvg_list[bisect_left(det, s_i):bisect_right(det, brk.idx)], s.dir, s_i, brk.idx, i)


def body_ok(ch: Chart, m: int, body_min: float) -> bool:
    """Chart bar m has a range and |close - open| >= body_min x (high - low) (either colour)."""
    rng = ch.h[m] - ch.l[m]
    return bool(rng > 0 and abs(ch.c[m] - ch.o[m]) >= body_min * rng)


def _pre_choch_fvg(ch: Chart, i: int, s: Setup, brk: Brk, cfg: Entry) -> Optional[Zone]:
    f = _pick_fvg(ch, i, s, brk)
    if f is None or (cfg.fvg_body_min is not None and not body_ok(ch, f[5], cfg.fvg_body_min)):
        return None
    return Zone(f[2], f[3], price_in(cfg.price, s.dir, f[2], f[3]))


def _box_edge(s: Setup, price: str) -> Optional[Zone]:
    if math.isnan(s.box_hi) or math.isnan(s.box_lo):
        return None
    return Zone(s.box_hi, s.box_lo, price_in(price, s.dir, s.box_hi, s.box_lo))


def _level_reclaim(s: Setup, price: str) -> Optional[Zone]:
    if math.isnan(s.level):
        return None
    top, bot = (s.level, s.ext) if s.dir == 1 else (s.ext, s.level)
    return Zone(top, bot, price_in(price, s.dir, top, bot))


def find_zone(cfg: Entry, ch: Chart, i: int, s: Setup, brk: Optional[Brk]) -> Optional[Zone]:
    """The entry zone at chart bar i, or None (funnel key ``miss_key``)."""
    if cfg.zone == "box_edge":
        return _box_edge(s, cfg.price)
    if cfg.zone == "level_reclaim":
        return _level_reclaim(s, cfg.price)
    if cfg.zone == "break_window_ob_bb":
        return _break_window(ch, i, s, cfg.price)
    if cfg.zone == "choch_ob":
        z = brk.ob
        if z is None or _mitigated_at(z, i):
            return None
        return Zone(z.top, z.bot, price_in(cfg.price, s.dir, z.top, z.bot))
    return _pre_choch_fvg(ch, i, s, brk, cfg)


def miss_key(cfg: Entry, ch: Chart, i: int, s: Setup, brk: Optional[Brk]) -> str:
    """Funnel key of a ``find_zone`` None: ``FVG_BODY_LT_MIN`` when ``entry.fvg_body_min`` rejected a picked FVG,
    else ``MISS[cfg.zone]``."""
    if cfg.zone == "pre_choch_fvg" and cfg.fvg_body_min is not None and _pick_fvg(ch, i, s, brk) is not None:
        return FVG_BODY_LT_MIN
    return MISS[cfg.zone]
