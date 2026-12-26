"""Asking to see your own things opens them: no model, no time, nothing invented."""

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, overrides
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn


@pytest.mark.parametrize("line,page", [
    ("inventory", "bag"), ("i", "bag"), ("Check inventory.", "bag"), ("look in my bag", "bag"),
    ("what am I carrying?", "bag"), ("check my journal", "journal"), ("journal", "journal"), ("map", "map"),
    ("look at the map", ""), ("show me my stats", "you")])
def test_what_is_asked_for(line, page):
    assert overrides.opens(line) == page


@pytest.mark.parametrize("line", ["i take the spade", "read the letter in my bag", "say to Nell: check my bag",
                                  "open the bag of nails", "look at the clues on the wall", "search"])
def test_lines_left_to_the_reader(line):
    assert overrides.opens(line) == ""


async def test_no_time_and_no_model(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/sallow"))
    cid = actions.join(w, "Joe", [])
    model, before, events = MockLLM(default="{}"), w.state.minute, len(w.history())
    out = [e async for e in play_turn(w, cid, text="check inventory", interpreter=model, narrator=model, speaker=model)]
    assert out[0] == {"open": "bag"} and out[1]["notice"].startswith("You are carrying")
    assert w.state.minute == before and len(w.history()) == events and not model.calls
