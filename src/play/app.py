"""The player's web page. Run with ./play-web -> http://127.0.0.1:8095"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import actions, creation, deeds, onair, phones, confront, accuse, leverage, suspicion
from rpg.module import SLOTS, load_module
from rpg.save import World
from rpg.turn import play_turn

from . import share
from .games import Games

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).parent / "static"


class NameIn(BaseModel):
    name: str
    pack: str = ""


class CharIn(BaseModel):
    name: str
    build: dict | None = None
    background: str = ""
    bring: dict | None = None  # {"world": ..., "character": ...}: someone from another game


class NotesIn(BaseModel):
    character: str
    text: str = Field(max_length=50_000)


class ReportIn(BaseModel):
    character: str
    comment: str = Field(max_length=2000)


class DraftIn(BaseModel):
    text: str = Field(max_length=2000)
    town_id: str = ""
    world: str = ""


class TurnIn(BaseModel):
    character: str
    text: str = Field(default="", max_length=2000)
    direct: dict | None = None
    said: str = ""  # for a click: the line it stands for, kept with the transcript


def as_it_is_now(w: World):
    """The module as it stands in packs/: its look and map positions are read from here, so that older games get them."""
    try:
        return load_module(ROOT / "packs" / w.module.id)
    except Exception:
        return w.module


def seen(w: World, character: str) -> dict:
    """The room, and the telephone."""
    line = phones.on_line(w, character)
    scene = asdict(actions.observe(w, character))
    now = as_it_is_now(w)
    for n in (scene.get("map") or {}).get("nodes", []):
        if (p := now.places.get(n["id"])) and p.x is not None and p.y is not None:
            n["x"], n["y"] = p.x, p.y
    scene["carried"] = [t for t in scene["carried"] if not w.state.things[t["id"]].slot]  # worn is on the sheet
    scene["confront"] = [{"id": k, "text": v, "not": w.module.clues[k].source if k in w.module.clues else "",
                          "clue": k in w.state.characters[character].clues}
                         for k, v in confront.evidence(w, character).items()] if w.module.rules.confront else []
    scene["choices"] = accuse.choices(w)
    scene["strict"] = w.module.rules.confront
    scene["behind"] = [{"id": p, "name": w.state.things[p].name} for p in actions.through_door(w, character)] \
        if w.module.rules.confront else []
    if w.module.rules.confront:  # for persuading: where somebody can be sent, and to whom
        here = {p["id"] for p in scene["people"]}
        scene["places"] = [{"id": n["id"], "name": w.module.places[n["id"]].name}
                           for n in (scene.get("map") or {}).get("nodes", []) if n["id"] in w.module.places]
        scene["known"] = [{"id": p, "name": w.state.things[p].name} for p in w.module.people if p not in w.state.gone
                          and (p in here or any(s.source == character for s in w.state.held(p, "memory")))]
    scene["charges"] = [{"id": k, "name": v} for k, v in accuse.charges(w, character).items()] \
        if w.module.cases and w.module.rules.confront else []
    scene["bargain"], scene["force"] = leverage.table(w, character), leverage.can_force(w, character)
    for p in scene["people"]:
        p["feels"] = suspicion.shows(w, p["id"], character)
        if on := actions.showing(w, p["id"]):
            p["description"] += f" {on}"
    shut = [list(p.between) for p in w.module.paths if p.barred
            and not any(i in w.state.opened or i in w.state.broken for i in p.barred)]
    return {**scene, "line": line.name if line else "", "theme": now.theme.model_dump(), "town": w.module.name, "shut": shut,
            "answers": actions.answers(w, character), "over": w.module.rules.ends and w.state.ending is not None,
            "intro": w.module.intro, "opening": actions.opening_words(w, character),
            "ringing": bool(w.state.characters[character].ringing),
            "studio": w.module.places[w.state.characters[character].place].studio, "live": onair.live(w, character), "messages": len(phones.waiting(w, character)),
            "numbers": [w.state.things[p].name for p in phones.numbers(w, character)]
            if phones.enabled(w.module) else []}


def create_app(router: Router, saves: Path, pack: Path, log: EventLog | None = None,
               shared: Path | None = None) -> FastAPI:
    """`shared` is the settings file for letting friends in (play/share.py)."""
    app = FastAPI(title="Play", **({"docs_url": None, "redoc_url": None, "openapi_url": None} if shared else {}))
    if shared:
        app.add_middleware(share.Door, file=shared)
    log = log or EventLog()
    locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one turn at a time per world

    def path(world: str) -> Path:
        if not re.fullmatch(r"[\w-]+", world):
            raise HTTPException(400, "World names may use letters, numbers, '-' and '_' only.")
        return folder() / f"{world}.world"

    def folder() -> Path:
        return saves / "friends" / share.player.get() if shared else saves

    def task_for(world: str) -> str:
        return f"play:{share.player.get()}/{world}" if shared else f"play:{world}"

    def offered() -> list[Path]:
        """The towns on show: all of them, or those picked for friends."""
        found = sorted(pack.parent.glob("*/module.toml"))
        if not shared:
            return found
        by_name = {p.parent.name: p for p in found}
        return [by_name[n] for n in share.read(shared).towns if n in by_name]

    def broke() -> str:
        return share.spent_up(log, share.read(shared)) if shared else ""

    def near() -> tuple[bool, bool]:
        return share.nearly(log, share.read(shared)) if shared else (False, False)

    told: set[tuple[str, float]] = set()  # who the owner has heard ran out, by day

    def tell_owner(why: str) -> None:
        if (key := (share.player.get(), share.midnight())) not in told:
            told.add(key)
            logging.getLogger("uvicorn.error").warning("%s ran out of turns: %s", key[0], why)
            saves.mkdir(parents=True, exist_ok=True)
            with (saves / "reports.jsonl").open("a") as f:
                f.write(json.dumps({"ts": time.time(), "player": key[0], "ran_out": why}) + "\n")

    def open_world(world: str) -> World:
        p = path(world)
        if not p.exists():
            raise HTTPException(404, "no such world")
        w = World.load(p)
        w.module.first_day = w.module.first_day or as_it_is_now(w).first_day
        return w

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    if not shared:  # friends must not read each other's games, or one that gives the story away
        games = Games(saves, saves.parent / "playtests")

        @app.get("/games")
        def games_page():
            return FileResponse(STATIC / "games.html")

        @app.get("/api/games")
        def all_games():
            return games.all()

        @app.get("/api/games/{gid:path}")
        def one_game(gid: str):
            if not (found := games.one(gid)):
                raise HTTPException(404, "no such game")
            return found

    def town(name: str) -> Path:
        """A module beside the default one; the default when none is named."""
        if not name and not shared:
            return pack
        towns = {p.parent.name: p.parent for p in offered()}
        if (name or next(iter(towns), "")) not in towns:
            raise HTTPException(404, "no such town")
        return towns[name or next(iter(towns))]

    @app.get("/api/packs")
    def packs():
        out = []
        for p in offered():
            try:
                m = load_module(p.parent)
            except Exception:  # a half-written town must not hide the others
                logging.getLogger("uvicorn.error").exception("could not load %s", p.parent.name)
                continue
            out.append({"id": p.parent.name, "name": m.name, "intro": m.intro,
                        "default": p == offered()[0] if shared else p.parent == pack})
        return out

    @app.get("/api/rules")
    def rules(town_id: str = "", world: str = ""):
        if world:
            w = open_world(world)
            m = w.module
            w.close()
        else:
            m = load_module(town(town_id))
        named = lambda table: [{"id": i, "name": n, "description": d} for i, (n, d) in table.items()]
        return {"stats": creation.STATS, "skills": creation.SKILLS, "points": creation.POINTS, "picks": creation.PICKS,
                "talents": named(creation.TALENTS), "presets": creation.PRESETS,
                "appearance": creation.APPEARANCE, "slots": SLOTS,
                "backgrounds": [{"id": i, "name": b.name, "description": b.description}
                                for i, b in m.backgrounds.items()]}

    @app.post("/api/draft")
    async def drafted(body: DraftIn):
        """A described character turned into a sheet the player can then change."""
        if not body.text.strip():
            raise HTTPException(422, "describe your character first")
        if body.world:
            w = open_world(body.world)
            m = w.module
            w.close()
        else:
            m = load_module(town(body.town_id))
        if why := broke():
            raise HTTPException(429, why)
        lane = router.lane_for("interpreter", 0)
        return await creation.draft(Metered(router.client(lane), router.cfg.models[lane], log, "interpreter", task_for("draft")),
                                    m, body.text)

    @app.get("/api/worlds")
    async def worlds():
        out = []
        for p in sorted(folder().glob("*.world"), key=lambda p: p.stat().st_mtime, reverse=True):  # newest first
            try:
                w = World.load(p)
            except Exception:  # one unreadable save must not hide all the others
                logging.getLogger("uvicorn.error").exception("could not load %s", p.name)
                continue
            out.append({"name": p.stem, "town": w.module.name, "played": p.stat().st_mtime, "characters": [
                {"id": i, "name": c.name} for i, c in w.state.characters.items()]})
            w.close()
        return out

    @app.post("/api/worlds")
    async def new_world(body: NameIn):
        p = path(body.name)
        if p.exists():
            raise HTTPException(409, "a world with that name already exists")
        if shared and len(list(folder().glob("*.world"))) >= share.WORLDS:
            raise HTTPException(409, "You have as many saved games as there is room for.")
        folder().mkdir(parents=True, exist_ok=True)
        World.create(p, load_module(town(body.pack))).close()
        return {"name": body.name}

    @app.post("/api/worlds/{world}/characters")
    async def new_character(world: str, body: CharIn):
        async with locks[str(path(world))]:
            w = open_world(world)
            try:
                if body.bring:
                    other = open_world(str(body.bring.get("world")))
                    try:
                        checked(other, str(body.bring.get("character")))
                        name, brought = actions.carry_over(other, str(body.bring.get("character")))
                    finally:
                        other.close()
                    return {"id": actions.join(w, body.name or name, background=body.background, carried=brought)}
                return {"id": actions.join(w, body.name, build=body.build, background=body.background)}
            except actions.ActionError as e:
                raise HTTPException(422, str(e)) from e
            finally:
                w.close()

    def checked(w: World, cid: str) -> None:
        if cid not in w.state.characters:
            w.close()
            raise HTTPException(404, "no such character")

    @app.get("/api/worlds/{world}/scene")
    async def scene(world: str, character: str):
        w = open_world(world)
        checked(w, character)
        data = seen(w, character)
        w.close()
        return data

    @app.get("/api/worlds/{world}/sheet")
    async def sheet(world: str, character: str):
        w = open_world(world)
        checked(w, character)
        data = actions.sheet(w, character)
        w.close()
        return data

    @app.get("/api/worlds/{world}/journal")
    async def journal(world: str, character: str):
        w = open_world(world)
        checked(w, character)
        data = actions.leads(w, character)
        w.close()
        return data

    @app.get("/api/worlds/{world}/notes")
    async def notes(world: str, character: str):
        w = open_world(world)
        checked(w, character)
        text = w.notes(character)
        w.close()
        return {"text": text}

    @app.post("/api/worlds/{world}/notes")
    async def write_notes(world: str, body: NotesIn):
        """The player's own notes. Not held up by a turn that is still being told: they are no part of it."""
        w = open_world(world)
        checked(w, body.character)
        w.write_notes(body.character, body.text)
        w.close()
        return {}

    @app.get("/api/worlds/{world}/history")
    async def history(world: str, last: int = 8):
        """The latest turns as they were shown, so that coming back does not start from a blank page."""
        kept = path(world).with_suffix(".turns")
        lines = kept.read_text().splitlines()[-max(1, min(last, 50)):] if kept.exists() else []
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:  # a turn cut off half-written
                continue
        return out

    @app.post("/api/worlds/{world}/undo")
    async def undo(world: str):
        """Take back the latest turn. What it showed is set aside, not thrown away: it is how faults are traced."""
        if broke():  # a turn taken back now could not be played again today
            raise HTTPException(429, "You cannot undo once today's turns are used up.")
        async with locks[str(path(world))]:
            kept = path(world).with_suffix(".turns")
            lines = kept.read_text().splitlines() if kept.exists() else []
            try:
                last = json.loads(lines[-1])
                mark = int(last["mark"])
            except (IndexError, KeyError, ValueError):
                raise HTTPException(409, "There is nothing to undo.") from None
            w = open_world(world)
            w.rewind(mark)
            w.close()
            with path(world).with_suffix(".undone").open("a") as f:
                f.write(lines[-1] + "\n")
            kept.write_text("".join(line + "\n" for line in lines[:-1]))
            return {"typed": last["typed"]}

    @app.get("/api/help")
    def how_to_play():
        return json.loads((Path(__file__).parent / "help.json").read_text())

    @app.get("/api/me")
    async def me():
        return {"shared": bool(shared), "name": share.player.get()}

    @app.post("/api/worlds/{world}/report")
    async def report(world: str, body: ReportIn):
        """"This was wrong": the comment, with the turn it is about, for whoever runs the game."""
        kept = path(world).with_suffix(".turns")
        lines = kept.read_text().splitlines() if kept.exists() else []
        w = open_world(world)
        checked(w, body.character)
        town_name = w.module.id
        w.close()
        with (saves / "reports.jsonl").open("a") as f:
            f.write(json.dumps({"ts": time.time(), "player": share.player.get(), "world": world, "town": town_name,
                                "comment": body.comment, "turn": lines[-1] if lines else ""}) + "\n")
        return {}

    @app.post("/api/worlds/{world}/turn")
    async def turn(world: str, body: TurnIn):
        text = body.text.strip()
        if not text and body.direct is None:
            raise HTTPException(400, "say what you do")
        w = open_world(world)
        checked(w, body.character)
        w.close()

        async def gen():
            async with locks[str(path(world))]:
                w = open_world(world)  # reload inside the lock: another turn may have run
                try:
                    if why := broke():
                        tell_owner(why)
                        yield json.dumps({"notice": why, "out": True}) + "\n"
                        return
                    was_near = near()
                    task = task_for(world)
                    before = log.spent(task)["last_id"]

                    def model(role: str, lane_role: str | None = None) -> Metered:
                        lane = router.lane_for(lane_role or role, 0)
                        return Metered(router.client(lane), router.cfg.models[lane], log, role, task)

                    shown: list[dict] = []
                    mark = w.mark()
                    log.log("turn", task_id=task, note=body.text or str((body.direct or {}).get("action") or ""))
                    try:
                        async for ev in play_turn(
                                w, body.character, text=text, direct=body.direct,
                                interpreter=model("interpreter"), narrator=model("narrator"), speaker=model("npc"),
                                teller=model("teller", None if "teller" in router.cfg.roles else "npc"),
                                # experimental: check each spoken line against what the speaker knows
                                checker=model("checker", "npc") if os.environ.get("PLAY_CHECK") else None):
                            shown.append(ev)
                            yield json.dumps(ev) + "\n"
                    except Exception as e:  # never a blank turn: say so, and leave the trace in the log
                        logging.getLogger("uvicorn.error").exception("turn failed in %s", world)
                        yield json.dumps({"notice": f"Something went wrong with that turn ({type(e).__name__})."}) + "\n"
                    if any(now and not before_ for now, before_ in zip(near(), was_near)):  # said once, on crossing
                        yield json.dumps({"notice": share.WARNING}) + "\n"
                    keep_transcript(path(world), w.state.minute, text or body.said or body.direct, shown, mark)
                    yield json.dumps({"scene": seen(w, body.character),
                                      "journal": actions.leads(w, body.character),
                                      "sheet": actions.sheet(w, body.character),
                                      "standing": deeds.standing_text(w, body.character),
                                      "usage": {"turn": log.spent(task, before), "world": log.spent(task)}}) + "\n"
                finally:
                    w.close()

        return StreamingResponse(gen(), media_type="application/x-ndjson")

    return app


def keep_transcript(world_file: Path, minute: int, said, shown: list[dict], mark: int) -> None:
    """One line per turn beside the save: what was typed and what came back, for working out what went wrong."""
    out: list[str] = []
    for ev in shown:
        if "speaker" in ev:
            out.append(f"\n[{ev['speaker']}] ")
        elif "notice" in ev:
            out.append(f"\n({ev['notice']})\n")
        else:
            out.append(ev.get("t") or ev.get("say") or "")
    with world_file.with_suffix(".turns").open("a") as f:
        f.write(json.dumps({"minute": minute, "typed": said, "shown": "".join(out).strip(), "mark": mark}) + "\n")


def build() -> FastAPI:
    cfg = Config.load(os.environ.get("CR_CONFIG", ROOT / "orchestrator.toml"))
    lane = os.environ.get("PLAY_LANE")  # run every in-game role on one lane, e.g. PLAY_LANE=haiku
    if lane:
        cfg.roles.update({r: [lane] for r in ("interpreter", "narrator", "npc", "judge", "teller")})
    if teller := os.environ.get("PLAY_TELLER"):  # the storytellers alone, e.g. PLAY_TELLER=sonnet
        cfg.roles["teller"] = [teller]
    saves = os.environ.get("PLAY_SAVES")
    usage = Path(saves) / "events.db" if saves else ROOT / "events.db"  # scratch saves keep scratch logs
    usage.parent.mkdir(parents=True, exist_ok=True)
    invited = os.environ.get("PLAY_SHARE")
    return create_app(Router(cfg), Path(saves or ROOT / "saves"), ROOT / "packs" / "hollin_ford", EventLog(str(usage)),
                      ROOT / invited if invited else None)
