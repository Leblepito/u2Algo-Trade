"""Paper reports (plan C Task 2): the daily summary and the paper-vs-backtest drift report, on the fixture data."""
import shutil
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pytest

from u2algo.__main__ import DEFAULT_START, _date_ms
from u2algo.data import klines
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.engine.metrics import summarize
from u2algo.engine.positions import Trade
from u2algo.engine.worker import D1_WARMUP_MS
from u2algo.recipe import load_recipe
from u2algo.runner import __main__ as cli
from u2algo.runner import paper, report, state
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
DAY = 86_400_000
HOUR = 3_600_000
TF = "15m"
TF15 = TF_MS[TF]
MAR1, JUL1 = 1772323200000, 1782864000000            # 2026-03-01, 2026-07-01: the 15m fixture span
JUN8, JUN18 = _date_ms("2026-06-08"), _date_ms("2026-06-18")
SYMS = ("SOLUSDT", "XRPUSDT")
REC_PATH = ROOT / "recipes" / "sweep_1h.yaml"
REC = load_recipe(REC_PATH)                          # SOL 15, XRP 7 trades at 15m on the fixture
CFG = RunConfig(entry_tf=TF)
WAKE = paper.WAKE_DELAY_MS
SUMMARY = ("n", "wins", "win_rate", "total_r", "avg_r", "net_avg_r", "net_total_r")


@lru_cache(maxsize=None)
def _frame(symbol, iv):
    return pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")


@lru_cache(maxsize=None)
def _full_run(symbol):
    return run_symbol(REC, CFG, {iv: _frame(symbol, iv) for iv in required_intervals(REC, TF)}, symbol)


def fixture_loader(now_ms):
    """Fake ``klines.load``: the fixture bars in [start, end) closed by ``now_ms``."""
    def load(symbol, interval, start_ms, end_ms):
        df = _frame(symbol, interval)
        return df[(df.index >= start_ms) & (df.index < end_ms) & (df.index + TF_MS[interval] <= now_ms)]
    return load


class Quiet:
    def send(self, text):
        pass


@pytest.fixture(scope="module")
def paper_db(tmp_path_factory):
    """The fixture as the paper runner saw it: SOL + XRP, sweep_1h 15m, a wake every 4 days and one at the end."""
    path = tmp_path_factory.mktemp("paper") / "paper.sqlite"
    store = state.Store(path)
    for now in sorted({MAR1 + 2 * DAY + k * 4 * DAY + WAKE for k in range(30)} | {JUL1 + WAKE}):
        paper.step(REC, TF, list(SYMS), now, store, Quiet(), fixture_loader(now))
    store.close()
    return path


@pytest.fixture
def store(paper_db, tmp_path):
    """A private copy of the replayed paper state (a test may tamper with it)."""
    path = tmp_path / "paper.sqlite"
    shutil.copy(paper_db, path)
    s = state.Store(path)
    yield s
    s.close()


@pytest.fixture
def in_repo(paper_db, tmp_path, monkeypatch):
    """A working directory holding the replayed state at the runner's path ``state/paper.sqlite``."""
    (tmp_path / "state").mkdir()
    shutil.copy(paper_db, tmp_path / "state" / "paper.sqlite")
    monkeypatch.chdir(tmp_path)
    return tmp_path


# --- daily summary -----------------------------------------------------------------------------------------------

def test_daily_summarizes_the_closed_paper_trades_of_each_utc_day(store):
    trades = [t for s in SYMS for t in _full_run(s).trades]
    days = sorted({t.close_t // DAY * DAY for t in trades})
    assert len(days) >= 15
    for day in days:
        want = sorted((t for t in trades if day <= t.close_t < day + DAY), key=lambda t: (t.close_t, t.symbol))
        rep = report.daily(store, day)
        assert rep["day"] == day
        assert [t.to_dict() for t in rep["trades"]] == [t.to_dict() for t in want]
        assert {k: rep[k] for k in SUMMARY} == pytest.approx(summarize(want, "fills"))
    jun8 = report.daily(store, JUN8)                                # SOL and XRP each stopped out that day
    assert jun8["n"] == 2 and {t.symbol for t in jun8["trades"]} == set(SYMS) and jun8["wins"] == 0


def test_daily_of_a_day_without_closed_trades(store):
    rep = report.daily(store, JUL1 - 3 * DAY)
    assert rep["n"] == 0 and rep["trades"] == [] and rep["net_total_r"] == 0
    assert "no closed paper trades" in report.daily_text(rep)


def _closed(symbol, d, open_t, close_t, entry, sl, r, why, legs):
    trade = Trade(symbol, d, open_t, close_t, entry, sl, entry + 2 * (entry - sl), float("nan"), r, why, legs,
                  "choch_ob", min(r, 0.0), max(r, 0.0), (close_t - open_t) // TF15, 0, (open_t // HOUR) % 24)
    return {"id": state.event_id(symbol, "CLOSED", close_t, d), "symbol": symbol, "kind": "CLOSED", "t": close_t,
            **trade.to_dict()}


def test_daily_takes_the_day_of_the_exit_bar_and_nets_fills_costs(tmp_path):
    day = _date_ms("2026-06-12")
    first = _closed("SOLUSDT", 1, day - 2 * HOUR, day, 100.0, 99.0, 2.0, "TP1", [(1.0, "maker")])
    last = _closed("XRPUSDT", -1, day + 20 * HOUR, day + DAY - TF15, 50.0, 51.0, -1.0, "SL", [(1.0, "taker")])
    before = _closed("SOLUSDT", 1, day - 5 * HOUR, day - TF15, 100.0, 99.0, -1.0, "SL", [(1.0, "taker")])
    after = _closed("XRPUSDT", 1, day + 22 * HOUR, day + DAY, 50.0, 49.0, -1.0, "SL", [(1.0, "taker")])
    filled = {"id": state.event_id("SOLUSDT", "FILLED", day + HOUR, 1), "symbol": "SOLUSDT", "kind": "FILLED",
              "t": day + HOUR, "dir": 1, "open_t": day + HOUR, "entry": 101.0, "sl": 100.0, "tp1": 103.0, "tp2": None,
              "src": "choch_ob"}
    store = state.Store(tmp_path / "paper.sqlite")
    store.record("SOLUSDT", [before, first, filled], day + HOUR)
    store.record("XRPUSDT", [last, after], day + DAY)
    rep = report.daily(store, day)
    store.close()
    assert [(t.symbol, t.close_t) for t in rep["trades"]] == [("SOLUSDT", day), ("XRPUSDT", day + DAY - TF15)]
    # fills costs: maker entry 0.0002 + maker TP 0.0002 on 100 / 1 risk; maker entry + taker 0.0005 + slip 0.0002 on 50
    assert (rep["n"], rep["wins"], rep["avg_r"]) == (2, 1, 0.5)
    assert rep["net_total_r"] == pytest.approx(2.0 - 0.04 - 1.0 - 0.045)
    text = report.daily_text(rep)
    assert all(s in text for s in ("2026-06-12", "n 2", "wins 1", "+0.5000", "+0.9150", "fills", "SOLUSDT", "XRPUSDT",
                                   "TP1", "SL", "+1.9600", "-1.0450"))


# --- drift report ------------------------------------------------------------------------------------------------

def test_drift_finds_nothing_when_paper_followed_the_backtest(store):
    rows = report.drift(REC, TF, list(SYMS), 60, store, fixture_loader(JUL1 + WAKE))
    assert [r["symbol"] for r in rows] == list(SYMS)
    for row in rows:
        assert row["error"] is None and row["mark"] == JUL1 - TF15
        assert (row["start"], row["end"]) == (JUL1 - 60 * DAY, JUL1)            # the 60 days before the paper mark
        n = sum(t.open_t >= row["start"] for t in _full_run(row["symbol"]).trades)
        assert n >= 4 and row["paper"] == row["backtest"] == row["matched"] == n and row["mismatches"] == []
    text = report.drift_text(rows, REC.name, TF, 60)
    assert all(s in text for s in ("sweep_1h", "15m", "60 days", DEFAULT_START, "matched 9", "mismatches 0"))


def test_drift_lists_each_mismatch(store):
    pos = [p for p in store.positions() if p["symbol"] == "SOLUSDT" and p["open_t"] >= JUL1 - 60 * DAY]
    assert len(pos) >= 4 and all(p["status"] == "closed" for p in pos)
    changed, stuck, lost = pos[:3]
    fake = JUL1 - 2 * DAY
    with store.db:                                                  # the paper state drifts from the backtest
        store.db.execute("UPDATE positions SET r = r + 0.5 WHERE id = ?", (changed["id"],))
        store.db.execute("UPDATE positions SET status = 'open', r = NULL, close_t = NULL WHERE id = ?", (stuck["id"],))
        store.db.execute("DELETE FROM positions WHERE id = ?", (lost["id"],))
        store.db.execute("INSERT INTO positions VALUES (?, 'SOLUSDT', 1, ?, 10.0, 9.0, 12.0, NULL, 'closed', 2.0, ?)",
                         (state.position_id("SOLUSDT", fake, 1), fake, fake + 4 * TF15))
    row, = report.drift(REC, TF, ["SOLUSDT"], 60, store, fixture_loader(JUL1 + WAKE))
    assert (row["paper"], row["backtest"], row["matched"]) == (len(pos), len(pos), len(pos) - 3)
    got = {m["open_t"]: (m["what"], m["fields"]) for m in row["mismatches"]}
    assert got == {changed["open_t"]: ("differs", {"r": (changed["r"] + 0.5, changed["r"])}),
                   stuck["open_t"]: ("differs", {"status": ("open", "closed"), "r": (None, stuck["r"]),
                                                 "close_t": (None, stuck["close_t"])}),
                   lost["open_t"]: ("backtest only", {}),
                   fake: ("paper only", {})}
    assert [m["open_t"] for m in row["mismatches"]] == sorted(got)
    assert all(m["symbol"] == "SOLUSDT" and m["dir"] in (1, -1) for m in row["mismatches"])
    lines = report.drift_text([row], REC.name, TF, 60).splitlines()
    assert sum("differs" in s for s in lines) == 2 and sum("backtest only" in s for s in lines) == 1
    assert sum("paper only" in s for s in lines) == 1 and any("mismatches 4" in s for s in lines)
    assert any("status open / closed" in s for s in lines)


def test_drift_ends_at_the_paper_mark_and_compares_open_positions(tmp_path):
    # the runner woke once at 2026-06-18 12:00 and stopped: its SOL position of 06-17 22:15 is still open there
    now = JUN18 + 12 * HOUR + WAKE
    store = state.Store(tmp_path / "paper.sqlite")
    paper.step(REC, TF, ["SOLUSDT"], now, store, Quiet(), fixture_loader(now))
    end = JUN18 + 12 * HOUR
    assert store.mark("SOLUSDT") == end - TF15
    calls = []

    def everything(symbol, iv, lo, hi):                             # the fixture past the paper mark too
        calls.append((symbol, iv, lo, hi))
        return _frame(symbol, iv)

    row, = report.drift(REC, TF, ["SOLUSDT"], 30, store, everything)
    first = _date_ms(DEFAULT_START)                                 # the research backtests' first day
    assert calls == [("SOLUSDT", iv, first - (D1_WARMUP_MS if iv == "1d" else 0), end)
                     for iv in required_intervals(REC, TF)]
    assert (row["start"], row["end"]) == (end - 30 * DAY, end)
    still_open = [p for p in store.positions() if p["status"] == "open"]
    assert len(still_open) == 1 and still_open[0]["open_t"] >= row["start"]
    assert row["mismatches"] == [] and row["matched"] == row["paper"] == 5
    store.close()


def test_drift_reports_symbols_without_paper_state_and_survives_a_failed_replay(store):
    good = fixture_loader(JUL1 + WAKE)

    def flaky(symbol, *a):
        if symbol == "XRPUSDT":
            raise RuntimeError("no route")
        return good(symbol, *a)

    rows = report.drift(REC, TF, ["BTCUSDT", "XRPUSDT", "SOLUSDT"], 60, store, flaky)
    assert [r["symbol"] for r in rows] == ["BTCUSDT", "XRPUSDT", "SOLUSDT"]
    assert rows[0]["mark"] is None and rows[0]["error"] is None
    assert "no route" in rows[1]["error"] and rows[2]["error"] is None and rows[2]["matched"] >= 4
    text = report.drift_text(rows, REC.name, TF, 60)
    assert "BTCUSDT: no paper state" in text and "XRPUSDT: backtest replay failed" in text and "no route" in text


# --- CLI ---------------------------------------------------------------------------------------------------------

def test_cli_daily_prints_the_summary_of_the_given_day(in_repo, capsys):
    assert cli.main(["report", "--daily", "--date", "2026-06-08"]) == 0
    out = capsys.readouterr().out
    assert all(s in out for s in ("2026-06-08", "n 2", "wins 0", "SOLUSDT", "XRPUSDT"))


def test_cli_daily_defaults_to_the_current_utc_day(in_repo, capsys, monkeypatch):
    monkeypatch.setattr(report, "now_ms", lambda: JUN8 + 23 * HOUR + 59 * 60_000)
    assert cli.main(["report", "--daily"]) == 0
    default = capsys.readouterr().out
    cli.main(["report", "--daily", "--date", "2026-06-08"])
    assert default == capsys.readouterr().out


def test_cli_drift_prints_the_report(in_repo, capsys, monkeypatch):
    monkeypatch.setattr(klines, "load", fixture_loader(JUL1 + WAKE))
    args = ["report", "--drift", "--days", "60", "--recipe", str(REC_PATH), "--tf", TF, "--symbols", "SOLUSDT,XRPUSDT"]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "matched 9" in out and "mismatches 0" in out


def test_cli_drift_exits_1_when_a_replay_fails(in_repo, capsys, monkeypatch):
    good = fixture_loader(JUL1 + WAKE)

    def flaky(symbol, *a, **k):
        if symbol == "XRPUSDT":
            raise RuntimeError("no route")
        return good(symbol, *a)

    monkeypatch.setattr(klines, "load", flaky)
    args = ["report", "--drift", "--recipe", str(REC_PATH), "--tf", TF, "--symbols", "SOLUSDT,XRPUSDT"]
    assert cli.main(args) == 1
    out = capsys.readouterr().out
    assert "SOLUSDT [" in out and "XRPUSDT: backtest replay failed" in out


def test_cli_drift_defaults_to_7_days(in_repo, capsys, monkeypatch):
    monkeypatch.setattr(klines, "load", fixture_loader(JUL1 + WAKE))
    assert cli.main(["report", "--drift", "--recipe", str(REC_PATH), "--tf", TF, "--symbols", "SOLUSDT"]) == 0
    assert "the last 7 days" in capsys.readouterr().out


@pytest.mark.parametrize("args", [
    ["report"],
    ["report", "--daily", "--drift"],
    ["report", "--drift", "--tf", "15m"],                           # --drift needs the recipe ...
    ["report", "--drift", "--recipe", "recipes/sweep_1h.yaml"],      # ... and the entry TF
    ["report", "--drift", "--recipe", "recipes/sweep_1h.yaml", "--tf", "1h"],
    ["report", "--drift", "--recipe", "no/such.yaml", "--tf", "15m"],
    ["report", "--drift", "--recipe", "recipes/sweep_1h.yaml", "--tf", "15m", "--days", "0"],
    ["report", "--daily", "--date", "2026-13-01"],
])
def test_cli_report_rejects_bad_arguments(in_repo, args):
    (in_repo / "recipes").mkdir()
    shutil.copy(REC_PATH, in_repo / "recipes" / "sweep_1h.yaml")
    with pytest.raises(SystemExit) as e:
        cli.main(args)
    assert e.value.code == 2


def test_cli_report_without_paper_state_fails_and_creates_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        cli.main(["report", "--daily"])
    assert e.value.code == 2 and not (tmp_path / "state").exists()


def test_the_runner_and_the_reports_share_the_state_path():
    assert cli.STATE == report.STATE == Path("state/paper.sqlite")


# --- forward summary ---------------------------------------------------------------------------------------------

def test_forward_counts_only_trades_filled_after_since_and_states_the_bar(tmp_path):
    start = _date_ms("2026-06-12") + 14 * HOUR                     # the runner started at 14:00 UTC
    history = _closed("SOLUSDT", 1, start - 12 * HOUR, start - 11 * HOUR, 100.0, 99.0, -1.0, "SL", [(1.0, "taker")])
    fwd_win = _closed("SOLUSDT", 1, start + HOUR, start + 3 * HOUR, 100.0, 99.0, 2.0, "TP1", [(1.0, "maker")])
    fwd_loss = _closed("XRPUSDT", -1, start + 2 * HOUR, start + 4 * HOUR, 50.0, 51.0, -1.0, "SL", [(1.0, "taker")])
    store = state.Store(tmp_path / "paper.sqlite")
    store.record("SOLUSDT", [history, fwd_win], start + 3 * HOUR)
    store.record("XRPUSDT", [fwd_loss], start + 4 * HOUR)
    rep = report.forward(store, start)
    store.close()
    assert [t.symbol for t in rep["trades"]] == ["SOLUSDT", "XRPUSDT"]
    assert (rep["n"], rep["wins"], rep["since"]) == (2, 1, start)
    assert rep["net_avg_r"] == pytest.approx((2.0 - 0.04 - 1.0 - 0.045) / 2)
    text = report.forward_text(rep)
    assert "2026-06-12 14:00" in text and "n 2" in text
    assert f"WAIT (n 2/{report.FORWARD_MIN_TRADES})" in text


def test_forward_verdict_after_the_minimum():
    assert report.forward_verdict(30, 0.01) == "net avg R > 0 at n >= 30: compare with the control arm"
    assert report.forward_verdict(30, 0.0) == "FAIL: net avg R <= 0 at n >= 30"
    assert report.forward_verdict(29, 1.0) == "WAIT (n 29/30)"


def test_forward_cli_needs_since_and_runs(in_repo, capsys):
    with pytest.raises(SystemExit):
        cli.main(["report", "--forward"])
    assert cli.main(["report", "--forward", "--since", "2026-06-08T00:00"]) == 0
    assert "paper forward since 2026-06-08 00:00 UTC" in capsys.readouterr().out
