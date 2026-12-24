"""The wedding town: each way through it can be reached, and planting a thing can turn people."""

import asyncio
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, needs, sway, turn
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "otters_weir"


def new(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    return w, actions.join(w, "Ash", [])


def play(w, c, direct):
    async def go():
        kw = dict(interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM())
        return [e async for e in turn.play_turn(w, c, direct=direct, **kw)]
    return asyncio.run(go())


def put(w, c, item, place):
    w.state.characters[c].place = place
    w.commit(Event(type="took", character=c, data={"item": item}))
    w.commit(Event(type="dropped", character=c, data={"item": item}))


def until_over(w, c):
    for _ in range(12):
        if w.state.ending is not None:
            break
        w.state.characters[c].place = "green"
        play(w, c, {"action": "wait", "minutes": 720})
    return w.module.endings[w.state.ending].title


def test_left_alone_the_table_is_empty(tmp_path):
    w, c = new(tmp_path)
    assert until_over(w, c) == "The empty table"


def test_the_box_planted_on_the_grandmother_ends_the_wedding(tmp_path):
    w, c = new(tmp_path)
    put(w, c, "dowrybox", "parlour")
    w.state.characters[c].place = "green"  # you walk off; Ulf is brought to the parlour
    w.state.things["ulf"].at = "parlour"
    w.state.things["dowrybox"].hidden = None
    sway.noticing(w, c, len(w.history()))
    assert any(b["about"] == "constance" and b["matter"] == "cheat" for b in w.state.beliefs["ulf"])
    assert "ulf_cheated" in w.state.pending, w.state.pending
    assert until_over(w, c) == "War on the river"


def test_handing_the_box_back_changes_where_things_stand(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "boathouse"
    w.commit(Event(type="took", character=c, data={"item": "dowrybox"}))
    needs.settle(w, c, "dowry")
    assert w.state.stakes["dowry"][0] == "returned"
    assert until_over(w, c) == "Paid in pearls"


def test_the_couple_can_be_rowed_away_only_together(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "jetty"
    w.commit(Event(type="took", character=c, data={"item": "oar"}))
    deed = "row Jessamy and Lambert across the river and away"
    try:
        actions.change(w, c, deed)
        raise AssertionError("went without them")
    except actions.ActionError as e:
        assert "isn't here" in str(e)
    w.state.things["jessamy"].at = w.state.things["lambert"].at = "jetty"
    for _ in range(3):
        try:
            actions.change(w, c, deed)
        except actions.ActionError as e:
            if "y/n" not in str(e):
                raise
        if w.state.stakes["wedding"][0] == "eloped":
            break
    assert w.state.stakes["wedding"][0] == "eloped"


def test_nobody_opens_her_desk_while_she_looks_on(tmp_path):
    from rpg import craft
    w, c = new(tmp_path)
    w.state.characters[c].place = "parlour"
    w.commit(Event(type="took", character=c, data={"item": "deskkey"}))

    def unlock():
        return asyncio.run(craft.use(w, c, "writing desk", "opens", "", MockLLM()))
    try:
        unlock()
        raise AssertionError("she let you")
    except actions.ActionError as e:
        assert "watching" in str(e)
    w.state.things["constance"].at = "green"
    unlock()
    assert "desk" in w.state.opened


def test_being_cornered_never_sets_off_something_else(tmp_path):
    w, c = new(tmp_path)
    assert sway.admission(w, c, "constance") == ("", "")
