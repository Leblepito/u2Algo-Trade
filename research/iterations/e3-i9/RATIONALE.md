## Hypotheses

Iteration e3-i9 tested three hypotheses from the `meta` of `recipes/gen/e3-i9-*.yaml`, plus the carried merge of iteration e3-i8. All runs: costs `fills`, fill rule `through`, `uses_kronos` false.

| Hypothesis | Domain agent | Recipe (hash) | Base | Change (one field) |
|---|---|---|---|---|
| H-e3-i9-3m-1 | e2-trade-mgmt | e3-i9-e2-trade-mgmt-1 (f4df1d5534bd) | new = e3-i8-comparator-1 | `lifecycle.be_at_r` 0.5 -> 1.0 (break-even later, at 1R) |
| H-e3-i9-3m-2 | e3-guardian | e3-i9-e3-guardian-1 (ade335075b5e) | old = 3m champion e1-i6-s3-regime-2 | `filters.rel_strength` null -> {lookback_h 168, top_k 10, bottom_k 5} (shorts only in the 5 weakest symbols) |
| H-e3-i9-3m-2 | e3-guardian | e3-i9-e3-guardian-2 (5ca40256d4e5) | new = e3-i8-comparator-1 | `filters.rel_strength.bottom_k` 10 -> 5 |
| H-e3-i9-15m-1 | e1-sizing | e3-i9-e1-sizing-1 (60ea7a12a530) | old = 15m champion e2-i8-e3-guardian-2 | `sl.buffer_pct` 2.0 -> 2.5 |
| H-e3-i8-merge-3m (carried) | comparator | e3-i8-comparator-1 (4811fe2a1d7e) | e3-i8-c1-patterns-2 | merge: e3-i8-c1-patterns-2 + `tp.min_rr` 2.5 (first run of the merge) |

Challengers not written, as recorded in the recipe headers: H-e3-i9-3m-1 on the old base (`be_at_r` is inert under `tp1_at_r` 1.0: the scratch run reproduced the champion's 205 search trades exactly) and H-e3-i9-15m-1 on the new base (no search loss evidence for a wider buffer; the 1.0 % `max_risk_pct` cap already binds).

Falsifiers stated before the run and their outcome on the search split:
- H-e3-i9-3m-1: "search net avg R not above the base's". 3m: 0.026688798895534407 (n 91) against the base e3-i8-comparator-1 at 0.1559890097401447 (n 91) -> falsified on 3m. On 5m the same field pair reads the other way (0.39042126170830754 against 0.1301688028278047, n 44 each), so the effect of `be_at_r` 1.0 is TF-dependent, not a general improvement.
- H-e3-i9-3m-2 on the old base: "search net avg R not >= champion + 0.05". -0.017823672251644742 against champion -0.0355 + 0.05 -> falsified by the margin, although the 51 dropped trades (reference_only) carried net R -4.527017627712636.
- H-e3-i9-3m-2 on the new base: "dropped shorts' net R sum >= 0" was already met in the pre-run preview (recipe header: 11.93621410535298); the run confirms it: 0.040335460375003365 (n 56) against the base's 0.1559890097401447 (n 91) -> falsified.
- H-e3-i9-15m-1: "search net avg R <= 0.18185885173172464 + 0.05 margin or bootstrap 5 % quantile <= 0". 0.1422688683256363 (n 112), bootstrap -0.1421 -> falsified. Overlap with the champion: shared 98 (net R 12.328973946661671), challenger_only 14 (3.6051393058095913), reference_only 33 (7.502835990315589): the wider stop gave up more net R than it added.

## Results

Rows copied from the numeric gate / comparator output. No run was sent to the overfit-auditor (the verdict list is empty), so the auditor column is "not audited" for every run; the numeric gate ran with the auditor at its default OK.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor verdict | Promote |
|---|---|---|---|---|---|---|---|
| e3-i9-e2-trade-mgmt-1 | 3m | 91 | 0.026688798895534407 | 27 | 0.162876187016609 | not audited | false |
| e3-i9-e2-trade-mgmt-1 | 5m | 44 | 0.39042126170830754 | 19 | 0.25587909115198637 | not audited | false |
| e3-i9-e2-trade-mgmt-1 | 15m | 2 | -0.6064970292955857 | 3 | -0.12186249065125632 | not audited | false |
| e3-i9-e3-guardian-1 | 3m | 154 | -0.017823672251644742 | 55 | 0.027568620573682902 | not audited | false |
| e3-i9-e3-guardian-1 | 5m | 99 | 0.05772550583597233 | 41 | 0.12441667761978809 | not audited | false |
| e3-i9-e3-guardian-1 | 15m | 30 | -0.0872042657150104 | 9 | 0.485441695221162 | not audited | false |
| e3-i9-e3-guardian-2 | 3m | 56 | 0.040335460375003365 | 20 | 0.16000272302189592 | not audited | false |
| e3-i9-e3-guardian-2 | 5m | 29 | -0.044490442160723356 | 13 | 0.2513118839859748 | not audited | false |
| e3-i9-e3-guardian-2 | 15m | 2 | -0.10649702929558569 | 2 | -0.12106602141068416 | not audited | false |
| e3-i9-e1-sizing-1 | 3m | 36 | -0.09939788381963496 | 12 | -0.11609927464888388 | not audited | false |
| e3-i9-e1-sizing-1 | 5m | 29 | 0.1450094998331037 | 11 | 0.5031138516945113 | not audited | false |
| e3-i9-e1-sizing-1 | 15m | 112 | 0.1422688683256363 | 36 | -0.02146726645921967 | not audited | false |
| e3-i8-comparator-1 (carried merge) | 3m | 91 | 0.1559890097401447 | 27 | 0.32293004171735157 | not audited | false |
| e3-i8-comparator-1 (carried merge) | 5m | 44 | 0.1301688028278047 | 19 | 0.46640540694146004 | not audited | false |
| e3-i8-comparator-1 (carried merge) | 15m | 2 | -0.10649702929558569 | 3 | -0.12186249065125632 | not audited | false |

Comparator references: 3m e1-i6-s3-regime-2, 5m e3-i6-s3-regime-1, 15m e2-i8-e3-guardian-2 (each the TF champion). The comparator produced no merge this iteration (`merged` null on all three TFs).

Overlap notes (search trades by symbol / open time, comparator output):
- 3m: every recipe on the e3-i8-comparator-1 line shares 0 trades with the champion (champion reference_only 205, net R -7.271863154465927). e3-i9-e3-guardian-1 is a pure subset of the champion: shared 154 (net R -2.7448455267532905), reference_only 51 (net R -4.527017627712636).
- 5m: e3-i9-e3-guardian-1 shares 27 trades with the champion (net R 5.604161369766729); the champion's 55 reference_only trades carry net R 23.52785702531876, the challenger's 72 own trades 0.11066370799453157.
- 15m: only e3-i9-e1-sizing-1 overlaps the champion (shared 98, challenger_only 14, reference_only 33).

## Decision

The gate (`u2algo.research.gate.decide`) promoted no run on any track. The overfit-auditor returned no verdict for this iteration, so there is no `python -m u2algo gate --challenger ... --champion ... --auditor ...` invocation to quote; every run below is decided by its numeric gate reasons, quoted verbatim.

**3m — champion stays recipes/gen/e1-i6-s3-regime-2.yaml (de3f5dd33897).**
- e3-i9-e2-trade-mgmt-1: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2310 <= 0"
- e3-i9-e3-guardian-1: "search net avg R -0.0178 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0276 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0683 <= 0"
- e3-i9-e3-guardian-2: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2306 <= 0"
- e3-i9-e1-sizing-1: "validation n 12 < 15"; "search net avg R -0.0994 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1161 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3900 <= 0"
- e3-i8-comparator-1: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0868 <= 0"

Three 3m runs (the merge and its two one-field children) fail on the paired weekly-block bootstrap alone. That criterion is not met, so they are not promoted.

**5m — champion stays recipes/gen/e3-i6-s3-regime-1.yaml (9fcd6e5f4fe2).**
- e3-i9-e2-trade-mgmt-1: "search net avg R +0.3904 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.2559 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5072 <= 0"
- e3-i9-e3-guardian-1: "search net avg R +0.0577 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.1244 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.8692 <= 0"
- e3-i9-e3-guardian-2: "search n 29 < 30"; "validation n 13 < 15"; "search net avg R -0.0445 < champion +0.4629 + 0.05 margin"; "validation net avg R +0.2513 <= champion +0.2822"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.0336 <= 0"
- e3-i9-e1-sizing-1: "search n 29 < 30"; "validation n 11 < 15"; "search net avg R +0.1450 < champion +0.4629 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.9599 <= 0"
- e3-i8-comparator-1: "search net avg R +0.1302 < champion +0.4629 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.7904 <= 0"

**15m — champion stays recipes/gen/e2-i8-e3-guardian-2.yaml (11d3c1a03c8b).**
- e3-i9-e2-trade-mgmt-1: "search n 2 < 30"; "validation n 3 < 15"; "search net avg R -0.6065 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1219 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0"
- e3-i9-e3-guardian-1: "validation n 9 < 15"; "search net avg R -0.0872 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6520 <= 0"
- e3-i9-e3-guardian-2: "search n 2 < 30"; "validation n 2 < 15"; "search net avg R -0.1065 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1211 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0"
- e3-i9-e1-sizing-1: "search net avg R +0.1423 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1421 <= 0"
- e3-i8-comparator-1: "search n 2 < 30"; "validation n 3 < 15"; "search net avg R -0.1065 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1219 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -inf <= 0"

**3m-kronos, 5m-kronos, 15m-kronos — no champion, no Kronos run in this iteration; unchanged.**

## Next

Iteration e3-i10 is the last improve iteration of the epoch. What this iteration's losses suggest, on search evidence only:

1. **Do not re-test the falsified fields on the same bases** (ledger rule): `be_at_r` 1.0 and `rel_strength.bottom_k` 5 on e3-i8-comparator-1, `rel_strength` {top_k 10, bottom_k 5} on e1-i6-s3-regime-2, `sl.buffer_pct` 2.5 on e2-i8-e3-guardian-2. The e3-guardian headers also warn not to tune `lookback_h` / `bottom_k` from their rank tables (short net R by 168h rank is not monotone on either base).
2. **3m: the retest line is blocked by the bootstrap only.** e3-i8-comparator-1 has search net avg R 0.1559890097401447 (n 91) and validation 0.32293004171735157 (n 27) against the champion's -0.0355 / +0.0368, with 0 shared trades, and its only failed criterion is the weekly-block quantile -0.0868. With a win rate of 0.17582417582417584, the edge rests on few large winners, so the weekly dispersion is what the gate is rejecting. The loss-analyst for i10 should look at where that line's losses concentrate (recipe-header evidence: shorts are losers 53 of n 63, loss_share 0.7066666666666667, yet net positive at avg_net_r 0.0948418177919254; on its parent, BE exits are n 56 with 52 losers, loss_share 0.5777777777777777). A hypothesis that reduces week-to-week variance without cutting the winners is the only kind that can move the failing criterion; another subset cut on shorts is contraindicated by this iteration's result (dropped shorts were net positive).
3. **Break-even timing is TF-dependent.** `be_at_r` 0.5 -> 1.0 lowered the 3m search net avg R (0.1559890097401447 -> 0.026688798895534407, n 91) and raised the 5m one (0.1301688028278047 -> 0.39042126170830754, n 44). On 5m the be-1.0 variant is still below the champion + margin, and it shares 0 trades with the champion, so the 5m champion line (no retest, no `be_at_r`) remains the stronger base there; exit hypotheses on 5m should start from the 5m champion's own loss table rather than from the 3m merge.
4. **15m: a wider stop is exhausted.** The buffer sweep on the champion line now reads 1.0 / 1.5 / 2.0 / 2.5 with the champion's 2.0 highest (recipe header and this run: 0.1422688683256363 at 2.5 against champion +0.1819). The remaining loss evidence on the 15m champion is in trade management, not stop distance: by_why SL n 53, net_total_r -54.76346556851662, of which 27 SL losers had 0.3 <= mfe_r < 1.0 (losers in that band: 33, net R sum -30.116062430001207), and reached_1r_then_lost 9. That points to an e2-trade-mgmt hypothesis on the 15m champion (partial / break-even behaviour before 1R) as the i10 candidate with the largest documented loss share; e2-trade-mgmt and e3-guardian and e1-sizing were all active in i9, so the domain-alternation rule favours a confirmation- or structure-group agent for any second pick within 0.05 loss share.
5. **The pin_sweep retest line produces too few 15m trades to be gated** (search n 2 on three recipes); hypotheses from that line should not be assigned to the 15m track.
6. The comparator produced no merge in e3-i9, so the `new` base for e3-i10 stays e3-i8-comparator-1, which now has its own runs (3m / 5m / 15m, hash 4811fe2a1d7e).