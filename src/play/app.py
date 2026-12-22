"""The player's web page. Run with ./play-web -> http://127.0.0.1:8095"""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from orchestrator.config import Config
from orchestrator.router import Router
from rpg import actions
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).parent / "static"


class NameIn(BaseModel):
    name: str


class CharIn(BaseModel):
    name: str
    traits: list[str] = []


class TurnIn(BaseModel):
    character: str
    text: str = ""
    direct: dict | None = None


def create_app(router: Router, saves: Path, pack: Path) -> FastAPI:
    app = FastAPI(title="Play")
    locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one turn at a time per world

    def path(world: str) -> Path:
        if not re.fullmatch(r"[\w-]+", world):
            raise HTTPException(400, "World names may use letters, numbers, '-' and '_' only.")
        return saves / f"{world}.world"

    def open_world(world: str) -> World:
        p = path(world)
        if not p.exists():
            raise HTTPException(404, "no such world")
        return World.load(p)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/rules")
    def rules():
        m = load_module(pack)
        return {"max_traits": m.rules.max_traits,
                "traits": [{"id": i, "name": t.name, "description": t.description, "bonuses": t.bonuses}
                           for i, t in m.traits.items()]}

    @app.get("/api/worlds")
    async def worlds():
        out = []
        for p in sorted(saves.glob("*.world")):
            w = World.load(p)
            out.append({"name": p.stem, "characters": [
                {"id": i, "name": c.name} for i, c in w.state.characters.items()]})
            w.close()
        return out

    @app.post("/api/worlds")
    async def new_world(body: NameIn):
        p = path(body.name)
        if p.exists():
            raise HTTPException(409, "a world with that name already exists")
        saves.mkdir(parents=True, exist_ok=True)
        World.create(p, load_module(pack)).close()
        return {"name": body.name}

    @app.post("/api/worlds/{world}/characters")
    async def new_character(world: str, body: CharIn):
        async with locks[world]:
            w = open_world(world)
            try:
                return {"id": actions.join(w, body.name, body.traits)}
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
        data = asdict(actions.observe(w, character))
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

    @app.post("/api/worlds/{world}/turn")
    async def turn(world: str, body: TurnIn):
        text = body.text.strip()
        if not text and body.direct is None:
            raise HTTPException(400, "say what you do")
        w = open_world(world)
        checked(w, body.character)
        w.close()

        async def gen():
            async with locks[world]:
                w = open_world(world)  # reload inside the lock: another turn may have run
                try:
                    async for ev in play_turn(
                            w, body.character, text=text, direct=body.direct,
                            interpreter=router.client(router.lane_for("interpreter", 0)),
                            narrator=router.client(router.lane_for("narrator", 0)),
                            speaker=router.client(router.lane_for("npc", 0))):
                        yield json.dumps(ev) + "\n"
                    yield json.dumps({"scene": asdict(actions.observe(w, body.character)),
                                      "journal": actions.leads(w, body.character),
                                      "sheet": actions.sheet(w, body.character)}) + "\n"
                finally:
                    w.close()

        return StreamingResponse(gen(), media_type="application/x-ndjson")

    return app


def build() -> FastAPI:
    cfg = Config.load(os.environ.get("CR_CONFIG", ROOT / "orchestrator.toml"))
    lane = os.environ.get("PLAY_LANE")  # run every in-game role on one lane, e.g. PLAY_LANE=haiku
    if lane:
        cfg.roles.update({r: [lane] for r in ("interpreter", "narrator", "npc", "judge")})
    return create_app(Router(cfg), Path(os.environ.get("PLAY_SAVES", ROOT / "saves")),
                      ROOT / "packs" / "hollin_ford")
