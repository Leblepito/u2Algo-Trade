import json
from pathlib import Path
import pytest
from scripts.make_golden import RECIPES, SYMBOLS, run_legacy

GOLD = Path(__file__).parent / "golden"


@pytest.mark.parametrize("recipe", RECIPES)
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_golden_reproducible(recipe, symbol):
    want = json.loads((GOLD / f"{recipe}__{symbol}.json").read_text())
    got = run_legacy(recipe, symbol, Path(__file__).parent / "data")
    assert got == want
