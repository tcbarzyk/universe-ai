"""The wedding town: each way through it can be reached, and planting a thing can turn people."""

import asyncio
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, deeds, needs, record, sway, turn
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


def test_guests_go_home_after_supper(tmp_path):
    w, c = new(tmp_path)
    w.commit(Event(type="staged", data={"id": "supper", "key": "supper@1", "stage": 0}))
    w.commit(Event(type="finished", data={"key": "supper@1", "leaves": w.module.happenings["supper"].leaves}))
    w.commit(Event(type="waited", character=c, data={"minutes": 600}))
    assert w.state.things["constance"].at == "parlour" and w.state.things["ulf"].at == "boathouse"


def test_putting_something_down_needs_nowhere_to_put_it(tmp_path):
    from rpg import overrides
    w, c = new(tmp_path)
    w.state.characters[c].place = "stables"
    w.commit(Event(type="took", character=c, data={"item": "ladder"}))
    for line in ("put ladder down", "put down ladder", "put the short ladder down on the ground", "put ladder on ground"):
        assert overrides.apply(w, c, line, [{"action": "attempt", "target": "x"}]) == \
            [{"action": "drop", "target": "short ladder"}], line
    kept = [{"action": "attempt", "target": "x"}]
    assert overrides.apply(w, c, "put ladder under the tree", kept) == kept
    assert overrides.consumes("eat the pie") and not overrides.consumes("use the boathook on the nest holes")


def test_fetching_a_stuck_thing_is_not_theft_and_the_green_is_nobodys(tmp_path):
    from rpg import deeds
    w, c = new(tmp_path)
    w.commit(Event(type="fell", character=c, data={"item": "veil"}))
    _, wrong = asyncio.run(deeds.take(w, c, "wedding veil", MockLLM()))
    assert not wrong
    assert sway._home(w, "green", "jessamy") == ""
    assert sway._home(w, "parlour", "ulf") == "constance"


def test_looking_from_up_there_finds_the_box(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "dovecote"
    w.commit(Event(type="took", character=c, data={"item": "ladder"}))
    w.commit(Event(type="dropped", character=c, data={"item": "ladder"}))
    w.commit(Event(type="mounted", character=c, data={"on": "ladder"}))
    play(w, c, {"action": "examine", "target": "nest holes"})
    assert w.state.things["dowrybox"].hidden is None


def test_using_a_long_thing_on_the_nest_holes_is_not_using_them_up(tmp_path):
    from rpg import resolver
    w, c = new(tmp_path)
    w.state.characters[c].place = "boathouse"
    w.commit(Event(type="took", character=c, data={"item": "boathook"}))
    w.state.characters[c].place = "dovecote"
    step = {"action": "use_up", "target": "nest holes", "uses": "long boathook"}
    out = asyncio.run(resolver.act(w, c, step, "use the boathook on the nest holes", MockLLM()))
    assert w.state.things["dowrybox"].hidden is None, out.facts


def test_those_at_a_scene_remember_it_and_what_the_player_did(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "green"
    w.commit(Event(type="staged", data={"id": "noon", "key": "noon@2", "stage": 0}))
    actions.record(w, 'Ash said or did, for all to see: "I dance wildly"', turn=True)
    there = [p for p in ("lambert", "jessamy") if w.state.things[p].at == "green"]
    assert there
    w.commit(Event(type="finished", data={"key": "noon@2", "leaves": {}, "present": there}))
    for pid in there:
        assert any("I dance wildly" in f for f in record.lately(w.state, pid)), pid


def test_a_blow_is_remembered_by_whoever_saw_it(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "kitchen"
    w.state.things["wren"].at = "kitchen"
    deeds.strike(w, c, "barnaby")
    assert any("Barnaby Stitch with your own eyes" in f for f in record.lately(w.state, "wren"))
    assert any(f.startswith("Ash ") and " you" in f for f in record.lately(w.state, "barnaby"))
    assert not any("Barnaby" in f for f in record.lately(w.state, "lambert"))


def test_an_ending_is_news_to_everyone(tmp_path):
    w, c = new(tmp_path)
    w.commit(Event(type="ended", data={"ending": 1}))
    assert "married" in w.state.news
