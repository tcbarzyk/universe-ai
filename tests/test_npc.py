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


def quiet_module():
    """The pack without its mystery: these tests are about talk and claims, and clues would add model calls."""
    m = load_module(PACK)
    people = {k: p.model_copy(update={"account": ""}) for k, p in m.people.items()}
    return m.model_copy(update={"clues": {}, "stakes": {}, "happenings": {}, "endings": [], "people": people, "setting": m.setting.model_copy(update={"rumours": True})})


@pytest.fixture
def world():
    w = World.create(":memory:", quiet_module())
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
    w = World.create(path, quiet_module())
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


async def tell(world, cid, who, said, told):
    reply = json.dumps({"claims": [], "told": told})
    interp = MockLLM().script(intent(("talk", who)), reply)
    voice = MockLLM().script("I'll think on that.")
    [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=voice, text=said)]


async def test_what_you_tell_someone_can_spread_once_it_falls_due(world):
    cid = at_inn(world)
    await tell(world, cid, "Isa", "I saw lantern light at the mill", ["Ada saw lantern light at the mill."])
    end = world.state.loose_ends[0]
    assert not end.resolved and end.due > world.state.minute
    assert actions.catch_up(world) == []  # nothing is worked out before it is due
    actions.wait(world, cid, 1000)
    outcome = actions.catch_up(world)
    assert [o[0] for o in outcome] == ["isa"] and world.state.loose_ends[0].resolved
    assert actions.catch_up(world) == []  # only once
    to = outcome[0][1]
    if to:
        assert any("Ada said: Ada saw lantern light" in b.text for b in world.state.held(to, "belief"))


async def test_the_same_history_gives_the_same_outcome(tmp_path):
    outcomes = []
    for n in range(2):
        w = World.create(tmp_path / f"{n}.world", quiet_module())
        cid = at_inn(w)
        await tell(w, cid, "Isa", "I saw lantern light", ["Ada saw lantern light at the mill."])
        actions.wait(w, cid, 1000)
        outcomes.append((w.state.loose_ends[0].due, actions.catch_up(w)))
        w.close()
    assert outcomes[0] == outcomes[1]
    w = World.load(tmp_path / "0.world")  # and replaying the saved events rebuilds the same state
    assert w.state.loose_ends[0].resolved
    w.close()


async def test_gossip_reaches_people_who_are_tied_and_can_be_overheard_in_talk(world):
    cid = at_inn(world)
    world.state.loose_ends.append(__import__("rpg.world", fromlist=["LooseEnd"]).LooseEnd(
        id="le1", person="isa", text="Ada saw lantern light.", source=cid, due=0))
    found = set()
    for n in range(40):  # many different loose ends: with 60% pass-on, some must reach Wat or Piers
        world.state.loose_ends[0].id, world.state.loose_ends[0].resolved = f"x{n}", False
        found |= {to for _, to in actions.catch_up(world) if to}
    assert found <= {"wat", "piers", "rafe"} and found  # only people Isa is tied to


async def test_open_loose_ends_are_capped(world):
    cid = at_inn(world)
    for n in range(20):
        actions.disclose(world, cid, "isa", f"Ada saw something odd number {n} at the mill.")
    assert len([e for e in world.state.loose_ends if not e.resolved]) == actions.MAX_OPEN_ENDS


def verdict(claim_id, v="true", evidence="You see sacks stacked high behind the scale.") -> str:
    return json.dumps({"verdicts": [{"id": claim_id, "verdict": v, "evidence": evidence}]})


def told_claim(world, cid, text="Piers says the miller sends a cart downriver at night."):
    assert actions.claim(world, cid, "piers", text)
    return actions.journal(world, cid)[0]["id"]


async def test_a_claim_is_settled_when_the_player_sees_something_relevant(world):
    from rpg import check
    cid = actions.join(world, "Ada")
    claim_id = told_claim(world, cid)
    judge = MockLLM().script(verdict(claim_id))
    for place in ("market", "priory", "mill"):
        actions.move(world, cid, place)
    notes = await check.check_claims(world, cid, "You walk to the mill and see the miller's cart.", judge)
    assert notes and notes[0].startswith("Journal: Confirmed")
    entry = actions.journal(world, cid)[0]
    assert entry["status"] == "true" and "sacks" in entry["note"]
    assert any(s.kind == "fact" and s.status == "true" for s in world.state.statements)  # now an established truth
    assert "Piers says the miller" not in repr(await check.check_claims(world, cid, "the miller's cart", MockLLM()))
    assert not actions.verify(world, cid, claim_id, "disproved", "You see nothing of the sort at all.")  # stays settled


async def test_unrelated_moments_cost_no_model_call_and_unknown_changes_nothing(world):
    from rpg import check
    cid = actions.join(world, "Ada")
    told_claim(world, cid, "Hawise says snares were found near Ashwell.")  # nothing like it on the bridge
    judge = MockLLM()
    assert [c.id for c in check.candidates(world, cid, "You wait.")] == []
    assert await check.check_claims(world, cid, "You wait.", judge) == [] and judge.calls == []
    claim_id = told_claim(world, cid)
    for place in ("market", "priory", "mill"):
        actions.move(world, cid, place)
    vague = MockLLM().script(verdict(claim_id, "unknown", ""))
    assert await check.check_claims(world, cid, "the miller's cart", vague) == []
    assert actions.journal(world, cid)[0]["status"] == "claim"
    assert await check.check_claims(world, cid, "the miller's cart", MockLLM().script("garbage")) == []


async def test_the_judge_sees_the_secret_of_whoever_a_claim_is_about_by_role_or_name(world):
    from rpg import check
    cid = actions.join(world, "Ada")
    told_claim(world, cid)  # "the miller", never "Aldous"
    for place in ("market", "priory", "mill"):
        actions.move(world, cid, place)
    judge = MockLLM()
    await check.check_claims(world, cid, "the miller's cart", judge)
    assert "hoarding grain" in judge.calls[0]["prompt"] and "forged" not in judge.calls[0]["prompt"]


async def test_what_you_were_just_told_is_never_its_own_proof(world):
    cid = at_inn(world)
    claims = json.dumps({"claims": ["Isa says the drovers dodge the toll by the woods paths."], "told": []})
    judge_would_confirm = verdict("pc1-1", "true", "You hear Isa say it herself.")
    interp = MockLLM().script(intent(("talk", "Isa")), claims, judge_would_confirm)
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(),
                                         speaker=MockLLM().script("Drovers go round by the woods paths now."), text="any news?")]
    assert not any("Journal:" in e.get("notice", "") for e in events)
    assert actions.journal(world, cid)[0]["status"] == "claim"
    assert len(interp.calls) == 2  # interpreter + extraction only: nothing was put to the judge


async def test_a_person_repeating_themselves_never_settles_their_own_earlier_claim(world):
    cid = at_inn(world)
    claims = json.dumps({"claims": ["Isa says the drovers dodge the toll by the woods paths."], "told": []})
    first = MockLLM().script(intent(("talk", "Isa")), claims)
    async for _ in play_turn(world, cid, interpreter=first, narrator=MockLLM(),
                             speaker=MockLLM().script("Drovers go round by the woods paths."), text="any news?"):
        pass
    eager = verdict("pc1-1", "true", "You hear Isa say it again, so it is true.")
    second = MockLLM().script(intent(("talk", "Isa")), json.dumps({"claims": [], "told": []}), eager)
    events = [e async for e in play_turn(world, cid, interpreter=second, narrator=MockLLM(),
                                         speaker=MockLLM().script("Aye, the woods paths, like I said."), text="the woods paths again?")]
    assert not any("Journal:" in e.get("notice", "") for e in events)
    assert actions.journal(world, cid)[0]["status"] == "claim" and len(second.calls) == 2


async def test_checking_happens_during_play_and_replays(tmp_path):
    path = tmp_path / "w.world"
    w = World.create(path, quiet_module())
    cid = actions.join(w, "Ada")
    claim_id = told_claim(w, cid)
    actions.move(w, cid, "market")
    actions.move(w, cid, "priory")
    interp = MockLLM().script(intent(("move", "mill")), verdict(claim_id, "disproved", "The cart in the yard is empty and rotting."))
    events = [e async for e in play_turn(w, cid, interpreter=interp, narrator=MockLLM(), speaker=MockLLM(), text="go to the mill")]
    assert any("Disproved" in e.get("notice", "") for e in events)
    w.close()
    w = World.load(path)
    assert actions.journal(w, cid)[0]["status"] == "disproved"
    w.close()


async def test_authored_people_get_their_knowledge(world):
    cid = at_inn(world)
    assert "lantern light" in npc.persona(world, cid, "wat")
    assert "rat poison" not in npc.persona(world, cid, "wat")


async def test_failed_reply_remembers_nothing(world):
    cid = at_inn(world)

    class Down(MockLLM):
        async def stream(self, *a, **k):
            raise ConnectionError
            yield  # pragma: no cover

    events = await turn(world, cid, [("talk", "Isa")], Down())
    assert any("can't answer" in e.get("notice", "") for e in events)
    assert world.state.held("isa", "memory") == []
