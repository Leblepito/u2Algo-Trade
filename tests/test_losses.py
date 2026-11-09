import json
import os
import subprocess
import sys
from pathlib import Path
import pytest
from u2algo.research.losses import facts

ROOT = Path(__file__).resolve().parents[1]
D0, H, DAY = 1704067200000, 3_600_000, 86_400_000            # 2024-01-01 00:00 UTC (search split)


def _tr(symbol, dir, open_t, entry, sl, r, net_r, why, mae, mfe, bars, bias):
    return {"symbol": symbol, "dir": dir, "open_t": open_t, "close_t": open_t + bars * 900_000, "entry": entry,
            "sl": sl, "tp1": entry, "tp2": None, "r": r, "why": why, "legs": [[1.0, "taker"]], "src": "choch_ob",
            "mae_r": mae, "mfe_r": mfe, "bars_held": bars, "bias_1d": bias, "hour_utc": (open_t // H) % 24,
            "net_r": net_r}


TRADES = [
    _tr("SOLUSDT", 1, D0 + 2 * H, 100.0, 99.0, -1.0, -1.1, "SL", -1.2, 0.1, 3, 1),                 # never worked
    _tr("XRPUSDT", 1, D0 + 3 * H, 1.0, 0.998, -1.0, -1.4, "SL", -1.0, 1.2, 10, -1),                # reached 1R
    _tr("SOLUSDT", -1, D0 + DAY + 9 * H, 100.0, 100.4, 2.0, 1.9, "TP2", -0.3, 2.5, 20, -1),         # winner
    _tr("BTCUSDT", -1, D0 + DAY + 17 * H, 50000.0, 50300.0, 0.75, 0.7, "BE", -0.1, 1.6, 8, 0),      # winner
    _tr("BTCUSDT", 1, D0 + 2 * DAY + 12 * H, 50000.0, 48500.0, 0.02, -0.05, "MAX_HOLD", -0.4, 0.5, 40, 1),  # r<=0.05
    _tr("ETHUSDT", -1, D0 + 31 * DAY + 20 * H, 2000.0, 2010.0, -1.0, -1.1, "SL", -1.0, 0.0, 0, 0),  # never worked
]
FUNNEL = {"SEEN": 40, "ARMED": 9, "FILLED": 7, "RR_LT_MIN": 5}


def _run(trades=TRADES, **extra):
    return {"recipe": "wick_4h", "hash": "2f7ff8bf04e4", "entry_tf": "15m", "costs": "fills", "fill_rule": "through",
            "uses_kronos": False,
            "splits": {"search": {"n": len(trades)}, "validation": {"n": 3, "net_avg_r": 0.1}, **extra},
            "search_trades": trades, "per_symbol": {}, "funnel": FUNNEL}


def _stats(n, winners, losers, share, avg_r, avg_net_r, net_total_r):
    return {"n": n, "winners": winners, "losers": losers, "loss_share": share, "avg_r": pytest.approx(avg_r),
            "avg_net_r": pytest.approx(avg_net_r), "avg_cost_r": pytest.approx(avg_r - avg_net_r),
            "net_total_r": pytest.approx(net_total_r)}


def test_header_totals_and_funnel():
    f = facts(_run())
    assert f["run"] == {"recipe": "wick_4h", "hash": "2f7ff8bf04e4", "entry_tf": "15m", "costs": "fills",
                        "fill_rule": "through", "uses_kronos": False}
    assert f["all"] == _stats(6, 2, 4, 1.0, -0.23 / 6, -1.05 / 6, -1.05)
    assert f["funnel"] == FUNNEL
    assert set(f["definitions"]) >= {"winner", "loser", "loss_share"}


def test_by_why_and_by_dir():
    f = facts(_run())
    assert f["by_why"] == {"BE": _stats(1, 1, 0, 0.0, 0.75, 0.7, 0.7),
                           "MAX_HOLD": _stats(1, 0, 1, 0.25, 0.02, -0.05, -0.05),
                           "SL": _stats(3, 0, 3, 0.75, -1.0, -3.6 / 3, -3.6),
                           "TP2": _stats(1, 1, 0, 0.0, 2.0, 1.9, 1.9)}
    assert list(f["by_why"]) == sorted(f["by_why"])
    assert f["by_dir"] == {"long": _stats(3, 0, 3, 0.75, -1.98 / 3, -2.55 / 3, -2.55),
                           "short": _stats(3, 2, 1, 0.25, 1.75 / 3, 1.5 / 3, 1.5)}


def test_by_hour_bucket_and_bias_agreement():
    f = facts(_run())
    assert f["by_hour_utc"] == {"00-08": _stats(2, 0, 2, 0.5, -1.0, -1.25, -2.5),
                                "08-16": _stats(2, 1, 1, 0.25, 1.01, 0.925, 1.85),
                                "16-24": _stats(2, 1, 1, 0.25, -0.125, -0.2, -0.4)}
    assert f["by_bias_1d"] == {"with": _stats(3, 1, 2, 0.5, 0.34, 0.75 / 3, 0.75),
                               "against": _stats(1, 0, 1, 0.25, -1.0, -1.4, -1.4),
                               "none": _stats(2, 1, 1, 0.25, -0.125, -0.2, -0.4)}


def test_by_symbol_month_and_risk_pct():
    f = facts(_run())
    assert f["by_symbol"] == {"BTCUSDT": _stats(2, 1, 1, 0.25, 0.385, 0.325, 0.65),
                              "ETHUSDT": _stats(1, 0, 1, 0.25, -1.0, -1.1, -1.1),
                              "SOLUSDT": _stats(2, 1, 1, 0.25, 0.5, 0.4, 0.8),
                              "XRPUSDT": _stats(1, 0, 1, 0.25, -1.0, -1.4, -1.4)}
    assert f["by_month"] == {"2024-01": _stats(5, 2, 3, 0.75, 0.77 / 5, 0.05 / 5, 0.05),
                             "2024-02": _stats(1, 0, 1, 0.25, -1.0, -1.1, -1.1)}
    # risk % = |entry - sl| * 100 / entry; buckets include their lower edge (1.0 -> "1-2", 0.5 -> "0.5-1")
    assert f["by_risk_pct"] == {"<0.25": _stats(1, 0, 1, 0.25, -1.0, -1.4, -1.4),
                                "0.25-0.5": _stats(1, 1, 0, 0.0, 2.0, 1.9, 1.9),
                                "0.5-1": _stats(2, 1, 1, 0.25, -0.125, -0.2, -0.4),
                                "1-2": _stats(1, 0, 1, 0.25, -1.0, -1.1, -1.1),
                                ">=2": _stats(1, 0, 1, 0.25, 0.02, -0.05, -0.05)}


def test_excursion_bars_held_and_same_day_clusters():
    f = facts(_run())
    assert f["reached_1r_then_lost"] == {"losers": 1, "loss_share": 0.25}
    assert f["never_worked"] == {"losers": 2, "loss_share": 0.5}
    assert f["median_bars_held"] == {"winners": 14, "losers": 6.5}
    # losers of one UTC day and direction on >= 2 symbols: (2024-01-01, long) SOLUSDT + XRPUSDT
    assert f["same_day_multi_symbol_losers"] == {"groups": 1, "losers": 2, "loss_share": 0.5}


def test_empty_search_split_gives_zero_counts_and_null_averages():
    f = facts(_run(trades=[]))
    assert f["all"] == {"n": 0, "winners": 0, "losers": 0, "loss_share": None, "avg_r": None, "avg_net_r": None,
                        "avg_cost_r": None, "net_total_r": 0.0}
    assert f["by_dir"]["long"]["n"] == 0 and f["by_hour_utc"]["00-08"]["avg_r"] is None
    assert f["reached_1r_then_lost"] == {"losers": 0, "loss_share": None}
    assert f["median_bars_held"] == {"winners": None, "losers": None}


def test_refuses_holdout_runs_and_runs_without_the_trade_facts():
    with pytest.raises(ValueError, match="holdout"):
        facts(_run(holdout={"n": 1}))
    old = [{k: v for k, v in t.items() if k not in ("mae_r", "bars_held")} for t in TRADES]
    with pytest.raises(ValueError, match="mae_r.*bars_held|bars_held.*mae_r"):
        facts(_run(trades=old))
    with pytest.raises(ValueError, match="search_trades"):
        facts({k: v for k, v in _run().items() if k != "search_trades"})


def _cli(*args, cwd=ROOT):
    return subprocess.run([sys.executable, "-m", "u2algo", *map(str, args)], cwd=cwd,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def test_losses_cli_prints_the_facts_as_strict_json(tmp_path):
    run = tmp_path / "run.json"
    run.write_text(json.dumps(_run()), encoding="utf-8")
    p = _cli("losses", run)
    assert p.returncode == 0, p.stderr

    def no_nan(tok):
        raise ValueError(tok)
    assert json.loads(p.stdout, parse_constant=no_nan) == json.loads(json.dumps(facts(_run())))
    held = tmp_path / "held.json"
    held.write_text(json.dumps(_run(holdout={"n": 1})), encoding="utf-8")
    for bad in (held, tmp_path / "missing.json"):
        p = _cli("losses", bad)
        assert p.returncode == 2 and "Traceback" not in p.stderr and bad.name in p.stderr
