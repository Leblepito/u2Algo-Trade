## Hypotheses

Iteration e3-i1 is the seed iteration of epoch 3. There are three seed hypotheses, each written as two challengers (from the `meta` of `recipes/gen/e3-i1-*.yaml`):

| Hypothesis | Domain agent | Recipe | Base (meta) | What changes against the TF champions (comparator diff) |
|---|---|---|---|---|
| H-e3-i1-seed-1 | s3-regime | e3-i1-s3-regime-1 | sweep_1h | `trigger.kind` -> `squeeze_breakout` (`box_bars` 20, `squeeze_ratio` 0.8, `vol_mult` 2.0), `entry.zone` -> `box_edge`, `sl.anchor` -> `level`, `sl.buffer_pct` -> 0.1, trigger TF 1h |
| H-e3-i1-seed-1 | s3-regime | e3-i1-s3-regime-2 | sweep_1h | same squeeze-breakout family with `trigger.tf` -> `15m` |
| H-e3-i1-seed-2 | c1-patterns | e3-i1-c1-patterns-1 | wick_4h | `trigger.kind` -> `open_level_reclaim` (`levels` WO/PWO/MO, `wick_mult` 2.0, trigger TF 4h), `entry.zone` -> `level_reclaim`, `structure.kind` none |
| H-e3-i1-seed-2 | c1-patterns | e3-i1-c1-patterns-2 | sweep_1h | same open-level reclaim trigger with `structure.kind` choch (`window_h` 12.0) and `entry.zone` -> `choch_ob` |
| H-e3-i1-seed-3 | e3-guardian | e3-i1-e3-guardian-1 | e1-i2-e1-sizing-2 (5m champion) | adds `filters.rel_strength` {lookback_h 168, top_k 5, bottom_k 5}; on 5m this is the only diff |
| H-e3-i1-seed-3 | e3-guardian | e3-i1-e3-guardian-2 | e2-i8-e3-guardian-2 (15m champion) | adds the same `filters.rel_strength`; on 15m this is the only diff |

Champions at the start: 3m `e1-i6-s3-regime-2` (de3f5dd33897), 5m `e1-i2-e1-sizing-2` (39b39faeef6a), 15m `e2-i8-e3-guardian-2` (11d3c1a03c8b). The Kronos tracks have no champion, and no run of this iteration uses Kronos (`uses_kronos` false on all 18 runs).

## Results

All runs: costs `fills`, fill rule `through`. Numbers are copied from the numeric gate / comparator output. The overfit-auditor returned no verdicts (empty list), so no run was audited; the auditor column shows this.

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor verdict | Promote |
|---|---|---|---|---|---|---|---|
| e3-i1-s3-regime-1 | 3m | 7 | -0.6964315907373474 | 2 | 1.578596550761207 | none (not audited) | false |
| e3-i1-s3-regime-1 | 5m | 58 | -0.36194539377295676 | 25 | 0.28570028392851804 | none (not audited) | false |
| e3-i1-s3-regime-1 | 15m | 222 | -0.33520536612072327 | 81 | 0.19423123738545459 | none (not audited) | false |
| e3-i1-s3-regime-2 | 3m | 615 | -0.17135957886179565 | 224 | -0.16475450741874714 | none (not audited) | false |
| e3-i1-s3-regime-2 | 5m | 849 | -0.16145011945916765 | 304 | -0.1395545444328086 | none (not audited) | false |
| e3-i1-s3-regime-2 | 15m | 1053 | -0.1180812988459397 | 346 | -0.10587349315498398 | none (not audited) | false |
| e3-i1-c1-patterns-1 | 3m | 279 | -0.18942733938534828 | 98 | -0.02881624323351271 | none (not audited) | false |
| e3-i1-c1-patterns-1 | 5m | 291 | -0.1703292311361701 | 98 | 0.04250271570753275 | none (not audited) | false |
| e3-i1-c1-patterns-1 | 15m | 378 | -0.1384833233318193 | 117 | 0.07140516722935125 | none (not audited) | false |
| e3-i1-c1-patterns-2 | 3m | 263 | -0.1742221864134415 | 84 | -0.11776743431947954 | none (not audited) | false |
| e3-i1-c1-patterns-2 | 5m | 254 | -0.09921056213797212 | 88 | -0.05348867735234895 | none (not audited) | false |
| e3-i1-c1-patterns-2 | 15m | 238 | -0.10936891940777779 | 77 | 0.020957174149627694 | none (not audited) | false |
| e3-i1-e3-guardian-1 | 3m | 192 | -0.20299100015831031 | 62 | -0.08956016079882884 | none (not audited) | false |
| e3-i1-e3-guardian-1 | 5m | 135 | 0.0004901831303511508 | 44 | -0.0940191953052168 | none (not audited) | false |
| e3-i1-e3-guardian-1 | 15m | 40 | 0.06929063283386058 | 8 | 0.9615155894426421 | none (not audited) | false |
| e3-i1-e3-guardian-2 | 3m | 24 | -0.3286282580965553 | 6 | -0.377711180913173 | none (not audited) | false |
| e3-i1-e3-guardian-2 | 5m | 20 | 0.204671836709158 | 5 | -0.3073618722915394 | none (not audited) | false |
| e3-i1-e3-guardian-2 | 15m | 68 | 0.26218672797958353 | 18 | -0.2613989754532099 | none (not audited) | false |

Comparator overlap against the TF champion (search split), for the two challengers that share trades with a champion:

- e3-i1-e3-guardian-1 on 5m (diff = `filters.rel_strength` only): shared 135 trades with net R 0.0662, challenger_only 0, reference_only 183 with net R -6.3549.
- e3-i1-e3-guardian-2 on 15m (diff = `filters.rel_strength` only): shared 61 trades with net R 20.23097689656513, challenger_only 7 with net R -2.402279393953453, reference_only 70 with net R 3.592532680290793.
- e3-i1-e3-guardian-1 on 3m: shared 86 with net R 4.079076773361924, challenger_only 106 with net R -43.05334880375751, reference_only 119 with net R -0.5277337870397216.
- The s3-regime and c1-patterns challengers share 0 to 4 trades with the champions on every TF (new trigger families); their challenger_only net R is negative on every TF (for example e3-i1-s3-regime-2: -105.38614100000433 on 3m, -135.9907 on 5m, -124.33960768477449 on 15m).

The comparator produced no merge on any TF (`merged: null`).

## Decision

The gate is code (`u2algo.research.gate.decide`); the text below only reports its outcome. The overfit-auditor verdict list is empty, so there is no audited run and no `python -m u2algo gate --challenger ... --champion ... --auditor ...` invocation to quote; for every run the numeric gate reasons are quoted instead. No run passed the numeric gate (`promote: false` on all 18), so no champion changes on any track.

**3m — champion stays `e1-i6-s3-regime-2` (de3f5dd33897).**
- e3-i1-s3-regime-1: "search n 7 < 30"; "validation n 2 < 15"; "search net avg R -0.6964 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.0425 <= 0".
- e3-i1-s3-regime-2: "search net avg R -0.1714 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1648 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3015 <= 0".
- e3-i1-c1-patterns-1: "search net avg R -0.1894 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0288 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3278 <= 0".
- e3-i1-c1-patterns-2: "search net avg R -0.1742 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1178 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3216 <= 0".
- e3-i1-e3-guardian-1: "search net avg R -0.2030 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0896 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4135 <= 0".
- e3-i1-e3-guardian-2: "search n 24 < 30"; "validation n 6 < 15"; "search net avg R -0.3286 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3777 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6508 <= 0".

**5m — champion stays `e1-i2-e1-sizing-2` (39b39faeef6a).**
- e3-i1-s3-regime-1: "search net avg R -0.3619 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6202 <= 0".
- e3-i1-s3-regime-2: "search net avg R -0.1615 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1396 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3374 <= 0".
- e3-i1-c1-patterns-1: "search net avg R -0.1703 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0425 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3627 <= 0".
- e3-i1-c1-patterns-2: "search net avg R -0.0992 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0535 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2978 <= 0".
- e3-i1-e3-guardian-1: "search net avg R +0.0005 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0940 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2936 <= 0".
- e3-i1-e3-guardian-2: "search n 20 < 30"; "validation n 5 < 15"; "validation net avg R -0.3074 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3059 <= 0".

**15m — champion stays `e2-i8-e3-guardian-2` (11d3c1a03c8b).**
- e3-i1-s3-regime-1: "search net avg R -0.3352 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7219 <= 0".
- e3-i1-s3-regime-2: "search net avg R -0.1181 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1059 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4933 <= 0".
- e3-i1-c1-patterns-1: "search net avg R -0.1385 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5076 <= 0".
- e3-i1-c1-patterns-2: "search net avg R -0.1094 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4846 <= 0".
- e3-i1-e3-guardian-1: "validation n 8 < 15"; "search net avg R +0.0693 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5729 <= 0".
- e3-i1-e3-guardian-2: "validation net avg R -0.2614 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2227 <= 0".

**3m-kronos, 5m-kronos, 15m-kronos — no champion, unchanged.** No run of this iteration has `uses_kronos` true.

## Next

Choices for e3-i2 rest on search-split evidence only; the hypotheses themselves must come from the loss-analysts' `python -m u2algo losses` output on the three unchanged champions.

- **H-e3-i1-seed-1 (squeeze breakout, s3-regime):** negative search net avg R on all three TFs in both variants, and the bootstrap criterion failed on every run. The 1h-trigger variant produces few trades on 3m (search n 7) and the 15m-trigger variant many (search n 615 / 849 / 1053) without the expectancy turning positive. In this form the family gives no base for improve iterations; the ledger will show it as tested and not promoted.
- **H-e3-i1-seed-2 (open-level reclaim, c1-patterns):** negative search net avg R on all three TFs in both variants (best: e3-i1-c1-patterns-2 on 5m at -0.09921056213797212), with near-zero trade overlap with the champions. Same conclusion as seed-1: not a base for e3-i2 unless a loss-analyst cites new evidence.
- **H-e3-i1-seed-3 (relative-strength filter, e3-guardian):** the only seed that touched the champions' own trade sets. On 5m the filter kept 135 shared trades (net R 0.0662) and removed 183 champion trades with net R -6.3549; on 15m it kept 61 shared trades (net R 20.23097689656513), dropped 70 with net R 3.592532680290793 and added 7 with net R -2.402279393953453. The gate still rejected both ("search net avg R +0.0005 < champion -0.0198 + 0.05 margin" on 5m; "validation net avg R -0.2614 <= champion -0.0332" and the bootstrap criterion on 15m), and the filtered samples are small (15m search n 68, validation n 18). The fixed setting top_k 5 / bottom_k 5 / lookback_h 168 on the same base counts as tested and not promoted.
- **For e3-i2 (improve mode):** no merge exists (`merged: null` on every TF), so the `new` base falls back to the best seed recipe and the `old` bases are the three unchanged champions. Hypotheses should be ranked by `loss_share` from the loss-analysts, alternating away from s3-regime, c1-patterns and e3-guardian where candidates are within 0.05 loss share. The 3m and 5m champions still have negative search net avg R (-0.0355 and -0.0198 per the gate reasons), so their loss buckets are the first place to look.
- **Process note:** the overfit-auditor returned no verdicts this iteration because no run passed the numeric gate; nothing was pending audit.