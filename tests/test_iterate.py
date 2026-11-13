import json
import os
import subprocess
import sys
from pathlib import Path
import pandas as pd
import pytest
import yaml
import u2algo.__main__ as M
from u2algo.data import klines as K
from u2algo.engine import worker
from u2algo.engine.core import RunConfig, run_symbol
from u2algo.engine.metrics import run_result
from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research import gate, ledger
from u2algo.research.splits import KRONOS_SPLITS, SPLITS, recipe_uses_kronos
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RUNS = Path("research/runs")
T0, DAY = 1_699_833_600_000, 86_400_000                  # fixture search trades: one a day from a Monday
RUNS_KRONOS = Path("research/runs-kronos")
HOLDOUT_START = SPLITS["holdout"][0]                    # 2026-05-01 00:00 UTC
KRONOS = {"tf": "1h", "lookback": 64, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}


def _cli(*args, cwd):
    return subprocess.run([sys.executable, "-m", "u2algo", *map(str, args)], cwd=cwd,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def _recipe(root, name, base="wick_4h", min_rr=None, kronos=False):
    raw = yaml.safe_load((ROOT / "recipes" / f"{base}.yaml").read_text(encoding="utf-8"))
    raw["name"] = name
    raw["meta"] = {"hypothesis": f"H-e1-i1-15m-{name}", "base": base, "agent": "e2-trade-mgmt"}
    if min_rr is not None:
        raw["tp"]["min_rr"] = min_rr
    if kronos:
        raw["filters"]["kronos"] = dict(KRONOS)
    path = root / "recipes" / "gen" / f"{name}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def _fake_run(root, recipe_path, tf, search_net, n, val_net, val_n=20, sidecar=True):
    """A run JSON as ``batch`` writes it: a Kronos recipe's run lies in research/runs-kronos/ with no search trades, and
    (unless ``sidecar`` is False) its search net R in the gate-only sidecar research/runs-kronos/private/."""
    rec = load_recipe(recipe_path)
    h = recipe_hash(rec)
    kronos = recipe_uses_kronos(rec)
    nets = [search_net + (0.01 if k % 2 else -0.01) for k in range(n)]
    if n % 2:                                                    # pairs cancel: mean == search_net (gate checks it)
        nets[-1] = search_net
    run = {"recipe": rec.name, "hash": h, "entry_tf": tf, "costs": "fills", "fill_rule": "through",
           "uses_kronos": kronos,
           "splits": {"search": {"n": n, "wins": n // 2, "win_rate": 0.5, "total_r": 0.0, "avg_r": search_net,
                                 "net_avg_r": search_net, "net_total_r": search_net * n},
                      "validation": {"n": val_n, "wins": 1, "win_rate": 0.1, "total_r": 0.0, "avg_r": val_net,
                                     "net_avg_r": val_net, "net_total_r": val_net * val_n}},
           "search_trades": [] if kronos else [{"net_r": x, "open_t": T0 + k * DAY} for k, x in enumerate(nets)],
           "per_symbol": {}, "funnel": {}}
    rel = (RUNS_KRONOS if kronos else RUNS) / f"{rec.name}__{h}__{tf}.json"
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(json.dumps(run), encoding="utf-8")
    if kronos and sidecar:
        _write(root / gate.sidecar_path(rel), {"run": rel.as_posix(), "hash": h, "entry_tf": tf, "search_net_r": nets})
    return {"recipe": recipe_path.relative_to(root).as_posix(), "name": rec.name, "hash": h, "tf": tf,
            "run": rel.as_posix()}


@pytest.fixture
def lab(tmp_path):
    """A temp repo root: state e1-i0, a 15m champion (net +0.10), challengers a (+0.30: passes) and b (+0.05: fails)."""
    (tmp_path / "research").mkdir()
    (tmp_path / "research" / "state.json").write_text(json.dumps({"epoch": 1, "iteration": 0}), encoding="utf-8")
    champ = _fake_run(tmp_path, _recipe(tmp_path, "champ", min_rr=1.6), "15m", 0.10, 40, 0.1)
    champions = {"3m": None, "5m": {"recipe": "recipes/wick_4h.yaml", "hash": "2f7ff8bf04e4",
                                    "run": "docs/reports/baseline-runs/wick_4h__2f7ff8bf04e4__5m.json"},
                 "15m": {"recipe": champ["recipe"], "hash": champ["hash"], "run": champ["run"]}}
    (tmp_path / "research" / "champions.json").write_text(json.dumps(champions, indent=1), encoding="utf-8")
    a = _fake_run(tmp_path, _recipe(tmp_path, "e1-i1-e2-trade-mgmt-1", min_rr=2.0), "15m", 0.30, 40, 0.2)
    b = _fake_run(tmp_path, _recipe(tmp_path, "e1-i1-e2-trade-mgmt-2", min_rr=2.5), "15m", 0.05, 40, 0.0)
    _write(tmp_path / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [a, b], "failures": []})
    _write(tmp_path / "VERDICTS.json", {a["run"]: "OK"})
    (tmp_path / "RATIONALE.md").write_text("## Hypotheses\nH-e1-i1-15m-1: later targets.\n", encoding="utf-8")
    return {"root": tmp_path, "a": a, "b": b, "champ": champ, "champions": champions}


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


def _finish(lab, epoch=1, iteration=1):
    return _cli("finish-iteration", "--epoch", epoch, "--iteration", iteration, "--batch",
                RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", "--verdicts", "VERDICTS.json",
                "--rationale", "RATIONALE.md", cwd=lab["root"])


def _read(root, rel):
    return json.loads((root / rel).read_text(encoding="utf-8"))


def _snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_finish_iteration_promotes_and_records_everything(lab):
    root, a, b = lab["root"], lab["a"], lab["b"]
    p = _finish(lab)
    assert p.returncode == 0, p.stdout + p.stderr
    champs = _read(root, "research/champions.json")
    assert champs["15m"] == {"recipe": a["recipe"], "hash": a["hash"], "run": a["run"]}
    assert champs["3m"] is None and champs["5m"] == lab["champions"]["5m"]
    recs = ledger.read(root / "research/ledger/iterations.jsonl")
    assert len(recs) == 2
    ra, rb = recs
    assert (ra["epoch"], ra["iteration"], ra["recipe"], ra["hash"], ra["entry_tf"]) == (1, 1, a["name"], a["hash"], "15m")
    assert (ra["gate"]["promote"], ra["selected"], ra["auditor"], ra["champion"]) == (True, True, "OK", "champ")
    assert (rb["gate"]["promote"], rb["selected"], rb["auditor"]) == (False, False, None)
    assert any("margin" in r for r in rb["gate"]["reasons"])
    assert ra["run"] == a["run"] and ra["recipe_path"] == a["recipe"] and ra["costs"] == "fills"
    assert ra["meta"] == {"hypothesis": f"H-e1-i1-15m-{a['name']}", "base": "wick_4h", "agent": "e2-trade-mgmt"}
    assert ra["splits"] == _read(root, a["run"])["splits"]
    assert ra["rationale"] == "docs/reports/research/e1-i1.md"
    report = (root / "docs/reports/research/e1-i1.md").read_text(encoding="utf-8")
    assert a["name"] in report and b["name"] in report and "later targets" in report
    assert "+0.3000" in report and "+0.2000" in report and "OK" in report
    assert "| Recipe | Track | Search n |" in report                       # the cells hold tracks (15m, 15m-kronos)
    assert _read(root, "research/state.json") == {"epoch": 1, "iteration": 1}
    assert a["name"] in p.stdout and "15m" in p.stdout                    # the champion table


def test_wrong_iteration_is_refused_and_nothing_is_written(lab):
    root = lab["root"]
    before = _snapshot(root)
    for epoch, iteration in ((1, 2), (1, 0), (2, 1)):
        p = _finish(lab, epoch, iteration)
        assert p.returncode == 2 and "Traceback" not in p.stderr and "state" in p.stderr, p.stderr
    assert _snapshot(root) == before
    assert _finish(lab).returncode == 0
    p = _finish(lab)                                                       # the same iteration twice
    assert p.returncode == 2 and len(ledger.read(root / "research/ledger/iterations.jsonl")) == 2


def test_a_run_that_passes_the_gate_needs_an_auditor_verdict(lab):
    root = lab["root"]
    _write(root / "VERDICTS.json", {})
    before = _snapshot(root)
    p = _finish(lab)
    assert p.returncode == 2 and lab["a"]["run"] in p.stderr and "verdict" in p.stderr
    assert _snapshot(root) == before


@pytest.mark.parametrize("verdicts, word", [({"research/runs/nope.json": "OK"}, "nope.json"),
                                            ({"A": "MAYBE"}, "MAYBE")])
def test_unknown_runs_or_verdicts_are_refused(lab, verdicts, word):
    root = lab["root"]
    verdicts = {(lab["a"]["run"] if k == "A" else k): v for k, v in verdicts.items()}
    _write(root / "VERDICTS.json", verdicts)
    before = _snapshot(root)
    p = _finish(lab)
    assert p.returncode == 2 and word in p.stderr
    assert _snapshot(root) == before


def test_highest_search_net_wins_and_block_stops_a_run(lab):
    root, a = lab["root"], lab["a"]
    c = _fake_run(root, _recipe(root, "e1-i1-s2-levels-1", min_rr=3.0), "15m", 0.40, 40, 0.3)
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [a, c], "failures": []})
    _write(root / "VERDICTS.json", {a["run"]: "OK", c["run"]: "BLOCK"})
    assert _finish(lab).returncode == 0
    assert _read(root, "research/champions.json")["15m"]["run"] == a["run"]
    rc = ledger.read(root / "research/ledger/iterations.jsonl")[1]
    assert (rc["auditor"], rc["gate"]["promote"]) == ("BLOCK", False)

    _write(root / "research/state.json", {"epoch": 1, "iteration": 0})   # replay with both OK: c has the higher net
    (root / "research/ledger/iterations.jsonl").unlink()
    _write(root / "research/champions.json", lab["champions"])
    _write(root / "VERDICTS.json", {a["run"]: "WARN", c["run"]: "OK"})
    assert _finish(lab).returncode == 0
    assert _read(root, "research/champions.json")["15m"]["run"] == c["run"]
    sel = [(r["recipe"], r["gate"]["promote"], r["selected"]) for r in ledger.read(root / "research/ledger/iterations.jsonl")]
    assert sel == [(a["name"], True, False), (c["name"], True, True)]


def test_without_a_champion_the_best_run_with_30_trades_is_crowned(lab):
    root = lab["root"]
    x = _fake_run(root, _recipe(root, "e1-i1-c1-patterns-1", min_rr=1.7), "3m", -0.20, 31, -0.1)
    y = _fake_run(root, _recipe(root, "e1-i1-c1-patterns-2", min_rr=1.8), "3m", 0.50, 29, 0.4)   # too few trades
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [x, y], "failures": []})
    _write(root / "VERDICTS.json", {x["run"]: "OK"})
    assert _finish(lab).returncode == 0
    assert _read(root, "research/champions.json")["3m"] == {"recipe": x["recipe"], "hash": x["hash"], "run": x["run"]}


def test_a_recipe_edited_after_its_run_is_refused(lab):
    root, a = lab["root"], lab["a"]
    _recipe(root, a["name"], min_rr=2.2)                                    # logic changed since the batch ran
    p = _finish(lab)
    assert p.returncode == 2 and "hash" in p.stderr


def test_the_first_kronos_run_with_30_search_trades_crowns_its_tf_kronos_track(lab):
    """Epoch-2 rule (1): a Kronos run (KRONOS_SPLITS windows) is never gated against the plain TF champion; without a
    ``<tf>-kronos`` champion the first one with search n >= 30 becomes it, and the plain track is untouched."""
    root, a = lab["root"], lab["a"]
    k1 = _fake_run(root, _recipe(root, "e1-i1-s3-regime-1", min_rr=2.0, kronos=True), "15m", -0.40, 31, -0.3)
    k2 = _fake_run(root, _recipe(root, "e1-i1-s3-regime-2", min_rr=2.5, kronos=True), "15m", 0.90, 29, 0.9)
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [a, k1, k2], "failures": []})
    _write(root / "VERDICTS.json", {a["run"]: "OK", k1["run"]: "OK"})
    p = _finish(lab)
    assert p.returncode == 0, p.stdout + p.stderr
    champs = _read(root, "research/champions.json")
    assert k1["run"].startswith("research/runs-kronos/")
    assert champs["15m-kronos"] == {"recipe": k1["recipe"], "hash": k1["hash"], "run": k1["run"]}
    assert champs["15m"] == {"recipe": a["recipe"], "hash": a["hash"], "run": a["run"]}   # plain track as before
    assert set(champs) == {"3m", "5m", "15m", "15m-kronos"}                 # no empty Kronos keys appear
    recs = {r["recipe"]: r for r in ledger.read(root / "research/ledger/iterations.jsonl")}
    rk1, rk2, ra = recs[k1["name"]], recs[k2["name"]], recs[a["name"]]
    assert (rk1["champion"], rk1["selected"], rk1["gate"]["promote"], rk1["uses_kronos"]) == (None, True, True, True)
    assert (rk2["selected"], rk2["gate"]["promote"]) == (False, False)
    assert any("search n 29 < 30" in x for x in rk2["gate"]["reasons"])
    assert (ra["champion"], ra["uses_kronos"], ra["entry_tf"]) == ("champ", False, "15m")
    assert rk1["entry_tf"] == "15m"
    report = (root / "docs/reports/research/e1-i1.md").read_text(encoding="utf-8")
    assert f"| {k1['name']} | 15m-kronos |" in report and f"| {a['name']} | 15m |" in report
    assert f"| 15m-kronos | {k1['name']} |" in report                        # the champion table
    assert "15m-kronos" in p.stdout and k1["name"] in p.stdout


def _kronos_champion(lab, sidecar=True):
    """Hold a 15m-kronos champion ``kchamp`` (search net +0.10, validation +0.1) besides the lab's plain champions."""
    root = lab["root"]
    kc = _fake_run(root, _recipe(root, "kchamp", min_rr=1.7, kronos=True), "15m", 0.10, 40, 0.1, sidecar=sidecar)
    champions = {**lab["champions"], "15m-kronos": {"recipe": kc["recipe"], "hash": kc["hash"], "run": kc["run"]}}
    _write(root / "research/champions.json", champions)
    return kc, champions


def test_a_kronos_challenger_meets_its_tf_kronos_champion_and_a_plain_one_the_plain_champion(lab):
    """Epoch-2 rule (1) with both tracks held: each run is gated against its own track's champion. Fix round (finding
    1): the Kronos pair's bootstrap reads the gate sidecars, so a Kronos challenger that clears the gate is no longer
    stopped by an undefined bound; like any other passing run it needs an overfit-auditor verdict."""
    root, b = lab["root"], lab["b"]
    _kronos_champion(lab)
    k = _fake_run(root, _recipe(root, "e1-i1-s3-regime-1", min_rr=2.0, kronos=True), "15m", 0.40, 40, 0.3)
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [b, k], "failures": []})
    _write(root / "VERDICTS.json", {})
    before = _snapshot(root)
    p = _finish(lab)
    assert p.returncode == 2 and k["run"] in p.stderr and "no overfit-auditor verdict" in p.stderr, p.stderr
    assert b["run"] not in p.stderr and _snapshot(root) == before


def test_a_kronos_challenger_replaces_the_kronos_champion_by_the_same_rules(lab):
    """Fix round (Kronos track, finding 1): Kronos vs Kronos promotion. Neither run JSON carries search trades; the
    gate bootstraps on their sidecars, so a Kronos challenger that clears every criterion becomes the new 15m-kronos
    champion (`finish-iteration` and the `gate` CLI agree), while one that misses the +0.05 margin stays out."""
    root, b = lab["root"], lab["b"]
    kc, champions = _kronos_champion(lab)
    k = _fake_run(root, _recipe(root, "e1-i1-s3-regime-1", min_rr=2.0, kronos=True), "15m", 0.40, 40, 0.3)
    w = _fake_run(root, _recipe(root, "e1-i1-s3-regime-2", min_rr=2.5, kronos=True), "15m", 0.12, 40, 0.3)
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [b, k, w], "failures": []})
    _write(root / "VERDICTS.json", {k["run"]: "OK"})
    g = _cli("gate", "--challenger", k["run"], "--champion", kc["run"], cwd=root)
    assert g.returncode == 0, g.stderr
    cli = json.loads(g.stdout)
    assert cli["promote"] is True
    p = _finish(lab)
    assert p.returncode == 0, p.stdout + p.stderr
    champs = _read(root, "research/champions.json")
    assert champs["15m-kronos"] == {"recipe": k["recipe"], "hash": k["hash"], "run": k["run"]}
    assert champs["15m"] == champions["15m"]                               # b misses its margin; plain track kept
    rb, rk, rw = ledger.read(root / "research/ledger/iterations.jsonl")
    assert (rk["champion"], rk["auditor"], rk["gate"]["promote"], rk["selected"]) == ("kchamp", "OK", True, True)
    assert rk["gate"]["reasons"] == cli["reasons"]
    boot = [x for x in rk["gate"]["reasons"] if x.startswith("bootstrap")]
    assert len(boot) == 1 and boot[0].endswith("> 0") and "n/a" not in boot[0]
    for who, run in (("challenger", k), ("champion", kc)):
        side = gate.sidecar_path(run["run"]).as_posix()
        assert side.startswith("research/runs-kronos/private/")
        assert f"{who} search net R from its gate sidecar {side}" in rk["gate"]["reasons"]
    assert (rw["champion"], rw["gate"]["promote"], rw["selected"]) == ("kchamp", False, False)
    assert any("margin" in x for x in rw["gate"]["reasons"]) and rb["champion"] == "champ"
    report = (root / "docs/reports/research/e1-i1.md").read_text(encoding="utf-8")
    assert f"| 15m-kronos | {k['name']} | {k['hash']} | {k['run']} | new |" in report


def test_a_kronos_run_without_its_gate_sidecar_is_not_promoted(lab):
    """Fix round (Kronos track, finding 1): a Kronos run whose gate sidecar is missing is a gate refusal with a clear
    reason — the challenger's own, or its track champion's (which then blocks the track until the controller restores
    it) — and a first Kronos run without one is not crowned."""
    root = lab["root"]
    kc, champions = _kronos_champion(lab, sidecar=False)
    k = _fake_run(root, _recipe(root, "e1-i1-s3-regime-1", min_rr=2.0, kronos=True), "15m", 0.40, 40, 0.3)
    f = _fake_run(root, _recipe(root, "e1-i1-s3-regime-3", min_rr=3.0, kronos=True), "5m", 0.40, 40, 0.3,
                  sidecar=False)
    _write(root / RUNS / "batch-e1-i1-e2-trade-mgmt-1-2.json", {"runs": [k, f], "failures": []})
    _write(root / "VERDICTS.json", {})
    p = _finish(lab)
    assert p.returncode == 0, p.stdout + p.stderr
    rk, rf = ledger.read(root / "research/ledger/iterations.jsonl")
    want = f"champion: Kronos run without its gate sidecar {gate.sidecar_path(kc['run']).as_posix()}"
    assert rk["gate"]["promote"] is False and any(x.startswith(want) for x in rk["gate"]["reasons"]), rk["gate"]
    want = f"challenger: Kronos run without its gate sidecar {gate.sidecar_path(f['run']).as_posix()}"
    assert rf["gate"]["promote"] is False and any(x.startswith(want) for x in rf["gate"]["reasons"]), rf["gate"]
    assert rf["champion"] is None and _read(root, "research/champions.json") == champions   # no 5m-kronos key


def test_new_epoch_resets_the_iteration(lab):
    root = lab["root"]
    assert _finish(lab).returncode == 0
    p = _cli("new-epoch", cwd=root)
    assert p.returncode == 0, p.stderr
    assert _read(root, "research/state.json") == {"epoch": 2, "iteration": 0}
    assert _finish(lab, 2, 2).returncode == 2
    _write(root / "VERDICTS.json", {})                    # a is now the champion: nothing passes against itself
    assert _finish(lab, 2, 1).returncode == 0
    assert _read(root, "research/state.json") == {"epoch": 2, "iteration": 1}


def test_committed_state_is_a_valid_state():
    """research/state.json is versioned and advances with every committed iteration: pin its shape, not its value."""
    st = json.loads((ROOT / "research" / "state.json").read_text(encoding="utf-8"))
    assert set(st) == {"epoch", "iteration"} and all(type(v) is int for v in st.values()), st
    assert st["epoch"] >= 1 and st["iteration"] >= 0, st


# ---- batch -----------------------------------------------------------------------------------------------------------

SYMS = ("SOLUSDT", "XRPUSDT")
MAR1, JUL1 = 1772323200000, 1782864000000            # 2026-03-01, 2026-07-01 (fixture 15m span)


def _write_month_cache(root, syms=SYMS):
    for sym in syms:
        for iv in ("15m", "1h", "1d"):
            df = pd.read_parquet(DATA / f"{sym}_{iv}.parquet").assign(volume=0.0)
            for key in K.month_keys(int(df.index[0]), int(df.index[-1]) + 1):
                lo, hi = K._month_bounds(key)
                path = root / sym / iv / f"{key}.parquet"
                path.parent.mkdir(parents=True, exist_ok=True)
                df[(df.index >= lo) & (df.index < hi)].to_parquet(path)


@pytest.fixture
def batch_env(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    _write_month_cache(cache)
    monkeypatch.setenv("U2ALGO_CACHE", str(cache))
    monkeypatch.delenv("U2ALGO_FEATURES", raising=False)          # batch must default to data/features
    monkeypatch.setattr(M, "SYMBOLS", SYMS)
    monkeypatch.setattr(M, "DEFAULT_START", "2026-03-01")
    monkeypatch.setattr(M, "DEFAULT_END", "2026-07-01")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_batch_runs_every_recipe_and_tf_through_the_backtest_entry_point(batch_env, capsys):
    root = batch_env
    base = ROOT / "recipes" / "sweep_1h.yaml"
    raw = yaml.safe_load(base.read_text(encoding="utf-8"))
    raw.update(name="e1-i1-s1-structure-1", meta={"hypothesis": "H-x", "base": "sweep_1h", "agent": "s1-structure"})
    gen = root / "recipes" / "gen" / "e1-i1-s1-structure-1.yaml"
    gen.parent.mkdir(parents=True)
    gen.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    rc = M.main(["batch", "--recipes", f"{base},{gen}", "--tfs", "15m", "--out-dir", "research/runs"])
    out = capsys.readouterr().out
    assert rc == 0, out
    rec = load_recipe(base)
    h = recipe_hash(rec)
    results = {s: run_symbol(rec, RunConfig("15m"), worker.load_data(rec, "15m", s, MAR1, JUL1, root / "cache"), s)
               for s in SYMS}
    want = json.loads(json.dumps(ledger.json_safe(run_result(rec, RunConfig("15m"), results))))
    batch = json.loads((root / "research/runs/batch-sweep_1h-2.json").read_text(encoding="utf-8"))
    assert [(r["recipe"], r["name"], r["hash"], r["tf"]) for r in batch["runs"]] == [
        (base.as_posix(), "sweep_1h", h, "15m"), (gen.as_posix(), "e1-i1-s1-structure-1", h, "15m")]
    assert (batch["costs"], batch["fill_rule"], batch["failures"]) == ("fills", "through", [])
    for entry in batch["runs"]:
        assert entry["run"] == f"research/runs/{entry['name']}__{h}__15m.json"
        got = json.loads((root / entry["run"]).read_text(encoding="utf-8"))
        assert got == {**want, "recipe": entry["name"]}
    lines = [ln for ln in out.splitlines() if ln.startswith(("sweep_1h ", "e1-i1-s1-structure-1 "))]
    assert len(lines) == 2 and all("search n" in ln and "validation n" in ln for ln in lines)
    assert list((root / "data" / "features").glob("SOLUSDT_15m_*.pkl"))      # default feature cache


def test_batch_refuses_invalid_recipes_before_running_anything(batch_env, capsys):
    root = batch_env
    bad = root / "bad.yaml"
    bad.write_text("name: bad\nfoo: 1\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        M.main(["batch", "--recipes", f"{ROOT / 'recipes' / 'sweep_1h.yaml'},{bad}", "--tfs", "15m"])
    assert e.value.code == 2 and "bad.yaml" in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:
        M.main(["batch", "--recipes", str(ROOT / "recipes" / "sweep_1h.yaml"), "--tfs", "15m,1h"])
    assert e.value.code == 2
    assert not (root / "research").exists()


def _kronos_recipe(root):
    """``sweep_1h`` with a Kronos filter, as a generated recipe under ``root``."""
    raw = yaml.safe_load((ROOT / "recipes" / "sweep_1h.yaml").read_text(encoding="utf-8"))
    raw.update(name="e1-i1-s1-structure-1", meta={"hypothesis": "H-x", "base": "sweep_1h", "agent": "s1-structure"})
    raw["filters"]["kronos"] = {"tf": "1h", "lookback": 64, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1,
                                "seed": 7}
    gen = root / "recipes" / "gen" / "e1-i1-s1-structure-1.yaml"
    gen.parent.mkdir(parents=True)
    gen.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return gen


class _Fake:
    """Forecaster stub (as in tests/test_kronos_filter.py): last close x ``factor``; records every context."""

    def __init__(self, factor: float):
        self.factor, self.contexts = factor, []

    def predict_close(self, symbol, tf, ctx_df, pred_len, sample_count, seed):
        self.contexts.append(ctx_df)
        return float(ctx_df["close"].iloc[-1]) * self.factor


def _in_process(cache, fake, seen):
    """Stand-in for ``M._run_symbols``: each symbol's bars in the window the CLI asked for, run in this process with
    the fake forecaster (a worker subprocess would load the real Kronos model)."""
    def run(recipe_path, tf, symbols, fill_rule, start, end):
        seen.append((Path(recipe_path).name, tf, start, end))
        rec = load_recipe(Path(recipe_path))
        return {s: run_symbol(rec, RunConfig(tf, fill_rule=fill_rule),
                              worker.load_data(rec, tf, s, start, end, cache), s, forecaster=fake) for s in symbols}, []
    return run


def _last_close(fake):
    """Close time of the latest bar any forecast context held."""
    return max(int(c.index[-1]) for c in fake.contexts) + TF_MS["1h"]


def test_batch_runs_kronos_recipes_to_the_holdout_start_into_runs_kronos(batch_env, monkeypatch, capsys):
    """Epoch-2 rules (2) and (3): a Kronos recipe runs in the batch (no hold) on bars up to the holdout start only, so no
    forecast reads a holdout bar; its run JSON goes to research/runs-kronos/ without per-trade or per-symbol facts;
    the other recipe keeps the default window and research/runs/."""
    root = batch_env
    base, gen = ROOT / "recipes" / "sweep_1h.yaml", _kronos_recipe(root)
    fake, seen = _Fake(0.99), []                   # the fixture's 1d bias is bearish before the holdout
    monkeypatch.setattr(M, "_run_symbols", _in_process(root / "cache", fake, seen))
    rc = M.main(["batch", "--recipes", f"{base},{gen}", "--tfs", "15m"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert seen == [("sweep_1h.yaml", "15m", MAR1, JUL1), ("e1-i1-s1-structure-1.yaml", "15m", MAR1, HOLDOUT_START)]
    assert fake.contexts and _last_close(fake) <= HOLDOUT_START
    batch = json.loads((root / "research/runs/batch-sweep_1h-2.json").read_text(encoding="utf-8"))
    plain, kr = batch["runs"]
    h = recipe_hash(load_recipe(gen))
    assert plain["run"] == f"research/runs/sweep_1h__{recipe_hash(load_recipe(base))}__15m.json"
    assert kr["run"] == f"research/runs-kronos/e1-i1-s1-structure-1__{h}__15m.json"
    assert (plain["end"], kr["end"]) == ("2026-07-01", "2026-05-01")
    run = json.loads((root / kr["run"]).read_text(encoding="utf-8"))
    assert run["uses_kronos"] is True and set(run["splits"]) == {"search", "validation"}
    assert run["splits"]["validation"]["n"] > 0
    assert run["search_trades"] == [] and run["per_symbol"] == {}
    assert run["funnel"]["ARMED"] > 0
    assert not list((root / "research/runs").glob("e1-i1-s1-structure-1__*.json"))
    side = root / "research/runs-kronos/private" / f"e1-i1-s1-structure-1__{h}__15m.gate.json"   # fix round, finding 1
    assert json.loads(side.read_text(encoding="utf-8")) == {"run": kr["run"], "hash": h, "entry_tf": "15m",
                                                            "search_net_r": []}   # fixture bars start after the split
    assert not (root / "research/runs/private").exists()                     # a plain run needs no sidecar

    seen.clear()
    rc = M.main(["batch", "--recipes", str(gen), "--tfs", "15m", "--kronos-out-dir", "elsewhere"])
    assert rc == 0 and seen[0][3] == HOLDOUT_START
    batch = json.loads((root / "research/runs/batch-e1-i1-s1-structure-1-1.json").read_text(encoding="utf-8"))
    assert batch["runs"][0]["run"] == f"elsewhere/e1-i1-s1-structure-1__{h}__15m.json"
    assert (root / f"elsewhere/private/e1-i1-s1-structure-1__{h}__15m.gate.json").is_file()


def test_the_kronos_gate_sidecar_holds_the_search_trades_net_r(batch_env, monkeypatch, capsys):
    """Fix round (Kronos track, finding 1): with the Kronos search split moved onto the fixture's bars, the batch writes
    the gate-only sidecar research/runs-kronos/private/<run stem>.gate.json: one float per search trade (the run's
    search n, averaging its search net avg R), no symbol, no timestamp; the run JSON stays masked, and the gate reads
    the sidecar back."""
    root = batch_env
    gen = _kronos_recipe(root)
    monkeypatch.setitem(KRONOS_SPLITS, "search", (MAR1, HOLDOUT_START))
    monkeypatch.setitem(KRONOS_SPLITS, "validation", (HOLDOUT_START, HOLDOUT_START))
    monkeypatch.setattr(M, "_run_symbols", _in_process(root / "cache", _Fake(0.99), []))
    assert M.main(["batch", "--recipes", str(gen), "--tfs", "15m"]) == 0, capsys.readouterr().out
    batch = json.loads((root / "research/runs/batch-e1-i1-s1-structure-1-1.json").read_text(encoding="utf-8"))
    entry = batch["runs"][0]
    run = json.loads((root / entry["run"]).read_text(encoding="utf-8"))
    side_path = gate.sidecar_path(entry["run"])
    assert side_path.as_posix() == f"research/runs-kronos/private/e1-i1-s1-structure-1__{entry['hash']}__15m.gate.json"
    side = json.loads((root / side_path).read_text(encoding="utf-8"))
    assert list(side) == ["run", "hash", "entry_tf", "search_net_r"]
    assert (side["run"], side["hash"], side["entry_tf"]) == (entry["run"], entry["hash"], "15m")
    nets, s = side["search_net_r"], run["splits"]["search"]
    assert run["search_trades"] == [] and len(nets) == s["n"] > 0 and all(type(x) is float for x in nets)
    assert sum(nets) / len(nets) == pytest.approx(s["net_avg_r"])
    assert gate.sidecar_nets(run, entry["run"]) == nets


def test_backtest_kronos_runs_default_to_runs_kronos_and_only_an_opening_reads_the_holdout(batch_env, monkeypatch,
                                                                                            capsys):
    """Epoch-2 rules (2)-(4): `backtest` runs a Kronos recipe (no hold) into research/runs-kronos/; a masked run ends
    its bars at the holdout start (an earlier --end stays), a holdout opening runs the full window."""
    root = batch_env
    gen = _kronos_recipe(root)
    h = recipe_hash(load_recipe(gen))
    seen = []
    base = ["backtest", "--recipe", str(gen), "--tf", "15m", "--symbols", "SOLUSDT", "--start", "2026-03-01",
            "--end", "2026-07-01"]

    masked = _Fake(1.01)
    monkeypatch.setattr(M, "_run_symbols", _in_process(root / "cache", masked, seen))
    assert M.main(base) == 0
    out = root / "research/runs-kronos" / f"e1-i1-s1-structure-1__{h}__15m.json"
    run = json.loads(out.read_text(encoding="utf-8"))
    assert seen[-1][2:] == (MAR1, HOLDOUT_START) and _last_close(masked) <= HOLDOUT_START
    assert run["uses_kronos"] is True and run["search_trades"] == [] and run["per_symbol"] == {}
    assert "holdout" not in run["splits"] and not (root / "research/runs").exists()
    side = root / "research/runs-kronos/private" / f"e1-i1-s1-structure-1__{h}__15m.gate.json"   # fix round, finding 1
    assert json.loads(side.read_text(encoding="utf-8"))["run"] == out.relative_to(root).as_posix()
    assert M.main(base[:-1] + ["2026-04-01"]) == 0 and seen[-1][3] == M._date_ms("2026-04-01")   # already before
    with pytest.raises(SystemExit) as e:
        M.main(base[:-3] + ["2026-05-01", "--end", "2026-07-01"])
    assert e.value.code == 2 and "holdout start" in capsys.readouterr().err

    opened = _Fake(1.01)
    monkeypatch.setattr(M, "_run_symbols", _in_process(root / "cache", opened, seen))
    hold = f"research/holdout/e1-i1-s1-structure-1__{h}__15m__holdout.json"
    assert M.main(base + ["--open-holdout", "--reason", "unit test", "--out", hold]) == 0
    assert seen[-1][2:] == (MAR1, JUL1) and _last_close(opened) > HOLDOUT_START
    run = json.loads((root / hold).read_text(encoding="utf-8"))
    assert "holdout" in run["splits"] and run["search_trades"] == [] and run["per_symbol"] == {}
    assert ledger.read(root / "research/ledger/holdout.jsonl")[0]["run"] == hold
    assert json.loads((root / gate.sidecar_path(hold)).read_text(encoding="utf-8"))["run"] == hold   # beside its run


def test_batch_records_failed_runs_and_exits_1(batch_env, monkeypatch, capsys):
    root = batch_env
    monkeypatch.setattr(M, "SYMBOLS", ("SOLUSDT", "NOPEUSDT"))
    monkeypatch.setenv("U2ALGO_FEATURES", "")
    empty = pd.read_parquet(DATA / "SOLUSDT_15m.parquet").assign(volume=0.0).iloc[:0]
    for iv in ("15m", "1h", "1d"):                       # cached months without bars: that worker must fail
        for key in K.month_keys(MAR1 - 122 * 86_400_000, JUL1):
            path = root / "cache" / "NOPEUSDT" / iv / f"{key}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            empty.to_parquet(path)
    rc = M.main(["batch", "--recipes", str(ROOT / "recipes" / "sweep_1h.yaml"), "--tfs", "15m"])
    captured = capsys.readouterr()
    assert rc == 1 and "NOPEUSDT" in captured.err
    batch = json.loads((root / "research/runs/batch-sweep_1h-1.json").read_text(encoding="utf-8"))
    assert batch["runs"] == [] and [(f["name"], f["tf"]) for f in batch["failures"]] == [("sweep_1h", "15m")]
    assert not list((root / "research/runs").glob("sweep_1h__*.json"))
