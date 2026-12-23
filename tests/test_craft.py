"""Doing things to things: several routes to one goal, refusals that say why, and a referee asked only once."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, craft
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "tally_office"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def ruling(have=True, works=True, weak=False, why="It is stiff enough."):
    return MockLLM(default=json.dumps({"have": have, "works": works, "weak": weak, "why": why}))


async def use(world, cid, target, how, tool="", judge=None):
    return await craft.use(world, cid, target, how, tool, judge or MockLLM(default="{}"))


def has(world, cid, item):
    return world.state.things[item].at == f"character:{cid}"


async def test_the_window_can_be_prised_and_the_ledger_hooked_down(world):
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.ActionError, match="shut"):
        actions.move(world, cid, "office")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    await use(world, cid, "rope", "ties", "hook")
    actions.move(world, cid, "office")
    with pytest.raises(actions.ActionError, match="out of your reach"):
        actions.take(world, cid, "ledger")
    await use(world, cid, "ledger", "reaches", "pot hook on a length of rope")
    assert has(world, cid, "ledger")


async def test_the_key_can_be_had_for_cider_and_the_crate_climbed(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    actions.trade(world, cid, "office key")
    await use(world, cid, "door", "opens")
    actions.move(world, cid, "office")
    await use(world, cid, "ledger", "raises", "crate")
    assert has(world, cid, "ledger")


async def test_fire_warns_of_what_it_takes_and_the_shelf_drops_what_it_holds(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    with pytest.raises(actions.ActionError, match="old coat will burn"):
        await use(world, cid, "door", "flame", "tinder")
    await use(world, cid, "door", "flame", "tinder")
    assert world.state.things["coat"].at == "gone"
    actions.move(world, cid, "office")
    await use(world, cid, "shelf", "flame", "tinder")
    actions.take(world, cid, "ledger")
    assert has(world, cid, "ledger")


async def test_an_idea_nobody_wrote_is_ruled_once_and_replays_the_same(world, tmp_path):
    cid = actions.join(world, "Ada")
    judge = ruling(why="A stout belt buckle will lever a rusty nail.")
    said = await use(world, cid, "window", "pries", "my belt buckle", judge)
    assert "window" in world.state.opened + world.state.broken and said[0].startswith("A stout belt")
    again = World.load(tmp_path / "w.world")
    assert again.state.rulings["own_my_belt_buckle"]["pries:window"]["works"] and len(judge.calls) == 1


async def test_a_silly_idea_is_refused_with_a_reason_and_not_asked_twice(world):
    cid = actions.join(world, "Ada")
    judge = ruling(works=False, why="A feather prises nothing.")
    for _ in range(2):
        with pytest.raises(actions.ActionError, match="feather prises nothing"):
            await use(world, cid, "window", "pries", "a feather", judge)
    assert len(judge.calls) == 1 and not world.state.broken
    with pytest.raises(actions.ActionError, match="will not burn"):
        await use(world, cid, "coat", "flame", "tinder")


async def test_a_ruling_is_for_one_thing_and_a_lock_can_be_picked(world):
    cid = actions.join(world, "Ada")
    judge = ruling(why="Thin enough to work a ward.")
    await use(world, cid, "door", "opens", "a hairpin", judge)
    assert "door" in world.state.opened and len(judge.calls) == 1
    assert list(world.state.rulings["own_a_hairpin"]) == ["opens:door"]


async def test_handing_over_what_is_wanted_makes_the_swap(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [
        {"action": "give", "target": "jug of cider", "to": "Old Wenna"}, {"action": "trade", "target": "office key"}]}))
    [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=MockLLM(),
                                text="give Wenna the cider for the key")]
    assert has(world, cid, "key")


async def test_a_writer_thinking_aloud_is_not_shown(world):
    from rpg import writer
    cid = actions.join(world, "Ada")
    leak = MockLLM(default="The player's action was to take it. WHAT HAPPENED says so.")
    got = [e async for e in writer.scene(world, cid, "take it", ["You take the jug."], [], "", leak, None)]
    assert "".join(e.get("t", "") for e in got) == "You take the jug."


async def test_those_present_are_given_to_the_writer_when_nobody_is_spoken_to(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "take", "target": "jug"}]}))
    seen = MockLLM()
    [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=seen, text="take the jug")]
    assert "### Old Wenna" in str(seen.calls[0])


def seen(world, cid, item):
    s = actions.observe(world, cid)
    return next(t.description for t in s.items + s.carried if t.id == item)


async def test_descriptions_follow_what_has_happened(world):
    cid = actions.join(world, "Ada")
    assert "woodpile" in seen(world, cid, "rope")
    actions.take(world, cid, "rope")
    assert "woodpile" not in seen(world, cid, "rope")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    assert "bar is gone" in seen(world, cid, "window") and "stout" not in seen(world, cid, "window")


async def test_climbing_the_crate_and_throwing_at_the_shelf_do_what_was_meant(world):
    from rpg.turn import _by_way_of, _just_taking
    cid = actions.join(world, "Ada")
    step = [{"action": "attempt", "target": "window"}]
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    assert _by_way_of(world, cid, "climb through window", step)[0]["action"] == "move"
    assert _just_taking(world, cid, "take hook", [{"action": "use", "target": "hook"}])[0]["action"] == "take"
    actions.move(world, cid, "office")
    for _ in range(8):
        said = await use(world, cid, "ledger", "strikes", "fire iron")
        if "ledger" in world.state.lowered:
            break
    assert "ledger" not in world.state.broken and "out of reach" not in seen(world, cid, "ledger")


async def test_climbing_on_the_crate_gets_the_ledger(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    for _ in range(2):
        try:
            await use(world, cid, "door", "flame", "tinder")
        except actions.ActionError:
            pass
    actions.move(world, cid, "office")
    await use(world, cid, "crate", "raises")
    assert has(world, cid, "ledger")


async def test_the_door_and_window_are_there_from_inside_too(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    actions.move(world, cid, "office")
    assert {"door", "window"} <= {t.id for t in actions.observe(world, cid).items}


async def test_the_key_is_round_her_neck_only_until_she_hands_it_over(world):
    cid = actions.join(world, "Ada")
    worn = lambda: actions.observe(world, cid).people[0].description  # noqa: E731
    assert "round her neck" in worn()
    actions.take(world, cid, "jug")
    actions.trade(world, cid, "office key")
    assert "key" not in worn()
