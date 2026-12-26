"""Denials come out only when pushed, and someone looking for a person goes when told where."""

import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, agency, npc
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "night_shift"


def game(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    return w, actions.join(w, "Joe")


async def test_a_passing_word_does_not_draw_out_a_denial(tmp_path):
    w, c = game(tmp_path)
    nothing = MockLLM(default=json.dumps({"subject": ""}))
    assert await npc.asked_about(w, c, "dot", "what happened to Rex?", nothing) is None
    pushed = MockLLM(default=json.dumps({"subject": "d_never"}))
    assert await npc.asked_about(w, c, "dot", "did you touch that desk?", pushed) == "d_never"


async def test_told_where_they_are_benny_goes(tmp_path):
    w, c = game(tmp_path)
    judge = MockLLM(default=json.dumps({"place": "Studio B"}))
    assert "Lorraine" in await agency.told_where(w, c, "benny", "your mum is in studio b", judge)
    w.state.minute += 30
    agency.arrive(w, c)
    assert w.state.things["benny"].at == "corridor"  # the door is shut: as far as that
    assert not [p for p in w.state.plans if p["do"] == "find"]


async def test_nobody_sets_off_unless_told_where(tmp_path):
    w, c = game(tmp_path)
    judge = MockLLM(default=json.dumps({"place": ""}))
    assert not await agency.told_where(w, c, "benny", "stay calm", judge) and not w.state.plans
    assert not await agency.told_where(w, c, "dot", "she is in studio b", judge)


async def test_told_where_a_thing_is_they_go_and_take_it_up(tmp_path):
    w, c = game(tmp_path)
    judge = MockLLM(default=json.dumps({"place": "lost property box"}))
    assert await agency.told_where(w, c, "dot", "your glasses are in the lost property box", judge)
    w.state.minute += 30
    agency.arrive(w, c)
    assert w.state.things["glasses"].at == "dot"
    assert not await agency.told_where(w, c, "dot", "your glasses are in the box", judge)  # they have them


async def test_sent_to_the_wrong_place_they_find_nothing(tmp_path):
    w, c = game(tmp_path)
    assert await agency.told_where(w, c, "dot", "try studio a", MockLLM(default=json.dumps({"place": "Studio A"})))
    w.state.minute += 30
    agency.arrive(w, c)
    assert w.state.things["glasses"].at == "lobby"
