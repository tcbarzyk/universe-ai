"""Word getting about (D-051): who hears, who passes it on, and what the one it concerns does."""
import asyncio

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, sway, word
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event


@pytest.fixture
def room(tmp_path):
    w = World.create(tmp_path / "w.world", load_module("packs/night_shift"))
    c = actions.join(w, "Sam", [])
    for pid, at in (("dot", "lobby"), ("ines", "lobby"), ("augie", "corridor"), ("sunil", "corridor")):
        w.state.things[pid].at = at
    w.state.characters[c].place = "lobby"
    w.state.running = None
    return w, c


def put(w, c, person, claim, about):
    w.commit(Event(type="believed", character=c, data={
        "person": person, "text": claim, "held": "believe", "about": about, "from": "Sam",
        "backing": 0, "matter": "", "harms": True}))


def pass_time(w, c, minutes=20):
    w.commit(Event(type="waited", character=c, data={"minutes": minutes}))


def spread(w, c):
    """One listener a turn each, so two turns reach the two in the corridor."""
    return word.travel(w, c) + word.travel(w, c)


def told(w, pid):
    return "\n".join(word.heard(w, pid))


def test_those_who_were_there_have_it_and_pass_it_on_later(room):
    w, c = room
    put(w, c, "dot", "Augie took the money.", "augie")
    assert set(w.state.words[0].heard) == {"dot", "ines"}
    assert word.travel(w, c) == []  # too soon, and nobody else to hear it
    w.state.things["dot"].at = "corridor"
    pass_time(w, c)
    spread(w, c)
    assert 'Dot Hibbert told you this: Sam is telling people, "Augie took the money."' in told(w, "sunil")
    assert "Dot Hibbert told you" in sway.mind(w, "sunil")
    assert not told(w, "dot")  # first hand is not hearsay


def test_the_player_sees_it_passed_when_standing_there(room):
    w, c = room
    put(w, c, "dot", "Augie took the money.", "augie")
    pass_time(w, c)
    w.state.characters[c].place = "corridor"
    w.state.things["dot"].at = "corridor"
    assert any("has a quiet word with" in line for line in word.travel(w, c))


def test_it_is_brought_up_once(room):
    w, c = room
    put(w, c, "dot", "Augie took the money.", "augie")
    w.state.things["dot"].at = "corridor"
    pass_time(w, c)
    spread(w, c)
    assert "Bring it up" in told(w, "sunil")
    w.state.characters[c].place = "corridor"
    word.said(w, c, set(), "Sunil shrugs and coils the cable.")
    assert "Bring it up" in told(w, "sunil")  # in the scene, but it did not come up
    word.said(w, c, set(), 'Sunil looks up. "Dot says you think Augie took it."')
    assert "Dot Hibbert told you" in told(w, "sunil") and "Bring it up" not in told(w, "sunil")


def test_whoever_it_is_about_comes_looking(room):
    w, c = room
    put(w, c, "dot", "Augie took the money.", "augie")
    w.state.things["dot"].at = "corridor"
    w.state.things["sunil"].at = "lobby"
    pass_time(w, c)
    spread(w, c)
    w.state.characters[c].place = "corridor"
    w.state.things["augie"].at = "lobby"
    w.state.characters[c].place = "lobby"
    assert word._seeker(w, c) is None  # already with them
    w.state.characters[c].place = "corridor"
    assert word._seeker(w, c) is None  # not yet brooded on it
    pass_time(w, c)

    async def go():
        return [e async for e in word.seek(w, c, MockLLM(["Sam. A word."]), None)]

    events = asyncio.run(go())
    assert "comes looking for you" in events[0]["t"]
    assert w.state.things["augie"].at == "corridor"
    assert word._seeker(w, c) is None


def test_what_is_seen_done_travels_and_small_things_do_not(room):
    w, c = room
    actions.witness(w, c, "Sam put down the cup.")
    assert w.state.words == []
    actions.witness(w, c, "Sam did this: bark at the fridge.", tell=True)
    w.state.things["dot"].at = "corridor"
    pass_time(w, c)
    spread(w, c)
    assert "bark at the fridge" in told(w, "sunil")


def test_it_survives_a_reload(room, tmp_path):
    w, c = room
    put(w, c, "dot", "Augie took the money.", "augie")
    w.commit(Event(type="passed", character=c, data={"id": "w1", "from": "dot", "to": "sunil"}))
    assert World.load(tmp_path / "w.world").state.words == w.state.words


def test_what_is_said_in_real_talk_is_picked_up(room):
    w, c = room
    sway.sway(w, c, "dot", {"trying": True, "claim": "Augie took the money.", "about": "Augie Marsh",
                            "fits": "neutral", "suits": "neutral", "backing": "word", "act": "none", "harms": True})
    assert [x.claim for x in w.state.words] == ["Augie took the money."]
