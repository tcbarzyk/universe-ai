"""Things the story turns on: changing them, and the endings that read them. MockLLM only."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, rules
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "tier", lambda total, target: "success")  # the dice are tested elsewhere
    w = World.create(tmp_path / "s.world", load_module(PACK))
    yield w
    w.close()


def walk(w, cid, *places):
    for p in places:
        actions.move(w, cid, p)


def with_lantern(w):
    cid = actions.join(w, "Ada")
    walk(w, cid, "mill", "tower")
    actions.take(w, cid, "tin lantern")
    return cid


def harvest(w, cid):
    m = w.module.goal
    actions.move(w, cid, "mill")
    actions.move(w, cid, "priory")
    due = (m.deadline_day - 1) * 24 * 60 + m.deadline_minute
    while w.state.minute < due:
        actions.wait(w, cid, min(actions.MAX_WAIT, due - w.state.minute))
    actions.move(w, cid, "market")
    while w.state.running or actions.due(w):  # watch the night out without acting
        actions.unfold(w, cid)
    return actions.end_due(w)


def test_nothing_burns_without_fire_and_only_where_it_is(world):
    cid = actions.join(world, "Ada")
    walk(world, cid, "mill", "tower")
    with pytest.raises(actions.ActionError, match="can't do that here"):
        actions.change(world, cid, "set the grain on fire")
    actions.move(world, cid, "cellar")
    with pytest.raises(actions.ActionError, match="nothing that gives you fire"):
        actions.change(world, cid, "set the grain on fire")
    assert actions.stake_state(world, "grain") == "stored"


@pytest.mark.parametrize("burn,light,title", [(False, False, "Harvest home"), (True, False, "Nothing left to take"),
                                              (False, True, "The beacon burns"), (True, True, "Ashes on harvest night")])
def test_the_ending_reads_whatever_is_true(world, burn, light, title):
    cid = with_lantern(world)
    if burn:
        walk(world, cid, "cellar")
        actions.change(world, cid, "set the grain on fire")
        assert "ash" in next(i for i in actions.observe(world, cid).items if i.id == "grainsacks").description
        walk(world, cid, "tower")
    if light:  # on the day itself
        due = (world.module.goal.deadline_day - 1) * 24 * 60 + 15 * 60
        while world.state.minute < due:
            actions.wait(world, cid, min(actions.MAX_WAIT, due - world.state.minute))
        walk(world, cid, "top of the tower")
        actions.change(world, cid, "light the beacon")
        walk(world, cid, "tower")
    assert harvest(world, cid).startswith(title)
    assert actions.end_due(world) == ""  # once
    assert title in actions.mystery(world, cid)["question"]


def test_a_beacon_lit_days_early_has_burned_out_and_it_replays(world, tmp_path):
    cid = with_lantern(world)
    walk(world, cid, "top of the tower")
    actions.change(world, cid, "light the beacon")
    assert actions.stake_state(world, "beacon") == "lit"
    walk(world, cid, "tower")
    assert harvest(world, cid).startswith("Harvest home")
    again = World.load(world.path) if hasattr(world, "path") else World.load(tmp_path / "s.world")
    assert again.state.ending == world.state.ending and again.state.stakes == world.state.stakes
    again.close()


async def test_the_players_own_words_reach_the_deed_and_the_result_is_not_left_to_a_narrator(world):
    cid = with_lantern(world)
    walk(world, cid, "cellar")
    step = json.dumps({"actions": [{"action": "change", "target": "set the grain on fire"}]})
    interp, narrator = MockLLM().script(step), MockLLM()
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=narrator, speaker=MockLLM(),
                                         text="torch the lot")]
    assert "set the grain on fire" in interp.calls[0]["prompt"] and not narrator.calls
    assert any("furnace" in e.get("t", "") for e in events) and actions.stake_state(world, "grain") == "destroyed"


def clock(day, hour, minute=0):
    return (day - 1) * 24 * 60 + hour * 60 + minute


def wait_until(w, cid, when):
    while w.state.minute < when:
        actions.wait(w, cid, min(actions.MAX_WAIT, when - w.state.minute))


def lit_for_harvest(w):
    cid = with_lantern(w)
    wait_until(w, cid, clock(8, 15))
    walk(w, cid, "top of the tower")
    actions.change(w, cid, "light the beacon")
    walk(w, cid, "tower", "mill", "priory", "market")
    return cid


def test_the_cart_is_seen_by_someone_who_waits_at_the_tower(world):
    cid = with_lantern(world)
    actions.wait(world, cid, 24 * 60)
    assert world.state.minute == clock(1, 23)  # waiting stops when something happens here
    notices, stage, _ = actions.unfold(world, cid)
    assert stage == 0 and "watched the miller" in notices[0]
    assert any(p.id == "aldous" for p in actions.observe(world, cid).people)
    assert actions.mystery(world, cid)["clues"][0]["from"] == "the miller's night cart"
    assert actions.unfold(world, cid)[1] == 1
    assert actions.unfold(world, cid)[1] is None and world.state.running is None
    assert not any(p.id == "aldous" for p in actions.observe(world, cid).people)
    assert actions.due(world) is None  # once a night


def test_waiting_far_off_does_not_skip_harvest_night_and_the_player_is_told(world):
    cid = with_lantern(world)
    wait_until(world, cid, clock(8, 15))
    walk(world, cid, "top of the tower")
    actions.change(world, cid, "light the beacon")
    actions.wait(world, cid, 24 * 60)
    assert world.state.minute == clock(8, 18)
    assert "crier" in actions.unfold(world, cid)[0][0] and actions.unfold(world, cid)[0] == []  # told once
    assert actions.end_due(world) == ""  # still being decided
    wait_until(world, cid, clock(8, 21, 30))
    actions.unfold(world, cid)
    assert actions.end_due(world).startswith("The beacon burns")  # missed it


@pytest.mark.parametrize("deed,title", [("lead the captain to the grain under the tower", "The bargain"),
                                        ("tell the town who shut the Watchman in", "The truth told")])
def test_acting_during_the_night_changes_how_it_ends(world, deed, title):
    cid = lit_for_harvest(world)
    wait_until(world, cid, clock(8, 18))
    with pytest.raises(actions.ActionError):
        actions.change(world, cid, deed)  # not before the night has begun
    for _ in range(3):
        actions.unfold(world, cid)
    with pytest.raises(actions.ActionError, match="nothing to back that up"):
        actions.change(world, cid, deed)
    actions.learn(world, cid, "sacks")
    actions.learn(world, cid, "threemen")
    actions.change(world, cid, deed)
    assert actions.end_due(world) == ""  # the night is not over
    while world.state.running:
        actions.unfold(world, cid)
    assert actions.end_due(world).startswith(title)


async def test_the_scene_plays_a_stage_each_turn_with_people_speaking(world):
    cid = lit_for_harvest(world)
    wait_until(world, cid, clock(8, 17, 59))
    wait = json.dumps({"actions": [{"action": "wait", "target": "", "minutes": 1}]})
    teller, speaker = MockLLM(default="Look."), MockLLM(default="Home.")

    async def turn():
        return [e async for e in play_turn(world, cid, interpreter=MockLLM().script(wait), narrator=MockLLM(),
                                           speaker=speaker, teller=teller, text="wait")]

    events = await turn()
    assert {"speaker": "Isa Tanner"} in events and {"say": "Look."} in events
    assert "fire is burning" in "".join(e.get("t", "") for e in events)
    for _ in range(4):
        events = await turn()
    assert "The beacon burns" in "".join(e.get("t", "") for e in events) and world.state.ending is not None
    assert speaker.calls  # the miller and the sergeant


async def test_speech_in_a_scene_is_heard_by_all_answered_and_holds_the_scene(world):
    cid = lit_for_harvest(world)
    wait_until(world, cid, clock(8, 18))
    actions.unfold(world, cid)
    stage = world.state.running["stage"]
    talk = json.dumps({"actions": [{"action": "talk", "target": "everyone"}]})
    interp = MockLLM().script(talk, json.dumps({"who": ["Aldous Fenn", "Prior Benet"]}), json.dumps({"told": []}))
    teller, speaker = MockLLM(default="Hush."), MockLLM(default="A lie!")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=speaker,
                                         teller=teller, text="the miller hoards grain")]
    assert [e["speaker"] for e in events if "speaker" in e] == ["Aldous Fenn", "Prior Benet"]
    assert world.state.running["stage"] == stage  # it waits
    heard = teller.calls[0]["messages"][0]["content"]  # the second to answer has heard the player and the first
    assert "the miller hoards grain" in heard and "A lie!" in heard


def test_an_ending_leaves_the_world_changed_and_everyone_knows(world):
    from rpg import npc
    cid = lit_for_harvest(world)
    wait_until(world, cid, clock(8, 18))
    for _ in range(3):
        actions.unfold(world, cid)
    actions.learn(world, cid, "sacks")
    actions.change(world, cid, "lead the captain to the grain under the tower")
    while world.state.running:
        actions.unfold(world, cid)
    assert actions.end_due(world).startswith("The bargain")
    assert actions.stake_state(world, "grain") == "taken" and world.state.things["rooke"].at == ""
    assert "marched away without bloodshed" in npc.persona(world, cid, "hawise")
    assert "marched away without bloodshed" in npc.persona(world, cid, "wat")
    actions.wait(world, cid, 24 * 60)
    assert world.state.things["rooke"].at == ""  # gone for good


async def test_a_scene_moves_on_after_the_player_has_had_their_say_twice(world):
    cid = lit_for_harvest(world)
    wait_until(world, cid, clock(8, 18))
    actions.unfold(world, cid)
    talk = json.dumps({"actions": [{"action": "talk", "target": "everyone"}]})
    who = json.dumps({"who": ["Isa Tanner"]})

    async def say():
        interp = MockLLM().script(talk, who, json.dumps({"told": []}))
        return [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=MockLLM(),
                                           teller=MockLLM(), text="listen")]

    await say()
    assert world.state.running["stage"] == 0
    await say()
    assert world.state.running["stage"] == 1 and "turns" not in world.state.running

