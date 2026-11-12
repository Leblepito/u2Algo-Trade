## Hypotheses

Three hypotheses, each written on two bases (old = the TF champion it came from, new = the latest merge `e3-i5-comparator-3`), all run on 3m / 5m / 15m with costs `fills`, fill_rule `through`, no Kronos.

| Hypothesis | Agent | Recipe (base) | Change (one field) | Loss evidence cited in the recipe |
|---|---|---|---|---|
| H-e3-i6-5m-1 | s3-regime | `e3-i6-s3-regime-1` (old: 5m champion `e3-i5-e3-guardian-2`) | `filters.session_utc: null -> {start_h: 0, end_h: 21}` | 5m champion search n 96, losers 66; `by_hour_utc` 16-24 n 32, losers 26, loss_share 0.3939393939393939, avg_net_r -0.3298535359347841; inside it 21-24 n 14, losers 11, net_total -7.595012506830527 |
| H-e3-i6-5m-1 | s3-regime | `e3-i6-s3-regime-2` (new: `e3-i5-comparator-3`) | same field | same evidence; the base had no run |
| H-e3-i6-15m-1 | e2-trade-mgmt | `e3-i6-e2-trade-mgmt-1` (old: 15m champion `e2-i8-e3-guardian-2`) | `lifecycle.be_at_r: null -> 0.5` | 15m champion search n 131, 65 losers; losers with mfe_r >= 0.5: 28 (loss_share 0.4307692307692308), net sum -25.033073453571415 R |
| H-e3-i6-15m-1 | e2-trade-mgmt | `e3-i6-e2-trade-mgmt-2` (new: `e3-i5-comparator-3`) | same field | same evidence; the base had no run |
| H-e3-i6-3m-1 | c1-patterns | `e3-i6-c1-patterns-1` (old: 3m champion `e1-i6-s3-regime-2`) | `entry.retest: null -> true` (new part, funnel keys NO_REJECTION / ZONE_BROKEN) | 3m champion search n 205, losers 99; never_worked losers 51, loss_share 0.5151515151515151 |
| H-e3-i6-3m-1 | c1-patterns | `e3-i6-c1-patterns-2` (new: `e3-i5-comparator-3`) | same field | same evidence; the base had no 3m run |
| (carried) H-e3-i5 merge | comparator | `e3-i5-comparator-3` | previous iteration's merge, run for the first time | its own meta |

The comparator also wrote a 15m merge for the next iteration: `recipes/gen/e3-i6-comparator-3.yaml` (H-e3-i6-merge-15m) = `e3-i6-s3-regime-1` + `lifecycle.be_at_r 0.5` from `e3-i6-e2-trade-mgmt-1`. No merge on 3m or 5m (`merged: null`).

## Results

Rows copied from the numeric gate / comparator output. Auditor column: the overfit-auditor's verdict where it audited the run, `-` where the run was not audited (numeric gate ran at the auditor default OK).

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e3-i6-s3-regime-1 | 3m | 161 | -0.15579840550981394 | 55 | 0.043246237469901604 | - | false |
| e3-i6-s3-regime-1 | 5m | 82 | 0.4629149177175405 | 42 | 0.28215098390745846 | WARN | true |
| e3-i6-s3-regime-1 | 15m | 11 | 0.3785311881589602 | 4 | 0.854584744384626 | - | false |
| e3-i6-s3-regime-2 | 3m | 2 | -1.120539536141881 | 0 | n/a | - | false |
| e3-i6-s3-regime-2 | 5m | 2 | 1.893738622452378 | 0 | n/a | - | false |
| e3-i6-s3-regime-2 | 15m | 0 | n/a | 0 | n/a | - | false |
| e3-i6-e2-trade-mgmt-1 | 3m | 41 | -0.01972604164600962 | 15 | -0.1517768343706119 | - | false |
| e3-i6-e2-trade-mgmt-1 | 5m | 34 | 0.1592427359298601 | 15 | 0.3781120230339542 | - | false |
| e3-i6-e2-trade-mgmt-1 | 15m | 137 | 0.20700462986300436 | 42 | 0.016234885270719007 | - | false |
| e3-i6-e2-trade-mgmt-2 | 3m | 2 | -0.6205395361418808 | 0 | n/a | - | false |
| e3-i6-e2-trade-mgmt-2 | 5m | 3 | 1.866389763145064 | 0 | n/a | - | false |
| e3-i6-e2-trade-mgmt-2 | 15m | 0 | n/a | 0 | n/a | - | false |
| e3-i6-c1-patterns-1 | 3m | 140 | -0.06516992103631275 | 51 | -0.1283462370002938 | - | false |
| e3-i6-c1-patterns-1 | 5m | 94 | -0.03258309308243769 | 30 | -0.22043253678419905 | - | false |
| e3-i6-c1-patterns-1 | 15m | 25 | -0.0011872062847884646 | 8 | 0.4831658147681117 | - | false |
| e3-i6-c1-patterns-2 | 3m | 1 | -1.0985007251631624 | 0 | n/a | - | false |
| e3-i6-c1-patterns-2 | 5m | 0 | n/a | 0 | n/a | - | false |
| e3-i6-c1-patterns-2 | 15m | 0 | n/a | 0 | n/a | - | false |
| e3-i5-comparator-3 | 3m | 2 | -1.120539536141881 | 0 | n/a | - | false |
| e3-i5-comparator-3 | 5m | 3 | 1.866389763145064 | 0 | n/a | - | false |
| e3-i5-comparator-3 | 15m | 0 | n/a | 0 | n/a | - | false |

Comparator overlap (search trades, challenger vs the TF champion):

- 5m `e3-i6-s3-regime-1`: shared 82, challenger_only 0, reference_only 14; net R shared 37.95902325283832, reference_only -7.595012506830527. The challenger is exactly the champion's trade list minus the 14 trades of the 21:00-23:59 UTC block (funnel OFF_SESSION 35).
- 15m `e3-i6-e2-trade-mgmt-1`: shared 130, challenger_only 7, reference_only 1; net R shared 29.39974805860265, challenger_only -1.0401137673710545, reference_only 1.7283748753738772. `losses` on the run: BE n 47 (45 losers, avg_net_r 0.0010583590263722274), SL n 34 (net_total_r -35.14120705386234), TP2 n 21 (net_total_r 36.914991744694134), MAX_HOLD n 28 (6 losers).
- 3m `e3-i6-c1-patterns-1`: shared 0, challenger_only 140, reference_only 205 (every fill moves to a later bar). Funnel ZONE_BROKEN 127, FILLED 232. `losses`: winners 70 / losers 70, SL n 70 (net_total_r -76.42853517051532), BE n 47 (avg_net_r 0.4277857366615382), TP2 n 18; never_worked losers 34 (loss_share 0.4857142857142857).
- 3m `e3-i6-s3-regime-1` (the 5m champion line + session cut, on 3m): shared 85, challenger_only 76, reference_only 120; net R challenger_only -26.846571237447503. `losses`: SL n 126, `by_hour_utc` 08-16 avg_net_r -0.2360662571143847, 16-24 avg_net_r -0.5186338828773491.
- All recipes on the `e3-i5-comparator-3` base (the merge itself, `s3-regime-2`, `e2-trade-mgmt-2`, `c1-patterns-2`) have search n between 0 and 3 on every TF and validation n 0.

## Decision

The gate (`u2algo.research.gate.decide`) decides; this section quotes it.

### 5m: `e3-i6-s3-regime-1` promoted (audited run, auditor WARN)

Overfit-auditor verdict for `research/runs/e3-i6-s3-regime-1__9fcd6e5f4fe2__5m.json`: **WARN** - "only 14 search trades differ from the champion (fewer than 30). The challenger is a strict subset of the champion's trades, made by dropping the 21:00-23:59 UTC block, which was itself chosen on the search split. All 6 BLOCK criteria pass."

Command:

```
.venv/Scripts/python -m u2algo gate --challenger research/runs/e3-i6-s3-regime-1__9fcd6e5f4fe2__5m.json --champion research/runs/e3-i5-e3-guardian-2__52e4f0d2842a__5m.json --auditor WARN
```

Output:

```
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 82 >= 30", "champion entry_tf '5m' == challenger '5m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 42 >= 15", "search net avg R +0.4629 >= champion +0.3163 + 0.05 margin", "validation net avg R +0.2822 > champion +0.2162", "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R +0.0417 > 0"]}
```

It is the only promoted 5m run, so `finish-iteration` makes `recipes/gen/e3-i6-s3-regime-1.yaml` (hash 9fcd6e5f4fe2) the 5m champion. The WARN stands on the record: the gain is a subset cut of 14 trades whose block was picked on the search split, and the bootstrap lower bound is +0.0417.

Other 5m runs (numeric gate reasons, not promoted):

- `e3-i6-s3-regime-2`: "search n 2 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion +0.2162"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".
- `e3-i6-e2-trade-mgmt-1`: "search net avg R +0.1592 < champion +0.3163 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6795 <= 0".
- `e3-i6-e2-trade-mgmt-2`: "search n 3 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion +0.2162"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".
- `e3-i6-c1-patterns-1`: "search net avg R -0.0326 < champion +0.3163 + 0.05 margin"; "validation net avg R -0.2204 <= champion +0.2162"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.7262 <= 0".
- `e3-i6-c1-patterns-2`: "search n 0 < 30"; "validation n 0 < 15"; "search net avg R n/a < champion +0.3163 + 0.05 margin"; "validation net avg R n/a <= champion +0.2162"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R n/a <= 0".
- `e3-i5-comparator-3`: "search n 3 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion +0.2162"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".

### 3m: no promotion, champion stays `e1-i6-s3-regime-2` (de3f5dd33897)

- `e3-i6-s3-regime-1`: "search net avg R -0.1558 < champion -0.0355 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3690 <= 0".
- `e3-i6-s3-regime-2`: "search n 2 < 30"; "validation n 0 < 15"; "search net avg R -1.1205 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".
- `e3-i6-e2-trade-mgmt-1`: "search net avg R -0.0197 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1518 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2808 <= 0".
- `e3-i6-e2-trade-mgmt-2`: "search n 2 < 30"; "validation n 0 < 15"; "search net avg R -0.6205 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".
- `e3-i6-c1-patterns-1` (H-e3-i6-3m-1 on its own base): "search net avg R -0.0652 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1283 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1567 <= 0". The recipe's kill condition (search net avg R <= 0.01452749680748329) is met: the hypothesis is falsified on this base.
- `e3-i6-c1-patterns-2`: "search n 1 < 30"; "validation n 0 < 15"; "search net avg R -1.0985 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".
- `e3-i5-comparator-3`: "search n 2 < 30"; "validation n 0 < 15"; "search net avg R -1.1205 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0".

### 15m: no promotion, champion stays `e2-i8-e3-guardian-2` (11d3c1a03c8b)

- `e3-i6-s3-regime-1`: "search n 11 < 30"; "validation n 4 < 15"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.7074 <= 0".
- `e3-i6-s3-regime-2`: "search n 0 < 30"; "validation n 0 < 15"; "search net avg R n/a < champion +0.1819 + 0.05 margin"; "validation net avg R n/a <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R n/a <= 0".
- `e3-i6-e2-trade-mgmt-1` (H-e3-i6-15m-1 on its own base): "search net avg R +0.2070 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0511 <= 0". The recipe's falsifier (search net avg R <= 0.2319) is met.
- `e3-i6-e2-trade-mgmt-2`: "search n 0 < 30"; "validation n 0 < 15"; "search net avg R n/a < champion +0.1819 + 0.05 margin"; "validation net avg R n/a <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R n/a <= 0".
- `e3-i6-c1-patterns-1`: "search n 25 < 30"; "validation n 8 < 15"; "search net avg R -0.0012 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6110 <= 0".
- `e3-i6-c1-patterns-2`: "search n 0 < 30"; "validation n 0 < 15"; "search net avg R n/a < champion +0.1819 + 0.05 margin"; "validation net avg R n/a <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R n/a <= 0".
- `e3-i5-comparator-3`: "search n 0 < 30"; "validation n 0 < 15"; "search net avg R n/a < champion +0.1819 + 0.05 margin"; "validation net avg R n/a <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R n/a <= 0".

### Kronos tracks (3m-kronos, 5m-kronos, 15m-kronos)

No run of this iteration uses Kronos (`uses_kronos: false` on all 21); the three tracks stay without a champion.

## Next

Evidence from `.venv/Scripts/python -m u2algo losses` on the runs of this iteration (search split only).

1. **5m (new champion `e3-i6-s3-regime-1`, n 82, losers 55, all SL, SL net_total_r -61.67199238901099).** Two loser groups of similar size: reached_1r_then_lost 21 (loss_share 0.38181818181818183) and never_worked 19 (loss_share 0.34545454545454546). By hour, 08-16 holds n 37, losers 28, loss_share 0.509090909090909, avg_net_r 0.02178116022747235, while 00-08 carries the result (n 27, net_total_r 40.11342096750441). The auditor's WARN applies to any further hour cut on this trade list: another session block would be a nested subset selected on the same search split. The reached_1r_then_lost group is the better target for a mechanism change (e2-trade-mgmt: protecting a trade that reached 1R), provided the ledger does not already show that change unpromoted on this base. Median bars held: winners 188, losers 26.
2. **15m (champion unchanged).** `be_at_r 0.5` moved the search net avg R from +0.1819 to +0.2070, under the 0.05 margin, with bootstrap lower bound -0.0511: 47 exits became BE (45 of them losers, avg_net_r 0.0010583590263722274) and SL fell to 34, but TP2 is 21 against the champion's 26 quoted in the recipe header. With be_at_r 0.3 (ledger, e2-i10-e2-trade-mgmt-1) and 0.5 both unpromoted on this base, the break-even trigger on the 15m champion is exhausted; remaining losers on that run: never_worked 26 (loss_share 0.3058823529411765), an entry-side question (c2-fvg-ob / c1-patterns), and 00-08 with 25 losers of 35 trades (avg_net_r 0.07604731671468028).
3. **3m (champion unchanged, still negative at -0.0355).** `entry.retest` raised the win rate to 0.5 (70 / 70) but the search net avg R is -0.06516992103631275 and never_worked is still 34 of 70 losers (loss_share 0.4857142857142857); ZONE_BROKEN removed 127 setups. The fill-confirmation idea is recorded as tested and not promoted on the 3m base and on the 5m line (-0.0326 on 5m). The 5m champion's parts transplanted to 3m (`e3-i6-s3-regime-1` 3m) lose more: SL n 126, reached_1r_then_lost 43 (loss_share 0.3412698412698413), 16-24 avg_net_r -0.5186338828773491. 3m has had no promotion since e1-i6; a different setup family rather than another filter on the pin_sweep / pre_choch_fvg line is the open question for the loss-analyst.
4. **Merge base.** `e3-i5-comparator-3` (leg_discount + max_rr 2.0 + runner_trail_swing 5) produces search n 0 to 3 on every TF, so every challenger written on it fell under the n floors. The new merge `e3-i6-comparator-3` exists only for 15m and its base had 15m search n 11 with be_at_r measured on a different trade population (0 shared trades), as its own header states; challengers on that `new` base are likely to hit "search n < 30" again. For iteration 7 the `old` bases (TF champions, including the new 5m champion) carry the usable evidence.