#!/usr/bin/env python3
"""Pin → 15m sweep → 5m CHoCH → FVG setup evaluation (spec docs/superpowers/specs/2026-11-08-pin-sweep-fvg-design.md).

1h pin bar · a 15m sweep (fractal 5) inside the pin's hour · 15m displacement = an FVG-forming candle structure (middle candle within 4 bars; operator 2026-11-08)
· 5m CHoCH (luxalgo) within 48 bars · resting limit at the most recent unmitigated 5m FVG (touch / ce) · SL 0.2 % beyond
the pin tip · TP1/TP2 = nearest / next opposite 15m OB or BB (TP1 R:R must exceed 1.8) · no 1d bias.
Steps on closed 5m bars; every 1h / 15m quantity is used only from the 5m bar that closes its higher-TF bar.
Helpers are imported from scripts/ict_sweep_eval.py; engine.smc_v2.luxalgo is used read-only.
usage: python scripts/ict_pin_fvg_eval.py --months 12 --cache C:/tmp/ict_cache
       --out docs/superpowers/reports/2026-11-08-pin-sweep-fvg-eval.md [--symbols SOLUSDT,...]
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from u2algo.legacy.ict_sweep_eval import (  # noqa: E402
    COST_FRAC, LIVE_WINDOW, SYMBOLS, TF_MS, Brk, Cand, HtfSweep, Params, Pos, _fmt, _mitigated_at, fetch_klines,
    find_choch, htf_sweeps, keep_fvg, pine_fvg_threshold, position_step, summarize)
from u2algo.smc.luxalgo import LuxConfig, analyze  # noqa: E402  (vendored SMC port)

M5 = 300_000
TF_MS.setdefault("5m", M5)          # fetch_klines pages by TF_MS[interval]; ict_sweep_eval has no 5m key
M15 = TF_MS["15m"]
H1 = TF_MS["1h"]
DAY = TF_MS["1d"]

SWEEP_SIZE = 5           # 15m fractal size for the swept swing (spec §1.2)
DISP_BARS = 4            # 15m bars after the sweep bar in which the FVG's middle (displacement) candle must lie
CHOCH_BARS = 48          # 5m bars after the displacement candle closes
SL_FRAC = 0.002          # 0.2 % beyond the pin tip
MIN_RR = 1.8             # TP1 R:R must be strictly above this
WICK_4H_AVG_R = 0.130    # reference: Wick 4h pooled avg R, docs/superpowers/reports/2026-11-08-ict-sweep-eval.md
PRM = Params(timeout=288, use_bias=False)    # expiry 24 h; 50 % at TP1 → BE → TP2; max hold 36 h
NEVER = 10 ** 12


@dataclass(frozen=True)
class Pin:
    dir: int
    t: int          # 1h open time
    low: float
    high: float


def pin_bars(df1h: pd.DataFrame, body_max: float = 0.40, wick_mult: float = 1.5, wick_min: float = 0.40) -> list:
    """1h rejection candles: body ≤ body_max·range, rejection wick ≥ wick_mult·body and ≥ wick_min·range.
    Direction = the qualifying wick (lower → long); both qualifying → the longer one, equal → skipped."""
    o, h, l, c = (df1h[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    t = df1h.index.to_numpy(dtype=np.int64)
    out = []
    for k in range(len(o)):
        rng, body = h[k] - l[k], abs(c[k] - o[k])
        if rng <= 0 or body > body_max * rng:
            continue
        lw, uw = min(o[k], c[k]) - l[k], h[k] - max(o[k], c[k])
        ok_l = lw >= wick_mult * body and lw >= wick_min * rng
        ok_u = uw >= wick_mult * body and uw >= wick_min * rng
        if ok_l and ok_u:
            ok_l, ok_u = lw > uw, uw > lw
        if ok_l or ok_u:
            out.append(Pin(1 if ok_l else -1, int(t[k]), float(l[k]), float(h[k])))
    return out


def sweep_in_pin(pin: Pin, sweeps: list) -> Optional[HtfSweep]:
    """Earliest same-direction 15m sweep whose bar opens inside the pin's hour [pin.t, pin.t + 1h)."""
    hits = [s for s in sweeps if s.dir == pin.dir and pin.t <= s.t < pin.t + H1]
    return min(hits, key=lambda s: s.t) if hits else None


def fvg_displacement(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, s: int, dir: int, ext: float,
                     n_bars: int = DISP_BARS) -> tuple[int, str]:
    """15m displacement = a candle structure leaving an FVG in `dir` (operator 2026-11-08; no size threshold): third candle
    k with low[k] > high[k-2] and close[k-1] > high[k-2] (bear mirrored), middle candle k-1 in s+1..s+n_bars, so
    k ∈ s+2..s+n_bars+1 → (k, "") — known when candle k closes. Price beyond ext on an earlier/the same window bar →
    (k, "DISP_TAKEN"); none → (last window bar, "NO_15M_FVG"). k = the bar deciding the outcome."""
    last = min(s + n_bars + 1, len(o) - 1)
    for k in range(s + 1, last + 1):
        if (l[k] < ext) if dir == 1 else (h[k] > ext):
            return k, "DISP_TAKEN"
        if k >= s + 2:
            ref = h[k - 2] if dir == 1 else l[k - 2]
            gap = (l[k] > ref and c[k - 1] > ref) if dir == 1 else (h[k] < ref and c[k - 1] < ref)
            if gap:
                return k, ""
    return last, "NO_15M_FVG"


@dataclass
class Bars15:
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray


@dataclass(frozen=True)
class Setup:
    dir: int
    pin_t: int
    ext: float          # pin tip (SL anchor)
    sweep_t: int        # 15m sweep bar open
    reg_i: int          # 5m bar closing the pin's hour (setup registered / replaces older same-direction pending)
    act_i: int          # 5m bar from which the CHoCH stage runs (pin and displacement both closed)
    deadline: int       # last 5m bar of the CHoCH window (displacement close + 48)
    fail: str = ""      # "NO_15M_FVG" | "DISP_TAKEN"
    fail_i: int = -1    # 5m bar on which the failure becomes known


def known_i(t5: np.ndarray, close_t: int) -> int:
    """Index of the first 5m bar whose close (open + 5m) is at/after close_t."""
    return int(np.searchsorted(t5, close_t - M5, side="left"))


def build_setups(pins: list, sweeps15: list, b15: Bars15, t5: np.ndarray) -> tuple[list, Counter]:
    """Rules 1–3 per pin, with every outcome stamped on the 5m bar where it becomes known."""
    funnel: Counter = Counter()
    setups = []
    sw_t = [s.t for s in sweeps15]
    for pin in pins:
        if pin.t + H1 - M5 < t5[0] or pin.t + H1 > t5[-1] + M5:
            continue                                         # pin closes outside the 5m data
        funnel["PINS"] += 1
        sw = sweep_in_pin(pin, sweeps15[bisect_left(sw_t, pin.t):bisect_left(sw_t, pin.t + H1)])
        if sw is None:
            funnel["NO_SWEEP"] += 1
            continue
        ext = pin.low if pin.dir == 1 else pin.high
        s = int(np.searchsorted(b15.t, sw.t))
        k, why = fvg_displacement(b15.o, b15.h, b15.l, b15.c, s, pin.dir, ext)
        reg = known_i(t5, pin.t + H1)
        dk = known_i(t5, int(b15.t[k]) + M15)
        if why:
            setups.append(Setup(pin.dir, pin.t, ext, sw.t, reg, NEVER, NEVER, why, max(reg, dk)))
        else:
            setups.append(Setup(pin.dir, pin.t, ext, sw.t, reg, max(reg, dk), dk + CHOCH_BARS))
    return setups, funnel


def pick_fvg(fvgs: list, dir: int, start_i: int, brk_i: int, i: int):
    """Most recent `dir` FVG (detect_i, dir, top, bot, mitigated_i) detected in [start_i, brk_i], unmitigated at i."""
    best = None
    for f in fvgs:
        if f[1] == dir and start_i <= f[0] <= brk_i and f[4] > i and (best is None or f[0] > best[0]):
            best = f
    return best


def tp_ob_bb(obs15: list, t15: np.ndarray, arm_close_t: int, dir: int, entry: float, close: float, risk: float,
             min_rr: float = MIN_RR) -> tuple[float, float, str]:
    """Opposite 15m OB / BB near edges beyond max(entry, close) from 15m bars closed by arm_close_t.
    TP1 = nearest (R:R must be > min_rr, else RR_LT_MIN), TP2 = next beyond TP1 (NaN if none)."""
    j = int(np.searchsorted(t15 + M15, arm_close_t, side="right")) - 1        # last 15m bar closed by then
    ref = max(entry, close) if dir == 1 else min(entry, close)
    lv = []
    for ob, od in obs15:
        if j < 0 or ob.created_idx > j or ob.created_idx < j - LIVE_WINDOW:
            continue
        near = ob.bot if dir == 1 else ob.top
        if ((od == -dir and not _mitigated_at(ob, j)) or (od == dir and _mitigated_at(ob, j))) and \
                ((near > ref) if dir == 1 else (near < ref)):
            lv.append(near)
    if not lv:
        return math.nan, math.nan, "NO_TARGET"
    lv.sort(key=lambda p: abs(p - entry))
    tp1 = lv[0]
    if abs(tp1 - entry) / risk <= min_rr:
        return math.nan, math.nan, "RR_LT_MIN"
    beyond = [p for p in lv if (p > tp1 if dir == 1 else p < tp1)]
    return tp1, (beyond[0] if beyond else math.nan), ""


@dataclass
class Bars5:
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    breaks: list = field(default_factory=list)      # Brk ascending idx
    break_idx: list = field(default_factory=list)
    fvgs: list = field(default_factory=list)        # (detect_i, dir, top, bot, mitigated_i), ascending detect_i


def build_bars5(df5: pd.DataFrame) -> Bars5:
    o, h, l, c = (df5[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    b = Bars5(t=df5.index.to_numpy(dtype=np.int64), o=o, h=h, l=l, c=c)
    lux = analyze(df5, LuxConfig(fvg_auto_threshold=False))     # thr 0 → superset, Pine rolling threshold below
    d = {"BULL": 1, "BEAR": -1}
    b.breaks = sorted((Brk(x.idx, int(b.t[x.idx]), d[x.direction], x.kind == "CHoCH", x.order_block) for x in lux.breaks),
                      key=lambda x: x.idx)
    b.break_idx = [x.idx for x in b.breaks]
    delta, thr = pine_fvg_threshold(o, c)
    n = len(b.t)
    b.fvgs = sorted(((f.idx + 1, d[f.bias], f.top, f.bot, f.mitigated_idx if f.mitigated_idx >= 0 else n)
                     for f in lux.fvgs if keep_fvg(f.idx, d[f.bias], delta, thr)), key=lambda f: f[0])
    return b


def _arm(b5: Bars5, i: int, p: Setup, brk: Brk, s5: int, cands: list, obs15: list, t15: np.ndarray, entry: str,
         funnel: Counter) -> None:
    """Rules 5–8 at 5m bar i (CHoCH found): FVG → limit → SL → OB/BB targets."""
    det = [f[0] for f in b5.fvgs]                    # sorted; slice to the [s5, brk.idx] window
    f = pick_fvg(b5.fvgs[bisect_left(det, s5):bisect_right(det, brk.idx)], p.dir, s5, brk.idx, i)
    if f is None:
        funnel["NO_FVG"] += 1
        return
    d, top, bot, cl = p.dir, f[2], f[3], b5.c[i]
    limit = (top + bot) / 2.0 if entry == "ce" else (top if d == 1 else bot)
    if (limit >= cl) if d == 1 else (limit <= cl):
        funnel["NO_PULLBACK"] += 1
        return
    sl = p.ext * (1 - SL_FRAC) if d == 1 else p.ext * (1 + SL_FRAC)
    if (sl >= limit) if d == 1 else (sl <= limit):
        funnel["SL_INVALID"] += 1
        return
    tp1, tp2, why = tp_ob_bb(obs15, t15, int(b5.t[i]) + M5, d, limit, cl, abs(limit - sl))
    if why:
        funnel[why] += 1
        return
    funnel["ARMED"] += 1
    cands.append(Cand(d, p.pin_t, limit, sl, tp1, tp2, i, "PIN_FVG"))


def _advance_pending(b5: Bars5, i: int, pending: list, cands: list, obs15: list, t15: np.ndarray, entry: str,
                     funnel: Counter) -> list:
    keep = []
    lo, hi = b5.l[i], b5.h[i]
    for p in pending:
        if p.fail:
            if i >= p.fail_i:
                funnel[p.fail] += 1
            else:
                keep.append(p)
            continue
        if i < p.act_i:
            keep.append(p)
            continue
        if (lo < p.ext) if p.dir == 1 else (hi > p.ext):
            funnel["TAKEN"] += 1
            continue
        s5 = int(np.searchsorted(b5.t, p.sweep_t, side="left"))
        recent = b5.breaks[bisect_left(b5.break_idx, s5):bisect_right(b5.break_idx, i)]
        brk = find_choch(recent, p.dir, p.sweep_t, p.ext, i, b5.l, b5.h)
        if brk is None:
            if i >= p.deadline:
                funnel["CHOCH_TIMEOUT"] += 1
            else:
                keep.append(p)
            continue
        _arm(b5, i, p, brk, s5, cands, obs15, t15, entry, funnel)
    return keep


def simulate(b5: Bars5, setups: list, obs15: list, t15: np.ndarray, entry: str, prm: Params = PRM) -> tuple[list, dict]:
    """Closed-5m-bar replay: limit advance (fill → expiry → MISSED) → register pins → CHoCH/arm → position (one at a time)."""
    funnel: Counter = Counter()
    by_reg: dict = {}
    for s in setups:
        by_reg.setdefault(s.reg_i, []).append(s)
    cands: list = []
    pending: list = []
    trades: list = []
    pos: Optional[Pos] = None
    for i in range(len(b5.t)):
        ti, hi, lo, cl = int(b5.t[i]), b5.h[i], b5.l[i], b5.c[i]
        fired = []
        for cd in cands:                                            # same order as ict_sweep_eval.simulate
            cd.waited += 1
            if cd.created >= i:
                continue
            if (lo <= cd.limit) if cd.dir == 1 else (hi >= cd.limit):
                cd.active = False
                fired.append(cd)
                funnel["FILLED"] += 1
            elif cd.waited > prm.timeout:
                cd.active = False
                funnel["EXPIRED"] += 1
            elif (hi >= cd.tp1) if cd.dir == 1 else (lo <= cd.tp1):
                cd.active = False
                funnel["MISSED"] += 1
        cands = [cd for cd in cands if cd.active]
        for s in by_reg.get(i, ()):
            funnel["SEEN"] += 1
            before = len(pending)
            pending = [p for p in pending if p.dir != s.dir]
            funnel["REPLACED"] += before - len(pending)
            pending.append(s)
        if pending:
            pending = _advance_pending(b5, i, pending, cands, obs15, t15, entry, funnel)
        if pos is not None and pos.r is None:
            if position_step(pos, hi, lo, cl, ti, False, prm):
                pos.close_i = i
            funnel["SKIPPED"] += len(fired)
        else:
            for cd in fired:
                if pos is None or pos.r is not None:
                    pos = Pos(cd.dir, cd.limit, cd.sl, cd.tp1, cd.tp2, i, ti, cd.src)
                    trades.append(pos)
                    if position_step(pos, hi, lo, cl, ti, True, prm):
                        pos.close_i = i
                else:
                    funnel["SKIPPED"] += 1
    return [p for p in trades if p.r is not None], dict(funnel)


VARIANTS = [("Pin FVG touch", "touch"), ("Pin FVG ce", "ce")]


def prepare(df1h: pd.DataFrame, df15: pd.DataFrame, df5: pd.DataFrame):
    """Per-symbol precompute: 5m bars (CHoCH / FVG), 15m OBs, setups (rules 1–3)."""
    o, h, l, c = (df15[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    b15 = Bars15(t=df15.index.to_numpy(dtype=np.int64), o=o, h=h, l=l, c=c)
    sweeps15, _ = htf_sweeps(df15, SWEEP_SIZE, M15)
    lux15 = analyze(df15, LuxConfig())
    d = {"BULL": 1, "BEAR": -1}
    obs15 = [(ob, d[ob.bias]) for ob in lux15.swing_obs + lux15.internal_obs]
    b5 = build_bars5(df5)
    setups, funnel = build_setups(pin_bars(df1h), sweeps15, b15, b5.t)
    return b5, obs15, b15.t, setups, funnel


def _gate(s: dict, need_n: bool) -> bool:
    return (s["n"] >= 30 or not need_n) and s["n"] > 0 and s["avg_r"] > 0 and s["net_avg_r"] > 0 \
        and s["avg_r"] > WICK_4H_AVG_R


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    t0 = time.time()
    end = (int(time.time() * 1000) // DAY) * DAY
    start = end - args.months * 30 * DAY
    split = start + (args.months * 30 * DAY * 2) // 3          # IS = first 2/3 (8 of 12 months), OOS = rest
    pooled = {v[0]: [] for v in VARIANTS}
    funnels = {v[0]: Counter() for v in VARIANTS}
    rows = []
    for sym in args.symbols.split(","):
        ts = time.time()
        df1h = fetch_klines(sym, "1h", start - 60 * DAY, end, args.cache)
        df15 = fetch_klines(sym, "15m", start - 10 * DAY, end, args.cache)
        df5 = fetch_klines(sym, "5m", start - 10 * DAY, end, args.cache)
        b5, obs15, t15, setups, sfun = prepare(df1h, df15, df5)
        for name, entry in VARIANTS:
            trades, funnel = simulate(b5, setups, obs15, t15, entry)
            trades = [p for p in trades if p.open_t >= start]
            pooled[name] += trades
            funnels[name].update(sfun)
            funnels[name].update(funnel)
            s = summarize(trades)
            s_is = summarize([p for p in trades if p.open_t < split])
            s_oos = summarize([p for p in trades if p.open_t >= split])
            rows.append(f"| {sym} | {name} | {_fmt(s)} | {s_is['avg_r']:+.3f} | {s_oos['avg_r']:+.3f} |")
            print(f"{sym:9s} {name:14s} {_fmt(s)}  ({time.time() - ts:.0f}s)", flush=True)
    lines = ["# Pin → 15m sweep → 5m CHoCH → FVG — 10-coin evaluation (generated by scripts/ict_pin_fvg_eval.py)", "",
             f"Window: {pd.to_datetime(start, unit='ms'):%Y-%m-%d} → {pd.to_datetime(end, unit='ms'):%Y-%m-%d} UTC · "
             f"symbols {args.symbols} · IS/OOS split {pd.to_datetime(split, unit='ms'):%Y-%m-%d} · gross R and net R after "
             f"{2 * COST_FRAC * 100:.2f}% round-trip costs · run time {(time.time() - t0) / 60:.1f} min.", "",
             "## Pooled", "", "| Variant | Trades | Win | Total R | Avg R | Net avg R | IS avg R | OOS avg R |",
             "|---|---|---|---|---|---|---|---|"]
    for name, tr in pooled.items():
        s_is = summarize([p for p in tr if p.open_t < split])
        s_oos = summarize([p for p in tr if p.open_t >= split])
        lines.append(f"| {name} | {_fmt(summarize(tr))} | {s_is['avg_r']:+.3f} | {s_oos['avg_r']:+.3f} |")
    lines += ["", "## Gate (spec §4)", "",
              f"Pooled ≥ 30 trades, avg R > 0, net avg R > 0, avg R > Wick 4h ({WICK_4H_AVG_R:+.3f}, report 2026-11-08). "
              "Indicator candidate only if IS and OOS also pass (same criteria without the trade-count floor).", ""]
    for name, tr in pooled.items():
        s = summarize(tr)
        parts = []
        for label, sub in (("IS", [p for p in tr if p.open_t < split]), ("OOS", [p for p in tr if p.open_t >= split])):
            ss = summarize(sub)
            parts.append(f"{label} {ss['n']} trades avg R {ss['avg_r']:+.3f} net {ss['net_avg_r']:+.3f} → "
                         f"{'PASS' if _gate(ss, False) else 'FAIL'}")
        ok = _gate(s, True)
        cand = ok and all(_gate(summarize(sub), False) for sub in ([p for p in tr if p.open_t < split],
                                                                   [p for p in tr if p.open_t >= split]))
        lines.append(f"- {name}: trades {s['n']} (≥30), avg R {s['avg_r']:+.3f} (>0), net avg R {s['net_avg_r']:+.3f} (>0), "
                     f"Wick 4h avg R {WICK_4H_AVG_R:+.3f} → **{'PASS' if ok else 'FAIL'}**; " + "; ".join(parts) +
                     f" → indicator candidate: **{'YES' if cand else 'NO'}**")
    lines += ["", "## Funnels (pooled)", ""]
    for name, f in funnels.items():
        lines.append(f"- {name}: " + " ".join(f"{k}:{v}" for k, v in sorted(f.items())))
    lines += ["", "## Per coin", "", "| Coin | Variant | Trades | Win | Total R | Avg R | Net avg R | IS avg R | OOS avg R |",
              "|---|---|---|---|---|---|---|---|---|", *rows, "",
              "Funnel counts include the 10-day warm-up before the window; trades are counted from the window start. "
              "PINS/NO_SWEEP/SEEN are shared by both variants."]
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
