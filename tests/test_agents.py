"""Roster test for the research agent team (``.claude/agents/*.md``, Plan B Task 1): exact names, pinned models,
tools, the four body sections, and the contract details the research workflows rely on."""
import json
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
    for name, (_, body) in agents.items():
        rules = _section(body, "## Rules")
        for needle in ("`splits.holdout`", "`per_symbol.*.holdout`", "holdout opening", "`research/holdout/`"):
            assert needle in rules, f"{name}: rules lack {needle!r}"
        allow = _read_only_bullet(rules)
        assert allow, f"{name}: rules lack the 'Read only' allowlist"
        for needle in ALLOWED:
            assert needle in allow, f"{name}: allowlist lacks {needle!r}"
        assert "holdout" not in allow.replace("`per_symbol.*.validation`", ""), f"{name}: allowlist names a holdout"
        assert "never `tests/golden/` or `tests/data/`" in allow, f"{name}: allowlist must exclude the golden fixtures"
        assert not re.search(r"per_symbol(?!\.\*\.(search|validation|holdout)\b)", body), f"{name}: bare per_symbol"
        for ref in re.findall(r"docs/reports/[^`\s,;)]*", body):        # iteration reports + epoch-0 runs, no glob
            assert re.fullmatch(r"docs/reports/research/e\{E\}-i\{I(-1)?\}\.md|docs/reports/baseline-runs/", ref), \
                f"{name}: reads {ref}"


ALLOWED = ("search_trades", "`splits.search`", "`splits.validation`", "`per_symbol.*.search`",
           "`research/ledger/iterations.jsonl`", "`research/champions.json`", "`research/runs/`",
           "`research/runs-kronos/`", "recipes",
           "`docs/reports/research/e{E}-i{I}.md`", "`docs/reference/*.md`", "`docs/reports/baseline-runs/`")


def _read_only_bullet(rules):
    return next((b for b in rules.split("\n- ") if b.lstrip("- ").startswith("Read only")), "")


def test_roster_doc_shares_the_agents_read_only_list():
    """``docs/agents.md`` states the shared rules every agent file carries: same allowlist."""
    text = ROSTER.read_text(encoding="utf-8")
    shared = text[text.index("## Rules shared by every agent"):]
    shared = shared[:shared.index("\n## ", 1)]
    allow = _read_only_bullet(shared)
    for needle in ALLOWED:
        assert needle in allow, f"docs/agents.md: shared allowlist lacks {needle!r}"


def test_epoch0_runs_the_agents_read_hold_no_holdout():
    """Review fix (Task 3, round 2): the champion runs of ``research/champions.json`` and the four ported recipes'
    epoch-0 runs live in ``docs/reports/baseline-runs/``, which the shared allowlist names; none may carry a holdout."""
    runs = sorted((ROOT / "docs" / "reports" / "baseline-runs").glob("*.json"))
    assert len(runs) == 12
    for p in runs:
        run = json.loads(p.read_text(encoding="utf-8"))
        assert set(run["splits"]) == {"search", "validation"}, p.name
        assert all(set(s) <= {"search", "validation"} for s in run["per_symbol"].values()), p.name
    champions = json.loads((ROOT / "research" / "champions.json").read_text(encoding="utf-8"))
    for c in champions.values():
        if c is not None:
            assert c["run"].startswith(("docs/reports/baseline-runs/", "research/runs/", "research/runs-kronos/")), \
                c["run"]


KRONOS_DEFAULTS = "`filters.kronos`: `lookback: 256`, `sample_count: 1` unless the hypothesis argues otherwise"


def test_kronos_runs_are_read_masked(agents):
    """Epoch-2 rule (3): every agent may read the Kronos run JSONs in research/runs-kronos/ under the same key rules;
    those runs carry no search trades and no per-symbol summaries (pooled numbers only, like validation)."""
    for name, (_, body) in agents.items():
        allow = _read_only_bullet(_section(body, "## Rules"))
        want = "`research/runs-kronos/` (same keys; a Kronos run has no `search_trades` and no `per_symbol.*.search`)"
        assert want in re.sub(r"\s+", " ", allow), name


@pytest.mark.parametrize("name", sorted(DOMAIN))
def test_domain_agents_start_kronos_recipes_at_the_cheap_parameters(agents, name):
    """Epoch-2 rule (2): Kronos parameters are the recipe's; the domain agents start from lookback 256 /
    sample_count 1 (run time, RUNBOOK "Kronos recipes") unless the hypothesis argues otherwise — one Rules line."""
    lines = [line for line in _section(agents[name][1], "## Rules").splitlines() if KRONOS_DEFAULTS in line]
    assert len(lines) == 1 and lines[0].startswith("- ") and len(lines[0]) <= 120, name


def test_roster_doc_states_the_kronos_tracks():
    text = re.sub(r"\s+", " ", ROSTER.read_text(encoding="utf-8"))
    for needle in (KRONOS_DEFAULTS, "`<tf>-kronos`", "`research/runs-kronos/`", "holdout start"):
        assert needle in text, needle


SIDECARS = "never `research/runs-kronos/private/` (or any run directory's `private/`: gate-only sidecars)"


def test_no_agent_reads_the_kronos_gate_sidecars(agents):
    """Fix round (Kronos track, finding 1): a Kronos run's search net R lives only in its gate-only sidecar under
    ``research/runs-kronos/private/`` (masked like validation; the gate code reads it). Every agent's read allowlist and
    the roster doc's shared one exclude that directory explicitly, and no agent file names it anywhere else."""
    text = ROSTER.read_text(encoding="utf-8")
    shared = text[text.index("## Rules shared by every agent"):]
    allows = {"docs/agents.md": _read_only_bullet(shared[:shared.index("\n## ", 1)])}
    allows.update({name: _read_only_bullet(_section(body, "## Rules")) for name, (_, body) in agents.items()})
    assert len(allows) == 16
    for name, allow in allows.items():
        assert SIDECARS in re.sub(r"\s+", " ", allow), name
    for name, (_, body) in agents.items():
        assert re.sub(r"\s+", " ", body).count("runs-kronos/private") == 1, name


def test_roster_doc_says_how_a_kronos_champion_is_replaced():
    """Fix round (Kronos track, findings 1 and 5): the roster doc tells the agents that a Kronos challenger is gated
    against its track champion by the same rules, with the bootstrap on the gate sidecars no agent reads."""
    text = re.sub(r"\s+", " ", ROSTER.read_text(encoding="utf-8"))
    kronos = text[text.index("- Kronos recipes (epoch ≥ 2"):text.index("## Rules shared by every agent")]
    for needle in ("same rules", "`research/runs-kronos/private/<run stem>.gate.json`", "search net R",
                   "open-time order", "no agent reads", "replace"):
        assert needle in kronos, needle


def test_overfit_auditor_marks_criteria_3_4_na_for_a_kronos_pair(agents):
    """Fix round (Kronos track, finding 1): with the gate on the sidecars, a Kronos challenger now meets a Kronos
    champion. Neither run JSON carries search trades, so the symbol and month criteria have nothing to drop: they are
    n/a for such a pair, never a BLOCK from two empty lists."""
    role = re.sub(r"\s+", " ", _section(agents["overfit-auditor"][1], "## Role"))
    assert "Kronos pair" in role and "criteria 3–4 are `n/a`" in role and "never BLOCK" in role
    assert "a Kronos pair is never `OK`: its verdict is at least `WARN`" in role       # controller sign-off


def test_comparator_reference_is_the_tf_champion(agents):
    """Review fix (Task 3, round 2): one meaning for the merge rule's "reference" — the TF champion the gate compares
    with; the four ported recipes' epoch-0 runs are extra anchors in iteration 1, never the reference."""
    body = agents["comparator"][1]
    role, inputs = _section(body, "## Role"), _section(body, "## Inputs")
    text = re.sub(r"\s+", " ", role + inputs)
    assert "The reference is the TF champion" in text
    assert "`research/champions.json`" in text and "anchors" in text and "never the reference" in text
    assert "`docs/reports/baseline-runs/`" in text
    for old in ("there is no champion", "null in iteration 1", "best of the 4 ported recipes"):   # old iteration-1 rule
        assert old not in text, old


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
