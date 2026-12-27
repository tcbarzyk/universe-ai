import json
from pathlib import Path

from fastapi.testclient import TestClient

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.llm import MockLLM
from orchestrator.router import Router
from play import app as play

PACK = Path(__file__).parents[1] / "packs" / "otters_weir"


def test_undo_takes_back_the_last_turn(tmp_path):
    router = Router(Config.load(Path(__file__).parents[1] / "orchestrator.toml"))
    router.client = lambda lane: MockLLM()
    client = TestClient(play.create_app(router, tmp_path, PACK, EventLog(str(tmp_path / "events.db"))))
    client.post("/api/worlds", json={"name": "w"})
    cid = client.post("/api/worlds/w/characters", json={"name": "Ada"}).json()["id"]
    scene = lambda: client.get(f"/api/worlds/w/scene?character={cid}").json()
    start = scene()
    assert client.post("/api/worlds/w/undo", json={}).status_code == 409
    way = start["exits"][0]["id"]
    client.post("/api/worlds/w/turn", json={"character": cid, "direct": {"action": "move", "target": way}})
    assert scene()["place"] != start["place"]
    assert client.post("/api/worlds/w/undo", json={}).json()["typed"]["target"] == way
    assert scene() == start
    assert client.get("/api/worlds/w/history").json() == []
    assert json.loads((tmp_path / "w.undone").read_text())["typed"]["target"] == way
    assert client.post("/api/worlds/w/undo", json={}).status_code == 409


def test_notes_are_the_players_own_and_undo_leaves_them(tmp_path):
    router = Router(Config.load(Path(__file__).parents[1] / "orchestrator.toml"))
    router.client = lambda lane: MockLLM()
    client = TestClient(play.create_app(router, tmp_path, PACK, EventLog(str(tmp_path / "events.db"))))
    client.post("/api/worlds", json={"name": "w"})
    ada, ben = (client.post("/api/worlds/w/characters", json={"name": n}).json()["id"] for n in ("Ada", "Ben"))
    notes = lambda c: client.get(f"/api/worlds/w/notes?character={c}").json()["text"]
    assert notes(ada) == ""
    way = client.get(f"/api/worlds/w/scene?character={ada}").json()["exits"][0]["id"]
    client.post("/api/worlds/w/turn", json={"character": ada, "direct": {"action": "move", "target": way}})
    assert client.post("/api/worlds/w/notes", json={"character": ada, "text": "The miller?\nAsk again."}).status_code == 200
    assert client.post("/api/worlds/w/undo", json={}).status_code == 200
    assert notes(ada) == "The miller?\nAsk again." and notes(ben) == ""
    assert client.post("/api/worlds/w/notes", json={"character": "nobody", "text": "x"}).status_code == 404
