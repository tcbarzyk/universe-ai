"""Clues, the goal, and the first mystery's chains. MockLLM only."""

import json
from collections import defaultdict
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import sway
from rpg import actions
from rpg.module import ModuleDef, load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


@pytest.fixture(autouse=True)
def no_persuasion(monkeypatch):
    """These tests script the model's replies in order; reading for persuasion has its own tests."""
    async def nothing(*args):
        return None
    monkeypatch.setattr(sway, "read", nothing)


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


def said(*ids):
    return json.dumps({"told": list(ids)})


nothing = json.dumps({"claims": [], "told": []})


def step(action, target=""):
    return json.dumps({"actions": [{"action": action, "target": target}]})


def test_every_conclusion_has_three_separate_sources():
    m = load_module(PACK)
    sources = defaultdict(set)
    for c in m.clues.values():
        if c.supports:
            sources[c.supports].add(c.source)
    assert set(sources) == {"watchman", "hoard", "company", "reserve"} and all(len(v) >= 3 for v in sources.values())
    for kind in sources:  # each thread can be started with no earlier clue, from three places
        assert len({c.source for c in m.clues.values() if c.supports == kind and not c.needs}) >= 3


async def test_a_storyteller_speaks_freely_and_the_note_follows_what_was_said(tmp_path):
    w = World.create(tmp_path / "a.world", load_module(PACK))
    cid = actions.join(w, "Ada")
    actions.move(w, cid, "kettle")
    events, voice = await turn(w, cid, step("talk", "Isa"), said("straw"), nothing, text="what is this about a watchman?")
    assert any(e.get("notice", "").startswith("Clue: Isa says the town burns") for e in events)
    assert "Wilkin Ashe" in voice.calls[0]["system"] and voice.calls[0]["messages"][-1]["content"] == "what is this about a watchman?"
    events, _ = await turn(w, cid, step("talk", "Isa"), said("straw"), nothing, text="again?")
    assert not any("Clue:" in e.get("notice", "") for e in events)  # already noted
    w.close()
    again = World.load(tmp_path / "a.world")
    assert again.state.characters[cid].clues == ["straw"]
    again.close()


async def test_nothing_is_noted_that_was_not_said(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    await turn(world, cid, step("talk", "Isa"), said(), nothing, text="the watchman?")
    await turn(world, cid, step("talk", "Isa"), said("shutin"), nothing, text="the watchman?")  # not hers to give
    assert world.state.characters[cid].clues == []


async def test_a_secret_is_not_in_the_prompt_until_it_has_been_earned(world):
    from rpg import npc
    cid = actions.join(world, "Ada")
    for place in ("mill", "woods"):
        actions.move(world, cid, place)
    text = npc.persona(world, cid, "hawise")
    assert "hatch" not in text and "something more that you do not tell" in text
    actions.learn(world, cid, "sacks")
    assert "Three men stood on that hatch" in npc.persona(world, cid, "hawise")
    events, _ = await turn(world, cid, step("talk", "Hawise"), said("threemen"), nothing, text="go on")
    assert "threemen" in world.state.characters[cid].clues
    assert "Three men stood on that hatch" in npc.persona(world, cid, "hawise")  # still knows it was said


def test_the_last_passage_needs_both_earlier_finds(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "priory")
    assert "margin" not in actions.clues_on_offer(world, cid, "benet")
    actions.learn(world, cid, "threemen")
    assert actions.secrets_open(world, cid, "benet")[1] == 1
    actions.learn(world, cid, "tallies")
    assert "margin" in actions.clues_on_offer(world, cid, "benet")
    assert any("forty sacks" in t for t in actions.secrets_open(world, cid, "benet")[0])


async def test_storytellers_get_the_teller_model_and_others_do_not(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    speaker, teller = MockLLM().script("Aye."), MockLLM().script("Sit, love.")
    interp = MockLLM().script(step("talk", "Isa"))
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=speaker,
                                         teller=teller, text="hello")]
    assert teller.calls and not speaker.calls and any("say" in e for e in events)


async def test_talk_off_the_subject_gives_nothing_away(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    events, _ = await turn(world, cid, step("talk", "Isa"), text="a cup of ale, please")
    assert not any("Clue:" in e.get("notice", "") for e in events)


def test_gates_of_regard_free_time_and_sleep(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "priory")
    offered = lambda: actions.clues_on_offer(world, cid, "benet")
    assert offered() == ["roll"]
    world.state.regard[f"benet|{cid}"] = -1
    assert offered() == []
    world.state.regard.clear()
    actions.wait(world, cid, actions.minutes_until(world, "midday"))  # at the office: busy
    assert offered() == []
    actions.wait(world, cid, actions.minutes_until(world, "22:00"))
    assert offered() == []


async def test_looking_at_a_thing_gives_its_clue_and_the_count_follows_the_days(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "mill")
    events, _ = await turn(world, cid, step("examine", "mill wheel"), text="look at the mill wheel")
    assert {"notice": "Clue: The black wheel is the Fenn mill's own mark."} in events
    actions.move(world, cid, "priory")  # away from anything that happens by night
    world.state.things["tallies"].hidden = None
    world.state.things["tallies"].at = "priory"  # carry the count to where we stand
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
    d["clues"]["charms"]["topics"] = []
    with pytest.raises(ValueError, match="needs topics"):
        ModuleDef.model_validate(d)


async def test_a_model_judges_loose_questions_but_only_among_clues_on_offer(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    await turn(world, cid, step("talk", "Piers"), json.dumps({"subject": "charms"}), text="why the fuss up the hill?",
               speaker=MockLLM().script("The Watchman still climbs that tower stair. Buy a straw charm."))
    assert world.state.characters[cid].clues == ["charms"]
    await turn(world, cid, step("talk", "Piers"), json.dumps({"subject": "tallies"}), nothing, text="and the other thing?")
    assert world.state.characters[cid].clues == ["charms"]  # not one of theirs: refused


async def test_the_sacks_are_evidence_in_plain_view_and_open_a_way_to_press_the_miller(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "mill")
    said = "whose sacks are under the tower?"
    assert "pressed" not in actions.clues_on_offer(world, cid, "aldous")
    for place in ("tower", "tower_cellar"):
        actions.move(world, cid, place)
    events, _ = await turn(world, cid, step("examine", "grain sacks"), text="look at the grain sacks")
    assert "sacks" in world.state.characters[cid].clues
    assert actions.clue_named(world, actions.clues_on_offer(world, cid, "aldous"), said) == "pressed"
    assert "scratched tallies" in [t.name for t in actions.observe(world, cid).items] or actions.move(world, cid, "tower")
    actions.move(world, cid, "tower_top")
    assert "scratched tallies" in [t.name for t in actions.observe(world, cid).items]  # no search needed


def test_people_with_nothing_to_say_point_somewhere(world):
    from rpg import npc
    cid = actions.join(world, "Ada")
    for person in world.module.people.values():
        if person.place and not person.account:
            assert person.refers
    text = npc.persona(world, cid, "margery")
    assert "who would know better" in text and "straw Watchman" in text


async def test_nobody_sends_you_back_to_someone_you_have_already_heard(world):
    from rpg import npc
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "smithy")
    assert "Piers, for carts" in npc.persona(world, cid, "wat")
    actions.move(world, cid, "market")
    await turn(world, cid, step("talk", "Piers"), json.dumps({"subject": ""}), nothing, text="hello")
    assert "Piers, for" not in npc.persona(world, cid, "wat")


async def test_passing_remarks_are_not_journalled_here(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "kettle")
    remarks = json.dumps({"claims": ["Isa says the floor wants sweeping."], "told": []})
    await turn(world, cid, step("talk", "Isa"), said(), remarks, text="hello")
    assert actions.journal(world, cid) == []


def test_pressing_the_miller_needs_talk_of_sacks_not_of_the_tower(world):
    cid = actions.join(world, "Ada")
    actions.learn(world, cid, "sacks")
    offered = actions.clues_on_offer(world, cid, "aldous")
    assert actions.clue_named(world, offered, "what do you know about the old watchtower?") is None
    assert actions.clue_named(world, offered, "I found sacks of grain") == "pressed"


def test_a_save_from_when_referrals_were_a_sentence_still_loads():
    data = load_module(PACK).model_dump()
    data["people"]["wat"]["refers"] = "For old stories, ask at the inn."
    assert type(load_module(PACK)).model_validate(data).people["wat"].refers == {}
