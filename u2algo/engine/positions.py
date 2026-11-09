"""Position model: one open position per symbol, stepped on closed entry-TF bars (port of legacy ``Pos`` /
``position_step`` — same order and arithmetic, so ``r`` is bit-identical under ``fill_rule="touch"``)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, fields
from typing import Optional

from u2algo.recipe import Lifecycle

FILL_RULES = ("touch", "through")
HOUR_MS = 3_600_000


def reached(up: bool, high: float, low: float, level: float, fill_rule: str) -> bool:
    """Price reached a resting limit at ``level``: from below (``up``: long TP, short entry) or from above (long entry,
    short TP). ``touch`` = legacy ``>=`` / ``<=``; ``through`` = strict trade-through; anything else is a ValueError."""
    if fill_rule == "touch":
        return high >= level if up else low <= level
    if fill_rule == "through":
        return high > level if up else low < level
    raise ValueError(f"unknown fill_rule {fill_rule!r}; expected one of {list(FILL_RULES)}")


@dataclass
class Position:
    dir: int
    entry: float
    sl: float
    tp1: float
    tp2: float                       # math.nan = single target
    open_t: int
    risk: float = field(init=False)
    sl_now: float = field(init=False)
    tp1_hit: bool = field(init=False)
    r: Optional[float] = field(init=False)
    why: str = field(init=False)

    def __post_init__(self) -> None:
        self.risk = abs(self.entry - self.sl)
        self.sl_now = self.sl
        self.tp1_hit = False
        self.r = None
        self.why = ""


def step(pos: Position, high: float, low: float, close: float, t: int, fill_bar: bool, lc: Lifecycle,
         fill_rule: str) -> bool:
    """One closed bar: stop (always on touch) → fill bar stops here → TP1 (partial, SL to BE) → TP2 → max hold.
    True when the position closed (``pos.r`` / ``pos.why`` set). An unknown ``fill_rule`` is a ValueError."""
    if fill_rule not in FILL_RULES:
        raise ValueError(f"unknown fill_rule {fill_rule!r}; expected one of {list(FILL_RULES)}")
    w1 = 1.0 if math.isnan(pos.tp2) else lc.tp1_close_pct / 100.0
    r1 = (pos.tp1 - pos.entry) * pos.dir / pos.risk

    def live(px: float) -> float:
        return ((w1 * r1 if pos.tp1_hit else 0.0)
                + ((1.0 - w1) if pos.tp1_hit else 1.0) * (px - pos.entry) * pos.dir / pos.risk)

    if (low <= pos.sl_now) if pos.dir == 1 else (high >= pos.sl_now):
        pos.r, pos.why = live(pos.sl_now), ("BE" if pos.tp1_hit and lc.move_sl_to_be else "SL")
        return True
    if fill_bar:
        return False
    if not pos.tp1_hit and reached(pos.dir == 1, high, low, pos.tp1, fill_rule):
        if math.isnan(pos.tp2):
            pos.r, pos.why = r1, "TP1"
            return True
        pos.tp1_hit = True
        pos.sl_now = pos.entry if lc.move_sl_to_be else pos.sl
    if pos.tp1_hit and not math.isnan(pos.tp2) and reached(pos.dir == 1, high, low, pos.tp2, fill_rule):
        pos.r, pos.why = w1 * r1 + (1.0 - w1) * (pos.tp2 - pos.entry) * pos.dir / pos.risk, "TP2"
        return True
    if t - pos.open_t >= lc.max_hold_h * HOUR_MS:
        pos.r, pos.why = live(close), "MAX_HOLD"
        return True
    return False


def legs(pos: Position, lc: Lifecycle) -> list[tuple[float, str]]:
    """Exit legs of a closed position as (weight, "maker" | "taker"): TP fills are resting limits (maker); stops,
    break-even and max-hold exits are taker."""
    if not pos.tp1_hit:
        return [(1.0, "maker")] if pos.why == "TP1" else [(1.0, "taker")]
    w1 = lc.tp1_close_pct / 100.0
    return [(w1, "maker"), (1.0 - w1, "maker" if pos.why == "TP2" else "taker")]


@dataclass
class Trade:
    symbol: str
    dir: int
    open_t: int
    close_t: int                     # open time of the closing entry-TF bar
    entry: float
    sl: float
    tp1: float
    tp2: float
    r: float
    why: str
    legs: list
    src: str

    def to_dict(self) -> dict:
        """JSON-ready dict: ``tp2`` NaN → None, legs as [weight, kind] lists."""
        d = asdict(self)
        d["tp2"] = None if math.isnan(self.tp2) else self.tp2
        d["legs"] = [[w, k] for w, k in self.legs]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Trade":
        """Inverse of ``to_dict`` (extra keys, e.g. ``net_r``, are ignored)."""
        kw = {f.name: d[f.name] for f in fields(cls)}
        kw["tp2"] = math.nan if kw["tp2"] is None else kw["tp2"]
        kw["legs"] = [(w, k) for w, k in kw["legs"]]
        return cls(**kw)
