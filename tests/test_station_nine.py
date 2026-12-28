"""SPOILERS. Station Nine can be played through by doing things in it, with more than one way to the answer."""

import asyncio
import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import accuse, actions, confront, craft, needs, overrides, turn, verbs, wants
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


def test_the_wrong_person_can_be_named_and_is_kept_where_you_can_talk_to_them(game):
    w, c = game
    charge(w, c, "priya", knows(w, c, "bunks", "manifest_six", "priya_owns", "readings_ink"))
    assert named(w) == "priya" and actions.confined(w, "priya")
    assert w.state.things["priya"].at == "storeroom"
    later(w, c, 2, 14, 30)  # her day would have her at her desk
    at(w, c, "storeroom")
    assert "priya" in [p.id for p in actions.observe(w, c).people]
    assert "in the same room" in " ".join(actions.stands(w, "priya"))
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


def copy_of(w):
    return next(k for k in ("halvard", "desmond", "yusuf", "priya") if w.state.stakes[f"{k}_is"][0] == "copy")


def settle(w, c):
    """Name whoever was taken on Tuesday night, so that nothing else is waiting to be decided."""
    if w.state.stakes["swap"][0] == "none":
        later(w, c, 2, 0, 30)
    who = copy_of(w)
    at(w, c, "mess")
    w.state.things["lorna"].at = "mess"
    keys = knows(w, c, "sleeper", f"cold_{who}")
    for _ in range(2):  # it cannot be taken back, so it is asked first
        got = accuse.make(w, c, "lorna", who, "swapped", keys)
    assert w.state.stakes["named"][0] == who, got
    return who


@pytest.mark.parametrize("to,title", [("gone", "Six"), ("shut_in", "The old hut"), ("kept", "Seven")])
def test_what_becomes_of_it_is_the_ending(game, to, title):
    w, c = game
    later(w, c, 1, 10)
    at(w, c, "kitchen")
    assert deed(w, "fate", to, "kitchen") not in actions.deeds_here(w, c)  # not before it is known
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    do(w, c, deed(w, "fate", to, "kitchen"))
    assert actions.end_due(w) == ""  # that is not the end of it
    settle(w, c)
    assert actions.end_due(w).startswith(title + ".")


@pytest.mark.parametrize("who,title", [("", "Midwinter"), ("tully", "Everybody accounted for")])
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


def test_once_all_is_known_the_cover_story_is_not_told_again(game):
    w, c = game
    at(w, c, "kitchen")
    assert "tully_asleep" in actions.clues_on_offer(w, c, "tully")
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    assert not {"tully_asleep", "plane_tully"} & set(actions.clues_on_offer(w, c, "tully"))


def play(w, c, line="", **direct):
    async def go():
        kw = dict(interpreter=MockLLM(default="{}"), narrator=MockLLM(), speaker=MockLLM(default="Well."))
        return [e async for e in turn.play_turn(w, c, text=line, direct=direct or None, **kw)]
    return "".join(e.get("t") or f"({e['notice']})" for e in asyncio.run(go()) if "t" in e or "notice" in e)


def test_the_last_scene_is_waited_out_to_an_ending(game):
    w, c = game
    at(w, c, "yard")
    later(w, c, 4, 5, 58)
    play(w, c, action="wait", minutes=10)
    play(w, c, action="wait", minutes=5)
    said = [play(w, c, action="wait", minutes=20) for _ in range(2)]
    assert all(s.strip() for s in said) and w.state.ending is not None


@pytest.mark.parametrize("to", ["gone", "shut_in", "kept", "left"])
def test_the_driver_can_be_answered_where_he_asks(game, to):
    w, c = game
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    settle(w, c)
    at(w, c, "yard")
    later(w, c, 4, 5, 58)
    play(w, c, action="wait", minutes=10)
    do(w, c, deed(w, "fate", to, "yard"))
    actions.unfold(w, c)
    assert actions.end_due(w)


def test_nobody_speaks_of_what_has_only_just_been_done_out_of_sight(game):
    w, c = game
    at(w, c, "mess")
    w.commit(Event(type="resolved", data={"move": "ransack", "done": True, "until": w.state.minute + 30}))
    assert "turned over" not in " ".join(actions.common_talk(w)) + actions.news(w)
    w.commit(Event(type="waited", character=c, data={"minutes": 31}))
    assert "turned over" in " ".join(actions.common_talk(w)) + actions.news(w)


def test_nailed_boards_are_not_said_to_be_locked(game):
    w, c = game
    assert "locked" not in actions._still_shut(w, "stove_boards")


def test_a_call_that_has_been_heard_does_not_come_again(game):
    w, c = game
    w.commit(Event(type="changed", character=c, data={"stake": "radio", "to": "working"}))
    at(w, c, "kitchen")
    later(w, c, 2, 21, 1)
    assert actions.due(w)[0] == "radio_call"
    knows(w, c, "eight_says")
    assert actions.due(w) is None


def test_a_bare_yes_to_nothing_says_so(game):
    w, c = game
    at(w, c, "old_hut")
    assert "Nothing is waiting" in play(w, c, "y")


def test_somebody_caught_out_is_not_handed_their_old_claim_again(game):
    w, c = game
    knows(w, c, "priya_watch", "priya_owns")
    w.commit(Event(type="caught_out", character=c, data={"person": "priya", "lie": "priya_watch"}))
    stands = " ".join(actions.stands(w, "priya"))
    assert "asleep at her desk" in stands and "awake at her desk" not in stands


@pytest.mark.parametrize("line,steps", [
    ("rip open the lining of the red jacket with the crowbar", [{"action": "use_on", "target": "stranger's red jacket", "uses": "crowbar", "aim": "open"}]),
    ("smash the red jacket", [{"action": "break", "target": "stranger's red jacket"}]),
    ("feel for the stiff thing sewn into the lining", [{"action": "take", "target": "stranger's red jacket"}]),
    ("read the stiff thing in the lining", [{"action": "examine", "target": "identity card"}])])
def test_what_is_sewn_in_waits_for_something_sharp_and_is_never_lost(game, line, steps):
    w, c = game
    at(w, c, "garage")
    actions.take(w, c, "crowbar")

    async def go():
        reader = MockLLM(default=json.dumps({"actions": steps}))
        return [e async for e in turn.play_turn(w, c, text=line, interpreter=reader, narrator=MockLLM(), speaker=MockLLM())]
    said = " ".join(e.get("t") or e.get("notice") or "" for e in asyncio.run(go()))
    assert "sharp" in said and "identity card" not in said
    assert "red_jacket" not in w.state.opened and "red_jacket" not in w.state.broken


def carried_out(w, c, line, reading):
    async def go():
        reader = MockLLM(default=json.dumps({"actions": reading}))
        return [e async for e in turn.play_turn(w, c, text=line, interpreter=reader, narrator=MockLLM(), speaker=MockLLM())]
    return " ".join(e.get("t") or e.get("notice") or "" for e in asyncio.run(go()))


def test_time_waited_before_going_somewhere_is_waited_once(game):
    w, c = game
    at(w, c, "mess")
    later(w, c, 1, 21, 17)
    steps = [{"action": "wait", "until": "21:30"}, {"action": "move", "target": "The kitchen"}, {"action": "examine", "target": "iron stove"}]
    carried_out(w, c, "wait until 9:30 pm, then go to the kitchen and look at the stove", steps)
    assert w.state.minute < 21 * 60 + 40


@pytest.mark.parametrize("step", [{"action": "pry"}, {"action": "use_on", "aim": "open"}])
def test_what_stands_in_another_room_is_not_worked_on_from_here(game, step):
    w, c = game
    at(w, c, "garage")
    actions.take(w, c, "crowbar")
    for place in ("kitchen", "mess"):
        w.commit(Event(type="moved", character=c, data={"to": place, "minutes": 1}))
    said = carried_out(w, c, "pry the boards off with the crowbar", [{**step, "target": "boards", "uses": "crowbar"}])
    assert "The boards behind the stove isn't here" in said and "stove_boards" not in w.state.opened


def test_going_at_the_seam_with_a_blunt_tool_is_not_told_as_done(game):
    w, c = game
    at(w, c, "garage")
    said = carried_out(w, c, "use the shovel on the seam like a chisel", [{"action": "use_on", "target": "seam", "uses": "snow shovel", "aim": "damage"}])
    assert "sharp" in said


def test_a_place_is_gone_to_by_its_other_name(game):
    w, _ = game
    wrong = [{"action": "move", "target": "The mess"}]
    assert overrides._goes_where_it_says(w, "go to the stores", wrong)[0]["target"] == "The storeroom"
    assert overrides._goes_where_it_says(w, "go to the coat hooks", wrong) == wrong
    assert overrides._goes_where_it_says(w, "go to the stores and look about", wrong) == wrong


def test_accusing_somebody_of_a_lie_with_what_disproves_it_catches_them(game):
    w, c = game
    at(w, c, "mess")
    knows(w, c, "tully_asleep", "halvard_light", "bunks")
    wrong = " ".join(accuse.make(w, c, "lorna", "tully", "lied", ["bunks"])[0])
    assert "does not go against anything Tully Brandt has told you" in wrong
    for pid in ("lorna", "tully"):  # here, and not before: anything that happens can send them back to their work
        w.state.things[pid].at = "mess"
    notices, said, _ = accuse.make(w, c, "lorna", "tully", "lied", ["bunks", "halvard_light"])
    assert "caught Tully Brandt out" in " ".join(notices) and "Somebody knocked" in said, (notices, said)
    assert "tully_knock" in w.state.characters[c].clues


def test_a_lie_shown_behind_their_back_counts_but_they_have_not_owned_up(game):
    w, c = game
    at(w, c, "garage")
    w.state.things["lorna"].at, w.state.things["tully"].at = "garage", "kitchen"
    knows(w, c, "tully_asleep", "halvard_light")
    notices, said, show = accuse.make(w, c, "lorna", "tully", "lied", ["halvard_light"])
    assert "That shows it" in " ".join(notices) and not said and show
    assert "tully_knock" not in w.state.characters[c].clues and "tully_asleep" not in w.state.characters[c].caught


async def test_the_room_answers_when_somebody_is_caught_out_and_holds_it_against_them(game):
    from orchestrator.llm import MockLLM
    from rpg import suspicion
    w, c = game
    at(w, c, "mess")
    knows(w, c, "tully_asleep", "halvard_light")
    for pid in ("lorna", "halvard"):  # she is fond of Tully, he is not
        suspicion.take_up(w, pid, "said:x", "desmond", 12, "Desmond hid something.")
    for pid in ("lorna", "tully", "desmond", "halvard"):
        w.state.things[pid].at = "mess"
    model = MockLLM(default=json.dumps({"manner": "Lorna puts her spoon down.", "say": "You shut him out, Tully?",
                                        "other": "Desmond Achebe", "other_say": "He was alive, then."}))
    shown = "".join(e.get("t", "") for e in [e async for e in accuse.told(w, c, "lorna", "tully", "lied", ["halvard_light"], model)])
    assert "Somebody knocked" in shown and "You shut him out, Tully?" in shown and "He was alive, then." in shown
    assert "owned up to" in str(model.calls[-1])
    of, _, best = suspicion.top(w, "halvard")
    assert "held it shut" in suspicion.asked(w, c, "lorna", "What do you make of that?")[1]
    assert suspicion.top(w, "lorna")[0] == "desmond" and of == "tully" and "held it shut" in best["say"]


def test_a_lie_already_caught_is_said_to_be_caught(game):
    w, c = game
    knows(w, c, "tully_asleep", "tully_knock")
    w.commit(Event(type="caught_out", character=c, data={"person": "tully", "lie": "tully_asleep"}))
    said = " ".join(accuse.make(w, c, "lorna", "tully", "lied", ["tully_asleep"])[0])
    assert "caught Tully Brandt in a lie already" in said
    assert "they were never" in accuse.make(w, c, "tully", "tully", "never", ["bunks"])[0][0]


def test_a_look_at_somebody_says_who_they_are_as_the_journal_does(game):
    w, c = game
    at(w, c, w.state.things["lorna"].at)
    said = carried_out(w, c, "look at Lorna", [{"action": "examine", "target": "Lorna Cade"}])
    who = w.module.people["lorna"]
    assert who.description in said and who.known_as in said


def test_come_with_me_sent_again_after_undo_brings_them_along(game, monkeypatch):
    from rpg import sway
    w, c = game
    at(w, c, w.state.things["lorna"].at)
    knows(w, c, "chart_temps")

    async def read(*a):
        return {"act": "come", "claim": "the charts are odd", "about": "Tully Brandt", "harms": True, "reason": "some"}

    monkeypatch.setattr(sway, "_read", read)
    monkeypatch.setattr(sway, "_dice", lambda *a: 20)
    proof = confront.evidence(w, c)["chart_temps"]
    said = carried_out(w, c, f"persuade Lorna Cade: come with me with: {proof} \u2014 say to Lorna Cade: come on", [])
    assert "Lorna Cade will come with you." in said and w.state.company["lorna"]["with"] == c


# ---- what the first person to play it through ran into

def proved(w, c):
    w.commit(Event(type="changed", character=c, data={"stake": "impostor", "to": "tully", "news": "", "gone": [],
                                                      "shut_in": {"tully": "kitchen"}}))


@pytest.mark.parametrize("line", ["use colour card on tully", "use the card on Tully", "hold color card on tully",
                                  "put colour card on tully"])
def test_the_card_used_on_somebody_is_the_test_however_it_is_put(game, line):
    w, c = game
    carry(w, c, "colour_card")
    wrong = [{"action": "use_on", "target": "Tully Brandt", "uses": "colour card"}]
    at(w, c, "garage")
    w.state.things["tully"].at = "garage"
    assert overrides.apply(w, c, line, wrong)[0]["target"] == deed(w, "test_tully", "yes", "garage")
    at(w, c, "mess")
    w.state.things["tully"].at = "mess"
    assert overrides.apply(w, c, line, wrong)[0]["target"] == deed(w, "warm_test", "yes", "mess")


def test_other_things_used_on_somebody_are_not_the_test(game):
    w, c = game
    carry(w, c, "colour_card", "tractor_fuse")
    at(w, c, "garage")
    w.state.things["tully"].at = "garage"
    wrong = [{"action": "use_on", "target": "Tully Brandt", "uses": "tractor fuse"}]
    assert overrides._does_the_job(w, c, "use tractor fuse on tully", wrong) == wrong


def test_the_card_only_shown_to_somebody_tells_nothing(game):
    from rpg import writer
    w, c = game
    carry(w, c, "colour_card")
    at(w, c, w.state.things["lorna"].at)
    show = "say to Lorna Cade: look at this colour card"
    assert "sees this and nothing else: The patch is red, but so it was" in writer.brief(w, c, show, [], [], "lorna", [])
    at(w, c, "garage")
    w.state.things["lorna"].at = "garage"
    assert "is only held out or talked about" in writer.brief(w, c, show, [], [], "lorna", [])
    assert "is only held out" not in writer.brief(w, c, "say to Lorna Cade: hello", [], [], "lorna", [])


def test_what_was_mended_looks_mended(game):
    w, c = game
    for stake, to in (("generator", "steady"), ("radio", "working")):
        w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": ""}))
    for place, item, gone in (("generator_shed", "generator_item", "clogged"), ("radio_room", "radio", "empty")):
        at(w, c, place)
        thing = next(t for t in actions.observe(w, c).items if t.id == item)
        assert gone not in actions.known(w, thing) and "breath" not in actions.known(w, thing)


def test_once_it_is_proved_the_cook_stays_in_the_kitchen_and_is_dealt_with_there(game):
    w, c = game
    w.state.company["tully"] = {"with": c}
    proved(w, c)
    assert w.state.things["tully"].at == "kitchen" and "tully" not in w.state.company
    at(w, c, "bunkroom")
    for line in ("send Tully out onto the ice", "shut tully in the old hut"):
        assert "kitchen" in overrides.elsewhere(w, c, line)
    assert overrides.elsewhere(w, c, "say to Lorna: send Tully out on the ice") == ""
    assert overrides.elsewhere(w, c, "look at Tully") == ""
    knows = " ".join(actions.stands(w, "lorna"))
    assert "You will not lock anybody up on a feeling" not in knows and "stand by whatever they choose" in knows


def test_nothing_on_the_stove_to_lever_open(game):
    w, c = game
    carry(w, c, "crowbar")
    at(w, c, "kitchen")
    with pytest.raises(actions.ActionError, match="nothing on the iron stove to lever"):
        asyncio.run(craft.use(w, c, "iron stove", "pries", "crowbar", JUDGE))


def test_a_meal_is_the_one_being_eaten_and_a_switch_is_the_one_in_reach(game):
    w, c = game
    carry(w, c, "plums", "tape_recorder")
    at(w, c, "old_hut")
    assert overrides.apply(w, c, "eat lunch", [{"action": "use_up", "target": "tin of plums"}])[0]["action"] == "nothing"
    kept = [{"action": "use_up", "target": "tin of plums"}]
    assert overrides._sits_down_to_eat(w, c, "eat the plums") == []
    assert overrides._plays(w, c, "press swtich", kept) == [{"action": "play", "target": "tape recorder"}]
    assert overrides._plays(w, c, "press the plums", kept) == kept


def test_where_a_thing_was_is_told_to_the_writer_and_not_the_player(game):
    from rpg import deeds
    w, c = game
    at(w, c, "garage")
    w.commit(Event(type="revealed", character=c, data={"items": ["photo_six"], "minutes": 0}))
    said, _ = asyncio.run(deeds.take(w, c, "February photograph", JUDGE))
    assert "ash bin" in actions.briefed([said]) and "ash bin" not in actions.printed([said])


def test_the_hint_to_persuade_is_not_given_to_a_plain_question():
    asks = lambda s: bool("?" in s and confront.ASKS_FACT.search(s))  # noqa: E731
    assert asks("say to Desmond Achebe: How can you be sick when you're the doctor?")
    assert asks("Can you even bake at this altitude?")
    assert not asks("can you come to the garage with me?")


def test_what_was_told_before_is_put_by_the_question(game):
    from rpg import writer
    w, c = game
    at(w, c, w.state.things["yusuf"].at)
    actions.speak(w, c, "yusuf", "Do you know an Owen?", "Owen Pell? Yes.")
    actions.speak(w, c, "yusuf", "Well he's the frozen guy. I found his ID card.", "Frozen. Right.")
    actions.speak(w, c, "yusuf", "Do you like football?", "Do I!")
    said = writer.brief(w, c, "say to Yusuf Rahmani: Owen is dead!", [], [], "yusuf", [])
    talk = said.split("THE CONVERSATION SO FAR", 1)[1]
    assert talk.index("frozen guy") < talk.index("football") < talk.index("AND NOW")
    assert said.count("frozen guy") == 1  # once, where it was said
    for i in range(8):  # further back than the talk in front of them goes, it is still found
        actions.speak(w, c, "yusuf", f"Number {i}?", f"That was number {i}, that was.")
    assert "frozen guy" in writer.earlier(w, "yusuf", c, "Owen is dead!")
    assert writer.earlier(w, "yusuf", c, "Nice hair") == ""


def test_whoever_answers_follows_the_conversation(game):
    from rpg import suspicion, writer
    w, c = game
    at(w, c, w.state.things["desmond"].at)
    name = w.state.things["desmond"].name
    actions.speak(w, c, "desmond", "I found a card.", "A card? Give it here. I want to know where it came from.")
    said = writer.brief(w, c, f"say to {name}: In his jacket.", [], [], "desmond", [])
    assert "has asked these already" in said and "* I want to know where it came from." in said
    chart = f"say to {name}: What's wrong with Tully's reading on the chart?"
    assert not suspicion.ASKS.search(chart) and suspicion.ASKS.search("What's wrong with Tully?")
    assert "nineteen" in writer.untold(w, c, "desmond", chart, "")  # he knows, so he does not say otherwise
    assert "nineteen" not in writer.untold(w, c, "desmond", "Nice hair", "")


def test_talk_without_quotation_marks_is_still_talk(game):
    from rpg import writer
    w, c = game
    at(w, c, w.state.things["yusuf"].at)
    line = writer.quoted(w, c, "Yusuf Rahmani: Halvard told me I dreamed it.", "yusuf")
    assert line == 'Yusuf Rahmani: "Halvard told me I dreamed it."'
    assert writer.present(w, c, line, "yusuf") and writer.spoken(w, c, line, "yusuf")
    assert writer.quoted(w, c, "He laughs: nothing else.", "yusuf") == "He laughs: nothing else."
    for slip in ('"Yusuf Rahmani:"Yes, it was.', '"Yusuf Rahmani: Yes, it was."'):
        assert writer.spoken(w, c, writer.quoted(w, c, slip, "yusuf"), "yusuf")["yusuf"] == "Yes, it was."
    assert writer.quoted(w, c, '"Yusuf Rahmani" nods. "Yes."', "yusuf") == 'Yusuf Rahmani nods. "Yes."'
    two = writer.spoken(w, c, 'Yusuf Rahmani: "Right," he says. "It was him."', "yusuf")
    assert two["yusuf"] == "Right. It was him."


def test_the_same_business_before_an_answer_is_told_once(game):
    from rpg import writer
    w, c = game
    at(w, c, w.state.things["lorna"].at)
    first = 'Lorna looks up from the papers and takes her glasses off. "No," she says.'
    assert writer.fresh_start(w, c, first) == first
    w.commit(Event(type="told", character=c, data={"place": "mess", "text": first}))
    assert writer.fresh_start(w, c, 'Lorna sets down her mug and rubs her nose. "Yes," she says.') == 'Lorna Cade: "Yes," she says.'
    kept = 'Lorna laughs. "Yes," she says.'
    assert writer.fresh_start(w, c, kept) == kept
