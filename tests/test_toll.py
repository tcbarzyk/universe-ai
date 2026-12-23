import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, deeds, needs, sway
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.verbs import perform

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    return World.create(tmp_path / "w.world", load_module(PACK))


def judge():
    return MockLLM(default=json.dumps({}))


def test_the_clerk_is_there_to_be_spoken_to(world):
    cid = actions.join(world, "Ada")
    assert actions.match("tollman", actions.observe(world, cid).people, "person").id == "ede"


def test_the_two_counts_together_prove_it(world):
    cid = actions.join(world, "Ada")
    actions.study(world, cid, "tallystick")
    for place in ("market", "hall"):
        actions.move(world, cid, place)
    actions.study(world, cid, "ledgers")
    assert {"tally", "shortbooks"} <= set(world.state.characters[cid].clues)


async def test_the_pole_stays_down_for_someone_who_wronged_the_clerk(world):
    cid = actions.join(world, "Ada")
    deeds.offence(world, cid, "violence", "struck Ede Marsh", "ede", "")
    stopped = await perform(world, cid, [{"action": "move", "target": "camp"}], judge(), "go to the camp")
    assert world.state.characters[cid].place == "bridge" and "way shut" in stopped.notices[0]
    needs.ease(world, cid, "ede", 9)
    assert actions.move(world, cid, "camp").id == "camp"


async def test_slipping_past_the_pole_takes_a_roll(world, monkeypatch):
    from rpg import rules

    class Six:
        def __init__(self, *a):
            pass

        def randint(self, *a):
            return 6

    monkeypatch.setattr(rules.random, "Random", Six)
    cid = actions.join(world, "Ada")
    deeds.offence(world, cid, "violence", "struck Ede Marsh", "ede", "")
    await perform(world, cid, [{"action": "move", "target": "camp"}], judge(), "sneak past to the camp")
    assert world.state.characters[cid].place == "camp"


def test_the_winter_money_pays_the_company_and_has_its_own_ending(world):
    cid = actions.join(world, "Ada")
    world.commit(actions.Event(type="resolves", data={"move": "rooke_reserve", "due": world.state.minute}))
    assert sway.moves_due(world) == [("rooke_reserve", True)]
    assert actions.holds(world, {"company": "paid", "toll": "spent"})
    titles = [e.title for e in world.module.endings if actions.holds(world, e.when)]
    assert titles[0] == "The winter money"


def test_a_frightened_reeve_drops_what_is_held_against_you(world):
    from rpg import agency
    cid = actions.join(world, "Ada")
    agency.plan(world, "rooke", "arrest", cid, "x", delay=60)
    world.commit(actions.Event(type="resolves", data={"move": "margery_hush", "due": world.state.minute}))
    sway.moves_due(world)
    assert not agency.in_hand(world, cid)
