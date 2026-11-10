# u2Algo Trade

> **TR —** Fable 5.1 orchestrator ve Opus 5.5 uzman agent'lardan oluşan bir ekibin SMC/ICT trade setup'larını
> (likidite sweep, CHoCH/BOS, OB/FVG, MPA kılçık/pin) YAML tarifleri olarak ürettiği, Binance USD-M verisinde
> 3m / 5m / 15m giriş zaman dilimlerinde backtest ettiği, kayıp analiziyle geliştirdiği ve deterministik bir gate ile
> terfi ettirdiği araştırma döngüsü. Kronos (shiyu-coder/Kronos) tahmin modeli bir filtre parçası olarak dahildir.
> Seçilen setup sadece **paper** olarak (gerçek emir yok) çalıştırılır.
>
> **EN —** A research loop in which a team of Claude agents (orchestrator Fable 5.1, specialists Opus 5.5) designs
> SMC/ICT setups as YAML recipes, backtests them on Binance USD-M klines at 3m / 5m / 15m entry timeframes, learns from
> the losing trades and promotes winners through a deterministic, bootstrap-based gate; Kronos is available as a
> forecast filter part. The selected setup runs as a **paper** runner only (no orders).
>
> **Not financial advice. Research software.** Every result is net of maker/taker costs and was measured with a
> search / validation / locked-holdout split; a backtest is not evidence of a live edge.

## Status

- Epoch 1 (10 iterations, ~190 recipe x TF runs): the selected 5m champion was positive on validation but **not
  positive on the locked holdout** (`research/holdout/e1-selection.md`). Epoch 2 (new algorithm families from a
  Kronos market read and an orchestrator brainstorm, plus a separate Kronos champion track) is in progress; the loop
  continues until a setup passes the holdout test (`docs/research/RUNBOOK.md`).
- Iteration reports: `docs/reports/research/`; ledger: `research/ledger/iterations.jsonl`; champions:
  `research/champions.json`.

## Agent team and loop

- Agents: `.claude/agents/*.md` (roster `docs/agents.md`): `orchestrator` (Fable 5.1); domain agents `s1-structure`,
  `s2-levels`, `s3-regime`, `c1-patterns`, `c2-fvg-ob`, `c3-po3`, `e1-sizing`, `e2-trade-mgmt`, `e3-guardian`; and
  `part-engineer`, `backtest-analyst`, `loss-analyst`, `comparator`, `overfit-auditor` (Opus 5.5). Agent roles follow
  `docs/reference/efloud_trade_agents_team.md`; setup knowledge comes from `docs/reference/mpa_youtube_analysis.md`
  and `docs/reference/efloud_reference_videos_analysis.md`.
- One iteration = `.claude/workflows/research-propose.js` -> `python -m u2algo batch` -> `.claude/workflows/research-judge.js`
  -> `python -m u2algo finish-iteration` (the gate is code; agents never see the holdout). Exact steps:
  `docs/research/RUNBOOK.md`.
- Paper runner: `python -m u2algo.runner --recipe <recipe> --tf <tf>` (Telegram via `TELEGRAM_BOT_TOKEN` /
  `TELEGRAM_CHAT_ID`, log-only when unset; `docs/runner.md`).


Recipe-driven research loop and deterministic backtest engine for SMC/ICT trade setups on
Binance USD-M perpetuals (entry timeframes 3m / 5m / 15m). Design:
`docs/superpowers/specs/2026-11-09-u2algo-trade-design.md`; implementation plan:
`docs/superpowers/plans/2026-11-09-plan-a-foundation.md`.

## Setup

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -e .[dev]     # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m pytest -q                 # unit tests (no network); `-m slow` for network/full-data tests
# Kronos filter (optional, CPU): torch from the CPU wheel index, then the `kronos` extra
.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/Scripts/python -m pip install -e .[kronos]
```

## Layout

- `u2algo/timeframes.py` — timeframe constants (`TF_MS`).
- `u2algo/data/klines.py` — Binance USD-M public klines (no credentials) with a monthly parquet cache at
  `data/cache/{SYMBOL}/{interval}/{YYYY-MM}.parquet` (override the root with `U2ALGO_CACHE`). Only complete past
  months are cached; the current month is re-fetched on every call.
- `u2algo/data/legacy_csv.py` — reader for the legacy efloud-bot CSV kline cache (parity checks only).
- `u2algo/smc/` — LuxAlgo Smart Money Concepts port (CC BY-NC-SA 4.0, non-commercial; see `NOTICE`).
- `u2algo/legacy/` — the efloud-bot evaluators (`ict_sweep_eval`, `ict_pin_fvg_eval`) vendored with only their imports
  changed; the reference the recipe engine must reproduce trade-by-trade.
- `scripts/make_golden.py` — freezes the legacy evaluators into `tests/golden/*.json` on the SOLUSDT / XRPUSDT slices
  in `tests/data/*.parquet` (`python scripts/make_golden.py --cache C:/tmp/ict_cache`). It also writes price-mirrored
  `*-MIRROR` copies for long-side wick/sweep trades, and `lifecycle.json` (legacy position exits on hand-made bars).
- `u2algo/recipe.py`, `recipes/*.yaml` — recipe schema (strict YAML loader, logic hash, field diff) and the four
  ported legacy setups (`wick_4h`, `sweep_1h`, `pin_fvg_touch`, `pin_fvg_ce`).
- `u2algo/parts/`, `u2algo/engine/` — recipe parts (trigger / structure / entry / sl / tp / filters) and the
  bar-by-bar engine (`engine.core.run_symbol`); on the golden fixtures it equals the legacy evaluators trade-by-trade.
- `u2algo/engine/{costs,metrics,features,worker}.py`, `u2algo/research/` — cost models (`flat`, `fills`), split
  metrics and run JSON, the LuxAlgo feature cache (`U2ALGO_FEATURES`, default `data/features` for CLI backtests),
  per-symbol worker processes, splits + holdout mask, bootstrap, promotion gate and JSONL ledgers.
- CLI `python -m u2algo`: `backtest --recipe recipes/wick_4h.yaml --tf 15m` (run JSON under `research/runs/`; search
  trades only, holdout metrics only with `--open-holdout --reason TEXT`, logged to `research/ledger/holdout.jsonl`
  and written to a separate `...__holdout.json` run file),
  `diff A.yaml B.yaml`, `gate --challenger RUN.json [--champion RUN.json] [--auditor OK|WARN|BLOCK]`,
  `fetch --symbols BTCUSDT,ETHUSDT --intervals 15m,1h --start 2022-10-01 --end 2026-11-08`.
- `.claude/agents/`, `.claude/workflows/research-{propose,judge}.js`, `docs/research/RUNBOOK.md` — the research
  agent team (`docs/agents.md`), the two workflows of one research iteration and the controller runbook (exact
  commands per iteration, the selection + holdout after iteration 10, new epochs).
- `external/Kronos` — Kronos foundation model (git submodule, MIT; `git submodule update --init` after cloning).
  Used by the Kronos filter part (Plan B): recipe `filters.kronos`, `u2algo/parts/kronos_filter.py` and
  `u2algo/kronos/predictor.py` (`NeoQuasar/Kronos-small` on the CPU; weights from Hugging Face on first use; forecasts
  cached under `data/kronos/`).

## Licence

MIT for the project's own code (`LICENSE`). Third-party components keep their own licences — see `NOTICE`.
In particular `u2algo/smc/` is derived from "Smart Money Concepts (SMC) [LuxAlgo]" and is CC BY-NC-SA 4.0
(non-commercial use only).
