"""Generic bar-by-bar engine: a recipe on one symbol's closed entry-TF bars (port of legacy ``simulate`` of both
evaluators, with the parts of ``u2algo.parts``).

Per entry bar i, as legacy: (1) advance resting limits — fill → expiry → MISSED (TP1 reached first) → BIAS_FLIP;
in the fill branch a set ``filters.session_utc`` cancels a limit reached on bar i when bar i's open hour (UTC,
(t // 1 h) % 24, as ``Trade.hour_utc``) lies outside [start_h, end_h): funnel OFF_SESSION, not fired (no FILLED count
or event, and not SKIPPED while a position is open); an untouched limit rests on, so expiry / MISSED / BIAS_FLIP are
unchanged (``u2algo.parts.filters.off_session``; a clock fact known before bar i opens); with ``entry.retest`` a limit
not yet confirmed (``u2algo.parts.entry.RetestCand``, armed with the zone's top / bot) replaces the fill step
(``u2algo.parts.entry.retest_step``): bar i reaching the near edge (long top / short bot; ``reached``, the fill test)
touches it, a close beyond the far edge (long close < bot, short close > top) cancels it — funnel ZONE_BROKEN, a CANCELLED event
— else a touch closing strictly beyond the near edge in the trade direction confirms it (no fill and no event on bar i;
from bar i + 1 it takes the fill branch above at the same limit and expiry); expiry / MISSED / BIAS_FLIP then run as
before, but a touched, still unconfirmed limit ends under NO_REJECTION instead (``u2algo.parts.entry.retest_end_key``);
so ARMED = FILLED + OFF_SESSION + EXPIRED + MISSED + BIAS_FLIP + ZONE_BROKEN + NO_REJECTION + the limits still resting
after the last bar; (2) register the setups
known at i (SEEN, bias gate, replace same-direction pending); (3) advance pending setups through the structure stage
and arm limits; (4) the open position (one at a time) steps, or the first filled limit opens one
(the fill bar checks the stop only; same-bar stop first; the ``lifecycle.be_at_r`` break-even and its long-only twin
``lifecycle.be_long_at_r`` live in ``positions.step``: not a veto, so no funnel key and no event kind of their own;
their exits are ``CLOSED``, why ``BE``).
The ``lifecycle.close_at_utc_h`` clock exit also lives in ``positions.step``: a post-fill bar of the open position whose
open time is at or after ``positions.session_deadline(open_t, close_at_utc_h)`` (the first close_at_utc_h:00 UTC
strictly after the fill bar's open) closes it at the bar's close after the stop / TP1 / TP2 checks and before MAX_HOLD;
not a veto either (no funnel key, no event kind): its exits are ``CLOSED``, why ``SESSION_END``, the rest a taker leg.
``lifecycle.tp1_at_r`` acts on the fill only (``u2algo.parts.tp.fill_targets``): the position's TP1 is the limit ±
tp1_at_r · |limit − stop| and its TP2 the picked TP1 (the picked TP2 is dropped); arming (RR_LT_MIN / NO_TARGET) and
the resting limit (MISSED, EXPIRED, BIAS_FLIP) keep the picked pair. Not a veto: no funnel key, no event kind of its
own. ``lifecycle.runner_trail_swing`` (n) lives in ``positions.step`` (the exit rules: after TP1 no TP2 / max-hold exit,
a stop exit why ``TRAIL``) and here: the per-bar levels of the last confirmed entry-TF swing low / high
(``u2algo.parts.trail.swing_levels`` over the chart's high / low, bar j confirmed at the close of bar j + n) are
computed once per replay, and after the step of a still-open position that has hit TP1 (from the TP1 bar on)
``u2algo.parts.trail.trail`` may tighten its stop to bar i's level (swing low for a long, high for a short) for the
stop check of bar i + 1; the ``TP1`` event's ``sl`` is the stop after that bar's trail. Not a veto: no funnel key, no
event kind of its own (its exits are ``CLOSED``, why ``TRAIL``); a runner holds the symbol (fills meanwhile are
SKIPPED) and, still open at the last bar, has its ``FILLED`` and ``TP1`` but no ``CLOSED``. Only data closed by bar
i's close is used.

Setup-stage funnel keys (``trigger.build_setups``, counted before the bar loop, the funnel the run starts from): pin
PINS / NO_SWEEP / NO_VOL_SPIKE (``trigger.sweep_vol_mult``: the pin's earliest same-direction sweep candle, row j of
the sweep_tf frame, has volume below sweep_vol_mult x the mean volume of rows j - 20 .. j - 1, or fewer than 20 rows
before it, a NaN in that window or a mean <= 0; the pin emits no setup, so it never counts NO_15M_FVG / DISP_TAKEN /
SEEN; ``u2algo.parts.trigger``); ``trigger.kind`` ``asian_range_sweep`` counts UTC days with at least one
``trigger.tf`` bar opening in [8, 13): NO_ASIAN_RANGE (the day's [0, 8) bars incomplete or of zero height; the day
emits nothing) and NO_MANIPULATION (a range, but no bar in [8, 13) with a wick beyond it and a close back inside); each
of its setups is then SEEN on the entry bar opening at its trigger bar's close (``u2algo.parts.trigger``).
``trigger.kind`` ``bos_displacement`` counts ``trigger.tf`` bars whose close lies within the entry data (t[0] <= close <
t[-1] + entry TF): NO_BOS (the bar's close breaks no confirmed, still unbroken swing high / low: the legacy htf_wicks
break rule) and NO_DISPLACEMENT (a break whose |close - open| is not above 1.5 x the mean high - low of the 14
trigger.tf bars before it, or fewer than 14 such bars, a NaN in them or on the bar, or a mean <= 0; the break still
consumes the swing); a passing break is SEEN on the entry bar opening at its close (none: dropped, never SEEN) with
the break candle's window for zone ``break_window_ob_bb`` (``u2algo.parts.trigger``). ``trigger.kind``
``prior_day_deviation`` counts UTC days with at least one ``trigger.tf`` bar: NO_PRIOR_RANGE (the prior UTC day's
trigger.tf bars incomplete on their grid or of zero height / NaN — always the data's first day; the day emits nothing)
and NO_DEVIATION (a prior-day range, but no bar of the day with a wick beyond its high / low and a close back inside);
each of its setups is SEEN on the entry bar opening at its trigger bar's close (none: dropped, never SEEN) and carries
the prior-day range, which ``Targets.pick`` receives at arming (``rng``) for the tp pool tags RANGE_EQ / RANGE_EXT
(``u2algo.parts.tp.range_levels``; every other setup passes nan, which no pick selects). ``trigger.kind``
``squeeze_breakout`` counts ``trigger.tf`` bars whose close lies within the entry data (t[0] <= close < t[-1] + entry
TF), in this order: NO_SQUEEZE (the box W(k) = the box_bars trigger.tf rows before bar k is not usable: k < box_bars,
a ratio RMA ATR(14) / median of that ATR on the 500 rows before (``u2algo.parts.filters.regime_ratio``) in W(k) NaN or
>= squeeze_ratio, a NaN high / low in W(k), max high <= min low, or a row of W(k) that is itself a close outside its
own squeezed box — volume not read for that, so only the first close outside a box counts and a break failing the
volume test uses the box up too), NO_BREAK (close[k] inside [min low, max high] of W(k), or NaN) and VOL_LT_MULT
(volume[k] below vol_mult x the mean volume of the 20 trigger.tf rows before k, or fewer than 20 such rows, a NaN in
them or on bar k, or a mean <= 0); a passing bar is SEEN on the entry bar opening at its close (none: dropped, never
SEEN), its level the opposite box edge (sl anchor ``level``) and its box (``Setup.box_hi`` / ``box_lo``) carried for
the entry zone (``u2algo.parts.trigger``), which zone ``box_edge`` reads. ``trigger.kind`` ``open_level_reclaim``
counts ``trigger.tf`` bars whose close lies within the entry data (t[0] <= close < t[-1] + entry TF), one key each, in
this order: NO_OPEN_LEVEL (no tag of ``trigger.levels`` defined for the bar: WO / PWO / MO = the open of the trigger.tf
bar opening exactly at its UTC week start / 7 d before / its UTC month start, missing from the frame or NaN),
NO_DEVIATION (no defined level strictly inside (low, high), or a NaN open / high / low / close), NO_RECLAIM (a level
inside (low, high) but none strictly inside a wick: the body crossed every one) and WICK_LT_MIN (``trigger.wick_mult``
set: a level inside a wick, but every such side's wick below wick_mult x |close - open|); a passing bar (short when
both sides pass) is SEEN on the entry bar opening at its close (none: dropped, never SEEN) with ext = its low / high
and level = the reclaimed open nearest its body (``u2algo.parts.trigger``), which zone ``level_reclaim`` reads. No
once-per-level state: REPLACED / DUP_OR_CAP / max_pending act on its setups as on every kind's.

Arming order (funnel keys): DUP_OR_CAP (structure ``none`` only, first, as Pine f_mpaEmit) → ATR_NA (ATR buffer) →
NO_ZONE / NO_OB / NO_FVG / NO_BOX / NO_LEVEL / FVG_BODY_LT_MIN (``entry.fvg_body_min``, zone ``pre_choch_fvg``: an FVG
was picked but its middle candle has no range or |close − open| below fvg_body_min · (high − low); NO_FVG = no FVG
picked; NO_BOX = zone ``box_edge`` on a setup carrying no box (nan), never a squeeze_breakout setup: the zone is the
setup's box, its limit the broken edge (touch) or the box mid (ce), armed on the registration bar i with close[i], so a
long limit at box_hi arms only when close[i] > box_hi, else NO_PULLBACK and the setup is gone; NO_LEVEL = zone
``level_reclaim`` on a setup whose level is nan, never an open_level_reclaim setup: the zone is the reclaimed level to
the wick extreme (long top level / bottom ext, short top ext / bottom level), its limit the level (touch) or their
midpoint (ce), armed on the registration bar i with close[i], so a long limit arms only when close[i] > the limit, else
NO_PULLBACK and the setup is gone; ``u2algo.parts.entry``) →
SL_INVALID → RISK_LT_MIN (``filters.min_risk_pct``: |limit − stop| · 100 / limit strictly
below it, both fixed on bar i; ``u2algo.parts.filters.min_risk``) → RISK_GT_MAX (``filters.max_risk_pct``: the same
risk strictly above it; ``u2algo.parts.filters.max_risk``) → NO_PULLBACK → CAP (structure ``choch`` only, as Pine
f_sweepArm) → RR_LT_MIN / NO_TARGET → TP2_PRESENT (``tp.single_target``: the pick returned a TP2, i.e. a pool level
strictly past TP1 in the trade direction, from the limit, stop and close of bar i and the pool as of bar i; armed
setups thus have tp2 = nan and exit 100 % at TP1 / SL / BE / SESSION_END / MAX_HOLD; ``u2algo.parts.tp.tp2_present``) →
RR_GT_MAX
(``tp.max_rr``: the picked TP1 lies strictly beyond max_rr R of the limit, |tp1 − limit| > max_rr · |limit − stop|,
all fixed on bar i; ``u2algo.parts.tp.rr_gt_max``) → NOT_DISCOUNT (``entry.leg_discount``: the limit's retracement of
the last impulse leg — long (leg_high − limit), short (limit − leg_low), over leg_high − leg_low — lies outside
[lo, hi]; fail-closed — also NOT_DISCOUNT — for a NaN leg end, leg_high <= leg_low or a missing swing. Structure
``choch``: the leg runs from Setup.ext to the max high / min low of the entry bars from the first one opening at/after
Setup.anchor_t through the CHoCH bar i; zone ``break_window_ob_bb``: from the trigger.tf swing low / high state
(legacy leg_changes) at the break bar k (opening at Setup.window[0]) to the max high / min low of the trigger.tf bars
k .. the last one closed by bar i's close (``_Run.legs``); with atr_regime and Kronos off it counts exactly the setups
the gate removes that would otherwise arm; ``u2algo.parts.entry.not_discount``) → VOL_REGIME (``filters.atr_regime``:
on the ``tf`` frame the RMA true-range ATR(len) of the last tf bar k closed by bar i's close (open + tf <= t[i] + entry
TF) over the median of that ATR on tf bars k - median_len .. k - 1 lies outside [lo, hi]; fail-closed — also
VOL_REGIME — when no tf bar has closed, k < median_len, a NaN in the ATR of bar k or of the window, or a median <= 0; for structure ``choch`` bar i is
the CHoCH bar; ``u2algo.parts.filters.vol_regime``) → KRONOS_EARLY /
KRONOS_NA / KRONOS_VETO (``filters.kronos``, last so the model only sees setups that would otherwise arm;
``u2algo.parts.kronos_filter``) → ARMED. Legacy pin checks NO_PULLBACK
before SL_INVALID and has no cap. For the pin recipes the two checks cannot both fail (the stop lies beyond the untaken
extreme, the close inside it), and on the legacy 10-coin cache the pin candidate list is empty whenever a setup arms, so
max_pending never binds (Task 3 report).

Cross-symbol funnel key (not counted here: the replay is per symbol and ignores the key): CONCENTRATED
(``lifecycle.max_open_same_dir``: a fill refused because that many accepted positions of its direction were already
open across the run's symbols at its open time; its trade is dropped, a refused position still open at the last bar
included, and FILLED / SKIPPED keep the replay's counts; ``u2algo.parts.portfolio.cap_same_dir``, applied once over all
symbols' results in ``u2algo.__main__._run_symbols``). Slot-effect approximation: the replay is not re-run, so the
refused fill's symbol stays busy in its own replay for the refused position's life (limits it SKIPPED, or fills it could
have taken, in that time are not simulated). WEAK_RS (``filters.rel_strength``, the same kind of post-pass, applied
before the cap so a dropped fill takes no slot): a fill dropped because its symbol is not among the top_k (long) /
bottom_k (short) of the run's symbols ranked by the return close[L] / close[L - lookback_h h] - 1 of their 1h closes,
L = the last 1h bar closed at or before the fill's open (ret desc, name asc), or because its own symbol has no such
return (fail closed); same counting and slot-effect approximation (``u2algo.parts.portfolio.rel_strength``).

``SymbolResult.events`` logs the lifecycle for the paper runner (``u2algo.runner.paper``), in engine order, each at the
open time ``t`` of the entry bar on whose close it is known: ``ARMED`` (a limit rests from the next bar: ``limit``,
``sl``, ``tp1``, ``tp2``, ``src``: the picked pair), ``FILLED`` (``open_t`` = ``t``, ``entry``, ``sl``, ``tp1``,
``tp2``, ``src``: the position's targets, as ``TP1`` / ``CLOSED`` and ``Trade.tp1`` / ``Trade.tp2``),
``TP1`` (partial at ``tp1``, stop now ``sl``), ``CLOSED`` (the ``Trade.to_dict`` fields, ``close_t`` = ``t``) and
``CANCELLED`` (a resting limit left the book on bar ``t`` without a fill: ``limit``, ``src`` as its ``ARMED``,
``armed_t``, the ``t`` of that ``ARMED``, and ``reason``, its funnel key — ``EXPIRED``, ``MISSED``, ``BIAS_FLIP``,
``OFF_SESSION``, or ``SKIPPED``: reached while the position slot was taken; several limits of one direction can leave
on the same bar). Every ``ARMED`` is followed by exactly one ``FILLED`` or ``CANCELLED`` of the same ``dir`` /
``limit`` (a ``CANCELLED`` names it by ``armed_t``), unless it still rests at the last bar. A position still open at
the last bar has its ``FILLED`` (and ``TP1``) but no ``CLOSED``. Logging only: no decision reads it. Prices are
floats, ``tp2`` None for a single target (JSON-ready).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from u2algo.engine import chart
from u2algo.engine.positions import FILL_RULES, HOUR_MS, Position, Trade, excursion, legs, reached, step
from u2algo.kronos.predictor import Forecaster, default_forecaster
from u2algo.legacy.ict_sweep_eval import Brk, Cand
from u2algo.parts import entry, sl, structure, trigger
from u2algo.parts.filters import bias_1d, max_risk, min_risk, off_session, regime_ratio, vol_regime
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.tp import Targets, fill_targets, rr_gt_max, tp2_present
from u2algo.parts.trail import swing_levels, trail
from u2algo.parts.trigger import Setup
from u2algo.recipe import Recipe, SessionUtc
from u2algo.timeframes import TF_MS

ENTRY_TFS = ("3m", "5m", "15m")
COST_MODELS = ("flat", "fills")


@dataclass(frozen=True)
class RunConfig:
    entry_tf: str
    costs: str = "fills"
    fill_rule: str = "through"

    def __post_init__(self) -> None:
        for name, value, allowed in (("entry_tf", self.entry_tf, ENTRY_TFS), ("costs", self.costs, COST_MODELS),
                                     ("fill_rule", self.fill_rule, FILL_RULES)):
            if value not in allowed:
                raise ValueError(f"RunConfig.{name}: invalid value {value!r}; expected one of {list(allowed)}")


@dataclass
class SymbolResult:
    trades: list = field(default_factory=list)
    funnel: dict = field(default_factory=dict)
    events: list = field(default_factory=list)       # lifecycle log (module docstring); the worker carries only the
    #                                                  FILLED of the position open at the last bar (portfolio.still_open)


def _px(x: float) -> Optional[float]:
    return None if math.isnan(x) else float(x)


def hours_to_bars(hours: float, entry_tf: str) -> float:
    """A recipe duration in entry-TF bars (legacy: 12 h → 48 @15m, 4 h → 48 @5m, 24 h → 96 @15m / 288 @5m)."""
    return hours * 3_600_000 / TF_MS[entry_tf]


def required_intervals(recipe: Recipe, entry_tf: str) -> list[str]:
    tr = recipe.trigger
    ivs = [entry_tf, tr.tf]
    if tr.kind == "pin_sweep":
        ivs.append(tr.sweep_tf or entry_tf)
    if recipe.tp.source_tf != "entry":
        ivs.append(recipe.tp.source_tf)
    if recipe.filters.bias_1d is not None:
        ivs.append("1d")
    if recipe.filters.kronos is not None:
        ivs.append(recipe.filters.kronos.tf)
    if recipe.filters.atr_regime is not None:
        ivs.append(recipe.filters.atr_regime.tf)
    return list(dict.fromkeys(ivs))


class _Run:
    """State of one (recipe, symbol) replay."""

    session: Optional[SessionUtc] = None        # filters.session_utc (None = off); set per run in __init__
    regime: Optional[tuple] = None              # filters.atr_regime: (cfg, ratio per tf bar, tf bar close times)
    legs: Optional[entry.HtfLegs] = None        # entry.leg_discount with zone break_window_ob_bb: the trigger.tf leg

    def __init__(self, recipe: Recipe, cfg: RunConfig, data: dict[str, pd.DataFrame], symbol: str = "",
                 forecaster: Optional[Forecaster] = None):
        self.r, self.rule = recipe, cfg.fill_rule
        self.ch = chart.build(data[cfg.entry_tf], symbol, cfg.entry_tf)
        t = self.ch.t
        b = recipe.filters.bias_1d
        self.bias: Optional[np.ndarray] = bias_1d(data["1d"], b.len, t) if b else None
        self.session = recipe.filters.session_utc
        a = recipe.filters.atr_regime
        if a is not None:
            tf_df = data[a.tf]
            self.regime = (a, regime_ratio(tf_df, a.len, a.median_len),
                           tf_df.index.to_numpy(dtype=np.int64) + TF_MS[a.tf])
        tr = recipe.trigger
        if recipe.entry.leg_discount is not None and recipe.entry.zone == "break_window_ob_bb":
            self.legs = entry.htf_legs(data[tr.tf], tr.swing_len, TF_MS[tr.tf])
        k = recipe.filters.kronos
        self.kronos = None if k is None else KronosFilter(
            k, data[k.tf], symbol, default_forecaster() if forecaster is None else forecaster)
        self.entry_ms = TF_MS[cfg.entry_tf]
        self.setups, self.funnel = trigger.build_setups(recipe.trigger, cfg.entry_tf, t, data)
        self.targets = Targets(recipe, self.ch, cfg.entry_tf, data, symbol)
        self.expiry = hours_to_bars(recipe.lifecycle.expiry_h, cfg.entry_tf)
        self.window = hours_to_bars(recipe.structure.window_h, cfg.entry_tf) if recipe.structure.window_h else 0.0
        self.cands: list[Cand] = []
        self.pending: list[Setup] = []
        self.events: list[dict] = []

    def advance_cands(self, i: int) -> list:
        """Legacy f_mpaAdvance: fired candidates of bar i; expired / missed / bias-flipped ones dropped."""
        hi, lo, f, fired = self.ch.h[i], self.ch.l[i], self.funnel, []
        for cd in self.cands:
            cd.waited += 1
            if cd.created >= i:
                continue
            held = isinstance(cd, entry.RetestCand) and not cd.confirmed     # entry.retest: no fill before a rejection
            if held and entry.retest_step(cd, hi, lo, self.ch.c[i], self.rule):
                cd.active = False
                self.ended(cd, i, entry.ZONE_BROKEN)
            elif not held and reached(cd.dir == -1, hi, lo, cd.limit, self.rule):
                cd.active = False
                off = off_session(self.session, int(self.ch.t[i]))
                if off:
                    f[off] += 1
                    self.cancelled(cd, i, off)
                else:
                    fired.append(cd)
                    f["FILLED"] += 1
            elif cd.waited > self.expiry:
                cd.active = False
                self.ended(cd, i, entry.retest_end_key(cd, "EXPIRED"))
            elif reached(cd.dir == 1, hi, lo, cd.tp1, self.rule):
                cd.active = False
                self.ended(cd, i, entry.retest_end_key(cd, "MISSED"))
            elif self.bias is not None and self.bias[i] != cd.dir:
                cd.active = False
                self.ended(cd, i, entry.retest_end_key(cd, "BIAS_FLIP"))
        self.cands = [cd for cd in self.cands if cd.active]
        return fired

    def ended(self, cd: Cand, i: int, key: str) -> None:
        """Count a resting limit that left the book on bar i without a fill under funnel ``key`` and log it."""
        self.funnel[key] += 1
        self.cancelled(cd, i, key)

    def cancelled(self, cd: Cand, i: int, reason: str) -> None:
        """Log that a resting limit left the book on bar i without a fill (``reason``: its funnel key; ``armed_t``:
        the bar of its ARMED)."""
        self.events.append({"kind": "CANCELLED", "t": int(self.ch.t[i]), "dir": int(cd.dir), "limit": float(cd.limit),
                            "reason": reason, "src": cd.src, "armed_t": int(self.ch.t[cd.created])})

    def register(self, i: int, s: Setup) -> None:
        f = self.funnel
        f["SEEN"] += 1
        if self.bias is not None and self.bias[i] == 0:
            f["BIAS_UNDEF"] += 1
        elif self.bias is not None and self.bias[i] != s.dir:
            f["COUNTER_BIAS"] += 1
        elif self.r.structure.kind == "none":
            self.arm(i, s, None)
        else:
            before = len(self.pending)
            self.pending = [p for p in self.pending if p.dir != s.dir]
            f["REPLACED"] += before - len(self.pending)
            self.pending.append(s)

    def advance_pending(self, i: int) -> None:
        """Legacy _sweep_emit / pin _advance_pending: fail → wait for activation → bias → TAKEN → CHoCH or timeout."""
        f, keep = self.funnel, []
        for s in self.pending:
            if s.fail:
                if i >= s.fail_i:
                    f[s.fail] += 1
                else:
                    keep.append(s)
            elif i < s.act_i:
                keep.append(s)
            elif self.bias is not None and self.bias[i] != s.dir:
                f["PENDING_BIAS_FLIP"] += 1
            elif structure.taken(s, self.ch.l[i], self.ch.h[i]):
                f["TAKEN"] += 1
            else:
                brk = structure.choch_at(self.ch, i, s)
                if brk is not None:
                    self.arm(i, s, brk)
                elif i >= s.win_i + self.window:
                    f["CHOCH_TIMEOUT"] += 1
                else:
                    keep.append(s)
        self.pending = keep

    def arm(self, i: int, s: Setup, brk: Optional[Brk]) -> None:
        r, f, d, cl = self.r, self.funnel, s.dir, self.ch.c[i]
        cap = r.lifecycle.max_pending
        if r.structure.kind == "none" and (any(cd.dir == d and cd.trig_t == s.key for cd in self.cands)
                                           or len(self.cands) >= cap):
            f["DUP_OR_CAP"] += 1
            return
        atr = self.ch.atr14[i]
        if sl.uses_atr(r.sl) and (math.isnan(atr) or atr <= 0):
            f["ATR_NA"] += 1
            return
        z = entry.find_zone(r.entry, self.ch, i, s, brk)
        if z is None:
            f[entry.miss_key(r.entry, self.ch, i, s, brk)] += 1
            return
        stop = sl.stop(r.sl, s, z, atr)
        if (stop >= z.px) if d == 1 else (stop <= z.px):
            f["SL_INVALID"] += 1
            return
        tight = min_risk(r.filters.min_risk_pct, z.px, stop)
        if tight:
            f[tight] += 1
            return
        wide = max_risk(r.filters.max_risk_pct, z.px, stop)
        if wide:
            f[wide] += 1
            return
        if (z.px >= cl) if d == 1 else (z.px <= cl):
            f["NO_PULLBACK"] += 1
            return
        if r.structure.kind != "none" and len(self.cands) >= cap:
            f["CAP"] += 1
            return
        tp1, tp2, miss = self.targets.pick(i, d, z.px, abs(z.px - stop), cl, rng=(s.range_hi, s.range_lo))
        if miss:
            f[miss] += 1
            return
        stacked = tp2_present(r.tp.single_target, tp2)
        if stacked:
            f[stacked] += 1
            return
        far = rr_gt_max(r.tp.max_rr, z.px, stop, tp1)
        if far:
            f[far] += 1
            return
        g = r.entry.leg_discount
        shallow = None if g is None else entry.not_discount(
            g, d, z.px, *entry.impulse_leg(r.entry, self.ch, i, s, self.legs, int(self.ch.t[i]) + self.entry_ms))
        if shallow:
            f[shallow] += 1
            return
        wild = vol_regime(*self.regime, int(self.ch.t[i]) + self.entry_ms) if self.regime is not None else None
        if wild:
            f[wild] += 1
            return
        veto = self.kronos.check(int(self.ch.t[i]) + self.entry_ms, d) if self.kronos is not None else None
        if veto:
            f[veto] += 1
            return
        f["ARMED"] += 1
        cand = (d, s.key, z.px, stop, tp1, tp2, i, r.entry.zone)
        self.cands.append(entry.RetestCand(*cand, top=z.top, bot=z.bot) if r.entry.retest else Cand(*cand))
        self.events.append({"kind": "ARMED", "t": int(self.ch.t[i]), "dir": int(d), "limit": float(z.px),
                            "sl": float(stop), "tp1": float(tp1), "tp2": _px(tp2), "src": r.entry.zone})

    def run(self, symbol: str) -> SymbolResult:
        ch, lc, f = self.ch, self.r.lifecycle, self.funnel
        by_reg: dict[int, list] = {}
        for s in self.setups:
            by_reg.setdefault(s.reg_i, []).append(s)
        trades: list[Trade] = []
        pos: Optional[Position] = None
        src, open_i = "", 0
        n = lc.runner_trail_swing
        swings = None if n is None else swing_levels(ch.h, ch.l, n)     # (swing-low, swing-high) level per bar

        def done(p: Position, i: int) -> None:
            bias = 0 if self.bias is None else int(self.bias[open_i])
            trades.append(Trade(symbol, p.dir, p.open_t, int(ch.t[i]), float(p.entry), float(p.sl), float(p.tp1),
                                float(p.tp2), float(p.r), p.why, legs(p, lc), src, float(p.mae_r), float(p.mfe_r),
                                i - open_i, bias, (p.open_t // HOUR_MS) % 24))
            self.events.append({"kind": "CLOSED", "t": int(ch.t[i]), **trades[-1].to_dict()})

        for i in range(len(ch.t)):
            ti, hi, lo, cl = int(ch.t[i]), ch.h[i], ch.l[i], ch.c[i]
            fired = self.advance_cands(i)
            for s in by_reg.get(i, ()):
                self.register(i, s)
            if self.pending:
                self.advance_pending(i)
            if pos is not None and pos.r is None:
                excursion(pos, hi, lo, False)
                tp1_was = pos.tp1_hit
                closed = step(pos, hi, lo, cl, ti, False, lc, self.rule)
                if swings is not None and pos.tp1_hit and not closed:
                    trail(pos, swings[0 if pos.dir == 1 else 1][i], cl)
                if pos.tp1_hit and not tp1_was:
                    self.events.append({"kind": "TP1", "t": ti, "dir": int(pos.dir), "open_t": pos.open_t,
                                        "tp1": float(pos.tp1), "sl": float(pos.sl_now)})
                if closed:
                    done(pos, i)
                f["SKIPPED"] += len(fired)
                for cd in fired:
                    self.cancelled(cd, i, "SKIPPED")
                continue
            for cd in fired:
                if pos is None or pos.r is not None:
                    tp1, tp2 = fill_targets(lc.tp1_at_r, cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2)
                    pos, src, open_i = Position(cd.dir, cd.limit, cd.sl, tp1, tp2, ti), cd.src, i
                    self.events.append({"kind": "FILLED", "t": ti, "dir": int(cd.dir), "open_t": ti,
                                        "entry": float(cd.limit), "sl": float(cd.sl), "tp1": float(tp1),
                                        "tp2": _px(tp2), "src": cd.src})
                    excursion(pos, hi, lo, True)
                    if step(pos, hi, lo, cl, ti, True, lc, self.rule):
                        done(pos, i)
                else:
                    f["SKIPPED"] += 1
                    self.cancelled(cd, i, "SKIPPED")
        return SymbolResult(trades, dict(f), self.events)


def run_symbol(recipe: Recipe, cfg: RunConfig, data: dict[str, pd.DataFrame], symbol: str = "",
               forecaster: Optional[Forecaster] = None) -> SymbolResult:
    """Replay ``recipe`` on one symbol. ``data``: interval -> frame (index ``t`` = int64 open ms ascending; float
    open/high/low/close), at least ``required_intervals(recipe, cfg.entry_tf)``. ``symbol`` names the trades and keys
    the disk feature cache (``u2algo.engine.features``; used only when ``U2ALGO_FEATURES`` is set) and the Kronos
    forecast cache. ``forecaster`` serves ``filters.kronos`` (default: ``u2algo.kronos.predictor.default_forecaster``,
    Kronos-small behind ``data/kronos``)."""
    missing = [iv for iv in required_intervals(recipe, cfg.entry_tf) if iv not in data]
    if missing:
        raise ValueError(f"run_symbol: data lacks interval(s) {missing} required by recipe {recipe.name!r}")
    tr = recipe.trigger
    if tr.kind != "pin_sweep" and TF_MS[tr.tf] % TF_MS[cfg.entry_tf]:
        raise ValueError(f"run_symbol: trigger.tf {tr.tf} is not a multiple of entry TF {cfg.entry_tf}")
    if len(data[cfg.entry_tf]) == 0:
        return SymbolResult()
    return _Run(recipe, cfg, data, symbol, forecaster).run(symbol)
