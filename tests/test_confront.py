"""Putting what you know to somebody: the game settles it (D-066)."""

from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, confront
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.world import CARRIED, Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "marguerite"


@pytest.fixture
def game():
    w = World.create(":memory:", load_module(PACK))
    c = actions.join(w, "Joe")
    while w.state.running:
        actions.unfold(w, c)
    return w, c


def meet(w, c, pid, *clues):
    w.commit(Event(type="moved", character=c, data={"to": "bridge", "minutes": 0}))
    for k in clues:
        actions.learn(w, c, k)
    w.state.things[pid].at = "bridge"  # last: an event puts people back where their day has them


def liked(w, c, pid):
    return w.state.regard_of(pid, c)


def test_the_right_thing_breaks_their_story_in_the_towns_words(game):
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    notices, said, _ = confront.put(w, c, "aske", "n_alone")
    assert notices[0].startswith("You put to Mr Aske: Nico says")
    assert "a_owns" in w.state.characters[c].clues and said.startswith("I rang it")


def test_a_story_not_yet_told_is_told_first_and_then_breaks(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    before = liked(w, c, "aske")
    notices, said, _ = confront.put(w, c, "aske", "n_alone")
    assert "a_watch" in w.state.characters[c].clues and "midnight" in said and liked(w, c, "aske") == before
    confront.put(w, c, "aske", "n_alone")
    assert "a_owns" in w.state.characters[c].clues


def test_a_miss_says_so_and_costs_a_little_goodwill_only_once(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    before = liked(w, c, "aske")
    assert confront.put(w, c, "aske", "log_place")[0][-1] == "It gets you nowhere with Mr Aske."
    assert "before" in confront.put(w, c, "aske", "log_place")[0][-1]
    assert liked(w, c, "aske") == before - 1


def test_they_explain_it_and_may_give_something_away(game):
    w, c = game
    meet(w, c, "captain", "cup_dust")
    notices, said, _ = confront.put(w, c, "captain", "cup_dust")
    assert "cocoa" in said and "g_cocoa" in w.state.characters[c].clues
    assert not any("nowhere" in n for n in notices)


def test_their_own_words_are_no_evidence_against_them(game):
    w, c = game
    meet(w, c, "aske", "a_watch")
    assert "a_watch" not in confront.evidence(w, c, "aske")


def test_the_line_is_read_without_a_model(game):
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    assert confront.typed(w, c, "confront Mr Aske with what Nico said about the wheel") == ("aske", "n_alone")
    assert confront.typed(w, c, "put the pin to the coupling") is None
    assert confront.typed(w, c, "show Mr Aske the pudding") is None
    w.commit(Event(type="took", character=c, data={"item": "mouth_organ"}))
    w.state.things["mouth_organ"].at, w.state.things["mouth_organ"].hidden = CARRIED + c, None
    w.state.things["aske"].at = "bridge"
    assert confront.typed(w, c, "show Mr Aske the mouth organ") == ("aske", "mouth_organ")


async def test_a_model_only_says_how_they_take_it_and_never_speaks(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    said = MockLLM(default='Mr Aske says, "Show me."')
    out = [e async for e in play_turn(w, c, direct={"action": "confront", "target": "aske", "with": "log_place"},
                                      interpreter=said, narrator=said, speaker=said)]
    assert not any("t" in e for e in out) and any("nowhere" in e.get("notice", "") for e in out)


async def test_how_they_take_it_is_left_out_if_it_moves_something(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    said = MockLLM(default="He takes the paper from your hand.")
    out = [e async for e in play_turn(w, c, direct={"action": "confront", "target": "aske", "with": "log_place"},
                                      interpreter=said, narrator=said, speaker=said)]
    assert not any("takes" in e.get("t", "") for e in out)


async def run(w, c, line="", direct=None, model=None):
    m = model or MockLLM(default="{}")
    return [e async for e in play_turn(w, c, text=line, direct=direct, interpreter=m, narrator=m, speaker=m)]


async def test_talk_settles_nothing_and_says_where_to_go(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    monkeypatch.setattr(sway, "_read", lambda *a: pytest.fail("talk must not be weighed"))
    talk = MockLLM(default='{"actions": [{"action": "talk", "target": "Mr Aske"}]}')
    out = await run(w, c, "say to Mr Aske: you're lying, Nico says you left the wheel", model=talk)
    assert any("choose Persuade" in e.get("notice", "") for e in out)
    assert "a_owns" not in w.state.characters[c].clues


async def test_somebody_won_over_takes_your_evidence_with_them(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "captain", "n_alone")

    async def read(*a):
        return {"claim": "Aske left the wheel", "proof": []}

    monkeypatch.setattr(sway, "read", read)
    monkeypatch.setattr(sway, "_dice", lambda *a: 20)
    await run(w, c, direct={"action": "persuade", "target": "captain", "words": "go and ask him", "with": "n_alone"})
    assert w.state.armed["captain"] == ["n_alone"]


def test_what_they_carry_settles_it_and_you_hear_only_that_they_had_words(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    w.commit(Event(type="armed", data={"person": "captain", "evidence": ["n_alone"]}))
    got = confront.relay(w, "captain", "aske")
    assert got["truth"] == "a_owns" and got["say"].startswith("I rang it")
    meeting = {"who": "captain", "with": "aske", "at": "engine_room", "settled": got}
    assert [e["notice"] for e in confront.witnessed(w, c, meeting)] == [
        "Word reaches you: Captain Garrow has had it out with Mr Aske."]
    assert "a_owns" not in w.state.characters[c].clues
    assert confront.hear(w, c, "captain") and "a_owns" in w.state.characters[c].clues


def test_being_there_you_hear_it(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    w.commit(Event(type="armed", data={"person": "captain", "evidence": ["n_alone"]}))
    meeting = {"who": "captain", "with": "aske", "at": "bridge", "settled": confront.relay(w, "captain", "aske")}
    out = list(confront.witnessed(w, c, meeting))
    assert any("I rang it" in e.get("t", "") for e in out) and "a_owns" in w.state.characters[c].clues


async def test_the_game_says_when_persuading_comes_to_nothing(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "captain")

    async def read(*a):
        return {"act": "come"}

    monkeypatch.setattr(sway, "read", read)
    out = await run(w, c, direct={"action": "persuade", "target": "captain", "words": "come with me"})
    assert any("Captain Garrow will not do that." in e.get("notice", "") for e in out), out
