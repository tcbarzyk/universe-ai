import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, deeds, improv, rules
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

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


def rolls(monkeypatch, each):
    class Fixed:
        def __init__(self, *a):
            pass

        def randint(self, *a):
            return each

    monkeypatch.setattr(rules.random, "Random", Fixed)


def would(*effects, **more):
    return MockLLM(default=json.dumps({"possible": True, "why_not": "", "risky": False, "effects": list(effects), **more}))


async def test_stealing_from_a_person_puts_it_in_your_pack_and_they_mind(world, monkeypatch, tmp_path):
    cid = at(world, "the market square")
    rolls(monkeypatch, 5)
    out = await improv.perform(world, cid, "steal a ribbon off Piers", {},
                               would({"kind": "take", "thing": "ribbon", "person": "Piers"}))
    assert [t.name for t in actions.observe(world, cid).carried] == ["ribbon"]
    assert ("piers", "demand") in out.reactions
    again = World.load(tmp_path / "w.world")
    assert again.state == world.state
    again.close()


async def test_fire_needs_a_flame_and_burns_for_good(world):
    cid = at(world, "the market square")
    world.commit(actions.Event(type="judged", data={"item": "strawman", "breakable": True, "portion": ""}))
    judge = would({"kind": "burn", "thing": "straw Watchman"})
    out = await improv.perform(world, cid, "set it alight", {}, judge)
    assert out.notices == ["You have nothing to light it with."] and not world.state.broken
    world.commit(actions.Event(type="took", character=cid, data={"item": "lantern"}))
    await improv.perform(world, cid, "set it alight", {}, judge)
    assert "burnt" in actions.examine(world, cid, "straw Watchman").description


async def test_what_cannot_be_done_gets_no_roll_and_no_story(world):
    cid = at(world)
    judge = MockLLM(default=json.dumps({"possible": False, "why_not": "That would take weeks.", "risky": True,
                                        "effects": []}))
    before = len(world.history())
    out = await improv.perform(world, cid, "dig a tunnel", {}, judge)
    assert out.notices == ["That would take weeks."] and not out.facts and len(world.history()) == before


async def test_words_to_somebody_never_move_you(world):
    cid = at(world, "the market square")
    steps = json.dumps({"actions": [{"action": "move", "target": "the bridge"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(steps), narrator=MockLLM(),
                                         speaker=MockLLM(default="What?"), text="Piers, they are after you. run")]
    assert world.state.characters[cid].place == "market" and {"speaker": "Piers"} in events


async def test_a_fish_you_do_not_have_is_no_weapon(world):
    cid = at(world, "the market square")
    steps = json.dumps({"actions": [{"action": "hit", "target": "Piers", "uses": "fish"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(steps), narrator=MockLLM(),
                                         speaker=MockLLM(), text="slap piers with a fish")]
    assert events[0] == {"notice": "You have no fish."} and "piers" not in world.state.hurt


async def test_a_hammer_comes_off_the_rack_not_the_rack_itself(world):
    cid = at(world, "the smithy")
    judge = MockLLM().script(json.dumps({"possible": True, "why_not": "", "risky": False,
                                         "effects": [{"kind": "take", "thing": "hammer", "person": "tool rack"}]}),
                             json.dumps({"listed": "tool rack", "plausible": True, "name": "", "description": ""}))
    out = await improv.perform(world, cid, "take a hammer off the tool rack", {}, judge)
    assert [t.name for t in actions.observe(world, cid).carried] == ["hammer"]
    assert ("osric", "demand") in out.reactions


async def test_a_risky_thing_with_no_ability_named_still_rolls(world):
    cid = at(world, "the market square")
    out = await improv.perform(world, cid, "vault the well", {}, would({"kind": "heard"}, risky=True))
    assert out.notices and out.notices[0].startswith("Roll")
