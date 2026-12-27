"""Faults a human playtester met in The Marguerite."""

import pytest

from orchestrator.config import ModelSpec
from orchestrator.events import EventLog
from orchestrator.llm import MockLLM
from orchestrator.meter import Metered
from rpg import actions, favours, overrides, turn
from rpg.module import load_module
from rpg.save import World
from rpg.verbs import told_in_words

DEED = "show Mr Aske that Teague killed Captain Garrow"


@pytest.fixture
def world(tmp_path):
    w = World.create(tmp_path / "m.world", load_module("packs/marguerite"))
    cid = actions.join(w, "Joe", [])
    w.state.characters[cid].place = w.state.things["aske"].at = "saloon"
    return w, cid


async def test_an_accusation_is_heard_wherever_he_is(world):
    w, cid = world
    talk = [{"action": "talk", "target": "Mr Aske"}]
    judge = MockLLM(default='{"number": 1}')
    assert await told_in_words(w, cid, "Teague killed him", talk, judge) == talk  # nothing to back it with
    w.state.characters[cid].clues.append("bottle_match")
    assert DEED in actions.deeds_here(w, cid)
    assert await told_in_words(w, cid, "Teague killed him", talk, judge) == [{"action": "change", "target": DEED}]
    with pytest.raises(actions.ActionError, match="Go ahead"):
        actions.change(w, cid, DEED)


def test_words_for_the_writer_are_not_printed():
    facts = [f"You manage it.{actions.ASIDE}Do not say that it fails.", f"{actions.ASIDE}This did NOT happen."]
    assert actions.printed(facts) == "You manage it."
    assert "Do not say" in actions.briefed(facts)


def test_eating_is_not_breaking():
    step = [{"action": "break", "target": "eggs"}]
    assert overrides._eaten_not_broken("eat eggs", step)[0]["action"] == "use_up"
    assert overrides._eaten_not_broken("smash the eggs", step) == step


@pytest.mark.parametrize("line,asked", [
    ("Tell Pilar who is stealing the food", True), ("tell Mr Aske who did it", True),
    ("Tell Pilar that Zofia is stealing the food", False), ("tell Pilar who I am", False),
    ("tell Mr Aske who I saw", False), ("tell Pilar who took it: Zofia", False), ("ask Pilar who is stealing", False)])
def test_a_line_that_names_nobody(world, line, asked):
    assert bool(overrides.names_nobody(*world, line)) == asked


def _at(world, place):
    w, cid = world
    w.state.characters[cid].place = place
    return w, cid


@pytest.mark.parametrize("line", ["Talk to bello", "speak with Mr Bello about the pump"])
def test_talking_to_somebody_who_has_gone(world, line):
    w, cid = world
    w.state.things["bello"].at = "engine_room"
    assert turn._absent(w, cid, line)


def test_a_word_that_only_describes_is_not_the_thing(world):
    w, cid = _at(world, "engine_room")
    things = actions.observe(w, cid).items
    for word in ("sea", "water"):
        with pytest.raises(actions.ActionError):
            actions.match(word, things, "thing", strict=True)
    assert actions.match("strainer", things, "thing", strict=True).name == "sea strainer"


def test_the_longer_name_wins(world):
    w, cid = _at(world, "bridge")
    assert actions.match("the log for 1953", actions.observe(w, cid).items, "thing").id == "old_logs"


def test_what_has_not_been_come_across_is_not_named(world):
    w, cid = world
    said = actions.refusal(w, cid, actions.NotHere("There's no thing like 'water bottle' here.", "water bottle"))
    assert "tunnel" not in said


def test_a_thing_given_away_is_in_their_hands(world):
    w, cid = _at(world, "engine_room")
    w.state.things["bello"].at = "engine_room"
    w.state.things["davit_pin"].at = "bello"
    w.state.handled.append("davit_pin")
    said = actions.refusal(w, cid, actions.NotHere("The steel pin isn't here.", "steel pin"))
    assert "has it" in said


def test_mending_with_a_pin_is_the_step_that_takes_one(world):
    w, cid = _at(world, "engine_room")
    steps = overrides.apply(w, cid, "use pin to fix coupling", [{"action": "other", "target": "fix"}])
    assert steps == [{"action": "change", "target": "fit a new steel pin in the broken coupling"}]


def test_a_named_thing_that_is_not_here_is_not_another(world):
    w, cid = _at(world, "lunt_cabin")
    steps = overrides.apply(w, cid, "take the glass radio valve", [{"action": "take", "target": "tape recorder valve"}])
    assert steps[0]["target"] == "radio valve"


@pytest.mark.parametrize("line,own", [
    ("Hold the lamp for Bello.", True), ("Get the crowbar and help Bello", True), ("Ask if I should go get the pin", True),
    ("help me with the pump", False), ("hold the lamp for me", False), ("fix the pump", False)])
def test_working_alongside_asks_nothing(line, own):
    assert overrides.offers_help(line) == own


def test_an_unknown_place_is_not_out_of_reach(world):
    w, cid = world
    assert favours.can(w, cid, "vivian", "go", "make a sandwich")[1] == "do not know what place is meant"


def test_what_was_lent_for_a_job_comes_back(world):
    w, cid = world
    for item in ("davit_pin", "mouth_organ"):
        w.commit(actions.Event(type="took", character=cid, data={"item": item}))
    w.commit(actions.Event(type="gave", character=cid, data={"item": "davit_pin", "person": "bello"}))
    w.commit(actions.Event(type="gave", character=cid, data={"item": "mouth_organ", "person": "aske"}))
    assert actions.lent(w, cid, "bello", "davit_pin")
    assert not actions.lent(w, cid, "aske", "mouth_organ")  # no tool: a thing given is theirs


async def test_what_a_model_was_told_and_said_is_logged():
    log = EventLog()
    model = Metered(MockLLM().script('{"actions": []}'), ModelSpec(name="m", provider="mock", model="mock"), log, "interpreter", "t")
    await model.complete("a prompt", schema={"type": "object"})
    row = log.recent()[-1]
    assert row["output"] == '{"actions": []}' and row["prompt"] == "a prompt"
