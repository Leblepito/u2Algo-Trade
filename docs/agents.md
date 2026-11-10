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
| `backtest-analyst` | Judge (gate table), on demand | `claude-opus-5-5` | Read, Bash | runs `validate` / `batch` / `backtest` / `gate` and relays the numbers verbatim |
| `loss-analyst` | Analyze | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | one per TF champion: loss categories → hypotheses with loss share |
| `comparator` | Judge | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | one per TF: diff + metrics + trade overlap → one merged recipe |
| `overfit-auditor` | Judge | `claude-opus-5-5` | Read, Grep, Glob, Bash, Write | per run passing the numeric gate: OK / WARN / BLOCK |

S1…E3 are the sections of `docs/reference/efloud_trade_agents_team.md`; each domain agent's Role lists which of its
section's setup ideas the current recipe schema expresses and which need a part request.

## One iteration

Steps 1–4 are the workflow `.claude/workflows/research-propose.js`, step 6 is `.claude/workflows/research-judge.js`;
the controller runs them and the glue between them as written in `docs/research/RUNBOOK.md` (exact commands, the
§2.6 selection after iteration 10, the §2.7 epoch procedure).

1. **Analyze** (improve mode): one `loss-analyst` per TF champion (never a `<tf>-kronos` one) reads
   `python -m u2algo losses <run>` → hypotheses `{id, domain_agent, change, rationale, loss_share, needs_part}`.
2. **Plan**: `orchestrator` picks 2–3 hypotheses (large loss share first, alternating domains), each applied to the TF
   champion (`old`) and the latest merged recipe (`new`); seed mode assigns 3 domain agents fresh briefs.
3. **Propose**: each assigned domain agent writes challengers in `recipes/gen/` and runs `python -m u2algo validate`;
   ideas the schema cannot express become part requests.
4. **Build**: one `part-engineer` per part request, sequentially.
5. **Batch** (controller, not an agent): `python -m u2algo batch --recipes CSV --tfs 3m,5m,15m`.
6. **Judge**: `backtest-analyst` runs `python -m u2algo gate` for every batch run against its track's champion
   (numeric gate, auditor at its default); then `comparator` per TF (non-Kronos runs) and `overfit-auditor` per run
   that passes it, concurrently; `orchestrator` writes the rationale.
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
- Kronos recipes (epoch ≥ 2; `docs/research/RUNBOOK.md` "Kronos recipes"): a recipe with `filters.kronos` is scored on
  the Kronos splits (spec §2.1) and gated only in its TF's own track `<tf>-kronos` of `research/champions.json`
  (`3m-kronos`, `5m-kronos`, `15m-kronos`; without a champion the first Kronos run with search n ≥ 30 becomes it).
  A masked Kronos run loads bars only up to the holdout start, and its run JSON in `research/runs-kronos/` holds
  pooled numbers only (no `search_trades`, no per-symbol summaries): its search split lies inside the other recipes'
  validation split. No `loss-analyst` reads a Kronos run; comparators skip them. Promotion follows the same rules as
  for every other run: the gate (code) bootstraps a Kronos run on its gate-only sidecar
  `research/runs-kronos/private/<run stem>.gate.json` (its search net R, one float per search trade in open-time
  order, written with the run by `batch` / `backtest`; no agent reads it), so a Kronos challenger can replace its
  track's champion. Kronos parameters are the recipe's; domain agents write `filters.kronos`: `lookback: 256`,
  `sample_count: 1` unless the hypothesis argues otherwise (forecast run time).

## Rules shared by every agent

- Never run `--open-holdout` and never read `research/ledger/holdout.jsonl`; the controller alone opens the
  holdout (spec §2.6). Never read `splits.holdout`, `per_symbol.*.holdout`, or any run JSON or report produced by a
  holdout opening: the controller writes those to `research/holdout/` (Plan B Task 3 runbook), never to
  `research/runs/` (where `backtest` without `--out` would overwrite the champion run the agents read) or
  `docs/reports/research/`.
- Read only (besides the workflow's arguments): recipes, `u2algo/`, `tests/`, `.claude/agents/`, `docs/agents.md`,
  `docs/reference/*.md`, the spec, `research/ledger/iterations.jsonl`, `research/champions.json`, run and batch JSONs
  in `research/runs/` and `research/runs-kronos/` (same keys; a Kronos run has no `search_trades` and no
  `per_symbol.*.search`), never `research/runs-kronos/private/` (or any run directory's `private/`: gate-only
  sidecars), the epoch-0 runs in `docs/reports/baseline-runs/` (the 4 ported recipes; the epoch-0
  champions) and the iteration reports `docs/reports/research/e{E}-i{I}.md`; of a run JSON only the header
  (`recipe` … `uses_kronos`), `splits.search`, `splits.validation`, `per_symbol.*.search`, `search_trades` and
  `funnel`. Validation is pooled-only (never `per_symbol.*.validation`); design choices use search-split evidence,
  validation belongs to the gate. Every agent's `## Rules` carries both bullets; `tests/test_agents.py` checks them.
- Numbers only from tool output (run JSON, `losses`, `gate`, `diff`, ledger) or from a command the agent shows.

## Research CLI and the facts the agents read (Plan B Task 2)

- `python -m u2algo validate PATH...`: prints `ok <path> <name> <hash>` per valid recipe; every error on stderr and
  exit 1 when one is invalid. A recipe's `name` must equal its file stem. The top-level `meta` mapping is free-form
  (kept as `Recipe.meta`, ignored by `recipe_hash` and `diff`, so the four ported hashes are unchanged —
  pinned in `tests/test_recipe.py`); every other key stays strict.
- `python -m u2algo batch --recipes CSV --tfs 3m,5m,15m [--out-dir research/runs]` (controller): each (recipe, TF)
  through the backtest's per-symbol workers with the gate model (`fills`, `through`), all 10 coins, the default
  window (a Kronos recipe's ends at the holdout start), holdout masked. Run JSONs
  `research/runs/<recipe>__<hash>__<tf>.json` (Kronos recipes: `research/runs-kronos/`, with the gate sidecar in
  its `private/`); batch JSON
  `research/runs/batch-<first recipe>-<number of runs>.json` = `{recipes, tfs, costs, fill_rule, symbols, start, end,
  runs: [{recipe, name, hash, tf, run, end}], failures: [{recipe, name, hash, tf, failed_symbols}]}` (`recipe` / `run`
  are paths, `end` the run's exclusive end day; `VERDICTS.json` keys are the `run` paths).
- `python -m u2algo finish-iteration --epoch E --iteration I --batch BATCH.json --verdicts VERDICTS.json
  --rationale RATIONALE.md` (controller): only the iteration after `research/state.json` (`{"epoch", "iteration"}` =
  the last finished one; else exit 2, nothing written). Gates each run with `u2algo.research.gate.decide` against the
  champion of its track (the TF; `<tf>-kronos` for a Kronos recipe) at the start of the iteration and its
  `VERDICTS.json` verdict (`{"<run path>": "OK"|"WARN"|"BLOCK"}`; a run that passes the numeric gate without a
  verdict refuses the whole call); per track the promoted run with the highest search net avg R becomes champion.
  Writes one ledger record per run, `research/champions.json`, `docs/reports/research/e{E}-i{I}.md` and the new
  state. `python -m u2algo new-epoch` → epoch + 1, iteration 0.
- Ledger records (`research/ledger/iterations.jsonl`) from `finish-iteration`: `epoch, iteration, recipe, hash,
  entry_tf, costs, fill_rule, uses_kronos` (from epoch 2 on; absent = false), `splits` (search + pooled validation;
  a Kronos record's windows are the Kronos splits), `champion` (recipe name compared against, or
  null), `auditor` (verdict, null = not audited because the numeric gate failed), `gate {promote, reasons}`,
  `selected` (became champion), `run`, `recipe_path`, `meta` (the recipe's `meta`: hypothesis, base, agent, merges),
  `rationale` (path of the iteration report, which holds the orchestrator's rationale text). The epoch-0 baseline
  records have no `selected` / `recipe_path` / `meta`.

### Trade facts in `search_trades`

Besides `symbol, dir, open_t, close_t, entry, sl, tp1, tp2, r, why, legs, src, net_r`, each trade carries:

| Field | Meaning |
|---|---|
| `mae_r` | worst excursion in R from the fill price, fill bar to closing bar (≤ 0) |
| `mfe_r` | best excursion in R from the fill price, bars after the fill bar to the closing bar (≥ 0; the fill bar's favourable extreme may precede the fill, the same assumption that keeps the engine from filling a TP on the fill bar) |
| `bars_held` | entry-TF bars from the fill bar to the closing bar (0 = closed on the fill bar) |
| `bias_1d` | the recipe's 1d bias at the fill bar: 1 / −1; 0 = undefined, or the recipe has no `filters.bias_1d` |
| `hour_utc` | UTC hour of `open_t` |

Runs written before these fields existed are refused by `losses` with a "re-run" message. The three epoch-0 champion
runs `docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__{3m,5m,15m}.json` were re-run with the engine that writes
these fields (same hash; splits, funnel, per-symbol numbers and every trade's other fields unchanged), so `losses`
accepts every champion (`tests/test_champions.py`). The nine other baseline copies (not champions) predate the fields.

### Loss facts (`python -m u2algo losses RUN.json`)

JSON over `search_trades` only (`u2algo/research/losses.py`); refuses holdout runs. Winner = gross `r` > 0.05 (the run
JSON's `wins`), loser = every other trade; `loss_share` = losers in the group / all losers of the search split; null
for undefined averages, medians and shares.

| Key | Content |
|---|---|
| `run` | `recipe, hash, entry_tf, costs, fill_rule, uses_kronos` of the run |
| `definitions` | the definitions above, as text |
| `all` | group over every search trade |
| `by_why` | group per exit reason present (`BE`, `MAX_HOLD`, `SL`, `TP1`, `TP2`) |
| `by_dir` | `long`, `short` |
| `by_hour_utc` | `00-08`, `08-16`, `16-24` (from `hour_utc`) |
| `by_bias_1d` | `with` (bias = dir), `against` (bias = −dir), `none` (bias 0) |
| `by_symbol` | per symbol |
| `by_month` | per UTC `YYYY-MM` of `open_t` |
| `by_risk_pct` | `<0.25`, `0.25-0.5`, `0.5-1`, `1-2`, `>=2` with risk % = \|entry − sl\| · 100 / entry (lower edge included) |
| `reached_1r_then_lost` | `{losers, loss_share}` of losers with `mfe_r` ≥ 1.0 |
| `never_worked` | `{losers, loss_share}` of losers with `mfe_r` < 0.3 |
| `median_bars_held` | `{winners, losers}` |
| `same_day_multi_symbol_losers` | `{groups, losers, loss_share}`: (UTC day of `open_t`, dir) groups whose losers sit on ≥ 2 symbols |
| `funnel` | the run's funnel, copied |

A group is `{n, winners, losers, loss_share, avg_r, avg_net_r, avg_cost_r, net_total_r}` (`avg_cost_r` = mean of
`r − net_r`). Loss-analyst categories map to keys: reached 1R then lost → `reached_1r_then_lost`, BE / MAX_HOLD exits →
`by_why`, winner vs loser holding → `median_bars_held`; never worked → `never_worked`; against the 1d bias →
`by_bias_1d.against`; session clusters → `by_hour_utc`; calendar clusters → `by_month`; symbol concentration →
`by_symbol`, same-day clusters → `same_day_multi_symbol_losers`; cost-heavy losers → `by_risk_pct` (`avg_cost_r`);
targets never reached → `funnel` (`RR_LT_MIN`, `NO_TARGET`) and `reached_1r_then_lost`.
