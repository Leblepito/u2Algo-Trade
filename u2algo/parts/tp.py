"""Take-profit part: a pool of opposite levels (legacy ``tp_levels`` — Pine f_mpaTargets) on the source chart, then
TP1 / TP2.

Pool tags: OB (opposite unmitigated order block), BB (breaker), FVG, HTF_LIQ (unswept trigger-TF swing), LIQ (unswept
50-bar swing), EQ (equal highs / lows); RANGE_EQ / RANGE_EXT (``trigger.kind`` 'prior_day_deviation' only,
``range_levels``): the armed setup's prior-day range midpoint (range_hi + range_lo) / 2 and its opposite extreme
(range_lo for a short, range_hi for a long), appended to the source chart's levels; fixed when the setup registered, so
``tp.source_tf`` does not affect them. Picks:
- ``first_meeting_rr`` (legacy ``pick_targets``): TP1 = nearest level with reward >= min_rr·risk, TP2 = next beyond.
- ``nearest_strict`` (legacy pin ``tp_ob_bb``): TP1 = nearest level, rejected unless its R:R is strictly above min_rr.
The source chart is the entry chart (``source_tf: entry``) or another interval, read as of its last bar closed by the
entry bar's close.

``fill_targets`` (``lifecycle.tp1_at_r``) turns the armed limit's picked pair into the open position's targets on the
fill; arming and the resting limit keep the picked pair.

``rr_gt_max`` (``tp.max_rr``) caps the picked TP1 at arming: a setup whose TP1 lies strictly beyond max_rr R of the
limit (R = |limit − stop|, the risk ``tp.min_rr`` reads) does not arm (``RR_GT_MAX``); limit, stop and TP1 are all
fixed on the closed arming bar (``u2algo.engine.core``).

``tp2_present`` (``tp.single_target``) arms single-target setups only: a setup whose picked TP2 exists (the pick's
next pool level strictly past TP1 in the trade direction) does not arm (``TP2_PRESENT``); the pick reads only the
limit, stop and close of the closed arming bar and the pool as of it, so every armed setup has tp2 = nan.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

from u2algo.engine import chart
from u2algo.legacy.ict_sweep_eval import Chart, htf_sweeps, pick_targets, tp_levels
from u2algo.recipe import Recipe
from u2algo.timeframes import TF_MS

LIQ_TAGS = {"HTF_LIQ", "LIQ", "EQ"}
_TAG = {"EQH": "EQ", "EQL": "EQ"}         # legacy tag -> pool tag (others unchanged)
RR_GT_MAX = "RR_GT_MAX"
TP2_PRESENT = "TP2_PRESENT"


def nearest_strict(dir: int, entry: float, close: float, risk: float, levels: list, min_rr: float):
    """Legacy ``tp_ob_bb`` selection on a (price, tag) pool: (tp1, tp2, "") or (nan, nan, "NO_TARGET" | "RR_LT_MIN")."""
    ref = max(entry, close) if dir == 1 else min(entry, close)
    lv = [p for p, _ in levels if not math.isnan(p) and ((p > ref) if dir == 1 else (p < ref))]
    if not lv:
        return math.nan, math.nan, "NO_TARGET"
    lv.sort(key=lambda p: abs(p - entry))
    tp1 = lv[0]
    if abs(tp1 - entry) / risk <= min_rr:
        return math.nan, math.nan, "RR_LT_MIN"
    beyond = [p for p in lv if (p > tp1 if dir == 1 else p < tp1)]
    return tp1, (beyond[0] if beyond else math.nan), ""


def range_levels(pool, dir: int, rng: tuple) -> list:
    """(price, tag) levels of the prior-day range ``rng`` = (range_hi, range_lo) for the tags in ``pool``: RANGE_EQ =
    (range_hi + range_lo) / 2, RANGE_EXT = range_lo for a short (dir -1), range_hi for a long."""
    hi, lo = rng
    lv = []
    if "RANGE_EQ" in pool:
        lv.append(((hi + lo) / 2, "RANGE_EQ"))
    if "RANGE_EXT" in pool:
        lv.append((hi if dir == 1 else lo, "RANGE_EXT"))
    return lv


def fill_targets(tp1_at_r: Optional[float], dir: int, limit: float, stop: float, tp1: float,
                 tp2: float) -> tuple[float, float]:
    """The position's (TP1, TP2) on the fill of a limit armed with the picked ``tp1`` / ``tp2`` (nan = single target):
    the picked pair when ``tp1_at_r`` is None; else TP1 = limit + dir · tp1_at_r · |limit − stop| (R of the original
    risk) and TP2 = the picked TP1 (the picked TP2 is dropped)."""
    if tp1_at_r is None:
        return tp1, tp2
    return limit + dir * tp1_at_r * abs(limit - stop), tp1


def rr_gt_max(max_rr: Optional[float], limit: float, stop: float, tp1: float) -> Optional[str]:
    """``RR_GT_MAX`` when ``max_rr`` is set and the picked ``tp1`` lies strictly beyond max_rr R of the ``limit``:
    |tp1 − limit| > max_rr · |limit − stop|; else None (arms)."""
    return RR_GT_MAX if max_rr is not None and abs(tp1 - limit) > max_rr * abs(limit - stop) else None


def tp2_present(single_target: Optional[bool], tp2: float) -> Optional[str]:
    """``TP2_PRESENT`` when ``single_target`` is true and the picked ``tp2`` is not nan; else None (arms)."""
    return TP2_PRESENT if single_target and not math.isnan(tp2) else None


class Targets:
    """TP1/TP2 for a recipe on one symbol's entry chart."""

    def __init__(self, recipe: Recipe, entry_chart: Chart, entry_tf: str, data: dict[str, pd.DataFrame],
                 symbol: str = ""):
        cfg, trig = recipe.tp, recipe.trigger
        self.cfg, self.pool = cfg, set(cfg.pool)
        self.with_liq = bool(self.pool & LIQ_TAGS)
        src_tf = entry_tf if cfg.source_tf == "entry" else cfg.source_tf
        if src_tf == entry_tf:
            self.src, self.j = entry_chart, None
        else:
            self.src = chart.build(data[src_tf], symbol, src_tf)
            self.j = chart.close_index(self.src.t, TF_MS[src_tf], entry_chart.t, TF_MS[entry_tf])
        n = len(entry_chart.t)
        self.bsl = self.ssl = np.full(n, math.nan)
        if "HTF_LIQ" in self.pool:                      # trigger-TF swings, visible after their bar closed
            lv = htf_sweeps(data[trig.tf], trig.swing_len, TF_MS[trig.tf])[1]
            k = np.searchsorted(lv.index.to_numpy(dtype=np.int64), entry_chart.t, side="right") - 1
            for name in ("bsl", "ssl"):
                v = lv[name].to_numpy(dtype=float)
                setattr(self, name, np.where(k >= 0, v[np.clip(k, 0, None)], math.nan))

    def pick(self, i: int, dir: int, entry: float, risk: float, close: float,
             rng: tuple = (math.nan, math.nan)) -> tuple[float, float, str]:
        """(tp1, tp2, "") or (nan, nan, funnel key) for a limit at ``entry`` armed on entry bar i; ``rng`` = the armed
        setup's (range_hi, range_lo), read by RANGE_EQ / RANGE_EXT (nan levels never qualify)."""
        j = i if self.j is None else int(self.j[i])
        levels = []
        if j >= 0:
            levels = [(p, s) for p, s in tp_levels(self.src, j, dir, self.with_liq, self.bsl[i], self.ssl[i])
                      if _TAG.get(s, s) in self.pool]
        levels += range_levels(self.pool, dir, rng)
        if self.cfg.pick == "nearest_strict":
            return nearest_strict(dir, entry, close, risk, levels, self.cfg.min_rr)
        tp1, tp2, _, _ = pick_targets(dir, entry, risk, close, levels, self.cfg.min_rr)
        return tp1, tp2, ("RR_LT_MIN" if math.isnan(tp1) else "")
