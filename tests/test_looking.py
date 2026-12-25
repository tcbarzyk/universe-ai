"""Any deliberate look is a search (D-054)."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, writer
from rpg.module import load_module
from rpg.save import World
from rpg.turn import CLOSEUP, play_turn

PACKS = Path(__file__).parent.parent / "packs"


@pytest.fixture
def studio(tmp_path):
    w = World.create(tmp_path / "n.world", load_module(PACKS / "night_shift"), seed="t")
    c = actions.join(w, "Sam", [])
    w.state.characters[c].place = "studio"
    return w, c


async def say(w, c, line, action, target=""):
    reader = MockLLM(default=json.dumps({"actions": [{"action": action, "target": target}]}))
    return [e async for e in play_turn(w, c, text=line, interpreter=reader, narrator=MockLLM(), speaker=MockLLM())]


@pytest.mark.parametrize("line,action,target", [
    ("look around", "look", ""), ("I look at the room", "examine", "the room"), ("look at studio a", "examine", "Studio A"),
    ("look for blood on the window frame", "examine", "window frame"), ("search", "search", "")])
async def test_every_deliberate_look_searches_and_takes_ten_minutes(studio, line, action, target):
    w, c = studio
    before = w.state.minute
    await say(w, c, line, action, target)
    assert any(r["what"] == "search carefully" for r in w.state.rolls), line
    assert w.state.minute - before >= actions.SEARCH


async def test_asking_where_you_are_is_only_looking(studio):
    w, c = studio
    await say(w, c, "where am I?", "look")
    assert not w.state.rolls


def test_something_tucked_away_needs_its_place_looked_in(studio, monkeypatch):
    w, c = studio
    w.state.characters[c].place = "lobby"
    monkeypatch.setattr(w.module.items["cardigan"], "tucked", True)
    monkeypatch.setattr(actions, "_roll", lambda *a, **k: {"total": 12})
    assert "cardigan" not in [t.id for t in actions.search(w, c)[1]] and actions.overlooked(w, c)
    assert "cardigan" in [t.id for t in actions.search(w, c, holder="lost_box")[1]]


def test_a_description_never_claims_there_is_nothing_left():
    assert "Never say or suggest that there is nothing more to find" in CLOSEUP


@pytest.mark.parametrize("town", sorted(p.name for p in PACKS.iterdir() if (p / "module.toml").exists()))
def test_every_hidden_thing_has_a_spot(town):
    m = load_module(PACKS / town)
    for key, item in m.items.items():
        if item.hidden is not None:
            assert item.lies or item.within or any(key in o.inside for o in m.items.values()), key


def test_who_knows_a_spot_is_told_it(studio):
    w, c = studio
    assert "the tape marked L was in the tape rack in Studio A" in npc.known_spots(w, "ines")
    assert npc.known_spots(w, "lorraine") == ""
    assert "tape rack" in writer._person(w, c, "ines", True)


def test_the_tape_takes_looking_in_the_rack(studio, monkeypatch):
    w, c = studio
    monkeypatch.setattr(actions, "_roll", lambda *a, **k: {"total": 12})
    assert "tape_l" not in [t.id for t in actions.search(w, c)[1]] and actions.overlooked(w, c)
    assert "tape_l" in [t.id for t in actions.search(w, c, holder="taperack")[1]]
