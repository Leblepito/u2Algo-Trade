#!/usr/bin/env python3
"""u2algo ICT setup evaluation (spec docs/superpowers/specs/2026-11-08-ict-sweep-choch-ob-design.md §3.2).

Replays the Pine rules on Binance USD-M public klines — Sweep CHoCH (structure TF 4h/1h) and MPA Kılçık (4h), 15m entry,
1d bias, the indicator's chart-position lifecycle — and reports trades / win rate / R per coin and pooled.
15m structure (CHoCH, OB, FVG, pivots, EQH/EQL) comes from the live engine's engine/smc_v2/luxalgo.analyze (read-only).
usage: python -I scripts/ict_sweep_eval.py --months 12 --cache C:/tmp/ict_cache --out docs/superpowers/reports/2026-11-08-ict-sweep-eval.md
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

SYMBOLS = ["BTCUSDT", "ETHUSDT", "XRPUSDT", "DOGEUSDT", "SOLUSDT", "BNBUSDT", "TRXUSDT", "LINKUSDT", "BCHUSDT", "ADAUSDT"]
TF_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


@dataclass(frozen=True)
class Params:
    struct_tf: str = "4h"
    swing_len: int = 5
    bias_len: int = 25
    choch_bars: int = 48
    sl_pct: float = 0.10
    entry: str = "Temas"          # "Temas" | "%50"
    min_rr: float = 1.5
    timeout: int = 96
    max_pending: int = 6
    tp1_close_pct: float = 50.0
    move_sl_to_be: bool = True
    max_hold_hours: int = 36
    wick_wait: int = 6
    body_max: float = 0.40
    wick_mult: float = 1.5
    wick_min: float = 0.40
    wick_sl_atr: float = 0.5
    use_bias: bool = True         # 1d trend filter (registration + pending + armed limit)
    sl_ref: str = "ext"           # "ext" = sweep extreme (wick tip) | "level" = the swept SSL/BSL level


def fetch_klines(symbol: str, interval: str, start_ms: int, end_ms: int, cache_dir: Optional[Path] = None) -> pd.DataFrame:
    """Closed klines [start_ms, end_ms) from the Binance USD-M public endpoint (no credentials); optional CSV cache."""
    cache = cache_dir / f"{symbol}_{interval}_{start_ms}_{end_ms}.csv" if cache_dir else None
    if cache is not None and cache.exists():
        return pd.read_csv(cache, index_col=0)
    rows: list = []
    t = start_ms
    while t < end_ms:
        url = (f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval={interval}"
               f"&startTime={t}&endTime={end_ms - 1}&limit=1500")
        data = json.load(urllib.request.urlopen(url, timeout=30))
        if not data:
            break
        rows += data
        t = int(data[-1][0]) + TF_MS[interval]
        time.sleep(0.15)
    now = int(time.time() * 1000)
    df = (pd.DataFrame([(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows if int(r[6]) < now],
                       columns=["t", "open", "high", "low", "close"])
          .drop_duplicates("t").set_index("t").sort_index())
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache)
    return df


def leg_changes(high: np.ndarray, low: np.ndarray, size: int) -> np.ndarray:
    """Pine leg rule: +1 at bar t = pivot low at t-size confirmed, -1 = pivot high confirmed, else 0."""
    n = len(high)
    out = np.zeros(n, dtype=int)
    leg = prev = 0
    for t in range(n):
        if t >= size:
            if high[t - size] > high[t - size + 1:t + 1].max():
                leg = 0
            elif low[t - size] < low[t - size + 1:t + 1].min():
                leg = 1
        out[t] = leg - prev
        prev = leg
    return out


def swing_trend(df: pd.DataFrame, size: int) -> np.ndarray:
    """Pine f_swingTrend: swing-pivot close-cross bias; element t = bias before bar t's update (bias[1])."""
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    ch = leg_changes(h, l, size)
    sh = sl = math.nan
    shx = slx = False
    bias = 0
    out = np.zeros(len(df), dtype=int)
    for t in range(len(df)):
        out[t] = bias
        if ch[t] == 1:
            sl, slx = l[t - size], False
        elif ch[t] == -1:
            sh, shx = h[t - size], False
        pc = c[t - 1] if t else math.nan
        if not math.isnan(sh) and c[t] > sh and not (pc > sh) and not shx:
            shx, bias = True, 1
        if not math.isnan(sl) and c[t] < sl and not (pc < sl) and not slx:
            slx, bias = True, -1
    return out


@dataclass(frozen=True)
class HtfSweep:
    dir: int
    ext: float
    t: int
    visible_t: int
    level: float = field(default=math.nan, compare=False)   # the swept SSL/BSL level


def htf_sweeps(df: pd.DataFrame, size: int, tf_ms: int) -> tuple[list[HtfSweep], pd.DataFrame]:
    """Pine f_sweepHtf before the [1] shift. Events become visible on the chart at bar open + tf_ms; the levels frame is
    indexed by that visible time (unswept BSL/SSL after the bar, NaN when swept)."""
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    t = df.index.to_numpy(dtype=np.int64)
    ch = leg_changes(h, l, size)
    sh = sl = math.nan
    shs = sls = False
    events: list[HtfSweep] = []
    bsl, ssl = [], []
    for i in range(len(df)):
        if ch[i] == 1:
            sl, sls = l[i - size], False
        elif ch[i] == -1:
            sh, shs = h[i - size], False
        ev: Optional[HtfSweep] = None
        if not math.isnan(sl) and not sls and l[i] < sl:
            sls = True
            if c[i] > sl:
                ev = HtfSweep(1, float(l[i]), int(t[i]), int(t[i] + tf_ms), float(sl))
        if not math.isnan(sh) and not shs and h[i] > sh:
            shs = True
            if c[i] < sh:
                ev = HtfSweep(-1, float(h[i]), int(t[i]), int(t[i] + tf_ms), float(sh))   # same-bar double sweep: short wins (Pine)
        if ev is not None:
            events.append(ev)
        bsl.append(math.nan if shs else sh)
        ssl.append(math.nan if sls else sl)
    return events, pd.DataFrame({"bsl": bsl, "ssl": ssl}, index=t + tf_ms)


@dataclass(frozen=True)
class HtfWick:
    dir: int
    choch: bool
    bt: int
    btc: int
    ext: float
    wt: int
    visible_t: int


def htf_wicks(df: pd.DataFrame, size: int, tf_ms: int, wait: int, body_max: float, wick_mult: float,
              wick_min: float) -> list[HtfWick]:
    """Pine f_mpaHtf before the [1] shift: structure break, then within `wait` bars a small-body rejection-wick candle."""
    o, h, l, c = (df[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    t = df.index.to_numpy(dtype=np.int64)
    ch = leg_changes(h, l, size)
    sh = sl = math.nan
    shx = slx = False
    bias = pdir = page = 0
    pchoch = False
    pbt = pbtc = 0
    out: list[HtfWick] = []
    for i in range(len(df)):
        if ch[i] == 1:
            sl, slx = l[i - size], False
        elif ch[i] == -1:
            sh, shx = h[i - size], False
        pc = c[i - 1] if i else math.nan
        brk = 0
        if not math.isnan(sh) and c[i] > sh and not (pc > sh) and not shx:
            shx, brk = True, 1
        if not math.isnan(sl) and c[i] < sl and not (pc < sl) and not slx:
            slx, brk = True, -1
        if brk:
            pchoch, bias, pdir, pbt, pbtc, page = bias == -brk, brk, brk, int(t[i]), int(t[i] + tf_ms), 0
        elif pdir:
            page += 1
            body, rng = abs(c[i] - o[i]), h[i] - l[i]
            wick = (min(o[i], c[i]) - l[i]) if pdir == 1 else (h[i] - max(o[i], c[i]))
            if rng > 0 and body <= body_max * rng and wick >= wick_mult * body and wick >= wick_min * rng:
                out.append(HtfWick(pdir, pchoch, pbt, pbtc, float(l[i] if pdir == 1 else h[i]), int(t[i]), int(t[i] + tf_ms)))
                pdir = 0
            elif page >= wait:
                pdir = 0
    return out


from bisect import bisect_left, bisect_right                      # noqa: E402
from collections import Counter                                   # noqa: E402
from dataclasses import field                                     # noqa: E402

from u2algo.smc.luxalgo import LuxConfig, LuxResult, _rma_atr, analyze   # noqa: E402  (vendored SMC port)

LIVE_WINDOW = 750       # Pine liveWindowBars: zone/liquidity pools pruned beyond this
RECENCY = 168           # Pine recencyBars: breaks pruned beyond this
SWING_LEN_15M = 50      # Pine swingLen (15m swing pivots = LIQ targets)
EQ_LEN = 3              # Pine eqLen


def pine_fvg_threshold(open_: np.ndarray, close: np.ndarray, window: int = LIVE_WINDOW) -> tuple[np.ndarray, np.ndarray]:
    """Pine core.pine FVG auto threshold (rolling, unlike luxalgo's cumulative mean): per bar (delta, thr).
    Assumption (not confirmable from local docs): math.sum(x, window) is na until `window` bars exist, as ta.sma."""
    o = np.asarray(open_, dtype=float)
    c = np.asarray(close, dtype=float)
    n = len(o)
    delta = np.zeros(n)
    if n > 2:
        po, pc = o[1:-1], c[1:-1]
        delta[2:] = np.divide(pc - po, po * 100.0, out=np.zeros(n - 2), where=po != 0)
    abs_sum = pd.Series(np.abs(delta)).rolling(window, min_periods=window).sum().to_numpy()
    cnt = np.maximum(1, np.minimum(np.arange(n), window))
    return delta, abs_sum / cnt * 2.0


def keep_fvg(f_idx: int, dir: int, delta: np.ndarray, thr: np.ndarray) -> bool:
    """Pine FVG gate at the detection bar t = f_idx + 1 (bull: delta > thr, bear: -delta > thr; na thr → False)."""
    t = f_idx + 1
    return bool((delta[t] if dir == 1 else -delta[t]) > thr[t])


def pick_targets(dir: int, entry: float, risk: float, close: float, levels: list, min_rr: float):
    """Pine f_mpaPush + TP1/TP2 pick: levels beyond entry and close; TP1 nearest with reward ≥ min_rr·risk; TP2 next beyond."""
    ref = max(entry, close) if dir == 1 else min(entry, close)
    pool = [(p, s) for p, s in levels if not math.isnan(p) and (p > ref if dir == 1 else p < ref)]
    tp1, s1 = math.nan, ""
    for p, s in pool:
        if abs(p - entry) >= min_rr * risk and (math.isnan(tp1) or abs(p - entry) < abs(tp1 - entry)):
            tp1, s1 = p, s
    tp2, s2 = math.nan, ""
    if not math.isnan(tp1):
        for p, s in pool:
            if (p > tp1 if dir == 1 else p < tp1) and (math.isnan(tp2) or abs(p - entry) < abs(tp2 - entry)):
                tp2, s2 = p, s
    return tp1, tp2, s1, s2


@dataclass
class Pos:
    dir: int
    entry: float
    sl: float
    tp1: float
    tp2: float
    open_i: int
    open_t: int
    src: str = ""
    risk: float = 0.0
    sl_now: float = math.nan
    tp1_hit: bool = False
    r: Optional[float] = None
    why: str = ""
    close_i: int = -1

    def __post_init__(self) -> None:
        self.risk = abs(self.entry - self.sl)
        if math.isnan(self.sl_now):
            self.sl_now = self.sl


def position_step(p: Pos, high: float, low: float, close: float, t: int, fill_bar: bool, prm: Params) -> bool:
    """One closed bar of the indicator's chart-position model (tail f_posUpdate); True when the position closed."""
    w1 = 1.0 if math.isnan(p.tp2) else prm.tp1_close_pct / 100.0
    r1 = (p.tp1 - p.entry) * p.dir / p.risk

    def live(px: float) -> float:
        return (w1 * r1 if p.tp1_hit else 0.0) + ((1.0 - w1) if p.tp1_hit else 1.0) * (px - p.entry) * p.dir / p.risk

    if (low <= p.sl_now) if p.dir == 1 else (high >= p.sl_now):
        p.r, p.why = live(p.sl_now), ("BE" if p.tp1_hit and prm.move_sl_to_be else "SL")
        return True
    if fill_bar:
        return False
    if not p.tp1_hit and ((high >= p.tp1) if p.dir == 1 else (low <= p.tp1)):
        if math.isnan(p.tp2):
            p.r, p.why = r1, "TP1"
            return True
        p.tp1_hit = True
        p.sl_now = p.entry if prm.move_sl_to_be else p.sl
    if p.tp1_hit and not math.isnan(p.tp2) and ((high >= p.tp2) if p.dir == 1 else (low <= p.tp2)):
        p.r, p.why = w1 * r1 + (1.0 - w1) * (p.tp2 - p.entry) * p.dir / p.risk, "TP2"
        return True
    if t - p.open_t >= prm.max_hold_hours * 3_600_000:
        p.r, p.why = live(close), "MAX_HOLD"
        return True
    return False


@dataclass(frozen=True)
class Brk:
    idx: int
    t: int
    dir: int
    choch: bool
    ob: object      # LuxOrderBlock | None


def find_choch(breaks: list, dir: int, sweep_t: int, ext: float, i: int, low: np.ndarray, high: np.ndarray) -> Optional[Brk]:
    """Pine f_sweepChoch: first CHoCH (dir) with break-bar open ≥ sweep bar open whose low (high) since stayed beyond ext."""
    for b in breaks:
        if b.choch and b.dir == dir and b.t >= sweep_t and b.idx <= i:
            seg = low[b.idx:i + 1] if dir == 1 else high[b.idx:i + 1]
            if len(seg) and ((seg.min() > ext) if dir == 1 else (seg.max() < ext)):
                return b
    return None


def _first_cross(arr: np.ndarray, start: int, level: float, above: bool) -> int:
    """First index ≥ start where arr crosses beyond level (above: arr > level), else len(arr)."""
    if start >= len(arr):
        return len(arr)
    seg = arr[start:] > level if above else arr[start:] < level
    hits = np.flatnonzero(seg)
    return start + int(hits[0]) if len(hits) else len(arr)


@dataclass
class Chart:
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    atr14: np.ndarray
    lux: LuxResult
    breaks: list = field(default_factory=list)       # Brk, ascending idx
    break_idx: list = field(default_factory=list)    # [b.idx for b in breaks] (bisect)
    obs: list = field(default_factory=list)          # (ob, dir) swing + internal
    piv_hi: list = field(default_factory=list)       # (known_i, price, swept_i)
    piv_lo: list = field(default_factory=list)
    eqs: list = field(default_factory=list)          # (known_i, is_high, price, swept_i, idx_b)
    fvg_list: list = field(default_factory=list)     # (known_i, dir, top, bot, mit_i, idx)


def build_chart(df15: pd.DataFrame) -> Chart:
    o, h, l, c = (df15[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    t = df15.index.to_numpy(dtype=np.int64)
    lux = analyze(df15, LuxConfig(fvg_auto_threshold=False))     # thr 0 → superset of Pine's FVGs, filtered below
    n = len(df15)
    d = {"BULL": 1, "BEAR": -1}
    ch = Chart(t=t, o=o, h=h, l=l, c=c, atr14=_rma_atr(h, l, c, 14), lux=lux)
    ch.breaks = sorted((Brk(b.idx, int(t[b.idx]), d[b.direction], b.kind == "CHoCH", b.order_block) for b in lux.breaks),
                       key=lambda b: b.idx)
    ch.break_idx = [b.idx for b in ch.breaks]
    ch.obs = [(o_, d[o_.bias]) for o_ in lux.swing_obs + lux.internal_obs]
    ch.piv_hi = [(i + SWING_LEN_15M, p, _first_cross(h, i + SWING_LEN_15M + 1, p, True)) for i, p in lux.swing_high_pivots]
    ch.piv_lo = [(i + SWING_LEN_15M, p, _first_cross(l, i + SWING_LEN_15M + 1, p, False)) for i, p in lux.swing_low_pivots]
    ch.eqs = [(e.idx_b + EQ_LEN, e.kind == "EQH", e.price_b,
               _first_cross(h if e.kind == "EQH" else l, e.idx_b + EQ_LEN + 1, e.price_b, e.kind == "EQH"), e.idx_b)
              for e in lux.equals]
    delta, thr = pine_fvg_threshold(o, c)
    ch.fvg_list = [(f.idx + 1, d[f.bias], f.top, f.bot, f.mitigated_idx if f.mitigated_idx >= 0 else n, f.idx)
                   for f in lux.fvgs if keep_fvg(f.idx, d[f.bias], delta, thr)]
    return ch


def _mitigated_at(ob, i: int) -> bool:
    return 0 <= ob.mitigated_idx <= i


def tp_levels(ch: Chart, i: int, dir: int, with_liq: bool, htf_bsl: float, htf_ssl: float) -> list:
    """Pine f_mpaTargets pool at chart bar i (before the beyond-entry/close filter, which pick_targets applies)."""
    lv = []
    for ob, od in ch.obs:
        if ob.created_idx > i or ob.created_idx < i - LIVE_WINDOW:
            continue
        near = ob.bot if dir == 1 else ob.top
        if od == -dir and not _mitigated_at(ob, i):
            lv.append((near, "OB"))
        elif od == dir and _mitigated_at(ob, i):
            lv.append((near, "BB"))
    for known, fd, top, bot, mit, idx in ch.fvg_list:
        if known <= i and idx >= i - LIVE_WINDOW and fd == -dir and mit > i:
            lv.append((bot if dir == 1 else top, "FVG"))
    if with_liq:
        lv.append((htf_bsl if dir == 1 else htf_ssl, "HTF_LIQ"))
        for known, p, swept in (ch.piv_hi if dir == 1 else ch.piv_lo):
            if known <= i and known - SWING_LEN_15M >= i - LIVE_WINDOW and swept > i:
                lv.append((p, "LIQ"))
        for known, is_high, p, swept, idx_b in ch.eqs:
            if is_high == (dir == 1) and known <= i and idx_b >= i - LIVE_WINDOW and swept > i:
                lv.append((p, "EQH" if dir == 1 else "EQL"))
    return lv


@dataclass
class Cand:
    dir: int
    trig_t: int
    limit: float
    sl: float
    tp1: float
    tp2: float
    created: int
    src: str
    waited: int = 0
    active: bool = True


def _entry_px(prm: Params, dir: int, top: float, bot: float) -> float:
    return (top + bot) / 2.0 if prm.entry == "%50" else (top if dir == 1 else bot)


def simulate(chart: Chart, mode: str, prm: Params, sweeps: list, levels: pd.DataFrame, wicks: list,
             bias: np.ndarray) -> tuple[list, dict]:
    """Bar-by-bar replay of the Pine limit pass (advance → prune → emit) + indicator positions (one at a time)."""
    ch, n = chart, len(chart.t)
    funnel: Counter = Counter()
    cands: list[Cand] = []
    pending: list[list] = []                    # [dir, ext, t, deadline]
    trades: list[Pos] = []
    pos: Optional[Pos] = None
    sweep_at = {s.visible_t: s for s in sweeps}
    wick_at = {w.visible_t: w for w in wicks}
    lvl_t = levels.index.to_numpy(dtype=np.int64)
    lvl_bsl = levels["bsl"].to_numpy(dtype=float)
    lvl_ssl = levels["ssl"].to_numpy(dtype=float)
    for i in range(n):
        ti, hi, lo, cl = int(ch.t[i]), ch.h[i], ch.l[i], ch.c[i]
        fired: list[Cand] = []
        for cd in cands:                                            # f_mpaAdvance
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
            elif prm.use_bias and bias[i] != cd.dir:
                cd.active = False
                funnel["BIAS_FLIP"] += 1
        cands = [cd for cd in cands if cd.active]
        k = int(np.searchsorted(lvl_t, ti, side="right")) - 1
        htf_bsl = float(lvl_bsl[k]) if k >= 0 else math.nan
        htf_ssl = float(lvl_ssl[k]) if k >= 0 else math.nan
        if mode == "sweep":
            _sweep_emit(ch, i, prm, sweep_at.get(ti), pending, cands, bias, funnel, htf_bsl, htf_ssl)
        else:
            _wick_emit(ch, i, prm, wick_at.get(ti), cands, bias, funnel)
        if pos is not None and pos.r is None:                       # tail f_posUpdate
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


def _sweep_emit(ch: Chart, i: int, prm: Params, sw: Optional[HtfSweep], pending: list, cands: list, bias: np.ndarray,
                funnel: Counter, htf_bsl: float, htf_ssl: float) -> None:
    """Pine f_sweepAdvance + f_sweepArm (incl. the pending bias re-check and the zero-risk guard)."""
    if sw is not None:
        funnel["SEEN"] += 1
        if prm.use_bias and bias[i] == 0:
            funnel["BIAS_UNDEF"] += 1
        elif prm.use_bias and bias[i] != sw.dir:
            funnel["COUNTER_BIAS"] += 1
        else:
            before = len(pending)
            pending[:] = [p for p in pending if p[0] != sw.dir]
            funnel["REPLACED"] += before - len(pending)
            pending.append([sw.dir, sw.ext, sw.t, i + prm.choch_bars, sw.level])
    if not pending:
        return
    lo, hi, cl = ch.l[i], ch.h[i], ch.c[i]
    recent = ch.breaks[bisect_left(ch.break_idx, i - RECENCY - 1):bisect_right(ch.break_idx, i)]
    keep = []
    for p in pending:
        d, ext, st, deadline = p[:4]
        level = p[4] if len(p) > 4 and not math.isnan(p[4]) else ext
        if prm.use_bias and bias[i] != d:                                    # Pine SWEEP_BIAS_FLIP: bias re-checked while pending
            funnel["PENDING_BIAS_FLIP"] += 1
            continue
        if (lo < ext) if d == 1 else (hi > ext):
            funnel["TAKEN"] += 1
            continue
        b = find_choch(recent, d, st, ext, i, ch.l, ch.h)
        if b is None:
            if i >= deadline:
                funnel["CHOCH_TIMEOUT"] += 1
            else:
                keep.append(p)
            continue
        z = b.ob
        if z is None or _mitigated_at(z, i):
            funnel["NO_OB"] += 1
            continue
        zpx = _entry_px(prm, d, z.top, z.bot)
        if prm.sl_ref == "level":                           # 15m variant: stop beyond the swept SSL/BSL level itself
            anchor = level
        else:                                               # Pine: beyond min(sweep extreme, OB edge)
            anchor = min(ext, z.bot) if d == 1 else max(ext, z.top)
        sl = anchor * (1 - prm.sl_pct / 100) if d == 1 else anchor * (1 + prm.sl_pct / 100)
        if (sl >= zpx) if d == 1 else (sl <= zpx):            # Pine SWEEP_SL_INVALID: zero / inverted risk
            funnel["SL_INVALID"] += 1
            continue
        if (zpx >= cl) if d == 1 else (zpx <= cl):
            funnel["NO_PULLBACK"] += 1
            continue
        if len(cands) >= prm.max_pending:
            funnel["CAP"] += 1
            continue
        tp1, tp2, s1, _ = pick_targets(d, zpx, abs(zpx - sl), cl, tp_levels(ch, i, d, True, htf_bsl, htf_ssl), prm.min_rr)
        if math.isnan(tp1):
            funnel["RR_LT_MIN"] += 1
            continue
        funnel["ARMED"] += 1
        cands.append(Cand(d, st, zpx, sl, tp1, tp2, i, "SWEEP_OB"))
    pending[:] = keep


def _bb_alive(ch: Chart, ob, dir: int, i: int) -> bool:
    seg = ch.c[ob.mitigated_idx + 1:i + 1]
    return not len(seg) or not ((seg < ob.bot).any() if dir == 1 else (seg > ob.top).any())


def _wick_emit(ch: Chart, i: int, prm: Params, w: Optional[HtfWick], cands: list, bias: np.ndarray, funnel: Counter) -> None:
    """Pine f_mpaEmit (MPA Kılçık): OB/BB of the structure-TF break candle, SL beyond wick or zone − 0.5·ATR14."""
    if w is None:
        return
    funnel["SEEN"] += 1
    cl, atr = ch.c[i], ch.atr14[i]
    if bias[i] == 0:
        funnel["BIAS_UNDEF"] += 1
        return
    if bias[i] != w.dir:
        funnel["COUNTER_BIAS"] += 1
        return
    if any(cd.dir == w.dir and cd.trig_t == w.bt for cd in cands) or len(cands) >= prm.max_pending:
        funnel["DUP_OR_CAP"] += 1
        return
    if math.isnan(atr) or atr <= 0:
        funnel["ATR_NA"] += 1
        return
    lo_i = max(0, i - 991)

    def in_win(idx: int) -> bool:
        return lo_i <= idx <= i and w.bt <= ch.t[idx] < w.btc

    best, best_px = None, math.nan
    for ob, od in ch.obs:
        if ob.created_idx > i or ob.created_idx < i - LIVE_WINDOW:
            continue
        ok = (od == w.dir and not _mitigated_at(ob, i) and in_win(ob.created_idx)) or \
             (od == -w.dir and _mitigated_at(ob, i) and in_win(ob.mitigated_idx) and _bb_alive(ch, ob, w.dir, i))
        if not ok:
            continue
        px = _entry_px(prm, w.dir, ob.top, ob.bot)
        if ((px < cl) if w.dir == 1 else (px > cl)) and (math.isnan(best_px) or abs(cl - px) < abs(cl - best_px)):
            best, best_px = ob, px
    if best is None:
        funnel["NO_ZONE"] += 1
        return
    anchor = min(w.ext, best.bot) if w.dir == 1 else max(w.ext, best.top)
    sl = anchor - prm.wick_sl_atr * atr if w.dir == 1 else anchor + prm.wick_sl_atr * atr
    if (sl >= best_px) if w.dir == 1 else (sl <= best_px):
        funnel["SL_INVALID"] += 1
        return
    tp1, tp2, _, _ = pick_targets(w.dir, best_px, abs(best_px - sl), cl, tp_levels(ch, i, w.dir, False, math.nan, math.nan),
                                  prm.min_rr)
    if math.isnan(tp1):
        funnel["RR_LT_MIN"] += 1
        return
    funnel["ARMED"] += 1
    cands.append(Cand(w.dir, w.bt, best_px, sl, tp1, tp2, i, "MPA_OB"))


import argparse  # noqa: E402

COST_FRAC = 0.0006      # per side: 0.04 % taker fee + 0.02 % slippage (information only; the gate is gross R)


def summarize(trades: list, cost_frac: float = COST_FRAC) -> dict:
    n = len(trades)
    rs = [p.r for p in trades]
    net = [p.r - 2 * cost_frac * p.entry / p.risk for p in trades]
    wins = sum(1 for r in rs if r > 0.05)
    return {"n": n, "wins": wins, "win_rate": wins / n if n else math.nan, "total_r": sum(rs),
            "avg_r": sum(rs) / n if n else math.nan, "net_avg_r": sum(net) / n if n else math.nan}


def _fmt(s: dict) -> str:
    if not s["n"]:
        return "0 | – | – | – | –"
    return f"{s['n']} | {100 * s['win_rate']:.0f}% | {s['total_r']:+.2f} | {s['avg_r']:+.3f} | {s['net_avg_r']:+.3f}"


def variant_set(name: str) -> list:
    """Evaluated variants: "default" = spec 2026-11-08 set; "15m" = operator 2026-11-08 follow-up (all structure on 15m,
    no 1d bias, SL 0.2 % beyond the sweep extreme or the swept level, R:R >= 1.5) with Wick 4h as the reference."""
    if name == "15m":
        v = [(f"15m sw{n} {ref}", "sweep", Params(struct_tf="15m", swing_len=n, use_bias=False, sl_pct=0.2, sl_ref=ref))
             for n in (5, 50) for ref in ("ext", "level")]
        return v + [("Wick 4h", "wick", Params(struct_tf="4h"))]
    return [("Sweep 4h", "sweep", Params(struct_tf="4h")), ("Sweep 1h", "sweep", Params(struct_tf="1h")),
            ("Wick 4h", "wick", Params(struct_tf="4h"))]


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--set", choices=["default", "15m"], default="default")
    args = ap.parse_args(argv)
    end = (int(time.time() * 1000) // TF_MS["1d"]) * TF_MS["1d"]
    start = end - args.months * 30 * TF_MS["1d"]
    split = start + (args.months * 30 * TF_MS["1d"] * 2) // 3          # IS = first 2/3 (8 of 12 months), OOS = rest
    variants = variant_set(args.set)
    pooled = {v[0]: [] for v in variants}
    funnels = {v[0]: Counter() for v in variants}
    rows = []
    for sym in args.symbols.split(","):
        df15 = fetch_klines(sym, "15m", start - 10 * TF_MS["1d"], end, args.cache)
        d1 = fetch_klines(sym, "1d", start - 200 * TF_MS["1d"], end, args.cache)
        chart = build_chart(df15)
        day = np.searchsorted(d1.index.to_numpy(dtype=np.int64), chart.t, side="right") - 1
        bias = np.where(day >= 0, swing_trend(d1, Params().bias_len)[np.clip(day, 0, None)], 0)
        for name, mode, prm in variants:
            tf_ms = TF_MS[prm.struct_tf]
            dfh = df15 if prm.struct_tf == "15m" else fetch_klines(sym, prm.struct_tf, start - 60 * TF_MS["1d"], end, args.cache)
            sweeps, levels = htf_sweeps(dfh, prm.swing_len, tf_ms)
            wicks = htf_wicks(dfh, prm.swing_len, tf_ms, prm.wick_wait, prm.body_max, prm.wick_mult, prm.wick_min)
            trades, funnel = simulate(chart, mode, prm, sweeps, levels, wicks, bias)
            trades = [p for p in trades if p.open_t >= start]
            pooled[name] += trades
            funnels[name].update(funnel)
            rows.append(f"| {sym} | {name} | {_fmt(summarize(trades))} |")
            print(f"{sym:9s} {name:15s} {_fmt(summarize(trades))}", flush=True)
    lines = [f"# u2algo ICT — 10-coin evaluation, set '{args.set}' (generated by scripts/ict_sweep_eval.py)", "",
             f"Window: {pd.to_datetime(start, unit='ms'):%Y-%m-%d} → {pd.to_datetime(end, unit='ms'):%Y-%m-%d} UTC · "
             f"IS/OOS split {pd.to_datetime(split, unit='ms'):%Y-%m-%d} · gross R (gate) and net R after "
             f"{2 * COST_FRAC * 100:.2f}% round-trip costs (info).", "",
             "## Pooled", "", "| Variant | Trades | Win | Total R | Avg R | Net avg R | IS avg R | OOS avg R |", "|---|---|---|---|---|---|---|---|"]
    for name, tr in pooled.items():
        s = summarize(tr)
        s_is = summarize([p for p in tr if p.open_t < split])
        s_oos = summarize([p for p in tr if p.open_t >= split])
        lines.append(f"| {name} | {_fmt(s)} | {s_is['avg_r']:+.3f} | {s_oos['avg_r']:+.3f} |")
    lines += ["", "## Gate (spec §3.4)", ""]
    wk = summarize(pooled["Wick 4h"])
    for name, tr in pooled.items():
        if name == "Wick 4h":
            continue
        sw = summarize(tr)
        ok = sw["n"] >= 30 and sw["avg_r"] > 0 and sw["avg_r"] > wk["avg_r"]
        lines.append(f"- {name}: trades {sw['n']} (≥30), avg R {sw['avg_r']:+.3f} (>0), net avg R {sw['net_avg_r']:+.3f}, "
                     f"Wick 4h avg R {wk['avg_r']:+.3f} → **{'PASS' if ok else 'FAIL'}**")
    lines += ["", "## Funnels (pooled)", ""]
    for name, f in funnels.items():
        lines.append(f"- {name}: " + " ".join(f"{k}:{v}" for k, v in sorted(f.items())))
    lines += ["", "## Per coin", "", "| Coin | Variant | Trades | Win | Total R | Avg R | Net avg R |", "|---|---|---|---|---|---|---|", *rows,
              "", "Known difference vs Pine: the Python engine stores OBs over the full history (Pine caps the OB scan at "
              "750 bars); pools are pruned to 750 bars like Pine."]
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
