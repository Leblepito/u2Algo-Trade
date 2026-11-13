## Hypotheses

Iteration e3-i3 is an improve iteration. Two hypotheses were tested with four challengers (from the `meta` and header comments of `recipes/gen/e3-i3-*.yaml`). Both hypotheses come from the 15m champion's losses; each was applied to the old base (15m champion) and the new base (latest merged recipe `e2-i10-comparator-1`, hash 55bd71f21a02). No merge from the previous iteration is in this batch (the e3-i2 comparator produced `merged: null`).

| Hypothesis | Domain agent | Recipe | Base (meta) | Change | Loss evidence cited by the recipe (search split, `python -m u2algo losses`) |
|---|---|---|---|---|---|
| H-e3-i3-15m-2 | s2-levels | e3-i3-s2-levels-1 (79cb16e16a15) | e2-i8-e3-guardian-2 (15m champion, old base) | `tp.max_rr` null -> 2.0 (TP1 strictly beyond 2.0R of the limit is not armed, funnel `RR_GT_MAX`) | 15m champion: n 131, losers 65, SL exits n 53 (loss_share 0.8153846153846154); picked TP1 R:R > 2.0: n 16, losers 10, net R sum -0.9284619837947798 |
| H-e3-i3-15m-2 | s2-levels | e3-i3-s2-levels-2 (1f8e11ca4105) | e2-i10-comparator-1 (new base) | `tp.max_rr` 3.5 -> 2.0 (same value, not refit per base) | same 15m champion evidence; the base's 3.5 cap drops only 1 of the champion's 131 search trades |
| H-e3-i3-15m-3 | e2-trade-mgmt | e3-i3-e2-trade-mgmt-1 (df8f5fe7ddfb) | e2-i8-e3-guardian-2 (15m champion, old base) | `lifecycle.runner_trail_swing` null -> 5 (new part: after TP1 the remaining 50 % trails the last confirmed entry-TF swing; no TP2 / max-hold exit for the runner) | 15m champion: by_why TP2 n 26 net_total_r 45.671911096965054, TP1 n 7 11.034239109182769, BE n 2 1.561241523934223; TP1 fills 40; median_bars_held winners 132.0 / losers 48 |
| H-e3-i3-15m-3 | e2-trade-mgmt | e3-i3-e2-trade-mgmt-2 (d5f451138281) | e2-i10-comparator-1 (new base) | same one field | base logic 55bd71f21a02 on 15m: search n 81, net avg R 0.08834075919003896, TP1 fills 24 |

H-e3-i3-15m-3 is the one hypothesis of the iteration that needed a new part (`lifecycle.runner_trail_swing`). Its recipe states that no loser category is cut (0 of the 65 losers had a TP1 leg); it is a winner-side change.

The comparator additionally wrote `recipes/gen/e3-i3-comparator-3.yaml` (H-e3-i3-merge-15m, base e3-i3-e2-trade-mgmt-1, adopting `lifecycle.runner_trail_swing` from e3-i3-e2-trade-mgmt-1 and `tp.max_rr` from e3-i3-s2-levels-1). It has no run in this batch and no gate result here.

Champions at the start: 3m `e1-i6-s3-regime-2` (de3f5dd33897), 5m `e1-i2-e1-sizing-2` (39b39faeef6a), 15m `e2-i8-e3-guardian-2` (11d3c1a03c8b). The Kronos tracks have no champion, and no run of this iteration uses Kronos (`uses_kronos` false on all 12 runs).

## Results

All runs: costs `fills`, fill rule `through`. Numbers are copied from the numeric gate / comparator output. The overfit-auditor verdict list is empty, so no run was audited.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor verdict | Promote |
|---|---|---|---|---|---|---|---|
| e3-i3-s2-levels-1 | 3m | 38 | -0.08174094023415718 | 13 | -0.46807509688192206 | none (not audited) | false |
| e3-i3-s2-levels-1 | 5m | 32 | -0.024175024808733982 | 15 | 0.11903051703478165 | none (not audited) | false |
| e3-i3-s2-levels-1 | 15m | 117 | 0.1896300361667722 | 35 | 0.017988218638839124 | none (not audited) | false |
| e3-i3-s2-levels-2 | 3m | 32 | 0.05081196115211229 | 9 | -0.5518203984949663 | none (not audited) | false |
| e3-i3-s2-levels-2 | 5m | 24 | 0.13874852784736116 | 11 | 0.19338815262894765 | none (not audited) | false |
| e3-i3-s2-levels-2 | 15m | 68 | 0.07507161570421761 | 27 | -0.11584750547101112 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-1 | 3m | 41 | -0.07300721488891058 | 14 | -0.533348677752944 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-1 | 5m | 34 | 0.119991084261218 | 15 | 0.011837030058571786 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-1 | 15m | 128 | 0.23232939471585276 | 39 | -0.04330563956600172 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-2 | 3m | 35 | 0.06048493356466645 | 9 | -0.591424872027072 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-2 | 5m | 25 | 0.07660813239768138 | 13 | -0.11911918677459696 | none (not audited) | false |
| e3-i3-e2-trade-mgmt-2 | 15m | 81 | 0.21337296607975376 | 33 | -0.14774966617366447 | none (not audited) | false |

Comparator overlap against the 15m champion (search split), the TF both hypotheses target:

- H-e3-i3-15m-3, e3-i3-e2-trade-mgmt-1 (diff = `lifecycle.runner_trail_swing` null -> 5 only): shared 128 trades with net R 29.738162523629153, challenger_only 0, reference_only 3 with net R 4.097913150902689. The champion's 131 search trades have net_total_r 23.823509576855926 (`losses`). Exit mix of the challenger (`losses`): TRAIL n 38, net_total_r 72.34682402130413; MAX_HOLD n 37, net_total_r 12.15480407084165; SL n 53, net_total_r -54.76346556851662 (the champion's SL group is identical: n 53, -54.76346556851662). Funnel `CONCENTRATED` 76 against the champion's 73, the risk the recipe named (runners hold the same-direction slot longer). Search net avg R 0.23232939471585276 is above the recipe's falsification bound 0.18185885173172464, and the gate lists no search-margin reason for this run.
- H-e3-i3-15m-2, e3-i3-s2-levels-1 (diff = `tp.max_rr` null -> 2.0 only): shared 114 with net R 23.02359668527683, challenger_only 3 with net R -0.8368824537644824, reference_only 17 with net R 0.7999128915790974. Funnel `RR_GT_MAX` 133, `ARMED` 421 against 554, `FILLED` 237 against 274, `CONCENTRATED` 60 against 73. The in-sample subset the recipe expected to remove had net R sum -0.9284619837947798; the 17 trades actually removed had net R 0.7999128915790974 and the 3 admitted in their place -0.8368824537644824.
- H-e3-i3-15m-2, e3-i3-s2-levels-2 (new base; also carries `entry.price` ce, `filters.session_utc`, `trigger.body_max` 0.33 against the champion): shared 20 with net R 5.634262172438665, challenger_only 48 with net R -0.5293923045518665, reference_only 111 with net R 19.671041472327374. Funnel `RR_GT_MAX` 190.
- H-e3-i3-15m-3, e3-i3-e2-trade-mgmt-2 (new base, same extra diffs plus `tp.max_rr` 3.5): shared 26 with net R 11.727973526418657, challenger_only 55 with net R 5.555236726041398, reference_only 105 with net R 20.399821571584646.

On 3m and 5m all four challengers share 0 trades with the champions (those champions are `pin_sweep` recipes; the challengers are `htf_wick` recipes), so those rows are whole-recipe comparisons, not tests of the changed field.

Comparator merge: none on 3m and 5m (`merged: null`); on 15m `recipes/gen/e3-i3-comparator-3.yaml` (base e3-i3-e2-trade-mgmt-1; adopted `lifecycle.runner_trail_swing` from e3-i3-e2-trade-mgmt-1 and `tp.max_rr` from e3-i3-s2-levels-1). The comparator's own header states it is a search-evidence combination only, since no challenger promotes.

## Decision

The gate is code (`u2algo.research.gate.decide`); this section only reports its outcome. The overfit-auditor verdict list is empty, so there is no audited run and no `.venv/Scripts/python -m u2algo gate --challenger <run> --champion <champion run> --auditor <verdict>` invocation to quote; for every run the numeric gate reasons are quoted instead. No run passed the numeric gate (`promote: false` on all 12), so no champion changes on any track.

**3m: champion stays `e1-i6-s3-regime-2` (de3f5dd33897).**
- e3-i3-s2-levels-1: "validation n 13 < 15"; "search net avg R -0.0817 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.4681 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4086 <= 0".
- e3-i3-s2-levels-2: "validation n 9 < 15"; "validation net avg R -0.5518 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2901 <= 0".
- e3-i3-e2-trade-mgmt-1: "validation n 14 < 15"; "search net avg R -0.0730 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.5333 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3948 <= 0".
- e3-i3-e2-trade-mgmt-2: "validation n 9 < 15"; "validation net avg R -0.5914 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2732 <= 0".

**5m: champion stays `e1-i2-e1-sizing-2` (39b39faeef6a).**
- e3-i3-s2-levels-1: "search net avg R -0.0242 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.1190 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3807 <= 0".
- e3-i3-s2-levels-2: "search n 24 < 30"; "validation n 11 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2752 <= 0".
- e3-i3-e2-trade-mgmt-1: "validation net avg R +0.0118 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2902 <= 0".
- e3-i3-e2-trade-mgmt-2: "search n 25 < 30"; "validation n 13 < 15"; "validation net avg R -0.1191 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3550 <= 0".

**15m: champion stays `e2-i8-e3-guardian-2` (11d3c1a03c8b).**
- e3-i3-s2-levels-1: "search net avg R +0.1896 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2520 <= 0".
- e3-i3-s2-levels-2: "search net avg R +0.0751 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1158 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4004 <= 0".
- e3-i3-e2-trade-mgmt-1: "validation net avg R -0.0433 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2128 <= 0".
- e3-i3-e2-trade-mgmt-2: "search net avg R +0.2134 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1477 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2821 <= 0".

**3m-kronos, 5m-kronos, 15m-kronos: no champion, unchanged.** No run of this iteration has `uses_kronos` true.

## Next

Choices for e3-i4 rest on search-split evidence only, and the hypotheses themselves must come from the loss-analysts' `python -m u2algo losses` output on the three unchanged champions. What this iteration and the champions' loss facts suggest:

- **H-e3-i3-15m-3 (`lifecycle.runner_trail_swing` 5) is tested and not promoted on both bases.** On the 15m champion it is the closest run of the epoch so far: the same 128 trades carry net R 29.738162523629153 and the gate raised no search-margin reason, but it quoted "validation net avg R -0.0433 <= champion -0.0332" and the bootstrap ("-0.2128 <= 0"). The gate's outcome stands; the change is recorded as tested on these bases and should not be re-proposed alone. It continues only inside the comparator merge `recipes/gen/e3-i3-comparator-3.yaml`, which is the `new` base of e3-i4 and must pass the gate on its own run.
- **H-e3-i3-15m-2 (`tp.max_rr` 2.0) is tested and not promoted on both bases.** On the 15m champion the cap refused 133 setups (`RR_GT_MAX`) but the 17 champion trades it removed had net R 0.7999128915790974 while the 3 it admitted had -0.8368824537644824, so the in-sample subset (net R sum -0.9284619837947798) did not carry over once slots were re-allocated; the gate quoted "search net avg R +0.1896 < champion +0.1819 + 0.05 margin". On the new base search n fell to 68 with net avg R 0.07507161570421761. Drop it from the e3-i4 pool on these bases unless a loss-analyst cites new evidence.
- **15m champion, what is still open** (`losses` on `research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json`): both hypotheses of this iteration left the losers untouched or nearly so (e3-i3-e2-trade-mgmt-1 has the same SL group, n 53, net_total_r -54.76346556851662). The loser-side groups remain: SL n 53 (loss_share 0.8153846153846154), `never_worked` 23 losers (loss_share 0.35384615384615387), MAX_HOLD 12 losers (loss_share 0.18461538461538463), `reached_1r_then_lost` 9 losers (loss_share 0.13846153846153847, already tested in e3-i2 via `tp1_at_r` and not promoted). Longs carry loss_share 0.7076923076923077 with avg_net_r 0.09138528529100519 against shorts' 0.3670140574708714. An entry-quality or direction-side hypothesis on `never_worked` / longs is the largest untested loser group on this base; all trades sit in the `>=2` risk_pct bucket, so risk-size filters have nothing to separate.
- **Bootstrap is the binding criterion on 15m.** Every 15m run of e3-i2 and e3-i3 failed "bootstrap 5% quantile of (challenger - champion) search net avg R ... <= 0", including the one that cleared the margin. Changes that only reshape the winners' exits of the same 128 to 131 trades have not moved it; e3-i4 picks on 15m should target the 65 losers.
- **3m and 5m were not targeted in this iteration.** All four challengers share 0 trades with the 3m and 5m champions, and 7 of the 8 runs on those TFs hit "search n ... < 30" or "validation n ... < 15" or a validation shortfall. The loss facts on those champions are unchanged from e3-i2. 3m (`losses` on `research/runs/e1-i6-s3-regime-2__de3f5dd33897__3m.json`): `never_worked` 51 losers (loss_share 0.5151515151515151); 08-16 UTC n 104, loss_share 0.5353535353535354, avg_net_r -0.09903817473108632; risk_pct `>=2` n 16, avg_net_r -0.419300648078108, net_total_r -6.708810369249728; avg_cost_r 0.08065186698938466 against gross avg_r 0.04517936379686793. 5m (`losses` on `research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json`): 16-24 UTC n 99, loss_share 0.31896551724137934, avg_net_r -0.24847607416468406, net_total_r -24.59913134230372; risk_pct `1-2` n 142, loss_share 0.46551724137931033, net_total_r -22.80366192454035; `reached_1r_then_lost` 73 losers (loss_share 0.3146551724137931); `same_day_multi_symbol_losers` 30 groups / 70 losers (loss_share 0.3017241379310345). A 5m hypothesis applied to its own champion (session bucket, the `1-2` risk band, or the same-day cluster) should take at least one e3-i4 slot, after the plan step checks the ledger for earlier tests of the same field on that base.
- **Sample size.** Challengers on the `e2-i10-comparator-1` base again fell under the n floors on 3m and 5m ("search n 24 < 30", "search n 25 < 30", "validation n 9 < 15"). With `e3-i3-comparator-3` as the new base (built on the 15m champion, which had search n 128 in its trail variant) pure filters are less likely to hit the floor on 15m, but its `tp.max_rr` 2.0 component already cut FILLED from 274 to 237 on the champion logic.
- **Domain rotation.** Active in e3-i3: s2-levels, e2-trade-mgmt (e2-trade-mgmt was also active in e3-i2). When candidates are within 0.05 loss share, e3-i4 should take domain agents that were not active here (for example s3-regime, e1-sizing, e3-guardian, c1-patterns, c3 owners), and e2-trade-mgmt should sit out unless its hypothesis leads by more than that margin.