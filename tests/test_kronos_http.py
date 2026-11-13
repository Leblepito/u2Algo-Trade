"""Kronos over HTTP (docs/superpowers/specs/2026-11-13-forward-kronos-ab-design.md): the client round-trips a context
frame to the server's forecaster, fails closed when the server is down, and the runner needs the URL for a Kronos
recipe. No torch: the server wraps a fake forecaster."""
import threading
from pathlib import Path

import pandas as pd
import pytest

from u2algo.kronos import http as K


class Fake:
    def __init__(self):
        self.calls = []

    def predict_close(self, symbol, tf, ctx_df, pred_len, sample_count, seed):
        self.calls.append((symbol, tf, list(ctx_df.index), list(ctx_df.columns), pred_len, sample_count, seed))
        return float(ctx_df["close"].iloc[-1]) * 1.01


def _ctx(n=4):
    idx = [1_700_000_000_000 + k * 3_600_000 for k in range(n)]
    return pd.DataFrame({"open": [1.0 + k for k in range(n)], "high": [2.0 + k for k in range(n)],
                         "low": [0.5 + k for k in range(n)], "close": [1.5 + k for k in range(n)],
                         "volume": [10.0] * n}, index=idx)


@pytest.fixture()
def server():
    fake = Fake()
    srv = K.make_server("127.0.0.1", 0, fake)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", fake
    srv.shutdown()
    srv.server_close()


def test_round_trip_keeps_the_frame_and_the_arguments(server):
    url, fake = server
    ctx = _ctx()
    got = K.HttpForecaster(url).predict_close("BTCUSDT", "1h", ctx, 24, 5, 1)
    assert got == pytest.approx(4.5 * 1.01)
    (sym, tf, idx, cols, pred_len, sc, seed), = fake.calls
    assert (sym, tf, pred_len, sc, seed) == ("BTCUSDT", "1h", 24, 5, 1)
    assert idx == list(ctx.index) and cols == list(ctx.columns)


def test_a_server_that_is_down_raises_forecast_unavailable():
    with pytest.raises(K.ForecastUnavailable):
        K.HttpForecaster("http://127.0.0.1:9", timeout=2).predict_close("BTCUSDT", "1h", _ctx(), 24, 5, 1)


def test_a_server_error_raises_forecast_unavailable(server):
    url, fake = server

    def boom(*a, **k):
        raise RuntimeError("model failed")
    fake.predict_close = boom
    with pytest.raises(K.ForecastUnavailable, match="500"):
        K.HttpForecaster(url).predict_close("BTCUSDT", "1h", _ctx(), 24, 5, 1)


def test_forecaster_for_a_recipe(monkeypatch):
    from u2algo.recipe import load_recipe
    plain = load_recipe("recipes/pin_fvg_touch.yaml")
    kron = load_recipe("recipes/fwd/pin_fvg_touch_kronos.yaml")
    monkeypatch.delenv(K.URL_ENV, raising=False)
    assert K.forecaster_for(plain) is None
    with pytest.raises(K.MissingKronosUrl, match=K.URL_ENV):
        K.forecaster_for(kron)
    monkeypatch.setenv(K.URL_ENV, "http://kronos:8000")
    f = K.forecaster_for(kron)
    assert isinstance(f, K.HttpForecaster) and f.url == "http://kronos:8000"


def test_the_forward_recipe_is_pin_fvg_touch_plus_the_kronos_filter_only():
    from u2algo.recipe import load_recipe
    from u2algo.recipe import diff_recipes
    plain = load_recipe("recipes/pin_fvg_touch.yaml")
    kron = load_recipe("recipes/fwd/pin_fvg_touch_kronos.yaml")
    d = [f for f, _, _ in diff_recipes(plain, kron) if f != "name"]
    assert d and all(f.startswith("filters.kronos") for f in d), d
    k = kron.filters.kronos
    assert (k.tf, k.lookback, k.pred_len, k.min_move_pct, k.sample_count, k.seed) == ("1h", 256, 24, 0.25, 5, 1)


def test_the_runner_refuses_a_kronos_recipe_without_the_url(tmp_path, monkeypatch, capsys):
    from u2algo.runner import __main__ as cli
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(K.URL_ENV, raising=False)
    recipe = str(Path(__file__).resolve().parents[1] / "recipes" / "fwd" / "pin_fvg_touch_kronos.yaml")
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", recipe, "--tf", "5m", "--symbols", "BTCUSDT", "--once"])
    assert e.value.code == 2 and K.URL_ENV in capsys.readouterr().err


def test_paper_step_hands_the_forecaster_to_the_engine(monkeypatch):
    from u2algo.runner import paper
    seen = []

    def fake_run_symbol(recipe, cfg, data, symbol, forecaster=None):
        seen.append(forecaster)
        raise RuntimeError("stop here")
    monkeypatch.setattr(paper, "run_symbol", fake_run_symbol)
    loader = lambda s, iv, lo, hi: _ctx(3).rename(index=lambda t: hi - 10 * 86_400_000 + t % 1000)   # noqa: E731
    fc = K.HttpForecaster("http://x")
    paper.step(load_recipe_plain(), "5m", ["BTCUSDT"], 1_800_000_000_000, _NoStore(), None, loader, fc)
    assert seen == [fc]


def load_recipe_plain():
    from u2algo.recipe import load_recipe
    return load_recipe(str(Path(__file__).resolve().parents[1] / "recipes" / "pin_fvg_touch.yaml"))


class _NoStore:
    def mark(self, symbol):
        return None
