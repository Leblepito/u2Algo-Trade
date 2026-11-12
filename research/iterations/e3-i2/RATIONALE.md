## Hypotheses

Iteration e3-i2 is an improve iteration. Three hypotheses were tested with five challengers (from the `meta` and header comments of `recipes/gen/e3-i2-*.yaml`). No merge from the previous iteration is in this batch (the e3-i1 comparator produced `merged: null`).

| Hypothesis | Domain agent | Recipe | Base (meta) | Change | Loss evidence cited by the recipe (search split, `python -m u2algo losses`) |
|---|---|---|---|---|---|
| H-e3-i2-15m-3 | e2-trade-mgmt | e3-i2-e2-trade-mgmt-1 (722aeb701efa) | e2-i8-e3-guardian-2 (15m champion, old base) | `lifecycle.tp1_at_r` null -> 1.0 (50 % TP1 leg at 1R, then stop to entry) | 15m champion: n 131, losers 65, `reached_1r_then_lost` 9 losers, loss_share 0.13846153846153847 |
| H-e3-i2-15m-3 | e2-trade-mgmt | e3-i2-e2-trade-mgmt-2 (ebc8c51970ae) | e2-i10-comparator-1 (latest merged, new base) | same one field | base logic 55bd71f21a02 on 15m: n 81, `reached_1r_then_lost` 11 losers, loss_share 0.25 |
| H-e3-i2-3m-2 | c2-fvg-ob | e3-i2-c2-fvg-ob-1 (f9b83f956d66) | e1-i6-s3-regime-2 (3m champion, old base) | `entry.leg_discount` null -> {lo 0.5, hi 0.79} (new part, funnel `NOT_DISCOUNT`) | 3m champion: n 205, losers 99, `never_worked` 51 losers, loss_share 0.5151515151515151 |
| H-e3-i2-3m-2 | c2-fvg-ob | e3-i2-c2-fvg-ob-2 (9159b2298300) | e2-i10-comparator-1 (new base) | same one field | base logic 55bd71f21a02 on 3m: n 35, losers 20, `never_worked` 11 losers, loss_share 0.55 |
| H-e3-i2-3m-4 | e3-guardian | e3-i2-e3-guardian-1 (b6f96b31d61a) | e1-i6-s3-regime-2 (3m champion, old base) | `lifecycle.max_open_same_dir` null -> 1 | 3m champion: `same_day_multi_symbol_losers` groups 5 / losers 11 / loss_share 0.1111111111111111 |

H-e3-i2-3m-4 has one challenger only: the new base e2-i10-comparator-1 already sets `lifecycle.max_open_same_dir` 1, so the change is a no-op there. H-e3-i2-3m-2 is the one hypothesis of the iteration that needed a new part (`entry.leg_discount`).

Champions at the start: 3m `e1-i6-s3-regime-2` (de3f5dd33897), 5m `e1-i2-e1-sizing-2` (39b39faeef6a), 15m `e2-i8-e3-guardian-2` (11d3c1a03c8b). The Kronos tracks have no champion, and no run of this iteration uses Kronos (`uses_kronos` false on all 15 runs).

## Results

All runs: costs `fills`, fill rule `through`. Numbers are copied from the numeric gate / comparator output. The overfit-auditor verdict list is empty, so no run was audited.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor verdict | Promote |
|---|---|---|---|---|---|---|---|
| e3-i2-e2-trade-mgmt-1 | 3m | 41 | -0.07712971916437478 | 14 | -0.41846887332760885 | none (not audited) | false |
| e3-i2-e2-trade-mgmt-1 | 5m | 34 | 0.183700978868093 | 15 | 0.07571627434785509 | none (not audited) | false |
| e3-i2-e2-trade-mgmt-1 | 15m | 132 | 0.14582535448363487 | 40 | -0.08701080169976903 | none (not audited) | false |
| e3-i2-e2-trade-mgmt-2 | 3m | 35 | 0.027266772072860202 | 9 | -0.5068520889198884 | none (not audited) | false |
| e3-i2-e2-trade-mgmt-2 | 5m | 25 | 0.02140322901327598 | 13 | -0.14782184049760835 | none (not audited) | false |
| e3-i2-e2-trade-mgmt-2 | 15m | 83 | 0.16217237078892643 | 34 | -0.10717339040718801 | none (not audited) | false |
| e3-i2-e3-guardian-1 | 3m | 199 | -0.011412547503081955 | 60 | 0.12131808711769133 | none (not audited) | false |
| e3-i2-e3-guardian-1 | 5m | 133 | -0.04932318115338618 | 49 | 0.06453644059847524 | none (not audited) | false |
| e3-i2-e3-guardian-1 | 15m | 41 | 0.03379511401228869 | 10 | 0.47798130026170577 | none (not audited) | false |
| e3-i2-c2-fvg-ob-1 | 3m | 101 | -0.09736696871556727 | 27 | -0.16958937509800098 | none (not audited) | false |
| e3-i2-c2-fvg-ob-1 | 5m | 73 | -0.01362664591209008 | 23 | 0.18357001408721557 | none (not audited) | false |
| e3-i2-c2-fvg-ob-1 | 15m | 10 | 0.2526820041948375 | 3 | 0.43181947457490666 | none (not audited) | false |
| e3-i2-c2-fvg-ob-2 | 3m | 20 | 0.2198676676964942 | 5 | -0.5089329037092377 | none (not audited) | false |
| e3-i2-c2-fvg-ob-2 | 5m | 12 | 0.11618446238901255 | 7 | 0.5169284573005377 | none (not audited) | false |
| e3-i2-c2-fvg-ob-2 | 15m | 25 | 0.1278687163118733 | 8 | -0.2021512390313423 | none (not audited) | false |

Comparator overlap against the TF champion (search split) on the TF each hypothesis targets, where the diff is the one changed field:

- H-e3-i2-15m-3, e3-i2-e2-trade-mgmt-1 on 15m (diff = `lifecycle.tp1_at_r` null -> 1.0): shared 131 trades with net R 20.28171725232643, challenger_only 1 with net R -1.0327704604866277, reference_only 0. The champion's 131 search trades have net_total_r 23.823509576855926 (`losses`). The recipe's own falsification bound was search net avg R <= 0.18185885173172464; the run printed 0.14582535448363487.
- H-e3-i2-15m-3, e3-i2-e2-trade-mgmt-2 on 15m (also carries `entry.price` ce, `filters.session_utc`, `tp.max_rr` 3.5, `trigger.body_max` 0.33 against the champion): shared 26 with net R 9.748732355161025, challenger_only 57 with net R 3.7115744203198715, reference_only 105 with net R 20.399821571584646.
- H-e3-i2-3m-2, e3-i2-c2-fvg-ob-1 on 3m (diff = `entry.leg_discount` only): shared 101 with net R -9.834063840272295, challenger_only 0, reference_only 104 with net R 2.562200685806368. Funnel of the run: `NOT_DISCOUNT` 293.
- H-e3-i2-3m-2, e3-i2-c2-fvg-ob-2 on 3m (new base): shared 0, challenger_only 20 with net R 4.397353353929884; funnel `NOT_DISCOUNT` 152, `FILLED` 29.
- H-e3-i2-3m-4, e3-i2-e3-guardian-1 on 3m (diff = `lifecycle.max_open_same_dir` only): shared 199 with net R -2.271096953113309, challenger_only 0, reference_only 6 with net R -5.000766201352618. Funnel `CONCENTRATED` 17.

The comparator produced no merge on any TF (`merged: null`).

## Decision

The gate is code (`u2algo.research.gate.decide`); this section only reports its outcome. The overfit-auditor verdict list is empty, so there is no audited run and no `.venv/Scripts/python -m u2algo gate --challenger <run> --champion <champion run> --auditor <verdict>` invocation to quote; for every run the numeric gate reasons are quoted instead. No run passed the numeric gate (`promote: false` on all 15), so no champion changes on any track.

**3m: champion stays `e1-i6-s3-regime-2` (de3f5dd33897).**
- e3-i2-e2-trade-mgmt-1: "validation n 14 < 15"; "search net avg R -0.0771 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.4185 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3533 <= 0".
- e3-i2-e2-trade-mgmt-2: "validation n 9 < 15"; "validation net avg R -0.5069 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2618 <= 0".
- e3-i2-e3-guardian-1: "search net avg R -0.0114 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1744 <= 0".
- e3-i2-c2-fvg-ob-1: "search net avg R -0.0974 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1696 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3007 <= 0".
- e3-i2-c2-fvg-ob-2: "search n 20 < 30"; "validation n 5 < 15"; "validation net avg R -0.5089 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2052 <= 0".

**5m: champion stays `e1-i2-e1-sizing-2` (39b39faeef6a).**
- e3-i2-e2-trade-mgmt-1: "validation net avg R +0.0757 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1426 <= 0".
- e3-i2-e2-trade-mgmt-2: "search n 25 < 30"; "validation n 13 < 15"; "search net avg R +0.0214 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1478 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3195 <= 0".
- e3-i2-e3-guardian-1: "search net avg R -0.0493 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0645 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2839 <= 0".
- e3-i2-c2-fvg-ob-1: "search net avg R -0.0136 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2830 <= 0".
- e3-i2-c2-fvg-ob-2: "search n 12 < 30"; "validation n 7 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4526 <= 0".

**15m: champion stays `e2-i8-e3-guardian-2` (11d3c1a03c8b).**
- e3-i2-e2-trade-mgmt-1: "search net avg R +0.1458 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.0870 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2525 <= 0".
- e3-i2-e2-trade-mgmt-2: "search net avg R +0.1622 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1072 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2615 <= 0".
- e3-i2-e3-guardian-1: "validation n 10 < 15"; "search net avg R +0.0338 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4929 <= 0".
- e3-i2-c2-fvg-ob-1: "search n 10 < 30"; "validation n 3 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6516 <= 0".
- e3-i2-c2-fvg-ob-2: "search n 25 < 30"; "validation n 8 < 15"; "search net avg R +0.1279 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.2022 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5121 <= 0".

**3m-kronos, 5m-kronos, 15m-kronos: no champion, unchanged.** No run of this iteration has `uses_kronos` true.

## Next

Choices for e3-i3 rest on search-split evidence only, and the hypotheses themselves must come from the loss-analysts' `python -m u2algo losses` output on the three unchanged champions. What this iteration and the champions' loss facts suggest:

- **H-e3-i2-15m-3 (TP1 leg at 1R) is tested and not promoted on both bases.** On the 15m champion the same 131 trades went from net R 23.823509576855926 to 20.28171725232643 with the 1R leg, so the cost side outweighed the `reached_1r_then_lost` group (loss_share 0.13846153846153847). It should be dropped from the e3-i3 pool on these bases unless a loss-analyst cites new evidence.
- **H-e3-i2-3m-2 (`entry.leg_discount` 0.5 to 0.79) is tested and not promoted on both bases.** On the 3m champion the gate removed 104 trades whose net R was 2.562200685806368 and kept 101 whose net R was -9.834063840272295, so the retracement band did not separate the `never_worked` losers. On the new base it left search n 20 (below the gate's 30). The `never_worked` group stays the largest on 3m (loss_share 0.5151515151515151), so it still needs an owner, but with a different lever than leg position.
- **H-e3-i2-3m-4 (same-direction cap 1 on the 3m champion) moved search net avg R in the intended direction** (-0.011412547503081955 against the champion's -0.03547250319251671; the 6 refused trades had net R -5.000766201352618), but the gate quoted "search net avg R -0.0114 < champion -0.0355 + 0.05 margin" and the bootstrap. Its group was small (loss_share 0.1111111111111111). It is recorded as tested and not promoted on this base; it could only return as part of a comparator merge with another passing change.
- **3m champion, losses by hour and direction** (`losses` on `research/runs/e1-i6-s3-regime-2__de3f5dd33897__3m.json`): 08-16 UTC has n 104, loss_share 0.5353535353535354, avg_net_r -0.09903817473108632, net_total_r -10.299970172032978, while 00-08 UTC has avg_net_r 0.03649401931100931. Shorts have loss_share 0.5353535353535354 and avg_net_r -0.09923120018388576 against longs' 0.024075713808856248. All 99 losers are SL exits (avg_net_r -1.0976612985234273), and avg_cost_r is 0.08065186698938466 against a gross avg_r of 0.04517936379686793, so cost per trade exceeds the gross edge on 3m.
- **5m champion** (`losses` on `research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json`): the 16-24 UTC bucket has n 99, loss_share 0.31896551724137934, avg_net_r -0.24847607416468406, net_total_r -24.59913134230372, while 00-08 and 08-16 are positive (avg_net_r 0.0967240198079093 and 0.07258790619253083). A session hypothesis on the 5m champion is the largest single bucket seen here; the plan step must first check the ledger for an earlier session test on this base (in this iteration `filters.session_utc` {0, 17} reached 5m only bundled with other diffs).
- **15m champion** (`losses` on `research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json`): longs carry loss_share 0.7076923076923077 with avg_net_r 0.09138528529100519 against shorts' 0.3670140574708714; MAX_HOLD has 12 losers (loss_share 0.18461538461538463); SL has 53 losers (loss_share 0.8153846153846154).
- **Sample size.** Four of the five challengers fell below "search n ... < 30" or "validation n ... < 15" on at least one TF. Hypotheses that only remove setups from the e2-i10-comparator-1 base (search n 35 on 3m per the recipe evidence) are likely to hit the n floor again; e3-i3 picks on that base should not be pure filters.
- **Domain rotation.** Active in e3-i2: e2-trade-mgmt, c2-fvg-ob, e3-guardian. When candidates are within 0.05 loss share, e3-i3 should take domain agents that were not active here.