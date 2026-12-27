import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, agency, deeds, improv, needs, npc
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.verbs import pass_time

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def at(world, place):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    if place != "market":
        actions.move(world, cid, place)
    return cid


def carry(world, cid, iid):
    world.commit(actions.Event(type="took", character=cid, data={"item": iid}))


async def turn(world, cid, *steps, judged=(), text="x"):
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": list(steps)}), *map(json.dumps, judged))
    return [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(),
                                       speaker=MockLLM(default="Aye."), text=text)]


def said(events):
    return " ".join(e.get("notice", "") for e in events)


async def test_a_need_shows_where_it_is_and_gets_worse(world):
    cid = at(world, "market")
    first = await turn(world, cid, {"action": "move", "target": "smithy"})
    assert "mended pikes" in said(first) and "mended pikes" not in said(await turn(world, cid, {"action": "look"}))
    assert not any(lead["kind"] == "trouble" for lead in actions.leads(world, cid))  # a look is not being told
    needs.hear(world, cid, "osric_pay")
    assert "has not been paid" in actions.leads(world, cid)[0]["notes"][0]["text"]
    pass_time(world, cid, 5 * 24 * 60)
    assert "forge is cold" in said(await turn(world, cid, {"action": "look"}))
    assert "let the forge go out" in needs.on_their_mind(world, cid, "osric")


async def test_handing_over_what_is_needed_fills_it(world):
    cid = at(world, "priory")
    carry(world, cid, "herbs")
    events = await turn(world, cid, {"action": "give", "target": "herbs", "to": "Benet"}, judged=[{"took": "junk"}])
    told = "".join(e.get("t", "") for e in events)
    assert told.count("sickbeds") == 1 and not any("say" in e for e in events)  # as written, and nobody tells it again
    assert world.state.needs_met == {"benet_herbs": "done"}
    assert world.state.regard_of("benet", cid) >= 2


def test_a_grudge_is_eased_by_sorry_once_and_cleared_by_giving_back(world):
    cid = at(world, "smithy")
    deeds.offence(world, cid, "theft", "took the hammer", "osric", "tools")
    deeds.offence(world, cid, "damage", "broke the anvil", "osric", "anvil")
    assert "you broke the anvil" in actions.barred(world, cid, "osric")
    assert "holds less" in needs.apologise(world, cid, "osric")
    needs.apologise(world, cid, "osric")
    assert "Words will not do" in needs.apologise(world, cid, "osric")
    assert [g["item"] for g in needs.held(world, cid, "osric")] == ["anvil"]
    needs.gift(world, cid, "osric", "anvil", "returned", False)
    needs.ease(world, cid, "osric", 9)
    assert not actions.barred(world, cid, "osric")


async def test_mending_what_you_broke_answers_for_it(world, monkeypatch):
    from rpg import rules

    class Six:
        def __init__(self, *a):
            pass

        def randint(self, *a):
            return 6

    monkeypatch.setattr(rules.random, "Random", Six)
    cid = at(world, "market")
    world.commit(actions.Event(type="judged", data={"item": "stalls", "breakable": True, "portion": ""}))
    world.commit(actions.Event(type="broke", character=cid, data={"item": "stalls"}))
    deeds.offence(world, cid, "damage", "broke the stalls", "piers", "stalls")
    judge = MockLLM(default=json.dumps({"possible": True, "why_not": "", "risky": False, "unseen": False,
                                        "effects": [{"kind": "mend", "thing": "market stalls"}]}))
    out = await improv.perform(world, cid, "mend the stalls", {}, judge)
    assert "stalls" not in world.state.broken and not needs.held(world, cid, "piers") and "mended" in " ".join(out.notices)


def test_a_comforting_lie_fills_a_need_until_the_truth_is_heard(world):
    cid = at(world, "kettle")
    assert needs.told(world, cid, "isa", "rafe_home")
    assert "isa_brother" in world.state.needs_met and not needs.expose(world, cid)
    pass_time(world, cid, needs.FOUND_OUT_AFTER)
    heard = needs.expose(world, cid)
    assert "knows you lied" in heard[0] and "isa_brother" not in world.state.needs_met
    assert actions.barred(world, cid, "isa")


def test_the_truth_is_never_found_out_and_blame_can_be_shifted(world):
    cid = at(world, "kettle")
    needs.told(world, cid, "isa", "rafe_alive")
    deeds.offence(world, cid, "damage", "broke the settle", "isa", "")
    assert needs.blamed(world, cid, "isa", "piers") and not needs.held(world, cid, "isa")
    assert [x["about"] for x in world.state.lies] == ["piers"]


def test_replaying_gives_the_same_grudges_and_needs(world, tmp_path):
    cid = at(world, "smithy")
    deeds.offence(world, cid, "theft", "took the hammer", "osric", "tools")
    needs.notice(world, cid)
    needs.told(world, cid, "osric", "smith_paid")
    before = world.state.model_dump()
    world.close()
    assert World.load(tmp_path / "w.world").state.model_dump() == before


async def test_saying_sorry_in_talk_counts(world):
    cid = at(world, "smithy")
    deeds.offence(world, cid, "damage", "broke the anvil", "osric", "anvil")
    events = await turn(world, cid, {"action": "talk", "target": "Osric"}, text="Osric, I am sorry about the anvil")
    assert "holds less" in said(events)


async def test_the_smith_gives_the_tools_once_you_see_them_after_they_are_paid(world):
    cid = at(world, "market")
    world.commit(actions.Event(type="changed", character=cid, data={"stake": "smithdebt", "to": "paid"}))
    assert "puts" not in said(await turn(world, cid, {"action": "look"}))
    events = await turn(world, cid, {"action": "move", "target": "smithy"})
    assert "hatchet" in said(events) and {"knife", "hatchet"} <= {t.id for t in actions.observe(world, cid).carried}


async def test_a_deed_that_is_not_the_storys_is_still_attempted(world):
    cid = at(world, "smithy")
    events = await turn(world, cid, {"action": "change", "target": "mend the tool rack"}, text="mend the tool rack")
    assert "can't do that here" not in said(events)


async def test_from_the_doorstep_you_can_make_amends_but_touch_nothing(world):
    cid = at(world, "market")
    deeds.offence(world, cid, "violence", "struck Prior Benet", "benet", "")
    assert "doorstep" in said(await turn(world, cid, {"action": "move", "target": "priory"}))
    assert "not let in" in said(await turn(world, cid, {"action": "take", "target": "sage"}))
    carry(world, cid, "herbs")
    await turn(world, cid, {"action": "give", "target": "herbs", "to": "Benet"}, judged=[{"took": "junk"}])
    assert not actions.barred(world, cid, "benet") and not actions.doorkeeper(world, cid)


async def test_an_arrest_takes_your_weapons_and_you_get_them_back_once_forgiven(world):
    cid = at(world, "smithy")
    carry(world, cid, "hatchet")
    deeds.offence(world, cid, "violence", "struck Wat", "wat", "")
    agency.detain(world, cid, "rooke")
    events = await turn(world, cid, {"action": "look"})
    assert "keeps your hatchet" in said(events) and not actions.observe(world, cid).carried
    assert world.state.things["hatchet"].at == "rooke"
    assert "will not hand them back" in agency.reclaim(world, cid)
    needs.ease(world, cid, "wat", 9)
    assert "gives you back" in agency.reclaim(world, cid)
    assert [t.id for t in actions.observe(world, cid).carried] == ["hatchet"]


def test_you_can_walk_out_of_a_lockup_you_were_carried_into(world):
    cid = actions.join(world, "Ada")
    agency.detain(world, cid, "rooke")
    pass_time(world, cid, 30 * 60)
    agency.release(world, cid)
    assert actions.move(world, cid, "priory").id == "priory"


def test_a_person_knows_what_they_have_handed_over(world):
    cid = at(world, "smithy")
    needs.told(world, cid, "osric", "smith_paid")
    assert "already handed Ada your plain knife and your hatchet" in needs.on_their_mind(world, cid, "osric")


async def test_a_trouble_is_written_down_once_they_have_spoken_of_it(world):
    cid = at(world, "smithy")
    trouble = lambda: [x["notes"][0]["id"] for x in actions.leads(world, cid) if x["kind"] == "trouble"]
    await npc.voiced(world, cid, "osric", "Morning.", MockLLM(default=json.dumps({"told": []})))
    assert trouble() == []
    for _ in range(3):  # he can say it whenever he is asked, not one reply in four, until he has
        assert "What troubles you" in needs.on_their_mind(world, cid, "osric")
        actions.remember(world, cid, "osric", "They said hello.")
    await npc.voiced(world, cid, "osric", "I have not been paid.", MockLLM(default=json.dumps({"told": ["osric_pay", "junk"]})))
    assert trouble() == ["osric_pay"]
    assert "What troubles you" not in needs.on_their_mind(world, cid, "osric")
