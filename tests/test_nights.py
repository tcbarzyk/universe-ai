"""SPOILERS for Station Ten. Which night it kills on, whom, and what comes after (D-095)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_ambush import dead, night, typed  # noqa: E402
from test_station_ten import FIVE, later, start  # noqa: E402

from rpg import actions, suspicion, sway, wants  # noqa: E402
from rpg.actions import Event  # noqa: E402


def nobody_suspects(w):
    w.state.suspects.clear()


@pytest.mark.parametrize("extra", FIVE)
def test_with_nobody_close_it_waits_for_the_second_night(tmp_path, extra):
    w, c = start(tmp_path, extra)
    nobody_suspects(w)
    night(w, c, 8, close=False)
    assert dead(w) == "nobody" and actions.stake_state(w, "night") == "one" and actions.stake_state(w, "framed") != "nobody_yet"
    suspicion.take_up(w, "rosalind", "said:late", extra, 9, "Sure of it.")
    for hour in range(9, 24):  # it does not make up for it in the middle of the day
        later(w, c, 2, hour, 0)
        sway.moves_due(w)
    assert dead(w) == "nobody"
    night(w, c, 5, day=3)
    victim = dead(w)
    assert victim in FIVE and victim not in (extra, actions.stake_state(w, "framed")) and actions.stake_state(w, "struck") == "second"
    assert 2880 < w.state.stakes["killed"][1] < 2880 + 300
    while w.state.minute < 2880 + 8 * 60:
        w.commit(Event(type="waited", character=c, data={"minutes": 15}))
        sway.moves_due(w)
    assert actions.stake_state(w, "found") == victim
    talk = " ".join(actions.common_talk(w))
    assert "on Wednesday night" in talk and "murdered in the yard on Tuesday night" not in talk


@pytest.mark.parametrize("extra", FIVE)
def test_accused_to_its_face_it_does_not_wait(tmp_path, extra):
    w, c = start(tmp_path, extra)
    nobody_suspects(w)
    assert not suspicion.pressed(w, extra)
    w.commit(Event(type="believed", data={"person": extra, "text": "You were never here.", "held": "do not believe", "about": extra, "from": "Jo",
                                          "backing": 0, "matter": "", "harms": True}))
    assert suspicion.pressed(w, extra)
    night(w, c, 8, close=False)
    assert dead(w) != "nobody" and actions.stake_state(w, "struck") == "first"


def test_it_goes_for_whoever_is_closest_or_now_and_then_the_next(tmp_path):
    w, c = start(tmp_path, "emil")
    nobody_suspects(w)
    suspicion.take_up(w, "bea", "said:a", "emil", 6, "It is Emil.")
    suspicion.take_up(w, "cormac", "said:b", "emil", 3, "It might be Emil.")
    suspicion.take_up(w, "haruto", "said:c", "emil", 1, "I wonder about Emil.")
    drawn = []
    for n in range(60):
        w.state.seed = f"h{n}"
        drawn.append(wants.lot(w, "kill_emil"))
    assert set(drawn) == {"bea", "cormac"} and drawn.count("bea") > drawn.count("cormac") > 5


def test_locked_in_on_the_second_night_it_kills_nobody_then_or_later(tmp_path):
    w, c = start(tmp_path, "emil")
    nobody_suspects(w)
    night(w, c, 8, close=False)
    later(w, c, 2, 21, 0)
    w.commit(Event(type="locked_up", data={"who": "emil", "at": "storeroom", "until": 2880 + 7 * 60}))
    night(w, c, 14, day=3)
    assert dead(w) == "nobody"


def test_the_others_say_whom_the_dead_one_suspected(tmp_path):
    w, c = start(tmp_path, "emil")
    nobody_suspects(w)
    suspicion.take_up(w, "bea", "said:a", "emil", 6, "It is Emil.")
    suspicion.take_up(w, "bea", "said:b", "winifred", 3, "It might be Winifred.")
    w.commit(Event(type="changed", character=c, data={"stake": "killed", "to": "bea", "news": "", "gone": ["bea"], "shut_in": {}}))
    later(w, c, 2, 3, 0)
    suspicion.come_up(w)
    assert not any(h["key"].startswith("onto:") for held in w.state.suspects.values() for h in held)  # nobody knows yet
    later(w, c, 2, 9, 0)
    suspicion.come_up(w)
    said = {h["say"] for h in w.state.suspects["rosalind"]}
    assert {"Bea thought it was Emil. Bea said so, and now Bea is dead.", "Bea thought it was Winifred. Bea said so, and now Bea is dead."} <= said
    assert not any(h["key"] == "onto:bea:emil" for h in w.state.suspects.get("emil", []))


@pytest.mark.parametrize("extra, victim", [("emil", "bea"), ("winifred", "cormac"), ("bea", "emil")])
@pytest.mark.parametrize("rung", [True, False])
async def test_the_second_night_has_its_own_morning(tmp_path, extra, victim, rung):
    w, c = start(tmp_path, extra)
    later(w, c, 3, 2, 0)
    w.state.running = None
    for stake, to in (("night", "one"), ("struck", "second"), ("killed", victim), ("murder", "done")):
        w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": "", "gone": [victim] if stake == "killed" else [], "shut_in": {}}))
    w.state.things["body"].at = "yard"
    w.state.characters[c].place = "mess"
    if rung:
        w.commit(Event(type="changed", character=c, data={"stake": "alarm", "to": "rung", "news": "", "gone": [], "shut_in": {}}))
        out = await typed(w, c, direct={"action": "wait", "minutes": 1})
        assert w.state.running and w.state.running["id"] == "woken", out
        w.state.running = None
        w.state.over.append("woken@3")
    else:
        w.commit(Event(type="changed", character=c, data={"stake": "found", "to": victim, "news": "", "gone": [], "shut_in": {}}))
    later(w, c, 3, 7, 35)
    out = "".join([await typed(w, c, direct={"action": "wait", "minutes": 1}) for _ in range(5)])
    assert "So why last night? And why them?" in out, out[-600:]
    assert "Wednesday" not in out.replace("The board says WEDNESDAY", "").replace("It is now Wednesday", "")


def test_everybody_is_woken_only_once(tmp_path):
    w, c = start(tmp_path, "emil")
    w.state.stakes["alarm"], w.state.stakes["killed"], w.state.running = ["rung", 1500], ["bea", 1490], None
    w.state.over.append("woken@2")
    later(w, c, 3, 1, 0)
    w.state.running = None
    assert actions.due(w) is None or actions.due(w)[0] != "woken"


def test_the_masks_can_still_be_used_after_a_killing_on_the_second_night(tmp_path):
    w, c = start(tmp_path, "emil")
    nobody_suspects(w)
    night(w, c, 8, close=False)
    night(w, c, 8, day=3)
    w.state.characters[c].place = "garage"
    later(w, c, 3, 12, 0)
    sway.moves_due(w)
    assert dead(w) != "nobody" and actions.stake_state(w, "masks") == "no"
    later(w, c, 3, 17, 0)
    for _ in range(14):
        w.commit(Event(type="waited", character=c, data={"minutes": 15}))
        sway.moves_due(w)
    assert actions.stake_state(w, "masks") == "cut"
