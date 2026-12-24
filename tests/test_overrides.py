"""Each override has lines it changes and lines it leaves alone."""

from pathlib import Path

import pytest

from rpg import actions, overrides
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def world(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(Path(__file__).resolve().parents[1] / "packs" / "tally_office"))
    actions.join(w, "Ada")
    return w


def after(world, line, **step):
    return [s["action"] for s in overrides.apply(world, "pc1", line, [step])]


@pytest.mark.parametrize("line,action,becomes", [
    ("watch it", "put_out", "nothing"), ("shake the tinder box", "light", "nothing"),
    ("stamp out the fire", "put_out", "put_out"), ("set it alight", "burn", "burn")])
def test_fire_needs_asking_for(world, line, action, becomes):
    assert after(world, line, action=action, target="woodpile") == [becomes]


@pytest.mark.parametrize("line,tool,used", [
    ("lever the bar with the iron", "fire iron", "fire iron"), ("open the window", "fire iron", "")])
def test_only_a_named_tool_is_used(line, tool, used):
    assert overrides.named_tool(tool, line) == used


@pytest.mark.parametrize("line,becomes", [("Wenna, open the door", ["talk"]), ("hey wenna: open up", ["talk"]),
                                          ("open the door", ["open"]), ("come on wenna, lets get out of here", ["open"]),
                                          ("wenna has said so, open the door", ["open"])])
def test_calling_a_name_is_speech(world, line, becomes):
    assert after(world, line, action="open", target="plank door") == becomes


@pytest.mark.parametrize("line,spoken", [('"The clerk took it!"', True), ('the clerk took it', False),
                                         ('read the "open" sign', False)])
def test_a_line_wholly_in_speech_marks_is_said_aloud(world, line, spoken):
    someone = actions.observe(world, "pc1").people
    steps = overrides.apply(world, "pc1", line, [])
    assert bool(steps) is (spoken and bool(someone))


def test_the_name_a_line_opens_with_is_who_it_is_said_to(world):
    name = actions.observe(world, "pc1").people[0].name
    steps = overrides.apply(world, "pc1", f"{name}, go and confront the clerk", [{"action": "talk", "target": "the clerk"}])
    assert steps == [{"action": "talk", "target": name}]
