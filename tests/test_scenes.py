import asyncio
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, turn
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "otters_weir"
SUPPER = 19 * 60


def at_supper(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    c = actions.join(w, "Rowan", [])
    w.commit(Event(type="waited", character=c, data={"minutes": SUPPER - w.state.minute}))
    return w, c


def do(w, c, action, **more):
    async def go():
        kw = dict(interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM(default="Well."))
        return [e async for e in turn.play_turn(w, c, direct={"action": action, **more}, **kw)]
    events = asyncio.run(go())
    return " ".join(e.get("t") or e.get("notice") or "" for e in events)


def test_you_can_leave_supper_rob_the_empty_parlour_and_come_back_to_it(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.characters[c].place = "green"
    do(w, c, "wait", minutes=1)
    assert w.state.running["id"] == "supper"
    assert "goes on without you" in do(w, c, "move", target="parlour")
    assert w.state.running and w.state.things["constance"].at == "green"  # still at the table
    back = do(w, c, "move", target="green")
    now = w.module.happenings["supper"].stages[w.state.running["stage"]].now
    assert now in back and actions.observe(w, c).going_on == now


def test_supper_is_held_without_you_and_ends_by_the_clock(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.characters[c].place = "kitchen"
    assert "supper for both families is starting" in do(w, c, "wait", minutes=1)
    assert w.state.things["constance"].at == "green"
    do(w, c, "wait", minutes=120)
    assert w.state.running is None and w.state.things["constance"].at == "parlour"


def test_someone_talked_into_leaving_stays_away_but_not_from_the_wedding(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.errands["constance"] = ["parlour", w.state.minute + 60, "parlour"]
    w.commit(Event(type="staged", data={"id": "supper", "key": "supper@1", "stage": 0, "away": True}))
    assert w.state.things["constance"].at == "parlour" and w.state.things["ulf"].at == "green"
    w.commit(Event(type="finished", data={"key": "supper@1", "leaves": {}}))
    w.commit(Event(type="staged", data={"id": "noon", "key": "noon@2", "stage": 0, "away": True}))
    assert w.state.things["constance"].at == "green"
