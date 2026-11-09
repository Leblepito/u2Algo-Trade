import json
import math
import pickle
from pathlib import Path
import pandas as pd
import pytest
from u2algo.engine import chart, features
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import build_chart
from u2algo.recipe import load_recipe
from u2algo.smc.luxalgo import LuxConfig, analyze

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"


def _df(n=3000):
    return pd.read_parquet(DATA / "SOLUSDT_15m.parquet").iloc[:n]


def _no_analyze(*args, **kwargs):
    pytest.fail("analyze() called although the feature cache should have served the result")


@pytest.fixture(autouse=True)
def _fresh_memo():
    chart._MEMO.clear()
    yield
    chart._MEMO.clear()


def test_feature_key_has_symbol_interval_bounds_and_cfg_hash():
    df, cfg = _df(), LuxConfig(fvg_auto_threshold=False)
    key = features.feature_key("SOLUSDT", "15m", df, cfg)
    assert key.startswith(f"SOLUSDT_15m_{df.index[0]}_{df.index[-1]}_")
    assert key.endswith(features.config_hash(cfg))
    assert key == features.feature_key("SOLUSDT", "15m", df.copy(), LuxConfig(fvg_auto_threshold=False))
    others = {features.feature_key("XRPUSDT", "15m", df, cfg), features.feature_key("SOLUSDT", "5m", df, cfg),
              features.feature_key("SOLUSDT", "15m", df.iloc[1:], cfg),
              features.feature_key("SOLUSDT", "15m", df.iloc[:-1], cfg),
              features.feature_key("SOLUSDT", "15m", df, LuxConfig())}
    assert key not in others and len(others) == 5


def test_feature_key_includes_a_content_digest_of_the_frame():
    df, cfg = _df(), LuxConfig(fvg_auto_threshold=False)
    edited = df.copy()
    edited.iloc[100, edited.columns.get_loc("close")] += 1.0               # same symbol, bounds and bar count
    key = features.feature_key("SOLUSDT", "15m", df, cfg)
    assert features.feature_key("SOLUSDT", "15m", edited, cfg) != key
    assert features.frame_digest(df)[:16] in key
    assert chart._digest(df) == features.frame_digest(df)                  # one digest for memo and disk cache


def test_cached_analyze_falls_back_to_memory_when_replace_is_denied(tmp_path, monkeypatch):
    df, cfg = _df(500), LuxConfig(fvg_auto_threshold=False)
    key = features.feature_key("SOLUSDT", "15m", df, cfg)

    def denied(src, dst):
        raise PermissionError(13, "Access is denied", str(dst))

    monkeypatch.setattr(features.os, "replace", denied)
    with pytest.warns(RuntimeWarning, match="feature cache"):
        got = features.cached_analyze(df, cfg, key, tmp_path)
    assert pickle.dumps(got) == pickle.dumps(analyze(df, cfg))
    assert list(tmp_path.iterdir()) == []                                  # no stray temp file, no entry


def test_cached_analyze_writes_once_then_reads(tmp_path, monkeypatch):
    df, cfg = _df(), LuxConfig(fvg_auto_threshold=False)
    key = features.feature_key("SOLUSDT", "15m", df, cfg)
    first = features.cached_analyze(df, cfg, key, tmp_path / "features")
    assert (tmp_path / "features" / f"{key}.pkl").exists()
    assert pickle.dumps(first) == pickle.dumps(analyze(df, cfg))
    monkeypatch.setattr(features, "analyze", _no_analyze)
    assert pickle.dumps(features.cached_analyze(df, cfg, key, tmp_path / "features")) == pickle.dumps(first)


def test_corrupt_cache_file_is_recomputed(tmp_path):
    df, cfg = _df(500), LuxConfig(fvg_auto_threshold=False)
    key = features.feature_key("SOLUSDT", "15m", df, cfg)
    (tmp_path / f"{key}.pkl").write_bytes(b"not a pickle")
    with pytest.warns(RuntimeWarning, match="feature cache"):
        got = features.cached_analyze(df, cfg, key, tmp_path)
    assert pickle.dumps(got) == pickle.dumps(analyze(df, cfg))
    assert pickle.loads((tmp_path / f"{key}.pkl").read_bytes()) is not None


def test_chart_build_equals_legacy_with_and_without_feature_cache(tmp_path, monkeypatch):
    df = _df()
    want = pickle.dumps(build_chart(df))
    monkeypatch.delenv("U2ALGO_FEATURES", raising=False)
    assert pickle.dumps(chart.build(df, "SOLUSDT", "15m")) == want                # no env: no disk cache
    root = tmp_path / "features"
    monkeypatch.setenv("U2ALGO_FEATURES", str(root))
    chart._MEMO.clear()
    assert pickle.dumps(chart.build(df)) == want and not root.exists()            # no symbol: no disk cache
    chart._MEMO.clear()
    assert pickle.dumps(chart.build(df, "SOLUSDT", "15m")) == want                # cold: computed + written
    assert len(list(root.glob("SOLUSDT_15m_*.pkl"))) == 1
    chart._MEMO.clear()
    monkeypatch.setattr(features, "analyze", _no_analyze)
    assert pickle.dumps(chart.build(df, "SOLUSDT", "15m")) == want                # warm: read from disk


def test_run_symbol_through_the_feature_cache_equals_legacy(tmp_path, monkeypatch):
    rec = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    cfg = RunConfig(entry_tf="15m", costs="flat", fill_rule="touch")
    data = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in required_intervals(rec, "15m")}
    want = json.loads((ROOT / "tests" / "golden" / "sweep_1h__SOLUSDT.json").read_text())["trades"]
    monkeypatch.setenv("U2ALGO_FEATURES", str(tmp_path))
    for warm in (False, True):
        chart._MEMO.clear()
        if warm:
            monkeypatch.setattr(features, "analyze", _no_analyze)
        res = run_symbol(rec, cfg, data, "SOLUSDT")
        got = [{"open_t": t.open_t, "dir": t.dir, "entry": t.entry, "sl": t.sl, "tp1": t.tp1,
                "tp2": None if math.isnan(t.tp2) else t.tp2, "r": t.r, "why": t.why, "close_i_t": t.close_t}
               for t in res.trades]
        assert got == want
    assert [p.name.split("_")[:2] for p in tmp_path.glob("*.pkl")] == [["SOLUSDT", "15m"]]
