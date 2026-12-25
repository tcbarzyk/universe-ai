import asyncio
import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, grounding, npc, overrides, turn
from rpg.module import load_module
from rpg.save import World

PACKS = Path(__file__).resolve().parents[1] / "packs"


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACKS / "night_shift"))
    return w, actions.join(w, "Joe", [])


def played(w, c, judge, **kwargs):
    async def go():
        roles = dict.fromkeys(("interpreter", "narrator", "speaker", "teller"), judge)
        return [e async for e in turn.play_turn(w, c, **roles, **kwargs)]
    return asyncio.run(go())


def test_a_line_to_nobody_is_answered_by_whoever_it_concerns(town):
    w, c = town
    judge = MockLLM().script(json.dumps({"who": ["Sunil Rao"]}))
    here = [{"action": "talk", "target": "Ines Ferreira"}]
    assert asyncio.run(turn._said_to_all(w, c, here, "say: What window?", judge)) == ["sunil"]
    assert asyncio.run(turn._said_to_all(w, c, here, "say to Ines: What window?", judge)) is None


def test_what_weighs_on_everyone_and_who_is_there(town):
    w, c = town
    told = " ".join(actions.stands(w, "ines"))
    assert "killed tonight" in told and "nine years" in told and "Sunil Rao is here with you" in told
    assert "nerves are going" not in told


def test_what_somebody_says_of_themselves_is_kept_and_stood_by(town):
    w, c = town
    judge = MockLLM().script(*[json.dumps({"where": "", "thing": "a grey cardigan"})] * 2)
    args = (w, c, "ines", "Do you own one?", "Yes, I own a grey one.", judge)
    assert asyncio.run(npc.on_record(*args)) == ["Journal: Ines Ferreira says they have the grey cardigan."]
    assert asyncio.run(npc.on_record(*args)) == []  # once is enough
    assert "they have the grey cardigan" in " ".join(actions.stands(w, "ines"))


def test_a_name_nobody_has_is_noticed(town):
    w, c = town
    assert grounding.strangers(w, c, "say: It must be Don Hibbert! They haven't said anything") == ["Don Hibbert"]
    for fine in ("say: It was Lorraine! Ask Sunil.", "say: Oh God, Rex is dead. I can't think.", "go to Studio B"):
        assert not grounding.strangers(w, c, fine)


def test_own_words_on_air_are_not_swapped_for_the_announcement(town):
    w, c = town
    w.state.characters[c].place = "studio"
    step = [{"action": "change", "target": "announce on air that Rex Calloway is dead"}]
    assert overrides.apply(w, c, "say to the mic: Lorraine killed Rex!", step) == [{"action": "talk", "target": "listeners"}]
    assert overrides.apply(w, c, "say to the mic: Rex Calloway is dead.", step) == step


def test_the_last_scene_offers_its_answers_and_the_story_then_ends(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    while w.state.minute < 360:
        actions.wait(w, c, 360 - w.state.minute)
        actions.unfold(w, c)
    offered = actions.answers(w, c)
    assert len(offered) == 5 and all("police" in d for d in offered)
    unproven = next(d for d in offered if "Lorraine" in d)
    assert "nothing that shows" in str(played(w, c, MockLLM(), direct={"action": "change", "target": unproven}))
    augie = next(d for d in offered if "Augie" in d)
    played(w, c, MockLLM(), direct={"action": "change", "target": augie})
    played(w, c, MockLLM(), text="y")
    assert w.state.ending is not None
    assert "over" in played(w, c, MockLLM(), text="say: hello")[0]["notice"]
