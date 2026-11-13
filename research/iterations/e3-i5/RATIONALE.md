## Hypotheses

Iteration e3-i5 tested three hypotheses (meta of `recipes/gen/e3-i5-*.yaml`), each on an old base (TF champion) and a new base (latest merged recipe), plus the two merges carried over from e3-i4.

| Hypothesis | Agent | Change (one field) | Old base -> challenger | New base -> challenger |
|---|---|---|---|---|
| H-e3-i5-15m-1 | c2-fvg-ob | `entry.leg_discount` null -> `{lo: 0.0, hi: 0.382}` (limit arms only when it retraces at most 0.382 of the 4h break leg) | e2-i8-e3-guardian-2 -> e3-i5-c2-fvg-ob-1 | e3-i3-comparator-3 -> e3-i5-c2-fvg-ob-2 |
| H-e3-i5-15m-2 | s1-structure | `trigger.wait_bars` 6 -> 2 (rejection wick within 2 4h bars of the break close) | e2-i8-e3-guardian-2 -> e3-i5-s1-structure-1 | e3-i3-comparator-3 -> e3-i5-s1-structure-2 |
| H-e3-i5-5m-1 | e3-guardian | `filters.rel_strength` null -> `{lookback_h: 168, top_k: 5, bottom_k: 10}` (longs only in the 5 strongest symbols by 168h return; every short kept) | e1-i2-e1-sizing-2 -> e3-i5-e3-guardian-1 | e3-i4-e1-sizing-1 -> e3-i5-e3-guardian-2 |
| H-e3-i4-merge-5m | comparator | merge of e3-i4-e1-sizing-1 + e3-i4-c1-patterns-1 | e3-i4-comparator-2 | |
| H-e3-i4-merge-15m | comparator | merge of e3-i4-e3-guardian-2 + e3-i4-e1-sizing-1 | e3-i4-comparator-3 | |

Loss evidence quoted in the recipe headers:
- H-e3-i5-15m-1 / -2: `u2algo losses` on the 15m champion run: search n 131, losers 65, avg_net_r 0.18185885173172464; by_why SL n 53, loss_share 0.8153846153846154. Both recipes declared the same kill condition: falsified if search net avg R <= 0.2319 or search n < 30.
- H-e3-i5-5m-1: `u2algo losses` on the 5m champion run: long n 162, losers 115, avg_net_r -0.03850907674766647; short n 156, losers 117, avg_net_r -0.00032242366333111504. On the new base (e3-i4-e1-sizing-1): long n 77, losers 56, loss_share 0.5436893203883495, avg_net_r -0.10652552499911815; short n 67, avg_net_r 0.3133206814389558.

New merge written by the comparator for the next iteration: `recipes/gen/e3-i5-comparator-3.yaml` (H-e3-i5-merge-15m, base e3-i5-c2-fvg-ob-2, merges e3-i5-c2-fvg-ob-2 + e3-i5-e3-guardian-2). The comparator produced no merge for 3m or 5m (`merged: null`).

## Results

Rows copied from the numeric gate / comparator output (all runs costs `fills`, fill_rule `through`, uses_kronos false). Auditor verdict is the default OK unless an overfit-auditor verdict is listed.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e3-i5-c2-fvg-ob-1 | 3m | 5 | -0.5180 | 0 | n/a | OK (default) | false |
| e3-i5-c2-fvg-ob-1 | 5m | 6 | -1.0328 | 3 | -0.1905 | OK (default) | false |
| e3-i5-c2-fvg-ob-1 | 15m | 70 | +0.2890 | 20 | -0.2699 | OK (default) | false |
| e3-i5-c2-fvg-ob-2 | 3m | 4 | -0.3119 | 0 | n/a | OK (default) | false |
| e3-i5-c2-fvg-ob-2 | 5m | 6 | -1.0328 | 3 | -0.1587 | OK (default) | false |
| e3-i5-c2-fvg-ob-2 | 15m | 58 | +0.5351 | 16 | -0.3075 | OK (default) | false |
| e3-i5-e3-guardian-1 | 3m | 304 | -0.2025 | 94 | -0.0443 | OK (default) | false |
| e3-i5-e3-guardian-1 | 5m | 227 | +0.0009 | 69 | +0.0862 | OK (default) | false |
| e3-i5-e3-guardian-1 | 15m | 68 | +0.1184 | 13 | +0.5283 | OK (default) | false |
| e3-i5-e3-guardian-2 | 3m | 177 | -0.1571 | 60 | +0.0485 | OK (default) | false |
| e3-i5-e3-guardian-2 | 5m | 96 | +0.3163 | 49 | +0.2162 | WARN | **true** |
| e3-i5-e3-guardian-2 | 15m | 12 | +0.3502 | 4 | +0.8546 | OK (default) | false |
| e3-i5-s1-structure-1 | 3m | 10 | -0.2343 | 3 | -0.3772 | OK (default) | false |
| e3-i5-s1-structure-1 | 5m | 14 | -0.3147 | 4 | -1.0381 | OK (default) | false |
| e3-i5-s1-structure-1 | 15m | 89 | +0.2878 | 19 | -0.3171 | OK (default) | false |
| e3-i5-s1-structure-2 | 3m | 9 | -0.1346 | 3 | -0.3772 | OK (default) | false |
| e3-i5-s1-structure-2 | 5m | 13 | -0.5430 | 4 | -1.0381 | OK (default) | false |
| e3-i5-s1-structure-2 | 15m | 78 | +0.3991 | 16 | -0.2528 | OK (default) | false |
| e3-i4-comparator-2 | 3m | 60 | -0.0178 | 20 | +0.0581 | OK (default) | false |
| e3-i4-comparator-2 | 5m | 34 | +0.0616 | 18 | -0.3512 | OK (default) | false |
| e3-i4-comparator-2 | 15m | 6 | -0.3128 | 1 | -1.0910 | OK (default) | false |
| e3-i4-comparator-3 | 3m | 12 | -0.4493 | 2 | -1.1157 | OK (default) | false |
| e3-i4-comparator-3 | 5m | 8 | +0.5081 | 3 | -0.1160 | OK (default) | false |
| e3-i4-comparator-3 | 15m | 4 | +0.3411 | 0 | n/a | OK (default) | false |

Comparator overlap of the promoted run vs the 5m champion e1-i2-e1-sizing-2 (search): shared 95 trades (net R 31.4668634232871), challenger_only 1 (-1.1028526772793052), reference_only 223 (-37.75563194788872). Diff vs the champion: `filters.max_risk_pct: null -> 1.0`, `filters.rel_strength: null -> {"lookback_h": 168, "top_k": 5, "bottom_k": 10}`.

Overfit-auditor verdict on `research/runs/e3-i5-e3-guardian-2__52e4f0d2842a__5m.json`: **WARN** - "the challenger uses two parts added in the current epoch (rel_strength 557291e, max_risk_pct a8e22de). No BLOCK criterion fires: look-ahead tests pass (346 passed); dropping the top 2 symbols leaves +0.3201 vs +0.0545 and dropping the top month +0.3465 vs +0.0252; generalisation passes narrowly (g_v/g_s 0.2715 vs 0.25). Prior variants of the same rel_strength filter failed validation (5m {168,5,5} on the champion base, 15m {168,5,10})."

## Decision

The gate (code) decides; the text below only quotes it.

**5m - promoted: e3-i5-e3-guardian-2 (hash 52e4f0d2842a) replaces e1-i2-e1-sizing-2.** It is the only promoted 5m run, so it is the 5m champion. Audited run, command and output:

`.venv/Scripts/python -m u2algo gate --challenger research/runs/e3-i5-e3-guardian-2__52e4f0d2842a__5m.json --champion research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json --auditor WARN`

```
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 96 >= 30", "champion entry_tf '5m' == challenger '5m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 49 >= 15", "search net avg R +0.3163 >= champion -0.0198 + 0.05 margin", "validation net avg R +0.2162 > champion +0.1250", "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R +0.0290 > 0"]}
```

The WARN stands as the auditor wrote it (two parts added in this epoch, narrow generalisation pass 0.2715 vs 0.25, earlier rel_strength variants failed validation); the gate promotes with it. The margin on the bootstrap criterion is small (+0.0290 > 0).

Other 5m runs, not promoted (numeric gate reasons):
- e3-i5-e3-guardian-1: "search net avg R +0.0009 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0862 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1035 <= 0".
- e3-i5-c2-fvg-ob-1: "search n 6 < 30"; "validation n 3 < 15"; "search net avg R -1.0328 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1905 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.2161 <= 0".
- e3-i5-c2-fvg-ob-2: "search n 6 < 30"; "validation n 3 < 15"; "search net avg R -1.0328 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1587 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.2161 <= 0".
- e3-i5-s1-structure-1: "search n 14 < 30"; "validation n 4 < 15"; "search net avg R -0.3147 < champion -0.0198 + 0.05 margin"; "validation net avg R -1.0381 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.9608 <= 0".
- e3-i5-s1-structure-2: "search n 13 < 30"; "validation n 4 < 15"; "search net avg R -0.5430 < champion -0.0198 + 0.05 margin"; "validation net avg R -1.0381 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0036 <= 0".
- e3-i4-comparator-2: "validation net avg R -0.3512 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2511 <= 0".
- e3-i4-comparator-3: "search n 8 < 30"; "validation n 3 < 15"; "validation net avg R -0.1160 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3564 <= 0".

**3m - no promotion; champion stays e1-i6-s3-regime-2 (de3f5dd33897).**
- e3-i5-c2-fvg-ob-1: "search n 5 < 30"; "validation n 0 < 15"; "search net avg R -0.5180 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0890 <= 0".
- e3-i5-c2-fvg-ob-2: "search n 4 < 30"; "validation n 0 < 15"; "search net avg R -0.3119 < champion -0.0355 + 0.05 margin"; "validation net avg R n/a <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.1012 <= 0".
- e3-i5-e3-guardian-1: "search net avg R -0.2025 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0443 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3311 <= 0".
- e3-i5-e3-guardian-2: "search net avg R -0.1571 < champion -0.0355 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3575 <= 0".
- e3-i5-s1-structure-1: "search n 10 < 30"; "validation n 3 < 15"; "search net avg R -0.2343 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3772 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8853 <= 0".
- e3-i5-s1-structure-2: "search n 9 < 30"; "validation n 3 < 15"; "search net avg R -0.1346 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3772 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8673 <= 0".
- e3-i4-comparator-2: "search net avg R -0.0178 < champion -0.0355 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2021 <= 0".
- e3-i4-comparator-3: "search n 12 < 30"; "validation n 2 < 15"; "search net avg R -0.4493 < champion -0.0355 + 0.05 margin"; "validation net avg R -1.1157 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.9635 <= 0".

**15m - no promotion; champion stays e2-i8-e3-guardian-2 (11d3c1a03c8b).**
- e3-i5-c2-fvg-ob-1: "validation net avg R -0.2699 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0719 <= 0".
- e3-i5-c2-fvg-ob-2: "validation net avg R -0.3075 <= champion -0.0332".
- e3-i5-s1-structure-1: "validation net avg R -0.3171 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0211 <= 0".
- e3-i5-s1-structure-2: "validation net avg R -0.2528 <= champion -0.0332".
- e3-i5-e3-guardian-1: "validation n 13 < 15"; "search net avg R +0.1184 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.4278 <= 0".
- e3-i5-e3-guardian-2: "search n 12 < 30"; "validation n 4 < 15"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6584 <= 0".
- e3-i4-comparator-2: "search n 6 < 30"; "validation n 1 < 15"; "search net avg R -0.3128 < champion +0.1819 + 0.05 margin"; "validation net avg R -1.0910 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.3421 <= 0".
- e3-i4-comparator-3: "search n 4 < 30"; "validation n 0 < 15"; "validation net avg R n/a <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.1096 <= 0".

**3m-kronos / 5m-kronos / 15m-kronos:** no run with uses_kronos true in this iteration; the tracks stay without a champion.

Hypothesis outcomes against their own kill conditions (search evidence only):
- H-e3-i5-15m-1 (leg_discount 0.0-0.382): not falsified on its search kill condition on 15m (+0.2890 n 70 and +0.5351 n 58, both above 0.2319 with n >= 30), but the gate rejected both runs on validation (-0.2699 and -0.3075 vs champion -0.0332). Not promoted.
- H-e3-i5-15m-2 (wait_bars 6 -> 2): same pattern on 15m (+0.2878 n 89 and +0.3991 n 78 in search; validation -0.3171 and -0.2528). Not promoted.
- H-e3-i5-5m-1 (long-only rel_strength): on the old base it failed the search margin as its recipe header expected (+0.0009 < -0.0198 + 0.05); on the new base (with max_risk_pct 1.0) it was promoted on 5m.

## Next

Evidence for e3-i6, from `.venv/Scripts/python -m u2algo losses research/runs/e3-i5-e3-guardian-2__52e4f0d2842a__5m.json` (search split of the new 5m champion: n 96, losers 66, avg_net_r 0.3162917786042479):

- By hour UTC: 16-24 n 32, losers 26, loss_share 0.3939393939393939, avg_net_r -0.3298535359347841, net_total_r -10.555313149913092; 08-16 n 37, losers 28, loss_share 0.42424242424242425, avg_net_r 0.02178116022747235; 00-08 n 27, losers 12, avg_net_r 1.485682258055719, net_total_r 40.11342096750441. The 16-24 UTC block is the only hour group with negative net total R and is the largest candidate for an s3-regime session hypothesis on the new 5m champion. Caution from the ledger of this batch: e3-i4-comparator-2, which carries `filters.session_utc {start_h 0, end_h 17}` among other fields, failed 5m validation (-0.3512), so a session filter needs fresh loss evidence from the loss-analyst and must not reuse that combination.
- By exit: SL n 65, loss_share 0.9848484848484849, net_total_r -72.88731741480944; `reached_1r_then_lost` losers 25 (loss_share 0.3787878787878788) versus `never_worked` losers 26 (loss_share 0.3939393939393939). The reached-1R-then-lost group is a trade-management target (e2-trade-mgmt: earlier protection after 1R); the ledger already holds `lifecycle.tp1_at_r 1.0` on the 3m champion, so the loss-analyst should check what was tested on the 5m base before assignment.
- By direction: shorts now carry loss_share 0.7121212121212122 (n 67, losers 47, avg_net_r 0.3133206814389558); longs n 29, losers 19, avg_net_r 0.32315603757233646. Both sides are positive in search, so no further direction filter is suggested; lookback_h / top_k must not be tuned from the rank tables (recipe header and auditor WARN).
- By symbol: negative net total R on ETHUSDT (n 13, -3.4918657478986854), BNBUSDT (n 11, -2.7173330415793826) and XRPUSDT (n 6, -1.9401139770584996); group sizes are small, noted only as context.
- Funnel of the new 5m champion: RISK_GT_MAX 639, WEAK_RS 81, FILLED 264, MISSED 65. The promoted recipe trades far fewer setups than the old champion (search n 96 vs 318 in the comparator overlap), so any further filter on 5m risks the n floors (search n >= 30, validation n >= 15).

15m: four challengers beat the champion on search net avg R but all failed validation ("validation net avg R ... <= champion -0.0332"); the search-side gains of leg_discount and wait_bars did not carry over, and the two fields should be recorded in the ledger as tested and not promoted on both 15m bases. The new merge `recipes/gen/e3-i5-comparator-3.yaml` is the `new` base for 15m in e3-i6, but its own header warns it equals e3-i4-comparator-3 + leg_discount, and e3-i4-comparator-3 had "search n 4 < 30" on 15m; hypotheses applied to it will likely fall under the n floors, so the old base (the 15m champion) is the informative one.

3m: no challenger approached the champion (best search net avg R -0.0178 for e3-i4-comparator-2, failing the +0.05 margin and the bootstrap); the rel_strength filter made 3m worse on both bases (-0.2025 and -0.1571). The 3m loss-analyst output on e1-i6-s3-regime-2 should drive a 3m-specific hypothesis in e3-i6 rather than porting 5m/15m fields.

Domain alternation for e3-i6: c2-fvg-ob, s1-structure and e3-guardian were active in e3-i5; within a 0.05 loss-share tie prefer s3-regime (16-24 UTC block, loss_share 0.3939393939393939) and e2-trade-mgmt (reached_1r_then_lost, loss_share 0.3787878787878788) on the new 5m champion, subject to the loss-analyst pool and the ledger's tested-and-not-promoted check.