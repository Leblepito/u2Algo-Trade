"""Structure part ``choch``: a pending setup arms on the first entry-TF CHoCH in its direction (Pine f_sweepChoch,
legacy ``find_choch``) whose break-bar low (high) stayed beyond the setup extreme, searched among the breaks of the
last RECENCY bars; price trading beyond the extreme first takes the setup."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Optional

from u2algo.legacy.ict_sweep_eval import RECENCY, Brk, Chart, find_choch
from u2algo.parts.trigger import Setup


def taken(s: Setup, low: float, high: float) -> bool:
    return (low < s.ext) if s.dir == 1 else (high > s.ext)


def choch_at(ch: Chart, i: int, s: Setup) -> Optional[Brk]:
    recent = ch.breaks[bisect_left(ch.break_idx, i - RECENCY - 1):bisect_right(ch.break_idx, i)]
    return find_choch(recent, s.dir, s.anchor_t, s.ext, i, ch.l, ch.h)
