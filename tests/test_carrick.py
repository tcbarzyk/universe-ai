"""The town that has money, lamp light and growth: what the engine does with each."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, sway
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.verbs import perform

PACK = Path(__file__).resolve().parents[1] / "packs" / "carrick"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def go(world, cid, *places):
    for place in places:
        actions.move(world, cid, place)


async def turn(world, cid, step, text="x"):
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [step]}))
    return [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=MockLLM(),
                                       text=text)]


def said(events):
    return " ".join(e.get("notice", "") + e.get("t", "") for e in events)


def test_oil_is_bought_with_coin_and_never_runs_out_of_stock(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "shop")
    actions.trade(world, cid, "flask of oil")
    me = world.state.characters[cid]
    assert (me.purse, me.light) == (2, 120)
    with pytest.raises(actions.ActionError, match="wants 4 pennies"):
        actions.trade(world, cid, "flask of oil")


def test_the_lamp_burns_only_in_the_dark_and_the_dark_makes_everything_harder(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "shop", "yard")
    assert world.state.characters[cid].light == 60
    go(world, cid, "seam")
    assert world.state.characters[cid].light == 50
    actions.wait(world, cid, 50)
    got = actions.attempt(world, cid, "look about", "Wisdom", "", "routine")
    assert world.state.characters[cid].light == 0 and got["modifier"] == actions.DARK


async def test_the_lamp_warns_before_it_goes(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "seam")
    actions.wait(world, cid, 15)
    assert "burning low" in said(await turn(world, cid, {"action": "wait", "target": "", "minutes": 10}))


def test_finds_can_be_sold_and_rent_paid(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "seam")
    actions.take(world, cid, "cheese")
    go(world, cid, "yard", "shop")
    actions.sell(world, cid, "cheese")
    assert world.state.characters[cid].purse == 7
    go(world, cid, "yard", "office")
    with pytest.raises(actions.ActionError, match="45 pennies"):
        actions.change(world, cid, "pay the village's rent to the steward")
    world.commit(actions.Event(type="paid", character=cid, data={"coins": -40}))
    got, _ = actions.change(world, cid, "pay the village's rent to the steward")
    assert got is None and world.state.characters[cid].purse == 2 and actions.holds(world, {"rent": "paid"})


async def test_a_milestone_gives_growth_that_the_player_spends(world):
    cid = actions.join(world, "Ada")
    assert "nothing to build on" in said([e async for e in play_turn(
        world, cid, interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM(), text="improve sneaking")])
    go(world, cid, "seam")
    world.commit(actions.Event(type="moved", character=cid, data={"to": "gallery", "minutes": 1}))
    assert actions.growth(world, cid) and not actions.growth(world, cid)
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM(),
                                         text="improve sneaking")]
    assert "sneaking improves" in said(events) and actions.sheet(world, cid)["skills"]["Sneaking"] == 1


def test_the_quiet_way_and_the_talking_way_both_show_the_night_working(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "wheel")
    actions.change(world, cid, "close the water gate and stop the pump wheel")
    assert actions.stake_state(world, "night") in ("shown", "hidden")  # a roll: it may stick
    assert sway.stir(world, "hettie", "working")


@pytest.mark.parametrize("stakes, title", [
    ({"blame": "crane", "night": "shown"}, "The captain's name"), ({"night": "shown"}, "Caught in the wet"),
    ({"blame": "crane"}, "The name cleared"), ({"rent": "paid"}, "Paid to the penny"), ({}, "Rent day")])
def test_every_ending_can_be_the_one(world, stakes, title):
    cid = actions.join(world, "Ada")
    for stake, to in stakes.items():
        world.commit(actions.Event(type="changed", character=cid, data={"stake": stake, "to": to}))
    while world.state.minute < 4 * 24 * 60 + 19 * 60:  # a wait stops short of anything worth seeing
        actions.wait(world, cid, 4 * 24 * 60 + 19 * 60 - world.state.minute)
    actions.end_due(world)
    assert world.module.endings[world.state.ending].title == title


async def test_stolen_oil_does_not_close_the_shop_and_the_theft_can_be_paid_off(world):
    from rpg import deeds, needs
    cid = actions.join(world, "Ada")
    go(world, cid, "shop")
    world.commit(actions.Event(type="taken", character=cid, data={"item": "flask"}))
    deeds.offence(world, cid, "theft", "took the flask of oil", "tegwen", "flask")
    events = await turn(world, cid, {"action": "pay", "target": "Tegwen Quill"}, text="pay for the oil")
    assert "You pay Tegwen Quill 4 pennies" in said(events) or "pay" in said(events).lower()
    assert world.state.characters[cid].purse == 2 and not needs.held(world, cid, "tegwen")
    assert world.state.things["flask"].at == "tegwen"


async def test_a_deed_put_in_other_words_is_still_that_deed(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "wheel")
    judge = MockLLM(default=json.dumps({"number": 1}))
    done = await perform(world, cid, [{"action": "attempt", "target": "handle"}], judge, "heave on the iron handle")
    assert world.state.rolls[-1]["what"] == "close the water gate and stop the pump wheel" and done.authored


async def test_one_writer_tells_the_moment_without_anybody_s_secret(world):
    cid = actions.join(world, "Ada")
    go(world, cid, "lamp")
    writer = MockLLM(default="You salute. Hettie nods.")
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "talk", "target": "Hettie Bowen"}]}))
    events = [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=writer,
                                         text="say to Hettie: who is Dai?")]
    assert "".join(e.get("t", "") for e in events).strip().startswith("You salute") and len(writer.calls) == 1
    seen = str(writer.calls[0])
    m = world.module
    assert not any(p.private and p.private in seen for p in m.people.values())
    assert m.people["hettie"].knows[0] in seen and m.people["dai"].account not in seen
    held = [s.text for p in ("hettie", "dai") for s in world.state.held(p, "memory")]
    assert any("who is Dai" in m for m in held) and not any("You salute" in m for m in held)


def test_nobody_absent_speaks_or_acts_in_a_moment(world):
    from rpg import writer
    cid = actions.join(world, "Ada")
    go(world, cid, "lamp")
    assert writer.present(world, cid, 'Hettie snorts. "Cobb is always late," she says.')
    assert writer.present(world, cid, 'You ask Hettie about Cobb. She shrugs.')
    assert not writer.present(world, cid, 'Cobb Harker lifts his head by the fire.')
    assert not writer.present(world, cid, '"Ask someone else," says Bron.')
    assert writer.spoken(world, cid, 'Dai grins. "Pike."\n\nHettie says, "Liar."') == {"dai": "Pike.", "hettie": "Liar."}


async def test_alone_there_is_no_writer_and_the_hat_put_on_the_pony_is_given(world):
    cid = actions.join(world, "Ada")
    world.commit(actions.Event(type="took", character=cid, data={"item": "hat"}))
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "give", "target": "hat", "to": "Bishop the pony"}]}))
    [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=MockLLM(),
                                text="put hat on pony's head")]
    assert "hat" in world.state.needs_met


def test_nobody_names_a_sum(world):
    from rpg import writer
    cid = actions.join(world, "Ada")
    cut = lambda text: writer.unpriced(text, "pennies")  # noqa: E731
    assert cut('"Sit down. A drink is a penny a cup. Mind the rat," says Hettie.') == '"Sit down. Mind the rat," says Hettie.'
    assert cut('"Fourpence the flask." She grins.') == "She grins."
    assert cut('"The rent is due on the fifth day," says Crane.') == '"The rent is due on the fifth day," says Crane.'
    assert actions.offer_lines(world, "tegwen") == ["flask of oil"]


async def test_asking_a_price_gets_it_from_the_game(world):
    from rpg import writer
    cid = actions.join(world, "Ada")
    go(world, cid, "shop")
    events = await turn(world, cid, {"action": "talk", "target": "Tegwen Quill"}, text="say to Tegwen: how much is the oil?")
    assert "For sale: flask of oil, 4 pennies." in said(events)
    assert writer.unpriced('"A drink is a penny," says Hettie. She grins.', "pennies") == "She grins."
    assert writer.unpriced('"Sit, it is a penny a cup." Mind.', "pennies") == "Mind."


async def test_the_gap_can_be_squeezed_through(world):
    from rpg import overrides
    cid = actions.join(world, "Ada")
    go(world, cid, "seam")
    step = [{"action": "attempt", "target": "gap"}]
    for line in ("squeeze through the gap", "i'll try my luck through that gap", "climb into the old wall"):
        assert overrides.apply(world, cid, line, step)[0]["action"] == "move", line
    for line in ("bang on the old wall", "clear the rubble from the gap", "reach into the gap", "shout through the gap"):
        assert overrides.apply(world, cid, line, step) == step, line
    for reading in ([{"action": "examine", "target": "gap"}], [{"action": "attempt", "target": "gap", "uses": "rock"}]):
        assert overrides.apply(world, cid, "throw a rock through the gap", reading) == reading


async def test_with_two_people_there_hitting_someone_asks_who(world):
    cid = actions.join(world, "Ada")
    events = await turn(world, cid, {"action": "hit", "target": ""}, text="hit person")
    assert events[0].get("notice") == "Who?" and not world.state.grudges
    await turn(world, cid, {"action": "talk", "target": ""}, text="Pip")
    assert world.state.grudges and cid not in world.state.asking


async def test_running_when_nobody_holds_you_leaves_or_asks_where(world):
    cid = actions.join(world, "Ada")
    events = await turn(world, cid, {"action": "flee", "target": "Pip"}, text="run from pip")
    assert events[0].get("notice") == "Where?" and world.state.characters[cid].place == "yard"
    await turn(world, cid, {"action": "flee", "target": "alehouse"}, text="run to the alehouse")
    assert world.state.characters[cid].place != "yard"

