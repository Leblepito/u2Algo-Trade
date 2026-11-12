## Hypotheses

Iteration e3-i4 tested three hypotheses, taken from the `meta` and headers of `recipes/gen/e3-i4-*.yaml`. The e3-i3 merge `e3-i3-comparator-3` ran alongside them as a carried recipe.

| Hypothesis | Agent | Recipe (hash) | Base | Change |
|---|---|---|---|---|
| H-e3-i4-3m-1 | c1-patterns | `e3-i4-c1-patterns-1` (5de3da49f56a) | 3m champion `e1-i6-s3-regime-2` | `trigger.disp_bars` 2 -> 1 |
| H-e3-i4-5m-1 | e1-sizing | `e3-i4-e1-sizing-1` (34ee57dc56eb) | 5m champion `e1-i2-e1-sizing-2` | `filters.max_risk_pct` null -> 1.0 (new filter part, funnel key RISK_GT_MAX) |
| H-e3-i4-15m-1 | e3-guardian | `e3-i4-e3-guardian-1` (15970d875d52) | 15m champion `e2-i8-e3-guardian-2` (old base) | `filters.rel_strength` null -> {lookback_h 168, top_k 5, bottom_k 10} |
| H-e3-i4-15m-1 | e3-guardian | `e3-i4-e3-guardian-2` (25b921c8ad31) | `e3-i3-comparator-3` (new base) | same field and value |
| (e3-i3 merge) | comparator | `e3-i3-comparator-3` (79ee0aaec9e7) | 15m champion + `lifecycle.runner_trail_swing` 5 + `tp.max_rr` 2.0 | carried from e3-i3 |

- **H-e3-i4-3m-1** requires the displacement FVG's middle candle to be the 15m candle right after the sweep candle. Its evidence was the 3m champion's never_worked losers: 51 of 99 losers (loss_share 0.5151515151515151), all SL. No new-base challenger was written, because `htf_wick` requires `disp_bars` null.
- **H-e3-i4-5m-1** skips setups whose stop is more than 1.0 % from the limit. Its evidence was the 5m champion's by_risk_pct 1-2 bucket: n 142, losers 108, loss_share 0.46551724137931033, avg_net_r -0.1605891684826785. No new-base challenger was written, because the new base's stops are all >= 2 %.
- **H-e3-i4-15m-1** keeps longs only in the 5 strongest of the 10 symbols by 168h return and keeps every short. Its evidence was the 15m champion's longs: n 88, losers 46, loss_share 0.7076923076923077, avg_net_r 0.09138528529100519, against shorts at 0.3670140574708714.

The comparator wrote two merges for the next iteration, both from search evidence only:
- `recipes/gen/e3-i4-comparator-2.yaml` (5m, H-e3-i4-merge-5m): base `e3-i4-e1-sizing-1` plus four fields from `e3-i4-c1-patterns-1`.
- `recipes/gen/e3-i4-comparator-3.yaml` (15m, H-e3-i4-merge-15m): base `e3-i4-e3-guardian-2` plus the pin_sweep logic of `e3-i4-e1-sizing-1`.

No 3m merge was written (`merged: null`).

## Results

Rows are copied from the numeric gate and comparator output. No run was audited this iteration (the overfit-auditor verdict list is empty), so the auditor column is "none".

| Recipe | TF | Search n | Search net avg R | Validation n | Validation net avg R | Auditor | Promote |
|---|---|---|---|---|---|---|---|
| e3-i4-e3-guardian-1 | 3m | 29 | -0.1718797394613523 | 8 | -0.4269825582902891 | none | false |
| e3-i4-e3-guardian-1 | 5m | 26 | 0.08511485910819293 | 8 | 0.07928711642622141 | none | false |
| e3-i4-e3-guardian-1 | 15m | 88 | 0.2819030306353652 | 23 | -0.16509270625978573 | none | false |
| e3-i4-e3-guardian-2 | 3m | 27 | -0.1992479987418348 | 7 | -0.33885698286480137 | none | false |
| e3-i4-e3-guardian-2 | 5m | 24 | -0.05993791595475708 | 8 | 0.03460966256391415 | none | false |
| e3-i4-e3-guardian-2 | 15m | 74 | 0.3006020036868909 | 20 | -0.051495992896540735 | none | false |
| e3-i4-c1-patterns-1 | 3m | 105 | -0.009008370772033264 | 35 | -0.02366843859519365 | none | false |
| e3-i4-c1-patterns-1 | 5m | 72 | -0.005554558309765372 | 28 | -0.07866560078997023 | none | false |
| e3-i4-c1-patterns-1 | 15m | 20 | -0.007389488656169491 | 4 | 0.06911902600912108 | none | false |
| e3-i4-e1-sizing-1 | 3m | 243 | -0.2259249452135546 | 86 | -0.12122226906013478 | none | false |
| e3-i4-e1-sizing-1 | 5m | 144 | 0.08881958494081904 | 69 | 0.1486215097589805 | none | false |
| e3-i4-e1-sizing-1 | 15m | 18 | 0.2041283201861216 | 6 | 0.8247385801872066 | none | false |
| e3-i3-comparator-3 | 3m | 38 | -0.05434801927742763 | 13 | -0.49407845402096257 | none | false |
| e3-i3-comparator-3 | 5m | 32 | -0.008712265126864984 | 15 | 0.011837030058571786 | none | false |
| e3-i3-comparator-3 | 15m | 115 | 0.26482890140388116 | 35 | 0.006700437910446599 | none | false |

Overlap with the TF champion on the search split, from the comparator rows:
- **3m, `e3-i4-c1-patterns-1`:** shared 104, challenger_only 1, reference_only 101; net R shared -2.8934, challenger_only 1.9475, reference_only -4.3785.
- **3m, `e3-i4-e1-sizing-1`:** shared 117, challenger_only 126, reference_only 88; net R shared 1.4001, challenger_only -56.2999, reference_only -8.6675. On 3m this recipe differs from the champion in six fields, not one.
- **5m, `e3-i4-e1-sizing-1`:** shared 143, challenger_only 1, reference_only 175; net R shared 13.892872908757246, challenger_only -1.1028526772793052, reference_only -20.181641433358866.
- **5m, `e3-i4-c1-patterns-1`:** shared 72, challenger_only 0, reference_only 246; net R shared -0.3999281983031068, reference_only -12.465359526234073.
- **15m, `e3-i4-e3-guardian-1`:** shared 83, challenger_only 5, reference_only 48; net R shared 25.14570656652722, challenger_only -0.338239870615082, reference_only -1.3221969896712946.
- **15m, `e3-i4-e3-guardian-2`:** shared 69, challenger_only 5, reference_only 62; net R shared 22.216450987505738, challenger_only 0.028097285324189092, reference_only 4.144320734461613.
- **15m, `e3-i3-comparator-3`:** shared 112, challenger_only 3, reference_only 19; net R shared 31.29220611521082, challenger_only -0.8368824537644824, reference_only 4.069899771433888.

Falsifiers stated in the recipe headers, against the search numbers:
- **H-e3-i4-3m-1 is falsified on its own terms.** 3m search net avg R is -0.009008370772033264, which does not exceed the stated 0.01452749680748329.
- **H-e3-i4-5m-1 is not falsified on search.** 5m search net avg R is 0.08881958494081904 with n 144, clear of both stated falsifiers (below -0.0198 + 0.05, or n < 30). The gate's paired bootstrap still fails.
- **H-e3-i4-15m-1 passes its search falsifiers on the old base but its stated kill condition applies.** Search net avg R is 0.2819030306353652 and net total R 24.807466695912137, above the champion's 0.18185885173172464 and 23.823509576855926. The gate reports validation net avg R -0.1651 against the champion's -0.0332, and the paired bootstrap fails.

## Decision

The gate is code (`u2algo.research.gate.decide`, applied by `finish-iteration`). No run was audited, so no `u2algo gate --auditor` command is quoted; every run below carries its numeric gate reasons verbatim. The numeric gate promotes no run on any TF, so all three champions stay and the Kronos tracks remain without a champion.

**3m: champion stays `e1-i6-s3-regime-2` (de3f5dd33897).**
- `e3-i4-e3-guardian-1`: "search n 29 < 30"; "validation n 8 < 15"; "search net avg R -0.1719 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.4270 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5241 <= 0".
- `e3-i4-e3-guardian-2`: "search n 27 < 30"; "validation n 7 < 15"; "search net avg R -0.1992 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.3389 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.5549 <= 0".
- `e3-i4-c1-patterns-1`: "search net avg R -0.0090 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.0237 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.1085 <= 0".
- `e3-i4-e1-sizing-1`: "search net avg R -0.2259 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1212 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3771 <= 0".
- `e3-i3-comparator-3`: "validation n 13 < 15"; "search net avg R -0.0543 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.4941 <= champion +0.0368"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3985 <= 0".

**5m: champion stays `e1-i2-e1-sizing-2` (39b39faeef6a).**
- `e3-i4-e3-guardian-1`: "search n 26 < 30"; "validation n 8 < 15"; "validation net avg R +0.0793 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3800 <= 0".
- `e3-i4-e3-guardian-2`: "search n 24 < 30"; "validation n 8 < 15"; "search net avg R -0.0599 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0346 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.4719 <= 0".
- `e3-i4-c1-patterns-1`: "search net avg R -0.0056 < champion -0.0198 + 0.05 margin"; "validation net avg R -0.0787 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2253 <= 0".
- `e3-i4-e1-sizing-1`: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0770 <= 0". This is its only failed criterion.
- `e3-i3-comparator-3`: "search net avg R -0.0087 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0118 <= champion +0.1250"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.3945 <= 0".

**15m: champion stays `e2-i8-e3-guardian-2` (11d3c1a03c8b).**
- `e3-i4-e3-guardian-1`: "validation net avg R -0.1651 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0294 <= 0".
- `e3-i4-e3-guardian-2`: "validation net avg R -0.0515 <= champion -0.0332"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0598 <= 0".
- `e3-i4-c1-patterns-1`: "search n 20 < 30"; "validation n 4 < 15"; "search net avg R -0.0074 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6801 <= 0".
- `e3-i4-e1-sizing-1`: "search n 18 < 30"; "validation n 6 < 15"; "search net avg R +0.2041 < champion +0.1819 + 0.05 margin"; "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.6363 <= 0".
- `e3-i3-comparator-3`: "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.0300 <= 0". This is its only failed criterion.

**3m-kronos, 5m-kronos, 15m-kronos:** no run in this iteration has `uses_kronos` true, so these tracks still have no champion.

## Next

These are search-split observations for iteration e3-i5, taken from `.venv/Scripts/python -m u2algo losses <run>` on this iteration's runs. Hypothesis selection still goes through the loss-analysts and the ledger check; none of the candidates below has been checked against the ledger yet.

- **5m: the pin_sweep line with the 1.0 % stop cap is the closest candidate.** `e3-i4-e1-sizing-1` on 5m (n 144, losers 103, avg_net_r 0.08881958494081904) failed only the paired bootstrap. Its remaining losses concentrate in two groups:
  - by_hour_utc 16-24: n 47, losers 38, loss_share 0.36893203883495146, avg_net_r -0.4168190325176253, net_total_r -19.59049452832839. The 00-08 bucket is 0.6330830447076337 (n 42) and 08-16 is 0.10529139785610389 (n 55).
  - by_dir long: n 77, losers 56, loss_share 0.5436893203883495, avg_net_r -0.10652552499911815, net_total_r -8.202465424932097. Shorts are 0.3133206814389558 (n 67).
  - The merge `e3-i4-comparator-2` already adds `filters.session_utc` {0, 17} with `disp_bars` 1, `fvg_body_min` 0.6 and `tp1_at_r` 1.0, so its run in e3-i5 is the first test of the 16-24 group. Sample size is the risk: the comparator's in-sample preview keeps 34 trades (net avg 0.06155700904896749).
  - If the merge falls under the n floors, a single-field session challenger on `e3-i4-e1-sizing-1` (s3-regime) or a long-side filter (e3-guardian) are the alternatives.
  - The value 1.0 should not be re-tuned. The recipe header shows the effect is not monotone in risk and the gain rests on the 1.0-1.25 slice.
- **15m: the long-only relative-strength filter should not be re-tested in this form.** It raised search net avg R on both bases, but validation fell below the champion on both, which is the kill condition written in the `e3-i4-e3-guardian-1` header.
  - With the filter, longs on `e3-i4-e3-guardian-1` are still weaker than shorts: avg_net_r 0.20057471610365932 (n 45, losers 22) against 0.3670140574708714 (n 43).
  - Losses there are SL (n 34, loss_share 0.8292682926829268) and MAX_HOLD losers (7, loss_share 0.17073170731707318), spread evenly over the three hour buckets (loss_share 0.2682926829268293 / 0.34146341463414637 / 0.3902439024390244).
  - The nearest 15m candidate remains `e3-i3-comparator-3` (runner trail 5 + `tp.max_rr` 2.0): search n 115, net avg R 0.26482890140388116, and only the bootstrap failed (-0.0300). The next 15m hypothesis should target the SL group of that recipe or of the champion (structure or confirmation domain), not another portfolio filter.
  - The merge `e3-i4-comparator-3` swaps the 15m logic to pin_sweep with a TP1 window of (1.8, 2.0] R, on a line that had search n 18. Its header already says it may fall under the n floors, so it should not be counted on as the "new" base.
- **3m: tightening the displacement window further is exhausted.** `disp_bars` 1 halved the trade count (n 105 against the champion's 205; 104 shared) without reaching the margin. On `e3-i4-c1-patterns-1`, all 49 losers are SL (avg_net_r -1.0984126319833476), and 37 of the 56 winners exit at BE with avg_net_r 0.4249636049611451.
  - The remaining lever is winner size against cost (avg_cost_r 0.08117411195293107 on avg_r 0.0721657411808978). That points to the e2-trade-mgmt domain (the TP1 leg / BE move), not another trigger filter.
  - The stop cap must not be carried to 3m: on 3m `e3-i4-e1-sizing-1` its 126 challenger-only trades have net R -56.2999.
- **Domain rotation.** c1-patterns, e1-sizing and e3-guardian were active in e3-i4. Where loss shares are within 0.05, e3-i5 should prefer s3-regime (5m session), e2-trade-mgmt (3m BE / TP1 leg) and a structure or confirmation agent on 15m.