import json
from datetime import datetime, timedelta
from u2algo.research import ledger


def _strict(line):
    def no_nan(tok):
        raise ValueError(f"non-standard JSON constant {tok}")
    return json.loads(line, parse_constant=no_nan)


def test_append_read_and_trial_count(tmp_path):
    path = tmp_path / "research" / "ledger" / "iterations.jsonl"        # parent dirs are created
    first = {"recipe": "wick_4h", "hash": "abc", "splits": {"search": {"n": 3}}}
    ledger.append(path, first)
    ledger.append(path, {"recipe": "sweep_1h", "net_avg_r": float("nan")})
    rows = ledger.read(path)
    assert [r["recipe"] for r in rows] == ["wick_4h", "sweep_1h"]
    assert rows[0]["splits"] == {"search": {"n": 3}}
    assert ledger.trial_count(path) == 2
    for r in rows:
        assert datetime.fromisoformat(r["ts"]).utcoffset() == timedelta(0)
    assert "ts" not in first                                              # caller's record is not mutated
    assert rows[1]["net_avg_r"] is None                                   # NaN stored as null
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(_strict(line) for line in lines)


def test_missing_ledger_reads_empty(tmp_path):
    path = tmp_path / "none.jsonl"
    assert ledger.read(path) == [] and ledger.trial_count(path) == 0


def test_json_safe_replaces_non_finite_floats():
    out = ledger.json_safe({"a": [1.0, float("nan"), (2, float("inf"))], "b": {"c": float("-inf")}, "d": "x"})
    assert out == {"a": [1.0, None, [2, None]], "b": {"c": None}, "d": "x"}
