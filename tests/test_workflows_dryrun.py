"""Dry runs of the research workflows (``.claude/workflows/research-{propose,judge}.js``) under node with stubbed agents
(``tests/workflow_harness.mjs``): call order and concurrency (domain agents in parallel, part-engineers one at a time),
agentType / model per call, the k slots of generated files, what each agent is told, and the returned shapes. Every
schema an agent is called with must name only fields of that agent's ``## Output contract`` (Plan B Task 3)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "workflow_harness.mjs"
PROPOSE = ROOT / ".claude" / "workflows" / "research-propose.js"
JUDGE = ROOT / ".claude" / "workflows" / "research-judge.js"
AGENTS = ROOT / ".claude" / "agents"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is needed to dry-run the workflow scripts")

CH = {"3m": {"recipe": "recipes/wick_4h.yaml", "hash": "2f7ff8bf04e4",
             "run": "docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__3m.json"},
      "5m": {"recipe": "recipes/gen/e1-i2-c2-fvg-ob-1.yaml", "hash": "aaaaaaaaaaaa",
             "run": "research/runs/e1-i2-c2-fvg-ob-1__aaaaaaaaaaaa__5m.json"},
      "15m": {"recipe": "recipes/wick_4h.yaml", "hash": "2f7ff8bf04e4",
              "run": "docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__15m.json"}}
MERGED_PREV = "recipes/gen/e1-i2-comparator-2.yaml"
KCH = {"5m-kronos": {"recipe": "recipes/gen/e1-i2-s3-regime-1.yaml", "hash": "cccccccccccc",
                     "run": "research/runs-kronos/e1-i2-s3-regime-1__cccccccccccc__5m.json"}}


def dry_run(script, args, responses, tmp_path, allow_harness_errors=False):
    scen = tmp_path / f"scenario-{len(list(tmp_path.glob('scenario-*.json')))}.json"
    scen.write_text(json.dumps({"args": args, "responses": responses}), encoding="utf-8")
    p = subprocess.run(["node", str(HARNESS), str(script), str(scen)], capture_output=True, text=True,
                       encoding="utf-8", timeout=120, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    if not allow_harness_errors:
        assert out["harness_errors"] == [], out["harness_errors"]
    return out


def labels(out, agent_type=None):
    return [c["label"] for c in out["calls"] if agent_type is None or c["agentType"] == agent_type]


def call(out, label):
    found = [c for c in out["calls"] if c["label"] == label]
    assert len(found) == 1, f"{label}: {len(found)} calls"
    return found[0]


def pos(out, kind, label):
    return out["events"].index([kind, label])


def all_start_before_any_end(out, group):
    return max(pos(out, "start", g) for g in group) < min(pos(out, "end", g) for g in group)


def models_are_pinned(out):
    for c in out["calls"]:
        assert c["model"] == ("fable" if c["agentType"] == "orchestrator" else "opus"), c["label"]
        assert c["schema"] is not None, f"{c['label']}: agent() without a schema"
        assert c["label"].split(" ")[0] == c["agentType"], c["label"]


# --------------------------------------------------------------------------------------------- propose: fixtures --

def hyp(tf, n, agent, share, needs_part=False):
    return {"id": f"H-e1-i3-{tf}-{n}", "domain_agent": agent, "change": f"change {tf}-{n}",
            "rationale": f"rationale {tf}-{n}", "loss_share": share, "needs_part": needs_part}


def loss(tf, hyps):
    return {"tf": tf, "champion": Path(CH[tf]["recipe"]).stem, "run": CH[tf]["run"],
            "categories": [{"id": "L1", "label": "never worked", "losers": 40, "loss_share": 0.4,
                            "source": "never_worked.loss_share"}],
            "hypotheses": hyps}


def gen(agent, k, e=1, i=3):
    return f"recipes/gen/e{e}-i{i}-{agent}-{k}.yaml"


def assignment(hid, agent, tf, old=None, new=MERGED_PREV, change=None):
    return {"hypothesis": {"id": hid, "change": change or f"assigned {hid}", "loss_share": 0.4},
            "domain_agent": agent, "tf": tf, "bases": {"old": old or CH[tf]["recipe"], "new": new},
            "why": f"largest loss share for {hid}"}


def recipe_row(path, hid, validated=True, base="wick_4h"):
    return {"path": path, "hypothesis": hid, "base": base, "validated": validated, "diff": ["entry.price: ce -> touch"]}


def part_request(name, kind, recipes):
    return {"name": name, "kind": kind, "behaviour": f"{name} on closed bars", "test_cases": ["bars -> veto"],
            "recipes": recipes}


def built(name, recipes):
    return {"part": name, "status": "built", "kind": "filter", "schema": f"filters:\n  {name}: {{}}",
            "files": [f"u2algo/parts/{name}.py", f"tests/test_part_{name}.py"], "funnel_keys": ["X_VETO"],
            "tests": "400 passed", "commit": "abc1234", "recipes_validated": recipes, "reason": None}


def rejected(name, reason):
    return {"part": name, "status": "rejected", "kind": "lifecycle", "schema": None, "files": [], "funnel_keys": [],
            "tests": None, "commit": None, "recipes_validated": [], "reason": reason}


IMPROVE_ARGS = {"epoch": 1, "iteration": 3, "mode": "improve", "champions": CH, "merged": [MERGED_PREV],
                "notes": "controller note"}


def improve_responses():
    return {
        "loss-analyst 3m": loss("3m", [hyp("3m", 1, "s1-structure", 0.3), hyp("3m", 2, "c3-po3", 0.2)]),
        "loss-analyst 5m": loss("5m", [hyp("5m", 1, "c2-fvg-ob", 0.4, True), hyp("5m", 2, "e1-sizing", 0.1)]),
        "loss-analyst 15m": loss("15m", [hyp("15m", 1, "e2-trade-mgmt", 0.35)]),
        "orchestrator plan": {"mode": "improve",
                              "assignments": [assignment("H-e1-i3-5m-1", "c2-fvg-ob", "5m"),
                                              assignment("H-e1-i3-15m-1", "e2-trade-mgmt", "15m")],
                              "skipped": [{"id": "H-e1-i3-3m-2", "reason": "small share"}]},
        "c2-fvg-ob H-e1-i3-5m-1": {"agent": "c2-fvg-ob",
                                   "recipes": [recipe_row(gen("c2-fvg-ob", 1), "H-e1-i3-5m-1"),
                                               recipe_row(gen("c2-fvg-ob", 2), "H-e1-i3-5m-1", validated=False)],
                                   "part_requests": [part_request("ob_displacement", "filter", [gen("c2-fvg-ob", 2)])]},
        "e2-trade-mgmt H-e1-i3-15m-1": {"agent": "e2-trade-mgmt",
                                        "recipes": [recipe_row(gen("e2-trade-mgmt", 1), "H-e1-i3-15m-1"),
                                                    recipe_row(gen("e2-trade-mgmt", 2), "H-e1-i3-15m-1",
                                                               validated=False)],
                                        "part_requests": [part_request("runner_leg", "lifecycle",
                                                                       [gen("e2-trade-mgmt", 2)])]},
        "part-engineer ob_displacement": built("ob_displacement", [gen("c2-fvg-ob", 2)]),
        "part-engineer runner_leg": rejected("runner_leg", "a third leg is an engine change"),
    }


# ------------------------------------------------------------------------------------------------ propose: tests --

def test_propose_improve_runs_analyze_plan_propose_build_in_order(tmp_path):
    out = dry_run(PROPOSE, IMPROVE_ARGS, improve_responses(), tmp_path)
    assert out["error"] is None
    models_are_pinned(out)
    assert out["meta"]["name"] == "research-propose"
    assert [p["title"] for p in out["meta"]["phases"]] == ["Analyze", "Plan", "Propose", "Build"]
    analysts = ["loss-analyst 3m", "loss-analyst 5m", "loss-analyst 15m"]
    domain = ["c2-fvg-ob H-e1-i3-5m-1", "e2-trade-mgmt H-e1-i3-15m-1"]
    parts = ["part-engineer ob_displacement", "part-engineer runner_leg"]
    assert labels(out) == analysts + ["orchestrator plan"] + domain + parts
    assert all_start_before_any_end(out, analysts)                       # one loss-analyst per TF champion, parallel
    assert pos(out, "start", "orchestrator plan") > max(pos(out, "end", a) for a in analysts)
    assert all_start_before_any_end(out, domain)                         # domain agents in parallel
    assert pos(out, "start", domain[0]) > pos(out, "end", "orchestrator plan")
    assert pos(out, "start", parts[0]) > max(pos(out, "end", d) for d in domain)
    assert pos(out, "start", parts[1]) > pos(out, "end", parts[0])       # part-engineers strictly sequential
    assert {c["phase"] for c in out["calls"]} == {"Analyze", "Plan", "Propose", "Build"}


def test_propose_improve_result(tmp_path):
    res = dry_run(PROPOSE, IMPROVE_ARGS, improve_responses(), tmp_path)["result"]
    assert res["recipes"] == [gen("c2-fvg-ob", 1), gen("e2-trade-mgmt", 1), gen("c2-fvg-ob", 2), MERGED_PREV]
    assert res["parts"] == ["ob_displacement"]
    assert [d["path"] for d in res["dropped"]] == [gen("e2-trade-mgmt", 2)]
    assert "runner_leg" in res["dropped"][0]["reason"]
    h = {x["id"]: x for x in res["hypotheses"]}
    assert set(h) == {"H-e1-i3-5m-1", "H-e1-i3-15m-1"}
    assert h["H-e1-i3-5m-1"] == {"id": "H-e1-i3-5m-1", "change": "assigned H-e1-i3-5m-1", "loss_share": 0.4,
                                 "rationale": "rationale 5m-1", "needs_part": True, "domain_agent": "c2-fvg-ob",
                                 "tf": "5m", "bases": {"old": CH["5m"]["recipe"], "new": MERGED_PREV}}
    assert res["families"] is None


def test_propose_tells_each_agent_its_inputs(tmp_path):
    out = dry_run(PROPOSE, IMPROVE_ARGS, improve_responses(), tmp_path)
    la = call(out, "loss-analyst 5m")["prompt"]
    assert CH["5m"]["run"] in la and CH["5m"]["recipe"] in la and "H-e1-i3-5m-{n}" in la
    assert ".venv/Scripts/python -m u2algo losses" in la
    plan = call(out, "orchestrator plan")
    assert "H-e1-i3-15m-1" in plan["prompt"] and MERGED_PREV in plan["prompt"] and "controller note" in plan["prompt"]
    item = plan["schema"]["properties"]["assignments"]["items"]["properties"]
    assert sorted(item["hypothesis"]["properties"]["id"]["enum"]) == sorted(
        ["H-e1-i3-3m-1", "H-e1-i3-3m-2", "H-e1-i3-5m-1", "H-e1-i3-5m-2", "H-e1-i3-15m-1"])
    assert plan["schema"]["properties"]["assignments"]["minItems"] == 2
    assert plan["schema"]["properties"]["assignments"]["maxItems"] == 3
    c2 = call(out, "c2-fvg-ob H-e1-i3-5m-1")
    for needle in (gen("c2-fvg-ob", 1), gen("c2-fvg-ob", 2), CH["5m"]["recipe"], MERGED_PREV, CH["5m"]["run"],
                   "rationale 5m-1", "improve"):
        assert needle in c2["prompt"], needle
    paths = c2["schema"]["properties"]["recipes"]["items"]["properties"]["path"]["enum"]
    assert paths == [gen("c2-fvg-ob", 1), gen("c2-fvg-ob", 2)]
    pe = call(out, "part-engineer ob_displacement")["prompt"]
    assert "ob_displacement" in pe and "H-e1-i3-5m-1" in pe and gen("c2-fvg-ob", 2) in pe
    assert "feat(parts): ob_displacement (filter) for H-e1-i3-5m-1" in pe


def test_propose_same_domain_agent_twice_gets_disjoint_files(tmp_path):
    r = improve_responses()
    r["orchestrator plan"]["assignments"] = [assignment("H-e1-i3-5m-1", "c2-fvg-ob", "5m"),
                                             assignment("H-e1-i3-3m-1", "c2-fvg-ob", "3m")]
    r["c2-fvg-ob H-e1-i3-3m-1"] = {"agent": "c2-fvg-ob", "recipes": [recipe_row(gen("c2-fvg-ob", 3), "H-e1-i3-3m-1")],
                                   "part_requests": []}
    del r["e2-trade-mgmt H-e1-i3-15m-1"], r["part-engineer runner_leg"]
    out = dry_run(PROPOSE, IMPROVE_ARGS, r, tmp_path)
    assert out["error"] is None
    second = call(out, "c2-fvg-ob H-e1-i3-3m-1")["schema"]["properties"]["recipes"]["items"]["properties"]["path"]
    assert second["enum"] == [gen("c2-fvg-ob", 3), gen("c2-fvg-ob", 4)]
    assert out["result"]["recipes"] == [gen("c2-fvg-ob", 1), gen("c2-fvg-ob", 3), gen("c2-fvg-ob", 2), MERGED_PREV]


def test_propose_old_base_is_the_tf_champion(tmp_path):
    r = improve_responses()
    r["orchestrator plan"]["assignments"][1] = assignment("H-e1-i3-15m-1", "e2-trade-mgmt", "15m",
                                                          old="recipes/sweep_1h.yaml")
    out = dry_run(PROPOSE, IMPROVE_ARGS, r, tmp_path)
    h = {x["id"]: x for x in out["result"]["hypotheses"]}
    assert h["H-e1-i3-15m-1"]["bases"]["old"] == CH["15m"]["recipe"]
    assert CH["15m"]["recipe"] in call(out, "e2-trade-mgmt H-e1-i3-15m-1")["prompt"]
    assert "recipes/sweep_1h.yaml" not in call(out, "e2-trade-mgmt H-e1-i3-15m-1")["prompt"]
    assert any("old base" in m and "recipes/sweep_1h.yaml" in m for m in out["logs"])


def test_propose_part_engineer_failure_stops_the_build(tmp_path):
    r = improve_responses()
    r["part-engineer ob_displacement"] = None
    out = dry_run(PROPOSE, IMPROVE_ARGS, r, tmp_path)
    assert out["error"] and "ob_displacement" in out["error"] and "git status" in out["error"]
    assert "part-engineer runner_leg" not in labels(out)


def test_propose_domain_agent_failure_is_logged_and_skipped(tmp_path):
    r = improve_responses()
    r["c2-fvg-ob H-e1-i3-5m-1"] = None
    del r["part-engineer ob_displacement"]
    out = dry_run(PROPOSE, IMPROVE_ARGS, r, tmp_path)
    assert out["error"] is None
    assert out["result"]["recipes"] == [gen("e2-trade-mgmt", 1), MERGED_PREV]
    assert any(d.get("hypothesis") == "H-e1-i3-5m-1" for d in out["result"]["dropped"])
    assert any("c2-fvg-ob" in m and "H-e1-i3-5m-1" in m for m in out["logs"])


def test_propose_improve_skips_a_tf_without_champion(tmp_path):
    args = {**IMPROVE_ARGS, "champions": {**CH, "3m": None}}
    r = improve_responses()
    del r["loss-analyst 3m"]
    out = dry_run(PROPOSE, args, r, tmp_path)
    assert out["error"] is None
    assert "loss-analyst 3m" not in labels(out)
    assert any("3m" in m and "champion" in m for m in out["logs"])


def seed_responses(e):
    hid = lambda n: f"H-e{e}-i1-seed-{n}"
    plan = {"mode": "seed", "assignments": [
        {"hypothesis": {"id": hid(n), "change": f"family {n}"}, "domain_agent": a, "brief": f"brief {n}",
         "anchors": ["recipes/wick_4h.yaml", "recipes/sweep_1h.yaml", "recipes/pin_fvg_touch.yaml",
                     "recipes/pin_fvg_ce.yaml"]}
        for n, a in ((1, "s1-structure"), (2, "c2-fvg-ob"), (3, "e2-trade-mgmt"))]}
    r = {"orchestrator plan": plan}
    for n, a in ((1, "s1-structure"), (2, "c2-fvg-ob"), (3, "e2-trade-mgmt")):
        r[f"{a} {hid(n)}"] = {"agent": a, "recipes": [recipe_row(gen(a, 1, e, 1), hid(n))], "part_requests": []}
    return r


def test_propose_seed_epoch_1(tmp_path):
    args = {"epoch": 1, "iteration": 1, "mode": "seed", "champions": CH}
    out = dry_run(PROPOSE, args, seed_responses(1), tmp_path)
    assert out["error"] is None
    models_are_pinned(out)
    assert labels(out) == ["orchestrator plan", "s1-structure H-e1-i1-seed-1", "c2-fvg-ob H-e1-i1-seed-2",
                           "e2-trade-mgmt H-e1-i1-seed-3"]
    plan = call(out, "orchestrator plan")["schema"]["properties"]["assignments"]
    assert (plan["minItems"], plan["maxItems"]) == (3, 3)
    assert plan["items"]["properties"]["hypothesis"]["properties"]["id"]["pattern"] == "^H-e1-i1-seed-[0-9]+$"
    s1 = call(out, "s1-structure H-e1-i1-seed-1")["prompt"]
    assert "brief 1" in s1 and "recipes/pin_fvg_ce.yaml" in s1 and gen("s1-structure", 1, 1, 1) in s1
    res = out["result"]
    assert res["recipes"] == [gen(a, 1, 1, 1) for a in ("s1-structure", "c2-fvg-ob", "e2-trade-mgmt")]
    assert res["parts"] == [] and res["families"] is None
    assert [h["brief"] for h in res["hypotheses"]] == ["brief 1", "brief 2", "brief 3"]


def test_propose_seed_new_epoch_brainstorms_first(tmp_path):
    families = {"families": [{"name": f"family {n}", "domain_agent": a, "parts_needed": [], "expectation": "x"}
                             for n, a in ((1, "s3-regime"), (2, "c3-po3"), (3, "e2-trade-mgmt"))]}
    r = {**seed_responses(2), "orchestrator brainstorm": families}
    args = {"epoch": 2, "iteration": 1, "mode": "seed", "champions": CH, "notes": "kronos: BTCUSDT 15m ranging"}
    out = dry_run(PROPOSE, args, r, tmp_path)
    assert out["error"] is None
    assert labels(out)[:2] == ["orchestrator brainstorm", "orchestrator plan"]
    assert "kronos: BTCUSDT 15m ranging" in call(out, "orchestrator brainstorm")["prompt"]
    assert "family 2" in call(out, "orchestrator plan")["prompt"]
    assert out["result"]["families"] == families["families"]


def test_propose_skips_kronos_tracks_in_analyze_and_shows_them_to_the_plan(tmp_path):
    """Epoch-2 rules (3) and (5): args.champions may hold the <tf>-kronos tracks; their runs carry no search trades, so
    no loss-analyst reads one, while the orchestrator still sees every track (it may assign a Kronos hypothesis on any
    TF) and the domain agents are told which champion a Kronos challenger meets."""
    args = {**IMPROVE_ARGS, "champions": {**CH, **KCH, "3m-kronos": None}}
    out = dry_run(PROPOSE, args, improve_responses(), tmp_path)
    assert out["error"] is None
    assert labels(out, "loss-analyst") == ["loss-analyst 3m", "loss-analyst 5m", "loss-analyst 15m"]
    assert any("5m-kronos" in m and "loss-analyst" in m for m in out["logs"])
    plan = re.sub(r"\s+", " ", call(out, "orchestrator plan")["prompt"])
    assert f"- 5m-kronos: recipe {KCH['5m-kronos']['recipe']}" in plan and KCH["5m-kronos"]["run"] in plan
    assert "- 3m-kronos: no champion" in plan and "- 15m-kronos: no champion" in plan
    assert "filters.kronos" in plan and "any TF" in plan
    assert "filters.kronos" in call(out, "c2-fvg-ob H-e1-i3-5m-1")["prompt"]
    seed = dry_run(PROPOSE, {"epoch": 1, "iteration": 1, "mode": "seed", "champions": {**CH, **KCH}},
                   seed_responses(1), tmp_path)
    assert seed["error"] is None and KCH["5m-kronos"]["run"] in call(seed, "orchestrator plan")["prompt"]


def test_propose_tells_the_plan_and_domain_agents_how_kronos_promotion_works(tmp_path):
    """Fix round (Kronos track, findings 1 and 5): the Plan and the domain agents learn that a Kronos challenger meets
    its <tf>-kronos champion by the same rules as every other run (the gate code bootstraps on the run's gate-only
    sidecar in research/runs-kronos/private/, which no agent reads), so a Kronos champion can be replaced."""
    for args, responses, labels_ in (
            ({**IMPROVE_ARGS, "champions": {**CH, **KCH}}, improve_responses(),
             ("orchestrator plan", "c2-fvg-ob H-e1-i3-5m-1")),
            ({"epoch": 1, "iteration": 1, "mode": "seed", "champions": {**CH, **KCH}}, seed_responses(1),
             ("orchestrator plan", "s1-structure H-e1-i1-seed-1"))):
        out = dry_run(PROPOSE, args, responses, tmp_path)
        assert out["error"] is None
        for label in labels_:
            text = re.sub(r"\s+", " ", call(out, label)["prompt"])
            for needle in ("by the same rules as every other run", "can replace a Kronos champion",
                           "gate-only sidecar in research/runs-kronos/private/, which no agent reads"):
                assert needle in text, (label, needle)


@pytest.mark.parametrize("bad", [{"mode": "seed", "iteration": 3}, {"mode": "improve", "iteration": 1},
                                 {"mode": "tune"}, {"epoch": 0}, {"iteration": "3"}, {"champions": None},
                                 {"merged": "recipes/gen/x.yaml"}, {"champions": {**CH, "1h": None}},
                                 {"champions": {**CH, "5m_kronos": None}},
                                 {"champions": {**CH, "5m-kronos": {"recipe": "x.yaml"}}}])
def test_propose_rejects_bad_args(tmp_path, bad):
    out = dry_run(PROPOSE, {**IMPROVE_ARGS, **bad}, {}, tmp_path)
    assert out["error"] and out["calls"] == []


# ----------------------------------------------------------------------------------------------- judge: fixtures --

BATCH = "research/runs/batch-e1-i3-c2-fvg-ob-1-9.json"


def run_path(name, tf):
    return f"research/runs/{name}__{'b' * 12}__{tf}.json"


def gate_row(name, tf, promote):
    gate = None if promote is None else {"promote": promote, "reasons": ["search n 80 >= 30"]}
    return {"recipe": f"recipes/gen/{name}.yaml", "tf": tf, "path": run_path(name, tf), "hash": "b" * 12,
            "costs": "fills", "fill_rule": "through", "uses_kronos": False,
            "search": {"n": 80, "win_rate": 0.4, "net_avg_r": 0.1, "net_total_r": 8.0},
            "validation": {"n": 20, "net_avg_r": 0.05}, "gate": gate}


A, B, C = gate_row("e1-i3-c2-fvg-ob-1", "5m", True), gate_row("e1-i3-c2-fvg-ob-1", "15m", False), \
    gate_row("e1-i3-e2-trade-mgmt-1", "15m", True)


def comparison(tf, rows, merged_k=None):
    out_rows = [{"recipe": Path(r["recipe"]).stem, "run": r["path"], "diff": ["entry.price: ce -> touch"],
                 "search": r["search"], "validation": r["validation"],
                 "overlap": {"shared": 10, "challenger_only": 5, "reference_only": 3,
                             "net_r": {"shared": 1.0, "challenger_only": 0.5, "reference_only": -0.2}},
                 "gate": r["gate"] or {"promote": True, "reasons": ["no champion"]}} for r in rows]
    merged = None if merged_k is None else {"path": f"recipes/gen/e1-i3-comparator-{merged_k}.yaml",
                                            "base": "e1-i3-c2-fvg-ob-1", "adopted": ["tp.min_rr from x"]}
    return {"tf": tf, "reference": "wick_4h", "reference_is_champion": True, "rows": out_rows, "merged": merged}


def audit(row, verdict):
    return {"run": row["path"], "champion": CH[row["tf"]]["run"], "verdict": verdict,
            "checks": [{"criterion": "look-ahead", "result": "pass", "evidence": "pytest ok"}], "reason": "all pass"}


RATIONALE = "## Hypotheses\nh\n\n## Results\nr\n\n## Decision\nd\n\n## Next\nn\n"
JUDGE_ARGS = {"epoch": 1, "iteration": 3, "batch": BATCH, "champions": CH}


def judge_responses():
    return {"backtest-analyst gate": {"runs": [A, B, C], "failures": []},
            "comparator 5m": comparison("5m", [A], merged_k=2),
            "comparator 15m": comparison("15m", [B, C]),
            f"overfit-auditor {A['path']}": audit(A, "OK"),
            f"overfit-auditor {C['path']}": audit(C, "BLOCK"),
            "orchestrator rationale": {"rationale": RATIONALE}}


# -------------------------------------------------------------------------------------------------- judge: tests --

def test_judge_gate_then_compare_and_audit_in_parallel_then_rationale(tmp_path):
    out = dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path)
    assert out["error"] is None
    models_are_pinned(out)
    assert out["meta"]["name"] == "research-judge"
    assert [p["title"] for p in out["meta"]["phases"]] == ["Gate", "Compare", "Audit", "Rationale"]
    middle = ["comparator 5m", "comparator 15m", f"overfit-auditor {A['path']}", f"overfit-auditor {C['path']}"]
    assert labels(out) == ["backtest-analyst gate"] + middle + ["orchestrator rationale"]
    assert pos(out, "start", middle[0]) > pos(out, "end", "backtest-analyst gate")
    assert all_start_before_any_end(out, middle)                         # comparators and auditors concurrently
    assert pos(out, "start", "orchestrator rationale") > max(pos(out, "end", m) for m in middle)
    assert {c["label"]: c["phase"] for c in out["calls"]} == {
        "backtest-analyst gate": "Gate", "comparator 5m": "Compare", "comparator 15m": "Compare",
        middle[2]: "Audit", middle[3]: "Audit", "orchestrator rationale": "Rationale"}


def test_judge_result(tmp_path):
    res = dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path)["result"]
    assert res["verdicts"] == {A["path"]: "OK", C["path"]: "BLOCK"}       # only runs passing the numeric gate
    assert res["rationale"] == RATIONALE
    assert res["merged"] == ["recipes/gen/e1-i3-comparator-2.yaml"]
    assert res["unaudited"] == []
    assert res["runs"] == [A, B, C] and res["failures"] == []


def test_judge_tells_each_agent_its_inputs(tmp_path):
    out = dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path)
    g = call(out, "backtest-analyst gate")["prompt"]
    assert BATCH in g and ".venv/Scripts/python -m u2algo gate" in g and CH["5m"]["run"] in g
    c5 = call(out, "comparator 5m")
    assert A["path"] in c5["prompt"] and C["path"] not in c5["prompt"] and CH["5m"]["run"] in c5["prompt"]
    assert "H-e1-i3-merge-5m" in c5["prompt"] and "epoch-0" not in c5["prompt"]
    merged = c5["schema"]["properties"]["merged"]["properties"]["path"]["enum"]
    assert merged == ["recipes/gen/e1-i3-comparator-2.yaml"]                # k fixed per TF: 3m 1, 5m 2, 15m 3
    assert call(out, "comparator 15m")["schema"]["properties"]["merged"]["properties"]["path"]["enum"] == [
        "recipes/gen/e1-i3-comparator-3.yaml"]
    au = call(out, f"overfit-auditor {C['path']}")["prompt"]
    for needle in (C["path"], C["recipe"], CH["15m"]["run"], CH["15m"]["recipe"],
                   json.dumps(C["gate"], separators=(",", ":"))):
        assert needle in au, needle
    ra = call(out, "orchestrator rationale")["prompt"]
    assert "--auditor" in ra and "e1-i3" in ra and C["path"] in ra and "BLOCK" in ra


def test_judge_iteration_1_compares_with_the_ported_runs(tmp_path):
    r = judge_responses()
    for k in ("comparator 5m", "comparator 15m"):
        r[k]["merged"] = None
    out = dry_run(JUDGE, {**JUDGE_ARGS, "iteration": 1}, r, tmp_path)
    assert out["error"] is None
    assert "epoch-0" in call(out, "comparator 5m")["prompt"]


def test_judge_comparator_reference_is_the_tf_champion(tmp_path):
    """Review fix (Task 3, round 2): the prompt and the comparator's Role give the reference one meaning — the TF
    champion (the run the gate compares with); the epoch-0 ported runs are anchors in iteration 1, never the reference;
    only a TF without a champion falls back to the best epoch-0 ported run."""
    r = judge_responses()
    r["comparator 5m"]["merged"] = None
    out = dry_run(JUDGE, {**JUDGE_ARGS, "iteration": 1, "champions": {**CH, "15m": None}}, r, tmp_path)
    assert out["error"] is None
    c5 = re.sub(r"\s+", " ", call(out, "comparator 5m")["prompt"])
    assert f"The reference is the 5m champion: recipe {CH['5m']['recipe']}, run {CH['5m']['run']}" in c5
    assert "reference_is_champion true" in c5 and "per your Role" not in c5
    assert "anchors, never the reference" in c5 and "docs/reports/baseline-runs/" in c5
    c15 = re.sub(r"\s+", " ", call(out, "comparator 15m")["prompt"])
    assert "No 15m champion" in c15 and "reference_is_champion false" in c15 and "epoch-0" in c15
    c5_later = re.sub(r"\s+", " ", call(dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path),
                                        "comparator 5m")["prompt"])
    assert f"The reference is the 5m champion: recipe {CH['5m']['recipe']}" in c5_later and "anchors" not in c5_later


def test_judge_missing_auditor_leaves_the_run_unaudited(tmp_path):
    r = judge_responses()
    r[f"overfit-auditor {C['path']}"] = None
    out = dry_run(JUDGE, JUDGE_ARGS, r, tmp_path)
    assert out["error"] is None
    assert out["result"]["verdicts"] == {A["path"]: "OK"}
    assert out["result"]["unaudited"] == [C["path"]]
    assert any(C["path"] in m and "finish-iteration" in m for m in out["logs"])


def test_judge_audits_a_run_without_numeric_gate(tmp_path):
    no_gate = {**B, "gate": None}
    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [A, no_gate, C]
    r["comparator 15m"] = comparison("15m", [no_gate, C])
    r[f"overfit-auditor {B['path']}"] = audit(B, "WARN")
    out = dry_run(JUDGE, {**JUDGE_ARGS, "champions": {**CH, "15m": None}}, r, tmp_path)
    assert out["result"]["verdicts"] == {A["path"]: "OK", B["path"]: "WARN", C["path"]: "BLOCK"}
    assert "none" in call(out, f"overfit-auditor {B['path']}")["prompt"]


def test_judge_skips_tfs_absent_from_the_batch(tmp_path):
    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [A]
    del r["comparator 15m"], r[f"overfit-auditor {C['path']}"]
    out = dry_run(JUDGE, JUDGE_ARGS, r, tmp_path)
    assert labels(out, "comparator") == ["comparator 5m"]


@pytest.mark.parametrize("dead", ["backtest-analyst gate", "orchestrator rationale"])
def test_judge_fails_without_gate_table_or_rationale(tmp_path, dead):
    r = judge_responses()
    r[dead] = None
    out = dry_run(JUDGE, JUDGE_ARGS, r, tmp_path)
    assert out["error"] and out["result"] is None


def kronos_row(name, tf, promote):
    return {**gate_row(name, tf, promote), "path": f"research/runs-kronos/{name}__{'d' * 12}__{tf}.json",
            "hash": "d" * 12, "uses_kronos": True}


def test_judge_gates_and_audits_each_run_against_its_track_champion(tmp_path):
    """Epoch-2 rule (5): with <tf>-kronos tracks in args.champions, the Gate phase tells the backtest-analyst to gate a
    run whose uses_kronos is true against its TF's Kronos champion (none: no --champion), every auditor gets the champion
    of the run's track, and the comparators (trade overlap needs search trades) get the plain runs only."""
    k5, k15 = kronos_row("e1-i3-s3-regime-1", "5m", False), kronos_row("e1-i3-s3-regime-1", "15m", True)
    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [A, B, C, k5, k15]
    r[f"overfit-auditor {k15['path']}"] = audit(k15, "OK")
    args = {**JUDGE_ARGS, "champions": {**CH, **KCH, "15m-kronos": None}}
    out = dry_run(JUDGE, args, r, tmp_path)
    assert out["error"] is None
    g = re.sub(r"\s+", " ", call(out, "backtest-analyst gate")["prompt"])
    assert f"- 5m-kronos: recipe {KCH['5m-kronos']['recipe']}" in g and KCH["5m-kronos"]["run"] in g
    assert "- 15m-kronos: no champion" in g and "`uses_kronos`" in g and "<tf>-kronos" in g
    item = call(out, "backtest-analyst gate")["schema"]["properties"]["runs"]["items"]
    assert "uses_kronos" in item["required"]
    for tf in ("5m", "15m"):
        prompt = call(out, f"comparator {tf}")["prompt"]
        assert k5["path"] not in prompt and k15["path"] not in prompt
    assert any("Kronos" in m and k15["path"] in m and "comparator" in m for m in out["logs"])
    au = re.sub(r"\s+", " ", call(out, f"overfit-auditor {k15['path']}")["prompt"])
    assert "champion run of 15m-kronos: none (first champion of this track" in au
    assert CH["15m"]["run"] not in au and CH["15m"]["recipe"] not in au
    assert CH["15m"]["run"] in call(out, f"overfit-auditor {C['path']}")["prompt"]
    assert out["result"]["verdicts"] == {A["path"]: "OK", C["path"]: "BLOCK", k15["path"]: "OK"}
    ra = re.sub(r"\s+", " ", call(out, "orchestrator rationale")["prompt"])
    assert "its track has none" in ra and "- 5m-kronos: recipe" in ra

    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [A, kronos_row("e1-i3-s3-regime-1", "5m", True)]
    del r["comparator 15m"], r[f"overfit-auditor {C['path']}"]
    k = r["backtest-analyst gate"]["runs"][1]
    r[f"overfit-auditor {k['path']}"] = audit(k, "WARN")
    out = dry_run(JUDGE, {**JUDGE_ARGS, "champions": {**CH, **KCH}}, r, tmp_path)
    au = call(out, f"overfit-auditor {k['path']}")["prompt"]
    assert f"champion run of 5m-kronos: {KCH['5m-kronos']['run']}" in au and KCH["5m-kronos"]["recipe"] in au
    assert CH["5m"]["run"] not in au


def test_judge_routes_each_run_by_its_path_not_the_copied_uses_kronos(tmp_path):
    """Fix round (Kronos track, finding 2): `batch` writes Kronos runs to research/runs-kronos/, so the run path says
    whether a run is a Kronos run; the backtest-analyst's copied `uses_kronos` is only cross-checked. On a mismatch the
    run is routed as the path says (track champion, comparator or not), its gate output is dropped (it may have been
    run against the other track's champion) so the run is audited, and the mismatch is logged."""
    k = {**kronos_row("e1-i3-s3-regime-1", "5m", False), "uses_kronos": False}       # mis-copied Kronos run
    p = {**gate_row("e1-i3-s2-levels-1", "5m", False), "uses_kronos": True}          # mis-copied plain run
    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [A, k, p]
    del r["comparator 15m"], r[f"overfit-auditor {C['path']}"]
    r["comparator 5m"] = comparison("5m", [A, p], merged_k=2)
    r[f"overfit-auditor {k['path']}"] = audit(k, "OK")
    r[f"overfit-auditor {p['path']}"] = audit(p, "WARN")
    out = dry_run(JUDGE, {**JUDGE_ARGS, "champions": {**CH, **KCH}}, r, tmp_path)
    assert out["error"] is None
    c5 = call(out, "comparator 5m")["prompt"]
    assert p["path"] in c5 and k["path"] not in c5
    ak = re.sub(r"\s+", " ", call(out, f"overfit-auditor {k['path']}")["prompt"])
    assert f"champion run of 5m-kronos: {KCH['5m-kronos']['run']}" in ak and "none reported" in ak
    ap = re.sub(r"\s+", " ", call(out, f"overfit-auditor {p['path']}")["prompt"])
    assert f"champion run of 5m: {CH['5m']['run']}" in ap and KCH["5m-kronos"]["run"] not in ap
    for row, says in ((k, "true"), (p, "false")):
        assert any(row["path"] in m and f"the path says {says}" in m for m in out["logs"]), out["logs"]
    res = out["result"]
    assert [(x["path"], x["uses_kronos"], x["gate"]) for x in res["runs"]] == [
        (A["path"], False, A["gate"]), (k["path"], True, None), (p["path"], False, None)]
    assert res["verdicts"] == {A["path"]: "OK", k["path"]: "OK", p["path"]: "WARN"}
    assert not any("path says" in m for m in dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path)["logs"])


def test_judge_without_plain_runs_calls_no_comparator(tmp_path):
    r = judge_responses()
    r["backtest-analyst gate"]["runs"] = [kronos_row("e1-i3-s3-regime-1", "5m", False)]
    for k in ("comparator 5m", "comparator 15m", f"overfit-auditor {A['path']}", f"overfit-auditor {C['path']}"):
        del r[k]
    out = dry_run(JUDGE, {**JUDGE_ARGS, "champions": {**CH, **KCH}}, r, tmp_path)
    assert out["error"] is None and labels(out) == ["backtest-analyst gate", "orchestrator rationale"]


@pytest.mark.parametrize("bad", [{"epoch": 0}, {"iteration": None}, {"batch": 3}, {"batch": "runs.txt"},
                                 {"champions": []}, {"champions": {**CH, "1h": None}},
                                 {"champions": {**CH, "15m-kronos": {"recipe": "x.yaml", "run": "x.json"}}}])
def test_judge_rejects_bad_args(tmp_path, bad):
    out = dry_run(JUDGE, {**JUDGE_ARGS, **bad}, {}, tmp_path)
    assert out["error"] and out["calls"] == []


# --------------------------------------------------------------------------------- schemas follow agent contracts --

def _contract(agent_type):
    body = (AGENTS / f"{agent_type}.md").read_text(encoding="utf-8")
    m = re.search(r"^## Output contract\s*$(.*?)(?=^## |\Z)", body, flags=re.M | re.S)
    assert m, agent_type
    return m.group(1)


def _fields(schema):
    for key, sub in (schema.get("properties") or {}).items():
        yield key
        yield from _fields(sub)
    if schema.get("items"):
        yield from _fields(schema["items"])


def test_every_schema_field_is_in_the_agents_output_contract(tmp_path):
    runs = [dry_run(PROPOSE, IMPROVE_ARGS, improve_responses(), tmp_path),
            dry_run(PROPOSE, {"epoch": 2, "iteration": 1, "mode": "seed", "champions": CH},
                    {**seed_responses(2), "orchestrator brainstorm": {"families": [
                        {"name": "f", "domain_agent": "s3-regime", "parts_needed": [], "expectation": "x"}] * 3}},
                    tmp_path),
            dry_run(JUDGE, JUDGE_ARGS, judge_responses(), tmp_path)]
    seen = set()
    for out in runs:
        for c in out["calls"]:
            contract = _contract(c["agentType"])
            seen.add(c["agentType"])
            for field in _fields(c["schema"]):
                assert f'"{field}"' in contract, f"{c['label']}: schema field {field!r} not in its Output contract"
    assert seen == {"loss-analyst", "orchestrator", "c2-fvg-ob", "e2-trade-mgmt", "s1-structure", "part-engineer",
                    "backtest-analyst", "comparator", "overfit-auditor"}
