"""Faults found by playing Night Shift through (25 December)."""

import asyncio
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, onair, overrides, tasks, turn, writer
from rpg.module import load_module
from rpg.save import World

PACKS = Path(__file__).parent.parent / "packs"


@pytest.fixture
def night(tmp_path):
    w = World.create(tmp_path / "n.world", load_module(PACKS / "night_shift"), seed="t")
    return w, actions.join(w, "Sam", [])


def test_nobody_is_left_to_guess_whose_a_thing_is(night):
    w, c = night
    w.state.things["cardigan"].hidden = None
    w.state.things["cardigan"].at = "character:" + c
    w.state.characters[c].place = "lobby"
    for pid in ("ines", "dot", "lorraine"):
        w.state.things[pid].at = "lobby"
    assert "Yours, or in your keeping: grey cardigan" in npc.whose(w, "ines")
    assert "the grey cardigan is Ines Ferreira's" in npc.whose(w, "dot")
    assert "you do not know whose: grey cardigan" in npc.whose(w, "lorraine")
    assert "grey cardigan" in writer._person(w, c, "lorraine", True)  # face to face as well as down the line
    w.state.characters[c].place = "studio"
    assert "cardigan" not in npc.whose(w, "lorraine")  # out of sight, not spoken of


def test_a_page_is_not_handed_over_as_the_whole_book(night):
    w, c = night
    give = [{"action": "give", "target": "black book", "to": "Dot"}]
    for line in ("I tear out the page marked D.H. and hand it to Dot", "give Dot her page"):
        assert overrides.apply(w, c, line, give)[0]["action"] == "whole", line
    for line in ("give Dot the black book", "I hand Dot the book open at her page"):
        assert overrides.apply(w, c, line, give)[0]["action"] == "give", line


def test_only_what_was_to_be_said_goes_out(night):
    w, c = night
    said = onair.announce(w, c, "I go to Studio A, switch on the microphone, and say on air: Rex is dead.")[0]
    assert said == "Out it goes: \u201cRex is dead.\u201d"


def test_whoever_leaves_as_the_reply_ends_is_reported(night):
    w, c = night
    before = set(w.state.people_at("studio"))
    w.state.characters[c].place = "studio"
    for pid in ("ines", "dot"):
        w.state.things[pid].at = "booth"
    told = ["Ines Ferreira goes off towards The control booth."]
    assert turn._came_and_went(w, c, before | {"ines", "dot"}, {"ines", "dot"}, told) == ["Dot Hibbert goes to the control booth."]


def test_a_message_left_is_not_denied(night):
    w, c = night
    w.state.messages.append({"who": "lorraine", "to": c, "text": "Ring me, love.", "heard": True, "minute": 90,
                             "place": "lobby"})
    assert 'this message: "Ring me, love."' in npc.left_word(w, c, "lorraine")


def test_a_question_to_you_is_answered_to_whoever_asked(night):
    w, c = night
    w.commit(actions.Event(type="staged", character=c, data={"id": "discovery", "key": "discovery@1", "stage": 2}))
    assert w.state.characters[c].talking_to == "ines"


def test_wording(night):
    w, c = night
    assert actions.minutes(1) == "1 minute"
    error = actions.NotHere("", "reading glasses")
    w.state.things["glasses"].at = "dot"
    assert actions.refusal(w, c, error) == "The reading glasses aren't here."


def test_telling_the_person_beside_you_something_is_no_errand(night, monkeypatch):
    w, c = night

    async def read(*args, **kwargs):
        return [{"do": "say", "to": "Benny Voss", "what": "Sit down."}]

    monkeypatch.setattr(tasks, "read", read)
    w.state.things["benny"].at = w.state.things["lorraine"].at
    assert asyncio.run(tasks._errand(w, c, "lorraine", "I will tell him to sit.", MockLLM())) == []
    assert not w.state.plans


def test_found_where_they_said_they_were_not_they_say_so(night):
    w, c = night
    actions.learn(w, c, "a_home")
    w.state.things["augie"].at = w.state.characters[c].place = "backlot"
    out = actions.found_out(w, c)
    assert any(line.startswith("Augie Marsh: \u201cI am in my car") for line in out)


def test_records_no_longer_written_still_load(night):
    w, c = night
    for kind in ("disclosed", "gossiped"):
        w.commit(actions.Event(type=kind, character=c, data={}))
