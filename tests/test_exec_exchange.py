"""Plan D Task 3: the Exchange protocol, the ccxt USD-M testnet adapter, the mainnet lock and the in-memory fake.

No network: the adapter runs on a monkeypatched ``ccxt`` module, or on the real ccxt with its HTTP session replaced.
The one ``slow`` test talks to the Binance USD-M testnet and is skipped unless ``BINANCE_TESTNET_API_KEY`` is set.
"""
import json
import logging
import math
import os
import re
import sys
import types
from urllib.parse import parse_qs, urlparse

import pytest
from u2algo.exec.exchange import (
    CcxtUsdm,
    Exchange,
    ExchangeError,
    HedgeMode,
    MainnetLocked,
    MissingCredentials,
    OutcomeUnknown,
    StopWouldTrigger,
    client_id,
    connect,
    is_stop_id,
    to_ccxt_symbol,
)
from u2algo.exec.fake import FakeExchange
from u2algo.exec.sizing import MarketRules

KEY = "tkey-0123456789abcdef"
SECRET = "tsecret-fedcba9876543210"
APPROVAL = {"recipe_hash": "abc123", "approved_by": "operator", "approved_at": "2026-11-12T00:00:00Z"}
CID_RE = re.compile(r"^[.A-Z:/a-z0-9_-]{1,36}$")      # Binance newClientOrderId / clientAlgoId
# the real testnet keys, if any, read before the autouse fixture clears the environment
TESTNET_KEYS = (os.environ.get("BINANCE_TESTNET_API_KEY", ""), os.environ.get("BINANCE_TESTNET_API_SECRET", ""))


@pytest.fixture(autouse=True)
def _no_keys_or_unlock(monkeypatch):
    for name in ("BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET", "U2ALGO_ALLOW_MAINNET"):
        monkeypatch.delenv(name, raising=False)


# --- a monkeypatched ccxt module ------------------------------------------------------------------------------------

class FakeCcxtError(Exception):
    pass


class FakeOrderNotFound(FakeCcxtError):
    pass


class FakeMarginModeAlreadySet(FakeCcxtError):
    pass


class FakeNetworkError(Exception):                      # ccxt: NetworkError is not an ExchangeError
    pass


class FakeRequestTimeout(FakeNetworkError):
    pass


class FakeDDoSProtection(FakeNetworkError):
    pass


class FakeInvalidNonce(FakeNetworkError):
    pass


class FakeOrderImmediatelyFillable(FakeCcxtError):
    pass


class FakeUsdm:
    """Records the calls the adapter makes; ``answers[name]`` is a value, a callable or an exception to raise."""

    created: list = []

    def __init__(self, config):
        self.config = config
        self.calls: list[tuple[str, tuple]] = []
        self.answers: dict = {}
        self.sandbox = None
        self.demo = None
        self.urls = {
            "api": {"fapiPrivate": "https://fapi.binance.com/fapi/v1", "fapiPublic": "https://fapi.binance.com/fapi/v1"},
            "test": {"fapiPrivate": "https://testnet.binancefuture.com/fapi/v1"},
            "demo": {"fapiPrivate": "https://demo-fapi.binance.com/fapi/v1",
                     "fapiPublic": "https://demo-fapi.binance.com/fapi/v1"},
        }
        FakeUsdm.created.append(self)

    def set_sandbox_mode(self, on):
        self.sandbox = on
        self.urls["api"] = self.urls["test"]

    def enable_demo_trading(self, on):
        self.demo = on
        self.urls["api"] = self.urls["demo"]

    def _answer(self, name, *args):
        self.calls.append((name, args))
        a = self.answers.get(name)
        if isinstance(a, BaseException):
            raise a
        return a(*args) if callable(a) else a

    def load_markets(self):
        return self._answer("load_markets")

    def market(self, symbol):
        return self._answer("market", symbol)

    def amount_to_precision(self, symbol, amount):          # ccxt's rounding to the market (identity here)
        return str(amount)

    def price_to_precision(self, symbol, price):
        return str(price)

    def create_order(self, symbol, type, side, amount, price=None, params=None):
        return self._answer("create_order", symbol, type, side, amount, price, params)

    def fetch_order(self, id, symbol=None, params=None):
        return self._answer("fetch_order", id, symbol, params)

    def cancel_order(self, id, symbol=None, params=None):
        return self._answer("cancel_order", id, symbol, params)

    def fetch_open_orders(self, symbol=None, since=None, limit=None, params=None):
        return self._answer("fetch_open_orders", symbol, params)

    def fetch_position_mode(self, symbol=None, params=None):
        return self._answer("fetch_position_mode", symbol)

    def set_margin_mode(self, margin_mode, symbol=None, params=None):
        return self._answer("set_margin_mode", margin_mode, symbol)

    def set_leverage(self, leverage, symbol=None, params=None):
        return self._answer("set_leverage", leverage, symbol)

    def fapiPrivateV3GetAccount(self, params=None):
        return self._answer("fapiPrivateV3GetAccount", params)

    def fapiPrivateV3GetPositionRisk(self, params=None):
        return self._answer("fapiPrivateV3GetPositionRisk", params)


@pytest.fixture
def fake_ccxt(monkeypatch):
    mod = types.ModuleType("ccxt")
    mod.binanceusdm = FakeUsdm
    mod.BaseError = FakeCcxtError
    mod.ExchangeError = FakeCcxtError
    mod.NetworkError = FakeNetworkError
    mod.DDoSProtection = FakeDDoSProtection
    mod.InvalidNonce = FakeInvalidNonce
    mod.OrderNotFound = FakeOrderNotFound
    mod.MarginModeAlreadySet = FakeMarginModeAlreadySet
    mod.OrderImmediatelyFillable = FakeOrderImmediatelyFillable
    monkeypatch.setitem(sys.modules, "ccxt", mod)
    FakeUsdm.created = []
    return mod


@pytest.fixture
def ex(fake_ccxt):
    x = CcxtUsdm(KEY, SECRET)
    x._x.answers["fetch_order"] = FakeOrderNotFound("Order does not exist.")      # no order until a test says so
    return x


def _calls(ex, name):
    return [args for n, args in ex._x.calls if n == name]


# --- connect / the mainnet lock -------------------------------------------------------------------------------------

def _approve(path, body=APPROVAL):
    (path / "deploy").mkdir(exist_ok=True)
    (path / "deploy" / "mainnet-approved.json").write_text(body if isinstance(body, str) else json.dumps(body))


def test_mainnet_locked_without_env_and_file(tmp_path, monkeypatch, fake_ccxt):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(MainnetLocked):
        connect("mainnet")
    assert FakeUsdm.created == []


def test_mainnet_locked_with_env_only(tmp_path, monkeypatch, fake_ccxt):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("U2ALGO_ALLOW_MAINNET", "I_ACCEPT_REAL_MONEY_RISK")
    with pytest.raises(MainnetLocked):
        connect("mainnet")
    assert FakeUsdm.created == []


def test_mainnet_locked_with_file_only(tmp_path, monkeypatch, fake_ccxt):
    monkeypatch.chdir(tmp_path)
    _approve(tmp_path)
    with pytest.raises(MainnetLocked):
        connect("mainnet")
    assert FakeUsdm.created == []


@pytest.mark.parametrize("value", ["", "yes", "i_accept_real_money_risk", "I_ACCEPT_REAL_MONEY_RISK "])
def test_mainnet_locked_with_wrong_env_value(tmp_path, monkeypatch, fake_ccxt, value):
    monkeypatch.chdir(tmp_path)
    _approve(tmp_path)
    monkeypatch.setenv("U2ALGO_ALLOW_MAINNET", value)
    with pytest.raises(MainnetLocked):
        connect("mainnet")


@pytest.mark.parametrize("body", [
    "not json",
    "[]",
    json.dumps({k: v for k, v in APPROVAL.items() if k != "approved_by"}),
    json.dumps({**APPROVAL, "recipe_hash": ""}),
])
def test_mainnet_locked_with_incomplete_approval(tmp_path, monkeypatch, fake_ccxt, body):
    monkeypatch.chdir(tmp_path)
    _approve(tmp_path, body)
    monkeypatch.setenv("U2ALGO_ALLOW_MAINNET", "I_ACCEPT_REAL_MONEY_RISK")
    with pytest.raises(MainnetLocked):
        connect("mainnet")


def test_mainnet_unlocked_still_has_no_adapter_in_plan_d(tmp_path, monkeypatch, fake_ccxt):
    monkeypatch.chdir(tmp_path)
    _approve(tmp_path)
    monkeypatch.setenv("U2ALGO_ALLOW_MAINNET", "I_ACCEPT_REAL_MONEY_RISK")
    with pytest.raises(NotImplementedError, match="Phase 3"):
        connect("mainnet")
    assert FakeUsdm.created == []                       # never builds an exchange client


def test_connect_rejects_unknown_mode(fake_ccxt):
    with pytest.raises(ValueError):
        connect("paper")


def test_connect_testnet_without_keys_names_the_env_vars(fake_ccxt, monkeypatch):
    with pytest.raises(MissingCredentials) as e:
        connect("testnet")
    assert "BINANCE_TESTNET_API_KEY" in str(e.value) and "BINANCE_TESTNET_API_SECRET" in str(e.value)
    monkeypatch.setenv("BINANCE_TESTNET_API_KEY", KEY)          # only one of the two
    with pytest.raises(MissingCredentials) as e:
        connect("testnet")
    assert KEY not in str(e.value)
    assert FakeUsdm.created == []


def test_connect_testnet_builds_the_usdm_adapter(fake_ccxt, monkeypatch):
    monkeypatch.setenv("BINANCE_TESTNET_API_KEY", KEY)
    monkeypatch.setenv("BINANCE_TESTNET_API_SECRET", SECRET)
    ex = connect("testnet")
    assert isinstance(ex, CcxtUsdm)
    (x,) = FakeUsdm.created
    assert x.config["options"]["defaultType"] == "future"       # singular: USD-M (plural routes to spot)
    assert x.config["apiKey"] == KEY and x.config["secret"] == SECRET
    assert x.config["enableRateLimit"] is True
    assert x.demo is True                                       # Binance's USD-M testnet: demo-fapi.binance.com
    # not the old futures sandbox (testnet.binancefuture.com): ccxt refuses its private requests (deprecated), see
    # test_real_ccxt_futures_sandbox_is_refused_per_request and the plan's Task 3 amendment
    assert x.sandbox is None


def test_adapter_refuses_a_non_testnet_host(fake_ccxt, monkeypatch):
    monkeypatch.setattr(FakeUsdm, "enable_demo_trading", lambda self, on: None)     # stays on fapi.binance.com
    with pytest.raises(MainnetLocked, match="fapi.binance.com"):
        CcxtUsdm(KEY, SECRET)


def test_adapter_without_keys_raises_missing_credentials(fake_ccxt):
    with pytest.raises(MissingCredentials):
        CcxtUsdm("", SECRET)
    with pytest.raises(MissingCredentials):
        CcxtUsdm(KEY, "")


# --- id / symbol mapping --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sym, want", [
    ("BTCUSDT", "BTC/USDT:USDT"),
    ("SOLUSDT", "SOL/USDT:USDT"),
    ("1000PEPEUSDT", "1000PEPE/USDT:USDT"),
])
def test_symbol_maps_to_ccxt_linear_swap(sym, want):
    assert to_ccxt_symbol(sym) == want


@pytest.mark.parametrize("sym", ["USDT", "BTCUSD", "btcusdt", "BTC/USDT", "BTC-USDT", ""])
def test_symbol_mapping_rejects_other_forms(sym):
    with pytest.raises(ValueError):
        to_ccxt_symbol(sym)


def test_client_id_format():
    eid = "BTCUSDT:ARMED:1731400000000:1"
    import hashlib
    h = hashlib.sha1(eid.encode()).hexdigest()[:16]
    for leg in ("e", "sl", "t1", "t2", "be", "mh"):
        cid = client_id(eid, leg)
        assert cid == f"u2a-{h}-{leg}"
        assert len(cid) <= 36 and CID_RE.match(cid)
    assert client_id(eid, "e") == client_id(eid, "e")                     # deterministic: restart-safe
    assert client_id(eid, "e") != client_id("BTCUSDT:ARMED:1731400000000:-1", "e")


def test_client_id_rejects_unknown_leg():
    with pytest.raises(ValueError):
        client_id("X:ARMED:1:1", "tp")


def test_is_stop_id():
    eid = "BTCUSDT:ARMED:1:1"
    assert is_stop_id(client_id(eid, "sl")) and is_stop_id(client_id(eid, "be"))
    assert not any(is_stop_id(client_id(eid, leg)) for leg in ("e", "t1", "t2", "mh"))
    assert not is_stop_id("something-else")


# --- secrets ----------------------------------------------------------------------------------------------------------

def test_secrets_not_in_repr(ex):
    assert KEY not in repr(ex) and SECRET not in repr(ex)
    assert KEY not in str(ex) and SECRET not in str(ex)


def test_exchange_errors_redact_secrets_and_drop_the_chain(ex):
    ex._x.answers["fapiPrivateV3GetAccount"] = FakeCcxtError(f"denied key={KEY} secret={SECRET}")
    with pytest.raises(ExchangeError) as e:
        ex.balance_usdt()
    msg = str(e.value)
    assert KEY not in msg and SECRET not in msg and "denied" in msg
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_ccxt_http_debug_log_cannot_carry_the_key(ex):
    log = ex._x.config["logger"]
    assert isinstance(log, logging.Logger)
    assert not log.isEnabledFor(logging.DEBUG)          # ccxt logs request headers (X-MBX-APIKEY) at DEBUG


# --- adapter calls (monkeypatched ccxt) ---------------------------------------------------------------------------

E = client_id("BTCUSDT:ARMED:1:1", "e")
SL = client_id("BTCUSDT:ARMED:1:1", "sl")
BE = client_id("BTCUSDT:ARMED:1:1", "be")
T1 = client_id("BTCUSDT:ARMED:1:1", "t1")
T2 = client_id("BTCUSDT:ARMED:1:1", "t2")
MH = client_id("BTCUSDT:ARMED:1:1", "mh")
# only the entry may open a position: in one-way mode a plain sell larger than a long flips it short
REDUCE_ONLY_MISUSE = [
    pytest.param(lambda x: x.place_limit("BTCUSDT", "sell", 2.0, 110.0, T1), id="t1-not-reduce-only"),
    pytest.param(lambda x: x.place_limit("BTCUSDT", "sell", 2.0, 120.0, T2, reduce_only=False),
                 id="t2-not-reduce-only"),
    pytest.param(lambda x: x.place_limit("BTCUSDT", "sell", 2.0, 110.0, MH), id="mh-not-reduce-only"),
    pytest.param(lambda x: x.place_limit("BTCUSDT", "buy", 1.0, 100.0, E, reduce_only=True), id="entry-reduce-only"),
    pytest.param(lambda x: x.place_market_reduce("BTCUSDT", "sell", 1.0, E), id="entry-market-reduce"),
]


def test_place_limit(ex):
    ex._x.answers["create_order"] = {"id": "11", "clientOrderId": E}
    assert ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E) == "11"
    assert _calls(ex, "create_order") == [
        ("BTC/USDT:USDT", "limit", "buy", 0.002, 60000.0, {"clientOrderId": E, "timeInForce": "GTC"})]


def test_place_limit_reduce_only(ex):
    ex._x.answers["create_order"] = {"id": "12"}
    ex.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True)
    (call,) = _calls(ex, "create_order")
    assert call[5] == {"clientOrderId": T1, "timeInForce": "GTC", "reduceOnly": True}


def test_place_stop_market_is_reduce_only_on_mark_price(ex):
    ex._x.answers["create_order"] = {"id": "900"}
    assert ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL) == "900"
    assert _calls(ex, "create_order") == [("BTC/USDT:USDT", "STOP_MARKET", "sell", 0.002, None, {
        "triggerPrice": 59000.0, "reduceOnly": True, "workingType": "MARK_PRICE", "clientOrderId": SL})]


def test_place_market_reduce(ex):
    ex._x.answers["create_order"] = {"id": "13"}
    ex.place_market_reduce("BTCUSDT", "sell", 0.002, MH)
    assert _calls(ex, "create_order") == [
        ("BTC/USDT:USDT", "market", "sell", 0.002, None, {"reduceOnly": True, "clientOrderId": MH})]


def test_stop_and_regular_orders_keep_to_their_legs(ex):
    # stops live on Binance's algo endpoint; order()/cancel() find them by the -sl / -be leg
    with pytest.raises(ValueError):
        ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, T1)
    with pytest.raises(ValueError):
        ex.place_limit("BTCUSDT", "sell", 0.002, 65000.0, SL, reduce_only=True)
    with pytest.raises(ValueError):
        ex.place_market_reduce("BTCUSDT", "sell", 0.002, BE)
    assert _calls(ex, "create_order") == []


@pytest.mark.parametrize("place", REDUCE_ONLY_MISUSE)
def test_only_the_entry_leg_goes_without_reduce_only(ex, place):
    with pytest.raises(ValueError, match="reduce"):
        place(ex)
    assert ex._x.calls == []


@pytest.mark.parametrize("side, qty, price, cid", [
    ("long", 0.002, 60000.0, E), ("buy", 0.0, 60000.0, E), ("buy", -1.0, 60000.0, E), ("buy", math.nan, 60000.0, E),
    ("buy", 0.002, 0.0, E), ("buy", 0.002, math.inf, E), ("buy", 0.002, 60000.0, "bad id!"), ("buy", 0.002, 60000.0, "x" * 37),
])
def test_bad_order_args_raise_before_any_call(ex, side, qty, price, cid):
    with pytest.raises(ValueError):
        ex.place_limit("BTCUSDT", side, qty, price, cid)
    assert ex._x.calls == []


# --- place_* is idempotent per client id (Binance refuses a used id only while its order is open) -------------------

def _ccxt_order(id, side, type_, amount, price=None, trigger=None, status="open", filled=0.0):
    info = {"orderType": type_} if trigger is not None else {"type": type_}
    return {"id": id, "side": side, "type": type_.lower(), "amount": amount, "price": price, "triggerPrice": trigger,
            "status": status, "filled": filled, "average": None, "info": info}


ENTRY_ORDER = _ccxt_order("11", "buy", "LIMIT", 0.002, 60000.0)
# each leg's place call and the order it leaves on the exchange
PLACED = [
    pytest.param(lambda x: x.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E), ENTRY_ORDER, id="entry"),
    pytest.param(lambda x: x.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True),
                 _ccxt_order("12", "sell", "LIMIT", 0.001, 65000.0), id="tp"),
    pytest.param(lambda x: x.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL),
                 _ccxt_order("900", "sell", "STOP_MARKET", 0.002, trigger=59000.0), id="stop"),
    pytest.param(lambda x: x.place_market_reduce("BTCUSDT", "sell", 0.002, MH),
                 _ccxt_order("13", "sell", "MARKET", 0.002, status="closed", filled=0.002), id="market-reduce"),
]


def _lands(ex, o):
    """``fetch_order``: no such order until ``create_order`` was called, then ``o`` (the request reached Binance)."""
    def answer(id, sym, params):
        if not _calls(ex, "create_order"):
            raise FakeOrderNotFound("Order does not exist.")
        return o
    return answer


@pytest.mark.parametrize("place, landed", PLACED)
def test_a_failed_request_whose_order_landed_returns_that_order(ex, place, landed):
    # a timeout (or Binance -1007 / HTTP 5XX: "execution status unknown") says nothing about the order: look it up
    ex._x.answers["create_order"] = FakeRequestTimeout("binanceusdm GET https://demo-fapi.binance.com timed out")
    ex._x.answers["fetch_order"] = _lands(ex, landed)
    assert place(ex) == landed["id"]                                  # no error: the order is there
    assert len(_calls(ex, "create_order")) == 1                       # and it was sent once


@pytest.mark.parametrize("place, landed", PLACED)
def test_a_failed_request_with_no_order_raises_redacted(ex, place, landed):
    ex._x.answers["create_order"] = FakeCcxtError(f"-2019 Margin is insufficient. key={KEY}")
    with pytest.raises(ExchangeError, match="-2019") as e:
        place(ex)
    assert KEY not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__
    assert len(_calls(ex, "create_order")) == 1 and _calls(ex, "fetch_order")       # looked up before giving up


@pytest.mark.parametrize("place, landed", PLACED)
def test_a_failed_request_and_a_failed_lookup_raise_the_placement_error(ex, place, landed):
    def lookup(id, sym, params):
        if _calls(ex, "create_order"):
            raise FakeCcxtError("lookup failed")                      # the network is still down
        raise FakeOrderNotFound("Order does not exist.")

    ex._x.answers["create_order"] = FakeRequestTimeout("timed out")
    ex._x.answers["fetch_order"] = lookup
    with pytest.raises(ExchangeError, match="timed out"):
        place(ex)


@pytest.mark.parametrize("found", [
    pytest.param({**ENTRY_ORDER, "status": "canceled"}, id="a-cancelled-order-with-no-fill"),
    pytest.param({**ENTRY_ORDER, "status": "expired"}, id="an-expired-order-with-no-fill"),
    pytest.param({**ENTRY_ORDER, "amount": 0.003}, id="another-qty"),
    pytest.param({**ENTRY_ORDER, "price": 60100.0}, id="another-price"),
    pytest.param({**ENTRY_ORDER, "side": "sell"}, id="another-side"),
])
def test_a_failed_request_is_not_answered_by_an_order_that_is_not_this_one(ex, found):
    # e.g. -4116 (the id is taken by a live order with other terms): not ours, so the placement error stands
    ex._x.answers["create_order"] = FakeCcxtError("-4116 ClientOrderId is duplicated.")
    ex._x.answers["fetch_order"] = _lands(ex, found)
    with pytest.raises(ExchangeError, match="-4116"):
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)


def test_a_duplicate_id_of_the_same_live_order_returns_it(ex):
    # placing a live reduce-only order again: Binance -4116, and the order found is this very one
    tp = _ccxt_order("12", "sell", "LIMIT", 0.001, 65000.0)
    ex._x.answers["create_order"] = FakeCcxtError("-4116 ClientOrderId is duplicated.")
    ex._x.answers["fetch_order"] = tp
    assert ex.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True) == "12"


@pytest.mark.parametrize("status, filled", [("open", 0.0), ("open", 0.001), ("closed", 0.002), ("canceled", 0.0),
                                            ("canceled", 0.001), ("expired", 0.0)])
def test_an_entry_that_exists_is_never_sent_again(ex, status, filled):
    # the review's restart case: the entry timed out but landed and filled; the retry must not open a 2nd position
    # (Binance would accept the id again once the first order is no longer open)
    ex._x.answers["fetch_order"] = {**ENTRY_ORDER, "status": status, "filled": filled}
    ex._x.answers["create_order"] = AssertionError("must not be sent")
    assert ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E) == "11"
    assert _calls(ex, "fetch_order") == [(None, "BTC/USDT:USDT", {"clientOrderId": E})]
    assert _calls(ex, "create_order") == []


@pytest.mark.parametrize("found", [{**ENTRY_ORDER, "amount": 0.003}, {**ENTRY_ORDER, "price": 61000.0},
                                   {**ENTRY_ORDER, "side": "sell"}])
def test_an_entry_id_that_names_another_order_is_an_error(ex, found):
    ex._x.answers["fetch_order"] = found
    with pytest.raises(ExchangeError, match="another order"):
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert _calls(ex, "create_order") == []


def test_an_entry_whose_lookup_fails_is_not_sent(ex):
    ex._x.answers["fetch_order"] = FakeCcxtError(f"timed out {KEY}")
    with pytest.raises(ExchangeError) as e:
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert KEY not in str(e.value)
    assert _calls(ex, "create_order") == []                          # fail closed: no lookup, no entry


@pytest.mark.parametrize("place, landed", PLACED[1:])
def test_reduce_only_orders_are_sent_without_a_lookup(ex, place, landed):
    # they cannot open a position; a lookup first would make every stop depend on the algo API's not-found answer
    ex._x.answers["create_order"] = landed
    assert place(ex) == landed["id"]
    assert _calls(ex, "fetch_order") == []


def test_order_status_mapping(ex):
    for raw, want in [("open", "open"), ("closed", "closed"), ("canceled", "canceled"),
                      ("expired", "canceled"), ("rejected", "canceled")]:
        ex._x.answers["fetch_order"] = {"status": raw, "filled": 0.001, "average": 60000.5, "info": {}}
        assert ex.order("BTCUSDT", E) == {"status": want, "filled": 0.001, "avg": 60000.5}
    assert _calls(ex, "fetch_order")[0] == (None, "BTC/USDT:USDT", {"clientOrderId": E})


def test_order_no_fill_reports_zeroes(ex):
    ex._x.answers["fetch_order"] = {"status": "open", "filled": None, "average": None, "info": {}}
    assert ex.order("BTCUSDT", E) == {"status": "open", "filled": 0.0, "avg": 0.0}


def test_order_unknown_status_is_an_error(ex):
    ex._x.answers["fetch_order"] = {"status": "weird", "filled": 0, "average": None, "info": {}}
    with pytest.raises(ExchangeError):
        ex.order("BTCUSDT", E)


def test_order_unknown_id_is_none(ex):
    ex._x.answers["fetch_order"] = FakeOrderNotFound("Order does not exist.")
    assert ex.order("BTCUSDT", E) is None


def test_stop_order_is_looked_up_as_a_trigger_order(ex):
    ex._x.answers["fetch_order"] = {"status": "open", "filled": 0, "average": None, "info": {"algoStatus": "NEW"}}
    assert ex.order("BTCUSDT", SL) == {"status": "open", "filled": 0.0, "avg": 0.0}
    assert _calls(ex, "fetch_order") == [(None, "BTC/USDT:USDT", {"clientOrderId": SL, "trigger": True})]


def test_triggered_stop_reports_its_actual_order(ex):
    algo = {"status": "closed", "filled": 0, "average": None, "info": {"algoStatus": "FINISHED", "actualOrderId": "777"}}
    actual = {"status": "closed", "filled": 0.002, "average": 58990.0, "info": {}}
    ex._x.answers["fetch_order"] = lambda id, sym, params: algo if id is None else actual
    assert ex.order("BTCUSDT", SL) == {"status": "closed", "filled": 0.002, "avg": 58990.0}
    assert _calls(ex, "fetch_order")[1][:2] == ("777", "BTC/USDT:USDT")


def test_cancel_routes_by_leg(ex):
    ex._x.answers["cancel_order"] = {"status": "canceled"}
    ex.cancel("BTCUSDT", E)
    ex.cancel("BTCUSDT", BE)
    assert _calls(ex, "cancel_order") == [(None, "BTC/USDT:USDT", {"clientOrderId": E}),
                                          (None, "BTC/USDT:USDT", {"clientOrderId": BE, "trigger": True})]


@pytest.mark.parametrize("state", [None, {"status": "closed", "filled": 0.002, "average": 1.0, "info": {}},
                                   {"status": "canceled", "filled": 0, "average": None, "info": {}}])
def test_cancel_is_idempotent(ex, state):
    ex._x.answers["cancel_order"] = FakeCcxtError("-2011 Unknown order sent.")
    ex._x.answers["fetch_order"] = FakeOrderNotFound("Order does not exist.") if state is None else state
    ex.cancel("BTCUSDT", E)                                       # no error


def test_cancel_failure_on_a_live_order_raises(ex):
    ex._x.answers["cancel_order"] = FakeCcxtError(f"timeout {KEY}")
    ex._x.answers["fetch_order"] = {"status": "open", "filled": 0, "average": None, "info": {}}
    with pytest.raises(ExchangeError) as e:
        ex.cancel("BTCUSDT", E)
    assert KEY not in str(e.value)


def test_open_orders_merges_regular_and_trigger_orders(ex):
    regular = [{"clientOrderId": E, "side": "buy", "type": "limit", "amount": 0.002, "price": 60000.0,
                "triggerPrice": None, "info": {"type": "LIMIT"}}]
    stops = [{"clientOrderId": SL, "side": "sell", "type": "stop_market", "amount": 0.002, "price": None,
              "triggerPrice": 59000.0, "info": {"orderType": "STOP_MARKET"}}]
    ex._x.answers["fetch_open_orders"] = lambda sym, params: stops if params and params.get("trigger") else regular
    assert ex.open_orders("BTCUSDT") == [
        {"client_id": E, "side": "buy", "type": "LIMIT", "qty": 0.002, "price": 60000.0},
        {"client_id": SL, "side": "sell", "type": "STOP_MARKET", "qty": 0.002, "price": 59000.0},
    ]
    assert [c[0] for c in _calls(ex, "fetch_open_orders")] == ["BTC/USDT:USDT", "BTC/USDT:USDT"]


def test_position(ex):
    ex._x.answers["fapiPrivateV3GetPositionRisk"] = [
        {"symbol": "BTCUSDT", "positionSide": "BOTH", "positionAmt": "-0.003", "entryPrice": "60100.5"}]
    assert ex.position("BTCUSDT") == (-0.003, 60100.5)
    assert _calls(ex, "fapiPrivateV3GetPositionRisk") == [({"symbol": "BTCUSDT"},)]


@pytest.mark.parametrize("rows", [[], [{"symbol": "BTCUSDT", "positionSide": "BOTH", "positionAmt": "0.000",
                                         "entryPrice": "0.0"}]])
def test_position_flat(ex, rows):
    ex._x.answers["fapiPrivateV3GetPositionRisk"] = rows
    assert ex.position("BTCUSDT") == (0.0, 0.0)


def test_position_with_two_legs_is_an_error(ex):
    ex._x.answers["fapiPrivateV3GetPositionRisk"] = [
        {"symbol": "BTCUSDT", "positionSide": "LONG", "positionAmt": "0.002", "entryPrice": "60000"},
        {"symbol": "BTCUSDT", "positionSide": "SHORT", "positionAmt": "-0.001", "entryPrice": "61000"}]
    with pytest.raises(ExchangeError, match="hedge"):
        ex.position("BTCUSDT")


def test_balance_is_the_usdt_wallet_balance(ex):
    ex._x.answers["fapiPrivateV3GetAccount"] = {"assets": [
        {"asset": "BNB", "walletBalance": "1.0", "marginBalance": "1.0"},
        {"asset": "USDT", "walletBalance": "5000.25", "marginBalance": "5100.00"}]}
    assert ex.balance_usdt() == 5000.25


def test_balance_without_usdt_is_an_error(ex):
    ex._x.answers["fapiPrivateV3GetAccount"] = {"assets": []}
    with pytest.raises(ExchangeError):
        ex.balance_usdt()


def test_rules_from_exchange_filters(ex):
    ex._x.answers["market"] = {"info": {"filters": [
        {"filterType": "PRICE_FILTER", "tickSize": "0.10", "minPrice": "261.10", "maxPrice": "809484"},
        {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001", "maxQty": "1000"},
        {"filterType": "MARKET_LOT_SIZE", "stepSize": "0.001", "minQty": "0.001", "maxQty": "120"},
        {"filterType": "MIN_NOTIONAL", "notional": "100"},
    ]}}
    assert ex.rules("BTCUSDT") == MarketRules(tick=0.1, step=0.001, min_qty=0.001, min_notional=100.0)
    assert _calls(ex, "market") == [("BTC/USDT:USDT",)]


def test_prepare_sets_isolated_and_leverage_5(ex):
    ex._x.answers["fetch_position_mode"] = {"hedged": False}
    ex.prepare("BTCUSDT")
    assert _calls(ex, "set_margin_mode") == [("isolated", "BTC/USDT:USDT")]
    assert _calls(ex, "set_leverage") == [(5, "BTC/USDT:USDT")]
    # ccxt's fetch_position_mode(symbol) looks the market up without loading the markets
    assert [n for n, _ in ex._x.calls][:2] == ["load_markets", "fetch_position_mode"]


@pytest.mark.parametrize("mode", [{"hedged": True}, {"hedged": None}, {}])
def test_prepare_refuses_hedge_mode(ex, mode):
    ex._x.answers["fetch_position_mode"] = mode
    with pytest.raises(HedgeMode, match="one-way"):      # account-wide: the runner refuses to start on it
        ex.prepare("BTCUSDT")
    assert _calls(ex, "set_margin_mode") == [] and _calls(ex, "set_leverage") == []


def test_adapter_and_fake_satisfy_the_protocol(ex):
    assert isinstance(ex, Exchange)
    assert isinstance(FakeExchange(), Exchange)


# --- the real ccxt, offline (HTTP session replaced) ----------------------------------------------------------------

BTC_INFO = {
    "symbol": "BTCUSDT", "pair": "BTCUSDT", "contractType": "PERPETUAL", "deliveryDate": 4133404800000,
    "onboardDate": 1569398400000, "status": "TRADING", "maintMarginPercent": "2.5000",
    "requiredMarginPercent": "5.0000", "baseAsset": "BTC", "quoteAsset": "USDT", "marginAsset": "USDT",
    "pricePrecision": 2, "quantityPrecision": 3, "baseAssetPrecision": 8, "quotePrecision": 8,
    "underlyingType": "COIN", "underlyingSubType": ["PoW"], "triggerProtect": "0.0500", "liquidationFee": "0.012500",
    "marketTakeBound": "0.05", "maxMoveOrderLimit": 10000,
    "filters": [
        {"filterType": "PRICE_FILTER", "minPrice": "261.10", "maxPrice": "809484", "tickSize": "0.10"},
        {"filterType": "LOT_SIZE", "stepSize": "0.001", "maxQty": "1000", "minQty": "0.001"},
        {"filterType": "MARKET_LOT_SIZE", "stepSize": "0.001", "maxQty": "120", "minQty": "0.001"},
        {"filterType": "MAX_NUM_ORDERS", "limit": 200},
        {"filterType": "MAX_NUM_ALGO_ORDERS", "limit": 10},
        {"filterType": "MIN_NOTIONAL", "notional": "100"},
        {"filterType": "PERCENT_PRICE", "multiplierUp": "1.0500", "multiplierDown": "0.9500",
         "multiplierDecimal": "4"},
    ],
    "orderTypes": ["LIMIT", "MARKET", "STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET",
                   "TRAILING_STOP_MARKET"],
    "timeInForce": ["GTC", "IOC", "FOK", "GTX", "GTD"],
}


class _Resp:
    def __init__(self, status, payload):
        self.status_code = status
        self.reason = "OK" if status < 400 else "Bad Request"
        self.text = payload if isinstance(payload, str) else json.dumps(payload)      # a str: a raw (HTML) body
        self.content = self.text.encode()
        self.headers = {"Content-Type": "application/json"}
        self.encoding = None

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"{self.status_code}", response=self)


def _algo(p, status="NEW"):
    return {"algoId": 3358, "clientAlgoId": p.get("clientAlgoId", "?"), "algoType": "CONDITIONAL",
            "orderType": p.get("type", "STOP_MARKET"), "symbol": "BTCUSDT", "side": p.get("side", "SELL"),
            "positionSide": "BOTH", "timeInForce": "GTC", "quantity": p.get("quantity", "0.002"),
            "algoStatus": status, "triggerPrice": p.get("triggerPrice", "59000.00"), "price": "0.00",
            "workingType": p.get("workingType", "MARK_PRICE"), "reduceOnly": p.get("reduceOnly") == "true",
            "closePosition": False, "priceProtect": False, "createTime": 1763458576201, "updateTime": 1763458576201,
            "triggerTime": 0, "goodTillDate": 0}


def _regular(p, status="NEW"):
    return {"orderId": 11, "symbol": "BTCUSDT", "status": status, "clientOrderId": p.get("newClientOrderId", "?"),
            "price": p.get("price", "0"), "avgPrice": "0.00", "origQty": p.get("quantity", "0.002"),
            "executedQty": "0", "cumQuote": "0", "timeInForce": p.get("timeInForce", "GTC"),
            "type": p.get("type", "LIMIT"), "reduceOnly": p.get("reduceOnly") == "true", "side": p.get("side", "BUY"),
            "positionSide": "BOTH", "stopPrice": "0", "workingType": "CONTRACT_PRICE", "origType": "LIMIT",
            "updateTime": 1763458576201}


@pytest.fixture
def http_ex(monkeypatch):
    pytest.importorskip("ccxt")
    ex = CcxtUsdm(KEY, SECRET)
    ex._x.enableRateLimit = False
    sent = []
    # the account as Binance keeps it: position mode, each symbol's margin type, a refusal of the margin change, the
    # orders by client id, and how the next order POST fails (None: it does not)
    state = {"dual": False, "margin": {}, "margin_refusal": None, "orders": {}, "post": None}

    def place(make, p):
        """POST an order. Binance refuses a client id only while its order is open (-4116). ``state["post"]``:
        ``"timeout"`` / ``"-1007"`` = the order lands but the answer is lost / unknown; ``"lost"`` = a timeout and
        nothing lands; a dict = a rejection; a tuple = (HTTP status, body), and nothing lands; an exception = raised by
        the HTTP layer, and nothing lands."""
        cid = p.get("clientAlgoId") or p.get("newClientOrderId")
        how = state["post"]
        if isinstance(how, BaseException):
            raise how
        if isinstance(how, tuple):
            return _Resp(*how)
        if isinstance(how, dict):
            return _Resp(400, how)
        if how == "lost":
            import requests
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=10)")
        prev = state["orders"].get(cid)
        if prev and (prev.get("algoStatus") or prev.get("status")) == "NEW":
            return _Resp(400, {"code": -4116, "msg": "ClientOrderId is duplicated."})
        state["orders"][cid] = o = make(p)
        if how == "timeout":
            import requests
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=10)")
        if how == "-1007":                       # Binance: HTTP 5XX means the execution status is UNKNOWN
            return _Resp(503, {"code": -1007, "msg": "Timeout waiting for response from backend server. "
                                                     "Send status unknown; execution status unknown."})
        return o

    def lookup(p):
        o = state["orders"].get(p.get("clientAlgoId") or p.get("origClientOrderId"))
        return o if o else _Resp(400, {"code": -2013, "msg": "Order does not exist."})

    def cancel(status_key, answer):
        def route(p):
            o = lookup(p)
            if isinstance(o, _Resp):
                return _Resp(400, {"code": -2011, "msg": "Unknown order sent."})
            o[status_key] = "CANCELED"
            return answer(p)
        return route

    def margin_type(p):
        if state["margin_refusal"]:
            return _Resp(400, state["margin_refusal"])
        if state["margin"].get(p["symbol"]) == p["marginType"]:
            return _Resp(400, {"code": -4046, "msg": "No need to change margin type."})
        state["margin"][p["symbol"]] = p["marginType"]
        return {"code": 200, "msg": "success"}

    def request(method, url, data=None, headers=None, **kw):
        u = urlparse(url)
        params = {k: v[0] for k, v in parse_qs(u.query or (data.decode() if data else "")).items()}
        sent.append({"method": method, "host": u.hostname, "path": u.path, "params": params, "headers": headers})
        route = {
            ("GET", "/fapi/v1/exchangeInfo"): lambda p: {"timezone": "UTC", "serverTime": 1, "symbols": [BTC_INFO],
                                                         "assets": [], "rateLimits": []},
            ("POST", "/fapi/v1/algoOrder"): lambda p: place(_algo, p),
            ("GET", "/fapi/v1/algoOrder"): lookup,
            ("DELETE", "/fapi/v1/algoOrder"): cancel("algoStatus", lambda p: {
                "algoId": 3358, "clientAlgoId": p.get("clientAlgoId"), "code": "200", "msg": "success"}),
            ("POST", "/fapi/v1/order"): lambda p: place(_regular, p),
            ("GET", "/fapi/v1/order"): lookup,
            ("DELETE", "/fapi/v1/order"): cancel("status", lambda p: _regular(p, "CANCELED")),
            ("GET", "/fapi/v1/openOrders"): lambda p: [],
            ("GET", "/fapi/v1/openAlgoOrders"): lambda p: [_algo({"clientAlgoId": SL})],
            ("GET", "/fapi/v1/positionSide/dual"): lambda p: {"dualSidePosition": state["dual"]},
            ("POST", "/fapi/v1/marginType"): margin_type,
            ("POST", "/fapi/v1/leverage"): lambda p: {"symbol": p["symbol"], "leverage": int(p["leverage"]),
                                                      "maxNotionalValue": "480000000"},
        }.get((method, u.path))
        if not route:
            return _Resp(404, {"code": -1, "msg": f"no route {method} {u.path}"})
        r = route(params)
        return r if isinstance(r, _Resp) else _Resp(200, r)

    monkeypatch.setattr(ex._x.session, "request", request)
    ex.sent = sent
    ex.state = state
    return ex


def _last(ex, path):
    return [s for s in ex.sent if s["path"] == path][-1]


def test_real_ccxt_talks_only_to_the_testnet_host(http_ex):
    http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert {s["host"] for s in http_ex.sent} == {"demo-fapi.binance.com"}


def test_real_ccxt_limit_request(http_ex):
    http_ex.place_limit("BTCUSDT", "sell", 0.002, 61000.0, T1, reduce_only=True)
    p = _last(http_ex, "/fapi/v1/order")["params"]
    assert p["symbol"] == "BTCUSDT" and p["side"] == "SELL" and p["type"] == "LIMIT"
    assert p["quantity"] == "0.002" and p["price"] == "61000" and p["timeInForce"] == "GTC"
    assert p["newClientOrderId"] == T1 and p["reduceOnly"] == "true"


def test_real_ccxt_stop_goes_to_the_algo_order_api(http_ex):
    http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)
    s = _last(http_ex, "/fapi/v1/algoOrder")
    assert s["method"] == "POST"
    p = s["params"]
    assert p["algoType"] == "CONDITIONAL" and p["type"] == "STOP_MARKET" and p["side"] == "SELL"
    assert p["triggerPrice"] == "59000" and p["quantity"] == "0.002"
    assert p["clientAlgoId"] == SL and p["reduceOnly"] == "true" and p["workingType"] == "MARK_PRICE"
    assert not [x for x in http_ex.sent if x["path"] == "/fapi/v1/order"]


def test_real_ccxt_stop_lookup_and_cancel_use_the_algo_api(http_ex):
    http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)
    assert http_ex.order("BTCUSDT", SL) == {"status": "open", "filled": 0.0, "avg": 0.0}
    g = _last(http_ex, "/fapi/v1/algoOrder")
    assert g["method"] == "GET" and g["params"]["clientAlgoId"] == SL
    http_ex.cancel("BTCUSDT", SL)
    d = _last(http_ex, "/fapi/v1/algoOrder")
    assert d["method"] == "DELETE" and d["params"]["clientAlgoId"] == SL


def test_real_ccxt_entry_lookup_and_cancel_use_the_order_api(http_ex):
    http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert http_ex.order("BTCUSDT", E)["status"] == "open"
    assert _last(http_ex, "/fapi/v1/order")["params"]["origClientOrderId"] == E
    http_ex.cancel("BTCUSDT", E)
    d = _last(http_ex, "/fapi/v1/order")
    assert d["method"] == "DELETE" and d["params"]["origClientOrderId"] == E
    assert http_ex.order("BTCUSDT", E)["status"] == "canceled"


def test_real_ccxt_unknown_ids_are_not_found(http_ex):
    assert http_ex.order("BTCUSDT", E) is None                    # Binance -2013 -> ccxt OrderNotFound
    assert http_ex.order("BTCUSDT", SL) is None


def _order_posts(ex, path):
    return [s for s in ex.sent if s["method"] == "POST" and s["path"] == path]


def test_real_ccxt_entry_is_looked_up_before_it_is_sent(http_ex):
    http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    (get, post) = [s for s in http_ex.sent if s["path"] == "/fapi/v1/order"]
    assert (get["method"], get["params"]["origClientOrderId"]) == ("GET", E)
    assert (post["method"], post["params"]["newClientOrderId"]) == ("POST", E)


@pytest.mark.parametrize("how", ["timeout", "-1007"])
def test_real_ccxt_entry_that_landed_is_sent_once_even_after_it_filled(http_ex, how):
    # the review's case: the entry's answer is lost but the order landed (and later fills); the immediate call and a
    # retry after a restart both find it. Binance would otherwise accept the id again: a 2nd position, 2x the risk.
    http_ex.state["post"] = how
    assert http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E) == "11"
    http_ex.state["post"] = None
    http_ex.state["orders"][E]["status"] = "FILLED"
    assert http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E) == "11"           # the retry
    assert len(_order_posts(http_ex, "/fapi/v1/order")) == 1


@pytest.mark.parametrize("how", ["timeout", "-1007"])
def test_real_ccxt_stop_that_landed_is_sent_once(http_ex, how):
    http_ex.state["post"] = how
    assert http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL) == "3358"
    assert len(_order_posts(http_ex, "/fapi/v1/algoOrder")) == 1
    assert _last(http_ex, "/fapi/v1/algoOrder")["params"]["clientAlgoId"] == SL      # looked up on the algo API


def test_real_ccxt_rejected_order_raises(http_ex):
    http_ex.state["post"] = {"code": -2019, "msg": "Margin is insufficient."}
    with pytest.raises(ExchangeError, match="-2019"):
        http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)
    assert http_ex.state["orders"] == {}


@pytest.mark.parametrize("how", [
    "lost",
    (503, {"code": -1007, "msg": "Timeout waiting for response from backend server. Send status unknown; execution "
                                 "status unknown."}),
    (503, {"msg": "Unknown error, please check your request or try again later."}),
    (500, {"code": -1006, "msg": "An unexpected response was received from the message bus. Execution status "
                                 "unknown."}),
], ids=["timeout", "-1007", "503-unknown", "-1006"])
def test_real_ccxt_an_order_of_unknown_outcome_is_outcome_unknown(http_ex, how):
    # Binance: "the API request is successfully sent but not get a response ... the execution status is UNKNOWN"
    http_ex.state["post"] = how
    with pytest.raises(OutcomeUnknown):
        http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert http_ex.state["orders"] == {}                          # not found by the lookup that follows either


@pytest.mark.parametrize("how", [
    {"code": -2019, "msg": "Margin is insufficient."},
    (429, {"code": -1003, "msg": "Too many requests; current limit is 2400 requests per minute."}),
    {"code": -1021, "msg": "Timestamp for this request is outside of the recvWindow."},
], ids=["-2019", "rate-limit", "-1021"])
def test_real_ccxt_a_refused_order_is_not_outcome_unknown(http_ex, how):
    http_ex.state["post"] = how
    with pytest.raises(ExchangeError) as e:
        http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert not isinstance(e.value, OutcomeUnknown)


def test_a_timeout_is_outcome_unknown_and_a_refusal_is_not(ex):
    ex._x.answers["create_order"] = FakeRequestTimeout("binanceusdm POST https://demo-fapi.binance.com timed out")
    with pytest.raises(OutcomeUnknown):
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    ex._x.answers["create_order"] = FakeCcxtError('binanceusdm {"code":-2019,"msg":"Margin is insufficient."}')
    with pytest.raises(ExchangeError) as e:
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert not isinstance(e.value, OutcomeUnknown)


def test_an_exchange_error_with_no_binance_code_is_outcome_unknown(ex):
    # ccxt raises a plain ExchangeError for an answer it cannot attribute (an HTML 5XX, a body it cannot decode)
    ex._x.answers["create_order"] = FakeCcxtError("binanceusdm POST https://demo-fapi.binance.com/fapi/v1/order 524")
    with pytest.raises(OutcomeUnknown):
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)


@pytest.mark.parametrize("how", [
    "content-decoding",
    (505, "<html><body>HTTP Version Not Supported</body></html>"),
    (507, "<html><body>Insufficient Storage</body></html>"),
    (523, "<html><body>Origin is unreachable</body></html>"),
    (524, "<html><body>A timeout occurred</body></html>"),
], ids=["content-decoding", "505", "507", "523", "524"])
def test_real_ccxt_an_uncoded_exchange_error_is_outcome_unknown(http_ex, how):
    import requests
    http_ex.state["post"] = (requests.exceptions.ContentDecodingError("Received response with content-encoding: gzip, "
                                                                      "but failed to decode it.")
                             if how == "content-decoding" else how)
    with pytest.raises(OutcomeUnknown):
        http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)
    assert http_ex.state["orders"] == {}


@pytest.mark.parametrize("how", [
    (400, {"code": -1003, "msg": "Too much request weight used"}),
    (400, {"code": -1015, "msg": "Too many new orders; current limit is 300 orders per TEN_SECONDS."}),
], ids=["-1003", "-1015"])
def test_real_ccxt_a_rate_limit_without_a_429_is_outcome_unknown(http_ex, how):
    # ccxt 4.5.92 raises RateLimitExceeded, a NetworkError (not DDoSProtection), for these: the safe side
    http_ex.state["post"] = how
    with pytest.raises(OutcomeUnknown):
        http_ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)


@pytest.mark.parametrize("text", [
    'binanceusdm {"code":-1007,"msg":"Timeout waiting for response from backend server."}',
    "binanceusdm 503 Unknown error, please check your request or try again later.",
    'binanceusdm {"code":-1006,"msg":"An unexpected response was received. Execution status unknown."}',
], ids=["-1007", "503-unknown", "-1006"])
def test_an_exchange_error_that_says_the_outcome_is_unknown_is_outcome_unknown(ex, text):
    # whatever class ccxt picks for it (a version that maps these codes to an ExchangeError, say)
    ex._x.answers["create_order"] = FakeCcxtError(text)
    with pytest.raises(OutcomeUnknown):
        ex.place_limit("BTCUSDT", "buy", 0.002, 60000.0, E)


SL_2021 = "u2a-2021abdb2cd11cd8-sl"                    # client_id("BTCUSDT:ARMED:1790319600000:1", "sl")


def test_real_ccxt_stop_rejected_with_2021_is_stop_would_trigger(http_ex):
    http_ex.state["post"] = {"code": -2021, "msg": "Order would immediately trigger."}
    with pytest.raises(StopWouldTrigger, match="-2021"):
        http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)


@pytest.mark.parametrize("how", [{"code": -2019, "msg": "Margin is insufficient."}, "lost"], ids=["-2019", "timeout"])
def test_real_ccxt_other_stop_errors_are_not_stop_would_trigger_even_with_2021_in_the_id(http_ex, how):
    # the review's case: the stop id's hash starts with 2021, so the error text carries "-2021" (u2a-2021...)
    assert client_id("BTCUSDT:ARMED:1790319600000:1", "sl") == SL_2021
    http_ex.state["post"] = how
    with pytest.raises(ExchangeError, match="-2021") as e:
        http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL_2021)
    assert not isinstance(e.value, StopWouldTrigger)


@pytest.mark.parametrize("err", [
    FakeRequestTimeout(f"binanceusdm POST https://demo-fapi.binance.com/fapi/v1/algoOrder?clientAlgoId={SL_2021} "
                       f"timed out"),
    FakeCcxtError('binanceusdm {"code":-20210,"msg":"not -2021"}'),
], ids=["id-in-the-text", "another-code"])
def test_a_stop_error_with_2021_in_its_raw_text_is_not_stop_would_trigger(ex, err):
    ex._x.answers["create_order"] = err
    with pytest.raises(ExchangeError) as e:
        ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL_2021)
    assert not isinstance(e.value, StopWouldTrigger)


def test_a_stop_refused_as_immediately_fillable_is_stop_would_trigger(ex):
    # ccxt maps Binance USD-M -2021 (and -4142) to OrderImmediatelyFillable, whatever the message says
    ex._x.answers["create_order"] = FakeOrderImmediatelyFillable("binanceusdm Order would immediately trigger.")
    with pytest.raises(StopWouldTrigger):
        ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)


def test_only_a_stop_is_stop_would_trigger(ex):
    ex._x.answers["create_order"] = FakeCcxtError('binanceusdm {"code":-2021,"msg":"Order would immediately trigger."}')
    with pytest.raises(StopWouldTrigger):
        ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)
    with pytest.raises(ExchangeError) as e:
        ex.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True)
    assert not isinstance(e.value, StopWouldTrigger)


def test_real_ccxt_live_reduce_only_order_placed_again_is_the_same_order(http_ex):
    a = http_ex.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True)
    assert http_ex.place_limit("BTCUSDT", "sell", 0.001, 65000.0, T1, reduce_only=True) == a          # -4116: it
    with pytest.raises(ExchangeError, match="-4116"):
        http_ex.place_limit("BTCUSDT", "sell", 0.002, 65000.0, T1, reduce_only=True)    # another order: refused


def test_real_ccxt_open_orders_include_stops(http_ex):
    assert http_ex.open_orders("BTCUSDT") == [
        {"client_id": SL, "side": "sell", "type": "STOP_MARKET", "qty": 0.002, "price": 59000.0}]


def test_real_ccxt_rules(http_ex):
    assert http_ex.rules("BTCUSDT") == MarketRules(0.1, 0.001, 0.001, 100.0)


def _posts(ex):
    return [s["path"] for s in ex.sent if s["method"] == "POST"]


def test_real_ccxt_prepare_as_the_first_call(http_ex):
    http_ex.prepare("BTCUSDT")                   # before any rules() / order: ccxt has not loaded the markets yet
    assert _last(http_ex, "/fapi/v1/positionSide/dual")["method"] == "GET"
    m = _last(http_ex, "/fapi/v1/marginType")["params"]
    assert m["symbol"] == "BTCUSDT" and m["marginType"] == "ISOLATED"
    lev = _last(http_ex, "/fapi/v1/leverage")["params"]
    assert lev["symbol"] == "BTCUSDT" and lev["leverage"] == "5"
    assert _posts(http_ex) == ["/fapi/v1/marginType", "/fapi/v1/leverage"]


def test_real_ccxt_prepare_is_idempotent(http_ex):
    http_ex.prepare("BTCUSDT")
    http_ex.prepare("BTCUSDT")                   # already isolated: Binance -4046 "No need to change margin type."
    assert http_ex.state["margin"] == {"BTCUSDT": "ISOLATED"}
    assert _posts(http_ex) == ["/fapi/v1/marginType", "/fapi/v1/leverage"] * 2


def test_real_ccxt_prepare_after_a_restart(http_ex):
    http_ex.state["margin"]["BTCUSDT"] = "ISOLATED"          # set by an earlier run: the first call gets -4046
    http_ex.prepare("BTCUSDT")
    assert _posts(http_ex) == ["/fapi/v1/marginType", "/fapi/v1/leverage"]


def test_real_ccxt_prepare_other_margin_refusals_still_raise(http_ex):
    http_ex.state["margin_refusal"] = {"code": -4048, "msg": "Margin type cannot be changed if there exists position."}
    with pytest.raises(ExchangeError, match="-4048"):
        http_ex.prepare("BTCUSDT")
    assert _posts(http_ex) == ["/fapi/v1/marginType"]          # no leverage change on a symbol that is not isolated


def test_real_ccxt_prepare_refuses_hedge_mode(http_ex):
    http_ex.state["dual"] = True
    with pytest.raises(HedgeMode, match="one-way"):      # account-wide: the runner refuses to start on it
        http_ex.prepare("BTCUSDT")
    assert _posts(http_ex) == []


def test_real_ccxt_does_not_log_the_key(http_ex, caplog):
    caplog.set_level(logging.DEBUG)
    http_ex.place_stop_market("BTCUSDT", "sell", 59000.0, 0.002, SL)
    assert any(s["headers"].get("X-MBX-APIKEY") == KEY for s in http_ex.sent)       # it is sent ...
    assert KEY not in caplog.text and SECRET not in caplog.text                      # ... never logged


def test_real_ccxt_error_is_redacted(http_ex):
    with pytest.raises(ExchangeError) as e:
        http_ex.position("BTCUSDT")                      # no route → HTTP 404
    assert KEY not in str(e.value) and SECRET not in str(e.value)


@pytest.mark.parametrize("down", ["timeout", "reset", "503"])
def test_real_ccxt_network_error_reads_the_same_on_every_request(http_ex, monkeypatch, down):
    # ccxt puts the request URL into a network error, and a signed GET carries a fresh timestamp and signature in its
    # query: the executor's alert of a failing poll would read new every 30 s, and notify.OncePer (exact text) would
    # send each one. The query is stripped; the host and path stay.
    import requests

    def request(method, url, **kw):
        if down == "timeout":
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=10)")
        if down == "reset":
            raise requests.exceptions.ConnectionError("Connection aborted.")
        r = _Resp(503, {})
        r.reason, r.text = "Service Unavailable", "<html><body>503 Service Temporarily Unavailable</body></html>"
        return r
    monkeypatch.setattr(http_ex._x.session, "request", request)
    texts = []
    for now in (1776348000000, 1776348030000):                          # two polls, 30 s apart
        monkeypatch.setattr(http_ex._x, "milliseconds", lambda now=now: now)
        with pytest.raises(ExchangeError) as e:
            http_ex.position("BTCUSDT")
        texts.append(str(e.value))
    assert texts[0] == texts[1]
    assert "https://demo-fapi.binance.com/fapi/v3/positionRisk?<query>" in texts[0]
    assert "timestamp" not in texts[0] and "signature" not in texts[0]


def test_real_ccxt_futures_sandbox_is_refused_per_request(monkeypatch):
    # why CcxtUsdm uses demo trading (plan Task 3 amendment): ccxt still switches to the old futures sandbox
    # (testnet.binancefuture.com), but refuses each private request there unless an option silences the deprecation
    ccxt = pytest.importorskip("ccxt")
    sent = []

    def request(method, url, **kw):
        sent.append(urlparse(url).hostname)
        return _Resp(200, {"assets": []})

    x = ccxt.binanceusdm({"apiKey": KEY, "secret": SECRET, "options": {"defaultType": "future"}})
    x.set_sandbox_mode(True)                                         # accepted ...
    assert urlparse(x.urls["api"]["fapiPrivateV3"]).hostname == "testnet.binancefuture.com"
    monkeypatch.setattr(x.session, "request", request)
    with pytest.raises(ccxt.NotSupported, match="sandbox mode is not supported for futures"):
        x.fapiPrivateV3GetAccount()                                  # ... the request is not
    assert sent == []
    x.options["disableFuturesSandboxWarning"] = True                 # the opt-out the amendment did not choose
    x.fapiPrivateV3GetAccount()
    assert sent == ["testnet.binancefuture.com"]


def test_exec_extra_pins_the_ccxt_the_adapter_was_tested_with():
    # ccxt < 4.5.85 does not send our client id as clientAlgoId on stops; < 4.5.7 has no enable_demo_trading. The
    # adapter also leans on version details (the demo host map, error classes and texts), so the image pins 4.5.92.
    import tomllib
    from pathlib import Path
    project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["optional-dependencies"]["exec"] == ["ccxt==4.5.92"]
    ccxt = pytest.importorskip("ccxt")
    assert ccxt.__version__ == "4.5.92"


# --- FakeExchange semantics -------------------------------------------------------------------------------------------

RULES = MarketRules(0.01, 0.001, 0.001, 5.0)


@pytest.fixture
def fx():
    return FakeExchange(balance=10_000.0, rules=RULES)


def _long(fx, qty=1.0, px=100.0, cid="u2a-0000000000000000-e"):
    fx.place_limit("BTCUSDT", "buy", qty, px, cid)
    fx.fill(cid, qty, px)


def test_fake_limit_rests_then_fills(fx):
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    assert fx.order("BTCUSDT", E) == {"status": "open", "filled": 0.0, "avg": 0.0}
    assert fx.open_orders("BTCUSDT") == [{"client_id": E, "side": "buy", "type": "LIMIT", "qty": 1.0, "price": 100.0}]
    assert fx.position("BTCUSDT") == (0.0, 0.0)
    fx.fill(E, 0.4, 100.0)                                        # partial
    assert fx.order("BTCUSDT", E) == {"status": "open", "filled": 0.4, "avg": 100.0}
    assert fx.position("BTCUSDT") == (0.4, 100.0)
    fx.fill(E, 0.6, 100.0)
    assert fx.order("BTCUSDT", E) == {"status": "closed", "filled": 1.0, "avg": 100.0}
    assert fx.position("BTCUSDT") == (1.0, 100.0)
    assert fx.open_orders("BTCUSDT") == []


def test_fake_quantities_are_exact(fx):
    fx.place_limit("BTCUSDT", "buy", 0.3, 100.0, E)
    for _ in range(3):
        fx.fill(E, 0.1, 100.0)
    assert fx.position("BTCUSDT") == (0.3, 100.0)                 # not 0.30000000000000004
    assert fx.order("BTCUSDT", E)["status"] == "closed"


def test_fake_short_position_is_negative(fx):
    fx.place_limit("BTCUSDT", "sell", 2.0, 100.0, E)
    fx.fill(E, 2.0, 100.0)
    assert fx.position("BTCUSDT") == (-2.0, 100.0)


@pytest.mark.parametrize("place", [
    lambda fx: fx.place_limit("BTCUSDT", "sell", 1.0, 110.0, T1, reduce_only=True),
    lambda fx: fx.place_stop_market("BTCUSDT", "sell", 90.0, 1.0, SL),
    lambda fx: fx.place_market_reduce("BTCUSDT", "sell", 1.0, MH),
])
def test_fake_reduce_only_cannot_open(fx, place):
    fx.set_mark("BTCUSDT", 100.0)
    with pytest.raises(ExchangeError, match="ReduceOnly"):
        place(fx)
    assert fx.position("BTCUSDT") == (0.0, 0.0) and fx.open_orders("BTCUSDT") == []


def test_fake_reduce_only_cannot_add_to_the_position(fx):
    _long(fx)
    with pytest.raises(ExchangeError, match="ReduceOnly"):
        fx.place_limit("BTCUSDT", "buy", 1.0, 90.0, T1, reduce_only=True)
    fx.set_mark("BTCUSDT", 100.0)
    with pytest.raises(ExchangeError, match="ReduceOnly"):
        fx.place_stop_market("BTCUSDT", "buy", 120.0, 1.0, SL)


def test_fake_reduce_only_never_flips(fx):
    _long(fx)
    fx.place_stop_market("BTCUSDT", "sell", 95.0, 1.0, SL)
    fx.place_limit("BTCUSDT", "sell", 1.0, 110.0, T1, reduce_only=True)
    fx.set_mark("BTCUSDT", 110.0)                                 # TP fills at its limit
    assert fx.order("BTCUSDT", T1) == {"status": "closed", "filled": 1.0, "avg": 110.0}
    assert fx.position("BTCUSDT") == (0.0, 0.0)
    fx.set_mark("BTCUSDT", 90.0)                                  # stop triggers with nothing left to reduce
    assert fx.order("BTCUSDT", SL) == {"status": "canceled", "filled": 0.0, "avg": 0.0}
    assert fx.position("BTCUSDT") == (0.0, 0.0)                   # not short


def test_fake_tp_without_reduce_only_is_refused_not_flipped(fx):
    _long(fx)                                                     # long 1.0 @ 100
    with pytest.raises(ValueError, match="reduce"):
        fx.place_limit("BTCUSDT", "sell", 2.0, 110.0, T1)          # a TP that forgot reduce_only=True
    fx.set_mark("BTCUSDT", 110.0)
    assert fx.position("BTCUSDT") == (1.0, 100.0)                 # still long, never (-1.0, 110.0)
    assert fx.open_orders("BTCUSDT") == []


@pytest.mark.parametrize("place", REDUCE_ONLY_MISUSE)
def test_fake_only_the_entry_leg_goes_without_reduce_only(fx, place):
    _long(fx)
    fx.set_mark("BTCUSDT", 100.0)
    with pytest.raises(ValueError, match="reduce"):
        place(fx)
    assert fx.position("BTCUSDT") == (1.0, 100.0) and fx.open_orders("BTCUSDT") == []


def test_fake_reduce_only_fill_is_clipped_to_the_position(fx):
    _long(fx, qty=1.0)
    fx.place_limit("BTCUSDT", "sell", 2.0, 110.0, T1, reduce_only=True)
    fx.fill(T1, 2.0, 110.0)
    assert fx.order("BTCUSDT", T1) == {"status": "canceled", "filled": 1.0, "avg": 110.0}
    assert fx.position("BTCUSDT") == (0.0, 0.0)


def test_fake_cancel_is_idempotent(fx):
    fx.cancel("BTCUSDT", "u2a-ffffffffffffffff-e")                # unknown
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    fx.cancel("BTCUSDT", E)
    fx.cancel("BTCUSDT", E)                                       # twice
    assert fx.order("BTCUSDT", E) == {"status": "canceled", "filled": 0.0, "avg": 0.0}
    _long(fx, cid="u2a-1111111111111111-e")
    fx.cancel("BTCUSDT", "u2a-1111111111111111-e")                # filled
    assert fx.order("BTCUSDT", "u2a-1111111111111111-e")["status"] == "closed"


def test_fake_cancel_keeps_a_partial_fill(fx):
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    fx.fill(E, 0.25, 100.0)
    fx.cancel("BTCUSDT", E)
    assert fx.order("BTCUSDT", E) == {"status": "canceled", "filled": 0.25, "avg": 100.0}
    assert fx.position("BTCUSDT") == (0.25, 100.0)


def test_fake_order_unknown_is_none(fx):
    assert fx.order("BTCUSDT", E) is None


def test_fake_stop_triggers_at_mark(fx):
    _long(fx, qty=1.0, px=100.0)
    fx.set_mark("BTCUSDT", 99.0)
    fx.place_stop_market("BTCUSDT", "sell", 98.0, 1.0, SL)
    assert fx.open_orders("BTCUSDT") == [
        {"client_id": SL, "side": "sell", "type": "STOP_MARKET", "qty": 1.0, "price": 98.0}]
    fx.set_mark("BTCUSDT", 98.01)
    assert fx.order("BTCUSDT", SL)["status"] == "open"
    fx.set_mark("BTCUSDT", 97.5)                                  # gaps through: fills at the mark
    assert fx.order("BTCUSDT", SL) == {"status": "closed", "filled": 1.0, "avg": 97.5}
    assert fx.position("BTCUSDT") == (0.0, 0.0)
    assert fx.balance_usdt() == pytest.approx(10_000.0 - 2.5)    # realized PnL lands in the wallet


def test_fake_buy_stop_protects_a_short(fx):
    fx.place_limit("BTCUSDT", "sell", 1.0, 100.0, E)
    fx.fill(E, 1.0, 100.0)
    fx.set_mark("BTCUSDT", 100.0)
    fx.place_stop_market("BTCUSDT", "buy", 102.0, 1.0, SL)
    fx.set_mark("BTCUSDT", 102.0)
    assert fx.order("BTCUSDT", SL) == {"status": "closed", "filled": 1.0, "avg": 102.0}
    assert fx.balance_usdt() == pytest.approx(10_000.0 - 2.0)


def test_fake_stop_that_would_trigger_immediately_is_rejected(fx):
    _long(fx)
    fx.set_mark("BTCUSDT", 97.0)
    with pytest.raises(StopWouldTrigger, match="immediately trigger"):
        fx.place_stop_market("BTCUSDT", "sell", 98.0, 1.0, SL)


def test_fake_limits_fill_when_the_mark_crosses(fx):
    fx.set_mark("BTCUSDT", 105.0)
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    fx.set_mark("BTCUSDT", 100.5)
    assert fx.order("BTCUSDT", E)["status"] == "open"
    fx.set_mark("BTCUSDT", 99.0)
    assert fx.order("BTCUSDT", E) == {"status": "closed", "filled": 1.0, "avg": 100.0}
    assert fx.position("BTCUSDT") == (1.0, 100.0)


def test_fake_marketable_limit_fills_on_placement(fx):
    fx.set_mark("BTCUSDT", 99.0)
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    assert fx.order("BTCUSDT", E)["status"] == "closed"


def test_fake_marks_are_per_symbol(fx):
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    fx.set_mark("ETHUSDT", 50.0)
    assert fx.order("BTCUSDT", E)["status"] == "open"


def test_fake_market_reduce_closes_at_mark(fx):
    _long(fx, qty=1.0, px=100.0)
    fx.set_mark("BTCUSDT", 103.0)
    fx.place_market_reduce("BTCUSDT", "sell", 1.0, MH)
    assert fx.order("BTCUSDT", MH) == {"status": "closed", "filled": 1.0, "avg": 103.0}
    assert fx.position("BTCUSDT") == (0.0, 0.0)
    assert fx.balance_usdt() == pytest.approx(10_003.0)


def test_fake_market_reduce_needs_a_mark(fx):
    _long(fx)
    with pytest.raises(ExchangeError, match="mark"):
        fx.place_market_reduce("BTCUSDT", "sell", 1.0, MH)


@pytest.mark.parametrize("qty, price, match", [
    (0.0015, 100.0, "step"), (0.0005, 100.0, "step|min"), (1.0, 100.005, "tick"), (0.01, 100.0, "notional"),
])
def test_fake_enforces_exchange_filters(fx, qty, price, match):
    with pytest.raises(ExchangeError, match=match):
        fx.place_limit("BTCUSDT", "buy", qty, price, E)


def test_fake_reduce_only_is_exempt_from_min_notional(fx):
    _long(fx, qty=1.0)
    fx.place_limit("BTCUSDT", "sell", 0.01, 110.0, T1, reduce_only=True)       # notional 1.1 < 5: allowed
    assert fx.order("BTCUSDT", T1)["status"] == "open"


def test_fake_rejects_a_duplicate_open_client_id(fx):
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    with pytest.raises(ExchangeError, match="duplicate"):
        fx.place_limit("BTCUSDT", "buy", 1.0, 99.0, E)


def test_fake_live_order_placed_again_is_the_same_order(fx):
    _long(fx)
    a = fx.place_limit("BTCUSDT", "sell", 0.5, 110.0, T1, reduce_only=True)
    assert fx.place_limit("BTCUSDT", "sell", 0.5, 110.0, T1, reduce_only=True) == a
    assert len(fx.open_orders("BTCUSDT")) == 1
    with pytest.raises(ExchangeError, match="duplicate"):
        fx.place_limit("BTCUSDT", "sell", 0.4, 110.0, T1, reduce_only=True)


@pytest.mark.parametrize("then", [
    pytest.param(lambda fx: fx.fill(E, 1.0, 100.0), id="filled"),
    pytest.param(lambda fx: (fx.fill(E, 0.4, 100.0), fx.cancel("BTCUSDT", E)), id="partly-filled-then-cancelled"),
    pytest.param(lambda fx: fx.cancel("BTCUSDT", E), id="cancelled"),
])
def test_fake_entry_is_never_placed_twice(fx, then):
    # the review's restart case on the fake: an entry id names one order for good, whatever became of it
    a = fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    then(fx)
    pos = fx.position("BTCUSDT")
    assert fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E) == a
    assert fx.position("BTCUSDT") == pos and fx.open_orders("BTCUSDT") == []
    with pytest.raises(ExchangeError, match="duplicate"):
        fx.place_limit("BTCUSDT", "buy", 2.0, 100.0, E)           # another entry under the same id


def test_fake_done_reduce_only_order_can_be_placed_again(fx):
    # as on Binance: only a live order blocks its id, so a retry of a reduce-only leg looks it up first (Exchange)
    _long(fx, qty=2.0)
    fx.place_limit("BTCUSDT", "sell", 1.0, 110.0, T1, reduce_only=True)
    fx.fill(T1, 1.0, 110.0)
    fx.place_limit("BTCUSDT", "sell", 1.0, 110.0, T1, reduce_only=True)
    assert fx.order("BTCUSDT", T1) == {"status": "open", "filled": 0.0, "avg": 0.0}


def test_fake_stop_and_regular_orders_keep_to_their_legs(fx):
    _long(fx)
    fx.set_mark("BTCUSDT", 100.0)
    with pytest.raises(ValueError):
        fx.place_stop_market("BTCUSDT", "sell", 95.0, 1.0, T1)
    with pytest.raises(ValueError):
        fx.place_limit("BTCUSDT", "sell", 1.0, 110.0, SL, reduce_only=True)


def test_fake_prepare(fx):
    fx.prepare("BTCUSDT")
    assert fx.prepared == {"BTCUSDT": ("isolated", 5)}
    hedged = FakeExchange(hedge_mode=True)
    with pytest.raises(HedgeMode, match="one-way"):      # account-wide: the runner refuses to start on it
        hedged.prepare("BTCUSDT")


def test_fake_rules_and_balance(fx):
    assert fx.rules("SOLUSDT") == RULES
    assert fx.balance_usdt() == 10_000.0


def test_fake_fill_helper_guards(fx):
    fx.place_limit("BTCUSDT", "buy", 1.0, 100.0, E)
    with pytest.raises(ValueError):
        fx.fill(E, 1.5, 100.0)                                    # more than remains
    with pytest.raises(ValueError):
        fx.fill("u2a-ffffffffffffffff-e", 1.0, 100.0)             # unknown
    fx.cancel("BTCUSDT", E)
    with pytest.raises(ValueError):
        fx.fill(E, 1.0, 100.0)                                    # not open


# --- the real testnet (slow, needs keys) ------------------------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.skipif(not TESTNET_KEYS[0], reason="BINANCE_TESTNET_API_KEY not set")
def test_testnet_round_trip(monkeypatch):
    pytest.importorskip("ccxt")
    from u2algo.exec.sizing import round_price, round_qty_down
    monkeypatch.setenv("BINANCE_TESTNET_API_KEY", TESTNET_KEYS[0])
    monkeypatch.setenv("BINANCE_TESTNET_API_SECRET", TESTNET_KEYS[1])
    ex = connect("testnet")
    assert ex.balance_usdt() > 0
    r = ex.rules("BTCUSDT")
    assert 0 < r.tick < 100 and 0 < r.step < 1 and 0 < r.min_qty < 1 and 0 < r.min_notional < 1_000
    mark = float(ex._x.fapiPublicGetPremiumIndex({"symbol": "BTCUSDT"})["markPrice"])
    # 30 % below the mark, but not under Binance's PERCENT_PRICE floor (mark x multiplierDown), which it rejects
    pct = {f["filterType"]: f for f in ex._x.market("BTC/USDT:USDT")["info"]["filters"]}.get("PERCENT_PRICE")
    price = round_price(mark * max(0.70, float(pct["multiplierDown"]) + 0.01 if pct else 0.70), r.tick)
    qty = max(r.min_qty, round_qty_down(r.min_notional * 1.2 / price + r.step, r.step))
    cid = client_id(f"slow-test:{os.getpid()}:{mark}", "e")
    ex.place_limit("BTCUSDT", "buy", qty, price, cid)
    try:
        assert ex.order("BTCUSDT", cid)["status"] == "open"
        assert any(o["client_id"] == cid for o in ex.open_orders("BTCUSDT"))
    finally:
        ex.cancel("BTCUSDT", cid)
    assert ex.order("BTCUSDT", cid)["status"] == "canceled"
    ex.cancel("BTCUSDT", cid)                                     # idempotent on the real exchange too
    # ids never placed: Binance answers -2013 "Order does not exist." on both the order and the algo API (checked on
    # demo-fapi 2026-11-12), so a reduce-only leg looked up before its retry reads None, and its cancel is a no-op
    for leg in ("e", "sl"):
        unknown = client_id(f"slow-test-unknown:{os.getpid()}:{mark}", leg)
        assert ex.order("BTCUSDT", unknown) is None
        ex.cancel("BTCUSDT", unknown)
