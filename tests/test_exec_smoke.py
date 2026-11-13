"""The testnet smoke walk (u2algo.exec.smoke) on the in-memory FakeExchange: every leg passes, the trigger step is
optional, and a failure still leaves the account flat with no smoke order open."""
from u2algo.exec.exchange import ExchangeError
from u2algo.exec.fake import FakeExchange
from u2algo.exec.smoke import run, smoke_qty

SYM = "DOGEUSDT"


def _fx(mark=100.0):
    fx = FakeExchange()
    fx.set_mark(SYM, mark)
    return fx


def test_smoke_qty_clears_min_notional_with_margin_on_the_step():
    q = smoke_qty(5.0, 0.001, 0.001, 0.2)
    assert q * 0.2 >= 6.0 and abs(q / 0.001 - round(q / 0.001)) < 1e-9


def test_the_walk_passes_when_the_trigger_comes():
    fx, log = _fx(), []
    falls = iter([99.97, 99.94])

    def sleep(_s):                                                    # the price drifts down while we wait
        fx.set_mark(SYM, next(falls, 99.90))
    assert run(fx, SYM, lambda: float(fx.marks[SYM]), log=log.append, sleep=sleep, trigger_wait_s=20, tag="T")
    assert any(line.startswith("PASS triggered stop") for line in log), log
    assert fx.position(SYM)[0] == 0.0 and fx.open_orders(SYM) == []


def test_the_walk_passes_and_says_so_when_the_trigger_never_comes():
    fx, log = _fx(), []
    assert run(fx, SYM, lambda: float(fx.marks[SYM]), log=log.append, sleep=lambda s: None, trigger_wait_s=0,
               tag="T2")
    assert any(line.startswith("SKIP trigger") for line in log), log
    assert fx.position(SYM)[0] == 0.0 and fx.open_orders(SYM) == []


def test_a_failure_still_cleans_up(monkeypatch):
    fx, log = _fx(), []
    real = fx.open_orders
    monkeypatch.setattr(fx, "open_orders", lambda s: [o for o in real(s) if not o["client_id"].endswith("-sl")])
    assert not run(fx, SYM, lambda: float(fx.marks[SYM]), log=log.append, sleep=lambda s: None, tag="T3")
    assert any(line.startswith("FAIL stop") for line in log), log
    assert fx.position(SYM)[0] == 0.0 and real(SYM) == []
    assert log[-1] == "smoke FAILED"


def test_a_symbol_that_is_not_flat_is_refused_and_left_alone():
    fx, log = _fx(), []
    fx.place_limit(SYM, "buy", 1.0, 101.0, "u2a-0000000000000000-e")
    assert fx.position(SYM)[0] == 1.0
    assert not run(fx, SYM, lambda: float(fx.marks[SYM]), log=log.append, sleep=lambda s: None, tag="T4")
    assert any(line.startswith("FAIL") and "flat" in line for line in log)
    assert fx.position(SYM)[0] == 1.0                                 # not its position: left alone


def test_an_exchange_error_mid_walk_propagates_after_clean_up(monkeypatch):
    fx, log = _fx(), []

    def boom(*a, **k):
        raise ExchangeError("place stop: NetworkError")
    monkeypatch.setattr(fx, "place_stop_market", boom)
    try:
        run(fx, SYM, lambda: float(fx.marks[SYM]), log=log.append, sleep=lambda s: None, tag="T5")
        raised = False
    except ExchangeError:
        raised = True
    assert raised and fx.position(SYM)[0] == 0.0 and fx.open_orders(SYM) == []
