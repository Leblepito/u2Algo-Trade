# Research loop runbook (controller)

The **controller** is the main Claude Code session in this repository. It runs the deterministic glue around the two
research workflows — `.claude/workflows/research-propose.js` and `.claude/workflows/research-judge.js` — and it is the
only actor that runs `finish-iteration`, `new-epoch` and the §2.6 holdout opening. Agents never do (their files forbid
it). Spec: `docs/superpowers/specs/2026-11-09-u2algo-trade-design.md` §2.4–§2.7; agents and CLI facts:
`docs/agents.md`.

## Conventions

- Run every command from the repository root with the repo venv `.venv/Scripts/python` (Windows; `.venv/bin/python`
  elsewhere). Bare `python` on the research machine is another interpreter. The workflows tell their agents the same.
- Placeholders: `<E>` epoch, `<I>` iteration, `<I-1>` / `<E+1>` the previous iteration / next epoch, `<tf>` entry TF,
  `<batch>` the batch JSON path, `<recipe>` a recipe path, `<name>` / `<hash>` its name and hash. Write them out as
  literal values: Bash tool calls keep no shell variables.
- Per-iteration files: `research/iterations/e<E>-i<I>/` holds `propose.json` (propose result), `batch.log`,
  `judge.json` (judge result), `VERDICTS.json` and `RATIONALE.md`. They are committed with the iteration.
- Holdout material lives only in `research/holdout/` and `research/ledger/holdout.jsonl`. Nothing from it goes into
  a workflow's `args` / `notes`, an agent prompt, `research/iterations/` or an iteration report; when an epoch ends
  the agents learn only that §2.6 was not positive. A market read given to agents (the new epoch's Kronos analysis)
  stops at the holdout start too.
- Workflow calls: `Workflow({scriptPath: "<script>", args: {...}})`, where `args` are JSON values (the champions object,
  not a string). A failed or interrupted run is resumed with the same `scriptPath` and `args` plus
  `resumeFromRunId: "<runId>"`. An agent that returned a value replays as it was, from the run's journal. An agent
  that returned nothing (it died or was skipped) is journaled as `failed`, not as a result, so on resume it runs
  again, and so does every agent call after it (each call's cache key chains on the one before; checked in the
  Claude Code 2.1.319 runtime). A wrong answer is a value, so a resume cannot fix it: step 4 says what to do then.
- When Claude Code was started outside this repository, its `.claude/agents/` are not registered (`agent type
  'orchestrator' not found`). Then pass `inline_agents: true` in both workflows' `args`: each agent runs on its model
  (`fable` / `opus`) with its agent file read as binding instructions.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stage paths explicitly.

## One iteration

### 0. Preconditions

1. `git status --short`: no tracked changes left over (untracked `research/runs/` and `research/runs-kronos/` are
   gitignored).
2. Read `research/state.json` and `research/champions.json`: `<E>` = `epoch`, `<I>` = `iteration` + 1. When
   `iteration` is 10, run "After iteration 10" first. Mode: `"seed"` when `<I>` = 1, else `"improve"`.
3. Improve mode: every champion run must give loss facts (the loss-analysts start there); once per TF champion
   (`3m`, `5m`, `15m`; the `-kronos` tracks have no loss facts and no loss-analyst, see "Kronos recipes"):

   ```bash
   .venv/Scripts/python -m u2algo losses <champion run> > /dev/null
   ```

4. `.venv/Scripts/python -m pytest -q` is green.

### 1. Propose (workflow)

```text
Workflow({scriptPath: ".claude/workflows/research-propose.js",
          args: {epoch: <E>, iteration: <I>, mode: "seed" or "improve",
                 champions: <the research/champions.json object>,
                 merged: <"merged" of research/iterations/e<E>-i<I-1>/judge.json; [] when <I> = 1>,
                 notes: "<controller notes, e.g. 3m dropped last iteration; '' when none>"}})
```

Phases: Analyze (improve: one `loss-analyst` per TF champion, none on a `-kronos` track) → Plan (`orchestrator`,
Fable; it sees all six tracks and may assign a Kronos hypothesis on any TF) → Propose (assigned domain
agents in parallel, files `recipes/gen/e<E>-i<I>-<agent>-<k>.yaml`) → Build (one `part-engineer` per part request,
strictly sequential; each commits its own part). Write the result as `research/iterations/e<E>-i<I>/propose.json`.
Its `recipes` list is the batch input: this iteration's validated challengers plus the previous iteration's comparator
merges (spec §2.4: the merge is backtested too). `dropped` lists what was left out and why.

If the workflow throws in Build (a part-engineer returned nothing), inspect `git status` / `git log -3` first; when a
part-engineer left uncommitted code, bring the working tree back to the last commit for its files only (ask the
operator if unsure), then resume. The dead part-engineer runs again; the ones before it replay and build nothing twice.

### 2. Validate

```bash
.venv/Scripts/python -m u2algo validate <every path in propose.json "recipes", space-separated>
```

Exit 0 is required. A recipe that fails is removed from the batch list and added to `propose.json` `dropped` with the
printed error; never edit an agent's recipe. When `parts` is non-empty, `.venv/Scripts/python -m pytest -q` must be
green before the batch.

### 3. Batch (background)

Bash tool with `run_in_background: true`:

```bash
.venv/Scripts/python -m u2algo batch --recipes <validated recipes, comma-separated> --tfs 3m,5m,15m > research/iterations/e<E>-i<I>/batch.log 2>&1
```

Wait for the completion notification (do not poll). The last line of `batch.log` reads `batch: <n> run(s) written,
<m> failed -> <batch>`. Exit 1: some runs failed (listed under `failures` in the batch JSON; the others ran). Exit 2:
an invalid recipe, nothing ran — back to step 2. The run JSONs of Kronos recipes land in `research/runs-kronos/`, their
bars ending at the holdout start ("Kronos recipes"); the batch JSON lists them with the others and each run's `end`.
When 3m does not fit the time budget (spec §4),
decide it before starting and use `--tfs 5m,15m` instead; say so in the commit message and in the next propose
`notes` — never silently.

### 4. Judge (workflow)

```text
Workflow({scriptPath: ".claude/workflows/research-judge.js",
          args: {epoch: <E>, iteration: <I>, batch: "<batch>",
                 champions: <the research/champions.json object, unchanged since step 0>}})
```

Phases: Gate (`backtest-analyst` runs `python -m u2algo gate` per batch run against its track's champion: `<tf>`, or
`<tf>-kronos` for a run with `uses_kronos` true; auditor at its default) → Compare (one `comparator` per TF over its
non-Kronos runs; merged recipe `recipes/gen/e<E>-i<I>-comparator-<k>.yaml`, k = 1 / 2 / 3 for 3m / 5m / 15m) and
Audit (one `overfit-auditor` per run that passes the numeric gate, against its track's champion) concurrently →
Rationale (`orchestrator`). Each comparator's reference is its TF champion. In iteration 1 the four ported recipes' epoch-0 runs (from the ledger) are
extra anchors, and the reference stays the TF champion. Write the result as
`research/iterations/e<E>-i<I>/judge.json`. When `unaudited` is not empty, resume the workflow until it is: a dead
auditor runs again on resume, and `finish-iteration` refuses a run that passes the numeric gate without a verdict.
Resume the same way when the workflow throws because the gate table or the rationale came back empty.

A wrong gate table needs a fresh run instead. Suppose step 6 refuses with `not in the batch` or `pass the numeric gate
but have no overfit-auditor verdict` while `unaudited` is empty. Then the backtest-analyst mis-copied a run's `path` or
`promote`. That table is a value, so a resume replays it. Recover like this:

1. Delete the merged recipes the first run's comparators wrote: `rm -f recipes/gen/e<E>-i<I>-comparator-*.yaml`.
   They are not committed yet, and a merge the new run does not make must not reach the step-7 commit or the next
   iteration's bases.
2. Call the workflow again with the same `args`, without `resumeFromRunId`. Every agent runs again.
3. Replace `judge.json` with the new result, then redo steps 5 and 6.

### 5. VERDICTS.json and RATIONALE.md

- `research/iterations/e<E>-i<I>/VERDICTS.json` = `judge.json` `verdicts`, unchanged
  (`{"<run path>": "OK" | "WARN" | "BLOCK"}`; keys are the batch's run paths).
- `research/iterations/e<E>-i<I>/RATIONALE.md` = `judge.json` `rationale`, verbatim.

The controller never edits a verdict or the rationale.

### 6. Finish (code decides)

```bash
.venv/Scripts/python -m u2algo finish-iteration --epoch <E> --iteration <I> --batch <batch> --verdicts research/iterations/e<E>-i<I>/VERDICTS.json --rationale research/iterations/e<E>-i<I>/RATIONALE.md
```

It gates every run against the champion of its track (spec §2.5): `<tf>`, or `<tf>-kronos` for a recipe with
`filters.kronos` (a Kronos run never meets the plain champion; its bootstrap reads the gate sidecars, "Kronos recipes"
rule 4), appends `research/ledger/iterations.jsonl`, updates
`research/champions.json`, writes `docs/reports/research/e<E>-i<I>.md` and advances `research/state.json`, then prints
the champion table (`new` / `kept`). Exit 2 writes nothing: read the message, fix the input (never the gate) and rerun.
For the two verdict refusals named in step 4, that fix is the fresh judge run described there; the controller never
edits `VERDICTS.json` itself.

**Bootstrap pairing (controller decision, 2026-11-12, from e3-i4 on).** For a plain pair the gate's bootstrap is paired
by UTC week: each resample draws weeks of `open_t` with replacement, and both runs are scored on the same weeks, so
shared trades cancel. Before this, the two trade sets were resampled independently. A challenger is mostly its
champion's trades, so that scheme counted each shared trade twice as noise, and challengers that beat the champion on
both splits still failed. A Kronos pair keeps the independent scheme, because its sidecar has no timestamps. Every
other criterion is unchanged, and so is the holdout test (§2.6).

Earlier ledger verdicts stand. e3-i4 was judged entirely under the new scheme: its first judge run was stopped before
any verdict was written. Design, questions and alternatives:
`docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md`.

**Nested-subset rule and source-only cuts (controller decision, 2026-11-13, from epoch 4 on).** The epoch-3 holdout
(5m e3-i6-s3-regime-1: validation +0.282, holdout n 19 net -0.847) was a line of filter cuts read off the search
loss tables and stacked one on another. From epoch 4:

- **Gate (code).** A plain challenger is a subset cut when at most 5 % of its search trades are new (by symbol, dir,
  open_t). A subset cut that removes 1-29 champion trades is not promoted: `subset cut removes N champion search
  trades (< 30) and adds M`. Exit changes (nothing removed) and new families (mostly new trades) are not affected.
- **Process (controller direction).** No filter cut whose threshold is read off a loss table. A cut is proposed only
  with a value fixed by the source documents (`mpa_youtube_analysis.md`, `efloud_reference_videos_analysis.md`), and
  the recipe header cites where the value comes from.
- **Epochs.** Each epoch opens with new setup families (§2.7).

Design: `docs/superpowers/specs/2026-11-13-epoch4-anti-overfit-design.md`.

### 7. Commit

1. Version each new champion run (`new` in the printed table). `research/runs/` and `research/runs-kronos/` are
   gitignored, but the champion run is what `tests/test_champions.py` and the next loss-analyst read, and its path is
   the one in the ledger:

   ```bash
   git add -f <run path of each new champion>
   ```

   A new `-kronos` champion also needs its gate sidecar, which the next Kronos challenger's bootstrap reads ("Kronos
   recipes" rule 4): `git add -f research/runs-kronos/private/<run stem>.gate.json` (run stem = the run file name
   without `.json`).

2. `.venv/Scripts/python -m pytest -q` (green; `tests/test_champions.py` checks the new champions).
3. Commit the iteration:

   ```bash
   git add research/state.json research/champions.json research/ledger/iterations.jsonl docs/reports/research/e<E>-i<I>.md research/iterations/e<E>-i<I> recipes/gen/e<E>-i<I>-*.yaml
   git commit -m "research: e<E>-i<I> <one-line outcome>" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
   ```

Then start the next iteration at step 0.

## Kronos recipes

**Controller decision (2026-11-10, operator-delegated via /goal):** epoch 1 ran without Kronos recipes and ended not
positive (its S4 record `research/holdout/e<E>-selection.md`, E = 1), so from epoch 2 on Kronos recipes run in the
loop under these rules (code: `u2algo/__main__.py`, `u2algo/engine/metrics.py`, `u2algo/research/iterate.py` and the
two workflows):

1. **Separate track per TF.** A recipe with a `filters.kronos` block is scored on `KRONOS_SPLITS` (search 2025-09-01 →
   2026-01-01, validation 2026-01-01 → 2026-05-01), any other on `SPLITS` (spec §2.1), so their numbers cover
   different windows. `research/champions.json` holds, besides `3m` / `5m` / `15m`, the optional keys `3m-kronos`,
   `5m-kronos` and `15m-kronos` (same `{recipe, hash, run}` value; a key appears with its first champion).
   `finish-iteration` gates a Kronos run only against its TF's `-kronos` champion, never against the plain one
   (`gate.decide`'s `uses_kronos` check still fails a mixed pair), and the first Kronos run with
   search n ≥ 30 becomes that track's champion. The judge's Gate and Audit phases use the run's track champion the
   same way. The §2.6 selection (S1) compares all six tracks.
2. **Masked runs end at the holdout start.** `batch`, and a masked `backtest` (every run but a holdout opening), load
   a Kronos recipe's bars only up to the holdout start (2026-05-01, `SPLITS["holdout"][0]`; an earlier `--end` stays),
   so no forecast reads a holdout bar; the batch JSON records each run's `end`. A position still open at that instant
   is not a trade (at most one per symbol: one position per symbol at a time). A holdout opening of a Kronos recipe
   (S2) runs the full window and so forecasts the holdout months once. Kronos parameters are whatever the
   recipe says; agents start from `lookback: 256` and `sample_count: 1` unless a hypothesis argues otherwise
   (`docs/agents.md` and the domain agents' Rules). Plan B Task 4 estimate per recipe × TF, uncached: about 510–710
   forecasts, 9–12 min at (256, 1) and 35–50 min at (512, 3). Forecasts start at 2025-08-22 (the Kronos search start
   minus the 10-day warm-up; earlier setups do not arm, funnel `KRONOS_EARLY`), and the cache `data/kronos/` serves a
   forecast again to the other entry TFs and to every recipe with the same Kronos parameters.
3. **Masked trades.** Kronos run JSONs go to `research/runs-kronos/` (the `backtest` default; `batch --kronos-out-dir`)
   with `search_trades` and `per_symbol` empty: the Kronos search split lies inside the other recipes' validation
   split, so agents see a Kronos run's pooled numbers only, like validation. The agents' read allowlist names
   `research/runs-kronos/` with the same key rules and excludes its `private/` directory (rule 4). No loss-analyst
   runs on a `-kronos` champion (the propose workflow's Analyze skips those tracks; its Plan may still assign a Kronos
   hypothesis on any TF), and the judge's comparators leave Kronos runs out (no trades to overlap); the judge takes a
   run's track from its path (`research/runs-kronos/`) and logs a mis-copied `uses_kronos`.
4. **The gate reads the sidecar.** Every Kronos run JSON is written together with its gate-only sidecar
   `research/runs-kronos/private/<run stem>.gate.json` (`<run dir>/private/` for another `--out` or
   `--kronos-out-dir`) = `{run, hash, entry_tf, search_net_r}`: the search trades' net R, one float per trade in
   open-time order, no symbol, no timestamp. `gate.decide` (the `gate` CLI and `finish-iteration`) bootstraps a Kronos
   run, challenger and champion, on that list instead of the run JSON's empty `search_trades`; every other criterion
   is unchanged, so a Kronos challenger replaces its track's champion by the same rules as any other run. A Kronos run
   without its gate sidecar, or with one that does not match it (run file, hash, entry TF, search n), is not promoted,
   and the reason says so (`... without its gate sidecar ...`). A champion without one blocks its track until the
   controller restores it: `.venv/Scripts/python -m u2algo backtest --recipe <recipe> --tf <tf>` (its defaults are
   the batch's, so the same trades) rewrites the run and its sidecar. Step 7 versions a new Kronos champion's sidecar
   with its run; no agent reads `private/` (the allowlist excludes it).

History (Plan B Task 4 review to 2026-11-10): `batch` and `backtest` refused every Kronos recipe (`KRONOS_HOLD`, exit
2) while three operator questions were open: run time (a masked run also forecast the holdout months), gate windows (a
Kronos run cannot be compared with a champion scored on `SPLITS`, and every TF held one) and validation trades (a
Kronos run's search trades are per-trade facts of the other recipes' validation window). Epoch 1 ran under that hold.
The rules above are the controller's answers: a separate track per TF, masked runs that end at the holdout start, and
masked trades in a directory of their own. In the first version the bootstrap read the run JSON's empty
`search_trades`, so its bound was undefined for every Kronos pair and no Kronos challenger could ever replace a Kronos
champion; the sidecar of rule 4 lifted that (controller decision, Kronos track review, 2026-11-10).

## After iteration 10: selection and holdout (spec §2.6)

Only when `research/state.json` is `{"epoch": <E>, "iteration": 10}`. This is the only place the holdout is opened, by
the controller alone.

### S1. Side by side and selection

Report the six track champions side by side (`3m`, `5m`, `15m`, `3m-kronos`, `5m-kronos`, `15m-kronos`; see "Kronos
recipes") and select the track whose champion has the best validation net avg R with at least 15 validation trades
(ties: the first in that order). The two kinds of track are ranked over different windows: a plain track's validation
covers 2025-07-01 → 2026-05-01, 10 months (`SPLITS`), a `-kronos` track's 2026-01-01 → 2026-05-01, 4 months
(`KRONOS_SPLITS`). A masked Kronos run also leaves out the positions still open at the holdout start (at most one per
symbol; "Kronos recipes" rule 2), which the full-window opening of S2 keeps, so S3's validation check of an opened
Kronos run can differ slightly from the number ranked here. The selection names the champion's entry TF for S2:

```bash
.venv/Scripts/python - <<'EOF'
# runbook: select-tf
import json
from pathlib import Path
champs = json.load(open("research/champions.json", encoding="utf-8"))
print("| Track | Champion | Hash | Search n | Search net avg R | Validation n | Validation net avg R |")
print("|---|---|---|---|---|---|---|")
best = None
for track in ("3m", "5m", "15m", "3m-kronos", "5m-kronos", "15m-kronos"):
    c = champs.get(track)
    if c is None:
        print(f"| {track} | none | | | | | |")
        continue
    run = json.load(open(c["run"], encoding="utf-8"))
    s, v = run["splits"]["search"], run["splits"]["validation"]
    print(f"| {track} | {run['recipe']} | {run['hash']} | {s['n']} | {s['net_avg_r']} | {v['n']} | {v['net_avg_r']} |")
    if v["n"] >= 15 and v["net_avg_r"] is not None and (best is None or v["net_avg_r"] > best[1]):
        best = (track, v["net_avg_r"], c["recipe"], run["recipe"], run["hash"], run["entry_tf"])
if best is None:
    print("selected: none (no champion with >= 15 validation trades)")
    print("open: no, cannot be positive (no track selected)")
else:
    track, val, recipe, name, h, tf = best
    print(f"selected: --recipe {recipe} --tf {tf} (track {track}, name {name}, hash {h}, validation net avg R {val})")
    led = Path("research/ledger/holdout.jsonl")
    seen = [json.loads(line) for line in led.read_text(encoding="utf-8").splitlines()] if led.exists() else []
    prior = [r["opening"] for r in seen if r["hash"] == h and r["entry_tf"] == tf]
    if val <= 0:
        print(f"open: no, cannot be positive (validation net avg R {val} <= 0; S3 needs > 0)")
    elif prior:
        print(f"open: no, cannot be positive (hash {h} on {tf} already opened as opening #{prior[0]}: "
              "the same trades again at a larger k)")
    else:
        print("open: yes")
EOF
```

The last line decides whether the holdout is opened:

- `open: yes`: go to S2.
- `open: no, cannot be positive (<reason>)`: §2.6 is not positive and the holdout stays shut. S3 could not pass, yet
  an opening would still count in k and tighten q = 0.10 / k for every later epoch. The reasons:
  - no track selected;
  - the selected validation net avg R is ≤ 0. S3's first check needs > 0, and it is the best eligible one, so no other
    track could pass either;
  - the same logic (hash; the name does not count) was already opened on this TF. That gives the same trades, and at
    a larger k the bootstrap bound can only drop.

  Skip S2 and S3: record the selection and the printed reason (S4), then S5 as not positive.

Controller decision (2026-11-10, operator-delegated via /goal): ACCEPTED — the holdout stays shut in these cases. Original note (Task 3 review): spec §2.6 says the selected champion's "holdout is opened". An
opening cannot be undone, so the runbook keeps the holdout shut in these cases until the operator rules otherwise.

### S2. Open the holdout

Only on `open: yes`. Open the holdout of the selected recipe on the selected TF (for a `-kronos` track: its entry TF;
the opening runs the full window, holdout forecasts included). One line; `--out` is mandatory: without it the opened
run would land in `research/runs/` (a Kronos recipe's in `research/runs-kronos/`), which agents read (the CLI accepts
only names ending in `__holdout.json` for it):

```bash
.venv/Scripts/python -m u2algo backtest --recipe <recipe> --tf <tf> --open-holdout --reason "e<E> spec 2.6 selection: <tf> champion <name>" --out research/holdout/<name>__<hash>__<tf>__holdout.json
```

The CLI appends the opening to `research/ledger/holdout.jsonl` before writing anything: `opening` = k (all openings so
far), `q` = 0.10 / k, `holdout` = the holdout split, `boot_lb` = the bootstrap lower bound of holdout net R at
confidence 1 − 0.10 / k.

### S3. Decide

Positive = validation net avg R > 0, holdout net avg R > 0 with ≥ 20 holdout trades, and `boot_lb` > 0:

```bash
.venv/Scripts/python - <<'EOF'
# runbook: holdout-verdict
import json
rec = json.loads(open("research/ledger/holdout.jsonl", encoding="utf-8").read().splitlines()[-1])
run = json.load(open(rec["run"], encoding="utf-8"))
v, h, lb = run["splits"]["validation"], rec["holdout"], rec["boot_lb"]
checks = [("validation net avg R > 0", v["net_avg_r"] is not None and v["net_avg_r"] > 0),
          ("holdout n >= 20", h["n"] >= 20),
          ("holdout net avg R > 0", h["net_avg_r"] is not None and h["net_avg_r"] > 0),
          (f"bootstrap lower bound > 0 at q = {rec['q']:.4f} (opening k = {rec['opening']})",
           lb is not None and lb > 0)]
for text, ok in checks:
    print(("PASS " if ok else "FAIL ") + text)
print("POSITIVE" if all(ok for _, ok in checks) else "NOT POSITIVE")
EOF
```

### S4. Record and commit

Write `research/holdout/e<E>-selection.md`:

- The side-by-side table and the selected track / TF / recipe / hash.
- Validation windows: plain tracks 2025-07-01 → 2026-05-01, 10 months; `-kronos` tracks 2026-01-01 → 2026-05-01,
  4 months; masked Kronos runs leave out the positions still open at the holdout start (S1).
- After an opening: the opening (k, q), holdout n / net avg R / `boot_lb`, the four checks and the decision. Without
  one: the `open: no` line and "not positive".

Then:

```bash
git add research/holdout research/ledger/holdout.jsonl
git commit -m "research: e<E> selection <tf> <name>: holdout <positive, not positive or not opened>" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Leave `research/ledger/holdout.jsonl` out of the `git add` while no opening has ever happened: the file does not
exist yet.)

### S5. Integration and what next

The selected TF + recipe goes to the paper runner at that TF's cadence whatever the result, opened or not (Plan C;
paper carries no money). Nothing goes to paper after `selected: none`. **Positive:** stop the loop; a Pine / live
proposal goes to the operator. **Not positive:** new epoch.

## New epoch (spec §2.7)

1. Kronos analysis of the 10 coins (spec §2.7(a), the `/kronos` analysis) with a **holdout cutoff**: every bar it
   reads must close by the holdout start, 2026-05-01 00:00 UTC (`u2algo/research/splits.py`).
   - Why: the file becomes the seed run's `notes`, so it reaches the orchestrator brainstorm, the seed plan and every
     domain agent. A read of the holdout window (2026-05-01 → 2026-11-08) would let the agents shape algorithm
     families around the period of the one unbiased test.
   - So the `kronos` skill is not run as it is: it reads the latest yfinance bars and takes no end date. Run Kronos on
     the cached klines (`data/cache/`) cut at 2026-05-01 with the repo's predictor (Plan B Task 4,
     `u2algo/kronos/predictor.py`, which takes any context frame). Until that predictor exists this step cannot be
     done: stop and ask the operator.
   - Write `research/epochs/e<E+1>-kronos.md` with one `## <COIN>` section per coin (BTCUSDT, ETHUSDT, XRPUSDT,
     DOGEUSDT, SOLUSDT, BNBUSDT, TRXUSDT, LINKUSDT, BCHUSDT, ADAUSDT). Each section has a
     `- context (<tf>): <first bar open> to <last bar open>` line per TF read, in ISO dates (`YYYY-MM-DD`); the
     forecast band (prediction and confidence interval) as a move over the next N bars, without dates; and the regime
     per TF (3m / 5m / 15m / 1h / 4h / 1d) as of the cutoff.
   - Market facts only: no recipe result, no holdout number, no date on or after 2026-05-01.
   - Check the file before its text goes anywhere. Exit 0 and `kronos-cutoff: OK` are required. On `REFUSED`, fix the
     file, never the check. (The block below is not indented because a heredoc's `EOF` must start its line.)

```bash
.venv/Scripts/python - research/epochs/e<E+1>-kronos.md <<'EOF'
# runbook: kronos-cutoff
import re, sys
from datetime import datetime, timezone
from u2algo.__main__ import SYMBOLS
from u2algo.research.splits import SPLITS
cutoff = datetime.fromtimestamp(SPLITS["holdout"][0] / 1000, timezone.utc).date().isoformat()
text = open(sys.argv[1], encoding="utf-8").read()
bad = [f"date {d} is not before the holdout start {cutoff}"
       for d in sorted(set(re.findall(r"\d{4}-\d{2}(?:-\d{2})?", text))) if d >= cutoff[:len(d)]]
sections = dict(re.findall(r"^## (\S+)[^\n]*\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S))
bad += [f"{s}: no '## {s}' section with a '- context (<tf>): <first bar open> to <last bar open>' line"
        for s in SYMBOLS if not re.search(r"^- context\b.*\d{4}-\d{2}-\d{2}", sections.get(s, ""), flags=re.M)]
for b in bad:
    print("REFUSED " + b)
print("kronos-cutoff: " + ("REFUSED" if bad else "OK"))
sys.exit(1 if bad else 0)
EOF
```

Controller decision (2026-11-10, operator-delegated via /goal): ACCEPTED — the epoch `/kronos` read is cut at the holdout start. Original note (Task 3 review): spec §2.7(a) names a `/kronos` analysis with no cutoff. A summary
of a latest-bars run cannot leave out the holdout window its context lies in, so the cutoff stands until the operator
rules otherwise.

2. Start the epoch:

   ```bash
   .venv/Scripts/python -m u2algo new-epoch
   ```

   (`research/state.json` → `{"epoch": <E+1>, "iteration": 0}`; champions and ledgers carry over.)
3. Brainstorming round and iteration 1: run "One iteration" with `{epoch: <E+1>, iteration: 1, mode: "seed",
   champions, merged: [], notes: <the text of research/epochs/e<E+1>-kronos.md, checked by kronos-cutoff>}`. In
   epoch ≥ 2 the propose workflow's Plan phase opens with the orchestrator's epoch brainstorm (3–6 algorithm families
   beyond the current parts, from the kronos summary and the ledger); the three seed briefs come from those families,
   and their domain agents write the recipes and part requests (built by the part-engineer in the same run). Also save
   `propose.json` `families` as `research/epochs/e<E+1>-brainstorm.json`, and in step 7 commit both epoch files with
   the iteration:

   ```bash
   git add research/epochs/e<E+1>-kronos.md research/epochs/e<E+1>-brainstorm.json
   ```
4. Iterations 2–10 as usual, then "After iteration 10" again: k grows with every opening, so the bar rises
   (1 − 0.10 / k). Epochs repeat until a positive result.
