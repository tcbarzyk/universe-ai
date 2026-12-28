"""What people know of the player, what gets held against them, and how they leave."""

import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, lint, npc, turn, writer
from rpg.module import load_module
from rpg.save import World

PACKS = Path(__file__).resolve().parents[1] / "packs"


def night(tmp_path, **kw):
    w = World.create(tmp_path / "w.world", load_module(PACKS / "night_shift"))
    return w, actions.join(w, "Joe", **kw)


def test_every_town_says_who_the_player_is_and_why_people_leave():
    for p in PACKS.glob("*/module.toml"):
        assert not [x for x in lint.problems(load_module(p.parent)) if "about_player" in x or "parting" in x], p


def test_everyone_is_told_who_you_are_and_where_you_were(tmp_path):
    w, c = night(tmp_path)
    for pid in ("sunil", "augie"):
        sheet = npc._persona(w, c, pid) + writer._person(w, c, pid, True)
        assert "Joe is new at the station" in sheet and "at the front desk" in sheet and "never met Joe" in sheet


def test_someone_who_knows_you_is_not_told_they_never_met_you(tmp_path):
    w, c = night(tmp_path, background="local")
    assert "never met" not in actions.known_as(w, c, "lorraine") and "never met" in actions.known_as(w, c, "sunil")


async def test_a_denial_is_not_written_down_as_a_claim(tmp_path):
    w, c = night(tmp_path)
    judge = MockLLM(default=json.dumps({"where": "Studio A", "thing": ""}))
    assert not await npc.on_record(w, c, "ines", "say", "I didn't set foot in Studio A until you found him.", judge)
    assert await npc.on_record(w, c, "ines", "say", "I was in Studio A the whole time.", judge)


def test_nobody_walks_off_while_you_are_talking_with_them(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACKS / "hollin_ford"))
    c = actions.join(w, "Ash")
    pid, spec = next((k, p) for k, p in w.module.people.items() if p.schedule)
    here = w.state.things[pid].at
    w.state.characters[c].place = here
    moves = next(m for m in range(w.state.minute, w.state.minute + 1440)
                 if (b := w.module.block_at(pid, m)) and b.place != here)
    w.state.minute = moves - 2
    actions.speak(w, c, pid, "hello", "hello")  # two minutes: it is now time to go
    assert w.state.things[pid].at == here
    actions.wait(w, c, 30)
    assert w.state.things[pid].at != here


def test_everyone_who_speaks_is_told_to_take_swearing_as_ordinary_talk():
    from rpg import npc, writer
    for prompt in (npc.PERSONA, npc.TELLER, writer.SYSTEM, writer.ANSWER):
        assert prompt.count(npc.SWEARING) == 1
