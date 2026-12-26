"""Asking somebody to break or force a thing for you: the same rules as for you, and an honest no otherwise."""

import pytest

from rpg import actions, tasks
from rpg.module import load_module
from rpg.save import World

BREAK = [{"do": "break", "thing": "bricked doorway", "what": "", "to": "", "place": ""}]


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/sallow"))
    cid = actions.join(w, "Joe", [])
    w.state.characters[cid].place = w.state.things["nell"].at = "lane"
    w.state.minute, w.state.running = 700, None  # past the morning's scene, which keeps people where they are
    return w, cid


def run(w, cid, steps):
    done, words = tasks.check(w, cid, "nell", steps)
    assert done, words
    tasks.start(w, cid, "nell", done, words)
    seen = []
    for _ in range(8):
        seen += tasks.run(w, cid)
        w.state.minute += 5
    return words, seen


def test_she_breaks_through_with_the_bar_she_has_on_her(town):
    w, c = town
    words, _ = run(w, c, BREAK)
    assert "break the bricked doorway" in words
    assert "with the short crowbar" in words and "party_wall" in w.state.broken


def test_what_you_lend_comes_back(town):
    w, c = town
    w.state.things["spade"].at = f"character:{c}"
    w.state.things["crowbar"].at = "hut"
    words, _ = run(w, c, BREAK)
    assert "give you back the peat spade" in words
    assert "party_wall" in w.state.broken and w.state.things["spade"].at == f"character:{c}"


@pytest.mark.parametrize("thing,why", [("yard pump", "cannot see any way"), ("till drawer", "belongs to Arthur")])
def test_an_honest_no(town, thing, why):
    w, c = town
    done, words = tasks.check(w, c, "nell", [{**BREAK[0], "thing": thing}])
    assert done is None and why in words


def test_nothing_to_do_it_with(town):
    w, c = town
    w.state.things["spade"].at = w.state.things["crowbar"].at = "hut"
    done, words = tasks.check(w, c, "nell", BREAK)
    assert done is None and "nothing that would do it" in words


def test_work_nobody_can_do_for_you(town):
    w, c = town
    assert tasks.check(w, c, "nell", [])[1] == "have no way of doing that"


def test_going_through_to_the_far_side_is_not_a_step_of_its_own(town):
    w, c = town
    done, words = tasks.check(w, c, "nell", [{"do": "go", "place": "The Ashbys' cellar"}, *BREAK])
    assert done and "go to the Ashbys" not in words


def test_a_no_binds_nobody():
    from rpg import sway
    assert sway.turned_down(f"{sway.NOT_DOING}break it.") and sway.turned_down(f"{sway.CANNOT}you cannot.")
    assert not sway.turned_down("You believe this: it was Ned.")


def test_nobody_is_sent_through_a_shut_way(town):
    from rpg import favours
    w, c = town
    assert favours.can(w, c, "nell", "go", "The Ashbys' cellar")[0] is None
    done, words = tasks.check(w, c, "nell", [{"do": "go", "place": "The Ashbys' cellar"}])
    assert done is None and "cannot get to" in words
    assert favours.can(w, c, "nell", "go", "pub")[0] or favours.can(w, c, "nell", "go", "chapel")[0]
    w.state.broken.append("party_wall")
    assert favours.can(w, c, "nell", "go", "The Ashbys' cellar")[0]


@pytest.mark.parametrize("told", ["The Ashbys' cellar", "Edith's cellar"])
def test_told_where_it_is_they_stop_on_their_own_side_of_the_wall(town, told):
    import asyncio

    from orchestrator.llm import MockLLM
    from rpg import agency
    w, c = town
    asyncio.run(agency.told_where(w, c, "nell", "your ring is there", MockLLM(default=f'{{"place": "{told}", "about": true}}')))
    assert [p["at"] for p in w.state.plans if p["who"] == "nell"] == ["cellar"]
