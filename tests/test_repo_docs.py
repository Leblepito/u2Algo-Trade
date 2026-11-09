from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("doc", ["README.md", "NOTICE"])
def test_kronos_docs_match_submodule_state(doc):
    # README/NOTICE must not claim external/Kronos exists while it is not a registered submodule, and must drop
    # the "not yet added" note in the same commit that adds it (`git submodule add ... external/Kronos`).
    gitmodules = ROOT / ".gitmodules"
    registered = gitmodules.is_file() and "path = external/Kronos" in gitmodules.read_text(encoding="utf-8")
    text = (ROOT / doc).read_text(encoding="utf-8")
    assert "external/Kronos" in text
    assert ("not yet added" in text.lower()) is (not registered)
