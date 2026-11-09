## Hypotheses

Seed iteration e1-i1 (workflow research-judge, spec §2.4–§2.5). Three domain agents from three groups, one setup family each, applied to the ported recipes as anchors; six challengers in `recipes/gen/e1-i1-*.yaml` (`meta` of each file):

| Hypothesis | Domain agent | Base | Challenger(s) | Change (comparator `diff` vs `wick_4h`, reduced to the base) |
|---|---|---|---|---|
| H-e1-i1-seed-1 | e1-sizing | wick_4h | e1-i1-e1-sizing-1 (418cd18c0cb2) | `sl.buffer_atr 0.5 -> null`, `sl.buffer_pct null -> 1.0`: cost-sized 1.0 % structure-stop buffer instead of 0.5 x entry-TF ATR14, so SL-exit fees are <= 0.09 R once risk >= 1 %. |
| H-e1-i1-seed-1 | e1-sizing | wick_4h | e1-i1-e1-sizing-2 (a002af099332) | same + `tp.min_rr 1.5 -> 1.0` because the wider stop makes RR_LT_MIN binding. |
| H-e1-i1-seed-2 | c2-fvg-ob | sweep_1h | e1-i1-c2-fvg-ob-1 (6257b5250826) | one field vs sweep_1h: `entry.zone choch_ob -> pre_choch_fvg` (rest the limit in the reclaim leg's displacement FVG, not at the leg extreme; C2 Sweep Detection steps 1-2 + 5 / Target Projection FVG). Expected: MISSED down and FILLED up as shares of ARMED, NO_OB replaced by a rising NO_FVG. |
| H-e1-i1-seed-2 | c2-fvg-ob | pin_fvg_touch | e1-i1-c2-fvg-ob-2 (1280269ec1f5) | one field vs pin_fvg_touch: `tp.pool [OB, BB] -> [HTF_LIQ, LIQ, EQ]` (target the opposite liquidity: BSL for longs, SSL for shorts; C2 Target Projection, efloud_reference_videos_analysis §4.2). Expected: RR_LT_MIN down, MISSED/ARMED down, FILLED up, NO_TARGET may rise. |
| H-e1-i1-seed-3 | s2-levels | wick_4h | e1-i1-s2-levels-1 (1e6e43e4edee) | `tp.pool [OB, BB, FVG] -> [OB, BB, FVG, HTF_LIQ, LIQ, EQ]`: S2 Tier-3 liquidity magnets as TP1 candidates on the entry chart. Expected: reached_1r_then_lost loss_share (champion 0.3871 / 0.3448 / 0.3333) down, RR_LT_MIN (226 / 324 / 392) down, TP1 / BE / TP2 exits up. |
| H-e1-i1-seed-3 | s2-levels | wick_4h | e1-i1-s2-levels-2 (2068b611c311) | same pool + `tp.source_tf entry -> 1h`: the whole TP pool read from the last closed 1h bar. Same expected keys; RR_LT_MIN on 3m/5m tight stops named as the open question. |

Champions at the start of the iteration (epoch-0 baselines, `research/champions.json`): 3m / 5m / 15m = `recipes/wick_4h.yaml` (hash 2f7ff8bf04e4), runs `docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__{3m,5m,15m}.json`; search net avg R -0.5298 (n 76) / -0.3946 (n 113) / -0.1291 (n 186), validation net avg R -0.1441 (n 15) / -0.0063 (n 27) / -0.2029 (n 62) (ledger rows, epoch 0). All 18 runs: `costs fills`, `fill_rule through`, `uses_kronos false`; every run JSON has `splits` = `['search', 'validation']` only (no holdout key).

## Results

Rows copied from the backtest-analyst gate table / comparator rows. No run passed the numeric gate, so no overfit-auditor ran; the auditor column is the gate's default `OK` for every row (verdict list empty).

| Recipe | TF | Search n / net avg R | Validation n / net avg R | Auditor | Promote |
|---|---|---|---|---|---|
| e1-i1-e1-sizing-1 | 3m | 92 / -0.2132 | 18 / -0.0978 | OK (default, not audited) | no |
| e1-i1-e1-sizing-1 | 5m | 98 / -0.1918 | 21 / -0.2039 | OK (default, not audited) | no |
| e1-i1-e1-sizing-1 | 15m | 194 / -0.0403 | 68 / -0.1082 | OK (default, not audited) | no |
| e1-i1-e1-sizing-2 | 3m | 104 / -0.1853 | 18 / +0.1133 | OK (default, not audited) | no |
| e1-i1-e1-sizing-2 | 5m | 121 / -0.1728 | 25 / -0.0035 | OK (default, not audited) | no |
| e1-i1-e1-sizing-2 | 15m | 191 / -0.0120 | 65 / -0.0796 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-1 | 3m | 666 / -0.2269 | 225 / -0.0909 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-1 | 5m | 414 / -0.2346 | 150 / -0.1696 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-1 | 15m | 195 / +0.0227 | 74 / -0.0249 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-2 | 3m | 503 / -0.2214 | 166 / -0.1762 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-2 | 5m | 354 / -0.1012 | 109 / +0.0498 | OK (default, not audited) | no |
| e1-i1-c2-fvg-ob-2 | 15m | 97 / +0.0568 | 22 / +0.4523 | OK (default, not audited) | no |
| e1-i1-s2-levels-1 | 3m | 94 / -0.5703 | 22 / +0.2198 | OK (default, not audited) | no |
| e1-i1-s2-levels-1 | 5m | 140 / -0.5514 | 36 / -0.3578 | OK (default, not audited) | no |
| e1-i1-s2-levels-1 | 15m | 204 / -0.1043 | 68 / -0.2284 | OK (default, not audited) | no |
| e1-i1-s2-levels-2 | 3m | 203 / -0.6220 | 60 / -0.2821 | OK (default, not audited) | no |
| e1-i1-s2-levels-2 | 5m | 221 / -0.6402 | 66 / +0.5526 | OK (default, not audited) | no |
| e1-i1-s2-levels-2 | 15m | 256 / -0.1273 | 87 / +0.0369 | OK (default, not audited) | no |

Comparator (reference = TF champion `wick_4h` on every TF): `merged: null` for 3m, 5m and 15m — no challenger qualified for a merge, so iteration 2 has no `e1-i1-comparator-*` recipe. Trade overlap with the champion (search): e1-sizing-2 shares 64 / 83 / 165 trades at 3m / 5m / 15m (shared net R -7.40 / -12.05 / +4.64 on the challenger side; 5m `shared_reference_side` -31.64); e1-sizing-1 shares 52 / 55 / 145; s2-levels-1 shares 72 / 111 / 183; s2-levels-2 shares 55 / 88 / 161; both c2-fvg-ob challengers share 0 trades (different trigger families: `htf_sweep 1h` and `pin_sweep 1h/15m`), so against them the bootstrap compares two disjoint trade sets.

## Decision

Gate = `u2algo.research.gate.decide` (spec §2.5): search n >= 30, validation n >= 15, search net avg R >= champion + 0.05, validation net avg R > champion, bootstrap 5 % quantile of (challenger - champion) search net avg R > 0, auditor != BLOCK. No run passed the numeric gate, so no run was audited and no `python -m u2algo gate ... --auditor <verdict>` call is quoted; the numeric reasons per run are:

**3m — champion kept: `recipes/wick_4h.yaml` (2f7ff8bf04e4).** Every challenger failed the bootstrap criterion:
- e1-i1-e1-sizing-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1254 <= 0"
- e1-i1-e1-sizing-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0691 <= 0"
- e1-i1-c2-fvg-ob-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0744 <= 0"
- e1-i1-c2-fvg-ob-2: "validation net avg R -0.1762 <= champion -0.1441"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0876 <= 0"
- e1-i1-s2-levels-1: "search net avg R -0.5703 < champion -0.5298 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5191 <= 0"
- e1-i1-s2-levels-2: "search net avg R -0.6220 < champion -0.5298 + 0.05 margin"; "validation net avg R -0.2821 <= champion -0.1441"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5741 <= 0"

**5m — champion kept: `recipes/wick_4h.yaml` (2f7ff8bf04e4).**
- e1-i1-e1-sizing-1: "validation net avg R -0.2039 <= champion -0.0063"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1529 <= 0"
- e1-i1-e1-sizing-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0954 <= 0"
- e1-i1-c2-fvg-ob-1: "validation net avg R -0.1696 <= champion -0.0063"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1283 <= 0"
- e1-i1-c2-fvg-ob-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0353 <= 0"
- e1-i1-s2-levels-1: "search net avg R -0.5514 < champion -0.3946 + 0.05 margin"; "validation net avg R -0.3578 <= champion -0.0063"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.5013 <= 0"
- e1-i1-s2-levels-2: "search net avg R -0.6402 < champion -0.3946 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6018 <= 0"

**15m — champion kept: `recipes/wick_4h.yaml` (2f7ff8bf04e4).**
- e1-i1-e1-sizing-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1697 <= 0"
- e1-i1-e1-sizing-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1464 <= 0"
- e1-i1-c2-fvg-ob-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1024 <= 0"
- e1-i1-c2-fvg-ob-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1832 <= 0"
- e1-i1-s2-levels-1: "search net avg R -0.1043 < champion -0.1291 + 0.05 margin"; "validation net avg R -0.2284 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2572 <= 0"
- e1-i1-s2-levels-2: "search net avg R -0.1273 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2753 <= 0"

Outcome: 0 of 18 runs promoted; the three TF champions stay the epoch-0 `wick_4h` baselines. Eight runs failed on the bootstrap criterion alone (e1-sizing-1 3m/15m, e1-sizing-2 3m/5m/15m, c2-fvg-ob-1 3m/15m, c2-fvg-ob-2 5m/15m — nine with c2-fvg-ob-2 5m counted once), i.e. they cleared the +0.05 search margin and the validation comparison but the resampled difference was not reliably above zero. The gate decided; this rationale explains, it does not argue.

## Next

What the search-split losses say (`python -m u2algo losses` on the champion runs and the e1-i1 runs; funnel from the run JSONs):

1. **Cost from sub-0.5 % risk is the champion's dominant loss (e1-sizing, confirmed but not yet decisive).** Champion `avg_cost_r` 0.3523 / 0.2555 / 0.1189 at 3m / 5m / 15m; SL losers net -1.402 / -1.302 / -1.141 per trade. By `by_risk_pct`: 3m `<0.25` 29 trades net avg -1.192 and `0.25-0.5` 30 trades; 5m `<0.25` 20 trades -1.237 and `0.25-0.5` 53 trades -0.616; 15m `0.5-1` 89 trades -0.242 (loss_share 0.4924) while `1-2` is the only positive bucket (49 trades, +0.167). The 1.0 % buffer moved every trade into `1-2` / `>=2`, cut `avg_cost_r` to 0.0604 / 0.0567 / 0.0466 (sizing-2), SL losers to -1.074 / -1.069 / -1.057, win rate to 0.3846 / 0.3719 / 0.4136 (champion 0.1842 / 0.2301 / 0.2903) and search net avg R to -0.1853 / -0.1728 / -0.0120 — above the champion + 0.05 on all three TFs — yet the bootstrap lower bound stayed <= 0 (-0.0691 / -0.0954 / -0.1464). The price: RR_LT_MIN rose (sizing-1 539 / 644 / 556 vs champion 226 / 324 / 392; share of ARMED+RR_LT_MIN 0.451 / 0.531 / 0.430 vs 0.189 / 0.267 / 0.303) and `median_bars_held` of losers went from 6.5 / 6 / 9 to 66 / 64.5 / 20.5 bars, so the wider stop also holds losers longer. For iteration 2 the loss-analyst should look at the e1 axis between 0.5 x ATR and a flat 1.0 % (a minimum-risk floor rather than a flat buffer, or the buffer scaled to the measured fee), and at e2-trade-mgmt on the held-longer losers (sizing-2 15m MAX_HOLD 19 trades / 14 winners, BE 6). H-e1-i1-seed-1 as tested (buffer_pct 1.0 on wick_4h) is now in the ledger as not promoted; a repeat needs the loss-analyst to cite this new evidence.

2. **c2-fvg-ob-2 at 5m was the closest run to promotion** (only "bootstrap ... -0.0353 <= 0"; search -0.1012 vs champion -0.3946, validation +0.0498 vs -0.0063, n 354 / 109). Its predicted funnel moves happened on the pin_fvg_touch base: RR_LT_MIN 577 / 483 / 186 vs 1290 / 942 / 311, RR_LT_MIN share 0.345 / 0.395 / 0.482 vs 0.806 / 0.815 / 0.845, MISSED/ARMED 0.186 / 0.196 / 0.220 vs 0.386 / 0.336 / 0.421, FILLED/ARMED 0.766 / 0.764 / 0.700 vs 0.595 / 0.650 / 0.544, NO_TARGET 104 / 72 / 21 vs 176 / 140 / 39. Its losses: SL 385 / 259 / 65 losers at -1.117 / -1.104 / -1.069; `reached_1r_then_lost` 121 (0.3111) / 89 (0.3384) / 12 (0.1818); winners come mostly from MAX_HOLD (44 trades / 40 winners at 3m, 42 / 38 at 5m, 16 / 15 at 15m) rather than TP2 (42 / 24 / 8) — the liquidity targets are reached less often than the 36 h hold expires in profit, which points at e2-trade-mgmt (max_hold_h / runner handling) and at the `0.25-0.5` risk bucket (5m: 37 trades, net avg -0.830) as an e1-sizing pairing. 15m `by_dir`: long 56 trades net avg +0.1351, short 41 trades -0.0502.

3. **c2-fvg-ob-1 (pre_choch_fvg on sweep_1h)** did what its brief predicted on the funnel — MISSED/ARMED 0.318 / 0.337 / 0.340 vs sweep_1h 0.418 / 0.414 / 0.446, FILLED/ARMED 0.679 / 0.652 / 0.629 vs 0.581 / 0.582 / 0.539, NO_FVG 2119 / 2125 / 1508 — and improved on its own base at 3m and 15m (search -0.2269 / -0.2346 / +0.0227 vs sweep_1h -0.3305 / -0.2114 / -0.1476), but not against the wick_4h champion. Its `same_day_multi_symbol_losers` share is the highest of the iteration: 188 losers (0.4292) at 3m, 96 (0.3504) at 5m — correlated same-day losses across symbols, evidence for an s3-regime / e3-guardian hypothesis (a same-day or same-direction cap) rather than another zone change.

4. **s2-levels (Tier-3 pool) did not move its target key and worsened 3m / 5m.** `reached_1r_then_lost` loss_share 0.3974 / 0.3246 / 0.3125 (levels-1) and 0.4667 / 0.3958 / 0.2634 (levels-2) vs champion 0.3871 / 0.3448 / 0.3333; TP1 exits 2 / 2 / 8 and 2 / 1 / 2 vs 3 / 5 / 7. RR_LT_MIN did fall (86 / 165 / 306 and 245 / 247 / 250 vs 226 / 324 / 392) but ARMED rose (1110 / 1047 / 988 and 951 / 965 / 1044) and win rate fell (0.1702 / 0.1857 / 0.2941 and 0.1133 / 0.1312 / 0.2734). levels-2 3m holds 82 trades with risk `<0.25` at net avg -1.389. Both are now ledger entries tested-not-promoted on the wick_4h base; the pool extension should be dropped from the iteration-2 pool unless a loss-analyst cites new evidence, and any further s2 idea should start from the e1-sized stop (the pool's R:R problem is a stop-size problem).

5. **Bases for iteration 2 (rule 4, no merge exists).** `old` = `recipes/wick_4h.yaml` on every TF. `new` = the best seed recipe: by search net avg R, e1-i1-c2-fvg-ob-2 at 15m (+0.0568, n 97) and 5m (-0.1012, n 354), e1-i1-e1-sizing-2 at 3m (-0.1853, n 104); c2-fvg-ob-1 15m (+0.0227, n 195) is the other positive search run. The loss-analyst on each TF champion decides the hypothesis pool; the three loss signals above (sub-0.5 % risk cost, MAX_HOLD-dominated winners on the liquidity-target recipe, same-day multi-symbol losers) belong to e1-sizing, e2-trade-mgmt and s3-regime / e3-guardian respectively, three different domains, none active as e1 / c2 / s2 this iteration except e1.