"""Research iteration bookkeeping (code, not an LLM): ``finish-iteration`` and ``new-epoch`` (Plan B Task 2).

``research/state.json`` = ``{"epoch": E, "iteration": I}``: the last finished iteration (I = 0 at the start of an epoch).
``finish(E, I, batch, verdicts, rationale)`` accepts only the next iteration (same epoch, I = state + 1) and, after every
input has been checked (nothing is written when one check fails):

1. gates each run of the batch JSON (``python -m u2algo batch``) with ``u2algo.research.gate.decide`` against its
   track's champion at the start of the iteration (``research/champions.json``), with the overfit-auditor verdict from
   VERDICTS.json (``{"<run path>": "OK" | "WARN" | "BLOCK"}``). The track is the entry TF, or ``<tf>-kronos`` for a
   recipe with ``filters.kronos`` (scored on other split windows: never gated against the plain TF champion; the first
   such run with search n >= 30 becomes that track's champion; the bootstrap reads the gate sidecars beside both
   Kronos run JSONs, ``gate.sidecar_path``). A run without a verdict is gated as ``OK`` only to find out whether it
   passes: if it does, the auditor never saw it and the iteration is refused;
2. per track, of the promoted runs the one with the highest search net avg R becomes champion (the first one on a tie);
3. appends one record per run to ``research/ledger/iterations.jsonl``: epoch, iteration, recipe, hash, entry_tf, costs,
   fill_rule, uses_kronos, splits (search and pooled validation, as in the run), champion (the compared champion's
   recipe name or null), auditor (verdict or null when not audited), gate {promote, reasons}, selected (became
   champion), run, recipe_path, meta (the recipe's ``meta``), rationale (path of the iteration report holding the
   orchestrator's rationale — the text lives there once, not in every ledger line);
4. updates ``research/champions.json`` (``{track: {"recipe": path, "hash": h, "run": path} | null}``; a ``<tf>-kronos``
   key appears with its first champion) for the new champions;
5. writes ``docs/reports/research/e{E}-i{I}.md`` (run table, champions, the rationale text);
6. advances the state to (E, I).

``new_epoch()`` sets ``{"epoch": E + 1, "iteration": 0}`` (spec §2.7). Paths are relative to the working directory (the
repository root). Any refused precondition raises ``Refused`` (CLI exit 2).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from u2algo.recipe import load_recipe, recipe_hash
from u2algo.research import gate, ledger
from u2algo.research.splits import recipe_uses_kronos

STATE = Path("research/state.json")
CHAMPIONS = Path("research/champions.json")
LEDGER = Path("research/ledger/iterations.jsonl")
REPORTS = Path("docs/reports/research")


class Refused(ValueError):
    """A precondition of ``finish`` / ``new_epoch`` failed; nothing was written."""


def track(tf: str, uses_kronos: bool) -> str:
    """The champion track of a run: its entry TF, or ``<tf>-kronos`` for a Kronos recipe (RUNBOOK "Kronos recipes")."""
    return f"{tf}-kronos" if uses_kronos else tf


def _read_json(path: Path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{what} {Path(path).as_posix()}: {e}") from None


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(ledger.json_safe(obj), indent=1, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_state(path: Path = STATE) -> dict:
    st = _read_json(path, "state")
    if not (isinstance(st, dict) and set(st) == {"epoch", "iteration"}
            and all(type(st[k]) is int and st[k] >= 0 for k in st)):
        raise Refused(f"state {Path(path).as_posix()}: expected {{\"epoch\": int, \"iteration\": int}}, got {st!r}")
    return st


def new_epoch(path: Path = STATE) -> dict:
    st = read_state(path)
    new = {"epoch": st["epoch"] + 1, "iteration": 0}
    _write_json(Path(path), new)
    return new


def _fmt(x, digits: int = 4) -> str:
    return "n/a" if x is None else f"{x:+.{digits}f}"


def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _load_inputs(batch_path: Path, verdicts_path: Path) -> tuple[list, dict, list]:
    """(batch run entries, verdicts by run path, failed batch runs)."""
    batch = _read_json(batch_path, "batch")
    entries = batch.get("runs") if isinstance(batch, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) and {"recipe", "tf", "run"} <= set(e)
                                                for e in entries):
        raise Refused(f"batch {Path(batch_path).as_posix()}: expected {{\"runs\": [{{\"recipe\", \"tf\", \"run\", ...}}]}}")
    runs = [Path(e["run"]).as_posix() for e in entries]
    if len(set(runs)) != len(runs):
        raise Refused(f"batch {Path(batch_path).as_posix()}: a run is listed twice")
    raw = _read_json(verdicts_path, "verdicts")
    if not isinstance(raw, dict):
        raise Refused(f"verdicts {Path(verdicts_path).as_posix()}: expected {{\"<run path>\": \"OK|WARN|BLOCK\"}}")
    verdicts = {Path(k).as_posix(): v for k, v in raw.items()}
    problems = []
    unknown = sorted(set(verdicts) - set(runs))
    if unknown:
        problems.append(f"run(s) not in the batch: {unknown}")
    bad = {k: v for k, v in verdicts.items() if v not in gate.AUDITOR_VERDICTS}
    if bad:
        problems.append(f"verdict(s) not in {list(gate.AUDITOR_VERDICTS)}: {bad}")
    if problems:
        raise Refused(f"verdicts {Path(verdicts_path).as_posix()}: " + "; ".join(problems))
    return entries, verdicts, batch.get("failures") or []


def _evaluate(entries: list, verdicts: dict, champions: dict) -> list[dict]:
    """One row per batch run: the run, its recipe, its track, the champion compared against and the gate decision."""
    champ_runs: dict = {}
    rows, unaudited = [], []
    for e in entries:
        path, tf = Path(e["run"]).as_posix(), e["tf"]
        run = _read_json(Path(path), "run")
        if not isinstance(run, dict) or not isinstance(run.get("splits"), dict) or "holdout" in run["splits"]:
            raise Refused(f"run {path}: not a masked run JSON (holdout runs never enter an iteration)")
        try:
            recipe = load_recipe(Path(e["recipe"]))
        except (OSError, ValueError) as err:
            raise Refused(f"recipe of run {path}: {err}") from None
        if (run.get("recipe"), run.get("hash"), run.get("entry_tf")) != (recipe.name, recipe_hash(recipe), tf):
            raise Refused(f"run {path}: recipe / hash / entry_tf {run.get('recipe')!r} / {run.get('hash')!r} / "
                          f"{run.get('entry_tf')!r} do not match {e['recipe']} now ({recipe.name!r} / "
                          f"{recipe_hash(recipe)!r} / {tf!r}): the recipe changed after the run, or the batch is stale")
        trk = track(tf, recipe_uses_kronos(recipe))
        if trk not in champ_runs:
            c = champions.get(trk)
            champ_runs[trk] = (None, None) if c is None else (_read_json(Path(c["run"]), f"champion run of {trk}"),
                                                              c["run"])
        champ, champ_path = champ_runs[trk]
        verdict = verdicts.get(path)
        try:
            promote, reasons = gate.decide(run, champ, verdict or "OK", ch_path=path, champ_path=champ_path)
        except (KeyError, TypeError, ValueError) as err:
            raise Refused(f"run {path}: not a run result ({type(err).__name__}: {err})") from None
        if promote and verdict is None:
            unaudited.append(path)
        rows.append({"entry": e, "path": path, "tf": tf, "track": trk, "run": run, "recipe": recipe,
                     "verdict": verdict, "champion": None if champ is None else champ.get("recipe"),
                     "promote": promote, "reasons": reasons, "selected": False})
    if unaudited:
        raise Refused(f"run(s) {unaudited} pass the numeric gate but have no overfit-auditor verdict in VERDICTS")
    return rows


def _select(rows: list, champions: dict) -> dict:
    """New champions: per track the promoted run with the highest search net avg R (first on a tie)."""
    new = dict(champions)
    for trk in dict.fromkeys(r["track"] for r in rows):
        best = None
        for r in rows:
            if r["track"] == trk and r["promote"] and (
                    best is None or r["run"]["splits"]["search"]["net_avg_r"] > best["run"]["splits"]["search"]["net_avg_r"]):
                best = r
        if best is not None:
            best["selected"] = True
            new[trk] = {"recipe": Path(best["entry"]["recipe"]).as_posix(), "hash": best["run"]["hash"],
                        "run": best["path"]}
    return new


def _report(epoch: int, iteration: int, batch_path: Path, rows: list, champions: dict, old: dict, rationale: str,
            failures: list) -> str:
    def cell(text: str) -> str:
        return text.replace("|", "\\|")

    lines = [f"# Research iteration e{epoch}-i{iteration}", "",
             f"Written by `python -m u2algo finish-iteration` from batch `{Path(batch_path).as_posix()}` "
             f"({len(rows)} run(s)). Gate: `u2algo.research.gate.decide` against each track's champion at the start of "
             "the iteration (track = entry TF, `<tf>-kronos` for a Kronos recipe), with the overfit-auditor verdict "
             "(`-` = not audited: the run fails the numeric gate). When several runs of a track pass, the highest "
             "search net avg R becomes champion. Validation numbers are pooled.", "",
             "## Runs", "",
             "| Recipe | Track | Search n | Search win | Search net avg R | Validation n | Validation net avg R | "
             "Verdict | Promote | Reasons |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        s, v = r["run"]["splits"]["search"], r["run"]["splits"]["validation"]
        promote = ("yes, new champion" if r["selected"] else "yes") if r["promote"] else "no"
        lines.append(f"| {r['recipe'].name} | {r['track']} | {s['n']} | {_pct(s.get('win_rate'))} | "
                     f"{_fmt(s['net_avg_r'])} | {v['n']} | {_fmt(v['net_avg_r'])} | {r['verdict'] or '-'} | {promote} | "
                     f"{cell('; '.join(r['reasons']))} |")
    if failures:
        lines += ["", "Failed batch runs (no run JSON, not gated): "
                  + ", ".join(f"{f.get('name', f.get('recipe'))} {f.get('tf')}" for f in failures)]
    lines += ["", "## Champions", "", *champion_table(champions, old, markdown=True), "",
              "## Rationale (orchestrator)", "", rationale.strip(), ""]
    return "\n".join(lines)


def champion_table(champions: dict, old: dict, markdown: bool = False) -> list[str]:
    rows = []
    for tf, c in champions.items():
        status = "new" if c != old.get(tf) else "kept"
        cols = [tf, "none" if c is None else Path(c["recipe"]).stem, "-" if c is None else c["hash"],
                "-" if c is None else c["run"], status]
        rows.append("| " + " | ".join(cols) + " |" if markdown else "  ".join(f"{x:<{w}}" for x, w in
                                                                              zip(cols, (10, 28, 13, 60, 4))).rstrip())
    head = ["| Track | Champion | Hash | Run | Status |", "|---|---|---|---|---|"] if markdown else []
    return head + rows


def finish(epoch: int, iteration: int, batch_path: Path, verdicts_path: Path, rationale_path: Path) -> dict:
    """Close iteration (epoch, iteration) — module docstring. Returns {"rows", "champions", "old", "report"}."""
    st = read_state()
    if (epoch, iteration) != (st["epoch"], st["iteration"] + 1):
        raise Refused(f"state {STATE.as_posix()} is e{st['epoch']}-i{st['iteration']}: the next iteration is "
                      f"--epoch {st['epoch']} --iteration {st['iteration'] + 1} (a new epoch starts with "
                      f"`python -m u2algo new-epoch`)")
    if any((r.get("epoch"), r.get("iteration")) == (epoch, iteration) for r in ledger.read(LEDGER)):
        raise Refused(f"{LEDGER.as_posix()} already holds records of e{epoch}-i{iteration}")
    try:
        rationale = Path(rationale_path).read_text(encoding="utf-8")
    except OSError as e:
        raise Refused(f"rationale {Path(rationale_path).as_posix()}: {e}") from None
    entries, verdicts, failures = _load_inputs(Path(batch_path), Path(verdicts_path))
    champions = _read_json(CHAMPIONS, "champions")
    if not isinstance(champions, dict):
        raise Refused(f"champions {CHAMPIONS.as_posix()}: expected {{tf: {{recipe, hash, run}} | null}}")
    rows = _evaluate(entries, verdicts, champions)
    new = _select(rows, champions)
    report = REPORTS / f"e{epoch}-i{iteration}.md"
    for r in rows:
        run, meta = r["run"], json.loads(json.dumps(r["recipe"].meta, default=str))
        ledger.append(LEDGER, {"epoch": epoch, "iteration": iteration, "recipe": run["recipe"], "hash": run["hash"],
                               "entry_tf": r["tf"], "costs": run["costs"], "fill_rule": run["fill_rule"],
                               "uses_kronos": recipe_uses_kronos(r["recipe"]),
                               "splits": run["splits"], "champion": r["champion"], "auditor": r["verdict"],
                               "gate": {"promote": r["promote"], "reasons": r["reasons"]}, "selected": r["selected"],
                               "run": r["path"], "recipe_path": Path(r["entry"]["recipe"]).as_posix(), "meta": meta,
                               "rationale": report.as_posix()})
    _write_json(CHAMPIONS, new)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(_report(epoch, iteration, Path(batch_path), rows, new, champions, rationale, failures),
                      encoding="utf-8", newline="\n")
    _write_json(STATE, {"epoch": epoch, "iteration": iteration})
    return {"rows": rows, "champions": new, "old": champions, "report": report}
