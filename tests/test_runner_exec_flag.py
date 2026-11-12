"""Plan D, Task 5: ``python -m u2algo.runner --exec {off,testnet}`` (the testnet executor in the runner loop).

- ``--exec testnet`` without the keys exits 2 naming the env vars; ``mainnet`` is not a choice; ``off`` is the default.
  Keys the exchange refuses and an account in hedge mode exit 2 at start too (Task 5 review), each refusal sent to the
  notifier; a ``prepare`` failure of one symbol is alerted and the runner starts (Task 5 re-review).
- With a ``FakeExchange`` injected (``cli.connect``): one wake on fixture data reconciles, hands its new events to
  ``on_events``, then reconciles again.
- Between wakes (Task 4 review amendment) the runner reconciles at most ``EXEC_POLL_S`` (30 s) apart, a failing poll
  is logged and retried, and an alert repeated on every poll reaches the notifier once per 15 min, a dead exchange's
  too (each of its errors quotes a newly signed URL). A slow wake reconciles inside its kline loads and notifications
  (Task 5 review).
- The paper events reach the executor at least once (Task 5 review): a cursor in ``paper.sqlite`` hands on again what a
  dead wake or a failed event left behind, and never a baseline's history.
- ``cancel-entries`` clears the resting entries of a stopped executor (Task 5 review).
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import pytest

from u2algo.data import klines
from u2algo.exec.exchange import KEY_ENV, SECRET_ENV, CcxtUsdm, ExchangeError, client_id
from u2algo.exec.executor import Executor
from u2algo.exec.fake import FakeExchange
from u2algo.exec.store import ExecStore
from u2algo.runner import __main__ as cli
from u2algo.runner import notify, paper, state
from u2algo.recipe import load_recipe
from u2algo.runner.state import event_id
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RECIPE = str(ROOT / "recipes" / "sweep_1h.yaml")      # no be_at_r / close_at_utc_h: the executor trades it
TF, SYM = "15m", "SOLUSDT"
TF15, WAKE, SEC, MIN = TF_MS[TF], paper.WAKE_DELAY_MS, 1_000, 60_000
MAR1 = 1772323200000                                   # 2026-03-01, the 15m fixture's first day
A_T, A_DIR, A_LIMIT = 1776348000000, -1, 85.79         # a fixture ARMED (sweep_1h, 15m): the only event of its bar


class Inbox:
    def __init__(self):
        self.texts: list[str] = []

    def send(self, text: str) -> None:
        self.texts.append(text)


class Clock:
    """The runner's clock and ``time.sleep``: a sleep moves the clock; ``stop_after`` wakes (``steps``: their times)
    end the loop (Ctrl+C on the next sleep)."""

    def __init__(self, t: int, stop_after: int = 2):
        self.t, self.steps, self.stop_after = t, [], stop_after

    def now(self) -> int:
        return self.t

    def sleep(self, s: float) -> None:
        if len(self.steps) >= self.stop_after:
            raise KeyboardInterrupt
        self.t += round(s * 1000)


def fixture_loader(now_ms):
    """Fake ``klines.load``: the fixture bars in [start, end) closed by ``now_ms``."""
    def load(symbol, interval, start_ms, end_ms):
        df = pd.read_parquet(DATA / f"{symbol}_{interval}.parquet")
        return df[(df.index >= start_ms) & (df.index < end_ms) & (df.index + TF_MS[interval] <= now_ms)]
    return load


def no_exchange(mode):
    raise AssertionError(f"connect({mode!r}) called")


@pytest.fixture
def run_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", KEY_ENV, SECRET_ENV):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


@pytest.fixture
def calls(monkeypatch):
    """Spy on the executor: ``(method, runner clock)`` per ``on_events`` / ``reconcile`` call, and the events."""
    seen = []

    def spy(name):
        real = getattr(Executor, name)

        def wrapped(self, *a):
            seen.append((name, cli.now_ms(), *a))
            return real(self, *a)
        return wrapped

    for name in ("on_events", "reconcile"):
        monkeypatch.setattr(Executor, name, spy(name))
    return seen


# --- the flag ----------------------------------------------------------------------------------------------------

def refusals(inbox: Inbox) -> list[str]:
    return [t for t in inbox.texts if t.startswith("[u2Algo testnet sweep_1h] refused to start: ")]


@pytest.mark.parametrize("env", [{}, {KEY_ENV: "k-123"}, {SECRET_ENV: "s-456"}])
def test_exec_testnet_without_keys_exits_2_naming_the_env_vars(run_dir, monkeypatch, capsys, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    inbox = Inbox()
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    monkeypatch.setattr(klines, "load", lambda *a: pytest.fail("a wake ran without keys"))
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"])
    err = capsys.readouterr().err
    assert e.value.code == 2
    assert KEY_ENV in err and SECRET_ENV in err and "Traceback" not in err
    assert "s-456" not in err and "k-123" not in err
    [alert] = refusals(inbox)                                # the reason reaches Telegram, not only the log
    assert KEY_ENV in alert and SECRET_ENV in alert and "s-456" not in alert and "k-123" not in alert
    assert not (run_dir / "state").exists()                  # refused before any state is touched


def test_exec_mainnet_is_not_an_accepted_choice(run_dir, monkeypatch, capsys):
    monkeypatch.setattr(cli, "connect", no_exchange)
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", RECIPE, "--tf", TF, "--once", "--exec", "mainnet"])
    assert e.value.code == 2 and "invalid choice: 'mainnet'" in capsys.readouterr().err


def test_exec_is_off_by_default_no_exchange_no_exec_state(run_dir, monkeypatch):
    monkeypatch.setattr(cli, "connect", no_exchange)
    monkeypatch.setattr(klines, "load", fixture_loader(A_T + WAKE))
    monkeypatch.setattr(cli, "now_ms", lambda: A_T + WAKE)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--once"]) == 0
    assert (run_dir / "state" / "paper.sqlite").exists() and not (run_dir / "state" / "exec.sqlite").exists()


def test_a_recipe_the_executor_cannot_follow_exits_2(run_dir, monkeypatch, capsys):
    src = (ROOT / "recipes" / "sweep_1h.yaml").read_text(encoding="utf-8")
    bad = run_dir / "bad.yaml"
    bad.write_text(src.replace("  max_hold_h: 36", "  max_hold_h: 36\n  close_at_utc_h: 20"), encoding="utf-8")
    inbox = Inbox()
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    monkeypatch.setattr(cli, "connect", lambda mode: FakeExchange())
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", str(bad), "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"])
    assert e.value.code == 2 and "close_at_utc_h" in capsys.readouterr().err
    assert [t for t in inbox.texts if "refused to start" in t and "close_at_utc_h" in t]


class RefusedKeys(FakeExchange):
    """Keys the exchange does not take (a typo, or keys from testnet.binancefuture.com): every private call fails."""

    def balance_usdt(self):
        raise ExchangeError("balance: AuthenticationError: binanceusdm {\"code\":-2015,\"msg\":\"Invalid API-key\"}")


class PrepareRefused(FakeExchange):
    """``prepare`` fails on the symbols in ``refused``: Binance -4048 (a cross position opened there by hand)."""

    def __init__(self, refused: set[str], **kw):
        super().__init__(**kw)
        self.refused = refused

    def prepare(self, symbol):
        if symbol in self.refused:
            raise ExchangeError(f"prepare {symbol}: MarginModeAlreadySet: binanceusdm {{\"code\":-4048,"
                                f"\"msg\":\"Margin type cannot be changed if there exists position.\"}}")
        super().prepare(symbol)


@pytest.mark.parametrize("fx, why", [(FakeExchange(hedge_mode=True), "hedge mode"), (RefusedKeys(), "-2015"),
                                     (PrepareRefused({SYM}, hedge_mode=True), "hedge mode")],
                         ids=["hedge-mode", "refused-keys", "hedge-mode-after-a-refused-symbol"])
def test_an_account_the_executor_cannot_trade_is_refused_at_start(run_dir, monkeypatch, capsys, fx, why):
    inbox = Inbox()
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    monkeypatch.setattr(klines, "load", lambda *a: pytest.fail("a wake ran on an account the executor cannot trade"))
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", f"{SYM},XRPUSDT", "--exec", "testnet"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and why in err and "--exec testnet" in err and "Traceback" not in err
    [alert] = refusals(inbox)                                # the reason reaches Telegram, not only the log
    assert why in alert
    assert not (run_dir / "state").exists()                  # refused before any state is touched


def test_a_refusal_with_telegram_down_still_exits_2(run_dir, monkeypatch, capsys):
    class Down:
        def send(self, text):
            raise RuntimeError("telegram sendMessage failed: HTTP 502")
    monkeypatch.setattr(cli.notify, "from_env", lambda: Down())
    monkeypatch.setattr(cli, "connect", lambda mode: RefusedKeys())
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--exec", "testnet"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and "-2015" in err and "Traceback" not in err


def test_a_symbol_whose_prepare_fails_at_start_is_alerted_and_the_trades_of_the_others_go_on(run_dir, monkeypatch,
                                                                                              calls):
    """One symbol's ``prepare`` fails at start (-4048, or a symbol demo-fapi does not list). Only the account-wide
    checks refuse the start: that symbol is alerted and left to the per-trade ``prepare``, and the runner starts, so
    the trades of the others are reconciled. Here a SOLUSDT entry that filled while the runner was down gets its
    stop."""
    fx, inbox = PrepareRefused({"XRPUSDT"}), Inbox()
    exec_store = ExecStore(run_dir / "state" / "exec.sqlite")
    exec_store.open_trade(TID, SYM, A_DIR, 1.0, A_LIMIT, 87.0, 84.0, None, A_LIMIT, A_T, A_T)
    exec_store.set_order(ENTRY, sent=1)
    exec_store.close()
    fx.place_limit(SYM, "sell", 1.0, A_LIMIT, ENTRY)
    fx.fill(ENTRY, 1.0, A_LIMIT)
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    wake(monkeypatch, W1, fx, f"{SYM},XRPUSDT")
    assert [c[0] for c in calls if c[0] == "reconcile"] == ["reconcile", "reconcile"]
    sl = fx.orders[client_id(TID, "sl")]
    assert (sl.side, sl.type, sl.reduce_only, sl.status) == ("buy", "STOP_MARKET", True, "open")
    assert fx.prepared == {SYM: ("isolated", 5)}
    [alert] = [t for t in inbox.texts if "XRPUSDT" in t]
    assert alert.startswith("[u2Algo testnet sweep_1h] XRPUSDT: prepare failed at start") and "-4048" in alert
    assert refusals(inbox) == []


def test_the_start_prepares_every_symbol_before_the_first_wake(run_dir, monkeypatch):
    fx, seen, load = FakeExchange(), [], fixture_loader(A_T + WAKE)
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    monkeypatch.setattr(cli, "now_ms", lambda: A_T + WAKE)
    monkeypatch.setattr(klines, "load", lambda *a: seen.append(dict(fx.prepared)) or load(*a))
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", f"{SYM},XRPUSDT", "--once", "--exec", "testnet"]) == 0
    assert seen[0] == {SYM: ("isolated", 5), "XRPUSDT": ("isolated", 5)}


# --- one wake ----------------------------------------------------------------------------------------------------

def paper_step(at: int, symbols=(SYM,)) -> list[dict]:
    """``paper.step`` at ``at`` on the fixtures, outside the runner: a paper-only run, or a wake that died after its
    paper commit."""
    store = state.Store(Path("state") / "paper.sqlite")
    try:
        return paper.step(load_recipe(Path(RECIPE)), TF, list(symbols), at, store, Inbox(), fixture_loader(at))
    finally:
        store.close()


def wake(monkeypatch, at: int, fx: FakeExchange, symbols: str = SYM) -> None:
    """One ``--once --exec testnet`` wake at ``at`` on the fixtures, trading on ``fx``."""
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    monkeypatch.setattr(klines, "load", fixture_loader(at))
    monkeypatch.setattr(cli, "now_ms", lambda: at)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", symbols, "--once", "--exec", "testnet"]) == 0


def handed(calls) -> list[list[str]]:
    """The event ids of each ``on_events`` call."""
    return [[e["id"] for e in c[2]] for c in calls if c[0] == "on_events"]


def test_one_wake_on_fixture_data_hands_its_new_events_to_on_events_then_reconciles(run_dir, monkeypatch, calls):
    assert paper_step(A_T + WAKE) == []                       # the silent baseline wake, up to the ARMED's bar
    fx, connected = FakeExchange(10_000.0), []
    now = A_T + TF15 + WAKE                                   # the wake right after the ARMED's bar
    monkeypatch.setattr(cli, "connect", lambda mode: connected.append(mode) or fx)
    monkeypatch.setattr(klines, "load", fixture_loader(now))
    monkeypatch.setattr(cli, "now_ms", lambda: now)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"]) == 0
    tid = event_id(SYM, "ARMED", A_T, A_DIR)
    assert connected == ["testnet"]
    assert [c[:2] for c in calls] == [("reconcile", now), ("on_events", now), ("reconcile", now)]
    assert handed(calls) == [[tid]]                           # the wake's new events; the paper history is not
    o = fx.orders[client_id(tid, "e")]                        # the entry: LIMIT at the recipe limit, not reduce-only
    assert (o.side, o.type, float(o.price), o.reduce_only, o.status) == ("sell", "LIMIT", A_LIMIT, False, "open")
    assert fx.prepared == {SYM: ("isolated", 5)}
    assert (run_dir / "state" / "exec.sqlite").exists()


# --- between wakes -----------------------------------------------------------------------------------------------

def _loop(run_dir, monkeypatch, start, fx, inbox, clock=None, work=None):
    """The runner loop on ``clock`` (default: a new one at ``start``) with a fake ``paper.step`` that records its time
    and calls ``work(notifier, loader)`` with what the runner hands it; the wake times."""
    clock = Clock(start) if clock is None else clock

    def step(recipe, tf, symbols, now, store, notifier, loader):
        clock.steps.append(now)
        if work is not None:
            work(notifier, loader)
        return []
    monkeypatch.setattr(cli, "now_ms", clock.now)
    monkeypatch.setattr(cli.time, "sleep", clock.sleep)
    monkeypatch.setattr(cli.paper, "step", step)
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--exec", "testnet"]) == 0
    return clock.steps


def naked_position() -> FakeExchange:
    """A position no trade of the store holds and no ``u2a-`` stop protects: ``UNPROTECTED`` on every reconcile."""
    fx = FakeExchange(10_000.0)
    fx.place_limit(SYM, "buy", 1.0, 100.0, "manual-e")
    fx.set_mark(SYM, 100.0)
    return fx


def test_between_wakes_reconcile_runs_at_most_30_s_apart_and_a_repeated_alert_is_sent_once(run_dir, monkeypatch,
                                                                                         calls, caplog):
    w0 = MAR1 + 7 * MIN                                       # 00:07 -> the next wake is 00:15:15 (495 s later)
    w1 = paper.next_wake(w0, TF)
    inbox = Inbox()
    with caplog.at_level(logging.WARNING, logger="u2algo.exec"):
        steps = _loop(run_dir, monkeypatch, w0, naked_position(), inbox)
    assert steps == [w0, w1]
    names = [c[:2] for c in calls]
    wake_calls = [("reconcile", w0), ("on_events", w0), ("reconcile", w0)]  # each wake: a reconcile before its step,
    assert names[:3] == wake_calls                                          # its events, then at once a reconcile
    assert names[-3:] == [(name, w1) for name, _ in wake_calls]
    rec = [t for name, t in names if name == "reconcile"]
    assert all(0 <= b - a <= cli.EXEC_POLL_S * SEC for a, b in zip(rec, rec[1:]))  # covered up to the next wake
    assert len(rec) == 4 + (w1 - w0 - 1) // (cli.EXEC_POLL_S * SEC)          # 16 polls in between, none twice
    assert len([t for t in inbox.texts if "UNPROTECTED" in t]) == 1         # sent once ...
    assert len([r for r in caplog.records if "UNPROTECTED" in r.getMessage()]) == len(rec)   # ... logged every time


def test_a_failing_poll_is_logged_and_retried_on_the_next_step(run_dir, monkeypatch, caplog):
    seen, real = [], Executor.reconcile

    def flaky(self):
        seen.append(cli.now_ms())
        if len(seen) == 3:
            raise RuntimeError("state file locked")
        return real(self)

    monkeypatch.setattr(Executor, "reconcile", flaky)
    w0 = MAR1 + 7 * MIN
    with caplog.at_level(logging.ERROR, logger="u2algo.runner"):
        steps = _loop(run_dir, monkeypatch, w0, FakeExchange(), Inbox())
    assert steps == [w0, paper.next_wake(w0, TF)]
    assert seen[3] - seen[2] == cli.EXEC_POLL_S * SEC and len(seen) == 20      # the next step polls again
    assert [r.getMessage() for r in caplog.records
            if r.exc_info and str(r.exc_info[1]) == "state file locked"] == ["exec poll failed"]


def test_a_slow_wake_reconciles_inside_its_loads_and_notifications(run_dir, monkeypatch, calls):
    """A busy kline API (each load 24 s of retries) and a dead Telegram (15 s a message) make a catch-up wake (4 events
    a symbol) take 22 min; the stops are still looked after: reconcile runs at most ``EXEC_POLL_S`` plus one such
    call apart."""
    load_s, send_s, events = 24, 15, 4
    clock = Clock(MAR1 + WAKE)                                # the 00:00:15 wake
    late = Inbox()

    def slow_load(*a):
        clock.t += load_s * SEC
        return pd.DataFrame()

    def slow_send(text):
        clock.t += send_s * SEC
        late.texts.append(text)

    def work(notifier, loader):
        for sym in cli.SYMBOLS:
            for iv in ("15m", "1h", "1d"):
                loader(sym, iv, 0, 0)
            for k in range(events):
                notifier.send(f"{sym} event {k}")
    monkeypatch.setattr(klines, "load", slow_load)
    monkeypatch.setattr(late, "send", slow_send)
    steps = _loop(run_dir, monkeypatch, None, FakeExchange(), late, clock=clock, work=work)
    assert steps == [MAR1 + WAKE, MAR1 + 2 * TF15 + WAKE]      # the first wake ran 22 min, past the 00:15 close
    assert len(late.texts) == 2 * events * len(cli.SYMBOLS)   # the paper notifications still go out
    rec = [t for name, t, *_ in calls if name == "reconcile"]
    assert max(b - a for a, b in zip(rec, rec[1:])) <= (cli.EXEC_POLL_S + load_s) * SEC   # not the 22 min of a wake


# --- the hand-over: every paper event reaches the executor at least once -------------------------------------------

TID = event_id(SYM, "ARMED", A_T, A_DIR)
ENTRY = client_id(TID, "e")
W0, W1, W2, W3 = (A_T + k * TF15 + WAKE for k in range(4))   # W0: before the ARMED's bar closes; W1: right after


def entry_open(fx: FakeExchange) -> bool:
    o = fx.orders.get(ENTRY)
    return o is not None and (o.side, float(o.price), o.reduce_only, o.status) == ("sell", A_LIMIT, False, "open")


def test_events_a_dead_wake_committed_but_never_handed_on_come_at_the_next_wake(run_dir, monkeypatch, calls):
    fx = FakeExchange()
    wake(monkeypatch, W0, fx)                                 # the baseline: its history is not handed on
    assert paper_step(W1) and ENTRY not in fx.orders          # killed after the paper commit (docker stop: SIGKILL)
    wake(monkeypatch, W2, fx)
    wake(monkeypatch, W3, fx)
    assert handed(calls) == [[], [TID], []]                   # once the restart is back, then not again
    assert entry_open(fx)


def test_events_of_a_wake_that_raised_after_its_commit_are_handed_on_at_once(run_dir, monkeypatch, calls, caplog):
    fx, real = FakeExchange(), paper.step
    wake(monkeypatch, W0, fx)

    def step_then_raise(*a):
        real(*a)
        raise RuntimeError("disk I/O error")
    monkeypatch.setattr(cli.paper, "step", step_then_raise)
    with caplog.at_level(logging.ERROR, logger="u2algo.runner"):
        wake(monkeypatch, W1, fx)
    assert "wake failed" in [r.getMessage() for r in caplog.records]
    assert handed(calls) == [[], [TID]] and entry_open(fx)


def test_an_event_on_events_failed_on_is_handed_on_again_at_the_next_wake(run_dir, monkeypatch, calls):
    fx, real, fails = FakeExchange(), Executor._armed, [RuntimeError("database is locked")]

    def armed_once_failing(self, ev, events):
        if fails:
            raise fails.pop()
        return real(self, ev, events)
    monkeypatch.setattr(Executor, "_armed", armed_once_failing)
    wake(monkeypatch, W0, fx)
    wake(monkeypatch, W1, fx)                                 # fails: alerted, not placed
    assert ENTRY not in fx.orders
    wake(monkeypatch, W2, fx)
    wake(monkeypatch, W3, fx)
    assert handed(calls) == [[], [TID], [TID], []]
    assert entry_open(fx)


def test_a_baseline_is_never_handed_on_not_even_of_a_symbol_added_later(run_dir, monkeypatch, calls):
    fx = FakeExchange()
    wake(monkeypatch, W0, fx)
    wake(monkeypatch, W1, fx, f"{SYM},XRPUSDT")               # XRPUSDT's baseline wake: 30 days of history
    wake(monkeypatch, W2, fx, f"{SYM},XRPUSDT")
    store = state.Store(Path("state") / "paper.sqlite")
    xrp = store.events("XRPUSDT")
    store.close()
    assert len(xrp) > 10 and any(e["kind"] == "ARMED" for e in xrp)
    assert handed(calls) == [[], [TID], []]
    assert [o.symbol for o in fx.orders.values()] == [SYM]


def test_paper_history_without_a_cursor_is_not_handed_on(run_dir, monkeypatch, calls):
    """A paper-only run (or a baseline wake killed before its cursor was written) left history and no cursor: the
    executor starts at its last event and still gets the events of the wake that starts it."""
    assert paper_step(W0) == []
    store = state.Store(Path("state") / "paper.sqlite")
    history = len(store.events(SYM))
    store.close()
    fx = FakeExchange()
    wake(monkeypatch, W1, fx)
    assert history > 10 and handed(calls) == [[TID]] and entry_open(fx)


def test_the_hand_over_cursor_never_moves_back(tmp_path):
    store = state.Store(tmp_path / "paper.sqlite")
    assert store.handed(SYM) is None and store.last_rowid(SYM) == 0 and store.events_after(SYM, 0) == []
    store.set_handed(SYM, 5)
    store.set_handed(SYM, 3)
    assert store.handed(SYM) == 5
    store.close()


class Stub:
    """An executor that records what it is handed and fails the events in ``fail``."""

    def __init__(self):
        self.seen, self.fail = [], set()

    def on_events(self, events):
        self.seen.append([e["id"] for e in events])
        return [e["id"] for e in events if e["id"] in self.fail]


def test_a_cursor_stops_before_the_first_failed_event_of_its_symbol_only(tmp_path):
    def ev(sym, t):
        return {"id": event_id(sym, "ARMED", t, 1), "symbol": sym, "kind": "ARMED", "t": t, "dir": 1, "limit": 1.0}
    a, b, ex, syms = "AAAUSDT", "BBBUSDT", Stub(), ["AAAUSDT", "BBBUSDT"]
    store = state.Store(tmp_path / "paper.sqlite")
    store.record(a, [ev(a, 1)], 1)                            # the baseline wakes: their history stays behind the
    store.record(b, [ev(b, 1)], 1)                            # cursors the hand-over starts
    cli._hand_over(store, ex, syms)
    store.record(a, [ev(a, 2), ev(a, 3)], 3)                  # the next step
    store.record(b, [ev(b, 2)], 2)
    ex.fail = {ev(a, 2)["id"]}
    cli._hand_over(store, ex, syms)
    ex.fail = set()
    cli._hand_over(store, ex, syms)
    cli._hand_over(store, ex, syms)
    store.close()
    a2, a3, b2 = ev(a, 2)["id"], ev(a, 3)["id"], ev(b, 2)["id"]
    assert ex.seen == [[], [a2, a3, b2], [a2, a3], []]       # a from its failed event on again; b moved on


# --- cancel-entries: a stopped executor leaves no entry resting ----------------------------------------------------

def test_cancel_entries_cancels_the_u2a_entries_only_and_lists_the_positions_with_their_stops(run_dir, monkeypatch,
                                                                                               capsys):
    fx = FakeExchange()
    sol, xrp, eth = (event_id(s, "ARMED", A_T, 1) for s in (SYM, "XRPUSDT", "ETHUSDT"))
    fx.place_limit(SYM, "buy", 1.0, 80.0, client_id(sol, "e"))               # a resting entry
    fx.place_limit(SYM, "buy", 1.0, 79.0, "manual-1-e")                      # not ours: kept
    fx.place_limit("XRPUSDT", "buy", 10.0, 2.0, client_id(xrp, "e"))         # partly filled, its stop and TP stand
    fx.fill(client_id(xrp, "e"), 4.0, 2.0)
    fx.place_stop_market("XRPUSDT", "sell", 1.9, 4.0, client_id(xrp, "sl"))
    fx.place_limit("XRPUSDT", "sell", 2.0, 2.2, client_id(xrp, "t1"), reduce_only=True)
    fx.place_limit("BTCUSDT", "buy", 0.01, 60_000.0, "manual-2-e")           # a position no u2a- stop protects
    fx.set_mark("BTCUSDT", 60_000.0)
    exec_store = ExecStore(run_dir / "state" / "exec.sqlite")                # a symbol only the state file knows
    exec_store.open_trade(eth, "ETHUSDT", 1, 0.5, 3000.0, 2900.0, 3150.0, None, 3000.0, A_T, A_T)
    exec_store.close()
    fx.place_limit("ETHUSDT", "buy", 0.5, 3000.0, client_id(eth, "e"))
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    assert cli.main(["cancel-entries", "--symbols", f"{SYM},XRPUSDT,BTCUSDT"]) == 0
    out = capsys.readouterr().out
    assert {c: o.status for c, o in fx.orders.items()} == {
        client_id(sol, "e"): "canceled", "manual-1-e": "open", client_id(xrp, "e"): "canceled",
        client_id(xrp, "sl"): "open", client_id(xrp, "t1"): "open", "manual-2-e": "closed",
        client_id(eth, "e"): "canceled"}
    assert f"{SYM}: entry {client_id(sol, 'e')} cancelled" in out and "ETHUSDT: entry" in out
    assert "XRPUSDT: position 4.0 stays open; u2a- stops: 4.0 @ 1.9\n" in out
    assert "BTCUSDT: position 0.01 stays open; u2a- stops: none; UNPROTECTED" in out


def test_cancel_entries_reports_a_failed_symbol_and_exits_1(run_dir, monkeypatch, capsys):
    class Down(FakeExchange):
        def open_orders(self, symbol):
            if symbol == "XRPUSDT":
                raise ExchangeError("open orders XRPUSDT: RequestTimeout")
            return super().open_orders(symbol)
    fx = Down()
    fx.place_limit(SYM, "buy", 1.0, 80.0, ENTRY)
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    assert cli.main(["cancel-entries", "--symbols", f"{SYM},XRPUSDT"]) == 1
    assert "XRPUSDT: FAILED, run it again: open orders XRPUSDT: RequestTimeout" in capsys.readouterr().out
    assert fx.orders[ENTRY].status == "canceled"              # the other symbols are still cleared


def test_cancel_entries_without_keys_exits_2_naming_them(run_dir, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["cancel-entries"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and KEY_ENV in err and SECRET_ENV in err and "Traceback" not in err
    assert not (run_dir / "state").exists()


# --- the alert notifier ------------------------------------------------------------------------------------------

def test_the_alert_notifier_sends_a_text_at_most_once_per_window():
    clock, inbox = [0], Inbox()
    n = notify.OncePer(inbox, lambda: clock[0], 15 * MIN)
    for t in (0, 30 * SEC, 14 * MIN + 59 * SEC):
        clock[0] = t
        n.send("a")
    n.send("b")                                               # another text is not held back
    clock[0] = 15 * MIN                                        # the window is over: sent again
    n.send("a")
    assert inbox.texts == ["a", "b", "a"]


def test_the_alert_notifier_counts_a_failed_send_and_lets_the_error_out():
    class Down:
        def __init__(self):
            self.n = 0

        def send(self, text):
            self.n += 1
            raise RuntimeError("telegram down")

    down = Down()
    n = notify.OncePer(down, lambda: 0, 15 * MIN)
    with pytest.raises(RuntimeError):
        n.send("a")
    n.send("a")                                               # not retried within the window: a dead Telegram
    assert down.n == 1                                        # must not stall every 30 s poll


def test_an_alert_of_a_dead_exchange_is_sent_once_per_window_though_every_request_is_signed_anew(run_dir, monkeypatch,
                                                                                                  caplog):
    """demo-fapi times out on every request for 15 min. ccxt's error quotes the signed URL, a new timestamp and
    signature each poll; the alert must still read the same, or ``OncePer`` sends one every 30 s."""
    pytest.importorskip("ccxt")
    import requests
    clock = [MAR1]
    x = CcxtUsdm("k-123", "s-456")                            # the real adapter on the real ccxt, its HTTP session dead
    x._x.enableRateLimit = False
    monkeypatch.setattr(x._x, "milliseconds", lambda: clock[0])

    def timeout(method, url, **kw):
        raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=10)")
    monkeypatch.setattr(x._x.session, "request", timeout)
    inbox, store = Inbox(), ExecStore(run_dir / "exec.sqlite")
    ex = Executor(x, store, load_recipe(Path(RECIPE)), notify.OncePer(inbox, lambda: clock[0], cli.ALERT_REPEAT_MS),
                  lambda: clock[0], symbols=[SYM])
    polls = cli.ALERT_REPEAT_MS // (cli.EXEC_POLL_S * SEC)
    with caplog.at_level(logging.WARNING, logger="u2algo.exec"):
        for _ in range(polls):
            ex.reconcile()
            clock[0] += cli.EXEC_POLL_S * SEC
    store.close()
    alerts = [r.getMessage() for r in caplog.records if r.getMessage().startswith("exec: ALERT ")]
    assert len(alerts) == polls and "RequestTimeout" in alerts[0]       # alerted (logged) on every poll ...
    assert len(inbox.texts) == 1                                         # ... sent once
    assert "signature" not in inbox.texts[0] and "k-123" not in inbox.texts[0]
