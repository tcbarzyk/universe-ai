"""One SQLite file per world: a snapshot of the module plus an append-only event history.

The module is stored inside the save, so editing a pack later can't corrupt old worlds.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from pathlib import Path

from .module import ModuleDef
from .world import Event, WorldState, apply

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, character TEXT, data TEXT NOT NULL
);
"""
FORMAT = "1"


class World:
    def __init__(self, db: sqlite3.Connection, module: ModuleDef, state: WorldState):
        self.db, self.module, self.state = db, module, state
        self.state.seed = self._seed()

    def _seed(self) -> str:
        """This game's dice. Kept with the save, so that replaying it gives the same game."""
        row = self.db.execute("SELECT value FROM meta WHERE key = 'seed'").fetchone()
        return row[0] if row else ""

    @classmethod
    def create(cls, path: str | Path, module: ModuleDef, seed: str | None = None) -> "World":
        if str(path) != ":memory:" and Path(path).exists():
            raise FileExistsError(path)
        db = sqlite3.connect(path)
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO meta VALUES (?,?)",
                       [("format", FORMAT), ("module", module.model_dump_json()),
                        ("seed", seed if seed is not None else secrets.token_hex(4))])
        db.commit()
        return cls(db, module, WorldState.initial(module))

    @classmethod
    def load(cls, path: str | Path) -> "World":
        if not Path(path).exists():
            raise FileNotFoundError(path)
        db = sqlite3.connect(path)
        meta = dict(db.execute("SELECT key, value FROM meta"))
        if meta.get("format") != FORMAT:
            raise ValueError(f"unsupported save format {meta.get('format')!r}")
        module = ModuleDef.model_validate_json(meta["module"])
        world = cls(db, module, WorldState.initial(module))
        for type_, character, data in db.execute("SELECT type, character, data FROM events ORDER BY id"):
            apply(world.state, module, Event(type=type_, character=character, data=json.loads(data)))
        return world

    def commit(self, event: Event) -> None:
        """Apply an already-validated event and persist it."""
        apply(self.state, self.module, event)
        self.db.execute("INSERT INTO events (type, character, data) VALUES (?,?,?)",
                        (event.type, event.character, json.dumps(event.data)))
        self.db.commit()

    def mark(self) -> int:
        """Where the history stands now, to come back to with `rewind`."""
        return self.db.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    def rewind(self, mark: int) -> None:
        """Forget everything after `mark` and rebuild the state from what is left."""
        self.db.execute("DELETE FROM events WHERE id > ?", (mark,))
        self.db.commit()
        self.state = WorldState.initial(self.module)
        self.state.seed = self._seed()
        for event in self.history():
            apply(self.state, self.module, event)

    def history(self) -> list[Event]:
        return [Event(type=t, character=c, data=json.loads(d))
                for t, c, d in self.db.execute("SELECT type, character, data FROM events ORDER BY id")]

    def notes(self, character: str) -> str:
        """What the player has written for themselves. No part of the story: undoing a turn leaves it alone."""
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (f"notes:{character}",)).fetchone()
        return row[0] if row else ""

    def write_notes(self, character: str, text: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (f"notes:{character}", text))
        self.db.commit()

    def close(self) -> None:
        self.db.close()
