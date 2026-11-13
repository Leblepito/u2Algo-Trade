## Hypotheses

One hypothesis was tested in e3-i10, by one domain agent, on one base (old = new, so one challenger).

- **H-e3-i10-15m-1** (agent `e2-trade-mgmt`, base `e2-i8-e3-guardian-2`, recipe `recipes/gen/e3-i10-e2-trade-mgmt-1.yaml`, hash `c8fafc7ec889`): long-only break-even before TP1. Single field change `lifecycle.be_long_at_r: null -> 0.5` (new part `be_long_at_r`); everything else equals the 15m champion.
- Loss evidence cited in the recipe (`u2algo losses` on `research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json`): search n 131, avg_net_r 0.18185885173172464, 65 losers; reversal losers (0.3 <= mfe_r < 1.0) 33, of which long 25 (net R -22.38273002639931, loss_share 0.38461538461538464) and short 8 (net R -7.733332403601895).
- Why long-only: the both-direction variants `be_at_r 0.5` (e3-i6-e2-trade-mgmt-1) and `be_at_r 0.3` (e2-i10-e2-trade-mgmt-1) were not promoted; paired with the champion, `be_at_r 0.5` gained +10.48285408260131 net R on the 88 shared longs and lost -3.1782407254807037 on the 42 shared shorts.
- Falsification stated in the recipe: search net avg R <= 0.18185885173172464 + 0.05, or paired bootstrap 5% quantile <= 0. Neither occurred on 15m.
- Risk stated by the domain agent: the direction scope was chosen on search data.

The recipe was also run on 3m and 5m. There it is not a one-field change against the track champion: the comparator diff against `e1-i6-s3-regime-2` (3m) and `e3-i6-s3-regime-1` (5m) has 22 fields each and 0 shared trades, so those rows test the 15m wick_4h family on another TF, not the hypothesis.

## Results

| recipe | TF | search n | search net avg R | validation n | validation net avg R | auditor | promote |
|---|---|---|---|---|---|---|---|
| e3-i10-e2-trade-mgmt-1 | 3m | 41 | 0.004101569204688965 | 14 | -0.28626448096379375 | not audited (default OK) | false |
| e3-i10-e2-trade-mgmt-1 | 5m | 34 | -0.04617418738294905 | 15 | 0.252363850368115 | not audited (default OK) | false |
| e3-i10-e2-trade-mgmt-1 | 15m | 132 | 0.25968552934128386 | 40 | 0.0566015509374837 | WARN | true |

Comparator overlap (search split, by symbol and open_t):

| TF | reference (champion) | shared | challenger_only | reference_only | net R shared | net R challenger_only | net R reference_only |
|---|---|---|---|---|---|---|---|
| 3m | e1-i6-s3-regime-2 | 0 | 41 | 205 | 0 | 0.16816433739224756 | -7.271863154465927 |
| 5m | e3-i6-s3-regime-1 | 0 | 34 | 82 | 0 | -1.5699223710202679 | 37.95902325283832 |
| 15m | e2-i8-e3-guardian-2 | 131 | 1 | 0 | 34.30636365945723 | -0.027873786407766943 | 0 |

No merge was produced in this iteration (`merged: null` on all three TFs).

Auditor verdict on the 15m run: **WARN** — "the search gain is carried by 3-4 symbols (dropping the top 4 gives challenger 0.3582 < champion 0.3602). Also only 1 search trade differs from the champion by (symbol, open_t), and be_long_at_r is a part added in the current epoch. No BLOCK criterion fires." The verdict stands for its run.

## Decision

The gate is code (`u2algo/research/gate.py`); the outcome below is its output, not a judgement.

**15m — promote: true.** Command and output:

`.venv/Scripts/python -m u2algo gate --challenger research/runs/e3-i10-e2-trade-mgmt-1__c8fafc7ec889__15m.json --champion research/runs/e2-i8-e3-guardian-2__11d3c1a03c8b__15m.json --auditor WARN`

```
{"promote": true, "reasons": ["costs 'fills' (gate scores 'fills' runs)", "fill_rule 'through' (gate scores 'through' runs)", "auditor verdict WARN", "search n 132 >= 30", "champion entry_tf '15m' == challenger '15m'", "champion costs 'fills' == challenger 'fills'", "champion fill_rule 'through' == challenger 'through'", "champion uses_kronos False == challenger False", "validation n 40 >= 15", "search net avg R +0.2597 >= champion +0.1819 + 0.05 margin", "validation net avg R +0.0566 > champion -0.0332", "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R +0.0222 > 0"]}
```

It is the only promoted 15m run of the iteration, so `finish-iteration` makes `e3-i10-e2-trade-mgmt-1` (`c8fafc7ec889`) the 15m champion in place of `e2-i8-e3-guardian-2`. The WARN does not block the gate, but its content is carried forward as a caveat: the bootstrap margin is thin (+0.0222), the gain is concentrated in a few symbols, and the trade set is almost the same as the champion's (131 of 132 shared), so the improvement comes from exit handling of the same trades.

**3m — promote: false; champion stays `e1-i6-s3-regime-2`.** Numeric gate reasons (not audited):
- "validation n 14 < 15"
- "search net avg R +0.0041 < champion -0.0355 + 0.05 margin"
- "validation net avg R -0.2863 <= champion +0.0368"
- "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -0.2716 <= 0"

**5m — promote: false; champion stays `e3-i6-s3-regime-1`.** Numeric gate reasons (not audited):
- "search net avg R -0.0462 < champion +0.4629 + 0.05 margin"
- "validation net avg R +0.2524 <= champion +0.2822"
- "paired weekly-block bootstrap 5% quantile of (challenger - champion) search net avg R -1.1090 <= 0"

**3m-kronos, 5m-kronos, 15m-kronos — no run in this iteration; still no champion.**

## Next

This is iteration 10, the last improve iteration of epoch 3; what follows is the controller's step (spec §2.6), not mine. The remaining loss picture of the new 15m champion candidate (`u2algo losses research/runs/e3-i10-e2-trade-mgmt-1__c8fafc7ec889__15m.json`, search split) for whoever plans the next iteration or epoch:

- **Full stop-outs are now the dominant loss**: `SL` n 37, loss_share 0.5068493150684932, net_total_r -38.23651789870838. `never_worked` (mfe_r < 0.3) is 23 losers, loss_share 0.3150684931506849. Break-even logic cannot reach these; they are an entry / confirmation question (structure or confirmation agents), not trade management.
- **Break-even exits**: `BE` n 31, 29 counted as losers, loss_share 0.3972602739726027, but avg_net_r 0.018621790705035224 (net_total_r 0.5772755118560919), so they are near-flat rather than costly. `reached_1r_then_lost` is 11 losers, loss_share 0.1506849315068493.
- **Direction**: longs still hold most losers (n 89, loss_share 0.7397260273972602, avg_net_r 0.20783017305395507) versus shorts (n 43, loss_share 0.2602739726027397, avg_net_r 0.3670140574708714).
- **Symbol concentration** (the auditor's WARN): ADAUSDT n 20, loss_share 0.1917808219178082, avg_net_r -0.08774984099127037 is the only negative symbol among those printed in full; a per-symbol robustness check of any further 15m change is warranted, since the gain did not survive dropping the top 4 symbols.
- **Session**: 16-24 UTC has the largest loss_share 0.410958904109589 (n 51, avg_net_r 0.2304802829762118) but stays positive, so there is no clear session cut.
- **Funnel**: SEEN 3190, COUNTER_BIAS 1529, RR_LT_MIN 740, NO_ZONE 323, MISSED 232, FILLED 274. The largest non-bias rejection is RR_LT_MIN.
- 3m and 5m received no hypothesis of their own in this iteration; their champions are unchanged and the 15m wick_4h family does not transfer to them (0 shared trades, gate failed on margin and bootstrap on both).
- Kronos tracks remain without any champion.