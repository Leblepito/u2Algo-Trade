## Hypotheses

All four challengers of e2-i8 come from the 15m loss analysis (wick_4h family); each was also run on 3m and 5m. `meta` copied from `recipes/gen/e2-i8-*.yaml`.

| Recipe | Hypothesis | Agent | Base | Change |
|---|---|---|---|---|
| e2-i8-s2-levels-1 | H-e2-i8-15m-1 | s2-levels | e2-i2-e1-sizing-1 (wick_4h + `sl.buffer_pct` 2.0) | `tp.max_rr: null -> 2.0` (a TP1 further than 2.0R from the limit is not armed, funnel RR_GT_MAX). Old base wick_4h + the same change is already ledgered (hash cef189379fff, e1-i7-s2-levels-1), so only one challenger. |
| e2-i8-s3-regime-1 | H-e2-i8-15m-2 | s3-regime | e2-i2-e1-sizing-1 | `filters.session_utc: null -> {start_h: 0, end_h: 17}` (no fills 17:00-24:00 UTC, funnel OFF_SESSION). Old base variant is already ledgered (hash 97cc0c02167c, e1-i6-s3-regime-1). |
| e2-i8-e3-guardian-1 | H-e2-i8-15m-3 | e3-guardian | wick_4h (15m champion, old base) | `lifecycle.max_open_same_dir: null -> 1` (cross-symbol same-direction cap, post-pass `portfolio.cap_same_dir`, funnel CONCENTRATED). |
| e2-i8-e3-guardian-2 | H-e2-i8-15m-3 | e3-guardian | e2-i2-e1-sizing-1 (new base) | same field, `lifecycle.max_open_same_dir: null -> 1`. |
| e2-i8-comparator-3 | H-e2-i8-merge-15m | comparator | e2-i8-s3-regime-1 | merges [e2-i8-s3-regime-1, e2-i8-e3-guardian-1]: session cut {0, 17} + 2.0 % stop buffer + `max_open_same_dir` 1. Written this iteration, not run yet. |

Loss evidence quoted in the recipe headers (search split): champion wick_4h `by_hour_utc` 16-24 n 71, losers 52, loss_share 0.3939393939393939; `same_day_multi_symbol_losers` loss_share 0.21212121212121213 on wick_4h and 0.3181818181818182 on e2-i2-e1-sizing-1; on the base the TP1 > 2R subset is n 22, losers 15, avg_net_r -0.1936150016603981.

## Results

Rows copied from the comparator / gate output. "Promote" is the code gate's result with the auditor verdict shown (un-audited runs: numeric gate at auditor default OK).

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e2-i8-s2-levels-1 | 3m | 42 | -0.04686721163198723 | 14 | -0.3089168063702173 | not audited | false |
| e2-i8-s2-levels-1 | 5m | 36 | -0.13641134957946802 | 16 | 0.04677378151440377 | not audited | false |
| e2-i8-s2-levels-1 | 15m | 146 | 0.15598149996426383 | 52 | 0.03120531975874953 | WARN | true |
| e2-i8-s3-regime-1 | 3m | 37 | 0.10332213644282644 | 11 | -0.37074316517397193 | not audited | false |
| e2-i8-s3-regime-1 | 5m | 32 | 0.17018391121382778 | 14 | 0.20212848482282483 | not audited | false |
| e2-i8-s3-regime-1 | 15m | 120 | 0.20460035865887066 | 43 | -0.16663958867365591 | BLOCK | false |
| e2-i8-e3-guardian-1 | 3m | 75 | -0.5174637479448314 | 15 | -0.14406021857555043 | not audited | false |
| e2-i8-e3-guardian-1 | 5m | 110 | -0.4015534725527522 | 26 | -0.08938142238901833 | not audited | false |
| e2-i8-e3-guardian-1 | 15m | 168 | -0.11275740110120144 | 50 | -0.18189610369800369 | not audited | false |
| e2-i8-e3-guardian-2 | 3m | 41 | -0.09839577577563555 | 14 | -0.509202703266692 | not audited | false |
| e2-i8-e3-guardian-2 | 5m | 34 | 0.10544047388591939 | 15 | 0.11903051703478165 | not audited | false |
| e2-i8-e3-guardian-2 | 15m | 131 | 0.18185885173172464 | 39 | -0.03317557993795715 | WARN | true |

Champions at the start of the iteration (from the gate reasons): 3m e1-i6-s3-regime-2 search net avg R -0.0355, validation +0.0368; 5m e1-i2-e1-sizing-2 search -0.0198, validation +0.1250; 15m wick_4h search -0.1291, validation -0.2029.

Comparator overlap on 15m against wick_4h (search): e2-i8-s2-levels-1 shared 87 / challenger-only 59 / reference-only 99, net R -0.8047061585612993 on challenger-only and -28.063448082596476 on reference-only; e2-i8-e3-guardian-2 shared 86 / challenger-only 45 / reference-only 100, net R -2.738260946065549 and -35.45349430780144; e2-i8-e3-guardian-1 shared 168 / challenger-only 0 / reference-only 18, reference-only net R -5.068750736629851. On 3m and 5m every challenger has 0 shared trades with the champion (a different setup family: htf_wick 4h against pin_sweep 1h).

Auditor reasons (verbatim):
- e2-i8-s2-levels-1 15m, WARN: "the search gain is carried by 4 symbols. With XRPUSDT, TRXUSDT, BTCUSDT and BNBUSDT dropped, the challenger has 0.0061 and the champion 0.0419. The challenger also changes 3 fields against the champion (sl.buffer_atr, sl.buffer_pct, tp.max_rr). All BLOCK criteria pass."
- e2-i8-s3-regime-1 15m, BLOCK: "generalisation: g_v 0.0363 < 0.25 x g_s 0.0834 (validation keeps 10.9% of the search gain); the session cut matches a search-split preview of the base exactly"
- e2-i8-e3-guardian-2 15m, WARN: "the challenger changes 3 fields vs the champion (lifecycle.max_open_same_dir, sl.buffer_atr, sl.buffer_pct). It also uses portfolio.cap_same_dir, added in epoch 2, and the cap's own gain over its base appears in search only (search +0.0717, validation -0.0456)."

## Decision

The gate is code (`u2algo.research.gate.decide`); the outcomes below are its output, quoted, not a judgement of this rationale.

### 15m: new champion e2-i8-e3-guardian-2 (hash 11d3c1a03c8b), replacing wick_4h

Two runs are promoted by the gate; the one with the higher search net avg R becomes champion: e2-i8-e3-guardian-2 0.18185885173172464 against e2-i8-s2-levels-1 0.15598149996426383.

`.venv/Scripts/python -m u2algo gate --challenger research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json --champion docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__15m.json --auditor WARN`
```
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 131 >= 30", "champion entry_tf '15m' == challenger '15m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 39 >= 15", "search net avg R +0.1819 >= champion -0.1291 + 0.05 margin", "validation net avg R -0.0332 > champion -0.2029", "bootstrap 5% quantile of (challenger - champion) search net avg R +0.0466 > 0"]}
```

`.venv/Scripts/python -m u2algo gate --challenger research/runs/e2-i8-s2-levels-1__8bb3b6259e75__15m.json --champion docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__15m.json --auditor WARN`
```
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 146 >= 30", "champion entry_tf '15m' == challenger '15m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 52 >= 15", "search net avg R +0.1560 >= champion -0.1291 + 0.05 margin", "validation net avg R +0.0312 > champion -0.2029", "bootstrap 5% quantile of (challenger - champion) search net avg R +0.0284 > 0"]}
```
Promoted, not selected (lower search net avg R than e2-i8-e3-guardian-2).

`.venv/Scripts/python -m u2algo gate --challenger research/runs/e2-i8-s3-regime-1__30b209439c62__15m.json --champion docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__15m.json --auditor BLOCK`
```
{"promote": false, "reasons": ["auditor verdict BLOCK"]}
```
Not promoted. It has the highest 15m search net avg R of the iteration (0.20460035865887066), and the auditor's BLOCK stands for this run.

e2-i8-e3-guardian-1 15m (not audited), numeric gate, promote false: "search net avg R -0.1128 < champion -0.1291 + 0.05 margin", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2856 <= 0".

Caveats that travel with the new 15m champion: its validation net avg R is negative (-0.03317557993795715), and the auditor's WARN says the cap's own gain over its base appears in search only (search +0.0717, validation -0.0456). The promotion therefore rests mostly on the 2.0 % stop buffer inherited from e2-i2-e1-sizing-1, not on the cap.

### 5m: champion unchanged (e1-i2-e1-sizing-2, hash 39b39faeef6a)

No run promoted. Numeric gate reasons:
- e2-i8-s2-levels-1: "search net avg R -0.1364 < champion -0.0198 + 0.05 margin", "validation net avg R +0.0468 <= champion +0.1250", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4802 <= 0"
- e2-i8-s3-regime-1: "validation n 14 < 15", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2510 <= 0"
- e2-i8-e3-guardian-1: "search net avg R -0.4016 < champion -0.0198 + 0.05 margin", "validation net avg R -0.0894 <= champion +0.1250", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7149 <= 0"
- e2-i8-e3-guardian-2: "validation net avg R +0.1190 <= champion +0.1250", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2979 <= 0"

### 3m: champion unchanged (e1-i6-s3-regime-2, hash de3f5dd33897)

No run promoted. Numeric gate reasons:
- e2-i8-s2-levels-1: "validation n 14 < 15", "search net avg R -0.0469 < champion -0.0355 + 0.05 margin", "validation net avg R -0.3089 <= champion +0.0368", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3403 <= 0"
- e2-i8-s3-regime-1: "validation n 11 < 15", "validation net avg R -0.3707 <= champion +0.0368", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2069 <= 0"
- e2-i8-e3-guardian-1: "search net avg R -0.5175 < champion -0.0355 + 0.05 margin", "validation net avg R -0.1441 <= champion +0.0368", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.8766 <= 0"
- e2-i8-e3-guardian-2: "validation n 14 < 15", "search net avg R -0.0984 < champion -0.0355 + 0.05 margin", "validation net avg R -0.5092 <= champion +0.0368", "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4144 <= 0"

### 3m-kronos, 5m-kronos, 15m-kronos

No challenger with `uses_kronos` true in this iteration; the three tracks stay without a champion.

## Next

Search-split evidence from `.venv/Scripts/python -m u2algo losses research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json` (the new 15m champion): n 131, winners 66, losers 65, avg_net_r 0.18185885173172464.

- **Stop-outs are the loss mass.** `by_why` SL: n 53, loss_share 0.8153846153846154, net_total_r -54.76346556851662. `never_worked` losers 23, loss_share 0.35384615384615387; `reached_1r_then_lost` losers 9, loss_share 0.13846153846153847. The largest untested lever is entry quality on trades that never reach 0.3R (confirmation group c1-c3), ahead of trade management.
- **Longs are weaker than shorts.** `by_dir` long n 88, losers 46, loss_share 0.7076923076923077, avg_net_r 0.09138528529100519; short n 43, avg_net_r 0.3670140574708714. A direction-asymmetric bias or regime condition is a candidate for the structure group.
- **Symbol concentration.** ADAUSDT n 20, losers 14, loss_share 0.2153846153846154, net_total_r -6.001649392059375; BCHUSDT net_total_r -1.2784517082170253; SOLUSDT net_total_r -1.2814585002546306. The auditor's WARN on e2-i8-s2-levels-1 already flags gain carried by 4 symbols, so a per-symbol exclusion would be a fit to the search split; any hypothesis here must be a rule (for example a volatility or regime condition), not a symbol list.
- **The session cut is closed on this lineage.** After the cap, `by_hour_utc` 16-24 is n 50, loss_share 0.38461538461538464 with avg_net_r 0.16342697998279743 (positive), and the {0, 17} cut on this base is BLOCKed for generalisation. It should not be re-proposed without new evidence.
- **Concentration is solved in search.** `same_day_multi_symbol_losers` groups 1, losers 2, loss_share 0.03076923076923077; funnel CONCENTRATED 73. Open question from the auditor: the cap's gain is search-only, so the next iteration's validation on its descendants is the check.
- **Merge caveat for the planner.** `recipes/gen/e2-i8-comparator-3.yaml` (the "new" base of e2-i9 by procedure) equals the new champion plus the BLOCKed session cut; its own header preview shows the cap dropping positive net R on that base (refused n 21, net R sum 0.812040670217235). Challengers built on it inherit a field whose parent run was BLOCKed; the old base (new champion e2-i8-e3-guardian-2) is the cleaner reference.
- **3m / 5m.** The wick_4h family shares 0 trades with either champion and falls short on validation n (11-16) and on the bootstrap. Further progress there needs hypotheses from the 3m and 5m champions' own loss analyses (pin_sweep family), not 15m ports. Two 5m rows are worth a note without reinterpreting the gate: e2-i8-s3-regime-1 failed on "validation n 14 < 15" and the bootstrap, e2-i8-e3-guardian-2 on "validation net avg R +0.1190 <= champion +0.1250" and the bootstrap.
- **`tp.max_rr` 2.0** was promoted but not selected. It is not part of the new champion, so stacking it on e2-i8-e3-guardian-2 is an untested combination for the s2-levels agent, provided the loss-analyst's TP1 > 2R evidence still holds on the new champion's search trades.