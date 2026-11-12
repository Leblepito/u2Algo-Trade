# VPS deploy — Phase 1 (paper)

Design: `docs/superpowers/specs/2026-11-12-vps-binance-deploy-design.md`. Host: `efloud-bot` (Hetzner, IPv4 2.28.139.82),
directory `/opt/u2Algo-Trade`, compose project `u2algo`. Paper only: no exchange keys, no orders. The live efloud bots
(`/opt/efloud-bot`) are not touched.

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
