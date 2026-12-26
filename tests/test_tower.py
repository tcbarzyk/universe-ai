"""The broken watchtower: hazards, hidden things, and what it connects to. MockLLM only."""

from pathlib import Path

import pytest

from rpg import actions, rules
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


def at_tower(world, name="Ada"):
    cid = actions.join(world, name)
    for place in ("market", "priory", "mill", "tower"):
        actions.move(world, cid, place)
    return cid


def force(monkeypatch, total):
    real = rules.roll
    monkeypatch.setattr(rules, "roll", lambda *a, **k: {**real(*a, **k), "total": total,
                                                         "tier": rules.tier(total, real(*a, **k)["target"])})


def test_the_tower_is_reached_from_the_mill_and_is_unknown_until_then(world):
    cid = actions.join(world, "Ada")
    nodes = {n["id"]: n for n in actions.observe(world, cid).map["nodes"]}
    assert "tower_top" not in nodes and "tower_cellar" not in nodes
    at = at_tower(world, "Bo")
    nodes = {n["id"]: n for n in actions.observe(world, at).map["nodes"]}
    assert nodes["tower_top"]["state"] == "unknown" and nodes["tower_cellar"]["state"] == "unknown"


def test_a_long_phrase_containing_a_places_alias_finds_it(world):
    cid = at_tower(world)
    exits = actions.observe(world, cid).exits
    assert actions.match("the stair to the top", exits, "way").id == "tower_top"
    assert actions.match("go down through the hatch", exits, "way").id == "tower_cellar"


def test_the_stair_is_a_real_risk_the_first_time(world, monkeypatch):
    cid = at_tower(world)
    force(monkeypatch, 4)  # a bad failure
    dest = actions.move(world, cid, "top")
    assert dest.mishaps[0][0] == "the broken stair crumbles underfoot"
    assert actions.condition(world, cid)["wound"] >= 2 and world.state.characters[cid].place == "tower_top"
    assert not actions.move(world, cid, "tower").mishaps and not actions.move(world, cid, "top").mishaps  # learned


def test_the_cellar_air_is_a_small_risk(world, monkeypatch):
    cid = at_tower(world)
    force(monkeypatch, 4)
    dest = actions.move(world, cid, "cellar")
    assert dest.mishaps[0][0].startswith("foul air") and actions.condition(world, cid)["name"] == "Scratched"


async def test_an_unfound_hidden_thing_is_never_improvised_and_nothing_is_a_silent_no_op(world, monkeypatch):
    import json
    from orchestrator.llm import MockLLM
    from rpg.turn import play_turn
    cid = at_tower(world)
    actions.move(world, cid, "cellar")
    made_up = json.dumps({"listed": "", "plausible": True, "name": "marked sack", "description": "A blue sack."})
    interp = MockLLM().script(json.dumps({"actions": [{"action": "examine", "target": "marked sack"}]}), made_up)
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=MockLLM(), text="look at the marked sack")]
    assert "notice" in events[0] and world.state.improvised("item") == []  # the judge was never even asked
    stay = json.dumps({"actions": [{"action": "move", "target": "the tower cellar"}]})
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM().script(stay), narrator=MockLLM(), speaker=MockLLM(), text="search the cellar")]
    assert events == [{"notice": "You are already here."}]


def test_secrets_need_searching(world, monkeypatch):
    cid = at_tower(world)
    names = lambda: [t.name for t in actions.observe(world, cid).items]
    assert "snare wire" not in names() and "blanket roll" not in names()
    found = [t.name for t in actions.search(world, cid)]
    assert sorted(found) == ["blanket roll", "snare wire"] and "snare wire" in names()  # loose, out of sight
    actions.move(world, cid, "cellar")
    assert "grain sacks" in [t.name for t in actions.observe(world, cid).items]  # in plain view
    assert actions.search(world, cid) == []  # what is in a thing is not found by searching the room
    assert [t.name for t in actions.search(world, cid, holder="grainsacks")] == ["marked sack"]


def smith_deals(world):
    """The trading mechanism, whatever this module happens to offer."""
    from rpg.module import Offer
    m = world.module
    people = dict(m.people)
    people["osric"] = people["osric"].model_copy(update={"offers": [
        Offer(item="knife", wants="work", minutes=480), Offer(item="hatchet", wants="work", minutes=720)]})
    world.module = m.model_copy(update={"people": people})


def test_a_smith_trades_for_work_and_the_game_keeps_the_deal(world):
    smith_deals(world)
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    assert actions.observe(world, cid).offers[0] == {"person": "Osric", "item": "plain knife", "price": "8 hours of work"}
    assert "plain knife" not in [t.name for t in actions.observe(world, cid).items]  # in his hands, not on the floor
    before = world.state.minute
    item, who, paid = actions.trade(world, cid, "the knife")
    assert (item.name, who, paid) == ("plain knife", "Osric", "8 hours of work") and world.state.minute == before + 480
    assert "plain knife" in [t.name for t in actions.observe(world, cid).carried]
    with pytest.raises(actions.ActionError):
        actions.trade(world, cid, "the knife")  # gone: a deal is taken once
    assert [o["item"] for o in actions.observe(world, cid).offers] == ["hatchet"]


def test_item_for_item_offers_need_the_item_and_nobody_elses_deals_work_from_afar(world):
    from rpg.module import Offer
    m = world.module
    people = dict(m.people)
    people["osric"] = people["osric"].model_copy(update={"offers": [Offer(item="knife", wants="horseshoe")]})
    world.module = m.model_copy(update={"people": people})
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.ActionError, match="Nobody here"):
        actions.trade(world, cid, "knife")  # not at the smithy
    actions.move(world, cid, "smithy")
    with pytest.raises(actions.ActionError, match="don't have"):
        actions.trade(world, cid, "knife")
    actions.take(world, cid, "bent horseshoe")
    item, _, paid = actions.trade(world, cid, "knife")
    assert paid == "the bent horseshoe" and world.state.things["horseshoe"].at == "osric"


def test_an_offer_must_name_something_the_person_holds():
    import tomllib
    from rpg.module import ModuleDef
    d = tomllib.loads((PACK / "module.toml").read_text())
    d["people"]["osric"]["offers"] = [{"item": "horseshoe"}]
    with pytest.raises(ValueError, match="do not hold|does not hold|not hold"):
        ModuleDef.model_validate(d)


def test_the_voice_prompt_lists_only_the_real_town_and_real_deals(world):
    from rpg import npc
    smith_deals(world)
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    text = npc.persona(world, cid, "osric")
    assert "plain knife for 8 hours of work" in text and "Smithy and craft row" in text and "Sergeant Rooke" in text
    assert "nothing to trade" in npc.persona(world, cid, "wat")
