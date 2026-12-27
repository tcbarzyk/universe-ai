"""SPOILERS. The Marguerite can be played through by doing things in it, with more than one way at each job."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import accuse
from rpg import actions, craft, needs, onair, overrides, resolver, verbs, wants, word
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "marguerite"
JUDGE = MockLLM(default=json.dumps({"have": True, "works": True, "weak": False, "why": "It gives.", "breakable": True,
                                    "portion": "", "outcome": "opens"}))


def game(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK), seed="s")
    return w, actions.join(w, "Jo")


def at(w, c, place):
    w.state.characters[c].place = place


def clock(w, c, day, hour, minute=0):
    """Breakfast plays out, then the time moves on, and everyone with it to where their day has them."""
    for _ in range(6):  # watched, it moves on a stage a turn; left, it runs by the clock
        actions.unfold(w, c)
    if w.state.running:
        w.commit(Event(type="waited", character=c, data={"minutes": 60}))
        actions.unfold(w, c)
    w.commit(Event(type="waited", character=c, data={"minutes": (day - 1) * 1440 + hour * 60 + minute - w.state.minute}))


def carry(w, c, *items):
    for i in items:
        w.commit(Event(type="took", character=c, data={"item": i}))


async def force(w, c, thing, tool):
    for _ in range(40):  # forcing may be a roll
        if any(i in w.state.broken or i in w.state.opened for i, t in w.module.items.items() if t.name == thing):
            return
        await craft.use(w, c, thing, "pries", tool, JUDGE, [])
    raise AssertionError(f"{thing} never gave way")


def do(w, c, deed):
    """A deed, answering yes where it asks to be sure."""
    try:
        return actions.change(w, c, deed)
    except actions.ActionError as e:
        if "(y/n)" not in str(e):
            raise
    return actions.change(w, c, deed)


def deed(w, stake, to, place):
    return next(x.deed for x in w.module.stakes[stake].changes if x.to == to and x.at == place)


async def engines(w, c, patch="sea_boots", pin="davit_pin"):
    at(w, c, "deck")
    carry(w, c, "crowbar", patch)
    await force(w, c, "old lifeboat crane", "crowbar")
    carry(w, c, pin)
    at(w, c, "engine_room")
    await force(w, c, "sea strainer", "crowbar")
    do(w, c, "patch the burst cooling pipe")
    do(w, c, "fit a new steel pin in the broken coupling")
    do(w, c, "start the engines with the starting lever")


async def test_the_engines_can_be_mended_and_the_ship_still_does_not_move(tmp_path):
    w, c = game(tmp_path)
    await engines(w, c)
    assert w.state.stakes["engine"][0] == "running" and w.state.ending is None
    assert w.state.things["wedding_ring"].hidden is None  # it was in the strainer


def test_the_engines_need_every_part(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    with pytest.raises(actions.ActionError):
        do(w, c, "patch the burst cooling pipe")
    with pytest.raises(actions.ActionError):
        do(w, c, "start the engines with the starting lever")


@pytest.mark.parametrize("patch", ["sea_boots", "hot_bottle", "fire_hose"])
def test_any_thick_rubber_makes_a_patch(tmp_path, patch):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    carry(w, c, patch)
    do(w, c, "patch the burst cooling pipe")
    assert w.state.stakes["pipe"][0] == "patched"


async def test_the_bell_goes_over_and_that_is_the_end_of_it(tmp_path):
    w, c = game(tmp_path)
    await engines(w, c)
    at(w, c, "deck")
    lift = "lift the bell out of the hold with the winch and drop it into the sea"
    with pytest.raises(actions.ActionError):
        do(w, c, lift)  # the hatch is shut
    carry(w, c, "hold_key")
    await craft.use(w, c, "forward hatch", "opens", "spare keys", JUDGE, [])
    do(w, c, lift)
    assert actions.end_due(w).startswith("Halifax.")


async def test_the_captain_can_help_once_he_knows(tmp_path):
    w, c = game(tmp_path)
    clock(w, c, 1, 14, 30)  # he walks the deck, and Vivian has gone in
    at(w, c, "deck")
    crank = "crank the winch by hand with Captain Garrow and drop the bell into the sea"
    assert crank not in actions.deeds_here(w, c)
    do(w, c, deed(w, "captain", "told", "deck"))
    w.commit(Event(type="opened", character=c, data={"item": "hatch"}))
    do(w, c, crank)
    assert actions.end_due(w).startswith("The wind.")


def test_nobody_tells_him_in_front_of_vivian(tmp_path):
    w, c = game(tmp_path)
    with pytest.raises(actions.ActionError):
        do(w, c, deed(w, "captain", "told", "saloon"))  # she is at breakfast


@pytest.mark.parametrize("to,title", [("captain", "A life for a life."), ("you", "Breakfast.")])
def test_the_legend_is_wrong_about_what_is_owed(tmp_path, to, title):
    w, c = game(tmp_path)
    clock(w, c, 1, 14, 30)  # he walks the deck, and Vivian has gone in
    at(w, c, "deck")
    do(w, c, deed(w, "captain", "told", "deck"))
    do(w, c, deed(w, "debt", to, "deck"))
    assert actions.end_due(w).startswith(title)


@pytest.mark.parametrize("killer,title", [("none", "Deck level."), ("teague", "The boats.")])
def test_doing_nothing_ends_in_the_boats(tmp_path, killer, title):
    w, c = game(tmp_path)
    at(w, c, "quarters")
    w.commit(Event(type="changed", character=c, data={"stake": "killer", "to": killer, "news": "", "gone": []}))
    ending = ""
    while not ending and w.state.minute < 5 * 1440:
        verbs.pass_time(w, c, 60)
        wants.stir_world(w)
        actions.unfold(w, c)
        ending = actions.end_due(w)
    assert ending.startswith(title)


async def test_the_hold_can_be_reached_through_the_ventilator(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "store")
    carry(w, c, "crowbar")
    await force(w, c, "ventilator grille", "crowbar")
    assert not craft.shut(w, "store", "hold") and craft.shut(w, "deck", "hold")


async def test_the_page_has_to_be_cut_out(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "lunt_cabin")
    step = {"action": "take", "target": "last page"}
    with pytest.raises(actions.ActionError):
        await resolver.act(w, c, step, "cut open the back cover", JUDGE)
    carry(w, c, "galley_knife")
    await resolver.act(w, c, {**step, "uses": "boning knife"}, "cut the page out with the boning knife", JUDGE)
    actions.study(w, c, "last_page")
    assert "page_read" in w.state.characters[c].clues


async def test_the_pipe_is_out_of_reach_without_something_to_stand_on(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "galley")
    assert craft.out_of_reach(w, "pipe_smoke", c)
    await craft.use(w, c, "captain's pipe", "raises", "kitchen stool", JUDGE, [])
    said = needs.gift(w, c, "captain", "pipe_smoke", "wanted", False)
    assert w.state.things["desk_key"].at == f"character:{c}" and said


async def test_the_locker_is_not_opened_in_front_of_him(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "radio_room")
    carry(w, c, "crowbar")
    clock(w, c, 1, 10)
    with pytest.raises(actions.ActionError):
        await craft.use(w, c, "battery locker", "pries", "crowbar", JUDGE, [])
    clock(w, c, 1, 19, 30)
    await force(w, c, "battery locker", "crowbar")
    actions.study(w, c, "drops")
    assert "bottle_found" in w.state.characters[c].clues


def test_a_mended_radio_hears_the_other_ship(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "masthead")
    do(w, c, "clip the aerial wire back on its hook")
    at(w, c, "radio_room")
    carry(w, c, "recorder")
    do(w, c, "put a valve in the radio and switch it on")
    clock(w, c, 1, 21, 5)
    for _ in range(3):
        actions.unfold(w, c)
    assert "cordelia" in w.state.characters[c].clues


def later(w, c, minute):
    while w.state.minute < minute:
        verbs.pass_time(w, c, min(60, minute - w.state.minute))
        wants.stir_world(w)
        actions.unfold(w, c)


def test_water_comes_in_on_the_second_night_and_can_be_stopped(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "quarters")
    later(w, c, 1440 + 1435 + 300)
    assert w.state.stakes["flood"][0] == "rising"
    at(w, c, "tunnel")
    carry(w, c, "wrench")
    do(w, c, "close the stern sea valve")
    assert w.state.stakes["flood"][0] == "stopped"


def test_naming_him_in_time_keeps_the_water_out(tmp_path):
    w, c = game(tmp_path)
    clock(w, c, 1, 10)
    at(w, c, "bridge")
    charge = lambda: accuse.make(w, c, "aske", "teague", "killed", list(w.state.characters[c].clues)[-3:])  # noqa: E731
    charge()
    assert w.state.stakes["killer"][0] == "none"
    actions.study(w, c, "drops")
    charge()  # a bottle by itself shows nothing
    assert w.state.stakes["killer"][0] == "none"
    actions.study(w, c, "cup")
    assert "Go ahead" in charge()[0][0]
    charge()
    assert w.state.stakes["killer"][0] == "teague"
    at(w, c, "quarters")
    later(w, c, 1440 + 1435 + 300)
    assert w.state.stakes["flood"][0] == "dry"


def test_each_lie_can_be_broken_more_than_one_way():
    m = load_module(PACK)
    lies = [c for c in m.clues.values() if c.catches]
    assert len(lies) >= 5 and all(len(c.breaks) > 1 for c in lies)


def test_everybody_is_somewhere_at_every_hour():
    m = load_module(PACK)
    for pid, p in m.people.items():
        for minute in range(0, 1440, 15):
            assert not p.schedule or m.block_at(pid, minute).place in m.places
    for pid in ("captain", "vivian", "aske", "bello", "pilar", "nico", "teague", "hesketh", "lunt"):
        assert m.block_at(pid, 480).place == "saloon" and m.block_at(pid, 1170).place == "saloon", pid


@pytest.mark.parametrize("line,read,item,becomes", [
    ("wrap the rubber boots round the split pipe", "take", "sea_boots", "change"),
    ("fix the burst pipe with the hot water bottle", "use_on", "hot_bottle", "change"),
    ("put the steel pin in the coupling", "put", "davit_pin", "change"),
    ("hit the burst pipe with the rubber boots", "use_on", "sea_boots", "use_on"),
    ("could the rubber boots mend the burst pipe?", "talk", "sea_boots", "talk"),
    ("put the steel pin on the tool board", "put", "davit_pin", "put"),
    ("poke the burst pipe with the crowbar", "use_on", "crowbar", "use_on")])
def test_the_right_thing_on_the_right_thing_does_the_job(tmp_path, line, read, item, becomes):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    w.commit(Event(type="revealed", character=c, data={"items": [item], "minutes": 0}))
    carry(w, c, item)
    assert overrides.apply(w, c, line, [{"action": read, "target": "x", "uses": ""}])[0]["action"] == becomes


def test_the_captain_talks_of_monday_on_the_bridge_and_not_over_breakfast(tmp_path):
    w, c = game(tmp_path)
    assert not {"g_monday", "g_cocoa"} & set(actions.clues_on_offer(w, c, "captain"))
    clock(w, c, 1, 10)
    assert {"g_monday", "g_cocoa"} <= set(actions.clues_on_offer(w, c, "captain"))


def test_everyone_knows_not_to_tell_him_until_he_has_been_told(tmp_path):
    w, _ = game(tmp_path)
    hushed = lambda: {p for p in w.module.people if any("nobody is to tell him" in x for x in actions.stands(w, p))}  # noqa: E731
    assert hushed() == set(w.module.people) - {"captain", "zofia"}
    w.state.stakes["captain"] = ("told", 0)
    assert not hushed()


def test_a_game_already_begun_gets_the_map_as_it_is_drawn_now(tmp_path):
    from play.app import seen
    w, c = game(tmp_path)
    drawn = {i: (p.x, p.y) for i, p in load_module(PACK).places.items()}
    w.module.places["saloon"].x = 9.0
    assert {n["id"]: (n["x"], n["y"]) for n in seen(w, c)["map"]["nodes"]}["saloon"] == drawn["saloon"]


def test_the_clock_names_the_days_as_people_do(tmp_path):
    w, c = game(tmp_path)
    assert actions.observe(w, c).time == "Thursday, 8:00 am"
    assert actions.minutes_until(w, "saturday 18:00") == 2 * 1440 + 10 * 60
    assert actions.minutes_until(w, "sunday") == 3 * 1440
    assert actions.minutes_until(w, "thursday night") == 13 * 60  # tonight, not a week off
    w.commit(Event(type="waited", character=c, data={"minutes": 3 * 1440}))
    assert actions.observe(w, c).time == "Sunday, 8:00 am"


def test_bello_knows_which_repairs_are_done(tmp_path):
    w, c = game(tmp_path)
    says = lambda: " ".join(actions.stands(w, "bello"))  # noqa: E731
    assert "still split" in says() and "still broken" in says() and not actions.changed_for(w, "bello")
    w.state.stakes["pipe"] = ("patched", 0)
    assert "still split" not in says() and "still broken" in says()
    w.state.stakes["coupling"] = ("pinned", 0)
    assert "still choked" in says() and "start the engines" not in says()
    w.state.opened.append("strainer")
    assert not any(x in says() for x in ("still split", "still broken", "still choked")) and "start the engines" in says()
    assert "start the engines" in " ".join(actions.changed_for(w, "bello"))


@pytest.mark.parametrize("line,becomes", [("use starting lever", "change"), ("throw the lever over", "change"),
                                          ("pull the lever", "change"), ("smash the lever", "use"),
                                          ("use the tool board", "use"), ("should I pull the lever?", "use")])
def test_working_the_lever_starts_the_engines_once_they_are_mended(tmp_path, line, becomes):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    step = [{"action": "use", "target": "starting lever"}]
    assert overrides.apply(w, c, line, step)[0]["action"] != "change"  # not while they are broken
    w.state.stakes.update(pipe=("patched", 0), coupling=("pinned", 0))
    assert (overrides.apply(w, c, line, step)[0]["action"] == "change") is (becomes == "change")


def test_the_lever_says_so_when_it_is_too_soon(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    assert "will not start" in overrides.not_yet(w, c, "pull the lever")
    assert not overrides.not_yet(w, c, "look at the lever") and not overrides.not_yet(w, c, "use the tool board")
    w.state.stakes.update(pipe=("patched", 0), coupling=("pinned", 0))
    assert not overrides.not_yet(w, c, "pull the lever")


async def test_a_made_up_handle_can_be_what_a_deed_is_done_with(tmp_path):
    from orchestrator.llm import MockLLM
    from rpg import verbs

    w, c = game(tmp_path)
    at(w, c, "engine_room")
    w.state.stakes.update(pipe=("patched", 0), coupling=("pinned", 0))
    w.state.opened.append("strainer") if isinstance(w.state.opened, list) else w.state.opened.add("strainer")
    actions.add_found(w, c, "brass handle", "A brass handle on the engine.", portable=False)
    await verbs.perform(w, c, [{"action": "use", "target": "brass handle"}], MockLLM(default='{"number": 1}'), "use the brass handle")
    assert actions.stake_state(w, "engine") == "running"


async def test_company_told_to_stop_following_stops_without_a_roll(tmp_path):
    from orchestrator.llm import MockLLM
    from rpg import favours, sway

    w, c = game(tmp_path)
    clock(w, c, 1, 14)
    at(w, c, "captain_cabin")
    w.state.things["vivian"].at = "captain_cabin"
    favours.do(w, c, "vivian", {"act": "come"})
    w.commit(Event(type="moved", character=c, data={"to": "saloon", "minutes": 5}))
    assert w.state.things["vivian"].at == "saloon"
    assert "asked you to come" in actions.why_here(w, "vivian") and actions.current_block(w, "vivian") is None
    got = await sway.read(w, c, "vivian", "say to Vivian Garrow: Okay please stop following me", MockLLM(default="{}"))
    notices, _ = sway.sway(w, c, "vivian", got)
    assert notices == ["Vivian Garrow will stop following you."] and "vivian" not in w.state.company
    w.commit(Event(type="moved", character=c, data={"to": "deck", "minutes": 5}))
    assert w.state.things["vivian"].at != "deck"
    assert await sway.read(w, c, "vivian", "stop following me", MockLLM(default="{}")) is None


def test_giving_the_captain_his_ring_is_only_that(tmp_path):
    w, c = game(tmp_path)
    clock(w, c, 1, 14)
    at(w, c, "deck")
    w.state.opened.append("strainer")
    w.commit(Event(type="revealed", character=c, data={"items": ["wedding_ring"], "minutes": 1}))
    carry(w, c, "wedding_ring")
    w.state.things["captain"].at = "deck"
    step = [{"action": "change", "target": "go into the sea yourself, in the captain's place, to pay the debt"}]
    assert overrides.apply(w, c, "give ring to captain", step)[0]["action"] == "give"
    assert overrides.apply(w, c, "go into the sea for the captain", step)[0]["action"] == "change"


def test_a_shared_surname_does_not_answer_from_behind_a_door(tmp_path):
    from rpg import turn

    w, c = game(tmp_path)
    at(w, c, "hold")
    w.state.things["vivian"].at, w.state.things["captain"].at = "hold", "deck"
    assert "captain" in actions.through_door(w, c)
    assert turn._at_the_door(w, c, "say to Vivian Garrow: Stop following me") is None
    assert turn._at_the_door(w, c, "say to Captain Garrow: hello")[0] == "captain"


LIFT = "lift the bell out of the hold with the winch and drop it into the sea"


@pytest.mark.parametrize("line,lifts", [
    ("attach bell to winch", True), ("use the winch to lift the bell", True), ("grab bell with winch", True),
    ("throw the bell into the sea", True), ("operate winch", False), ("look at the bell and the winch", False),
    ("should I lift the bell with the winch?", False)])
async def test_the_bell_and_the_winch_go_together_in_any_words(tmp_path, line, lifts):
    w, c = game(tmp_path)
    await engines(w, c)
    step = [{"action": "attempt", "target": line}]
    at(w, c, "hold")
    assert bool(overrides.elsewhere(w, c, line)) is lifts
    assert overrides.apply(w, c, line, step)[0]["action"] != "change"
    at(w, c, "deck")
    assert not overrides.elsewhere(w, c, line)
    assert (overrides.apply(w, c, line, step)[0] == {"action": "change", "target": LIFT}) is lifts


async def test_the_bell_with_the_captain_is_the_other_deed_and_both_ask_first(tmp_path):
    w, c = game(tmp_path)
    await engines(w, c)
    at(w, c, "deck")
    w.state.stakes["captain"] = ("told", 0)
    step = [{"action": "attempt", "target": "winch"}]
    assert "with Captain Garrow" in overrides.apply(w, c, "crank the bell up on the winch with the captain", step)[0]["target"]
    assert overrides.apply(w, c, "lift the bell with the winch", step)[0]["target"] == LIFT
    w.state.opened.append("hatch")
    with pytest.raises(actions.ActionError, match="Go ahead"):
        actions.change(w, c, LIFT)
    assert w.state.stakes["debt"][0] == "owing"


def test_teague_owns_up_at_the_end_only_if_he_shut_the_valve_himself(tmp_path):
    w, c = game(tmp_path)
    w.state.stakes.update(flood=("stopped", 0), debt=("bell", 0))
    assert "wrote it all down" not in actions._afterwards(w)
    w.state.made.append("teague_shuts")
    assert "wrote it all down" in actions._afterwards(w)


def test_nobody_tells_the_captain_what_is_said_of_him_until_he_knows(tmp_path):
    w, c = game(tmp_path)
    w.state.running = None
    for p in w.module.people:
        w.state.things[p].at = "engine_room"
    for p in ("nico", "captain"):
        w.state.things[p].at = "deck"
    at(w, c, "bridge")
    clock_on = lambda: w.commit(Event(type="waited", character=c, data={"minutes": 60}))  # noqa: E731
    w.commit(Event(type="word_out", character=c, data={"text": "Jo said that Captain Garrow is dead.", "holders": ["nico"]}))
    w.commit(Event(type="word_out", character=c, data={"text": "Jo fixed the aerial.", "holders": ["nico"]}))
    clock_on()
    for p in ("nico", "captain"):
        w.state.things[p].at = "deck"
    word.travel(w, c), word.travel(w, c)
    dead, wire = w.state.words
    assert "captain" in wire.heard and "captain" not in dead.heard
    w.state.stakes["captain"] = ("told", 0)
    word.travel(w, c)
    assert "captain" in dead.heard


def test_company_waits_outside_while_zofia_is_hiding(tmp_path):
    w, c = game(tmp_path)
    clock(w, c, 1, 12)
    at(w, c, "deck")
    w.state.opened.append("hatch")
    w.state.things["nico"].at = "deck"
    w.state.company["nico"] = {"with": c, "until": w.state.minute + 600}
    assert actions.move(w, c, "hold").waits == ("Nico Sand",) and w.state.things["nico"].at == "deck"
    assert actions.move(w, c, "deck").waits == ()
    assert actions.move(w, c, "saloon").waits == () and w.state.things["nico"].at == "saloon"
    actions.move(w, c, "deck")
    w.state.stakes["stowaway"] = ("found", 0)
    assert actions.move(w, c, "hold").waits == () and w.state.things["nico"].at == "hold"


@pytest.mark.parametrize("line", ["use the iron hand wheel on the stern sea valve", "fix sea valve", "close the valve",
                                  "put the hand wheel on the valve"])
def test_the_shut_valve_says_that_it_is_shut(tmp_path, line):
    w, c = game(tmp_path)
    at(w, c, "tunnel")
    carry(w, c, "hand_wheel")
    w.state.things["hand_wheel"].hidden = None
    for state, shut in (("dry", True), ("stopped", True), ("rising", False)):
        w.state.stakes["flood"] = (state, 0)
        assert ("shut already" in overrides.not_yet(w, c, line)) is shut, state
    w.state.stakes["flood"] = ("rising", 0)
    if "wheel" in line:
        assert overrides.apply(w, c, line, [{"action": "use", "target": "stern sea valve"}])[0]["action"] == "change"


@pytest.mark.parametrize("line,plays", [("play tape recorder", True), ("play the tape", True), ("listen to the tape", True),
                                        ("use the tape recorder", True), ("look at the tape recorder", False),
                                        ("use the tape recorder valve on the radio", False)])
def test_the_tape_can_be_played_and_only_playing_it_tells_you_anything(tmp_path, line, plays):
    w, c = game(tmp_path)
    at(w, c, "lunt_cabin")
    carry(w, c, "recorder")
    actions.study(w, c, "recorder")
    assert "tape_heard" not in w.state.characters[c].clues
    step = overrides.apply(w, c, line, [{"action": "use", "target": "tape recorder"}])[0]
    assert (step["action"] == "play") is plays
    if plays:
        assert "Jonas Aske" in onair.play(w, c, step["target"])[0] and "tape_heard" in w.state.characters[c].clues


def test_using_a_thing_does_not_put_it_down():
    assert not overrides.lets_go("use the iron hand wheel on the valve")
    assert overrides.lets_go("leave the lamp on the step") and overrides.lets_go("throw the rope over the wall")


# --- faults found by another player's run through it

def reveal(w, c, *items):
    w.commit(Event(type="revealed", character=c, data={"items": list(items), "minutes": 0}))
    carry(w, c, *items)


@pytest.mark.parametrize("line", ["use length of fire hose on burst cooling pipe", "patch the pipe with the fire hose",
                                  "wrap the fire hose round the split pipe"])
def test_a_fire_hose_is_a_patch_and_not_a_fire(tmp_path, line):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    carry(w, c, "sea_boots", "fire_hose")
    step = overrides.apply(w, c, line, [{"action": "use_on", "target": "cooling_pipe", "uses": "fire_hose", "aim": ""}])
    assert step == [{"action": "change", "target": "patch the burst cooling pipe", "uses": "fire_hose"}]


async def test_what_a_repair_takes_is_gone_and_nothing_else(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    carry(w, c, "sea_boots", "fire_hose")
    reveal(w, c, "davit_pin")
    await verbs.perform(w, c, [{"action": "change", "target": "patch the burst cooling pipe"}], JUDGE,
                        "patch the pipe with the fire hose")
    do(w, c, "fit a new steel pin in the broken coupling")
    assert {t.id for t in actions.observe(w, c).carried} == {"sea_boots"}


@pytest.mark.parametrize("effect", [{"kind": "consume", "thing": "length of fire hose"},
                                    {"kind": "move", "thing": "length of fire hose", "to": "gone"}])
async def test_a_judge_cannot_use_up_what_a_repair_needs(tmp_path, effect):
    from rpg import improv
    w, c = game(tmp_path)
    at(w, c, "engine_room")
    carry(w, c, "fire_hose")
    judge = MockLLM(default=json.dumps({"possible": True, "risky": False, "unseen": False, "why_not": "", "effects": [effect]}))
    out = await improv.perform(w, c, "wave the hose at the engine", {"action": "other"}, judge)
    assert "may yet need" in out.notices[0] and w.state.things["fire_hose"].at.startswith("character:")


async def test_the_valve_comes_out_of_the_tape_recorder(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "lunt_cabin")
    got = await verbs.perform(w, c, [{"action": "take", "target": "glass valve"}], JUDGE, "take the glass valve from the tape recorder")
    assert not got.notices and w.state.things["recorder_valve"].at.startswith("character:")
    assert w.state.things["recorder"].at == "lunt_cabin" and "valve" not in actions.known(
        w, next(t for t in actions.observe(w, c).items if t.id == "recorder"))
    with pytest.raises(actions.ActionError, match="without the"):
        onair.play(w, c, "tape recorder")
    carry(w, c, "recorder")
    assert actions.giver(w, c, "a radio valve") == "recorder_valve"
    w.commit(Event(type="dropped", character=c, data={"item": "recorder_valve", "place": "lunt_cabin"}))
    assert not actions.giver(w, c, "a radio valve")  # an emptied recorder is no use to the radio


async def test_the_valve_comes_out_of_a_recorder_in_hand(tmp_path):
    w, c = game(tmp_path)
    carry(w, c, "recorder")
    at(w, c, "radio_room")
    await verbs.perform(w, c, [{"action": "take", "target": "valve"}], JUDGE, "take the valve out of the recorder")
    assert "recorder_valve" in {t.id for t in actions.observe(w, c).carried}


def test_the_radio_keeps_the_valve_and_you_keep_the_recorder(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "masthead")
    do(w, c, "clip the aerial wire back on its hook")
    at(w, c, "radio_room")
    carry(w, c, "recorder")
    do(w, c, "put a valve in the radio and switch it on")
    assert "recorder" in {t.id for t in actions.observe(w, c).carried} and w.state.things["recorder_valve"].at == "gone"


def test_what_people_are_doing_is_told_from_outside(tmp_path):
    w, c = game(tmp_path)
    seen = {p.id: p.description for p in actions.observe(w, c).people}
    assert "pouring her husband's tea" in seen["vivian"] and "with his spoon in the air" in seen["nico"]
    for pid, p in w.module.people.items():
        for doing in (p.doing, *(b.doing for b in p.schedule)):
            assert not {"you", "your", "yourself"} & set(actions.seen_doing(w, pid, doing).split())


def test_the_captain_knows_when_his_pipe_is_back(tmp_path):
    w, c = game(tmp_path)
    knows = lambda who: " ".join(k.text for k in w.module.people[who].knows  # noqa: E731
                                 if not isinstance(k, str) and actions.holds(w, k.when))
    assert "pipe has gone missing" in knows("captain")
    carry(w, c, "pipe_smoke")
    needs.gift(w, c, "captain", "pipe_smoke", "returned", False)
    assert "pipe has gone missing" not in knows("captain") and "given back to him" in knows("pilar")


async def test_who_a_deed_is_done_to_has_no_second_line_about_it(tmp_path):
    w, c = game(tmp_path)
    clock(w, c, 1, 10)
    at(w, c, "bridge")
    told = deed(w, "captain", "told", "bridge")
    step = [{"action": "change", "target": told}]
    await verbs.perform(w, c, step, JUDGE, "tell him")
    assert "captain" in (await verbs.perform(w, c, step, JUDGE, "tell him")).had_say
    assert w.state.stakes["captain"][0] == "told"


@pytest.mark.parametrize("said,shown", [
    ('"Mr Aske, now." My voice is steady. "Before you go."', "Mr Aske, now. Before you go."),
    ('"I was on the wheel."', "I was on the wheel."),
    ('He called it "a debt" and laughed.', 'He called it "a debt" and laughed.'),
    ('"Stairs" is what you said.', '"Stairs" is what you said.'),
    ("Leave it be.", "Leave it be."),
])
def test_only_what_is_said_aloud_is_heard(said, shown):
    from rpg import npc
    assert npc.aloud_only(said) == shown


@pytest.mark.parametrize("reply,what,binds", [
    ("I will not read it. Ask Nico.", "Ask Nico about the stairs", False),
    ("I'll get on. Ask Nico about the stairs.", "Ask Nico Sand about the stairs", False),
    ("I'll tell Nico the pipe is split.", "the pipe is split", True),
])
async def test_sending_you_to_somebody_is_no_errand_of_theirs(tmp_path, reply, what, binds):
    from rpg import tasks
    w, c = game(tmp_path)
    clock(w, c, 1, 10)
    at(w, c, "engine_room")
    judge = MockLLM(default=json.dumps({"steps": [{"do": "say", "to": "Nico Sand", "what": what, "thing": "", "place": ""}]}))
    assert bool(await tasks._errand(w, c, "bello", reply, judge)) == binds


@pytest.mark.parametrize("written,answers", [("Dr Hesketh puts down his fork.", True),
                                             ('Dr Hesketh nods. "There were six bottles."', False)])
async def test_a_threat_that_works_gets_the_truth_said_aloud(tmp_path, monkeypatch, written, answers):
    from rpg import agency, npc, sway, tasks, telling, writer
    w, c = game(tmp_path)
    clock(w, c, 1, 10)
    at(w, c, w.state.things["hesketh"].at)

    async def value(x):
        return x

    def gives_way(world, cid, pid, tried):
        world.commit(Event(type="held", character=cid, data={"person": pid, "secret": "x", "matter": "", "to": "Mr Aske",
                                                             "outcome": "gave", "ask": "answer", "so": True, "got": ""}))
        return [], "You answer truthfully."
    monkeypatch.setattr(sway, "read", lambda *a, **k: value({"act": "threat"}))
    monkeypatch.setattr(sway, "sway", gives_way)
    monkeypatch.setattr(agency, "told_where", lambda *a, **k: value(""))
    monkeypatch.setattr(npc, "asked_about", lambda *a, **k: value("h_full"))
    monkeypatch.setattr(npc, "on_record", lambda *a, **k: value([]))
    monkeypatch.setattr(tasks, "promised", lambda *a, **k: value([]))
    monkeypatch.setattr(telling, "true_only", lambda world, cid, paragraph, *a: value(paragraph))
    model = MockLLM().script(written, "There were six bottles, and one is gone.")
    events = [e async for e in writer.scene(w, c, "Tell me the truth", [], [], "hesketh", model, JUDGE)]
    assert any("one is gone" in e.get("say", "") for e in events) == answers
    known = w.state.characters[c].clues
    assert "h_gone" in known and "h_full" not in known


def test_the_journal_files_clues_under_open_questions_and_leaves_out_small_talk(tmp_path):
    w, c = game(tmp_path)
    actions.claim(w, c, "lunt", "Miss Lunt says they have the tape recorder.")  # as an older save may hold
    assert not any("tape recorder" in n["text"] for lead in actions.leads(w, c) for n in lead["notes"])
    for k in ("h_full", "h_gone"):
        actions.learn(w, c, k)
    w.commit(Event(type="caught_out", character=c, data={"person": "hesketh", "lie": "h_full"}))
    q = actions.mystery(w, c)
    death = next(x for x in q["also"] if x["title"] == "How Captain Garrow died")
    assert not q["done"] and not death["done"] and [x["truth"] for x in death["clues"]] == ["true", "lie"]


async def test_breakfast_gives_away_only_the_trouble_that_is_said_aloud(tmp_path):
    from rpg.turn import play_turn
    w, c = game(tmp_path)
    jobs = lambda: [x["notes"][0]["id"] for x in actions.leads(w, c) if x["kind"] == "trouble"]
    seen, hints = [], {n.phases[0].seen for n in w.module.needs.values()}
    for _ in range(3):
        judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "wait"}]}))
        turn = [e.get("notice", "") async for e in play_turn(w, c, interpreter=judge, narrator=MockLLM(),
                                                              speaker=MockLLM(default="Aye."), text="wait")]
        # six people with something the matter, two a turn; the rest is seen when they are next met
        assert sum(x in hints for x in turn) == (2 if w.state.running else 0)
        seen += turn
    assert any("counting something off" in x for x in seen) and jobs() == ["engines"]


def test_miss_lunts_notebook_is_not_the_black_book(tmp_path):
    w, c = game(tmp_path)
    assert w.state.things["notebook"].at == "lunt"
    assert "CAPTAIN GARROW" in w.module.items["notebook"].writing and "Tull" not in w.module.items["notebook"].writing
    for words in ("notebook", "Miss Lunt's notebook", "lunt's notebook"):
        text, _ = actions.look_at(w, c, actions.examine(w, c, words))
        assert "Miss Lunt has it" in text and "It reads" not in text
    assert actions.examine(w, c, "Miss Lunt").id == "lunt"
    assert "not letting go" in actions.refusal(w, c, actions.NotHere("", "notebook from miss lunt"))
    assert "not letting go" in actions.refusal(w, c, actions.NotHere("", "Miss Lunt's notebook"))
    at(w, c, "deck")
    with pytest.raises(actions.NotHere):
        actions.examine(w, c, "notebook")
