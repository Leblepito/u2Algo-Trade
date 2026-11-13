# Epoch 3 — §2.6 selection (controller, 2026-11-13)

## Track champions after e3-i10 (fills costs, through fills)

Plain tracks: search 2023-01 → 2025-07, validation 2025-07-01 → 2026-05-01 (10 months). The Kronos tracks would use
2026-01-01 → 2026-05-01 (4 months), but none of them had a champion in epoch 3.

| Track | Champion | Hash | Search n | Search net avg R | Validation n | Validation net avg R |
|---|---|---|---|---|---|---|
| 3m | e1-i6-s3-regime-2 | de3f5dd33897 | 205 | -0.0355 | 67 | +0.0368 |
| 5m | e3-i6-s3-regime-1 | 9fcd6e5f4fe2 | 82 | +0.4629 | 42 | +0.2822 |
| 15m | e3-i10-e2-trade-mgmt-1 | c8fafc7ec889 | 132 | +0.2597 | 40 | +0.0566 |
| 3m-kronos / 5m-kronos / 15m-kronos | none | | | | | |

Selected: `recipes/gen/e3-i6-s3-regime-1.yaml` on **5m**, the best validation net avg R among tracks with at least 15
validation trades. `open: yes`: this hash had not been opened on 5m before.

## Opening #2

```
.venv/Scripts/python -m u2algo backtest --recipe recipes/gen/e3-i6-s3-regime-1.yaml --tf 5m --open-holdout \
  --reason "e3 spec 2.6 selection: 5m champion e3-i6-s3-regime-1" \
  --out research/holdout/e3-i6-s3-regime-1__9fcd6e5f4fe2__5m__holdout.json
```

- k = 2, so q = 0.10 / 2 = 0.05.
- Holdout (2026-05-01 → 2026-11-08): n 19, 1 win, avg R -0.7171, net avg R -0.8467, net total R -16.09.
- `boot_lb`: -1.1398.

| Check | Result |
|---|---|
| validation net avg R > 0 (+0.2822) | PASS |
| holdout n >= 20 (19) | FAIL |
| holdout net avg R > 0 (-0.8467) | FAIL |
| bootstrap lower bound > 0 at q = 0.0500 (-1.1398) | FAIL |

**Decision: NOT POSITIVE.** Per spec §2.7, a new epoch follows (epoch 4).

## What epoch 3 shows (controller notes for epoch 4)

The selected recipe is the 5m pin_sweep line plus five stacked cuts. One of them was added in epoch 2 (`min_risk_pct`
0.5); the other four were added during epoch 3:

| Cut | Iteration | Change |
|---|---|---|
| `max_risk_pct` | e3-i4 | 1.0 |
| `rel_strength` | e3-i5 | long-only top 5 |
| `session_utc` | e3-i6 | 0–21 UTC |

Each cut was a subset of its parent's trades, and each was chosen from the search split's loss tables. Each also beat
its parent on validation, so it passed the gate. The overfit auditor flagged each one with WARN:
- nested subsets;
- generalisation of 0.27 against a 0.25 floor;
- earlier variants of the same filter had failed validation.

### Why it did not generalise

The search and validation results held up only inside the windows used to pick the cuts. The holdout lost on 18 of 19
trades.

Validation was the only out-of-sample check for every one of about 120 challengers in this epoch. Picking the best
challenger against validation again and again is itself selection, and it fits validation the way the cuts fit search.

The paired bootstrap (e3-i4) made the gate judge only the trades that actually differ, which is correct. But it
allowed small nested cuts to pass on a few trades each; the 5m champion lost 14 trades in e3-i6 alone.

### Integration (S5)

The selected recipe uses the cross-symbol `filters.rel_strength`. The per-symbol paper runner refuses that filter by
design (`u2algo.parts.portfolio.per_symbol_only`), so this recipe cannot go to paper without runner support. Given a
holdout of -0.85 R per trade, it is not worth building that support for this recipe.

`paper-5m` keeps running `e2-i10-s3-regime-1` and `paper-15m` keeps running `e2-i8-s2-levels-1` as forward tests.
