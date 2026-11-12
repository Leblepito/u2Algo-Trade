"""Plan D, Task 5: ``python -m u2algo.runner --exec {off,testnet}`` (the testnet executor in the runner loop).

- ``--exec testnet`` without the keys exits 2 naming the env vars; ``mainnet`` is not a choice; ``off`` is the default.
- With a ``FakeExchange`` injected (``cli.connect``): one wake on fixture data hands its new events to ``on_events``,
  then calls ``reconcile``.
- Between wakes (Task 4 review amendment) the runner reconciles at most ``EXEC_POLL_S`` (30 s) apart, a failing poll
  is logged and retried, and an alert repeated on every poll reaches the notifier once per 15 min.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import pytest

from u2algo.data import klines
from u2algo.exec.exchange import KEY_ENV, SECRET_ENV, client_id
from u2algo.exec.executor import Executor
from u2algo.exec.fake import FakeExchange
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
    """The runner's clock and ``time.sleep``: a sleep moves the clock; ``stop_after`` wakes end the loop (Ctrl+C on
    the next sleep)."""

    def __init__(self, t: int, steps: list, stop_after: int = 2):
        self.t, self.steps, self.stop_after = t, steps, stop_after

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

@pytest.mark.parametrize("env", [{}, {KEY_ENV: "k-123"}, {SECRET_ENV: "s-456"}])
def test_exec_testnet_without_keys_exits_2_naming_the_env_vars(run_dir, monkeypatch, capsys, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(klines, "load", lambda *a: pytest.fail("a wake ran without keys"))
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"])
    err = capsys.readouterr().err
    assert e.value.code == 2
    assert KEY_ENV in err and SECRET_ENV in err and "Traceback" not in err
    assert "s-456" not in err and "k-123" not in err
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
    monkeypatch.setattr(cli, "connect", lambda mode: FakeExchange())
    with pytest.raises(SystemExit) as e:
        cli.main(["--recipe", str(bad), "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"])
    assert e.value.code == 2 and "close_at_utc_h" in capsys.readouterr().err


# --- one wake ----------------------------------------------------------------------------------------------------

def test_one_wake_on_fixture_data_hands_its_new_events_to_on_events_then_reconciles(run_dir, monkeypatch, calls):
    store = state.Store(run_dir / "state" / "paper.sqlite")   # the silent baseline wake, up to the ARMED's bar
    assert paper.step(load_recipe(Path(RECIPE)), TF, [SYM], A_T + WAKE, store, Inbox(),
                      fixture_loader(A_T + WAKE)) == []
    store.close()
    fx, connected = FakeExchange(10_000.0), []
    now = A_T + TF15 + WAKE                                   # the wake right after the ARMED's bar
    monkeypatch.setattr(cli, "connect", lambda mode: connected.append(mode) or fx)
    monkeypatch.setattr(klines, "load", fixture_loader(now))
    monkeypatch.setattr(cli, "now_ms", lambda: now)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--once", "--exec", "testnet"]) == 0
    tid = event_id(SYM, "ARMED", A_T, A_DIR)
    assert connected == ["testnet"]
    assert [c[:2] for c in calls] == [("on_events", now), ("reconcile", now)]
    assert [e["id"] for e in calls[0][2]] == [tid]            # the wake's new events, as paper.step returned them
    o = fx.orders[client_id(tid, "e")]                        # the entry: LIMIT at the recipe limit, not reduce-only
    assert (o.side, o.type, float(o.price), o.reduce_only, o.status) == ("sell", "LIMIT", A_LIMIT, False, "open")
    assert fx.prepared == {SYM: ("isolated", 5)}
    assert (run_dir / "state" / "exec.sqlite").exists()


# --- between wakes -----------------------------------------------------------------------------------------------

def _loop(run_dir, monkeypatch, start, fx, inbox):
    steps = []
    clock = Clock(start, steps)
    monkeypatch.setattr(cli, "now_ms", clock.now)
    monkeypatch.setattr(cli.time, "sleep", clock.sleep)
    monkeypatch.setattr(cli.paper, "step", lambda recipe, tf, symbols, now, *a: steps.append(now) or [])
    monkeypatch.setattr(cli.notify, "from_env", lambda: inbox)
    monkeypatch.setattr(cli, "connect", lambda mode: fx)
    assert cli.main(["--recipe", RECIPE, "--tf", TF, "--symbols", SYM, "--exec", "testnet"]) == 0
    return steps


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
    assert names[:2] == [("on_events", w0), ("reconcile", w0)]      # each wake: its events, then at once a reconcile
    assert names[-2:] == [("on_events", w1), ("reconcile", w1)]
    rec = [t for name, t in names if name == "reconcile"]
    assert all(0 < b - a <= cli.EXEC_POLL_S * SEC for a, b in zip(rec, rec[1:]))   # covered up to the next wake
    assert len(rec) == 2 + (w1 - w0 - 1) // (cli.EXEC_POLL_S * SEC)          # 16 polls in between, none twice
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
    assert seen[3] - seen[2] == cli.EXEC_POLL_S * SEC and len(seen) == 18      # the next step polls again
    assert [r.getMessage() for r in caplog.records
            if r.exc_info and str(r.exc_info[1]) == "state file locked"] == ["exec poll failed"]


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
