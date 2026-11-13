"""Promotion gate (spec §2.5, "bariz fark") — deterministic code, not an LLM; the orchestrator cannot override it.

A challenger run replaces its TF champion only if: search n >= 30; validation n >= 15; search net avg R >= champion's
+ 0.05; validation net avg R > champion's; the bootstrap (2000 resamples, seed 7) 5th percentile of (challenger -
champion) search net avg R > 0; auditor verdict != BLOCK. The bootstrap of a plain pair is paired: each resample draws
UTC weeks (of the trades' ``open_t``) with replacement and scores both runs on the same weeks, so the trades they share
cancel (controller decision 2026-11-12, docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md; before it
the two trade sets were resampled independently, which counted every shared trade twice as noise). A Kronos pair keeps
the independent resampling, because its gate sidecar carries no timestamps. From epoch 4 a plain pair also fails when
the challenger is a small nested subset cut: at most 5 % of its search trades are new (by symbol, dir, open_t) and it
removes 1-29 champion trades (controller decision 2026-11-13, docs/superpowers/specs/2026-11-13-epoch4-anti-overfit-
design.md: epoch 3's selected 5m line was such cuts stacked on one line and lost on the holdout). Without a
champion the first run with search n >= 30 becomes champion. Net = ``fills`` costs and ``through`` fills, so only such
runs are scored, and a champion must share the challenger's entry TF, cost / fill model and split table: a Kronos run
(``uses_kronos``) is scored on ``KRONOS_SPLITS``, any other on ``SPLITS`` (spec §2.1), so their search and validation
numbers cover different windows and are never compared. An undefined metric (no trades -> NaN / null) fails every
comparison it enters, except a champion's undefined validation net avg R, which counts as -inf (a champion without
validation trades does not block every challenger; controller decision, Task 5).

The bootstrap resamples each run's search net R: a plain run's from its ``search_trades``, a Kronos run's from its
gate-only sidecar ``<run dir>/private/<run stem>.gate.json`` (``research/runs-kronos/private/`` for ``batch`` runs;
``u2algo.__main__`` writes it with the run), because a Kronos run JSON masks its search trades like validation
(``u2algo.engine.metrics``). Same rules otherwise. A Kronos run (challenger, or champion when there is one) without a
matching sidecar is not promoted, with the reason (controller decision, Kronos track review, finding 1).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from u2algo.research.bootstrap import diff_lower_bound, paired_block_diff_lower_bound, week_of

SEARCH_MIN_N = 30
VALIDATION_MIN_N = 15
MARGIN_R = 0.05
MARGIN_EPS = 1e-9          # float noise at the exact +0.05 boundary counts as meeting it
GATE_COSTS = "fills"
GATE_FILL_RULE = "through"
AUDITOR_VERDICTS = ("OK", "WARN", "BLOCK")
BOOT_N, BOOT_SEED, BOOT_Q = 2000, 7, 0.05
SUBSET_NEW_FRAC, SUBSET_MIN_REMOVED = 0.05, 30   # epoch-4 nested-subset rule (spec 2026-11-13-epoch4-anti-overfit)
SIDECAR_DIR = "private"


def sidecar_path(run_path) -> Path:
    """The gate-only sidecar of the Kronos run JSON at ``run_path``: ``<run dir>/private/<run stem>.gate.json``."""
    p = Path(run_path)
    return p.parent / SIDECAR_DIR / f"{p.stem}.gate.json"


def sidecar_nets(run: dict, run_path) -> list[float]:
    """Search net R of the Kronos run ``run`` (read from ``run_path``), from its sidecar ``{run, hash, entry_tf,
    search_net_r}``; ``ValueError`` with the reason when the sidecar is missing, unreadable or not this run's."""
    if run_path is None:
        raise ValueError("Kronos run without a run path, so its gate sidecar cannot be found")
    path = sidecar_path(run_path)
    try:
        side = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"Kronos run without its gate sidecar {path.as_posix()} (rerun it with `batch` / "
                         "`backtest`, which write the sidecar with the run)") from None
    except (OSError, ValueError) as e:
        raise ValueError(f"gate sidecar {path.as_posix()} is unreadable ({type(e).__name__}: {e})") from None
    side = side if isinstance(side, dict) else {}
    nets = side.get("search_net_r")
    if not (isinstance(nets, list) and all(type(x) in (int, float) for x in nets)          # bool / str are no net R
            and len(nets) == run["splits"]["search"]["n"]
            and (side.get("hash"), side.get("entry_tf")) == (run["hash"], run["entry_tf"])
            and Path(str(side.get("run"))).name == Path(run_path).name):
        raise ValueError(f"gate sidecar {path.as_posix()} does not match its run (run file, hash, entry_tf, or one "
                         "float per search trade)")
    want = run["splits"]["search"].get("net_avg_r")
    if nets and want is not None and abs(sum(nets) / len(nets) - float(want)) > 1e-9:      # stale sidecar, same n
        raise ValueError(f"gate sidecar {path.as_posix()} does not match its run (mean search net R "
                         f"{sum(nets) / len(nets):+.6f} != run {float(want):+.6f})")
    return [float(x) for x in nets]


def _num(x) -> float:
    return math.nan if x is None else float(x)


def _r(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{x:+.4f}"


def _split(run: dict, name: str) -> tuple[int, float]:
    s = run["splits"][name]
    return int(s["n"]), _num(s["net_avg_r"])


def _sidecar(run: dict, path, who: str) -> tuple[list | None, list[tuple[bool, str]]]:
    """(search net R, checks) of a Kronos run from its gate sidecar; (None, []) for any other run, whose own
    ``search_trades`` feed the bootstrap."""
    if not run.get("uses_kronos"):
        return None, []
    try:
        nets = sidecar_nets(run, path)
    except ValueError as e:
        return [], [(False, f"{who}: {e}")]
    return nets, [(True, f"{who} search net R from its gate sidecar {sidecar_path(path).as_posix()}")]


def _checks(ch: dict, champ: dict | None, auditor: str, ch_path, champ_path) -> list[tuple[bool, str]]:
    out = [(ch["costs"] == GATE_COSTS, f"costs {ch['costs']!r} (gate scores {GATE_COSTS!r} runs)"),
           (ch["fill_rule"] == GATE_FILL_RULE, f"fill_rule {ch['fill_rule']!r} (gate scores {GATE_FILL_RULE!r} runs)"),
           (auditor != "BLOCK", f"auditor verdict {auditor}")]
    s_n, s_net = _split(ch, "search")
    ok = s_n >= SEARCH_MIN_N
    out.append((ok, f"search n {s_n} {'>=' if ok else '<'} {SEARCH_MIN_N}"))
    ch_nets, side = _sidecar(ch, ch_path, "challenger")
    out += side
    if champ is None:
        return out + [(True, "no champion: the first run with enough search trades becomes champion")]
    for key in ("entry_tf", "costs", "fill_rule", "uses_kronos"):
        ok = champ[key] == ch[key]
        out.append((ok, f"champion {key} {champ[key]!r} {'==' if ok else '!='} challenger {ch[key]!r}"))
    v_n, v_net = _split(ch, "validation")
    ok = v_n >= VALIDATION_MIN_N
    out.append((ok, f"validation n {v_n} {'>=' if ok else '<'} {VALIDATION_MIN_N}"))
    _, c_s_net = _split(champ, "search")
    ok = s_net - c_s_net >= MARGIN_R - MARGIN_EPS
    out.append((ok, f"search net avg R {_r(s_net)} {'>=' if ok else '<'} champion {_r(c_s_net)} + {MARGIN_R} margin"))
    _, c_v_net = _split(champ, "validation")
    undefined = math.isnan(c_v_net)
    ok = v_net > (-math.inf if undefined else c_v_net)
    out.append((ok, f"validation net avg R {_r(v_net)} {'>' if ok else '<='} champion {_r(c_v_net)}"
                    + (" (no validation trades: counts as -inf)" if undefined else "")))
    champ_nets, side = _sidecar(champ, champ_path, "champion")
    out += side
    if ch_nets is None and champ_nets is None:                    # plain pair: paired weekly-block bootstrap
        return out + _subset_check(ch, champ) + _paired_check(ch, champ)
    lb = diff_lower_bound([t["net_r"] for t in ch["search_trades"]] if ch_nets is None else ch_nets,
                          [t["net_r"] for t in champ["search_trades"]] if champ_nets is None else champ_nets,
                          n=BOOT_N, seed=BOOT_SEED, q=BOOT_Q)
    ok = lb > 0
    out.append((ok, f"bootstrap {BOOT_Q:.0%} quantile of (challenger - champion) search net avg R {_r(lb)} "
                    f"{'>' if ok else '<='} 0"))
    return out


def _subset_check(ch: dict, champ: dict) -> list[tuple[bool, str]]:
    """Epoch-4 rule (docs/superpowers/specs/2026-11-13-epoch4-anti-overfit-design.md): a challenger whose search trades
    are at most ``SUBSET_NEW_FRAC`` new (by symbol, dir, open_t) and that removes 1 .. ``SUBSET_MIN_REMOVED`` - 1
    champion trades is a small nested subset cut and is not promoted; exit changes (nothing removed) and new families
    (mostly new trades) pass."""
    key = lambda t: (t.get("symbol"), t.get("dir"), t.get("open_t"))           # noqa: E731
    a, b = {key(t) for t in ch["search_trades"]}, {key(t) for t in champ["search_trades"]}
    new, removed = len(a - b), len(b - a)
    cut = new <= SUBSET_NEW_FRAC * len(a) and 0 < removed < SUBSET_MIN_REMOVED
    if cut:
        return [(False, f"subset cut removes {removed} champion search trades (< {SUBSET_MIN_REMOVED}) and adds {new}")]
    return [(True, f"not a subset cut of < {SUBSET_MIN_REMOVED} trades (removes {removed}, adds {new})")]


def _weeks(trades: list, who: str) -> list[int]:
    """UTC week of each trade's ``open_t``; ``ValueError`` naming ``who`` when a trade has no integer ``open_t``."""
    if not all(type(t.get("open_t")) is int for t in trades):
        raise ValueError(f"{who}: a search trade without an integer open_t, so the paired weekly-block bootstrap "
                         "cannot place it (rerun it with `batch` / `backtest`)")
    return [week_of(t["open_t"]) for t in trades]


def _paired_check(ch: dict, champ: dict) -> list[tuple[bool, str]]:
    """The bootstrap criterion of a plain pair: both runs' search trades resampled by the same draw of UTC weeks, so
    the trades they share cancel (docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md)."""
    try:
        ch_w, champ_w = _weeks(ch["search_trades"], "challenger"), _weeks(champ["search_trades"], "champion")
    except ValueError as e:
        return [(False, str(e))]
    lb = paired_block_diff_lower_bound([t["net_r"] for t in ch["search_trades"]], ch_w,
                                       [t["net_r"] for t in champ["search_trades"]], champ_w,
                                       n=BOOT_N, seed=BOOT_SEED, q=BOOT_Q)
    ok = lb > 0
    return [(ok, f"paired weekly-block bootstrap {BOOT_Q:.0%} quantile of (challenger - champion) search net avg R "
                 f"{_r(lb)} {'>' if ok else '<='} 0")]


def decide(ch: dict, champ: dict | None, auditor: str, ch_path=None, champ_path=None) -> tuple[bool, list[str]]:
    """(promote, reasons): the failed criteria when not promoted, every criterion when promoted. ``ch_path`` /
    ``champ_path``: where each run JSON was read; a Kronos run's gate sidecar is found from it (module docstring)."""
    if auditor not in AUDITOR_VERDICTS:
        raise ValueError(f"gate: unknown auditor verdict {auditor!r}; expected one of {list(AUDITOR_VERDICTS)}")
    checks = _checks(ch, champ, auditor, ch_path, champ_path)
    failed = [text for ok, text in checks if not ok]
    return (not failed), (failed or [text for _, text in checks])
