"""Putting what you know to somebody: the game settles it (D-066)."""

from pathlib import Path

import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, confront
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn
from rpg.world import CARRIED, Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "marguerite"


@pytest.fixture
def game():
    w = World.create(":memory:", load_module(PACK))
    c = actions.join(w, "Joe")
    while w.state.running:
        actions.unfold(w, c)
    return w, c


def meet(w, c, pid, *clues):
    w.commit(Event(type="moved", character=c, data={"to": "bridge", "minutes": 0}))
    for k in clues:
        actions.learn(w, c, k)
    w.state.things[pid].at = "bridge"  # last: an event puts people back where their day has them


def liked(w, c, pid):
    return w.state.regard_of(pid, c)


def test_the_right_thing_breaks_their_story_in_the_towns_words(game):
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    notices, said, _ = confront.put(w, c, "aske", "n_alone")
    assert notices[0].startswith("You put to Mr Aske: Nico says")
    assert "a_owns" in w.state.characters[c].clues and said.startswith("I rang it")


def test_a_miss_says_so_and_costs_a_little_goodwill_only_once(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    before = liked(w, c, "aske")
    assert confront.put(w, c, "aske", "log_place")[0][-1] == "It gets you nowhere with Mr Aske."
    assert "before" in confront.put(w, c, "aske", "log_place")[0][-1]
    assert liked(w, c, "aske") == before - 1


def test_they_explain_it_and_may_give_something_away(game):
    w, c = game
    meet(w, c, "captain", "cup_dust")
    notices, said, _ = confront.put(w, c, "captain", "cup_dust")
    assert "cocoa" in said and "g_cocoa" in w.state.characters[c].clues
    assert not any("nowhere" in n for n in notices)


def test_their_own_words_are_no_evidence_against_them(game):
    w, c = game
    meet(w, c, "aske", "a_watch")
    assert "a_watch" not in confront.evidence(w, c, "aske")


def test_the_line_is_read_without_a_model(game):
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    assert confront.typed(w, c, "confront Mr Aske with what Nico said about the wheel") == ("aske", ["n_alone"], "")
    assert confront.typed(w, c, "put the pin to the coupling") is None
    assert confront.typed(w, c, "show Mr Aske the pudding") is None
    w.commit(Event(type="took", character=c, data={"item": "mouth_organ"}))
    w.state.things["mouth_organ"].at, w.state.things["mouth_organ"].hidden = CARRIED + c, None
    w.state.things["aske"].at = "bridge"
    assert confront.typed(w, c, "show Mr Aske the mouth organ") == ("aske", ["mouth_organ"], "")


async def test_a_model_only_says_how_they_take_it_and_never_speaks(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    said = MockLLM(default='Mr Aske says, "Show me."')
    out = [e async for e in play_turn(w, c, direct={"action": "confront", "target": "aske", "with": "log_place"},
                                      interpreter=said, narrator=said, speaker=said)]
    assert not any("t" in e for e in out) and any("nowhere" in e.get("notice", "") for e in out)


async def test_how_they_take_it_is_left_out_if_it_moves_something(game):
    w, c = game
    meet(w, c, "aske", "log_place")
    said = MockLLM(default="He takes the paper from your hand.")
    out = [e async for e in play_turn(w, c, direct={"action": "confront", "target": "aske", "with": "log_place"},
                                      interpreter=said, narrator=said, speaker=said)]
    assert not any("takes" in e.get("t", "") for e in out)


async def run(w, c, line="", direct=None, model=None):
    m = model or MockLLM(default="{}")
    return [e async for e in play_turn(w, c, text=line, direct=direct, interpreter=m, narrator=m, speaker=m)]


async def test_talk_settles_nothing_and_says_where_to_go(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "aske", "a_watch", "n_alone")
    monkeypatch.setattr(sway, "_read", lambda *a: pytest.fail("talk must not be weighed"))
    talk = MockLLM(default='{"actions": [{"action": "talk", "target": "Mr Aske"}]}')
    out = await run(w, c, "say to Mr Aske: you're lying, Nico says you left the wheel", model=talk)
    assert any("choose Persuade" in e.get("notice", "") for e in out)
    assert "a_owns" not in w.state.characters[c].clues


async def test_somebody_won_over_takes_your_evidence_with_them(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "captain", "n_alone")

    async def read(*a):
        return {"claim": "Aske left the wheel", "proof": []}

    monkeypatch.setattr(sway, "_read", read)
    monkeypatch.setattr(sway, "_dice", lambda *a: 20)
    await run(w, c, direct={"action": "persuade", "target": "captain", "words": "go and ask him", "with": "n_alone"})
    assert w.state.armed["captain"] == ["n_alone"]


def test_what_they_carry_settles_it_and_you_hear_only_that_they_had_words(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    w.commit(Event(type="armed", data={"person": "captain", "evidence": ["n_alone"]}))
    got = confront.relay(w, "captain", "aske")
    assert got["truth"] == "a_owns" and got["say"].startswith("I rang it")
    meeting = {"who": "captain", "with": "aske", "at": "engine_room", "settled": got}
    assert [e["notice"] for e in confront.witnessed(w, c, meeting)] == [
        "Word reaches you: Captain Garrow has had it out with Mr Aske."]
    assert "a_owns" not in w.state.characters[c].clues
    assert confront.hear(w, c, "captain") and "a_owns" in w.state.characters[c].clues


def test_being_there_you_hear_it(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    w.commit(Event(type="armed", data={"person": "captain", "evidence": ["n_alone"]}))
    meeting = {"who": "captain", "with": "aske", "at": "bridge", "settled": confront.relay(w, "captain", "aske")}
    out = list(confront.witnessed(w, c, meeting))
    assert any("I rang it" in e.get("t", "") for e in out) and "a_owns" in w.state.characters[c].clues


async def test_the_game_says_when_persuading_comes_to_nothing(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "captain")

    async def read(*a):
        return {"act": "come"}

    monkeypatch.setattr(sway, "read", read)
    out = await run(w, c, direct={"action": "persuade", "target": "captain", "words": "come with me"})
    assert any("Captain Garrow will not do that." in e.get("notice", "") for e in out), out


def test_proof_against_a_story_not_yet_told_catches_them_at_once(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    notices, said, _ = confront.put(w, c, "aske", "n_alone")
    assert {"a_watch", "a_owns"} <= set(w.state.characters[c].clues) and said.startswith("I rang it")
    assert "You have caught Mr Aske out." in notices


async def test_a_line_that_opens_yes_is_still_only_talk(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "aske")
    monkeypatch.setattr(sway, "_read", lambda *a: pytest.fail("talk must not be weighed"))
    talk = MockLLM(default='{"actions": [{"action": "talk", "target": "Mr Aske"}]}')
    await run(w, c, "Yeah, tell me about Monday", model=talk)
    assert w.pressing is None


async def test_talk_commits_nobody_to_a_job(game):
    from rpg import tasks
    w, c = game
    w.pressing = None
    assert await tasks.promised(w, c, "bello", "I'll fix the pipe.", MockLLM(default="{}")) == []


def test_somebody_sent_with_nothing_gets_nowhere_and_brings_their_latest(game):
    w, c = game
    w.commit(Event(type="armed", data={"person": "captain", "evidence": []}))
    assert confront.relay(w, "captain", "aske")["say"] == ""
    w.commit(Event(type="armed", data={"person": "captain", "evidence": ["g_monday", "cup_dust"]}))
    assert confront.relay(w, "captain", "nico")["evidence"] == "cup_dust"


def test_two_admissions_from_one_person_are_both_kept(game):
    w, c = game
    for truth in ("a_owns", "t_owns"):
        w.commit(Event(type="admitted", data={"person": "aske", "truth": truth, "to": "captain"}))
    confront.hear(w, c, "captain")
    assert {"a_owns", "t_owns"} <= set(w.state.characters[c].clues)


def test_a_killer_is_named_once_and_a_confession_answers_who_rang(game):
    w, c = game
    assert all(x.when == {"killer": "none"} for x in w.module.stakes["killer"].changes)
    meet(w, c, "aske", "n_alone", "a_owns")
    assert any(q["done"] and q["title"] == "Who rang the bell" for q in actions.mystery(w, c)["also"])


def test_what_is_sewn_into_a_thing_goes_with_it(game):
    w, c = game
    w.commit(Event(type="took", character=c, data={"item": "book"}))
    assert w.state.things["last_page"].at == w.state.things["book"].at


async def test_the_other_ways_of_talking_keep_the_same_rules(game):
    """One person alone, and a scene in progress, weigh a line through the same place as the scene writer (rpg/talk.py)."""
    from rpg import npc, talk, turn
    w, c = game
    meet(w, c, "aske")
    w.pressing = None
    m = MockLLM(default="{}")
    out = [e async for e in npc.converse(w, c, "aske", "you're lying", m, m)]
    assert any("choose Persuade" in e.get("notice", "") for e in out)
    got = await talk.weigh(w, c, "aske", "will you mend the pipe?", m)
    assert got.limit.startswith("You are only being talked to") and not got.pressed

    w.module.rules.scene_writer = False
    w.commit(Event(type="staged", character=c, data={"id": "boats", "key": "boats:4", "stage": 0}))
    w.state.characters[c].place = "deck"  # where that scene is held
    steps = [{"action": "talk", "target": "Mr Aske"}]
    out = [e async for e in turn.in_public(w, c, steps, "say to Mr Aske: you're lying", m, m, None)]
    assert any("choose Persuade" in e.get("notice", "") for e in out)


@pytest.mark.parametrize("want,what,reading,result", [
    ("come", "", {"act": "none", "claim": "something made up", "matter": "tray"}, "Mr Aske will come with you."),
    ("go", "engine_room", None, "Mr Aske sets off for"),
    ("see", "captain", {"act": "task"}, "Mr Aske means to go and see Captain Garrow."),
])
async def test_what_is_picked_decides_what_is_asked(game, monkeypatch, want, what, reading, result):
    from rpg import sway
    w, c = game
    meet(w, c, "aske")

    async def read(*a):  # however their words are read, the request is the one picked
        return reading

    monkeypatch.setattr(sway, "_read", read)
    monkeypatch.setattr(sway, "_dice", lambda *a: 20)
    out = await run(w, c, direct={"action": "persuade", "target": "aske", "want": want, "what": what, "words": ""})
    assert any(result in e.get("notice", "") for e in out), out


async def test_persuading_always_prints_a_result_and_only_their_words_come_back(game, monkeypatch):
    from rpg import sway
    w, c = game
    meet(w, c, "aske")

    async def read(*a):  # an accusation they have nothing to own up to: weighed, and nothing comes of it
        return {"act": "none", "claim": "Mr Aske did it", "about": "Mr Aske", "harms": True}

    monkeypatch.setattr(sway, "_read", read)
    reply = MockLLM(default=json.dumps({"manner": 'He frowns. He takes your coat.', "say": "No.", "other": "Nobody",
                                        "other_say": "Yes."}))
    out = await run(w, c, direct={"action": "persuade", "target": "aske", "want": "believe", "words": "own up"},
                    model=reply)
    assert any("Nothing changes with Mr Aske." in e.get("notice", "") for e in out), out
    assert [e["t"].strip() for e in out if "t" in e] == ["He frowns.", 'Mr Aske: "No."']


def test_a_persuade_line_given_back_by_undo_still_asks_what_was_picked(game):
    w, c = game
    meet(w, c, "captain", "n_alone")
    label = confront.evidence(w, c)["n_alone"]
    ask = lambda line: confront.asked_to_persuade(w, c, f"persuade Captain Garrow{line}")  # noqa: E731
    got = ask(f": come with me with: {label} \u2014 we must look at it")
    assert (got["want"], got["with"], got["words"]) == ("come", "n_alone", "we must look at it")
    place = w.module.places["engine_room"].name
    assert (ask(f": go to {place}")["want"], ask(f": go to {place}")["what"]) == ("go", "engine_room")
    assert ask(" to come with me to the deck")["want"] == "come"
    assert ask(": he left the wheel") == {"action": "persuade", "target": "captain", "want": "believe",
                                          "words": "he left the wheel", "with": ""}


def test_a_lie_is_heard_before_they_are_caught_in_it(game):
    w, c = game
    meet(w, c, "aske", "n_alone")
    notices, _, _ = confront.put(w, c, "aske", "n_alone")
    heard = next(i for i, n in enumerate(notices) if w.module.clues["a_watch"].say in n)
    assert heard < notices.index("You have caught Mr Aske out.")


def test_only_the_right_evidence_gets_the_truth_out_of_a_liar(tmp_path):
    from rpg import sway
    from rpg.module import load_module
    from rpg.save import World
    w = World.create(tmp_path / "n.world", load_module("packs/station_nine"))
    c = actions.join(w, "Joe")
    assert w.module.clues["tully_knock"].admits
    assert sway.admission(w, c, "tully") == ("", "")


def test_an_accusation_about_nothing_in_particular_sets_no_plan_going(tmp_path):
    from rpg import sway
    from rpg.module import load_module
    from rpg.save import World
    w = World.create(tmp_path / "n.world", load_module("packs/station_nine"))
    assert sway.stir(w, "tully", "") == [] and not w.state.pending
