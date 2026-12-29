"""Faults from the second full game of Station Ten, played by a person."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_station_ten import bring, knows, start  # noqa: E402

from orchestrator.llm import MockLLM  # noqa: E402
from rpg import actions, confront, suspicion, sway, talk  # noqa: E402
from rpg.turn import play_turn  # noqa: E402
from rpg.world import Event  # noqa: E402


def named(w, c, who):
    w.commit(Event(type="changed", character=c, data={"stake": "named", "to": who, "news": "", "gone": [], "shut_in": {who: "garage"}}))
    w.commit(Event(type="changed", character=c, data={"stake": "verdict", "to": "right", "news": "", "gone": [], "shut_in": {}}))


async def test_yes_does_what_was_asked_about_and_not_something_like_it(tmp_path):
    w, c = start(tmp_path, "haruto")
    named(w, c, "haruto")
    bring(w, c, "garage", "haruto")
    llm = MockLLM(lambda p: "{}")

    async def say(**k):
        return [e async for e in play_turn(w, c, interpreter=llm, narrator=llm, speaker=llm, **k)]
    out = await say(direct={"action": "change", "target": "send Haruto out on to the ice"})
    assert any("(y/n)" in e.get("notice", "") for e in out), out
    out = await say(text="y")
    assert w.state.stakes["fate"][0] == "gone", out


async def test_what_was_admitted_elsewhere_is_told_only_when_asked_after(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind", "winifred")
    w.commit(Event(type="admitted", data={"person": "winifred", "truth": "owns_winifred", "to": "rosalind"}))
    judge = MockLLM(lambda p: "{}")
    got = await talk.weigh(w, c, "rosalind", "say to Rosalind Achterberg: Who do you think it is?", judge)
    assert "owns_winifred" not in w.state.characters[c].clues and not any("Clue" in n for n in got.notices)
    got = await talk.weigh(w, c, "rosalind", "What did Winifred say to you?", judge)
    assert "owns_winifred" in w.state.characters[c].clues and "Winifred Tate has admitted this" in got.show and "tins" in got.show


async def test_whoever_admitted_it_owns_up_when_asked_about_it(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "winifred")
    w.commit(Event(type="admitted", data={"person": "winifred", "truth": "owns_winifred", "to": "rosalind"}))
    judge = MockLLM(lambda p: "{}")
    await talk.weigh(w, c, "winifred", "say to Winifred Tate: How are you?", judge)
    assert "owns_winifred" not in w.state.characters[c].clues
    got = await talk.weigh(w, c, "winifred", "Did you hide those tins under the floor?", judge)
    assert "owns_winifred" in w.state.characters[c].clues and got.show.startswith("owns up")


def test_somebody_found_out_does_not_stand_by_their_story(tmp_path):
    w, c = start(tmp_path, "haruto")
    knows(w, c, "lie_haruto", "claim_haruto")
    assert "stand by it" in " ".join(actions.stands(w, "haruto"))
    named(w, c, "haruto")
    now = " ".join(actions.stands(w, "haruto"))
    assert "stand by it" not in now and "Keep up none of it" in now and "did no work here in the winter" in now


def test_having_it_out_with_somebody_in_the_room_is_now(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind", "haruto")
    assert "here and now" in sway._decide(w, c, "rosalind", "confront", "haruto", "", [])[1]
    w.state.intents.clear()
    w.state.things["haruto"].at = "garage"
    assert "here and now" not in sway._decide(w, c, "rosalind", "confront", "haruto", "", [])[1]


def test_the_same_answer_is_not_read_out_twice(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind", "haruto")
    meeting = {"who": "rosalind", "with": "haruto", "at": "mess", "beat": 0,
               "settled": {"evidence": "wrong_haruto", "truth": "", "say": "Then somebody has taken my labels off."}}
    assert any("taken my labels" in e.get("t", "") for e in confront.witnessed(w, c, meeting))
    w.commit(Event(type="told", character=c, data={"place": "mess", "text": 'Haruto Endo: "Then somebody has taken my labels off."'}))
    out = list(confront.witnessed(w, c, meeting))
    assert not any("taken my labels" in e.get("t", "") for e in out)
    assert {"notice": "Haruto Endo gives the same answer as before."} in out


def test_two_people_accused_do_not_complain_in_the_same_words(tmp_path):
    w, c = start(tmp_path, "haruto")
    w.state.suspects.clear()
    suspicion.take_up(w, "cormac", "accused:winifred", "winifred", 1, suspicion.resents(w, "winifred"))
    suspicion.take_up(w, "bea", "accused:haruto", "haruto", 1, suspicion.resents(w, "haruto"))
    a, b = w.state.suspects["cormac"][-1]["say"], w.state.suspects["bea"][-1]["say"]
    assert a.replace("Winifred Tate", "") != b.replace("Haruto Endo", "")
