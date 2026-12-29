"""A murder in the night by somebody nobody can make out, and what happens when they come for the player (D-090)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_station_ten import FIVE, bring, knows, later, start  # noqa: E402

from orchestrator.llm import MockLLM  # noqa: E402
from rpg import accuse, actions, ambush, suspicion, sway, wants, writer  # noqa: E402
from rpg.actions import Event  # noqa: E402
from rpg.save import World  # noqa: E402
from rpg.turn import play_turn  # noqa: E402

PAIRS = [(x, v) for x in FIVE for v in FIVE if x != v]


def night(w, c, hours=6, day=2, close=True):
    """A night goes by, a quarter of an hour at a time. `close`: Rosalind is on to whoever it is, so it does not wait."""
    w.state.characters[c].place = "bunkroom"
    if close:
        suspicion.take_up(w, "rosalind", "said:test", actions.stake_state(w, "extra"), 9, "I am sure of it.")
    later(w, c, day, 0, 0)
    for _ in range(hours * 4):
        w.commit(Event(type="waited", character=c, data={"minutes": 15}))
        sway.moves_due(w)


def dead(w):
    return actions.stake_state(w, "killed")


def murdered(path, extra, victim):
    w, c = start(path, extra)
    for stake, to in (("night", "one"), ("killed", victim), ("murder", "done"), ("found", victim), ("grief", "yes")):
        w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": "", "gone": [victim] if stake == "killed" else [], "shut_in": {}}))
    w.state.things["body"].at = "yard"
    return w, c


@pytest.mark.parametrize("extra", FIVE)
def test_somebody_is_killed_and_everybody_knows_by_breakfast(tmp_path, extra):
    w, c = start(tmp_path, extra)
    night(w, c, 8)
    victim = dead(w)
    assert victim in FIVE and victim != extra and victim in w.state.gone and w.state.things[victim].at == ""
    assert w.state.things["body"].at == w.state.things["ice_bar"].at == "yard" and actions.stake_state(w, "found") == victim
    assert actions.stake_state(w, "framed") not in (victim, extra)
    w.state.characters[c].place = "yard"
    body = next(t for t in actions.observe(w, c).items if t.id == "body")
    assert w.module.people[victim].name.split()[0] in body.description
    assert 1440 < w.state.stakes["killed"][1] < 1440 + 300  # in the night, not at breakfast


def test_it_is_not_always_the_same_person(tmp_path):
    """Asleep in the same room as the player is no protection: nobody sees them get up."""
    dead_ = set()
    for n in range(10):
        w, c = start(tmp_path, "bea") if not n else (w, c)
        w.state.seed = f"s{n}"
        w.state.characters[c].place = "bunkroom"
        later(w, c, 2, 0, 0) if not n else None
        dead_.add(wants.lot(w, "kill_bea"))
    assert len(dead_) >= 3 and "bea" not in dead_


def test_whoever_is_out_is_missing_and_not_named(tmp_path):
    w, c = start(tmp_path, "bea")
    w.state.characters[c].place = "yard"
    later(w, c, 2, 0, 0)
    for _ in range(40):
        w.commit(Event(type="waited", character=c, data={"minutes": 5}))
        sway.moves_due(w)
        if "night_one_bea" in w.state.made:
            break
    assert w.state.things["bea"].at == "" and "bea" not in {p.id for p in actions.observe(w, c).people}
    assert not any(m.get("move") == "night_one_bea" for m in w.state.meetings)


@pytest.mark.parametrize("extra", FIVE)
def test_nobody_dies_while_it_is_locked_in(tmp_path, extra):
    w, c = start(tmp_path, extra)
    w.commit(Event(type="changed", character=c, data={"stake": "alarm", "to": "quiet", "news": "", "gone": [], "shut_in": {extra: "storeroom"}}))
    night(w, c, 7)
    assert dead(w) == "nobody" and not w.state.attack and actions.stake_state(w, "murder") == "none"


def test_no_seen_text_gives_the_masked_one_away(tmp_path):
    w, _ = start(tmp_path, "bea")
    m = w.module
    for k, mv in m.moves.items():
        if mv.masked:
            assert not any(p.name.split()[0] in mv.seen for p in m.people.values()), k
            assert set(mv.tells) <= {"figure"}
    for a in (a for a in m.attacks.values() if a.ends):  # not the one made in front of everybody
        for t in (a.comes, a.lost, a.fled, a.caught, a.called):
            assert not any(p.name.split()[0] in t for p in m.people.values())


@pytest.mark.parametrize("extra, victim", PAIRS)
def test_it_can_still_be_proved_whoever_is_dead(tmp_path, extra, victim):
    """Two things that show who it is, with nothing in them that only the dead could tell."""
    w, c = murdered(tmp_path, extra, victim)
    m = w.module
    case = next(k for k in m.cases if k.who == extra)
    live = lambda k: m.clues[k].source != victim  # noqa: E731
    assert any(all(live(k) for k in pair) and "night" not in "".join(pair) for pair in case.parts["who"].pointers)
    assert any(all(live(k) for k in pair) for pair in case.parts["added"].pointers)


@pytest.mark.parametrize("extra, victim", PAIRS)
def test_the_living_talk_of_it_and_the_dead_are_not_there(tmp_path, extra, victim):
    w, c = murdered(tmp_path, extra, victim)
    name = w.module.people[victim].name
    for pid in ({*FIVE, "rosalind"} - {victim}):
        for other in {*FIVE, "rosalind"} - {victim, pid}:
            w.state.things[other].at = "kitchen"  # one at a time: the writer has the sheet of whoever else is there
        bring(w, c, "mess", pid)
        p = writer.brief(w, c, "say: What happened?", [], [], pid, [])
        assert f"{name} is dead" in p and ("There has been a murder" in p or pid == "rosalind")
        assert ("It was you who did the murder" in p) == (pid == extra)
        assert victim not in {x.id for x in actions.observe(w, c).people}


@pytest.mark.parametrize("fate, title", [("gone", "Room to spare"), ("left", "Leave the radio on"), ("flown", "A seat for everybody"), ("open", "It takes its seat")])
def test_the_endings_count_the_dead(tmp_path, fate, title):
    w, c = murdered(tmp_path, "haruto", "bea")
    for stake, to in (("named", "haruto"), ("verdict", "right"), ("fate", fate)):
        w.commit(Event(type="changed", character=c, data={"stake": stake, "to": to, "news": "", "gone": [], "shut_in": {}}))
    if fate == "open":
        bring(w, c, "garage", "haruto")
        deeds = [x["deed"] for x in accuse.choices(w)]
        assert any("fly home with the rest" in d for d in deeds) and not any("your own seat" in d for d in deeds)
    text = actions._decide(w)
    assert text.startswith(title) and "boys were at the airport with a banner. Nobody" in text and "She has not smoked since" not in text


def test_nobody_named_with_somebody_dead(tmp_path):
    w, c = murdered(tmp_path, "haruto", "bea")
    assert actions._decide(w).startswith("Six for six")


async def out_there(tmp_path, extra="winifred", place="garage"):
    w, c = start(tmp_path, extra)
    w.state.characters[c].place = place
    later(w, c, 2, 23, 30)
    w.state.running = None
    for p in w.module.people:
        assert w.state.things[p].at != place
    assert "pipe" in ambush.comes(w, c)
    return w, c


async def turn(w, c, text, **k):
    llm = MockLLM(default="{}")
    return [e async for e in play_turn(w, c, text=text, interpreter=llm, narrator=llm, speaker=llm, **k)]


@pytest.mark.parametrize("text, way", [
    ("I swing my spanner at its head", "fought"), ("grab the mask and pull it off", "fought"), ("run to the kitchen door", "ran"),
    ("leg it", "ran"), ("scream for help", "called"), ("say: who are you?", "froze"), ("look around", "froze")])
async def test_however_it_is_met_it_ends_in_one_turn_and_nobody_dies(tmp_path, text, way):
    w, c = await out_there(tmp_path)
    out = await turn(w, c, text)
    assert not w.state.attack and w.state.attacked and [e for e in w.history() if e.type == "fought_off"][-1].data["way"] == way
    assert out and not w.state.characters[c].dead and actions.stake_state(w, "hunted") == "yes"
    assert not ambush.comes(w, c)  # once is enough
    assert way == "fought" or "night_winifred" not in w.state.characters[c].clues


async def test_getting_hold_of_it_tells_something(tmp_path):
    got = set()
    for i in range(12):
        (tmp_path / str(i)).mkdir()
        w, c = await out_there(tmp_path / str(i))
        w.commit(Event(type="waited", character=c, data={"minutes": i}))  # the dice go by the minute
        await turn(w, c, "hit it")
        got.add("night_winifred" in w.state.characters[c].clues)
    assert got == {True, False}


async def test_it_does_not_come_in_company_or_in_the_warm_or_once_it_is_caught(tmp_path):
    for i, (place, company, who) in enumerate([("mess", False, ""), ("garage", True, ""), ("garage", False, "winifred")]):
        (tmp_path / str(i)).mkdir()
        w, c = start(tmp_path / str(i), "winifred")
        later(w, c, 2, 23, 30)
        w.state.running = None
        w.state.characters[c].place = place
        if company:
            bring(w, c, place, "emil")
        if who:
            w.commit(Event(type="changed", character=c, data={"stake": "named", "to": who, "news": "", "gone": [], "shut_in": {}}))
        assert not ambush.comes(w, c)


def test_nobody_waits_for_something_only_the_dead_could_do(tmp_path):
    from rpg import needs
    w, c = murdered(tmp_path, "bea", "haruto")
    later(w, c, 2, 9, 0)
    assert "hands" not in dict(needs.open_needs(w)) and "hands" in w.module.needs
    later(w, c, 2, 22, 0)
    assert w.state.stakes["burns"][0] == "raw"  # nor does Bea dress the hands of a dead man


def test_with_no_cormac_the_cable_goes_up_all_the_same(tmp_path):
    from test_station_ten import do
    w, c = murdered(tmp_path, "bea", "cormac")
    w.state.characters[c].place = "mast"
    do(w, c, "haul the aerial cable up the mast on your own")
    assert actions.stake_state(w, "aerial") == "up"


def test_playing_it_back_gives_the_same_night(tmp_path):
    w, c = start(tmp_path, "emil")
    night(w, c, 7)
    path = next(tmp_path.glob("*.world"))
    again = World.load(path)
    assert again.state.gone == w.state.gone and again.state.stakes == w.state.stakes
    assert again.state.things["body"].at == w.state.things["body"].at == "yard"


def test_once_there_is_a_seat_for_everybody_nobody_says_there_is_not(tmp_path):
    for victim, has in (("", True), ("bea", False)):
        (tmp_path / (victim or "none")).mkdir()
        w, c = murdered(tmp_path / victim, "haruto", victim) if victim else start(tmp_path / "none", "haruto")
        for p in FIVE:
            w.state.things[p].at = "kitchen"
        bring(w, c, "mess", "rosalind")
        p = writer.brief(w, c, "say: Could we all go home?", [], [], "rosalind", [])
        assert ("by drawing lots" in p) == has and ("nobody would have to stay" in p) != has


def test_somebody_in_front_of_them_is_not_agreed_to_be_missing(tmp_path):
    w, c = start(tmp_path, "cormac")
    later(w, c, 1, 23, 30)
    bring(w, c, "bunkroom", "haruto", "winifred")
    p = writer.brief(w, c, "say to Haruto Endo: Winifred's bunk is empty. Where did Winifred go?", [], [], "haruto", [])
    assert "Winifred Tate is here in this room, asleep" in p
    w.commit(Event(type="changed", character=c, data={"stake": "alarm", "to": "quiet", "news": "", "gone": [], "shut_in": {"emil": "storeroom"}}))
    p = writer.brief(w, c, "say to Haruto Endo: Where is Emil?", [], [], "haruto", [])
    assert "Emil Sandoval (The storeroom, locked in)" in p and "Emil Sandoval is locked in at The storeroom" in p


def test_a_look_at_an_empty_chair_does_not_lose_the_answer(tmp_path):
    w, c = murdered(tmp_path, "bea", "haruto")
    bring(w, c, "mess", "cormac")
    assert writer.present(w, c, 'He looks at the empty place where Haruto used to sit. "I never thought it," he says.', "cormac")
    assert not writer.present(w, c, 'Haruto sits down at the table. "Morning," he says.', "cormac")


def test_asking_somebody_to_come_away_is_not_a_bargain(tmp_path):
    from rpg import leverage
    w, c = start(tmp_path, "winifred")
    w.state.running = None
    bring(w, c, "mess", "haruto", "rosalind")
    knows(w, c, "owns_haruto")
    assert not leverage.offering(w, c, "Haruto, come with me to the kitchen where nobody can hear. You're going to tell me what's under that ice.")
    assert leverage.offering(w, c, "Haruto, come with me and I'll keep quiet about the ice")


def test_the_morning_after_is_about_the_dead(tmp_path):
    w, c = start(tmp_path, "bea")
    stages = [s for s in w.module.happenings["breakfast_two"].stages if s.votes == "round"]
    assert [s.when.get("murder") for s in stages] == ["none", "done"]


def test_the_dead_are_not_said_to_have_just_stepped_out(tmp_path):
    w, c = murdered(tmp_path, "bea", "cormac")
    bring(w, c, "mess", "winifred")
    p = writer.brief(w, c, "say to Winifred Tate: Where would Cormac have gone?", [], [], "winifred", [])
    assert "Cormac Daly IS DEAD" in p and "DEAD, as everybody knows" in p and "Cormac Daly is dead.)" in p
    assert "out of reach for now" not in p
    w.commit(Event(type="changed", character=c, data={"stake": "found", "to": "nobody", "news": "", "gone": [], "shut_in": {}}))
    p = writer.brief(w, c, "say to Winifred Tate: Where would Cormac have gone?", [], [], "winifred", [])
    assert "Nobody has seen Cormac Daly" in p and "IS DEAD" not in p and "DEAD, as" not in p


def test_whoever_is_locked_in_does_not_wander_off_in_the_telling(tmp_path):
    w, c = start(tmp_path, "emil")
    w.commit(Event(type="changed", character=c, data={"stake": "alarm", "to": "quiet", "news": "", "gone": [], "shut_in": {"haruto": "storeroom"}}))
    w.state.characters[c].place = "storeroom"
    p = writer.brief(w, c, "say to Haruto Endo: Show me the labels in the garage.", [], [], "haruto", [])
    assert "Haruto Endo is locked in here, at The storeroom" in p


@pytest.mark.parametrize("line, told", [
    ("Winifred's bunk is empty, curtain open. Where did she go?", True), ("Wake up. Winifred isn't here!", True), ("Where's Winifred?", True),
    ("Winifred is missing", True), ("Where was Winifred on Monday night?", False), ("Winifred isn't telling us something", False),
    ("Is Emil's bunk empty?", False), ("Winifred is not in on it", False)])
def test_the_game_says_so_when_somebody_called_missing_is_right_there(tmp_path, line, told):
    w, c = start(tmp_path, "cormac")
    later(w, c, 1, 23, 30)
    w.state.running = None
    w.state.meetings.clear()
    bring(w, c, "bunkroom", "haruto", "winifred")
    out = writer.right_here(w, c, "haruto", line)
    assert bool(out) == told and (not told or out == [("Winifred Tate", True)])


async def test_nobody_is_asked_to_agree_that_a_sleeper_has_gone(tmp_path):
    w, c = start(tmp_path, "cormac")
    later(w, c, 1, 23, 30)
    w.state.running = None
    bring(w, c, "bunkroom", "haruto", "winifred")
    llm = MockLLM(default='She went to the mess, I think.')
    out = [e async for e in writer.scene(w, c, "say to Haruto Endo: Winifred's bunk is empty.", [], [], "haruto", llm, llm)]
    assert out == [{"notice": "Winifred Tate is right here, asleep."}]


@pytest.mark.parametrize("extra", ["bea", "emil"])
def test_blaming_the_one_whose_glove_it_was_ends_badly(tmp_path, extra):
    from test_station_ten import name
    w, c = start(tmp_path, extra)
    night(w, c, 8)
    later(w, c, 2, 8, 30)
    who = actions.stake_state(w, "framed")
    name(w, c, who, ["seats", "roster", f"gone_{who}", f"glove_{who}"])
    assert actions.stake_state(w, "verdict") == "wrong"
    w.state.stakes["aerial"][0] = "burnt"
    w.state.made.append("cable")
    later(w, c, 4, 11)
    assert w.module.endings[w.state.ending].title == "One too many"


async def test_the_body_is_told_of_on_going_back_and_not_left_in_a_list(tmp_path):
    w, c = murdered(tmp_path, "bea", "cormac")
    w.state.running = None
    w.state.meetings.clear()
    for p in FIVE:
        if p != "cormac":
            w.state.things[p].at = "bunkroom"
    w.state.characters[c].visited += ["yard", "mess", "garage"]
    w.state.characters[c].place = "mess"
    llm = MockLLM(default="{}")

    async def go(to):
        return "".join(e.get("t", "") for e in [e async for e in play_turn(w, c, direct={"action": "move", "target": to}, interpreter=llm, narrator=llm, speaker=llm)])
    first = await go("yard")
    assert first.startswith("You head back to The yard") and "Cormac, on his side in the snow" in first and "still lying" not in first
    assert "Cormac" not in await go("garage")
    again = await go("yard")
    assert "Cormac's body is still lying here." in again and "on his side" not in again


def out_at_night(path, away="mess", minutes=0):
    """The killing done while the player is in `away`, `minutes` ago, and everybody else in bed."""
    w, c = start(path, "bea")
    w.state.running = None
    w.state.meetings.clear()
    w.commit(Event(type="waited", character=c, data={"minutes": 1500 - w.state.minute}))
    w.state.running = None
    w.state.meetings.clear()
    for p in FIVE + ["rosalind"]:
        w.state.things[p].at = "bunkroom"
    w.state.characters[c].visited += ["yard", "mess", "garage"]
    w.state.characters[c].place = away
    w.state.stakes["night"] = ["one", 1480]
    w.commit(Event(type="resolved", data={"move": "kill_bea", "done": True, "until": 1530, "drawn": {"killed": "cormac"}, "killed": "cormac"}))
    if minutes:
        w.commit(Event(type="waited", character=c, data={"minutes": minutes}))
    return w, c


async def typed(w, c, **k):
    llm = MockLLM(default="{}")
    out = [e async for e in play_turn(w, c, interpreter=llm, narrator=llm, speaker=llm, **k)]
    return "".join(e.get("t", "") + e.get("notice", "") for e in out)


@pytest.mark.parametrize("minutes, met", [(0, True), (2, True), (20, False)])
async def test_coming_along_within_a_few_minutes_still_finds_them_there(tmp_path, minutes, met):
    w, c = out_at_night(tmp_path, minutes=minutes)
    out = await typed(w, c, direct={"action": "move", "target": "yard"})
    assert ("standing over them" in out) == met and ("figure" in w.state.characters[c].clues) == met
    assert "Cormac, on his side in the snow" in out  # and who it was, either way
    if met:
        assert out.index("standing over them") < out.index("Cormac, on his side")
        assert "standing over them" not in await typed(w, c, direct={"action": "wait", "minutes": 1})


@pytest.mark.parametrize("line", ["chase person", "chase them!", "I run after it", "Quickly, follow the figure", "go after them", "tackle him", "try to catch the killer"])
async def test_going_after_them_leads_somewhere(tmp_path, line):
    w, c = out_at_night(tmp_path)
    await typed(w, c, direct={"action": "move", "target": "yard"})
    out = await typed(w, c, text=line)
    assert "still swinging" in out and w.state.characters[c].place == "mess" and "dry_mask" in w.state.characters[c].clues
    assert "long gone" in await typed(w, c, text=line)


@pytest.mark.parametrize("line", ["follow the rope line", "go after Emil", "look at the body", "stop and think", "hit the lamp post"])
async def test_not_everything_is_a_chase(tmp_path, line):
    w, c = out_at_night(tmp_path)
    await typed(w, c, direct={"action": "move", "target": "yard"})
    assert ambush.chase(w, c, line) == []


async def test_going_after_whoever_attacked_you_is_answered(tmp_path):
    w, c = out_at_night(tmp_path)
    w.state.characters[c].place = "yard"
    w.commit(Event(type="attacked", character=c, data={"key": "night_bea"}))
    ambush.settle(w, c, "I run", None)
    assert "nobody to be seen" in str(ambush.chase(w, c, "chase it"))


async def test_a_line_of_what_the_player_does_is_not_made_into_a_thing(tmp_path):
    from rpg.resolve import find
    w, c = out_at_night(tmp_path)
    w.state.characters[c].place = "yard"
    n = len(w.state.things)
    assert await find(w, c, "chase after someone who has left, pursuing a person through the yard", MockLLM(default="{}")) is None
    assert len(w.state.things) == n


async def test_a_long_wait_stops_when_somebody_is_killed_in_front_of_you(tmp_path):
    w, c = out_at_night(tmp_path)  # only for the hour and the empty yard: the killing itself is put back
    w.state.made.remove("kill_bea")
    w.state.gone.remove("cormac")
    w.state.masked.clear()
    w.state.stakes["murder"], w.state.stakes["killed"] = ["none", 0], ["nobody", 0]
    w.state.things["body"].at, w.state.things["cormac"].at = "", "bunkroom"
    w.state.characters[c].place = "yard"
    w.state.errands.clear()
    suspicion.take_up(w, "rosalind", "said:test", "bea", 9, "I am sure of it.")
    w.commit(Event(type="resolves", data={"move": "kill_bea", "due": w.state.minute + 5, "now": True}))
    out, start_at = "", w.state.minute
    for _ in range(4):
        out += await typed(w, c, direct={"action": "wait", "minutes": 200})
        if "standing over them" in out:
            break
    assert "standing over them" in out and w.state.minute <= start_at + 5 + 120 + 200
    assert "still swinging" in await typed(w, c, text="chase them")


@pytest.mark.parametrize("extra, victim", [("bea", "cormac"), ("cormac", "bea"), ("bea", "haruto"), ("bea", "winifred"), ("bea", "emil")])
@pytest.mark.parametrize("how", ["bell", "shout"])
async def test_waking_everybody_wakes_everybody(tmp_path, extra, victim, how):
    w, c = start(tmp_path, extra)
    w.commit(Event(type="waited", character=c, data={"minutes": 1500 - w.state.minute}))
    w.state.running = None
    w.state.meetings.clear()
    for p in FIVE + ["rosalind"]:
        w.state.things[p].at = "bunkroom"
    w.state.characters[c].visited += ["yard", "mess"]
    w.state.characters[c].place = "mess" if how == "bell" else "yard"
    w.state.stakes["night"] = ["one", 1480]
    w.commit(Event(type="resolved", data={"move": f"kill_{extra}", "done": True, "until": 1530, "drawn": {"killed": victim}, "killed": victim}))
    w.commit(Event(type="changed", character=c, data={"stake": "alarm", "to": "rung", "news": "", "gone": [], "shut_in": {}}))
    w.state.characters[c].place = "mess"
    out = await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert "Rosalind counts heads" in out and "You tell her." in out
    alive = {p for p in FIVE if p != victim} | {"rosalind"}
    assert alive == set(w.state.people_at("mess"))
    out += await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert "What were you doing out there?" in out and "Who was out there?" in out and w.state.characters[c].talking_to == "rosalind"
    assert actions.stake_state(w, "grief") == "yes" and "Word reaches you" not in out
    for _ in range(5):
        out += await typed(w, c, direct={"action": "wait", "minutes": 5})
    assert "You first" in out and "They point." in out and "Nobody goes back to bed" in out
    locked = [p for p in alive if w.state.kept.get(p, 0) > w.state.minute]
    if w.state.characters[c].place == "mess":  # they may well have chosen the player
        assert alive - set(locked) == set(w.state.people_at("mess"))
    assert all(w.state.kept[p] == 1440 + 7 * 60 for p in locked)  # that morning, not the next
    later(w, c, 2, 7, 31)
    out = await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert "He was out by the kitchen door" not in out and "She was out by the kitchen door" not in out


@pytest.mark.parametrize("line, heard", [
    ("HELP! Somebody get out here, Cormac's dead!", True), ("Rosalind!! Wake up!", True), ("I shout for help", True), ("shout for Rosalind", True),
    ("look at the body", False), ("go to the mess", False), ("Rosalind is asleep, I suppose", False), ("Is anybody there?", False)])
def test_a_shout_beside_the_body_is_heard(tmp_path, line, heard):
    from rpg import overrides
    w, c = out_at_night(tmp_path)
    w.state.characters[c].place = "yard"
    assert bool(overrides.shouting(w, c, line)) == heard
    w.state.stakes["murder"] = ["none", 0]
    assert overrides.shouting(w, c, line) == ""  # nothing to wake them for


async def test_what_the_player_saw_is_an_answer_and_not_a_walk(tmp_path):
    from rpg import overrides
    w, c = out_at_night(tmp_path)
    w.state.characters[c].place = "yard"
    out = await typed(w, c, text="Help! Somebody!")
    assert "shout until your voice cracks" in out and "Rosalind counts heads" in out and w.state.characters[c].place == "mess"
    account = "I couldn't sleep, so I was standing in the yard. Somebody in a mask was standing over him."
    assert overrides.answering(w, c, account) == ""  # nobody has asked yet
    await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert overrides.answering(w, c, account) == "rosalind"
    for line in ("I go to the yard", "go to the yard", "look at Bea", "Bea, where were you?", "I want to leave"):
        assert overrides.answering(w, c, line) == ""


async def woken(tmp_path, *lines, victim="haruto", extra="emil"):
    """Everybody woken in the night, and what whoever writes the answers is given for each line said."""
    w, c = start(tmp_path, extra)
    later(w, c, 2, 3, 0)
    w.state.stakes.update({k: [v, *w.state.stakes[k][1:]] for k, v in (
        ("night", "one"), ("killed", victim), ("murder", "done"), ("found", victim), ("grief", "yes"), ("alarm", "rung"))})
    w.state.gone.append(victim)
    w.state.things[victim].at = None
    w.state.characters[c].place = "mess"
    for p in FIVE + ["rosalind"]:
        if p != victim:
            w.state.things[p].at = "mess"
    w.commit(Event(type="staged", character=c, data={"id": "woken", "key": "woken@2", "stage": next(
        i for i, s in enumerate(w.module.happenings["woken"].stages) if s.when.get("killed") == victim)}))
    seen = []
    for text in lines:
        speaker = MockLLM(default='Bea Novak: "No."')
        async for _ in play_turn(w, c, text=text, interpreter=MockLLM(default="{}"), narrator=speaker, speaker=speaker):
            pass
        seen.append("\n".join(str(x) for x in speaker.calls))
    return w, c, seen


async def test_in_an_uproar_people_are_given_the_death_and_not_yesterdays_business(tmp_path):
    w, c, (first, second) = await woken(tmp_path, "say: Haruto is dead!", "say: Bea, are you all right?")
    assert "Going through them now" in first and "TURNING IT OVER" not in first and "COMMON TALK" not in first
    assert "fine by Friday" in second and "Bea Novak first" in second
    assert first.count("### ") == 3  # more than one of them takes it up


def test_everybody_has_something_of_their_own_to_say_about_each_of_the_dead(tmp_path):
    w, _ = start(tmp_path, "emil")
    minds = w.module.happenings["woken"].minds
    assert set(minds) == {*FIVE, "rosalind"}
    for p, theirs in minds.items():
        assert {m.when.get("killed", "") for m in theirs} == {"", *FIVE} - {p}


def test_nobody_blurts_out_an_alibi_that_the_player_would_take_for_a_clue(tmp_path):
    w, _ = start(tmp_path, "emil")
    cut = lambda x, given="": writer.unvouched(w, x, given)  # noqa: E731
    assert cut('Emil: "Bea\'s right. I heard him snoring through the wall at midnight. Christ, the socks."') == 'Emil: "Bea\'s right. Christ, the socks."'
    assert cut('Emil: "Joe was in the garage all night."') == ""
    assert "bunk by ten" in cut('Cormac: "I was asleep in my bunk by ten."', "I was asleep in my bunk from ten until the bell")
    assert cut('Bea: "I have blood on my cuffs. Go to bloody hell!"') == 'Bea: "Go to bloody hell!"'
    for fine in ('Bea: "Don\'t you dare. He was my friend!"', 'Bea: "Were you out there with him?"', "Bea hits the table."):
        assert cut(fine) == fine


def test_the_players_own_line_is_not_said_back(tmp_path):
    w, c = start(tmp_path, "emil")
    fix = lambda x: writer.not_echoed(w, c, x, "say: Bea, are you ok?", "bea")  # noqa: E731
    assert fix('"Bea, are you ok?" is Jo\'s line, so Bea answers it first.') == ""
    assert fix('Jo: "Bea, are you ok?" She is shaking. "No, I am not."') == 'Bea Novak: "No, I am not."'
    assert fix('Bea: "Am I ok? No."') == 'Bea: "Am I ok? No."'


@pytest.mark.parametrize("line, used, hard", [
    ("hit Emil with the crowbar", "the crowbar", "routine"), ("swing at it", "the crowbar", "routine"), ("fight back", "the crowbar", "routine"),
    ("punch it in the face", "", "hard"), ("shove it off me", "", "hard")])
async def test_what_is_swung_at_it_is_what_is_told(tmp_path, line, used, hard):
    """The user hit it with the crowbar and was told that they had shoved it (2026-12-29)."""
    for key in ("night_emil", "masks_emil"):
        for n in range(6):
            (tmp_path / f"{key}{n}").mkdir()
            w, c = start(tmp_path / f"{key}{n}", "emil")
            w.state.seed, w.state.things["crowbar"].at = f"s{n}", "character:" + c
            w.commit(Event(type="attacked", character=c, data={"key": key}))
            out = await typed(w, c, text=line)
            assert f"({hard})" in out, out
            assert ("crowbar" in out) is bool(used), out
            assert "{weapon}" not in out


async def test_a_hit_from_a_button_is_a_hit(tmp_path):
    w, c = start(tmp_path, "emil")
    w.state.things["crowbar"].at = "character:" + c
    w.commit(Event(type="attacked", character=c, data={"key": "night_emil"}))
    assert "crowbar" in await typed(w, c, direct={"action": "hit", "target": "figure", "uses": "crowbar"})
