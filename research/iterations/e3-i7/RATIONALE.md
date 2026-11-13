## Hypotheses

Three challengers written for this iteration (the `meta` of `recipes/gen/e3-i7-*.yaml`) plus the merge carried over from iteration 6. The 3m picks follow the iteration-6 finding that 3m needed a different setup family, not another filter on the pin_sweep / pre_choch_fvg line.

| Hypothesis | Recipe | Agent | Base | Change | Loss evidence quoted in the recipe header |
|---|---|---|---|---|---|
| H-e3-i7-3m-1 | `e3-i7-c3-po3-1` (hash ae9bd3ae4723) | c3-po3 | 3m champion `e1-i6-s3-regime-2` | `trigger.kind` pin_sweep -> asian_range_sweep (Asian range [0, 8) UTC swept by a 1h bar in [8, 13) UTC that closes back inside); the pin-only trigger keys go to null; rest of the champion package kept | champion `by_hour_utc` 08-16: n 104, losers 53, loss_share 0.5353535353535354, avg_net_r -0.09903817473108632 |
| H-e3-i7-3m-2 | `e3-i7-s1-structure-1` (hash 6632a5990d22) | s1-structure | 3m champion `e1-i6-s3-regime-2` | trend continuation: `trigger.kind` pin_sweep -> bos_displacement, `structure.kind` choch -> none, `entry.zone` pre_choch_fvg -> break_window_ob_bb; sl / tp / filters / lifecycle kept | champion never_worked losers 51 of 99, loss_share 0.5151515151515151 |
| H-e3-i7-15m-1 | `e3-i7-s2-levels-1` (hash 11b6d93b56fc) | s2-levels | 15m champion `e2-i8-e3-guardian-2` | one field: `tp.pick` first_meeting_rr -> nearest_strict (the nearest opposite OB / BB / FVG must clear min_rr 1.5, else RR_LT_MIN) | 33 of 65 champion losers with 0.3 <= mfe_r < 1.0, loss_share 0.5076923076923077 |
| H-e3-i6-merge-15m | `e3-i6-comparator-3` (hash 3f14e2a7ff44) | comparator | `e3-i6-s3-regime-1` | merge of iteration 6: `e3-i6-s3-regime-1` + `lifecycle.be_at_r` 0.5 | carried merge, no new loss evidence |

Each kill criterion was written into the recipe before the run: both 3m challengers "search net avg R <= 0.01452749680748329 or search n < 30"; the 15m challenger "search net avg R < 0.18185885173172464 + 0.05 margin or search n < 30". All three old bases equal the champion; no challenger was written on the merged `new` base, which iteration 6 flagged as too thin.

## Results

Rows copied from the numeric gate / comparator output. All runs: costs `fills`, fill_rule `through`, uses_kronos false. Auditor column `-` = not audited: the overfit-auditor verdict list of this iteration is empty because no run passed the numeric gate.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e3-i7-c3-po3-1 | 3m | 649 | -0.0984 | 204 | -0.0646 | - | no |
| e3-i7-c3-po3-1 | 5m | 406 | -0.1136 | 151 | +0.0246 | - | no |
| e3-i7-c3-po3-1 | 15m | 100 | -0.0024 | 41 | +0.1520 | - | no |
| e3-i7-s1-structure-1 | 3m | 563 | -0.1227 | 240 | -0.0025 | - | no |
| e3-i7-s1-structure-1 | 5m | 532 | -0.1498 | 214 | -0.0165 | - | no |
| e3-i7-s1-structure-1 | 15m | 440 | -0.2016 | 199 | +0.0847 | - | no |
| e3-i7-s2-levels-1 | 3m | 7 | +0.2196 | 1 | -1.0439 | - | no |
| e3-i7-s2-levels-1 | 5m | 9 | +0.6301 | 1 | -1.0400 | - | no |
| e3-i7-s2-levels-1 | 15m | 14 | +0.7630 | 3 | +0.0461 | - | no |
| e3-i6-comparator-3 | 3m | 161 | -0.1164 | 55 | +0.0367 | - | no |
| e3-i6-comparator-3 | 5m | 83 | -0.0103 | 42 | +0.1385 | - | no |
| e3-i6-comparator-3 | 15m | 11 | -0.0505 | 4 | +0.4915 | - | no |

Champions for reference (search net avg R as quoted in the gate reasons): 3m -0.0355, 5m +0.4629, 15m +0.1819.

Comparator overlap against the TF champion (search split):

- **3m, `e3-i7-c3-po3-1`**: shared 15, challenger_only 634 (net R -53.4367), reference_only 190 (net R 3.1639). The Asian-range trigger trades an almost disjoint population and that population loses.
- **3m, `e3-i7-s1-structure-1`**: shared 0, challenger_only 563 (net R -69.058).
- **5m, `e3-i6-comparator-3`** (single diff field `lifecycle.be_at_r` null -> 0.5 against the 5m champion): shared 82, challenger_only 1, reference_only 0; net R on the shared trades -6.3797044300003956, against the champion's net_total_r 37.95902325283832 on the same 82 trades.
- **15m, `e3-i7-s2-levels-1`** (single diff field `tp.pick`): shared 12, challenger_only 2, reference_only 119; the 119 champion trades it drops carry net R 15.302283833790437.
- The comparator produced no merge on any TF (`merged: null`).

## Decision

The gate (`u2algo.research.gate.decide`) promotes nothing. No run reached the overfit-auditor, so there is no `python -m u2algo gate --challenger ... --auditor ...` call to quote; every run is decided by its numeric gate reasons, quoted below. The three champions stay; the kronos tracks stay without a champion (no Kronos recipe ran).

**3m: champion stays `e1-i6-s3-regime-2` (hash de3f5dd33897).**
- `e3-i7-c3-po3-1`: "search net avg R -0.0984 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0646 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2024 <= 0". Kill criterion met; H-e3-i7-3m-1 is falsified.
- `e3-i7-s1-structure-1`: "search net avg R -0.1227 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0025 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2427 <= 0". Kill criterion met; H-e3-i7-3m-2 is falsified.
- `e3-i7-s2-levels-1`: "search n 7 < 30"; "validation n 1 < 15"; "validation net avg R -1.0439 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5389 <= 0".
- `e3-i6-comparator-3`: "search net avg R -0.1164 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0367 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2370 <= 0".

**5m: champion stays `e3-i6-s3-regime-1` (hash 9fcd6e5f4fe2).**
- `e3-i7-c3-po3-1`: "search net avg R -0.1136 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.0246 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0524 <= 0".
- `e3-i7-s1-structure-1`: "search net avg R -0.1498 < champion +0.4629 + 0.05 margin"; "validation net avg R -0.0165 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0959 <= 0".
- `e3-i7-s2-levels-1`: "search n 9 < 30"; "validation n 1 < 15"; "validation net avg R -1.0400 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.7916 <= 0".
- `e3-i6-comparator-3`: "search net avg R -0.0103 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.1385 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8695 <= 0".

**15m: champion stays `e2-i8-e3-guardian-2` (hash 11d3c1a03c8b).**
- `e3-i7-s2-levels-1`: "search n 14 < 30"; "validation n 3 < 15"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0758 <= 0". The search net avg R of +0.7630 rests on 14 trades and does not count; the recipe's own "search n < 30" kill criterion is met, so H-e3-i7-15m-1 is falsified as written.
- `e3-i7-c3-po3-1`: "search net avg R -0.0024 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.4785 <= 0".
- `e3-i7-s1-structure-1`: "search net avg R -0.2016 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5626 <= 0".
- `e3-i6-comparator-3`: "search n 11 < 30"; "validation n 4 < 15"; "search net avg R -0.0505 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8387 <= 0".

**3m-kronos, 5m-kronos, 15m-kronos:** no run, no champion.

## Next

Evidence from `.venv/Scripts/python -m u2algo losses` on the runs of this iteration and on the champions (search split only).

1. **Two new 3m families are now recorded as tested and not promoted on the 3m champion package.** Both trade far more often than the champion (649 and 563 search trades against 205) and lose more per trade. The loser profile did not change with the family: never_worked is 149 of 329 losers (loss_share 0.45288753799392095) for `e3-i7-c3-po3-1` and 132 of 285 (loss_share 0.4631578947368421) for `e3-i7-s1-structure-1`, against the champion's 51 of 99 (loss_share 0.5151515151515151); reached_1r_then_lost is 0 on both. The exit mix is the same as the champion's (BE avg_net_r about 0.42 to 0.44, SL avg_net_r -1.1114800365295936 and -1.0845643510567455), so the shared sl ext 0.20 % / tp1_at_r 1.0 / nearest_strict 1.8 package, not the trigger, is the common factor across three different triggers. That package (stop distance and the 1R half-close) is the untested side on 3m; it is an e1 / e2 question, subject to the ledger check for changes already unpromoted on this base.
2. **Po3 direction split (3m).** `e3-i7-c3-po3-1` longs: n 346, avg_net_r -0.17865277175651462, net_total_r -61.813859027754056; shorts: n 303, avg_net_r -0.006793951863081219. On 15m the split reverses (long n 50 avg_net_r 0.16269483904918458, short n 50 avg_net_r -0.16749025752983038), so the split is not stable across TFs and is not a basis for a direction filter. The 15m Po3 run is the nearest to break-even of the new families (search net avg R -0.0023977092403229035, n 100) but is 0.18 R below the 15m champion.
3. **Trend continuation is worst where the trade count is highest.** `e3-i7-s1-structure-1` 15m: n 440, never_worked 128 of 236 losers (loss_share 0.5423728813559322), 16-24 avg_net_r -0.49050239731004147 (n 43). Its funnel shows NO_TARGET 968 and RR_LT_MIN 1273 of SEEN 5524 on 15m, and it still fills 792; with ledger line 271 (same trigger + zone on the wick_4h package, 3m search net avg R -0.08599100184736538) the bos_displacement / break_window_ob_bb family is now negative on two different packages.
4. **15m: `tp.pick` nearest_strict is too strict to measure.** Funnel of `e3-i7-s2-levels-1` 15m: RR_LT_MIN 777 and MISSED 137 of SEEN 3190, FILLED 18, search n 14. The 12 shared trades carry net R 8.52122574306549, but 119 champion trades (net R 15.302283833790437) are removed. The "wrong magnet" idea cannot be judged at this trade count; a version that keeps the sample (for example the same pick with a lower min_rr) would be a new hypothesis and needs its own loss evidence from the loss-analyst. Remaining champion losers: SL 53 (loss_share 0.8153846153846154), never_worked 23 (loss_share 0.35384615384615387), MAX_HOLD losers 12 (loss_share 0.18461538461538463); longs hold 46 of 65 losers (loss_share 0.7076923076923077, avg_net_r 0.09138528529100519 against shorts 0.3670140574708714).
5. **5m: `be_at_r 0.5` is refuted on the 5m champion.** `e3-i6-comparator-3` on 5m differs from the champion in that one field and shares all 82 champion trades: 49 exits become BE with avg_net_r -0.03487290425924922 (47 of them losers), TP2 falls to 5 against the champion's 11 and MAX_HOLD to 3 against 10, and the search net avg R goes from 0.4629149177175405 to -0.010305697815648785. The champion's reached_1r_then_lost group (21 losers, loss_share 0.38181818181818183) therefore cannot be addressed by an early break-even; its winners need the room (median bars held 188 for winners, 26 for losers). With be_at_r also unpromoted on 15m (iteration 6), early break-even is exhausted on both the pin_sweep and the htf_wick lines.
6. **Merge base.** `e3-i6-comparator-3` fails the numeric gate on all three TFs and the comparator produced no new merge this iteration, so there is no usable `new` base for iteration 8; the TF champions remain the only bases with sufficient search n.
7. **Epoch state.** Iteration 7 promoted nothing; 3m has had no promotion since e1-i6 and its champion is still negative on search (-0.03547250319251671). Whether the epoch continues or goes to the §2.6 / §2.7 step is the controller's call.