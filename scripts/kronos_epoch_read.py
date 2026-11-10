"""Epoch-2 Kronos market read (spec §2.7(a), runbook "New epoch" step 1) with the holdout cutoff.

Kronos skill method (efloud-bot .claude/skills/kronos SKILL.md / PLAYBOOK): multi-TF cascade HTF -> LTF, several runs
per layer for a consensus (sample_count 1 is non-deterministic -> here 5 seeds), the band across runs as the confidence
measure (narrow = signal, wide = noise). Instead of the skill's yfinance launcher (latest bars, no end date) the repo
predictor (Kronos-small on CPU) reads the cached Binance klines cut at 2026-05-01 00:00 UTC.
Regime per TF (no Kronos): 25-swing trend bias (legacy swing_trend) and ATR14 % of price vs its last-500-bar median.
usage (repo root): .venv/Scripts/python <this> research/epochs/e2-kronos.md
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from u2algo.data.klines import load
from u2algo.kronos.predictor import default_forecaster
from u2algo.legacy.ict_sweep_eval import swing_trend
from u2algo.research.splits import SPLITS
from u2algo.timeframes import TF_MS

SYMBOLS = ["BTCUSDT", "ETHUSDT", "XRPUSDT", "DOGEUSDT", "SOLUSDT", "BNBUSDT", "TRXUSDT", "LINKUSDT", "BCHUSDT",
           "ADAUSDT"]
TFS = ["1d", "4h", "1h", "15m", "5m", "3m"]          # cascade order HTF -> LTF
CUT = SPLITS["holdout"][0]                             # 2026-05-01 00:00 UTC (ms)
LOOKBACK, PRED_LEN, SEEDS = 256, 24, (1, 2, 3, 4, 5)


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat()


def regime(df: pd.DataFrame) -> str:
    bias = int(swing_trend(df, 25)[-1]) if len(df) > 60 else 0
    h, l, c = (df[k].to_numpy(float) for k in ("high", "low", "close"))
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy() / c[1:] * 100
    rel = atr[-1] / np.median(atr[-500:]) if len(atr) >= 50 else float("nan")
    vol = "high" if rel > 1.3 else "low" if rel < 0.77 else "normal"
    trend = {1: "bullish", -1: "bearish", 0: "undefined"}[bias]
    return f"swing trend {trend}, volatility {vol} (ATR {atr[-1]:.2f} % of price, {rel:.2f}x its 500-bar median)"


def main(out: str) -> None:
    fc = default_forecaster()
    lines = ["# Epoch 2 — Kronos market read (cut at the holdout start)", "",
             "Kronos-small (repo predictor, CPU), context = the last 256 closed bars before the holdout start per TF, "
             f"{PRED_LEN}-bar forecast, {len(SEEDS)} seeded runs per TF (consensus = median, band = min..max across runs). "
             "Narrow band and the same sign across TFs = signal; wide band = noise. Regime from closed bars only. "
             "Market facts only; no recipe result, no holdout number.", ""]
    for sym in SYMBOLS:
        lines.append(f"## {sym}")
        signs = []
        for tf in TFS:
            span = TF_MS[tf] * (LOOKBACK + 600)
            df = load(sym, tf, CUT - span, CUT, fetch=False)
            df = df[df.index + TF_MS[tf] <= CUT]
            ctx = df.iloc[-LOOKBACK:]
            last = float(ctx["close"].iloc[-1])
            moves = sorted((fc.predict_close(sym, tf, ctx, PRED_LEN, 1, s) - last) / last * 100 for s in SEEDS)
            med = moves[len(moves) // 2]
            direction = "UP" if med > 0.25 else "DOWN" if med < -0.25 else "FLAT"
            agree = sum(1 for m in moves if (m > 0) == (med > 0))
            width = moves[-1] - moves[0]
            signs.append(direction)
            lines += [f"- context ({tf}): {iso(int(ctx.index[0]))} to {iso(int(ctx.index[-1]))}",
                      f"  - Kronos next {PRED_LEN} bars: {direction} median {med:+.2f} %, band {moves[0]:+.2f} .. "
                      f"{moves[-1]:+.2f} % (width {width:.2f} pp, {agree}/{len(SEEDS)} runs agree on the sign)",
                      f"  - regime: {regime(df)}"]
            print(sym, tf, direction, f"{med:+.2f}", f"w{width:.2f}", flush=True)
        ups, downs = signs.count("UP"), signs.count("DOWN")
        lines += [f"- cascade: {ups} UP / {downs} DOWN / {len(signs) - ups - downs} FLAT across 1d..3m", ""]
    open(out, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("written", out)


if __name__ == "__main__":
    main(sys.argv[1])
