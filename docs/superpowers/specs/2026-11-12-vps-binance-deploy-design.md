# u2Algo Trade on the VPS with Binance — design (3 phases)

**Date:** 2026-11-12 · **Status:** operator-approved ("Onaylıyorum, Faz 1'i kur"); questions answered by the controller via
brainstorming at the operator's request.

## Context (2026-11-12)

- VPS `efloud-bot-prod` (Hetzner, ssh alias `efloud-bot`, IPv4 2.28.139.82): 2 vCPU, 3.7 GB RAM (~1.3 GB free), load
  0.3–0.5; it runs the live efloud bots (efloud-bot, -long, -scalp, alerter, routines, overseer, caddy, autoheal).
- Research: two epochs, no positive §2.6 result (`research/holdout/e1-selection.md`, `e2-selection.md`).
- Repo: private `Leblepito/u2Algo-Trade`; paper runner + Telegram notifier exist (Plan C).

## Decisions

1. **Isolation:** one docker compose project `u2algo` in `/opt/u2Algo-Trade`, its own `.env`, CPU / memory limits
   (each service ≤ 0.5 CPU, ≤ 384 MB), no shared volumes or networks with efloud-bot. The live bots are never touched.
2. **Code delivery:** read-only GitHub deploy key generated on the VPS; `git pull` + `docker compose build` on update. The
   image installs `.[dev]`-free runtime deps only (no torch / Kronos on the VPS).
3. **Phase 1 — paper (no keys, no orders):** two runner services on Binance public klines, each with its own state dir and
   a shared kline cache volume:
   - `paper-15m`: `recipes/gen/e2-i8-s2-levels-1.yaml` (wick_4h + sl.buffer_pct 2.0 + tp.max_rr 2.0; promoted by the gate in
     e2-i8; search +0.156 n 146 / validation +0.031 n 52). The 15m champion `e2-i8-e3-guardian-2` uses the cross-symbol
     `max_open_same_dir` cap, which the per-symbol runner refuses by design, so its uncapped promoted sibling runs.
   - `paper-5m`: `recipes/gen/e2-i10-s3-regime-1.yaml` (5m champion + no fills 20:00–24:00 UTC; search +0.086 n 271 /
     validation +0.166 n 81; better than its champion on both splits, not promoted: subset bootstrap). The 5m champion
     itself already failed the holdout.
   - 3m is not run (costs dominate; CPU on a shared 2-vCPU host).
   These are **forward tests**: paper trades after deployment are new out-of-sample data independent of the holdout.
   Telegram: the efloud bot token / chat (copied inside the VPS from `/opt/efloud-bot/.env.production`, never printed),
   messages prefixed `[u2Algo paper …]`.
4. **Phase 2 — Binance USD-M testnet:** a new execution module (limit entry; `reduceOnly` STOP_MARKET SL; TP limits;
   isolated margin, one-way mode; risk 0.5 % of equity per trade; max 2 concurrent; daily loss −2 % kill-switch; orphan
   order sweep; CCXT `defaultType: "future"`), TDD + review, then testnet keys from Binance Demo Trading (demo.binance.com
   → API Management; host `demo-fapi.binance.com`. ccxt refuses the old testnet.binancefuture.com futures sandbox; see
   Plan D, Task 3 amendment). The operator creates them; they go only into the VPS `.env`.
5. **Phase 3 — mainnet (locked):** enabled only when all hold: a §2.6 positive result; ≥ 30 forward paper trades with net
   avg R > 0; ≥ 2 weeks of clean testnet operation; the operator's explicit approval. Keys: futures trade-only, no
   withdrawal, IP-restricted to 2.28.139.82, preferably a sub-account. Until then the mainnet code path refuses to start.

## Phase 1 deliverables

`Dockerfile`, `.dockerignore`, `deploy/docker-compose.paper.yml`, `deploy/.env.paper.example`, `docs/deploy-vps.md`
(install / update / logs / stop / report commands), notification prefix `u2Algo`, and the VPS install itself.

## Risks

- Shared host: limits + low cadence (5m / 15m) keep the load small; if the live bots are affected, move to a separate VPS.
- Paper ≠ live fills (queue position, slippage); Phase 2 measures the real order path on testnet.
