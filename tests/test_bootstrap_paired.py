"""Paired weekly-block bootstrap of (challenger - champion) search net avg R
(docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md)."""
import math

import pytest

from u2algo.research.bootstrap import diff_lower_bound, paired_block_diff_lower_bound, week_of

DAY = 86_400_000
MON = 1_699_833_600_000          # 2023-11-13 00:00 UTC, a Monday


def test_week_of_starts_on_monday_utc():
    assert week_of(MON) == week_of(MON + 7 * DAY - 1)                    # Monday 00:00 .. Sunday 23:59:59.999
    assert week_of(MON - 1) == week_of(MON) - 1                          # Sunday before belongs to the week before
    assert week_of(MON + 7 * DAY) == week_of(MON) + 1


def _weekly(nets_per_week):
    """Flatten {week index: [net R, ...]} into (nets, block ids)."""
    nets, blocks = [], []
    for w, xs in nets_per_week.items():
        nets += xs
        blocks += [w] * len(xs)
    return nets, blocks


def test_identical_lists_give_exactly_zero_where_the_independent_bound_is_negative():
    a = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    blocks = [k // 3 for k in range(60)]
    assert paired_block_diff_lower_bound(a, blocks, a, blocks) == 0.0
    assert diff_lower_bound(a, a) < 0


def test_a_constant_shift_in_the_same_weeks_is_recovered():
    a = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    blocks = [k // 3 for k in range(60)]
    assert paired_block_diff_lower_bound([x + 1.0 for x in a], blocks, a, blocks) == pytest.approx(1.0)


def test_removing_losers_is_detected_by_the_paired_but_not_the_independent_bound():
    """The regression the change exists for: a challenger that is the champion minus a few losers."""
    champ = {w: [1.5, -1.0, -1.0, 0.8] for w in range(120)}               # mean 0.075 per trade
    ch = {w: (xs[:-2] + [0.8] if w % 12 == 0 else xs) for w, xs in champ.items()}   # 10 weeks lose one -1.0
    a, ab = _weekly(ch)
    b, bb = _weekly(champ)
    assert sum(a) / len(a) > sum(b) / len(b)
    assert paired_block_diff_lower_bound(a, ab, b, bb) > 0
    assert diff_lower_bound(a, b) < 0


def test_seeded_and_reproducible():
    a = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    b = [((k * 13) % 7 - 3) / 4 for k in range(50)]
    ab, bb = [k // 2 for k in range(60)], [k // 2 for k in range(50)]
    assert paired_block_diff_lower_bound(a, ab, b, bb) == paired_block_diff_lower_bound(a, ab, b, bb)
    assert paired_block_diff_lower_bound(a, ab, b, bb, seed=8) != paired_block_diff_lower_bound(a, ab, b, bb)


def test_empty_side_is_nan_and_length_mismatch_raises():
    a, ab = [0.1, 0.2], [1, 2]
    assert math.isnan(paired_block_diff_lower_bound([], [], a, ab))
    assert math.isnan(paired_block_diff_lower_bound(a, ab, [], []))
    with pytest.raises(ValueError, match="block"):
        paired_block_diff_lower_bound(a, [1], a, ab)
    with pytest.raises(ValueError, match="block"):
        paired_block_diff_lower_bound(a, ab, a, [1, 2, 3])


def test_a_resample_without_trades_on_one_side_scores_minus_infinity():
    """The challenger trades in one of 40 weeks only: most resamples miss it, so the bound is -inf."""
    a, ab = [5.0], [0]
    b, bb = [0.0] * 40, list(range(40))
    assert paired_block_diff_lower_bound(a, ab, b, bb) == -math.inf
