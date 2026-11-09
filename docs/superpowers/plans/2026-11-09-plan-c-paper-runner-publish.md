# u2Algo Trade — Plan C: Paper runner, Telegram, publish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the selected champion (recipe + entry TF) on live Binance closed klines as paper trades with Telegram notifications, and publish the repository privately on GitHub.

**Architecture:** The runner never re-implements logic: on each entry-TF close it loads the recent window (`u2algo.data.klines.load(fetch=True)`), runs `run_symbol` over it, and diffs the resulting trade/candidate events against the persisted state to emit only new events. Parity with the backtest holds by construction.

**Tech Stack:** Plan A stack + sqlite3 (stdlib) + urllib for the Telegram Bot API.

**Spec:** `docs/superpowers/specs/2026-11-09-u2algo-trade-design.md` §3.

## Global Constraints

- No exchange keys, no orders. Telegram via env `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`; when unset → log only.
- Wake at each entry-TF close + 15 s (UTC-aligned: 3m / 5m / 15m boundaries).
- Window per wake: the last 30 days of the entry TF and the HTF data the recipe needs (`required_intervals`), plus the recipe's warm-up.
- State: `state/paper.sqlite` tables `events(id TEXT PRIMARY KEY, symbol, kind, t, payload JSON)` and `positions(id TEXT PRIMARY KEY, symbol, dir, open_t, entry, sl, tp1, tp2, status, r, close_t)`; event id = `f"{symbol}:{kind}:{t}:{dir}"`.
- GitHub repo `Leblepito/u2Algo-Trade`, **private**; `.env.example` only; secrets never committed.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

### Task 1: Paper runner core + Telegram notifier

**Files:** Create `u2algo/runner/__init__.py`, `u2algo/runner/state.py`, `u2algo/runner/notify.py`, `u2algo/runner/paper.py`, `u2algo/runner/__main__.py`, `.env.example`; Tests `tests/test_runner.py`.

**Interfaces:** `paper.step(recipe, entry_tf, symbols, now_ms, store, notifier, loader) -> list[dict]` (new events: `ARMED`, `FILLED`, `TP1`, `CLOSED` with r and why); `python -m u2algo.runner --recipe PATH --tf TF [--symbols CSV] [--once]`; `notify.Telegram(token, chat_id).send(text)`; `notify.LogOnly`.
- [ ] Tests: with a fake loader returning fixture data truncated at increasing `now_ms`, successive `step` calls emit each trade's FILLED/CLOSED exactly once and the closed trades equal `run_symbol` on the full fixture (parity); restart (new store object on the same sqlite file) emits nothing new; notifier receives one message per event; `LogOnly` when env unset. Commit `feat: paper runner + Telegram notifier`.

### Task 2: Daily summary, drift report, Windows scheduling doc

**Files:** Create `u2algo/runner/report.py`, `docs/runner.md`; Tests `tests/test_runner_report.py`.
- [ ] `python -m u2algo.runner report --daily` (closed paper trades of the UTC day: n, win, avg R, net R (fills)) and `--drift --days 7` (paper trades vs a backtest replay of the same window: matched by `open_t`/symbol; lists mismatches). `docs/runner.md`: how to run continuously (Windows Task Scheduler at logon running `.venv\Scripts\python -m u2algo.runner ...`, or a VPS systemd unit) and how to switch champion. Tests on fixture data. Commit `feat: paper daily/drift reports + runner docs`.

### Task 3: Publish (private)

- [ ] README (TR + EN short: what it is, agent team, research loop, how to run tests/backtests/runner, disclaimer: research software, not financial advice, paper only), NOTICE check, secret scan (`git grep -nE "(api[_-]?key|secret|token)\s*[:=]\s*['\"][A-Za-z0-9]"` must be empty), `gh repo create Leblepito/u2Algo-Trade --private --source . --push`. Commit `docs: README` before pushing.
