"""Reading games back: your own, the ones friends play over ./play-share, and those that model players played.

Only for whoever runs the game: the pages are not there when it is shared (see app.create_app)."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from rpg.module import ModuleDef
from rpg.world import clock_text

PANEL = re.compile(r"(?m)^\[([^|\]\n]+) \| ([^\]\n]+)\]$")  # where a model player's screen begins, in its transcript


class Games:
    def __init__(self, saves: Path, playtests: Path):
        self.saves, self.playtests = saves, playtests
        self._about: dict[Path, tuple[str, str]] = {}  # save -> its town and first day, which never change
        self._listed: dict[Path, tuple[float, int, str]] = {}  # transcript -> (changed, turns, last time)

    def _files(self) -> dict[str, tuple[str, Path]]:
        """Every transcript there is: id -> (who played, file). Only what is found here can be read."""
        found = {f"mine/{p.stem}": ("You", p) for p in self.saves.glob("*.turns")}
        found |= {f"friend/{p.parent.name}/{p.stem}": (p.parent.name, p) for p in self.saves.glob("friends/*/*.turns")}
        for p in self.playtests.glob("*/*.txt"):
            if p.with_suffix(".world").exists():
                found[f"test/{p.parent.name}/{p.stem}"] = ("Model player", p)
        return found

    def _town(self, transcript: Path) -> tuple[str, str]:
        save = transcript.with_suffix(".world")
        if save not in self._about:
            try:
                with closing(sqlite3.connect(f"{save.resolve().as_uri()}?mode=ro", uri=True)) as db:
                    module = json.loads(db.execute("SELECT value FROM meta WHERE key='module'").fetchone()[0])
                self._about[save] = str(module.get("name") or ""), str(module.get("first_day") or "")
            except (sqlite3.Error, TypeError, ValueError, AttributeError):
                return "", ""
        return self._about[save]

    def _turns(self, file: Path) -> list[dict]:
        text = file.read_text(errors="replace")
        return _screens(text) if file.suffix == ".txt" else self._kept(file, text)

    def _kept(self, file: Path, text: str) -> list[dict]:
        day, out = SimpleNamespace(first_day=self._town(file)[1]), []
        day.day_name = partial(ModuleDef.day_name, day)  # without loading the whole town
        for line in text.splitlines():
            try:
                t = json.loads(line)
                typed = t["typed"] if isinstance(t["typed"], str) else " ".join(str(v) for v in t["typed"].values())
                out.append({"time": clock_text(day, t["minute"]), "place": "", "typed": typed, "shown": t["shown"], "mark": t.get("mark")})
            except (ValueError, KeyError, TypeError, AttributeError):  # cut off half-written
                continue
        return out

    def _reports(self) -> list[dict]:
        file, out = self.saves / "reports.jsonl", []
        for line in file.read_text().splitlines() if file.exists() else []:
            try:
                r = json.loads(line)
                if r.get("comment"):
                    said = json.loads(r["turn"]) if r.get("turn") else {}
                    out.append({"game": f"friend/{r['player']}/{r['world']}" if r.get("player") else f"mine/{r['world']}",
                                "comment": r["comment"], "mark": said.get("mark"), "typed": said.get("typed")})
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def all(self) -> list[dict]:
        """Newest first."""
        reports, out = self._reports(), []
        for gid, (who, file) in self._files().items():
            changed = file.stat().st_mtime
            if self._listed.get(file, (0,))[0] != changed:
                turns = self._turns(file)
                self._listed[file] = changed, len(turns), turns[-1]["time"] if turns else ""
            _, n, last = self._listed[file]
            if n:
                out.append({"id": gid, "who": who, "name": file.stem, "run": file.parent.name if gid.startswith("test/") else "",
                            "town": self._town(file)[0], "turns": n, "time": last, "played": changed,
                            "reports": sum(r["game"] == gid for r in reports)})
        return sorted(out, key=lambda g: -g["played"])

    def one(self, gid: str) -> dict | None:
        if gid not in (files := self._files()):
            return None
        who, file = files[gid]
        turns = self._turns(file)
        for r in self._reports():
            if r["game"] == gid:  # a turn taken back since is no longer there: then it goes with the last one
                at = next((t for t in turns if t.get("mark") == r["mark"] and t["typed"] == r["typed"]), turns[-1] if turns else None)
                if at:
                    at.setdefault("reports", []).append(r["comment"])
        return {"id": gid, "who": who, "name": file.stem, "town": self._town(file)[0], "turns": turns}


def _screens(text: str) -> list[dict]:
    """A model player's transcript: what was typed, what came back, and then the side panel, which is left out."""
    out = []
    for block in re.split(r"(?m)^> ", text)[1:]:
        typed, _, rest = block.partition("\n")
        panel = None
        for panel in PANEL.finditer(rest):
            pass  # the last one: a line of the story could look like it
        shown = rest[:panel.start()] if panel else rest.split("\n=== final notes")[0]
        out.append({"time": panel[2] if panel else "", "place": panel[1] if panel else "", "typed": typed, "shown": shown.strip()})
    return out
