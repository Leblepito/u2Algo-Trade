## Hypotheses

Three hypotheses, each applied by its domain agent to the `old` base (the TF champion it came from) and the `new` base (latest merge `recipes/gen/e2-i9-comparator-2.yaml`, hash 1112da2b61c5). Every challenger changes one field.

- **H-e2-i10-15m-1** (e2-trade-mgmt): early break-even, `lifecycle.be_at_r` null -> 0.3.
  - `e2-i10-e2-trade-mgmt-1`: base = 15m champion `e2-i8-e3-guardian-2`.
  - `e2-i10-e2-trade-mgmt-2`: base = `e2-i9-comparator-2`.
  - Evidence (`u2algo losses` on the 15m champion run): SL n 53, net_total_r -54.76346556851662; never_worked 23 of 65 losers, loss_share 0.35384615384615387.
  - Falsifier in the recipe: search net avg R <= 0.18185885173172464 or bootstrap lower bound <= 0.
- **H-e2-i10-3m-1** (c1-patterns): tighter candle body cap, `trigger.body_max` 0.40 -> 0.33.
  - `e2-i10-c1-patterns-1`: base = 3m champion `e1-i6-s3-regime-2`.
  - `e2-i10-c1-patterns-2`: base = `e2-i9-comparator-2`.
  - Evidence (3m champion run): never_worked 51 of 99 losers, loss_share 0.5151515151515151.
  - Falsifier: never_worked share does not fall below 0.5151515151515151, or the removed trades are net positive.
- **H-e2-i10-5m-3** (s3-regime): no fills on entry bars opening 20:00-23:59 UTC.
  - `e2-i10-s3-regime-1`: base = 5m champion `e1-i2-e1-sizing-2`, `filters.session_utc` null -> {0, 20}.
  - `e2-i10-s3-regime-2`: base = `e2-i9-comparator-2`, `filters.session_utc` {0, 17} -> {0, 20}.
  - Evidence (5m champion run): 16-24 UTC n 99, 74 losers, loss_share 0.31896551724137934, avg_net_r -0.24847607416468406; hours 20-24 n 47, 39 losers, net_total_r -29.552786844259415.
  - Falsifier: search net avg R not >= -0.0198 + 0.05, or the 16-24 bucket avg_net_r still below 0.
- **Carried from e2-i9:** the merge `e2-i9-comparator-2` (hash 1112da2b61c5) had its first run on all three TFs.
- **Merge written this iteration:** `recipes/gen/e2-i10-comparator-1.yaml` (H-e2-i10-merge-3m) = `e2-i9-comparator-2` + `trigger.body_max` 0.33. It was not run. Its logic hash 55bd71f21a02 equals `e2-i10-c1-patterns-2`, so its result is already in this batch.

## Results

Rows are copied from the numeric gate and comparator output. No overfit-auditor verdict was issued (the verdict list is empty), so the auditor column is "none".

| recipe | TF | search n | search net avg R | val n | val net avg R | auditor | promote |
|---|---|---|---|---|---|---|---|
| e2-i10-e2-trade-mgmt-1 | 3m | 41 | -0.10088011864231677 | 15 | 0.0482231656293881 | none | false |
| e2-i10-e2-trade-mgmt-1 | 5m | 34 | 0.02811151225469437 | 15 | 0.01219616395872567 | none | false |
| e2-i10-e2-trade-mgmt-1 | 15m | 142 | 0.11044802777084774 | 43 | 0.004803723083028346 | none | false |
| e2-i10-e2-trade-mgmt-2 | 3m | 37 | -0.05908695114745914 | 9 | 0.032386533590812915 | none | false |
| e2-i10-e2-trade-mgmt-2 | 5m | 26 | -0.05487035889012704 | 13 | 0.14373622123217047 | none | false |
| e2-i10-e2-trade-mgmt-2 | 15m | 87 | 0.05261679428883746 | 37 | 0.03249791777877448 | none | false |
| e2-i10-c1-patterns-1 | 3m | 189 | -0.020164555210601027 | 60 | 0.11922509114420693 | none | false |
| e2-i10-c1-patterns-1 | 5m | 130 | 0.004356209133714905 | 44 | 0.19438327193934238 | none | false |
| e2-i10-c1-patterns-1 | 15m | 39 | 0.05264546025164364 | 9 | 0.48346983458647824 | none | false |
| e2-i10-c1-patterns-2 | 3m | 35 | 0.026824814610909357 | 9 | -0.5518203984949663 | none | false |
| e2-i10-c1-patterns-2 | 5m | 25 | 0.032378317766951756 | 13 | 0.0036907629781008752 | none | false |
| e2-i10-c1-patterns-2 | 15m | 81 | 0.08834075919003896 | 33 | -0.1545434712260677 | none | false |
| e2-i10-s3-regime-1 | 3m | 371 | -0.15411027155692444 | 119 | -0.12143279527953914 | none | false |
| e2-i10-s3-regime-1 | 5m | 271 | 0.08584508605039776 | 81 | 0.16600588876372396 | none | false |
| e2-i10-s3-regime-1 | 15m | 79 | 0.15493597273796933 | 19 | 0.5723600858006952 | none | false |
| e2-i10-s3-regime-2 | 3m | 40 | 0.025384964162755465 | 10 | -0.39559465589062215 | none | false |
| e2-i10-s3-regime-2 | 5m | 30 | -0.05523117484415304 | 13 | 0.0036907629781008752 | none | false |
| e2-i10-s3-regime-2 | 15m | 97 | 0.044817475084825656 | 34 | -0.28904938362803984 | none | false |
| e2-i9-comparator-2 | 3m | 37 | 0.11173664635090406 | 9 | -0.5518203984949663 | none | false |
| e2-i9-comparator-2 | 5m | 26 | 0.09608118370197248 | 13 | 0.0036907629781008752 | none | false |
| e2-i9-comparator-2 | 15m | 81 | 0.08834075919003896 | 33 | -0.32346879374271653 | none | false |

What the hypotheses did on their own base (search split, comparator overlap and `u2algo losses` on the challenger run):

- **H-e2-i10-15m-1 on the 15m champion** (`e2-i10-e2-trade-mgmt-1`, 15m): falsified by its own criterion. Search net avg R is 0.11044802777084774 against the champion's 0.18185885173172464.
  - Overlap: shared 130 (net R 17.7116), challenger-only 12 (net R -2.028), reference-only 1 (net R 1.5606).
  - Exits in the challenger run: BE n 84 (82 losers, net_total_r -1.2252143709784404), SL n 24 (net_total_r -24.807413620556066), TP2 n 17 (net_total_r 30.2597592257329), MAX_HOLD n 14 (net_total_r 6.559313345217911).
  - Funnel CONCENTRATED is 54, against the 73 quoted for the champion in the recipe header.
- **H-e2-i10-15m-1 on the new base** (`e2-i10-e2-trade-mgmt-2`): below the base on 3m and 15m (15m: 0.05261679428883746 against 0.08834075919003896) and below it on 5m (-0.05487035889012704 against 0.09608118370197248).
- **H-e2-i10-3m-1 on the 3m champion** (`e2-i10-c1-patterns-1`, 3m): falsified on its first condition. The never_worked share is 0.5164835164835165 (47 of 91 losers), not below 0.5151515151515151.
  - The removed trades were net negative: shared 189, challenger-only 0, reference-only 16 with net R -3.4607622196623327.
  - Search net avg R is -0.020164555210601027 against the champion's -0.0355, inside the 0.05 margin.
- **H-e2-i10-3m-1 on the new base** (`e2-i10-c1-patterns-2`): below the base on 3m (0.026824814610909357 against 0.11173664635090406) and 5m (0.032378317766951756 against 0.09608118370197248). On 15m the search numbers are identical to the base (n 81, 0.08834075919003896).
- **H-e2-i10-5m-3 on the 5m champion** (`e2-i10-s3-regime-1`, 5m): the search point estimate moved as predicted, and the gate's only failed criterion is the bootstrap.
  - Shared 271 (net R 23.264), challenger-only 0, reference-only 47 (net R -29.5528).
  - Search net avg R 0.08584508605039776 (n 271); validation 0.16600588876372396 (n 81).
  - The 16-24 UTC bucket is now n 52, 35 losers, loss_share 0.18134715025906736, avg_net_r 0.09526260580684029.
  - The same recipe on 3m scored -0.15411027155692444 (n 371); its 167 challenger-only trades net -41.36071275569832 R.
- **H-e2-i10-5m-3 on the new base** (`e2-i10-s3-regime-2`): widening {0, 17} to {0, 20} scored below the base on all three TFs (5m: -0.05523117484415304 against 0.09608118370197248; 15m: 0.044817475084825656 against 0.08834075919003896).
- **The merge `e2-i9-comparator-2`**: positive search net avg R on all three TFs, but below the sample-size floors on 3m (validation n 9) and 5m (search n 26, validation n 13), and below the 15m champion (0.08834075919003896 against 0.1819).

## Decision

The gate (`u2algo.research.gate.decide`) promotes none of the 21 runs. No run was audited, so there is no `python -m u2algo gate --auditor` call to quote; the reasons below are the numeric gate's, verbatim. The 3m-kronos, 5m-kronos and 15m-kronos tracks had no run and stay without a champion.

**3m: champion stays `e1-i6-s3-regime-2` (hash de3f5dd33897).**
- e2-i10-e2-trade-mgmt-1: "search net avg R -0.1009 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3163 <= 0"
- e2-i10-e2-trade-mgmt-2: "validation n 9 < 15"; "search net avg R -0.0591 < champion -0.0355 + 0.05 margin"; "validation net avg R +0.0324 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2768 <= 0"
- e2-i10-c1-patterns-1: "search net avg R -0.0202 < champion -0.0355 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1892 <= 0"
- e2-i10-c1-patterns-2: "validation n 9 < 15"; "validation net avg R -0.5518 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2882 <= 0"
- e2-i10-s3-regime-1: "search net avg R -0.1541 < champion -0.0355 + 0.05 margin"; "validation net avg R -0.1214 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3270 <= 0"
- e2-i10-s3-regime-2: "validation n 10 < 15"; "validation net avg R -0.3956 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2701 <= 0"
- e2-i9-comparator-2: "validation n 9 < 15"; "validation net avg R -0.5518 <= champion +0.0368"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2032 <= 0"

**5m: champion stays `e1-i2-e1-sizing-2` (hash 39b39faeef6a).**
- e2-i10-e2-trade-mgmt-1: "search net avg R +0.0281 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0122 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2001 <= 0"
- e2-i10-e2-trade-mgmt-2: "search n 26 < 30"; "validation n 13 < 15"; "search net avg R -0.0549 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2985 <= 0"
- e2-i10-c1-patterns-1: "search net avg R +0.0044 < champion -0.0198 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2126 <= 0"
- e2-i10-c1-patterns-2: "search n 25 < 30"; "validation n 13 < 15"; "validation net avg R +0.0037 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3823 <= 0"
- e2-i10-s3-regime-1: "bootstrap 5% quantile of (challenger - champion) search net avg R -0.1678 <= 0"
- e2-i10-s3-regime-2: "validation n 13 < 15"; "search net avg R -0.0552 < champion -0.0198 + 0.05 margin"; "validation net avg R +0.0037 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4353 <= 0"
- e2-i9-comparator-2: "search n 26 < 30"; "validation n 13 < 15"; "validation net avg R +0.0037 <= champion +0.1250"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2986 <= 0"

**15m: champion stays `e2-i8-e3-guardian-2` (hash 11d3c1a03c8b).**
- e2-i10-e2-trade-mgmt-1: "search net avg R +0.1104 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.2757 <= 0"
- e2-i10-e2-trade-mgmt-2: "search net avg R +0.0526 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3563 <= 0"
- e2-i10-c1-patterns-1: "validation n 9 < 15"; "search net avg R +0.0526 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4968 <= 0"
- e2-i10-c1-patterns-2: "search net avg R +0.0883 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.1545 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3706 <= 0"
- e2-i10-s3-regime-1: "search net avg R +0.1549 < champion +0.1819 + 0.05 margin"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.4142 <= 0"
- e2-i10-s3-regime-2: "search net avg R +0.0448 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.2890 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3970 <= 0"
- e2-i9-comparator-2: "search net avg R +0.0883 < champion +0.1819 + 0.05 margin"; "validation net avg R -0.3235 <= champion -0.0332"; "bootstrap 5% quantile of (challenger - champion) search net avg R -0.3706 <= 0"

## Next

Iteration 10 is the last improve iteration of the epoch; the selection and holdout step (spec §2.6) belongs to the controller. If the loop continues, the search-split losses of this batch point to the following.

- **Ledgered as tested and not promoted:**
  - `lifecycle.be_at_r` 0.3 on the 2 % stop wick_4h bases (`e2-i8-e3-guardian-2`, `e2-i9-comparator-2`). On the 15m champion base 84 trades exited at BE, 82 of them losers by definition, and the average fell below the champion.
  - `trigger.body_max` 0.33 on `e1-i6-s3-regime-2` and on `e2-i9-comparator-2`. The never_worked share on the 3m base did not move (0.5164835164835165 against 0.5151515151515151).
  - `filters.session_utc` {0, 20} on `e2-i9-comparator-2`.
- **The session cut {0, 20} on the 5m champion base** failed only the bootstrap criterion. It is ledgered as not promoted on that base, so it needs new loss evidence before a retest. What is left in that run (`u2algo losses`, search):
  - SL n 191, net_total_r -207.67221004046922.
  - never_worked 74 losers, loss_share 0.38341968911917096.
  - reached_1r_then_lost 63 losers, loss_share 0.32642487046632124.
  - risk_pct 1-2: n 120, 90 losers, loss_share 0.46632124352331605, avg_net_r -0.08976504211635448, against 0.5-1: n 119, avg_net_r 0.2553793491478406.
  - XRPUSDT n 25, 20 losers, net_total_r -13.411037009169114.
  - same_day_multi_symbol_losers: 22 groups, 50 losers, loss_share 0.25906735751295334.
  - The largest single bucket there is the risk_pct 1-2 band (e1-sizing), then reached_1r_then_lost (e2-trade-mgmt, `lifecycle.tp1_at_r`), each subject to the ledger check on `e1-i2-e1-sizing-2`.
- **3m pin_sweep family** (`e2-i10-c1-patterns-1` run, same trade set as the champion minus 16): all 91 losers are SL exits, and never_worked is 47 of them.
  - short: n 94, 50 losers, loss_share 0.5494505494505495, avg_net_r -0.07902491371256722, against long avg_net_r 0.038076220570291835.
  - DOGEUSDT: n 27, 16 losers, loss_share 0.17582417582417584, net_total_r -7.120336026350767.
  - risk_pct >= 2: n 15, 9 losers, avg_net_r -0.37832384791395507.
- **15m:** the champion's loss groups are unchanged from the e2-i9 report (never_worked loss_share 0.35384615384615387; long loss_share 0.7076923076923077). Early break-even was the direct answer to the never_worked group and did not pass, so the remaining 15m candidates are the long/short asymmetry and the MAX_HOLD losers.
- **Sample size on 3m and 5m:** the wick_4h merge line again fails the floors there (`e2-i9-comparator-2`: 3m validation n 9; 5m search n 26, validation n 13). No field change on that base can pass those tracks; 3m and 5m hypotheses should stay on the pin_sweep champions or raise n.
- **The 3m merge `recipes/gen/e2-i10-comparator-1.yaml`** has the logic hash of `e2-i10-c1-patterns-2` (55bd71f21a02), already run on all three TFs and below its base on 3m (0.026824814610909357, n 35, against 0.11173664635090406, n 37). Running it would repeat a known result. No merge was produced for 5m or 15m, so the latest merge that adds information is still `e2-i9-comparator-2`.