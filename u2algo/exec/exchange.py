"""Exchange access for the executor: the ``Exchange`` protocol, the Binance USD-M testnet adapter and the mainnet lock.

- ``connect(mode)``: ``"testnet"`` → ``CcxtUsdm`` with the keys from ``BINANCE_TESTNET_API_KEY`` /
  ``BINANCE_TESTNET_API_SECRET`` (``MissingCredentials`` names them when either is unset). ``"mainnet"`` →
  ``MainnetLocked`` unless ``U2ALGO_ALLOW_MAINNET`` is exactly ``I_ACCEPT_REAL_MONEY_RISK`` **and**
  ``deploy/mainnet-approved.json`` (relative to the working directory, ``/app`` in the image) is a JSON object with
  non-empty ``recipe_hash``, ``approved_by`` and ``approved_at``. Plan D has no mainnet adapter (Phase 3), so an
  unlocked ``"mainnet"`` still raises ``NotImplementedError``; it never builds an exchange client.
- Binance's USD-M testnet is its Demo Trading environment (``demo-fapi.binance.com``, keys from demo.binance.com →
  API Management). ccxt still switches to the old futures sandbox (``set_sandbox_mode``, testnet.binancefuture.com),
  but it refuses every private request there, calling it deprecated, unless ``options.disableFuturesSandboxWarning``
  is set. So ``CcxtUsdm`` calls ``enable_demo_trading(True)`` instead (plan D, Task 3 amendment) and refuses to start
  (``MainnetLocked``) unless every API host it would use is a Binance ``demo-`` host. ccxt is built with
  ``defaultType: "future"`` (singular: USD-M) and must be ≥ 4.5.85 (our client id on stops, as ``clientAlgoId``);
  the ``exec`` extra pins 4.5.92, the version these tests ran against.
- Stops (``STOP_MARKET``, ``reduceOnly``, ``workingType: MARK_PRICE``) go through Binance's Algo Order API, which
  Binance requires for conditional orders (error -4120 otherwise); ccxt routes them there and keys them by
  ``clientAlgoId``. ``order`` and ``cancel`` look a stop up there by its client id's leg (``-sl`` / ``-be``), so
  ``place_stop_market`` only takes stop-leg ids and the other ``place_*`` never do (``ValueError``). A triggered stop
  reports the fill of the market order it became (``actualOrderId``). A stop refused because its price is already
  crossed (Binance -2021 "Order would immediately trigger.") is ``StopWouldTrigger``: told by ccxt's exception class
  (``OrderImmediatelyFillable``) or the ``"code":-2021`` of Binance's JSON answer, never by a substring of the text,
  which also holds the client id (``u2a-2021…`` for 1 hash in 65 536).
- An id Binance does not know: ``GET /fapi/v1/order`` (``origClientOrderId``) and ``GET /fapi/v1/algoOrder``
  (``clientAlgoId``) both answer HTTP 400 ``{"code":-2013,"msg":"Order does not exist."}`` (ccxt ``OrderNotFound``,
  so ``order`` is ``None``), and ``GET /fapi/v1/openAlgoOrders`` answers ``[]`` (checked on demo-fapi, 2026-11-12).
- Only the entry (``-e``) goes out without ``reduceOnly``: ``place_limit`` requires ``reduce_only=False`` for the entry
  leg and ``True`` for every other leg, and the entry leg never takes a stop or a market reduce (``ValueError``). In
  one-way mode a plain TP / close bigger than the position would flip it; a reduce-only one cannot.
- ``prepare`` is idempotent (every trade and every restart calls it): it loads the markets first (ccxt's
  ``fetch_position_mode`` needs them and does not load them), and Binance's -4046 "No need to change margin type."
  (ccxt ``MarginModeAlreadySet``, the symbol is already isolated) is not an error; any other refusal is. Hedge mode
  (or a position mode it cannot read) is ``HedgeMode``, the one ``ExchangeError`` of ``prepare`` that holds for the
  whole account: the runner refuses to start on it, and on no other ``prepare`` failure.
- ``place_*`` is idempotent per client id (see ``Exchange``): a failed request is followed by a lookup, and the
  entry is also looked up before it is sent. A failure that leaves the order's fate open and that the lookup does
  not resolve is ``OutcomeUnknown``: Binance may still have it queued while its lookups answer -2013. That is a
  timeout, a dropped connection, a 5XX (HTML or JSON), a body ccxt cannot decode, Binance -1000 / -1001 / -1006 /
  -1007 or "execution status unknown", and also the rate limits -1003 / -1015 without an HTTP 429 (ccxt 4.5.92 raises
  them as ``RateLimitExceeded``, a ``NetworkError``: the safe side). Only a refusal that carries a Binance error code
  (``"code":-NNNN``), an HTTP 429 / 418 (ccxt ``DDoSProtection``) or a bad timestamp (-1021, ``InvalidNonce``) is a
  plain ``ExchangeError``: nothing placed.
- ``cancel`` is idempotent: when Binance refuses it (unknown, filled or already cancelled), the order is looked up and
  only a still-open order is an error. ``order`` maps ccxt's ``expired`` / ``rejected`` to ``"canceled"``.
- ``balance_usdt`` is the futures USDT *wallet* balance (``walletBalance``, no unrealized PnL). ``position`` is the
  one-way net position from ``positionRisk``: ``(signed qty, entry price)``, two legs (hedge mode) are an error.
- Client order ids: ``client_id(event_id, leg)`` = ``u2a-{sha1(event_id)[:16]}-{leg}``, leg one of ``LEGS``.
- Every exchange failure surfaces as ``ExchangeError`` with the API key and secret redacted, a URL's query cut to
  ``?<query>``, and the original exception chain dropped. ccxt quotes the request URL in a network error (timeout,
  connection reset, HTTP 5XX), and a signed GET's query holds a new timestamp and signature each time: uncut, each
  repeat of one failure would be a new text, and the runner's ``notify.OncePer`` would send it again every poll.
  ccxt logs each request (with the ``X-MBX-APIKEY`` header) at DEBUG; the adapter hands it a logger that stops at
  INFO. Malformed arguments raise ``ValueError`` before any request.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Protocol, runtime_checkable
from urllib.parse import urlparse

from u2algo.exec.sizing import MarketRules

MAINNET_ENV = "U2ALGO_ALLOW_MAINNET"
MAINNET_ENV_VALUE = "I_ACCEPT_REAL_MONEY_RISK"
MAINNET_APPROVAL = Path("deploy") / "mainnet-approved.json"
APPROVAL_KEYS = ("recipe_hash", "approved_by", "approved_at")
KEY_ENV = "BINANCE_TESTNET_API_KEY"
SECRET_ENV = "BINANCE_TESTNET_API_SECRET"
LEVERAGE = 5
CID_PREFIX = "u2a-"
LEGS = ("e", "sl", "t1", "t2", "be", "mh")
ENTRY_LEG = "e"                                             # the one leg that may open a position
STOP_LEGS = frozenset({"sl", "be"})
SIDES = frozenset({"buy", "sell"})
_CID_RE = re.compile(r"^[.A-Z:/a-z0-9_-]{1,36}$")         # Binance newClientOrderId / clientAlgoId
_SYMBOL_RE = re.compile(r"^([A-Z0-9]+)USDT$")
_URL_QUERY_RE = re.compile(r"(https?://[^\s?]+)\?\S*")      # ccxt quotes the request URL in its network errors
_STOP_CROSSED_RE = re.compile(r'"code"\s*:\s*-2021\b')  # Binance's answer: {"code":-2021,"msg":"Order would ..."}
_OUTCOME_UNKNOWN_RE = re.compile(                          # Binance: the order may or may not have been placed
    r'"code"\s*:\s*-100[67]\b|execution status unknown|unknown error, please check your request', re.I)
_BINANCE_CODE_RE = re.compile(r'"code"\s*:\s*-\d+')       # Binance refused it: {"code":-2019,"msg":...}
_STATUS = {"open": "open", "closed": "closed", "canceled": "canceled", "expired": "canceled", "rejected": "canceled"}
_HTTP_LOG = logging.getLogger("u2algo.exec.ccxt")           # ccxt's request/response debug log carries the API key
_HTTP_LOG.setLevel(logging.INFO)


class MainnetLocked(RuntimeError):
    """Mainnet (real money) is not unlocked, or the testnet adapter would reach a non-testnet host."""


class MissingCredentials(RuntimeError):
    """The testnet API key or secret is not in the environment."""


class ExchangeError(RuntimeError):
    """The exchange refused or failed a request (message redacted)."""


class OutcomeUnknown(ExchangeError):
    """``place_*``: the request failed in a way that says nothing about the order (a timeout, a dropped connection, a
    5XX, Binance "execution status unknown"), and the lookup that followed did not find it: it may still be queued."""


class StopWouldTrigger(ExchangeError):
    """``place_stop_market``: Binance refused the stop because the mark price has already crossed it (-2021)."""


class HedgeMode(ExchangeError):
    """``prepare``: the account is in hedge mode, or its position mode is unknown. Account-wide: the runner refuses to
    start on it, while any other ``prepare`` failure is one symbol's."""


@runtime_checkable
class Exchange(Protocol):
    """What the executor trades through: ``CcxtUsdm`` (testnet) or ``FakeExchange`` (tests).

    A client id names one order for good; never reuse it for another. Binance refuses a used id only while that order
    is open, so sending a filled entry's id again opens a second position. Hence ``place_*``:

    - looks the id up when its request fails, because a timeout (or Binance -1007 / HTTP 5XX, "execution status
      unknown") says nothing about the order. If the order is there (open, done, or with a fill) and has the same
      side, type, qty and price, its id is returned and nothing is raised. Otherwise the error is raised: the order
      was not found (as far as the exchange says right then), or the lookup failed too, or the id names another
      order (Binance -4116);
    - looks the entry up before it is sent, because the entry is the one order that can open a position. If an order
      with that id exists, in any status, nothing is sent and its id is returned. Other terms are an
      ``ExchangeError``. A lookup that fails sends nothing;
    - sends a reduce-only order without a lookup first, because a duplicate cannot open a position. Sending its id
      again while it is open returns that order; once it is done, a new order is placed.

    So, after a failed ``place_*``, the caller retries on a later wake (an order can take a moment to show up). For a
    reduce-only leg it calls ``order(client_id)`` first and places only if that is ``None`` (Binance answers an
    unknown id, stops included, with -2013: ``None``). A stop the price already crossed raises ``StopWouldTrigger``.
    A failure whose outcome is unknown raises ``OutcomeUnknown``: the order may still show up, so the caller sends an
    entry again only after a plain ``ExchangeError`` (a definite refusal).
    """

    def balance_usdt(self) -> float: ...
    def rules(self, symbol: str) -> MarketRules: ...
    def prepare(self, symbol: str) -> None: ...
    def place_limit(self, symbol: str, side: str, qty: float, price: float, client_id: str,
                    reduce_only: bool = False) -> str: ...
    def place_stop_market(self, symbol: str, side: str, stop_price: float, qty: float, client_id: str) -> str: ...
    def place_market_reduce(self, symbol: str, side: str, qty: float, client_id: str) -> str: ...
    def cancel(self, symbol: str, client_id: str) -> None: ...
    def order(self, symbol: str, client_id: str) -> dict | None: ...
    def open_orders(self, symbol: str) -> list[dict]: ...
    def position(self, symbol: str) -> tuple[float, float]: ...


def client_id(event_id: str, leg: str) -> str:
    if leg not in LEGS:
        raise ValueError(f"client_id leg: one of {LEGS}, got {leg!r}")
    return f"{CID_PREFIX}{hashlib.sha1(event_id.encode()).hexdigest()[:16]}-{leg}"


def is_stop_id(cid: str) -> bool:
    return cid.rsplit("-", 1)[-1] in STOP_LEGS


def to_ccxt_symbol(symbol: str) -> str:
    m = _SYMBOL_RE.match(symbol)
    if not m:
        raise ValueError(f"symbol: a USDT-margined pair like BTCUSDT, got {symbol!r}")
    return f"{m.group(1)}/USDT:USDT"


def check_order(side: str, qty: float, cid: str, price: float | None = None, *, reduce_only: bool,
                stop: bool = False) -> None:
    """``ValueError`` on arguments no exchange should see; ``stop`` says whether ``cid`` must be a stop leg, and only
    the entry leg (``-e``) is sent without ``reduceOnly`` (every other leg must be reduce-only)."""
    if side not in SIDES:
        raise ValueError(f"side: 'buy' or 'sell', got {side!r}")
    for name, v in (("qty", qty), ("price", price)):
        if v is not None and not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError(f"{name}: a finite number > 0, got {v!r}")
    if not isinstance(cid, str) or not _CID_RE.match(cid):
        raise ValueError(f"client_id: 1-36 of [.A-Z:/a-z0-9_-], got {cid!r}")
    if is_stop_id(cid) != stop:
        raise ValueError(f"client_id {cid!r}: {'stops need' if stop else 'only stops take'} a -sl / -be leg")
    if (cid.rsplit("-", 1)[-1] == ENTRY_LEG) == reduce_only:
        raise ValueError(f"client_id {cid!r}: " + ("the entry (-e) leg cannot be reduce-only" if reduce_only else
                                                    "only the entry (-e) leg may go without reduce-only"))


def term_diff(have: dict, want: dict) -> dict:
    """The terms in ``want`` that the order found under a client id (``have``) does not share: ``{key: (have, want)}``,
    empty when it is the order ``place_*`` was asked for again."""
    return {k: (have.get(k), v) for k, v in want.items() if have.get(k) != v}


def _brief(o: dict) -> dict:
    """An open ccxt order as ``{client_id, side, type, qty, price}``; Binance's own type name, a stop's trigger."""
    info = o.get("info") or {}
    return {"client_id": o.get("clientOrderId"), "side": o.get("side"),
            "type": str(info.get("type") or info.get("orderType") or o.get("type") or "").upper(),
            "qty": float(o.get("amount") or 0.0), "price": float(o.get("triggerPrice") or o.get("price") or 0.0)}


def _mainnet_lock_reason() -> str | None:
    if os.environ.get(MAINNET_ENV) != MAINNET_ENV_VALUE:
        return f"{MAINNET_ENV} is not set to the acceptance value"
    try:
        approval = json.loads(MAINNET_APPROVAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"{MAINNET_APPROVAL} is missing or not JSON"
    if not isinstance(approval, dict) or not all(isinstance(approval.get(k), str) and approval[k]
                                                 for k in APPROVAL_KEYS):
        return f"{MAINNET_APPROVAL} needs non-empty {', '.join(APPROVAL_KEYS)}"
    return None


def connect(mode: str) -> Exchange:
    if mode == "testnet":
        return CcxtUsdm(os.environ.get(KEY_ENV, ""), os.environ.get(SECRET_ENV, ""))
    if mode == "mainnet":
        reason = _mainnet_lock_reason()
        if reason:
            raise MainnetLocked(f"mainnet is locked: {reason}")
        raise NotImplementedError("mainnet execution is Phase 3; Plan D has no mainnet adapter")
    raise ValueError(f"mode: 'testnet' or 'mainnet', got {mode!r}")


class CcxtUsdm:
    """``Exchange`` on the Binance USD-M testnet through ccxt (``pip install .[exec]``)."""

    def __init__(self, api_key: str, api_secret: str):
        if not api_key or not api_secret:
            raise MissingCredentials(f"set {KEY_ENV} and {SECRET_ENV} (Binance USD-M testnet keys)")
        self._secrets = (api_key, api_secret)
        try:
            import ccxt
        except ImportError as e:
            raise ImportError("the testnet adapter needs ccxt: pip install .[exec]") from e
        self._ccxt = ccxt
        with self._guard("connect"):
            x = ccxt.binanceusdm({"apiKey": api_key, "secret": api_secret, "enableRateLimit": True,
                                  "logger": _HTTP_LOG, "options": {"defaultType": "future"}})
            x.enable_demo_trading(True)
            hosts = {urlparse(u).hostname for u in x.urls["api"].values() if isinstance(u, str)}
        bad = sorted(h or "?" for h in hosts if not (h and h.startswith("demo-") and h.endswith(".binance.com")))
        if bad:
            raise MainnetLocked(f"testnet adapter would reach {', '.join(bad)}, not a Binance demo (testnet) host")
        self._x = x

    def __repr__(self) -> str:
        return "CcxtUsdm(testnet)"

    def _redact(self, text: str) -> str:
        for s in self._secrets:
            text = text.replace(s, "<redacted>")
        return _URL_QUERY_RE.sub(r"\1?<query>", text)      # a signed GET's query: a new timestamp, signature each time

    @contextmanager
    def _guard(self, what: str) -> Iterator[None]:
        try:
            yield
        except Exception as e:  # noqa: BLE001 — every failure leaves as a redacted ExchangeError
            raise ExchangeError(self._redact(f"{what}: {type(e).__name__}: {e}")) from None

    def balance_usdt(self) -> float:
        with self._guard("balance"):
            assets = self._x.fapiPrivateV3GetAccount().get("assets") or []
            usdt = [float(a["walletBalance"]) for a in assets if a.get("asset") == "USDT"]
        if not usdt:
            raise ExchangeError("balance: no USDT asset in the futures account")
        return usdt[0]

    def rules(self, symbol: str) -> MarketRules:
        sym = to_ccxt_symbol(symbol)
        with self._guard(f"rules {symbol}"):
            self._x.load_markets()
            f = {x["filterType"]: x for x in self._x.market(sym)["info"]["filters"]}
            return MarketRules(tick=float(f["PRICE_FILTER"]["tickSize"]), step=float(f["LOT_SIZE"]["stepSize"]),
                               min_qty=float(f["LOT_SIZE"]["minQty"]),
                               min_notional=float(f["MIN_NOTIONAL"]["notional"]))

    def prepare(self, symbol: str) -> None:
        sym = to_ccxt_symbol(symbol)
        with self._guard(f"prepare {symbol}"):
            self._x.load_markets()                  # ccxt's fetch_position_mode(symbol) needs them, never loads them
            hedged = self._x.fetch_position_mode(sym).get("hedged")
        if hedged is not False:
            raise HedgeMode(f"prepare {symbol}: the account is in hedge mode (or unknown); switch to one-way mode")
        with self._guard(f"prepare {symbol}"):
            try:
                self._x.set_margin_mode("isolated", sym)
            except self._ccxt.MarginModeAlreadySet:  # Binance -4046 "No need to change margin type.": already isolated
                pass
            self._x.set_leverage(LEVERAGE, sym)

    def _lookup(self, sym: str, cid: str) -> dict | None:
        """The ccxt order ``cid`` names (a stop on the algo API), ``None`` when Binance does not know it."""
        try:
            return self._x.fetch_order(None, sym, self._params(cid))
        except self._ccxt.OrderNotFound:
            return None

    def _terms(self, sym: str, type_: str, side: str, qty: float, price: float | None) -> dict:
        """An order's terms as ccxt sends them (rounded to the market), to compare with ``_brief`` of a found one."""
        t = {"side": side, "type": type_.upper(), "qty": float(self._x.amount_to_precision(sym, qty))}
        if price is not None:
            t["price"] = float(self._x.price_to_precision(sym, price))
        return t

    def _outcome_unknown(self, e: Exception) -> bool:
        """Whether a failed request may still have placed the order. Definite: a ccxt ``ExchangeError`` whose text
        carries a Binance error code (``"code":-NNNN``: Binance refused it), an HTTP 429 / 418 (``DDoSProtection``:
        throttled or banned) or a bad timestamp (``InvalidNonce``), unless the answer says the execution status is
        unknown. Anything else is unknown: a timeout, a dropped connection, a 5XX (an HTML one too: ccxt makes it a
        plain ``ExchangeError`` with no code), a body ccxt cannot decode, -1000 / -1001 / -1006 / -1007, and the rate
        limits -1003 (without a 429) / -1015, which ccxt 4.5.92 raises as ``RateLimitExceeded``, a ``NetworkError``."""
        c, text = self._ccxt, str(e)
        if _OUTCOME_UNKNOWN_RE.search(text) is not None:
            return True
        if isinstance(e, (c.DDoSProtection, c.InvalidNonce)):
            return False
        return not (isinstance(e, c.ExchangeError) and _BINANCE_CODE_RE.search(text) is not None)

    def _create(self, symbol: str, type_: str, side: str, qty: float, price: float | None, params: dict) -> str:
        """Idempotent per client id, as ``Exchange`` describes; ``price`` is the trigger price for a stop."""
        sym = to_ccxt_symbol(symbol)
        cid = params["clientOrderId"]
        if not params.get("reduceOnly"):        # the entry: Binance would take a done entry's id again (2nd position)
            with self._guard(f"place {cid}"):
                prev = self._lookup(sym, cid)
                diff = prev is not None and term_diff(_brief(prev), self._terms(sym, type_, side, qty, price))
            if diff:
                raise ExchangeError(f"place {cid}: the id already names another order, (have, want): {diff}")
            if prev is not None:
                return str(prev.get("id") or "")
        try:
            return str(self._x.create_order(sym, type_, side, qty, price, params).get("id") or "")
        except Exception as e:  # noqa: BLE001 — redacted below; the order may exist all the same (a timeout)
            crossed = type_ == "STOP_MARKET" and (isinstance(e, self._ccxt.OrderImmediatelyFillable)
                                                  or _STOP_CROSSED_RE.search(str(e)) is not None)
            kind = StopWouldTrigger if crossed else OutcomeUnknown if self._outcome_unknown(e) else ExchangeError
            failure = kind(self._redact(f"place {cid}: {type(e).__name__}: {e}"))
        try:
            o = self._lookup(sym, cid)
            landed = (o is not None and (_STATUS.get(o.get("status")) in ("open", "closed")
                                         or float(o.get("filled") or 0.0) > 0)
                      and not term_diff(_brief(o), self._terms(sym, type_, side, qty, price)))
        except Exception:  # noqa: BLE001 — the lookup failed too: the placement error stands
            landed = False
        if not landed:
            raise failure from None
        return str(o.get("id") or "")

    def place_limit(self, symbol: str, side: str, qty: float, price: float, client_id: str,
                    reduce_only: bool = False) -> str:
        check_order(side, qty, client_id, price, reduce_only=reduce_only)
        params = {"clientOrderId": client_id, "timeInForce": "GTC"}
        if reduce_only:
            params["reduceOnly"] = True
        return self._create(symbol, "limit", side, qty, price, params)

    def place_stop_market(self, symbol: str, side: str, stop_price: float, qty: float, client_id: str) -> str:
        check_order(side, qty, client_id, stop_price, reduce_only=True, stop=True)
        params = {"triggerPrice": stop_price, "reduceOnly": True, "workingType": "MARK_PRICE",
                  "clientOrderId": client_id}
        return self._create(symbol, "STOP_MARKET", side, qty, None, params)

    def place_market_reduce(self, symbol: str, side: str, qty: float, client_id: str) -> str:
        check_order(side, qty, client_id, reduce_only=True)
        return self._create(symbol, "market", side, qty, None, {"reduceOnly": True, "clientOrderId": client_id})

    @staticmethod
    def _params(cid: str) -> dict:
        return {"clientOrderId": cid, "trigger": True} if is_stop_id(cid) else {"clientOrderId": cid}

    def cancel(self, symbol: str, client_id: str) -> None:
        sym = to_ccxt_symbol(symbol)
        try:
            self._x.cancel_order(None, sym, self._params(client_id))
        except Exception as e:  # noqa: BLE001 — refused: fine unless the order is still open
            state = self.order(symbol, client_id)
            if state is None or state["status"] != "open":
                return
            raise ExchangeError(self._redact(f"cancel {client_id}: {type(e).__name__}: {e}")) from None

    def order(self, symbol: str, client_id: str) -> dict | None:
        sym = to_ccxt_symbol(symbol)
        with self._guard(f"order {client_id}"):
            o = self._lookup(sym, client_id)
            if o is None:
                return None
            actual = (o.get("info") or {}).get("actualOrderId")
            if is_stop_id(client_id) and o.get("status") == "closed" and actual:
                o = self._x.fetch_order(str(actual), sym)
            status = _STATUS.get(o.get("status"))
            if status is None:
                raise ExchangeError(f"unknown order status {o.get('status')!r}")
            return {"status": status, "filled": float(o.get("filled") or 0.0), "avg": float(o.get("average") or 0.0)}

    def open_orders(self, symbol: str) -> list[dict]:
        sym = to_ccxt_symbol(symbol)
        with self._guard(f"open orders {symbol}"):
            raw = self._x.fetch_open_orders(sym) + self._x.fetch_open_orders(sym, None, None, {"trigger": True})
            return [_brief(o) for o in raw]

    def position(self, symbol: str) -> tuple[float, float]:
        to_ccxt_symbol(symbol)                                  # validates the form; positionRisk takes the raw id
        with self._guard(f"position {symbol}"):
            rows = self._x.fapiPrivateV3GetPositionRisk({"symbol": symbol})
            legs = [(float(r["positionAmt"]), float(r["entryPrice"])) for r in rows
                    if r.get("symbol") == symbol and float(r.get("positionAmt") or 0.0) != 0.0]
        if len(legs) > 1:
            raise ExchangeError(f"position {symbol}: {len(legs)} legs, the account is in hedge mode")
        return legs[0] if legs else (0.0, 0.0)
