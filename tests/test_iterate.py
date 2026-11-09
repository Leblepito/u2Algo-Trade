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
from u2algo.research import ledger

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RUNS = Path("research/runs")


def _cli(*args, cwd):
    return subprocess.run([sys.executable, "-m", "u2algo", *map(str, args)], cwd=cwd,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def _recipe(root, name, base="wick_4h", min_rr=None):
    raw = yaml.safe_load((ROOT / "recipes" / f"{base}.yaml").read_text(encoding="utf-8"))
    raw["name"] = name
    raw["meta"] = {"hypothesis": f"H-e1-i1-15m-{name}", "base": base, "agent": "e2-trade-mgmt"}
    if min_rr is not None:
        raw["tp"]["min_rr"] = min_rr
    path = root / "recipes" / "gen" / f"{name}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def _fake_run(root, recipe_path, tf, search_net, n, val_net, val_n=20):
    rec = load_recipe(recipe_path)
    h = recipe_hash(rec)
    run = {"recipe": rec.name, "hash": h, "entry_tf": tf, "costs": "fills", "fill_rule": "through",
           "uses_kronos": False,
           "splits": {"search": {"n": n, "wins": n // 2, "win_rate": 0.5, "total_r": 0.0, "avg_r": search_net,
                                 "net_avg_r": search_net, "net_total_r": search_net * n},
                      "validation": {"n": val_n, "wins": 1, "win_rate": 0.1, "total_r": 0.0, "avg_r": val_net,
                                     "net_avg_r": val_net, "net_total_r": val_net * val_n}},
           "search_trades": [{"net_r": search_net + (0.01 if k % 2 else -0.01)} for k in range(n)],
           "per_symbol": {}, "funnel": {}}
    rel = RUNS / f"{rec.name}__{h}__{tf}.json"
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(json.dumps(run), encoding="utf-8")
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


def test_batch_refuses_kronos_recipes_until_the_operator_decides(batch_env, monkeypatch, capsys):
    """A Kronos run would take hours (spec §2.3 budget: 10 min per recipe × TF) and put trades of the validation window
    in research/runs/ (KRONOS_SPLITS search lies inside SPLITS validation, spec §2.1): refused, nothing runs."""
    root = batch_env
    gen = _kronos_recipe(root)
    monkeypatch.setattr(M, "_run_symbols", lambda *a: pytest.fail("a run started"))
    with pytest.raises(SystemExit) as e:
        M.main(["batch", "--recipes", f"{ROOT / 'recipes' / 'sweep_1h.yaml'},{gen}", "--tfs", "15m"])
    err = capsys.readouterr().err
    assert e.value.code == 2
    assert f"{gen}: filters.kronos: Kronos recipes wait for the operator (docs/research/RUNBOOK.md" in err
    assert "sweep_1h.yaml" not in err                                  # the other recipe is fine
    assert not (root / "research").exists()


def test_backtest_refuses_kronos_runs_into_research_runs_until_the_operator_decides(tmp_path, monkeypatch, capsys):
    """Task 4 review, round 2: `backtest` writes to research/runs/ by default, which every agent reads, and the
    backtest-analyst runs one-off backtests: the batch hold applies there too, for the default and any explicit --out
    under research/runs/, masked or opened. An operator timing run with --out outside research/runs/ still runs."""
    monkeypatch.chdir(tmp_path)
    gen = _kronos_recipe(tmp_path)
    monkeypatch.setattr(M, "_run_symbols", lambda *a: pytest.fail("a run started"))
    base = ["backtest", "--recipe", str(gen), "--tf", "15m", "--symbols", "SOLUSDT"]
    nested = tmp_path / "research" / "runs" / "sub" / "x.json"
    for extra in ([], ["--out", "research/runs/x.json"], ["--out", str(nested)],
                  ["--out", "research/other/../runs/x.json"], ["--open-holdout", "--reason", "timing"]):
        with pytest.raises(SystemExit) as e:
            M.main(base + extra)
        err = capsys.readouterr().err
        assert e.value.code == 2, extra
        assert f"{gen}: filters.kronos: Kronos recipes wait for the operator ({M.KRONOS_HOLD})" in err, extra
    assert not (tmp_path / "research").exists()                        # no run, no holdout ledger entry
    calls = []
    monkeypatch.setattr(M, "_run_symbols", lambda *a: (calls.append(a), (None, ["SOLUSDT"]))[1])
    assert M.main(base + ["--out", str(tmp_path / "timing" / "k.json")]) == 1      # reached the (stubbed, failed) workers
    assert len(calls) == 1 and not (tmp_path / "research").exists()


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
