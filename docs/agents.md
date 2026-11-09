# Agent team

The research loop (spec `docs/superpowers/specs/2026-11-09-u2algo-trade-design.md` §1–§2, plan
`docs/superpowers/plans/2026-11-09-plan-b-agents-research-kronos.md`) is run by 15 agents defined in
`.claude/agents/<name>.md`: YAML frontmatter (`name`, `description`, `model`, `tools`) and the body sections `## Role`,
`## Inputs`, `## Output contract`, `## Rules`. Workflows call each one with `agentType` = its name and the model alias
`fable` (orchestrator) or `opus` (everyone else). `tests/test_agents.py` checks the roster.

Agents do research only. Every number comes from the deterministic CLI; promotion is decided by code
(`u2algo/research/gate.py`), which no agent can override.

| Agent | Phase | Model | Tools | Job |
|---|---|---|---|---|
| `orchestrator` | Plan, judge, epoch | `claude-fable-5-1` | Read, Grep, Glob, Bash, Write | picks 2–3 hypotheses and domain agents, assigns old / new bases, writes seed briefs, epoch brainstorms and the iteration rationale |
| `s1-structure` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | swings, BOS / CHoCH, HTF→LTF alignment (S1) |
| `s2-levels` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | key levels, liquidity magnets, targets (S2) |
| `s3-regime` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | market phase, volatility, session, seasonality filters (S3) |
| `c1-patterns` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | confirmation patterns, LTF structure shift (C1) |
| `c2-fvg-ob` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | OB / FVG / breaker zones, sweeps, imbalance targets (C2) |
| `c3-po3` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | Po3 session cycle, intraday windows (C3) |
| `e1-sizing` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | structure stops, stop distance vs cost in R (E1) |
| `e2-trade-mgmt` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | limit life, partial TP, break-even, targets, time exits (E2) |
| `e3-guardian` | Propose | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | cross-symbol concentration, correlation (E3) |
| `part-engineer` | Build | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write, Edit | builds requested parts test-first with a mandatory look-ahead test, commits |
| `backtest-analyst` | on demand | `claude-opus-5-5` | Read, Bash | runs `validate` / `batch` / `backtest` / `gate` and relays the numbers verbatim |
| `loss-analyst` | Analyze | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | one per TF champion: loss categories → hypotheses with loss share |
| `comparator` | Judge | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | one per TF: diff + metrics + trade overlap → one merged recipe |
| `overfit-auditor` | Judge | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | per run passing the numeric gate: OK / WARN / BLOCK |

S1…E3 are the sections of `docs/reference/efloud_trade_agents_team.md`; each domain agent's Role lists which of its
section's setup ideas the current recipe schema expresses and which need a part request.

## One iteration

1. **Analyze** (improve mode): one `loss-analyst` per TF champion reads `python -m u2algo losses <run>` →
   hypotheses `{id, domain_agent, change, rationale, loss_share, needs_part}`.
2. **Plan**: `orchestrator` picks 2–3 hypotheses (large loss share first, alternating domains), each applied to the TF
   champion (`old`) and the latest merged recipe (`new`); seed mode assigns 3 domain agents fresh briefs.
3. **Propose**: each assigned domain agent writes challengers in `recipes/gen/` and runs `python -m u2algo validate`;
   ideas the schema cannot express become part requests.
4. **Build**: one `part-engineer` per part request, sequentially.
5. **Batch** (controller, not an agent): `python -m u2algo batch --recipes CSV --tfs 3m,5m,15m`.
6. **Judge**: `comparator` per TF; `overfit-auditor` per run that passes `python -m u2algo gate`; `orchestrator`
   writes the rationale.
7. **Finish** (controller): `python -m u2algo finish-iteration` applies the gate, appends the ledger, updates
   `research/champions.json` and writes `docs/reports/research/e{E}-i{I}.md`.

## Conventions

- Hypothesis ids: `H-e{E}-i{I}-{tf}-{n}` (loss-analyst), `H-e{E}-i1-seed-{n}` (seed briefs),
  `H-e{E}-i{I}-merge-{tf}` (comparator merges).
- Generated recipes: `recipes/gen/e{E}-i{I}-{agent}-{k}.yaml`, `name` = file stem, top-level
  `meta: {hypothesis: H-..., base: <recipe name>, agent: <agent name>}` (merges add `merges: [...]`). One hypothesis per
  challenger: every field `python -m u2algo diff <base> <file>` lists traces to `meta.hypothesis`.
- Part request: `{name, kind, behaviour, test_cases, recipes}` with `kind` ∈ trigger | structure | entry | sl | tp |
  filter | lifecycle and `recipes` = the challenger files that wait for the part.

## Rules shared by every agent

- Never run `--open-holdout` and never read `research/ledger/holdout.jsonl`; the controller alone opens the
  holdout (spec §2.6). Never read `splits.holdout`, `per_symbol.*.holdout`, or any run JSON or report produced by a
  holdout opening: the controller writes those to `research/holdout/` (Plan B Task 3 runbook), never to
  `research/runs/` (where `backtest` without `--out` would overwrite the champion run the agents read) or
  `docs/reports/research/`.
- Read only (besides the workflow's arguments): recipes, `u2algo/`, `tests/`, `.claude/agents/`, `docs/agents.md`,
  `docs/reference/*.md`, the spec, `research/ledger/iterations.jsonl`, `research/champions.json`, run and batch JSONs
  in `research/runs/` and the iteration reports `docs/reports/research/e{E}-i{I}.md`; of a run JSON only the header
  (`recipe` … `uses_kronos`), `splits.search`, `splits.validation`, `per_symbol.*.search`, `search_trades` and
  `funnel`. Validation is pooled-only (never `per_symbol.*.validation`); design choices use search-split evidence,
  validation belongs to the gate. Every agent's `## Rules` carries both bullets; `tests/test_agents.py` checks them.
- Numbers only from tool output (run JSON, `losses`, `gate`, `diff`, ledger) or from a command the agent shows.

## Dependencies on Plan B Task 2

The agents use CLI commands that arrive with Plan B Task 2: `validate`, `losses`, `batch`, `finish-iteration`,
`new-epoch`, and the trade fields `mae_r`, `mfe_r`, `bars_held`, `bias_1d`, `hour_utc`. Task 2 also makes
`u2algo/recipe.py` accept the free-form top-level `meta` mapping (kept as `Recipe.meta`, ignored by `recipe_hash` and
`diff_recipes`; the four ported hashes are pinned in `tests/test_recipe.py`). Without it `parse_recipe` rejects every
generated recipe with `meta: unknown key`, so `validate` would fail every propose run.
