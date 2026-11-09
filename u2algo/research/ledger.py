"""Append-only JSONL ledgers (``research/ledger/iterations.jsonl``, ``research/ledger/holdout.jsonl``).

Each record gets ``ts`` (ISO-8601 UTC). Non-finite floats (NaN metrics of empty splits) are stored as ``null`` so every
line is strict JSON.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path


def json_safe(obj):
    """Copy of ``obj`` with NaN / ±inf floats replaced by None (tuples become lists)."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    return obj


def append(path: Path, record: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    row = json_safe({**record, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, allow_nan=False) + "\n")


def read(path: Path) -> list[dict]:
    """All records, oldest first; [] when the ledger does not exist yet."""
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def trial_count(path: Path) -> int:
    return len(read(path))
