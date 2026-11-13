# Promotion gate: paired weekly-block bootstrap — design

**Date:** 2026-11-12 · **Status:** controller decision. The operator asked that the questions be answered by the
controller through brainstorming ("Bana soracağın kısımları /superpowers:brainstorming ile cevap bulabilirsin"); this
document records the questions, the answers and the reasons.

## Problem

Spec §2.5 requires a bootstrap lower bound of (challenger − champion) search net avg R > 0 ("2 000 resamples of
trades, seed fixed"). `u2algo/research/bootstrap.py::diff_lower_bound` resamples the challenger's and the champion's
trade lists **independently**. In this loop the two lists are mostly the same trades: a challenger is the champion plus
one field. Examples:
- e3-i3-comparator-3 shares 114 of its 115 15m search trades with the champion it is compared to.
- A filter's trades are a subset of its champion's.

Shared trades contribute zero to the true difference. Independent resampling treats each copy as separate noise, so
the variance of the difference is roughly doubled. The bound then sits far below zero even when the challenger is
better on every split.

Evidence before this change:
- Epochs 2–3: pure-subset filters beat the champion on both splits and failed only this criterion. This was recorded as
  a methodology issue and proposed as a paired bootstrap before e3-i4.
- e3-i4 15m e3-i3-comparator-3: search +0.265 vs +0.182, validation +0.007 vs −0.033. Bound −0.187; no other failed
  criterion.
- e3-i4 5m e3-i4-e1-sizing-1: search +0.089 vs −0.020, validation +0.149 vs +0.125. Bound −0.239; no other failed
  criterion.

## Questions and answers

1. **Replace or add a criterion?** Replace the resampling scheme only. The criterion stays: the 5 % quantile
   (`BOOT_Q`), 2 000 resamples, seed 7, bound > 0. Every other gate criterion is unchanged: n floors, the +0.05 margin,
   validation > champion, and the auditor.
2. **What is the pairing unit?** The UTC calendar week (Monday 00:00) of the trade's `open_t`. Each resample draws
   weeks with replacement from the union of weeks in which either run has a search trade. Both runs are scored on the
   same drawn weeks. A shared trade therefore appears in both means or in neither, and its contribution to the
   difference cancels. Weeks, not single trades, are the unit because the loss facts show clustering:
   - same-day multi-symbol loser groups;
   - holds of 36 h and longer;
   - the `max_open_same_dir` slot interaction.

   A block bootstrap keeps that within-week dependence. It is the conservative choice among the paired options.
3. **What is the statistic in a resample?** mean_c* − mean_r*. mean_c* = (sum of the challenger's net R in the drawn
   weeks) / (count of its trades in them), and mean_r* is the same for the champion. A ratio estimator is used because
   a week holds 0..k trades. A resample in which either side has no trade counts as −inf, which is conservative.
4. **Kronos runs?** A Kronos run's gate sidecar holds net R in open-time order without timestamps. This masking is by
   design (RUNBOOK "Kronos recipes"). A pair in which either side uses Kronos keeps the independent bootstrap. Kronos
   tracks are compared only with Kronos tracks, so this is one rule per track.
5. **Does it apply to earlier iterations?** No. It applies from e3-i4 on; e3-i4 is open and no verdict is recorded. The
   ledger is append-only and earlier verdicts stand. An earlier hypothesis returns only through the normal loop, from a
   loss-analyst's citation.
6. **Does this weaken the final test?** No. The final test is §2.6 (holdout), a one-sample bound of the holdout net R
   at q = 0.10 / k, and it is unchanged. The gate only chooses which champion reaches the holdout. The +0.05 margin
   and validation > champion still block a challenger that is better only in-sample.
7. **Forking-paths risk?** The scheme was fixed before any paired number was computed:
   - the unit is the week;
   - q, n and the seed are unchanged;
   - no block size or q was tried.

   The scheme was proposed as a methodology issue before e3-i4 (e2/e3 summaries). The judge of e3-i4 is re-run under
   the new scheme as a whole; no result is cherry-picked.

## Approaches considered

- **A — paired weekly-block bootstrap (chosen).** Shared trades cancel, within-week clustering is kept, and the change
  stays small: one function in `bootstrap.py` and one branch in `gate._checks`.
- **B — paired per-trade bootstrap.** Resample the union of trade keys (symbol, dir, open_t). Rejected: it treats
  trades of the same day as independent, so it is less conservative than A on clustered losses.
- **C — independent bootstrap on the symmetric difference only** (challenger-only vs champion-only trades). Rejected:
  the result depends on the size of each side of the difference. For a single-field change one side often has 0–3
  trades, so the bound is undefined or noise.

## Design

- `u2algo/research/bootstrap.py`: `paired_block_diff_lower_bound(a, a_blocks, b, b_blocks, n=2000, seed=7, q=0.05)`.
  - `a` and `b` are net R lists; `a_blocks` and `b_blocks` are integer block ids of the same lengths.
  - It returns the q-quantile of mean(a in the drawn blocks) − mean(b in the drawn blocks) over `n` resamples. Each
    resample draws len(union of blocks) blocks with replacement from that union, in chunks so memory stays bounded.
  - A resample with an empty side scores −inf.
  - The result is NaN if `a` or `b` is empty. A length mismatch raises `ValueError`.
- `week_of(open_t_ms) = (open_t_ms + 3 * 86_400_000) // 604_800_000`. This is the Monday-aligned UTC week; 1970-01-01
  was a Thursday.
- `u2algo/research/gate.py::_checks`:
  - When neither run uses Kronos, the bound uses the paired weekly-block bootstrap on the two `search_trades` lists.
    Each trade needs an integer `open_t`. A missing `open_t` fails closed with the reason.
  - Otherwise (Kronos) the bound uses the current independent `diff_lower_bound`.
  - The reason text names the scheme: `paired weekly-block bootstrap 5% quantile ...` or `bootstrap 5% quantile ...`.
- `diff_lower_bound` and `lower_bound` stay; the holdout uses `lower_bound`.
- Docs to update:
  - the `gate.py` module docstring;
  - RUNBOOK (a controller decision entry);
  - spec §2.5 (a pointer to this document);
  - `.claude/agents/overfit-auditor.md`, where it describes what the bootstrap already tested.

## Tests (TDD)

`tests/test_bootstrap_paired.py`:
- Identical trade lists give a bound of exactly 0.0, so the gate does not promote. The independent scheme gives < 0.
- A shift of +1 R on every trade in the same weeks gives a bound of 1.0.
- The champion's losers removed from 10 of 120 weeks gives a paired bound > 0, while `diff_lower_bound` on the same
  lists is < 0. This is the regression the change exists for.
- The result is reproducible with the seed.
- An empty side gives NaN, and a length mismatch raises `ValueError`.
- When all mass is in one week, a resample that misses it scores −inf, and the quantile reflects that.
- `week_of`: Monday 00:00 UTC starts a new block, and Sunday 23:59:59 belongs to the previous one.

Additions to `tests/test_gate.py`:
- A plain pair is gated by the paired scheme (reason text).
- A Kronos pair keeps the independent scheme.
- A trade without `open_t` fails closed.

Existing gate tests are kept. Tests whose plain-run fixtures assumed the independent bound get `open_t` values and the
expected paired outcome.
