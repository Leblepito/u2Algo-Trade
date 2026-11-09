"""Stop-loss part: an anchor pushed beyond by a buffer.

Anchors: ``min_ext_zone`` = the farther of setup extreme and zone edge (legacy wick / sweep), ``ext`` = setup extreme
(legacy pin), ``level`` = the swept swing level, falling back to the extreme (legacy sweep ``sl_ref="level"``).
Buffers: ``buffer_pct`` = % of the anchor, ``buffer_atr`` = multiple of the entry-TF ATR(14).
"""
from __future__ import annotations

import math

from u2algo.parts.entry import Zone
from u2algo.parts.trigger import Setup
from u2algo.recipe import StopLoss


def uses_atr(cfg: StopLoss) -> bool:
    return cfg.buffer_atr is not None


def stop(cfg: StopLoss, s: Setup, z: Zone, atr: float) -> float:
    d = s.dir
    if cfg.anchor == "min_ext_zone":
        a = min(s.ext, z.bot) if d == 1 else max(s.ext, z.top)
    elif cfg.anchor == "level" and not math.isnan(s.level):
        a = s.level
    else:
        a = s.ext
    if cfg.buffer_pct is not None:
        return a * (1 - cfg.buffer_pct / 100) if d == 1 else a * (1 + cfg.buffer_pct / 100)
    return a - cfg.buffer_atr * atr if d == 1 else a + cfg.buffer_atr * atr
