"""The committed champions (``research/champions.json``) can start an improve iteration: each champion run is a masked
gate run of the champion recipe on its TF, ``python -m u2algo losses`` accepts it (its search trades carry the trade
facts), and its numbers are the ones the ledger recorded when it became champion."""
import json
from pathlib import Path

import pytest

from u2algo.__main__ import main
from u2algo.engine.core import ENTRY_TFS
from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research import gate, ledger, losses

ROOT = Path(__file__).resolve().parents[1]
CHAMPIONS = json.loads((ROOT / "research/champions.json").read_text(encoding="utf-8"))
LEDGER = ledger.read(ROOT / "research/ledger/iterations.jsonl")


def _champion(tf):
    champ = CHAMPIONS.get(tf)
    assert champ is not None, f"no champion on {tf}"
    path = ROOT / champ["run"]
    assert path.is_file(), f"champion run of {tf} missing: {champ['run']}"
    return champ, json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("tf", ENTRY_TFS)
def test_champion_run_is_a_masked_gate_run_of_the_champion_recipe(tf):
    champ, run = _champion(tf)
    recipe = load_recipe(ROOT / champ["recipe"])
    assert (run["recipe"], run["hash"], run["entry_tf"]) == (recipe.name, recipe_hash(recipe), tf)
    assert run["hash"] == champ["hash"]
    assert (run["costs"], run["fill_rule"]) == (gate.GATE_COSTS, gate.GATE_FILL_RULE)
    assert "holdout" not in run["splits"]


@pytest.mark.parametrize("tf", ENTRY_TFS)
def test_losses_accepts_every_champion_run(tf, capsys):
    champ, run = _champion(tf)
    assert all(set(losses.TRADE_KEYS) <= set(t) for t in run["search_trades"])
    out = losses.facts(run)
    assert out["all"]["n"] == run["splits"]["search"]["n"]
    assert out["all"]["winners"] == run["splits"]["search"]["wins"]
    capsys.readouterr()
    assert main(["losses", str(ROOT / champ["run"])]) == 0
    assert json.loads(capsys.readouterr().out)["all"]["n"] == run["splits"]["search"]["n"]


@pytest.mark.parametrize("tf", ENTRY_TFS)
def test_champion_run_numbers_equal_its_ledger_record(tf):
    champ, run = _champion(tf)
    recs = [r for r in LEDGER if r["run"] == champ["run"] and r["entry_tf"] == tf and r["hash"] == champ["hash"]]
    assert recs, f"no ledger record for the champion run of {tf}"
    assert run["splits"] == recs[-1]["splits"]


def test_champion_tracks():
    """Epoch-2 rule (1): besides the TF keys, champions.json holds only the optional ``<tf>-kronos`` tracks. A plain
    champion is a non-Kronos run; a Kronos champion is a masked Kronos gate run of its recipe on its TF in
    research/runs-kronos/ with no search trades (rule 3; never given to a loss-analyst), recorded in the ledger, with
    its gate sidecar in research/runs-kronos/private/ (fix round, finding 1: the next Kronos challenger's bootstrap
    reads it; RUNBOOK step 7 versions it with the run)."""
    assert set(CHAMPIONS) <= {*ENTRY_TFS, *(f"{tf}-kronos" for tf in ENTRY_TFS)}, sorted(CHAMPIONS)
    for tf in ENTRY_TFS:
        assert _champion(tf)[1]["uses_kronos"] is False, tf
    for track in sorted(t for t in CHAMPIONS if t.endswith("-kronos") and CHAMPIONS[t] is not None):
        champ, run, tf = CHAMPIONS[track], _champion(track)[1], track.split("-")[0]
        recipe = load_recipe(ROOT / champ["recipe"])
        assert (run["recipe"], run["hash"], run["entry_tf"], run["uses_kronos"]) == (recipe.name, champ["hash"], tf,
                                                                                     True), track
        assert run["hash"] == recipe_hash(recipe) and champ["run"].startswith("research/runs-kronos/"), track
        assert (run["costs"], run["fill_rule"]) == (gate.GATE_COSTS, gate.GATE_FILL_RULE), track
        assert "holdout" not in run["splits"] and run["search_trades"] == [] and run["per_symbol"] == {}, track
        recs = [r for r in LEDGER if r["run"] == champ["run"] and r["entry_tf"] == tf and r["hash"] == champ["hash"]]
        assert recs and run["splits"] == recs[-1]["splits"], track
        assert len(gate.sidecar_nets(run, ROOT / champ["run"])) == run["splits"]["search"]["n"], track
