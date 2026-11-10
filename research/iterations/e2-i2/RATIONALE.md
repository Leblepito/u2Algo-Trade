# e2-i2 — improve iteration 2 of epoch 2 (research-judge)

## Hypotheses

Three hypotheses (ids from the `meta` of `recipes/gen/e2-i2-*.yaml`), each applied to an old base (the TF champion) and a new base (the latest e1-i9 merge of that TF); domain agents s2-levels, e1-sizing, c2-fvg-ob (none of them active in e2-i1, which ran s3-regime / c3-po3 / e3-guardian). One hypothesis needed a new part (`trigger.sweep_vol_mult`, funnel key NO_VOL_SPIKE), written by the part-engineer.

| id | agent | recipe (hash) | base | change | evidence cited in the recipe |
|---|---|---|---|---|---|
| H-e2-i2-15m-1 | s2-levels | e2-i2-s2-levels-1 (da2945cc205a) | wick_4h (15m champion) | `tp.source_tf` entry -> 5m: the TP pool [OB, BB, FVG] is read from the 5m chart as of its last bar closed by the 15m arming bar; pick / min_rr / pool unchanged | wick_4h 15m search n 186, net avg R -0.12909674258941772; far-target losers were removed by tp.max_rr 2.0 (ledger line 129) — this re-targets them instead |
| H-e2-i2-15m-1 | s2-levels | e2-i2-s2-levels-2 (a911f84e32ca) | e1-i9-comparator-3 (wick_4h + sl.buffer_pct 1.5 + be_at_r 0.3) | same single change `tp.source_tf` entry -> 5m | as above, on the merged base |
| H-e2-i2-15m-2 | e1-sizing | e2-i2-e1-sizing-1 (a8c5f0efe7ab) | wick_4h | `sl.buffer_atr` 0.5 -> null, `sl.buffer_pct` null -> 2.0: every stop >= 2 % from the entry | wick_4h 15m: SL n 131 avg_net_r -1.141350436011685, avg_cost_r 0.11887811262932171; 1.5 % run e1-i9-e1-sizing-1 (ledger line 168): n 183, net avg R 0.07945709656656896, by_risk_pct 1-2 n 65 avg_net_r 0.024220823625379962 vs >=2 n 118 avg_net_r 0.10988385708502053. Falsifier: search net avg R > 0.0795 and bootstrap lb > -0.0498 |
| H-e2-i2-15m-2 | e1-sizing | e2-i2-e1-sizing-2 (3ef1ab7edea1) | e1-i9-comparator-3 | `sl.buffer_pct` 1.5 -> 2.0 (be_at_r 0.3 kept) | e1-i9-comparator-3 15m: n 183, avg_net_r 0.04590199405293748; 1-2 % band n 65 avg_net_r 0.03678207563616741 vs >=2 n 118 0.05092567792658202. Falsifier: search net avg R > 0.0459 and the 1-2 % band empty |
| H-e2-i2-3m-1 | c2-fvg-ob | e2-i2-c2-fvg-ob-1 (cd73fa379134) | e1-i6-s3-regime-2 (3m champion) | new part: `trigger.sweep_vol_mult` null -> 2.0 — the 15m sweep candle inside the 1h pin must have volume >= 2.0 x SMA(volume, 20) of the prior 15m bars, else NO_VOL_SPIKE | 3m champion `losses`: never_worked losers 51, loss_share 0.5151515151515151; by_why SL n 99 avg_net_r -1.0976612985234273; reference efloud_reference_videos_analysis.md:309-312 / :364 "volume > 2x average". Falsifier: never_worked loss_share < 0.4805 |
| H-e2-i2-3m-1 | c2-fvg-ob | e2-i2-c2-fvg-ob-2 (e9f820bfa5bb) | e1-i9-comparator-1 (3m merge, sweep_tf 1h, disp_bars 6, single_target) | same `trigger.sweep_vol_mult` 2.0 (sweep = the 1h pin itself, tested against 20 prior 1h bars) | base already search n 17 (ledger line 193); the recipe itself states the run "is expected to be unmeasurable at the gate" because the filter only removes setups |

Champions at the start of the iteration: 3m e1-i6-s3-regime-2 (de3f5dd33897, search net avg R -0.0355 / validation +0.0368), 5m e1-i2-e1-sizing-2 (39b39faeef6a, -0.0198 / +0.1250), 15m wick_4h (2f7ff8bf04e4, -0.1291 / -0.2029); the three Kronos tracks have no champion. No run of this iteration uses Kronos (uses_kronos false on all 18), so every run is gated on its plain TF track.

Comparator merge: 3m `merged: null`, 5m `merged: null`; 15m `recipes/gen/e2-i2-comparator-3.yaml` (H-e2-i2-merge-15m, base e2-i2-e1-sizing-1, adopted `sl.buffer_atr` / `sl.buffer_pct` from e2-i2-e1-sizing-1 and `tp.source_tf` from e2-i2-s2-levels-1). It was not run in this iteration; it is the "new" base for iteration 3 on 15m.

## Results

Rows copied from the gate / comparator output (costs `fills`, fill_rule `through` on every run). Auditor: the overfit-auditor verdict list is empty — no run was audited; the gate ran at the auditor's default OK on all 18 runs.

| recipe | TF | search n / net avg R | validation n / net avg R | auditor | promote |
|---|---|---|---|---|---|
| e2-i2-s2-levels-1 | 3m | 99 / -0.6687 | 22 / +0.0236 | none (default OK) | no |
| e2-i2-s2-levels-1 | 5m | 113 / -0.3946 | 27 / -0.0063 | none (default OK) | no |
| e2-i2-s2-levels-1 | 15m | 131 / -0.1270 | 30 / -0.0270 | none (default OK) | no |
| e2-i2-s2-levels-2 | 3m | 77 / -0.0883 | 15 / -0.1424 | none (default OK) | no |
| e2-i2-s2-levels-2 | 5m | 65 / -0.0910 | 18 / -0.1174 | none (default OK) | no |
| e2-i2-s2-levels-2 | 15m | 66 / -0.0058 | 20 / -0.4070 | none (default OK) | no |
| e2-i2-e1-sizing-1 | 3m | 45 / -0.0644 | 15 / -0.3579 | none (default OK) | no |
| e2-i2-e1-sizing-1 | 5m | 40 / +0.0229 | 16 / +0.0468 | none (default OK) | no |
| e2-i2-e1-sizing-1 | 15m | 168 / +0.1102 | 57 / +0.0125 | none (default OK) | no |
| e2-i2-e1-sizing-2 | 3m | 45 / -0.1176 | 15 / +0.0482 | none (default OK) | no |
| e2-i2-e1-sizing-2 | 5m | 40 / +0.0455 | 16 / +0.0091 | none (default OK) | no |
| e2-i2-e1-sizing-2 | 15m | 168 / +0.0755 | 57 / -0.0278 | none (default OK) | no |
| e2-i2-c2-fvg-ob-1 | 3m | 69 / -0.1585 | 21 / +0.0185 | none (default OK) | no |
| e2-i2-c2-fvg-ob-1 | 5m | 55 / -0.0128 | 11 / +0.3621 | none (default OK) | no |
| e2-i2-c2-fvg-ob-1 | 15m | 13 / -0.1520 | 2 / +1.4128 | none (default OK) | no |
| e2-i2-c2-fvg-ob-2 | 3m | 9 / -0.5898 | 3 / -1.0451 | none (default OK) | no |
| e2-i2-c2-fvg-ob-2 | 5m | 7 / -0.6118 | 4 / -1.0534 | none (default OK) | no |
| e2-i2-c2-fvg-ob-2 | 15m | 3 / -0.0156 | 1 / -1.0312 | none (default OK) | no |

Comparator overlap (search split, challenger vs the TF champion):
- 15m e2-i2-e1-sizing-1 vs wick_4h: shared 103 (net R +23.8232), challenger_only 65 (-5.3094), reference_only 83 (-33.2787). e2-i2-e1-sizing-2: shared 103 (+13.7675), challenger_only 65 (-1.0816), reference_only 83 (-33.2787). The 2.0 % buffer changes the fill set (the two runs fill the same 168 trades, funnel FILLED 274 / RR_LT_MIN 740 vs wick_4h FILLED 293 / RR_LT_MIN 392) and turns the shared trades from losers into winners.
- 15m e2-i2-s2-levels-1 vs wick_4h: shared 97 (-17.3282), challenger_only 34 (+0.6895), reference_only 89 (-10.1360). e2-i2-s2-levels-2: shared 37 (+7.5249), challenger_only 29 (-7.9063), reference_only 149 (-28.6541).
- 3m e2-i2-c2-fvg-ob-1 vs e1-i6-s3-regime-2: a pure subset — shared 69 (-10.9349), challenger_only 0, reference_only 136 (+3.6631): the volume filter kept the losing subset and dropped a net-positive one. 5m: shared 54 (-2.8161), challenger_only 1 (+2.1094), reference_only 264 (-5.5877).
- The wick_4h-lineage runs at 3m / 5m (s2-levels-*, e1-sizing-*) and the pin-lineage c2 runs at 15m share 0 trades with their TF champion (different families), e.g. 3m e2-i2-e1-sizing-1 challenger_only 45 / reference_only 205.
- Two rows are no-op re-runs of ledgered recipes, because `tp.source_tf: 5m` equals `entry` on the 5m track: e2-i2-s2-levels-1 5m (search 113 / -0.3946, validation 27 / -0.0063) reproduces the wick_4h 5m baseline (`docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__5m.json`: search 113 / -0.3946072120721508, validation 27 / -0.006294517842302673) and e2-i2-s2-levels-2 5m (65 / -0.0910, 18 / -0.1174) reproduces e1-i9-comparator-3 5m (ledger line 197: 65 / -0.091, 18 / -0.1174).

## Decision

No run was audited (verdict list empty), so there is no `python -m u2algo gate --auditor <verdict>` call to quote; every decision below is the numeric gate's (`u2algo.research.gate.decide`, each run against the champion of its own track), and the gate promotes nothing. Champions after e2-i2: 3m e1-i6-s3-regime-2, 5m e1-i2-e1-sizing-2, 15m wick_4h unchanged; 3m-kronos, 5m-kronos, 15m-kronos stay without a champion.

**3m (champion e1-i6-s3-regime-2, search -0.0355 / validation +0.0368):**
- e2-i2-s2-levels-1: `promote false` — "search net avg R -0.6687 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0236 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.9632 <= 0".
- e2-i2-s2-levels-2: `promote false` — "search net avg R -0.0883 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1424 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2451 <= 0".
- e2-i2-e1-sizing-1: `promote false` — "search net avg R -0.0644 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3579 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3510 <= 0".
- e2-i2-e1-sizing-2: `promote false` — "search net avg R -0.1176 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3080 <= 0".
- e2-i2-c2-fvg-ob-1: `promote false` — "search net avg R -0.1585 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0185 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3822 <= 0".
- e2-i2-c2-fvg-ob-2: `promote false` — "search n 9 < 30"; "validation n 3 < 15"; "search net avg R -0.5898 < champion -0.0355 + 0.05 margin"; "validation net avg R -1.0451 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.1298 <= 0".

**5m (champion e1-i2-e1-sizing-2, search -0.0198 / validation +0.1250):**
- e2-i2-s2-levels-1: `promote false` — "search net avg R -0.3946 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0063 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6935 <= 0".
- e2-i2-s2-levels-2: `promote false` — "search net avg R -0.0910 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.1174 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3059 <= 0".
- e2-i2-e1-sizing-1: `promote false` — "search net avg R +0.0229 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0468 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3474 <= 0".
- e2-i2-e1-sizing-2: `promote false` — "validation net avg R +0.0091 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1734 <= 0".
- e2-i2-c2-fvg-ob-1: `promote false` — "validation n 11 < 15"; "search net avg R -0.0128 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2742 <= 0".
- e2-i2-c2-fvg-ob-2: `promote false` — "search n 7 < 30"; "validation n 4 < 15"; "search net avg R -0.6118 < champion -0.0198 + 0.05 margin"; "validation net avg R -1.0534 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -1.1724 <= 0".

**15m (champion wick_4h, search -0.1291 / validation -0.2029):**
- e2-i2-s2-levels-1: `promote false` — "search net avg R -0.1270 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3108 <= 0".
- e2-i2-s2-levels-2: `promote false` — "validation net avg R -0.4070 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1449 <= 0".
- e2-i2-e1-sizing-1: `promote false` — "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0177 <= 0" (the only failed criterion: search +0.1102 clears -0.1291 + 0.05, validation +0.0125 clears -0.2029, n 168 / 57 clear the floors).
- e2-i2-e1-sizing-2: `promote false` — "bootstrap 5% quantile of (challenger - champion) search net avg R -0.0184 <= 0" (same single criterion; search +0.0755, validation -0.0278).
- e2-i2-c2-fvg-ob-1: `promote false` — "search n 13 < 30"; "validation n 2 < 15"; "search net avg R -0.1520 < champion -0.1291 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6500 <= 0".
- e2-i2-c2-fvg-ob-2: `promote false` — "search n 3 < 30"; "validation n 1 < 15"; "validation net avg R -1.0312 <= champion -0.2029"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.6184 <= 0".

## Next

What the search-split losses say (numbers from `python -m u2algo losses <run>` and the run funnels; validation figures belong to the gate and are not used here):

1. **15m, H-e2-i2-15m-2 (2.0 % anchor buffer) — the recipe's falsifier was met and the run is the closest any 15m challenger has come, failing only the bootstrap.** e2-i2-e1-sizing-1 15m: search net avg R 0.11020100570389142 > 0.07945709656656896 (1.5 % run, ledger line 168) and bootstrap lb -0.0177 > -0.0498 (line 168) and > -0.0554 (e1-i9-comparator-3, line 198). `by_risk_pct` is now entirely `>=2` (n 168), as designed. Losses: by_why SL n 72 loss_share 0.8181818181818182 avg_net_r -1.033249692615702; MAX_HOLD n 55 is a winner bucket (winners 39, avg_net_r 0.4420531707779764, net_total_r 24.3129243927887); never_worked 34 / 0.38636363636363635; reached_1r_then_lost 12 / 0.13636363636363635; long n 113 avg_net_r 0.06166161879065725 vs short n 55 0.2099273824528998 (long loss_share 0.6931818181818182); by_hour 00-08 is the weak block (n 40, avg_net_r 0.04384939945779173) vs 08-16 (n 61, 0.16354969844433115) and 16-24 (n 67, 0.10124270708713269); by_symbol worst ADAUSDT n 23 avg_net_r -0.3422438679005263 (net_total_r -7.871608961712105) and SOLUSDT n 17 -0.2668329415180317. Funnel vs wick_4h: RR_LT_MIN 740 vs 392 and FILLED 274 vs 293 — the wider stop rejects 348 more arms at min_rr 1.5, so the bootstrap shortfall is an n / variance question, not a sign of a losing bucket. The i3 "new" 15m base is the comparator merge e2-i2-comparator-3 (2.0 % buffer + 5m targets); the s2-levels evidence below says the 5m-target half of that merge did not help on either base, so the loss-analyst should read the merge's own run before building on it, and the hypotheses with the most loss share on this base are the long side (0.6932) and the 00-08 block — both untested on the 2.0 % base.

2. **15m, BE at 0.3 R on the 2.0 % base turns MAX_HOLD winners into scratches (e2-trade-mgmt evidence).** e2-i2-e1-sizing-2 fills the same 168 trades as e2-i2-e1-sizing-1 (identical funnel, FILLED 274) but winners fall 80 -> 35 and net_total_r 18.51376895825376 -> 12.685120924431454: by_why BE n 101 avg_net_r -0.01794784100551941 loss_share 0.7443609022556391, MAX_HOLD n 55 -> 17, SL n 72 -> 29 (loss_share 0.21804511278195488). The 0.3 R trigger protects 43 stops but removes 38 MAX_HOLD / TP exits; median_bars_held winners 133.5 -> 80. This is the first direct same-trade-set comparison of be_at_r on the wick_4h lineage and belongs to e2-trade-mgmt (inactive in both e2-i1 and e2-i2): a later BE trigger (or BE only after TP1) on the 2.0 % base is a hypothesis with loss evidence; a plain repeat of be_at_r 0.3 is ledgered (lines 196-198 and this iteration).

3. **15m, H-e2-i2-15m-1 (TP pool from the 5m chart) — ledger as tested, not to be tuned.** On wick_4h (e2-i2-s2-levels-1): search -0.12701277342540085 vs -0.12909674258941772, SL n 87 loss_share 1.0 avg_net_r -1.151824131459807, reached_1r_then_lost 29 / 0.3333333333333333 (unchanged from wick_4h's 44 / 0.3333333333333333), median_bars_held losers 6; funnel MISSED 653 vs 596 and EXPIRED 9 — nearer 5m targets did not re-target the far-target losers into winners. On e1-i9-comparator-3 (e2-i2-s2-levels-2): n 183 -> 66, RR_LT_MIN 851 (vs 740 / 392), BE n 44 loss_share 0.7719298245614035; the 1-2 % risk band is the losing band (n 19, avg_net_r -0.1943032914692612) exactly as the 2.0 % recipe predicted. The c2-fvg-ob (pin) lineage at 15m stays unmeasurable (search n 13 and 3).

4. **3m, H-e2-i2-3m-1 (sweep-candle volume spike) — falsifier NOT met; ledger as tested, keep the part.** e2-i2-c2-fvg-ob-1 3m: never_worked 19 / 0.5 vs the base's 0.5151515151515151 (target < 0.4805), SL n 38 loss_share 1.0, 08-16 n 36 avg_net_r -0.3708375400210897 loss_share 0.5526315789473685. Funnel: NO_VOL_SPIKE 8701 of PINS 132910, TAKEN 335 -> 77, FILLED 334 -> 111; comparator: challenger_only 0, shared 69 net R -10.934924448548207, reference_only 136 net R +3.66306129408228 — the >= 2x-volume sweeps are the worse half of the base's fills. At 5m the same filter leaves never_worked 15 / 0.6 and validation n 11. On e1-i9-comparator-1 the runs are n 9 / 7 / 3, unmeasurable as the recipe itself predicted; the i3 plan should not use e1-i9-comparator-1 (ledger search n 17) as a 3m "new" base for a filter-only hypothesis. The 3m champion's largest buckets are unchanged and unaddressed: never_worked 51 / 0.5151515151515151, by_hour 08-16 n 104 avg_net_r -0.09903817473108632 loss_share 0.5353535353535354, DOGEUSDT n 31 avg_net_r -0.31963460578719394 (net_total_r -9.908672779403012) — entry-quality (s1-structure, c1-patterns) rather than a further confirmation filter.

5. **5m — no hypothesis of this iteration came from the 5m champion's losses; its e2-i1 bucket is still open.** The 5m rows are the wick_4h lineage at 5m (0 shared trades with e1-i2-e1-sizing-2; n 40, e2-i2-e1-sizing-1 SL n 22 loss_share 0.9565217391304348, e2-i2-e1-sizing-2 BE n 33 loss_share 0.9166666666666666) and the pin-lineage c2 runs. The e2-i1 rationale's largest unaddressed 5m bucket, `reached_1r_then_lost` 0.31 / 0.3230 on the champion lineage (e2-trade-mgmt), remains untested.

6. **Hygiene for i3.** (a) Skip TFs where a change is a no-op (tp.source_tf 5m on the 5m track reproduced two ledgered runs, see Results) — two of 18 runs carried no information. (b) Domain rotation: active in i1 s3-regime / c3-po3 / e3-guardian, in i2 s2-levels / e1-sizing / c2-fvg-ob; not yet active in epoch 2: s1-structure, c1-patterns, e2-trade-mgmt — items 2 and 5 give e2-trade-mgmt loss evidence on two TFs, item 4 points s1-structure / c1-patterns at the 3m never_worked bucket; the loss-analysts' `losses` output on the (unchanged) champions decides. (c) The gate's bootstrap on 15m is the binding criterion (-0.0177 / -0.0184): challengers on the 2.0 % base that add fills (e.g. fewer RR_LT_MIN rejections) rather than remove them are the ones that can move it.