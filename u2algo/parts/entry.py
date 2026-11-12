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

``entry.leg_discount`` ``{lo, hi}`` (H-e3-i2-3m-2 / H-e3-i2-15m-1; ``not_discount``): the limit z.px, fixed at arming on
entry bar i (which reads close[i], so bar i is closed), must retrace lo .. hi (inclusive) of the last impulse leg:
retr = (leg_high - z.px) / (leg_high - leg_low) for a long, (z.px - leg_low) / (leg_high - leg_low) for a short; else
``NOT_DISCOUNT``, fail-closed for a NaN leg end, leg_high <= leg_low or a missing swing. The leg (``impulse_leg``):
- structure 'choch' (zones choch_ob / pre_choch_fvg): long leg_low = Setup.ext, leg_high = max(ch.h[s_i .. i]), s_i =
  the first entry bar opening at/after Setup.anchor_t (as ``_pick_fvg``), i the arming (CHoCH) bar; short leg_high =
  Setup.ext, leg_low = min(ch.l[s_i .. i]).
- zone break_window_ob_bb (htf_wick / bos_displacement, structure none; ``htf_legs`` of the trigger.tf frame): k = the
  trigger.tf bar opening at Setup.window[0] (the break bar); long leg_low = l[j - swing_len] of the latest j <= k with
  legacy ``leg_changes(high, low, swing_len)[j] == +1`` (the htf_wicks swing-low state at the break bar), leg_high =
  max high of the trigger.tf bars k .. m, m = the last one closed by bar i's close (open + tf <= t[i] + entry TF, the
  ``filters.atr_regime`` convention); short leg_high = h[j - swing_len] of the latest -1, leg_low = min low k .. m.
Only closed bars are read.

``entry.retest`` (H-e3-i6-3m-1 / H-e3-i6-5m-2; any zone): the armed limit is a ``RetestCand`` keeping the zone's top /
bot, with ``touched`` / ``confirmed`` false. Near edge = top for a long, bot for a short; far edge = bot / top. On each
closed entry bar i after arming, an unconfirmed cand does not fill; ``retest_step``: bar i reaching the near edge
(``reached``, the fill test and fill_rule) sets touched; a close beyond the far edge (long close < bot, short close >
top) cancels it, ``ZONE_BROKEN``; else a bar that reached the near edge and closed strictly beyond it in the trade
direction (long close > top, short close < bot; equal is no rejection) sets confirmed, and the limit (unchanged) can
fill from bar i + 1 within the same expiry. A touched cand still unconfirmed when the expiry / MISSED / BIAS_FLIP check
ends it counts ``NO_REJECTION`` (``retest_end_key``); an untouched or confirmed one keeps the base key. Bar i is read
only after its close.
"""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd

from u2algo.engine.positions import reached
from u2algo.legacy.ict_pin_fvg_eval import pick_fvg
from u2algo.legacy.ict_sweep_eval import LIVE_WINDOW, Brk, Cand, Chart, _bb_alive, _mitigated_at, leg_changes
from u2algo.parts.trigger import Setup
from u2algo.recipe import Entry, LegDiscount

WICK_LOOKBACK = 991      # Pine f_mpaEmit: zones whose window bar lies within the last 991 chart bars
MISS = {"break_window_ob_bb": "NO_ZONE", "choch_ob": "NO_OB", "pre_choch_fvg": "NO_FVG", "box_edge": "NO_BOX",
        "level_reclaim": "NO_LEVEL"}
FVG_BODY_LT_MIN = "FVG_BODY_LT_MIN"     # pre_choch_fvg picked, but its middle candle fails entry.fvg_body_min
NOT_DISCOUNT = "NOT_DISCOUNT"           # entry.leg_discount: the limit's retracement of the impulse leg is outside it
ZONE_BROKEN = "ZONE_BROKEN"             # entry.retest: a close beyond the zone's far edge before the rejection
NO_REJECTION = "NO_REJECTION"           # entry.retest: touched, ended by expiry / TP1 / bias flip before a rejection
_NO_LEG = (math.nan, math.nan)


class Zone(NamedTuple):
    top: float
    bot: float
    px: float           # limit price


class HtfLegs(NamedTuple):
    """The trigger.tf frame of the break_window_ob_bb leg: bar opens, closes (open + tf), highs, lows and, per bar k,
    the swing low / high state as of k (``htf_legs``)."""
    t: np.ndarray
    close: np.ndarray
    h: np.ndarray
    l: np.ndarray
    swing_lo: np.ndarray
    swing_hi: np.ndarray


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


def htf_legs(df: pd.DataFrame, size: int, tf_ms: int) -> HtfLegs:
    """``HtfLegs`` of ``df``: swing_lo[k] = l[j - size] of the last j <= k with legacy ``leg_changes(h, l, size)[j]``
    == +1, swing_hi[k] = h[j - size] of the last -1 (nan before the first) — the swing state legacy ``htf_wicks``
    holds at bar k; it reads bars 0 .. k only."""
    t = df.index.to_numpy(dtype=np.int64)
    h, l = (df[k].to_numpy(dtype=float) for k in ("high", "low"))
    ch = leg_changes(h, l, size)
    lo, hi = np.full(len(t), np.nan), np.full(len(t), np.nan)
    sl = sh = math.nan
    for j in range(len(t)):
        if ch[j] == 1:
            sl = l[j - size]
        elif ch[j] == -1:
            sh = h[j - size]
        lo[j], hi[j] = sl, sh
    return HtfLegs(t, t + tf_ms, h, l, lo, hi)


def _choch_leg(ch: Chart, i: int, s: Setup) -> tuple[float, float]:
    s_i = int(np.searchsorted(ch.t, s.anchor_t, side="left"))         # as _pick_fvg
    if s_i > i:
        return _NO_LEG
    if s.dir == 1:
        return float(s.ext), float(np.max(ch.h[s_i:i + 1]))
    return float(np.min(ch.l[s_i:i + 1])), float(s.ext)


def _break_leg(legs: HtfLegs, s: Setup, t_close: int) -> tuple[float, float]:
    if not s.window:
        return _NO_LEG
    k = int(np.searchsorted(legs.t, s.window[0]))
    m = int(np.searchsorted(legs.close, t_close, side="right")) - 1   # the last trigger.tf bar closed by t_close
    if k >= len(legs.t) or legs.t[k] != s.window[0] or m < k:
        return _NO_LEG
    if s.dir == 1:
        return float(legs.swing_lo[k]), float(np.max(legs.h[k:m + 1]))
    return float(np.min(legs.l[k:m + 1])), float(legs.swing_hi[k])


def impulse_leg(cfg: Entry, ch: Chart, i: int, s: Setup, legs: Optional[HtfLegs], t_close: int) -> tuple[float, float]:
    """(leg_low, leg_high) of setup s armed on entry bar i closing at ``t_close``: zone break_window_ob_bb on ``legs``
    (its trigger.tf frame), every other leg zone (structure choch) on the entry chart; nan when undefined."""
    return _break_leg(legs, s, t_close) if cfg.zone == "break_window_ob_bb" else _choch_leg(ch, i, s)


def retracement(dir: int, px: float, leg_lo: float, leg_hi: float) -> float:
    """How far ``px`` lies back from the leg's end: long (leg_hi - px), short (px - leg_lo), over leg_hi - leg_lo; nan
    when leg_hi <= leg_lo or a leg end is NaN."""
    if not leg_hi > leg_lo:
        return math.nan
    return ((leg_hi - px) if dir == 1 else (px - leg_lo)) / (leg_hi - leg_lo)


def not_discount(cfg: Optional[LegDiscount], dir: int, px: float, leg_lo: float, leg_hi: float) -> Optional[str]:
    """``NOT_DISCOUNT`` when ``cfg`` is set and ``retracement`` is not in [cfg.lo, cfg.hi] (a nan never is), else None
    (arms)."""
    if cfg is None:
        return None
    return None if cfg.lo <= retracement(dir, px, leg_lo, leg_hi) <= cfg.hi else NOT_DISCOUNT


@dataclass(kw_only=True)
class RetestCand(Cand):
    """A resting limit of an ``entry.retest`` recipe: the zone's edges and its rejection state."""
    top: float
    bot: float
    touched: bool = False
    confirmed: bool = False


def retest_step(cd: RetestCand, high: float, low: float, close: float, fill_rule: str) -> bool:
    """One closed entry bar of the unconfirmed ``cd``: sets ``touched`` when the bar reaches the near edge, then True
    (``ZONE_BROKEN``) for a close beyond the far edge, else sets ``confirmed`` when the bar reached the near edge and
    closed strictly beyond it in the trade direction; False."""
    near, far = (cd.top, cd.bot) if cd.dir == 1 else (cd.bot, cd.top)
    touch = bool(reached(cd.dir == -1, high, low, near, fill_rule))
    cd.touched = cd.touched or touch
    if (close < far) if cd.dir == 1 else (close > far):
        return True
    cd.confirmed = touch and bool((close > near) if cd.dir == 1 else (close < near))
    return False


def retest_end_key(cd: Cand, key: str) -> str:
    """The funnel key of a cand ended by the expiry / MISSED / BIAS_FLIP check ``key``: ``NO_REJECTION`` for a touched,
    unconfirmed ``RetestCand``, else ``key``."""
    return NO_REJECTION if isinstance(cd, RetestCand) and cd.touched and not cd.confirmed else key


def miss_key(cfg: Entry, ch: Chart, i: int, s: Setup, brk: Optional[Brk]) -> str:
    """Funnel key of a ``find_zone`` None: ``FVG_BODY_LT_MIN`` when ``entry.fvg_body_min`` rejected a picked FVG,
    else ``MISS[cfg.zone]``."""
    if cfg.zone == "pre_choch_fvg" and cfg.fvg_body_min is not None and _pick_fvg(ch, i, s, brk) is not None:
        return FVG_BODY_LT_MIN
    return MISS[cfg.zone]
