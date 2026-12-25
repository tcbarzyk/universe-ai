"""What player agents broke: junk in the journal, inventions taken up, commands misread."""
import asyncio
import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, onair, turn, writer
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "w.world", load_module("packs/night_shift"))
    c = actions.join(w, "Sam", [])
    w.state.running = None
    return w, c


@pytest.mark.parametrize("slot, value, kept", [
    ("thing", "page nine", ""), ("thing", "a coffee jar", ""), ("where", "in this chair", ""),
    ("where", "my kitchen", "at home"), ("where", "the booth", "at the control booth"),
])
def test_only_real_places_and_things_are_noted(town, slot, value, kept):
    assert npc._real(town[0], slot, value).lower() == kept


def test_a_named_person_comes_with_what_they_are_and_a_made_up_one_with_nothing(town):
    w, c = town
    assert "chemist" in writer.named(w, c, "ines", "Pell is a taxi driver").lower()
    assert writer.named(w, c, "pell", "Pell, you are a taxi driver") == ""
    assert "Castellano" in writer.unknown(w, c, "who is Castellano to you?")


def test_opening_what_nothing_shuts_looks_into_it(town):
    w, c = town
    w.state.characters[c].place = "studio"
    from rpg import craft
    out = asyncio.run(craft.use(w, c, "desk drawer", "opens", "", MockLLM(), []))
    assert "open already" in out[0] and len(out) > 1


def test_somebody_shut_away_can_be_spoken_to_by_name(town):
    w, c = town
    w.state.characters[c].place = "corridor"
    assert "lorraine" in actions.through_door(w, c)
    assert turn._at_the_door(w, c, "Lorraine, open the door.")[0] == "lorraine"
    assert turn._at_the_door(w, c, "knock on the door and say: Lorraine, it's me")[0] == "lorraine"
    assert turn._at_the_door(w, c, "Is anyone there?") is None
    w.state.characters[c].place = "lobby"
    assert turn._at_the_door(w, c, "Lorraine, open the door.") is None


def test_going_on_air_and_saying_something_is_both(town):
    w, c = town
    assert [s["action"] for s in onair.plain(w, c, "go on air and say Rex is dead")] == ["on_air", "talk"]
    w.state.characters[c].place = "lobby"
    with pytest.raises(actions.ActionError, match="Studio A"):
        onair.switch(w, c, True)


def test_nobody_speaks_in_a_scene_from_somewhere_else(town):
    w, c = town
    w.commit(actions.Event(type="staged", data={"id": "bulletin", "key": "bulletin@1", "stage": 0, "away": True}))
    w.state.characters[c].place = "studio"
    w.state.errands["ines"] = ["booth", w.state.minute + 600, "booth"]
    w.state.things["ines"].at = "booth"

    async def go():
        return [e async for e in turn.scene_turn(w, c, MockLLM(["Hello."]), None)]

    assert not [e for e in asyncio.run(go()) if "speaker" in e or "Ines comes" in e.get("t", "")]


def test_whoever_rang_you_can_be_rung_back(town):
    w, c = town
    from rpg import phones
    w.state.characters[c].place = "lobby"
    w.commit(actions.Event(type="ringing", character=c, data={
        "who": "lorraine", "say": "Hello?", "key": "k", "place": "lobby", "until": 9999, "due": w.state.minute}))
    assert "lorraine" not in phones.numbers(w, c)
    phones.answer(w, c)
    assert "lorraine" in phones.numbers(w, c)


def test_only_the_words_are_broadcast(town):
    w, c = town
    w.state.characters[c].place = "studio"
    onair.switch(w, c, True)
    assert "go on air" not in onair.announce(w, c, "go on air and say Rex is dead")[0]
