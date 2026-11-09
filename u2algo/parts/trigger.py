"""Trigger parts: higher-TF events turned into setups stamped on the entry-TF bars where they become known.

- ``htf_wick``  legacy ``htf_wicks`` (Pine f_mpaHtf): structure break, then a small-body rejection-wick candle.
- ``htf_sweep`` legacy ``htf_sweeps`` (Pine f_sweepHtf): wick beyond an unswept swing, close back inside.
- ``pin_sweep`` legacy pin ``build_setups``: pin candle → same-direction sweep inside it → FVG displacement.
HTF events register on the entry bar that opens exactly at their visibility time (legacy dict lookup by bar open); pin
outcomes on the first entry bar whose close is at/after the deciding candle's close.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from u2algo.legacy.ict_pin_fvg_eval import NEVER, fvg_displacement, pin_bars
from u2algo.legacy.ict_sweep_eval import htf_sweeps, htf_wicks
from u2algo.recipe import Trigger
from u2algo.timeframes import TF_MS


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
    window: tuple = ()  # (bt, btc) HTF break-candle window, zone break_window_ob_bb (htf_wick)
    fail: str = ""      # pin: "NO_15M_FVG" | "DISP_TAKEN", counted at fail_i
    fail_i: int = -1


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


def _pin_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict, funnel: Counter) -> list:
    """Port of legacy pin ``build_setups`` with the entry TF instead of 5m and the pin TF instead of 1h."""
    tf, pin_ms = TF_MS[entry_tf], TF_MS[trig.tf]
    sw_tf = trig.sweep_tf or entry_tf
    df_sw, sw_ms = data[sw_tf], TF_MS[sw_tf]
    sweeps = htf_sweeps(df_sw, trig.swing_len, sw_ms)[0]
    sw_t = [s.t for s in sweeps]
    t_sw = df_sw.index.to_numpy(dtype=np.int64)
    o, h, l, c = (df_sw[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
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
        ext = pin.low if pin.dir == 1 else pin.high
        k, why = fvg_displacement(o, h, l, c, int(np.searchsorted(t_sw, sw.t)), pin.dir, ext, trig.disp_bars)
        reg = _known_i(t, pin.t + pin_ms, tf)
        dk = _known_i(t, int(t_sw[k]) + sw_ms, tf)
        if why:
            out.append(Setup(pin.dir, pin.t, ext, sw.t, reg, NEVER, NEVER, fail=why, fail_i=max(reg, dk)))
        else:
            out.append(Setup(pin.dir, pin.t, ext, sw.t, reg, max(reg, dk), dk))
    return out


def build_setups(trig: Trigger, entry_tf: str, t: np.ndarray, data: dict[str, pd.DataFrame]) -> tuple[list, Counter]:
    """Setups of ``trig`` on the entry bars ``t`` (``entry_tf``), and the setup-stage funnel (pin: PINS, NO_SWEEP)."""
    funnel: Counter = Counter()
    if trig.kind == "htf_wick":
        return _wick_setups(trig, t, data), funnel
    if trig.kind == "htf_sweep":
        return _sweep_setups(trig, t, data), funnel
    return _pin_setups(trig, entry_tf, t, data, funnel), funnel
