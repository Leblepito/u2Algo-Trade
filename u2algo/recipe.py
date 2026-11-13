"""Recipe schema: a frozen dataclass tree mirroring the YAML, strict loading, a logic hash and a field diff.

A recipe composes parts — trigger / structure / entry / sl / tp / filters / lifecycle (``u2algo.parts``); the entry TF
is supplied at run time (``u2algo.engine.core.RunConfig``). ``load_recipe`` rejects unknown, missing and mistyped keys,
invalid enum values and part combinations the engine cannot run, listing every problem in one ``ValueError``.

``filters.kronos`` (Plan B Task 4) is the Kronos direction filter (``u2algo.parts.kronos_filter``); unset, it is left out
of the hash, so recipe hashes from before it existed are unchanged. The same holds for the scalar
``filters.min_risk_pct`` (a number > 0: the minimum stop distance in % of the limit at arming,
``u2algo.parts.filters.min_risk``), for its mirror ``filters.max_risk_pct`` (a number > 0, bool rejected; with
min_risk_pct set it must be > min_risk_pct: a setup whose stop distance in % of the limit at arming is strictly above it
does not arm, ``RISK_GT_MAX``, ``u2algo.parts.filters.max_risk``) and for the scalar ``lifecycle.be_at_r`` (a
number > 0: the stop moves to the entry from the bar after a closed post-fill bar trades that many R in favour, before
TP1; ``u2algo.engine.positions.step``),
which may be absent from the lifecycle block (= null = off), and for the scalar ``entry.fvg_body_min`` (a number in
(0, 1], only with ``entry.zone`` 'pre_choch_fvg': the picked FVG's middle candle needs |close - open| >= that share of
its high - low, ``u2algo.parts.entry``), which may be absent from the entry block (= null = off), and for the scalar
``lifecycle.tp1_at_r`` (a number in (0, tp.min_rr): on the fill the position's TP1 leg rests at the limit +/- that
many R of the original risk and the picked TP1 becomes its TP2, the picked TP2 is dropped; arming keeps the picked
pair, ``u2algo.parts.tp.fill_targets``), which may be absent from the lifecycle block (= null = off). The same holds
for the block ``filters.session_utc`` ``{start_h, end_h}`` (integers, 0 <= start_h < end_h <= 24, no wrap past
midnight; both keys required, no other key): a resting limit reached on an entry bar whose open hour (UTC) lies outside
[start_h, end_h) is cancelled instead of filled (``u2algo.parts.filters.off_session``). The same holds for the scalar
``tp.max_rr`` (a number > tp.min_rr: a setup whose picked TP1 lies strictly beyond that many R of the limit does not
arm, ``u2algo.parts.tp.rr_gt_max``), which may be absent from the tp block (= null = off). The boolean
``tp.single_target`` (absent / null / false = off; only true enters the hash): a setup whose picked TP2 exists does not
arm, so every armed setup is single-target (``u2algo.parts.tp.tp2_present``); it may be absent from the tp block.
The same holds for the scalar ``lifecycle.close_at_utc_h`` (an integer in [0, 23], bool rejected: a clock exit — a
post-fill bar opening at or after the first close_at_utc_h:00 UTC strictly after the fill bar's open closes the
position at its close, why ``SESSION_END``; ``u2algo.engine.positions.step``), which may be absent from the lifecycle
block (= null = off), and for the scalar ``lifecycle.max_open_same_dir`` (an integer >= 1, bool rejected: at most that
many accepted positions per direction open at once across the run's symbols, a post-pass over every symbol's replay;
a refused fill's trade is dropped and counted under ``CONCENTRATED``; ``u2algo.parts.portfolio.cap_same_dir``), which
may be absent from the lifecycle block (= null = off), and for the scalar ``lifecycle.runner_trail_swing`` (an integer
>= 1, bool rejected; set, it needs tp1_close_pct < 100: after TP1 the rest of the position, the runner, has no TP2
and no max_hold_h exit and its stop trails the last confirmed entry-TF swing of that many bars on each side, why
``TRAIL``; ``u2algo.parts.trail``, ``u2algo.engine.positions.step``), which may be absent from the lifecycle block
(= null = off), and for the scalar ``lifecycle.be_long_at_r`` (a number > 0, bool rejected; not together with
``lifecycle.be_at_r``: ``be_at_r``'s break-even for long positions only — a long without TP1 whose closed post-fill bar
trades that many R in favour has its stop moved to the entry from the next bar on, why ``BE``; shorts are never
armed; ``u2algo.engine.positions.step``), which may be absent from the lifecycle block (= null = off).

The ``trigger.kind`` value ``asian_range_sweep`` (``u2algo.parts.trigger``: the Asian range [0, 8) h UTC swept in
[8, 13) h UTC, close back inside) uses none of the optional trigger keys (all must be null) and needs trigger.tf <= 1h,
so every bar opening in [8, 13) closes by 13:00; ``swing_len`` stays required (> 0), unused by the trigger itself (the
``HTF_LIQ`` tp pool still reads it, as for every kind). A new enum value: existing recipe hashes are unchanged.

The ``trigger.kind`` value ``bos_displacement`` (``u2algo.parts.trigger``: a closed trigger.tf candle closing beyond the
last confirmed, still unbroken swing high / low (swing_len) with |close - open| > 1.5 x the mean high - low of the 14
trigger.tf bars before it) uses ``tf`` and ``swing_len`` (> 0) only: every optional trigger key must be null. Its setups
carry the break candle's window, so ``entry.zone`` 'break_window_ob_bb' accepts it (as 'htf_wick', with
``structure.kind`` 'none'); 'choch_ob' / 'pre_choch_fvg' with ``structure.kind`` 'choch' work unchanged. A new enum
value: existing recipe hashes are unchanged.

The ``trigger.kind`` value ``prior_day_deviation`` (``u2algo.parts.trigger``: a closed trigger.tf bar trading beyond the
complete prior UTC day's high / low and closing back inside) uses ``tf`` and ``swing_len`` (> 0, unused by the trigger
itself, read by the ``HTF_LIQ`` pool as for every kind) only: every optional trigger key must be null; trigger.tf must
be shorter than 1d and divide 1d. Its setups carry the prior-day range, which the tp pool tags ``RANGE_EQ`` (its
midpoint) and ``RANGE_EXT`` (its opposite extreme) read (``u2algo.parts.tp.range_levels``); those two tags are valid
only with this kind. New enum values: existing recipe hashes are unchanged.

The scalar ``trigger.sweep_vol_mult`` (a number > 0, bool rejected; only with ``trigger.kind`` 'pin_sweep', non-null
with any other kind is an error: the pin's earliest same-direction sweep candle needs volume >= sweep_vol_mult x the
mean volume of the 20 sweep_tf rows before it, else the pin emits no setup, funnel ``NO_VOL_SPIKE``;
``u2algo.parts.trigger``) may be absent from the trigger block (= null = off) and is then left out of the hash.

The ``trigger.kind`` value ``squeeze_breakout`` (``u2algo.parts.trigger``: the first closed trigger.tf bar closing
outside a box of ``box_bars`` bars that all sat in an ATR squeeze, on a volume spike) uses the three scalar trigger keys
``box_bars`` (an integer > 0), ``squeeze_ratio`` and ``vol_mult`` (numbers > 0); bool rejected. They are required
(non-null) for this kind and must be null for every other kind; they may be absent from the trigger block (= null) and
are then left out of the hash, so every existing recipe keeps its hash. With squeeze_breakout every other optional
trigger key must be null; ``swing_len`` stays required (> 0), unused by the trigger itself (read by the ``HTF_LIQ``
pool). Any trigger.tf (``run_symbol`` needs a multiple of the entry TF). A new enum value, appended last.

The ``entry.zone`` value ``box_edge`` (``u2algo.parts.entry``: the squeeze_breakout setup's box, the limit at the broken
edge for ``touch`` or the box mid for ``ce``) needs ``trigger.kind`` 'squeeze_breakout' and ``structure.kind`` 'none';
squeeze_breakout with structure 'none' needs it (break_window_ob_bb is rejected: no break window is carried), with
structure 'choch' it keeps choch_ob / pre_choch_fvg. A new enum value, appended last: existing recipe hashes are
unchanged.

The ``trigger.kind`` value ``open_level_reclaim`` (``u2algo.parts.trigger``: a closed trigger.tf candle whose wick
trades through a weekly / previous-weekly / monthly open and whose body closes back on the side it came from) uses the
new trigger key ``levels``: a non-empty list of distinct tags from ``OPEN_LEVELS`` (WO, PWO, MO), required (non-null)
for this kind and null for every other kind; absent = null and left out of the hash, so every existing recipe keeps its
hash. With this kind ``wick_mult`` is optional (null = no wick rule, else a number > 0: the deviation wick >= wick_mult
x the body) and every other optional trigger key must be null; ``swing_len`` stays required (> 0), unused by the
trigger itself (read by the ``HTF_LIQ`` pool). trigger.tf must divide 1d so every UTC week / month start is a bar open:
true for every interval of ``TF_MS``, so no check. A new enum value, appended last.

The ``entry.zone`` value ``level_reclaim`` (``u2algo.parts.entry``: the open_level_reclaim setup's reclaimed level to
its deviation-wick extreme, the limit AT the level for ``touch`` or the midpoint of level and extreme for ``ce``) needs
``trigger.kind`` 'open_level_reclaim' (the setups carrying a reclaimed open level) and ``structure.kind`` 'none'; like
break_window_ob_bb and box_edge it is exempt from the rule that every other zone needs structure 'choch'.
open_level_reclaim with break_window_ob_bb stays rejected (not a break-window kind). A new enum value, appended last:
existing recipe hashes are unchanged.

The block ``filters.atr_regime`` ``{tf, len, median_len, lo, hi}`` (all five required, no other key; tf an interval,
len and median_len integers > 0, lo a number > 0, hi a number > lo; bool rejected): a setup arms only when the ratio of
the RMA true-range ATR(len) of the last ``tf`` bar closed by the arming entry bar's close over the median of that ATR on
the median_len ``tf`` bars closed before it lies in [lo, hi], else funnel ``VOL_REGIME``, fail-closed on a short
window, a NaN or a median <= 0 (``u2algo.parts.filters.vol_regime``). Absent or null it is off and left out of the hash.

The block ``filters.rel_strength`` ``{lookback_h, top_k, bottom_k}`` (all three required, no other key; integers > 0,
bool rejected) is a cross-symbol post-pass, not a step of the per-symbol replay: for each fill every symbol of the run is
ranked by its return over the lookback_h 1h bars closed before the fill hour (ret desc, name asc); a long is kept only
when its symbol is among the first top_k, a short only among the last bottom_k, else the trade is dropped and counted
under ``WEAK_RS`` (fail-closed when its own symbol has no return); applied before ``lifecycle.max_open_same_dir``
(``u2algo.parts.portfolio.rel_strength``). Absent or null it is off and left out of the hash.

The block ``entry.leg_discount`` ``{lo, hi}`` (both required, no other key; numbers with 0 <= lo < hi <= 1, NaN
rejected; bool rejected) needs ``entry.zone`` in ``LEG_ZONES`` (the zones whose setups have an impulse leg; box_edge /
level_reclaim have none): a setup arms only when the retracement of its limit into the last impulse leg lies in
[lo, hi], else funnel ``NOT_DISCOUNT`` (``u2algo.parts.entry.not_discount``). Absent or null it is off and left out of
the hash. A nested block of a section is parsed like a filters block (``SCHEMA`` maps its key to the block's class).

The boolean ``entry.retest`` (absent / null / false = off and left out of the hash; only true enters it; any non-bool
rejected; valid with every ``entry.zone``, as every zone has a top and a bot): a resting limit fills only from the bar
after a closed entry bar that reached the zone's near edge and closed strictly beyond it in the trade direction; a close
beyond the far edge before that cancels it (``ZONE_BROKEN``), a touched setup that never rejects and ends by expiry /
TP1 / bias flip counts ``NO_REJECTION`` (``u2algo.parts.entry.retest_step``, ``u2algo.engine.core``).

The optional top-level ``meta`` is the only free-form key (any mapping, e.g. a generated recipe's
``{hypothesis, base, agent}``); it is kept as ``Recipe.meta`` and, like ``name``, ignored by ``recipe_hash`` and
``diff_recipes``, so hash and diff reflect logic only.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from u2algo.kronos.predictor import MAX_CONTEXT as KRONOS_MAX_CONTEXT
from u2algo.timeframes import TF_MS

TRIGGER_KINDS = ("htf_wick", "htf_sweep", "pin_sweep", "asian_range_sweep", "bos_displacement", "prior_day_deviation",
                 "squeeze_breakout", "open_level_reclaim")
STRUCTURE_KINDS = ("none", "choch")
ZONES = ("break_window_ob_bb", "choch_ob", "pre_choch_fvg", "box_edge", "level_reclaim")
LEG_ZONES = ("break_window_ob_bb", "choch_ob", "pre_choch_fvg")     # zones with an impulse leg (entry.leg_discount)
PRICES = ("touch", "ce")
SL_ANCHORS = ("min_ext_zone", "ext", "level")
TP_PICKS = ("first_meeting_rr", "nearest_strict")
RANGE_TAGS = ("RANGE_EQ", "RANGE_EXT")      # tp pool levels of the setup's prior-day range (prior_day_deviation only)
TP_POOL = ("OB", "BB", "FVG", "HTF_LIQ", "LIQ", "EQ", *RANGE_TAGS)
OPEN_LEVELS = ("WO", "PWO", "MO")           # trigger.levels tags (open_level_reclaim): weekly / prior weekly / monthly


@dataclass(frozen=True)
class Trigger:
    kind: str
    tf: str
    swing_len: int
    wait_bars: Optional[int]
    body_max: Optional[float]
    wick_mult: Optional[float]
    wick_min: Optional[float]
    sweep_tf: Optional[str]
    disp_bars: Optional[int]
    # keyword-only, declared before sweep_vol_mult: the earlier keys keep their positional order and sweep_vol_mult
    # stays last (squeeze_breakout's box_bars / squeeze_ratio / vol_mult, open_level_reclaim's levels)
    box_bars: Optional[int] = field(default=None, kw_only=True)
    squeeze_ratio: Optional[float] = field(default=None, kw_only=True)
    vol_mult: Optional[float] = field(default=None, kw_only=True)
    levels: Optional[tuple] = field(default=None, kw_only=True)
    sweep_vol_mult: Optional[float] = None


@dataclass(frozen=True)
class Structure:
    kind: str
    window_h: Optional[float]


@dataclass(frozen=True)
class LegDiscount:
    lo: float
    hi: float


@dataclass(frozen=True)
class Entry:
    zone: str
    price: str
    # keyword-only, declared before fvg_body_min: the earlier keys keep their positional order, fvg_body_min stays last
    leg_discount: Optional[LegDiscount] = field(default=None, kw_only=True)
    retest: Optional[bool] = field(default=None, kw_only=True)
    fvg_body_min: Optional[float] = None


@dataclass(frozen=True)
class StopLoss:
    anchor: str
    buffer_pct: Optional[float]
    buffer_atr: Optional[float]


@dataclass(frozen=True)
class TakeProfit:
    pick: str
    pool: tuple
    source_tf: str
    min_rr: float
    # keyword-only, declared before max_rr: the earlier keys keep their positional order and max_rr stays last
    single_target: Optional[bool] = field(default=None, kw_only=True)
    max_rr: Optional[float] = None


@dataclass(frozen=True)
class Bias1d:
    len: int


@dataclass(frozen=True)
class Kronos:
    tf: str
    lookback: int
    pred_len: int
    min_move_pct: float
    sample_count: int
    seed: int


@dataclass(frozen=True)
class SessionUtc:
    start_h: int
    end_h: int


@dataclass(frozen=True)
class AtrRegime:
    tf: str
    len: int
    median_len: int
    lo: float
    hi: float


@dataclass(frozen=True)
class RelStrength:
    lookback_h: int
    top_k: int
    bottom_k: int


@dataclass(frozen=True)
class Filters:
    bias_1d: Optional[Bias1d] = None
    kronos: Optional[Kronos] = None
    min_risk_pct: Optional[float] = None
    # keyword-only, declared before session_utc: the earlier keys keep their positional order and session_utc stays last
    atr_regime: Optional[AtrRegime] = field(default=None, kw_only=True)
    rel_strength: Optional[RelStrength] = field(default=None, kw_only=True)
    max_risk_pct: Optional[float] = field(default=None, kw_only=True)
    session_utc: Optional[SessionUtc] = None


@dataclass(frozen=True)
class Lifecycle:
    expiry_h: float
    max_hold_h: float
    tp1_close_pct: float
    move_sl_to_be: bool
    max_pending: int
    # keyword-only, declared before be_at_r: the earlier keys keep their positional order and tp1_at_r stays last
    close_at_utc_h: Optional[int] = field(default=None, kw_only=True)
    max_open_same_dir: Optional[int] = field(default=None, kw_only=True)
    runner_trail_swing: Optional[int] = field(default=None, kw_only=True)
    be_long_at_r: Optional[float] = field(default=None, kw_only=True)
    be_at_r: Optional[float] = None
    tp1_at_r: Optional[float] = None


@dataclass(frozen=True)
class Recipe:
    name: str
    trigger: Trigger
    structure: Structure
    entry: Entry
    sl: StopLoss
    tp: TakeProfit
    filters: Filters
    lifecycle: Lifecycle
    meta: dict = field(default_factory=dict, compare=False)      # free-form, not logic: hash and diff skip it


class _Bad(Exception):
    pass


def _int(v: Any) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise _Bad(f"expected an integer, got {v!r}")
    return v


def _float(v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise _Bad(f"expected a number, got {v!r}")
    return float(v)


def _bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise _Bad(f"expected true/false, got {v!r}")
    return v


def _enum(*values: str) -> Callable[[Any], str]:
    def check(v: Any) -> str:
        if not isinstance(v, str) or v not in values:
            raise _Bad(f"invalid value {v!r}; expected one of {list(values)}")
        return v
    return check


def _opt(f: Callable[[Any], Any]) -> Callable[[Any], Any]:
    return lambda v: None if v is None else f(v)


def _pool(v: Any) -> tuple:
    if not isinstance(v, list) or not v or any(p not in TP_POOL for p in v) or len(set(v)) != len(v):
        raise _Bad(f"invalid pool {v!r}; expected a non-empty list of distinct values from {list(TP_POOL)}")
    return tuple(v)


def _levels(v: Any) -> tuple:
    if not isinstance(v, list) or not v or any(p not in OPEN_LEVELS for p in v) or len(set(v)) != len(v):
        raise _Bad(f"invalid levels {v!r}; expected a non-empty list of distinct values from {list(OPEN_LEVELS)}")
    return tuple(v)


_INTERVAL = _enum(*TF_MS)
SCHEMA: dict[type, dict[str, Callable[[Any], Any]]] = {
    Trigger: {"kind": _enum(*TRIGGER_KINDS), "tf": _INTERVAL, "swing_len": _int, "wait_bars": _opt(_int),
              "body_max": _opt(_float), "wick_mult": _opt(_float), "wick_min": _opt(_float),
              "sweep_tf": _opt(_INTERVAL), "disp_bars": _opt(_int), "sweep_vol_mult": _opt(_float),
              "box_bars": _opt(_int), "squeeze_ratio": _opt(_float), "vol_mult": _opt(_float),
              "levels": _opt(_levels)},
    Structure: {"kind": _enum(*STRUCTURE_KINDS), "window_h": _opt(_float)},
    Entry: {"zone": _enum(*ZONES), "price": _enum(*PRICES), "fvg_body_min": _opt(_float),
            "leg_discount": LegDiscount, "retest": _opt(_bool)},
    LegDiscount: {"lo": _float, "hi": _float},
    StopLoss: {"anchor": _enum(*SL_ANCHORS), "buffer_pct": _opt(_float), "buffer_atr": _opt(_float)},
    TakeProfit: {"pick": _enum(*TP_PICKS), "pool": _pool, "source_tf": _enum("entry", *TF_MS), "min_rr": _float,
                 "max_rr": _opt(_float), "single_target": _opt(_bool)},
    Bias1d: {"len": _int},
    Kronos: {"tf": _INTERVAL, "lookback": _int, "pred_len": _int, "min_move_pct": _float, "sample_count": _int,
             "seed": _int},
    SessionUtc: {"start_h": _int, "end_h": _int},
    AtrRegime: {"tf": _INTERVAL, "len": _int, "median_len": _int, "lo": _float, "hi": _float},
    RelStrength: {"lookback_h": _int, "top_k": _int, "bottom_k": _int},
    Lifecycle: {"expiry_h": _float, "max_hold_h": _float, "tp1_close_pct": _float, "move_sl_to_be": _bool,
                "max_pending": _int, "be_at_r": _opt(_float), "tp1_at_r": _opt(_float),
                "close_at_utc_h": _opt(_int), "max_open_same_dir": _opt(_int), "runner_trail_swing": _opt(_int),
                "be_long_at_r": _opt(_float)},
}
# keys that may be absent (= null = the default, off)
_OPTIONAL = {Trigger: {"sweep_vol_mult", "box_bars", "squeeze_ratio", "vol_mult", "levels"},
             Entry: {"fvg_body_min", "leg_discount", "retest"},
             TakeProfit: {"max_rr", "single_target"},
             Lifecycle: {"be_at_r", "tp1_at_r", "close_at_utc_h", "max_open_same_dir", "runner_trail_swing",
                         "be_long_at_r"}}
_SECTIONS = {"trigger": Trigger, "structure": Structure, "entry": Entry, "sl": StopLoss, "tp": TakeProfit,
             "lifecycle": Lifecycle}
# trigger parameters each kind uses (required non-null); every other optional trigger key must be null
_TRIGGER_USES = {"htf_wick": {"wait_bars", "body_max", "wick_mult", "wick_min"},
                 "htf_sweep": set(),
                 "pin_sweep": {"body_max", "wick_mult", "wick_min", "disp_bars"},
                 "asian_range_sweep": set(),
                 "bos_displacement": set(),
                 "prior_day_deviation": set(),
                 "squeeze_breakout": {"box_bars", "squeeze_ratio", "vol_mult"},
                 "open_level_reclaim": {"levels"}}
_TRIGGER_OPTIONAL = {"wait_bars", "body_max", "wick_mult", "wick_min", "sweep_tf", "disp_bars", "sweep_vol_mult",
                     "box_bars", "squeeze_ratio", "vol_mult", "levels"}
_PIN_MAY_SET = {"sweep_tf", "sweep_vol_mult"}           # pin_sweep: null or set; every other kind: null
_MAY_SET = {"pin_sweep": _PIN_MAY_SET, "open_level_reclaim": {"wick_mult"}}     # keys a kind may set or leave null
_BREAK_WINDOW_KINDS = ("htf_wick", "bos_displacement")  # kinds whose setups carry a break-candle window


def _keys(raw: Any, path: str, allowed: set, required: set, errors: list) -> bool:
    """Unknown / missing keys of the mapping at ``path`` ("" = top level) into ``errors``; False if not a mapping."""
    if not isinstance(raw, dict):
        errors.append(f"{path or 'recipe'}: expected a mapping, got {raw!r}")
        return False
    pre = f"{path}." if path else ""
    errors += [f"{pre}{k}: unknown key" for k in raw if k not in allowed]
    errors += [f"{pre}{k}: missing key" for k in sorted(required - set(raw))]
    return True


def _section(raw: Any, path: str, cls: type, errors: list) -> Any:
    spec, opt = SCHEMA[cls], _OPTIONAL.get(cls, set())
    if not _keys(raw, path, set(spec), set(spec) - opt, errors):
        return None
    out, ok = {}, True
    for k, check in spec.items():
        if k not in raw:
            ok = ok and k in opt
            continue
        if isinstance(check, type):                     # a nested block (entry.leg_discount); null = off
            out[k] = None if raw[k] is None else _section(raw[k], f"{path}.{k}", check, errors)
            ok = ok and (raw[k] is None or out[k] is not None)
            continue
        try:
            out[k] = check(raw[k])
        except _Bad as e:
            errors.append(f"{path}.{k}: {e}")
            ok = False
    return cls(**out) if ok else None


_FILTERS = {"bias_1d": Bias1d, "kronos": Kronos, "session_utc": SessionUtc, "atr_regime": AtrRegime,
            "rel_strength": RelStrength}
_FILTER_SCALARS = ("min_risk_pct", "max_risk_pct")     # number filters (null = off)


def _filters(raw: Any, errors: list) -> Optional[Filters]:
    if not _keys(raw, "filters", {*_FILTERS, *_FILTER_SCALARS}, set(), errors):
        return None
    out = {k: _section(raw[k], f"filters.{k}", cls, errors) for k, cls in _FILTERS.items() if raw.get(k) is not None}
    ok = None not in out.values()
    for k in _FILTER_SCALARS:
        if raw.get(k) is not None:
            try:
                out[k] = _float(raw[k])
            except _Bad as e:
                errors.append(f"filters.{k}: {e}")
                ok = False
    return Filters(**out) if ok else None


def _consistency(r: Recipe) -> list:
    """Value ranges and part combinations the engine can run."""
    e = []
    k, a, rs = r.filters.kronos, r.filters.atr_regime, r.filters.rel_strength
    for path, v in [("trigger.swing_len", r.trigger.swing_len), ("trigger.wait_bars", r.trigger.wait_bars),
                    ("trigger.body_max", r.trigger.body_max), ("trigger.wick_mult", r.trigger.wick_mult),
                    ("trigger.wick_min", r.trigger.wick_min), ("trigger.disp_bars", r.trigger.disp_bars),
                    ("trigger.sweep_vol_mult", r.trigger.sweep_vol_mult),
                    ("trigger.box_bars", r.trigger.box_bars), ("trigger.squeeze_ratio", r.trigger.squeeze_ratio),
                    ("trigger.vol_mult", r.trigger.vol_mult),
                    ("structure.window_h", r.structure.window_h), ("tp.min_rr", r.tp.min_rr),
                    ("tp.max_rr", r.tp.max_rr),
                    ("lifecycle.expiry_h", r.lifecycle.expiry_h), ("lifecycle.max_hold_h", r.lifecycle.max_hold_h),
                    ("lifecycle.max_pending", r.lifecycle.max_pending),
                    ("lifecycle.max_open_same_dir", r.lifecycle.max_open_same_dir),
                    ("lifecycle.runner_trail_swing", r.lifecycle.runner_trail_swing),
                    ("filters.bias_1d.len", r.filters.bias_1d.len if r.filters.bias_1d else None),
                    ("filters.kronos.lookback", k.lookback if k else None),
                    ("filters.kronos.pred_len", k.pred_len if k else None),
                    ("filters.kronos.sample_count", k.sample_count if k else None),
                    ("filters.min_risk_pct", r.filters.min_risk_pct),
                    ("filters.max_risk_pct", r.filters.max_risk_pct), ("lifecycle.be_at_r", r.lifecycle.be_at_r),
                    ("lifecycle.be_long_at_r", r.lifecycle.be_long_at_r),
                    ("lifecycle.tp1_at_r", r.lifecycle.tp1_at_r),
                    ("filters.atr_regime.len", a.len if a else None),
                    ("filters.atr_regime.median_len", a.median_len if a else None),
                    ("filters.atr_regime.lo", a.lo if a else None),
                    ("filters.rel_strength.lookback_h", rs.lookback_h if rs else None),
                    ("filters.rel_strength.top_k", rs.top_k if rs else None),
                    ("filters.rel_strength.bottom_k", rs.bottom_k if rs else None)]:
        if v is not None and v <= 0:
            e.append(f"{path}: must be > 0, got {v!r}")
    if r.lifecycle.be_long_at_r is not None and r.lifecycle.be_at_r is not None:   # two break-even rules for longs
        e.append(f"lifecycle.be_long_at_r: must not be set together with lifecycle.be_at_r, got be_long_at_r "
                 f"{r.lifecycle.be_long_at_r!r}, be_at_r {r.lifecycle.be_at_r!r}")
    v = r.lifecycle.tp1_at_r
    if v is not None and v >= r.tp.min_rr:               # the picked TP1 (reward >= / > min_rr) lies beyond the leg
        e.append(f"lifecycle.tp1_at_r: must be < tp.min_rr ({r.tp.min_rr!r}), got {v!r}")
    v = r.tp.max_rr
    if v is not None and v <= r.tp.min_rr:               # a cap at or below the floor would reject every pick
        e.append(f"tp.max_rr: must be > tp.min_rr ({r.tp.min_rr!r}), got {v!r}")
    v, lo = r.filters.max_risk_pct, r.filters.min_risk_pct
    if v is not None and lo is not None and v <= lo:    # a cap at or below the floor would reject every setup
        e.append(f"filters.max_risk_pct: must be > filters.min_risk_pct ({lo!r}), got {v!r}")
    if a is not None and a.hi <= a.lo:                  # an empty band would reject every setup
        e.append(f"filters.atr_regime: hi must be > lo, got lo {a.lo!r}, hi {a.hi!r}")
    if k is not None and k.lookback > KRONOS_MAX_CONTEXT:
        e.append(f"filters.kronos.lookback: must be <= {KRONOS_MAX_CONTEXT} (Kronos max_context), got {k.lookback!r}")
    for path, v in (("filters.kronos.min_move_pct", k.min_move_pct if k else None),
                    ("filters.kronos.seed", k.seed if k else None)):
        if v is not None and v < 0:
            e.append(f"{path}: must be >= 0, got {v!r}")
    s = r.filters.session_utc
    if s is not None:
        if s.start_h < 0:
            e.append(f"filters.session_utc.start_h: must be >= 0, got {s.start_h!r}")
        if s.end_h > 24:
            e.append(f"filters.session_utc.end_h: must be <= 24, got {s.end_h!r}")
        if s.start_h >= s.end_h:
            e.append(f"filters.session_utc: start_h must be < end_h (no wrap past midnight), got start_h "
                     f"{s.start_h!r}, end_h {s.end_h!r}")
    v = r.lifecycle.close_at_utc_h
    if v is not None and not 0 <= v <= 23:
        e.append(f"lifecycle.close_at_utc_h: must be in [0, 23] (a UTC hour), got {v!r}")
    if not 0 < r.lifecycle.tp1_close_pct <= 100:
        e.append(f"lifecycle.tp1_close_pct: must be in (0, 100], got {r.lifecycle.tp1_close_pct!r}")
    if r.lifecycle.runner_trail_swing is not None and r.lifecycle.tp1_close_pct >= 100:
        e.append(f"lifecycle.runner_trail_swing: needs lifecycle.tp1_close_pct < 100 (a 100 % TP1 leaves no runner), "
                 f"got {r.lifecycle.tp1_close_pct!r}")
    uses = _TRIGGER_USES[r.trigger.kind]
    for k in sorted(_TRIGGER_OPTIONAL):
        v = getattr(r.trigger, k)
        if k in uses and v is None:
            e.append(f"trigger.{k}: required by trigger kind {r.trigger.kind!r}")
        elif k not in uses and v is not None and k not in _MAY_SET.get(r.trigger.kind, ()):
            e.append(f"trigger.{k}: not used by trigger kind {r.trigger.kind!r}; must be null")
    if r.trigger.kind == "asian_range_sweep" and TF_MS[r.trigger.tf] > TF_MS["1h"]:
        e.append(f"trigger.tf: trigger kind 'asian_range_sweep' needs a bar of at most 1h (every bar opening in "
                 f"[8, 13) UTC closes by 13:00), got {r.trigger.tf!r}")
    day, ms = TF_MS["1d"], TF_MS[r.trigger.tf]
    if r.trigger.kind == "prior_day_deviation" and (ms >= day or day % ms):
        e.append(f"trigger.tf: trigger kind 'prior_day_deviation' needs a bar shorter than 1d that divides 1d (the "
                 f"prior UTC day is a complete grid of trigger.tf bars), got {r.trigger.tf!r}")
    rng = [p for p in r.tp.pool if p in RANGE_TAGS]
    if rng and r.trigger.kind != "prior_day_deviation":
        e.append(f"tp.pool: {rng} needs trigger.kind 'prior_day_deviation' (its setups carry the prior-day range), "
                 f"got {r.trigger.kind!r}")
    if (r.structure.kind == "choch") != (r.structure.window_h is not None):
        e.append("structure.window_h: must be set exactly when structure.kind is 'choch'")
    if r.entry.zone == "break_window_ob_bb" and (r.trigger.kind not in _BREAK_WINDOW_KINDS
                                                 or r.structure.kind != "none"):
        e.append("entry.zone: 'break_window_ob_bb' needs trigger.kind 'htf_wick' or 'bos_displacement' and "
                 "structure.kind 'none'")
    if r.entry.zone == "box_edge" and (r.trigger.kind != "squeeze_breakout" or r.structure.kind != "none"):
        e.append("entry.zone: 'box_edge' needs trigger.kind 'squeeze_breakout' and structure.kind 'none'")
    if r.entry.zone != "box_edge" and r.trigger.kind == "squeeze_breakout" and r.structure.kind == "none":
        e.append("entry.zone: trigger.kind 'squeeze_breakout' with structure.kind 'none' needs entry.zone 'box_edge' "
                 f"(its setups carry the box, no break window), got {r.entry.zone!r}")
    if r.entry.zone == "level_reclaim" and (r.trigger.kind != "open_level_reclaim" or r.structure.kind != "none"):
        e.append("entry.zone: 'level_reclaim' needs trigger.kind 'open_level_reclaim' and structure.kind 'none'")
    if r.entry.zone not in ("break_window_ob_bb", "box_edge", "level_reclaim") and r.structure.kind != "choch":
        e.append(f"entry.zone: {r.entry.zone!r} needs structure.kind 'choch'")
    v = r.entry.fvg_body_min
    if v is not None and not 0 < v <= 1:
        e.append(f"entry.fvg_body_min: must be in (0, 1], got {v!r}")
    if v is not None and r.entry.zone != "pre_choch_fvg":
        e.append(f"entry.fvg_body_min: needs entry.zone 'pre_choch_fvg', got {r.entry.zone!r}")
    g = r.entry.leg_discount
    if g is not None:                                   # written so that a NaN fails every check
        if not g.lo >= 0:
            e.append(f"entry.leg_discount.lo: must be >= 0, got {g.lo!r}")
        if not g.hi <= 1:
            e.append(f"entry.leg_discount.hi: must be <= 1, got {g.hi!r}")
        if not g.lo < g.hi:                             # an empty band would reject every setup
            e.append(f"entry.leg_discount: lo must be < hi, got lo {g.lo!r}, hi {g.hi!r}")
        if r.entry.zone not in LEG_ZONES:
            e.append(f"entry.leg_discount: needs entry.zone in {list(LEG_ZONES)} (a zone with an impulse leg), got "
                     f"{r.entry.zone!r}")
    if (r.sl.buffer_pct is None) == (r.sl.buffer_atr is None):
        e.append("sl: exactly one of buffer_pct / buffer_atr must be set")
    for path, v in (("sl.buffer_pct", r.sl.buffer_pct), ("sl.buffer_atr", r.sl.buffer_atr)):
        if v is not None and v < 0:
            e.append(f"{path}: must be >= 0, got {v!r}")
    return e


def parse_recipe(raw: Any) -> Recipe:
    """Recipe from the YAML mapping; ``ValueError`` listing every problem."""
    errors: list = []
    if not _keys(raw, "", {"name", "filters", "meta", *_SECTIONS}, {"name", "filters", *_SECTIONS}, errors):
        raise ValueError("invalid recipe:\n  - " + "\n  - ".join(errors))
    meta = raw.get("meta", {})
    if not isinstance(meta, dict):
        errors.append(f"meta: expected a mapping, got {meta!r}")
    parts = {k: _section(raw[k], k, cls, errors) for k, cls in _SECTIONS.items() if k in raw}
    filters = _filters(raw["filters"], errors) if "filters" in raw else None
    name = raw.get("name")
    if "name" in raw and (not isinstance(name, str) or not name):
        errors.append(f"name: expected a non-empty string, got {name!r}")
    if not errors:
        r = Recipe(name=name, filters=filters, **parts, meta=dict(meta))
        errors = _consistency(r)
        if not errors:
            return r
    raise ValueError("invalid recipe:\n  - " + "\n  - ".join(errors))


def load_recipe(path: Path) -> Recipe:
    """Recipe from a YAML file; ``OSError`` when unreadable, ``ValueError`` for invalid YAML or an invalid recipe."""
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"{path}: invalid YAML: {e}") from None
    try:
        return parse_recipe(raw)
    except ValueError as e:
        raise ValueError(f"{path}: {e}") from None


def recipe_hash(r: Recipe) -> str:
    """12 hex chars of sha256 over the canonical JSON of the recipe's logic (every field except ``name`` and ``meta``, so
    a renamed or annotated copy hashes the same; an unset ``filters.kronos`` / ``filters.min_risk_pct`` /
    ``filters.max_risk_pct`` / ``filters.session_utc`` / ``filters.atr_regime`` / ``filters.rel_strength`` /
    ``lifecycle.be_at_r`` / ``lifecycle.tp1_at_r`` /
    ``lifecycle.close_at_utc_h`` / ``lifecycle.max_open_same_dir`` / ``lifecycle.runner_trail_swing`` /
    ``lifecycle.be_long_at_r`` / ``entry.fvg_body_min`` /
    ``entry.leg_discount`` / ``tp.max_rr`` /
    ``trigger.sweep_vol_mult`` / ``trigger.box_bars`` / ``trigger.squeeze_ratio`` / ``trigger.vol_mult`` /
    ``trigger.levels`` is left out, as before it existed; so is a ``tp.single_target`` or an ``entry.retest`` that is
    not true)."""
    d = asdict(r)
    del d["name"], d["meta"]
    for sec, k in (("filters", "kronos"), ("filters", "min_risk_pct"), ("filters", "max_risk_pct"),
                   ("filters", "session_utc"),
                   ("filters", "atr_regime"), ("filters", "rel_strength"), ("lifecycle", "be_at_r"), ("lifecycle", "tp1_at_r"),
                   ("lifecycle", "close_at_utc_h"), ("lifecycle", "max_open_same_dir"),
                   ("lifecycle", "runner_trail_swing"), ("lifecycle", "be_long_at_r"), ("entry", "fvg_body_min"),
                   ("entry", "leg_discount"),
                   ("tp", "max_rr"), ("trigger", "sweep_vol_mult"), ("trigger", "box_bars"),
                   ("trigger", "squeeze_ratio"), ("trigger", "vol_mult"), ("trigger", "levels")):
        if d[sec][k] is None:
            del d[sec][k]
    if d["tp"]["single_target"] is not True:
        del d["tp"]["single_target"]
    if d["entry"]["retest"] is not True:
        del d["entry"]["retest"]
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]


def diff_recipes(a: Recipe, b: Recipe) -> list[tuple[str, object, object]]:
    """Differing logic fields as (dotted path, a value, b value), sorted by path (``meta`` is skipped; every scalar
    field, the optional ones such as ``lifecycle.be_long_at_r`` included, is compared, null = None); a sub-block
    present on one side only (``filters.bias_1d``, ``filters.kronos``, ``filters.session_utc``,
    ``filters.atr_regime``, ``filters.rel_strength``, ``entry.leg_discount``) is one entry with its plain dict /
    None."""
    out: list = []

    def walk(x: Any, y: Any, path: str) -> None:
        if is_dataclass(x) and is_dataclass(y) and type(x) is type(y):
            for f in fields(x):
                if path or f.name != "meta":
                    walk(getattr(x, f.name), getattr(y, f.name), f"{path}.{f.name}" if path else f.name)
        elif x != y:
            out.append((path, asdict(x) if is_dataclass(x) else x, asdict(y) if is_dataclass(y) else y))

    walk(a, b, "")
    return sorted(out, key=lambda e: e[0])
