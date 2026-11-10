# e2-i1 — seed iteration of epoch 2 (research-judge)

## Hypotheses

Seed mode: three domain agents from three groups (structure / confirmation / execution), hypothesis ids from the `meta` of `recipes/gen/e2-i1-*.yaml`.

| id | agent | base | change | recipes (hash) | parts |
|---|---|---|---|---|---|
| H-e2-i1-seed-1 | s3-regime | e1-i2-e1-sizing-2 (5m champion, lineage pin_fvg_touch) | new `filters.kronos` directional gate: a setup arms only if sign(Kronos forecast move, pred_len 24, lookback 256, sample_count 1, seed 1) == dir and abs(move) >= min_move_pct. Variant a: tf 1h, min_move_pct 0.28; variant b: tf 4h, min_move_pct 0.69. Evidence cited in the recipe: `losses` on the 5m champion -> by_bias_1d.none n 318 of 318 (no setup of the family is gated by any direction/regime rule). | e2-i1-s3-regime-1 (de35968eadf8), e2-i1-s3-regime-2 (55f4c65d3ced) | existing part `kronos` (runs in `research/runs-kronos/`, uses_kronos true -> tracks 3m-kronos / 5m-kronos / 15m-kronos, no champion) |
| H-e2-i1-seed-2 | c3-po3 | sweep_1h (anchor, 3232a3fd1675) | Po3 as the setup: trigger.kind `asian_range_sweep` (Asian range [0,8) UTC swept by a closed trigger.tf bar in [8,13) UTC whose close is back inside, §4.2 reversal reading), `filters.session_utc {8, 21}`, `lifecycle.close_at_utc_h 21` (exit why SESSION_END). Kept from the anchor: structure choch window_h 12, entry choch_ob, sl min_ext_zone 0.10, tp first_meeting_rr pool [OB, BB, FVG, HTF_LIQ, LIQ, EQ] min_rr 1.5, bias_1d {len 25}. -1 keeps trigger.tf 1h, -2 uses trigger.tf 15m. Recipe's own KILL: "16-24 stays negative with the clock exit on -> the NY-distribution premise is false for these 10 coins; the family is ledgered as tested, not tuned." | e2-i1-c3-po3-1 (a9d1e94cd6d9), e2-i1-c3-po3-2 (d8218be67ba0) | two new parts: `asian_range_sweep`, `close_at_utc_h` |
| H-e2-i1-seed-3 | e3-guardian | e1-i2-e1-sizing-2 (5m champion) | cross-symbol same-direction concentration cap `lifecycle.max_open_same_dir` (funnel CONCENTRATED): -1 cap 2 (reference line 444 "Max 2 trades same direction"), -2 cap 1 (line 439 "Long BTC + Long ETH + Long ALT = 1 BET"). Evidence cited: 5m champion same_day_multi_symbol_losers groups 30 / losers 70 / loss_share 0.3017. The recipes' in-sample preview already predicted "ledgered as tested, not promoted" (refused fills net positive). | e2-i1-e3-guardian-1 (5555bbdb609d), e2-i1-e3-guardian-2 (20b447761faf) | one new part: `max_open_same_dir` |

Champions at the start of the iteration: 3m e1-i6-s3-regime-2 (de3f5dd33897, search net avg R -0.0355), 5m e1-i2-e1-sizing-2 (39b39faeef6a, -0.0198), 15m wick_4h (2f7ff8bf04e4, -0.1291); the three Kronos tracks had no champion. Comparator merge: none (`merged: null` on every TF).

## Results

Rows copied from the gate / comparator output (costs `fills`, fill_rule `through` on every run). Auditor: no run was audited this iteration (verdict list empty; gate run at the auditor's default OK).

| recipe | TF | track | search n / net avg R | validation n / net avg R | auditor | promote |
|---|---|---|---|---|---|---|
| e2-i1-s3-regime-1 | 3m | 3m-kronos | 27 / +0.0240 | 27 / -0.3225 | none (default OK) | no |
| e2-i1-s3-regime-1 | 5m | 5m-kronos | 20 / +0.1697 | 22 / -0.0309 | none (default OK) | no |
| e2-i1-s3-regime-1 | 15m | 15m-kronos | 5 / -0.2806 | 7 / +0.5756 | none (default OK) | no |
| e2-i1-s3-regime-2 | 3m | 3m-kronos | 21 / -0.3245 | 26 / -0.2582 | none (default OK) | no |
| e2-i1-s3-regime-2 | 5m | 5m-kronos | 16 / -0.0001 | 24 / +0.5680 | none (default OK) | no |
| e2-i1-s3-regime-2 | 15m | 15m-kronos | 6 / -0.2998 | 6 / +1.2211 | none (default OK) | no |
| e2-i1-c3-po3-1 | 3m | 3m | 1141 / -0.2674 | 362 / -0.3104 | none (default OK) | no |
| e2-i1-c3-po3-1 | 5m | 5m | 978 / -0.2418 | 298 / -0.2752 | none (default OK) | no |
| e2-i1-c3-po3-1 | 15m | 15m | 502 / -0.1404 | 161 / -0.1240 | none (default OK) | no |
| e2-i1-c3-po3-2 | 3m | 3m | 1135 / -0.2475 | 365 / -0.2882 | none (default OK) | no |
| e2-i1-c3-po3-2 | 5m | 5m | 919 / -0.2144 | 283 / -0.2770 | none (default OK) | no |
| e2-i1-c3-po3-2 | 15m | 15m | 461 / -0.1245 | 143 / -0.1230 | none (default OK) | no |
| e2-i1-e3-guardian-1 | 3m | 3m | 427 / -0.2048 | 136 / -0.1291 | none (default OK) | no |
| e2-i1-e3-guardian-1 | 5m | 5m | 308 / -0.0387 | 101 / +0.1250 | none (default OK) | no |
| e2-i1-e3-guardian-1 | 15m | 15m | 95 / +0.0816 | 22 / +0.4523 | none (default OK) | no |
| e2-i1-e3-guardian-2 | 3m | 3m | 377 / -0.1889 | 113 / -0.0791 | none (default OK) | no |
| e2-i1-e3-guardian-2 | 5m | 5m | 274 / -0.0307 | 90 / +0.2009 | none (default OK) | no |
| e2-i1-e3-guardian-2 | 15m | 15m | 90 / +0.0588 | 22 / +0.4523 | none (default OK) | no |

Comparator overlap (search split, vs the TF champion):
- 5m guardian runs are pure subsets of the champion: guardian-1 shared 308 / challenger_only 0 / reference_only 10 (reference_only net R +5.6249); guardian-2 shared 274 / challenger_only 0 / reference_only 44 (reference_only net R +2.1209). The refused fills were net positive on both caps.
- 15m guardian runs share 0 trades with wick_4h (challenger_only 95 / 90, reference_only 186 with net R -24.0120): they are the pin_fvg_touch lineage at 15m, not a variation of wick_4h.
- po3 runs share 1-2 trades with each champion (e.g. 15m po3-1 shared 2 / challenger_only 500 / reference_only 184): a new family, no lineage overlap.

## Decision

No run was audited, so every decision is the numeric gate's; the gate (`u2algo.research.gate.decide`) promotes nothing. Champions after e2-i1: 3m e1-i6-s3-regime-2, 5m e1-i2-e1-sizing-2, 15m wick_4h unchanged; 3m-kronos, 5m-kronos, 15m-kronos stay without a champion.

**3m-kronos (no champion):**
- e2-i1-s3-regime-1 3m: `promote false` — "search n 27 < 30".
- e2-i1-s3-regime-2 3m: `promote false` — "search n 21 < 30".

**5m-kronos (no champion):**
- e2-i1-s3-regime-1 5m: `promote false` — "search n 20 < 30".
- e2-i1-s3-regime-2 5m: `promote false` — "search n 16 < 30".

**15m-kronos (no champion):**
- e2-i1-s3-regime-1 15m: `promote false` — "search n 5 < 30".
- e2-i1-s3-regime-2 15m: `promote false` — "search n 6 < 30".

**3m (champion e1-i6-s3-regime-2, search -0.0355 / validation +0.0368):**
- e2-i1-c3-po3-1: `promote false` — "search net avg R -0.2674 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3104 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3869 <= 0".
- e2-i1-c3-po3-2: `promote false` — "search net avg R -0.2475 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.2882 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3751 <= 0".
- e2-i1-e3-guardian-1: `promote false` — "search net avg R -0.2048 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1291 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3611 <= 0".
- e2-i1-e3-guardian-2: `promote false` — "search net avg R -0.1889 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0791 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3510 <= 0".

**5m (champion e1-i2-e1-sizing-2, search -0.0198 / validation +0.1250):**
- e2-i1-c3-po3-1: `promote false` — "search net avg R -0.2418 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.2752 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4202 <= 0".
- e2-i1-c3-po3-2: `promote false` — "search net avg R -0.2144 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.2770 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3814 <= 0".
- e2-i1-e3-guardian-1: `promote false` — "search net avg R -0.0387 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.1250 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2740 <= 0".
- e2-i1-e3-guardian-2: `promote false` — "search net avg R -0.0307 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2764 <= 0".

**15m (champion wick_4h, search -0.1291 / validation +0.1250 is the 5m figure; 15m champion validation is the gate's reference):**
- e2-i1-c3-po3-1: `promote false` — "search net avg R -0.1404 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2341 <= 0".
- e2-i1-c3-po3-2: `promote false` — "search net avg R -0.1245 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2271 <= 0".
- e2-i1-e3-guardian-1: `promote false` — "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1523 <= 0" (the only failed criterion: search +0.0816 clears -0.1291 + 0.05 and validation +0.4523 clears the champion, but with search n 95 against the champion's 186 non-overlapping trades the difference is not bootstrap-significant).
- e2-i1-e3-guardian-2: `promote false` — "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1879 <= 0" (same pattern, search +0.0588, n 90).

## Next

What the search-split losses say per family (all numbers from `python -m u2algo losses <run>` and the run funnels):

1. **Po3 (H-e2-i1-seed-2) — the recipe's own KILL criterion fired; ledger as tested, do not tune.** Falsifiable checks on the batch runs: `by_hour_utc.00-08.n = 0` on every TF (met: 15m po3-1 n 0, 15m po3-2 n 0, 5m po3-1 n 0); `16-24.avg_net_r > 0` with the clock exit on (NOT met: 15m po3-1 16-24 n 102 avg_net_r -0.0325, 15m po3-2 n 83 -0.0059, 5m po3-1 n 50 -0.0499); `median_bars_held.losers < 9.0` at 15m (met, 5.0 on both, but because losers are stopped fast, not because they are managed); search net avg R above champion + 0.05 (NOT met on any TF). The loss driver is not the exit clock but the manipulation-window entry: 15m po3-1 `by_why.SL` n 261 loss_share 0.8474 avg_net_r -1.1360 while `SESSION_END` exits are net positive (n 152, avg_net_r +0.3585, net_total_r +54.4913); `by_hour_utc.08-16` carries n 400 of 502 with avg_net_r -0.1679 and loss_share 0.8377; `never_worked` loss_share 0.4838; `same_day_multi_symbol_losers` groups 59 / losers 148 / loss_share 0.4805 (the Asian-range sweep fires on many coins on the same day — correlated losers). Longs are worse than shorts (15m po3-1 long avg_net_r -0.1489 vs short -0.1268; 5m po3-1 long -0.3173 vs short -0.0906). Funnel (15m po3-1): SEEN 12666, NO_MANIPULATION 7188, COUNTER_BIAS 6223, MISSED 935, REPLACED 1108. The deferred ASIAN_OPP tp-pool member is moot: the losses are SL-side, not target-side (RR_LT_MIN 50). Recommendation for i2: no Po3 follow-up on these bases; the two new parts stay available.

2. **Concentration cap (H-e2-i1-seed-3) — the refused fills were winners; ledger as tested.** 5m: CONCENTRATED 10 (cap 2) / 64 (cap 1) in the funnel; comparator reference_only net R +5.6249 (cap 2, 10 trades) and +2.1209 (cap 1, 44 trades), kept-set net avg R -0.0387 / -0.0307 vs champion -0.0198; `same_day_multi_symbol_losers.loss_share` fell 0.3017 -> 0.2876 (cap 2) -> 0.165 (cap 1) but at the price of positive expectancy, exactly as the recipes' in-sample preview predicted. The surviving 5m loss block on both guardian runs is the evening: guardian-2 5m `by_hour_utc.16-24` n 82 avg_net_r -0.2097 loss_share 0.30, guardian-1 5m 16-24 n 96 -0.2229 loss_share 0.3142 (00-08 is positive on both: +0.1342 n 88 / +0.0478 n 96). The ledger already shows `filters.session_utc {0, 17}` on this exact base (e1-i7-s3-regime-1, 5m search n 232 net avg R +0.0453, not promoted: validation +0.0845 <= champion +0.1250, bootstrap -0.2246 <= 0), so a plain evening cut is tested; only a loss-analyst with new evidence (e.g. a different end hour or a per-direction split of the 16-24 block) may re-open it. Also tested and ledgered: `reached_1r_then_lost` loss_share 0.31 (guardian-2 5m) / 0.3230 (guardian-1 5m) — losers that reached 1R and came back — is the largest unaddressed bucket on the 5m lineage and belongs to e2-trade-mgmt (tp1_at_r / BE timing), which was not active this iteration.

3. **15m: the pin_fvg_touch lineage at 15m is positive but under-powered.** guardian-1/-2 at 15m (search +0.0816 n 95 / +0.0588 n 90, validation +0.4523 n 22) sit above wick_4h (-0.1291) with 0 shared trades and fail only the bootstrap. The ledger shows the same base at 15m in e1-i2 (e1-i2-e1-sizing-2 15m search n 96 net avg R +0.0698, not promoted) — the cap changes nothing at 15m (CONCENTRATED 1 and 7 of FILLED 137). Losses on guardian-1 15m: SL n 63 loss_share 0.9844; `by_hour_utc.08-16` n 31 avg_net_r -0.2037 while 00-08 (+0.2462, n 31) and 16-24 (+0.1951, n 33) are positive; `by_symbol` losers concentrate on BTCUSDT (n 11, -0.3826), LINKUSDT (n 10, -0.3359), ADAUSDT (n 9, -0.3063); MAX_HOLD exits are winners (n 16, avg_net_r +2.1924). For i2 the 15m loss-analyst should decide whether the 08-16 block on this lineage is a hypothesis (it is the opposite of the 5m champion's loss block and has not been tested at 15m); n 95 means any 15m challenger of this lineage will keep failing the bootstrap unless it adds trades rather than removing them.

4. **Kronos gate (H-e2-i1-seed-1) — the n shortfall is structural, not a threshold choice.** At 5m the funnel shows KRONOS_EARLY 486 vs KRONOS_VETO 50 (variant a) / 51 (variant b) of TAKEN 690; at 3m KRONOS_EARLY 687 vs VETO 74 / 77 of TAKEN 344... (3m: TAKEN 344, KRONOS_EARLY 687 counts pins before the Kronos search split); at 15m EARLY 150 vs VETO 11 / 12. `u2algo/parts/kronos_filter.py` defines KRONOS_EARLY as setups before `FORECAST_FROM_MS` (the Kronos search split start 2025-09-01 minus the 10-day warm-up): the Kronos track scores a far shorter window than the normal split, so the base's 42.4 trades per 4 months at 5m (recipe comment) cannot reach n >= 30 under any min_move_pct — the veto removed only 50-77 setups. Identical KRONOS_EARLY counts for the 1h and 4h variants confirm the cut is the split, not the lookback. Signals inside the small samples are mixed (5m variant a search +0.1697 n 20 / validation -0.0309 n 22; variant b search -0.0001 n 16 / validation +0.5680 n 24) and prove nothing at this n. For i2 the s3-regime agent should only propose a Kronos challenger on a base that produces more fills per month inside the Kronos split (a 3m base or a higher-frequency family), or the controller should treat the Kronos tracks as needing a longer split before any gate can pass; raising n by loosening min_move_pct is not supported by these funnels.

5. **Domain rotation for i2 (improve mode).** Active in i1: s3-regime, c3-po3, e3-guardian. The largest unaddressed loss buckets are `reached_1r_then_lost` on the 5m lineage (0.31 / 0.3230) -> e2-trade-mgmt, and the SL-dominated `never_worked` buckets on every family (po3 15m 0.4838, guardian-2 5m 0.41, guardian-1 15m 0.34375) -> s1-structure / c2-fvg-ob entry-quality; prefer those agents over the three used here, subject to the loss-analysts' evidence.
