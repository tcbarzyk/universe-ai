"""SQLite store for chat history and decision proposals (control.db)."""

from __future__ import annotations

import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pane TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, decision TEXT NOT NULL, why TEXT NOT NULL,
    alternatives TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | accepted | rejected
    decision_id TEXT, created REAL NOT NULL
);
"""


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # -- messages --------------------------------------------------------------

    def add_message(self, pane: str, role: str, content: str) -> int:
        cur = self.db.execute(
            "INSERT INTO messages (pane, role, content, ts) VALUES (?,?,?,?)",
            (pane, role, content, time.time()))
        self.db.commit()
        return cur.lastrowid

    def update_message(self, mid: int, content: str) -> None:
        self.db.execute("UPDATE messages SET content=? WHERE id=?", (content, mid))
        self.db.commit()

    def message(self, mid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
        return dict(r) if r else None

    def messages(self, pane: str, limit: int = 200) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM (SELECT * FROM messages WHERE pane=? ORDER BY id DESC LIMIT ?) "
            "ORDER BY id", (pane, limit)).fetchall()
        return [dict(r) for r in rows]

    def clear_messages(self, pane: str) -> None:
        self.db.execute("DELETE FROM messages WHERE pane=?", (pane,))
        self.db.commit()

    # -- proposals -------------------------------------------------------------

    def add_proposal(self, title: str, decision: str, why: str, alternatives: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO proposals (title, decision, why, alternatives, created) VALUES (?,?,?,?,?)",
            (title, decision, why, alternatives, time.time()))
        self.db.commit()
        return cur.lastrowid

    def proposals(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self.db.execute("SELECT * FROM proposals WHERE status=? ORDER BY id", (status,))
        else:
            rows = self.db.execute("SELECT * FROM proposals ORDER BY id")
        return [dict(r) for r in rows.fetchall()]

    def proposal(self, pid: int) -> dict | None:
        r = self.db.execute("SELECT * FROM proposals WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None

    def resolve_proposal(self, pid: int, status: str, decision_id: str | None = None) -> None:
        self.db.execute("UPDATE proposals SET status=?, decision_id=? WHERE id=?",
                        (status, decision_id, pid))
        self.db.commit()
