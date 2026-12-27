import asyncio
import json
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
    assert "carry on at the green without you" in do(w, c, "move", target="parlour")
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


def ask(w, c, line, steps, reply):
    read = MockLLM().script(json.dumps({"actions": steps}), json.dumps({"who": ["Ulf Reed"]}), json.dumps({"told": []}))

    async def go():
        return [e async for e in turn.play_turn(w, c, text=line, interpreter=read, narrator=MockLLM(),
                                                speaker=MockLLM(default=reply), teller=MockLLM(default=reply))]
    return asyncio.run(go())


def test_everyone_at_the_table_hears_both_the_question_and_the_answer(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.characters[c].place = "green"
    do(w, c, "wait", minutes=1)
    ask(w, c, "what did you do with the box", [{"action": "talk", "target": "Ulf"}], 'Ulf says, "I never had it."')
    wren = w.state.held("wren", "memory")[-1].text
    assert "what did you do with the box" in wren and "I never had it" in wren


def test_putting_something_down_while_you_talk_puts_it_down(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.characters[c].place = "green"
    do(w, c, "wait", minutes=1)
    w.commit(Event(type="took", character=c, data={"item": "poker"}))
    ask(w, c, "say hello and put the rake down",
        [{"action": "talk", "target": "Ulf"}, {"action": "drop", "target": "oven rake"}], '"Hello."')
    assert w.state.things["poker"].at == "green"


def test_a_broken_thing_is_not_described_as_whole(tmp_path):
    w, c = at_supper(tmp_path)
    w.commit(Event(type="broke", character=c, data={"item": "cake", "burnt": False}))
    w.state.characters[c].place = "kitchen"
    said = next(i.description for i in actions.observe(w, c).items if i.id == "cake")
    assert said == "What is left of the wedding cake. It has been broken."


def test_putting_something_on_the_place_you_are_in_puts_it_down(tmp_path):
    w, c = at_supper(tmp_path)
    w.state.characters[c].place = "green"
    do(w, c, "wait", minutes=1)
    w.commit(Event(type="took", character=c, data={"item": "poker"}))
    ask(w, c, "put the oven rake down on the green",
        [{"action": "put", "target": "oven rake", "where": "on", "other": "the green"}], '"Well."')
    assert w.state.things["poker"].at == "green"


def test_a_scene_you_saw_to_its_end_does_not_hold_people_once_you_leave(tmp_path):
    w, c = at_supper(tmp_path)
    supper = w.module.happenings["supper"]
    w.state.characters[c].place = supper.at
    actions.unfold(w, c)
    while actions.still_to_come(w):
        actions.unfold(w, c)
    w.state.characters[c].place = "parlour"
    actions.unfold(w, c)
    assert bool(w.state.running) == (supper.stays or supper.final or bool(supper.closes))  # only a gathering goes on
