"""A roll that succeeds has to change something."""

import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, improv, turn
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "night_shift"


def game(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK), seed="s")
    c = actions.join(w, "Joe")
    w.state.characters[c].place = "corridor"
    return w, c


def judge(*effects, **extra):
    said = {"possible": True, "risky": True, "why_not": "", "effects": list(effects), "works": True, "weak": False,
            "why": "It gives.", "have": True, "breakable": False, "portion": "", **extra}
    return MockLLM(default=json.dumps(said))


def rolls(w):
    return len(w.state.rolls)


async def test_no_dice_when_the_thing_will_not_break(tmp_path):
    w, c = game(tmp_path)
    got = await improv.perform(w, c, "kick the footprint", {}, judge({"kind": "break", "thing": "wet footprint"}))
    assert not rolls(w) and "will not break" in " ".join(got.notices)


async def test_shouldering_a_locked_door_opens_it_or_it_holds(tmp_path):
    w, c = game(tmp_path)
    got = await improv.perform(w, c, "shoulder the door", {}, judge({"kind": "break", "thing": "Studio B door"}))
    assert rolls(w) == 1
    open_ = "b_door" in w.state.broken or "b_door" in w.state.opened
    assert open_ or "holds" in " ".join(got.facts)


async def test_throwing_your_weight_at_a_door_is_forcing_it(tmp_path):
    w, c = game(tmp_path)
    await improv.perform(w, c, "throw my weight against the door", {}, judge({"kind": "heard"}))
    assert rolls(w) == 1


async def test_knocking_on_a_door_is_not_forcing_it(tmp_path):
    w, c = game(tmp_path)
    await improv.perform(w, c, "knock on the door", {}, judge({"kind": "heard"}, risky=False))
    assert not rolls(w) and "b_door" not in w.state.broken


async def test_a_door_kicked_in_is_not_asked_for_its_key(tmp_path):
    w, c = game(tmp_path)
    reader = MockLLM(default=json.dumps({"actions": [{"action": "open", "target": "Studio B door"}]}))
    quiet = MockLLM(default=".")
    ref = judge()
    got = [e async for e in turn.play_turn(w, c, text="kick in the studio b door", interpreter=reader, narrator=quiet,
                                           speaker=ref, teller=quiet)]
    assert not any("nothing that fits" in e.get("notice", "") for e in got)


async def test_digging_at_something_that_gives_way_is_forcing_it(tmp_path):
    sallow = PACK.parent / "sallow"
    w = World.create(tmp_path / "s.world", load_module(sallow), seed="s")
    c = actions.join(w, "Jo")
    w.state.characters[c].place = "yard"
    reader = MockLLM(default=json.dumps({"actions": [{"action": "put", "target": "bank of silt"}]}))
    quiet, ref = MockLLM(default="."), judge()
    got = [e async for e in turn.play_turn(w, c, text="dig the silt away from the pump", interpreter=reader,
                                           narrator=quiet, speaker=ref, teller=quiet)]
    assert not any("will not be shifted" in e.get("notice", "") for e in got)
