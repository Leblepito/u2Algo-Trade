## Hypotheses

Both hypotheses test the same new family (controller direction e2-i5 (b), displacement continuation; e2-brainstorm family 3) through one new part, `trigger.kind: bos_displacement` (a closed 1h candle that closes beyond the last unbroken 1h swing with body > 1.5 x SMA(high - low, 14)). Each was applied to an old base (the TF champion) and the new base (latest merge `e2-i3-comparator-2`), and every recipe was run on 3m, 5m and 15m.

| Hypothesis | Agent | Recipe | Base | Change |
|---|---|---|---|---|
| H-e2-i5-5m-1 | c1-patterns | `recipes/gen/e2-i5-c1-patterns-1.yaml` | e1-i2-e1-sizing-2 (5m champion) | trigger pin_sweep -> bos_displacement (1h); pin-only keys -> null; everything else unchanged |
| H-e2-i5-5m-1 | c1-patterns | `recipes/gen/e2-i5-c1-patterns-2.yaml` | e2-i3-comparator-2 (merge) | same trigger swap; fvg_body_min 0.6, session_utc {0, 17}, tp1_at_r 1.0, be_at_r 2.0 kept |
| H-e2-i5-15m-2 | s1-structure | `recipes/gen/e2-i5-s1-structure-1.yaml` | wick_4h (15m champion) | trigger htf_wick 4h -> bos_displacement 1h; wick-only keys -> null; break_window_ob_bb, bias_1d {len: 25} kept |
| H-e2-i5-15m-2 | s1-structure | `recipes/gen/e2-i5-s1-structure-2.yaml` | e2-i3-comparator-2 (merge) | trigger pin_sweep -> bos_displacement; bias_1d {len: 25} added |

Loss evidence cited in the recipes (search split, `python -m u2algo losses`):
- H-e2-i5-5m-1: 5m champion never_worked losers 91 of 232, loss_share 0.3922413793103448, all 91 exit SL, median bars_held 12. Falsifier: search n < 30 on any TF, never_worked.loss_share not below 0.3922, or search net avg R <= -0.0198 + 0.05. Kill: 5m funnel ARMED < 200.
- H-e2-i5-15m-2: 15m champion by_dir.long losers 89, loss_share 0.6742424242424242, net_total_r -27.571260580411966; by_dir.short net_total_r 3.5592664587802716. Falsifier: search n < 30, long-side net_total <= 0, or search net avg R <= -0.1291 + 0.05. Kill: 15m funnel ARMED < 200.

## Results

Rows copied from the comparator / numeric gate output. No overfit-auditor verdict was issued this iteration (verdict list empty: no run passed the numeric gate, so none was audited); the auditor column is its default.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e2-i5-s1-structure-1 | 3m | 159 | -0.08599100184736538 | 57 | 0.031691412771187914 | not audited (default OK) | false |
| e2-i5-s1-structure-1 | 5m | 271 | -0.06612655594179788 | 107 | -0.12678328544892692 | not audited (default OK) | false |
| e2-i5-s1-structure-1 | 15m | 461 | -0.1411620574098697 | 169 | -0.19348445199321893 | not audited (default OK) | false |
| e2-i5-s1-structure-2 | 3m | 39 | -0.011268620135277633 | 19 | -0.29982728482111276 | not audited (default OK) | false |
| e2-i5-s1-structure-2 | 5m | 14 | 0.10617619295643124 | 10 | -0.47167040317794384 | not audited (default OK) | false |
| e2-i5-s1-structure-2 | 15m | 2 | -0.28177207171223473 | 3 | 0.0722070505291497 | not audited (default OK) | false |
| e2-i5-c1-patterns-1 | 3m | 155 | -0.027707863834252007 | 72 | -0.3205415557525095 | not audited (default OK) | false |
| e2-i5-c1-patterns-1 | 5m | 45 | -0.2890548543778234 | 30 | -0.30998268281916014 | not audited (default OK) | false |
| e2-i5-c1-patterns-1 | 15m | 18 | -0.4481779627881665 | 11 | 0.34652472054580014 | not audited (default OK) | false |
| e2-i5-c1-patterns-2 | 3m | 90 | -0.04617970681249765 | 38 | -0.21614099351085905 | not audited (default OK) | false |
| e2-i5-c1-patterns-2 | 5m | 29 | 0.022162046387284043 | 16 | -0.5410157605797656 | not audited (default OK) | false |
| e2-i5-c1-patterns-2 | 15m | 9 | -0.14955009302374622 | 9 | 0.046450848798040636 | not audited (default OK) | false |

Trade overlap with the champions (comparator): shared 0 on 3m for all four recipes; shared 1 on 5m for s1-structure-2, c1-patterns-1 and c1-patterns-2 (0 for s1-structure-1); shared 3 on 15m for s1-structure-1 (0 for the others). The family trades a different set of setups than the champions. The comparator produced no merge (`merged: null` on 3m, 5m and 15m).

Funnel (run JSON `funnel`; the trigger is identical in all 12 runs: NO_BOS 341381, NO_DISPLACEMENT 12845, SEEN 5524):

| Recipe | TF | ARMED | FILLED | Main post-trigger drops |
|---|---|---|---|---|
| e2-i5-c1-patterns-1 | 5m | 105 | 94 | CHOCH_TIMEOUT 3466, NO_FVG 698, RR_LT_MIN 227, NO_TARGET 185 |
| e2-i5-c1-patterns-2 | 5m | 96 | 50 | CHOCH_TIMEOUT 3466, NO_FVG 698, RR_LT_MIN 213, NO_TARGET 159 |
| e2-i5-c1-patterns-1 | 3m | 329 | 291 | CHOCH_TIMEOUT 1765, NO_FVG 1493, RR_LT_MIN 639, NO_TARGET 544 |
| e2-i5-s1-structure-1 | 15m | 1444 | 781 | COUNTER_BIAS 2678, RR_LT_MIN 1144, MISSED 643 |
| e2-i5-s1-structure-2 | 15m | 16 | 6 | COUNTER_BIAS 2678, CHOCH_TIMEOUT 2096 |

Falsifier / kill checks against the recipes' own statements (`python -m u2algo losses`, search split):
- H-e2-i5-5m-1 (c1-patterns): kill condition met. 5m funnel ARMED 105 (c1-patterns-1) and 96 (c1-patterns-2), both < 200. In addition c1-patterns-1 5m search net avg R -0.2890548543778234 is below the falsifier bound, and search n < 30 occurs on 15m (18 and 9) and on 5m for c1-patterns-2 (29). never_worked on c1-patterns-1 5m: losers 11, loss_share 0.34375 (below 0.3922, but on n 45 with net_total_r -13.007468447002053).
- H-e2-i5-15m-2 (s1-structure): s1-structure-1 15m is not killed by the funnel (ARMED 1444) but is falsified: by_dir.long n 306, losers 207, net_total_r -59.950112852047944 (long-side net_total <= 0), and search net avg R -0.1411620574098697 is below the champion's. by_dir.short n 155, net_total_r -5.125595613901984. never_worked losers 111 (loss_share 0.3675496688741722), reached_1r_then_lost losers 71 (loss_share 0.23509933774834438); by_why.SL n 284, net_total_r -312.2264887061359. s1-structure-2 15m: kill condition met (ARMED 16 < 200), search n 2.

## Decision

No run was audited (the overfit-auditor verdict list is empty), so there is no `python -m u2algo gate --auditor` call to quote; for every run the numeric gate reasons are quoted below. The gate is code and its outcome stands: **no promotion on any track; all champions are unchanged.**

**3m — champion stays e1-i6-s3-regime-2 (de3f5dd33897).**
- e2-i5-s1-structure-1: "search net avg R -0.0860 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0317 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2766 <= 0".
- e2-i5-s1-structure-2: "search net avg R -0.0113 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.2998 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3204 <= 0".
- e2-i5-c1-patterns-1: "search net avg R -0.0277 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3205 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2471 <= 0".
- e2-i5-c1-patterns-2: "search net avg R -0.0462 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.2161 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2611 <= 0".

**5m — champion stays e1-i2-e1-sizing-2 (39b39faeef6a).**
- e2-i5-s1-structure-1: "search net avg R -0.0661 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1268 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2692 <= 0".
- e2-i5-s1-structure-2: "search n 14 < 30"; "validation n 10 < 15"; "validation net avg R -0.4717 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3271 <= 0".
- e2-i5-c1-patterns-1: "search net avg R -0.2891 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.3100 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6249 <= 0".
- e2-i5-c1-patterns-2: "search n 29 < 30"; "search net avg R +0.0222 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.5410 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3634 <= 0".

**15m — champion stays wick_4h (2f7ff8bf04e4).**
- e2-i5-s1-structure-1: "search net avg R -0.1412 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2551 <= 0".
- e2-i5-s1-structure-2: "search n 2 < 30"; "validation n 3 < 15"; "search net avg R -0.2818 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.0131 <= 0".
- e2-i5-c1-patterns-1: "search n 18 < 30"; "validation n 11 < 15"; "search net avg R -0.4482 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7366 <= 0".
- e2-i5-c1-patterns-2: "search n 9 < 30"; "validation n 9 < 15"; "search net avg R -0.1496 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5619 <= 0".

**3m-kronos, 5m-kronos, 15m-kronos — no champion, no challenger** (every run has `uses_kronos: false`).

Every one of the 12 runs fails the bootstrap criterion, and the two runs with a positive search net avg R (s1-structure-2 5m, c1-patterns-2 5m) fail on sample size (search n 14 and 29) and on validation.

## Next

- **Displacement continuation is not carried forward as tested.** H-e2-i5-5m-1 hit its own kill condition (5m ARMED 105 / 96 < 200) and, per the recipe, the bos_displacement + CHoCH + pre-CHoCH-FVG combination is dropped, not tuned. H-e2-i5-15m-2 on the champion base has ample sample (15m search n 461, ARMED 1444) but is falsified on its stated lever: the long side loses more than on the champion (net_total_r -59.950112852047944 against the champion's -27.571260580411966), and the short side is negative too (-5.125595613901984). These combinations go to the ledger as tested-and-not-promoted on these bases.
- **Where the funnel dies.** On the CHoCH bases the 1h displacement trigger passes 5524 setups but CHOCH_TIMEOUT removes 3466 (5m) and 4275 (15m): after a displacement break the entry TF rarely prints a CHoCH back in the break direction within window_h 4. On the break_window_ob_bb base the trigger fills freely (15m FILLED 781) but 284 of 461 search trades exit SL. The trigger is not the starved step; the retest definition is.
- **Loss picture of the only well-sampled variant** (s1-structure-1 15m, search): never_worked loss_share 0.3675496688741722 and reached_1r_then_lost loss_share 0.23509933774834438 (71 losers). The second group is a trade-management loss (execution group e2), a domain not active this iteration, and is the largest lever that does not need another new part.
- **Suggested direction for e2-i6.** Return to the champion bases rather than the new trigger: hypotheses should come from the loss-analysts of the unchanged 3m / 5m / 15m champions, preferring a domain agent outside s1-structure and c1-patterns (both active in e2-i5) when candidates are within 0.05 loss share. The 15m champion's long-side loss (loss_share 0.6742424242424242) remains unaddressed after two attempts (bias-filter removal in e2-i4, continuation trigger in e2-i5), so a different lever than trigger or bias is needed there.
- **Validation caveat for the planner.** Several small-n runs show positive validation with negative search (c1-patterns-1 15m: validation n 11; s1-structure-2 15m: validation n 3). These are below the gate's sample floors and are not evidence for the family; choices for e2-i6 rest on search-split evidence only.