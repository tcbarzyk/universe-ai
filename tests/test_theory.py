"""Talking the trouble over with somebody, and quiet scenes (D-088)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_station_ten import FIVE, bring, knows, later, start  # noqa: E402

from orchestrator.llm import MockLLM  # noqa: E402
from rpg import accuse, actions, suspicion, talk, theory, writer  # noqa: E402
from rpg.turn import play_turn  # noqa: E402

TINS = "say to Rosalind Achterberg: I found eleven tins and some oats hidden under a floorboard, with a note for whoever gets left."


def prompt(w, c, pid, text, musts=()):
    return writer.brief(w, c, text, [], [], pid, list(musts))


def lights(path, extra="haruto"):
    w, c = start(path, extra)
    w.state.characters[c].place = "yard"
    later(w, c, 1, 21, 30)
    if not theory.quiet(w, c):
        pytest.skip("no lights in this game")
    return w, c


async def play(w, c, llm, **k):
    return [e async for e in play_turn(w, c, interpreter=llm, narrator=llm, speaker=llm, **k)]


def test_a_find_is_news_with_guesses_at_what_it_means(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind")
    knows(w, c, "tins_seen")
    p = prompt(w, c, "rosalind", TINS)
    assert "TURNING IT OVER TOGETHER" in p and "news to Rosalind" in p and "kindness" in p


def test_nothing_the_player_has_not_found_is_given_away(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind")
    p = prompt(w, c, "rosalind", "say to Rosalind Achterberg: So who do you think it is?")
    turning = theory.brief(w, c, "rosalind", "So who do you think it is?")
    for key in ("tins_seen", "hole_seen", "pulse_seen", "owns_winifred"):
        assert w.module.clues[key].text not in p
        assert not any(g in turning for g in w.module.clues[key].maybe)


def test_small_talk_leaves_the_case_off_the_sheet(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "winifred")
    later(w, c, 1, 13)
    bring(w, c, "mess", "winifred")
    suspicion.take_up(w, "winifred", "said:x", "haruto", 5, "Haruto is far too tidy.")
    assert "far too tidy" not in prompt(w, c, "winifred", "say to Winifred Tate: What's for tea?")
    assert "far too tidy" in prompt(w, c, "winifred", "say to Winifred Tate: Who do you suspect?")


async def test_a_find_told_in_talk_counts_and_a_question_does_not(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "mess", "rosalind")
    knows(w, c, "wrong_haruto")
    judge = MockLLM(default="{}")
    had = lambda: any(h["key"] == "wrong_haruto" for h in suspicion.held(w, "rosalind"))  # noqa: E731
    await talk.weigh(w, c, "rosalind", "say to Rosalind Achterberg: Are there labels on the ice boxes in the garage?", judge)
    assert not had()
    await talk.weigh(w, c, "rosalind", "say to Rosalind Achterberg: The boxes of ice in the garage have no label on any of them, only a stencilled number.", judge)
    assert had()


@pytest.mark.parametrize("extra", FIVE)
def test_under_the_lights_nobody_has_the_case_on_their_mind(tmp_path, extra):
    w, c = lights(tmp_path, extra)
    p = prompt(w, c, "rosalind", "say: Wow so beautiful")
    assert "A QUIET MOMENT" in p and "Annelies has never seen them" in p and p.count("best job you have had") <= p.count("### Winifred")
    for word in ("COMMON TALK", "TURNING IT OVER", "suspect", "staff list was", "six seats"):
        assert word not in p, word


def test_a_remark_to_nobody_under_the_lights_is_taken_up(tmp_path):
    w, c = lights(tmp_path)
    p = prompt(w, c, "", "Wow so beautiful")
    assert "A QUIET MOMENT" in p and "COMMON TALK" not in p and "HAS NOT TOLD" not in p


def test_the_case_can_still_be_raised_under_the_lights(tmp_path):
    w, c = lights(tmp_path)
    suspicion.take_up(w, "rosalind", "said:x", "haruto", 5, "Haruto is far too tidy.")
    p = prompt(w, c, "rosalind", "say to Rosalind Achterberg: I think Haruto lit the fire.")
    assert "not the time" in p and "far too tidy" in p and "COMMON TALK" in p


async def test_a_long_wait_does_not_skip_the_rest_of_the_lights(tmp_path):
    w, c = lights(tmp_path)
    llm = MockLLM(default='{"actions": [{"action": "wait", "target": "", "until": "midnight"}]}')
    seen = ""
    for _ in range(4):
        seen += "".join(e.get("t", "") for e in await play(w, c, llm, text="wait until midnight"))
    assert "My two would go mad" in seen and "I could tell you what it is" in seen and "Cormac starts to sing" in seen


async def test_confronting_somebody_under_the_lights_still_works(tmp_path):
    w, c = lights(tmp_path)
    knows(w, c, "lie_haruto", "log_ice")
    llm = MockLLM(default='{"manner": "They look down.", "say": "Not now. But yes.", "other": "", "other_say": ""}')
    out = await play(w, c, llm, direct={"action": "confront", "target": "haruto", "with": ["log_ice"]})
    assert out and "owns_haruto" in w.state.characters[c].clues, out


async def test_an_accusation_under_the_lights_still_counts(tmp_path):
    w, c = lights(tmp_path)
    knows(w, c, "seats", "roster", "wrong_haruto", "swings_haruto")
    llm = MockLLM(default='{"manner": "They look down.", "say": "Not now.", "other": "", "other_say": ""}')
    out = await play(w, c, llm, direct={"action": "accuse", "target": "rosalind", "who": "haruto", "charge": "extra",
                                        "with": ["seats", "roster", "wrong_haruto", "swings_haruto"]})
    out += await play(w, c, llm, text="y")
    assert w.state.stakes["named"][0] == "haruto", out
    assert "A QUIET MOMENT" not in prompt(w, c, "rosalind", "say to Rosalind Achterberg: So what now?")


async def test_nobody_is_at_their_chores_under_the_lights(tmp_path):
    w, c = lights(tmp_path)
    out = await play(w, c, MockLLM(default='{"actions": [{"action": "wait", "target": ""}]}'), text="wait")
    assert "joint of beef" not in str(out)


async def test_whoever_is_caught_out_in_the_night_is_asked_about_that(tmp_path):
    w, c = start(tmp_path, "haruto")
    bring(w, c, "yard", "haruto")
    move = w.module.moves["night_one_haruto"]
    move.tells, move.without, move.masked = ["night_haruto"], ["over"], False  # as if their face had been seen, and no coat
    knows(w, c, "night_haruto")
    w.state.meetings.append({"id": "x", "move": "night_one_haruto", "who": "haruto", "at": "yard", "beat": 3, "until": w.state.minute + 20})
    got = await talk.weigh(w, c, "haruto", "say to Haruto Endo: Where's your coat?", MockLLM(default="{}"))
    assert "wrapped their hands" in got.show and "blue checked tea towel" in got.show
    assert "jacket" not in actions.showing(w, "haruto") and "overalls" in actions.showing(w, "haruto")
    bring(w, c, "yard", "haruto")
    actions.speak(w, c, "haruto", "Where's your coat?", "I couldn't sleep.")
    got = await talk.weigh(w, c, "haruto", "say to Haruto Endo: Right. Night, then.", MockLLM(default="{}"))
    assert "wrapped their hands" not in got.show  # said once, and not at every line after


@pytest.mark.parametrize("extra,pid,known,line", [
    ("bea", "haruto", ["lie_haruto", "log_ice"], "Your ice log says the drill dropped into a hollow by the flags and warm air came up."),
    ("haruto", "haruto", ["claim_haruto", "wrong_haruto"], "The boxes in the garage have no label on any of them, just a stencilled number."),
    ("haruto", "winifred", ["tins_seen"], "I found eleven tins and a bag of oats hidden under a floorboard in the bunkroom.")])
def test_nobody_muses_on_the_evidence_against_themselves(tmp_path, extra, pid, known, line):
    w, c = start(tmp_path, extra)
    bring(w, c, "mess", pid)
    knows(w, c, *known)
    got = theory.brief(w, c, pid, line)
    assert "THIS IS ABOUT" in got and "TURNING IT OVER" not in got and "guesses" not in got
    assert {"log_ice": "It was solid", "wrong_haruto": "taken my labels off", "tins_seen": "bar what got burnt"}[known[-1]] in got
    assert w.module.clues[known[-1]].text not in got  # they are not handed more of it than the player has said
    bring(w, c, "mess", pid)
    actions.speak(w, c, pid, line, "Hm.")
    assert "THIS IS ABOUT" in theory.brief(w, c, pid, "So what does that mean?")
    assert "solid ice all the way" not in theory.brief(w, c, pid, "So who do you think it is?")  # nor do they reason from their own lie


def test_a_lie_found_out_is_the_players_to_tell(tmp_path):
    w, c = start(tmp_path, "bea")
    bring(w, c, "mess", "rosalind")
    knows(w, c, "lie_haruto", "log_ice")
    assert "hollow by the flags" not in prompt(w, c, "rosalind", "say to Rosalind Achterberg: Who do you think it is?")
    got = theory.brief(w, c, "rosalind", "Haruto's ice log says the drill dropped into a hollow and warm air came up.")
    assert "TURNING IT OVER" in got and "hollow by the flags" in got


async def test_stating_what_you_know_is_no_promise_to_keep_quiet(tmp_path):
    from rpg import leverage
    w, c = start(tmp_path, "bea")
    bring(w, c, "mess", "haruto")
    knows(w, c, "lie_haruto", "log_ice", "owns_haruto")
    judge = MockLLM(default='{"bargain": true, "offer": 1, "want": 1, "else": "", "put": 0}')
    assert leverage.offers(w, c, "haruto")[1]["id"] == leverage.QUIET
    assert await leverage.read(w, c, "haruto", "Your ice log says the drill dropped into a hollow by the flags and warm air came up", judge) is None
    for line in ("You know, that was some hollow you found", "I'll keep quiet about the hollow", "Nobody has to hear about that hollow"):
        assert (await leverage.read(w, c, "haruto", line, judge))["give"] == leverage.QUIET


@pytest.mark.parametrize("extra", FIVE)
def test_once_found_out_nobody_goes_on_being_who_they_passed_as(tmp_path, extra):
    from test_second_station_ten import named
    w, c = start(tmp_path, extra)
    knows(w, c, f"claim_{extra}")
    named(w, c, extra)
    bring(w, c, "garage", extra)
    p = prompt(w, c, extra, "say: What do you think should happen to you?")
    person = w.module.people[extra]
    for gone in (person.persona, person.want, person.background, person.shaken, "Something of yours from the winter", "WAS (\"you\" is"):
        assert gone not in p, gone
    assert "you would like the seat" in p and "STILL TO BE DECIDED" in p and "your own seat" in p
    assert not actions.clues_on_offer(w, c, extra)
    assert "being asked again" not in prompt(w, c, extra, "say: What did you make here in the winter?")
    views = set()
    for other in {*FIVE, "rosalind"} - {extra}:
        bring(w, c, "mess", other)
        q = theory.brief(w, c, other, "What do you think we should do with it?") + accuse.outcome(w, other)
        assert "STILL TO BE DECIDED" in q
        views.add(q.split("Asked what should become of it: ")[1][:60])
    assert len(views) == 5


def test_somebody_wrongly_named_is_still_themselves(tmp_path):
    w, c = start(tmp_path, "haruto")
    w.state.stakes["named"] = ("emil", w.state.minute)
    w.state.stakes["verdict"] = ("wrong", w.state.minute)
    bring(w, c, "storeroom", "emil")
    p = prompt(w, c, "emil", "say to Emil Sandoval: Are you all right?")
    assert "Valparaiso" in p and "you would like the seat" not in p


async def test_what_they_used_to_say_is_not_asked_of_them_again(tmp_path):
    from test_second_station_ten import named
    w, c = start(tmp_path, "haruto")
    knows(w, c, "claim_haruto")
    named(w, c, "haruto")
    bring(w, c, "garage", "haruto")
    got = await talk.weigh(w, c, "haruto", "say to Haruto Endo: What about those boxes of ice?", MockLLM(default='{"subject": "claim_haruto"}'))
    assert not got.clue


async def test_everybody_knows_at_once_what_was_shown(tmp_path):
    """The first thing said after the naming is answered by people who have seen it, not by the ones who had not."""
    from rpg import sway
    w, c = start(tmp_path, "haruto")
    knows(w, c, "claim_haruto")
    from rpg.actions import Event
    w.commit(Event(type="changed", character=c, data={"stake": "named", "to": "haruto", "news": "", "gone": [], "shut_in": {"haruto": "garage"}}))
    sway.moves_due(w)
    assert actions.stake_state(w, "verdict") == "right" and accuse.turned(w, "haruto")


@pytest.mark.parametrize("hid, day, hour, minute", [("breakfast_two", 2, 7, 30), ("supper_two", 2, 19, 0)])
async def test_a_scene_about_who_it_is_says_no_more_once_somebody_is_named(tmp_path, hid, day, hour, minute):
    from rpg import sway
    from test_second_station_ten import named
    w, c = start(tmp_path, "haruto")
    w.state.characters[c].place = "mess"
    later(w, c, day, hour, minute)
    if not w.state.running:
        await play(w, c, MockLLM(default='{"actions": [{"action": "look", "target": ""}]}'), text="look around")
    assert w.state.running and w.state.running["id"] == hid
    suspicion.take_up(w, "rosalind", "said:x", "emil", 9, "I found Emil's glove.")
    named(w, c, "haruto")
    stages = [s.text[:40] for s in w.module.happenings[hid].stages[w.state.running["stage"] + 1:]]
    shown = ""
    alive = [p for p in ("bea", "cormac", "winifred", "rosalind") if p not in w.state.gone]
    for pid in (alive * 2)[:6]:
        assert w.state.things[pid].at == "mess"
        who = w.module.people[pid].name
        llm = MockLLM(default="{\"actions\": [{\"action\": \"talk\", \"target\": \"%s\"}]}" % pid)
        shown += str(await play(w, c, llm, text=f"say to {who}: What do you think we should do with it?"))
    for text in ("Say what you have", "left a mark on something", "glove", *(t for t in stages if "{" not in t)):
        assert text not in shown, text
    assert "Meanwhile" not in prompt(w, c, "rosalind", "say: So?") and not actions.going_on(w, c)
    w.state.running = None
    assert suspicion.act(w, c) is None and suspicion.spread(w, c) == [] and sway.act_due(w) == []
