# Epoch 4: guarding against nested subset cuts — design

**Date:** 2026-11-13 · **Status:** controller decision. The operator asked that questions be answered by the controller
through brainstorming. This document records the questions, the answers and the reasons.

## What happened

The epoch-3 holdout (opening #2, k = 2) failed hard.

| | n | net avg R |
|---|---|---|
| Search | 82 | +0.463 |
| Validation | 42 | +0.282 |
| Holdout | 19 | -0.847 |

The holdout had 1 winner and a bootstrap lower bound of -1.140. Details: `research/holdout/e3-selection.md`.

The selected 5m line is the e1/e2 pin_sweep recipe with four filter cuts stacked on it. Three came from epoch 3:

| Iteration | Cut | Search trades it removed |
|---|---|---|
| e3-i4 | `max_risk_pct` 1.0 | 175 (part of the e3-i5 promotion) |
| e3-i5 | long-only `rel_strength` | 48 (part of the e3-i5 promotion) |
| e3-i6 | `session_utc` 0–21 | 14 |

Each cut was read off the search split's loss tables and kept only the trades the table favoured. Each was then checked
against the same validation split as about 120 other challengers in the epoch. The overfit-auditor gave each one a
WARN, and a WARN does not block promotion.

## Questions and answers

1. **Is the gate statistically wrong?** No. The paired bootstrap (e3-i4) is correct for what it measures: whether
   the challenger's search gain could be weekly noise. It cannot see selection. A cut chosen because its removed trades
   lost on search will look significant on search by construction.
2. **What is the failure mode, exactly?** A small nested cut: the challenger keeps the champion's trades (almost no
   challenger-only trades) and drops a small group the search tables marked as losers. With a few dozen removed trades
   the cut can fit noise in both search and validation, especially once validation has been consulted many times.
3. **Which rule targets that and nothing else?**
   - A challenger counts as a **subset cut** when at most 5 % of its search trades are new (challenger-only by
     symbol, direction and open time) and it removes at least one champion trade.
   - A subset cut that removes fewer than 30 champion search trades is not promoted. 30 is the gate's own search-n
     floor: a group too small to stand as a challenger is too small to stand as a cut.
   - Exit-mechanism changes keep all trades and remove none (e3-i10's 15m promotion: 131 shared, 0 removed), so they
     are unaffected.
   - Whole-family changes, where most trades are new, are unaffected too.
4. **Would the rule have changed epoch 3?**
   - It blocks the e3-i6 promotion: 14 removed.
   - It keeps the e3-i5 promotion (223 removed) and the e3-i10 promotion (0 removed, an exit change).
   - So the rule alone would not have prevented the holdout failure. It closes the cheapest path to it: e3-i6's step
     from +0.316 to +0.463 on 14 trades.
5. **What else changes for epoch 4?** A process rule, set as controller direction in the seed notes and recorded in
   the RUNBOOK:
   - Filter cuts whose threshold is read off loss tables are not proposed.
   - A cut is allowed only when its value comes from the source documents fixed before any run (for example a session
     boundary named in `mpa_youtube_analysis.md`). Where the value came from must be cited in the recipe header.
   - Epoch 4 opens with new setup families (spec §2.7: orchestrator brainstorm, 3–6 families) built from
     `mpa_youtube_analysis.md` and `efloud_reference_videos_analysis.md` plus the Kronos read.
6. **Why not change validation?**
   - The split boundaries are fixed by the spec.
   - Moving validation into the holdout window would leak the one unbiased test.
   - A validation significance test (paired bootstrap on n ≈ 40) would block almost every challenger. Its cost would
     be higher than the cost of a wasted opening (k + 1 and a tighter q).
   - This is reconsidered if epoch 4 also fails its holdout.
7. **Retroactive?** No. Champions and ledgers carry over. The rule applies from epoch 4 iteration 1 on.

## Approaches considered

- **A — subset-cut rule in the gate (code) plus the source-cut process rule (chosen).** Deterministic, testable and
  narrow.
- **B — a year-consistency criterion:** beat the champion in every search year. Rejected for now. It also penalises
  real edges that are regime-dependent, and most challengers have fewer than 10 trades in some years.
- **C — a validation budget:** cap how many challengers may consult validation per line. Rejected: it needs
  bookkeeping across iterations and has no clean threshold.

## Design

`u2algo/research/gate.py`, plain pairs only (a Kronos pair's trades are masked):
- Keys are `(symbol, dir, open_t)` over `search_trades`.
- `new = |ch − champ|` and `removed = |champ − ch|`.
- When `new ≤ 0.05 · n_ch` and `0 < removed < SUBSET_MIN_REMOVED` (30), add the failed check
  `subset cut removes {removed} champion search trades (< 30) and adds {new}`.
- Otherwise the check passes, and its text gives the counts.

Docs to update:
- the `gate.py` docstring;
- RUNBOOK step 6: a controller-decision entry plus the epoch-4 process rule;
- spec §2.5: a pointer to this document.

## Tests (TDD)

`tests/test_gate.py`:
- A pure subset removing 14 trades fails with the subset reason.
- A pure subset removing 30 trades passes this check.
- An exit change with the same trades and different net R passes this check.
- A challenger that is mostly new trades passes this check.
- A Kronos pair has no subset check.
