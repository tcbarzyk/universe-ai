"""Scenes that move people and keep a figure unrecognised, and that the town's story can be finished. SPOILERS."""

import asyncio
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions, agency, needs, sway, turn, favours
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "gallow_cross"


def new(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    w = World.create(tmp_path / "g.world", load_module(PACK))
    return w, actions.join(w, "Ash", [])


def go(w, c, place, at=None):
    w.commit(Event(type="moved", character=c, data={"to": place, "minutes": 0}))
    if at is not None:
        w.commit(Event(type="waited", character=c, data={"minutes": at - w.state.minute}))


def test_a_stranger_in_a_scene_is_unnamed_until_approached_and_then_leaves(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "lane", at=1260)
    actions.unfold(w, c)
    seen = [p.name for p in actions.observe(w, c).people]
    assert "cloaked figure" in seen and "Aveline Crouch" not in seen
    notes = actions.unmask(w, c, "the figure")
    assert "Aveline Crouch" in notes[0] and notes[1].startswith("Clue:")
    assert "Aveline Crouch" in [p.name for p in actions.observe(w, c).people]
    while w.state.running:
        actions.unfold(w, c)
    assert w.state.things["aveline"].at == "church"
    assert "Aveline Crouch" not in [p.name for p in actions.observe(w, c).people]


def test_freeing_him_needs_the_gate_open_and_nobody_watching(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    deed = "escape with Nye: get him out of the gaol and away"
    for setup, why in ((None, "shut"), (Event(type="opened", character=c, data={"item": "cellgate"}), "watching")):
        if setup:
            w.commit(setup)
        try:
            actions.change(w, c, deed)
            raise AssertionError("should not have worked")
        except actions.Unbacked as e:
            assert why in str(e)
    w.commit(Event(type="waited", character=c, data={"minutes": 1320 - w.state.minute}))  # ten at night
    try:
        actions.change(w, c, deed)
        raise AssertionError("should have asked first")
    except actions.ActionError as e:
        assert "(y/n)" in str(e)
    for _ in range(20):
        if w.state.stakes["nye"][0] == "fled":
            break
        actions.change(w, c, deed)
        w.commit(Event(type="waited", character=c, data={"minutes": 1}))
    assert w.state.stakes["nye"][0] == "fled" and "nye" in w.state.gone


def test_a_phrase_holding_a_name_is_not_a_call_to_someone_absent(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    assert turn._absent(w, c, "come on nye, lets go") == ""
    assert turn._absent(w, c, "aveline has admitted it, he was framed") == ""
    assert turn._absent(w, c, "aveline, did you do it?") == "Aveline Crouch"


def test_every_ending_can_be_reached(tmp_path):
    m = load_module(PACK)
    states = [{}, {"nye": "cleared", "plate": "sold"}, {"nye": "cleared"}, {"nye": "fled"}, {"nye": "respited"},
              {"gallows": "down"}]
    titles = set()
    for i, want in enumerate(states):
        w, c = new(tmp_path / str(i))
        for stake, to in want.items():
            w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": ""}))
        titles.add(actions._decide(w).split(".")[0])
    assert titles == {e.title for e in m.endings}


def test_the_priest_and_the_reeve_can_be_moved(tmp_path):
    w, c = new(tmp_path)
    assert sway.stir(w, "odo", "copies")
    w.commit(Event(type="waited", character=c, data={"minutes": 60}))
    assert sway.moves_due(w) == [("odo_confesses", True)]
    assert w.state.stakes["nye"][0] == "cleared" and w.state.stakes["plate"][0] == "sold"


def test_once_he_is_cleared_nobody_speaks_as_if_he_were_not(tmp_path):
    w, c = new(tmp_path)
    assert any("hang him at dawn" in x for x in actions.stands(w, "reeve"))
    assert any("hangs at dawn" in x for x in actions.common_talk(w))
    w.commit(Event(type="changed", character=c, data={"stake": "nye", "to": "cleared", "news": "He is cleared."}))
    assert not any("hang him at dawn" in x for x in actions.stands(w, "reeve"))
    assert not any("hangs at dawn" in x for x in actions.common_talk(w))
    go(w, c, "gaol")
    w.commit(Event(type="opened", character=c, data={"item": "cellgate"}))
    assert actions.deeds_here(w, c) == []  # there is no longer a jailbreak to make
    assert actions.mystery(w, c)["clues"][0]["from"] == "word in town"


def test_what_someone_has_admitted_stays_admitted(tmp_path):
    w, c = new(tmp_path)
    actions.learn(w, c, "confession")
    assert any("do not deny" in x for x in actions.stands(w, "aveline"))


def test_a_locked_in_man_goes_nowhere(tmp_path):
    w, c = new(tmp_path)
    assert actions.confined(w, "nye")
    w.commit(Event(type="intends", data={"person": "nye", "act": "confront", "target": "odo", "text": "x", "from": "Ash",
                                         "now": True, "due": w.state.minute, "matter": ""}))
    w.commit(Event(type="waited", character=c, data={"minutes": 5}))
    assert sway.act_due(w) == [] and w.state.things["nye"].at == "gaol"
    w.commit(Event(type="opened", character=c, data={"item": "cellgate"}))
    assert not actions.confined(w, "nye") and sway.act_due(w)


def test_the_daybook_can_be_read_and_the_bell_can_go_on_the_goose(tmp_path):
    w, c = new(tmp_path)
    assert "9 lb tin" in actions.writing(w, "daybook")
    go(w, c, "lane")
    w.commit(Event(type="took", character=c, data={"item": "bell"}))
    w.commit(Event(type="placed", character=c, data={"item": "bell", "where": "on", "other": "goose"}))
    needs.come_about(w, c)
    assert "bell" in w.state.needs_met


def test_a_hatch_that_only_sticks_is_pushed_open_on_the_way_through(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "lane")
    actions.move(w, c, "loft")
    assert w.state.characters[c].place == "loft" and "hatch" in w.state.opened


def told(world, cid, speaker):
    async def run():
        return [e async for e in turn.meetings(world, cid, speaker, None)]
    return "".join(e.get("t") or e.get("say") or "" for e in asyncio.run(run()))


def sets_off(w, c):
    w.commit(Event(type="intends", data={"person": "odo", "act": "tell", "target": "reeve", "text": "The plate was sold.",
                                         "from": "Ash", "now": True, "due": w.state.minute + 8, "matter": ""}))


def test_following_someone_gets_you_there_as_they_do_and_shows_it_from_the_start(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "church")
    sets_off(w, c)
    assert agency.heading(w, "odo") == "hall"
    w.commit(Event(type="moved", character=c, data={"to": "hall", "minutes": 3}))
    w.commit(Event(type="hastened", character=c, data={"who": "odo"}))
    assert sway.act_due(w)
    speaker = MockLLM(default="Listen.")
    first = told(w, c, speaker)
    assert turn._talking_here(w, c)  # part told: waiting now is listening
    then = told(w, c, speaker)
    assert "comes looking for" in first and first.count("Listen.") == 2
    assert not turn._talking_here(w, c) and actions.current_block(w, "reeve") is not None
    assert actions.current_block(w, "odo") is None
    assert "comes looking for" not in then and then.count("Listen.") == 1
    assert told(w, c, speaker) == ""


def test_a_meeting_waits_a_while_for_you_and_then_is_over(tmp_path):
    for i, (late, heard) in enumerate(((10, True), (30, False))):
        w, c = new(tmp_path / str(i))
        go(w, c, "church")
        sets_off(w, c)
        w.commit(Event(type="waited", character=c, data={"minutes": 8}))
        assert sway.act_due(w) and told(w, c, MockLLM()) == ""  # not there to hear it
        w.commit(Event(type="waited", character=c, data={"minutes": late}))
        go(w, c, "hall")
        assert bool(told(w, c, MockLLM(default="Listen."))) is heard


def test_the_words_of_a_meeting_follow_how_it_was_settled(tmp_path):
    w, _ = new(tmp_path)
    meeting = {"who": "reeve", "with": "odo", "act": "confront", "about": "You sold it.", "gives": True}
    assert "admit" in turn._beats(w, meeting)[1][1]
    assert "stand your ground" in turn._beats(w, {**meeting, "gives": False})[1][1]


def test_turning_on_someone_in_the_room_is_the_answer_and_is_told_once(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "church")
    sway._decide(w, c, "odo", "confront", "reeve", "You sold it.", [])
    assert sway.turns_to(w, "odo") == ""  # the reeve is elsewhere: they answer, then set off
    w.state.plans.clear()
    w.commit(Event(type="overtaken", character=c, data={"who": "reeve", "at": "church", "until": w.state.minute + 60}))
    sway._decide(w, c, "odo", "confront", "reeve", "You sold it.", [])
    assert sway.turns_to(w, "odo") == w.state.things["reeve"].name
    assert sway.act_due(w)
    speaker = MockLLM(default="Listen.")
    assert "comes looking for" not in told(w, c, speaker)

    async def refused():
        return [e async for e in turn.meetings(w, c, speaker, None, False)]
    assert asyncio.run(refused()) == []  # a line that did nothing does not move it on


def asked(**more):
    return {"trying": True, "claim": "", "about": "", "harms": False, "threat": False, "act": "none", "target": "",
            "doer": "", "fits": "unknown", "suits": "neutral", "same_as": "", "corrects": False,
            "proof": [], "matter": "", "blames": "", **more}


def god(tmp_path):
    w = World.create(tmp_path / "g.world", load_module(Path(__file__).resolve().parents[1] / "packs" / "gallow_cross"))
    return w, actions.join(w, "Ash", ["god"])


def test_someone_talked_into_it_hands_over_opens_and_is_no_longer_watching(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "gaol")
    assert actions.confined(w, "nye")
    notices, _ = sway.sway(w, c, "bram", asked(act="open", target="Nye"))
    assert "Bram Stott opens the iron gate." in notices and not actions.confined(w, "nye")
    assert "bram" in w.state.allowed
    sway.sway(w, c, "bram", asked(act="give", target="key"))
    assert w.state.things["gaolkey"].at == f"character:{c}"
    assert any("no longer have the gaol key" in x for x in actions.stands(w, "bram"))


def test_nobody_does_what_they_cannot_and_big_favours_are_hard(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    sway.sway(w, c, "nye", asked(act="open", target="iron gate"))  # no key
    sway.sway(w, c, "bram", asked(act="open", target="iron gate"))  # no gift of the gab
    assert actions.confined(w, "nye") and "cellgate" not in w.state.opened


def test_company_goes_where_you_go(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "gaol")
    sway.sway(w, c, "bram", asked(act="come"))
    w.commit(Event(type="moved", character=c, data={"to": "square", "minutes": 3}))
    assert w.state.things["bram"].at == "square"


def test_someone_sent_can_get_it_out_of_another(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "lane")
    sway.sway(w, c, "tib", asked(claim="Nye is innocent.", about="Nye Fletcher", act="open", target="Nye",
                                 doer="Bram Stott", matter="doubt"))
    w.commit(Event(type="waited", character=c, data={"minutes": 15}))
    assert sway.act_due(w) and "cellgate" in w.state.opened
    assert w.state.meetings[-1]["asked"] and w.state.meetings[-1]["gives"]


def test_asking_what_cannot_be_done_is_only_talk_and_an_opened_gate_is_known(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "gaol")
    notices, told = sway.sway(w, c, "nye", asked(act="go", target="the night"))
    assert not notices and "will not happen" in told
    sway.sway(w, c, "bram", asked(act="open", target="Nye"))
    assert any("nothing keeps you in" in x for x in actions.stands(w, "nye"))
    assert any("iron gate is open" in x for x in actions.stands(w, "bram"))


def accused(who, **more):
    return asked(claim="You did it.", about=who, harms=True, **more)


def test_pressing_hard_enough_makes_someone_own_up(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "church")
    notices, show = sway.sway(w, c, "odo", accused("Father Odo"))
    assert "needs 16" in notices[0] and not w.state.pending and "will not own" in show
    (tmp_path / "b").mkdir()
    w, c = god(tmp_path / "b")
    go(w, c, "church")
    notices, show = sway.sway(w, c, "odo", accused("Father Odo"))
    assert "odo_confesses" in w.state.pending and "give in" in show


def test_how_well_it_was_put_carries_to_whoever_it_is_taken_to(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "lane")
    sway.sway(w, c, "tib", asked(claim="Father Odo took the plate.", about="Father Odo", harms=True,
                                 act="confront", target="Father Odo"))
    w.commit(Event(type="waited", character=c, data={"minutes": 15}))
    assert sway.act_due(w) and "odo_confesses" in w.state.pending


def test_a_habit_shows_only_now_and_then(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "gaol")
    assert "Food is on your mind" in needs.on_their_mind(w, c, "bram")
    actions.remember(w, c, "bram", "You said something.")
    assert "Food" not in needs.on_their_mind(w, c, "bram")


def test_someone_who_has_given_in_knows_it_and_can_be_hurried_along(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "church")
    sway.sway(w, c, "odo", accused("Father Odo"))
    assert any("do not go back on it" in x for x in actions.stands(w, "odo"))
    notices, _ = sway.sway(w, c, "odo", asked(act="tell", target="Joan Harbin"))
    assert "Father Odo will not put it off any longer." in notices and not w.state.intents
    assert not sway.moves_due(w)  # it is a walk from the church to the hall
    w.commit(Event(type="waited", character=c, data={"minutes": 10}))
    assert sway.moves_due(w) == [("odo_confesses", True)]
    assert any("it is known" in x for x in actions.stands(w, "odo"))


def test_an_errand_with_no_statement_still_carries_what_was_said(tmp_path):
    w, c = god(tmp_path)
    go(w, c, "lane")
    sway.sway(w, c, "tib", asked(act="confront", target="Father Odo", blames="Father Odo",
                                 said="Go and have it out with Odo, the thief"))
    assert "the thief" in w.state.intents[0]["text"] and w.state.intents[0]["about"] == "odo"


def test_sent_to_where_they_meant_to_confess_they_do_it_on_arriving(tmp_path):
    w, c = new(tmp_path)
    w.commit(Event(type="resolves", data={"move": "odo_confesses", "due": w.state.minute + 45}))
    favours.do(w, c, "odo", {"act": "go", "place": "hall"})
    assert not sway.moves_due(w)  # still on the road
    w.commit(Event(type="waited", character=c, data={"minutes": 10}))
    assert sway.moves_due(w) == [("odo_confesses", True)]


def test_waiting_asks_no_model(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "church")
    silent = MockLLM(default="Somebody rambles.")

    async def run():
        return [e async for e in turn.play_turn(w, c, interpreter=silent, narrator=silent, speaker=silent,
                                                direct={"action": "wait"}, teller=silent)]

    events = asyncio.run(run())
    assert any(e.get("t", "").startswith("You wait 1 hour. It is now") for e in events), events
    assert not silent.calls and not any("say" in e for e in events)
