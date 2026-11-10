"""Static checks of the research workflows (``.claude/workflows/research-{propose,judge}.js``) and the controller runbook
(``docs/research/RUNBOOK.md``), Plan B Task 3: scripts start with their ``meta`` literal, stay deterministic, call only
roster agents with their pinned model alias, and never touch the holdout; the runbook's holdout opening always writes
to ``research/holdout/``, no holdout report goes to the iteration reports, every CLI command line parses, its Python
snippets (§2.6 selection, holdout verdict, Kronos cutoff) work on hand-made files, the holdout is opened only when the
result can still be positive, and a new epoch's Kronos analysis reads no bar of the holdout window."""
import json
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

import u2algo.__main__ as cli
from u2algo.__main__ import DEFAULT_END, HOLDOUT_SUFFIX, SYMBOLS, build_parser
from u2algo.research.splits import KRONOS_SPLITS, SPLITS

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = {name: ROOT / ".claude" / "workflows" / f"{name}.js" for name in ("research-propose", "research-judge")}
RUNBOOK = ROOT / "docs" / "research" / "RUNBOOK.md"
ALIAS = {"claude-fable-5-1": "fable", "claude-opus-5-5": "opus"}
PY = ".venv/Scripts/python"


def _roster() -> dict:
    """{agent name: pinned model} from the frontmatter of ``.claude/agents/*.md``."""
    out = {}
    for p in sorted((ROOT / ".claude" / "agents").glob("*.md")):
        lines = p.read_text(encoding="utf-8").splitlines()
        end = lines.index("---", 1)
        fm = yaml.safe_load("\n".join(lines[1:end]))
        out[fm["name"]] = fm["model"]
    return out


ROSTER = _roster()
DOMAIN = sorted(n for n in ROSTER if re.fullmatch(r"[sce][1-3]-[a-z0-9-]+", n))


@pytest.fixture(params=sorted(SCRIPTS))
def script(request):
    return request.param, SCRIPTS[request.param].read_text(encoding="utf-8")


def _meta_match(src: str) -> re.Match:
    m = re.match(r"export const meta = \{(.*?)^\}", src, flags=re.S | re.M)
    assert m, "meta literal not found"
    return m


def _meta(src: str) -> str:
    return _meta_match(src).group(1)


def _models(src: str) -> dict:
    m = re.search(r"^const MODELS = \{(.*?)^\}", src, flags=re.S | re.M)
    assert m, "MODELS literal not found"
    return dict(re.findall(r"'([a-z0-9-]+)':\s*'([a-z]+)'", m.group(1)))


# ----------------------------------------------------------------------------------------------------- workflows --

def test_script_starts_with_its_meta_literal(script):
    name, src = script
    assert src.startswith("export const meta = {")
    meta = _meta(src)
    assert re.search(rf"^\s*name: '{re.escape(name)}',", meta, flags=re.M)
    assert re.search(r"^\s*description: '", meta, flags=re.M)
    assert "${" not in meta and "..." not in meta                       # a pure literal


def test_script_is_deterministic(script):
    _, src = script
    for bad in ("Date.now(", "Math.random(", "new Date("):
        assert bad not in src, bad


def test_script_never_opens_the_holdout(script):
    _, src = script
    assert "open-holdout" not in src


def test_script_names_only_roster_agents_with_their_model_alias(script):
    _, src = script
    models = _models(src)
    assert models and set(models) <= set(ROSTER)
    for agent, alias in models.items():
        assert alias == ALIAS[ROSTER[agent]], agent
    tokens = re.findall(r"\b[sce][1-9]-[a-z][a-z0-9-]*[a-z0-9]\b|\b[a-z]+-(?:analyst|engineer|auditor)\b", src)
    assert {m for m in models if "-" in m} <= set(tokens)                # the scan sees every hyphenated name
    for token in tokens:
        if not re.match(r"e\d+-i\d", token):                            # e1-i3...: an iteration, not an agent
            assert token in ROSTER, f"{token!r} is not an agent of the roster"
    for agent in re.findall(r"\bcall\(\s*'([^']+)'", src):
        assert agent in models, agent


def test_every_agent_call_goes_through_the_roster_helper(script):
    _, src = script
    assert len(re.findall(r"\bagent\(", src)) == 1
    assert src.count("agentType:") == 1 and "agentType: inline ? undefined : name, model: MODELS[name]" in src
    assert "read .claude/agents/${name}.md" in src                       # inline fallback keeps the agent file binding
    assert "without a schema" in src                                    # the helper refuses a call without schema


def test_phase_titles_match_meta(script):
    _, src = script
    titles = re.findall(r"\{\s*title: '([^']+)'", _meta(src))
    body = src[_meta_match(src).end():]
    used = set(re.findall(r"\bphase\('([^']+)'\)", body)) | set(re.findall(r"\bphase: '([^']+)'", body))
    assert titles and used == set(titles)


def test_propose_domain_list_is_the_roster_domain_agents():
    src = SCRIPTS["research-propose"].read_text(encoding="utf-8")
    m = re.search(r"^const DOMAIN = \[(.*?)\]", src, flags=re.S | re.M)
    assert m and sorted(re.findall(r"'([a-z0-9-]+)'", m.group(1))) == DOMAIN
    assert set(DOMAIN) <= set(_models(src))


def test_roles_per_workflow():
    propose, judge = (_models(SCRIPTS[n].read_text(encoding="utf-8")) for n in ("research-propose", "research-judge"))
    assert set(propose) == {"orchestrator", "loss-analyst", "part-engineer", *DOMAIN}
    assert set(judge) == {"orchestrator", "backtest-analyst", "comparator", "overfit-auditor"}


# ------------------------------------------------------------------------------------------------------- runbook --

def _runbook() -> str:
    return RUNBOOK.read_text(encoding="utf-8")


def _code_lines(text: str) -> list[str]:
    """Lines inside fenced code blocks."""
    out, inside = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            inside = not inside
            continue
        if inside:
            out.append(line.strip())
    return out


PLACEHOLDERS = {"<E>": "1", "<I>": "2", "<E+1>": "2", "<I-1>": "1", "<tf>": "5m"}


def _cli_args(line: str) -> list[str]:
    """argv of a ``.venv/Scripts/python -m u2algo ...`` line: placeholders filled in, shell redirections dropped."""
    for k, v in PLACEHOLDERS.items():
        line = line.replace(k, v)
    line = re.sub(r"<[^<>]+>", "x", line)
    line = re.split(r"\s[12]?>", line)[0]
    argv = shlex.split(line)
    assert argv[:3] == [PY, "-m", "u2algo"], line
    return argv[3:]


def test_runbook_holdout_opening_writes_only_to_research_holdout():
    text = _runbook()
    opening = [line for line in text.splitlines() if "--open-holdout" in line]
    assert opening, "the runbook must give the §2.6 holdout command"
    for line in opening:
        assert "--out research/holdout/" in line, line
    commands = [line for line in _code_lines(text) if "--open-holdout" in line]
    assert commands
    for line in commands:
        args = build_parser().parse_args(_cli_args(line))
        assert args.cmd == "backtest" and args.open_holdout and args.reason
        assert args.out.startswith("research/holdout/") and args.out.endswith(HOLDOUT_SUFFIX), args.out


def test_runbook_never_puts_a_holdout_report_under_the_iteration_reports():
    text = _runbook()
    for line in text.splitlines():
        if "docs/reports/research" in line:
            assert not re.search(r"holdout|selection", line, flags=re.I), line
    for ref in re.findall(r"\S*selection\.md", text):
        assert re.search(r"research/holdout/e<E>-selection\.md", ref), ref
    for ref in re.findall(r"docs/reports/research/[^`\s,;)]*", text):
        assert re.fullmatch(r"docs/reports/research/e<E>-i<I>\.md", ref), ref


def test_runbook_cli_lines_parse():
    lines = [line for line in _code_lines(_runbook()) if line.startswith(f"{PY} -m u2algo ")]
    cmds = {build_parser().parse_args(_cli_args(line)).cmd for line in lines}
    assert {"validate", "batch", "finish-iteration", "new-epoch", "backtest", "losses"} <= cmds
    batch = [line for line in lines if " batch " in line]
    assert batch and all("--tfs 3m,5m,15m" in line or "--tfs 5m,15m" in line for line in batch)


def test_runbook_iteration_order():
    text = _runbook()
    section = text[text.index("## One iteration"):text.index("## After iteration 10")]
    steps = [".claude/workflows/research-propose.js", f"{PY} -m u2algo validate", "run_in_background",
             f"{PY} -m u2algo batch", ".claude/workflows/research-judge.js", "VERDICTS.json", "RATIONALE.md",
             f"{PY} -m u2algo finish-iteration", "git add -f", "git commit"]
    idx = [section.find(s) for s in steps]
    assert -1 not in idx, [s for s, i in zip(steps, idx) if i == -1]
    assert idx == sorted(idx), steps


def test_runbook_selection_and_epoch_rules():
    text = _runbook()
    tail = text[text.index("## After iteration 10"):]
    for needle in ("research/ledger/holdout.jsonl", "research/holdout/e<E>-selection.md", "1 − 0.10 / k", "/kronos",
                   f"{PY} -m u2algo new-epoch", "brainstorm", 'mode: "seed"', "paper"):
        assert needle in tail, needle
    assert tail.index("/kronos") < tail.index(f"{PY} -m u2algo new-epoch") < tail.index('mode: "seed"')


HOLDOUT_START = datetime.fromtimestamp(SPLITS["holdout"][0] / 1000, timezone.utc).date()


def test_runbook_opens_the_holdout_only_when_it_can_be_positive():
    """Review finding 2: an opening that cannot be positive only raises k (q = 0.10 / k for every later epoch)."""
    text = _runbook()
    s1, s2 = text[text.index("### S1"):text.index("### S2")], text[text.index("### S2"):text.index("### S3")]
    assert "cannot be positive" in s1 and "open: yes" in s1
    assert "open: yes" in s2 and s2.index("open: yes") < s2.index("--open-holdout")


def test_runbook_kronos_context_ends_before_the_holdout():
    """Review finding 1: the new epoch's Kronos text reaches every agent prompt through ``notes``, so no bar it reads
    may lie in the holdout window; a per-coin ``/kronos <COIN>`` skill run reads the latest bars."""
    assert SPLITS["holdout"][0] == KRONOS_SPLITS["holdout"][0]
    text = _runbook()
    epoch = text[text.index("## New epoch"):]
    assert HOLDOUT_START.isoformat() in epoch
    assert not re.search(r"/kronos\s+`?[A-Z]{2,}", text), "no /kronos skill run on the latest bars"
    assert (epoch.index("/kronos") < epoch.index("# runbook: kronos-cutoff") < epoch.index(f"{PY} -m u2algo new-epoch")
            < epoch.index('mode: "seed"'))


def _kronos_section() -> str:
    text = re.sub(r"\s+", " ", _runbook())
    return text[text.index("## Kronos recipes"):text.index("## After iteration 10")]


def test_runbook_no_longer_holds_kronos_recipes():
    """Epoch-2 rule (4): the KRONOS_HOLD refusal is gone from the CLI and the runbook's step 2 drops no Kronos recipe;
    the hold survives only as the section's history note."""
    assert not hasattr(cli, "KRONOS_HOLD")
    text = _runbook()
    step2 = text[text.index("### 2. Validate"):text.index("### 3. Batch")]
    assert "kronos" not in step2.lower()
    assert "wait for the operator" not in text
    section = _kronos_section()
    assert section.count("KRONOS_HOLD") <= 1 and "History" in section
    assert section.index("History") > section.index("**Masked trades.**")      # the live rules come first


def test_runbook_kronos_section_states_the_live_rules():
    """Epoch-2 rules (1)-(3) as the controller runs them: a separate champion track per TF, masked runs ending at the
    holdout start, masked trades in research/runs-kronos/, no loss-analyst on a Kronos champion, and what masked
    trades do to the bootstrap criterion of an unchanged gate."""
    section = _kronos_section()
    holdout = HOLDOUT_START.isoformat()
    for needle in ("**Separate track per TF.**", "`3m-kronos`", "`5m-kronos`", "`15m-kronos`", "search n ≥ 30",
                   "uses_kronos", "never against the plain", "six tracks",
                   "**Masked runs end at the holdout start.**", f"holdout start ({holdout}", "holdout opening",
                   "full window", "`lookback: 256`", "`sample_count: 1`", "KRONOS_EARLY",
                   "**Masked trades.**", "`research/runs-kronos/`", "`search_trades`", "pooled", "loss-analyst",
                   "`-kronos`", "bootstrap", "`research/holdout/e<E>-selection.md`, E = 1"):
        assert needle in section, needle
    text = _runbook()
    step0 = text[text.index("### 0. Preconditions"):text.index("### 1. Propose")]
    assert "-kronos" in step0 and "research/runs-kronos/" in step0                # no loss facts there; gitignored
    step6 = text[text.index("### 6. Finish"):text.index("### 7. Commit")]
    assert "<tf>-kronos" in step6
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "research/runs-kronos/" in ignored


def test_runbook_kronos_promotion_reads_the_gate_sidecar():
    """Fix round (Kronos track, finding 1): rule 4 no longer freezes a track at its first champion — the gate
    bootstraps a Kronos pair on the gate-only sidecars in research/runs-kronos/private/ (no agent reads them), by the
    same rules, a missing sidecar is a gate refusal, and step 7 versions a new Kronos champion's sidecar with its
    run."""
    section = _kronos_section()
    for needle in ("**The gate reads the sidecar.**", "`research/runs-kronos/private/<run stem>.gate.json`",
                   "open-time order", "same rules", "no agent reads", "without its gate sidecar"):
        assert needle in section, needle
    for old in ("keeps its first champion", "never promoted over", "operator decision"):
        assert old not in section, old
    text = re.sub(r"\s+", " ", _runbook())
    step7 = text[text.index("### 7. Commit"):text.index("## Kronos recipes")]
    assert "research/runs-kronos/private/<run stem>.gate.json" in step7 and "git add -f" in step7


def _months(split) -> int:
    lo, hi = (datetime.fromtimestamp(ms / 1000, timezone.utc).date() for ms in split)
    return (hi.year - lo.year) * 12 + hi.month - lo.month


def test_runbook_selection_states_the_two_validation_windows():
    """Fix round (Kronos track, finding 3): S1 ranks validation net avg R over different windows — a plain track's 10
    months, a `-kronos` track's 4 — and a masked Kronos run drops the positions still open at the holdout start; S4's
    record template carries a line for both. The dates are the split tables'."""
    day = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat()
    plain, kronos = SPLITS["validation"], KRONOS_SPLITS["validation"]
    assert (_months(plain), _months(kronos)) == (10, 4)
    text = re.sub(r"\s+", " ", _runbook())
    s1, s4 = text[text.index("### S1"):text.index("### S2")], text[text.index("### S4"):text.index("### S5")]
    windows = (f"{day(plain[0])} → {day(plain[1])}, 10 months", f"{day(kronos[0])} → {day(kronos[1])}, 4 months")
    for part in (s1, s4):
        for needle in (*windows, "open at the holdout start"):
            assert needle in part, needle
    assert "- Validation windows:" in _runbook()[_runbook().index("### S4"):_runbook().index("### S5")]


def test_runner_doc_switch_champion_names_the_tracks():
    """Fix round (Kronos track, finding 4): research/champions.json is keyed by track since epoch 2; the paper runner
    takes the selected champion's recipe and its entry TF, never a track name."""
    text = re.sub(r"\s+", " ", (ROOT / "docs" / "runner.md").read_text(encoding="utf-8"))
    switch = text[text.index("## Switch champion"):text.index("## Limits")]
    for needle in ("the champion per track", "`{track: {recipe, hash, run}}`", "`<tf>-kronos`", "entry TF",
                   "never the track name"):
        assert needle in switch, needle
    assert "per TF (`{tf:" not in switch


def test_runbook_resume_reruns_dead_agents_and_a_wrong_gate_table_needs_a_fresh_judge_run():
    """Review finding 2 (Task 3, round 2). The Workflow runtime journals a null agent() result as ``failed``, never as a
    cached ``result``, so a resume re-runs a dead agent (and every agent call after it). A wrong but non-null answer —
    the backtest-analyst's gate table with a mis-copied ``promote`` / ``path`` — replays from the cache instead, so the
    runbook needs a fresh (non-resumed) judge run for it, named by finish-iteration's refusal messages."""
    text = re.sub(r"\s+", " ", _runbook())
    conventions = text[text.index("## Conventions"):text.index("## One iteration")]
    for needle in ("journaled as `failed`", "runs again", "every agent call after it", "replays as it was"):
        assert needle in conventions, needle
    step4 = text[text.index("### 4. Judge"):text.index("### 5.")]
    step6 = text[text.index("### 6. Finish"):text.index("### 7. Commit")]
    source = (ROOT / "u2algo" / "research" / "iterate.py").read_text(encoding="utf-8")
    for message in ("not in the batch", "pass the numeric gate but have no overfit-auditor verdict"):
        assert message in source, f"iterate.py no longer refuses with {message!r}"
        assert f"`{message}`" in step4, message
    assert "without `resumeFromRunId`" in step4 and "`unaudited` is empty" in step4
    assert "recipes/gen/e<E>-i<I>-comparator-*.yaml" in step4                # stale merges of the first run go first
    assert step4.index("recipes/gen/e<E>-i<I>-comparator-*.yaml") < step4.index("without `resumeFromRunId`")
    assert "step 4" in step6
    assert "the reference stays the TF champion" in step4                     # finding 1: same meaning as comparator.md


def _snippet(marker: str) -> str:
    for code in re.findall(rf"{re.escape(PY)} - [^\n]*<<'EOF'\n(.*?)\nEOF", _runbook(), flags=re.S):
        if code.splitlines()[0] == f"# runbook: {marker}":
            return code
    raise AssertionError(f"snippet {marker!r} not found")


def _run_py(code: str, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-", *args], input=code, capture_output=True, text=True, encoding="utf-8",
                          cwd=cwd, timeout=60)


def _py(code: str, cwd: Path) -> str:
    p = _run_py(code, cwd)
    assert p.returncode == 0, p.stderr
    return p.stdout


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


def _fake_run(name, tf, val_n, val_net):
    return {"recipe": name, "hash": f"hash-{name}", "entry_tf": tf,
            "splits": {"search": {"n": 50, "net_avg_r": 0.1}, "validation": {"n": val_n, "net_avg_r": val_net}}}


YES, NO = "open: yes", "open: no, cannot be positive"
TRACKS = ("3m", "5m", "15m", "3m-kronos", "5m-kronos", "15m-kronos")


@pytest.mark.parametrize("val, opened, selected, decision, reason", [
    ({"3m": (15, 0.02), "5m": (14, 0.5), "15m": (40, -0.01)}, [], "3m", YES, ""),   # 5m: too few validation trades
    ({"3m": (15, 0.02), "5m": (30, 0.03), "15m": (40, None)}, [], "5m", YES, ""),
    ({"3m": (3, 0.2), "5m": (14, 0.5), "15m": None}, [], None, NO, "no track selected"),   # 15m: no champion
    # review finding 2 (a): the best validation net avg R is <= 0, so S3's first check fails whatever the holdout holds
    ({"3m": (20, -0.01), "5m": (27, -0.0063), "15m": (40, -0.02)}, [], "5m", NO, "validation net avg R -0.0063"),
    ({"3m": (20, 0.0), "5m": (10, 0.4), "15m": None}, [], "3m", NO, "validation net avg R 0.0 "),
    # review finding 2 (b): this logic (hash) was opened on this TF before, under any name: same trades, larger k
    ({"3m": (15, 0.02), "5m": (30, 0.03), "15m": None}, [("renamed-copy", "hash-rec5m", "5m")], "5m", NO,
     "already opened as opening #1"),
    ({"3m": (15, 0.02), "5m": (30, 0.03), "15m": None},
     [("rec5m", "hash-rec5m", "3m"), ("other", "hash-other", "5m")], "5m", YES, ""),
    # epoch-2 rule (1): the Kronos tracks compete too; the selection names the entry TF and the track
    ({"3m": (15, 0.02), "5m": (30, 0.03), "15m": None, "5m-kronos": (16, 0.2), "15m-kronos": (14, 0.9)}, [],
     "5m-kronos", YES, ""),                                                  # 15m-kronos: too few validation trades
    ({"3m": (15, 0.02), "5m": (30, 0.2), "3m-kronos": (40, 0.2)}, [], "5m", YES, ""),   # a tie: the earlier track
    ({"3m": (3, 0.2), "3m-kronos": (3, 0.3), "15m-kronos": (20, -0.1)}, [], "15m-kronos", NO,
     "validation net avg R -0.1"),
    ({"5m": (30, 0.03), "5m-kronos": (16, 0.2)}, [("rec5m-kronos", "hash-rec5m-kronos", "5m")], "5m-kronos", NO,
     "already opened as opening #1"),
])
def test_runbook_selection_snippet(tmp_path, val, opened, selected, decision, reason):
    champs = {}
    for track, v in val.items():
        if v is None:
            champs[track] = None
            continue
        name = f"rec{track}"
        _write(tmp_path / f"runs/{name}.json", _fake_run(name, track.split("-")[0], *v))
        champs[track] = {"recipe": f"recipes/gen/{name}.yaml", "hash": "h", "run": f"runs/{name}.json"}
    _write(tmp_path / "research/champions.json", champs)
    if opened:
        led = tmp_path / "research/ledger/holdout.jsonl"
        led.parent.mkdir(parents=True)
        led.write_text("".join(json.dumps({"recipe": n, "hash": h, "entry_tf": tf, "opening": k, "q": 0.1 / k,
                                           "holdout": {"n": 77, "net_avg_r": 9.25}, "boot_lb": 9.25,
                                           "run": f"research/holdout/{n}__{h}__{tf}__holdout.json"}) + "\n"
                               for k, (n, h, tf) in enumerate(opened, 1)), encoding="utf-8")
    out = _py(_snippet("select-tf"), tmp_path).splitlines()
    rows = [line for line in out if line.startswith("| ") and "---" not in line]
    assert [r.split(" | ")[0][2:] for r in rows] == ["Track", *TRACKS]          # header + 6 tracks, in order
    if selected is None:
        assert out[-2].startswith("selected: none")
    else:
        tf = selected.split("-")[0]
        assert out[-2].startswith(f"selected: --recipe recipes/gen/rec{selected}.yaml --tf {tf} (track {selected}, ")
    if decision == YES:
        assert out[-1] == YES
    else:
        assert out[-1].startswith(decision) and reason in out[-1], out[-1]
    assert not re.search(r"9\.25|\b77\b", "\n".join(out))                  # no holdout number from the ledger


def _kronos_md(context_end: str = "2026-04-30", skip: str = "", extra: str = "") -> str:
    """A new-epoch Kronos file in the runbook's format: one ``## <COIN>`` section per coin with a context line."""
    out = ["# e2 Kronos analysis", ""]
    for coin in SYMBOLS:
        if coin != skip:
            out += [f"## {coin}", f"- context (4h): 2025-11-01 to {context_end}",
                    "- forecast: +1.2 % over the next 24 bars, band -0.8 % .. +3.1 %", "- regime: 4h range, 1d up", ""]
    return "\n".join(out) + extra


@pytest.mark.parametrize("md, ok", [
    (_kronos_md(), True),
    (_kronos_md(context_end=HOLDOUT_START.isoformat()), False),           # a bar opening at the holdout start
    (_kronos_md(extra="BTC swept the 2026-06-14 high\n"), False),          # a holdout-window date anywhere in the file
    (_kronos_md(skip="ADAUSDT"), False),                                  # a coin without its section
    ("".join(f"## {c}\n- forecast: UP +2.1 % over 24 bars\n- regime: 1d up\n\n" for c in SYMBOLS), False),  # no context
])
def test_runbook_kronos_cutoff_snippet(tmp_path, md, ok):
    (tmp_path / "kronos.md").write_text(md, encoding="utf-8")
    p = _run_py(_snippet("kronos-cutoff"), tmp_path, "kronos.md")
    assert p.returncode == (0 if ok else 1), p.stdout + p.stderr
    assert p.stdout.splitlines()[-1] == ("kronos-cutoff: OK" if ok else "kronos-cutoff: REFUSED")


@pytest.mark.parametrize("val_net, hold_n, hold_net, lb, positive", [
    (0.05, 25, 0.1, 0.01, True),
    (0.05, 19, 0.1, 0.01, False),
    (0.05, 25, -0.1, 0.01, False),
    (0.05, 25, 0.1, None, False),
    (None, 25, 0.1, 0.01, False),
])
def test_runbook_holdout_verdict_snippet(tmp_path, val_net, hold_n, hold_net, lb, positive):
    run = "research/holdout/x__h__5m__holdout.json"
    _write(tmp_path / run, {"splits": {"validation": {"n": 20, "net_avg_r": val_net},
                                       "holdout": {"n": hold_n, "net_avg_r": hold_net}}})
    led = tmp_path / "research/ledger/holdout.jsonl"
    led.parent.mkdir(parents=True)
    old = {"run": "old.json", "holdout": {"n": 99, "net_avg_r": 9.0}, "boot_lb": 9.0, "q": 0.1, "opening": 1}
    new = {"run": run, "holdout": {"n": hold_n, "net_avg_r": hold_net}, "boot_lb": lb, "q": 0.05, "opening": 2}
    led.write_text(json.dumps(old) + "\n" + json.dumps(new) + "\n", encoding="utf-8")
    out = _py(_snippet("holdout-verdict"), tmp_path).splitlines()
    assert out[-1] == ("POSITIVE" if positive else "NOT POSITIVE")
    assert len([line for line in out if line.startswith(("PASS ", "FAIL "))]) == 4
    assert any("0.0500" in line and "k = 2" in line for line in out)
