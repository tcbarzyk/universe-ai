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


async def test_eaten_and_burnt_things_are_gone(world):
    cid = at(world, "the market square")
    for iid, name in (("part1", "candle"), ("part2", "bun")):
        world.commit(actions.Event(type="made", character=cid, data={"item": iid, "name": name, "of": "stalls",
                                                                    "description": "."}))
    world.commit(actions.Event(type="took", character=cid, data={"item": "lantern"}))
    world.commit(actions.Event(type="judged", data={"item": "part1", "breakable": True, "portion": ""}))
    await improv.perform(world, cid, "eat the bun", {}, would({"kind": "consume", "thing": "bun"}))
    await improv.perform(world, cid, "burn the candle", {}, would({"kind": "burn", "thing": "candle"}))
    assert [t.name for t in actions.observe(world, cid).carried] == ["tin lantern"]


async def test_a_refused_effect_is_not_narrated_and_side_effects_do_not_ride_along(world):
    cid = at(world, "the market square")
    judge = would({"kind": "burn", "thing": "stone well"}, {"kind": "heard"})
    world.commit(actions.Event(type="took", character=cid, data={"item": "lantern"}))
    world.commit(actions.Event(type="judged", data={"item": "well", "breakable": False, "portion": ""}))
    out = await improv.perform(world, cid, "burn the well down", {}, judge)
    assert out.facts == [] and out.seen == "" and "will not burn" in out.notices[0]


async def test_the_sergeant_beside_you_does_not_hurry_off_to_find_you(world, monkeypatch):
    cid = at(world, "fallow field camp")
    rolls(monkeypatch, 6)
    steps = json.dumps({"actions": [{"action": "hit", "target": "Sergeant Rooke"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(steps), narrator=MockLLM(),
                                         speaker=MockLLM(default="Right."), text="punch him")]
    assert world.state.demands[cid]["by"] == "rooke" and not any("hurries" in e.get("notice", "") for e in events)
    assert [e.get("speaker") for e in events].count("Sergeant Rooke") == 1


async def test_a_lifted_purse_does_not_buy_off_the_sergeant(world):
    cid = at(world, "fallow field camp")
    world.commit(actions.Event(type="made", character=cid, data={"item": "part1", "name": "purse", "of": "piers",
                                                                "description": "."}))
    world.commit(actions.Event(type="demanded", character=cid, data={"by": "rooke", "text": "x"}))
    reply = json.dumps({"actions": [{"action": "give", "target": "purse", "to": "Rooke"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(reply, json.dumps({"took": "wanted"})),
                                         narrator=MockLLM(), speaker=MockLLM(default="No."), text="here")]
    assert cid in world.state.demands or cid in world.state.held_until
    assert any("not to be bought off" in e.get("notice", "") for e in events)


async def test_a_roll_that_succeeds_is_never_told_as_a_failure(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    from orchestrator.llm import MockLLM
    from rpg import actions, improv
    from rpg.module import load_module
    from rpg.save import World

    w = World.create(tmp_path / "r.world", load_module(Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"))
    c = actions.join(w, "Jo")
    judge = MockLLM(default=json.dumps({"possible": True, "why_not": "", "risky": True, "effects": [{"kind": "heard"}]}))
    for tier, told in (("success", "You manage it"), ("failure", "and fail")):
        monkeypatch.setattr(actions, "attempt", lambda *a, tier=tier, **k: {"tier": tier, "harm": 0})
        monkeypatch.setattr(improv, "_roll_text", lambda got: "Roll")
        assert told in (await improv.perform(w, c, "climb the pole", {}, judge)).facts[0]
