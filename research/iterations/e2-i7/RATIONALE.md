## Hypotheses

Three hypotheses were tested, each on an old base (the TF champion it came from) and a new base (the latest merged recipe), and each recipe was run on 3m, 5m and 15m. The two e2-i6 merges were run for the first time and carry their own meta.

| Hypothesis | Agent | Change | Old-base recipe | New-base recipe |
|---|---|---|---|---|
| H-e2-i7-3m-2 | c2-fvg-ob | `entry.zone` pre_choch_fvg -> choch_ob (dependent `entry.fvg_body_min` 0.6 -> null) | `e2-i7-c2-fvg-ob-1` (f5f74b7b3e05), base `e1-i6-s3-regime-2` | `e2-i7-c2-fvg-ob-2` (2b4d65a4abff), base `e2-i6-comparator-1` |
| H-e2-i7-15m-3 | c1-patterns | the 4h wick setup arms only after a closed entry-TF CHoCH within 12 h (`structure` none -> choch, `window_h` 12, `entry.zone` -> choch_ob) | `e2-i7-c1-patterns-1` (1950d7327ab9), base `wick_4h` | `e2-i7-c1-patterns-2` (a40d80210af4), base `e2-i6-comparator-3`; here the change reduces to `window_h` 4 -> 12 |
| H-e2-i7-15m-1 | s2-levels | new part `trigger.kind: prior_day_deviation` (closed 1h bar deviates the prior UTC day high / low and closes back inside) with tp pool `[RANGE_EQ, RANGE_EXT]`; also covers H-e2-i7-3m-1 / H-e2-i7-5m-2 | `e2-i7-s2-levels-1` (4e90eeec0e98), base `wick_4h` | `e2-i7-s2-levels-2` (77d15af9cf2c), base `e2-i6-comparator-3` |

Evidence cited in the recipe headers (search split, `python -m u2algo losses`):
- H-e2-i7-3m-2: 3m champion `never_worked` loss_share 0.5151515151515151 (51 of 99 losers). Falsifier: search n < 30, or that share not lower, or search net avg R <= -0.0355 + 0.05.
- H-e2-i7-15m-3: 15m champion `never_worked` losers 43, loss_share 0.32575757575757575. Falsifier: search n < 30, or that share not lower, or search net avg R <= -0.07909674258941772.
- H-e2-i7-15m-1: 98 of 132 losers of the 15m champion had TP1 >= 2R (loss_share 0.7424242424242424). Falsifier: search n < 30, or search net avg R <= -0.07909674258941772, or that share not lower.

Merges of e2-i6: `e2-i6-comparator-1` (9acfa4ccdcef) = 3m champion + `trigger.wick_min` 0.66 + `session_utc` end_h 8 + `be_at_r` 1.0. `e2-i6-comparator-3` (49b08c2ae04d) = the same lineage with `filters.atr_regime` {4h, 14, 500, 0.8, 1.25} and `be_at_r` 2.0.

## Results

No run was audited (the overfit-auditor verdict list is empty), so every row uses the gate's default auditor verdict OK. All runs: costs `fills`, fill_rule `through`, `uses_kronos` false.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e2-i7-c2-fvg-ob-1 | 3m | 391 | -0.1800 | 104 | -0.2100 | default OK (not audited) | false |
| e2-i7-c2-fvg-ob-1 | 5m | 341 | -0.1420 | 109 | -0.2243 | default OK (not audited) | false |
| e2-i7-c2-fvg-ob-1 | 15m | 184 | -0.0353 | 57 | 0.1333 | default OK (not audited) | false |
| e2-i7-c2-fvg-ob-2 | 3m | 96 | -0.0067 | 23 | -0.0354 | default OK (not audited) | false |
| e2-i7-c2-fvg-ob-2 | 5m | 66 | -0.0092 | 19 | -0.2258 | default OK (not audited) | false |
| e2-i7-c2-fvg-ob-2 | 15m | 39 | 0.0527 | 12 | 0.0894 | default OK (not audited) | false |
| e2-i7-c1-patterns-1 | 3m | 253 | -0.3131 | 72 | -0.0323 | default OK (not audited) | false |
| e2-i7-c1-patterns-1 | 5m | 238 | -0.3058 | 65 | -0.3719 | default OK (not audited) | false |
| e2-i7-c1-patterns-1 | 15m | 151 | -0.2729 | 52 | -0.1601 | default OK (not audited) | false |
| e2-i7-c1-patterns-2 | 3m | 18 | -0.4585 | 3 | -0.5728 | default OK (not audited) | false |
| e2-i7-c1-patterns-2 | 5m | 10 | -0.1701 | 3 | -1.0765 | default OK (not audited) | false |
| e2-i7-c1-patterns-2 | 15m | 4 | 0.1020 | 0 | n/a | default OK (not audited) | false |
| e2-i7-s2-levels-1 | 3m | 2886 | -0.3160 | 968 | -0.3854 | default OK (not audited) | false |
| e2-i7-s2-levels-1 | 5m | 2358 | -0.2614 | 790 | -0.3576 | default OK (not audited) | false |
| e2-i7-s2-levels-1 | 15m | 1325 | -0.2206 | 437 | -0.2727 | default OK (not audited) | false |
| e2-i7-s2-levels-2 | 3m | 188 | -0.2510 | 77 | -0.1432 | default OK (not audited) | false |
| e2-i7-s2-levels-2 | 5m | 105 | -0.0231 | 50 | -0.0020 | default OK (not audited) | false |
| e2-i7-s2-levels-2 | 15m | 42 | 0.0399 | 6 | -0.3179 | default OK (not audited) | false |
| e2-i6-comparator-1 | 3m | 40 | -0.0174 | 9 | 0.2045 | default OK (not audited) | false |
| e2-i6-comparator-1 | 5m | 27 | -0.0388 | 6 | 0.0362 | default OK (not audited) | false |
| e2-i6-comparator-1 | 15m | 12 | 0.1566 | 1 | -1.0910 | default OK (not audited) | false |
| e2-i6-comparator-3 | 3m | 18 | -0.4585 | 3 | -0.5728 | default OK (not audited) | false |
| e2-i6-comparator-3 | 5m | 10 | -0.1701 | 3 | -1.0765 | default OK (not audited) | false |
| e2-i6-comparator-3 | 15m | 4 | 0.1020 | 0 | n/a | default OK (not audited) | false |

Champion numbers used by the gate (from its reasons): search net avg R 3m -0.0355, 5m -0.0198, 15m -0.1291; validation net avg R 3m +0.0368, 5m +0.1250, 15m -0.2029.

Comparator overlap (search trades, challenger vs TF champion):
- 3m `e2-i7-c2-fvg-ob-1`: shared 34, challenger_only 357 (net R -65.1422504383384), reference_only 171 (net R -0.5733732738000785). The zone swap mostly opens new trades, and those carry the loss.
- 3m `e2-i7-c2-fvg-ob-2`: shared 7, challenger_only 89 (net R -0.507426509249296), reference_only 198 (net R -7.250514404986173).
- 3m `e2-i6-comparator-1`: shared 40, challenger_only 0, reference_only 165; shared net R -0.6942798443636233. This is the 40-trade set the e2-i6 report expected.
- 3m `e2-i7-c1-patterns-2` and `e2-i6-comparator-3`: both shared 18, challenger_only 0, shared net R -8.25369109210762.
- 3m `e2-i7-s2-levels-1`: shared 2, challenger_only 2884 (net R -909.732357007749).
- 15m `e2-i7-c2-fvg-ob-1`: shared 0, challenger_only 184 (net R -6.501640724423946), reference_only 186 (net R -24.011994121631695).
- 15m `e2-i7-c1-patterns-1`: shared 6, challenger_only 145 (net R -39.14809582932858), reference_only 180 (net R -19.168836284309894).
- No merged recipe was produced on any TF (`merged: null`).

Falsifier read-outs (search split, `python -m u2algo losses <run>` and the run funnels):
- **H-e2-i7-3m-2, old base, 3m:** `never_worked` losers 90, loss_share 0.43478260869565216, which is below 0.5151515151515151, so that arm is cleared. Search net avg R -0.17997505862104732 is below the -0.0355 + 0.05 line, so the net-R arm is hit. All 207 losers are SL exits (net_total_r -231.47536053721103). Funnel FILLED 580, RISK_LT_MIN 1077.
- **H-e2-i7-3m-2, new base, 3m:** n 96, avg_net_r -0.0066785247295264825, `never_worked` losers 23, loss_share 0.4791666666666667. The net-R arm is hit.
- **H-e2-i7-3m-2 on 15m:** the old-base run has n 184, avg_net_r -0.03533500393708666, `never_worked` loss_share 0.5056179775280899, median bars held winners 23 vs losers 3. The new-base run has n 39, avg_net_r 0.052655160069201075, `never_worked` loss_share 0.6.
- **H-e2-i7-15m-3, old base, 15m:** two arms are hit. `never_worked` losers 43, loss_share 0.3944954128440367, not below 0.32575757575757575. Search net avg R -0.2728782810122362 is <= -0.07909674258941772. Funnel ARMED 404, FILLED 246, TAKEN 706, CHOCH_TIMEOUT 190.
- **H-e2-i7-15m-3, new base:** the n arm is hit on every TF (search n 18 / 10 / 4). Search and validation numbers are identical to the base `e2-i6-comparator-3` on all three TFs. On 15m the funnel moved CHOCH_TIMEOUT 415 -> 143 and TAKEN 454 -> 598, ARMED 15 -> 22, and FILLED stayed 4. The longer window turned timeouts into TAKEN, not into fills.
- **H-e2-i7-15m-1, old base, 15m:** n 1325, search net avg R -0.22056820147371184, which is <= -0.07909674258941772, so the net-R arm is hit. SL n 943, net_total_r -1183.8481782141369; avg_cost_r 0.20410380868146835; `same_day_multi_symbol_losers` loss_share 0.6240913811007269. The share of losers with TP1 >= 2R is not printed by `losses` and was not read out.
- **H-e2-i7-15m-1, new base:** 15m n 42, avg_net_r 0.03987567046736826; 5m n 105, avg_net_r -0.023139114166653797; 3m n 188, net avg R -0.2509914528053439.

## Decision

No run was audited, so no `python -m u2algo gate --auditor ...` call is quoted. The decisions are the numeric gate's (`u2algo.research.gate.decide`, auditor at its default OK), reasons quoted verbatim. No run has `promote: true`, so `finish-iteration` leaves every champion unchanged.

**3m — champion stays `recipes/gen/e1-i6-s3-regime-2.yaml` (de3f5dd33897).**
- e2-i7-c2-fvg-ob-1: "search net avg R -0.1800 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.2100 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3125 <= 0"
- e2-i7-c2-fvg-ob-2: "search net avg R -0.0067 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0354 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2310 <= 0"
- e2-i7-c1-patterns-1: "search net avg R -0.3131 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0323 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4850 <= 0"
- e2-i7-c1-patterns-2: "search n 18 < 30"; "validation n 3 < 15"; "search net avg R -0.4585 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.5728 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8668 <= 0"
- e2-i7-s2-levels-1: "search net avg R -0.3160 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3854 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4552 <= 0"
- e2-i7-s2-levels-2: "search net avg R -0.2510 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1432 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4019 <= 0"
- e2-i6-comparator-1: "validation n 9 < 15"; "search net avg R -0.0174 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3280 <= 0"
- e2-i6-comparator-3: "search n 18 < 30"; "validation n 3 < 15"; "search net avg R -0.4585 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.5728 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8668 <= 0"

**5m — champion stays `recipes/gen/e1-i2-e1-sizing-2.yaml` (39b39faeef6a).**
- e2-i7-c2-fvg-ob-1: "search net avg R -0.1420 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.2243 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3306 <= 0"
- e2-i7-c2-fvg-ob-2: "search net avg R -0.0092 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.2258 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3712 <= 0"
- e2-i7-c1-patterns-1: "search net avg R -0.3058 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.3719 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5210 <= 0"
- e2-i7-c1-patterns-2: "search n 10 < 30"; "validation n 3 < 15"; "search net avg R -0.1701 < champion -0.0198 + 0.05 margin"; "validation net avg R -1.0765 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7519 <= 0"
- e2-i7-s2-levels-1: "search net avg R -0.2614 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.3576 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4406 <= 0"
- e2-i7-s2-levels-2: "search net avg R -0.0231 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0020 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2515 <= 0"
- e2-i6-comparator-1: "search n 27 < 30"; "validation n 6 < 15"; "search net avg R -0.0388 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0362 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4208 <= 0"
- e2-i6-comparator-3: "search n 10 < 30"; "validation n 3 < 15"; "search net avg R -0.1701 < champion -0.0198 + 0.05 margin"; "validation net avg R -1.0765 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7519 <= 0"

**15m — champion stays `recipes/wick_4h.yaml` (2f7ff8bf04e4).**
- e2-i7-c2-fvg-ob-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1576 <= 0"
- e2-i7-c2-fvg-ob-2: "validation n 12 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2407 <= 0"
- e2-i7-c1-patterns-1: "search net avg R -0.2729 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4307 <= 0"
- e2-i7-c1-patterns-2: "search n 4 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8690 <= 0"
- e2-i7-s2-levels-1: "search net avg R -0.2206 < champion -0.1291 + 0.05 margin"; "validation net avg R -0.2727 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3199 <= 0"
- e2-i7-s2-levels-2: "validation n 6 < 15"; "validation net avg R -0.3179 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1579 <= 0"
- e2-i6-comparator-1: "search n 12 < 30"; "validation n 1 < 15"; "validation net avg R -1.0910 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3984 <= 0"
- e2-i6-comparator-3: "search n 4 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8690 <= 0"

**3m-kronos / 5m-kronos / 15m-kronos:** no champion at the start and no run with `uses_kronos: true` this iteration; unchanged.

Every one of the 24 runs fails the bootstrap criterion. One run, `e2-i7-c2-fvg-ob-1` on 15m, fails on that criterion alone.

## Next

- **The choch_ob zone swap is closed on the 3m and 5m champion bases.** It lowered the `never_worked` share on 3m (0.5151515151515151 -> 0.43478260869565216) but added 357 challenger-only trades with net R -65.1422504383384, and search net avg R fell to -0.17997505862104732. The ledger's earlier e1-i10 trial of the same swap points the same way. Do not re-test it on those bases without new loss evidence.
- **The pin/CHoCH + choch_ob recipe on 15m is the nearest miss.** `e2-i7-c2-fvg-ob-1` 15m (n 184, avg_net_r -0.03533500393708666) fails only the bootstrap criterion. Its losses are concentrated in `by_dir` long (n 95, avg_net_r -0.12894939713195336) against short (n 89, avg_net_r 0.06459047194507442), and in `never_worked` (45 losers, loss_share 0.5056179775280899, median bars held losers 3). A 15m loss-analyst hypothesis on direction or bias for this recipe is the candidate with the largest loss share for e2-i8, subject to the ledger check for bias filters already tested on this lineage.
- **The CHoCH gate on the 4h wick setup is falsified on its own terms.** The `never_worked` loser count stayed at 43 while winners dropped, and 26 losers now reach 1R before losing (`reached_1r_then_lost` loss_share 0.23853211009174313). Only the 00-08 UTC bucket is positive (n 45, avg_net_r 0.15930227244253364) against 08-16 (n 60, avg_net_r -0.5220773696204914). Widening `window_h` to 12 on the merged lineage added no fills. Do not re-test CHoCH arming on `wick_4h`.
- **The new `prior_day_deviation` part loses broadly in its unfiltered form.** On 15m, `e2-i7-s2-levels-1` has avg_cost_r 0.20410380868146835; risk_pct < 0.25 has n 99 with avg_net_r -1.0319847988959592 and 0.25-0.5 has n 209 with avg_net_r -0.4457843526434533; `same_day_multi_symbol_losers` loss_share is 0.6240913811007269; 16-24 UTC is the least negative bucket (n 338, avg_net_r -0.030223893079604526). A follow-up needs a 15m loss-analyst hypothesis on `filters.min_risk_pct` (execution agent), not a re-run of the bare trigger.
- **The filtered deviation variant shows a long/short split.** `e2-i7-s2-levels-2` has long n 44, avg_net_r 0.15771845996832512 vs short n 61, avg_net_r -0.15359375780499923 on 5m, and long n 18, avg_net_r 0.2893188772648382 vs short n 24, avg_net_r -0.1472067346307342 on 15m. Its 15m validation n is 6, so any follow-up must widen the funnel first: on 15m CHOCH_TIMEOUT is 3805 and OFF_SESSION 129 against FILLED 53.
- **Sample size still binds the merged lineage.** `e2-i6-comparator-1` has search n 40 / 27 / 12 and `e2-i6-comparator-3` has 18 / 10 / 4; neither clears the n thresholds on 15m. With no merge this iteration, the `new` base for e2-i8 remains an e2-i6 merge; of the two only `e2-i6-comparator-1` has search n >= 30 on any TF (3m, n 40).