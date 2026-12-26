import asyncio
import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, catching
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/switchboard"))
    return w, actions.join(w, "Joe", [])


def put(w, c, disputes="stayed_in", points=(), said="that's not true"):
    reply = json.dumps({"disputes": disputes, "points": list(points)})
    judge = MockLLM().script(reply, reply)  # asked twice when nothing they give proves it
    return asyncio.run(catching.put(w, c, "lusk", said, judge))


def test_nothing_is_asked_of_a_model_until_a_lie_has_been_told(town):
    w, c = town
    assert put(w, c) is None and "went_out" not in actions.clues_on_offer(w, c, "lusk")


def test_the_right_thing_put_to_them_cannot_be_shrugged_off(town, tmp_path):
    w, c = town
    actions.learn(w, c, "stayed_in")
    actions.learn(w, c, "seen")
    assert "went_out" not in actions.clues_on_offer(w, c, "lusk")  # not to be had by asking
    notices, show = put(w, c, points=["seen"])
    assert notices[0] == "You have caught Mr. Lusk out." and "went out" in notices[1] and "Give up" in show
    stands = " ".join(actions.stands(w, "lusk"))
    assert "no longer claim" in stands and "do not deny it or forget it: You have not set foot" not in stands
    assert put(w, c, points=["seen"]) is None  # it is over
    assert World.load(tmp_path / "s.world").state.characters[c].caught == ["stayed_in"]


def test_with_nothing_or_without_having_it_they_brush_it_off(town):
    w, c = town
    actions.learn(w, c, "stayed_in")
    notices, _ = put(w, c, points=["seen"])  # named, but never found out
    assert notices == ["Mr. Lusk brushes it off."] and w.state.regard_of("lusk", c) < 0
    assert "enough" in put(w, c)[0][0] and w.state.regard_of("lusk", c) == -1  # no worse for repeating
    actions.learn(w, c, "seen")
    assert "caught" in put(w, c, points=["seen"])[0][0]  # proof is heard at once


def test_something_new_is_heard_after_a_brush_off(town):
    w, c = town
    actions.learn(w, c, "stayed_in")
    assert "brushes" in put(w, c)[0][0]
    assert put(w, c, points=["seen"]) is not None  # not found out yet, so there is nothing new in it
    w.state.things["card"].at = f"character:{c}"
    assert put(w, c, points=["card"]) is None  # new to them: it gets an ordinary answer


def test_talk_that_challenges_nothing_is_left_alone(town):
    w, c = town
    actions.learn(w, c, "stayed_in")
    assert put(w, c, disputes="", said="nice television") is None


def test_a_challenge_seen_only_in_what_they_hold_is_not_one(town):
    w, c = town
    actions.learn(w, c, "stayed_in")
    judge = MockLLM().script(json.dumps({"disputes": "stayed_in", "points": []}), json.dumps({"disputes": "", "points": []}))
    assert asyncio.run(catching.put(w, c, "lusk", "you left a message", judge)) is None
    assert w.state.regard_of("lusk", c) == 0
