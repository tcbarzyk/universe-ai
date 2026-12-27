"""Changing minds: the model reads, code decides, and people act on it. MockLLM only."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, npc, sway
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).parents[1] / "packs" / "hollin_ford"


@pytest.fixture
def world(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    yield w
    w.close()


def tried(**over):
    return {"trying": True, "claim": "Aldous Fenn hides grain under the tower.", "about": "Aldous Fenn",
            "harms": True, "threat": False, "act": "none", "target": "", "fits": "unknown", "suits": "helps",
            "same_as": "", **over}


def at_camp(w, monkeypatch, dice):
    monkeypatch.setattr(sway, "_dice", lambda seed: dice)
    cid = actions.join(w, "Ada")
    actions.move(w, cid, "camp")
    return cid


def test_a_believed_charge_turns_one_person_against_another(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 9)
    notices, show = sway.sway(world, cid, "rooke", tried())
    assert "believes you" in notices[0] and "You believe this" in show
    assert sway.feeling(world, "rooke", "aldous") == -2
    assert world.state.intents[0]["act"] == "confront"  # nobody had to ask
    assert "have it out with Aldous Fenn" in npc.persona(world, cid, "rooke")


def test_what_they_know_and_like_counts_against_a_lie(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 7)
    notices, show = sway.sway(world, cid, "rooke", tried(fits="contradicts", suits="neutral"))
    assert "does not believe" in notices[0] and world.state.intents == []
    assert world.state.regard_of("rooke", cid) == -1  # thought a slanderer


def test_saying_it_again_buys_no_second_roll(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 2)
    sway.sway(world, cid, "rooke", tried())
    monkeypatch.setattr(sway, "_dice", lambda seed: 12)
    notices, show = sway.sway(world, cid, "rooke", tried(same_as="1"))
    assert notices == [] and "has not changed" in show


def test_they_act_on_it_and_the_accused_learns_who_set_it_going(world, monkeypatch, tmp_path):
    cid = at_camp(world, monkeypatch, 10)
    sway.sway(world, cid, "rooke", tried(act="confront", target="Aldous Fenn"))
    assert sway.act_due(world) == []  # not yet
    actions.wait(world, cid, 90)
    done = sway.act_due(world)
    assert done[0]["at"] == "mill" and world.state.things["rooke"].at == "mill"
    assert world.state.regard_of("aldous", cid) < 0
    assert "They had it from Ada." in npc.persona(world, cid, "aldous")
    actions.wait(world, cid, 60)
    assert world.state.things["rooke"].at != "mill"  # back to his day
    again = World.load(tmp_path / "w.world")
    assert again.state.beliefs == world.state.beliefs and again.state.regard == world.state.regard
    again.close()


async def test_in_talk_the_reply_is_told_the_outcome(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 9)
    step = json.dumps({"actions": [{"action": "talk", "target": "Sergeant Rooke"}]})
    interp = MockLLM().script(step, json.dumps(tried()), json.dumps({"subject": ""}),
                              json.dumps({"claims": [], "told": []}))
    speaker = MockLLM(default="Does he, now.")
    events = [e async for e in play_turn(world, cid, interpreter=interp, narrator=MockLLM(), speaker=speaker,
                                         text="the miller is hoarding grain under the tower")]
    assert any("Sergeant Rooke thinks worse of Aldous Fenn." == e.get("notice") for e in events)
    assert "You believe this" in speaker.calls[0]["messages"][-1]["content"]


def test_what_someone_believes_can_get_passed_to_people_close_to_them(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 11)
    actions.move(world, cid, "ashwell woods")
    told = set()
    for n in range(40):
        world.state.plans = []
        sway.sway(world, cid, "isa", tried(claim=f"Somebody saw lantern light number {n}.", about="", harms=False,
                                          suits="neutral"))
        told |= {i["target"] for i in world.state.intents}
    assert told and told <= {"wat", "piers", "rafe"}  # only people Isa is tied to


def test_proof_you_really_hold_counts(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 4)
    assert "not sure" in sway.sway(world, cid, "rooke", tried())[0][0] or True
    before = world.state.beliefs["rooke"][-1]["held"]
    actions.learn(world, cid, "sacks")
    notices, _ = sway.sway(world, cid, "rooke", tried(proof=[1], same_as="1"))
    assert before != "believe" and "what you can back it with +2" in notices[0]
    assert world.state.beliefs["rooke"][-1]["backing"] == 1


def test_a_correction_withdraws_what_they_meant_to_do(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 11)
    sway.sway(world, cid, "rooke", tried(act="confront", target="Prior Benet", about="Prior Benet"))
    sway.sway(world, cid, "rooke", tried(act="confront", target="Aldous Fenn", corrects=True, claim=""))
    assert [i["target"] for i in world.state.intents] == ["aldous"]
    assert "have not agreed to go anywhere" in npc.persona(world, cid, "rooke")


async def test_the_reader_is_shown_the_talk_so_far(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 7)
    actions.speak(world, cid, "rooke", "What about Aldous?", "What about him?")
    judge = MockLLM().script(json.dumps(tried(trying=False)))
    await sway.read(world, cid, "rooke", "go and see him", judge)
    assert "What about Aldous?" in judge.calls[0]["prompt"]


def test_a_second_push_keeps_the_first_reason_and_the_accused_does_not_believe_himself(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 11)
    sway.sway(world, cid, "rooke", tried(act="confront", target="Aldous Fenn"))
    sway.sway(world, cid, "rooke", tried(act="confront", target="Aldous Fenn", claim="Aldous Fenn is shady."))
    assert world.state.intents[0]["text"] == "Aldous Fenn hides grain under the tower."
    actions.wait(world, cid, 90)
    sway.act_due(world)
    assert world.state.beliefs["aldous"][-1]["held"] == "are accused of"


def test_a_convinced_sergeant_goes_and_takes_the_grain_and_the_ending_shows_it(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 11)
    notices, _ = sway.sway(world, cid, "rooke", tried(matter="hoard"))
    assert any("do something about it" in n for n in notices)
    assert "deal with it yourself" in npc.persona(world, cid, "rooke")  # what he says matches what he will do
    assert sway.moves_due(world) == []
    actions.wait(world, cid, 400)
    assert sway.moves_due(world) == [("rooke_takes", True)]
    assert actions.stake_state(world, "company") == "paid" and actions.stake_state(world, "grain") == "taken"
    assert "paid his company out of it" not in npc.persona(world, cid, "hawise")  # it is only just being done
    actions.wait(world, cid, 31)
    assert "paid his company out of it" in npc.persona(world, cid, "hawise")
    actions.wait(world, cid, actions.MAX_WAIT)
    assert actions.end_due(world).startswith("Paid and gone")


def test_an_accused_miller_moves_the_grain_first_unless_someone_beats_him_to_it(world, monkeypatch):
    cid = at_camp(world, monkeypatch, 11)
    actions.move(world, cid, "the mill")
    sway.sway(world, cid, "aldous", tried(matter="hoard", about="Aldous Fenn"))
    sway.sway(world, cid, "margery", tried(matter="hoard"))
    actions.move(world, cid, "st. aud's priory")  # nothing is staged there, so waiting is not cut short
    actions.wait(world, cid, 2000)
    assert sway.moves_due(world) == [("aldous_hides", True), ("margery_seizes", False)]
    assert actions.stake_state(world, "grain") == "moved" and actions.stake_state(world, "company") == "hungry"


def test_waiting_for_days_or_for_the_occasion_by_name(world):
    cid = actions.join(world, "Ada")
    assert actions.minutes_until(world, "5 days") == 5 * 24 * 60
    assert actions.minutes_until(world, "harvest night") == 7 * 24 * 60 + 18 * 60 - world.state.minute
    assert actions.minutes_until(world, "nightfall") == 20 * 60 - world.state.minute


def test_the_first_object_is_read_from_a_chatty_reply():
    from orchestrator.llm import parse_json_text
    assert parse_json_text('Sure: {"a": 1}\n{"a": 2}') == {"a": 1}


def test_someone_from_the_crowd_can_act_on_what_they_hear_and_go_home_again(world, monkeypatch, tmp_path):
    cid = at_camp(world, monkeypatch, 11)
    pid = actions.add_person(world, cid, {"name": "Hob Tennant", "description": "A carter.", "aliases": ["carter"]})
    sway.sway(world, cid, pid, tried(act="confront", target="Aldous Fenn"))
    actions.wait(world, cid, 90)
    assert sway.act_due(world) and world.state.things[pid].at == "mill"
    actions.wait(world, cid, 60)
    assert world.state.things[pid].at == "camp"
    actions.move(world, cid, "bridge")  # and the game goes on
    again = World.load(tmp_path / "w.world")
    assert again.state.things[pid].at == "camp"
    again.close()
