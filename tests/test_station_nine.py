"""SPOILERS. Station Nine can be played through by doing things in it, with more than one way to the answer."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import accuse, actions, confront, craft, needs, overrides, verbs, wants
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "station_nine"
JUDGE = MockLLM(default=json.dumps({"have": True, "works": True, "weak": False, "why": "It gives.", "breakable": True,
                                    "portion": "", "outcome": "opens"}))


@pytest.fixture
def game(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK), seed="s")
    c = actions.join(w, "Jo")
    while w.state.running:
        actions.unfold(w, c)
    return w, c


def at(w, c, place):
    w.state.characters[c].place = place


def carry(w, c, *items):
    for i in items:
        w.commit(Event(type="took", character=c, data={"item": i}))


def knows(w, c, *keys):
    for k in keys:
        actions.learn(w, c, k)
    return list(keys)


def do(w, c, deed):
    try:
        return actions.change(w, c, deed)
    except actions.ActionError as e:
        if "(y/n)" not in str(e):
            raise
    return actions.change(w, c, deed)


def deed(w, stake, to, place):
    return next(x.deed for x in w.module.stakes[stake].changes if x.to == to and x.at == place)


def later(w, c, day, hour, minute=0):
    due = (day - 1) * 1440 + hour * 60 + minute
    while w.state.minute < due and w.state.ending is None:
        verbs.pass_time(w, c, min(60, due - w.state.minute))
        wants.stir_world(w)
        actions.unfold(w, c)
        actions.end_due(w)


async def force(w, c, thing, tool):
    for _ in range(40):
        if any(i in w.state.broken or i in w.state.opened for i, t in w.module.items.items() if t.name == thing):
            return
        await craft.use(w, c, thing, "pries", tool, JUDGE, [])
    raise AssertionError(f"{thing} never gave way")


def charge(w, c, who, keys):
    first = accuse.make(w, c, "lorna", who, "never", keys)
    return accuse.make(w, c, "lorna", who, "never", keys) if "Go ahead" in first[0][0] else first


def named(w):
    return w.state.stakes["impostor"][0]


def test_the_opening_gives_the_bunks_and_nobody_can_be_named_on_them(game):
    w, c = game
    assert w.state.characters[c].clues == ["bunks"]
    charge(w, c, "tully", ["bunks"])
    assert named(w) == "unknown"


@pytest.mark.parametrize("keys", [["rota_seen"], ["eight_says"], ["bunks", "manifest_six", "test_tully_black"], ["tape_heard", "test_tully_black"]])
def test_there_is_more_than_one_road_to_the_proof(game, keys):
    w, c = game
    charge(w, c, "tully", knows(w, c, *keys))
    assert named(w) == "tully"


def test_suspicion_is_not_proof(game):
    w, c = game
    charge(w, c, "tully", knows(w, c, "tape_heard", "photo_seen", "chart_temps", "tully_knock"))
    assert named(w) == "unknown"


def test_the_wrong_person_can_be_named(game):
    w, c = game
    charge(w, c, "priya", knows(w, c, "bunks", "manifest_six", "priya_owns", "readings_ink"))
    assert named(w) == "priya" and "priya" in w.state.gone
    later(w, c, 4, 7)
    assert w.module.endings[w.state.ending].title == "The new cook"


async def test_the_boards_are_not_opened_in_front_of_the_cook(game):
    w, c = game
    later(w, c, 1, 10)
    at(w, c, "kitchen")
    carry(w, c, "crowbar")
    with pytest.raises(actions.ActionError):
        await craft.use(w, c, "boards behind the stove", "pries", "crowbar", JUDGE, [])
    later(w, c, 1, 14, 40)
    await force(w, c, "boards behind the stove", "crowbar")
    actions.study(w, c, "rota")
    assert "rota_seen" in w.state.characters[c].clues


async def test_the_old_hut_can_be_dug_out_and_the_tape_played(game):
    w, c = game
    assert craft.shut(w, "storeroom", "old_hut")
    at(w, c, "storeroom")
    carry(w, c, "shovel")
    await force(w, c, "wall of packed snow", "shovel")
    assert not craft.shut(w, "storeroom", "old_hut")
    actions.study(w, c, "tape_recorder")
    assert "tape_heard" not in w.state.characters[c].clues  # it has to be played
    at(w, c, "old_hut")
    actions.study(w, c, "tape_recorder", played=True)
    assert "tape_heard" in w.state.characters[c].clues


@pytest.mark.parametrize("fuse", ["fuse", "tractor_fuse"])
def test_the_radio_can_be_mended_and_station_eight_calls(game, fuse):
    w, c = game
    at(w, c, "radio_room")
    w.commit(Event(type="revealed", character=c, data={"items": [fuse], "minutes": 0}))
    carry(w, c, fuse)
    with pytest.raises(actions.ActionError):
        do(w, c, "put a fuse in the radio and switch it on")
    at(w, c, "mast")
    do(w, c, "clip the aerial wire back at the top of the mast")
    at(w, c, "radio_room")
    do(w, c, "put a fuse in the radio and switch it on")
    later(w, c, 1, 21, 5)
    for _ in range(3):
        actions.unfold(w, c)
    assert "eight_says" in w.state.characters[c].clues


@pytest.mark.parametrize("filt", ["spare_filter", "coffee_cloth"])
def test_the_generator_takes_a_filter_or_a_cloth(game, filt):
    w, c = game
    at(w, c, "generator_shed")
    carry(w, c, filt)
    do(w, c, "change the clogged fuel filter on the generator")
    assert w.state.stakes["generator"][0] == "steady"


def test_the_card_is_for_the_cold_and_shows_only_what_was_seen(game):
    w, c = game
    actions.study(w, c, "colour_card")
    assert "card_works" in w.state.characters[c].clues and "test_tully_black" not in w.state.characters[c].clues
    carry(w, c, "colour_card")
    later(w, c, 1, 14, 40)
    at(w, c, "kitchen")
    assert not any("hold the colour card" in d for d in actions.deeds_here(w, c))
    at(w, c, "garage")
    assert w.state.things["tully"].at == "garage"  # it comes out with the ashes every day
    do(w, c, deed(w, "test_tully", "yes", "garage"))
    needs.come_about(w, c)
    assert "test_tully_black" in w.state.characters[c].clues


def test_a_person_turns_the_card_red(game):
    w, c = game
    carry(w, c, "colour_card")
    later(w, c, 1, 14)
    at(w, c, "garage")
    _, done = do(w, c, deed(w, "test_halvard", "yes", "garage"))
    needs.come_about(w, c)
    assert "red" in done and "test_tully_black" not in w.state.characters[c].clues


@pytest.mark.parametrize("to,title", [("gone", "Six"), ("shut_in", "The old hut"), ("kept", "Seven")])
def test_what_becomes_of_it_is_the_ending(game, to, title):
    w, c = game
    later(w, c, 1, 10)
    at(w, c, "kitchen")
    assert deed(w, "fate", to, "kitchen") not in actions.deeds_here(w, c)  # not before it is known
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    do(w, c, deed(w, "fate", to, "kitchen"))
    assert actions.end_due(w).startswith(title + ".")


@pytest.mark.parametrize("who,title", [("", "Midwinter"), ("tully", "Who's coming")])
def test_deciding_nothing_puts_it_on_the_tractor(game, who, title):
    w, c = game
    at(w, c, "bunkroom")
    if who:
        charge(w, c, who, knows(w, c, "rota_seen"))
    later(w, c, 4, 8)
    assert w.module.endings[w.state.ending].title == title


def test_things_happen_without_the_player_unless_it_is_named_first(game):
    w, c = game
    at(w, c, "surgery")
    later(w, c, 3, 6)
    assert w.state.stakes["stores"][0] == "turned" and w.state.stakes["halvard"][0] == "hurt"


def test_naming_it_in_time_keeps_halvard_whole(game):
    w, c = game
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    at(w, c, "surgery")
    later(w, c, 3, 6)
    assert w.state.stakes["stores"][0] == "tidy" and w.state.stakes["halvard"][0] == "well"


def test_every_lie_can_be_broken_by_what_can_be_found():
    m = load_module(PACK)
    for k, clue in m.clues.items():
        if clue.catches:
            assert any(b in m.clues or m.items[b].portable for b in clue.breaks), k


def test_the_lie_about_monday_breaks_on_the_door(game):
    w, c = game
    later(w, c, 1, 10)
    at(w, c, "kitchen")
    knows(w, c, "door_marks")
    notices, said, _ = confront.put(w, c, "tully", "door_marks")
    assert "tully_knock" in w.state.characters[c].clues and said, notices


@pytest.mark.parametrize("line,place,item,stake", [
    ("put the fuse in the radio", "radio_room", "fuse", "radio"),
    ("fit the new filter to the generator", "generator_shed", "spare_filter", "generator"),
    ("use the coffee cloth on the clogged filter", "generator_shed", "coffee_cloth", "generator"),
    ("use the aerial wire", "mast", "", "aerial")])
def test_the_jobs_are_done_in_a_players_own_words(game, line, place, item, stake):
    w, c = game
    if stake == "radio":
        w.state.stakes["aerial"] = ("up", 0)
    at(w, c, place)
    if item:
        w.commit(Event(type="revealed", character=c, data={"items": [item], "minutes": 0}))
        carry(w, c, item)
    target = w.module.items[item].name if item else "aerial wire"
    step = overrides.apply(w, c, line, [{"action": "use_on" if item else "use", "target": target, "uses": target}])[0]
    assert step["action"] == "change", step


def test_the_cook_is_in_the_kitchen_once_breakfast_is_over(game):
    w, c = game
    assert w.state.things["tully"].at == "kitchen"


async def test_a_lining_cut_at_with_bare_hands_says_what_it_wants(game):
    from rpg import resolver
    w, c = game
    at(w, c, "garage")
    step = {"action": "take", "target": "stranger's red jacket", "uses": "my hands"}
    with pytest.raises(actions.ActionError, match="something sharp"):
        await resolver.act(w, c, step, "cut open the jacket lining with my hands", JUDGE)
    carry(w, c, "scissors")
    await resolver.act(w, c, {**step, "uses": "scissors"}, "cut open the jacket lining with the scissors", JUDGE)
    assert w.state.things["pell_card"].at == f"character:{c}"


def test_climbing_the_mast_is_going_there(game):
    w, c = game
    at(w, c, "yard")
    step = overrides.apply(w, c, "climb the mast", [{"action": "climb", "target": "The radio mast"}])[0]
    assert step == {"action": "move", "target": "The radio mast"}


def test_walking_out_on_the_last_words_of_breakfast_ends_it(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK), seed="s")
    c = actions.join(w, "Jo")
    actions.unfold(w, c)
    while actions.still_to_come(w):
        actions.unfold(w, c)
    assert w.state.running
    actions.move(w, c, "kitchen")
    actions.unfold(w, c)
    assert w.state.running is None and w.state.things["tully"].at == "kitchen"


def test_the_card_tells_you_something_only_in_the_cold(game):
    w, c = game
    carry(w, c, "colour_card")
    for place in ("weather_room", "kitchen"):
        at(w, c, place)
        w.state.stakes["warm_test"] = ("no", 0)
        assert "before anybody touched it" in actions.change(w, c, deed(w, "warm_test", "yes", place))[1]
    at(w, c, "garage")
    assert "bright red" in actions.change(w, c, deed(w, "test_self", "yes", "garage"))[1]


def test_cutting_the_lining_is_one_act_however_it_was_read(game):
    w, c = game
    at(w, c, "garage")
    read = [{"action": "use_on", "target": "stranger's red jacket", "uses": "", "aim": "open"}]
    line = "cut open the jacket lining with my hands"
    assert overrides.apply(w, c, line, read) == [{"action": "open", "target": "stranger's red jacket", "uses": ""}]
    assert overrides.apply(w, c, "look at the jacket", [{"action": "examine", "target": "stranger's red jacket"}])[0]["action"] == "examine"


def test_trying_the_card_on_yourself_is_the_deed(game):
    w, c = game
    carry(w, c, "colour_card")
    at(w, c, "garage")
    read = [{"action": "use_on", "target": "colour card", "uses": "", "aim": ""}]
    assert overrides.apply(w, c, "test the card on myself", read)[0] == {"action": "change", "target": "test the colour card on yourself"}
