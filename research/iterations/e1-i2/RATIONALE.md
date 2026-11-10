## Hypotheses

Improve iteration e1-i2 (workflow research-judge, spec §2.4 item 2 / §2.5). Pool = the 5m loss-analyst's three hypotheses (`research/iterations/e1-i2/propose.json`; all three were kept, `dropped: []`). Bases per orchestrator rule 4: `old` = the TF champion `recipes/wick_4h.yaml` (2f7ff8bf04e4); `new` = `recipes/gen/e1-i1-c2-fvg-ob-2.yaml` (1280269ec1f5), the best seed recipe of iteration 1 (iteration 1 produced no comparator merge: `merged: null` on all three TFs). One new part this iteration (`parts: ["min_risk_pct"]`, part-engineer). Five challengers in `recipes/gen/e1-i2-*.yaml` (`meta` of each file), run on 3m / 5m / 15m = 15 runs (`research/runs/batch-e1-i2-c1-patterns-1-15.json`, 15 written, 0 failed).

| Hypothesis | Domain agent | loss_share (loss-analyst, 5m champion search split) | Base | Challenger (hash) | Change (`python -m u2algo diff` vs base) |
|---|---|---|---|---|---|
| H-e1-i2-5m-1 | e1-sizing | 0.7011 (`by_risk_pct` `<0.25` n 20 net avg -1.2372 + `0.25-0.5` n 53 net avg -0.6159; `0.5-1` +0.0053, `1-2` +0.9180) | wick_4h | e1-i2-e1-sizing-1 (b08932acb30f) | new filter part: `filters.min_risk_pct null -> 0.5` — skip at arming when \|entry - sl\| * 100 / entry < 0.5 (funnel key RISK_LT_MIN). |
| H-e1-i2-5m-1 | e1-sizing | same | e1-i1-c2-fvg-ob-2 | e1-i2-e1-sizing-2 (39b39faeef6a) | `filters.min_risk_pct: null -> 0.5` (only field; diff shows 2 differences incl. `name`). |
| H-e1-i2-5m-3 | c1-patterns | 0.4253 (`never_worked` 37 losers, median mfe_r 0.0, median bars_held 1) | wick_4h | e1-i2-c1-patterns-1 (e7366c9d4b6f) | `trigger.wick_mult: 1.5 -> 2.0` (reference 2:1 rejection wick / body, c1-patterns.md). Expected: SEEN / ARMED down, never_worked loss_share down. |
| H-e1-i2-5m-3 | c1-patterns | same (new base `never_worked` 96 losers, 0.365) | e1-i1-c2-fvg-ob-2 | e1-i2-c1-patterns-2 (9e70df3a2882) | `trigger.wick_mult: 1.5 -> 2.0` on the 1h pin bar (only field). Expected: PINS / SEEN / ARMED down, never_worked down. |
| H-e1-i2-5m-2 | s2-levels | 0.5747 (avg net R falls with TP1 R:R: 1.5-2 n 25 -0.0334, 2-3 n 31 -0.2247, 3-5 n 27 -0.5384, >=5 n 30 -0.7418; 22 of 30 reached-1R losers had TP1 >= 3R) | wick_4h only | e1-i2-s2-levels-1 (75f9a3661029) | `tp.pick: first_meeting_rr -> nearest_strict`, `tp.min_rr` 1.5 unchanged. One challenger: the new base already uses `nearest_strict`. Expected: RR_LT_MIN up from 324, search n down from 113, reached_1r_then_lost loss_share (0.3448) down. The loss-analyst itself noted the overlap with H-e1-i2-5m-1 ("unlikely to pass alone"). |

Champions at the start of the iteration (`research/champions.json`): 3m / 5m / 15m = `recipes/wick_4h.yaml` (2f7ff8bf04e4), runs `docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__{3m,5m,15m}.json`; search net avg R -0.5298 (n 76) / -0.3946 (n 113) / -0.1291 (n 186); validation net avg R -0.1441 / -0.0063 / -0.2029. All 15 runs: `costs fills`, `fill_rule through`, `uses_kronos false`. The run JSONs I opened (e1-i2-e1-sizing-2 5m / 15m, e1-i2-e1-sizing-1 5m, e1-i2-c1-patterns-2 5m) have `splits` = `['search', 'validation']` only — no holdout key.

## Results

Rows copied from the backtest-analyst gate table / comparator rows / `research/iterations/e1-i2/batch.log`. One run passed the numeric gate and was audited; every other row carries the gate's default `OK` (not audited).

| Recipe | TF | Search n / net avg R | Validation n / net avg R | Auditor | Promote |
|---|---|---|---|---|---|
| e1-i2-c1-patterns-1 | 3m | 65 / -0.3436 | 10 / +0.5137 | OK (default, not audited) | no |
| e1-i2-c1-patterns-1 | 5m | 102 / -0.4346 | 24 / -0.0772 | OK (default, not audited) | no |
| e1-i2-c1-patterns-1 | 15m | 174 / -0.2176 | 49 / -0.0980 | OK (default, not audited) | no |
| e1-i2-c1-patterns-2 | 3m | 392 / -0.1591 | 129 / -0.1281 | OK (default, not audited) | no |
| e1-i2-c1-patterns-2 | 5m | 271 / -0.0896 | 90 / +0.1709 | OK (default, not audited) | no |
| e1-i2-c1-patterns-2 | 15m | 83 / -0.0274 | 18 / -0.0789 | OK (default, not audited) | no |
| e1-i2-s2-levels-1 | 3m | 68 / -0.4649 | 14 / -0.0610 | OK (default, not audited) | no |
| e1-i2-s2-levels-1 | 5m | 89 / -0.4857 | 21 / +0.2115 | OK (default, not audited) | no |
| e1-i2-s2-levels-1 | 15m | 95 / -0.0911 | 34 / -0.2010 | OK (default, not audited) | no |
| e1-i2-e1-sizing-1 | 3m | 17 / -0.6144 | 0 / n/a | OK (default, not audited) | no |
| e1-i2-e1-sizing-1 | 5m | 40 / +0.3198 | 5 / +0.0651 | OK (default, not audited) | no |
| e1-i2-e1-sizing-1 | 15m | 150 / -0.0892 | 43 / -0.2083 | OK (default, not audited) | no |
| e1-i2-e1-sizing-2 | 3m | 435 / -0.2183 | 142 / -0.1438 | OK (default, not audited) | no |
| **e1-i2-e1-sizing-2** | **5m** | **318 / -0.0198** | **101 / +0.1250** | **WARN** (overfit-auditor) | **yes** |
| e1-i2-e1-sizing-2 | 15m | 96 / +0.0698 | 22 / +0.4523 | OK (default, not audited) | no |

Overfit-auditor verdict for `research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json` (quoted): "WARN: 4 symbols carry the gain; dropping LINK, TRX, SOL and BTC leaves the challenger at -0.1949 vs the champion's -0.148. Also 17 fields differ from the champion, and the min_risk_pct part is new this epoch with its 0.5 threshold picked on the search split. No BLOCK criterion fires." `per_symbol.*.search` of that run: LINKUSDT n 38 net avg +0.7713 (net total +29.3076), SOLUSDT 44 / +0.1398, TRXUSDT 16 / +0.0896, BCHUSDT 31 / +0.0127; the other six symbols are negative (XRPUSDT 27 / -0.5414, BNBUSDT 27 / -0.2682, BTCUSDT 29 / -0.2050, ETHUSDT 34 / -0.1982, DOGEUSDT 37 / -0.1861, ADAUSDT 35 / -0.0613).

Comparator (reference = TF champion `wick_4h` on every TF). Trade overlap with the champion (search): the two `min_risk_pct` challengers on wick_4h are pure subsets of the champion — e1-sizing-1 shared 40 / challenger_only 0 / reference_only 73 at 5m (reference_only net R -57.3843; shared +12.7937), 17 / 0 / 59 at 3m, 150 / 0 / 36 at 15m; s2-levels-1 is a subset too (68 / 0 / 8, 89 / 0 / 24, 95 / 0 / 91); c1-patterns-1 shares 60 / 97 / 163 trades with 5 / 5 / 11 of its own; c1-patterns-2 and e1-sizing-2 share 0 trades with the champion on every TF (pin_sweep 1h family vs htf_wick 4h), so their bootstrap compares two disjoint trade sets. Merges written: 3m `recipes/gen/e1-i2-comparator-1.yaml` (base e1-i2-c1-patterns-2 + `filters.min_risk_pct` from e1-i2-e1-sizing-2); 5m `recipes/gen/e1-i2-comparator-2.yaml` (base e1-i2-e1-sizing-1 + the 17 c1-patterns-2 fields); 15m `merged: null`. `python -m u2algo diff recipes/gen/e1-i2-comparator-1.yaml recipes/gen/e1-i2-comparator-2.yaml` → "1 difference(s): name" and both print hash 91285028e8f5: the two merges are the same recipe (= e1-i2-e1-sizing-2 with `trigger.wick_mult 1.5 -> 2.0`), so iteration 3 needs one merge backtest, not two.

## Decision

Gate = `u2algo.research.gate.decide` (spec §2.5): search n >= 30, validation n >= 15, search net avg R >= champion + 0.05, validation net avg R > champion, bootstrap 5 % quantile of (challenger - champion) search net avg R > 0, auditor != BLOCK; per TF the promoted run with the highest search net avg R becomes champion. The gate decided; this rationale explains, it does not argue.

**3m — champion kept: `recipes/wick_4h.yaml` (2f7ff8bf04e4).** No run passed the numeric gate, none audited. Reasons:
- e1-i2-c1-patterns-1: "validation n 10 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3722 <= 0"
- e1-i2-c1-patterns-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0502 <= 0"
- e1-i2-s2-levels-1: "validation n 14 < 15"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4969 <= 0"
- e1-i2-e1-sizing-1: "search n 17 < 30"; "validation n 0 < 15"; "search net avg R -0.6144 < champion -0.5298 + 0.05 margin"; "validation net avg R n/a <= champion -0.1441"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.7430 <= 0"
- e1-i2-e1-sizing-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1054 <= 0"

**5m — new champion: `recipes/gen/e1-i2-e1-sizing-2.yaml` (39b39faeef6a), run `research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json`** — the only promoted run on 5m (search net avg R -0.0198). Audited run, gate re-run with the auditor's verdict:

```
.venv/Scripts/python -m u2algo gate --challenger research/runs/e1-i2-e1-sizing-2__39b39faeef6a__5m.json --champion docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__5m.json --auditor WARN
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 318 >= 30", "champion entry_tf '5m' == challenger '5m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 101 >= 15", "search net avg R -0.0198 >= champion -0.3946 + 0.05 margin", "validation net avg R +0.1250 > champion -0.0063", "bootstrap 5% quantile of (challenger - champion) search net avg R +0.0325 > 0"]}
```

WARN is not BLOCK, so the auditor's criterion holds and the verdict stands for its run; the WARN text (symbol concentration, 17 differing fields, threshold picked on the search split) is recorded above and feeds ## Next, it does not change the decision. The other 5m runs:
- e1-i2-c1-patterns-1: "search net avg R -0.4346 < champion -0.3946 + 0.05 margin"; "validation net avg R -0.0772 <= champion -0.0063"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4364 <= 0"
- e1-i2-c1-patterns-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0386 <= 0"
- e1-i2-s2-levels-1: "search net avg R -0.4857 < champion -0.3946 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4933 <= 0"
- e1-i2-e1-sizing-1: "validation n 5 < 15" (its only failing criterion; search +0.3198 on n 40 cleared the margin and the bootstrap, but the filter keeps 40 of the champion's 113 search trades and 5 of its 27 validation trades)

**15m — champion kept: `recipes/wick_4h.yaml` (2f7ff8bf04e4).** No run passed the numeric gate, none audited. Reasons:
- e1-i2-c1-patterns-1: "search net avg R -0.2176 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3734 <= 0"
- e1-i2-c1-patterns-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2899 <= 0"
- e1-i2-s2-levels-1: "search net avg R -0.0911 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3504 <= 0"
- e1-i2-e1-sizing-1: "search net avg R -0.0892 < champion -0.1291 + 0.05 margin"; "validation net avg R -0.2083 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2703 <= 0"
- e1-i2-e1-sizing-2: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1747 <= 0" (search +0.0698 / validation +0.4523 both above the champion; the disjoint-set bootstrap on n 96 vs 186 was not reliably above zero)

Outcome: 1 of 15 runs promoted (e1-i2-e1-sizing-2 at 5m, auditor WARN); 3m and 15m stay on the epoch-0 `wick_4h` baseline. Of the 14 failures, 5 failed on the bootstrap criterion alone (c1-patterns-2 3m / 5m / 15m, e1-sizing-2 3m / 15m) and 1 on validation n alone (e1-sizing-1 5m).

## Next

Search-split loss facts (`python -m u2algo losses`, funnel from the run JSONs):

1. **H-e1-i2-5m-1 (min_risk_pct) confirmed on the new base, not on the old.** On e1-i1-c2-fvg-ob-2 → e1-i2-e1-sizing-2 at 5m: funnel RISK_LT_MIN 132, ARMED 655 (base 741), FILLED 508 (566), RR_LT_MIN 442; `by_risk_pct` `0.25-0.5` went from 37 trades / 5 winners / net avg -0.8299 to 0, the other buckets are unchanged (`0.5-1` 143 / 41 / +0.0972, `1-2` 142 / 34 / -0.1606, `>=2` 33 / 11 / +0.0795); avg_cost_r 0.0937 → 0.0807; gross avg_r -0.0076 → +0.0609; never_worked 96 (0.365) → 91 (0.3922), reached_1r_then_lost 89 (0.3384) → 73 (0.3147). On wick_4h the same 0.5 floor removes most of the sample: 5m n 40 (RISK_LT_MIN 791, ARMED 295 vs 888, FILLED 53 vs 162), 3m n 17 (champion `<0.25` 29 trades at avg_cost_r 0.6213), 15m n 150 of 186 — the champion's stops at 3m / 5m are mostly below 0.5 % of price, so the filter is not a usable fix for wick_4h on the fast TFs (validation n 0 / 5). Ledger after this iteration: `min_risk_pct 0.5` tested-not-promoted on wick_4h at all three TFs and on the new base at 3m / 15m.

2. **The new 5m champion's losses (e1-i2-e1-sizing-2 5m, n 318, 86 winners / 232 losers, net total -6.2888).** SL 228 losers (net total -248.1666); never_worked 91 (0.3922), reached_1r_then_lost 73 (0.3147); `same_day_multi_symbol_losers` 30 groups / 70 losers (0.3017) — the largest correlated-loss share of any champion so far (wick_4h 5m 0.1954) and the s3-regime / e3-guardian signal (same-day or same-direction cap) already named in e1-i1 ## Next item 3. `by_risk_pct`: the `1-2` bucket is now the loss (142 trades, 34 winners, net avg -0.1606) while `0.5-1` (+0.0972) and `>=2` (+0.0795) are positive — so a higher floor is not the next e1 move; the loss sits in the middle of the risk range. Winners: MAX_HOLD 39 trades / 35 winners (net total +84.6995) ≈ TP2 23 / 23 (+88.1871) and TP1 17 (+53.4736); median bars_held winners 317.5 vs losers 33.0 — the liquidity targets are reached less often than the 36 h hold expires in profit, the e2-trade-mgmt pattern (max_hold_h / runner handling / BE timing) from e1-i1 item 2, still untested. `by_dir` long 162 / -0.0385 vs short 156 / -0.0003; `bias_1d` is off on this recipe (`filters.bias_1d` removed from pin_fvg_touch lineage). The WARN's symbol concentration (LINKUSDT +29.3076 of the pool; XRPUSDT -14.6171) is per-symbol search evidence for the loss-analyst, not a per-symbol tuning target (a symbol filter would be the overfit the auditor warned about).

3. **H-e1-i2-5m-3 (wick_mult 2.0) falsified on both bases at 5m.** Old base: SEEN 3190 → (patterns-1) search n 102 vs 113, net -0.4346 vs -0.3946, never_worked 36 losers (0.45) vs 37 (0.4253) — the share went up, not down. New base: PINS 107517 vs 132910, SEEN 10225 vs 12601, ARMED 583 vs 741 (down as predicted) but never_worked 70 (0.35) vs 96 (0.365) is flat and search -0.0896 vs -0.1012 (n 271 vs 354) did not clear the bootstrap (-0.0386). Both are ledger entries tested-not-promoted; drop from the iteration-3 pool unless the loss-analyst cites new evidence. Note the comparator merge (91285028e8f5) carries `wick_mult 2.0` on top of the new champion, so iteration 3's merge backtest tests "sizing-2 + 2.0" against sizing-2 itself at 5m — the comparator rule wrote it; the gate will say whether the ratio adds anything on the promoted base.

4. **H-e1-i2-5m-2 (nearest_strict on wick_4h) falsified.** 5m: n 89 vs 113 (down as predicted), but reached_1r_then_lost 28 losers (0.3889) vs 30 (0.3448) went up, never_worked 31 (0.4306), net -0.4857 vs -0.3946; `by_risk_pct` `<0.25` 18 / -1.1933 and `0.25-0.5` 41 / -0.8348 — the loss-analyst's own reading held: far TP1 was a symptom of the sub-0.5 % stop, not a target-choice problem. Ledger: tested-not-promoted on wick_4h at all three TFs; the s2 axis on wick_4h is now exhausted (pool, source_tf, pick) and should not return without a new loss signal.

5. **15m is the TF closest to a positive champion but keeps wick_4h.** e1-i2-e1-sizing-2 15m: search +0.0698 (n 96), validation +0.4523 (n 22), failed only the bootstrap (-0.1747) with 0 shared trades vs the champion's 186; losses never_worked 23 (0.3538), reached_1r_then_lost 11 (0.1692), same_day 8 (0.1231); RISK_LT_MIN only 11 at 15m (the floor barely binds there). wick_4h 15m champion losses: `by_dir` long 120 trades / 31 winners / net avg -0.2298 vs short 66 / 23 / +0.0539; `by_risk_pct` `0.5-1` 89 trades / -0.2422 (largest bucket) vs `1-2` 49 / +0.1666 and `>=2` 12 / +0.0007; e1-i2-e1-sizing-1 15m shows the 0.5 floor removed only 36 trades (`0.5-1` / `1-2` / `>=2` identical to the champion). The 15m loss-analyst should look at the long-side losses (s3-regime / HTF bias, since `bias_1d` is already on) and at whether the risk floor that matters at 15m is 1.0, a different value from the ledgered 0.5 — a hypothesis it must support with its own evidence, not this note.

6. **3m stays the hardest TF.** e1-i2-e1-sizing-2 3m: n 435, net -0.2183, SL 331 losers, `>=2` 29 trades / -0.7037, `0.5-1` 240 / -0.2336, same_day 41 groups / 95 losers (0.2844), median bars_held winners 342 vs losers 46; c1-patterns-2 3m is similar (n 392, -0.1591, same_day 0.2649). wick_4h at 3m has 29 of 76 trades below 0.25 % risk (avg_cost_r 0.6213) and cannot carry a risk floor (n 17). The 3m pool should come from the pin_sweep lineage (e1-i2-e1-sizing-2 3m / the merge), where the correlated same-day losses are the largest named loss.

7. **Bases for iteration 3 (rule 4).** `old` = the TF champion recipe: 5m `recipes/gen/e1-i2-e1-sizing-2.yaml` (39b39faeef6a) once `finish-iteration` records the promotion, 3m / 15m `recipes/wick_4h.yaml`. `new` = the comparator merge `recipes/gen/e1-i2-comparator-1.yaml` (= `e1-i2-comparator-2.yaml`, both 91285028e8f5; one backtest). Domain agents active this iteration: e1-sizing (second iteration in a row), c1-patterns, s2-levels; the loss signals above belong to e3-guardian / s3-regime (same-day multi-symbol losers 0.3017 on the new 5m champion), e2-trade-mgmt (MAX_HOLD-dominated winners, median hold 317.5 bars) and, on 15m, the long-side / bias axis — three domains not active in e1-i2, which rule 3 favours when loss shares are close. The three TF loss-analysts (5m on the new champion run, 3m / 15m on the wick_4h baselines plus the e1-i2 runs as supporting evidence) decide the pool.