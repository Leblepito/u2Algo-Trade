"""Trigger parts: higher-TF events turned into setups stamped on the entry-TF bars where they become known.

- ``htf_wick``  legacy ``htf_wicks`` (Pine f_mpaHtf): structure break, then a small-body rejection-wick candle.
- ``htf_sweep`` legacy ``htf_sweeps`` (Pine f_sweepHtf): wick beyond an unswept swing, close back inside.
- ``pin_sweep`` legacy pin ``build_setups``: pin candle → same-direction sweep inside it → FVG displacement.
  ``trigger.sweep_vol_mult`` (H-e2-i2-3m-1; efloud_reference_videos_analysis.md:309-312 step 3 'Volume spike on sweep
  candle', :364 'volume > 2x average'), set: after sw = the earliest same-direction sweep inside the pin (the unchanged
  legacy pick) and before the displacement, with df_sw = data[sweep_tf or entry_tf] and j = the row of sw.t in df_sw,
  the pin needs volume[j] >= sweep_vol_mult · mean(volume[j - 20 .. j - 1]) (``VOL_SMA_LEN`` = 20 rows, a constant:
  SMA(volume, 20) of the sweep_tf rows closed before the sweep candle opens; the sweep candle lies inside the pin, so it
  has closed when the pin registers; sweep_tf = trigger.tf makes it the pin bar itself). Fail-closed: fewer than 20
  rows before j, a NaN volume in the window (or on row j) or a mean <= 0 fails. A failing pin emits no setup and counts
  ``NO_VOL_SPIKE`` (so never NO_SWEEP / NO_15M_FVG / DISP_TAKEN); no later sweep of the pin is tried, so the setups are
  a subset of the key-null ones. Null: volume is not read.
- ``asian_range_sweep`` (H-e2-i1-seed-2): the Asian range of the UTC day swept in the London window, close back
  inside — the §4.2 reversal reading (efloud_reference_videos_analysis.md:311, :316): wick above the Asian high + close
  back inside → short, below the low → long. Fixed clock, not recipe keys (efloud_trade_agents_team.md:294, :299-300):
  ASIA = [0, 8) h UTC, LONDON = [8, 13) h UTC, hour = (t // 1 h) % 24 of the bar open. Per UTC day D, on the closed
  ``trigger.tf`` bars (<= 1h, ``u2algo.recipe``): range = max(high) / min(low) of the bars of D opening in ASIA, defined
  only when all 8 h / trigger.tf of them are present and high > low. Each bar k of D opening in LONDON: SHORT when
  high > range high and close < range high, LONG when low < range low and close > range low (strict; both → the short,
  as htf_sweeps). Every qualifying bar is a setup in the htf_sweep shape (key = anchor_t = t[k], ext = its high / low,
  level = the swept range side); no once-per-day state (a later one replaces / takes an earlier pending one in the
  engine). Funnel, per day D with at least one bar opening in LONDON: ``NO_ASIAN_RANGE`` (no range; D emits nothing),
  ``NO_MANIPULATION`` (a range, no qualifying bar). The range is complete at 08:00, before any LONDON bar opens.
- ``bos_displacement`` (H-e2-i5-15m-2; mpa_youtube_analysis.md:58 'Breakout Candle | Large body candle (>1.5x ATR)
  closing beyond key level'): on the closed ``trigger.tf`` bars k, (1) the break is the legacy ``htf_wicks`` break rule
  (``bos_breaks``; ict_sweep_eval.py:170-187: ``leg_changes(h, l, swing_len)`` sets the last confirmed swing high
  sh = h[i - swing_len] / low sl = l[i - swing_len] and clears its broken flag; bar k breaks up when c[k] > sh, not
  (c[k-1] > sh) and sh not yet broken, down when c[k] < sl, not (c[k-1] < sl) and sl not yet broken; both on one bar
  → the short; BOS and CHoCH alike, no trend-state filter), (2) the break candle is a displacement (``displaced``):
  |c[k] - o[k]| > DISP_MULT · mean(h[j] - l[j], j = k - DISP_SMA_LEN .. k - 1) (constants 1.5 and 14, not recipe
  keys), fail-closed for fewer than 14 rows before k, a NaN in the window or on bar k, or a mean <= 0. A passing break
  is a setup in the htf_wick shape: dir = the break direction, key = t[k], ext = l[k] (long) / h[k] (short),
  anchor_t = t[k] + trigger.tf (the candle's close), window = (t[k], t[k] + trigger.tf) (the break candle's window, as
  htf_wick's (bt, btc), read by zone ``break_window_ob_bb``), registered on the entry bar opening exactly at the
  candle's close (none → dropped). Funnel, per trigger.tf bar whose close lies within the entry data (t[0] <= close <
  t[-1] + entry TF, the bars whose setup could register): ``NO_BOS`` (no break), ``NO_DISPLACEMENT`` (a break failing
  (2); it still consumes the swing). Only bars closed by the registration bar's open are read. H-e2-i5-5m-1 uses the
  same kind (tf 1h) with structure ``choch`` and zone ``pre_choch_fvg`` (the CHoCH search starts at anchor_t).
- ``prior_day_deviation`` (H-e2-i7-15m-1, S2 range play; efloud_reference_videos_analysis.md:150 'Range Deviation +
  Reclaim + LTF CHoCH'): on the closed ``trigger.tf`` bars (shorter than 1d, dividing 1d; ``u2algo.recipe``), per UTC
  day D (d0 = D · 1d) with at least one bar opening in [d0, d0 + 1d): PDH = max(high), PDL = min(low) of the bars
  opening in [d0 - 1d, d0), defined only when all 1d / trigger.tf of them are present on the exact grid and PDH > PDL
  (a NaN fails). Each bar k of D: SHORT when high > PDH and close < PDH, LONG when low < PDL and close > PDL (strict;
  both → the short, as htf_sweeps). Every qualifying bar is a setup in the htf_sweep shape (key = anchor_t = t[k],
  ext = its high / low, level = the swept PDH / PDL) that also carries range_hi = PDH and range_lo = PDL (nan for every
  other kind), read by the tp pool tags RANGE_EQ / RANGE_EXT (``u2algo.parts.tp.range_levels``); no once-per-day state
  (a later one replaces / takes an earlier pending one in the engine). Funnel, per UTC day D with at least one
  trigger.tf bar: ``NO_PRIOR_RANGE`` (no range — the first day of the data always; D emits nothing), ``NO_DEVIATION``
  (a range, no qualifying bar). The range is complete at d0, before any bar of D opens.
- ``squeeze_breakout`` (H-e3-i1-seed-1, S3 volatility compression -> expansion; efloud_trade_agents_team.md:149
  'BREAKOUT: ATR spike + vol spike + structure break post-consolidation'): on df = the closed ``trigger.tf`` bars,
  ratio = ``u2algo.parts.filters.regime_ratio(df, 14, 500)`` (``SQUEEZE_ATR_LEN`` / ``SQUEEZE_MEDIAN_LEN``: the e2-i6
  atr_regime constants, not recipe keys), N = ``trigger.box_bars``, W(k) = rows k - N .. k - 1, box_hi(k) / box_lo(k)
  = max high / min low over W(k). Row b is a box break when b >= N, every ratio in W(b) < ``squeeze_ratio`` (NaN
  fails), box_hi(b) > box_lo(b) and close[b] > box_hi(b) or < box_lo(b); volume is not read for it. Each trigger.tf bar
  k whose close lies in [t[0], t[-1] + entry TF) counts, in this order: ``NO_SQUEEZE`` (k < N, a ratio in W(k) NaN or
  >= squeeze_ratio, a NaN high / low in W(k), box_hi <= box_lo, or a box break among the rows of W(k): only the first
  close outside a box counts, a break failing the volume test uses the box up too), ``NO_BREAK`` (box_lo <= close[k]
  <= box_hi, or close[k] NaN), ``VOL_LT_MULT`` (not ``_vol_spike(volume, k, vol_mult)``: VOL_SMA_LEN 20 trigger.tf
  rows before k, fail-closed), else a setup: dir = +1 when close[k] > box_hi else -1, key = t[k], ext = low[k] (long)
  / high[k] (short), level = box_lo (long) / box_hi (short) — the opposite box edge, sl anchor ``level`` — and the box
  (box_hi, box_lo) (nan for every other kind), anchor_t = t[k] + trigger.tf, registered on the entry bar opening
  exactly at t[k] + trigger.tf (none → dropped, never SEEN); no break window. Only bars closed by the registration
  bar's open are read.
- ``open_level_reclaim`` (H-e3-i1-seed-2, c1-patterns; efloud_trade_agents_team.md Agent C1 '1. RECLAIM/WICK REJECTION':
  'Candle wicks beyond level -> closes back inside', Agent S2 'TIER 1 - Institutional: MO, WO, PWO'): the levels of a
  closed ``trigger.tf`` bar k (``open_levels``), read from the trigger.tf frame only, for the tags of
  ``trigger.levels``: WO = open of the bar opening exactly at the UTC week start containing t[k] (Monday 00:00;
  1970-01-05 00:00 is one), PWO = open of the bar opening exactly 7 d before that, MO = open of the bar opening exactly
  at 00:00 UTC on the 1st of t[k]'s UTC month; a level whose bar is missing from the frame (gap / data start) or has a
  NaN open is undefined. All of them open at or before t[k]. Bar k (o, h, l, c): long candidates = defined L with l < L
  < min(o, c) (L inside the lower wick: the candle came from above, traded through L, closed back above), short
  candidates = defined L with max(o, c) < L < h (strict). A side passes with a candidate and, ``trigger.wick_mult`` set,
  its deviation wick (long min(o, c) - l, short h - max(o, c)) >= wick_mult x |c - o| (null: no wick rule). Short passes
  -> SHORT (both sides → the short, as htf_sweeps), else long passes -> LONG: a setup in the htf_sweep shape (key =
  anchor_t = t[k], ext = l[k] / h[k], level = the passing side's candidate nearest the body: the highest long / lowest
  short candidate), registered on the entry bar opening exactly at t[k] + trigger.tf (``_bar_at``; none → dropped, never
  SEEN); no once-per-level state. Funnel, one key per trigger.tf bar whose close lies in [t[0], t[-1] + entry TF) (as
  bos_displacement), in order: ``NO_OPEN_LEVEL`` (no tag of ``levels`` defined), ``NO_DEVIATION`` (no defined level
  strictly inside (l, h); a NaN o / h / l / c too, fail-closed), ``NO_RECLAIM`` (a level inside (l, h), none strictly
  inside a wick: the body crossed every one), ``WICK_LT_MIN`` (wick_mult set: a level inside a wick, but every such
  side's wick < wick_mult x body); a passing bar counts nothing here (the engine counts SEEN).
HTF events register on the entry bar that opens exactly at their visibility time (legacy dict lookup by bar open); pin
outcomes on the first entry bar whose close is at/after the deciding candle's close.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from u2algo.nan_eq import nan_safe_eq, nan_safe_hash
from u2algo.legacy.ict_pin_fvg_eval import NEVER, fvg_displacement, pin_bars
from u2algo.legacy.ict_sweep_eval import htf_sweeps, htf_wicks, leg_changes
from u2algo.parts.filters import regime_ratio
from u2algo.recipe import Trigger
from u2algo.timeframes import TF_MS

ASIA_H = (0, 8)          # ACCUMULATION, UTC hours [start, end): efloud_trade_agents_team.md:294
LONDON_H = (8, 13)       # MANIPULATION, UTC hours [start, end): efloud_trade_agents_team.md:299-300
NO_ASIAN_RANGE = "NO_ASIAN_RANGE"
NO_MANIPULATION = "NO_MANIPULATION"
NO_VOL_SPIKE = "NO_VOL_SPIKE"
VOL_SMA_LEN = 20         # trigger.sweep_vol_mult baseline: SMA(volume, 20) of the sweep_tf rows before the sweep candle
NO_BOS = "NO_BOS"
NO_DISPLACEMENT = "NO_DISPLACEMENT"
DISP_MULT = 1.5          # bos_displacement: body > 1.5 x SMA(high - low, 14) (mpa_youtube_analysis.md:58)
DISP_SMA_LEN = 14        # rows of trigger.tf before the break candle
NO_PRIOR_RANGE = "NO_PRIOR_RANGE"
NO_DEVIATION = "NO_DEVIATION"
NO_SQUEEZE = "NO_SQUEEZE"
NO_BREAK = "NO_BREAK"
VOL_LT_MULT = "VOL_LT_MULT"
SQUEEZE_ATR_LEN = 14     # squeeze_breakout: ratio = RMA ATR(14) over its median on the 500 trigger.tf rows before
SQUEEZE_MEDIAN_LEN = 500  # (regime_ratio; the e2-i6 atr_regime values)
NO_OPEN_LEVEL = "NO_OPEN_LEVEL"
NO_RECLAIM = "NO_RECLAIM"
WICK_LT_MIN = "WICK_LT_MIN"
_HOUR, _DAY = TF_MS["1h"], TF_MS["1d"]
_WEEK = 7 * _DAY
_MONDAY = 4 * _DAY        # 1970-01-05 00:00 UTC, a Monday: UTC weeks start at _MONDAY + n * _WEEK


@dataclass(frozen=True)
class Setup:
    dir: int
    key: int            # trigger identity → candidate trig_t (wick: break bar, sweep: sweep bar, pin: pin bar open)
    ext: float          # trigger extreme: TAKEN level, SL anchor "ext"
    anchor_t: int       # CHoCH / FVG search starts at the first entry bar opening at/after this time
    reg_i: int          # entry bar where the setup registers (SEEN; replaces an older same-direction pending setup)
    act_i: int          # first entry bar of the structure stage
    win_i: int          # entry bar from which the CHoCH window counts
    level: float = math.nan    # swept swing level (htf_sweep), SL anchor "level"
    window: tuple = ()  # (bt, btc) HTF break-candle window, zone break_window_ob_bb (htf_wick, bos_displacement)
    fail: str = ""      # pin: "NO_15M_FVG" | "DISP_TAKEN", counted at fail_i
    fail_i: int = -1
    # prior_day_deviation: the prior UTC day's high / low, tp pool RANGE_EQ / RANGE_EXT; compared, but left out of the
    # repr so every other kind's setups print as before (tests/test_part_sweep_vol_mult.py pins a digest of the repr)
    range_hi: float = field(default=math.nan, repr=False)
    range_lo: float = field(default=math.nan, repr=False)
    # squeeze_breakout: the broken box's high / low (nan for every other kind); out of the repr as range_hi / range_lo
    box_hi: float = field(default=math.nan, repr=False)
    box_lo: float = field(default=math.nan, repr=False)

    # NaN marks an absent field: NaN-safe so equal setups stay equal on Python 3.13+ (u2algo.nan_eq)
    __eq__ = nan_safe_eq
    __hash__ = nan_safe_hash


def _bar_at(t: np.ndarray, at: int) -> Optional[int]:
    k = int(np.searchsorted(t, at))
    return k if k < len(t) and t[k] == at else None


def _known_i(t: np.ndarray, close_t: int, tf_ms: int) -> int:
    """First entry bar whose close (open + tf_ms) is at/after close_t (legacy ``known_i``, which hard-codes 5m)."""
    return int(np.searchsorted(t, close_t - tf_ms, side="left"))


def _wick_setups(trig: Trigger, t: np.ndarray, data: dict) -> list:
    out = []
    for w in htf_wicks(data[trig.tf], trig.swing_len, TF_MS[trig.tf], trig.wait_bars, trig.body_max, trig.wick_mult,
                       trig.wick_min):
        i = _bar_at(t, w.visible_t)
        if i is not None:
            out.append(Setup(w.dir, w.bt, w.ext, w.wt, i, i, i, window=(w.bt, w.btc)))
    return out


def _sweep_setups(trig: Trigger, t: np.ndarray, data: dict) -> list:
    out = []
    for s in htf_sweeps(data[trig.tf], trig.swing_len, TF_MS[trig.tf])[0]:
        i = _bar_at(t, s.visible_t)
        if i is not None:
            out.append(Setup(s.dir, s.t, s.ext, s.t, i, i, i, level=s.level))
    return out


def _vol_spike(v: np.ndarray, j: int, mult: float) -> bool:
    """``trigger.sweep_vol_mult``: v[j] >= mult · mean(v[j - VOL_SMA_LEN .. j - 1]); False (fail-closed) for fewer than
    VOL_SMA_LEN rows before j, a NaN in the window or a mean <= 0 (a NaN v[j] compares False)."""
    if j < VOL_SMA_LEN:
        return False
    base = v[j - VOL_SMA_LEN:j]
    if np.isnan(base).any():
        return False
    mean = float(base.mean())
    return mean > 0 and bool(v[j] >= mult * mean)


def _pin_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """Port of legacy pin ``build_setups`` with the entry TF instead of 5m and the pin TF instead of 1h; a set
    ``trigger.sweep_vol_mult`` drops pins whose earliest sweep has no volume spike (module docstring)."""
    tf, pin_ms = TF_MS[entry_tf], TF_MS[trig.tf]
    sw_tf = trig.sweep_tf or entry_tf
    df_sw, sw_ms = data[sw_tf], TF_MS[sw_tf]
    sweeps = htf_sweeps(df_sw, trig.swing_len, sw_ms)[0]
    sw_t = [s.t for s in sweeps]
    t_sw = df_sw.index.to_numpy(dtype=np.int64)
    o, h, l, c = (df_sw[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    vol = None if trig.sweep_vol_mult is None else df_sw["volume"].to_numpy(dtype=float)
    out = []
    for pin in pin_bars(data[trig.tf], trig.body_max, trig.wick_mult, trig.wick_min):
        if pin.t + pin_ms - tf < t[0] or pin.t + pin_ms > t[-1] + tf:
            continue                                         # pin closes outside the entry data
        funnel["PINS"] += 1
        hits = [s for s in sweeps[bisect_left(sw_t, pin.t):bisect_left(sw_t, pin.t + pin_ms)] if s.dir == pin.dir]
        if not hits:
            funnel["NO_SWEEP"] += 1
            continue
        sw = min(hits, key=lambda s: s.t)                    # earliest sweep inside the pin (legacy sweep_in_pin)
        j = int(np.searchsorted(t_sw, sw.t))                 # the sweep candle's row in df_sw
        if vol is not None and not _vol_spike(vol, j, trig.sweep_vol_mult):
            funnel[NO_VOL_SPIKE] += 1                        # pure filter: no later sweep of the pin is tried
            continue
        ext = pin.low if pin.dir == 1 else pin.high
        k, why = fvg_displacement(o, h, l, c, j, pin.dir, ext, trig.disp_bars)
        reg = _known_i(t, pin.t + pin_ms, tf)
        dk = _known_i(t, int(t_sw[k]) + sw_ms, tf)
        if why:
            out.append(Setup(pin.dir, pin.t, ext, sw.t, reg, NEVER, NEVER, fail=why, fail_i=max(reg, dk)))
        else:
            out.append(Setup(pin.dir, pin.t, ext, sw.t, reg, max(reg, dk), dk))
    return out


def _asian_setups(trig: Trigger, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """``asian_range_sweep`` (module docstring); each setup registers on the entry bar opening exactly at its bar's
    close t[k] + trigger.tf (``_bar_at``; none → dropped, as htf_sweep)."""
    df, ms = data[trig.tf], TF_MS[trig.tf]
    tt = df.index.to_numpy(dtype=np.int64)
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    hour = (tt // _HOUR) % 24
    n_asia = (ASIA_H[1] - ASIA_H[0]) * _HOUR // ms
    out = []
    for day in np.unique(tt[(hour >= LONDON_H[0]) & (hour < LONDON_H[1])] // _DAY):
        d0 = int(day) * _DAY
        a0, a1, m0, m1 = (int(x) for x in np.searchsorted(tt, [d0 + hh * _HOUR for hh in (*ASIA_H, *LONDON_H)]))
        complete = np.array_equal(tt[a0:a1], d0 + ASIA_H[0] * _HOUR + ms * np.arange(n_asia, dtype=np.int64))
        hi, lo = (h[a0:a1].max(), l[a0:a1].min()) if complete else (math.nan, math.nan)
        if not hi > lo:                                  # incomplete, zero height (or NaN prices): no range
            funnel[NO_ASIAN_RANGE] += 1
            continue
        hit = False
        for k in range(m0, m1):
            if h[k] > hi and c[k] < hi:
                d, ext, level = -1, h[k], hi
            elif l[k] < lo and c[k] > lo:
                d, ext, level = 1, l[k], lo
            else:
                continue
            hit = True
            i = _bar_at(t, int(tt[k]) + ms)
            if i is not None:
                out.append(Setup(d, int(tt[k]), float(ext), int(tt[k]), i, i, i, level=float(level)))
        if not hit:
            funnel[NO_MANIPULATION] += 1
    return out


def _prior_day_setups(trig: Trigger, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """``prior_day_deviation`` (module docstring); each setup registers on the entry bar opening exactly at its bar's
    close t[k] + trigger.tf (``_bar_at``; none → dropped, as htf_sweep)."""
    df, ms = data[trig.tf], TF_MS[trig.tf]
    tt = df.index.to_numpy(dtype=np.int64)
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    n_day = _DAY // ms
    out = []
    for day in np.unique(tt // _DAY):
        d0 = int(day) * _DAY
        p0, k0, k1 = (int(x) for x in np.searchsorted(tt, [d0 - _DAY, d0, d0 + _DAY]))
        complete = np.array_equal(tt[p0:k0], d0 - _DAY + ms * np.arange(n_day, dtype=np.int64))
        hi, lo = (h[p0:k0].max(), l[p0:k0].min()) if complete else (math.nan, math.nan)
        if not hi > lo:                                  # incomplete, zero height (or NaN prices): no range
            funnel[NO_PRIOR_RANGE] += 1
            continue
        hit = False
        for k in range(k0, k1):
            if h[k] > hi and c[k] < hi:
                d, ext, level = -1, h[k], hi
            elif l[k] < lo and c[k] > lo:
                d, ext, level = 1, l[k], lo
            else:
                continue
            hit = True
            i = _bar_at(t, int(tt[k]) + ms)
            if i is not None:
                out.append(Setup(d, int(tt[k]), float(ext), int(tt[k]), i, i, i, level=float(level),
                                 range_hi=float(hi), range_lo=float(lo)))
        if not hit:
            funnel[NO_DEVIATION] += 1
    return out


def bos_breaks(df: pd.DataFrame, size: int) -> np.ndarray:
    """Per bar of ``df``: +1 / -1 where the close breaks the last confirmed, still unbroken swing high / low, else 0 —
    the break rule of legacy ``htf_wicks`` (ict_sweep_eval.py:170-187, its ``brk``; both on one bar → -1)."""
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    ch = leg_changes(h, l, size)
    sh = sl = math.nan
    shx = slx = False
    out = np.zeros(len(df), dtype=int)
    for i in range(len(df)):
        if ch[i] == 1:
            sl, slx = l[i - size], False
        elif ch[i] == -1:
            sh, shx = h[i - size], False
        pc = c[i - 1] if i else math.nan
        if not math.isnan(sh) and c[i] > sh and not (pc > sh) and not shx:
            shx, out[i] = True, 1
        if not math.isnan(sl) and c[i] < sl and not (pc < sl) and not slx:
            slx, out[i] = True, -1
    return out


def displaced(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, k: int) -> bool:
    """|c[k] - o[k]| > DISP_MULT · mean(h[j] - l[j], j = k - DISP_SMA_LEN .. k - 1); False (fail-closed) for fewer than
    DISP_SMA_LEN rows before k, a NaN in the window or on bar k, or a mean <= 0."""
    if k < DISP_SMA_LEN or np.isnan([o[k], h[k], l[k], c[k]]).any():
        return False
    rng = h[k - DISP_SMA_LEN:k] - l[k - DISP_SMA_LEN:k]
    if np.isnan(rng).any():
        return False
    mean = float(rng.mean())
    return mean > 0 and bool(abs(c[k] - o[k]) > DISP_MULT * mean)


def _bos_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """``bos_displacement`` (module docstring): the trigger.tf bars whose close lies in [t[0], t[-1] + entry TF) are
    counted (NO_BOS / NO_DISPLACEMENT) or emit a setup on the entry bar opening at their close (``_bar_at``)."""
    if not len(t):
        return []
    df, ms = data[trig.tf], TF_MS[trig.tf]
    tt = df.index.to_numpy(dtype=np.int64)
    o, h, l, c = (df[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    brk = bos_breaks(df, trig.swing_len)
    k0, k1 = np.searchsorted(tt + ms, [int(t[0]), int(t[-1]) + TF_MS[entry_tf]], side="left")
    out = []
    for k in range(int(k0), int(k1)):
        d = int(brk[k])
        if not d:
            funnel[NO_BOS] += 1
        elif not displaced(o, h, l, c, k):
            funnel[NO_DISPLACEMENT] += 1
        else:
            bt, btc = int(tt[k]), int(tt[k]) + ms
            i = _bar_at(t, btc)
            if i is not None:
                out.append(Setup(d, bt, float(l[k] if d == 1 else h[k]), btc, i, i, i, window=(bt, btc)))
    return out


def squeeze_boxes(df: pd.DataFrame, n: int, squeeze_ratio: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per row b of ``df``: box_hi(b), box_lo(b) = max high / min low of rows b - n .. b - 1 (nan for b < n or a NaN in
    them), and ok(b): b >= n, every ``regime_ratio`` of those rows < squeeze_ratio (NaN fails) and box_hi > box_lo."""
    m = len(df)
    hi, lo, ok = np.full(m, np.nan), np.full(m, np.nan), np.zeros(m, dtype=bool)
    if m <= n:
        return hi, lo, ok
    h, l = (df[k].to_numpy(dtype=float) for k in ("high", "low"))
    squeezed = regime_ratio(df, SQUEEZE_ATR_LEN, SQUEEZE_MEDIAN_LEN) < squeeze_ratio      # NaN compares False
    hi[n:] = sliding_window_view(h, n)[:-1].max(axis=1)         # window j = rows j .. j + n - 1 = W(j + n)
    lo[n:] = sliding_window_view(l, n)[:-1].min(axis=1)         # a NaN propagates: hi > lo fails below
    ok[n:] = sliding_window_view(squeezed, n)[:-1].all(axis=1) & (hi[n:] > lo[n:])
    return hi, lo, ok


def _squeeze_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """``squeeze_breakout`` (module docstring): the trigger.tf bars whose close lies in [t[0], t[-1] + entry TF) are
    counted (NO_SQUEEZE / NO_BREAK / VOL_LT_MULT) or emit a setup on the entry bar opening at their close
    (``_bar_at``)."""
    if not len(t):
        return []
    df, ms, n = data[trig.tf], TF_MS[trig.tf], trig.box_bars
    tt = df.index.to_numpy(dtype=np.int64)
    h, l, c, v = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close", "volume"))
    hi, lo, ok = squeeze_boxes(df, n, trig.squeeze_ratio)
    brk = ok & ((c > hi) | (c < lo))                            # box breaks (volume not read)
    n_brk = np.concatenate(([0], np.cumsum(brk)))               # n_brk[k] = box breaks in rows 0 .. k - 1
    k0, k1 = np.searchsorted(tt + ms, [int(t[0]), int(t[-1]) + TF_MS[entry_tf]], side="left")
    out = []
    for k in range(int(k0), int(k1)):
        if not ok[k] or n_brk[k] > n_brk[k - n]:                # ok[k] implies k >= n
            funnel[NO_SQUEEZE] += 1
        elif not brk[k]:
            funnel[NO_BREAK] += 1
        elif not _vol_spike(v, k, trig.vol_mult):
            funnel[VOL_LT_MULT] += 1
        else:
            d = 1 if c[k] > hi[k] else -1
            i = _bar_at(t, int(tt[k]) + ms)
            if i is not None:
                out.append(Setup(d, int(tt[k]), float(l[k] if d == 1 else h[k]), int(tt[k]) + ms, i, i, i,
                                 level=float(lo[k] if d == 1 else hi[k]), box_hi=float(hi[k]), box_lo=float(lo[k])))
    return out


def open_levels(df: pd.DataFrame, tags: tuple) -> np.ndarray:
    """Shape (len(tags), len(df)): per row k of ``df`` the open of the row opening exactly at the start of tag WO (the
    UTC week of t[k]), PWO (7 d before it) or MO (t[k]'s UTC month); nan where that row is missing or its open NaN."""
    tt = df.index.to_numpy(dtype=np.int64)
    o = df["open"].to_numpy(dtype=float)
    week = (tt - _MONDAY) // _WEEK * _WEEK + _MONDAY
    month = tt.astype("datetime64[ms]").astype("datetime64[M]").astype("datetime64[ms]").astype(np.int64)
    starts = {"WO": week, "PWO": week - _WEEK, "MO": month}
    out = np.full((len(tags), len(tt)), np.nan)
    for j, tag in enumerate(tags):
        pos = np.searchsorted(tt, starts[tag])
        hit = pos < len(tt)
        hit[hit] = tt[pos[hit]] == starts[tag][hit]
        out[j, hit] = o[pos[hit]]
    return out


def _reclaim(levels: list, o: float, h: float, l: float, c: float, wick_mult: Optional[float]) -> tuple:
    """``open_level_reclaim`` on one bar with the defined ``levels`` (non-empty): (dir, level, "") of a passing bar,
    else (0, nan, funnel key)."""
    if math.isnan(o + h + l + c) or not any(l < x < h for x in levels):
        return 0, math.nan, NO_DEVIATION
    bot, top = min(o, c), max(o, c)
    longs = [x for x in levels if l < x < bot]
    shorts = [x for x in levels if top < x < h]
    if not longs and not shorts:
        return 0, math.nan, NO_RECLAIM
    body = abs(c - o)
    if shorts and (wick_mult is None or h - top >= wick_mult * body):
        return -1, min(shorts), ""
    if longs and (wick_mult is None or bot - l >= wick_mult * body):
        return 1, max(longs), ""
    return 0, math.nan, WICK_LT_MIN


def _open_level_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """``open_level_reclaim`` (module docstring): the trigger.tf bars whose close lies in [t[0], t[-1] + entry TF) are
    counted (NO_OPEN_LEVEL / NO_DEVIATION / NO_RECLAIM / WICK_LT_MIN) or emit a setup on the entry bar opening at their
    close (``_bar_at``)."""
    if not len(t):
        return []
    df, ms = data[trig.tf], TF_MS[trig.tf]
    tt = df.index.to_numpy(dtype=np.int64)
    o, h, l, c = (df[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    lv = open_levels(df, trig.levels)
    k0, k1 = np.searchsorted(tt + ms, [int(t[0]), int(t[-1]) + TF_MS[entry_tf]], side="left")
    out = []
    for k in range(int(k0), int(k1)):
        levels = [float(x) for x in lv[:, k] if not math.isnan(x)]
        if not levels:
            funnel[NO_OPEN_LEVEL] += 1
            continue
        d, level, why = _reclaim(levels, float(o[k]), float(h[k]), float(l[k]), float(c[k]), trig.wick_mult)
        if why:
            funnel[why] += 1
            continue
        i = _bar_at(t, int(tt[k]) + ms)
        if i is not None:
            out.append(Setup(d, int(tt[k]), float(l[k] if d == 1 else h[k]), int(tt[k]), i, i, i, level=level))
    return out


def build_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict[str, pd.DataFrame]) -> tuple[list, Counter]:
    """Setups of ``trig`` on the entry bars ``t`` (``entry_tf``), and the setup-stage funnel (pin: PINS, NO_SWEEP,
    NO_VOL_SPIKE; asian_range_sweep: NO_ASIAN_RANGE, NO_MANIPULATION, counted in days; bos_displacement: NO_BOS,
    NO_DISPLACEMENT, counted in trigger.tf bars; prior_day_deviation: NO_PRIOR_RANGE, NO_DEVIATION, counted in
    days; squeeze_breakout: NO_SQUEEZE, NO_BREAK, VOL_LT_MULT, counted in trigger.tf bars; open_level_reclaim:
    NO_OPEN_LEVEL, NO_DEVIATION, NO_RECLAIM, WICK_LT_MIN, counted in trigger.tf bars)."""
    funnel: Counter = Counter()
    if trig.kind == "htf_wick":
        return _wick_setups(trig, t, data), funnel
    if trig.kind == "htf_sweep":
        return _sweep_setups(trig, t, data), funnel
    if trig.kind == "asian_range_sweep":
        return _asian_setups(trig, t, data, funnel), funnel
    if trig.kind == "bos_displacement":
        return _bos_setups(trig, entry_tf, t, data, funnel), funnel
    if trig.kind == "prior_day_deviation":
        return _prior_day_setups(trig, t, data, funnel), funnel
    if trig.kind == "squeeze_breakout":
        return _squeeze_setups(trig, entry_tf, t, data, funnel), funnel
    if trig.kind == "open_level_reclaim":
        return _open_level_setups(trig, entry_tf, t, data, funnel), funnel
    return _pin_setups(trig, entry_tf, t, data, funnel), funnel
