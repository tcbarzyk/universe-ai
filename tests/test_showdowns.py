from pathlib import Path

from rpg import actions
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "otters_weir"


def start(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    c = actions.join(w, "Rowan", [])
    w.state.characters[c].place = "kitchen"  # away from the green, so scenes run by the clock
    return w, c


def to(w, c, day, hour, minute=0):
    w.commit(Event(type="waited", character=c, data={"minutes": (day - 1) * 1440 + hour * 60 + minute - w.state.minute}))
    return actions.unfold(w, c)


def believes(w, who, about="", matter=""):
    w.commit(Event(type="believed", data={"person": who, "text": "so and so", "held": "believe", "about": about,
                                          "from": "Rowan", "backing": 0, "matter": matter, "harms": True}))


def journal(w, c, name="What is coming"):
    return [n["text"] for lead in actions.leads(w, c) if lead["name"] == name for n in lead["notes"]]


def test_the_journal_says_what_is_coming_and_when(tmp_path):
    w, c = start(tmp_path)
    assert journal(w, c) == ["The wedding is to be held on the green tomorrow at 12:00.",
                             "Supper for both families is on the green today at 19:00. What is said there will stick."][::-1]


def test_talk_of_trouble_puts_the_wedding_off_to_the_evening_once(tmp_path):
    w, c = start(tmp_path)
    believes(w, "jessamy", "lambert", "faithless")
    notices = to(w, c, 2, 8)[0]
    assert any("put the wedding off until six" in n for n in notices)
    assert any("18:00" in n for n in journal(w, c))
    to(w, c, 2, 12, 30)
    assert actions.end_due(w) == "" and w.state.ending is None and not actions.reschedule(w, c)
    to(w, c, 2, 18)
    to(w, c, 2, 19, 5)
    assert actions.end_due(w)


def test_nothing_said_and_the_wedding_is_at_noon(tmp_path):
    w, c = start(tmp_path)
    to(w, c, 2, 8)
    assert not w.state.times
    to(w, c, 2, 12)
    assert w.state.running["id"] == "noon"


def test_debts_coming_out_bring_it_on_that_same_night(tmp_path):
    w, c = start(tmp_path)
    w.state.stakes["debts"] = ["known", w.state.minute]
    assert any("at nine tonight" in n for n in to(w, c, 1, 15)[0])
    to(w, c, 1, 21)
    assert w.state.running["id"] == "noon"
    to(w, c, 1, 22, 5)
    assert actions.end_due(w)


def test_whoever_the_table_is_talked_against_carries_the_blame(tmp_path):
    w, c = start(tmp_path)
    to(w, c, 1, 19)
    believes(w, "ulf", "wren")
    notices = to(w, c, 1, 20, 31)[0]
    assert w.state.blamed == "wren" and any("blame fell on Wren" in n for n in notices)
    assert any("blame fell on Wren" in s for s in [w.state.news])


def test_barnaby_goes_after_the_one_blamed_and_without_the_knife_there_is_no_cake(tmp_path):
    w, c = start(tmp_path)
    to(w, c, 1, 19)
    believes(w, "ulf", "fenwick")
    to(w, c, 1, 20, 31)
    notices = to(w, c, 2, 9)[0]
    assert any("cornered Fenwick" in n for n in notices)
    assert w.state.things["fenwick"].at == "green" and w.state.things["barnaby"].at == "green"
    to(w, c, 2, 10, 1)
    assert actions.stake_state(w, "cake") == "none" and w.state.things["barnaby"].at == "kitchen"


def test_the_knife_returned_means_no_quarrel_and_a_cake(tmp_path):
    w, c = start(tmp_path)
    w.state.needs_met["knife"] = "gift"
    w.state.stakes["cake"] = ["finished", w.state.minute]
    to(w, c, 2, 9)
    assert not w.state.running


def test_the_ending_says_what_became_of_people(tmp_path):
    w, c = start(tmp_path)
    to(w, c, 1, 19)
    believes(w, "ulf", "wren")
    to(w, c, 1, 20, 31)
    to(w, c, 2, 9)
    to(w, c, 2, 10, 1)
    to(w, c, 2, 12)
    to(w, c, 2, 13, 5)
    said = actions.end_due(w)
    assert "Wren is still the one" in said and "There was no cake" in said


def test_a_wait_that_runs_past_a_scene_ends_it_there(tmp_path):
    w, c = start(tmp_path)
    w.state.characters[c].place = "green"
    to(w, c, 2, 9)
    assert w.state.running["id"] == "knife"
    w.commit(Event(type="waited", character=c, data={"minutes": 9 * 60}))
    assert actions.waited_out(w, c) and w.state.running is None
    assert actions.stake_state(w, "cake") == "none"
