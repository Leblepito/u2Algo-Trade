"""The executor's sqlite store (default ``state/exec.sqlite``): its trades, every order it creates, and the UTC days.

- ``trades``: one row per ARMED handled, ``id`` = its event id (``u2algo.runner.state.event_id(symbol, "ARMED", t,
  dir)``). The plan's columns come first (``entry_cid, qty, entry, sl, tp1, tp2``: the entry order and the prices sent,
  on the tick, ``tp2`` NULL for a single target; ``filled_qty``: the entry's fill as last seen; ``opened_at`` /
  ``closed_at``: ms when the executor first saw the fill / closed the record; ``pnl_usdt``: realized, set on close).
  Then ``limit_px`` (the ARMED limit as the engine gave it: a CANCELLED names its trade by ARMED id and this limit),
  ``armed_t`` (the ARMED's ``t``, the open ms of its bar: the entry's expiry backstop runs from it), ``created_at``
  (ms the ARMED was handled), ``note`` (why a trade was skipped, or how a closure was valued) and ``flat_at`` (ms of a
  flat position read that the trade's own exit fills do not explain, NULL once the position reads again: the closure
  is booked only on a flat read some time later) and ``naked_at`` (ms since which no stop of the trade stands for its
  whole position, NULL while one does: at ``UNPROTECTED_CLOSE_S`` the executor closes it at market). ``status``:
  ``resting`` (entry working, nothing filled) → ``open`` (a fill) → ``tp1`` → ``closed``; ``resting`` → ``cancelled``;
  ``skipped``.
- ``orders``: every order the executor creates, written before it is sent. ``cid`` = ``client_id(trade id, leg)`` for
  the first order of a leg and ``client_id(f"{trade id}#{n}", leg)`` for its n-th replacement, so a client id names
  one order for good (``Exchange``). ``active``: the executor wants it on the book (the orphan sweep leaves it alone);
  ``sent``: a request for it has gone out and may have placed it (look it up before sending it again; set back to 0
  on a definite refusal); ``unknown_at``: ms of a send whose outcome the exchange left unknown (``OutcomeUnknown``).
- ``days``: ``start_balance`` (the wallet balance at the day's first wake), ``realized`` (the PnL of the trades closed
  that day, as last summed), ``halted_at`` (ms the kill switch fired, NULL otherwise).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable, Optional

from u2algo.exec.exchange import client_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, dir INTEGER NOT NULL,
                                   status TEXT NOT NULL, entry_cid TEXT, qty REAL, entry REAL, sl REAL, tp1 REAL,
                                   tp2 REAL, filled_qty REAL NOT NULL DEFAULT 0, opened_at INTEGER,
                                   closed_at INTEGER, pnl_usdt REAL, limit_px REAL NOT NULL,
                                   armed_t INTEGER NOT NULL, created_at INTEGER NOT NULL, note TEXT,
                                   flat_at INTEGER, naked_at INTEGER);
CREATE TABLE IF NOT EXISTS orders (cid TEXT PRIMARY KEY, trade_id TEXT NOT NULL, leg TEXT NOT NULL, side TEXT NOT NULL,
                                   qty REAL NOT NULL, price REAL, active INTEGER NOT NULL DEFAULT 1,
                                   sent INTEGER NOT NULL DEFAULT 0, unknown_at INTEGER);
CREATE TABLE IF NOT EXISTS days (utc_day TEXT PRIMARY KEY, start_balance REAL NOT NULL,
                                 realized REAL NOT NULL DEFAULT 0, halted_at INTEGER);
"""
DEFAULT_PATH = Path("state/exec.sqlite")        # under the runner's working directory
TRADE_FIELDS = frozenset({"status", "filled_qty", "opened_at", "closed_at", "pnl_usdt", "note", "flat_at",
                          "naked_at"})
ORDER_FIELDS = frozenset({"active", "sent", "unknown_at"})
DAY_FIELDS = frozenset({"realized", "halted_at"})


def _set(fields: dict, allowed: frozenset) -> str:
    bad = set(fields) - allowed
    if bad or not fields:
        raise ValueError(f"cannot set {sorted(bad) or 'nothing'}; settable: {sorted(allowed)}")
    return ", ".join(f"{k} = ?" for k in fields)


class ExecStore:
    def __init__(self, path=DEFAULT_PATH):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        try:
            self._upgrade()
        except Exception:
            self.db.close()
            raise

    def _upgrade(self) -> None:
        """A state file written before a column was added (``CREATE TABLE IF NOT EXISTS`` leaves its tables as they
        are) gets that column: NULL or its default, and ``armed_t`` from the trade id (``symbol:ARMED:t:dir``, the
        ARMED's ``t``). A file missing any other required column is refused (``RuntimeError``)."""
        want = sqlite3.connect(":memory:")
        want.executescript(SCHEMA)
        with self.db:
            for table in ("trades", "orders", "days"):
                have = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
                for _, name, type_, notnull, default, _ in want.execute(f"PRAGMA table_info({table})").fetchall():
                    if name in have:
                        continue
                    if notnull and default is None and name != "armed_t":
                        want.close()
                        raise RuntimeError(f"state file: {table} has no column {name}, which cannot be filled in; "
                                           f"move the file aside (its open orders are swept, positions alerted)")
                    keep = f" NOT NULL DEFAULT {default}" if notnull and default is not None else (
                        f" DEFAULT {default}" if default is not None else "")
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {type_}{keep}")
                    if name == "armed_t":
                        for (tid,) in self.db.execute("SELECT id FROM trades").fetchall():
                            self.db.execute("UPDATE trades SET armed_t = ? WHERE id = ?", (int(tid.split(":")[2]), tid))
        want.close()

    def close(self) -> None:
        self.db.close()

    # --- trades ------------------------------------------------------------------------------------------------------

    def trade(self, trade_id: str) -> Optional[dict]:
        row = self.db.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
        return None if row is None else dict(row)

    def trades(self, statuses: Iterable[str]) -> list[dict]:
        st = tuple(statuses)
        rows = self.db.execute(f"SELECT * FROM trades WHERE status IN ({', '.join('?' * len(st))}) ORDER BY rowid", st)
        return [dict(r) for r in rows]

    def skip(self, trade_id: str, symbol: str, dir: int, limit_px: float, armed_t: int, now: int,
             reason: str) -> None:
        with self.db:
            self.db.execute("INSERT INTO trades (id, symbol, dir, status, limit_px, armed_t, created_at, note) "
                            "VALUES (?, ?, ?, 'skipped', ?, ?, ?, ?)",
                            (trade_id, symbol, dir, limit_px, armed_t, now, reason))

    def open_trade(self, trade_id: str, symbol: str, dir: int, qty: float, entry: float, sl: float, tp1: float,
                   tp2: Optional[float], limit_px: float, armed_t: int, now: int) -> dict:
        """Record a ``resting`` trade and its entry order (buy for a long) in one transaction; the entry order row."""
        with self.db:
            self.db.execute("INSERT INTO trades (id, symbol, dir, status, qty, entry, sl, tp1, tp2, limit_px, "
                            "armed_t, created_at) VALUES (?, ?, ?, 'resting', ?, ?, ?, ?, ?, ?, ?, ?)",
                            (trade_id, symbol, dir, qty, entry, sl, tp1, tp2, limit_px, armed_t, now))
            o = self._add_order(trade_id, "e", "buy" if dir == 1 else "sell", qty, entry)
            self.db.execute("UPDATE trades SET entry_cid = ? WHERE id = ?", (o["cid"], trade_id))
        return o

    def set_trade(self, trade_id: str, **fields) -> None:
        with self.db:
            self.db.execute(f"UPDATE trades SET {_set(fields, TRADE_FIELDS)} WHERE id = ?",
                            (*fields.values(), trade_id))

    def symbols(self) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT DISTINCT symbol FROM trades")}

    def realized(self, start_ms: int, end_ms: int) -> float:
        """The PnL of the trades closed in [start_ms, end_ms)."""
        return float(self.db.execute("SELECT COALESCE(SUM(pnl_usdt), 0) FROM trades WHERE status = 'closed' AND "
                                     "closed_at >= ? AND closed_at < ?", (start_ms, end_ms)).fetchone()[0])

    # --- orders ------------------------------------------------------------------------------------------------------

    def _add_order(self, trade_id: str, leg: str, side: str, qty: float, price: Optional[float]) -> dict:
        n = self.db.execute("SELECT COUNT(*) FROM orders WHERE trade_id = ? AND leg = ?", (trade_id, leg)).fetchone()[0]
        cid = client_id(trade_id if n == 0 else f"{trade_id}#{n}", leg)
        self.db.execute("INSERT INTO orders (cid, trade_id, leg, side, qty, price) VALUES (?, ?, ?, ?, ?, ?)",
                        (cid, trade_id, leg, side, qty, price))
        return {"cid": cid, "trade_id": trade_id, "leg": leg, "side": side, "qty": qty, "price": price, "active": 1,
                "sent": 0, "unknown_at": None}

    def add_order(self, trade_id: str, leg: str, side: str, qty: float, price: Optional[float]) -> dict:
        """A new active order of ``leg`` under a client id never used before; its row."""
        with self.db:
            return self._add_order(trade_id, leg, side, qty, price)

    def orders(self, trade_id: str, legs: Optional[Iterable[str]] = None, active_only: bool = False) -> list[dict]:
        """The trade's orders (of ``legs``), oldest first."""
        sql, args = "SELECT * FROM orders WHERE trade_id = ?", [trade_id]
        if legs is not None:
            legs = tuple(legs)
            sql += f" AND leg IN ({', '.join('?' * len(legs))})"
            args += legs
        if active_only:
            sql += " AND active = 1"
        return [dict(r) for r in self.db.execute(sql + " ORDER BY rowid", args)]

    def set_order(self, cid: str, **fields) -> None:
        with self.db:
            self.db.execute(f"UPDATE orders SET {_set(fields, ORDER_FIELDS)} WHERE cid = ?", (*fields.values(), cid))

    def active_cids(self) -> set[str]:
        return {r[0] for r in self.db.execute("SELECT cid FROM orders WHERE active = 1")}

    # --- days --------------------------------------------------------------------------------------------------------

    def day(self, utc_day: str) -> Optional[dict]:
        row = self.db.execute("SELECT * FROM days WHERE utc_day = ?", (utc_day,)).fetchone()
        return None if row is None else dict(row)

    def start_day(self, utc_day: str, start_balance: float) -> dict:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO days (utc_day, start_balance) VALUES (?, ?)",
                            (utc_day, start_balance))
        return self.day(utc_day)

    def set_day(self, utc_day: str, **fields) -> None:
        with self.db:
            self.db.execute(f"UPDATE days SET {_set(fields, DAY_FIELDS)} WHERE utc_day = ?",
                            (*fields.values(), utc_day))
