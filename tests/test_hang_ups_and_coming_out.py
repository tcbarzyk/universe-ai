import asyncio
import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, phones, sway
from rpg.lint import problems
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "night_shift"


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    c = actions.join(w, "Joe", [])
    w.state.characters[c].place = "lobby"
    w.state.characters[c].numbers.append("lorraine")
    return w, c


def test_abuse_gets_the_telephone_put_down_and_they_ring_again(town):
    w, c = town
    phones.ring(w, c, "Lorraine")
    judge = MockLLM().script(json.dumps({"line": "insult"}))
    assert asyncio.run(phones.crosses(w, c, "lorraine", "You nasty liar.", judge))
    assert phones.cut_off(w, c, "lorraine") == ["Lorraine Voss hangs up on you."]
    assert not phones.on_line(w, c)
    assert "will not pick up" in phones.ring(w, c, "Lorraine")[0]
    actions.wait(w, c, phones.AWAY)
    assert "The telephone is ringing." in phones.due(w, c)
    assert w.state.characters[c].ringing["who"] == "lorraine"


def test_one_hard_question_is_not_enough(town):
    w, c = town
    phones.ring(w, c, "Lorraine")
    for kind, gone in (("neither", False), ("accusation", False), ("accusation", True)):
        judge = MockLLM().script(json.dumps({"line": kind}))
        assert asyncio.run(phones.crosses(w, c, "lorraine", "Where were you?", judge)) is gone


def test_the_way_is_opened_from_inside_for_reasons_and_never_for_a_threat(town):
    w, c = town
    w.state.characters[c].place = "corridor"
    deal = {"trying": True, "deal": "comes_out", "threat": True, "claim": "", "about": "", "act": "none"}
    _, show = sway.sway(w, c, "lorraine", deal)
    assert "b_door" not in w.state.opened
    actions.learn(w, c, "l_not_home")
    actions.learn(w, c, "in_b")
    sway.sway(w, c, "lorraine", deal)
    assert "b_door" not in w.state.opened
    w.state.characters[c].place = "lobby"
    w.state.characters[c].numbers.append("lorraine")
    phones.ring(w, c, "Lorraine")
    out = sway.agree(w, c, "comes_out")
    assert phones.on_line(w, c)  # she is still talking as she steps out
    actions.speak(w, c, "lorraine", "Thank you.", "I am coming.")
    w.state.characters[c].place = "corridor"
    assert "lock turns" in out[0] and "b_door" in w.state.opened
    assert w.state.things["lorraine"].at == "corridor"
    actions.wait(w, c, 30)
    assert w.state.things["lorraine"].at == "corridor"
    assert "comes_out" not in sway._open_deals(w, "lorraine")
    assert not problems(w.module)
