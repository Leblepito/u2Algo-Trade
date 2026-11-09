# u2Algo Trade — Plan A: Foundation (data, SMC port, recipe engine, costs, gate, ledger) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A tested, recipe-driven backtest engine that reproduces the committed efloud-bot evaluators trade-by-trade and runs any recipe on 3m / 5m / 15m entry timeframes over 2023-01 → 2026-11 with split metrics, two cost models, a deterministic promotion gate and a ledger.

**Architecture:** The two committed evaluators (`ict_sweep_eval.py`, `ict_pin_fvg_eval.py`) are first vendored unchanged as `u2algo/legacy/` and frozen into golden trade fixtures. Their logic is then decomposed into parts (trigger / structure / entry / sl / tp / filters / lifecycle) driven by a YAML recipe and a single bar-by-bar engine; characterization tests prove the engine equals legacy on the golden fixtures. Each (recipe, entry TF) runs once over the full window; trades are attributed to splits by open time; the holdout is masked unless explicitly opened.

**Tech Stack:** Python 3.12 (`C:\tmp\u2Algo-Trade\.venv`), numpy, pandas, pyarrow, pyyaml, pytest. No network in unit tests.

**Spec:** `docs/superpowers/specs/2026-11-09-u2algo-trade-design.md` (§2.1–§2.5, §3 tests).

## Global Constraints

- Coins: `BTCUSDT, ETHUSDT, XRPUSDT, DOGEUSDT, SOLUSDT, BNBUSDT, TRXUSDT, LINKUSDT, BCHUSDT, ADAUSDT` (Binance USD-M perps, public klines `https://fapi.binance.com/fapi/v1/klines`, no credentials).
- Window 2023-01-01 → 2026-11-08 UTC. Splits: search `2023-01-01 → 2025-07-01`, validation `2025-07-01 → 2026-05-01`, holdout `2026-05-01 → 2026-11-08`. Kronos-containing recipes scored only on trades with open time ≥ `2025-09-01` (search `2025-09-01 → 2026-01-01`, validation `2026-01-01 → 2026-05-01`).
- Entry TFs: `3m`, `5m`, `15m`. Time constants (ms): 3m 180000, 5m 300000, 15m 900000, 1h 3600000, 4h 14400000, 1d 86400000.
- No look-ahead: at entry-TF bar i only data closed by `t[i] + tf_ms` is used. HTF events become visible at their bar open + HTF ms.
- Costs: `flat` = 0.0006 per side (0.12 % round trip, legacy `summarize`); `fills` = maker 0.0002 for resting-limit entries and TP fills, taker 0.0005 + slippage 0.0002 for SL / BE / MAX_HOLD exits. Cost in R = entry_price / risk × Σ(side fee × leg weight).
- Fill rules: `touch` (legacy, `low <= limit`) and `through` (gate, `low < limit` for long limit entries and long TP fills: `high > tp`; shorts mirrored). Stops always trigger on touch.
- Gate (§2.5): search n ≥ 30, validation n ≥ 15, search net avg R ≥ champion + 0.05, validation net avg R > champion's, bootstrap (2000 resamples, seed 7, independent resampling of each trade set) 5th percentile of (challenger − champion) search net avg R > 0, auditor ≠ BLOCK; no champion → first recipe with search n ≥ 30 becomes champion.
- Windows multiprocessing pools hang on this machine: parallelise with one `subprocess` per symbol, never `multiprocessing.Pool`.
- Licence headers: files under `u2algo/smc/` keep the LuxAlgo CC BY-NC-SA 4.0 notice.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## File structure

```
pyproject.toml, .gitignore, .gitattributes, LICENSE (MIT), NOTICE, README.md
external/Kronos                      (git submodule, Plan B uses it)
u2algo/__init__.py, u2algo/__main__.py (CLI dispatch)
u2algo/timeframes.py                 TF_MS, parse helpers
u2algo/data/klines.py                fetch + monthly parquet cache, load()
u2algo/data/legacy_csv.py            reader for C:/tmp/ict_cache CSVs (parity only)
u2algo/smc/luxalgo.py                vendored SMC port
u2algo/legacy/ict_sweep_eval.py      vendored evaluator (imports fixed, logic unchanged)
u2algo/legacy/ict_pin_fvg_eval.py    vendored evaluator (imports fixed, logic unchanged)
u2algo/recipe.py                     Recipe dataclasses + YAML load/validate + diff
u2algo/parts/{trigger,structure,entry,sl,tp,filters}.py
u2algo/engine/{chart,features,core,positions,costs,metrics,worker}.py
u2algo/research/{splits,gate,ledger,bootstrap}.py
recipes/{wick_4h,sweep_1h,pin_fvg_touch,pin_fvg_ce}.yaml
scripts/make_golden.py
tests/data/*.parquet, tests/golden/*.json, tests/test_*.py
```

---

### Task 1: Scaffold, vendored SMC port, kline data layer, Kronos submodule

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.gitattributes`, `LICENSE`, `NOTICE`, `README.md`, `u2algo/__init__.py`, `u2algo/timeframes.py`, `u2algo/data/__init__.py`, `u2algo/data/klines.py`, `u2algo/data/legacy_csv.py`, `u2algo/smc/__init__.py`, `u2algo/smc/luxalgo.py` (copy of `C:\tmp\wt-mpa-wick\engine\smc_v2\luxalgo.py`, unchanged except module docstring line noting the source repo/commit)
- Test: `tests/test_klines.py`, `tests/test_smc_smoke.py`

**Interfaces:**
- Produces: `u2algo.timeframes.TF_MS: dict[str, int]`; `u2algo.data.klines.load(symbol: str, interval: str, start_ms: int, end_ms: int, cache_root: Path = DEFAULT_CACHE, fetch: bool = True) -> pd.DataFrame` (index `t` int64 open-time ms ascending, unique; float columns `open, high, low, close, volume`; only bars with `t >= start_ms and t < end_ms`; only closed bars); `u2algo.data.klines.month_keys(start_ms, end_ms) -> list[str]` (`"YYYY-MM"`); cache path `cache_root / symbol / interval / f"{YYYY-MM}.parquet"`; a month file is written only when the whole month is in the past (current month is re-fetched each call, not cached); `u2algo.data.legacy_csv.load_legacy(cache_dir: Path, symbol: str, interval: str, start_ms: int | None = None, end_ms: int | None = None) -> pd.DataFrame` (index `t` int64, columns open/high/low/close; without bounds reads the single `f"{symbol}_{interval}_*.csv"` file; with `start_ms` and `end_ms` (both or neither, else `TypeError`) reads the single file whose filename range `{symbol}_{interval}_{start}_{end}.csv` covers `[start_ms, end_ms)` and slices to it — the legacy cache keeps one file per fetch range, e.g. SOLUSDT has a long and a later, shorter file per interval; raises `FileNotFoundError` if none matches/covers, `ValueError` if more than one does); `u2algo.smc.luxalgo.analyze`, `LuxConfig`, `LuxResult`, `_rma_atr` (same API as efloud-bot).
- `DEFAULT_CACHE = Path(os.environ.get("U2ALGO_CACHE", "data/cache"))`.

- [ ] **Step 1: scaffold.** `git submodule add https://github.com/shiyu-coder/Kronos external/Kronos`. `pyproject.toml`: project `u2algo` 0.1.0, `requires-python = ">=3.11"`, deps `numpy>=1.26 pandas>=2.1 pyarrow>=15 pyyaml>=6`, optional `dev = ["pytest>=8"]`, `[tool.pytest.ini_options] testpaths=["tests"] markers=["slow: needs network or full data"] addopts="-m 'not slow'"`. `.gitignore`: `.venv/ data/ state/ __pycache__/ *.pyc .pytest_cache/ research/runs/`. `.gitattributes`: `* text=auto eol=lf` and `*.parquet binary`. `LICENSE`: MIT, "Copyright (c) 2026 Leblepito". `NOTICE`: Kronos (MIT, shiyu-coder, submodule `external/Kronos`); `u2algo/smc/` derived from "Smart Money Concepts (SMC) [LuxAlgo]" — CC BY-NC-SA 4.0, non-commercial use only. Create the venv: `py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e .[dev]`.
- [ ] **Step 2: failing tests** `tests/test_klines.py`:

```python
import json
from pathlib import Path
import pandas as pd
import pytest
from u2algo.data import klines as K

DAY = 86_400_000
T0 = 1_672_531_200_000          # 2023-01-01 00:00 UTC


def _rows(start, n, step):
    # Binance kline row: [open_t, o, h, l, c, v, close_t, ...]
    return [[start + k * step, "1", "2", "0.5", "1.5", "10", start + (k + 1) * step - 1] for k in range(n)]


def test_month_keys():
    assert K.month_keys(T0, T0 + 40 * DAY) == ["2023-01", "2023-02"]


def test_load_fetches_pages_and_caches(tmp_path, monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        n = min(1500, (end + 1 - start) // DAY)
        return _rows(start, n, DAY)

    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 400 * DAY)
    df = K.load("BTCUSDT", "1d", T0, T0 + 59 * DAY, cache_root=tmp_path)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.name == "t" and df.index[0] == T0 and len(df) == 59
    assert (tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet").exists()
    n_calls = len(calls)
    df2 = K.load("BTCUSDT", "1d", T0, T0 + 59 * DAY, cache_root=tmp_path, fetch=False)
    assert len(calls) == n_calls and df2.equals(df)


def test_load_drops_unclosed_bars(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "_http_get_json", lambda url: _rows(T0, 3, DAY))
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 2 * DAY + 5)      # 3rd bar still open
    df = K.load("BTCUSDT", "1d", T0, T0 + 3 * DAY, cache_root=tmp_path)
    assert len(df) == 2
    assert not (tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet").exists()   # current month never cached
```

`tests/test_smc_smoke.py`:

```python
import numpy as np
import pandas as pd
from u2algo.smc.luxalgo import LuxConfig, analyze


def test_analyze_runs_on_random_walk():
    rng = np.random.default_rng(0)
    c = 100 + np.cumsum(rng.normal(0, 1, 2000))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.5, 2000)
    l = np.minimum(o, c) - rng.uniform(0, 0.5, 2000)
    df = pd.DataFrame({"open": o, "high": h, "low": l, "close": c},
                      index=pd.Index(np.arange(2000, dtype=np.int64) * 900_000, name="t"))
    res = analyze(df, LuxConfig())
    assert len(res.breaks) > 0 and len(res.swing_obs) + len(res.internal_obs) > 0
```

- [ ] **Step 3:** run `.venv/Scripts/python -m pytest tests/test_klines.py tests/test_smc_smoke.py -q` → FAIL (module missing).
- [ ] **Step 4: implement** `klines.py`: `_http_get_json(url)` = `json.load(urllib.request.urlopen(url, timeout=30))` with 5 retries (sleep 1, 2, 4, 8, 16 s on `URLError`/HTTP 429/5xx); `_now_ms()` = `int(time.time()*1000)`; per month in `month_keys`: if the month file exists and `fetch` is irrelevant → read it; else if `fetch` → page `startTime`/`endTime=month_end-1`/`limit=1500`, advance by last open + TF_MS, sleep 0.12 s between pages; keep rows with `close_t < _now_ms()`; write the month file only if `month_end <= _now_ms()`; if not `fetch` and file missing → skip month. Concatenate, dedupe on `t`, sort, slice `[start_ms, end_ms)`. `legacy_csv.py` as specified. Copy `luxalgo.py`.
- [ ] **Step 5:** tests PASS. **Step 6:** commit `feat: scaffold, vendored SMC port, kline cache, Kronos submodule`.

---

### Task 2: Vendored legacy evaluators + golden fixtures

**Files:**
- Create: `u2algo/legacy/__init__.py`, `u2algo/legacy/ict_sweep_eval.py`, `u2algo/legacy/ict_pin_fvg_eval.py` (copies of `C:\tmp\wt-mpa-wick\scripts\ict_sweep_eval.py` and `...\ict_pin_fvg_eval.py`; ONLY change: imports → `from u2algo.smc.luxalgo import ...` and `from u2algo.legacy.ict_sweep_eval import ...`; remove the `sys.path` hack; logic byte-identical otherwise), `tests/test_legacy_sweep_eval.py`, `tests/test_legacy_pin_fvg_eval.py` (copies of `C:\tmp\wt-mpa-wick\tests\test_ict_sweep_eval.py` / `test_ict_pin_fvg_eval.py` with imports adapted), `scripts/make_golden.py`, `tests/data/{SOLUSDT,XRPUSDT}_{5m,15m,1h,4h,1d}.parquet`, `tests/golden/{wick_4h,sweep_1h,pin_fvg_touch,pin_fvg_ce}__{SOLUSDT,XRPUSDT}.json`, `tests/test_golden_fixtures.py`

**Interfaces:**
- Produces: golden JSON = `{"recipe": str, "symbol": str, "entry_tf": "15m"|"5m", "trades": [{"open_t": int, "dir": int, "entry": float, "sl": float, "tp1": float, "tp2": float|null, "r": float, "why": str, "close_i_t": int}], "funnel": {str: int}}` (`tp2` null when NaN; `close_i_t` = open time of the closing bar). Slices: 5m/15m `2026-03-01 → 2026-07-01`, 1h/4h `2026-01-01 → 2026-07-01`, 1d `2025-06-01 → 2026-07-01` (ms bounds), read from `C:/tmp/ict_cache` via `load_legacy(cache, symbol, interval, start_ms, end_ms)` with those bounds (without bounds SOLUSDT raises `ValueError`: the cache holds two fetch ranges per interval for it; only the long one covers the slices).
- Golden runs (exactly the legacy calls): `wick_4h` = legacy `simulate(build_chart(df15), "wick", Params(struct_tf="4h"), sweeps, levels, wicks, bias)` with `bias` built as in legacy `main`; `sweep_1h` = same with `"sweep", Params(struct_tf="1h")`; `pin_fvg_touch` / `pin_fvg_ce` = legacy pin `prepare(df1h, df15, df5)` then `simulate(b5, setups, obs15, t15, "touch"|"ce")`. No open-time filter (all trades).

- [ ] **Step 1:** copy the evaluators + their tests, fix imports; run `pytest tests/test_legacy_*.py -q` → the 45 legacy tests PASS (they passed in efloud-bot).
- [ ] **Step 2:** write `scripts/make_golden.py` (argument `--cache C:/tmp/ict_cache`), writing the parquet slices and golden JSONs; run it; inspect that every golden has ≥ 1 trade for at least one of the two symbols per recipe (print counts; if a recipe has 0 trades on both symbols, widen the 5m/15m slice start to `2025-12-01` for all and re-run — record the final bounds in the script's docstring).
- [ ] **Step 3:** `tests/test_golden_fixtures.py` re-runs the legacy calls on `tests/data` and asserts equality with the stored JSON (guards the fixtures themselves):

```python
import json
from pathlib import Path
import pytest
from scripts.make_golden import RECIPES, SYMBOLS, run_legacy

GOLD = Path(__file__).parent / "golden"


@pytest.mark.parametrize("recipe", RECIPES)
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_golden_reproducible(recipe, symbol):
    want = json.loads((GOLD / f"{recipe}__{symbol}.json").read_text())
    got = run_legacy(recipe, symbol, Path(__file__).parent / "data")
    assert got == want
```

(`scripts/__init__.py` empty so `scripts.make_golden` imports.) **Step 4:** PASS. **Step 5:** commit `test: vendored legacy evaluators + golden trade fixtures`.

---

### Task 3: Recipe schema, parts, generic engine, ported recipes (characterization = legacy)

**Files:**
- Create: `u2algo/recipe.py`, `u2algo/parts/__init__.py`, `u2algo/parts/trigger.py`, `u2algo/parts/structure.py`, `u2algo/parts/entry.py`, `u2algo/parts/sl.py`, `u2algo/parts/tp.py`, `u2algo/parts/filters.py`, `u2algo/engine/__init__.py`, `u2algo/engine/chart.py`, `u2algo/engine/positions.py`, `u2algo/engine/core.py`, `recipes/wick_4h.yaml`, `recipes/sweep_1h.yaml`, `recipes/pin_fvg_touch.yaml`, `recipes/pin_fvg_ce.yaml`
- Test: `tests/test_recipe.py`, `tests/test_engine_characterization.py`, `tests/test_engine_lifecycle.py`, `tests/test_lookahead.py`, `tests/test_entry_tfs.py`

**Interfaces:**
- Consumes: `u2algo.legacy.*` helpers may be imported by parts (e.g. `leg_changes`, `swing_trend`, `htf_sweeps`, `htf_wicks`, `pin_bars`, `fvg_displacement`, `pick_targets`, `tp_ob_bb`, `pine_fvg_threshold`, `keep_fvg`, `find_choch`) — reuse, do not re-implement.
- Produces:
  - `u2algo.recipe.Recipe` (frozen dataclass tree mirroring the YAML below); `load_recipe(path: Path) -> Recipe` (raises `ValueError` listing every unknown/missing key or invalid enum); `recipe_hash(r: Recipe) -> str` (sha256 of canonical JSON, 12 hex chars); `diff_recipes(a: Recipe, b: Recipe) -> list[tuple[str, object, object]]` (dotted path, a value, b value; sorted by path).
  - `u2algo.engine.core.RunConfig(entry_tf: str, costs: str = "fills", fill_rule: str = "through")`.
  - `u2algo.engine.core.run_symbol(recipe: Recipe, cfg: RunConfig, data: dict[str, pd.DataFrame]) -> SymbolResult` where `data` keys are interval strings (`"3m"`, `"5m"`, `"15m"`, `"1h"`, `"4h"`, `"1d"` as needed) and `SymbolResult(trades: list[Trade], funnel: dict[str, int])`.
  - `u2algo.engine.positions.Trade` dataclass: `symbol: str, dir: int, open_t: int, close_t: int, entry: float, sl: float, tp1: float, tp2: float, r: float, why: str, legs: list[tuple[float, str]]` (`legs` = (weight, "maker"|"taker") per exit leg; e.g. TP1 then BE → `[(0.5,"maker"),(0.5,"taker")]`), `src: str`.
  - `u2algo.recipe.Lifecycle` — frozen dataclass for the YAML `lifecycle:` block, same field names: `expiry_h: float, max_hold_h: float, tp1_close_pct: float, move_sl_to_be: bool, max_pending: int` (`Recipe.lifecycle: Lifecycle`).
  - `u2algo.engine.positions.Position(dir: int, entry: float, sl: float, tp1: float, tp2: float, open_t: int)` — mutable dataclass, port of legacy `Pos` without `open_i`/`src`/`close_i` (the caller knows the bar index). `tp2 = math.nan` means single target. `__post_init__` sets the state: `risk = abs(entry - sl)`, `sl_now = sl`, `tp1_hit = False`, `r: float | None = None`, `why = ""`.
  - `u2algo.engine.positions.step(pos: Position, high: float, low: float, close: float, t: int, fill_bar: bool, lc: Lifecycle, fill_rule: str) -> bool` — one closed entry-TF bar of an open position. Port of legacy `position_step`, with `Params.tp1_close_pct / move_sl_to_be / max_hold_hours` read from `lc.tp1_close_pct / move_sl_to_be / max_hold_h`. Order and arithmetic are the legacy ones, so `r` is bit-identical: (1) stop at `sl_now`, always on touch → `SL`, or `BE` if `tp1_hit and move_sl_to_be`; (2) `fill_bar` → return False; (3) TP1: single target → close `TP1`, else `tp1_hit = True` and `sl_now = entry if move_sl_to_be else sl`; (4) TP2 → `TP2`; (5) `t - open_t >= max_hold_h * 3_600_000` → `MAX_HOLD` at `close`. TP1/TP2 use `fill_rule` (`touch`: `>=` / `<=`; `through`: `>` / `<`). Returns True when the position closed, with `pos.r` and `pos.why` set. `run_symbol` calls it for every bar of the open position (`fill_bar=True` on the fill bar) and reads `pos.tp1_hit` to build `Trade.legs`.
  - `u2algo.engine.core.required_intervals(recipe: Recipe, entry_tf: str) -> list[str]`.

Recipe YAML (all keys required unless marked optional; enums exhaustive):

```yaml
name: wick_4h
trigger:                 # kind: htf_wick | htf_sweep | pin_sweep
  kind: htf_wick
  tf: 4h                 # htf_wick/htf_sweep: event TF; pin_sweep: pin TF (1h)
  swing_len: 5
  wait_bars: 6           # htf_wick only
  body_max: 0.40         # htf_wick, pin_sweep
  wick_mult: 1.5         # htf_wick, pin_sweep
  wick_min: 0.40         # htf_wick, pin_sweep
  sweep_tf: null         # pin_sweep: TF of the sweep inside the pin ("15m"; null → entry TF)
  disp_bars: null        # pin_sweep: FVG-displacement window (4)
structure:               # kind: none | choch   (choch is searched on the entry TF)
  kind: none
  window_h: null         # choch: hours after activation to find the CHoCH
entry:                   # zone: break_window_ob_bb (wick) | choch_ob (sweep) | pre_choch_fvg (pin)
  zone: break_window_ob_bb
  price: touch           # touch | ce
sl:                      # anchor: min_ext_zone | ext | level
  anchor: min_ext_zone
  buffer_pct: null       # one of buffer_pct / buffer_atr must be set
  buffer_atr: 0.5
tp:                      # pick: first_meeting_rr (legacy pick_targets, ≥) | nearest_strict (pin tp_ob_bb, >)
  pick: first_meeting_rr
  pool: [OB, BB, FVG]    # subset of OB, BB, FVG, HTF_LIQ, LIQ, EQ
  source_tf: entry       # entry | <interval> (pin: 15m)
  min_rr: 1.5
filters:
  bias_1d: {len: 25}     # optional; absent = no bias filter
lifecycle:
  expiry_h: 24
  max_hold_h: 36
  tp1_close_pct: 50
  move_sl_to_be: true
  max_pending: 6
```

Ported recipes (values = legacy defaults): `wick_4h` as above. `sweep_1h`: trigger `htf_sweep`, tf 1h, swing_len 5; structure `choch`, window_h 12; entry `choch_ob`, touch; sl `min_ext_zone`, buffer_pct 0.10; tp `first_meeting_rr`, pool `[OB, BB, FVG, HTF_LIQ, LIQ, EQ]`, source_tf entry, min_rr 1.5; filters bias_1d len 25; lifecycle as wick. `pin_fvg_touch` / `pin_fvg_ce`: trigger `pin_sweep`, tf 1h, swing_len 5, body_max 0.40, wick_mult 1.5, wick_min 0.40, sweep_tf 15m, disp_bars 4; structure `choch`, window_h 4; entry `pre_choch_fvg`, touch / ce; sl `ext`, buffer_pct 0.20; tp `nearest_strict`, pool `[OB, BB]`, source_tf 15m, min_rr 1.8; no filters; lifecycle expiry_h 24, max_hold_h 36, tp1 50, BE true, max_pending 6.

Behavioural mapping (port, don't redesign): the engine loop is legacy `simulate` (advance cands: fill → expiry → MISSED → BIAS_FLIP when bias filter; emit; positions one at a time, same-bar SL first, `position_step`). `htf_wick` + `break_window_ob_bb` + `min_ext_zone` + `buffer_atr` = legacy `_wick_emit`; `htf_sweep` + `choch` + `choch_ob` = legacy `_sweep_emit` (pending re-check of bias, TAKEN, CHOCH_TIMEOUT, NO_OB, SL_INVALID, NO_PULLBACK, CAP, RR_LT_MIN); `pin_sweep` + `choch` + `pre_choch_fvg` + `nearest_strict` = legacy pin `build_setups` + `_advance_pending` + `_arm` + `tp_ob_bb`. Durations convert to entry-TF bars: `expiry_bars = expiry_h·3600000 / tf_ms`, `choch_bars = window_h·3600000 / tf_ms` (legacy: sweep 15m 12 h → 48, pin 5m 4 h → 48, timeout 24 h → 96 @15m / 288 @5m). Pine chart constants stay in entry-TF bars: `LIVE_WINDOW 750`, `RECENCY 168`, `SWING_LEN 50`, `EQ_LEN 3`, wick lookback 991. Pin: `known_i` uses the entry TF ms (legacy hard-codes 5m); `sweep_tf: 15m` with entry 15m uses the same frame. Fill/TP comparisons use `cfg.fill_rule` (`touch` = legacy `<=`/`>=`; `through` = strict) — stops always touch. Trade `legs`: TP1 hit then TP2 → `[(w1,"maker"),(1-w1,"maker")]`; TP1 then BE/SL/MAX_HOLD → `[(w1,"maker"),(1-w1,"taker")]`; single-target TP1 → `[(1.0,"maker")]`; SL/MAX_HOLD before TP1 → `[(1.0,"taker")]`.

- [ ] **Step 1: failing tests.** `tests/test_engine_characterization.py`:

```python
import json
import math
from pathlib import Path
import pandas as pd
import pytest
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.recipe import load_recipe

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "golden"
DATA = ROOT / "tests" / "data"
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}


def _data(symbol, intervals):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


@pytest.mark.parametrize("name", sorted(LEGACY_TF))
@pytest.mark.parametrize("symbol", ["SOLUSDT", "XRPUSDT"])
def test_engine_equals_legacy(name, symbol):
    rec = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    res = run_symbol(rec, cfg, _data(symbol, required_intervals(rec, cfg.entry_tf)))
    want = json.loads((GOLD / f"{name}__{symbol}.json").read_text())
    got = [{"open_t": t.open_t, "dir": t.dir, "entry": t.entry, "sl": t.sl, "tp1": t.tp1,
            "tp2": None if math.isnan(t.tp2) else t.tp2, "r": t.r, "why": t.why, "close_i_t": t.close_t}
           for t in res.trades]
    assert got == want["trades"]
    for k, v in want["funnel"].items():
        assert res.funnel.get(k, 0) == v, k
```

`tests/test_recipe.py`: load each of the 4 recipes OK; unknown key `foo: 1` → `ValueError` mentioning `foo`; bad enum `entry.price: half` → `ValueError`; `recipe_hash` stable across two loads and differs when `min_rr` changes; `diff_recipes(wick_4h, sweep_1h)` contains `("trigger.kind", "htf_wick", "htf_sweep")`.
`tests/test_lookahead.py`: for each recipe at its legacy TF on SOLUSDT: run on full fixture data, and on data truncated at the entry-TF bar `k = len//2` (all intervals truncated to bars closed by `t[k] + tf_ms`); every trade of the truncated run with `close_t < t[k]` must appear identically in the full run.
`tests/test_entry_tfs.py`: every recipe runs with `entry_tf` in `("5m", "15m")` on the fixture data (3m has no fixture — covered by a synthetic 3m frame resampled from nothing: build a 3m frame by linear split of each 15m bar into 5 sub-bars with o/h/l/c chosen so that the 15m OHLC is preserved; assert the run completes and every trade has `risk > 0` and `why` in `{"SL","BE","TP1","TP2","MAX_HOLD"}`).
Lifecycle coverage (added by the Task 2 review, fix rounds 1 and 2). The real fixture slices give only short wick/sweep trades and no BE or TP1-only exit, so:
- Parametrize `test_engine_equals_legacy` over `scripts.make_golden.GOLDEN_CASES` (pairs `(name, symbol)`), not the two real symbols. This adds the price-mirrored `SOLUSDT-MIRROR` / `XRPUSDT-MIRROR` wick_4h and sweep_1h goldens, which have long trades and a TP1-only exit.
- New `tests/test_engine_lifecycle.py`, parametrized over the cases of `tests/golden/lifecycle.json` (id = `name`). Each case gives `dir, entry, sl, tp1, tp2 (null = single target), tp1_close_pct, move_sl_to_be, max_hold_h`, `bars` as `[t, high, low, close]` (`bars[0]` = fill bar) and `want {r, why, close_k}`. Replay it through the `positions.step` interface above:

  ```python
  pos = Position(c["dir"], c["entry"], c["sl"], c["tp1"], math.nan if c["tp2"] is None else c["tp2"], c["bars"][0][0])
  lc = Lifecycle(expiry_h=24, max_hold_h=c["max_hold_h"], tp1_close_pct=c["tp1_close_pct"],
                 move_sl_to_be=c["move_sl_to_be"], max_pending=6)      # expiry_h / max_pending unused by step
  close_k = next((k for k, (t, high, low, close) in enumerate(c["bars"])
                  if step(pos, high, low, close, t, k == 0, lc, "touch")), None)
  assert (pos.r, pos.why, close_k) == (c["want"]["r"], c["want"]["why"], c["want"]["close_k"])   # exact ==
  ```

  The cases cover SL, BE, TP1, TP2 and MAX_HOLD for both long and short, the fill bar checking the stop only, same-bar SL first, an exact-touch TP1 and `move_sl_to_be: false`. Every case closes on its last bar.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement parts + engine + recipes. **Step 4:** all tests PASS, and the legacy tests still PASS. **Step 5:** commit `feat: recipe engine with parts; ported recipes equal legacy trade-by-trade`.

---

### Task 4: Costs, metrics, splits + holdout mask, bootstrap, gate, ledger, feature cache, CLI, per-symbol workers

**Files:**
- Create: `u2algo/engine/costs.py`, `u2algo/engine/metrics.py`, `u2algo/engine/features.py`, `u2algo/engine/worker.py`, `u2algo/research/__init__.py`, `u2algo/research/splits.py`, `u2algo/research/bootstrap.py`, `u2algo/research/gate.py`, `u2algo/research/ledger.py`, `u2algo/__main__.py`
- Test: `tests/test_costs.py`, `tests/test_metrics_splits.py`, `tests/test_gate.py`, `tests/test_ledger.py`, `tests/test_cli.py`

**Interfaces:**
- `costs.cost_r(trade: Trade, model: str) -> float` — `flat`: `2 * 0.0006 * entry / risk`; `fills`: `entry / risk * (0.0002 + Σ w * (0.0002 if kind == "maker" else 0.0007))`. `risk = abs(entry - sl)`.
- `metrics.summarize(trades: list[Trade], model: str) -> dict` with keys `n, wins (r > 0.05), win_rate, total_r, avg_r, net_avg_r, net_total_r` (NaN when n == 0).
- `splits.SPLITS = {"search": (1672531200000, 1751328000000), "validation": (1751328000000, 1777593600000), "holdout": (1777593600000, 1794096000000)}`; `splits.KRONOS_SPLITS = {"search": (1756684800000, 1767225600000), "validation": (1767225600000, 1777593600000), "holdout": (1777593600000, 1794096000000)}`; `splits.assign(trades, uses_kronos: bool, open_holdout: bool) -> dict[str, list[Trade]]` — by `open_t`; trades outside every split dropped; holdout key present only if `open_holdout`.
- `bootstrap.diff_lower_bound(a: list[float], b: list[float], n: int = 2000, seed: int = 7, q: float = 0.05) -> float` — independent resampling of a and b, returns the q-quantile of `mean(a*) − mean(b*)`.
- `gate.decide(ch: dict, champ: dict | None, auditor: str) -> tuple[bool, list[str]]` — `ch`/`champ` = run results (§ below); returns (promote, reasons) per Global Constraints; `auditor` ∈ {"OK","WARN","BLOCK"}.
- `features.cached_analyze(df: pd.DataFrame, cfg: LuxConfig, key: str, root: Path) -> LuxResult` — pickle cache at `root / f"{key}.pkl"` where key includes symbol, interval, first/last t, cfg hash; `run_symbol` uses it when `U2ALGO_FEATURES` env (default `data/features`) is set.
- Run result JSON (`research/runs/<recipe_name>__<hash>__<tf>.json`): `{"recipe": name, "hash": h, "entry_tf": tf, "costs": "fills", "fill_rule": "through", "uses_kronos": bool, "splits": {"search": summary, "validation": summary}, "search_trades": [trade dicts], "per_symbol": {sym: {"search": summary, "validation": summary}}, "funnel": {...}}` — validation trades are NEVER written; holdout only via `--open-holdout`.
- `ledger.append(path: Path, record: dict) -> None` (JSONL, adds `ts` ISO UTC; creates dirs); `ledger.read(path) -> list[dict]`; `ledger.trial_count(path) -> int`.
- CLI (`python -m u2algo ...`): `backtest --recipe PATH --tf {3m,5m,15m} [--symbols CSV] [--costs fills|flat] [--fill-rule through|touch] [--out PATH] [--open-holdout --reason TEXT]` (spawns `python -m u2algo.engine.worker` per symbol via `subprocess`, max 4 concurrent, worker writes JSON to a temp dir, parent aggregates; `--open-holdout` appends to `research/ledger/holdout.jsonl`); `diff A.yaml B.yaml`; `gate --challenger RUN.json [--champion RUN.json] [--auditor OK|WARN|BLOCK]` (prints JSON `{"promote": bool, "reasons": [...]}`); `fetch --symbols CSV --intervals CSV --start YYYY-MM-DD --end YYYY-MM-DD`.

- [ ] **Step 1: failing tests** — `test_costs.py`: a long trade entry 100, sl 99 (risk 1), legs `[(0.5,"maker"),(0.5,"taker")]` → fills cost = `100 * (0.0002 + 0.5*0.0002 + 0.5*0.0007) = 0.065`; flat cost = `0.12`. `test_metrics_splits.py`: summarize of r = [1, -1, 0.0] → n 3, wins 1, avg 0; `assign` drops a trade at `open_t = 1794096000000`, masks holdout unless `open_holdout`; kronos split drops a trade at 2025-08-31. `test_gate.py`: (a) no champion, n 30 → promote; n 29 → not; (b) challenger search net 0.10 vs champion 0.04 → fails the +0.05 margin; (c) margin OK but validation lower → fail with reason containing "validation"; (d) auditor BLOCK → fail; (e) bootstrap: identical trade lists → lower bound < 0 → fail. `test_ledger.py`: append two records, read back, `trial_count == 2`, `ts` present. `test_cli.py`: `python -m u2algo diff recipes/wick_4h.yaml recipes/sweep_1h.yaml` exit 0 and output contains `trigger.kind`; `gate` on two hand-written run JSON files prints valid JSON.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS (whole suite). **Step 5:** commit `feat: costs, splits, gate, ledger, feature cache, CLI`.

---

### Task 5: Full data, baseline runs on 3 TFs, parity report

**Files:**
- Create: `scripts/parity_legacy.py`, `docs/reports/2026-11-09-baseline.md` (generated), `research/ledger/iterations.jsonl` (generated; tracked), `research/champions.json` (generated; tracked)

**Interfaces:**
- `research/champions.json` = `{"3m": {"recipe": path, "hash": h, "run": path} | null, "5m": ..., "15m": ...}`.

- [ ] **Step 1:** `python -m u2algo fetch --symbols <10 coins> --intervals 3m,5m,15m,1h,4h,1d --start 2022-10-01 --end 2026-11-08` (1d from 2022-06-01 for the 25-swing bias warm-up: run a second fetch for `1d` with `--start 2022-06-01`). Log bar counts per (symbol, interval) into the report.
- [ ] **Step 2 (parity):** `scripts/parity_legacy.py` runs the 4 ported recipes through `run_symbol` with `costs=flat, fill_rule=touch` on the legacy CSV cache (`load_legacy`, all 10 coins), filters trades `open_t >= 1762992000000` (2025-11-13, legacy window start) and compares pooled n / avg R / net avg R with the committed reports: Wick 4h `n 70, avg +0.130, net −0.089` (`2026-11-08-ict-sweep-eval.md`), Sweep 1h `n 256, avg +0.069, net −0.094`, Pin FVG touch `n 27, avg −0.166, net −0.319`, Pin FVG ce `n 35, avg −0.029, net −0.203`. Tolerance: n exact, avg ±0.005. A mismatch is investigated (systematic-debugging) and fixed before Step 3; the table goes into the report.
- [ ] **Step 3 (baseline):** for each ported recipe × TF in (3m, 5m, 15m): `python -m u2algo backtest --recipe recipes/<r>.yaml --tf <tf> --out research/runs/...`; append one ledger record per run `{"epoch": 0, "iteration": 0, "recipe": ..., "hash": ..., "entry_tf": ..., "splits": ..., "gate": {"promote": ..., "reasons": ...}, "rationale": "baseline port"}`; champions per TF chosen by `gate.decide` in the order wick_4h, sweep_1h, pin_fvg_ce, pin_fvg_touch (each compared with the current champion of that TF). Record wall time per run; if a 3m run exceeds 30 min, profile (`python -m cProfile -s cumtime`) and fix the hotspot before continuing.
- [ ] **Step 4:** report: parity table, 12 baseline rows (recipe × TF: search n / win / avg / net, validation n / avg / net), champions per TF, wall times. Commit `research: baseline ported recipes on 3m/5m/15m + parity`.
