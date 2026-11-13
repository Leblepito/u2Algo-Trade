## Hypotheses

Three hypotheses, each written by one domain agent on two bases (old = the TF champion it came from, new = the latest merged recipe `e3-i6-comparator-3`, hash 3f14e2a7ff44). All six recipes change one field against their base and were run on 3m, 5m and 15m (18 runs, costs `fills`, fill_rule `through`, no Kronos).

| Hypothesis | Agent | Change (one field) | Recipe (base) |
|---|---|---|---|
| H-e3-i8-5m-1 | e2-trade-mgmt | `lifecycle.max_hold_h` 36 -> 72 | `e3-i8-e2-trade-mgmt-1` (old: 5m champion `e3-i6-s3-regime-1`), `e3-i8-e2-trade-mgmt-2` (new: `e3-i6-comparator-3`) |
| H-e3-i8-15m-2 | c1-patterns | `entry.retest` null -> true (break and retest: a closed rejection bar before the limit may fill) | `e3-i8-c1-patterns-1` (old: 15m champion `e2-i8-e3-guardian-2`), `e3-i8-c1-patterns-2` (new: `e3-i6-comparator-3`) |
| H-e3-i8-3m-2 | e1-sizing | `tp.min_rr` 1.8 -> 2.5 | `e3-i8-e1-sizing-1` (old: 3m champion `e1-i6-s3-regime-2`), `e3-i8-e1-sizing-2` (new: `e3-i6-comparator-3`) |

Loss evidence the recipes cite (search split of the champion runs):
- H-e3-i8-5m-1: 5m champion by_why MAX_HOLD n 10, winners 10, losers 0, net_total_r 35.253340322775045, all shorts closed at bars_held 432 (36 h).
- H-e3-i8-15m-2: 15m champion never_worked 23 of 65 losers (loss_share 0.35384615384615387), 6 of them SL within bars_held <= 4 at mfe_r 0.0.
- H-e3-i8-3m-2: 3m champion target bucket tp2_r [1.8, 2.5): n 36, avg_net_r -0.17940632822238506, the worst bucket.

Merge carried by this iteration: `recipes/gen/e3-i8-comparator-1.yaml` (H-e3-i8-merge-3m, agent comparator, base `e3-i8-c1-patterns-2`, merges `e3-i8-c1-patterns-2` + `tp.min_rr` from `e3-i8-e1-sizing-1`). It has no run in this iteration. The comparator produced no merge on 5m and 15m.

## Results

Rows copied from the numeric gate / comparator output. No run was passed to the overfit-auditor (verdict list is empty), so the auditor column is "not audited" (numeric gate at the auditor default OK).

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e3-i8-e2-trade-mgmt-1 | 3m | 161 | -0.06684308571132866 | 55 | -0.03550573614759415 | not audited | false |
| e3-i8-e2-trade-mgmt-1 | 5m | 82 | 0.44781083421628903 | 42 | 0.18006955787239262 | not audited | false |
| e3-i8-e2-trade-mgmt-1 | 15m | 11 | 0.12724423571959476 | 4 | 1.1367314315445733 | not audited | false |
| e3-i8-e2-trade-mgmt-2 | 3m | 161 | -0.03945767721371262 | 55 | 0.001810591431526412 | not audited | false |
| e3-i8-e2-trade-mgmt-2 | 5m | 83 | 0.04243164163153205 | 42 | 0.1341454293146987 | not audited | false |
| e3-i8-e2-trade-mgmt-2 | 15m | 11 | -0.14926074889135124 | 4 | 0.7736143007692845 | not audited | false |
| e3-i8-c1-patterns-1 | 3m | 33 | -0.20285321901964112 | 9 | -0.4467501151612184 | not audited | false |
| e3-i8-c1-patterns-1 | 5m | 27 | -0.03300814448693669 | 12 | 0.31571837032108735 | not audited | false |
| e3-i8-c1-patterns-1 | 15m | 103 | 0.1978280899189214 | 30 | -0.01250225005683745 | not audited | false |
| e3-i8-c1-patterns-2 | 3m | 109 | 0.12402090817130615 | 35 | 0.16256469968623297 | not audited | false |
| e3-i8-c1-patterns-2 | 5m | 54 | 0.0929087049326216 | 26 | 0.34940899198400033 | not audited | false |
| e3-i8-c1-patterns-2 | 15m | 4 | -0.13060752667258682 | 3 | -0.12186249065125632 | not audited | false |
| e3-i8-e1-sizing-1 | 3m | 169 | -0.004812043422840622 | 49 | 0.09132081138216162 | not audited | false |
| e3-i8-e1-sizing-1 | 5m | 113 | -0.002007963091802604 | 41 | 0.17127727162485293 | not audited | false |
| e3-i8-e1-sizing-1 | 15m | 30 | 0.03535300565026548 | 6 | 1.161885165319486 | not audited | false |
| e3-i8-e1-sizing-2 | 3m | 133 | -0.11139284575692075 | 42 | 0.10750275196664057 | not audited | false |
| e3-i8-e1-sizing-2 | 5m | 66 | -0.0460935424407022 | 34 | 0.07575584162481276 | not audited | false |
| e3-i8-e1-sizing-2 | 15m | 7 | -0.13731714371490986 | 4 | 0.4914676136093371 | not audited | false |

Overlap with the TF champion on search (comparator rows, by symbol and open time), for the runs that test their hypothesis on the champion of that TF or come closest to the gate:
- 5m `e3-i8-e2-trade-mgmt-1` (only diff: max_hold_h 36 -> 72): shared 82, challenger_only 0, reference_only 0; shared net R 36.7204884057357.
- 15m `e3-i8-c1-patterns-1` (only diff: entry.retest): shared 0, challenger_only 103 (net R 20.376293261648904), reference_only 131 (net R 23.823509576855926).
- 3m `e3-i8-e1-sizing-1` (only diff: tp.min_rr): shared 169 (net R -0.8132), challenger_only 0, reference_only 36 (net R -6.4586).
- 3m `e3-i8-c1-patterns-2`: shared 0, challenger_only 109 (net R 13.5183), reference_only 205 (net R -7.2719).

## Decision

The gate (`u2algo.research.gate.decide`) promotes no run on any TF. The champions stay: 3m `e1-i6-s3-regime-2` (de3f5dd33897), 5m `e3-i6-s3-regime-1` (9fcd6e5f4fe2), 15m `e2-i8-e3-guardian-2` (11d3c1a03c8b); the Kronos tracks stay without champion (no Kronos run in this iteration).

No run was audited (the overfit-auditor verdict list is empty), so there is no `python -m u2algo gate --challenger ... --auditor ...` call to quote. The numeric gate reasons per run, quoted:

**3m (champion `e1-i6-s3-regime-2`): no promotion.**
- `e3-i8-e2-trade-mgmt-1`: "search net avg R -0.0668 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0355 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3363 <= 0".
- `e3-i8-e2-trade-mgmt-2`: "search net avg R -0.0395 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0018 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1976 <= 0".
- `e3-i8-c1-patterns-1`: "validation n 9 < 15"; "search net avg R -0.2029 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.4468 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5247 <= 0".
- `e3-i8-c1-patterns-2`: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0997 <= 0" (the only failed criterion).
- `e3-i8-e1-sizing-1`: "search net avg R -0.0048 < champion -0.0355 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0302 <= 0".
- `e3-i8-e1-sizing-2`: "search net avg R -0.1114 < champion -0.0355 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2426 <= 0".

**5m (champion `e3-i6-s3-regime-1`): no promotion.**
- `e3-i8-e2-trade-mgmt-1`: "search net avg R +0.4478 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.1801 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1798 <= 0".
- `e3-i8-e2-trade-mgmt-2`: "search net avg R +0.0424 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.1341 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8268 <= 0".
- `e3-i8-c1-patterns-1`: "search n 27 < 30"; "validation n 12 < 15"; "search net avg R -0.0330 < champion +0.4629 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.1702 <= 0".
- `e3-i8-c1-patterns-2`: "search net avg R +0.0929 < champion +0.4629 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8129 <= 0".
- `e3-i8-e1-sizing-1`: "search net avg R -0.0020 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.1713 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8949 <= 0".
- `e3-i8-e1-sizing-2`: "search net avg R -0.0461 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.0758 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.9118 <= 0".

**15m (champion `e2-i8-e3-guardian-2`): no promotion.**
- `e3-i8-e2-trade-mgmt-1`: "search n 11 < 30"; "validation n 4 < 15"; "search net avg R +0.1272 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8751 <= 0".
- `e3-i8-e2-trade-mgmt-2`: "search n 11 < 30"; "validation n 4 < 15"; "search net avg R -0.1493 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8452 <= 0".
- `e3-i8-c1-patterns-1`: "search net avg R +0.1978 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0832 <= 0".
- `e3-i8-c1-patterns-2`: "search n 4 < 30"; "validation n 3 < 15"; "search net avg R -0.1306 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1219 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5026 <= 0".
- `e3-i8-e1-sizing-1`: "validation n 6 < 15"; "search net avg R +0.0354 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5451 <= 0".
- `e3-i8-e1-sizing-2`: "search n 7 < 30"; "validation n 4 < 15"; "search net avg R -0.1373 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0863 <= 0".

Per hypothesis, on the base it was argued for:
- H-e3-i8-5m-1 (max_hold_h 72) is not promoted on the 5m champion: same 82 trades, search net avg R 0.44781083421628903 against the champion's 0.4629149177175405.
- H-e3-i8-15m-2 (entry.retest) is not promoted on the 15m champion: search net avg R 0.1978280899189214 is above the champion's +0.1819 but inside the 0.05 margin, and the paired bootstrap quantile is -0.0832.
- H-e3-i8-3m-2 (tp.min_rr 2.5) is not promoted on the 3m champion: search net avg R -0.004812043422840622 is above the champion's -0.0355 but inside the 0.05 margin, and the paired bootstrap quantile is -0.0302.

## Next

Evidence from `.venv/Scripts/python -m u2algo losses` on the runs of this iteration (search split only) and from their funnels.

1. **5m: a longer hold does not add to the champion.** `e3-i8-e2-trade-mgmt-1` 5m keeps all 82 champion trades. by_why: MAX_HOLD n 4 (avg_net_r 4.869066970153677, net_total_r 19.476267880614706) against the champion's MAX_HOLD n 10 cited in the recipe; TP2 n 14 (net_total_r 64.124068429546); SL n 57, all losers (net_total_r -63.89823248141563), against the champion's 55 losers. Some of the former MAX_HOLD winners reach TP2, others return to the stop, and the net is below the champion. `max_hold_h` 72 is now recorded as tested and not promoted on the 5m champion. Its loss profile is unchanged in kind: reached_1r_then_lost 23 of 57 losers (loss_share 0.40350877192982454), never_worked 19 (loss_share 0.3333333333333333); by_hour_utc 08-16 n 37 avg_net_r 0.02178116022747235 against 00-08 n 27 avg_net_r 1.2282792783117438. Early break-even (iteration 7) and a longer hold (this iteration) are both unpromoted, so the reached-1R losers of the 5m champion remain unaddressed by the lifecycle fields tested so far.
2. **15m: entry.retest is the nearest miss on the champion line.** `e3-i8-c1-patterns-1` 15m: search n 103, winners 53, losers 50, never_worked 15 (loss_share 0.3) against the champion's 23 of 65 (loss_share 0.35384615384615387); funnel ARMED 554, FILLED 200, MISSED 238, EXPIRED 60, ZONE_BROKEN 56 (champion funnel cited in the recipe: ARMED 554, FILLED 274, MISSED 232, EXPIRED 48). It shares 0 trades with the champion by (symbol, open_t) because the confirmation moves every fill, so the paired comparison is between two disjoint trade sets (challenger_only net R 20.376293261648904 against reference_only 23.823509576855926): per-trade R rises, total R does not. Remaining losers: SL 41 (loss_share 0.82), MAX_HOLD losers 9 (loss_share 0.18), longs 35 of 50 losers (loss_share 0.7); by_hour_utc 00-08 n 31 avg_net_r -0.02214817409181139 against 16-24 n 41 avg_net_r 0.3024864142711222. The 00-08 bucket is the one group with negative net R; it is a loss-analyst question for iteration 9, not yet a hypothesis.
3. **3m: retest on the pin_sweep line fails one criterion only.** `e3-i8-c1-patterns-2` 3m (search n 109, net avg R 0.12402090817130615, validation n 35, net avg R 0.16256469968623297) passes the n, margin and validation criteria and fails only the paired bootstrap (-0.0997). Its profile is thin: winners 19 of 109; by_why MAX_HOLD n 6 net_total_r 23.677773113015363, TP1 n 6 net_total_r 17.780104324357463, TP2 n 3 net_total_r 13.794111117500865 against SL n 38 net_total_r -42.70125832650935 and BE n 56 avg_net_r 0.017277656469786174 (52 of the 56 are losers, loss_share 0.5777777777777777); reached_1r_then_lost 27 (loss_share 0.3). The positive search result rests on 15 large winners, which is what the bootstrap criterion reports. The same recipe without entry.retest and with tp.min_rr 2.5 (`e3-i8-e1-sizing-2`) ran -0.11139284575692075 on 3m (n 133).
4. **3m: min_rr 2.5 on the champion removes the bad bucket but not enough.** `e3-i8-e1-sizing-1` 3m keeps 169 of the champion's 205 trades (reference_only 36, net R -6.4586) and adds none; search net avg R -0.004812043422840622 is still negative. Losers are SL only (79, avg_net_r -1.0970896310466112); never_worked 45 (loss_share 0.569620253164557), reached_1r_then_lost 1; shorts n 77 avg_net_r -0.10880261624392192 against longs n 92 avg_net_r 0.08222354469915132; funnel RR_LT_MIN 458. The never-worked share is the open problem of the 3m champion package and min_rr does not touch it.
5. **Merge base for iteration 9.** `recipes/gen/e3-i8-comparator-1.yaml` (3m: `e3-i8-c1-patterns-2` + tp.min_rr 2.5) is the latest merged recipe and has no run yet; its own header notes the risk that min_rr 2.5 was measured where tp1_at_r 1.0 makes the pick the runner target, while its base has tp1_at_r null. There is no new merge on 5m and 15m, and `e3-i6-comparator-3` again fails the numeric gate as a base on every TF (15m search n 4 to 11 across its four challengers), so on 15m only the champion line has sufficient search n.
6. **Tested and not promoted after this iteration** (for the ledger check of the next plan): `lifecycle.max_hold_h` 72 on `e3-i6-s3-regime-1` and on `e3-i6-comparator-3`; `entry.retest` on `e2-i8-e3-guardian-2` and on `e3-i6-comparator-3`; `tp.min_rr` 2.5 on `e1-i6-s3-regime-2` and on `e3-i6-comparator-3`.
7. **Epoch state.** Iteration 8 promoted nothing on any TF; 3m has had no promotion since e1-i6 and its champion is still negative on search. Whether the epoch continues or goes to the spec §2.6 / §2.7 step is the controller's call.