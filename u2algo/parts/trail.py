"""Part ``lifecycle.runner_trail_swing`` (H-e3-i3-15m-3): after TP1 the runner's stop trails the last confirmed entry-TF
swing.

``swing_levels(high, low, n)``: per entry bar i, the level of the most recent swing low / swing high confirmed by bar
i's close. Bar j is a swing low when low[j] < low[k] for every k in j - n .. j - 1 and j + 1 .. j + n, a swing high when
high[j] > high[k] for every such k (both strict: a tie is no swing; j - n >= 0 is required, and a NaN in the window
makes no swing). It is confirmed at the close of bar j + n, so the level at bar i reads only bars <= i (any j with
j + n <= i, the largest such j wins); NaN while none is confirmed.

``trail(pos, level, close)``: called by ``u2algo.engine.core`` at the close of the TP1 bar and of every later bar of the
still-open position with that bar's level (swing low for a long, swing high for a short) and close. The stop moves to
``level`` only when it is tighter than the current stop (long level > sl_now, short level < sl_now) and strictly on the
profit side of the close (long level < close, short level > close); otherwise (also for NaN) it is unchanged. The new
stop counts from the next bar's stop check (``positions.step``), so a bar is never closed by the level its own close
set, and the stop never widens. The runner's exit rules (no TP2 / max-hold exit, why ``TRAIL``) live in
``u2algo.engine.positions.step``.
"""
from __future__ import annotations

import numpy as np

from u2algo.engine.positions import Position


def swing_levels(high: np.ndarray, low: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """(swing-low level, swing-high level) per bar of ``high`` / ``low`` (module docstring); inputs are not mutated."""
    h, l = np.asarray(high, dtype=float), np.asarray(low, dtype=float)
    out = []
    for x, below in ((l, True), (h, False)):
        m = len(x)
        src = np.full(m, -1, dtype=np.int64)            # per confirming bar j + n: the pivot j
        if m >= 2 * n + 1:
            j = np.arange(n, m - n)
            ok = np.ones(len(j), dtype=bool)
            for k in range(1, n + 1):
                ok &= (x[j] < x[j - k]) & (x[j] < x[j + k]) if below else (x[j] > x[j - k]) & (x[j] > x[j + k])
            src[j[ok] + n] = j[ok]
        src = np.maximum.accumulate(src)                # the most recent pivot confirmed by each bar
        out.append(np.where(src >= 0, x[np.maximum(src, 0)], np.nan))
    return out[0], out[1]


def trail(pos: Position, level: float, close: float) -> None:
    """Tighten ``pos.sl_now`` to ``level`` when it is tighter and strictly on the profit side of ``close`` (a NaN
    level fails both comparisons: no move)."""
    if (pos.sl_now < level < close) if pos.dir == 1 else (close < level < pos.sl_now):
        pos.sl_now = float(level)
