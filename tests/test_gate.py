import math
import pytest
from u2algo.research.bootstrap import diff_lower_bound, lower_bound
from u2algo.research.gate import decide


def _run(search_net, search_n, val_net=0.2, val_n=20, trades=None, **over):
    """Hand-written run result; search trades default to ``search_n`` copies of ``search_net``."""
    nets = [search_net] * search_n if trades is None else trades
    run = {"recipe": "x", "hash": "abc", "entry_tf": "15m", "costs": "fills", "fill_rule": "through",
           "uses_kronos": False,
           "splits": {"search": {"n": search_n, "net_avg_r": search_net},
                      "validation": {"n": val_n, "net_avg_r": val_net}},
           "search_trades": [{"net_r": x} for x in nets]}
    run.update(over)
    return run


def _has(reasons, word):
    return any(word in r for r in reasons)


# --- bootstrap ---------------------------------------------------------------------------------------------------

def test_bootstrap_is_seeded_and_detects_a_shift():
    a = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    assert diff_lower_bound(a, a) == diff_lower_bound(a, a)              # seed 7: reproducible
    assert diff_lower_bound(a, a) < 0                                    # identical sets: 5th pct below 0
    assert diff_lower_bound([x + 1.0 for x in a], a) > 0.5
    assert diff_lower_bound([0.3] * 40, [0.1] * 40) == pytest.approx(0.2)
    assert math.isnan(diff_lower_bound([], a)) and math.isnan(diff_lower_bound(a, []))
    assert lower_bound([0.3] * 40) == pytest.approx(0.3)
    assert lower_bound(a, q=0.01) < lower_bound(a, q=0.10) < sum(a) / len(a)


# --- (a) no champion --------------------------------------------------------------------------------------------

def test_no_champion_first_recipe_with_30_search_trades_promotes():
    ok, reasons = decide(_run(-0.3, 30, val_n=0, val_net=None), None, "OK")
    assert ok and reasons
    ok, reasons = decide(_run(0.5, 29), None, "OK")
    assert not ok and _has(reasons, "search n")


# --- (b) +0.05 margin -------------------------------------------------------------------------------------------

def test_search_margin_below_005_fails():
    ok, reasons = decide(_run(0.08, 40), _run(0.04, 40, val_net=0.1), "OK")
    assert not ok and _has(reasons, "margin")


def test_search_margin_of_006_and_exactly_005_pass():
    for ch in (0.10, 0.09):                                              # 0.10 - 0.04 = 0.06; 0.09 = boundary
        ok, reasons = decide(_run(ch, 40), _run(0.04, 40, val_net=0.1), "OK")
        assert ok, reasons


# --- (c) validation ---------------------------------------------------------------------------------------------

def test_validation_lower_than_champion_fails():
    ok, reasons = decide(_run(0.30, 40, val_net=0.05), _run(0.10, 40, val_net=0.10), "OK")
    assert not ok and _has(reasons, "validation")
    assert not _has(reasons, "margin") and not _has(reasons, "bootstrap")


def test_validation_needs_15_trades_against_a_champion():
    ok, reasons = decide(_run(0.30, 40, val_n=14), _run(0.10, 40, val_net=0.1), "OK")
    assert not ok and _has(reasons, "validation n")


def test_champion_without_validation_trades_counts_as_minus_infinity():
    for undefined in (None, math.nan):                                   # null in run JSON, NaN in memory
        ok, reasons = decide(_run(0.30, 40), _run(0.10, 40, val_n=0, val_net=undefined), "OK")
        assert ok, reasons
        assert _has(reasons, "-inf")
    ok, reasons = decide(_run(0.08, 40), _run(0.10, 40, val_n=0, val_net=None), "OK")   # other rules still bind
    assert not ok and _has(reasons, "margin") and not _has(reasons, "validation net")


def test_challenger_without_validation_net_still_fails_against_a_champion():
    ok, reasons = decide(_run(0.30, 40, val_net=None), _run(0.10, 40, val_net=0.1), "OK")
    assert not ok and _has(reasons, "validation net")


# --- (d) auditor ------------------------------------------------------------------------------------------------

def test_auditor_block_fails_with_and_without_champion():
    ok, reasons = decide(_run(0.30, 40), _run(0.10, 40, val_net=0.1), "BLOCK")
    assert not ok and _has(reasons, "BLOCK")
    ok, reasons = decide(_run(0.30, 40), None, "BLOCK")
    assert not ok and _has(reasons, "BLOCK")
    assert decide(_run(0.30, 40), _run(0.10, 40, val_net=0.1), "WARN")[0]


def test_unknown_auditor_verdict_raises():
    with pytest.raises(ValueError, match="auditor"):
        decide(_run(0.30, 40), None, "MAYBE")


# --- (e) bootstrap ----------------------------------------------------------------------------------------------

def test_identical_trade_lists_fail_the_bootstrap():
    nets = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    ch = _run(0.30, 60, val_net=0.3, trades=nets)                        # summaries pass margin + validation
    champ = _run(0.10, 60, val_net=0.1, trades=nets)
    ok, reasons = decide(ch, champ, "OK")
    assert not ok and _has(reasons, "bootstrap")
    assert not _has(reasons, "margin") and not _has(reasons, "validation")


# --- comparability ----------------------------------------------------------------------------------------------

def test_runs_must_be_gate_runs_on_the_same_tf():
    ok, reasons = decide(_run(0.30, 40, costs="flat"), None, "OK")
    assert not ok and _has(reasons, "costs")
    ok, reasons = decide(_run(0.30, 40, fill_rule="touch"), None, "OK")
    assert not ok and _has(reasons, "fill_rule")
    ok, reasons = decide(_run(0.30, 40), _run(0.10, 40, val_net=0.1, entry_tf="5m"), "OK")
    assert not ok and _has(reasons, "entry_tf")


def test_kronos_and_other_runs_are_never_compared():
    """A Kronos run is scored on KRONOS_SPLITS (search 2025-09 → 2026-01, validation 2026-01 → 2026-05), any other run on
    SPLITS (2023-01 → 2025-07, 2025-07 → 2026-05): their search and validation numbers cover different windows."""
    for ch_kronos in (True, False):
        ok, reasons = decide(_run(0.30, 40, uses_kronos=ch_kronos), _run(0.10, 40, val_net=0.1,
                                                                           uses_kronos=not ch_kronos), "OK")
        assert not ok and reasons == [f"champion uses_kronos {not ch_kronos!r} != challenger {ch_kronos!r}"]
    ok, reasons = decide(_run(0.30, 40, uses_kronos=True), _run(0.10, 40, val_net=0.1, uses_kronos=True), "OK")
    assert ok and _has(reasons, "champion uses_kronos True == challenger True")


def test_all_criteria_met_promotes():
    ok, reasons = decide(_run(0.30, 40, val_net=0.2), _run(0.10, 40, val_net=0.1), "OK")
    assert ok and len(reasons) >= 5
