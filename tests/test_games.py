import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))

from test_share import shared_app  # noqa: E402

from orchestrator.config import Config  # noqa: E402
from orchestrator.events import EventLog  # noqa: E402
from orchestrator.router import Router  # noqa: E402
from play.app import create_app, keep_transcript  # noqa: E402
from rpg.module import load_module  # noqa: E402
from rpg.save import World  # noqa: E402

PACKS = Path(__file__).resolve().parents[1] / "packs"
SCREEN = """An opening.
[The mess | Tuesday, 8:00 am]
Ways on: The yard

> look at the [board | here]
A board. (Roll: 6)

[Bea] Hello.
[The mess | Tuesday, 8:04 am]
Ways on: The yard
Journal: a thing

> go out
You go.
[The yard | Tuesday, 8:07 am]
Ways on: The mess

=== final notes: none
"""


def owner(tmp_path):
    saves = tmp_path / "saves"
    for at in ("w1", "friends/ann/g1"):
        (saves / at).parent.mkdir(parents=True, exist_ok=True)
        World.create(saves / f"{at}.world", load_module(PACKS / "station_ten")).close()
        keep_transcript(saves / f"{at}.world", 484, "look round", [{"t": "A room."}, {"notice": "Roll: 4"}], 3)
    keep_transcript(saves / "w1.world", 1930, {"action": "go", "target": "yard"}, [{"speaker": "Bea"}, {"say": "Hi."}], 9)
    run = tmp_path / "playtests" / "run1"
    run.mkdir(parents=True)
    (run / "helper.txt").write_text(SCREEN)
    World.create(run / "helper.world", load_module(PACKS / "station_ten")).close()
    log = EventLog(str(tmp_path / "events.db"))
    return saves, TestClient(create_app(Router(Config.load("orchestrator.toml")), saves, PACKS / "hollin_ford", log))


def test_every_kind_of_game_is_listed_and_can_be_read(tmp_path):
    saves, client = owner(tmp_path)
    assert client.get("/games").status_code == 200
    found = {g["id"]: g for g in client.get("/api/games").json()}
    assert {i: (g["who"], g["town"], g["turns"], g["time"]) for i, g in found.items()} == {
        "mine/w1": ("You", "Station Ten", 2, "Wednesday, 8:10 am"), "friend/ann/g1": ("ann", "Station Ten", 1, "Tuesday, 8:04 am"),
        "test/run1/helper": ("Model player", "Station Ten", 2, "Tuesday, 8:07 am")}
    mine = client.get("/api/games/mine/w1").json()["turns"]
    assert mine[0]["shown"] == "A room.\n(Roll: 4)" and mine[1]["typed"] == "go yard" and mine[1]["shown"] == "[Bea] Hi."


def test_a_model_players_screen_panel_is_left_out(tmp_path):
    _, client = owner(tmp_path)
    first, second = client.get("/api/games/test/run1/helper").json()["turns"]
    assert first == {"time": "Tuesday, 8:04 am", "place": "The mess", "typed": "look at the [board | here]",
                     "shown": "A board. (Roll: 6)\n\n[Bea] Hello."}
    assert second["shown"] == "You go." and second["place"] == "The yard"


def test_a_report_shows_with_its_turn(tmp_path):
    saves, client = owner(tmp_path)
    turn = (saves / "friends" / "ann" / "g1.turns").read_text().splitlines()[0]
    (saves / "reports.jsonl").write_text(json.dumps({"player": "ann", "world": "g1", "comment": "Odd", "turn": turn}) + "\n"
                                         + json.dumps({"player": "ann", "ran_out": "spent"}) + "\n{half")
    assert client.get("/api/games/friend/ann/g1").json()["turns"][0]["reports"] == ["Odd"]
    assert {g["id"]: g["reports"] for g in client.get("/api/games").json()}["friend/ann/g1"] == 1


def test_a_new_turn_shows_and_a_half_written_one_does_not(tmp_path):
    saves, client = owner(tmp_path)
    client.get("/api/games")
    keep_transcript(saves / "w1.world", 1940, "wait", [{"t": "Time goes by."}], 12)
    with (saves / "w1.turns").open("a") as f:
        f.write('{"minute": 19')
    assert {g["id"]: g["turns"] for g in client.get("/api/games").json()}["mine/w1"] == 3


def test_nothing_else_can_be_read(tmp_path):
    _, client = owner(tmp_path)
    (tmp_path / "secret.turns").write_text('{"minute": 1, "typed": "x", "shown": "y"}\n')
    for gid in ("mine/..%2Fsecret", "mine/none", "friend/ann", "test/..%2F..%2Fsecret"):
        assert client.get(f"/api/games/{gid}").status_code == 404, gid


def test_friends_cannot_read_games(tmp_path):
    _, friend, _, _ = shared_app(tmp_path)
    for url in ("/games", "/api/games", "/api/games/friend/bo/g1"):
        assert friend("ann").get(url).status_code == 404, url
