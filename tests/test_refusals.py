"""SPOILERS for Station Ten. What the player's game of 2026-12-29 tripped over: being turned down, and turning up a minute late."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_ambush import dead, night, typed  # noqa: E402
from test_blind_faults import together  # noqa: E402
from test_station_ten import later, start  # noqa: E402

from orchestrator.llm import MockLLM  # noqa: E402
from rpg import actions, confront, favours, overrides, sway, turn  # noqa: E402
from rpg.world import Event  # noqa: E402

COME = {"act": "come", "said": "Come with me."}


def test_the_more_are_going_the_harder_it_is_to_stay_behind(tmp_path):
    w, c = together(tmp_path, "kitchen", "winifred", "rosalind", "haruto")
    assert sway.going(w, c, "winifred") == 0
    favours.do(w, c, "haruto", {"act": "come"})
    assert sway.going(w, c, "winifred") == 1
    favours.do(w, c, "rosalind", {"act": "come"})  # she runs the place
    assert sway.going(w, c, "winifred") == 3
    assert "who is going already +3" in " ".join(sway.sway(w, c, "winifred", {**COME, "reason": "some"})[0])


def test_asked_again_with_nothing_new_the_player_is_told_so(tmp_path):
    w, c = together(tmp_path, "kitchen", "winifred")
    w.state.regard[f"winifred|{c}"] = -3
    ask = {**COME, "reason": "some", "suits": "hurts"}
    first = " ".join(sway.sway(w, c, "winifred", ask)[0])
    assert "will not" in first and "before" not in first
    assert "has turned this down before" in " ".join(sway.sway(w, c, "winifred", ask)[0])


async def test_a_minute_late_to_breakfast_still_hears_who_is_dead(tmp_path):
    w, c = start(tmp_path, "winifred")
    night(w, c)
    who = dead(w)
    assert who in w.module.people and w.state.stakes["found"][0] == "nobody"
    later(w, c, 2, 7, 31)
    assert w.state.stakes["found"][0] == who  # so nobody says that they are alive
    assert w.state.running and w.state.running.get("away")
    w.state.characters[c].place = "bunkroom"
    out = await typed(w, c, direct={"action": "move", "target": "mess"})
    assert "out by the kitchen door" in out


def test_what_somebody_said_themselves_is_not_put_to_them_as_evidence(tmp_path):
    w, c = together(tmp_path, "mess", "haruto")
    assert not confront.bears(w, "haruto", "compass_where")
    assert confront.bears(w, "winifred", "sack_winifred")


@pytest.mark.parametrize("line", ["look at the lights", "look at light", "look at the sky", "look at coloured lights"])
async def test_the_lights_are_gone_once_the_storm_is_over(tmp_path, line):
    w, c = together(tmp_path, "yard")
    assert "Curtains of green" in await typed(w, c, text=line)
    w.state.stakes["sky"][0] = "quiet"
    assert "no coloured lights" in await typed(w, c, text=line)


@pytest.mark.parametrize("what", ["yard lamp", "yard lamp post", "rope line", "red", "snow", "the", "in the"])
def test_other_things_in_the_yard_are_not_the_sky(tmp_path, what):
    w, c = together(tmp_path, "yard")
    assert not actions.looks_up(w, c, what)


def test_the_flag_is_not_the_place_with_the_flags(tmp_path):
    w, c = together(tmp_path, "flags")
    assert actions.examine(w, c, "marker flag").id in w.module.items
    assert actions.examine(w, c, "marker flags").id == "flags"


def test_a_threat_the_leader_heard_is_told_as_it_was(tmp_path):
    w, c = together(tmp_path, "kitchen", "winifred", "rosalind")
    sway._report(w, c, "winifred", "Come on, or you will answer to this crowbar!")
    assert "in front of both of us" in w.state.intents[-1]["text"] and "crowbar" in w.state.intents[-1]["text"]


async def test_a_verb_that_is_not_ours_is_still_tried(tmp_path):
    w, c = together(tmp_path, "yard", "bea")
    llm = MockLLM(default='{"actions":[{"action":"pull","target":"rope line"}]}')
    steps = await turn.interpret(llm, actions.observe(w, c), "pull on the rope", "")
    assert steps == [{"action": "attempt", "target": "rope line"}]


def test_nobody_is_in_two_places_at_once(tmp_path):
    w, c = together(tmp_path, "kitchen", "winifred")
    w.state.minute = w.module.start_minute + 2510
    w.state.stakes["lamps"][0] = "whole"
    move = w.module.moves["smash_winifred"]
    w.state.characters[c].talking_to, w.state.characters[c].spoke_at = "winifred", w.state.minute
    assert sway.with_player(w, move)
    w.commit(Event(type="resolves", character=c, data={"move": "smash_winifred", "due": w.state.minute, "now": True}))
    list(sway.moves_due(w))
    assert w.state.stakes["lamps"][0] == "whole" and w.state.pending["smash_winifred"] > w.state.minute + 10
    w.state.minute += 40
    assert not sway.with_player(w, move)
    list(sway.moves_due(w))
    assert w.state.stakes["lamps"][0] == "smashed"


# ---------------------------------------------------------------- how the same game ended
def names_night(tmp_path, *, there=True):
    w, c = start(tmp_path, "winifred")
    later(w, c, 1, 9)
    w.state.stakes["aerial"][0] = "up"
    w.state.running = None
    w.commit(Event(type="waited", character=c, data={"minutes": 3 * 1440 - 180 - w.state.minute}))  # Thursday, nine at night
    w.state.running = None
    w.state.over = [*w.state.over, "supper_three@3"]
    w.state.stakes["aerial"][0] = "up"
    w.state.characters[c].place = "radio_room" if there else "garage"
    return w, c


async def says(w, c, line):
    llm = MockLLM(default='{"actions":[{"action":"talk","target":"Rosalind Achterberg"}], "manner": "She waits.", "say": "Well?"}')
    out = [e async for e in turn.play_turn(w, c, text=line, interpreter=llm, narrator=llm, speaker=llm)]
    return "".join(e.get("t", "") + e.get("notice", "") for e in out)


@pytest.mark.parametrize("line", ["say to Rosalind Achterberg: no, I'm not accusing anybody", "say to Rosalind Achterberg: I don't want to decide this", ""])
async def test_the_names_are_acted_on_even_if_the_player_will_not_say_it(tmp_path, line):
    w, c = names_night(tmp_path)
    out = ""
    for _ in range(5):
        out += await says(w, c, line) if line and out else await typed(w, c, direct={"action": "wait", "minutes": 1})
        if w.state.stakes["named"][0] != "nobody":
            break
    assert out.index("say yes") < out.index("'Then I will,' says Rosalind") < out.index("it is said again in front of all of them")
    assert w.state.stakes["named"][0] == "winifred"


async def test_saying_yes_to_the_names_is_enough(tmp_path):
    w, c = names_night(tmp_path)
    out = ""
    while "say yes" not in out:
        out += await typed(w, c, direct={"action": "wait", "minutes": 1})
    out = await typed(w, c, text="it's Winifred")
    assert w.state.stakes["named"][0] == "winifred" and "Then I will" not in out


async def test_with_the_player_elsewhere_the_names_are_acted_on_too(tmp_path):
    w, c = names_night(tmp_path, there=False)
    out = "".join([await typed(w, c, direct={"action": "wait", "minutes": 10}) for _ in range(6)])
    assert w.state.stakes["named"][0] == "winifred" and "Winifred" in out


def test_everybody_who_heard_the_names_goes_by_them(tmp_path):
    from rpg import suspicion
    w, c = names_night(tmp_path)
    suspicion.shown(w, c, ["base_winifred"], ["rosalind"])
    assert suspicion.top(w, "rosalind")[0] == "winifred"
    assert all("base_" in st.shows[0] for h, x in w.module.happenings.items() if h.startswith("names_") for st in x.stages[:1])


@pytest.mark.parametrize("line, action, target, does", [
    ("help cormac", "talk", "Cormac Daly", True), ("climb with cable", "climb", "mast ladder", True),
    ("say to Cormac Daly: I'll help you", "talk", "Cormac Daly", True), ("climb the ladder", "climb", "mast ladder", False),
    ("help me", "talk", "Cormac Daly", False), ("say to Cormac Daly: who do you suspect?", "talk", "Cormac Daly", False),
    ("help Bea", "talk", "Bea Novak", False)])
def test_helping_somebody_at_a_job_for_two_is_doing_it(tmp_path, line, action, target, does):
    w, c = together(tmp_path, "mast", "cormac")
    steps = overrides.apply(w, c, line, [{"action": action, "target": target}])
    assert (steps[0]["action"] == "change" and "haul the aerial cable" in steps[0]["target"]) == does
    w.state.things["cormac"].at = "garage"
    assert overrides._lends_a_hand(w, c, line, [{"action": action, "target": target}])[0]["action"] == action


async def test_the_sun_is_not_made_up(tmp_path):
    w, c = together(tmp_path, "yard")
    assert "does not come up until Friday" in await typed(w, c, text="look at sun")


def test_half_a_case_says_how_much_is_missing(tmp_path):
    from rpg import accuse
    w, c = together(tmp_path, "mess", "rosalind")
    w.state.characters[c].clues += ["base_six", "pulse_winifred"]
    assert "one more thing" in " ".join(accuse.judge(w, c, "rosalind", "winifred", "extra", ["base_six", "pulse_winifred"])["notices"])


async def test_saying_you_will_not_accuse_is_not_taken_for_accusing(tmp_path):
    w, c = together(tmp_path, "mess", "rosalind")
    assert "use Accuse" not in await says(w, c, "say to Rosalind Achterberg: I'm not going to accuse anybody")
    assert "use Accuse" in await says(w, c, "say to Rosalind Achterberg: I accuse Winifred")
