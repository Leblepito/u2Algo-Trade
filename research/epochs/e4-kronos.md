# Epoch 4 — Kronos market read (same cutoff and inputs as epochs 2–3, cached forecasts) (cut at the holdout start)

Kronos-small (repo predictor, CPU), context = the last 256 closed bars before the holdout start per TF, 24-bar forecast, 5 seeded runs per TF (consensus = median, band = min..max across runs). Narrow band and the same sign across TFs = signal; wide band = noise. Regime from closed bars only. Market facts only; no recipe result, no holdout number.

## BTCUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: DOWN median -4.00 %, band -5.62 .. -0.96 % (width 4.66 pp, 5/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 3.03 % of price, 0.83x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.01 %, band -0.44 .. +1.64 % (width 2.08 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 1.02 % of price, 0.66x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.52 %, band -0.91 .. +0.28 % (width 1.20 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.46 % of price, 0.77x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.41 %, band -0.57 .. +0.22 % (width 0.79 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.18 % of price, 0.78x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.00 %, band -0.31 .. +0.44 % (width 0.75 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.08 % of price, 0.59x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.06 %, band -0.20 .. +0.10 % (width 0.31 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.06 % of price, 0.63x its 500-bar median)
- cascade: 0 UP / 3 DOWN / 3 FLAT across 1d..3m

## ETHUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +4.52 %, band -4.01 .. +7.36 % (width 11.37 pp, 4/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 4.11 % of price, 0.71x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -3.62 %, band -8.60 .. +1.38 % (width 9.98 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 1.41 % of price, 0.71x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +0.97 %, band +0.00 .. +1.86 % (width 1.85 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.63 % of price, 0.81x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.27 %, band -0.71 .. -0.05 % (width 0.66 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.21 % of price, 0.68x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.22 %, band -0.24 .. +0.03 % (width 0.27 pp, 4/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.09 % of price, 0.49x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.09 %, band +0.01 .. +0.26 % (width 0.25 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.06 % of price, 0.51x its 500-bar median)
- cascade: 2 UP / 2 DOWN / 2 FLAT across 1d..3m

## XRPUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +8.85 %, band +5.01 .. +13.27 % (width 8.26 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 3.40 % of price, 0.55x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -1.42 %, band -2.96 .. +2.18 % (width 5.14 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 1.14 % of price, 0.65x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +1.62 %, band +0.97 .. +1.82 % (width 0.85 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.53 % of price, 0.83x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.29 %, band -0.53 .. +0.02 % (width 0.55 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.19 % of price, 0.78x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.11 %, band -0.19 .. +0.23 % (width 0.43 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.09 % of price, 0.56x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.05 %, band -0.18 .. +0.19 % (width 0.37 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.06 % of price, 0.57x its 500-bar median)
- cascade: 2 UP / 2 DOWN / 2 FLAT across 1d..3m

## DOGEUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: DOWN median -2.24 %, band -12.22 .. +12.38 % (width 24.60 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 4.10 % of price, 0.54x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -11.31 %, band -11.97 .. -10.47 % (width 1.50 pp, 5/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 2.27 % of price, 1.05x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: DOWN median -3.81 %, band -4.41 .. -3.50 % (width 0.91 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility high (ATR 1.17 % of price, 1.44x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: UP median +0.30 %, band -0.37 .. +0.45 % (width 0.83 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.38 % of price, 0.93x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.13 %, band -0.50 .. -0.03 % (width 0.46 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.18 % of price, 0.47x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.16 %, band -0.52 .. -0.07 % (width 0.45 pp, 5/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.13 % of price, 0.50x its 500-bar median)
- cascade: 1 UP / 3 DOWN / 2 FLAT across 1d..3m

## SOLUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +18.21 %, band +13.19 .. +22.69 % (width 9.50 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 4.11 % of price, 0.64x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.45 %, band -2.86 .. -0.24 % (width 2.62 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 1.28 % of price, 0.60x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +1.33 %, band +1.03 .. +1.59 % (width 0.56 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.57 % of price, 0.76x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.44 %, band -0.70 .. +0.12 % (width 0.82 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.20 % of price, 0.72x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.07 %, band -0.36 .. +0.06 % (width 0.43 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.09 % of price, 0.50x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.12 %, band -0.19 .. +0.14 % (width 0.33 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.07 % of price, 0.56x its 500-bar median)
- cascade: 2 UP / 2 DOWN / 2 FLAT across 1d..3m

## BNBUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +3.77 %, band -1.50 .. +10.77 % (width 12.27 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 2.63 % of price, 0.67x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -1.41 %, band -3.02 .. -1.18 % (width 1.84 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.83 % of price, 0.62x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +1.33 %, band +0.84 .. +1.71 % (width 0.88 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.34 % of price, 0.69x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.02 %, band -0.17 .. +0.18 % (width 0.35 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.12 % of price, 0.69x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.13 %, band -0.03 .. +0.20 % (width 0.23 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.05 % of price, 0.50x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.01 %, band -0.04 .. +0.08 % (width 0.13 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.04 % of price, 0.56x its 500-bar median)
- cascade: 2 UP / 1 DOWN / 3 FLAT across 1d..3m

## TRXUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: DOWN median -8.10 %, band -14.58 .. -5.28 % (width 9.30 pp, 5/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 1.54 % of price, 0.54x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.12 %, band -1.36 .. +0.02 % (width 1.38 pp, 4/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.44 % of price, 0.71x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.19 %, band -1.13 .. +0.32 % (width 1.45 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.20 % of price, 0.78x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.35 %, band -0.37 .. -0.06 % (width 0.32 pp, 5/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.09 % of price, 0.78x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.03 %, band -0.03 .. +0.18 % (width 0.21 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.04 % of price, 0.78x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.00 %, band -0.04 .. +0.08 % (width 0.13 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility normal (ATR 0.03 % of price, 0.96x its 500-bar median)
- cascade: 0 UP / 2 DOWN / 4 FLAT across 1d..3m

## LINKUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +3.31 %, band -19.51 .. +7.80 % (width 27.32 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 3.96 % of price, 0.56x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -3.92 %, band -4.80 .. +5.31 % (width 10.11 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 1.29 % of price, 0.64x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +1.53 %, band +0.45 .. +1.82 % (width 1.37 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.58 % of price, 0.74x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.04 %, band -0.14 .. -0.00 % (width 0.14 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.21 % of price, 0.73x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.16 %, band -0.25 .. +0.44 % (width 0.69 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.10 % of price, 0.58x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.14 %, band -0.01 .. +0.24 % (width 0.25 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.07 % of price, 0.62x its 500-bar median)
- cascade: 2 UP / 1 DOWN / 3 FLAT across 1d..3m

## BCHUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +11.97 %, band +7.83 .. +14.21 % (width 6.38 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 2.93 % of price, 0.50x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.38 %, band -1.39 .. +0.17 % (width 1.55 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.96 % of price, 0.60x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +0.90 %, band +0.45 .. +1.28 % (width 0.83 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.45 % of price, 0.82x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.08 %, band -0.18 .. +0.37 % (width 0.55 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.16 % of price, 0.74x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.04 %, band -0.12 .. +0.10 % (width 0.22 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.08 % of price, 0.67x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.00 %, band -0.08 .. +0.06 % (width 0.13 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.06 % of price, 0.75x its 500-bar median)
- cascade: 2 UP / 1 DOWN / 3 FLAT across 1d..3m

## ADAUSDT
- context (1d): 2025-08-18 to 2026-04-30
  - Kronos next 24 bars: UP median +16.86 %, band +4.81 .. +23.89 % (width 19.08 pp, 5/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 4.35 % of price, 0.60x its 500-bar median)
- context (4h): 2026-03-19 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.48 %, band -2.08 .. +0.83 % (width 2.91 pp, 4/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 1.42 % of price, 0.65x its 500-bar median)
- context (1h): 2026-04-20 to 2026-04-30
  - Kronos next 24 bars: UP median +0.36 %, band -0.62 .. +3.14 % (width 3.75 pp, 3/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.67 % of price, 0.77x its 500-bar median)
- context (15m): 2026-04-28 to 2026-04-30
  - Kronos next 24 bars: DOWN median -0.66 %, band -1.01 .. +0.29 % (width 1.30 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility normal (ATR 0.29 % of price, 0.86x its 500-bar median)
- context (5m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median +0.05 %, band -0.14 .. +0.09 % (width 0.23 pp, 4/5 runs agree on the sign)
  - regime: swing trend bearish, volatility low (ATR 0.15 % of price, 0.70x its 500-bar median)
- context (3m): 2026-04-30 to 2026-04-30
  - Kronos next 24 bars: FLAT median -0.05 %, band -0.21 .. +0.12 % (width 0.33 pp, 3/5 runs agree on the sign)
  - regime: swing trend bullish, volatility low (ATR 0.12 % of price, 0.73x its 500-bar median)
- cascade: 2 UP / 2 DOWN / 2 FLAT across 1d..3m

