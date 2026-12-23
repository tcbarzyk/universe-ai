from pathlib import Path

import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, agency, deeds, npc, rules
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
    assert any("meaning to go to Margery Cole" in e.get("notice", "") for e in events)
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
    events = await turn(world, cid, [("look", "", {})], MockLLM())
    assert cid not in world.state.held_until and any("will not ask again" in e.get("notice", "") for e in events)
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


async def test_greeting_someone_who_means_to_report_you_is_just_talk(world, monkeypatch):
    cid = at(world, "the smithy")
    rolls(monkeypatch, 12)
    await turn(world, cid, [("hit", "Osric", {})], MockLLM(default="Help!"))
    before = list(world.state.plans)
    events = await turn(world, cid, [("talk", "Wat", {})], MockLLM(default="Stay back."))
    assert world.state.plans == before and not any("talked round" in e.get("notice", "") for e in events)


async def test_running_from_the_sergeant_takes_you_somewhere(world, monkeypatch):
    cid, _ = await arrested(world, monkeypatch)
    await turn(world, cid, [("flee", "", {})], MockLLM(default="Stop!"))
    assert world.state.characters[cid].place != "smithy" and cid not in world.state.held_until


async def test_breaking_out_frees_you(world, monkeypatch):
    cid, _ = await arrested(world, monkeypatch)
    await turn(world, cid, [("yield", "", {})], MockLLM(default="Good."))
    await turn(world, cid, [("flee", "", {})], MockLLM())
    assert cid not in world.state.held_until and world.state.characters[cid].place != "tower_cellar"


async def test_following_someone_and_they_know_who_is_beside_them(world):
    cid = at(world, "the market square")
    world.commit(actions.Event(type="planned", character=cid, data={
        "who": "piers", "do": "report", "target": cid, "to": "margery", "at": "hall", "text": "x", "due": 10 ** 6,
        "tries": 0}))
    await turn(world, cid, [("follow", "Piers", {})], MockLLM())
    assert world.state.characters[cid].place == "hall"
    assert f"right now: {world.state.characters[cid].name}" in npc.persona(world, cid, "margery")


async def test_they_leave_at_once_and_arrive_while_you_get_on_with_other_things(world, monkeypatch):
    cid = at(world, "the smithy")
    rolls(monkeypatch, 12)
    await turn(world, cid, [("hit", "Osric", {})], MockLLM(default="Help!"))
    runner = next(p["who"] for p in world.state.plans if p["do"] == "report")
    assert world.state.things[runner].at == ""  # gone already
    for turns in range(1, 9):
        await turn(world, cid, [("look", "", {})], MockLLM(default="Come."))
        if cid in world.state.demands:
            break
    assert cid in world.state.demands and turns <= 6  # no waiting needed


async def test_a_runner_can_be_caught_up_with(world, monkeypatch):
    cid = at(world, "the smithy")
    rolls(monkeypatch, 12)
    await turn(world, cid, [("hit", "Osric", {})], MockLLM(default="Help!"))
    runner = next(p["who"] for p in world.state.plans if p["do"] == "report")
    await turn(world, cid, [("follow", world.state.things[runner].name, {})], MockLLM())
    assert world.state.things[runner].at == world.state.characters[cid].place


async def test_smashing_someones_stall_sends_them_for_the_reeve(world, monkeypatch):
    cid = at(world, "the market square")
    rolls(monkeypatch, 12)
    judge = [("break", "market stalls", {})]
    world.commit(actions.Event(type="judged", data={"item": "stalls", "breakable": True, "portion": ""}))
    await turn(world, cid, judge, MockLLM(default="My stall!"))
    assert any(p["who"] == "piers" and p["do"] == "report" for p in world.state.plans)
