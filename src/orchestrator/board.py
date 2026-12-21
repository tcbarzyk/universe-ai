"""Task board: a tiny SQLite-backed DAG of work items for agents.

A task is `ready` when it is pending and all its dependencies are done.
Phase 1 builds the worker pool on top of this.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id         TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    spec_path  TEXT,
    prompt     TEXT NOT NULL DEFAULT '',
    schema     TEXT,                     -- optional JSON schema for structured output
    role       TEXT NOT NULL,            -- routes to a model lane (e.g. builder, test_gen)
    status     TEXT NOT NULL DEFAULT 'pending',  -- pending|running|done|failed
    depends_on TEXT NOT NULL DEFAULT '[]',
    owner      TEXT,
    attempts   INTEGER NOT NULL DEFAULT 0,
    cost_usd   REAL NOT NULL DEFAULT 0,
    result     TEXT
);
"""


@dataclass
class Task:
    id: str
    title: str
    role: str
    status: str
    depends_on: list[str]
    spec_path: str | None = None
    prompt: str = ""
    schema: dict | None = None
    owner: str | None = None
    attempts: int = 0
    cost_usd: float = 0.0
    result: str | None = None


def _row(r: sqlite3.Row) -> Task:
    return Task(
        id=r["id"], title=r["title"], role=r["role"], status=r["status"],
        depends_on=json.loads(r["depends_on"]), spec_path=r["spec_path"],
        prompt=r["prompt"], schema=json.loads(r["schema"]) if r["schema"] else None,
        owner=r["owner"], attempts=r["attempts"], cost_usd=r["cost_usd"],
        result=r["result"],
    )


class TaskBoard:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add(self, id: str, title: str, role: str, depends_on: list[str] | None = None,
            spec_path: str | None = None, prompt: str = "",
            schema: dict | None = None) -> None:
        self.db.execute(
            "INSERT INTO tasks (id, title, role, depends_on, spec_path, prompt, schema) "
            "VALUES (?,?,?,?,?,?,?)",
            (id, title, role, json.dumps(depends_on or []), spec_path, prompt,
             json.dumps(schema) if schema else None),
        )
        self.db.commit()

    def all(self) -> list[Task]:
        return [_row(r) for r in self.db.execute("SELECT * FROM tasks ORDER BY rowid")]

    def reset_running(self) -> int:
        """Crash recovery: tasks left 'running' by a dead process go back to pending."""
        cur = self.db.execute(
            "UPDATE tasks SET status='pending', owner=NULL, attempts=MAX(attempts-1,0) "
            "WHERE status='running'")
        self.db.commit()
        return cur.rowcount

    def retry(self, id: str) -> bool:
        """Put a finished/failed task back in the queue with a fresh attempt count."""
        cur = self.db.execute(
            "UPDATE tasks SET status='pending', attempts=0, owner=NULL, result=NULL "
            "WHERE id=? AND status IN ('failed','done')", (id,))
        self.db.commit()
        return cur.rowcount == 1

    def release(self, id: str) -> None:
        """Hand a running task back to pending without counting the attempt (e.g. budget stop)."""
        self.db.execute(
            "UPDATE tasks SET status='pending', owner=NULL, attempts=MAX(attempts-1,0) "
            "WHERE id=? AND status='running'", (id,))
        self.db.commit()

    def get(self, id: str) -> Task:
        r = self.db.execute("SELECT * FROM tasks WHERE id=?", (id,)).fetchone()
        if r is None:
            raise KeyError(id)
        return _row(r)

    def ready(self) -> list[Task]:
        done = {r["id"] for r in self.db.execute("SELECT id FROM tasks WHERE status='done'")}
        pending = self.db.execute("SELECT * FROM tasks WHERE status='pending' ORDER BY rowid")
        return [t for t in map(_row, pending) if all(d in done for d in t.depends_on)]

    def claim(self, id: str, owner: str) -> bool:
        """Atomically move pending -> running. False if someone else got it."""
        cur = self.db.execute(
            "UPDATE tasks SET status='running', owner=?, attempts=attempts+1 "
            "WHERE id=? AND status='pending'", (owner, id))
        self.db.commit()
        return cur.rowcount == 1

    def complete(self, id: str, result: str = "", cost_usd: float = 0.0) -> None:
        self.db.execute(
            "UPDATE tasks SET status='done', result=?, cost_usd=cost_usd+? WHERE id=?",
            (result, cost_usd, id))
        self.db.commit()

    def fail(self, id: str, reason: str, cost_usd: float = 0.0, retry: bool = False) -> None:
        status = "pending" if retry else "failed"
        self.db.execute(
            "UPDATE tasks SET status=?, result=?, cost_usd=cost_usd+? WHERE id=?",
            (status, reason, cost_usd, id))
        self.db.commit()

    def total_cost(self) -> float:
        return self.db.execute("SELECT COALESCE(SUM(cost_usd),0) FROM tasks").fetchone()[0]
