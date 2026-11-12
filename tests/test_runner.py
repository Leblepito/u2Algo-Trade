import http.client
import json
import logging
import math
import socket
import urllib.error
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pytest

from u2algo.data import klines
from u2algo.engine.core import RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.recipe import load_recipe
from u2algo.runner import __main__ as cli
from u2algo.runner import notify, paper, state
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
DAY = 86_400_000
TF = "15m"
TF15 = TF_MS[TF]
MAR1, JUL1 = 1772323200000, 1782864000000            # 2026-03-01, 2026-07-01: the 15m fixture span
SYMS = ("SOLUSDT", "XRPUSDT")
REC = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")  # most trades on the fixture (SOL 15, XRP 7 at 15m)
CFG = RunConfig(entry_tf=TF)                          # the runner's model: gate fill rule (through)
WAKE = paper.WAKE_DELAY_MS


@lru_cache(maxsize=None)
def _frame(symbol, iv):
    return pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")


def _full(symbol):
    return {iv: _frame(symbol, iv) for iv in required_intervals(REC, TF)}


@lru_cache(maxsize=None)
def _full_run(symbol):
    return run_symbol(REC, CFG, _full(symbol), symbol)


def fixture_loader(now_ms, lag=0):
    """Fake ``klines.load``: the fixture bars in [start, end) closed by ``now_ms``; ``lag`` drops the last ``lag``
    entry-TF bars (the exchange has not published them yet)."""
    def load(symbol, interval, start_ms, end_ms):
        df = _frame(symbol, interval)
        df = df[(df.index >= start_ms) & (df.index < end_ms) & (df.index + TF_MS[interval] <= now_ms)]
        return df.iloc[:-lag] if lag and interval == TF else df
    return load


class Inbox:
    def __init__(self, fail=False):
        self.texts, self.fail = [], fail

    def send(self, text):
        self.texts.append(text)
        if self.fail:
            raise RuntimeError("telegram down")


def _ids(events):
    return [e["id"] for e in events]


def _trade_key(d):
    return (d["open_t"], d["dir"], d["entry"], d["sl"], d["tp1"], d["tp2"], d["r"], d["close_t"])


# --- engine events -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", SYMS)
def test_engine_events_follow_each_trade(symbol):
    res = _full_run(symbol)
    ev = res.events
    assert res.trades and [e["t"] for e in ev] == sorted(e["t"] for e in ev)
    fills = [e for e in ev if e["kind"] == "FILLED"]
    closes = [e for e in ev if e["kind"] == "CLOSED"]
    assert len(fills) - len(res.trades) in (0, 1)                   # + the position still open at the last bar
    assert [(e["t"], e["open_t"], e["dir"], e["entry"], e["sl"], e["tp1"], e["tp2"]) for e in fills[:len(res.trades)]] \
        == [(t.open_t, t.open_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2)
            for t in res.trades]
    assert [{k: v for k, v in e.items() if k not in ("kind", "t")} for e in closes] == [t.to_dict() for t in res.trades]
    assert all(e["t"] == e["close_t"] for e in closes)
    tp1 = [e for e in ev if e["kind"] == "TP1"]
    open_t = {t.open_t: t for t in res.trades}
    assert {e["open_t"] for e in tp1 if e["open_t"] in open_t} == {t.open_t for t in res.trades if len(t.legs) == 2}
    assert all(open_t[e["open_t"]].open_t < e["t"] <= open_t[e["open_t"]].close_t for e in tp1 if e["open_t"] in open_t)
    assert all(e["sl"] == open_t[e["open_t"]].entry for e in tp1 if e["open_t"] in open_t)   # stop to break-even
    assert sum(e["kind"] == "ARMED" for e in ev) == res.funnel["ARMED"]
    json.dumps(ev, allow_nan=False)                                 # JSON-ready (tp2 None when single target)


def test_engine_reports_the_position_still_open_at_the_last_bar():
    full = _full_run("SOLUSDT")
    tr = next(t for t in full.trades if t.close_t > t.open_t)
    cut = tr.open_t + TF15                                          # data ends with the fill bar
    res = run_symbol(REC, CFG, {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in _full("SOLUSDT").items()}, "SOLUSDT")
    assert tr.open_t not in {t.open_t for t in res.trades}
    assert [e for e in res.events if e["kind"] == "FILLED"][-1]["t"] == tr.open_t
    assert not [e for e in res.events if e["kind"] == "CLOSED" and e["open_t"] == tr.open_t]


# --- paper.step: a replay of the fixture wake by wake ---------------------------------------------------------------

@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    """Wakes every 4 days and right after each trade's fill bar (so FILLED and CLOSED fall in different wakes), from
    2 days into the fixture to its end; the 30-day window slides past the fixture start after ~40 days."""
    store = state.Store(tmp_path_factory.mktemp("paper") / "paper.sqlite")
    inbox = Inbox()
    trades = [t for s in SYMS for t in _full_run(s).trades]
    nows = sorted({MAR1 + 2 * DAY + k * 4 * DAY + WAKE for k in range(30)}
                  | {t.open_t + TF15 + WAKE for t in trades} | {JUL1 + WAKE})
    wakes = []
    for now in nows:
        wakes.append((now, paper.step(REC, TF, list(SYMS), now, store, inbox, fixture_loader(now))))
    yield {"store": store, "inbox": inbox, "wakes": wakes, "first_mark": nows[0] // TF15 * TF15 - TF15}
    store.close()


def test_the_window_slides_past_the_fixture_start(replay):
    assert replay["wakes"][-1][0] - (paper.WINDOW_DAYS + paper.WARMUP_DAYS[TF]) * DAY > MAR1 + 60 * DAY


def test_first_wake_is_a_silent_baseline(replay):
    assert replay["wakes"][0][1] == []


@pytest.mark.parametrize("symbol", SYMS)
def test_paper_events_equal_the_full_replay(replay, symbol):
    got = [e for _, out in replay["wakes"] for e in out if e["symbol"] == symbol]
    want, seen = [], set()
    for e in _full_run(symbol).events:                             # first event per id, after the baseline wake
        eid = f"{symbol}:{e['kind']}:{e['t']}:{e['dir']}"
        if e["t"] > replay["first_mark"] and eid not in seen:
            seen.add(eid)
            want.append({"id": eid, "symbol": symbol, **e})
    assert got == want
    assert {e["kind"] for e in got} == {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}


@pytest.mark.parametrize("symbol", SYMS)
def test_closed_paper_positions_equal_the_full_replay_trades(replay, symbol):
    rows = [p for p in replay["store"].positions() if p["symbol"] == symbol and p["status"] == "closed"]
    want = [t.to_dict() for t in _full_run(symbol).trades]
    assert len(want) >= 7 and [_trade_key(p) for p in rows] == [_trade_key(d) for d in want]
    assert all(p["id"] == f"{symbol}:{p['open_t']}:{p['dir']}" for p in rows)


def test_each_trade_is_filled_and_closed_exactly_once(replay):
    out = [e for _, o in replay["wakes"] for e in o]
    assert len(_ids(out)) == len(set(_ids(out)))
    n_trades = sum(len(_full_run(s).trades) for s in SYMS)
    assert sum(e["kind"] == "CLOSED" for e in out) == n_trades
    wake_of = {e["id"]: k for k, (_, o) in enumerate(replay["wakes"]) for e in o}
    split = [e for e in out if e["kind"] == "CLOSED"
             and wake_of[f"{e['symbol']}:FILLED:{e['open_t']}:{e['dir']}"] < wake_of[e["id"]]]
    assert len(split) >= 10                                         # the lifecycle spans wakes, not a single replay


def test_the_store_holds_every_emitted_event(replay):
    out = [e for _, o in replay["wakes"] for e in o]
    stored = {e["id"]: e for e in replay["store"].events()}
    assert all(stored[e["id"]] == e for e in out)


def test_notifier_receives_one_message_per_event(replay):
    out = [e for _, o in replay["wakes"] for e in o]
    assert replay["inbox"].texts == [paper.text(e, REC.name, TF) for e in out]


def test_restart_on_the_same_file_emits_nothing_new(tmp_path):
    tr = next(t for t in _full_run("SOLUSDT").trades if t.close_t > t.open_t + TF15)
    nows = [tr.open_t - DAY, tr.open_t + TF15 + WAKE, tr.close_t + WAKE, tr.close_t + TF15 + WAKE, tr.close_t + DAY]

    def run(store, sub, inbox):
        return [e for now in sub for e in paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now))]

    a = state.Store(tmp_path / "continuous.sqlite")
    want = run(a, nows, Inbox())
    a.close()
    first = state.Store(tmp_path / "paper.sqlite")
    got = run(first, nows[:3], Inbox())
    first.close()
    again = state.Store(tmp_path / "paper.sqlite")                  # restart: a new store on the same file
    inbox = Inbox()
    assert run(again, [nows[2]], inbox) == [] and inbox.texts == []
    got += run(again, nows[3:], inbox)
    again.close()
    assert got == want and {e["kind"] for e in got} >= {"FILLED", "CLOSED"}


def test_a_late_entry_bar_is_emitted_at_the_next_wake(tmp_path):
    tr = _full_run("SOLUSDT").trades[1]
    store, inbox = state.Store(tmp_path / "paper.sqlite"), Inbox()
    paper.step(REC, TF, ["SOLUSDT"], tr.open_t - DAY, store, inbox, fixture_loader(tr.open_t - DAY))   # baseline
    now = tr.open_t + TF15 + WAKE                                   # the fill bar has just closed ...
    late = paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now, lag=1))   # ... but is missing
    assert f"SOLUSDT:FILLED:{tr.open_t}:{tr.dir}" not in _ids(late)
    assert store.mark("SOLUSDT") == tr.open_t - TF15
    later = paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now))
    assert f"SOLUSDT:FILLED:{tr.open_t}:{tr.dir}" in _ids(later)
    assert store.mark("SOLUSDT") == tr.open_t
    store.close()


def test_an_old_bar_replayed_differently_by_a_later_window_is_not_news(tmp_path, monkeypatch):
    # the window start moves every wake, so a later replay may see an already-replayed bar differently (a distant
    # drift): what it reports there is not emitted, only bars after the mark are
    tr = _full_run("SOLUSDT").trades[1]
    store, inbox = state.Store(tmp_path / "paper.sqlite"), Inbox()
    paper.step(REC, TF, ["SOLUSDT"], tr.open_t - DAY, store, inbox, fixture_loader(tr.open_t - DAY))   # baseline
    mark = store.mark("SOLUSDT")
    real = paper.run_symbol
    drift = [{"kind": "ARMED", "t": mark - 8 * TF15, "dir": 1, "limit": 1.0, "sl": 0.9, "tp1": 1.2, "tp2": None,
              "src": "choch_ob"},
             {"kind": "CLOSED", "t": mark, "dir": -1, "open_t": mark - 4 * TF15, "entry": 1.0, "sl": 1.1, "tp1": 0.8,
              "tp2": None, "r": -1.0, "why": "SL", "close_t": mark}]

    def drifted(*a, **k):
        res = real(*a, **k)
        return SymbolResult(res.trades, res.funnel, drift + res.events)

    monkeypatch.setattr(paper, "run_symbol", drifted)
    now = tr.close_t + TF15 + WAKE
    out = paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now))
    assert out and all(e["t"] > mark for e in out)
    assert not {f"SOLUSDT:{e['kind']}:{e['t']}:{e['dir']}" for e in drift} & {e["id"] for e in store.events()}
    assert len(inbox.texts) == len(out)
    store.close()


def test_first_wake_records_the_window_without_notifying(tmp_path):
    full = _full_run("SOLUSDT")
    now = full.trades[3].close_t + TF15 + WAKE
    store, inbox = state.Store(tmp_path / "paper.sqlite"), Inbox()
    assert paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now)) == [] and inbox.texts == []
    cut = now // TF15 * TF15
    hist = store.events("SOLUSDT")
    assert hist and all(cut - paper.WINDOW_DAYS * DAY <= e["t"] < cut for e in hist)
    closed = [p for p in store.positions() if p["status"] == "closed"]
    assert len(closed) >= 4 and [_trade_key(p) for p in closed] == [
        _trade_key(t.to_dict()) for t in full.trades if cut - paper.WINDOW_DAYS * DAY <= t.close_t < cut]
    assert store.mark("SOLUSDT") == cut - TF15
    assert paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now)) == []
    store.close()


def test_window_is_the_last_30_days_plus_warmup_of_closed_bars(tmp_path, monkeypatch):
    rec = load_recipe(ROOT / "recipes" / "wick_4h.yaml")
    now = MAR1 + 70 * DAY + 2 * 3_600_000 + 7 * 60_000             # 02:07 UTC: the 00:00 4h bar is still open
    cut = now // TF15 * TF15
    calls, seen = [], {}

    def spy(recipe, cfg, data, symbol="", forecaster=None):
        seen.update(data)
        return SymbolResult()

    monkeypatch.setattr(paper, "run_symbol", spy)
    unclosed = lambda s, iv, lo, hi: (calls.append((s, iv, lo, hi)) or _frame(s, iv))   # the whole fixture
    store = state.Store(tmp_path / "paper.sqlite")
    paper.step(rec, TF, ["SOLUSDT"], now, store, Inbox(), unclosed)
    store.close()
    lo = cut - paper.WINDOW_DAYS * DAY
    assert paper.WINDOW_DAYS == 30
    assert calls == [("SOLUSDT", iv, lo - paper.WARMUP_DAYS[iv] * DAY, cut) for iv in ("15m", "4h", "1d")]
    for iv, df in seen.items():
        assert df.index[0] >= lo - paper.WARMUP_DAYS[iv] * DAY and df.index[-1] + TF_MS[iv] <= cut, iv
    assert seen["4h"].index[-1] == cut - 2 * 3_600_000 - TF_MS["4h"]     # 20:00 bar, closed at 00:00


def test_a_failing_symbol_does_not_stop_the_others(tmp_path, caplog):
    tr = _full_run("SOLUSDT").trades[1]
    store, inbox = state.Store(tmp_path / "paper.sqlite"), Inbox()
    good = fixture_loader(tr.open_t - DAY)

    def flaky(symbol, *a):
        if symbol == "XRPUSDT":
            raise urllib.error.URLError("no route")
        return good(symbol, *a)

    with caplog.at_level(logging.ERROR, logger="u2algo.runner"):
        paper.step(REC, TF, ["XRPUSDT", "SOLUSDT"], tr.open_t - DAY, store, inbox, flaky)
    assert store.mark("XRPUSDT") is None and store.mark("SOLUSDT") is not None
    assert "XRPUSDT" in caplog.text and "no route" in caplog.text
    store.close()


def test_a_failed_notification_is_logged_and_the_event_kept(tmp_path, caplog):
    tr = _full_run("SOLUSDT").trades[1]
    store, inbox = state.Store(tmp_path / "paper.sqlite"), Inbox(fail=True)
    paper.step(REC, TF, ["SOLUSDT"], tr.open_t - DAY, store, inbox, fixture_loader(tr.open_t - DAY))
    now = tr.close_t + TF15 + WAKE
    with caplog.at_level(logging.WARNING, logger="u2algo.runner"):
        out = paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now))
    assert out and len(inbox.texts) == len(out) and "telegram down" in caplog.text
    assert set(_ids(out)) <= {e["id"] for e in store.events()}
    assert paper.step(REC, TF, ["SOLUSDT"], now, store, inbox, fixture_loader(now)) == []
    store.close()


def test_event_texts_name_the_setup():
    ev = {"id": "SOLUSDT:CLOSED:1772323200000:-1", "symbol": "SOLUSDT", "kind": "CLOSED", "t": 1772323200000, "dir": -1,
          "open_t": 1772319600000, "entry": 89.13, "r": 1.8702, "why": "TP2"}
    msg = paper.text(ev, "sweep_1h", "15m")
    assert all(s in msg for s in ("sweep_1h", "15m", "SOLUSDT", "SHORT", "CLOSED", "+1.87", "TP2", "2026-03-01 00:15"))
    armed = paper.text({"symbol": "XRPUSDT", "kind": "ARMED", "t": MAR1, "dir": 1, "limit": 1.4225, "sl": 1.41,
                        "tp1": 1.45, "tp2": None, "src": "choch_ob"}, "sweep_1h", "15m")
    assert all(s in armed for s in ("LONG", "ARMED", "1.4225", "1.41", "1.45"))


@pytest.mark.parametrize("now, wake", [
    (MAR1, MAR1 + WAKE),                                            # on the boundary: this close + 15 s
    (MAR1 + WAKE - 1, MAR1 + WAKE),
    (MAR1 + WAKE, MAR1 + TF15 + WAKE),                              # just woke: the next close
    (MAR1 + 7 * 60_000, MAR1 + TF15 + WAKE),
])
def test_next_wake_is_the_entry_tf_close_plus_15_s(now, wake):
    assert paper.next_wake(now, TF) == wake
    assert paper.next_wake(now, "3m") % TF_MS["3m"] == WAKE


# --- notifiers ---------------------------------------------------------------------------------------------------

def test_log_only_when_env_unset():
    assert isinstance(notify.from_env({}), notify.LogOnly)
    assert isinstance(notify.from_env({"TELEGRAM_BOT_TOKEN": "123:abc"}), notify.LogOnly)
    assert isinstance(notify.from_env({"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "42"}), notify.LogOnly)
    tg = notify.from_env({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "42"})
    assert isinstance(tg, notify.Telegram) and (tg.token, tg.chat_id) == ("123:abc", "42")


def test_log_only_logs_the_text(caplog):
    with caplog.at_level(logging.INFO, logger="u2algo.runner"):
        notify.LogOnly().send("hello paper")
    assert "hello paper" in caplog.text


class _Resp:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_telegram_posts_send_message(monkeypatch):
    sent = []
    monkeypatch.setattr(notify.urllib.request, "urlopen",
                        lambda req, timeout: sent.append((req, timeout)) or _Resp({"ok": True}))
    notify.Telegram("123:abc", "42").send("FILLED SOLUSDT")
    (req, timeout), = sent
    assert req.full_url == "https://api.telegram.org/bot123:abc/sendMessage" and req.get_method() == "POST"
    assert json.loads(req.data) == {"chat_id": "42", "text": "FILLED SOLUSDT"}
    assert req.get_header("Content-type") == "application/json" and timeout > 0


def test_telegram_errors_do_not_leak_the_token(monkeypatch):
    refused = _Resp({"ok": False, "description": "chat not found"})
    monkeypatch.setattr(notify.urllib.request, "urlopen", lambda req, timeout: refused)
    with pytest.raises(RuntimeError, match="chat not found") as e:
        notify.Telegram("123:secret", "42").send("x")
    assert "secret" not in str(e.value)

    def down(req, timeout):
        raise urllib.error.URLError(f"cannot reach {req.full_url}")

    monkeypatch.setattr(notify.urllib.request, "urlopen", down)
    with pytest.raises(RuntimeError) as e:
        notify.Telegram("123:secret", "42").send("x")
    assert "secret" not in str(e.value)


def test_env_values_are_stripped_and_blank_means_unset():
    tg = notify.from_env({"TELEGRAM_BOT_TOKEN": " 123:abc\n", "TELEGRAM_CHAT_ID": "42\r\n"})
    assert isinstance(tg, notify.Telegram) and (tg.token, tg.chat_id) == ("123:abc", "42")
    assert isinstance(notify.from_env({"TELEGRAM_BOT_TOKEN": " \n", "TELEGRAM_CHAT_ID": "42"}), notify.LogOnly)
    assert isinstance(notify.from_env({"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "\t "}), notify.LogOnly)


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("the test tried to open a connection")

    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.mark.parametrize("token", ["123:secret\n", "123:secret\r\n", "123:secret ", "\t123:secret"])
def test_a_token_with_control_characters_does_not_leak(no_network, token):
    # the real urlopen: http.client rejects the path with InvalidURL (an HTTPException) quoting the escaped URL
    with pytest.raises(RuntimeError, match="invalid request URL") as e:
        notify.Telegram(token, "42").send("x")
    assert "secret" not in str(e.value)


def test_http_client_errors_are_caught_and_the_escaped_token_redacted(monkeypatch):
    def broken(req, timeout):
        raise http.client.HTTPException(f"bad request {req.full_url!r}")

    monkeypatch.setattr(notify.urllib.request, "urlopen", broken)
    with pytest.raises(RuntimeError, match="HTTPException: bad request") as e:
        notify.Telegram("123:secret\n", "42").send("x")
    assert "secret" not in str(e.value) and "<token>" in str(e.value)


def test_a_failed_telegram_send_does_not_leak_the_token_into_the_log(tmp_path, caplog, no_network):
    tr = _full_run("SOLUSDT").trades[1]
    store, tg = state.Store(tmp_path / "paper.sqlite"), notify.Telegram("123:secret\n", "42")
    paper.step(REC, TF, ["SOLUSDT"], tr.open_t - DAY, store, tg, fixture_loader(tr.open_t - DAY))
    now = tr.close_t + TF15 + WAKE
    with caplog.at_level(logging.DEBUG, logger="u2algo.runner"):
        out = paper.step(REC, TF, ["SOLUSDT"], now, store, tg, fixture_loader(now))
    assert out and caplog.text.count("notification of") == len(out)
    assert "secret" not in caplog.text
    store.close()


# --- CLI ---------------------------------------------------------------------------------------------------------

def test_cli_once_runs_one_wake(tmp_path, monkeypatch):
    tr = _full_run("SOLUSDT").trades[1]
    now = tr.open_t + TF15 + WAKE
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(klines, "load", fixture_loader(now))
    monkeypatch.setattr(cli, "now_ms", lambda: now)
    args = ["--recipe", str(ROOT / "recipes" / "sweep_1h.yaml"), "--tf", TF, "--symbols", "SOLUSDT", "--once"]
    assert cli.main(args) == 0
    store = state.Store(tmp_path / "state" / "paper.sqlite")
    assert store.mark("SOLUSDT") == tr.open_t and store.events("SOLUSDT")
    store.close()


def test_cli_loop_wakes_at_start_then_at_each_close_plus_15_s(tmp_path, monkeypatch):
    # start 00:07 -> wake now; done 00:07:03 -> sleep to 00:15:15; wake 00:15:17; done 00:15:20 -> sleep to 00:30:15
    clock = iter([MAR1 + 7 * 60_000, MAR1 + 7 * 60_000 + 3_000, MAR1 + TF15 + WAKE + 2_000, MAR1 + TF15 + WAKE + 5_000])
    steps, sleeps = [], []
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setattr(cli, "now_ms", lambda: next(clock))
    monkeypatch.setattr(cli.paper, "step", lambda recipe, tf, symbols, now, *a: steps.append(now) or [])

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["--recipe", str(ROOT / "recipes" / "sweep_1h.yaml"), "--tf", TF]) == 0
    assert steps == [MAR1 + 7 * 60_000, MAR1 + TF15 + WAKE + 2_000]
    assert sleeps == [pytest.approx(492.0), pytest.approx(895.0)]


@pytest.mark.parametrize("args", [["--recipe", "recipes/sweep_1h.yaml", "--tf", "1h"],
                                  ["--recipe", "no/such.yaml", "--tf", "15m"]])
def test_cli_rejects_bad_arguments(args):
    with pytest.raises(SystemExit) as e:
        cli.main(args)
    assert e.value.code == 2
