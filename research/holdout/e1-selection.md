# Epoch 1 — §2.6 selection and holdout (controller, 2026-11-10)

## TF champions after e1-i10 (fills costs, through fills)

| TF | Champion | Hash | Search n | Search net avg R | Validation n | Validation net avg R |
|---|---|---|---|---|---|---|
| 3m | e1-i6-s3-regime-2 | de3f5dd33897 | 205 | -0.0355 | 67 | +0.0368 |
| 5m | e1-i2-e1-sizing-2 | 39b39faeef6a | 318 | -0.0198 | 101 | +0.1250 |
| 15m | wick_4h | 2f7ff8bf04e4 | 186 | -0.1291 | 62 | -0.2029 |

Selected: `recipes/gen/e1-i2-e1-sizing-2.yaml` on **5m** (best validation net avg R with >= 15 trades). `open: yes`.

## Holdout opening #1 (k = 1, q = 0.10)

`python -m u2algo backtest --recipe recipes/gen/e1-i2-e1-sizing-2.yaml --tf 5m --open-holdout --reason "e1 spec 2.6 selection: 5m champion e1-i2-e1-sizing-2" --out research/holdout/e1-i2-e1-sizing-2__39b39faeef6a__5m__holdout.json`

Holdout 2026-05-01 → 2026-11-08: n 51, wins 8 (16 %), avg R -0.3961, **net avg R -0.4989**, net total -25.44 R,
bootstrap lower bound at 1 - 0.10/1 = **-0.7833**. Per symbol: 8 of 10 negative (XRP +1.185 n 5, ADA +0.076 n 6).

| Check | Result |
|---|---|
| validation net avg R > 0 | PASS (+0.1250) |
| holdout n >= 20 | PASS (51) |
| holdout net avg R > 0 | FAIL (-0.4989) |
| bootstrap lower bound > 0 at q = 0.1000 | FAIL (-0.7833) |

**Decision: NOT POSITIVE.** The validation edge did not generalise. Per spec §2.6 / runbook S5 the selected 5m recipe
goes to the paper runner (no money); per spec §2.7 a new epoch starts. Every later holdout opening uses q = 0.10 / k
with k >= 2.
