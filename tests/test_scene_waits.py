"""SPOILERS for Station Ten. A scene waits for the player, and nobody is told or shown what was not so (D-081)."""

import sys
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, confront, suspicion, turn
from rpg.world import Event

sys.path.insert(0, str(Path(__file__).parent))
from test_station_ten import bring, knows, later, start, together, tried  # noqa: E402


async def say(w, c, text, answer='{"actions": []}'):
    model = MockLLM(default=answer)
    return [e async for e in turn.play_turn(w, c, text=text, interpreter=model, narrator=model, speaker=model)]


def at_the_vote(tmp_path):
    w, c = start(tmp_path, "emil")
    later(w, c, 1, 18, 58)
    w.state.characters[c].place = "mess"
    for _ in range(6):
        if suspicion.asking(w, c):
            return w, c
        actions.wait(w, c, 2)
        actions.unfold(w, c)
    raise AssertionError("nobody asked for a name")


async def test_the_names_are_not_counted_while_the_player_is_still_asking(tmp_path):
    w, c = at_the_vote(tmp_path)
    talk = '{"actions": [{"action": "talk", "target": "Bea"}]}'
    for _ in range(5):
        await say(w, c, "Bea, where were you on Monday night?", talk)
        assert suspicion.asking(w, c) and not w.state.counted
    await say(w, c, "vote for Bea")
    assert w.state.counted and w.state.votes[c]["for"] == "bea"


async def test_waiting_or_running_out_of_time_lets_the_count_go_on(tmp_path):
    w, c = at_the_vote(tmp_path)
    await say(w, c, "wait", '{"actions": [{"action": "wait", "minutes": 5}]}')
    assert w.state.counted


async def test_a_try_that_showed_nothing_is_not_told_as_working(tmp_path):
    w, c = start(tmp_path, "emil")
    w.commit(Event(type="took", character=c, data={"item": "compass"}))
    from rpg.world import _send
    _send(w.state, "bea", "mess", 5000, "for the test")
    bring(w, c, "mess", "bea")
    await tried(w, c, "use compass on Bea", {"action": "use_on", "target": "Bea Novak", "uses": "compass"})
    heard = " ".join(m.text for m in w.state.held("bea", "memory"))
    assert "It worked" not in heard and "iron" in heard


def test_nobody_puts_a_clue_about_something_else_to_somebody(tmp_path):
    w, c = together(tmp_path, "emil")
    knows(w, c, "heard_cormac")
    w.commit(Event(type="armed", data={"person": "haruto", "evidence": ["heard_cormac"]}))
    assert confront.relay(w, "haruto", "emil") is None  # they go on their own account, or not at all
    assert confront.bears(w, "cormac", "heard_cormac")


def test_a_written_answer_is_given_once(tmp_path):
    w, c = together(tmp_path, "emil")
    a = next(x for x in w.module.answers if x.who == "emil" and not x.tells and actions.holds(w, x.when) and any(k in w.module.clues for k in x.to))
    key = next(k for k in a.to if k in w.module.clues)
    knows(w, c, key)
    assert confront.put(w, c, "emil", key)[1] == a.say
    notices, said, _ = confront.put(w, c, "emil", key)
    assert said == "" and "already" in " ".join(notices)
