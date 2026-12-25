"""Looks, what someone is busy with, and why they are where they are are three different things."""
import inspect

import pytest

from rpg import actions, npc, world as world_module
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "w.world", load_module("packs/night_shift"))
    c = actions.join(w, "Sam", [])
    w.state.running = None
    return w, c


def test_the_opening_activity_is_not_part_of_how_somebody_looks(town):
    w, c = town
    assert "cable" not in w.state.things["sunil"].description
    assert actions.why_here(w, "pell") == "Right now you are sitting with a glass in your hand."


def test_a_scene_that_fetched_somebody_is_why_they_are_there(town):
    w, c = town
    assert actions.why_here(w, "sunil") == "You came here because of this: Finding Rex. You have not left yet."


def test_it_stops_after_a_while_and_their_own_place_is_reason_enough(town):
    w, c = town
    w.state.minute += actions.OPENING
    assert actions.why_here(w, "pell") == "You are at home in your flat."
    assert "cable" not in npc.persona(w, c, "sunil")


def test_whoever_is_moved_is_told_why(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    w.commit(actions.Event(type="favour", character=c, data={"who": "sunil", "act": "come", "until": w.state.minute + 60}))
    assert actions.why_here(w, "sunil") == "You are here with Sam, who asked you to come."
    assert "who asked you to come" in npc.persona(w, c, "sunil")
    w.state.minute += 90  # done, and still standing there
    assert "You came here with Sam" in actions.why_here(w, "sunil")


def test_nothing_can_move_somebody_without_saying_why():
    assert inspect.signature(world_module._send).parameters["why"].default is inspect.Parameter.empty
