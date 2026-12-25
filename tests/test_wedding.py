"""The wedding town: each way through it can be reached, and planting a thing can turn people."""

import asyncio
import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, deeds, needs, npc, overrides, record, sway, turn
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


def at_the_dovecote_with_the_hook(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "boathouse"
    w.commit(Event(type="took", character=c, data={"item": "boathook"}))
    w.state.characters[c].place = "dovecote"
    return w, c


def test_the_hook_put_to_the_nest_holes_reaches_for_what_is_up_there(tmp_path):
    w, c = at_the_dovecote_with_the_hook(tmp_path)
    used = [("use_on", "pigeons", "boathook")]
    holes = {"action": "break", "target": "nest holes", "uses": "long boathook"}
    tried = {"action": "attempt", "target": "use boathook to reach the high nest holes", "uses": "long boathook"}
    def read(line, step):
        return [(s["action"], s["target"], s["uses"]) for s in overrides.apply(w, c, line, [step])]

    assert read("use the boathook on the nest holes", holes) == used
    assert read("use hook on nest holes", tried) == used
    w.commit(Event(type="revealed", character=c, data={"items": ["dowrybox"], "minutes": 0}))
    take = {"action": "take", "target": "dowry box", "uses": "long boathook"}
    assert read("use hook to get dowry box", take) == [("use_on", "dowrybox", "boathook")]


def test_reaching_finds_the_box(tmp_path):
    w, c = at_the_dovecote_with_the_hook(tmp_path)
    read = json.dumps({"actions": [{"action": "break", "target": "nest holes", "uses": "long boathook"}]})

    async def go():
        kw = dict(interpreter=MockLLM(default=read), narrator=MockLLM(), speaker=MockLLM())
        return [e async for e in turn.play_turn(w, c, text="use the boathook on the nest holes", **kw)]
    asyncio.run(go())
    assert w.state.things["dowrybox"].hidden is None


def test_the_grass_can_be_looked_at_and_searching_a_box_searches_only_the_box(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "green"
    assert overrides.apply(w, c, "look over the tall grass", [{"action": "look", "target": ""}]) == \
        [{"action": "examine", "target": "long grass"}]
    assert actions.lying_in(w, c, "longgrass") == ["knife"]
    put(w, c, "dowrybox", "green")
    assert actions.lying_in(w, c, "dowrybox") == []
    _, found = actions.search(w, c, holder="dowrybox")
    assert not found and w.state.things["knife"].hidden is not None
    for _ in range(8):
        if actions.rummage(w, c, "longgrass")[1]:
            break
    assert w.state.things["knife"].hidden is None


def test_showing_is_not_giving_and_waiting_for_the_wedding_works(tmp_path):
    w, c = new(tmp_path)
    steps = [{"action": "give", "target": "sugar mouse", "to": "Ulf Reed"}, {"action": "talk", "target": "Ulf Reed"}]
    assert overrides.apply(w, c, "show him the sugar mouse and say to Ulf: look", steps) == steps[1:]
    assert actions.minutes_until(w, "wedding") == actions.minutes_until(w, "the wedding") is not None


def test_one_intention_does_not_erase_another(tmp_path):
    w, c = new(tmp_path)
    for target in ("constance", "wren"):
        w.commit(Event(type="intends", data={"person": "jessamy", "act": "confront", "target": target, "text": "x",
                                             "from": "Ash", "due": 9999}))
    assert [p["target"] for p in w.state.plans] == ["constance", "wren"]


def test_a_wrongdoer_is_kept_out_and_a_moved_box_dates_the_clue(tmp_path):
    w, c = new(tmp_path)
    w.commit(Event(type="stood", character=c, data={"to": 9, "news": ""}))
    w.state.characters[c].place = "green"
    assert actions.move(w, c, "kitchen").door
    w.commit(Event(type="learned", character=c, data={"clue": "roost"}))
    put(w, c, "dowrybox", "green")
    assert actions.mystery(w, c)["clues"][0]["truth"] == "over"


def test_a_worn_phrase_is_noticed(tmp_path):
    w, c = new(tmp_path)
    for said in ("Ask me when I'm hungry, Joe.", "No. Ask me when I'm hungry."):
        w.commit(Event(type="spoke", character=c, data={"person": "wren", "said": "hm", "reply": said, "minutes": 1}))
    assert any("hungry" in g for g in npc.worn(w, "wren"))


def test_every_reading_of_one_thing_on_another_goes_the_same_way(tmp_path):
    from rpg import use_on
    w, c = at_the_dovecote_with_the_hook(tmp_path)
    for action in sorted(use_on.READ_AS - {"burn", "light"}):  # fire nobody asked for is refused before this
        step = {"action": action, "target": "nest holes", "uses": "long boathook"}
        got = overrides.apply(w, c, "use the hook on the nest holes", [step])
        assert [(s["action"], s["target"]) for s in got] == [("use_on", "pigeons")], action
    lean = {"action": "put", "target": "long boathook", "where": "against", "other": "nest holes"}
    assert overrides.apply(w, c, "lean the hook against the nest holes", [lean]) == [lean]


def test_use_x_on_y_needs_no_reader(tmp_path):
    w, c = at_the_dovecote_with_the_hook(tmp_path)

    async def go():
        kw = dict(interpreter=MockLLM(default="not json"), narrator=MockLLM(), speaker=MockLLM())
        return [e async for e in turn.play_turn(w, c, text="use the hook on the nest holes", **kw)]
    asyncio.run(go())
    assert w.state.things["dowrybox"].at == f"character:{c}"


def test_nothing_is_broken_that_nobody_said_to_break(tmp_path):
    w, c = new(tmp_path)
    w.state.characters[c].place = "parlour"
    w.commit(Event(type="took", character=c, data={"item": "deskkey"}))
    misread = {"action": "break", "target": "little brass key"}
    assert overrides.apply(w, c, "unlock desk", [misread]) == \
        [{"action": "use_on", "target": "desk", "uses": "deskkey", "aim": "open"}]


def test_use_prybar_on_gate_keeps_which_is_which(tmp_path):
    from rpg import use_on
    w = World.create(tmp_path / "g.world", load_module(PACK.parent / "gallow_cross"))
    c = actions.join(w, "Ash", [])
    w.state.characters[c].place = "gaol"
    w.commit(Event(type="took", character=c, data={"item": "bar"}))
    step = use_on.plain(w, c, "use prybar on gate")
    assert overrides.apply(w, c, "use prybar on gate", step) == \
        [{"action": "use_on", "target": "cellgate", "uses": "bar", "aim": ""}]


def test_somebody_who_has_had_what_they_wanted_stops_being_told_to_want_it(tmp_path):
    from rpg import actions, npc
    from rpg.module import load_module
    from rpg.save import World
    w = World.create(tmp_path / "m.world", load_module("packs/otters_weir"))
    c = actions.join(w, "Rowan", [])
    assert npc.sheet(w, c, "wren").want.startswith("A sugar mouse")
    w.state.needs_met.update({"mouse": "done"} if isinstance(w.state.needs_met, dict) else {"mouse"})
    assert "have had it" in npc.sheet(w, c, "wren").want
