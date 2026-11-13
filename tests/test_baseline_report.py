from pathlib import Path
from scripts import baseline_report as B
from u2algo.research import ledger


def _run(recipe, tf, s_n, s_net, v_n=20, v_net=0.0):
    nets = [s_net + (0.5 if k % 2 else -0.5) for k in range(s_n)]          # mean s_net, some spread
    return {"recipe": recipe, "hash": f"h_{recipe}", "entry_tf": tf, "costs": "fills", "fill_rule": "through",
            "uses_kronos": False,
            "splits": {"search": {"n": s_n, "net_avg_r": s_net}, "validation": {"n": v_n, "net_avg_r": v_net}},
            "search_trades": [{"net_r": x, "open_t": 1_699_833_600_000 + k * 86_400_000} for k, x in enumerate(nets)]}


def _runs(tf_specs):
    return {(r, tf): _run(r, tf, *spec) for tf, specs in tf_specs.items() for r, spec in zip(B.ORDER, specs)}


def test_champion_is_the_first_with_30_trades_then_only_gate_winners_replace_it():
    specs = [(29, 0.9), (40, -0.2), (400, 0.6, 30, 0.5), (40, 0.1)]       # wick too few; ce clearly better
    runs = _runs({tf: specs for tf in B.TFS})
    champs, rows = B.decide_champions(runs)
    assert champs == {tf: "pin_fvg_ce" for tf in B.TFS}
    tf_rows = [r for r in rows if r["entry_tf"] == "5m"]
    assert [(r["recipe"], r["champion"], r["promote"]) for r in tf_rows] == [
        ("wick_4h", None, False), ("sweep_1h", None, True), ("pin_fvg_ce", "sweep_1h", True),
        ("pin_fvg_touch", "pin_fvg_ce", False)]


def test_no_run_with_30_trades_leaves_the_tf_without_champion():
    runs = _runs({tf: [(10, 0.5)] * 4 for tf in B.TFS})
    champs, _ = B.decide_champions(runs)
    assert champs == {tf: None for tf in B.TFS}


def test_ledger_records_are_appended_once(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "LEDGER", tmp_path / "iterations.jsonl")
    monkeypatch.setattr(B, "run_path", lambda r, tf: Path(f"research/runs/{r}__h_{r}__{tf}.json"))
    runs = _runs({tf: [(40, -0.1)] * 4 for tf in B.TFS})
    _, rows = B.decide_champions(runs)
    assert B.append_ledger(runs, rows) == 12
    assert B.append_ledger(runs, rows) == 0
    recs = ledger.read(B.LEDGER)
    assert len(recs) == 12
    r0 = recs[0]
    assert (r0["epoch"], r0["iteration"], r0["rationale"], r0["recipe"], r0["entry_tf"]) == \
        (0, 0, "baseline port", "wick_4h", "3m")
    assert r0["gate"]["promote"] is True and r0["splits"] == runs[("wick_4h", "3m")]["splits"]
    assert r0["run"] == "docs/reports/baseline-runs/wick_4h__h_wick_4h__3m.json"
