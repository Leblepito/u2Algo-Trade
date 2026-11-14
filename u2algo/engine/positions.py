"""Position model: one open position per symbol, stepped on closed entry-TF bars (port of legacy ``Pos`` /
``position_step`` — same order and arithmetic, so ``r`` is bit-identical under ``fill_rule="touch"``; the optional
``lifecycle.be_at_r`` break-even (``lifecycle.be_long_at_r``: longs only), ``lifecycle.close_at_utc_h`` clock exit and
``lifecycle.runner_trail_swing`` runner have no legacy counterpart and are off when unset)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, fields
from typing import Optional

from u2algo.nan_eq import nan_safe_eq
from u2algo.recipe import Lifecycle

FILL_RULES = ("touch", "through")
HOUR_MS = 3_600_000
DAY_MS = 86_400_000


def session_deadline(open_t: int, h: int) -> int:
    """``lifecycle.close_at_utc_h``: the first instant strictly after the fill bar's open time ``open_t`` (ms UTC) whose
    UTC clock reads ``h``:00 — h:00 of the fill day when that is later than ``open_t``, else h:00 of the next day."""
    at = int(open_t) - int(open_t) % DAY_MS + h * HOUR_MS
    return at if at > open_t else at + DAY_MS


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
    mae_r: float = field(init=False)
    mfe_r: float = field(init=False)
    be_armed: bool = field(init=False)

    def __post_init__(self) -> None:
        self.risk = abs(self.entry - self.sl)
        self.sl_now = self.sl
        self.tp1_hit = False
        self.r = None
        self.why = ""
        self.mae_r = 0.0                 # excursions in R from the fill price (0 at the fill)
        self.mfe_r = 0.0
        self.be_armed = False            # lifecycle.be_at_r / be_long_at_r reached before TP1: the stop sits at entry


def excursion(pos: Position, high: float, low: float, fill_bar: bool) -> None:
    """Widen ``pos.mae_r`` / ``pos.mfe_r`` (worst / best excursion in R from the fill) by one closed bar of the open
    position. The fill bar counts only on the adverse side: its favourable extreme may precede the fill (the same
    assumption that keeps ``step`` from filling a TP on the fill bar). Bookkeeping only; ``step`` never reads it."""
    a, b = ((x - pos.entry) * pos.dir / pos.risk for x in (low, high))
    pos.mae_r = min(pos.mae_r, a, b)
    if not fill_bar:
        pos.mfe_r = max(pos.mfe_r, a, b)


def step(pos: Position, high: float, low: float, close: float, t: int, fill_bar: bool, lc: Lifecycle,
         fill_rule: str) -> bool:
    """One closed bar: stop (always on touch) → fill bar stops here → TP1 (partial, SL to BE) → TP2 →
    ``lc.close_at_utc_h``: a bar opening at or after ``session_deadline(pos.open_t, close_at_utc_h)`` closes the rest at
    its close, why ``SESSION_END`` (before max hold, so it wins a tie; the fill bar never exits by clock) → max hold →
    ``lc.be_at_r``: a still-open position without TP1 whose bar trades >= ``be_at_r`` R in favour (original risk, as
    ``excursion``'s mfe) is armed and its stop moves to the entry (tightening only) from the next bar's stop check on;
    the fill bar never arms (its extreme may precede the fill) and TP1 never moves an armed stop back. A stop while
    armed is why ``BE``. ``lc.be_long_at_r`` (set; the recipe schema excludes it with ``be_at_r``) is the same rule
    with its threshold for long positions (dir 1) only: a short never arms. ``lc.runner_trail_swing`` (set): before
    TP1 nothing changes; the TP1 fill closes
    tp1_close_pct (w1 = tp1_close_pct / 100, also for a single target, which then no longer closes 100 % at TP1) and
    the rest, the runner, has no TP2 and no max-hold exit (the clock exit still applies); its stop, moved by
    ``u2algo.parts.trail.trail`` in ``core`` after this step, is a stop exit why ``TRAIL`` (a taker leg). True when the
    position closed (``pos.r`` / ``pos.why`` set). An unknown ``fill_rule`` is a ValueError."""
    if fill_rule not in FILL_RULES:
        raise ValueError(f"unknown fill_rule {fill_rule!r}; expected one of {list(FILL_RULES)}")
    runner = lc.runner_trail_swing is not None
    w1 = 1.0 if math.isnan(pos.tp2) and not runner else lc.tp1_close_pct / 100.0
    r1 = (pos.tp1 - pos.entry) * pos.dir / pos.risk

    def live(px: float) -> float:
        return ((w1 * r1 if pos.tp1_hit else 0.0)
                + ((1.0 - w1) if pos.tp1_hit else 1.0) * (px - pos.entry) * pos.dir / pos.risk)

    if (low <= pos.sl_now) if pos.dir == 1 else (high >= pos.sl_now):
        pos.r = live(pos.sl_now)
        pos.why = ("TRAIL" if runner and pos.tp1_hit
                   else "BE" if (pos.tp1_hit and lc.move_sl_to_be) or pos.be_armed else "SL")
        return True
    if fill_bar:
        return False
    if not pos.tp1_hit and reached(pos.dir == 1, high, low, pos.tp1, fill_rule):
        if math.isnan(pos.tp2) and not runner:
            pos.r, pos.why = r1, "TP1"
            return True
        pos.tp1_hit = True
        pos.sl_now = pos.entry if lc.move_sl_to_be or pos.be_armed else pos.sl
    if pos.tp1_hit and not runner and not math.isnan(pos.tp2) and reached(pos.dir == 1, high, low, pos.tp2, fill_rule):
        pos.r, pos.why = w1 * r1 + (1.0 - w1) * (pos.tp2 - pos.entry) * pos.dir / pos.risk, "TP2"
        return True
    if lc.close_at_utc_h is not None and t >= session_deadline(pos.open_t, lc.close_at_utc_h):
        pos.r, pos.why = live(close), "SESSION_END"
        return True
    if not (runner and pos.tp1_hit) and t - pos.open_t >= lc.max_hold_h * HOUR_MS:
        pos.r, pos.why = live(close), "MAX_HOLD"
        return True
    be_r = lc.be_long_at_r if lc.be_long_at_r is not None and pos.dir == 1 else lc.be_at_r
    if (be_r is not None and not pos.tp1_hit
            and max((x - pos.entry) * pos.dir / pos.risk for x in (low, high)) >= be_r):
        pos.be_armed = True
        pos.sl_now = max(pos.sl_now, pos.entry) if pos.dir == 1 else min(pos.sl_now, pos.entry)
    return False


def legs(pos: Position, lc: Lifecycle) -> list[tuple[float, str]]:
    """Exit legs of a closed position as (weight, "maker" | "taker"): TP fills are resting limits (maker); stops,
    break-even, trail, session-end and max-hold exits are taker."""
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
    mae_r: float                     # worst excursion in R from fill to close (<= 0; ``excursion``)
    mfe_r: float                     # best excursion in R after the fill bar up to the close (>= 0)
    bars_held: int                   # entry-TF bars from the fill bar to the closing bar (0 = closed on the fill bar)
    bias_1d: int                     # 1d bias at the fill bar: 1 / -1, 0 = undefined or no bias filter in the recipe
    hour_utc: int                    # UTC hour of open_t

    # tp2 NaN = single target: NaN-safe so equal trades stay equal on Python 3.13+ (u2algo.nan_eq)
    __eq__ = nan_safe_eq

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
