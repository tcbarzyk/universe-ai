"""Every module in packs/ must load and be playable."""

from pathlib import Path

import pytest

from rpg.lint import problems
from rpg.module import load_module

PACKS = sorted(p for p in (Path(__file__).parents[1] / "packs").iterdir() if (p / "module.toml").exists())


@pytest.mark.parametrize("pack", PACKS, ids=lambda p: p.name)
def test_every_module_is_playable(pack):
    assert problems(load_module(pack)) == []


def test_the_checks_notice_what_is_missing():
    m = load_module(PACKS[0].parent / "hollin_ford")
    m.goal.seen_in = []
    m.clues["sacks"].needs = ["pressed"]  # each now waits for the other
    text = " ".join(problems(m))
    assert "seen_in is empty" in text and "'pressed' can never be found" in text


def test_the_checks_notice_descriptions_that_will_go_out_of_date():
    m = load_module(PACKS[0].parent / "tally_office")
    m.items["rope"].description = "Two yards of rope lying on the woodpile."
    m.places["yard"].description = "A yard with a jug of cider in the corner."
    m.people["clerk"].description = "An old clerk with the office key round her neck."
    text = " ".join(problems(m))
    assert "'rope' says where it is" in text and "Place 'yard' names" in text and "Person 'clerk' is described" in text


def test_the_checks_notice_things_nobody_could_get_at():
    m = load_module(PACKS[0].parent / "tally_office")
    for item in m.items.values():
        item.abilities = []
    m.items["ledger"].high, m.items["shelf"].drops = True, []
    m.items["tag"].hidden = None
    m.people["clerk"].found = ""
    m.paths[0].aliases = []
    text = " ".join(problems(m))
    for said in ("kept `hidden`", "ability to cut", "out of reach", "Person 'clerk' is on something", "needs aliases"):
        assert said in text, said



def test_the_checks_notice_a_thing_that_is_only_words():
    m = load_module(PACKS[0].parent / "marguerite")
    for k in ("starting_lever", "engines"):
        del m.items[k]
    text = " ".join(problems(m))
    assert "start the engines" in text and "throw over the starting lever" in text
