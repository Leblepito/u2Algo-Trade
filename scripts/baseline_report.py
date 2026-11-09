#!/usr/bin/env python3
"""Baseline of the four ported recipes on 3m / 5m / 15m (Plan A, Task 5, Steps 3-4).

Inputs (written by the Task 5 commands): the 12 run JSONs ``research/runs/<recipe>__<hash>__<tf>.json`` of
``python -m u2algo backtest --recipe recipes/<recipe>.yaml --tf <tf>`` (default costs ``fills``, fill rule ``through``,
10 coins, holdout masked), the CLI output of each run in ``research/runs/<recipe>__<tf>.log`` (wall time) and the parity
result ``research/holdout/legacy-parity/parity_legacy.json`` of ``python -m scripts.parity_legacy --legacy --out ...``.

Per entry TF the recipes go through ``gate.decide`` in ``ORDER`` (auditor "OK"), each against the TF's champion so far
(none at first). Outputs:
- one ledger record per run in ``research/ledger/iterations.jsonl`` (epoch 0, iteration 0, rationale "baseline port");
  a record already present for the same (epoch, iteration, recipe, hash, entry_tf) is not appended again;
- the run JSONs copied to ``docs/reports/baseline-runs/`` (versioned; ``research/runs/`` is gitignored);
- ``research/champions.json`` = ``{tf: {"recipe": path, "hash": h, "run": versioned run path} | null}``;
- the report ``docs/reports/2026-11-09-baseline.md`` (data bar counts, parity, 12 baseline rows, champions, wall times).

usage: python -m scripts.baseline_report
"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from u2algo.__main__ import DEFAULT_END, DEFAULT_START, SYMBOLS
from u2algo.data import klines
from u2algo.engine.worker import D1_WARMUP_MS
from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research import gate, ledger
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
RUNS = Path("research/runs")
LEDGER = Path("research/ledger/iterations.jsonl")
CHAMPIONS = Path("research/champions.json")
COPIES = Path("docs/reports/baseline-runs")
REPORT = Path("docs/reports/2026-11-09-baseline.md")
PARITY = Path("research/holdout/legacy-parity/parity_legacy.json")   # overlaps the holdout window: never under research/runs/
TFS = ("3m", "5m", "15m")
ORDER = ("wick_4h", "sweep_1h", "pin_fvg_ce", "pin_fvg_touch")
INTERVALS = ("3m", "5m", "15m", "1h", "4h", "1d")
AUDITOR = "OK"
EPOCH, ITERATION, RATIONALE = 0, 0, "baseline port"


def _day_ms(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


def _f(x, digits: int = 3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:+.{digits}f}"


def _pct(s: dict) -> str:
    return "n/a" if s["win_rate"] is None else f"{100 * s['win_rate']:.0f}%"


def run_path(recipe: str, tf: str) -> Path:
    return RUNS / f"{recipe}__{recipe_hash(load_recipe(Path('recipes') / f'{recipe}.yaml'))}__{tf}.json"


def wall_s(recipe: str, tf: str) -> float:
    """The backtest CLI's own timing line (``... N symbol(s) in X s -> PATH``)."""
    text = (RUNS / f"{recipe}__{tf}.log").read_text(encoding="utf-8")
    m = re.search(r"symbol\(s\) in ([0-9.]+) s ->", text)
    if m is None:
        raise ValueError(f"no timing line in {RUNS / f'{recipe}__{tf}.log'}")
    return float(m[1])


def decide_champions(runs: dict) -> tuple[dict, list[dict]]:
    """(champion recipe per TF or None, one decision row per run in gate order)."""
    champs, rows = {}, []
    for tf in TFS:
        champ = None
        for recipe in ORDER:
            run = runs[(recipe, tf)]
            promote, reasons = gate.decide(run, None if champ is None else runs[(champ, tf)], AUDITOR)
            rows.append({"recipe": recipe, "entry_tf": tf, "champion": champ, "promote": promote, "reasons": reasons})
            if promote:
                champ = recipe
        champs[tf] = champ
    return champs, rows


def append_ledger(runs: dict, rows: list[dict]) -> int:
    seen = {(r.get("epoch"), r.get("iteration"), r.get("recipe"), r.get("hash"), r.get("entry_tf"))
            for r in ledger.read(LEDGER)}
    added = 0
    for row in rows:
        run = runs[(row["recipe"], row["entry_tf"])]
        if (EPOCH, ITERATION, run["recipe"], run["hash"], run["entry_tf"]) in seen:
            continue
        ledger.append(LEDGER, {"epoch": EPOCH, "iteration": ITERATION, "recipe": run["recipe"], "hash": run["hash"],
                               "entry_tf": run["entry_tf"], "costs": run["costs"], "fill_rule": run["fill_rule"],
                               "splits": run["splits"], "champion": row["champion"], "auditor": AUDITOR,
                               "gate": {"promote": row["promote"], "reasons": row["reasons"]},
                               "run": (COPIES / run_path(row["recipe"], row["entry_tf"]).name).as_posix(),
                               "rationale": RATIONALE})
        added += 1
    return added


def data_rows() -> list[str]:
    """Bars per (symbol, interval) over the backtest window (1d from the bias warm-up), against the gap-free count."""
    start, end = _day_ms(DEFAULT_START), _day_ms(DEFAULT_END)
    rows = []
    for sym in SYMBOLS:
        cells = []
        for iv in INTERVALS:
            lo = start - D1_WARMUP_MS if iv == "1d" else start
            df = klines.load(sym, iv, lo, end)
            want = (end - lo) // TF_MS[iv]
            t = df.index.to_numpy()
            gap = int((t[1:] - t[:-1]).max() // TF_MS[iv]) if len(t) > 1 else 0
            cells.append(f"{len(df)}" + ("" if len(df) == want and gap == 1 else f" (want {want}, max gap {gap})"))
        rows.append(f"| {sym} | " + " | ".join(cells) + " |")
    return rows


def parity_rows(parity: dict) -> list[str]:
    out = ["| Recipe | Entry TF | n (engine / report) | avg R (engine / report) | net avg R (engine / report) | Result |",
           "|---|---|---|---|---|---|"]
    for recipe, p in parity["pooled"].items():
        e, r = p["engine"], p["reported"]
        out.append(f"| {recipe} | {'15m' if recipe in ('wick_4h', 'sweep_1h') else '5m'} | {e['n']} / {r['n']} | "
                   f"{_f(e['avg_r'], 4)} / {_f(r['avg_r'])} | {_f(e['net_avg_r'], 4)} / {_f(r['net_avg_r'])} | "
                   f"{'PASS' if p['pass'] else 'FAIL: ' + '; '.join(p['problems'])} |")
    return out


def per_coin_rows(parity: dict) -> list[str]:
    recipes = list(parity["per_coin"])
    out = ["| Coin | " + " | ".join(f"{r} n / avg R" for r in recipes) + " |", "|---|" + "---|" * len(recipes)]
    for sym in parity["symbols"]:
        cells = []
        for r in recipes:
            c = parity["per_coin"][r][sym]
            e, rep = c["engine"], c["reported"]
            same = e["n"] == rep["n"] and (rep["avg_r"] is None or abs(e["avg_r"] - rep["avg_r"]) <= 0.0005)
            tick = "=" if same else "MISMATCH"
            legacy = "" if "legacy_equal" not in c else ("" if c["legacy_equal"] else " legacy-diff")
            cells.append(f"{e['n']} / {_f(e['avg_r'])} {tick}{legacy}")
        out.append(f"| {sym} | " + " | ".join(cells) + " |")
    return out


def baseline_rows(runs: dict) -> list[str]:
    out = ["| Recipe | Entry TF | Search n | Search win | Search avg R | Search net avg R | Validation n | "
           "Validation avg R | Validation net avg R | Wall time (s) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for tf in TFS:
        for recipe in ORDER:
            run = runs[(recipe, tf)]
            s, v = run["splits"]["search"], run["splits"]["validation"]
            out.append(f"| {recipe} | {tf} | {s['n']} | {_pct(s)} | {_f(s['avg_r'])} | {_f(s['net_avg_r'])} | "
                       f"{v['n']} | {_f(v['avg_r'])} | {_f(v['net_avg_r'])} | {wall_s(recipe, tf):.0f} |")
    return out


def decision_rows(rows: list[dict]) -> list[str]:
    out = ["| Entry TF | Recipe | Compared with | Promote | Failed criteria (or all, when promoted) |", "|---|---|---|---|---|"]
    for row in rows:
        out.append(f"| {row['entry_tf']} | {row['recipe']} | {row['champion'] or '(none)'} | "
                   f"{'yes' if row['promote'] else 'no'} | {'; '.join(row['reasons'])} |")
    return out


def main() -> int:
    runs = {(r, tf): json.loads(run_path(r, tf).read_text(encoding="utf-8")) for tf in TFS for r in ORDER}
    for (r, tf), run in runs.items():
        assert (run["recipe"], run["entry_tf"], run["costs"], run["fill_rule"]) == (r, tf, "fills", "through"), (r, tf)
        assert "holdout" not in run["splits"], f"{r} {tf}: holdout must stay masked"
    parity = json.loads(PARITY.read_text(encoding="utf-8"))
    champs, rows = decide_champions(runs)
    COPIES.mkdir(parents=True, exist_ok=True)
    for (r, tf) in runs:
        shutil.copyfile(run_path(r, tf), COPIES / run_path(r, tf).name)
    added = append_ledger(runs, rows)
    champions = {tf: None if champs[tf] is None else
                 {"recipe": f"recipes/{champs[tf]}.yaml", "hash": runs[(champs[tf], tf)]["hash"],
                  "run": (COPIES / run_path(champs[tf], tf).name).as_posix()} for tf in TFS}
    CHAMPIONS.parent.mkdir(parents=True, exist_ok=True)
    CHAMPIONS.write_text(json.dumps(champions, indent=1) + "\n", encoding="utf-8", newline="\n")
    total = sum(wall_s(r, tf) for (r, tf) in runs)
    lines = [
        "# Baseline: ported recipes on 3m / 5m / 15m + legacy parity (Plan A, Task 5)", "",
        "Generated by `python -m scripts.baseline_report` from the run JSONs of `python -m u2algo backtest` "
        "(copies in `docs/reports/baseline-runs/`) and `python -m scripts.parity_legacy --legacy`.", "",
        f"- Coins: {', '.join(SYMBOLS)} (Binance USD-M perps).",
        f"- Data window loaded: {DEFAULT_START} -> {DEFAULT_END} UTC (end exclusive); 1d from {DEFAULT_START} minus "
        f"{D1_WARMUP_MS // 86_400_000} days for the 25-swing bias warm-up.",
        "- Splits (by trade open time): search 2023-01-01 -> 2025-07-01, validation 2025-07-01 -> 2026-05-01; "
        "holdout 2026-05-01 -> 2026-11-08 **masked** (no `--open-holdout` run was made).",
        "- Baseline runs: costs `fills` (maker 0.02 % entries and TP fills; taker 0.05 % + 0.02 % slippage for SL / BE / "
        "MAX_HOLD), fill rule `through` (limits and TPs need a trade-through, stops trigger on touch). "
        "Net = gross R - cost in R.",
        "- Gate: `gate.decide`, auditor OK, per entry TF in the order wick_4h, sweep_1h, pin_fvg_ce, pin_fvg_touch, "
        "each against the TF's champion so far.", "",
        "## Data (bars per symbol and interval)", "",
        "Monthly parquet cache (`data/cache`, 2022-06 .. 2026-10 complete months) plus 2026-11-01 .. 07 fetched live. "
        "A cell shows `want` and the largest gap (in bars) only when the count is not the gap-free count.", "",
        "| Symbol | " + " | ".join(INTERVALS) + " |", "|---|" + "---|" * len(INTERVALS), *data_rows(), "",
        "## Parity with the committed legacy reports", "",
        "`scripts/parity_legacy.py`: `run_symbol` with costs `flat` (0.06 % per side), fill rule `touch`, on the legacy "
        "CSV cache `C:/tmp/ict_cache` (`load_legacy`) with the exact frames the legacy `main()` read (window "
        "2025-11-13 -> 2026-11-08; fetch starts: 15m / 5m 10 days, 1h / 4h 60 days, 1d 200 days before), trades with "
        "`open_t >= 1762992000000`. Tolerance: n exact, avg R and net avg R within 0.005. Reports: efloud-bot "
        "`docs/superpowers/reports/2026-11-08-ict-sweep-eval.md` (wick, sweep) and `2026-11-08-pin-sweep-fvg-eval.md` "
        "(pin).", "", *parity_rows(parity), "",
        f"Per coin (engine vs the reports' per-coin tables; `=` = same n and avg R to 3 decimals). With `--legacy` the "
        f"vendored legacy evaluators were also re-run on the same frames: every (recipe, coin) trade list is identical "
        f"to the engine's, trade by trade (all trades, before the open-time filter). Parity wall time "
        f"{parity['wall_s']:.0f} s.", "", *per_coin_rows(parity), "",
        "## Baseline (search and validation; costs fills, fill rule through)", "",
        "Wall time = the backtest CLI's own timing (10 coins, 4 worker processes; includes loading, the live fetch of "
        "2026-11 and, for the first run on each entry TF, the cold LuxAlgo feature-cache pass).", "",
        *baseline_rows(runs), "", f"Total wall time of the 12 runs: {total:.0f} s.", "",
        "## Gate decisions and champions", "", *decision_rows(rows), "",
        "Champions (`research/champions.json`):", "",
        *[f"- {tf}: " + ("none" if champions[tf] is None else
                         f"`{champions[tf]['recipe']}` (hash `{champions[tf]['hash']}`, run `{champions[tf]['run']}`)")
          for tf in TFS], "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"ledger: {added} record(s) appended to {LEDGER.as_posix()}; champions: "
          + ", ".join(f"{tf} {champs[tf]}" for tf in TFS) + f"; report {REPORT.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
