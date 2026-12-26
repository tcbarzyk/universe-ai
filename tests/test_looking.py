"""Looking at a thing and searching a room: no dice, and only the town's own words (D-058)."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, writer
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACKS = Path(__file__).parent.parent / "packs"


@pytest.fixture
def studio(tmp_path):
    w = World.create(tmp_path / "n.world", load_module(PACKS / "night_shift"), seed="t")
    c = actions.join(w, "Sam", [])
    w.state.characters[c].place = "studio"
    return w, c


async def say(w, c, line, action, target=""):
    reader = MockLLM(default=json.dumps({"actions": [{"action": action, "target": target}]}))
    return [e async for e in play_turn(w, c, text=line, interpreter=reader, narrator=MockLLM(), speaker=MockLLM())]


@pytest.mark.parametrize("line,action,target", [
    ("look around", "look", ""), ("I look at the room", "examine", "the room"), ("look at studio a", "examine", "Studio A"),
    ("look for blood on the window frame", "examine", "window frame"), ("search", "search", ""),
    ("search the room", "search", "the room"), ("search this room", "examine", "this room")])
async def test_every_deliberate_look_round_takes_ten_minutes_and_no_roll(studio, line, action, target):
    w, c = studio
    before = w.state.minute
    events = await say(w, c, line, action, target)
    assert not w.state.rolls, events
    assert w.state.minute - before >= actions.SEARCH


async def test_asking_where_you_are_is_only_looking(studio):
    w, c = studio
    before = w.state.minute
    await say(w, c, "where am I?", "look")
    assert w.state.minute == before


def test_what_is_in_something_takes_looking_at_it(studio):
    w, c = studio
    w.state.characters[c].place = "lobby"
    assert "cardigan" not in [t.id for t in actions.search(w, c)]
    text, _ = actions.look_at(w, c, actions.examine(w, c, "lost property box"))
    assert "You find: " in text and w.state.things["cardigan"].hidden is None
    again, _ = actions.look_at(w, c, actions.examine(w, c, "lost property box"))
    assert again.endswith(actions.NOTHING_MORE)


@pytest.mark.parametrize("town", sorted(p.name for p in PACKS.iterdir() if (p / "module.toml").exists()))
def test_every_hidden_thing_has_a_spot(town):
    m = load_module(PACKS / town)
    for key, item in m.items.items():
        if item.hidden is not None:
            assert item.lies or item.within or any(key in o.inside for o in m.items.values()), key


def test_who_knows_a_spot_is_told_it(studio):
    w, c = studio
    assert "the tape marked L was in the tape rack in Studio A" in npc.known_spots(w, "ines")
    assert npc.known_spots(w, "lorraine") == ""
    assert "tape rack" in writer._person(w, c, "ines", True)


def test_the_tape_takes_looking_in_the_rack(studio):
    w, c = studio
    assert "tape_l" not in [t.id for t in actions.search(w, c)]
    assert "tape_l" in [t.id for t in actions.search(w, c, holder="taperack")]


def test_a_closed_thing_says_so_and_does_not_claim_to_be_empty(tmp_path):
    w = World.create(tmp_path / "s.world", load_module(PACKS / "sallow"), seed="s")
    c = actions.join(w, "Jo", [])
    w.state.things["tin"].hidden = None
    text, _ = actions.look_at(w, c, actions.examine(w, c, "tobacco tin"))
    assert text.endswith(actions.SHUT_AWAY["sealed"]) and actions.NOTHING_MORE not in text
    assert actions.look_round(w, c)[0] == "You find nothing lying hidden."


async def test_searching_a_thing_is_looking_at_it_and_no_model_writes_it(studio):
    w, c = studio
    w.state.characters[c].place = "lobby"
    reader = MockLLM(default=json.dumps({"actions": [{"action": "search", "target": "lost property box"}]}))
    teller = MockLLM()
    events = [e async for e in play_turn(w, c, text="search the box", interpreter=reader, narrator=teller, speaker=teller)]
    assert any("You find: " in e.get("t", "") for e in events) and not teller.calls
