# u2Algo Trade — Plan B: Agents, research iteration workflows, loss facts, Kronos filter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The agent team (orchestrator Fable 5.1, specialists Opus 5.5) and the deterministic glue that turn one research iteration into: loss facts → hypotheses → challenger recipes (+ new parts) → batch backtests on 3m/5m/15m → audit → gate → ledger/champions; plus a Kronos direction filter part.

**Architecture:** One iteration = workflow `research-propose` (agents write recipes/parts) → `python -m u2algo batch` (deterministic backtests, run by the controller in the background) → workflow `research-judge` (comparator + overfit-auditor + orchestrator rationale) → `python -m u2algo finish-iteration` (gate, ledger, champions, report — code, not LLM). Agents never compute metrics; every number they cite comes from run JSON or `losses` output.

**Tech Stack:** Plan A stack + torch (CPU) and the Kronos submodule (`external/Kronos`, `NeoQuasar/Kronos-small`, `NeoQuasar/Kronos-Tokenizer-base`).

**Spec:** `docs/superpowers/specs/2026-11-09-u2algo-trade-design.md` §1, §2.4–§2.7.

## Global Constraints

- Agent models (pinned full IDs in frontmatter): `orchestrator` → `claude-fable-5-1` (Fable 5.1); all other agents → `claude-opus-5-5` (Opus 5.5). Workflow `agent()` calls pass the alias explicitly (`model: "fable"` / `"opus"`) plus `agentType` = the agent name.
- Agent names (exact): `orchestrator, s1-structure, s2-levels, s3-regime, c1-patterns, c2-fvg-ob, c3-po3, e1-sizing, e2-trade-mgmt, e3-guardian, part-engineer, backtest-analyst, loss-analyst, comparator, overfit-auditor`.
- Agents may read: search-split trades, pooled validation metrics, the ledger, recipes, parts, `docs/reference/*.md`. Agents must never run `--open-holdout` and never read `research/ledger/holdout.jsonl`.
- Generated recipes live in `recipes/gen/` named `e{epoch}-i{iteration}-{agent}-{k}.yaml` (`name` field equals the file stem).
- A challenger changes the logic in a way traceable to one hypothesis id (recorded in the recipe's top-level `meta: {hypothesis: H-..., base: <recipe name>, agent: <name>}` — `meta` is the only free-form recipe key).
- Gate, splits, costs: as Plan A Global Constraints (fills + through for every research run).
- Kronos: model `NeoQuasar/Kronos-small`, tokenizer `NeoQuasar/Kronos-Tokenizer-base`, `max_context 512`, CPU, `torch.manual_seed(seed)` before every predict; recipes with a `kronos` filter are scored with `KRONOS_SPLITS`.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

### Task 1: Agent definitions + roster test

**Files:** Create `.claude/agents/<name>.md` for the 15 names; `docs/agents.md` (roster table); Test `tests/test_agents.py`.

Each file: YAML frontmatter `name`, `description` (one sentence: when to use), `model` (`claude-fable-5-1` | `claude-opus-5-5`), `tools` (orchestrator/domain/comparator/auditor/loss-analyst: `Read, Grep, Glob, Bash, Write`; part-engineer: `Read, Grep, Glob, Bash, Write, Edit`; backtest-analyst: `Read, Bash`), then sections `## Role`, `## Inputs`, `## Output contract`, `## Rules`. Domain agents' `## Role` cite their section of `docs/reference/efloud_trade_agents_team.md` (S1 Swing Detector & Structure Mapper, S2 Key Level Registry, S3 Market Phase & Regime, C1 Pattern Detection, C2 Imbalance/FVG & OB Mapper, C3 Po3 Session Cycle, E1 Position Sizer & Risk, E2 Trade Manager, E3 Portfolio Guardian) and the relevant parts of `mpa_youtube_analysis.md` / `efloud_reference_videos_analysis.md`; their output contract = recipe YAML files in `recipes/gen/` validated by `python -m u2algo validate`, plus an optional part request `{name, kind, behaviour, test_cases}` when no existing part can express the idea. Shared `## Rules`: the agent-access rules from Global Constraints; numbers only from tool output; one hypothesis per challenger.

- [ ] Test (`tests/test_agents.py`): parse every `.claude/agents/*.md` frontmatter (split on the first two `---` lines, `yaml.safe_load`); the set of names equals the 15 exact names; `orchestrator` model `claude-fable-5-1`, all others `claude-opus-5-5`; each body contains the four `##` sections; every domain agent body mentions `efloud_trade_agents_team.md`. FAIL → write files → PASS → commit `feat: agent team definitions (Fable orchestrator, Opus specialists)`.

### Task 2: Trade excursions + `losses` facts + `validate` / `batch` / `finish-iteration` CLI

**Files:** Modify `u2algo/engine/positions.py` (Trade gets `mae_r: float`, `mfe_r: float`, `bars_held: int`, `bias_1d: int` (0 when no bias filter data), `hour_utc: int` of open); Create `u2algo/research/losses.py`, `u2algo/research/iterate.py`; Modify `u2algo/__main__.py`; Tests `tests/test_losses.py`, `tests/test_iterate.py`.

**Interfaces:**
- `mae_r` / `mfe_r` = worst / best excursion in R from fill to close (long: `(min low − entry)/risk`, `(max high − entry)/risk`), computed in the engine loop; characterization tests from Plan A must stay green (new fields excluded from the golden comparison).
- `losses.facts(run: dict) -> dict`: over `search_trades` — counts and avg R by `why`, by `dir`, by `hour_utc` bucket (00–08, 08–16, 16–24), by `bias_1d` agreement, share of losers with `mfe_r ≥ 1.0` ("reached 1R then lost"), share with `mfe_r < 0.3` ("never worked"), median `bars_held` winners vs losers, per-symbol avg R. CLI `python -m u2algo losses RUN.json` prints it as JSON.
- `python -m u2algo validate PATH...` → exit 0 when all recipes load; else prints every error and exits 1.
- `python -m u2algo batch --recipes CSV --tfs 3m,5m,15m [--out-dir research/runs]` → runs each (recipe, tf) via the Plan A backtest entry point (sequential over recipes, per-symbol subprocesses inside), prints one summary line per run, writes `research/runs/batch-<first-recipe>-<n>.json` listing run paths.
- `python -m u2algo finish-iteration --epoch E --iteration I --batch BATCH.json --verdicts VERDICTS.json --rationale RATIONALE.md` → for each run: `gate.decide(run, champion_run_of_tf, verdict)`; appends ledger records; updates `research/champions.json` for promoted runs (when several challengers of one TF pass, the one with the highest search net avg R wins); writes `docs/reports/research/e{E}-i{I}.md` (table: recipe, TF, search n/win/net, validation n/net, verdict, promote, reasons + the rationale text); prints the champion table. `VERDICTS.json` = `{"<run path>": "OK"|"WARN"|"BLOCK"}`.
- `research/state.json` = `{"epoch": int, "iteration": int}`; `finish-iteration` refuses (exit 2) if `--epoch/--iteration` is not `state + 1` iteration, then advances it; epoch rollover handled by `python -m u2algo new-epoch` (sets iteration 0, epoch + 1).

- [ ] Tests: `test_losses.py` builds a run dict with 6 hand-made trades and asserts every bucket; `test_iterate.py` uses two fake run JSON files and a temp `research/` dir: promotion updates champions, ledger gets 2 records, report file exists, wrong iteration → exit 2. Plus an engine test that `mae_r <= min(0, r)` and `mfe_r >= max(0, r_first_leg)` on the fixture runs. FAIL → implement → PASS (full suite) → commit `feat: loss facts, batch/validate/finish-iteration CLI`.

### Task 3: Research workflows + runbook

**Files:** Create `.claude/workflows/research-propose.js`, `.claude/workflows/research-judge.js`, `docs/research/RUNBOOK.md`; Test `tests/test_workflows_static.py`.

`research-propose.js` (args `{epoch, iteration, mode: "seed"|"improve", champions, notes}`): phases `Analyze` (mode improve: one `loss-analyst` per TF champion — input `python -m u2algo losses <run>` output + recipe; returns categories + hypotheses `{id, domain_agent, change, rationale}`), `Plan` (`orchestrator`: picks 2–3 hypotheses, each applied to the TF champion ("old") and to the latest merged/seed recipe ("new"); seed mode: assigns 3 domain agents to write fresh recipes from the reference docs + the 4 ported recipes as comparison anchors), `Propose` (each assigned domain agent writes recipes in `recipes/gen/`, runs `validate`, may emit part requests), `Build` (one `part-engineer` per part request, sequential, TDD + look-ahead test, commits). Returns `{recipes: [paths], parts: [names], hypotheses: [...]}`. Agents are called with `agentType` = their name and `model` = their frontmatter model.
`research-judge.js` (args `{epoch, iteration, batch, champions}`): `comparator` per TF (recipe diff via `python -m u2algo diff`, metrics from run JSON, trade overlap by `open_t`; proposes one merged recipe in `recipes/gen/` for the next iteration), `overfit-auditor` per run that would pass the numeric gate (`python -m u2algo gate` without auditor) → `OK|WARN|BLOCK` + reason, `orchestrator` writes the iteration rationale (markdown). Returns `{verdicts: {...}, rationale: str, merged: [paths]}`.
`RUNBOOK.md`: the exact controller sequence per iteration (propose workflow → `validate` → `batch` in background → judge workflow → write `VERDICTS.json`/`RATIONALE.md` → `finish-iteration` → commit), the 10-iteration selection + holdout procedure (spec §2.6, the only place `--open-holdout` is used, by the controller), and the epoch rule (spec §2.7: `/kronos` analysis + brainstorming round + `new-epoch`).
- [ ] Test: `test_workflows_static.py` asserts both scripts start with `export const meta = {`, contain no `Date.now(`/`Math.random(`/`new Date()`, reference only agent names from the roster, and never contain `open-holdout`. Commit `feat: research iteration workflows + runbook`.

### Task 4: Kronos direction filter part

**Files:** Create `u2algo/kronos/__init__.py`, `u2algo/kronos/predictor.py`, `u2algo/parts/kronos_filter.py`; Modify `u2algo/recipe.py` (optional `filters.kronos`), `u2algo/engine/core.py` (apply at arm time; `uses_kronos` flag into run JSON → `KRONOS_SPLITS`), `pyproject.toml` (optional extra `kronos = ["torch>=2.0", "einops==0.8.1", "huggingface_hub>=0.33", "safetensors>=0.6"]`); Tests `tests/test_kronos_filter.py`.

Recipe: `filters.kronos: {tf: <interval>, lookback: <int ≤ 512>, pred_len: <int>, min_move_pct: <float ≥ 0>, sample_count: <int>, seed: <int>}`. At arm time on entry bar i: input = the last `lookback` bars of `tf` closed by `t[i] + entry_ms` (OHLCV + timestamps), `y_timestamp` = the next `pred_len` bar opens; prediction = mean predicted close at the last step; `move = (pred − last_close) / last_close · 100`; pass iff `sign(move) == dir and |move| ≥ min_move_pct`; else funnel `KRONOS_VETO`. `predictor.Forecaster` protocol `predict_close(symbol, tf, ctx_df, pred_len, sample_count, seed) -> float`; `KronosForecaster` loads models once (sys.path add `external/Kronos`), `torch.manual_seed(seed)`, `KronosPredictor(model, tokenizer, device="cpu", max_context=512).predict(..., T=1.0, top_p=0.9, sample_count=sample_count, verbose=False)`; disk cache `data/kronos/{symbol}/{tf}/{t_last}_{lookback}_{pred_len}_{sample_count}_{seed}.json`.
- [ ] Tests (fake forecaster injected): veto when sign disagrees; pass when agrees and above threshold; context uses only closed bars (assert the ctx_df last index ≤ allowed); cache hit avoids a second call; run JSON has `uses_kronos: true` and split assignment uses `KRONOS_SPLITS`. One `@pytest.mark.slow` test runs the real model on 300 synthetic bars (skipped by default). Install the extra into `.venv`. Commit `feat: Kronos direction filter part`.
