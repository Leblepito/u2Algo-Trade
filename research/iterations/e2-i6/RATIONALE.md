## Hypotheses

Three hypotheses, each applied to an `old` base (the TF champion it came from) and the `new` base (latest merged recipe `e2-i3-comparator-2`). Ids, bases and agents are the `meta` of `recipes/gen/e2-i6-*.yaml`.

| Hypothesis | Agent | Change | Recipe (base) |
|---|---|---|---|
| H-e2-i6-3m-2 | c3-po3 | Asian-session fills only: `filters.session_utc` {0, 17} -> {0, 8} | `e2-i6-c3-po3-1` (e1-i6-s3-regime-2, 3m champion), `e2-i6-c3-po3-2` (e2-i3-comparator-2) |
| H-e2-i6-5m-3 | e2-trade-mgmt | Break-even at 1R: `lifecycle.be_at_r` null -> 1.0 (old), 2.0 -> 1.0 (new) | `e2-i6-e2-trade-mgmt-1` (e1-i2-e1-sizing-2, 5m champion), `e2-i6-e2-trade-mgmt-2` (e2-i3-comparator-2) |
| H-e2-i6-15m-1 | s3-regime | ATR-regime arming gate (new part `filters.atr_regime`): {tf 4h, len 14, median_len 500, lo 0.8, hi 1.25} (old), {tf 1h, len 14, median_len 500, lo 0.5, hi 0.8} (new) | `e2-i6-s3-regime-1` (wick_4h, 15m champion), `e2-i6-s3-regime-2` (e2-i3-comparator-2) |

Loss evidence quoted in the recipe headers:
- H-e2-i6-3m-2: `losses` of the 3m champion run, `by_hour_utc`: 00-08 n 90, avg_net_r 0.03649401931100931; 08-16 n 104, loss_share 0.5353535353535354, avg_net_r -0.09903817473108632. Falsifier: search n < 30 or search net avg R <= -0.0355 + 0.05.
- H-e2-i6-5m-3: `losses` of the 5m champion run: `reached_1r_then_lost` 73 losers, loss_share 0.3146551724137931. Falsifier: that share not below 0.3146551724137931, or search net avg R <= -0.0198 + 0.05. The `new`-base challenger was declared an expected near no-op in its header (the base already has `tp1_at_r` 1.0).
- H-e2-i6-15m-1: stop-distance proxy on the 15m champion's search trades: 0.8-1.25x n 82, avg_net 0.11308585484131935; tails 79 of the 132 losers, loss_share 0.5984848484848485. Falsifier: search n >= 30 and search net avg R > -0.1291 + 0.05.

Comparator merges written this iteration (carry their own meta, not run yet):
- `recipes/gen/e2-i6-comparator-1.yaml` (H-e2-i6-merge-3m), base `e2-i6-e2-trade-mgmt-2`, adopts `filters.session_utc.end_h` from `e2-i6-c3-po3-1`.
- `recipes/gen/e2-i6-comparator-3.yaml` (H-e2-i6-merge-15m), base `e2-i6-c3-po3-2`, adopts `filters.atr_regime` from `e2-i6-s3-regime-1`.
- 5m: no merge (`merged: null`).

## Results

Rows copied from the numeric gate / comparator output (net avg R shown to 4 decimals). No run was audited (overfit-auditor verdicts: `[]`), so the auditor column is the gate default.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e2-i6-c3-po3-1 | 3m | 90 | 0.0365 | 29 | 0.0730 | default OK (not audited) | false |
| e2-i6-c3-po3-1 | 5m | 67 | -0.0996 | 18 | 0.0316 | default OK (not audited) | false |
| e2-i6-c3-po3-1 | 15m | 22 | 0.0650 | 5 | 0.2176 | default OK (not audited) | false |
| e2-i6-c3-po3-2 | 3m | 40 | -0.0174 | 9 | 0.2045 | default OK (not audited) | false |
| e2-i6-c3-po3-2 | 5m | 27 | -0.0388 | 6 | 0.0362 | default OK (not audited) | false |
| e2-i6-c3-po3-2 | 15m | 12 | 0.1566 | 1 | -1.0910 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-1 | 3m | 436 | -0.1730 | 142 | -0.1518 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-1 | 5m | 319 | -0.1240 | 101 | 0.0344 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-1 | 15m | 96 | -0.0376 | 22 | 0.5391 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-2 | 3m | 97 | 0.0760 | 23 | 0.1901 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-2 | 5m | 62 | 0.0903 | 16 | 0.0409 | default OK (not audited) | false |
| e2-i6-e2-trade-mgmt-2 | 15m | 24 | -0.0636 | 2 | 0.4255 | default OK (not audited) | false |
| e2-i6-s3-regime-1 | 3m | 34 | -0.4956 | 6 | 2.2433 | default OK (not audited) | false |
| e2-i6-s3-regime-1 | 5m | 45 | -0.3378 | 8 | 0.2119 | default OK (not audited) | false |
| e2-i6-s3-regime-1 | 15m | 86 | 0.0870 | 28 | -0.1540 | default OK (not audited) | false |
| e2-i6-s3-regime-2 | 3m | 20 | -0.0342 | 3 | -0.0901 | default OK (not audited) | false |
| e2-i6-s3-regime-2 | 5m | 12 | -0.3337 | 2 | 0.4426 | default OK (not audited) | false |
| e2-i6-s3-regime-2 | 15m | 2 | -0.3341 | 1 | -1.0910 | default OK (not audited) | false |

Champion search net avg R used by the gate (from its reasons): 3m -0.0355, 5m -0.0198, 15m -0.1291.

Comparator overlap (search trades, challenger vs TF champion):
- 3m `e2-i6-c3-po3-1`: shared 90, challenger_only 0, reference_only 115 (reference_only net R -10.556324892456765). The session filter is a pure subset of the champion's trades.
- 3m `e2-i6-e2-trade-mgmt-2`: shared 97, challenger_only 0, reference_only 108 (reference_only net R -14.647133239660034).
- 5m `e2-i6-e2-trade-mgmt-1`: shared 318, challenger_only 1, reference_only 0; shared net R -45.09531092280848, challenger_only net R 5.524331511301546.
- 15m `e2-i6-s3-regime-1`: shared 86, challenger_only 0, reference_only 100 (shared net R 7.4857, reference_only net R -31.4977).

Falsifier read-outs (search split):
- H-e2-i6-5m-3, old base: `python -m u2algo losses research/runs/e2-i6-e2-trade-mgmt-1__a385aae1e1c0__5m.json` gives `reached_1r_then_lost` losers 105, loss_share 0.3977272727272727 (not below 0.3146551724137931), and `by_why` BE n 112 (losers 105, avg_net_r -4.5472487051469333e-05), SL n 159 (net_total_r -172.71172431416448); search net avg R -0.1240 < -0.0198 + 0.05. Both falsifier arms hit.
- H-e2-i6-5m-3, new base: `e2-i6-e2-trade-mgmt-2` reproduces the base run numbers quoted in the recipe headers for `e2-i3-comparator-2` (3m search n 97, net avg R 0.07603371221849595; 5m n 62, 0.09025421901224309; 15m n 24, -0.06364841440549558), i.e. the expected no-op is confirmed; `reached_1r_then_lost` on its 3m run: losers 0.
- H-e2-i6-3m-2: on the old base the 3m search net avg R is 0.0365 with n 90, above the falsifier line, but the bootstrap criterion fails. On the new base the 3m run has n 40, net avg R -0.0174 (falsifier line -0.0355 + 0.05 not cleared).
- H-e2-i6-15m-1: on the old base the 15m run has search n 86 and net avg R 0.0870 (falsifier line cleared), but the bootstrap criterion fails. On the new base every TF is below the champion margin or below n 30 (3m n 20, 5m n 12, 15m n 2).

## Decision

No run was audited, so no `python -m u2algo gate --auditor ...` call is quoted; the decisions are the numeric gate's (`u2algo.research.gate.decide`, auditor at its default OK), reasons quoted verbatim. No run has `promote: true`, so `finish-iteration` leaves every champion unchanged.

**3m — champion stays `recipes/gen/e1-i6-s3-regime-2.yaml` (de3f5dd33897).**
- e2-i6-c3-po3-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1799 <= 0"
- e2-i6-c3-po3-2: "validation n 9 < 15"; "search net avg R -0.0174 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3280 <= 0"
- e2-i6-e2-trade-mgmt-1: "search net avg R -0.1730 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1518 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3171 <= 0"
- e2-i6-e2-trade-mgmt-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1567 <= 0"
- e2-i6-s3-regime-1: "validation n 6 < 15"; "search net avg R -0.4956 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.0086 <= 0"
- e2-i6-s3-regime-2: "search n 20 < 30"; "validation n 3 < 15"; "search net avg R -0.0342 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0901 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4257 <= 0"

**5m — champion stays `recipes/gen/e1-i2-e1-sizing-2.yaml` (39b39faeef6a).**
- e2-i6-c3-po3-1: "search net avg R -0.0996 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0316 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3413 <= 0"
- e2-i6-c3-po3-2: "search n 27 < 30"; "validation n 6 < 15"; "search net avg R -0.0388 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0362 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4208 <= 0"
- e2-i6-e2-trade-mgmt-1: "search net avg R -0.1240 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0344 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3252 <= 0"
- e2-i6-e2-trade-mgmt-2: "validation net avg R +0.0409 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1851 <= 0"
- e2-i6-s3-regime-1: "validation n 8 < 15"; "search net avg R -0.3378 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7756 <= 0"
- e2-i6-s3-regime-2: "search n 12 < 30"; "validation n 2 < 15"; "search net avg R -0.3337 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8165 <= 0"

**15m — champion stays `recipes/wick_4h.yaml` (2f7ff8bf04e4).**
- e2-i6-c3-po3-1: "search n 22 < 30"; "validation n 5 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2873 <= 0"
- e2-i6-c3-po3-2: "search n 12 < 30"; "validation n 1 < 15"; "validation net avg R -1.0910 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3984 <= 0"
- e2-i6-e2-trade-mgmt-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2414 <= 0"
- e2-i6-e2-trade-mgmt-2: "search n 24 < 30"; "validation n 2 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3922 <= 0"
- e2-i6-s3-regime-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1584 <= 0"
- e2-i6-s3-regime-2: "search n 2 < 30"; "validation n 1 < 15"; "search net avg R -0.3341 < champion -0.1291 + 0.05 margin"; "validation net avg R -1.0910 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.0639 <= 0"

**3m-kronos / 5m-kronos / 15m-kronos:** no champion at the start, no run with `uses_kronos: true` this iteration; unchanged.

Every one of the 18 runs fails the bootstrap criterion; four runs (c3-po3-1 3m, e2-trade-mgmt-2 3m, e2-trade-mgmt-1 15m, s3-regime-1 15m) fail on that criterion alone.

## Next

- **Break-even at 1R is closed on the 5m champion base.** The single-field run moved the `reached_1r_then_lost` share up (0.3146551724137931 -> 0.3977272727272727) and search net avg R down (-0.0198 -> -0.1240): the 1R losers became BE scratches (BE n 112, avg_net_r -4.5472487051469333e-05) while SL still carries net_total_r -172.71172431416448. On the pin/CHoCH lineage with `tp1_at_r` 1.0 it is a no-op. Do not re-test `be_at_r` 1.0 on either base without new loss evidence.
- **The session rule does not transfer between lineages.** It selects the champion's positive 00-08 bucket on the old base (n 90, 0.0365), but on the wick 0.66 lineage `losses` of `research/runs/e2-i6-e2-trade-mgmt-2__6ed634a5f1dc__3m.json` shows 00-08 as the weakest bucket (n 40, avg_net_r -0.017356996109090583) against 08-16 (n 50, avg_net_r 0.11231312003457726) and 16-24 (n 7, avg_net_r 0.35055627540412404). The comparator's 3m merge `e2-i6-comparator-1` is expected by its own caveat to reproduce that 40-trade set (net R sum -0.6942798443636233); its run next iteration tests this, and a `new` base choice for I+1 should take that into account.
- **Sample size is the binding constraint on the pin/CHoCH lineage.** Stacked filters brought search n to 40 / 27 / 12 (c3-po3-2) and 20 / 12 / 2 (s3-regime-2); the 15m merge `e2-i6-comparator-3` starts from a base with search n 12 and adds a pure arming filter, so it cannot reach n >= 30. Next hypotheses on this lineage should widen the funnel (loss-analyst `funnel` keys) rather than add another skip rule.
- **Largest remaining loss group on the best 3m point estimate** (`e2-i6-e2-trade-mgmt-2` 3m, search): all 44 losers are SL exits (loss_share 1.0, net_total_r -48.56615161976511); `by_dir` short n 46, avg_net_r -0.17027218431716734, loss_share 0.6363636363636364 vs long n 51, avg_net_r 0.2981919718388982; `never_worked` 16 losers, loss_share 0.36363636363636365. A direction/bias-side hypothesis (structure or confirmation agent, not active on this axis in e2-i6) is the candidate with the largest loss share for e2-i7, subject to the loss-analysts' evidence and the ledger check for already-tested bias filters on this base.
- **15m ATR-regime band:** on the wick_4h base the band kept 86 of 186 search trades with shared net R 7.4857 against reference_only -31.4977, yet the gate's bootstrap quantile is -0.1584 <= 0, so it is not promoted. The part `filters.atr_regime` now exists; any follow-up must come from a 15m loss-analyst hypothesis with new evidence, not a re-run of the same band.