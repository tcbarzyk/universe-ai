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


def test_telling_somebody_what_a_deed_is_to_tell_them_does_it(world):
    name = actions.observe(world, "pc1").people[0].name
    line = f"say to {name}: the roof is coming down"
    told, other = f"tell {name} that the roof is falling", "tell the miller that the roof is falling"
    assert after(world, line, action="change", target=told) == ["change"]
    assert after(world, line, action="change", target=other) == ["talk"]


@pytest.mark.parametrize("line,goes", [
    ("{}, I'll go to the yard now and keep to the wall", True), ("{}, fair enough. I'm off to the yard", True),
    ("{}, I'll take a look in the yard. I'll touch nothing", True),
    ("{}, I'll go to the yard after supper", False), ("{}, I'll go if you tell me why", False),
    ("{}, shall I go to the yard?", False), ("{}, go to the yard", False), ("{}, I'll see you in the yard", False)])
def test_telling_somebody_you_are_off_is_going(world, line, goes):
    name = actions.observe(world, "pc1").people[0].name
    steps = overrides.apply(world, "pc1", line.format(name), [{"action": "move", "target": "yard"}])
    assert [s["action"] for s in steps] == (["move"] if goes else ["talk"])


def test_the_name_a_line_opens_with_is_who_it_is_said_to(world):
    name = actions.observe(world, "pc1").people[0].name
    steps = overrides.apply(world, "pc1", f"{name}, go and confront the clerk", [{"action": "talk", "target": "the clerk"}])
    assert steps == [{"action": "talk", "target": name}]


@pytest.mark.parametrize("line,offer", [
    ("Fine Bello, I'll help with the engines", True), ("ok I will help you mend the gate", True),
    ("let me give you a hand with that pump", True), ("I can help", True),
    ("help me with the gate", False), ("I'll help you if you open the door", False),
    ("will you help me?", False), ("I'll help, but you go and open the gate", False),
    ("go and mend the gate", False)])
def test_offering_help_is_not_asking_for_it(line, offer):
    assert overrides.offers_help(line) is offer


@pytest.mark.parametrize("said,means", [
    ("Stop following me", "leave"), ("Okay please stop following me", "leave"), ("can you stop following me?", "leave"),
    ("stop endlessly following me", "leave"), ("you don't have to come with me", "leave"), ("go away", "leave"),
    ("leave me alone please", "leave"), ("you can go now", "leave"), ("I want to be alone", "leave"),
    ("wait here", "stay"), ("stay there until I'm back", "stay"),
    ("don't stop following me", ""), ("why are you following me", ""), ("follow me", ""), ("come with me", ""),
    ("go back to the shop and get the rope", ""), ("don't leave me alone", ""), ("did he leave me anything", "")])
def test_telling_company_to_go_is_not_asking_it_to_come(said, means):
    assert overrides.dismisses(said) == means


def test_showing_a_thing_is_not_asking_them_along():
    come = {"act": "come", "target": ""}
    assert overrides.giving_not_asking("show wren the ring", come)["act"] == "none"
    assert overrides.giving_not_asking("come with me", come)["act"] == "come"


@pytest.mark.parametrize("line,becomes", [("say: I opened the coat. It was Ned Pike", "talk"), ("I opened the coat. It was Ned Pike", "examine")])
def test_what_was_typed_as_speech_is_not_a_look_at_what_it_names(world, line, becomes):
    assert after(world, line, action="examine", target="Ned Pike") == [becomes]
