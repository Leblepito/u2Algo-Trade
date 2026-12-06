# VPS deploy — Phase 1 (paper), Phase 2 (testnet)

Design: `docs/superpowers/specs/2026-11-12-vps-binance-deploy-design.md`. Host: `efloud-bot` (Hetzner, IPv4 2.28.139.82),
directory `/opt/u2Algo-Trade`, compose project `u2algo`. Phase 1 is paper only: no exchange keys, no orders. Phase 2
(below) adds one service with Binance USD-M testnet orders. The live efloud bots (`/opt/efloud-bot`) are not touched.

## Install (once)

```sh
# on the VPS
ssh-keygen -t ed25519 -N "" -C "u2algo-deploy@efloud-bot-prod" -f ~/.ssh/u2algo_deploy
# on the laptop: register the public key as a READ-ONLY deploy key
gh repo deploy-key add <pubkey file> --repo Leblepito/u2Algo-Trade --title "efloud-bot-prod (read-only)"
# on the VPS
GIT_SSH_COMMAND="ssh -i ~/.ssh/u2algo_deploy -o IdentitiesOnly=yes" \
  git clone git@github.com:Leblepito/u2Algo-Trade.git /opt/u2Algo-Trade
cd /opt/u2Algo-Trade && git config core.sshCommand "ssh -i ~/.ssh/u2algo_deploy -o IdentitiesOnly=yes"
install -m 600 /dev/null .env      # then fill TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID (deploy/.env.paper.example)
docker compose -f deploy/docker-compose.paper.yml --env-file .env up -d --build
```

## Operate

```sh
cd /opt/u2Algo-Trade
docker compose -f deploy/docker-compose.paper.yml ps
docker compose -f deploy/docker-compose.paper.yml logs --tail 50 paper-15m
docker compose -f deploy/docker-compose.paper.yml exec -w /state/15m paper-15m python -m u2algo.runner report --daily
docker compose -f deploy/docker-compose.paper.yml exec -w /state/15m paper-15m \
  python -m u2algo.runner report --drift --days 7 --recipe /app/recipes/gen/e2-i8-s2-levels-1.yaml --tf 15m
# update: git pull && docker compose -f deploy/docker-compose.paper.yml up -d --build
# stop:   docker compose -f deploy/docker-compose.paper.yml down      (state + cache volumes are kept)
```

Switching a candidate: edit the service's `--recipe` and use a new `working_dir` (the state store is per recipe; never
reuse a state directory for another recipe).

## Phase 2 — testnet (Binance Demo Trading)

Plan D (`docs/superpowers/plans/2026-11-12-plan-d-testnet-execution.md`). One more service, `exec-15m`
(`deploy/docker-compose.testnet.yml`): the `paper-15m` candidate (`recipes/gen/e2-i8-s2-levels-1.yaml`, 15m) run with
`--exec testnet`. It keeps its own paper replay and turns each new `ARMED` / `CANCELLED` into Binance USD-M testnet
orders: LIMIT GTC entry; once it fills, a reduce-only STOP_MARKET (mark price) and reduce-only TP limits; the stop to
break-even after TP1; a reduce-only market close at max hold. Risk: 0.5 % of the USDT wallet balance per trade, at most
2 trades resting or open, one per symbol, isolated margin, leverage 5. A day's realized loss of 2 % of its start balance
stops new entries until 00:00 UTC. It reconciles with the exchange at every wake and every 30 s in between. A filled
position that has had no standing stop for 5 min is closed at market (alerted). An entry whose request ended with an
unknown outcome (a timeout, a 5XX) is never sent again: it is protected if it shows up, else cancelled at the expiry
backstop. Mainnet
stays locked: it needs `U2ALGO_ALLOW_MAINNET` and `deploy/mainnet-approved.json` (Phase 3), and Plan D creates neither.

1. **Keys.** Log in at demo.binance.com → Demo Trading → API Management and create an API key. The adapter talks to
   demo-fapi.binance.com (ccxt refuses the old futures sandbox host, plan D, Task 3 amendment); keys created at
   testnet.binancefuture.com were verified to authenticate there too (2026-11-12, signed read-only balance call). In the demo
   futures account, keep the position mode **one-way**. In hedge mode the service does not start (step 5), and an
   account switched to hedge mode while it runs gets every entry skipped and alerted. Use this demo account only for
   `exec-15m`. The orphan sweep cancels every open `u2a-` order that its state does not track, and it alerts every
   position in its symbols that no trade of its own holds.
2. **Put the keys in `.env.testnet`**, the service's own env file. The paper services read `.env` and never get the
   keys. `.env.testnet` is gitignored and kept out of the image's build context (`.dockerignore`). Create it readable
   by its owner only, copy the Telegram settings into it, then add the keys without echoing them or putting them in
   the shell history (paste the key, Enter, then the secret, Enter). The last line removes keys an earlier setup put
   in `.env`:

   ```sh
   cd /opt/u2Algo-Trade
   install -m 600 /dev/null .env.testnet
   grep '^TELEGRAM_' .env >> .env.testnet
   read -rs K && read -rs S && \
     printf 'BINANCE_TESTNET_API_KEY=%s\nBINANCE_TESTNET_API_SECRET=%s\n' "$K" "$S" >> .env.testnet; unset K S
   sed -i '/^BINANCE_TESTNET_/d' .env
   ```

3. **Smoke test the order path once, watching it** (`u2algo/exec/smoke.py`; a few cents of demo money on one
   symbol that must be flat): a marketable LIMIT entry that must fill, a reduce-only STOP_MARKET that `order` and
   `open_orders` must show, a crossed stop that must be refused (`StopWouldTrigger`), a stop just under the mark
   watched up to 5 min for a real trigger (skipped and said so if the price does not move), cancel twice, and a
   reduce-only market close to flat. Whatever fails, it cancels its orders and closes what it opened. Exit 0 = passed.

   ```sh
   docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet build
   docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet run --rm exec-15m      python -m u2algo.exec.smoke --symbol DOGEUSDT
   ```

4. **Start.** `--build` rebuilds `u2algo:latest` with ccxt. The paper services keep their running containers until their
   own next `up`. Compose reports the paper containers as orphans of the shared project `u2algo`. Do not pass
   `--remove-orphans`.

   ```sh
   docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet up -d --build
   ```

5. **Check.** At start the service reads the wallet balance and prepares every symbol (isolated margin, leverage 5).
   The container exits with code 2 if a key is missing (the log names the two variables), if the exchange refuses the
   keys (testnet.binancefuture.com keys, for one), if the account is in hedge mode, or if the exchange cannot be
   reached. The reason is in its log and in a Telegram alert `[u2Algo testnet …] refused to start: …`. The restart
   policy then retries it, and `ps` shows it restarting. Docker waits at most about a minute between restarts, so
   while the cause lasts that alert comes back about once a minute: fix it, or stop the service (step 7). A symbol
   whose own preparation fails (Binance -4048 when a position opened by hand holds its margin mode, or a symbol the
   demo exchange does not list) does not stop the service. It is alerted as `… <symbol>: prepare failed at start`,
   and each new entry on that symbol is prepared first, skipped and alerted while that still fails. The first wake
   is the silent paper baseline: the last 30 days become history and no orders are sent for them. Orders start with
   the first new `ARMED`. Executor actions are log lines starting with `exec:`.
   Alerts go to Telegram as `[u2Algo testnet …]`, and a repeated alert is sent at most once per 15 min. The paper
   events also go to Telegram as `[u2Algo paper e2-i8-s2-levels-1 15m] …`, the same messages `paper-15m` sends.

   ```sh
   docker compose -f deploy/docker-compose.testnet.yml ps
   docker compose -f deploy/docker-compose.testnet.yml logs --tail 50 exec-15m
   docker compose -f deploy/docker-compose.testnet.yml exec -w /state/exec-15m exec-15m \
     python -m u2algo.runner report --daily
   docker compose -f deploy/docker-compose.testnet.yml exec -w /state/exec-15m exec-15m python -c "import sqlite3; \
     q = 'SELECT symbol, dir, status, qty, entry, sl, tp1, tp2, filled_qty, pnl_usdt, note FROM trades ORDER BY rowid'; \
     [print(*r) for r in sqlite3.connect('state/exec.sqlite').execute(q)]"
   ```

   `report --daily` reads the paper side (`state/paper.sqlite`). The `trades` table of `state/exec.sqlite` holds every
   `ARMED` the executor handled: placed (its fill, status and realized PnL in USDT) or skipped (the reason in `note`).
6. **Update.** An update recreates the container, a pause of seconds. Nothing else is needed. A wake killed half-way
   loses no event: the next start hands the executor whatever the killed wake recorded.

   ```sh
   git pull && docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet up -d --build
   ```

7. **Stop.** Any stop longer than a restart needs a second command, because a stopped service leaves its orders and
   positions on the exchange with nothing to manage them:

   - Its resting entries (LIMIT GTC, not reduce-only, up to 2) stay live for good. Only the running service cancels
     them (on the engine's `CANCELLED`, or at the expiry backstop).
   - An entry that fills while the service is down gets **no stop** until the service is back. The loss on that
     position is then bounded only by the isolated liquidation, about a fifth of its notional. At a 0.5 % stop
     distance that is roughly 20 % of the balance, against the 0.5 % the trade was sized to risk.
   - Open positions keep their reduce-only stop and targets. But no stop moves to break-even after TP1, and nothing
     closes them at max hold.

   So stop the service first, then cancel its entries:

   ```sh
   docker compose -f deploy/docker-compose.testnet.yml rm -sf exec-15m              # its volume u2algo_exec is kept
   docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet run --rm exec-15m \
     python -m u2algo.runner cancel-entries
   ```

   `cancel-entries` cancels every open `u2a-…-e` order on the runner's symbols and on those in `state/exec.sqlite`.
   It then lists each open position with its `u2a-` stops. Two kinds of line need action:
   - `UNPROTECTED`: an entry filled after the last reconcile, so its stop does not cover the position. Protect or
     close that position in the demo.binance.com UI.
   - `FAILED`: the command exits 1. Run it again.

   To flatten as well, close the positions in the demo.binance.com UI. A later `up -d` picks the trades up from the
   `u2algo_exec` volume. It books an entry cancelled with nothing filled as a cancelled trade, and manages a partly
   filled one as an open trade.

   Never point a second executor at the same demo account. Never reuse the volume for another recipe. `down` on either
   compose file also tries to remove the shared network `u2algo_default`. While the other file's services run, use
   `rm -sf <service>` instead.

## Forward A/B: the FVG setup with and without Kronos (2026-11-13)

Design: `docs/superpowers/specs/2026-11-13-forward-kronos-ab-design.md` (operator-approved).

`deploy/docker-compose.forward.yml` runs three services:
- `kronos`: Kronos-small on the CPU.
- `fwd-5m-all`: `pin_fvg_touch`, 5m, 30 coins, paper only. This is the control arm.
- `fwd-5m-kronos`: the same setup plus the Kronos confirmation, paper only. This is the treatment arm. (It also
  sent testnet orders until 2026-12-06; the operator then gave the Binance Demo account to efloud-bot's demo bot.
  The A/B metric was always the paper closes, so the comparison is unchanged.)

It replaces `paper-5m`, `paper-15m` and `exec-15m`. Stop those first; their volumes are kept.

```sh
cd /opt/u2Algo-Trade
docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet run --rm exec-15m \
  python -m u2algo.runner cancel-entries
docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet rm -sf exec-15m
docker compose -f deploy/docker-compose.paper.yml rm -sf paper-5m paper-15m
git pull --ff-only && git submodule update --init external/Kronos
docker compose -f deploy/docker-compose.forward.yml --env-file .env.testnet up -d --build
```

What to expect:
- **First wake.** It is silent, and slow on the Kronos arm: every setup of the last 30 days gets a forecast, roughly
  5–10 s each on one CPU.
- **Kronos down.** If `kronos` is down, the Kronos arm logs `ForecastUnavailable` per symbol and arms nothing (fail
  closed).
- **Klines.** They are fetched incrementally after a process's first call, at weight 1 a request. That protects the
  Binance IP limit the live bots share.

Compare the arms with `report --daily` in each state dir:

```sh
for s in fwd-5m-all fwd-5m-kronos; do
  docker compose -f deploy/docker-compose.forward.yml exec -w /state/$s $s python -m u2algo.runner report --daily
done
```

`--daily` also counts, on an arm's first day, the trades its baseline wake replayed as history. For the success bar
use `report --forward --since <arm start, UTC>`. It counts only trades filled after the start:
- `fwd-5m-all` and `fwd-5m-kronos`: `2026-11-13T13:45`;
- `fwd-15m-levels` and `fwd-5m-regime`: `2026-11-13T15:05`.

```sh
for s in fwd-5m-all fwd-5m-kronos; do
  docker compose -f deploy/docker-compose.forward.yml exec -w /state/$s $s \
    python -m u2algo.runner report --forward --since 2026-11-13T13:45
done
```

Memory: check `docker stats`. If `kronos` goes above about 900 MB, switch the model to Kronos-mini and record the switch
in the design.
