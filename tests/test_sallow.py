"""The drowned village can be solved by doing things in it, each chain on its own."""

import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, craft, npc, verbs, writer
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "sallow"
JUDGE = MockLLM(default=json.dumps({"have": True, "works": True, "weak": False, "why": "It gives.", "breakable": True, "portion": ""}))


def game(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK), seed="s")
    return w, actions.join(w, "Jo")


def at(w, c, place):
    w.state.characters[c].place = place


async def force(w, c, thing, tool="your boots and fists"):
    for _ in range(30):  # forcing is a roll
        await craft.use(w, c, thing, "strikes", "", JUDGE, [])
        if any(i in w.state.broken or i in w.state.opened for i, t in w.module.items.items() if t.name == thing):
            return
    raise AssertionError(f"{thing} never gave way")


async def test_the_wound_and_the_pump(tmp_path):
    w, c = game(tmp_path)
    actions.study(w, c, "skull")
    at(w, c, "yard")
    await force(w, c, "bank of silt")
    actions.study(w, c, "pin")
    assert "pin_fits" in w.state.characters[c].clues and w.state.things["pin"].hidden is None


def test_the_cards_need_the_letter_and_the_photo_needs_the_watch(tmp_path):
    w, c = game(tmp_path)
    actions.study(w, c, "cards")
    assert "cards_hand" not in w.state.characters[c].clues
    actions.study(w, c, "letter")
    actions.study(w, c, "cards")
    actions.study(w, c, "watch")
    actions.study(w, c, "photo")
    assert {"cards_hand", "photo_chair"} <= set(w.state.characters[c].clues)


async def test_the_bricked_doorway_opens_the_way_next_door(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "cellar")
    await force(w, c, "bricked doorway")
    assert "ashby_cellar" in [e.id for e in actions.observe(w, c).exits]


def test_a_player_who_does_nothing_still_gets_an_ending(tmp_path):
    w, c = game(tmp_path)
    assert not w.module.endings[-1].when
    assert actions.mystery(w, c)["also"] == []  # the second question has not occurred to anyone yet
    actions.study(w, c, "frame")
    assert actions.mystery(w, c)["also"][0]["clues"]


async def test_going_through_something_you_carry_tells_what_it_has(tmp_path):
    w, c = game(tmp_path)
    actions.take(w, c, "wristwatch")
    await verbs._search(verbs.Doing(world=w, cid=c, judge=JUDGE, target="wristwatch"))
    assert "watch_time" in w.state.characters[c].clues


def test_a_second_question_shows_once_anything_bears_on_it(tmp_path):
    w, c = game(tmp_path)
    actions.study(w, c, "prints")  # not the frame
    assert actions.mystery(w, c)["also"][0]["clues"]


async def test_only_what_could_be_theirs_is_written_down_as_theirs(tmp_path):
    w, c = game(tmp_path)
    for person, thing, kept in (("iris", "a tobacco tin", False), ("arthur", "a small iron key", False),
                                ("arthur", "muddy boots", True), ("iris", "the postcards", True)):
        judge = MockLLM(default=json.dumps({"where": "", "thing": thing}))
        assert bool(await npc.on_record(w, c, person, "Well?", "I have it, yes.", judge)) is kept


def test_nobody_has_to_invent_a_way(tmp_path):
    w, c = game(tmp_path)
    assert "ONLY through the bricked doorway" in actions.ways(w)
    assert "ONLY through" in writer.brief(w, c, "say: hello", [], [], "nell", [])


def test_what_you_saw_at_the_chapel_catches_him(tmp_path):
    w, _ = game(tmp_path)
    assert {"saw_arthur", "night_lamp"} <= set(w.module.clues["a_digger"].breaks)


def test_one_name_is_never_two_things():
    m = load_module(PACK)
    assert not set(m.places) & (set(m.people) | set(m.items))


async def test_what_is_in_a_thing_goes_with_it_and_shows_when_it_is_opened(tmp_path):
    w, c = game(tmp_path)
    at(w, c, "cellar")
    w.commit(Event(type="revealed", character=c, data={"items": ["tin"], "minutes": 0}))
    actions.take(w, c, "tobacco tin")
    assert "two train tickets" not in [t.name for t in actions.observe(w, c).carried]  # still shut
    ruled = MockLLM(default=json.dumps({"have": True, "works": True, "weak": False, "why": "It lifts.", "outcome": "opens"}))
    w.commit(Event(type="took", character=c, data={"item": "penknife"}))
    said = await craft.use(w, c, "tobacco tin", "pries", "penknife", ruled, [])
    assert any("two train tickets" in s for s in said)
    assert "two train tickets" in [t.name for t in actions.observe(w, c).carried]
    actions.study(w, c, "tickets")
    assert "two_tickets" in w.state.characters[c].clues
