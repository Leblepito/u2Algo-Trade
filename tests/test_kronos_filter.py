"""Plan B Task 4: the Kronos direction filter (``filters.kronos``) — recipe schema, the part (context of closed bars,
pass / veto), the forecast disk cache, the engine hook at arm time and the run JSON's Kronos split table.

Every test but the last injects a fake forecaster (``predict_close`` returns last close × factor and records its
arguments); the last runs the real Kronos-small model and is ``slow`` (deselected by default)."""
import dataclasses
import json
import math
import sys
import types
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import yaml
from u2algo.engine import core
from u2algo.engine.core import RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.engine.costs import cost_r
from u2algo.engine.metrics import run_result, search_net_r
from u2algo.engine.positions import Trade
from u2algo.engine.worker import MAX_WORKERS
from u2algo.kronos import predictor
from u2algo.kronos.predictor import CachedForecaster, KronosForecaster, default_forecaster
from u2algo.parts import kronos_filter
from u2algo.parts.kronos_filter import EARLY, NA, VETO, KronosFilter, context
from u2algo.recipe import Kronos, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.research.splits import KRONOS_SPLITS, recipe_uses_kronos
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
H, M15 = TF_MS["1h"], TF_MS["15m"]
T0 = 1756684800000                                   # 2025-09-01 00:00 UTC
KRONOS = {"tf": "1h", "lookback": 64, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}
CFG = Kronos(tf="1h", lookback=48, pred_len=8, min_move_pct=0.5, sample_count=3, seed=11)


class Fake:
    """Forecaster stub: last close × ``factor``; records every call."""

    def __init__(self, factor: float):
        self.factor, self.calls = factor, []

    def predict_close(self, symbol, tf, ctx_df, pred_len, sample_count, seed):
        self.calls.append((symbol, tf, ctx_df, pred_len, sample_count, seed))
        return float(ctx_df["close"].iloc[-1]) * self.factor


def _bars(n: int, tf: str = "1h", start: int = T0) -> pd.DataFrame:
    """Deterministic OHLCV bars (index ``t`` = int64 open ms)."""
    k = np.arange(n)
    close = 100.0 + 5.0 * np.sin(k / 7.0) + 0.02 * k
    open_ = np.r_[close[0], close[:-1]]
    idx = pd.Index(start + k.astype(np.int64) * TF_MS[tf], name="t")
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + 0.4, "low": np.minimum(open_, close) - 0.4,
                         "close": close, "volume": 1000.0 + 100.0 * np.cos(k / 5.0)}, index=idx)


def _raw(name="sweep_1h", **kronos):
    raw = yaml.safe_load((ROOT / "recipes" / f"{name}.yaml").read_text(encoding="utf-8"))
    raw["filters"] = {"kronos": {**KRONOS, **kronos}}
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_kronos_filter_loads_and_needs_its_interval():
    r = parse_recipe(_raw())
    assert r.filters.kronos == Kronos(tf="1h", lookback=64, pred_len=4, min_move_pct=0.5, sample_count=1, seed=7)
    assert r.filters.bias_1d is None and recipe_uses_kronos(r)
    raw = _raw(tf="4h")
    raw["filters"]["bias_1d"] = {"len": 25}
    both = parse_recipe(raw)
    assert both.filters.bias_1d.len == 25 and set(required_intervals(both, "15m")) == {"15m", "1h", "4h", "1d"}
    assert parse_recipe(_raw(lookback=512)).filters.kronos.lookback == 512
    assert not recipe_uses_kronos(load_recipe(ROOT / "recipes" / "sweep_1h.yaml"))


def test_kronos_filter_is_logic_for_the_hash_and_the_diff():
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    raw = _raw()
    raw["filters"]["bias_1d"] = {"len": 25}
    r = parse_recipe(raw)
    assert recipe_hash(base) == "3232a3fd1675" and recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.kronos", None, KRONOS)]
    assert recipe_hash(parse_recipe(_raw(seed=8))) != recipe_hash(parse_recipe(_raw()))
    raw["filters"]["kronos"] = None                                 # an explicit null is no filter: hash unchanged
    assert recipe_hash(parse_recipe(raw)) == recipe_hash(base) and not recipe_uses_kronos(parse_recipe(raw))


@pytest.mark.parametrize("over, msg", [
    ({"lookback": 513}, "filters.kronos.lookback"),
    ({"lookback": 0}, "filters.kronos.lookback"),
    ({"lookback": 64.0}, "filters.kronos.lookback"),
    ({"pred_len": 0}, "filters.kronos.pred_len"),
    ({"min_move_pct": -0.1}, "filters.kronos.min_move_pct"),
    ({"min_move_pct": True}, "filters.kronos.min_move_pct"),
    ({"sample_count": 0}, "filters.kronos.sample_count"),
    ({"seed": -1}, "filters.kronos.seed"),
    ({"tf": "2h"}, "filters.kronos.tf"),
    ({"extra": 1}, "filters.kronos.extra"),
])
def test_invalid_kronos_filter_rejected(over, msg):
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_raw(**over))


def test_missing_kronos_key_rejected():
    raw = _raw()
    del raw["filters"]["kronos"]["seed"]
    with pytest.raises(ValueError, match="filters.kronos.seed: missing key"):
        parse_recipe(raw)


# ---- the part ------------------------------------------------------------------------------------------------------

def test_context_is_the_last_lookback_bars_closed_by_the_arm_time():
    df = _bars(100)
    ctx = context(df, "1h", T0 + 60 * H + M15, 48)                # bar 60 is still open at 60h15m
    assert list(ctx.index) == list(df.index[12:60]) and ctx.index[-1] + H <= T0 + 60 * H + M15
    assert ctx.index[-1] == context(df, "1h", T0 + 61 * H - 1, 48).index[-1]
    assert context(df, "1h", T0 + 61 * H, 48).index[-1] == df.index[60]      # closes exactly at the arm time
    assert len(context(df, "1h", T0 + 48 * H, 48)) == 48
    assert context(df, "1h", T0 + 48 * H - 1, 48) is None          # 47 closed bars


def test_context_does_not_depend_on_later_bars():
    df = _bars(200)
    for at in range(T0 + 48 * H, T0 + 200 * H, 7 * M15):           # on and between 1h closes
        closed = df[df.index + H <= at]
        ctx = context(df, "1h", at, 48)
        assert ctx.equals(closed.iloc[-48:]) and ctx.equals(context(closed, "1h", at, 48)), at


@pytest.mark.parametrize("d, factor, min_move, want", [
    (1, 0.99, 0.5, VETO), (-1, 1.01, 0.5, VETO),                   # sign disagrees
    (1, 1.01, 0.5, None), (-1, 0.99, 0.5, None),                   # agrees, |move| 1 % >= 0.5 %
    (1, 1.004, 0.5, VETO), (-1, 0.996, 0.5, VETO),                 # agrees, below the threshold
    (1, 1.0001, 0.0, None), (-1, 0.9999, 0.0, None),               # no threshold: the sign decides
    (1, 1.0, 0.0, VETO), (-1, 1.0, 0.0, VETO),                     # no move has no sign
])
def test_filter_passes_only_an_agreeing_move_above_the_threshold(d, factor, min_move, want):
    df, fake = _bars(100), Fake(factor)
    cfg = dataclasses.replace(CFG, min_move_pct=min_move)
    at = T0 + 70 * H + M15
    assert KronosFilter(cfg, df, "SOLUSDT", fake).check(at, d) == want
    [(symbol, tf, ctx, pred_len, sample_count, seed)] = fake.calls
    assert (symbol, tf, pred_len, sample_count, seed) == ("SOLUSDT", "1h", 8, 3, 11)
    assert ctx.equals(context(df, "1h", at, 48))


def test_filter_without_enough_closed_bars_is_na_and_never_forecasts():
    fake = Fake(1.01)
    assert KronosFilter(CFG, _bars(100), "SOLUSDT", fake).check(T0 + 47 * H + M15, 1) == NA
    assert fake.calls == []


def test_no_forecast_before_the_kronos_search_split_minus_its_warmup():
    """Every split drops the trades of a setup armed before then (spec §2.1: Kronos scoring from 2025-09-01, >= 10 days of
    warm-up), and those bars may be in Kronos' training data: such a setup does not arm and the model is never asked."""
    b = kronos_filter.FORECAST_FROM_MS
    assert b == KRONOS_SPLITS["search"][0] - 10 * 86_400_000 == 1755820800000          # 2025-08-22 00:00 UTC
    fake = Fake(1.01)
    f = KronosFilter(CFG, _bars(200, start=b - 100 * H), "SOLUSDT", fake)                 # 100 closed bars at b
    assert f.check(b - 1, 1) == EARLY and f.check(b - 50 * H, -1) == EARLY and fake.calls == []
    assert f.check(b, 1) is None and len(fake.calls) == 1


# ---- the forecast cache --------------------------------------------------------------------------------------------

def test_cache_hit_avoids_a_second_call(tmp_path):
    ctx, fake = _bars(64), Fake(1.01)
    cached = CachedForecaster(fake, tmp_path)
    a = cached.predict_close("SOLUSDT", "1h", ctx, 8, 3, 11)
    assert a == pytest.approx(float(ctx["close"].iloc[-1]) * 1.01) and len(fake.calls) == 1
    assert cached.predict_close("SOLUSDT", "1h", ctx, 8, 3, 11) == a and len(fake.calls) == 1
    path = tmp_path / "SOLUSDT" / "1h" / f"{int(ctx.index[-1])}_64_8_3_11.json"
    assert json.loads(path.read_text(encoding="utf-8"))["pred_close"] == a
    other = Fake(2.0)                                              # a new process reads the same file
    assert CachedForecaster(other, tmp_path).predict_close("SOLUSDT", "1h", ctx, 8, 3, 11) == a and other.calls == []
    cached.predict_close("SOLUSDT", "1h", ctx, 8, 3, 12)           # every key part is in the file name
    cached.predict_close("SOLUSDT", "1h", ctx, 8, 1, 11)
    cached.predict_close("SOLUSDT", "1h", ctx, 4, 3, 11)
    cached.predict_close("SOLUSDT", "1h", ctx.iloc[1:], 8, 3, 11)
    cached.predict_close("SOLUSDT", "1h", ctx.iloc[:-1], 8, 3, 11)
    cached.predict_close("XRPUSDT", "1h", ctx, 8, 3, 11)
    cached.predict_close("SOLUSDT", "4h", ctx, 8, 3, 11)
    assert len(fake.calls) == 8 and len(list(tmp_path.rglob("*.json"))) == 8


def test_cache_needs_a_symbol(tmp_path):
    with pytest.raises(ValueError, match="symbol"):
        CachedForecaster(Fake(1.0), tmp_path).predict_close("", "1h", _bars(64), 8, 1, 7)


def test_default_forecaster_is_one_cached_kronos_model_per_process():
    f = default_forecaster()
    assert f is default_forecaster() and isinstance(f, CachedForecaster)
    assert isinstance(f.inner, KronosForecaster) and f.root == Path("data/kronos")


@pytest.fixture
def fake_torch(monkeypatch):
    """Stand-ins for ``torch`` (thread count only) and the Kronos ``model`` package; ``events`` logs thread changes and
    model loads in order. The per-process thread share is cleared before and after."""
    events, state = [], {"threads": 14}

    def set_threads(n):
        events.append(("threads", n))
        state["threads"] = n

    class Pretrained:
        @classmethod
        def from_pretrained(cls, name):
            events.append(("load", name))
            return name

    torch = types.ModuleType("torch")
    torch.get_num_threads, torch.set_num_threads = (lambda: state["threads"]), set_threads
    model = types.ModuleType("model")
    model.Kronos = model.KronosTokenizer = Pretrained
    model.KronosPredictor = lambda m, t, device, max_context: (m, t, device, max_context)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "model", model)
    predictor.torch_threads.cache_clear()
    yield events, state
    predictor.torch_threads.cache_clear()


def test_kronos_shares_the_cpu_between_the_symbol_workers(fake_torch):
    """Backtests run MAX_WORKERS symbol processes at once; each Kronos model gets an equal share of torch's default
    thread count, set before the model loads (research machine, 4 processes: 5.9 s per forecast at 14 threads each,
    3.9 s at 3)."""
    events, state = fake_torch
    assert KronosForecaster()._load() == (predictor.MODEL, predictor.TOKENIZER, "cpu", 512)
    assert events == [("threads", 14 // MAX_WORKERS), ("load", predictor.TOKENIZER), ("load", predictor.MODEL)]
    assert state["threads"] == 3
    KronosForecaster()._load()                      # a second model in the process: the share is not divided again
    assert state["threads"] == 3


def test_kronos_keeps_at_least_one_thread(fake_torch):
    _, state = fake_torch
    state["threads"] = MAX_WORKERS - 1
    KronosForecaster()._load()
    assert state["threads"] == 1


# ---- the engine ----------------------------------------------------------------------------------------------------

def _engine(fake, symbol="SOLUSDT"):
    rec = parse_recipe(_raw())                                      # sweep_1h without bias: both directions arm
    cfg = RunConfig(entry_tf="15m")
    data = {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, "15m")}
    return rec, cfg, data, run_symbol(rec, cfg, data, symbol, forecaster=fake)


def test_engine_arms_only_setups_the_forecast_agrees_with():
    bull, bear, flat = Fake(1.01), Fake(0.99), Fake(1.0)
    longs, shorts, none = (_engine(f)[3] for f in (bull, bear, flat))
    assert longs.trades and {t.dir for t in longs.trades} == {1}
    assert shorts.trades and {t.dir for t in shorts.trades} == {-1}
    assert none.trades == [] and none.funnel.get("ARMED", 0) == 0
    for fake, res in ((bull, longs), (bear, shorts), (flat, none)):
        assert res.funnel["KRONOS_VETO"] > 0
        assert res.funnel.get("ARMED", 0) + res.funnel["KRONOS_VETO"] == len(fake.calls)
        assert {c[0] for c in fake.calls} == {"SOLUSDT"}


def test_engine_reads_kronos_bars_closed_by_the_arm_bar(monkeypatch):
    seen, arming, arm, check = [], [], core._Run.arm, kronos_filter.KronosFilter.check

    def arm_spy(self, i, s, brk):
        arming.append(i)
        return arm(self, i, s, brk)

    def check_spy(self, at_ms, d):
        out = check(self, at_ms, d)
        seen.append((arming[-1], at_ms, self.forecaster.calls[-1][2] if out != NA else None))
        return out

    monkeypatch.setattr(core._Run, "arm", arm_spy)
    monkeypatch.setattr(kronos_filter.KronosFilter, "check", check_spy)
    _, _, data, _ = _engine(Fake(1.01))
    t15, t1h = (data[iv].index.to_numpy(dtype=np.int64) for iv in ("15m", "1h"))
    assert seen
    for i, at_ms, ctx in seen:
        assert at_ms == t15[i] + M15                                # the close of the arming entry bar
        assert ctx is not None                                      # 1h data starts 2 months before the 15m data
        last = int(ctx.index[-1])
        assert len(ctx) == 64 and last + H <= at_ms < last + 2 * H  # the latest 1h bar closed by then
        assert ctx.equals(data["1h"].loc[t1h[t1h + H <= at_ms][-64:]])


def test_engine_uses_the_cache(tmp_path):
    fake = Fake(1.01)
    _, _, _, first = _engine(CachedForecaster(fake, tmp_path))
    n = len(fake.calls)
    _, _, _, again = _engine(CachedForecaster(fake, tmp_path))
    assert n > 0 and len(fake.calls) == n and again.trades == first.trades and again.funnel == first.funnel


@pytest.mark.parametrize("symbol", ["SOLUSDT", "XRPUSDT"])
@pytest.mark.parametrize("factor", [1.01, 0.99])
def test_engine_skips_forecasts_before_the_window_and_keeps_the_scored_trades(monkeypatch, symbol, factor):
    """The fixture lies after 2025-08-22, so a stand-in boundary inside it (2026-04-01) plays FORECAST_FROM_MS and
    2026-04-11 the search split start: fewer forecasts, none armed before the boundary, and the same trades from the
    split start on as when every setup is forecast."""
    b = 1775001600000                                                # 2026-04-01 00:00 UTC
    start = b + kronos_filter.WARMUP_MS
    every = Fake(factor)
    _, _, _, full = _engine(every, symbol)
    with monkeypatch.context() as m:
        m.setattr(kronos_filter, "FORECAST_FROM_MS", b)
        cut_fake = Fake(factor)
        _, _, _, cut = _engine(cut_fake, symbol)
    assert cut.funnel[EARLY] > 0 and EARLY not in full.funnel
    last = [int(c[2].index[-1]) for c in cut_fake.calls]             # 1h context: last bar >= b - 1h <=> armed at >= b
    assert last and min(last) >= b - H and min(int(c[2].index[-1]) for c in every.calls) < b - H
    assert len(cut_fake.calls) < len(every.calls)
    scored = [t for t in full.trades if t.open_t >= start]
    assert scored and [t for t in cut.trades if t.open_t >= start] == scored


# ---- run JSON ------------------------------------------------------------------------------------------------------

def _trade(open_t):
    return Trade("SOLUSDT", 1, open_t, open_t + M15, 100.0, 99.0, 102.0, math.nan, 1.0, "TP1", [(1.0, "maker")],
                 "choch_ob", mae_r=0.0, mfe_r=2.0, bars_held=1, bias_1d=0, hour_utc=(open_t // H) % 24)


def test_run_json_flags_kronos_and_scores_on_the_kronos_splits():
    base, kr = load_recipe(ROOT / "recipes" / "sweep_1h.yaml"), parse_recipe(_raw())
    opens = [1717200000000, 1759276800000, 1769904000000]           # 2024-06-01, 2025-10-01, 2026-02-01
    res = {"SOLUSDT": SymbolResult([_trade(t) for t in opens], {})}
    rk, rb = run_result(kr, RunConfig("15m"), res), run_result(base, RunConfig("15m"), res)
    assert rk["uses_kronos"] is True and rb["uses_kronos"] is False
    assert (rk["splits"]["search"]["n"], rk["splits"]["validation"]["n"]) == (1, 1)
    assert (rb["splits"]["search"]["n"], rb["splits"]["validation"]["n"]) == (1, 2)
    lo, hi = KRONOS_SPLITS["search"]
    assert lo <= opens[1] < hi
    assert [t["open_t"] for t in rb["search_trades"]] == [opens[0]] and list(rb["per_symbol"]) == ["SOLUSDT"]
    _, cfg, _, sym = _engine(Fake(1.01))
    assert run_result(kr, cfg, {"SOLUSDT": sym})["uses_kronos"] is True


def test_kronos_run_json_masks_its_trades_and_per_symbol_numbers():
    """Epoch-2 rule (3): the Kronos search split lies inside every other recipe's validation split (spec §2.1), so a
    Kronos run JSON carries pooled numbers only, like validation: no search trades, no per-symbol summaries — masked
    and opened alike (the controller's holdout record pools the trades in memory)."""
    kr = parse_recipe(_raw())
    opens = [1759276800000, 1769904000000, 1780272000000]           # 2025-10-01, 2026-02-01, 2026-06-01
    res = {"SOLUSDT": SymbolResult([_trade(t) for t in opens], {"ARMED": 3})}
    for opened in (False, True):
        rk = run_result(kr, RunConfig("15m"), res, open_holdout=opened)
        assert list(rk) == ["recipe", "hash", "entry_tf", "costs", "fill_rule", "uses_kronos", "splits",
                            "search_trades", "per_symbol", "funnel"]
        assert rk["search_trades"] == [] and rk["per_symbol"] == {} and rk["funnel"] == {"ARMED": 3}
        assert (rk["splits"]["search"]["n"], rk["splits"]["validation"]["n"]) == (1, 1)
        assert ("holdout" in rk["splits"]) is opened and (not opened or rk["splits"]["holdout"]["n"] == 1)
        assert not any(str(t) in json.dumps(rk) for t in opens)


def test_search_net_r_lists_the_search_trades_net_r_in_open_time_order():
    """Fix round (Kronos track, finding 1): the gate sidecar's list is the net R of the run's search-split trades,
    floats only, in open-time order across symbols — the same list a plain run's ``search_trades`` give the bootstrap;
    a Kronos recipe is split on KRONOS_SPLITS."""
    kr, base = parse_recipe(_raw()), load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    t = lambda sym, open_t, r: dataclasses.replace(_trade(open_t), symbol=sym, r=r)
    sol = [t("SOLUSDT", 1717200000000, 0.7), t("SOLUSDT", 1759276800000, 1.0), t("SOLUSDT", 1761955200000, 0.5)]
    xrp = [t("XRPUSDT", T0 + 14 * 86_400_000, -1.0), t("XRPUSDT", 1769904000000, 2.0)]   # 2025-09-15, 2026-02-01
    res = {"SOLUSDT": SymbolResult(sol, {}), "XRPUSDT": SymbolResult(xrp, {})}
    cfg = RunConfig("15m")
    nets = search_net_r(kr, cfg, res)
    assert nets == [x.r - cost_r(x, "fills") for x in (xrp[0], sol[1], sol[2])]   # 2024 and 2026-02 trades left out
    assert all(type(x) is float for x in nets)
    assert sum(nets) / len(nets) == pytest.approx(run_result(kr, cfg, res)["splits"]["search"]["net_avg_r"])
    assert search_net_r(base, cfg, res) == [x["net_r"] for x in run_result(base, cfg, res)["search_trades"]]


# ---- the real model ------------------------------------------------------------------------------------------------

@pytest.mark.slow
def test_real_kronos_forecast_on_synthetic_bars():
    pytest.importorskip("torch", reason="the optional `kronos` extra (torch) is not installed")
    ctx, kf = _bars(300), KronosForecaster()
    a = kf.predict_close("SYN", "1h", ctx, 8, 1, 7)
    b = kf.predict_close("SYN", "1h", ctx, 8, 1, 7)                # torch.manual_seed before every predict
    last = float(ctx["close"].iloc[-1])
    assert math.isfinite(a) and a == b and 0.5 * last < a < 1.5 * last
