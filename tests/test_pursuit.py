import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, agency, deeds, needs, npc, resolve, rules
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.verbs import pass_time

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def at(world, *places):
    cid = actions.join(world, "Ada")
    for place in places:
        actions.move(world, cid, place)
    return cid


def sixes(monkeypatch):
    class Six:
        def __init__(self, *a):
            pass

        def randint(self, *a):
            return 6

    monkeypatch.setattr(rules.random, "Random", Six)


async def turn(world, cid, *steps, text="x", judged=()):
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": list(steps)}), *map(json.dumps, judged))
    return [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(),
                                       speaker=MockLLM(default="Aye."), text=text)]


def said(events):
    return " ".join(e.get("notice", "") for e in events)


async def test_walking_away_does_not_shake_the_sergeant(world):
    cid = at(world, "market")
    agency.plan(world, "rooke", "arrest", cid, "struck someone")
    for place in ("kettle", "market"):
        await turn(world, cid, {"action": "move", "target": place})
    assert world.state.demands[cid]["by"] == "rooke"


async def test_he_will_not_follow_into_the_wild_but_does_not_forget(world):
    cid = at(world, "camp")
    agency.plan(world, "rooke", "arrest", cid, "struck someone", delay=5)
    events = await turn(world, cid, {"action": "move", "target": "woods"})
    assert "will not follow you" in said(events)
    pass_time(world, cid, 5 * 60)
    assert cid not in world.state.demands and agency.in_hand(world, cid)
    await turn(world, cid, {"action": "move", "target": "camp"})
    assert world.state.demands[cid]["by"] == "rooke"


def test_the_wronged_still_go_to_say_so_and_the_charges_add_up(world):
    cid = at(world, "market")
    agency.plan(world, "rooke", "arrest", cid, "took a hammer")
    deeds.offence(world, cid, "damage", "broke the market stalls", "piers", "stalls")
    plans = {p["who"]: p for p in world.state.plans}
    assert plans["piers"]["do"] == "report" and "and broke the market stalls" in plans["rooke"]["text"]
    assert "go to Margery" in npc.persona(world, cid, "piers")


def test_someone_who_has_forgiven_you_lets_you_in_until_you_wrong_again(world):
    cid = at(world, "market")
    deeds.offence(world, cid, "violence", "struck Prior Benet", "benet", "")
    world.commit(actions.Event(type="stood", character=cid, data={"to": 20, "news": ""}))
    needs.ease(world, cid, "benet", 9)  # your name is still an outlaw's
    assert not actions.barred(world, cid, "benet") and "outlaw" in actions.barred(world, cid, "isa")
    world.commit(actions.Event(type="stood", character=cid, data={"to": 30, "news": ""}))
    assert actions.barred(world, cid, "benet")


async def test_what_you_offer_while_pleading_changes_hands(world, monkeypatch):
    cid = at(world, "market")
    world.commit(actions.Event(type="took", character=cid, data={"item": "lantern"}))
    world.commit(actions.Event(type="demanded", character=cid, data={"by": "rooke", "text": "x"}))
    sixes(monkeypatch)
    await turn(world, cid, {"action": "plead", "target": "Rooke"}, text="I'll give you this lantern if you let me go")
    assert world.state.things["lantern"].at == "rooke" and cid not in world.state.demands


async def test_a_name_called_and_an_action_announced_both_happen(world):
    cid = at(world, "market")
    await turn(world, cid, {"action": "move", "target": "kettle"}, {"action": "talk", "target": "Piers"},
               text="Piers, I'm going to the Kettle now")
    assert world.state.characters[cid].place == "kettle"


def test_a_passer_by_never_takes_a_name_in_use(world):
    assert resolve._unshared(world, "Osric Hale") == "Hale" and resolve._unshared(world, "Wat") == "Young Wat"
    assert resolve._unshared(world, "Agnes Peddar") == "Agnes Peddar"


async def test_hearing_of_a_place_teaches_the_way(world):
    cid = at(world, "market")
    events = await turn(world, cid, {"action": "move", "target": "woods"})
    assert "do not know the way" in said(events)
    actions.hear_of_places(world, cid, "Old Hawise is out in Ashwell woods.")
    assert actions.move(world, cid, "woods").id == "woods"


async def test_knocking_harder_and_threats_are_not_attacks(world):
    from rpg.overrides import _only_blows_that_were_typed as typed
    hit = [{"action": "hit", "target": "Piers"}]
    assert typed(hit, "knock on the shutter again, harder")[0]["action"] == "attempt"
    assert typed(hit, "move your cart or I'll hit you")[0]["action"] == "talk"
    assert typed(hit, "punch Piers in the face")[0]["action"] == "hit"


async def test_giving_back_while_surrendering_moves_the_thing(world):
    cid = at(world, "market", "smithy")
    world.commit(actions.Event(type="made", character=cid, data={"item": "part9", "name": "hammer", "of": "tools",
                                                                 "description": "."}))
    deeds.offence(world, cid, "theft", "took a hammer", "osric", "part9")
    world.commit(actions.Event(type="demanded", character=cid, data={"by": "rooke", "text": "x"}))
    await turn(world, cid, {"action": "yield"}, text="I'm putting the hammer back, I'll come quietly")
    assert not actions.observe(world, cid).carried and not needs.held(world, cid, "osric")


async def test_an_unsupported_line_is_replaced_before_it_is_heard(world):
    cid = at(world, "market")
    checker = MockLLM(default=json.dumps({"ok": False, "problem": "no clerk", "line": "I couldn't say."}))
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "talk", "target": "Piers"}]}))
    events = [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(),
                                         speaker=MockLLM(default="The clerk is inside."), checker=checker, text="hello")]
    assert "".join(e.get("say", "") for e in events) == "I couldn't say."
