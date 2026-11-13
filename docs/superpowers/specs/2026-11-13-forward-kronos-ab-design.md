# Forward A/B: the committed FVG setup with and without a Kronos confirmation — design

**Date:** 2026-11-13 · **Status:** operator-approved. The operator chose "A: basit setup + Kronos, ileri test" and
"30 likit coin".

## Why

Three epochs of the backtest research loop gave no positive §2.6 result. Two holdout openings failed, and the next one
would be judged at q = 0.10 / 3.

The operator wants the core setup run as it is:
- entry at the FVG;
- stop a little beyond the short-term liquidity point;
- a Kronos forecast confirming direction at entry.

The confirmation cannot be backtested honestly. Kronos may have seen 2023–2025 in training, so the repo allows it only
from 2025-09 on, and that window holds too few trades. Forward data has no such problem. It is also new data, so the
q = 0.10 / k correction does not apply: that correction is for repeated looks at the same old holdout window.

## The setup: `recipes/pin_fvg_touch.yaml`, unchanged

The committed efloud logic, already in the repo:
- a 1h pin sweeps a 15m swing (the short-term liquidity);
- a 4h CHoCH window follows;
- the limit is placed at the pre-CHoCH FVG (touch);
- the stop sits at the swept extreme + 0.20 %;
- TP is the nearest OB/BB at ≥ 1.8R, with 50 % at TP1 and break-even after.

Entry TF is 5m: the 3m version is negative before costs, and 15m trades about 8 times a year.

Past numbers, stated so expectations are right. 5m, fills costs:

| Split | n | net avg R |
|---|---|---|
| search | 87 | +0.065 |
| validation | 28 | −0.313 |

The plain setup has no proven edge; the forward test measures whether the Kronos confirmation adds one.

## Kronos confirmation (fixed before any forward trade)

The confirmation is the existing engine part `filters.kronos` (`u2algo/parts/kronos_filter.py`), checked when a setup
arms. Its settings:
- `tf: 1h`, `lookback: 256` (about 10.7 days of 1h context);
- `pred_len: 24` (one day ahead, which matches the 24 h expiry and 36 h max hold);
- `sample_count: 5`, `seed: 1`;
- `min_move_pct: 0.25` (the UP / DOWN / FLAT threshold of the epoch Kronos reads).

A setup arms only when the forecast moves at least 0.25 % in the trade's direction. The recipe is
`recipes/fwd/pin_fvg_touch_kronos.yaml`: pin_fvg_touch plus `filters.kronos` with the settings above, nothing else.

## Universe: 30 USD-M perpetuals (frozen 2026-11-13)

The 10 research coins plus 20 crypto perpetuals. The 20 were picked from the top-volume list on 2026-11-13: Binance
`underlyingType` COIN, listed for more than a year. Pegged tokens and newly listed small caps were left out.

```
BTCUSDT,ETHUSDT,XRPUSDT,DOGEUSDT,SOLUSDT,BNBUSDT,TRXUSDT,LINKUSDT,BCHUSDT,ADAUSDT,
ZECUSDT,HYPEUSDT,1000PEPEUSDT,NEARUSDT,ENAUSDT,UNIUSDT,SUIUSDT,AVAXUSDT,AAVEUSDT,XMRUSDT,
WLDUSDT,TAOUSDT,LTCUSDT,DOTUSDT,ETCUSDT,ARBUSDT,OPUSDT,APTUSDT,FILUSDT,TONUSDT
```

A symbol the demo exchange does not list is alerted and skipped by the executor (existing behaviour).

## Services (VPS, compose project `u2algo`, new file `deploy/docker-compose.forward.yml`)

| Service | Role | Recipe | Orders |
|---|---|---|---|
| `kronos` | HTTP forecaster: Kronos-small on CPU, disk cache in its own volume | — | — |
| `fwd-5m-all` | control arm | `pin_fvg_touch`, 5m, 30 coins | paper only |
| `fwd-5m-kronos` | treatment arm | `pin_fvg_touch_kronos`, 5m, 30 coins | paper + `--exec testnet` (the real order path) |

- `kronos` has no port on the host; it is reachable only inside the compose network. It loads lazily and is limited
  to 1 CPU.
- `fwd-5m-kronos` sets `U2ALGO_KRONOS_URL=http://kronos:8000`.
- The old services `paper-5m`, `paper-15m` and `exec-15m` are stopped to free RAM; `exec-15m` cancels its resting
  entries first (`cancel-entries`). Their state volumes are kept.

RAM: about 1 GB is available today. The three old services use about 410 MB; Kronos-small with torch CPU needs about
600–900 MB. If the measured RSS of `kronos` goes over 900 MB, switch to Kronos-mini (`NeoQuasar/Kronos-mini` +
`Kronos-Tokenizer-2k`) and record the switch here.

Fail-closed: if the forecaster cannot be reached, that symbol's wake fails with an alert, and no setup arms without a
forecast.

## Code

1. `u2algo/kronos/http.py`, about 80 lines:
   - `HttpForecaster(url)` implements the `Forecaster` protocol. It POSTs `{symbol, tf, pred_len, sample_count, seed,
     bars: [[open_ms, o, h, l, c, v], ...]}` to `/predict_close` and returns the float. Any error raises
     `ForecastUnavailable`.
   - `serve(port)` wraps `default_forecaster()` (Kronos-small with its disk cache) with stdlib `http.server`.
   - `python -m u2algo.kronos.http --port 8000`.
2. Runner: when the recipe uses `filters.kronos`, the engine's forecaster is `HttpForecaster($U2ALGO_KRONOS_URL)`.
   Without the env var the runner exits 2, naming it. Other recipes are unchanged.
3. `Dockerfile.kronos`: python:3.12-slim with torch CPU (the `--index-url` of the CPU wheels), the `external/Kronos`
   submodule, and `u2algo`. Model weights are fetched from Hugging Face at first start into a volume.
4. `deploy/docker-compose.forward.yml`, the recipe file, and a "Forward A/B" section in `docs/deploy-vps.md`.
5. Tests, all without torch:
   - `HttpForecaster` against a stub server: the round trip, and the raise when the server is down.
   - The runner refuses a Kronos recipe without the URL.
   - The server handler with a fake forecaster.

## Success criterion and what happens next

The treatment arm (`fwd-5m-kronos`) needs both:
- **≥ 30 closed forward paper trades with net avg R > 0;**
- a net avg R above the control arm's over the same dates.

Testnet fills are checked against paper (drift report). When both hold, a Phase 3 (mainnet) proposal goes to the
operator under the existing lock rules.

The backtest research loop and its holdout stay paused. The /goal's "positive result" is now pursued through forward
data.

Report: `python -m u2algo.runner report --daily` in each arm's state dir, side by side, posted to Telegram weekly
(manual at first).

## Addendum (2026-11-13, operator): two extra forward paper arms

Two research candidates that never reached the holdout run as extra paper arms. Both use the same 30 coins, are
log-only, and place no orders:

| Arm | Recipe | Validation net avg R | Validation n |
|---|---|---|---|
| `fwd-15m-levels` | `recipes/gen/e2-i8-s2-levels-1.yaml`, 15m | +0.031 | 52 |
| `fwd-5m-regime` | `recipes/gen/e2-i10-s3-regime-1.yaml`, 5m | +0.166 | 81 |

Their forward trades are new data, so the old holdout's q = 0.10 / k does not apply to them. The same bar applies as
for the main arms: ≥ 30 closed forward trades with net avg R > 0 before any proposal goes beyond paper.
