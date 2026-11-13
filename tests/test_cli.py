import json
import os
import subprocess
import sys
from pathlib import Path
import pandas as pd
import pytest
from u2algo.data import klines as K
from u2algo.engine import worker
from u2algo.engine.core import RunConfig, run_symbol
from u2algo.engine.metrics import run_result
from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research import ledger

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
SYMS = ("SOLUSDT", "XRPUSDT")
MAR1, JUL1 = 1772323200000, 1782864000000            # 2026-03-01, 2026-07-01 (fixture 15m span)


def _cli(*args, cwd=ROOT, env=None):
    env = {**(env or os.environ), "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-m", "u2algo", *map(str, args)], cwd=cwd, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=900)


def _strict_json(text):
    def no_nan(tok):
        raise ValueError(f"non-standard JSON constant {tok}")
    return json.loads(text, parse_constant=no_nan)


def _run(search_net, n, val_net, val_n=20):
    return {"recipe": "x", "hash": "abc", "entry_tf": "15m", "costs": "fills", "fill_rule": "through",
            "uses_kronos": False,
            "splits": {"search": {"n": n, "net_avg_r": search_net}, "validation": {"n": val_n, "net_avg_r": val_net}},
            "search_trades": [{"net_r": search_net, "open_t": 1_699_833_600_000 + k * 86_400_000} for k in range(n)]}


def test_diff_prints_changed_fields():
    p = _cli("diff", "recipes/wick_4h.yaml", "recipes/sweep_1h.yaml")
    assert p.returncode == 0, p.stderr
    assert "trigger.kind" in p.stdout and "htf_wick" in p.stdout and "htf_sweep" in p.stdout


def test_gate_prints_json_decision(tmp_path):
    ch, champ = tmp_path / "ch.json", tmp_path / "champ.json"
    ch.write_text(json.dumps(_run(0.30, 40, 0.2)), encoding="utf-8")
    champ.write_text(json.dumps(_run(0.10, 40, 0.1)), encoding="utf-8")
    p = _cli("gate", "--challenger", ch, "--champion", champ, "--auditor", "OK")
    assert p.returncode == 0, p.stderr
    out = _strict_json(p.stdout)
    assert set(out) == {"promote", "reasons"} and out["promote"] is True and isinstance(out["reasons"], list)
    p = _cli("gate", "--challenger", champ, "--champion", ch)
    out = _strict_json(p.stdout)
    assert out["promote"] is False and any("margin" in r for r in out["reasons"])
    p = _cli("gate", "--challenger", ch, "--auditor", "BLOCK")
    assert _strict_json(p.stdout)["promote"] is False


def test_run_workers_caps_concurrency_at_four(tmp_path):
    probe = ("import os, pathlib, sys, time; d = pathlib.Path(sys.argv[1]); me = d / f'run_{sys.argv[2]}';"
             "me.touch(); time.sleep(0.6); n = len(list(d.glob('run_*')));"
             "(d / f'seen_{sys.argv[2]}').write_text(str(n)); me.unlink(); sys.exit(int(sys.argv[2]) == 5)")
    jobs = {f"j{k}": [sys.executable, "-c", probe, str(tmp_path), str(k)] for k in range(7)}
    done = worker.run_workers(jobs, dict(os.environ))
    assert sorted(done) == sorted(jobs)
    assert [done[f"j{k}"].returncode for k in range(7)] == [0, 0, 0, 0, 0, 1, 0]
    seen = [int((tmp_path / f"seen_{k}").read_text()) for k in range(7)]
    assert max(seen) <= worker.MAX_WORKERS == 4


def _write_month_cache(root):
    """The fixture frames as a kline cache (one parquet per symbol / interval / month)."""
    for sym in SYMS:
        for iv in ("15m", "1h", "1d"):
            df = pd.read_parquet(DATA / f"{sym}_{iv}.parquet").assign(volume=0.0)
            for key in K.month_keys(int(df.index[0]), int(df.index[-1]) + 1):
                lo, hi = K._month_bounds(key)
                path = root / sym / iv / f"{key}.parquet"
                path.parent.mkdir(parents=True, exist_ok=True)
                df[(df.index >= lo) & (df.index < hi)].to_parquet(path)


def test_backtest_pools_workers_and_never_writes_validation_or_holdout_trades(tmp_path):
    cache, feats = tmp_path / "cache", tmp_path / "features"
    _write_month_cache(cache)
    env = {**os.environ, "U2ALGO_CACHE": str(cache), "U2ALGO_FEATURES": str(feats)}
    recipe = ROOT / "recipes" / "sweep_1h.yaml"
    args = ["backtest", "--recipe", recipe, "--tf", "15m", "--symbols", ",".join(SYMS),
            "--start", "2026-03-01", "--end", "2026-07-01"]
    rec = load_recipe(recipe)
    out_path = tmp_path / "research" / "runs" / f"sweep_1h__{recipe_hash(rec)}__15m.json"
    holdout_log = tmp_path / "research" / "ledger" / "holdout.jsonl"

    p = _cli(*args, cwd=tmp_path, env=env)
    assert p.returncode == 0, p.stderr
    got = _strict_json(out_path.read_text(encoding="utf-8"))

    results = {s: run_symbol(rec, RunConfig("15m"), worker.load_data(rec, "15m", s, MAR1, JUL1, cache), s) for s in SYMS}
    assert got == json.loads(json.dumps(ledger.json_safe(run_result(rec, RunConfig("15m"), results))))
    assert got["search_trades"] == [] and got["splits"]["validation"]["n"] > 0
    assert "holdout" not in got["splits"] and not holdout_log.exists()
    hidden = [t.open_t for r in results.values() for t in r.trades]       # fixture span = validation + holdout
    text = out_path.read_text(encoding="utf-8")
    assert hidden and not any(str(x) in text for x in hidden)
    assert list(feats.glob("SOLUSDT_15m_*.pkl")) and list(feats.glob("XRPUSDT_15m_*.pkl"))

    masked = out_path.read_bytes()
    p = _cli(*args, "--open-holdout", "--reason", "unit test", cwd=tmp_path, env=env)
    assert p.returncode == 0, p.stderr
    hold_path = out_path.with_name(f"sweep_1h__{recipe_hash(rec)}__15m__holdout.json")
    assert out_path.read_bytes() == masked                                # the masked run is never overwritten
    opened = _strict_json(hold_path.read_text(encoding="utf-8"))
    want = json.loads(json.dumps(ledger.json_safe(run_result(rec, RunConfig("15m"), results, open_holdout=True))))
    assert opened == want and opened["splits"]["holdout"]["n"] > 0
    rows = ledger.read(holdout_log)
    assert len(rows) == 1
    assert (rows[0]["reason"], rows[0]["opening"], rows[0]["recipe"], rows[0]["entry_tf"]) == \
        ("unit test", 1, "sweep_1h", "15m")
    assert rows[0]["holdout"] == opened["splits"]["holdout"] and rows[0]["q"] == pytest.approx(0.10)
    assert rows[0]["run"].endswith("__holdout.json")
    assert not any(str(x) in hold_path.read_text(encoding="utf-8") for x in hidden)
    assert not any(str(x) in holdout_log.read_text(encoding="utf-8") for x in hidden)


def test_holdout_suffix_is_reserved_for_holdout_runs(tmp_path):
    recipe = ROOT / "recipes" / "sweep_1h.yaml"
    base = ["backtest", "--recipe", recipe, "--tf", "15m", "--symbols", "SOLUSDT"]
    p = _cli(*base, "--open-holdout", "--reason", "x", "--out", tmp_path / "run.json", cwd=tmp_path)
    assert p.returncode == 2 and "__holdout.json" in p.stderr and "Traceback" not in p.stderr
    p = _cli(*base, "--out", tmp_path / "run__holdout.json", cwd=tmp_path)
    assert p.returncode == 2 and "__holdout.json" in p.stderr and "Traceback" not in p.stderr
    assert not (tmp_path / "research").exists() and list(tmp_path.iterdir()) == []


def _usage_error(p, *words):
    assert p.returncode == 2, (p.returncode, p.stdout, p.stderr)
    assert "Traceback" not in p.stderr and "error:" in p.stderr
    assert all(w in p.stderr for w in words), p.stderr


def test_gate_turns_missing_or_invalid_runs_into_usage_errors(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_run(0.30, 40, 0.2)), encoding="utf-8")
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    not_obj = tmp_path / "list.json"
    not_obj.write_text("[1, 2]", encoding="utf-8")
    no_keys = tmp_path / "nokeys.json"
    no_keys.write_text(json.dumps({"recipe": "x"}), encoding="utf-8")
    missing = tmp_path / "missing.json"
    _usage_error(_cli("gate", "--challenger", missing), "missing.json")
    _usage_error(_cli("gate", "--challenger", good, "--champion", missing), "missing.json")
    _usage_error(_cli("gate", "--challenger", bad_json), "bad.json")
    _usage_error(_cli("gate", "--challenger", not_obj), "list.json")
    _usage_error(_cli("gate", "--challenger", no_keys), "nokeys.json")
    _usage_error(_cli("gate", "--challenger", good, "--champion", no_keys), "nokeys.json")


def test_diff_turns_missing_or_invalid_recipes_into_usage_errors(tmp_path):
    ok = ROOT / "recipes" / "wick_4h.yaml"
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("name: [unclosed\n", encoding="utf-8")
    bad_recipe = tmp_path / "list.yaml"
    bad_recipe.write_text("- 1\n- 2\n", encoding="utf-8")
    _usage_error(_cli("diff", ok, tmp_path / "missing.yaml"), "missing.yaml")
    _usage_error(_cli("diff", bad_yaml, ok), "bad.yaml")
    _usage_error(_cli("diff", ok, bad_recipe), "list.yaml")


def test_open_holdout_requires_a_reason(tmp_path):
    p = _cli("backtest", "--recipe", ROOT / "recipes" / "sweep_1h.yaml", "--tf", "15m", "--open-holdout",
             cwd=tmp_path)
    assert p.returncode == 2 and "--reason" in p.stderr
    assert not (tmp_path / "research").exists()


def test_backtest_fails_loudly_when_a_worker_fails(tmp_path):
    cache = tmp_path / "cache"
    _write_month_cache(cache)
    empty = pd.read_parquet(DATA / "SOLUSDT_15m.parquet").assign(volume=0.0).iloc[:0]
    for iv in ("15m", "1h", "1d"):                       # cached months without bars: the worker must refuse
        for key in K.month_keys(MAR1 - 122 * 86_400_000, MAR1 + 31 * 86_400_000):
            path = cache / "EMPTYUSDT" / iv / f"{key}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            empty.to_parquet(path)
    env = {**os.environ, "U2ALGO_CACHE": str(cache), "U2ALGO_FEATURES": ""}
    p = _cli("backtest", "--recipe", ROOT / "recipes" / "sweep_1h.yaml", "--tf", "15m", "--symbols",
             "SOLUSDT,EMPTYUSDT", "--start", "2026-03-01", "--end", "2026-04-01", cwd=tmp_path, env=env)
    assert p.returncode == 1 and "EMPTYUSDT" in p.stderr and "no bars" in p.stderr
    assert not (tmp_path / "research" / "runs").exists()
    p = _cli("backtest", "--recipe", ROOT / "recipes" / "sweep_1h.yaml", "--tf", "15m", "--symbols", "SOLUSDT",
             "--start", "2026-03-01", "--end", "2026-03-01", cwd=tmp_path, env=env)
    assert p.returncode == 2 and "--end" in p.stderr
