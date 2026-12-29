from fastapi.testclient import TestClient

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.router import Router
from play import share
from play.app import create_app
from pathlib import Path


def shared_app(tmp_path):
    file = tmp_path / "share.toml"
    for name in ("ann", "bo"):
        share.main(["add", name], file)
    log = EventLog(str(tmp_path / "events.db"))
    packs = Path(__file__).resolve().parents[1] / "packs"
    app = create_app(Router(Config.load("orchestrator.toml")), tmp_path / "saves", packs / "hollin_ford", log, file)

    def friend(name):
        client = TestClient(app, base_url="http://test")
        client.get(f"/?invite={share.read(file).invites[name]}")
        return client

    return app, friend, file, log


def test_nothing_is_served_without_a_code(tmp_path):
    app, friend, file, _ = shared_app(tmp_path)
    stranger = TestClient(app)
    for url in ("/", "/api/worlds", "/api/packs", "/?invite=wrong", "/docs"):
        assert stranger.get(url).status_code == 401, url
    ann = friend("ann")
    assert ann.get("/api/me").json() == {"shared": True, "name": "ann"}
    share.main(["remove", "ann"], file)
    assert ann.get("/api/me").status_code == 401


def test_friends_keep_their_own_games_and_see_only_the_picked_towns(tmp_path):
    _, friend, _, _ = shared_app(tmp_path)
    ann, bo = friend("ann"), friend("bo")
    assert [p["id"] for p in ann.get("/api/packs").json()] == ["station_ten", "marguerite"]
    assert ann.post("/api/worlds", json={"name": "w1", "pack": "sallow"}).status_code == 404
    assert ann.post("/api/worlds", json={"name": "w1", "pack": "marguerite"}).status_code == 200
    assert bo.get("/api/worlds").json() == []
    assert bo.get("/api/worlds/w1/history").json() == []
    assert bo.get("/api/worlds/w1/scene?character=pc1").status_code == 404


def test_a_friend_who_has_spent_the_days_money_gets_no_more_turns(tmp_path):
    _, friend, _, log = shared_app(tmp_path)
    ann = friend("ann")
    ann.post("/api/worlds", json={"name": "w1", "pack": "marguerite"})
    cid = ann.post("/api/worlds/w1/characters", json={"name": "Ann"}).json()["id"]
    log.log("call", task_id="play:ann/w1", cost_usd=1.0)
    out = ann.post("/api/worlds/w1/turn", json={"character": cid, "text": "look"}).text
    assert "used up today's turns" in out and '"out": true' in out
    assert ann.post("/api/worlds/w1/undo", json={}).status_code == 429
    assert '"ran_out"' in (tmp_path / "saves" / "reports.jsonl").read_text()
    ann.post("/api/worlds/w1/report", json={"character": cid, "comment": "that was odd"})
    assert "that was odd" in (tmp_path / "saves" / "reports.jsonl").read_text()


def test_the_warning_is_said_once_as_the_limit_comes_close(tmp_path, monkeypatch):
    from play import app as page
    _, friend, _, log = shared_app(tmp_path)
    ann = friend("ann")
    ann.post("/api/worlds", json={"name": "w1", "pack": "marguerite"})
    cid = ann.post("/api/worlds/w1/characters", json={"name": "Ann"}).json()["id"]

    async def costly(*a, **k):
        log.log("call", task_id="play:ann/w1", cost_usd=0.35)
        yield {"t": "done"}

    monkeypatch.setattr(page, "play_turn", costly)
    heard = [ann.post("/api/worlds/w1/turn", json={"character": cid, "text": "look"}).text for _ in range(3)]
    assert [share.WARNING.split(".")[0] in x.replace("\\u2019", "'") for x in heard] == [False, True, False]
