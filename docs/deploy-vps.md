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
stops new entries until 00:00 UTC. It reconciles with the exchange at every wake and every 30 s in between. Mainnet
stays locked: it needs `U2ALGO_ALLOW_MAINNET` and `deploy/mainnet-approved.json` (Phase 3), and Plan D creates neither.

1. **Keys.** Log in at demo.binance.com → Demo Trading → API Management and create an API key. Keys from
   testnet.binancefuture.com do not work: ccxt refuses that futures sandbox (plan D, Task 3 amendment). In the demo
   futures account, keep the position mode **one-way**. The executor trades nothing in hedge mode: each entry is
   skipped and alerted. Use this demo account only for `exec-15m`. The orphan sweep cancels every open `u2a-` order
   that its state does not track, and it alerts every position in its symbols that no trade of its own holds.
2. **Add the keys to `.env`** without echoing them or putting them in the shell history. Paste the key, Enter, then
   the secret, Enter:

   ```sh
   cd /opt/u2Algo-Trade
   read -rs K && read -rs S && \
     printf 'BINANCE_TESTNET_API_KEY=%s\nBINANCE_TESTNET_API_SECRET=%s\n' "$K" "$S" >> .env; unset K S
   chmod 600 .env
   ```

3. **Start.** `--build` rebuilds `u2algo:latest` with ccxt. The paper services keep their running containers until their
   own next `up`. Compose reports the paper containers as orphans of the shared project `u2algo`. Do not pass
   `--remove-orphans`.

   ```sh
   docker compose -f deploy/docker-compose.testnet.yml --env-file .env up -d --build
   ```

4. **Check.** If a key is missing, the container exits with code 2 and its log names the two variables. The restart
   policy then retries it. The first wake is the silent paper baseline: the last 30 days become history and no orders
   are sent for them. Orders start with the first new `ARMED`. Executor actions are log lines starting with `exec:`.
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
5. **Update / stop.**

   ```sh
   # update: git pull && docker compose -f deploy/docker-compose.testnet.yml --env-file .env up -d --build
   # stop:   docker compose -f deploy/docker-compose.testnet.yml rm -sf exec-15m     (its volume u2algo_exec is kept)
   ```

   Stopping the service leaves its testnet orders and positions on the exchange: the stops and targets stay there. A
   restart picks them up from the `u2algo_exec` volume. To flatten, cancel and close in the demo.binance.com UI. Never
   point a second executor at the same demo account. Never reuse the volume for another recipe. `down` on either compose
   file also tries to remove the shared network `u2algo_default`. While the other file's services run, use
   `rm -sf <service>` instead.
