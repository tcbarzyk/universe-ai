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
