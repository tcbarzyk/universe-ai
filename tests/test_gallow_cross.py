"""Scenes that move people and keep a figure unrecognised, and that the town's story can be finished. SPOILERS."""

from pathlib import Path

from rpg import actions, needs, sway, turn
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "gallow_cross"


def new(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    w = World.create(tmp_path / "g.world", load_module(PACK))
    return w, actions.join(w, "Ash", [])


def go(w, c, place, at=None):
    w.commit(Event(type="moved", character=c, data={"to": place, "minutes": 0}))
    if at is not None:
        w.commit(Event(type="waited", character=c, data={"minutes": at - w.state.minute}))


def test_a_stranger_in_a_scene_is_unnamed_until_approached_and_then_leaves(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "lane", at=1260)
    actions.unfold(w, c)
    seen = [p.name for p in actions.observe(w, c).people]
    assert "cloaked figure" in seen and "Aveline Crouch" not in seen
    notes = actions.unmask(w, c, "the figure")
    assert "Aveline Crouch" in notes[0] and notes[1].startswith("Clue:")
    assert "Aveline Crouch" in [p.name for p in actions.observe(w, c).people]
    while w.state.running:
        actions.unfold(w, c)
    assert w.state.things["aveline"].at == "church"
    assert "Aveline Crouch" not in [p.name for p in actions.observe(w, c).people]


def test_freeing_him_needs_the_gate_open_and_nobody_watching(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    deed = "escape with Nye: get him out of the gaol and away"
    for setup, why in ((None, "shut"), (Event(type="opened", character=c, data={"item": "cellgate"}), "watching")):
        if setup:
            w.commit(setup)
        try:
            actions.change(w, c, deed)
            raise AssertionError("should not have worked")
        except actions.Unbacked as e:
            assert why in str(e)
    w.commit(Event(type="waited", character=c, data={"minutes": 1320 - w.state.minute}))  # ten at night
    try:
        actions.change(w, c, deed)
        raise AssertionError("should have asked first")
    except actions.ActionError as e:
        assert "(y/n)" in str(e)
    for _ in range(20):
        if w.state.stakes["nye"][0] == "fled":
            break
        actions.change(w, c, deed)
        w.commit(Event(type="waited", character=c, data={"minutes": 1}))
    assert w.state.stakes["nye"][0] == "fled" and "nye" in w.state.gone


def test_a_phrase_holding_a_name_is_not_a_call_to_someone_absent(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    assert turn._absent(w, c, "come on nye, lets go") == ""
    assert turn._absent(w, c, "aveline has admitted it, he was framed") == ""
    assert turn._absent(w, c, "aveline, did you do it?") == "Aveline Crouch"


def test_every_ending_can_be_reached(tmp_path):
    m = load_module(PACK)
    states = [{}, {"nye": "cleared", "plate": "sold"}, {"nye": "cleared"}, {"nye": "fled"}, {"nye": "respited"},
              {"gallows": "down"}]
    titles = set()
    for i, want in enumerate(states):
        w, c = new(tmp_path / str(i))
        for stake, to in want.items():
            w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": ""}))
        titles.add(actions._decide(w).split(".")[0])
    assert titles == {e.title for e in m.endings}


def test_the_priest_and_the_reeve_can_be_moved(tmp_path):
    w, c = new(tmp_path)
    assert sway.stir(w, "odo", "copies")
    w.commit(Event(type="waited", character=c, data={"minutes": 60}))
    assert sway.moves_due(w) == [("odo_confesses", True)]
    assert w.state.stakes["nye"][0] == "cleared" and w.state.stakes["plate"][0] == "sold"


def test_once_he_is_cleared_nobody_speaks_as_if_he_were_not(tmp_path):
    w, c = new(tmp_path)
    assert any("hang him at dawn" in x for x in actions.stands(w, "reeve"))
    assert any("hangs at dawn" in x for x in actions.common_talk(w))
    w.commit(Event(type="changed", character=c, data={"stake": "nye", "to": "cleared", "news": "He is cleared."}))
    assert not any("hang him at dawn" in x for x in actions.stands(w, "reeve"))
    assert not any("hangs at dawn" in x for x in actions.common_talk(w))
    go(w, c, "gaol")
    w.commit(Event(type="opened", character=c, data={"item": "cellgate"}))
    assert actions.deeds_here(w, c) == []  # there is no longer a jailbreak to make
    assert actions.mystery(w, c)["clues"][0]["from"] == "word in town"


def test_what_someone_has_admitted_stays_admitted(tmp_path):
    w, c = new(tmp_path)
    actions.learn(w, c, "confession")
    assert any("do not deny" in x for x in actions.stands(w, "aveline"))


def test_a_locked_in_man_goes_nowhere(tmp_path):
    w, c = new(tmp_path)
    assert actions.confined(w, "nye")
    w.commit(Event(type="intends", data={"person": "nye", "act": "confront", "target": "odo", "text": "x", "from": "Ash",
                                         "now": True, "due": w.state.minute, "matter": ""}))
    w.commit(Event(type="waited", character=c, data={"minutes": 5}))
    assert sway.act_due(w) == [] and w.state.things["nye"].at == "gaol"
    w.commit(Event(type="opened", character=c, data={"item": "cellgate"}))
    assert not actions.confined(w, "nye") and sway.act_due(w)


def test_the_daybook_can_be_read_and_the_bell_can_go_on_the_goose(tmp_path):
    w, c = new(tmp_path)
    assert "9 lb tin" in actions.writing(w, "daybook")
    go(w, c, "lane")
    w.commit(Event(type="took", character=c, data={"item": "bell"}))
    w.commit(Event(type="placed", character=c, data={"item": "bell", "where": "on", "other": "goose"}))
    needs.come_about(w, c)
    assert "bell" in w.state.needs_met


def test_a_hatch_that_only_sticks_is_pushed_open_on_the_way_through(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "lane")
    actions.move(w, c, "loft")
    assert w.state.characters[c].place == "loft" and "hatch" in w.state.opened
