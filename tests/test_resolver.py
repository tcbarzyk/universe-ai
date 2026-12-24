"""Physical acts read against the whole scene: the model proposes changes, code allows or refuses them."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, craft, resolver, writer
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.world import Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "tally_office"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def proposing(*changes, why=""):
    steps = [{"action": c["do"], "target": c["thing"], "uses": c.get("with", ""), "where": c.get("where"),
              "other": c.get("other", "")} for c in changes] or [{"action": "nothing", "target": "", "why": why}]
    return MockLLM(default="{}").script(json.dumps({"actions": steps}))


async def turn(world, cid, judge, text):
    return [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=MockLLM(), text=text)]


def carried(world, cid):
    return {t.id for t in actions.observe(world, cid).carried}


def notices(events):
    return " ".join(e.get("notice", "") for e in events)


async def test_a_thing_can_be_put_under_another_and_climbed_from(world):
    cid = actions.join(world, "Ada")
    world.state.opened.append("door")
    actions.move(world, cid, "office")
    assert "out of your reach" in notices(await turn(world, cid, proposing({"do": "take", "thing": "tally ledger"}), "take it"))
    await turn(world, cid, proposing({"do": "put", "thing": "empty crate", "where": "under", "other": "long shelf"}),
               "move crate under shelf")
    assert world.state.placed["crate"] == ["under", "shelf"]
    await turn(world, cid, proposing({"do": "take", "thing": "tally ledger"}), "climb up and grab the book")
    assert "ledger" in carried(world, cid)


async def test_the_locks_still_hold_whatever_is_proposed(world):
    cid = actions.join(world, "Ada")
    events = await turn(world, cid, proposing({"do": "open", "thing": "plank door"}), "open the door")
    assert "nothing that fits" in notices(events) and not world.state.opened
    events = await turn(world, cid, proposing({"do": "open", "thing": "window bar", "with": "fire iron"}), "lever it with the iron")
    assert "window" in world.state.opened + world.state.broken  # the iron is in the yard, so it serves


async def test_a_refusal_stops_what_was_to_follow_and_nothing_is_narrated(world):
    cid = actions.join(world, "Ada")
    events = await turn(world, cid, proposing({"do": "take", "thing": "office key"}, {"do": "take", "thing": "rope"}),
                        "grab the key and the rope")
    assert "rope" not in carried(world, cid) and not any("t" in e for e in events)
    events = await turn(world, cid, proposing(why="It is solid stone."), "kick the step")
    assert not notices(events) and any("t" in e for e in events) and not world.state.broken


async def test_no_tool_is_chosen_for_the_player_and_no_fire_starts_unasked(world):
    cid = actions.join(world, "Ada")
    world.state.opened.append("door")
    actions.move(world, cid, "office")
    events = await turn(world, cid, proposing({"do": "take", "thing": "tally ledger", "with": "empty crate"}), "take it")
    assert "out of your reach" in notices(events) and "ledger" not in carried(world, cid)
    await turn(world, cid, proposing({"do": "take", "thing": "tally ledger", "with": "empty crate"}), "climb the crate")
    assert "ledger" in carried(world, cid)
    await turn(world, cid, proposing({"do": "light", "thing": "long shelf", "with": "your hands"}), "shake the shelf")
    assert not world.state.alight and not world.state.burnt
    assert not any(t.name.startswith("your") for t in actions.observe(world, cid).carried)


async def test_boots_are_not_carried_and_lighting_needs_a_flame(world):
    cid = actions.join(world, "Ada")
    judge = proposing({"do": "break", "thing": "woodpile"}).script(
        json.dumps({"have": True, "works": False, "weak": False, "why": "The logs only shift."}))
    await turn(world, cid, judge, "kick the woodpile")
    assert not carried(world, cid)
    events = await turn(world, cid, proposing({"do": "light", "thing": "brazier"}), "light the brazier")
    assert "need something" in notices(events)


async def test_climbing_with_nothing_up_there_takes_nothing(world):
    cid = actions.join(world, "Ada")
    world.state.opened.append("door")
    actions.move(world, cid, "office")
    events = await turn(world, cid, proposing({"do": "take", "thing": "long shelf"}), "climb the crate")
    assert "nothing you could not" in notices(events)


async def test_holding_it_out_by_name_is_the_trade_and_the_writer_is_told(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    world.commit(Event(type="told", character=cid, data={"place": "yard", "text": "earlier"}))
    heard = MockLLM(default=json.dumps({"actions": [{"action": "talk", "target": "Old Wenna"}]}))
    await turn(world, cid, heard, "Wenna, here is your jug of cider.")
    assert "key" in carried(world, cid) and "jug" not in carried(world, cid)


async def test_a_conditional_offer_trades_nothing(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    heard = MockLLM(default=json.dumps({"actions": [{"action": "talk", "target": "Old Wenna"}]}))
    await turn(world, cid, heard, "Wenna, take the jug if you hand me the key first.")
    assert "jug" in carried(world, cid)


def test_where_things_are_is_recorded_and_stops_being_said_when_it_stops_being_true(world):
    cid = actions.join(world, "Ada")
    assert world.state.placed["rope"] == ["on", "woodpile"]
    actions.take(world, cid, "rope")
    assert "rope" not in world.state.placed and "woodpile" not in actions.examine(world, cid, "rope").description


async def test_fire_takes_turns_spreads_only_to_what_touches_it_and_replays(world, tmp_path):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder")
    judge = proposing({"do": "burn", "thing": "woodpile", "with": "tinder box"}).script(
        json.dumps({"have": True, "works": True, "weak": False, "why": "Logs burn.", "outcome": "burns"}))
    await turn(world, cid, judge, "set the woodpile alight with the tinder box")
    await turn(world, cid, judge, "do it, burn the woodpile with the tinder box")
    assert world.state.fires == {"woodpile": 0} and "woodpile" not in world.state.burnt
    idle = MockLLM(default=json.dumps({"actions": [{"action": "look"}], "kind": "other", "changes": [], "why": ""}))
    await turn(world, cid, idle, "look around")
    assert "burning fiercely" in actions.examine(world, cid, "fire").description and "rope" not in world.state.fires
    await turn(world, cid, idle, "look around")
    assert "rope" in world.state.fires and "jug" not in world.state.fires and "iron" not in world.state.fires
    for _ in range(4):
        await turn(world, cid, idle, "look around")
    assert {"woodpile", "rope"} <= set(world.state.burnt) and not world.state.fires
    again = World.load(tmp_path / "w.world")
    assert again.state.burnt == world.state.burnt and not again.state.fires


def test_a_new_fire_can_be_beaten_out(world):
    cid = actions.join(world, "Ada")
    craft.ignite(world, cid, "coat")
    craft.douse(world, cid, "old coat", "")
    assert not world.state.fires


def test_made_up_things_say_where_they_are_as_data(world):
    cid = actions.join(world, "Ada")
    iid = actions.add_found(world, cid, "grey rag", "A grey rag. It lies on the woodpile.", lies=("on", "woodpile"))
    assert world.state.things[iid].description == "A grey rag." and world.state.placed[iid] == ["on", "woodpile"]


async def test_something_flammable_is_consumed_even_if_ruled_only_to_light(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder")
    judge = proposing({"do": "light", "thing": "woodpile", "with": "tinder box"}).script(
        json.dumps({"have": True, "works": True, "weak": False, "why": "It catches.", "outcome": "lights"}))
    assert "Go ahead? (y/n)" in notices(await turn(world, cid, judge, "light the woodpile with the tinder box"))
    await turn(world, cid, judge, "yes")
    assert "woodpile" in world.state.fires


async def test_watching_the_fire_looks_at_what_is_burning(world):
    cid = actions.join(world, "Ada")
    craft.ignite(world, cid, "woodpile")
    heard = MockLLM(default=json.dumps({"actions": [{"action": "examine", "target": "brazier"}]}))
    events = await turn(world, cid, heard, "watch the fire")
    assert "on fire" in "".join(e.get("t", "") for e in events)


def test_every_reader_is_given_the_same_facts_until_the_thing_is_broken(world):
    cid = actions.join(world, "Ada")
    actions.add_detail(world, cid, "woodpile", "A wasp has nested at one end.")
    window = next(t for t in actions.observe(world, cid).items if t.id == "window")
    assert "rusted through" in resolver.picture(world, cid) and "rusted through" not in window.description
    assert "wasp" in resolver.picture(world, cid) and "wasp" in writer.brief(world, cid, "look", [], [], "", [])
    world.commit(Event(type="broke", character=cid, data={"item": "window"}))
    assert not actions.facts(world, "window")


async def test_a_line_that_changes_nothing_is_told_and_changes_nothing(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    events = await turn(world, cid, proposing(why="It only sloshes."), "shake the jug and listen")
    assert not notices(events) and not world.state.broken and not world.state.warned_of


async def test_no_fire_is_started_or_put_out_by_a_line_that_did_not_ask(world):
    cid = actions.join(world, "Ada")
    craft.ignite(world, cid, "woodpile")
    events = await turn(world, cid, proposing({"do": "put_out", "thing": "woodpile"}), "watch it")
    assert "woodpile" in world.state.fires and not notices(events).strip()


async def test_climbing_gets_what_is_up_there_but_not_from_something_broken(world):
    cid = actions.join(world, "Ada")
    world.state.opened.append("door")
    actions.move(world, cid, "office")
    silent = MockLLM(default=json.dumps({"kind": "other", "changes": [], "why": "",
                                         "actions": [{"action": "other"}]}))
    world.state.broken.append("crate")
    await turn(world, cid, silent, "climb on the crate")
    wants = proposing({"do": "take", "thing": "tally ledger", "with": "empty crate"})
    assert "is broken" in notices(await turn(world, cid, wants, "climb on the crate"))
    assert "ledger" not in carried(world, cid)
    world.state.broken.remove("crate")
    await turn(world, cid, proposing({"do": "climb", "thing": "empty crate"}), "jump onto the crate")
    assert world.state.placed[cid] == ["on", "crate"] and "ledger" not in carried(world, cid)
    await turn(world, cid, proposing({"do": "take", "thing": "tally ledger"}), "take the ledger")
    assert "ledger" in carried(world, cid)


def test_what_was_true_of_it_shut_is_not_told_once_it_is_open(world):
    assert actions.facts(world, "door")
    world.commit(Event(type="opened", character=actions.join(world, "Ada"), data={"item": "door"}))
    assert not actions.facts(world, "door")


async def test_a_warning_is_answered_straight_away_or_not_at_all(world):
    cid = actions.join(world, "Ada")
    world.commit(Event(type="cautioned", character=cid, data={"item": "coat", "target": "old coat", "how": "flame", "uses": ""}))
    idle = MockLLM(default=json.dumps({"kind": "other", "changes": [], "why": "", "actions": [{"action": "look"}]}))
    await turn(world, cid, idle, "look around")
    assert cid not in world.state.confirm


async def test_looking_through_a_way_shows_the_far_side_only_when_it_can_be_seen(world):
    cid = actions.join(world, "Ada")
    assert "cannot see past" in craft.view(world, cid, "peek through the plank door")
    assert "long shelf" in craft.view(world, cid, "look through the window")  # barred, but open behind the bar
    world.state.opened.append("door")
    assert "tally ledger" in craft.view(world, cid, "peek through plank door")
    assert not craft.view(world, cid, "look in the coat")


async def test_the_writer_is_told_what_is_elsewhere_and_what_was_really_used(world):
    cid = actions.join(world, "Ada")
    assert "nobody here can see, hold or use them" in writer.brief(world, cid, "hi", [], [], "clerk", [])
    assert "tally ledger" in writer.brief(world, cid, "hi", [], [], "clerk", [])
    actions.take(world, cid, "iron")
    judge = MockLLM(default=json.dumps({"have": True, "works": True, "weak": True, "why": "Maybe."}))
    said = await craft.use(world, cid, "window", "strikes", "", judge)
    assert said[0] == "You go at it with your boots and fists."


async def test_what_is_put_on_a_lit_hearth_catches(world):
    cid = actions.join(world, "Ada")
    world.commit(Event(type="lit", character=cid, data={"item": "brazier"}))
    assert not actions.facts(world, "brazier")
    actions.take(world, cid, "old coat")
    judge = proposing({"do": "put", "thing": "old coat", "where": "on", "other": "brazier"}, {"do": "put_out", "thing": "brazier"})
    events = await turn(world, cid, judge, "throw the coat on the fire")
    assert "coat" in world.state.fires and "not on fire" not in notices(events)


async def test_destroying_asks_first_and_no_drops_it_until_asked_again(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder")
    judge = MockLLM(default=json.dumps({"have": True, "works": True, "weak": False, "why": "", "outcome": "burns"}))
    burn = {"do": "burn", "thing": "woodpile", "with": "tinder box"}
    for _ in range(2):  # turned down, so asked again the next time
        judge.script(json.dumps({"actions": [{"action": "burn", "target": "woodpile", "uses": "tinder box"}]}))
        assert "(y/n)" in notices(await turn(world, cid, judge, "burn the woodpile with the tinder box"))
        assert "leave it" in notices(await turn(world, cid, judge, "n")) and not world.state.fires
    await turn(world, cid, proposing(burn), "burn the woodpile with the tinder box")
    await turn(world, cid, judge, "y")
    assert "woodpile" in world.state.fires


async def test_a_vague_line_asks_what_and_the_next_line_answers(world):
    cid = actions.join(world, "Ada")
    events = await turn(world, cid, proposing({"do": "take", "thing": "something"}), "take something")
    assert notices(events) == "What?" and cid in world.state.asking
    again = MockLLM()
    await turn(world, cid, again, "the jug")
    assert "jug" in carried(world, cid) and cid not in world.state.asking


async def test_a_question_passed_over_is_dropped(world):
    cid = actions.join(world, "Ada")
    await turn(world, cid, proposing({"do": "take", "thing": "something"}), "take something")
    await turn(world, cid, proposing(), "look up at the sky")
    assert cid not in world.state.asking


async def test_with_one_person_there_nobody_is_asked_who(world):
    cid = actions.join(world, "Ada")
    heard = MockLLM(default="{}").script(json.dumps({"actions": [{"action": "hit", "target": ""}]}))
    assert "Who?" not in notices(await turn(world, cid, heard, "punch someone"))


async def test_getting_down_or_moving_the_crate_puts_things_out_of_reach_again(world):
    cid = actions.join(world, "Ada")
    world.state.opened.append("door")
    actions.move(world, cid, "office")
    up = {"do": "climb", "thing": "empty crate"}
    await turn(world, cid, proposing(up), "climb on the crate")
    await turn(world, cid, proposing({"do": "climb", "thing": ""}), "get down")
    assert "out of your reach" in notices(await turn(world, cid, proposing({"do": "take", "thing": "tally ledger"}), "take it"))
    await turn(world, cid, proposing(up), "climb on the crate")
    await turn(world, cid, proposing({"do": "put", "thing": "empty crate", "where": "under", "other": "long shelf"}), "shove it")
    assert cid not in world.state.placed


async def test_what_is_sewn_in_takes_something_sharp(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "old coat")
    take = {"do": "take", "thing": "miner's tag"}
    assert "something sharp" in notices(await turn(world, cid, proposing(take), "take tag from coat"))
    assert "sewn into the lining" in actions.examine(world, cid, "coat").description
    world.commit(Event(type="revealed", character=cid, data={"items": ["knife"], "minutes": 0}))
    world.state.things["knife"].at = f"character:{cid}"
    await turn(world, cid, proposing(take), "take tag from coat")
    assert "tag" in carried(world, cid)
    assert "sewn into the lining" not in actions.examine(world, cid, "coat").description


async def test_a_nail_is_sharp_enough_but_only_on_a_roll(world, tmp_path):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "old coat")
    world.commit(Event(type="revealed", character=cid, data={"items": ["nail"], "minutes": 0}))
    actions.take(world, cid, "nail")
    for _ in range(8):
        events = await turn(world, cid, proposing({"do": "take", "thing": "miner's tag"}), "cut out the tag")
        assert "Roll" in notices(events)
        if "tag" in carried(world, cid):
            break
    assert "tag" in carried(world, cid)
    assert World.load(tmp_path / "w.world").state.things["tag"].at == f"character:{cid}"


async def test_kicking_what_someone_sits_on_is_a_roll_and_they_take_it_badly(world):
    cid = actions.join(world, "Ada")
    assert "pail" in actions.examine(world, cid, "wenna").description
    for _ in range(8):
        events = await turn(world, cid, proposing({"do": "knock_down", "thing": "upturned pail"}), "kick the pail")
        assert "Roll" in notices(events) and world.state.regard_of("clerk", cid) < 0
        if "clerk" not in world.state.placed:
            break
    assert "clerk" not in world.state.placed
    assert "Not on the upturned pail now." in actions.examine(world, cid, "wenna").description
    assert "Not on the upturned pail now." in writer.brief(world, cid, "look", [], [], "clerk", [])


async def test_what_is_only_loosely_shut_opens_by_hand_with_no_referee(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    assert "closed only loosely" in resolver.picture(world, cid)
    judge = proposing({"do": "open", "thing": "jug of cider"})
    events = await turn(world, cid, judge, "open cider")
    assert "jug" in world.state.opened and "Roll" not in notices(events) and len(judge.calls) <= 2
    assert "closed only loosely" not in resolver.picture(world, cid)


def test_a_found_thing_says_how_it_is_closed(world):
    cid = actions.join(world, "Ada")
    iid = actions.add_found(world, cid, "tin mug", "A tin mug with a lid.", shut="loose")
    assert world.state.shut[iid] == "loose"

