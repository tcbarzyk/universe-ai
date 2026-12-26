"""Daily schedules: where people are, what they are doing, waiting for them. MockLLM only."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


def names(world, cid):
    return [p.name for p in actions.observe(world, cid).people]


def test_the_clock_decides_where_people_are_and_replay_agrees(tmp_path):
    w = World.create(tmp_path / "a.world", load_module(PACK))
    cid = actions.join(w, "Ada")
    actions.move(w, cid, "smithy")
    assert {"Wat", "Osric"} <= set(names(w, cid))
    actions.wait(w, cid, 4 * 60)  # just past noon
    assert "Wat" not in names(w, cid) and w.state.things["wat"].at == "kettle"
    where = w.state.things["wat"].at
    w.close()
    again = World.load(tmp_path / "a.world")
    assert again.state.things["wat"].at == where
    again.close()


def test_the_person_and_the_voice_know_what_they_are_doing(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    scene = actions.observe(world, cid)
    assert "wat" in scene.busy and "Right now: working the bellows." in next(p for p in scene.people if p.id == "wat").description
    prompt = npc.persona(world, cid, "wat")
    assert "You are busy" in prompt and "from 12:00, bolting down his dinner at" in prompt


def test_waiting_until_someone_is_free(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    name, minutes, where = actions.wait_for(world, cid, "wat")
    assert name == "Wat" and minutes > 0 and "Kettle" in where and world.state.minute % 1440 == 12 * 60
    with pytest.raises(actions.ActionError, match="free now"):
        actions.wait_for(world, cid, "wat")


def test_pressing_a_busy_person_costs_regard_once(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    notes = [actions.speak(world, cid, "wat", f"question {i}", "Busy.") for i in range(5)]
    assert [bool(n) for n in notes] == [False, False, True, False, False]
    assert world.state.regard_of("wat", cid) == -1


def test_waking_someone_is_resented_and_free_people_do_not_mind(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    actions.wait(world, cid, 15 * 60)  # 23:00 or so
    assert actions.speak(world, cid, "osric", "wake up", "What?")
    assert world.state.regard_of("osric", cid) == -1


async def test_you_see_people_leave_while_you_stand_there(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    interp = MockLLM().script(json.dumps({"actions": [{"action": "wait", "target": "", "minutes": 240}]}))
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=MockLLM(), text="wait")]
    assert {"notice": "Wat goes to the Kettle."} in events


def test_schedules_must_be_in_order_and_point_at_real_places():
    import tomllib
    from rpg.module import ModuleDef
    d = tomllib.loads((PACK / "module.toml").read_text())
    d["people"]["wat"]["schedule"].reverse()
    with pytest.raises(ValueError, match="out of order"):
        ModuleDef.model_validate(d)


def test_clock_times_are_worked_out_by_code(world):
    cid = actions.join(world, "Ada")  # 08:00
    assert actions.minutes_until(world, "noon") == 240 and actions.minutes_until(world, "14:30") == 390
    assert actions.minutes_until(world, "midnight") == 960 and actions.minutes_until(world, "08:00") == 1440
    assert actions.minutes_until(world, "Wat") is None and actions.minutes_until(world, "") is None


@pytest.mark.parametrize("step", [{"until": "noon", "minutes": 720, "target": ""}, {"target": "noon"}, {"target": "", "until": "12:00"}])
async def test_waiting_until_noon_ignores_the_models_arithmetic(world, step):
    cid = actions.join(world, "Ada")
    interp = MockLLM().script(json.dumps({"actions": [{"action": "wait", **step}]}))
    async for _ in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=MockLLM(), text="wait until noon"):
        pass
    assert world.state.minute == 12 * 60
