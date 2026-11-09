import json
import math
from pathlib import Path
import pytest
from u2algo.engine.core import RunConfig, SymbolResult
from u2algo.engine.costs import cost_r
from u2algo.engine.metrics import run_result, summarize
from u2algo.engine.positions import Trade
from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research.splits import KRONOS_SPLITS, SPLITS, assign

ROOT = Path(__file__).resolve().parents[1]
S0, V0, H0, H1 = 1672531200000, 1751328000000, 1777593600000, 1794096000000


def _t(open_t, r=1.0, symbol="SOLUSDT", legs=((1.0, "taker"),)):
    return Trade(symbol, 1, open_t, open_t + 900_000, 100.0, 99.0, 102.0, math.nan, r, "SL", list(legs), "choch_ob",
                 mae_r=-1.0, mfe_r=0.0, bars_held=1, bias_1d=0, hour_utc=(open_t // 3_600_000) % 24)


def test_split_constants_are_the_plan_values():
    assert SPLITS == {"search": (S0, V0), "validation": (V0, H0), "holdout": (H0, H1)}
    assert KRONOS_SPLITS == {"search": (1756684800000, 1767225600000), "validation": (1767225600000, H0),
                             "holdout": (H0, H1)}


def test_summarize_counts_and_averages():
    s = summarize([_t(S0, 1.0), _t(S0 + 1, -1.0), _t(S0 + 2, 0.0)], "flat")
    assert list(s) == ["n", "wins", "win_rate", "total_r", "avg_r", "net_avg_r", "net_total_r"]
    assert (s["n"], s["wins"], s["avg_r"], s["total_r"]) == (3, 1, 0.0, 0.0)
    assert s["win_rate"] == pytest.approx(1 / 3)
    assert s["net_avg_r"] == pytest.approx(-0.12) and s["net_total_r"] == pytest.approx(-0.36)


def test_summarize_win_threshold_and_cost_model():
    s = summarize([_t(S0, 0.05), _t(S0 + 1, 0.0500001)], "fills")
    assert s["wins"] == 1
    assert s["net_avg_r"] == pytest.approx(s["avg_r"] - 100 * 0.0009)


def test_summarize_empty_is_nan():
    s = summarize([], "fills")
    assert (s["n"], s["wins"], s["total_r"], s["net_total_r"]) == (0, 0, 0.0, 0.0)
    assert all(math.isnan(s[k]) for k in ("win_rate", "avg_r", "net_avg_r"))


def test_assign_by_open_time_and_holdout_mask():
    ts = [S0 - 1, S0, V0 - 1, V0, H0 - 1, H0, H1 - 1, H1]
    trades = [_t(x) for x in ts]
    masked = assign(trades, uses_kronos=False, open_holdout=False)
    assert set(masked) == {"search", "validation"}
    assert [t.open_t for t in masked["search"]] == [S0, V0 - 1]
    assert [t.open_t for t in masked["validation"]] == [V0, H0 - 1]
    opened = assign(trades, uses_kronos=False, open_holdout=True)
    assert [t.open_t for t in opened["holdout"]] == [H0, H1 - 1]          # 1794096000000 itself is outside
    assert opened["search"] == masked["search"] and opened["validation"] == masked["validation"]


def test_kronos_splits_drop_pre_september_2025():
    aug31, sep1, jan1 = 1756598400000, 1756684800000, 1767225600000
    out = assign([_t(S0), _t(aug31), _t(sep1), _t(jan1)], uses_kronos=True, open_holdout=False)
    assert [t.open_t for t in out["search"]] == [sep1]
    assert [t.open_t for t in out["validation"]] == [jan1]


def test_run_result_writes_search_trades_only():
    rec = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    sol = [_t(S0 + 11, 1.5), _t(V0 + 13, 2.0), _t(H0 + 17, 3.0)]
    xrp = [_t(S0 + 19, -1.0, "XRPUSDT", ((0.5, "maker"), (0.5, "taker"))), _t(V0 + 23, -1.0, "XRPUSDT")]
    results = {"XRPUSDT": SymbolResult(xrp, {"SEEN": 2, "ARMED": 1}), "SOLUSDT": SymbolResult(sol, {"SEEN": 3})}
    out = run_result(rec, RunConfig("15m"), results)
    assert list(out) == ["recipe", "hash", "entry_tf", "costs", "fill_rule", "uses_kronos", "splits",
                         "search_trades", "per_symbol", "funnel"]
    assert (out["recipe"], out["hash"], out["entry_tf"], out["costs"], out["fill_rule"], out["uses_kronos"]) == \
        ("sweep_1h", recipe_hash(rec), "15m", "fills", "through", False)
    assert set(out["splits"]) == {"search", "validation"}
    assert out["splits"]["search"] == summarize([sol[0], xrp[0]], "fills")
    assert out["splits"]["validation"]["n"] == 2
    assert [(d["symbol"], d["open_t"]) for d in out["search_trades"]] == [("SOLUSDT", S0 + 11), ("XRPUSDT", S0 + 19)]
    assert out["search_trades"][1]["net_r"] == pytest.approx(-1.0 - cost_r(xrp[0], "fills"))
    assert out["search_trades"][1]["legs"] == [[0.5, "maker"], [0.5, "taker"]] and out["search_trades"][0]["tp2"] is None
    assert list(out["per_symbol"]) == ["SOLUSDT", "XRPUSDT"]
    assert set(out["per_symbol"]["SOLUSDT"]) == {"search", "validation"}
    assert out["per_symbol"]["XRPUSDT"]["validation"]["n"] == 1
    assert out["funnel"] == {"SEEN": 5, "ARMED": 1}
    text = json.dumps(out)
    for hidden in (V0 + 13, V0 + 23, H0 + 17):                   # validation / holdout trades never leave memory
        assert str(hidden) not in text


def test_run_result_holdout_only_when_opened():
    rec = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    results = {"SOLUSDT": SymbolResult([_t(S0 + 11), _t(H0 + 17, 3.0)], {})}
    out = run_result(rec, RunConfig("15m", costs="flat", fill_rule="touch"), results, open_holdout=True)
    assert (out["costs"], out["fill_rule"]) == ("flat", "touch")
    assert out["splits"]["holdout"] == summarize([results["SOLUSDT"].trades[1]], "flat")
    assert out["per_symbol"]["SOLUSDT"]["holdout"]["n"] == 1
    assert str(H0 + 17) not in json.dumps(out)
