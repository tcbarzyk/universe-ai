import asyncio
import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, turn, verbs
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

FALL = "tell Iris that her brother fell by accident with nobody there"


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/sallow"))
    cid = actions.join(w, "Joe", [])
    actions.unfold(w, cid)
    return w, cid


def stand_with_iris(w, cid):
    w.state.characters[cid].place = w.state.things["iris"].at = "iris_room"
    w.state.running = None


def test_the_one_waiting_can_be_told_before_the_appointment_and_that_ends_it(town):
    w, c = town
    stand_with_iris(w, c)
    assert FALL in actions.deeds_here(w, c) and actions.answers(w, c) == []  # no buttons naming suspects
    with pytest.raises(actions.ActionError, match="You would tell Iris that her brother fell.*Is that what you are telling"):
        actions.change(w, c, FALL)
    for _ in range(20):  # it is rolled: keep on until it goes in
        actions.change(w, c, FALL)
        if actions.stake_state(w, "verdict") == "fall":
            break
    assert actions.deeds_here(w, c) == []
    assert "A kindness" in actions.end_due(w) and w.state.ending is not None


def test_an_account_spoken_to_them_is_heard_as_the_answer(town):
    w, c = town
    stand_with_iris(w, c)
    talk = [{"action": "talk", "target": "Iris Frith"}]
    deeds = [d for d in actions.deeds_here(w, c)]
    n = deeds.index(FALL) + 1
    heard = asyncio.run(verbs.told_in_words(w, c, "he fell", talk, MockLLM().script(json.dumps({"number": n}))))
    assert heard == [{"action": "change", "target": FALL}]
    assert asyncio.run(verbs.told_in_words(w, c, "hello", talk, MockLLM().script('{"number": 0}'))) == talk


def test_nobody_remarks_on_the_answer_over_the_ending(town):
    w, c = town
    stand_with_iris(w, c)
    w.commit(Event(type="cautioned", character=c, data={"item": f"deed:{FALL}", "step": {}}))  # already asked y/n
    voice = MockLLM().script(*["I won't answer that."] * 5)

    async def told():
        step = {"action": "change", "target": FALL}
        return [e async for e in turn.play_turn(w, c, direct=step, interpreter=voice, narrator=voice, speaker=voice)]

    for _ in range(20):  # it is rolled: keep on until it goes in
        said = asyncio.run(told())
        if w.state.ending is not None:
            break
    assert w.state.ending is not None and not any("speaker" in e for e in said)


def test_not_from_somewhere_else(town):
    w, c = town
    stand_with_iris(w, c)
    w.state.characters[c].place = "lane"
    assert not any("Iris" in d for d in actions.deeds_here(w, c))


def test_without_anything_to_back_it_the_answer_is_not_used(town):
    w, c = town
    stand_with_iris(w, c)
    with pytest.raises(actions.Unargued):
        actions.change(w, c, "tell Iris that Edith killed her brother")
    assert actions.stake_state(w, "verdict") == "none"
