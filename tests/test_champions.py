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
