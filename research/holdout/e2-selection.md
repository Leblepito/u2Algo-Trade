# Epoch 2 — §2.6 selection (controller, 2026-11-11)

## Track champions after e2-i10 (fills costs, through fills)

Plain tracks: search 2023-01 → 2025-07, validation 2025-07 → 2026-05 (10 months). Kronos tracks would use 2025-09 → 2026-01 /
2026-01 → 2026-05 (4 months); none had a champion in epoch 2 (every Kronos run had search n < 30).

| Track | Champion | Hash | Search n | Search net avg R | Validation n | Validation net avg R |
|---|---|---|---|---|---|---|
| 3m | e1-i6-s3-regime-2 | de3f5dd33897 | 205 | -0.0355 | 67 | +0.0368 |
| 5m | e1-i2-e1-sizing-2 | 39b39faeef6a | 318 | -0.0198 | 101 | +0.1250 |
| 15m | e2-i8-e3-guardian-2 | 11d3c1a03c8b | 131 | +0.1819 | 39 | -0.0332 |
| 3m-kronos / 5m-kronos / 15m-kronos | none | | | | | |

Selected: `recipes/gen/e1-i2-e1-sizing-2.yaml` on **5m** (best validation net avg R with >= 15 trades).

`open: no, cannot be positive (hash 39b39faeef6a on 5m already opened as opening #1: the same trades again at a larger k)`

**Decision: NOT POSITIVE (holdout not opened; k stays 1).** Per spec §2.7 a new epoch follows.

Epoch-2 summary: 10 iterations, 6 brainstorm families (Kronos-gated pin: n < 30 on the Kronos window; Asian-range Po3,
displacement continuation, prior-day range deviation: negative with n 270-2900; volatility-regime gate: failed on validation;
same-direction cap: promoted the 15m champion with an auditor WARN). One promotion (15m, e2-i8). Several pure-subset filters
were better than their champion on both splits (e.g. 5m champion + no fills 20-24 UTC: +0.086 n 271 / +0.166 n 81) but failed
the gate's independent-resampling bootstrap; see the controller note in the epoch-2 report for the paired-bootstrap proposal,
which needs operator sign-off before any epoch uses it.
