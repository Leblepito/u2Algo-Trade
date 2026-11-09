"""Promotion gate (spec §2.5, "bariz fark") — deterministic code, not an LLM; the orchestrator cannot override it.

A challenger run replaces its TF champion only if: search n >= 30; validation n >= 15; search net avg R >= champion's
+ 0.05; validation net avg R > champion's; the bootstrap (2000 resamples, seed 7, each trade set resampled
independently) 5th percentile of (challenger - champion) search net avg R > 0; auditor verdict != BLOCK. Without a
champion the first run with search n >= 30 becomes champion. Net = ``fills`` costs and ``through`` fills, so only such
runs are scored, and a champion must share the challenger's entry TF, cost / fill model and split table: a Kronos run
(``uses_kronos``) is scored on ``KRONOS_SPLITS``, any other on ``SPLITS`` (spec §2.1), so their search and validation
numbers cover different windows and are never compared. An undefined metric (no trades -> NaN / null) fails every
comparison it enters, except a champion's undefined validation net avg R, which counts as -inf (a champion without
validation trades does not block every challenger; controller decision, Task 5).
"""
from __future__ import annotations

import math

from u2algo.research.bootstrap import diff_lower_bound

SEARCH_MIN_N = 30
VALIDATION_MIN_N = 15
MARGIN_R = 0.05
MARGIN_EPS = 1e-9          # float noise at the exact +0.05 boundary counts as meeting it
GATE_COSTS = "fills"
GATE_FILL_RULE = "through"
AUDITOR_VERDICTS = ("OK", "WARN", "BLOCK")
BOOT_N, BOOT_SEED, BOOT_Q = 2000, 7, 0.05


def _num(x) -> float:
    return math.nan if x is None else float(x)


def _r(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{x:+.4f}"


def _split(run: dict, name: str) -> tuple[int, float]:
    s = run["splits"][name]
    return int(s["n"]), _num(s["net_avg_r"])


def _checks(ch: dict, champ: dict | None, auditor: str) -> list[tuple[bool, str]]:
    out = [(ch["costs"] == GATE_COSTS, f"costs {ch['costs']!r} (gate scores {GATE_COSTS!r} runs)"),
           (ch["fill_rule"] == GATE_FILL_RULE, f"fill_rule {ch['fill_rule']!r} (gate scores {GATE_FILL_RULE!r} runs)"),
           (auditor != "BLOCK", f"auditor verdict {auditor}")]
    s_n, s_net = _split(ch, "search")
    ok = s_n >= SEARCH_MIN_N
    out.append((ok, f"search n {s_n} {'>=' if ok else '<'} {SEARCH_MIN_N}"))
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
    lb = diff_lower_bound([t["net_r"] for t in ch["search_trades"]], [t["net_r"] for t in champ["search_trades"]],
                          n=BOOT_N, seed=BOOT_SEED, q=BOOT_Q)
    ok = lb > 0
    out.append((ok, f"bootstrap {BOOT_Q:.0%} quantile of (challenger - champion) search net avg R {_r(lb)} "
                    f"{'>' if ok else '<='} 0"))
    return out


def decide(ch: dict, champ: dict | None, auditor: str) -> tuple[bool, list[str]]:
    """(promote, reasons): the failed criteria when not promoted, every criterion when promoted."""
    if auditor not in AUDITOR_VERDICTS:
        raise ValueError(f"gate: unknown auditor verdict {auditor!r}; expected one of {list(AUDITOR_VERDICTS)}")
    checks = _checks(ch, champ, auditor)
    failed = [text for ok, text in checks if not ok]
    return (not failed), (failed or [text for _, text in checks])
