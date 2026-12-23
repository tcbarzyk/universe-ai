"""Clues, the goal, and the first mystery's chains. MockLLM only."""

import json
from collections import defaultdict
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions
from rpg.module import ModuleDef, load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


async def turn(world, cid, *replies, text="x", speaker=None):
    interp = MockLLM().script(*replies)
    voice = speaker or MockLLM().script("Aye, well.")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=voice, text=text)]
    return events, voice


def step(action, target=""):
    return json.dumps({"actions": [{"action": action, "target": target}]})


def ask(world, cid, said):
    return actions.clue_named(world, actions.clues_on_offer(world, cid, "benet"), said)


def test_every_conclusion_has_three_separate_sources():
    m = load_module(PACK)
    sources = defaultdict(set)
    for c in m.clues.values():
        if c.supports:
            sources[c.supports].add(c.source)
    assert set(sources) == {"watchman", "hoard", "company"} and all(len(v) >= 3 for v in sources.values())
    for kind in sources:  # each thread can be started with no earlier clue, from three places
        assert len({c.source for c in m.clues.values() if c.supports == kind and not c.needs}) >= 3


async def test_asking_draws_a_clue_out_once_and_it_replays(tmp_path):
    w = World.create(tmp_path / "a.world", load_module(PACK))
    cid = actions.join(w, "Ada")
    actions.move(w, cid, "kettle")
    events, voice = await turn(w, cid, step("talk", "Isa"), text="say to Isa: what is this about a watchman?")
    assert any(e.get("notice", "").startswith("Clue: Isa says the town burns") for e in events)
    assert "MUST include the following" in voice.calls[0]["messages"][-1]["content"]
    events, voice = await turn(w, cid, step("talk", "Isa"), json.dumps({"claims": [], "told": []}), text="the watchman again?")
    assert not any("Clue:" in e.get("notice", "") for e in events) and "MUST include" not in voice.calls[0]["messages"][-1]["content"]
    assert actions.mystery(w, cid)["clues"][0]["truth"] == "legend"
    w.close()
    again = World.load(tmp_path / "a.world")
    assert again.state.characters[cid].clues == ["straw"]
    again.close()


async def test_talk_off_the_subject_gives_nothing_away(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    events, _ = await turn(world, cid, step("talk", "Isa"), text="a cup of ale, please")
    assert not any("Clue:" in e.get("notice", "") for e in events)


def test_gates_of_regard_free_time_and_sleep(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "priory")
    assert ask(world, cid, "any old records of the watchman?") == "roll"
    world.state.regard[f"benet|{cid}"] = -1
    assert ask(world, cid, "the watchman?") is None
    world.state.regard.clear()
    actions.wait(world, cid, actions.minutes_until(world, "midday"))  # at the office: busy
    assert ask(world, cid, "the watchman?") is None
    actions.wait(world, cid, actions.minutes_until(world, "22:00"))
    assert ask(world, cid, "the watchman?") is None


async def test_looking_at_a_thing_gives_its_clue_and_the_count_follows_the_days(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "mill")
    events, _ = await turn(world, cid, step("examine", "mill wheel"), text="look at the mill wheel")
    assert {"notice": "Clue: The black wheel is the Fenn mill's own mark."} in events
    world.state.things["tallies"].hidden = None
    world.state.things["tallies"].at = "mill"  # carry the count to where we stand
    assert "Strokes in it: 7." in actions.examine(world, cid, "scratched tallies").description
    actions.wait(world, cid, 24 * 60)
    events, _ = await turn(world, cid, step("examine", "scratched tallies"), text="look at the tallies")
    assert "Strokes in it: 6." in "".join(e.get("t", "") for e in events)
    assert world.state.details("tallies") == []  # never remembered: it changes by the day


def test_the_scene_carries_the_question_and_days_left(world):
    cid = actions.join(world, "Ada")
    m = actions.observe(world, cid).mystery
    assert m["title"] == "The straw Watchman" and m["days_left"] == 7 and m["clues"] == []


def test_a_clue_from_a_person_needs_topics():
    import tomllib
    d = tomllib.loads((PACK / "module.toml").read_text())
    d["clues"]["straw"]["topics"] = []
    with pytest.raises(ValueError, match="needs topics"):
        ModuleDef.model_validate(d)


async def test_a_model_judges_loose_questions_but_only_among_clues_on_offer(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    events, _ = await turn(world, cid, step("talk", "Isa"), json.dumps({"subject": "straw"}),
                           text="why is it in ruins up on the hill?")
    assert world.state.characters[cid].clues == ["straw"]
    events, _ = await turn(world, cid, step("talk", "Isa"), json.dumps({"subject": "tallies"}),
                           json.dumps({"claims": [], "told": []}), text="and the other thing?")
    assert world.state.characters[cid].clues == ["straw"]  # not one of hers: refused


async def test_the_sacks_are_evidence_in_plain_view_and_open_a_way_to_press_the_miller(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "mill")
    said = "whose sacks are under the tower?"
    assert "pressed" not in actions.clues_on_offer(world, cid, "aldous")
    for place in ("tower", "tower_cellar"):
        actions.move(world, cid, place)
    events, _ = await turn(world, cid, step("examine", "grain sacks"), text="look at the grain sacks")
    assert world.state.characters[cid].clues == ["sacks"]
    assert actions.clue_named(world, actions.clues_on_offer(world, cid, "aldous"), said) == "pressed"
    assert "scratched tallies" in [t.name for t in actions.observe(world, cid).items] or actions.move(world, cid, "tower")
    actions.move(world, cid, "tower_top")
    assert "scratched tallies" in [t.name for t in actions.observe(world, cid).items]  # no search needed


def test_people_with_nothing_to_say_point_somewhere(world):
    from rpg import npc
    cid = actions.join(world, "Ada")
    for pid in world.module.people:
        if world.module.people[pid].place:
            assert world.module.people[pid].refers
    text = npc.persona(world, cid, "margery")
    assert "name who would know better" in text and "straw Watchman" in text
