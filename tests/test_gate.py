import json
import math
import pytest
from u2algo.research.bootstrap import diff_lower_bound, lower_bound
from u2algo.research.gate import decide, sidecar_path


T0, DAY = 1_699_833_600_000, 86_400_000                                    # 2023-11-13 00:00 UTC, one trade a day


def _run(search_net, search_n, val_net=0.2, val_n=20, trades=None, **over):
    """Hand-written run result; search trades default to ``search_n`` copies of ``search_net``."""
    nets = [search_net] * search_n if trades is None else trades
    run = {"recipe": "x", "hash": "abc", "entry_tf": "15m", "costs": "fills", "fill_rule": "through",
           "uses_kronos": False,
           "splits": {"search": {"n": search_n, "net_avg_r": search_net},
                      "validation": {"n": val_n, "net_avg_r": val_net}},
           "search_trades": [{"net_r": x, "open_t": T0 + k * DAY} for k, x in enumerate(nets)]}
    run.update(over)
    return run


def _has(reasons, word):
    return any(word in r for r in reasons)


def _kronos(root, name, search_net, search_n, val_net=0.2, nets=None, sidecar=True):
    """A Kronos run JSON as ``batch`` writes it (no search trades) in ``<root>/research/runs-kronos/`` and, unless
    ``sidecar`` is False, its gate-only sidecar in ``research/runs-kronos/private/``; returns (run, run path)."""
    if nets is not None and all(type(x) in (int, float) for x in nets) and nets:   # summaries match the sidecar
        search_net, search_n = sum(nets) / len(nets), len(nets)
    run = _run(search_net, search_n, val_net=val_net, trades=[], uses_kronos=True, hash=f"h-{name}")
    path = root / "research" / "runs-kronos" / f"{name}__h-{name}__15m.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run), encoding="utf-8")
    if sidecar:
        side = sidecar_path(path)
        side.parent.mkdir(parents=True, exist_ok=True)
        side.write_text(json.dumps({"run": path.as_posix(), "hash": run["hash"], "entry_tf": run["entry_tf"],
                                    "search_net_r": [search_net] * search_n if nets is None else nets}),
                        encoding="utf-8")
    return run, path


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


def test_plain_pairs_use_the_paired_weekly_block_bootstrap():
    """A challenger that is the champion minus some losers: the paired bound sees the gain (shared trades cancel),
    the independent one would not (docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md)."""
    champ_nets = [1.5, -1.0, -1.0, 0.8] * 120
    ch_nets = [x for k, x in enumerate(champ_nets) if not (k % 12 == 2)]         # 40 losers removed (subset rule: >= 30)
    champ = _run(sum(champ_nets) / len(champ_nets), len(champ_nets), val_net=0.1, trades=champ_nets)
    ch = _run(sum(ch_nets) / len(ch_nets), len(ch_nets), val_net=0.2, trades=ch_nets)
    keep = [k for k in range(len(champ_nets)) if not (k % 12 == 2)]
    for t, k in zip(ch["search_trades"], keep):                                  # the shared trades keep their time
        t["open_t"] = T0 + k * DAY
    ch["splits"]["search"]["net_avg_r"] = champ["splits"]["search"]["net_avg_r"] + 0.05   # margin is not under test
    ok, reasons = decide(ch, champ, "OK")
    assert ok, reasons
    assert _has(reasons, "paired weekly-block bootstrap")
    assert diff_lower_bound(ch_nets, champ_nets) < 0


def _subset(champ_n, removed, new=0, shift=0.0):
    """A champion of ``champ_n`` losing/winning trades and a challenger that drops its first ``removed`` losers and adds
    ``new`` trades of its own (open times past the champion's); summaries set so margin + validation pass."""
    champ_nets = [1.5 if k % 2 else -1.0 for k in range(champ_n)]
    champ = _run(sum(champ_nets) / champ_n, champ_n, val_net=0.1, trades=champ_nets)
    drop = [k for k in range(champ_n) if k % 2 == 0][:removed]
    ch_trades = [dict(t, net_r=t["net_r"] + shift) for k, t in enumerate(champ["search_trades"]) if k not in drop]
    ch_trades += [{"net_r": 1.5, "open_t": T0 + (champ_n + j) * DAY} for j in range(new)]
    ch = _run(0.0, len(ch_trades), val_net=0.2, trades=[t["net_r"] for t in ch_trades])
    ch["search_trades"] = ch_trades
    ch["splits"]["search"]["net_avg_r"] = champ["splits"]["search"]["net_avg_r"] + 0.5
    return ch, champ


def test_a_nested_subset_cut_of_fewer_than_30_trades_is_not_promoted():
    """docs/superpowers/specs/2026-11-13-epoch4-anti-overfit-design.md: the e3-i6 shape (14 trades removed, none
    added) fails; the same shape removing 30 passes this check."""
    ch, champ = _subset(200, removed=14)
    ok, reasons = decide(ch, champ, "OK")
    assert not ok and _has(reasons, "subset cut removes 14 champion search trades (< 30) and adds 0"), reasons
    ch, champ = _subset(200, removed=30)
    ok, reasons = decide(ch, champ, "OK")
    assert not _has(reasons, "subset cut removes"), reasons


def test_an_exit_change_on_the_same_trades_is_not_a_subset_cut():
    ch, champ = _subset(200, removed=0, shift=0.3)                                 # e3-i10 shape: same trades
    ok, reasons = decide(ch, champ, "OK")
    assert ok and _has(reasons, "not a subset cut"), reasons


def test_a_challenger_with_more_than_5_percent_new_trades_is_not_a_subset_cut():
    ch, champ = _subset(200, removed=14, new=20)                                   # 20 / 206 > 5 %
    ok, reasons = decide(ch, champ, "OK")
    assert not _has(reasons, "subset cut removes"), reasons


def test_a_plain_trade_without_open_t_fails_closed():
    ch, champ = _run(0.30, 40, val_net=0.2), _run(0.10, 40, val_net=0.1)
    del ch["search_trades"][3]["open_t"]
    ok, reasons = decide(ch, champ, "OK")
    assert not ok and _has(reasons, "open_t"), reasons
    champ["search_trades"][0]["open_t"] = None
    ok, reasons = decide(_run(0.30, 40, val_net=0.2), champ, "OK")
    assert not ok and _has(reasons, "open_t"), reasons


# --- comparability ----------------------------------------------------------------------------------------------

def test_runs_must_be_gate_runs_on_the_same_tf():
    ok, reasons = decide(_run(0.30, 40, costs="flat"), None, "OK")
    assert not ok and _has(reasons, "costs")
    ok, reasons = decide(_run(0.30, 40, fill_rule="touch"), None, "OK")
    assert not ok and _has(reasons, "fill_rule")
    ok, reasons = decide(_run(0.30, 40), _run(0.10, 40, val_net=0.1, entry_tf="5m"), "OK")
    assert not ok and _has(reasons, "entry_tf")


def test_kronos_and_other_runs_are_never_compared(tmp_path):
    """A Kronos run is scored on KRONOS_SPLITS (search 2025-09 → 2026-01, validation 2026-01 → 2026-05), any other run on
    SPLITS (2023-01 → 2025-07, 2025-07 → 2026-05): their search and validation numbers cover different windows."""
    kr, kr_path = _kronos(tmp_path, "k", 0.30, 40)
    ok, reasons = decide(kr, _run(0.10, 40, val_net=0.1), "OK", ch_path=kr_path)
    assert not ok and reasons == ["champion uses_kronos False != challenger True"]
    kc, kc_path = _kronos(tmp_path, "kc", 0.10, 40, val_net=0.1)
    ok, reasons = decide(_run(0.30, 40), kc, "OK", champ_path=kc_path)
    assert not ok and reasons == ["champion uses_kronos True != challenger False"]
    ok, reasons = decide(kr, kc, "OK", ch_path=kr_path, champ_path=kc_path)
    assert ok and _has(reasons, "champion uses_kronos True == challenger True")


# --- Kronos runs: the bootstrap reads the gate sidecars (fix round, Kronos track finding 1) -----------------------

def test_kronos_runs_bootstrap_on_their_gate_sidecars(tmp_path):
    """A Kronos run JSON carries no search trades (masked like validation), so the bootstrap reads the net R list of the
    gate-only sidecar ``research/runs-kronos/private/<run stem>.gate.json``, for the challenger and the champion alike;
    every other criterion is unchanged. Before this fix both lists were empty: the bound was n/a and a ``-kronos`` track
    kept its first champion for good."""
    a = [((k * 37) % 11 - 5) / 5 for k in range(60)]
    up = [x + 1.0 for x in a]
    champ, champ_path = _kronos(tmp_path, "champ", 0.10, 60, val_net=0.1, nets=a)
    ch, ch_path = _kronos(tmp_path, "ch", 0.30, 60, nets=up)
    assert ch["search_trades"] == [] and champ["search_trades"] == []
    ok, reasons = decide(ch, champ, "OK", ch_path=ch_path, champ_path=champ_path)
    assert ok, reasons
    lb = diff_lower_bound(up, a)
    assert f"bootstrap 5% quantile of (challenger - champion) search net avg R {lb:+.4f} > 0" in reasons
    assert not _has(reasons, "paired")                                   # Kronos pairs: independent bootstrap
    assert not _has(reasons, "subset cut")                               # masked trades: no subset check
    assert _has(reasons, f"challenger search net R from its gate sidecar {sidecar_path(ch_path).as_posix()}")
    assert _has(reasons, f"champion search net R from its gate sidecar {sidecar_path(champ_path).as_posix()}")
    same, same_path = _kronos(tmp_path, "same", 0.30, 60, nets=a)          # same summaries, the champion's trades
    ok, reasons = decide(same, champ, "OK", ch_path=same_path, champ_path=champ_path)
    assert not ok and _has(reasons, "bootstrap") and not _has(reasons, "sidecar")


@pytest.mark.parametrize("who", ["challenger", "champion"])
def test_a_kronos_run_without_its_gate_sidecar_is_refused(tmp_path, who):
    ch, ch_path = _kronos(tmp_path, "ch", 0.30, 40, sidecar=who != "challenger")
    champ, champ_path = _kronos(tmp_path, "champ", 0.10, 40, val_net=0.1, sidecar=who != "champion")
    ok, reasons = decide(ch, champ, "OK", ch_path=ch_path, champ_path=champ_path)
    missing = sidecar_path(ch_path if who == "challenger" else champ_path).as_posix()
    assert not ok and any(r.startswith(f"{who}: Kronos run without its gate sidecar {missing}") for r in reasons), \
        reasons


def test_the_first_kronos_champion_needs_its_gate_sidecar(tmp_path):
    """Without a champion the first Kronos run with search n >= 30 still becomes champion, but only with its sidecar:
    a champion without one would block every later Kronos challenger of its track."""
    ch, ch_path = _kronos(tmp_path, "ch", -0.3, 30, val_net=None)
    ok, reasons = decide(ch, None, "OK", ch_path=ch_path)
    assert ok, reasons
    bare, bare_path = _kronos(tmp_path, "bare", -0.3, 30, sidecar=False)
    ok, reasons = decide(bare, None, "OK", ch_path=bare_path)
    assert not ok and _has(reasons, "without its gate sidecar")
    ok, reasons = decide(ch, None, "OK")                                    # no run path: no sidecar to find
    assert not ok and _has(reasons, "challenger: Kronos run without a run path")


@pytest.mark.parametrize("field, value", [("hash", "other"), ("entry_tf", "5m"), ("run", "research/runs-kronos/x.json"),
                                          ("search_net_r", [0.3] * 39), ("search_net_r", [0.3] * 39 + ["0.3"]),
                                          ("search_net_r", [0.3] * 39 + [0.31]),                 # stale: same n

                                          ("search_net_r", [0.3] * 39 + [True]), ("search_net_r", None)])
def test_a_gate_sidecar_that_does_not_match_its_run_is_refused(tmp_path, field, value):
    ch, ch_path = _kronos(tmp_path, "ch", 0.30, 40)
    side = sidecar_path(ch_path)
    obj = json.loads(side.read_text(encoding="utf-8"))
    side.write_text(json.dumps({**obj, field: value}), encoding="utf-8")
    ok, reasons = decide(ch, None, "OK", ch_path=ch_path)
    assert not ok and _has(reasons, f"gate sidecar {side.as_posix()} does not match its run"), reasons
    side.write_text("{", encoding="utf-8")
    ok, reasons = decide(ch, None, "OK", ch_path=ch_path)
    assert not ok and _has(reasons, f"gate sidecar {side.as_posix()} is unreadable"), reasons


def test_plain_runs_bootstrap_on_their_own_search_trades(tmp_path):
    """Plain runs are unchanged: their run JSON's search trades feed the bootstrap, with or without a path, and a file
    in a ``private/`` directory beside them is never read."""
    ch, champ = _run(0.30, 40, val_net=0.2), _run(0.10, 40, val_net=0.1)
    path = tmp_path / "research" / "runs" / "ch__abc__15m.json"
    side = sidecar_path(path)
    side.parent.mkdir(parents=True)
    side.write_text(json.dumps({"run": path.as_posix(), "hash": "abc", "entry_tf": "15m", "search_net_r": [-9.0] * 40}),
                    encoding="utf-8")
    assert decide(ch, champ, "OK") == decide(ch, champ, "OK", ch_path=path, champ_path=path)
    ok, reasons = decide(ch, champ, "OK", ch_path=path)
    assert ok and not _has(reasons, "sidecar")


def test_all_criteria_met_promotes():
    ok, reasons = decide(_run(0.30, 40, val_net=0.2), _run(0.10, 40, val_net=0.1), "OK")
    assert ok and len(reasons) >= 5
