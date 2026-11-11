## Hypotheses

Three hypotheses, five challengers, plus the first run of the e2-i8 merge. `meta` copied from `recipes/gen/e2-i9-*.yaml`; each recipe was run on 3m, 5m and 15m.

| Recipe | Hypothesis | Agent | Base | Change |
|---|---|---|---|---|
| e2-i9-s1-structure-1 | H-e2-i9-3m-1 | s1-structure | e1-i6-s3-regime-2 (3m champion, old base only) | `structure.window_h: 4.0 -> 2.0`. No new-base file: e2-i8-comparator-3 has `structure.kind` none, so the field does not exist there. |
| e2-i9-s2-levels-1 | H-e2-i9-5m-1 | s2-levels | e1-i2-e1-sizing-2 (5m champion, old base) | `tp.max_rr: null -> 3.5` (TP1 further than 3.5R from the limit is not armed, funnel RR_GT_MAX). |
| e2-i9-s2-levels-2 | H-e2-i9-5m-1 | s2-levels | e2-i8-comparator-3 (new base) | same field, `tp.max_rr: null -> 3.5`. |
| e2-i9-c2-fvg-ob-1 | H-e2-i9-5m-2 | c2-fvg-ob | e1-i2-e1-sizing-2 (old base) | `entry.price: touch -> ce` (limit at the zone midpoint). |
| e2-i9-c2-fvg-ob-2 | H-e2-i9-5m-2 | c2-fvg-ob | e2-i8-comparator-3 (new base) | same field, `entry.price: touch -> ce`. |
| e2-i8-comparator-3 | H-e2-i8-merge-15m | comparator | e2-i8-s3-regime-1 | merge of e2-i8 (wick_4h + `sl.buffer_pct` 2.0 + `filters.session_utc` {0, 17} + `lifecycle.max_open_same_dir` 1), first run this iteration. |
| e2-i9-comparator-2 | H-e2-i9-merge-5m | comparator | e2-i8-comparator-3 | merges [e2-i8-comparator-3, e2-i9-s2-levels-1, e2-i9-c2-fvg-ob-1]: adopts `tp.max_rr` 3.5 and `entry.price` ce. Written this iteration, not run yet. |

Loss evidence quoted in the recipe headers (`python -m u2algo losses`, search split):
- H-e2-i9-3m-1: 3m champion never_worked losers 51, loss_share 0.5151515151515151; median_bars_held winners 107.5 / losers 25; funnel ARMED 566, CHOCH_TIMEOUT 28.
- H-e2-i9-5m-1: 5m champion n 318, losers 232, SL exits n 228 (loss_share 0.9827586206896551); 112 of 232 losers have TP1 > 3.5R; in-sample kept subset n 182, net_avg 0.0580.
- H-e2-i9-5m-2: 5m champion never_worked 91 of 232 losers (loss_share 0.3922413793103448).

## Results

Rows copied from the comparator / gate output. No run was audited this iteration (the overfit-auditor verdict list is empty), so "Promote" is the numeric gate at the auditor default OK.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e2-i9-s1-structure-1 | 3m | 200 | -0.03177497913255298 | 67 | 0.03676284111502099 | not audited | false |
| e2-i9-s1-structure-1 | 5m | 129 | -0.04840238922041911 | 49 | 0.06492974150278594 | not audited | false |
| e2-i9-s1-structure-1 | 15m | 36 | 0.01856134249446307 | 6 | 0.10374029861192828 | not audited | false |
| e2-i9-s2-levels-1 | 3m | 221 | -0.07446560032437426 | 84 | -0.024110460158664724 | not audited | false |
| e2-i9-s2-levels-1 | 5m | 184 | 0.08137552656051007 | 53 | 0.13452469083418817 | not audited | false |
| e2-i9-s2-levels-1 | 15m | 61 | 0.12135726310496406 | 14 | 0.3681324955512261 | not audited | false |
| e2-i9-s2-levels-2 | 3m | 35 | 0.05797150246196272 | 10 | -0.30343132306449877 | not audited | false |
| e2-i9-s2-levels-2 | 5m | 26 | 0.20718827545217305 | 13 | 0.29745200298544705 | not audited | false |
| e2-i9-s2-levels-2 | 15m | 98 | 0.2082609996133975 | 31 | -0.20846658859278663 | not audited | false |
| e2-i9-c2-fvg-ob-1 | 3m | 418 | -0.189873484940172 | 136 | -0.14536991155793452 | not audited | false |
| e2-i9-c2-fvg-ob-1 | 5m | 326 | -0.00773582125127531 | 104 | -0.028653540065213 | not audited | false |
| e2-i9-c2-fvg-ob-1 | 15m | 100 | 0.04007837389187549 | 23 | 0.24906694736330545 | not audited | false |
| e2-i9-c2-fvg-ob-2 | 3m | 37 | 0.11173664635090406 | 10 | -0.6010806936663419 | not audited | false |
| e2-i9-c2-fvg-ob-2 | 5m | 27 | 0.3018302120158667 | 13 | 0.0036907629781008752 | not audited | false |
| e2-i9-c2-fvg-ob-2 | 15m | 83 | 0.14179430110842275 | 33 | -0.32346879374271653 | not audited | false |
| e2-i8-comparator-3 | 3m | 35 | 0.05797150246196272 | 11 | -0.37074316517397193 | not audited | false |
| e2-i8-comparator-3 | 5m | 27 | 0.33886598314459554 | 13 | 0.29745200298544705 | not audited | false |
| e2-i8-comparator-3 | 15m | 99 | 0.23979800372572976 | 31 | -0.20846658859278663 | not audited | false |

Champions at the start of the iteration (from the gate reasons): 3m e1-i6-s3-regime-2 search net avg R -0.0355, validation +0.0368; 5m e1-i2-e1-sizing-2 search -0.0198, validation +0.1250; 15m e2-i8-e3-guardian-2 search +0.1819, validation -0.0332.

Comparator overlap against each TF champion (search split):
- 3m, e2-i9-s1-structure-1: shared 200 / challenger-only 0 / reference-only 5, net R -6.355 shared and -0.9169 reference-only. The tighter window only removed 5 champion trades. `losses` on the challenger run: never_worked losers 50, loss_share 0.5154639175257731 (champion 0.5151515151515151); funnel CHOCH_TIMEOUT 162 (champion 28). The recipe's own falsifier ("never_worked loss_share not below 0.5151515151515151") is met.
- 5m, e2-i9-s2-levels-1: shared 182 / challenger-only 2 / reference-only 136, net R 10.549383836740354 shared, 4.423713050393499 challenger-only, -16.838152361341976 reference-only; funnel RR_GT_MAX 285. The dropped trades were net negative in search, as the hypothesis expected.
- 5m, e2-i9-c2-fvg-ob-1: shared 172 / challenger-only 154 / reference-only 146, net R 24.905225002386583 shared, -27.427102730302334 challenger-only, -18.250282261328294 reference-only. `losses`: never_worked losers 80, loss_share 0.3333333333333333 (champion 91, 0.3922413793103448), but the midpoint limit admits a different trade set that is net negative.
- 3m, e2-i9-c2-fvg-ob-1: shared 98 / challenger-only 320 / reference-only 107, net R -16.0725 shared, -63.2946 challenger-only.
- 15m, e2-i8-comparator-3: shared 97 / challenger-only 2 / reference-only 34, net R 25.029783090484628 shared, -1.2897807216373822 challenger-only, -1.206273513628702 reference-only.
- 15m, e2-i9-s2-levels-2: shared 96 / challenger-only 2 / reference-only 35, reference-only net R 2.124150893105587. 15m, e2-i9-c2-fvg-ob-2: shared 28 / challenger-only 55 / reference-only 103, reference-only net R 20.97544392080579.
- The wick_4h-family recipes (e2-i9-s2-levels-2, e2-i9-c2-fvg-ob-2, e2-i8-comparator-3) share 0 trades with the 3m and 5m champions, and the pin_sweep-family recipes share 0 trades with the 15m champion (different setup family).

On the new base, each single-field change scored below the base on 5m search net avg R: e2-i9-s2-levels-2 0.20718827545217305 and e2-i9-c2-fvg-ob-2 0.3018302120158667 against e2-i8-comparator-3 0.33886598314459554, all with search n below 30 (26, 27, 27). On 15m: 0.2082609996133975 and 0.14179430110842275 against 0.23979800372572976.

## Decision

The gate is code (`u2algo.research.gate.decide`); the outcomes below are its output, quoted, not a judgement of this rationale. No run was audited, so there is no `python -m u2algo gate --auditor <verdict>` call to quote; every run is listed with its numeric gate reasons. No run is promoted on any track.

### 3m: champion e1-i6-s3-regime-2 (hash de3f5dd33897) kept
- e2-i9-s1-structure-1: "search net avg R -0.0318 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0368 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2032 <= 0"
- e2-i9-s2-levels-1: "search net avg R -0.0745 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0241 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2677 <= 0"
- e2-i9-s2-levels-2: "validation n 10 < 15"; "validation net avg R -0.3034 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2711 <= 0"
- e2-i9-c2-fvg-ob-1: "search net avg R -0.1899 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1454 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3559 <= 0"
- e2-i9-c2-fvg-ob-2: "validation n 10 < 15"; "validation net avg R -0.6011 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2032 <= 0"
- e2-i8-comparator-3: "validation n 11 < 15"; "validation net avg R -0.3707 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2711 <= 0"

### 5m: champion e1-i2-e1-sizing-2 (hash 39b39faeef6a) kept
- e2-i9-s1-structure-1: "search net avg R -0.0484 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0649 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2692 <= 0"
- e2-i9-s2-levels-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1742 <= 0" (the only failed criterion; the closest run of the iteration)
- e2-i9-s2-levels-2: "search n 26 < 30"; "validation n 13 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2174 <= 0"
- e2-i9-c2-fvg-ob-1: "search net avg R -0.0077 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0287 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2548 <= 0"
- e2-i9-c2-fvg-ob-2: "search n 27 < 30"; "validation n 13 < 15"; "validation net avg R +0.0037 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1676 <= 0"
- e2-i8-comparator-3: "search n 27 < 30"; "validation n 13 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1380 <= 0"

### 15m: champion e2-i8-e3-guardian-2 (hash 11d3c1a03c8b) kept
- e2-i9-s1-structure-1: "validation n 6 < 15"; "search net avg R +0.0186 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5237 <= 0"
- e2-i9-s2-levels-1: "validation n 14 < 15"; "search net avg R +0.1214 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4316 <= 0"
- e2-i9-s2-levels-2: "search net avg R +0.2083 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.2085 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2296 <= 0"
- e2-i9-c2-fvg-ob-1: "search net avg R +0.0401 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4841 <= 0"
- e2-i9-c2-fvg-ob-2: "search net avg R +0.1418 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.3235 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3196 <= 0"
- e2-i8-comparator-3: "validation net avg R -0.2085 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1877 <= 0"

### 3m-kronos, 5m-kronos, 15m-kronos: no champion, no Kronos run this iteration (every run has `uses_kronos` false).

## Next

Search-split evidence only (`python -m u2algo losses` on the champion and challenger runs); the champions are unchanged, so the loss pictures of e2-i9 still stand.

- H-e2-i9-3m-1 (`structure.window_h` 4 -> 2) is falsified on its own terms: never_worked loss_share 0.5154639175257731 against 0.5151515151515151, only 5 trades removed. CHoCH timing inside the window does not separate the 3m never_worked losers; do not retest a window change on this base.
- H-e2-i9-5m-2 (`entry.price` ce) lowered the never_worked share on the 5m champion base (0.3333333333333333 from 0.3922413793103448) but the 154 challenger-only trades net -27.427102730302334 R, and on the new base it scored below the base on 5m and 15m. Ledgered as tested and not promoted on both bases.
- H-e2-i9-5m-1 (`tp.max_rr` 3.5) on the 5m champion base failed only the bootstrap criterion. In that run the 16-24 UTC bucket is still negative: n 62, losers 43, loss_share 0.35537190082644626, avg_net_r -0.17926324130358948 (5m champion: n 99, loss_share 0.31896551724137934, avg_net_r -0.24847607416468406, net_total_r -24.59913134230372). A session hypothesis on the 5m pin_sweep family (s3-regime, not active in e2-i9) has the largest remaining single-bucket loss evidence on 5m; the ledger must be checked first for an already tested session cut on e1-i2-e1-sizing-2.
- 5m champion, other groups: same_day_multi_symbol_losers groups 30, losers 70, loss_share 0.3017241379310345; reached_1r_then_lost losers 73, loss_share 0.3146551724137931. These point to e3-guardian (`lifecycle.max_open_same_dir`) and e2-trade-mgmt (`lifecycle.tp1_at_r`) on the 5m base, subject to the same ledger check.
- 3m champion: 08-16 UTC n 104, losers 53, loss_share 0.5353535353535354, avg_net_r -0.09903817473108632; DOGEUSDT n 31, losers 19, loss_share 0.1919191919191919, net_total_r -9.908672779403012; risk_pct >= 2 n 16, losers 10, avg_net_r -0.419300648078108.
- 15m champion: never_worked losers 23, loss_share 0.35384615384615387; long n 88, losers 46, loss_share 0.7076923076923077, avg_net_r 0.09138528529100519 against short avg_net_r 0.3670140574708714; ADAUSDT n 20, losers 14, loss_share 0.2153846153846154, net_total_r -6.001649392059375; MAX_HOLD losers 12, loss_share 0.18461538461538463.
- The wick_4h family on 3m and 5m entry TFs keeps failing the sample-size criteria (search n 26-37, validation n 10-13), so the new base cannot pass the gate on those tracks whatever its averages; hypotheses for 3m and 5m should stay on the pin_sweep champions or raise n.
- New base for iteration I+1 is the merge recipes/gen/e2-i9-comparator-2.yaml (e2-i8-comparator-3 + `tp.max_rr` 3.5 + `entry.price` ce). Caveat from its own header: each adopted field, run alone on that base in this batch, scored below the base (0.20718827545217305 and 0.3018302120158667 against 0.33886598314459554 on 5m, base search n 27 < 30); its first run next iteration decides.