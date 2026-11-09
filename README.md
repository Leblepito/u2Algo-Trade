# u2Algo Trade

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
