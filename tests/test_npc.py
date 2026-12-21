"""Milestone 3: conversation, memory, witnesses. MockLLM only."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


def intent(*steps) -> str:
    return json.dumps({"actions": [{"action": a, "target": t} for a, t in steps]})


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


def at_inn(world, name="Ada"):
    cid = actions.join(world, name)
    actions.move(world, cid, "market")
    actions.move(world, cid, "inn")
    return cid


async def turn(world, cid, steps, speaker, narrator=None, text="hello"):
    return [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(*steps)),
                                       narrator=narrator or MockLLM(), speaker=speaker, text=text)]


async def test_conversation_is_streamed_and_remembered(world):
    cid = at_inn(world)
    voice = MockLLM().script("What'll you have?", "Same as before.")
    events = await turn(world, cid, [("talk", "innkeeper")], voice, text="say hello")
    assert events[0] == {"speaker": "Isa Tanner"}
    assert "".join(e.get("say", "") for e in events) == "What'll you have?"
    assert world.state.characters[cid].talking_to == "isa"
    await turn(world, cid, [("talk", "")], voice, text="and another thing")  # no name: same partner
    second = voice.calls[1]["system"]
    assert "say hello" in second and "What'll you have?" in second


async def test_a_person_gets_only_their_own_secret_and_memories(world):
    cid = at_inn(world)
    actions.remember(world, cid, "piers", "PIERS-ONLY-MEMORY")
    voice = MockLLM()
    narrator = MockLLM()
    await turn(world, cid, [("talk", "Isa")], voice, narrator)
    system = voice.calls[0]["system"]
    assert "brother is with the poachers" in system
    assert "hoarding" not in system and "forged" not in system and "PIERS-ONLY" not in system
    assert "poachers" not in actions.observe(world, cid).__repr__()


async def test_walking_away_is_remembered(world):
    cid = at_inn(world)
    await turn(world, cid, [("talk", "Isa")], MockLLM())
    await turn(world, cid, [("move", "market")], MockLLM())
    assert "walking away" in world.state.memories["isa"][-1]["text"]
    assert world.state.characters[cid].talking_to is None


async def test_people_notice_property_taken_but_not_pebbles(world):
    cid = at_inn(world)
    voice = MockLLM().script("Oi, that's my bread.")
    events = await turn(world, cid, [("take", "bread")], voice)
    assert {"speaker": "Isa Tanner"} in events
    assert any("took the heel of bread" in m["text"] for m in world.state.memories["isa"])
    before = len(world.state.memories["isa"])
    found = json.dumps({"listed": "", "plausible": True, "name": "straw", "description": "A bit of straw."})
    quiet = MockLLM()
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(("take", "straw")), found),
                                         narrator=MockLLM(), speaker=quiet, text="take straw")]
    assert quiet.calls == [] and len(world.state.memories["isa"]) == before


async def test_silent_witness_says_nothing_but_remembers(world):
    cid = at_inn(world)
    events = await turn(world, cid, [("other", "juggle")], MockLLM(default="SILENT"))
    assert not any("speaker" in e for e in events)
    assert "juggle" in world.state.memories["isa"][-1]["text"]


async def test_memory_survives_reload_and_is_visible_to_later_characters(tmp_path):
    path = tmp_path / "w.world"
    w = World.create(path, load_module(PACK))
    cid = at_inn(w)
    await turn(w, cid, [("talk", "Isa")], MockLLM().script("Mind your boots."), text="hi")
    w.close()
    w = World.load(path)
    bo = at_inn(w, "Bo")
    assert "Ada said" in npc.persona(w, bo, "isa") and "Mind your boots." in npc.persona(w, bo, "isa")
    w.close()


def stranger(plausible=True, name="Mabel", listed="") -> str:
    return json.dumps({"listed": listed, "plausible": plausible, "name": name, "description": "Sells onions.",
                       "want": "A good day's sales.", "private": "Her son is ill.", "knows": ["The toll hurts."]})


async def test_anyone_in_the_crowd_becomes_a_lasting_person(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    interp = MockLLM().script(intent(("talk", "the onion seller")), stranger())
    voice = MockLLM().script("Onions, penny a string.", "You again.")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=voice, text="hi")]
    assert {"speaker": "Mabel"} in events
    assert "The toll hurts." in voice.calls[0]["system"] and "son is ill" in voice.calls[0]["system"]
    again = await turn(world, cid, [("talk", "onion seller")], voice)  # no new generation
    assert {"speaker": "Mabel"} in again and len(world.state.extras) == 1
    assert "son is ill" not in repr(actions.observe(world, cid))


async def test_no_strangers_where_there_is_no_crowd_or_it_is_implausible(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(("talk", "the king")), stranger(False)),
                                         narrator=MockLLM(), speaker=MockLLM(), text="hail the king")]
    assert "notice" in events[0] and world.state.extras == {}
    with pytest.raises(actions.ActionError):
        for p in ("mill", "tower"):
            world.state.characters[cid].place = p
        actions.add_person(world, cid, {"name": "Ghost", "place": "tower", "description": "x"})


async def test_junk_in_the_listed_field_is_ignored(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(("talk", "the king")), stranger(True, listed="no")),
                                         narrator=MockLLM(), speaker=MockLLM(), text="hail the king")]
    assert "anyone like 'the king'" in events[0]["notice"]


async def test_authored_people_get_their_knowledge(world):
    cid = at_inn(world)
    assert "Wat drinks more" in npc.persona(world, cid, "isa")
    assert "rat poison" not in npc.persona(world, cid, "isa")


async def test_failed_reply_remembers_nothing(world):
    cid = at_inn(world)

    class Down(MockLLM):
        async def stream(self, *a, **k):
            raise ConnectionError
            yield  # pragma: no cover

    events = await turn(world, cid, [("talk", "Isa")], Down())
    assert any("can't answer" in e.get("notice", "") for e in events)
    assert world.state.memories.get("isa", []) == []
