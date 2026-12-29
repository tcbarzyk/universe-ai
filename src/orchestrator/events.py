"""Persistent event log: every model call and state change, for the dashboard and replay."""

from __future__ import annotations

import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    kind TEXT NOT NULL,       -- run_started|run_finished|task_started|call|task_done|task_retry|task_failed|budget_stop|chat|error
    task_id TEXT, lane TEXT, model TEXT,
    tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0, ms INTEGER NOT NULL DEFAULT 0,
    prompt TEXT, output TEXT, error TEXT, note TEXT
);
"""
PREVIEW = 1500  # chars of prompt/output included in list views


class EventLog:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self.db.executescript(SCHEMA)

    def log(self, kind: str, *, task_id=None, lane=None, model=None, tokens_in=0, tokens_out=0,
            cost_usd=0.0, ms=0, prompt=None, output=None, error=None, note=None) -> int:
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO events (ts, kind, task_id, lane, model, tokens_in, tokens_out, cost_usd, "
                "ms, prompt, output, error, note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (time.time(), kind, task_id, lane, model, tokens_in, tokens_out, cost_usd, ms,
                 prompt, output, error, note))
            self.db.commit()
            return cur.lastrowid

    def _shape(self, r: sqlite3.Row, full: bool) -> dict:
        d = dict(r)
        if not full:
            for k in ("prompt", "output"):
                if d[k] and len(d[k]) > PREVIEW:
                    d[k] = d[k][:PREVIEW] + "…"
        return d

    def spent(self, task_id: str, since_id: int = 0) -> dict:
        """Calls, tokens and cost logged under one task, optionally only after a given event."""
        with self._lock:
            r = self.db.execute(
                "SELECT COUNT(*) calls, COALESCE(SUM(tokens_in),0) tokens_in, COALESCE(SUM(tokens_out),0) tokens_out, "
                "COALESCE(SUM(cost_usd),0) cost_usd, COALESCE(MAX(id),0) last_id FROM events "
                "WHERE kind='call' AND task_id=? AND id>?", (task_id, since_id)).fetchone()
        return dict(r)

    def cost_since(self, prefix: str, since: float) -> float:
        """What has been spent, since a time, on every task whose id starts this way."""
        with self._lock:
            r = self.db.execute("SELECT COALESCE(SUM(cost_usd),0) FROM events WHERE kind='call' AND ts>=? "
                                "AND substr(task_id,1,?)=?", (since, len(prefix), prefix)).fetchone()
        return float(r[0])

    def recent(self, limit: int = 100, since_id: int = 0) -> list[dict]:
        """since_id > 0: events after that id, oldest first. Otherwise the latest `limit`, oldest first."""
        with self._lock:
            if since_id > 0:
                rows = self.db.execute(
                    "SELECT * FROM events WHERE id>? ORDER BY id LIMIT ?", (since_id, limit)).fetchall()
            else:
                rows = self.db.execute(
                    "SELECT * FROM (SELECT * FROM events ORDER BY id DESC LIMIT ?) ORDER BY id",
                    (limit,)).fetchall()
        return [self._shape(r, False) for r in rows]

    def get(self, event_id: int) -> dict | None:
        with self._lock:
            r = self.db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        return self._shape(r, True) if r else None

    def total_cost(self) -> float:
        with self._lock:
            return self.db.execute("SELECT COALESCE(SUM(cost_usd),0) FROM events").fetchone()[0]
