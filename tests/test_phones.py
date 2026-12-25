import pytest

from rpg import actions, npc, overrides, phones
from rpg.lint import problems
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/switchboard"))
    return w, actions.join(w, "Rowan", [])


def test_the_test_place_is_sound():
    assert problems(load_module("packs/switchboard")) == []


def test_a_number_has_to_be_got_before_it_can_be_rung(town):
    w, c = town
    with pytest.raises(actions.ActionError, match="number"):
        phones.ring(w, c, "Mr. Lusk")
    actions.study(w, c, "card")
    assert phones.ring(w, c, "lusk")[-1].endswith("They answer.")
    assert phones.on_line(w, c).id == "lusk"


def test_no_telephone_no_call_and_leaving_it_ends_one(town):
    w, c = town
    phones.ring(w, c, "Dora")
    actions.move(w, c, "yard")
    assert phones.on_line(w, c) is None
    with pytest.raises(actions.ActionError, match="no telephone"):
        phones.ring(w, c, "Dora")
    actions.move(w, c, "office")
    assert phones.on_line(w, c) is None  # it does not pick up where it left off


def test_the_person_on_the_line_can_be_spoken_to_and_cannot_see_the_room(town):
    w, c = town
    phones.ring(w, c, "Dora")
    assert overrides.addressed(w, c, "Dora, are you busy") == "Dora Kettering"
    told = npc.persona(w, c, "dora")
    assert "on the telephone" in told and "Kettering's bakery" in told
    assert not any(p.id == "dora" for p in actions.observe(w, c).people)  # nothing can be handed to them


def test_each_end_of_the_line_hears_only_its_own_half(town):
    w, c = town
    actions.move(w, c, "yard")
    actions.move(w, c, "office")
    phones.ring(w, c, "Dora")
    actions.speak(w, c, "dora", "Who wants the red parcel?", "Lusk does.")
    phones.overheard(w, c, "dora", "Who wants the red parcel?", "Lusk does.")
    assert not any("red parcel" in s.text for s in w.state.held("col", "memory"))


def test_replaying_gives_the_same_call(town, tmp_path):
    w, c = town
    actions.study(w, c, "card")
    phones.ring(w, c, "lusk")
    again = World.load(tmp_path / "s.world")
    assert again.state.characters[c].call == "lusk" and "lusk" in again.state.characters[c].numbers


def test_somebody_spoken_to_hours_ago_is_told_how_long_it_has_been(town):
    w, c = town
    actions.move(w, c, "yard")
    actions.speak(w, c, "col", "Is it ready?", "Ten more minutes.")
    assert "ago" not in npc.persona(w, c, "col")
    actions.wait(w, c, 120)
    assert "2 hours ago" in npc.persona(w, c, "col")
    assert any(m.startswith("(2 hours ago)") for m in npc.sheet(w, c, "col").memories)  # what the scene writer reads


def test_a_call_rings_is_answered_and_the_caller_is_on_the_line(town):
    w, c = town
    assert phones.next_due(w, c) == 1100
    actions.wait(w, c, 20)
    assert phones.due(w, c) == ["The telephone is ringing."] and phones.plain(w, c, "pick up the phone")
    assert "Has my parcel come" in phones.answer(w, c)[-1]
    assert phones.on_line(w, c).id == "lusk" and phones.due(w, c) == []


def test_a_call_nobody_takes_is_a_message_that_can_be_played_and_is_kept(town, tmp_path):
    w, c = town
    actions.move(w, c, "yard")
    actions.wait(w, c, 30)
    assert phones.due(w, c) == []
    with pytest.raises(actions.ActionError):
        phones.play(w, c)
    actions.move(w, c, "office")
    assert "don't open it" in phones.play(w, c)[0]
    assert any(lead["kind"] == "message" for lead in actions.leads(w, c))
    assert World.load(tmp_path / "s.world").state.messages == w.state.messages


def test_left_to_ring_it_stops(town):
    w, c = town
    actions.wait(w, c, 20)
    phones.due(w, c)
    actions.wait(w, c, 15)
    assert phones.due(w, c) == ["The telephone stops ringing."] and len(w.state.messages) == 1


def test_an_order_placed_by_telephone_is_rung_through_when_ready(town):
    w, c = town
    phones.ring(w, c, "Dora")
    w.state.orders.append({"who": "dora", "by": c, "name": "loaf", "due": w.state.minute + 30, "place": "bakery",
                           "item": "", "phoned": True, "from": "office"})
    phones.hang_up(w, c)
    w.state.characters[c].calls_had.append("parcel")
    actions.wait(w, c, 31)
    assert phones.due(w, c) == ["The telephone is ringing."]
    assert "ready: loaf" in phones.answer(w, c)[-1]


def test_a_bare_time_is_the_next_time_the_clock_reads_it(town):
    w, c = town  # it is 18:00
    read = lambda text, until: overrides.apply(w, c, text, [{"action": "wait", "until": until}])[0]["until"]
    assert read("wait until 7", "07:00") == "19:00"
    assert read("wait till 8:15", "08:15") == "20:15"
    w.state.minute = 7 * 60
    assert read("wait until 8:15", "20:15") == "08:15"
    assert read("wait until 8pm", "20:00") == "20:00"
    assert read("wait until 8 tonight", "20:00") == "20:00"
