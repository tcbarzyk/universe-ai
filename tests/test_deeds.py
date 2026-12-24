import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, deeds, rules
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.verbs import pass_time

PACK = Path(__file__).parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    yield w
    w.close()


def at(world, *places):
    cid = actions.join(world, "Ada")
    for p in places:
        actions.move(world, cid, p)
    return cid


def rolls(monkeypatch, total):
    class Fixed:
        def __init__(self, *a): pass
        def randint(self, *a): return total // 2 if total % 2 == 0 else total // 2 + (self.__dict__.setdefault("n", 0) == 0)

    monkeypatch.setattr(rules.random, "Random", Fixed)


def intent(*steps):
    return json.dumps({"actions": [{"action": a, "target": t, **x} for a, t, x in steps]})


async def turn(world, cid, steps, speaker, text="do it"):
    return [e async for e in play_turn(world, cid, interpreter=MockLLM().script(intent(*steps)), narrator=MockLLM(),
                                       speaker=speaker, text=text)]


async def test_a_handful_can_be_taken_from_what_is_too_big_to_carry(world):
    cid = at(world)
    world.commit(actions.Event(type="moved", character=cid, data={"to": "tower_cellar", "minutes": 1}))
    said, reactions = await deeds.take(world, cid, "a handful of grain", MockLLM())
    assert said == "You take a handful of grain." and reactions == []
    assert any(t.name == "a handful of grain" for t in actions.observe(world, cid).carried)
    assert world.state.missed and world.state.missed[0]["person"] == "aldous"  # nobody saw: missed later


async def test_the_owner_objects_and_the_reeve_hears_of_it(world, tmp_path):
    cid = at(world, "kettle")
    speaker = MockLLM(default="Put that back.")
    events = await turn(world, cid, [("take", "bread", {})], speaker)
    assert {"speaker": "Isa Tanner"} in events and "".join(e.get("say", "") for e in events) == "Put that back."
    assert world.state.regard_of("isa", cid) == -2 and deeds.standing_text(world, cid) == "talked about"
    assert any("took the heel of bread" in b["text"] for b in world.state.beliefs["margery"])
    again = World.load(tmp_path / "w.world")
    assert again.state == world.state
    again.close()


async def test_striking_people_makes_an_outlaw_who_is_shut_out(world, monkeypatch):
    cid = at(world, "kettle")
    rolls(monkeypatch, 12)
    await turn(world, cid, [("hit", "Isa Tanner", {})], MockLLM(default="Help!"))
    assert world.state.things["isa"].at == ""  # gone for the reeve
    world.commit(actions.Event(type="forgone", character=cid, data={"who": "isa"}))  # and back, for a second go
    await turn(world, cid, [("hit", "Isa Tanner", {})], MockLLM(default="Help!"))
    assert world.state.hurt["isa"] > world.state.minute and not world.state.characters[cid].dead
    assert deeds.standing_text(world, cid) == "outlaw" and "not to be traded with" in world.state.news
    actions.move(world, cid, "the market square")
    world.commit(actions.Event(type="forgone", character=cid, data={"who": "isa"}))  # home again, to bar the door
    assert "will not let you into" in actions.move(world, cid, "the kettle").door
    scene = actions.observe(world, cid)
    assert [p.id for p in scene.people] == ["isa"] and not scene.items


async def test_breaking_sticks_and_is_judged_only_once(world, monkeypatch):
    cid = at(world)
    rolls(monkeypatch, 12)
    judge = MockLLM().script(json.dumps({"breakable": True, "portion": ""}))
    thing = next(t for t in actions.observe(world, cid).items if not actions.portable(world, t.id)
                 and world.module.items.get(t.id) and world.module.items[t.id].breakable is None)
    assert await deeds.traits(world, thing.id, judge) == (True, "")
    assert await deeds.traits(world, thing.id, judge) == (True, "") and len(judge.calls) == 1
    said, _, _ = await deeds.smash(world, cid, thing.name, judge)
    assert said.startswith("You break") and "broken" in actions.examine(world, cid, thing.name).description


async def test_giving_moves_the_thing_and_is_answered(world):
    cid = at(world, "kettle")
    await deeds.take(world, cid, "bread", MockLLM())
    speaker = MockLLM(default="Hm.")
    events = await turn(world, cid, [("give", "bread", {"to": "Isa"})], speaker)
    assert {"say": "Hm."} in events and world.state.things["loaf"].at == "isa"
    assert "your own, come back" in json.dumps(speaker.calls, default=str)


async def test_an_unlisted_everyday_thing_can_be_broken_and_the_keeper_minds(world, monkeypatch):
    cid = at(world, "kettle")
    rolls(monkeypatch, 12)
    found = json.dumps({"listed": "", "plausible": True, "name": "stool", "description": "A three-legged stool."})
    judge = MockLLM().script(intent(("break", "a stool", {})), found, json.dumps({"breakable": True, "portion": ""}))
    speaker = MockLLM(default="My stool!")
    events = [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=speaker, text="x")]
    assert {"speaker": "Isa Tanner"} in events and world.state.broken
    assert world.state.regard_of("isa", cid) < 0


async def test_what_a_gift_is_worth_depends_on_who_gets_it(world):
    cid = at(world, "kettle")
    for name in ("pebble", "second pebble"):
        world.commit(actions.Event(type="made", character=cid, data={"item": name, "name": "pebble" if name == "pebble"
                                                                    else "grey pebble", "of": "", "description": "."}))
    junk = MockLLM().script(json.dumps({"took": "junk"}))
    await deeds.give(world, cid, "pebble", "Isa", junk)
    assert world.state.regard_of("isa", cid) == 0

    useful = MockLLM().script(json.dumps({"took": "useful"}))
    await deeds.give(world, cid, "grey pebble", "Isa", useful)
    assert world.state.regard_of("isa", cid) == 1
    world.commit(actions.Event(type="made", character=cid, data={"item": "third", "name": "grey pebble", "of": "",
                                                                "description": "."}))
    await deeds.give(world, cid, "grey pebble", "Isa", MockLLM())  # no second helping, and no second judging
    assert world.state.regard_of("isa", cid) == 1


async def test_a_wanted_thing_counts_double_without_asking_a_model(world, monkeypatch):
    cid = at(world)
    world.commit(actions.Event(type="made", character=cid, data={"item": "part1", "name": "a handful of grain",
                                                                "of": "grainsacks", "description": "."}))
    actions.move(world, cid, "fallow field camp")
    judge = MockLLM()
    said, _, how = await deeds.give(world, cid, "a handful of grain", "Rooke", judge)
    assert world.state.regard_of("rooke", cid) == 2 and "truly wanted" in how and judge.calls == []
    assert deeds.owner(world, "part1") == "aldous"  # it is still the miller's grain


def test_people_carry_on_while_you_wait_and_the_last_day_is_not_skipped(world):
    cid = at(world, "st. aud's priory")
    world.commit(actions.Event(type="resolves", character=cid, data={"move": "aldous_hides", "due": world.state.minute + 600}))
    start = world.state.minute
    waited, heard = pass_time(world, cid, actions.MAX_WAIT)
    moved = world.state.stakes["grain"]
    assert moved[0] == "moved" and moved[1] == start + 600  # when he meant to, not when you finished waiting
    assert world.state.minute == 7 * 24 * 60 + 8 * 60 and waited == world.state.minute - start
    assert any("harvest" in line for line in heard) and actions.end_due(world) == ""


async def test_you_cannot_throw_what_you_do_not_have(world):
    cid = at(world, "kettle")
    would = json.dumps({"possible": True, "why_not": "", "risky": False,
                        "effects": [{"kind": "move", "thing": "grain", "to": "Isa"}]})
    reply = json.dumps({"actions": [{"action": "other", "target": "throw grain at Isa"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(reply, would), narrator=MockLLM(),
                                         speaker=MockLLM(), text="")]
    assert {"notice": "There is no grain here."} in events


def test_a_wait_cut_short_does_not_announce_the_last_day(world):
    cid = at(world, "the mill")  # the miller's cart comes that night
    waited, heard = pass_time(world, cid, actions.MAX_WAIT)
    assert waited < 24 * 60 and heard == ["You stop waiting: something is happening."]


async def test_a_blow_wakes_the_sleeper_who_then_reacts(world, monkeypatch):
    cid = at(world, "the smithy")
    world.commit(actions.Event(type="waited", character=cid, data={"minutes": 15 * 60}))  # near midnight
    assert deeds.asleep(world, "osric") and "osric" not in deeds.awake_here(world, cid)
    rolls(monkeypatch, 12)
    speaker = MockLLM(default="Ow!")
    events = await turn(world, cid, [("hit", "Osric", {})], speaker)
    assert {"speaker": "Osric"} in events and world.state.regard_of("osric", cid) == -3
    assert world.state.aimed[cid] == "osric"


def test_something_thrown_leaves_your_hand(world, monkeypatch):
    cid = at(world, "kettle")
    world.commit(actions.Event(type="took", character=cid, data={"item": "loaf"}))
    rolls(monkeypatch, 12)
    said, *_ = deeds.strike(world, cid, "isa", "heel of bread", thrown=True)
    assert "throwing" in said and not actions.observe(world, cid).carried


async def test_hitting_a_thing_breaks_it_rather_than_looking_for_a_person(world, monkeypatch):
    cid = at(world, "the market square")
    rolls(monkeypatch, 12)
    world.commit(actions.Event(type="judged", data={"item": "strawman", "breakable": True, "portion": ""}))
    await turn(world, cid, [("hit", "straw watchman", {})], MockLLM(default="Oi!"), "punch the straw watchman")
    assert "strawman" in world.state.broken
