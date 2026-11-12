"""The paper runner's sqlite store (default ``state/paper.sqlite``).

- ``events(id TEXT PRIMARY KEY, symbol, kind, t, payload JSON)``: every event recorded, ``id`` = ``id_of`` =
  ``f"{symbol}:{kind}:{t}:{dir}"`` (``event_id``; a ``CANCELLED`` + ``f":{armed_t}:{limit}"``), ``payload`` = the
  whole event dict (``u2algo.runner.paper``).
- ``positions(id TEXT PRIMARY KEY, symbol, dir, open_t, entry, sl, tp1, tp2, status, r, close_t)``: the virtual
  positions projected from the events (``ARMED`` / ``CANCELLED`` project nothing;
  ``id`` = ``f"{symbol}:{open_t}:{dir}"``; ``status`` ``open`` → ``tp1`` →
  ``closed``; ``sl`` is the initial stop; ``tp2`` NULL for a single target; ``r`` / ``close_t`` once closed).
- ``marks(symbol TEXT PRIMARY KEY, t)``: the last entry bar replayed per symbol; events at or before it are never
  recorded again (the runner's watermark, ``paper.step``).
- ``handed(symbol TEXT PRIMARY KEY, event_rowid)``: ``--exec testnet`` only: the ``events`` rowid of the symbol's last
  event handed on to the executor (``u2algo.runner.__main__``); the events after it are handed on at the next wake.
  It lives here, next to the rowids it counts, so it goes with them if this file is replaced.

``record`` writes one symbol's wake in a single transaction, so a crash never leaves a half-recorded wake.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

from u2algo.research.ledger import json_safe

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, kind TEXT NOT NULL, t INTEGER NOT NULL,
                                   payload JSON NOT NULL);
CREATE TABLE IF NOT EXISTS positions (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, dir INTEGER NOT NULL,
                                      open_t INTEGER NOT NULL, entry REAL NOT NULL, sl REAL NOT NULL, tp1 REAL NOT NULL,
                                      tp2 REAL, status TEXT NOT NULL, r REAL, close_t INTEGER);
CREATE TABLE IF NOT EXISTS marks (symbol TEXT PRIMARY KEY, t INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS handed (symbol TEXT PRIMARY KEY, event_rowid INTEGER NOT NULL);
"""
POSITION_COLUMNS = ("id", "symbol", "dir", "open_t", "entry", "sl", "tp1", "tp2", "status", "r", "close_t")
DEFAULT_PATH = Path("state/paper.sqlite")        # the runner's state, under its working directory


def event_id(symbol: str, kind: str, t: int, dir: int) -> str:
    return f"{symbol}:{kind}:{t}:{dir}"


def id_of(symbol: str, e: dict) -> str:
    """The stored id of engine event ``e``: ``event_id``, a ``CANCELLED`` suffixed with ``:{armed_t}:{limit}``, since
    several limits of one direction can leave the book on the same bar (the same limit armed on two bars, or two
    limits armed on one bar); its ``ARMED`` is ``event_id(symbol, "ARMED", armed_t, dir)``."""
    eid = event_id(symbol, e["kind"], e["t"], e["dir"])
    return f"{eid}:{e['armed_t']}:{e['limit']!r}" if e["kind"] == "CANCELLED" else eid


def position_id(symbol: str, open_t: int, dir: int) -> str:
    return f"{symbol}:{open_t}:{dir}"


class Store:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def mark(self, symbol: str) -> Optional[int]:
        row = self.db.execute("SELECT t FROM marks WHERE symbol = ?", (symbol,)).fetchone()
        return None if row is None else row[0]

    def record(self, symbol: str, events: list[dict], mark: int) -> list[dict]:
        """Insert ``events`` not yet stored (by id), project them onto ``positions`` and raise the symbol's mark to
        ``mark``, in one transaction; the events actually inserted, in order."""
        added = []
        with self.db:
            for e in events:
                cur = self.db.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?)",
                                      (e["id"], symbol, e["kind"], e["t"], json.dumps(json_safe(e), allow_nan=False)))
                if cur.rowcount:
                    added.append(e)
                    self._project(symbol, e)
            self.db.execute("INSERT INTO marks VALUES (?, ?) ON CONFLICT(symbol) DO UPDATE SET t = max(t, excluded.t)",
                            (symbol, mark))
        return added

    def _project(self, symbol: str, e: dict) -> None:
        kind = e["kind"]
        if kind in ("ARMED", "CANCELLED"):          # a resting limit: no position
            return
        pid = position_id(symbol, e["open_t"], e["dir"])
        if kind == "FILLED":
            self.db.execute("INSERT OR IGNORE INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL)",
                            (pid, symbol, e["dir"], e["open_t"], e["entry"], e["sl"], e["tp1"], e["tp2"]))
        elif kind == "TP1":
            self.db.execute("UPDATE positions SET status = 'tp1' WHERE id = ? AND status = 'open'", (pid,))
        elif kind == "CLOSED":           # upsert: the trade dict carries the whole position
            self.db.execute("INSERT INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'closed', ?, ?) ON CONFLICT(id) DO "
                            "UPDATE SET status = 'closed', r = excluded.r, close_t = excluded.close_t",
                            (pid, symbol, e["dir"], e["open_t"], e["entry"], e["sl"], e["tp1"], e["tp2"], e["r"],
                             e["close_t"]))
        else:
            raise ValueError(f"unknown event kind {kind!r}")

    def events(self, symbol: Optional[str] = None) -> list[dict]:
        """Recorded event dicts in insertion order (all symbols, or one)."""
        sql, args = "SELECT payload FROM events", ()
        if symbol is not None:
            sql, args = sql + " WHERE symbol = ?", (symbol,)
        return [json.loads(p) for (p,) in self.db.execute(sql + " ORDER BY rowid", args)]

    def events_after(self, symbol: str, rowid: int) -> list[tuple[int, dict]]:
        """``(rowid, event dict)`` of the symbol's events recorded after ``rowid``, in insertion order."""
        rows = self.db.execute("SELECT rowid, payload FROM events WHERE rowid > ? AND symbol = ? ORDER BY rowid",
                               (rowid, symbol))
        return [(r, json.loads(p)) for r, p in rows]

    def last_rowid(self, symbol: str) -> int:
        """The rowid of the symbol's last recorded event, 0 without one."""
        return self.db.execute("SELECT COALESCE(MAX(rowid), 0) FROM events WHERE symbol = ?", (symbol,)).fetchone()[0]

    def handed(self, symbol: str) -> Optional[int]:
        row = self.db.execute("SELECT event_rowid FROM handed WHERE symbol = ?", (symbol,)).fetchone()
        return None if row is None else row[0]

    def set_handed(self, symbol: str, rowid: int) -> None:
        """Raise the symbol's hand-over cursor to ``rowid`` (it never moves back)."""
        with self.db:
            self.db.execute("INSERT INTO handed VALUES (?, ?) ON CONFLICT(symbol) DO UPDATE SET "
                            "event_rowid = max(event_rowid, excluded.event_rowid)", (symbol, rowid))

    def positions(self) -> list[dict]:
        """Virtual positions as dicts (``POSITION_COLUMNS``), by open time then symbol."""
        rows = self.db.execute(f"SELECT {', '.join(POSITION_COLUMNS)} FROM positions ORDER BY open_t, symbol")
        return [dict(zip(POSITION_COLUMNS, row)) for row in rows]
