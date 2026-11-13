# u2Algo Trade — agent-driven setup research loop + Kronos + 15m/5m/3m paper runner (design)

**Date:** 2026-11-09 · **Status:** operator-approved (§1, §2 in chat 2026-11-09; §3 and the "loop until positive" rule set by the
operator's /goal) · **Repo:** `Leblepito/u2Algo-Trade` (new; Kronos as a git submodule) · **Origin:** efloud-bot branch
`feat/pine-lab-mpa-wick-setup` (commits 107cd49..4b626ff — MPA wick, sweep→CHoCH→OB, pin→FVG evaluators and reports).

## 0. Goal and non-goals

Build a repository where a team of Claude agents (orchestrator **Fable 5.1**, specialists **Opus 5.5**) iteratively designs,
backtests, compares and merges SMC/ICT trade setups. References: `mpa_youtube_analysis.md`, `efloud_reference_videos_analysis.md`
and `efloud_trade_agents_team.md` (operator files, copied into `docs/reference/`). Every setup is measured on three entry
timeframes (**3m, 5m, 15m**). After 10 iterations the timeframe and setup with the best validated result are integrated
into a **paper** runner. If no setup is positive, the loop continues (new epochs using `/kronos` analysis and
brainstorming) until one is (§2.7).

Non-goals (v1): real-money orders, changes to the efloud-bot live bot, Pine export (proposed only after a positive holdout),
runtime LLM trade decisions (agents do research; the runner is deterministic).

## 1. Repository and agents (approved §1)

```
u2Algo-Trade/
├─ external/Kronos/          git submodule → shiyu-coder/Kronos (MIT)
├─ u2algo/
│  ├─ data/      Binance USD-M public klines → parquet cache (3m/5m/15m/1h/4h/1d)
│  ├─ smc/       LuxAlgo SMC port (vendored from efloud-bot engine/smc_v2/luxalgo.py; CC BY-NC-SA 4.0)
│  ├─ parts/     component library: context/ liquidity/ structure/ entry/ sl/ tp/ filters/ (incl. kronos)
│  ├─ engine/    deterministic replay on closed bars, limit lifecycle, positions, costs, metrics
│  ├─ recipes/   YAML setups (ported: wick_4h, sweep_1h, pin_fvg_touch, pin_fvg_ce; generated: gen-NNN-*.yaml)
│  ├─ research/  splits, gate, ledger (iterations.jsonl), compare/diff, reports
│  └─ runner/    paper runner + Telegram notifier
├─ .claude/agents/           agent definitions (one per job)
├─ .claude/workflows/        research-iteration.js (one loop iteration)
├─ docs/reference/           the three operator .md files
└─ tests/
```

| Agent | Model | Job |
|---|---|---|
| `orchestrator` | fable (Fable 5.1) | runs an iteration, picks hypotheses, writes the promotion rationale; cannot override the gate |
| `s1-structure`, `s2-levels`, `s3-regime`, `c1-patterns`, `c2-fvg-ob`, `c3-po3`, `e1-sizing`, `e2-trade-mgmt`, `e3-guardian` | opus (Opus 5.5) | domain agents from `efloud_trade_agents_team.md`; each proposes recipe changes from its domain |
| `part-engineer` | opus | adds new parts with TDD; look-ahead test mandatory |
| `backtest-analyst` | opus | runs the engine CLI and reports its numbers (never computes metrics itself) |
| `loss-analyst` | opus | classifies losing trades of a champion → hypothesis list |
| `comparator` | opus | recipe diff + metric diff + trade overlap → merged recipe proposal |
| `overfit-auditor` | opus | look-ahead, sample size, number of trials; may BLOCK a promotion |

Per iteration the orchestrator activates 2–3 domain agents (≈ 6–8 agents per iteration).

## 2. Research loop (approved §2 + operator rule "continue until positive")

### 2.1 Data and splits
10 bot coins (BTC, ETH, XRP, DOGE, SOL, BNB, TRX, LINK, BCH, ADA — USDT perps), 2023-01-01 → 2026-11-08 UTC.

| Split | Window | Visibility |
|---|---|---|
| search | 2023-01-01 → 2025-07-01 | agents see everything (trades, metrics) |
| validation | 2025-07-01 → 2026-05-01 | gate only: agents see pass/fail + pooled numbers, never per-trade lists |
| holdout | 2026-05-01 → 2026-11-08 | locked; opened only per §2.6 |

Each split is simulated with ≥ 10 days warm-up before its start; trades are counted from the split start.
**Kronos-containing recipes** are scored only on bars ≥ 2025-09-01 (Kronos paper 2025-08-02; its pre-training cutoff is not
published, so earlier bars may be in its training data). Their search split is 2025-09-01 → 2026-01-01, validation
2026-01-01 → 2026-05-01, same holdout.

### 2.2 Recipes and parts
A recipe is YAML validated by a schema: `trigger` (HTF event: wick candle / liquidity sweep / pin), `structure`
(CHoCH/BOS on a chosen TF, optional), `entry` (zone kind OB/BB/FVG on the entry TF; `touch` | `ce`), `sl` (anchor + buffer %),
`tp` (opposite zones / liquidity; `min_rr`; TP2 rule), `filters` (e.g. 1d bias, Kronos direction), `lifecycle` (expiry, max hold
36 h, 50 % at TP1 → SL to BE → TP2, one position per symbol, same-bar SL first). `entry_tf` ∈ {3m, 5m, 15m} is supplied at
run time; HTF parameters stay fixed in the recipe. A recipe diff (`u2algo diff a.yaml b.yaml`) is the "algorithm comparison".

### 2.3 Engine
Steps closed bars of the entry TF; uses only data closed at each step (no look-ahead). Structure/OB/FVG/sweep features per
(symbol, TF) are computed once with the SMC port and cached (parquet) — target ≤ 10 min per recipe × TF on all splits.
Per-symbol processes (Windows multiprocessing pools hang — known machine limit).

**Costs.** Two models, both reported: `flat` = 0.12 % round trip (the committed reports' model; used for parity) and
`fills` (gate model) = Binance USD-M VIP0: maker 0.02 % for resting-limit entries and TP limits, taker 0.05 % + 0.02 % slippage
for SL / time / market exits. Limit fills require a strict trade-through (long: `low < level`).

### 2.4 Iteration
1. **Iteration 1:** the orchestrator has domain agents write a fresh recipe from the reference .md files; it is backtested with
   the 4 ported recipes on 3m/5m/15m; `comparator` diffs algorithms and results and merges the positive parts into a new
   recipe, which is backtested too.
2. **Iterations 2–10:** `loss-analyst` classifies the losing trades of each TF champion (search split) → hypotheses; the
   orchestrator picks 2–3; each chosen domain agent writes challengers that add the finding **to the old logic and to the new
   logic** (both are tested); new parts go through `part-engineer`; the engine runs every challenger on 3 TFs; the gate decides.
3. Every tested (recipe, TF) is appended to `research/ledger/iterations.jsonl` (recipe hash, split metrics, gate verdict,
   rationale). The ledger's trial count feeds the holdout correction (§2.6).

### 2.5 Promotion gate ("bariz fark", code — not an LLM)
A challenger replaces its TF champion only if all hold (net = `fills` costs):
- search ≥ 30 trades and validation ≥ 15 trades;
- search net avg R ≥ champion's + 0.05 R;
- validation net avg R > champion's validation net avg R;
- bootstrap (2 000 resamples of trades, seed fixed) 90 % lower bound of (challenger − champion) search net avg R > 0
  (paired by UTC week for non-Kronos pairs since 2026-11-12: `docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md`);
- from epoch 4, not a nested subset cut of fewer than 30 removed champion trades
  (`docs/superpowers/specs/2026-11-13-epoch4-anti-overfit-design.md`);
- `overfit-auditor` verdict ≠ BLOCK.
When no champion exists for a TF, the first recipe with search ≥ 30 trades becomes champion.

### 2.6 Selection after 10 iterations, holdout, integration
The three TF champions are reported side by side. The TF whose champion has the best validation net avg R (≥ 15 trades) is
selected; its holdout is opened. **Positive result** = validation net avg R > 0 **and** holdout net avg R > 0 with ≥ 20 holdout
trades **and** holdout bootstrap lower bound > 0 at confidence `1 − 0.10 / k` (k = number of holdout openings so far, all
recorded in `research/ledger/holdout.jsonl`). The selected TF + recipe is integrated into the paper runner at that TF's cadence
regardless (paper carries no money risk); a Pine/live proposal only follows a positive result.

### 2.7 Continue until positive (operator rule)
If §2.6 is not positive, a new **epoch** starts: (a) `/kronos` analysis on the 10 coins (forecast bands, regime per TF) feeds
the hypothesis list; (b) a brainstorming round (orchestrator + domain agents) proposes new algorithm families beyond the
current parts (e.g. range-extreme mean reversion, Po3 session cycles, displacement continuation, Kronos-gated variants);
(c) 10 more iterations; (d) §2.6 again with the corrected confidence. Epochs repeat until a positive result. The holdout
correction and the ledger make the growing number of trials visible; a positive found late must clear a stricter bar.

## 3. Paper runner, tests, publish

**Runner.** `python -m u2algo.runner --recipe <champion> --tf <tf>`: wakes at each TF close + 15 s, fetches closed klines,
replays the recent window through the same engine code (backtest/paper parity by construction), diffs new events, keeps
virtual positions in `state/paper.sqlite`, notifies Telegram (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` env; log-only when
unset), writes a daily summary and a weekly paper-vs-backtest drift report. No exchange keys, no orders.

**Tests (pytest).** Characterization: the ported recipes reproduce the committed evaluators' trades on cached data
(2 coins, trade-by-trade) and the committed pooled reports (2025-11-13 → 2026-11-08, `flat` costs: trade counts exact,
avg R ± 0.005). Look-ahead invariance for every part (truncating future bars leaves earlier events unchanged). Gate,
bootstrap, ledger, recipe-schema, cost-model and runner-step unit tests. Agents may not merge code with failing tests.

**Publish.** GitHub `Leblepito/u2Algo-Trade`, created **private**; the operator decides when to make it public. MIT for own
code; `NOTICE`: Kronos (MIT, submodule), `u2algo/smc` (LuxAlgo-derived, CC BY-NC-SA 4.0 — non-commercial). No secrets in the
repo (`.env.example` only).

## 4. Risks
- Repeated search on the same data overfits — mitigated by the locked holdout, the per-opening correction and paper forward
  results; a positive backtest is still not proof of a live edge.
- Optimistic limit fills — strict trade-through + maker/taker split.
- Kronos training-data overlap — post-2025-09 scoring only.
- Run time (3m × 46 months) — feature cache + per-symbol processes; 3m may be dropped from an iteration if it exceeds budget
  (logged, never silent).
