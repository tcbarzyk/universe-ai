from pathlib import Path

import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, agency, deeds, rules
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    yield w
    w.close()


def at(world, *places):
    cid = actions.join(world, "Ada")
    for p in places:
        actions.move(world, cid, p)
    return cid


def rolls(monkeypatch, total):
    class Fixed:
        def __init__(self, *a):
            self.n = 0

        def randint(self, *a):
            return total // 2

    monkeypatch.setattr(rules.random, "Random", Fixed)


async def turn(world, cid, steps, speaker):
    reply = json.dumps({"actions": [{"action": a, "target": t, **x} for a, t, x in steps]})
    return [e async for e in play_turn(world, cid, interpreter=MockLLM().script(reply), narrator=MockLLM(),
                                       speaker=speaker, text="do it")]


async def arrested(world, monkeypatch):
    """Strike Osric in front of Wat, then wait until someone comes."""
    cid = at(world, "the smithy")
    rolls(monkeypatch, 12)
    events = await turn(world, cid, [("hit", "Osric", {})], MockLLM(default="Help!"))
    for _ in range(6):
        if cid in world.state.demands:
            break
        events += await turn(world, cid, [("wait", "", {"minutes": 90})], MockLLM(default="Come with me."))
    return cid, events


async def test_word_reaches_the_reeve_who_sends_the_sergeant(world, monkeypatch, tmp_path):
    cid, events = await arrested(world, monkeypatch)
    assert any("means to go to Margery Cole" in e.get("notice", "") for e in events)  # time to stop them
    assert world.state.demands[cid]["by"] == "rooke" and world.state.things["rooke"].at == "smithy"
    assert any("waiting for your answer" in e.get("notice", "") for e in events)
    assert any("struck Osric" in b["text"] for b in world.state.beliefs["margery"])
    again = World.load(tmp_path / "w.world")
    assert again.state == world.state
    again.close()


async def test_going_quietly_means_a_night_locked_up_and_then_release(world, monkeypatch):
    cid, _ = await arrested(world, monkeypatch)
    await turn(world, cid, [("yield", "", {})], MockLLM(default="Good."))
    assert world.state.characters[cid].place == "tower_cellar" and cid in world.state.held_until
    with pytest.raises(actions.ActionError, match="shut in"):
        actions.move(world, cid, "tower")
    until = world.state.held_until[cid]
    events = await turn(world, cid, [("wait", "", {"minutes": actions.MAX_WAIT})], MockLLM())
    assert world.state.minute == until and cid not in world.state.held_until
    assert {"notice": "Morning comes. You are let out."} in events
    assert world.state.standing[cid] < agency.KNOWN_FOR


async def test_ignoring_them_gets_you_taken(world, monkeypatch):
    cid, _ = await arrested(world, monkeypatch)
    await turn(world, cid, [("look", "", {})], MockLLM())
    assert cid in world.state.held_until and cid not in world.state.demands


async def test_running_leaves_you_wanted_and_they_come_again(world, monkeypatch):
    cid, _ = await arrested(world, monkeypatch)
    before = world.state.standing[cid]
    await turn(world, cid, [("move", "Market square", {})], MockLLM(default="Stop!"))
    assert world.state.characters[cid].place == "market" and cid not in world.state.demands
    assert world.state.standing[cid] == before + 2 and "wanted" in world.state.news
    assert any(p["who"] == "rooke" and p["do"] == "arrest" for p in world.state.plans)


async def test_the_one_running_for_the_reeve_can_be_talked_round_first(world, monkeypatch):
    cid = at(world, "the smithy")
    rolls(monkeypatch, 12)
    await turn(world, cid, [("hit", "Osric", {})], MockLLM(default="Help!"))
    runner = next(p["who"] for p in world.state.plans if p["do"] in agency.AGAINST_YOU)
    got, won = agency.plead(world, cid, runner)
    assert won and not any(p["target"] == cid for p in world.state.plans if p["do"] in agency.AGAINST_YOU)


def test_a_town_with_no_enforcer_simply_does_not_arrest(world):
    cid = at(world)
    world.state.gone += ["rooke", "margery"]  # not an event: only for this check
    assert agency.take_further(world, "wat", cid, "struck someone") is False
