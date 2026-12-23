import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, deeds, sway
from rpg.module import load_module
from rpg.save import World
from rpg.turn import close_up, play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


async def test_nobody_answers_for_someone_absent(world):
    cid = actions.join(world, "Ada")
    before = world.state.minute
    events = [e async for e in play_turn(world, cid, interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM(),
                                         text="Sergeant Rooke, who holds the coin?")]
    assert events == [{"notice": "Sergeant Rooke isn't here."}] and world.state.minute == before


async def test_a_question_is_not_turned_into_a_claim(world):
    cid = actions.join(world, "Ada")
    read = json.dumps({"trying": True, "claim": "Aldous Fenn hides grain.", "about": "Aldous Fenn", "act": "none",
                       "threat": False, "harms": True})
    judge = MockLLM().script(read, json.dumps({"asserts": False}))
    assert await sway.read(world, cid, "ede", "Who is counting the days?", judge) is None
    judge = MockLLM().script(read, json.dumps({"asserts": True}))
    assert (await sway.read(world, cid, "ede", "Is Aldous hiding grain?", judge))["claim"]


def test_waiting_until_tomorrow_reaches_the_next_day(world):
    actions.join(world, "Ada")
    assert actions.minutes_until(world, "tomorrow") == 24 * 60  # 08:00 to 08:00
    assert actions.minutes_until(world, "tomorrow noon") == 28 * 60


async def test_a_thing_that_has_told_all_says_so(world):
    cid = actions.join(world, "Ada")
    first = [e async for e in close_up(world, cid, "tally stick", "", MockLLM(), MockLLM())]
    again = [e async for e in close_up(world, cid, "tally stick", "", MockLLM(), MockLLM())]
    said = lambda events: " ".join(e.get("notice", "") for e in events)
    assert "nothing more" not in said(first) and "nothing more to learn from the tally stick" in said(again)


async def test_a_piece_shows_what_it_came_from_and_is_the_same_piece_again(world):
    cid = actions.join(world, "Ada")
    actions.study(world, cid, "tallystick")
    judge = MockLLM(default=json.dumps({"breakable": True, "portion": "a splinter"}))
    world.module.items["tallystick"].portion = "a splinter"
    await deeds.take(world, cid, "a piece of the tally stick", judge)
    [piece] = [t for t in actions.observe(world, cid).carried]
    assert "heavy sum" in piece.description
    actions.drop(world, cid, piece.id)
    await deeds.take(world, cid, "a piece of the tally stick", judge)
    assert [t.id for t in actions.observe(world, cid).carried] == [piece.id]
