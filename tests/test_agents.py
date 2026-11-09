"""Roster test for the research agent team (``.claude/agents/*.md``, Plan B Task 1): exact names, pinned models,
tools, the four body sections, and the contract details the research workflows rely on."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / ".claude" / "agents"
ROSTER = ROOT / "docs" / "agents.md"
DOMAIN = {          # domain agent -> its section title in docs/reference/efloud_trade_agents_team.md
    "s1-structure": "Swing Detector & Structure Mapper",
    "s2-levels": "Key Level Registry & Institutional Magnets",
    "s3-regime": "Market Phase & Regime Classifier",
    "c1-patterns": "Pattern Detection Engine",
    "c2-fvg-ob": "Imbalance/FVG & Order Block Mapper",
    "c3-po3": "Po3 Session Cycle & Intraday Flow",
    "e1-sizing": "Position Sizer & Risk Calculator",
    "e2-trade-mgmt": "Trade Manager (Entry, Partial TP, Trailing)",
    "e3-guardian": "Portfolio Guardian & Correlation Monitor",
}
NAMES = {"orchestrator", *DOMAIN, "part-engineer", "backtest-analyst", "loss-analyst", "comparator", "overfit-auditor"}
FABLE, OPUS = "claude-fable-5-1", "claude-opus-5-5"
SECTIONS = ("## Role", "## Inputs", "## Output contract", "## Rules")
BASE_TOOLS = ["Read", "Grep", "Glob", "Bash", "Write"]
TOOLS = {**{n: BASE_TOOLS for n in NAMES}, "part-engineer": BASE_TOOLS + ["Edit"], "backtest-analyst": ["Read", "Bash"]}
CLI = {"backtest", "validate", "diff", "losses", "batch", "gate", "fetch", "finish-iteration", "new-epoch"}


def _parse(path):
    """(frontmatter, body): YAML between the first two ``---`` lines, and everything after the second."""
    lines = path.read_text(encoding="utf-8").splitlines()
    marks = [k for k, line in enumerate(lines) if line.strip() == "---"][:2]
    assert len(marks) == 2 and marks[0] == 0, f"{path.name}: needs a leading --- frontmatter block"
    return yaml.safe_load("\n".join(lines[1:marks[1]])), "\n".join(lines[marks[1] + 1:])


@pytest.fixture(scope="module")
def agents():
    return {p.stem: _parse(p) for p in sorted(AGENTS.glob("*.md"))}


def _section(body, title):
    """Text of the ``## title`` section (up to the next ``## `` heading)."""
    m = re.search(rf"^{re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, flags=re.M | re.S)
    assert m, f"missing section {title!r}"
    return m.group(1)


def test_roster_is_the_fifteen_exact_names(agents):
    assert {fm["name"] for fm, _ in agents.values()} == NAMES
    assert set(agents) == NAMES                                         # file stem == name
    assert all(fm["name"] == stem for stem, (fm, _) in agents.items())


def test_models_are_pinned(agents):
    for name, (fm, _) in agents.items():
        assert fm["model"] == (FABLE if name == "orchestrator" else OPUS), name


def test_tools(agents):
    for name, (fm, _) in agents.items():
        assert [t.strip() for t in fm["tools"].split(",")] == TOOLS[name], name


def test_description_is_one_sentence(agents):
    for name, (fm, _) in agents.items():
        d = fm["description"]
        assert isinstance(d, str) and d.endswith(".") and d.startswith("Use"), name
        assert not re.search(r"[.!?]\s+[A-Z]", d), f"{name}: description must be one sentence"


def test_body_has_the_four_sections_in_order(agents):
    for name, (_, body) in agents.items():
        heads = [line.strip() for line in body.splitlines() if line.startswith("## ")]
        assert heads == list(SECTIONS), f"{name}: sections {heads}"


def test_agent_files_stay_focused(agents):
    for name in agents:
        n = len((AGENTS / f"{name}.md").read_text(encoding="utf-8").splitlines())
        assert 35 <= n <= 140, f"{name}: {n} lines"


@pytest.mark.parametrize("name", sorted(DOMAIN))
def test_domain_agent_cites_its_reference_sections(agents, name):
    role = _section(agents[name][1], "## Role")
    assert "efloud_trade_agents_team.md" in role and DOMAIN[name] in role
    assert "mpa_youtube_analysis.md" in role or "efloud_reference_videos_analysis.md" in role
    assert "part request" in role                                       # says what the schema cannot express yet


@pytest.mark.parametrize("name", sorted(DOMAIN))
def test_domain_agent_output_contract(agents, name):
    out = _section(agents[name][1], "## Output contract")
    for needle in ("recipes/gen/e{E}-i{I}-", "python -m u2algo validate", "python -m u2algo diff", "meta",
                   '"behaviour"', '"test_cases"', '"kind"', '"name"'):
        assert needle in out, f"{name}: output contract lacks {needle!r}"


def test_shared_rules(agents):
    for name, (_, body) in agents.items():
        rules = _section(body, "## Rules")
        assert "holdout.jsonl" in rules and "--open-holdout" in rules, name
        assert "tool output" in rules, name
        for line in body.splitlines():                                  # holdout is only ever mentioned as forbidden
            if "open-holdout" in line:
                assert "never" in line.lower(), f"{name}: {line}"
    for name in [*DOMAIN, "comparator"]:
        rules = _section(agents[name][1], "## Rules")
        assert "one hypothesis" in rules.lower() and "meta" in rules, name


def test_no_holdout_number_reaches_an_agent(agents):
    """Holdout results stay with the controller: the rules ban holdout keys and holdout-opening files, list what an agent
    may read, and no Inputs line points at a run-JSON key or report that could carry holdout numbers."""
    allowed = ("search_trades", "`splits.search`", "`splits.validation`", "`per_symbol.*.search`",
               "`research/ledger/iterations.jsonl`", "`research/champions.json`", "`research/runs/`", "recipes",
               "`docs/reports/research/e{E}-i{I}.md`", "`docs/reference/*.md`")
    for name, (_, body) in agents.items():
        rules = _section(body, "## Rules")
        for needle in ("`splits.holdout`", "`per_symbol.*.holdout`", "holdout opening", "`research/holdout/`"):
            assert needle in rules, f"{name}: rules lack {needle!r}"
        allow = next((b for b in rules.split("\n- ") if b.lstrip("- ").startswith("Read only")), "")
        assert allow, f"{name}: rules lack the 'Read only' allowlist"
        for needle in allowed:
            assert needle in allow, f"{name}: allowlist lacks {needle!r}"
        assert "holdout" not in allow.replace("`per_symbol.*.validation`", ""), f"{name}: allowlist names a holdout"
        assert not re.search(r"per_symbol(?!\.\*\.(search|validation|holdout)\b)", body), f"{name}: bare per_symbol"
        for ref in re.findall(r"docs/reports/[^`\s,;)]*", body):        # iteration reports only, never a glob
            assert re.fullmatch(r"docs/reports/research/e\{E\}-i\{I(-1)?\}\.md", ref), f"{name}: reads {ref}"


def test_cli_references_are_known_commands(agents):
    for name, (_, body) in agents.items():
        for cmd in re.findall(r"python -m u2algo ([a-z][a-z-]*)", body):
            assert cmd in CLI, f"{name}: unknown CLI command {cmd!r}"


def test_orchestrator_defers_to_the_gate_and_selects_hypotheses(agents):
    body = agents["orchestrator"][1].lower()
    assert "cannot override" in body and "gate" in body
    for needle in ("loss share", "alternate", "champion", "merged"):
        assert needle in body, needle


def test_overfit_auditor_block_criteria(agents):
    body = agents["overfit-auditor"][1]
    block = _section(body, "## Output contract") + _section(body, "## Role")
    for needle in ("BLOCK", "look-ahead", "< 30", "2 symbols", "one month", "ledger", "25%"):
        assert needle in block, needle


def test_roster_doc_lists_every_agent_with_its_model():
    text = ROSTER.read_text(encoding="utf-8")
    rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([a-z0-9-]+)` \|[^|]*\| `(claude-[a-z0-9-]+)` \|",
                                                        text, flags=re.M)}
    assert set(rows) == NAMES
    assert all(model == (FABLE if n == "orchestrator" else OPUS) for n, model in rows.items())
