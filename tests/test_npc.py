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
    sent = [m["content"] for m in voice.calls[1]["messages"]]
    assert sent[:2] == ["say hello", "What'll you have?"]  # earlier talk comes back as real dialogue turns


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
    assert "walking away" in world.state.held("isa", "memory")[-1].text
    assert world.state.characters[cid].talking_to is None


async def test_people_notice_property_taken_but_not_pebbles(world):
    cid = at_inn(world)
    voice = MockLLM().script("Oi, that's my bread.")
    events = await turn(world, cid, [("take", "bread")], voice)
    assert {"speaker": "Isa Tanner"} in events
    assert any("took the heel of bread" in m.text for m in world.state.held("isa", "memory"))
    before = len(world.state.held("isa", "memory"))
    found = json.dumps({"listed": "", "plausible": True, "name": "straw", "description": "A bit of straw."})
    quiet = MockLLM()
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(("take", "straw")), found),
                                         narrator=MockLLM(), speaker=quiet, text="take straw")]
    assert quiet.calls == [] and len(world.state.held("isa", "memory")) == before


async def test_silent_witness_says_nothing_but_remembers(world):
    cid = at_inn(world)
    events = await turn(world, cid, [("other", "juggle")], MockLLM(default="SILENT"))
    assert not any("speaker" in e for e in events)
    assert "juggle" in world.state.held("isa", "memory")[-1].text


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
                       "want": "A good day's sales.", "private": "Her son is ill.", "knows": ["The toll hurts."], "background": "Born in Millbrook; her mother sold onions before her.", "temperament": "Brisk and tired.",
                       "voice": "Calls everyone love.", "lines": ["Onions, love, penny a string."]})


async def test_anyone_in_the_crowd_becomes_a_lasting_person(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    interp = MockLLM().script(intent(("talk", "the onion seller")), stranger())
    voice = MockLLM().script("Onions, penny a string.", "You again.")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=voice, text="hi")]
    assert {"speaker": "Mabel"} in events
    assert "Born in Millbrook" in voice.calls[0]["system"]
    assert "The toll hurts." in voice.calls[0]["system"] and "son is ill" in voice.calls[0]["system"]
    again = await turn(world, cid, [("talk", "onion seller")], voice)  # no new generation
    assert {"speaker": "Mabel"} in again and len(world.state.improvised("person")) == 1
    assert "son is ill" not in repr(actions.observe(world, cid))


async def test_no_strangers_where_there_is_no_crowd_or_it_is_implausible(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(("talk", "the king")), stranger(False)),
                                         narrator=MockLLM(), speaker=MockLLM(), text="hail the king")]
    assert "notice" in events[0] and world.state.improvised("person") == []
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


async def test_personality_and_regard_shape_the_prompt(world):
    cid = at_inn(world)
    system = npc.persona(world, cid, "isa")
    assert "Warm on top" in system and "Drink or doorway" in system and "undecided about Ada" in system
    other = npc.persona(world, cid, "piers")
    assert "Drink or doorway" not in other and "businesslike" in other


async def test_taking_things_in_front_of_people_sours_them_and_is_capped(world):
    cid = at_inn(world)
    voice = MockLLM(default="SILENT")
    for _ in range(5):
        world.commit(actions.Event(type="regarded", character=cid, data={"person": "isa", "delta": -1}))
    assert world.state.regard_of("isa", cid) == -3
    assert "hostile to Ada" in npc.persona(world, cid, "isa")
    cid2 = actions.join(world, "Bo")  # regard is personal, not shared
    assert world.state.regard_of("isa", cid2) == 0
    cid3 = at_inn(world, "Cy")
    await turn(world, cid3, [("take", "bread")], voice)
    assert world.state.regard_of("isa", cid3) == -1


async def test_earlier_exchanges_arrive_as_dialogue_turns(world):
    cid = at_inn(world)
    voice = MockLLM().script("First answer.", "Second answer.", "Third.")
    await turn(world, cid, [("talk", "Isa")], voice, text="say to Isa: Hello")
    await turn(world, cid, [("talk", "Isa")], voice, text="Where do you hail from?")
    await turn(world, cid, [("talk", "Isa")], voice, text="And your brother?")
    msgs = voice.calls[2]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant", "user"]
    assert msgs[0]["content"] == "Hello" and msgs[1]["content"] == "First answer."  # prefix stripped
    assert msgs[-1]["content"] == "And your brother?"
    assert "First answer." not in voice.calls[2]["system"]  # not repeated as a memory too


async def test_engine_prompts_take_their_setting_from_the_module(world):
    from rpg.module import Setting
    cid = at_inn(world)
    assert "medieval" in npc.persona(world, cid, "isa")
    world.module = world.module.model_copy(update={"setting": Setting(
        description="a drifting space station", speech="Speak in clipped radio talk.", never_found=["rope"])})
    system = npc.persona(world, cid, "isa")
    assert "drifting space station" in system and "clipped radio talk" in system and "medieval" not in system
    with pytest.raises(actions.ActionError):
        actions.add_found(world, cid, "rope", "A coil of rope.")


async def test_people_have_a_past_to_answer_from(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    system = npc.persona(world, cid, "piers")
    assert "Wexcombe" in system and "ropemaker" in system
    assert "Wexcombe" not in npc.persona(world, cid, "isa")


async def test_ties_and_offstage_people(world):
    cid = at_inn(world)
    system = npc.persona(world, cid, "isa")
    assert "Rafe Tanner is Isa Tanner's younger brother" in system and "not here" in system
    assert "poachers" in system  # her own secret
    assert "Rafe" not in " ".join(p.name for p in actions.observe(world, cid).people)  # off-stage: not in the room
    assert "hurt hand" not in system and "hurt hand" in npc.persona(world, cid, "hawise")


async def test_what_people_tell_you_becomes_journal_claims(world):
    cid = at_inn(world)
    claims = json.dumps({"claims": ["Isa says drovers are dodging the toll by the woods paths.", "hi"]})
    interp = MockLLM().script(intent(("talk", "Isa")), claims)
    voice = MockLLM().script("Drovers go round by the woods now.")
    [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=voice, text="any news?")]
    entries = actions.journal(world, cid)
    assert [e["text"] for e in entries] == ["Isa says drovers are dodging the toll by the woods paths."]
    assert entries[0]["from"] == "Isa Tanner" and entries[0]["status"] == "claim"
    other = actions.join(world, "Bo")
    assert actions.journal(world, other) == []  # a journal is personal
    assert actions.claim(world, cid, "isa", "Isa says drovers are dodging the toll by the woods paths!") is False  # no duplicates


async def test_bad_extraction_never_breaks_the_conversation(world):
    cid = at_inn(world)
    interp = MockLLM().script(intent(("talk", "Isa")), "not json at all")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(),
                                         speaker=MockLLM().script("Fine day."), text="hi")]
    assert {"speaker": "Isa Tanner"} in events and actions.journal(world, cid) == []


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
    assert world.state.held("isa", "memory") == []
