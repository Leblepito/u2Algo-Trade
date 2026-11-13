# u2Algo Trade — Plan D: Binance USD-M testnet execution (Phase 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the paper runner's events into real Binance USD-M **testnet** orders (limit entry, reduce-only stop and take-profits, break-even after TP1, max-hold exit) with hard risk limits, while the exchange stays the source of truth for fills; mainnet stays locked.

**Architecture:** The engine already logs ARMED / FILLED / TP1 / CLOSED; Task 1 adds CANCELLED so a resting limit can be pulled when the recipe drops it. An `Executor` consumes runner events and, on every wake, reconciles its own sqlite state with the exchange through an `Exchange` protocol (`CcxtUsdm` for testnet, `FakeExchange` for tests). Pure sizing/rounding functions sit apart from I/O.

**Tech Stack:** Python 3.12, ccxt 4.5.92 pinned (≥ 4.5.85 needed; `ccxt.binanceusdm`, Binance Demo Trading; Task 3 amendment, review round 2), sqlite3, pytest. Spec: `docs/superpowers/specs/2026-11-12-vps-binance-deploy-design.md` (Phase 2, Phase 3 lock).

## Global Constraints

- Testnet only. `ExchangeMode` ∈ {"testnet", "mainnet"}; "mainnet" raises `MainnetLocked` unless env `U2ALGO_ALLOW_MAINNET == "I_ACCEPT_REAL_MONEY_RISK"` **and** `deploy/mainnet-approved.json` exists with keys `recipe_hash`, `approved_by`, `approved_at`; Plan D never creates that file.
- Keys only from env: `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` (never logged; error messages redact them).
- Exchange: `ccxt.binanceusdm({"options": {"defaultType": "future"}})`, `enable_demo_trading(True)` for testnet (Binance Demo Trading, `demo-fapi.binance.com`; Task 3 amendment); isolated margin; one-way position mode (refuse to start if hedge mode is on); leverage 5 per symbol.
- Risk: 0.5 % of USDT wallet balance per trade (`risk_usdt = balance * 0.005`), qty = risk_usdt / |entry − sl| rounded DOWN to the step size; skip (log `SIZE_TOO_SMALL`) below min qty / min notional; max 2 concurrent (filled positions + resting entries); one per symbol; daily realized PnL ≤ −2 % of the UTC-day starting balance → kill-switch: no new entries until next UTC day, existing positions keep their protection, Telegram alert.
- Orders: entry LIMIT GTC at the recipe limit; after the fill: STOP_MARKET `reduceOnly` at sl (`workingType: MARK_PRICE`), TP1 LIMIT `reduceOnly` for `round_down(qty * tp1_close_pct/100)` at tp1, TP2 LIMIT `reduceOnly` for the rest at tp2 (single-target trades: one TP for the full qty). After TP1 fills and `move_sl_to_be`: cancel the stop, place a new STOP_MARKET reduceOnly at the entry price. Max hold (recipe `lifecycle.max_hold_h`) → cancel children, MARKET reduceOnly close.
- Client order ids: `u2a-{sha1(event id)[:16]}-{e|sl|t1|t2|be|mh}` (≤ 36 chars); every order the executor creates carries this prefix; an open `u2a-` order with no tracked state is an orphan and is cancelled on every wake.
- Stops never rely on the engine: protection is placed as soon as the exchange reports the entry fill (partial fills protect the filled qty).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

### Task 1: CANCELLED events from the engine

**Files:** Modify `u2algo/engine/core.py`, `u2algo/runner/paper.py`; Test `tests/test_engine_cancel_events.py`.

**Interfaces:** `SymbolResult.events` gains `{"kind": "CANCELLED", "t": <open ms of the bar on whose close it is known>, "dir": d, "limit": float, "reason": "EXPIRED"|"MISSED"|"BIAS_FLIP"|"OFF_SESSION"|<any other key that removes a resting candidate>, "src": str, "armed_t": <t of its ARMED>}` for every resting candidate that leaves the book without filling. The paper runner stores and notifies it like the other kinds (event id `symbol:CANCELLED:t:dir:armed_t:limit`, `u2algo.runner.state.id_of`; the other kinds keep `symbol:kind:t:dir`).

> **Amendment (Task 1 review, 2026-11-12):** the original id `symbol:CANCELLED:t:dir` was not unique. Several limits of one direction can leave the book on the same bar, and `Store.record` (INSERT OR IGNORE) then kept only the first one. The others were neither notified nor returned by `paper.step`. On the fixtures this lost 11 CANCELLED events, for example `e2-i7-s2-levels-1` 5m XRPUSDT (limits 1.371 and 1.3655 on one bar). `limit` alone does not separate them (8 of the 11 share it: the same limit armed on two bars), and `armed_t` alone does not separate two limits armed on one bar. So the id carries both. `armed_t` also names the exact ARMED: `event_id(symbol, "ARMED", armed_t, dir)`.

- [ ] Test: on the fixture data (`tests/data`, recipe `sweep_1h`, 15m), every ARMED event is followed by exactly one FILLED or one CANCELLED with the same `limit`/`dir`; the CANCELLED count per reason equals the funnel counts (`EXPIRED`, `MISSED`, `BIAS_FLIP`) of the same run; characterization tests stay green (events are logging only).
- [ ] Implement, run `pytest -q tests/test_engine_cancel_events.py tests/test_engine_characterization.py tests/test_runner.py`, commit `feat: engine CANCELLED events for resting limits`.

### Task 2: Sizing and exchange-filter rounding (pure)

**Files:** Create `u2algo/exec/__init__.py`, `u2algo/exec/sizing.py`; Test `tests/test_exec_sizing.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class MarketRules: tick: float; step: float; min_qty: float; min_notional: float
def round_price(px: float, tick: float) -> float          # nearest tick
def round_qty_down(q: float, step: float) -> float
def size(balance: float, entry: float, sl: float, rules: MarketRules, risk_frac: float = 0.005) -> float  # 0.0 = skip
def split_tp(qty: float, tp1_close_pct: float, rules: MarketRules, single_target: bool) -> tuple[float, float]
```
- [ ] Tests: `size(10_000, 100, 99, MarketRules(0.01, 0.001, 0.001, 5))` = 50.0; below min notional → 0.0; rounding down never exceeds the risk budget (property over 200 random cases with a fixed seed); `split_tp(1.0, 50, step 0.001, False)` = (0.5, 0.5); odd step remainder goes to TP2; single target → (qty, 0.0); prices round to tick. Implement, commit `feat: execution sizing and rounding`.

### Task 3: Exchange protocol, ccxt adapter, fake

**Files:** Create `u2algo/exec/exchange.py`, `u2algo/exec/fake.py`; Modify `pyproject.toml` (extra `exec = ["ccxt>=4.5.85"]`); Test `tests/test_exec_exchange.py`.

**Interfaces:**
```python
class MainnetLocked(RuntimeError): ...
class Exchange(Protocol):
    def balance_usdt(self) -> float
    def rules(self, symbol: str) -> MarketRules
    def prepare(self, symbol: str) -> None            # isolated margin + leverage 5; raises if hedge mode
    def place_limit(self, symbol, side, qty, price, client_id, reduce_only=False) -> str
    def place_stop_market(self, symbol, side, stop_price, qty, client_id) -> str       # reduceOnly, MARK_PRICE
    def place_market_reduce(self, symbol, side, qty, client_id) -> str
    def cancel(self, symbol, client_id) -> None       # idempotent: unknown / filled ids are not an error
    def order(self, symbol, client_id) -> dict | None # {"status": "open"|"closed"|"canceled", "filled": float, "avg": float}
    def open_orders(self, symbol) -> list[dict]       # each {"client_id", "side", "type", "qty", "price"}
    def position(self, symbol) -> tuple[float, float] # (signed qty, entry price); (0.0, 0.0) when flat
def connect(mode: str) -> Exchange                    # "testnet" -> CcxtUsdm(demo trading); "mainnet" -> MainnetLocked unless unlocked
```
`symbol` uses the repo form `BTCUSDT`; the adapter maps to ccxt `BTC/USDT:USDT`. `FakeExchange` keeps orders in memory and has `fill(client_id, qty, price)` / `set_mark(symbol, price)` helpers that trigger stops and limits, for executor tests.

> **Amendment (Task 3 review, 2026-11-12):**
>
> 1. **Testnet host and keys: Binance Demo Trading, not the ccxt sandbox.** ccxt 4.5.92 offers two test environments for USD-M:
>    - (a) `set_sandbox_mode(True)` → `testnet.binancefuture.com`, keys from testnet.binancefuture.com. ccxt accepts the switch, but `sign()` refuses every private request there (`NotSupported`: "testnet/sandbox mode is not supported for futures anymore … consider using the demo trading instead", ccxt announcement 92) unless `options.disableFuturesSandboxWarning = True` silences the check.
>    - (b) `enable_demo_trading(True)` → `demo-fapi.binance.com`, keys from demo.binance.com (Demo Trading → API Management). Binance's USD-M docs give this host as the testnet base URL.
>
>    **Chosen: (b).** It is the environment that Binance and ccxt maintain. (a) would mean switching off a deprecation guard and depending on a host that can go away. The adapter refuses to start unless every API host is a `demo-*.binance.com` host. Consequences:
>    - **Key source.** The spec (Phase 2) and Task 5 (`docs/deploy-vps.md`) now say demo.binance.com. The env var names do not change. Keys created at testnet.binancefuture.com are expected to fail authentication on demo-fapi. That fails closed (the first private call raises `ExchangeError`, nothing is traded), but it blocks Phase 2 until demo keys are in place.
>    - **Switching to (a).** If the operator prefers (a), the change stays inside `CcxtUsdm.__init__`: call `set_sandbox_mode(True)`, set the option, and make the host check expect `testnet.binancefuture.com`. Decide before the Task 5 deploy.
>    - **Wording fix.** Commit ce94f26 and the module docstring said "ccxt ≥ 4.5.7 refuses `set_sandbox_mode` for futures". That was imprecise: ccxt refuses the requests, not the switch. The docstring is corrected, and `test_real_ccxt_futures_sandbox_is_refused_per_request` pins the behaviour.
> 2. **ccxt floor `>=4.5.85` (was `>=4.3`).** Binance requires its Algo Order API for STOP_MARKET (-4120 otherwise). ccxt sends our client id there as `clientAlgoId` only from 4.5.85, and `enable_demo_trading` does not exist before 4.5.7. With an older ccxt, stops would be rejected, or could not be found by our id. `test_exec_extra_needs_ccxt_with_client_ids_on_algo_orders` pins the floor.
> 3. **`place_*` is idempotent per client id.** Binance enforces `newClientOrderId` uniqueness only among open orders. Suppose an entry's request times out, but the order landed and fills. A retry under the same deterministic id would then be accepted and open a second position, at 2× the 0.5 % risk budget. The contract is written in the `Exchange` docstring, and the adapter and the fake both follow it:
>    - **A failed request is followed by a lookup.** Binance -1007 and HTTP 5XX mean "execution status unknown". If the order landed (live or with a fill, with the same side, type, qty and price), its id is returned instead of an error.
>    - **The entry is looked up before it is sent.** It is the only order that can open a position. An entry id that exists, in any status, is never sent again. An existing order with other terms is an error. If the lookup fails, nothing is sent.
>    - **Reduce-only legs are sent without a lookup first.** A duplicate cannot open a position. A lookup first would also make every stop depend on how the algo API reports an unknown id, which is not yet verified *(verified 2026-11-12, see the review-fixes amendment under Task 4: -2013, so `order` is `None`)*. A live order sent again returns itself (-4116, then the lookup). An order that is done can be placed again, so the executor calls `order(cid)` before it retries a reduce-only leg, on a later wake.
>    - **A client id names one order and is never reused.** Task 4 test (k) must cover a placement that raised but landed.
- [ ] Tests (no network): `connect("mainnet")` raises `MainnetLocked` without the env + file and also with only one of them; the ccxt adapter is constructed with `defaultType: "future"` and demo trading on, sandbox off (monkeypatched ccxt module); id/symbol mapping; secrets never appear in `repr()` or raised messages; FakeExchange semantics (reduceOnly cannot open, cancel idempotent, stop triggers at mark). One `@pytest.mark.slow` test talks to the real testnet when `BINANCE_TESTNET_API_KEY` is set: balance > 0, `rules("BTCUSDT")` sane, place a LIMIT 30 % below the mark and cancel it.
- [ ] Implement, commit `feat: exchange protocol, ccxt USD-M adapter (testnet), fake exchange`.

### Task 4: Executor (state machine + risk limits + orphan sweep)

**Files:** Create `u2algo/exec/executor.py`, `u2algo/exec/store.py`; Test `tests/test_exec_executor.py`.

**Interfaces:** `Executor(exchange: Exchange, store: ExecStore, recipe: Recipe, notifier, now_ms: Callable[[], int])`; `Executor.on_events(events: list[dict]) -> None` (ARMED → maybe place entry; CANCELLED → cancel the still-unfilled entry of exactly its ARMED, the trade of `event_id(symbol, "ARMED", armed_t, dir)` with the same `limit`, never by symbol/dir alone); `Executor.reconcile() -> list[str]` (per tracked trade: entry fill → protection; TP1 fill → BE stop; flat position → cancel children, close record with realized PnL; max hold → market close; orphan sweep; kill-switch check) returns human-readable actions for logging/notification. `ExecStore` sqlite `state/exec.sqlite`: table `trades(id PK, symbol, dir, status, entry_cid, qty, entry, sl, tp1, tp2, filled_qty, opened_at, closed_at, pnl_usdt)` and `days(utc_day PK, start_balance, realized)`.
- [ ] Tests with `FakeExchange` (each a scenario): (a) ARMED → entry placed with the sized qty; (b) fill → SL + TP1 + TP2 placed reduceOnly with the right qtys; (c) TP1 fill → stop replaced at entry; (d) SL hit → children cancelled, trade closed, pnl < 0; (e) CANCELLED before fill → entry cancelled; a CANCELLED of another ARMED (other `armed_t` or `limit`) of the same symbol/dir leaves it resting; (f) partial fill then CANCELLED → protection for the filled qty only; (g) 2 concurrent limit → third ARMED skipped (`MAX_CONCURRENT`); (h) same symbol busy → skipped; (i) daily −2 % → new ARMED skipped (`KILL_SWITCH`), existing protection kept, one Telegram alert; next UTC day resumes; (j) orphan `u2a-` order cancelled; (k) restart (new Executor on the same store) is idempotent: nothing is placed twice, including a `place_*` that raised but landed (an entry retried after it filled is not sent again; a reduce-only leg is looked up with `order` before it is retried; Task 3 amendment); (l) max hold → market reduce close; (m) exchange error on placing the stop → retried next reconcile and alerted (never left unprotected silently).
- [ ] Implement, commit `feat: testnet executor with risk limits, BE after TP1, orphan sweep`.

> **Amendment (Plan D review fixes, 2026-11-12).** Each item has a test that failed before its fix (items 1 and 5 pin behaviour Task 4 already had).
>
> 1. **Stop generations (Task 3 review: one `-sl` id per trade clashes with protecting a growing fill).** Task 4 resolved this in the store, not in the leg suffix. The n-th replacement of a leg gets `client_id(f"{trade id}#{n}", leg)` (`ExecStore._add_order`), so every generation of a stop (`-sl` / `-be`), target or market close has its own id: `u2a-` + 16 hex + the leg, 23 chars at most. No id is ever reused. The `orders` table keeps every generation. The current one is the active row, and the orphan sweep and the lookups go by the active rows. When the fill grows, the bigger stop is placed first, and the older generation is cancelled only once the new one stands. A cancel that fails is retried by the sweep. Why not cancel first: a reduce-only duplicate cannot open or flip a position, while cancelling first leaves the position naked between the two requests.
>    - **Verified on demo-fapi (2026-11-12), which closes Task 3's open item:**
>      - an unknown `clientAlgoId` on `GET /fapi/v1/algoOrder` and an unknown `origClientOrderId` on `GET /fapi/v1/order` both answer HTTP 400 `{"code":-2013,"msg":"Order does not exist."}`. ccxt raises `OrderNotFound` for that, so `order()` returns `None`;
>      - `GET /fapi/v1/openAlgoOrders` answers `[]`.
>    - So "look up a reduce-only leg before retrying it" holds for stops too. The slow testnet test asserts it on ids it never placed.
> 2. **An entry lookup never lowers a fill.** Once a trade has a fill, its entry is never sent again. Binance never lowers a fill, so a lookup that comes back empty, or below the stored `filled_qty`, is a glitch:
>    - if `position()` confirms the trade's direction, the stored fill stands and the trade goes on protected;
>    - otherwise nothing is cancelled or booked, the mismatch is alerted, and the trade is retried on the next wake.
>
>    The booking (`_fills`) also never counts less than the stored fill. Before this, a single empty lookup set the trade `cancelled` and left the position, its stop and its targets untracked.
> 3. **-2021 by its code, never by a substring.** `place_stop_market` raises `StopWouldTrigger` (an `ExchangeError` subclass) only when one of these holds:
>    - ccxt raises `OrderImmediatelyFillable` (its mapping of USD-M -2021 / -4142);
>    - Binance's JSON answer carries `"code":-2021`.
>
>    The executor closes at market only on that type. The old substring test matched client ids whose hash starts with `2021` (1 in 65 536). It turned a plain timeout into a market close, and turned a failed lookup of a standing stop into that stop's deactivation, after which the sweep cancelled it.
> 4. **TP2 after TP1.** While a trade is in `tp1`:
>    - a TP2 the exchange does not have (looked up first) is still sent;
>    - TP1 is never sent again, and the targets are not rebuilt.
>
>    Every target that cannot be placed is alerted, not only logged.
> 5. **Expiry backstop (Task 1 carry-forward).** Kept as Task 4 built it: an entry still working `expiry_h` + 1 h after its ARMED's bar is cancelled on reconcile, so a lost CANCELLED cannot leave a stale limit.
>    - Why not one entry bar of slack: a candidate is armed after its bar's `advance_cands`, and the fill check comes before the expiry check. So the engine's limit can still fill on the bar that closes `expiry_h` + **two** entry bars after the ARMED's bar, and a one-bar slack would cut a live limit.
>    - 1 h covers two bars of every `ENTRY_TFS` (at most 30 min), and the executor does not need to know the TF.
>
>    Pinned by `test_an_entry_resting_past_the_expiry_is_cancelled` and `test_the_rest_of_a_partly_filled_entry_is_cancelled_at_the_expiry_backstop`.

> **Amendment (Plan D review fixes, round 2, 2026-11-13).** Each item has a test that failed before its fix.
>
> 1. **An entry is sent again only after a definite refusal.** A 503 "execution status unknown" or a timeout can leave the entry queued at Binance while lookups answer -2013. Binance refuses a client id only while its order is open, so a resend in the same wake could open a second position once the first one filled (2× the risk).
>    - `place_*` raises `OutcomeUnknown` (an `ExchangeError` subclass) when the failure leaves the order's fate open and the lookup that follows does not find it. That covers anything that is not a refusal with an error code (ccxt `ExchangeError`), an HTTP 429 / 418 (`DDoSProtection`) or a bad timestamp (`InvalidNonce`): timeouts, dropped connections, 5XX (`ExchangeNotAvailable`), -1000 / -1001 / -1006 (`OperationFailed`), -1007 (`RequestTimeout`), and any answer that says the execution status is unknown. *(Round 3 correction: a rate limit is not always definite. In ccxt 4.5.92 `RateLimitExceeded` is a `NetworkError`, not a `DDoSProtection`, so -1003 without a 429 and -1015 come out unknown, which is the safe side. Round 3 also requires the Binance code in a refusal's text, see below.)*
>    - The executor marks an order unsent again only on a definite refusal. An entry that was sent and not refused is never sent again, whatever its lookup says. It reads as working, so it keeps its symbol and its `MAX_CONCURRENT` slot. If it shows up, the normal path protects it. If it never does, the expiry backstop cancels it by id (idempotent). An unknown outcome on the entry is alerted.
>    - Reduce-only legs. A stop or a market close of unknown outcome is looked up and sent again on the next wake: a duplicate cannot open or flip a position, and protection comes first. A target (TP limit) of unknown outcome waits `UNKNOWN_GRACE_MS` (60 s) before it is sent again. A duplicate TP can only close more at that price, capped at the position by reduce-only, but that would take away the runner.
> 2. **Target sizes compare exactly.** `split_tp` is exact in rationals, but `float(q1) + float(q2)` can land 1 ulp below the fill (0.021 → 0.01 + 0.011, also 0.17 and 1.3). The targets were then rebuilt on every 30 s poll. The comparison now uses the decimals the floats stand for. A trade's closing reconcile looks each order up once, and a second time only for the orders that were still open (bounded work: a done order does not change).
> 3. **A stop that keeps failing is escalated.** If a filled position has had no standing stop for its whole size for `UNPROTECTED_CLOSE_S` (300 s), it is closed at market under a new `mh` id, the close is alerted, and the record is closed once flat.
>    - The clock is the trade's `naked_at`. It starts at the first wake with no such stop and is cleared once one stands.
>    - An older stop of the trade that is confirmed open for the whole position holds the clock off. Example: the BE stop is refused after TP1 while the original stop still covers the remaining position.
> 4. **The stop never waits on the targets.** A failed target lookup only defers TP1 detection, BE and the targets to the next wake, with an alert. The stop step still runs. A stop step that raises is alerted `UNPROTECTED`, and the target work has its own guard.
> 5. **Deployment.**
>    - ccxt is pinned to `ccxt==4.5.92` in the `exec` extra, the version the tests ran against.
>    - `exec-15m` reads its own `../.env.testnet` (the keys and `TELEGRAM_*`); the paper services keep `../.env` and never get the keys. `.env.testnet` is gitignored and excluded from the build context.
>    - A kline month's temp file name carries a random suffix. Python is PID 1 in every container, and the containers share the cache volume.
> 6. The Task 5 start check (exit 2 only for account-wide causes) is approved by the controller, 2026-11-13.
>
> **Round 3 (2026-11-13):**
> - Before the 300 s market close fires, the trade's open orders are listed. A stop of the trade that was sent and is listed open for the position keeps it open and restarts the clock: its own lookups can fail while it stands. A listing that fails defers the close and is alerted. A stop that was refused or never sent is never listed, so it still ends in the close.
> - A plain ccxt `ExchangeError` counts as a definite refusal only when its text carries a Binance error code (`"code":-NNNN`). An HTML 5XX (505 / 507 / 523 / 524) or an undecodable body is now `OutcomeUnknown`.
> - `ExecStore` adds a column that an older state file lacks: `armed_t` (taken from the trade id), `flat_at`, `naked_at` and `unknown_at` since Task 4. It refuses a file that lacks any other required column.

### Task 5: Runner integration, compose, docs

**Files:** Modify `u2algo/runner/__main__.py` (flag `--exec {off,testnet}`, default off; with testnet: build `connect("testnet")`, `ExecStore("state/exec.sqlite")`, call `on_events` after each wake's new events and `reconcile()` on every wake); Create `deploy/docker-compose.testnet.yml` (one service `exec-15m`, same image, recipe `/app/recipes/gen/e2-i8-s2-levels-1.yaml`, `--tf 15m --exec testnet`, own state dir `/state/exec-15m`, limits as the paper services); Modify `Dockerfile` (install `.[exec]`), `docs/deploy-vps.md` (Phase 2 section: create Demo Trading API keys at demo.binance.com → API Management (Task 3 amendment), add `BINANCE_TESTNET_API_KEY` / `BINANCE_TESTNET_API_SECRET` to `/opt/u2Algo-Trade/.env`, start the service, check `report`); Test `tests/test_runner_exec_flag.py`.
> **Amendment (Task 4 review, 2026-11-12): protection between bar wakes.** The executor places protection only inside `reconcile()`. With one `reconcile()` per 15m wake, a limit that fills mid-bar has no stop for up to ~15 min. If the price runs through the stop in that window, the -2021 path closes at market, past 1 R. The global constraint "protection as soon as the exchange reports the entry fill" would then hold only at bar granularity. So, with `--exec testnet`:
>
> - **Every wake** calls `on_events(new)` and then, at once, `reconcile()`. An entry that fills on placement is protected in the same wake. (Task 4 already reads back an entry that `reconcile()` re-sends.)
> - **Between wakes**, the runner sleeps in steps of at most `EXEC_POLL_S = 30` s and calls `reconcile()` after each step, up to the next wake. A failing poll is logged and retried on the next step, like a failed wake.
>   - A reconcile with nothing to do sends nothing. It looks up the working orders and reads the position of each active trade. The orphan sweep adds two `open_orders` calls and one `position` call per known symbol that no trade holds. For the runner's symbols that stays well inside Binance's request-weight limit (2400 per minute).
>   - Task 4 pins this contract: `test_reconcile_on_a_sub_bar_poll_protects_a_mid_bar_fill_and_sends_nothing_twice` and `test_reconcile_right_after_on_events_protects_an_entry_that_filled_on_placement`.
> - **Repeated alerts.** Some conditions are alerted on every reconcile until they clear: `UNPROTECTED`, an untracked position or stop, a failing trade. On a 30 s poll, the runner therefore hands the executor a notifier that sends a given alert text at most once per 15 min. Every alert is still logged.
> - **Test addition** (`tests/test_runner_exec_flag.py`): with a FakeExchange and a fake clock and sleep, one wake calls `on_events` then `reconcile`. The time up to the next wake is covered by `reconcile` calls at most 30 s apart, and an alert repeated on every poll reaches the notifier once.
>
> **Amendment (Task 5 review, 2026-11-12).**
>
> - **A slow wake.** `paper.step` can run for minutes: kline retries on a busy API, and a dead Telegram at 15 s per message. So each wake also reconciles *before* its step. During the step, every kline load and every notification first reconciles if `EXEC_POLL_S` has passed since the last reconcile. The gap is then at most 30 s plus one such call.
> - **Start check (the global constraint "refuse to start if hedge mode is on").** After `connect("testnet")` the runner reads the wallet balance once, then calls `prepare` for every `--symbols` entry. Only what holds for the whole account exits 2: keys the exchange refuses or an unreachable exchange (the balance read), and hedge mode (`HedgeMode`, the `ExchangeError` subclass `prepare` raises for it). Any other `prepare` failure belongs to one symbol, for example -4048 or a symbol demo-fapi does not list. It is logged and alerted, and the runner starts: the trades of the other symbols need its reconcile, because a resting entry that fills while it is down gets no stop. The per-trade `prepare` before each entry tries that symbol again. Every refusal is also sent to the notifier before the exit. *(Task 5 re-review: this replaces "any `ExchangeError` exits 2" and needs the operator's approval.)* **Approved by the controller 2026-11-13.**
> - **One network failure, one alert text.** ccxt quotes the request URL in a network error, and a signed GET's query holds a new timestamp and signature each time. `CcxtUsdm` cuts a URL's query to `?<query>`, so a demo-fapi outage's alert repeats as the same text and `OncePer` sends it once per 15 min, not on every 30 s poll.
> - **Events reach the executor at least once.** The per-symbol cursor `handed` lives in `paper.sqlite`, next to the rowids it counts, so it goes with them if that file is replaced. Each wake hands on every paper event after the cursor. `Executor.on_events` now returns the ids of the events that failed (`-> list[str]`, not `-> None`). A cursor stops before its symbol's first failed event. A symbol with paper history and no cursor starts at its last event, before and after each step, so a baseline is never handed on.
> - **A stopped executor.** `python -m u2algo.runner cancel-entries` cancels the resting `u2a-…-e` entries and lists each position with its `u2a-` stops. `docs/deploy-vps.md` requires it before any stop longer than a restart.

- [ ] Tests: `--exec testnet` without keys → exit 2 with a message naming the env vars (no traceback); `--exec mainnet` is not an accepted choice; with a FakeExchange injected, one wake on fixture data calls `on_events` then `reconcile`.
- [ ] Implement, full suite green, commit `feat: runner --exec testnet, testnet compose service, Phase 2 docs`.
