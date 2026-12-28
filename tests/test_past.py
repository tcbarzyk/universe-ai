"""SPOILERS for Station Nine. Who was where before the story opened is one table, and everybody answers from it."""

from pathlib import Path

import pytest

from rpg import actions, lint, past, writer
from rpg.module import Claim, Was, load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "station_nine"


@pytest.fixture
def town():
    return load_module(PACK)


@pytest.fixture
def game(tmp_path, town):
    w = World.create(tmp_path / "w.world", town, seed="s")
    return w, actions.join(w, "Jo")


def test_everybody_is_somewhere_at_every_moment(town):
    table = past.grid(town, step=5)
    assert len(table) > 100 and not any("-" in row for row in table)
    assert past.problems(town) == []


def test_a_missing_row_and_a_late_start_are_holes(town):
    town.past["lorna"] = town.past["lorna"][1:]
    assert any("'lorna'" in x and "hole" in x for x in lint.problems(town))
    del town.past["yusuf"]
    assert any("no row for 'yusuf'" in x for x in lint.problems(town))


def test_a_cover_story_somebody_awake_would_see_through_is_found(town):
    row = town.past["desmond"]  # up late by the hatch, on the way from the kitchen to the beds
    row[1] = Was(at=row[1].at, place="mess", doing="reading")
    assert any("'tully'" in x and "'desmond'" in x and "walked through" in x for x in past.problems(town))
    row[1] = Was(at=row[1].at, place="mess", doing="reading", notices=False)
    assert past.problems(town) == []
    row[1] = Was(at=row[1].at, place="kitchen", doing="reading")
    assert any("was with them in 'kitchen'" in x for x in past.problems(town))


def test_who_was_with_whom_is_worked_out_from_both_rows(game):
    w, _ = game
    halvard, desmond = "\n".join(past.lines(w, "halvard")), "\n".join(past.lines(w, "desmond"))
    assert "in the garage, sitting with the tractor. You were alone" in halvard
    assert "With you: Desmond Achebe" in halvard and "With you: Halvard Moe" in desmond
    assert "Jo" in halvard and "{player}" not in halvard


def test_a_cover_story_is_told_until_they_own_up(game):
    w, c = game
    before = "\n".join(past.lines(w, "tully"))
    assert "Monday 10 pm to Tuesday 5:30 am: in the bunkroom, asleep" in before
    assert "knocked" not in before and "fuse" not in before
    assert "holding the back door" not in "".join("".join(past.lines(w, p)) for p in w.module.people)  # nor does anybody else know
    actions.learn(w, c, "tully_knock")
    after = "\n".join(past.lines(w, "tully"))
    assert "holding the back door shut" in after and "fuse" not in after  # he has not owned up to that


def test_the_table_reaches_whoever_is_asked_and_only_for_such_questions(game):
    w, c = game
    asked = writer.brief(w, c, "say to Lorna Cade: Where were you on Monday night?", [], [], "lorna", [])
    assert "WHERE Lorna Cade WAS" in asked and asked.index("WHERE Lorna Cade WAS") < asked.index("AND NOW")
    assert "WHERE Lorna" not in writer.brief(w, c, "say to Lorna Cade: Nice glasses.", [], [], "lorna", [])


def test_the_game_carries_the_table_on(game, tmp_path):
    w, c = game
    while w.state.running:
        actions.unfold(w, c)
    actions.wait(w, c, 240)
    now = past.since(w, "desmond")
    assert now[-1].endswith(w.module.places[w.state.things["desmond"].at].name.replace("The ", "the "))
    assert "surgery" in " ".join(now) and "until now" in now[-1]
    assert World.load(tmp_path / "w.world").state.been == w.state.been  # replayed, it is the same


def test_other_towns_need_no_table():
    town = load_module(PACK.parent / "sallow")
    assert past.problems(town) == [] and past.grid(town) == []
    assert Claim(place="x", doing="y").until == ""
