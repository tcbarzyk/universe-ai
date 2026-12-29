"""SPOILERS for Station Ten. What the killing gives the player to go on: who had been outside, and the masks (D-093)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_ambush import PAIRS, dead, murdered, night, typed  # noqa: E402
from test_station_ten import FIVE, bring, later, name, start  # noqa: E402

from rpg import actions, ambush, overrides, rounds, suspicion, sway, theory, writer  # noqa: E402
from rpg.actions import Event  # noqa: E402

DEED = "get Rosalind to have everybody wear a mask for a minute, and see whose stays dry inside"


def agreed(w, c, victim, lucky=True):
    """The player, who has found the dry mask, asks for it until it is had."""
    w.state.gone.append(victim)
    w.state.things[victim].at = None
    later(w, c, 2, 9, 0)
    bring(w, c, "mess", *[p for p in [*FIVE, "rosalind"] if p != victim])
    while w.state.running or actions.due(w):  # whatever the jump in time ran past
        actions.unfold(w, c)
        w.commit(Event(type="waited", character=c, data={"minutes": 20}))
    suspicion.missed(w, c)
    w.state.kept.clear(), w.state.errands.clear(), w.state.meetings.clear()
    bring(w, c, "mess", *[p for p in [*FIVE, "rosalind"] if p != victim])
    actions.learn(w, c, "dry_mask")
    for _ in range(12):
        actions.change(w, c, DEED)
        if actions.stake_state(w, "masks") == "agreed":
            return
        w.commit(Event(type="waited", character=c, data={"minutes": 60}))
        bring(w, c, "mess", "rosalind")


async def picking(w, c):
    """As far as the first pick: Rosalind and the player have been."""
    out = ""
    while not rounds.left(w, c):
        out += await typed(w, c, direct={"action": "wait", "minutes": 1})
    return out


@pytest.mark.parametrize("extra, victim", PAIRS)
async def test_the_masks_find_it_out_and_that_is_enough_to_name_it(tmp_path, extra, victim):
    w, c = murdered(tmp_path, extra, victim)
    agreed(w, c, victim)
    shown = await picking(w, c)
    who = rounds._balks(w, c)
    for p in [p for p in FIVE if p not in (extra, victim, who)]:
        shown += await typed(w, c, text=f"say: {p.capitalize()} next")
        assert w.state.rounds[w.state.running["key"]][p] == "did"
    shown += await typed(w, c, text=f"say: {extra.capitalize()}, your turn")
    assert f"stays_{extra}" in w.state.characters[c].clues and "Her thumb is dry" in shown
    assert w.state.things[extra].at == "mess" and w.state.running["id"] == "masks"  # nobody goes back to work after that
    for _ in range(2):  # nothing else is needed: that there are only six is plain from it
        await typed(w, c, direct={"action": "accuse", "target": "rosalind", "who": extra, "charge": "extra", "with": [f"stays_{extra}"], "words": "yes"})
    assert w.state.stakes["named"][0] == extra
    await typed(w, c, direct={"action": "wait", "minutes": 5})
    assert w.state.stakes["verdict"][0] == "right" and not (w.state.running and w.state.running["id"] == "masks")


@pytest.mark.parametrize("held", ["winifred", "emil"])
async def test_whoever_is_locked_in_is_let_out_for_it(tmp_path, held):
    w, c = murdered(tmp_path, "emil", "haruto")
    agreed(w, c, "haruto")
    w.commit(Event(type="locked_up", data={"who": held, "at": "storeroom", "until": w.state.minute + 1300}))
    shown = await picking(w, c)
    assert "is let out for this" in shown and {"winifred", "emil"} <= set(rounds.left(w, c))
    assert held not in w.state.kept and w.state.things[held].at == "mess"


async def test_it_can_be_asked_for_in_the_middle_of_the_panic(tmp_path):
    """The user's own words, with Winifred locked in and everybody shouting (2026-12-29)."""
    w, c = murdered(tmp_path, "emil", "haruto")
    bring(w, c, "mess", "rosalind")
    actions.learn(w, c, "dry_mask")
    w.commit(Event(type="locked_up", data={"who": "winifred", "at": "storeroom", "until": w.state.minute + 1300}))
    line = "say Rosalind: Look, the inside of its mask is bone dry. The other masks are all stiff inside with old frozen breath. We could use that to test and see which one of us it is!"
    shown = await typed(w, c, text=line)
    assert "[Roll:" in shown or "Roll" in shown or actions.stake_state(w, "masks") == "agreed" or "Give me a better reason" in shown


async def test_it_takes_the_dry_mask(tmp_path):
    w, c = murdered(tmp_path, "emil", "haruto")
    later(w, c, 2, 9, 0)
    bring(w, c, "mess", "rosalind")
    with pytest.raises(actions.ActionError):
        actions.change(w, c, DEED)


@pytest.mark.parametrize("extra", FIVE)
def test_going_after_it_leaves_two_to_choose_between(tmp_path, extra):
    w, c = start(tmp_path, extra)
    seen = set()
    victim = next(p for p in FIVE if p != extra)
    for n in range(12):
        w.state.seed, w.state.characters[c].clues[:] = f"s{n}", []
        w.state.glimpsed[c] = [f"kill_{extra}", w.state.minute]
        bring(w, c, "yard")
        for p in w.state.things:
            if p in w.module.people and w.state.things[p].at == "yard":
                w.state.things[p].at = "bunkroom"
        w.state.gone[:] = [victim]
        out = ambush.chase(w, c, "chase them")
        snow = [k for k in w.state.characters[c].clues if k.startswith("snow_")]
        assert len(snow) == 2 and f"snow_{extra}" in snow and f"snow_{victim}" not in snow, out
        seen |= set(snow)
    assert len(seen) >= 3  # not always the same other one


def test_snow_alone_convicts_nobody_and_with_something_else_it_does(tmp_path):
    w, c = murdered(tmp_path, "emil", "haruto")
    later(w, c, 2, 9, 0)
    name(w, c, "bea", ["snow_bea", "seats", "drills"])
    assert w.state.stakes["named"][0] == "nobody"
    name(w, c, "emil", ["snow_emil", "wrong_emil", "seats", "drills"])
    assert w.state.stakes["verdict"][0] == "right"


def test_left_too_long_it_cuts_up_the_masks(tmp_path):
    w, c = start(tmp_path, "winifred")
    night(w, c)
    assert dead(w) != "nobody"
    w.state.characters[c].place = "garage"
    later(w, c, 2, 20, 55)
    for _ in range(12):
        w.commit(Event(type="waited", character=c, data={"minutes": 10}))
        sway.moves_due(w)
    assert actions.stake_state(w, "masks") == "cut" and "cut up all the masks" in w.state.news
    assert "cut the rubber out" in actions.looks_now(w)["suits"]


@pytest.mark.parametrize("line, is_it", [
    ("persuade rosalind to do a mask test on everybody", True), ("tell rosalind we should all put on the masks", True),
    ("say: Let's make everyone wear a mask", True), ("what if everyone had to wear a mask, we could see", True),
    ("did everyone wear a mask that night?", False), ("say: Rosalind, whose masks are these?", False),
    ("all the masks were full of ice", False), ("look at the masks", False)])
def test_proposing_the_masks_in_your_own_words(tmp_path, line, is_it):
    w, c = murdered(tmp_path, "emil", "haruto")
    later(w, c, 2, 9, 0)
    bring(w, c, "mess", "rosalind")
    assert overrides.proposing(w, c, line) == ""  # nothing to go on yet
    actions.learn(w, c, "dry_mask")
    assert bool(overrides.proposing(w, c, line)) is is_it


async def test_you_means_whoever_the_scene_has_turned_to(tmp_path):
    w, c = murdered(tmp_path, "emil", "haruto")
    agreed(w, c, "haruto")
    await picking(w, c)
    await typed(w, c, text="say: Emil next")
    said = theory.to_whom(w, c, "say: what the fuck. you don't breathe??")
    assert said == "say to Emil Sandoval: what the fuck. you don't breathe??"
    assert "Jo, to Emil Sandoval: what the fuck. you (Emil) don't breathe??" in writer.uproar(w, c, said, [], "emil", [], ("bea",))
    for line in ("say: Bea, are you all right?", "say: all of you, sit down", "say: what now?", "say to Rosalind: did you see that?"):
        assert theory.to_whom(w, c, line) == line
    minds = theory.uproar(w, c)
    assert "not frightened at all" in minds["emil"] and "imagine it" not in minds["emil"]  # and only once they are all looking
    assert "not frightened" not in minds["bea"]
    assert "saw" not in writer.unvouched(w, 'Bea: "Christ. I saw it."', "")
    assert "wet mask" not in writer.unvouched(w, 'Bea: "Haruto had a wet mask on the Tuesday. Christ."', "")


async def test_told_of_the_dry_mask_in_the_panic_she_says_what_it_means(tmp_path):
    w, c = murdered(tmp_path, "emil", "haruto")
    actions.learn(w, c, "dry_mask")
    line = "say to Rosalind: One of the suits has snow in its hood, and the inside of its mask is bone dry. The others are stiff with frozen breath"
    assert "Your breath's wet. So's mine." in theory.takes_it(w, c, "rosalind", line)
    assert theory.takes_it(w, c, "rosalind", "say: Rosalind, I can't believe he's dead") == ""
    assert theory.takes_it(w, c, "cormac", line) == ""


@pytest.mark.parametrize("line", ["say to Rosalind Achterberg: Ok let's do the test", "say to Rosalind: Come on, we have to do the test!",
                                  "say to Rosalind Achterberg: Ok we all just need to wear the masks for a minute. And the one that doesn't get wet belongs to the one of us that isn't human."])
async def test_once_she_agrees_it_starts_there_and_then_and_putting_a_mask_on_is_your_turn(tmp_path, line):
    """The user's words: she agreed at four in the morning, with everybody there, and "put on mask" did nothing (2026-12-29)."""
    w, c = murdered(tmp_path, "emil", "haruto")
    bring(w, c, "mess", "rosalind", "cormac", "bea", "winifred", "emil")
    w.state.stakes["alarm"] = ["rung", w.state.minute]
    actions.learn(w, c, "dry_mask")
    w.state.running, w.state.minute = None, 1440 + 200
    for _ in range(3):
        await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert w.state.running["id"] == "woken"
    out = ""
    for _ in range(12):
        out += await typed(w, c, text=line)
        if actions.stake_state(w, "masks") == "agreed":
            break
    began = w.state.minute
    assert w.state.running["id"] == "masks" and "The masks are in a heap" in out
    out = await typed(w, c, text="put on mask")
    assert "Then it is your turn" in out and w.state.minute - began < 30
    assert "Who goes next: " in out
    assert not any(e.type == "locked_up" for e in w.history()) and not w.state.kept  # the vote that it broke into is not held after all


async def test_a_mask_can_be_put_on_at_any_time_until_they_are_cut_up(tmp_path):
    w, c = start(tmp_path, "emil")
    w.state.running = None
    later(w, c, 1, 15, 0)
    w.state.characters[c].place = "mess"
    for line in ("put on mask", "I put a mask on", "wear one of the masks", "try on the mask for a minute"):
        assert "wet inside" in await typed(w, c, text=line), line
    w.state.stakes["masks"] = ["cut", w.state.minute]
    assert "wet inside" not in await typed(w, c, text="put on mask")


async def shown_up(tmp_path):
    w, c = murdered(tmp_path, "emil", "haruto")
    agreed(w, c, "haruto")
    await picking(w, c)
    out = await typed(w, c, text="say to Emil Sandoval: your turn")
    assert "To accuse Emil Sandoval in front of everybody, say yes" in out
    return w, c


@pytest.mark.parametrize("line", ["yes", "say: It's Emil!", "say to Rosalind Achterberg: it's him", "say: Lock him up", "say: Kill him!", "say to Rosalind: Emil did it", "I accuse Emil"])
async def test_once_a_mask_is_dry_saying_so_is_enough(tmp_path, line):
    w, c = await shown_up(tmp_path)
    await typed(w, c, text=line)
    assert w.state.stakes["named"][0] == "emil", line


@pytest.mark.parametrize("line", ["say: So Emil what do you have to say?", "say to Rosalind Achterberg: what should we do?", "say: is it him?",
                                  "say: don't lock him up", "say: It's Bea!", "say: maybe it's a bad mask", "say: I'm not sure it's him"])
async def test_but_not_a_question_a_doubt_or_somebody_else(tmp_path, line):
    w, c = await shown_up(tmp_path)
    out = await typed(w, c, text=line)
    assert w.state.stakes["named"][0] == "nobody", line
    assert "settles nothing" not in out and suspicion.top(w, "rosalind")[0] == "emil"  # and she has seen it for herself


@pytest.mark.parametrize("line, on", [("say: Fine, just put your masks on", True), ("say: Cormac next!", True), ("say: let's get on with it. Get on with it!", True),
                                      ("say: We kill them! We bury them in the ice!", False), ("say: who goes next?", False), ("say: I'm scared", False), ("say: don't start", False)])
async def test_telling_them_to_get_on_with_it_gets_them_on_with_it(tmp_path, line, on):
    w, c = murdered(tmp_path, "emil", "haruto")
    agreed(w, c, "haruto")
    await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert w.state.running["id"] == "masks"
    assert overrides.urges(w, c, line) is on
    out = await typed(w, c, text=line)
    assert "use Accuse" not in out
    assert not on or "Then it is your turn" in out


@pytest.mark.parametrize("line, is_it", [("say to Rosalind Achterberg: what should we do?", True), ("say: what now?", True), ("say: what do we do now", True), ("say: Rosalind, what are we going to do?", True),
                                         ("say: So Emil what do you have to say?", False), ("say: what are you?", False), ("say: what do you think?", False)])
async def test_asked_what_to_do_she_says_what_she_wants_done(tmp_path, line, is_it):
    w, c = await shown_up(tmp_path)
    out = await typed(w, c, text=line)
    assert ("We lock him up, right now" in out) is is_it, line


async def at_the_picking(tmp_path, extra="emil", victim="haruto"):
    tmp_path.mkdir(exist_ok=True)
    w, c = murdered(tmp_path, extra, victim)
    agreed(w, c, victim)
    await picking(w, c)
    return w, c


@pytest.mark.parametrize("line, who", [
    ("say: Cormac next!", "cormac"), ("say: Cormac", "cormac"), ("say to Cormac Daly: you're next", "cormac"), ("say: What about Cormac?", "cormac"),
    ("say: I think Cormac should go next", "cormac"), ("say: Cormac, can you put it on please?", "cormac"), ("say: Cormac and then Bea next", "cormac"),
    ("say: why don't you go next then Cormac", "cormac"), ("say: Why don't you go first, Cormac?", "cormac"), ("say: Why don't you trust me, Cormac?", ""), ("say: Not Cormac", ""), ("say: Cormac, what do you think?", ""), ("say: We should kill Cormac", ""), ("say: who do you want to go next?", ""),
    ("say to Cormac Daly: are you all right?", ""), ("say: I'm scared", ""), ("say: Fine, just put your masks on", "?"), ("say: whoever wants to go next", "?")])
async def test_the_player_picks_who_goes(tmp_path, line, who):
    w, c = await at_the_picking(tmp_path)
    await typed(w, c, text=line)
    went = list(rounds.went(w))
    assert len(went) == bool(who) and (who in ("", "?") or went == [who]), (line, went)


async def refusing(tmp_path, who):
    w, c = await at_the_picking(tmp_path, *(("bea", "winifred") if who in ("emil", "haruto") else ("emil", "haruto")))
    for n in range(60):
        w.state.seed = f"b{n}"
        if rounds._balks(w, c) == who:
            break
    out = await typed(w, c, text=f"say: {who.capitalize()} next")
    assert rounds.balking(w, c) == who and "You can talk them round" in out
    return w, c


@pytest.mark.parametrize("who", FIVE)
async def test_somebody_will_not_and_can_be_made_let_off_or_talked_round(tmp_path, who):
    w, c = await refusing(tmp_path, who)
    assert w.module.happenings["masks"].stages[1].rounds.balks[who] in rounds.standing(w, c)
    regard = w.state.regard.get(f"{who}|{c}", 0)
    out = await typed(w, c, text="say to Rosalind Achterberg: hold them down and put it on")
    assert "It comes off dripping" in out and rounds.went(w)[who] == "forced" and w.state.regard[f"{who}|{c}"] < regard

    w, c = await refusing(tmp_path / "off", who)
    out = await typed(w, c, text="say: Fine, leave it. We'll come back to you later")
    assert rounds.went(w)[who] == "excused" and any(h["of"] == who and h["key"] == f"balked:{who}" for h in w.state.suspects["rosalind"])
    assert who in rounds.left(w, c)

    w, c = await refusing(tmp_path / "round", who)
    for _ in range(12):
        out = await typed(w, c, text="say: Nobody is going to hurt you. I will be right here beside you the whole time.")
        assert "Roll" in out
        if rounds.went(w)[who] == "coaxed":
            break
    assert rounds.went(w)[who] == "coaxed" and not rounds.balking(w, c)


async def test_picking_somebody_else_lets_the_first_one_off(tmp_path):
    w, c = await refusing(tmp_path, "cormac")
    await typed(w, c, text="say: Forget it. Bea, you go")
    assert rounds.went(w) == {"cormac": "excused", "bea": "did"}


@pytest.mark.parametrize("extra, victim", PAIRS)
@pytest.mark.parametrize("line", ["fight back", "run", "scream for help", "do nothing"])
async def test_left_until_last_it_does_not_wait_for_its_turn(tmp_path, extra, victim, line):
    w, c = await at_the_picking(tmp_path, extra, victim)
    out = ""
    for _ in range(12):
        if w.state.attack:
            break
        p = rounds.balking(w, c) or next(p for p in rounds.left(w, c) if p != extra)
        out = await typed(w, c, text="hold them down" if rounds.balking(w, c) else f"say: {p.capitalize()} next")
    assert w.state.attack == f"masks_{extra}" and "It has hold of you" in out and "has left" not in out
    out = await typed(w, c, text=line)
    assert "goes to the " in out or "goes off" in out or "has left" in out
    assert "I knew I would be the last one left" in out and w.state.stakes["named"][0] == extra
    assert w.state.things[extra].at == "garage" and not w.state.attack and "came off dry" not in w.state.news
    await typed(w, c, direct={"action": "wait", "minutes": 5})
    assert w.state.stakes["verdict"][0] == "right" and not (w.state.running and w.state.running["id"] == "masks")
    again = type(w).load(w.path) if hasattr(w, "path") else None
    assert again is None or again.state.rounds == w.state.rounds


async def test_picked_early_it_is_caught_out(tmp_path):
    w, c = await at_the_picking(tmp_path)
    out = await typed(w, c, text="say: Emil goes first")
    assert "Her thumb is dry" in out and "say yes" in out and not w.state.attack


async def test_waiting_leaves_it_to_the_others_and_it_still_ends(tmp_path):
    w, c = await at_the_picking(tmp_path)
    for _ in range(10):
        if w.state.attack or "stays_emil" in w.state.characters[c].clues:
            break
        await typed(w, c, direct={"action": "wait", "minutes": 1})
    assert w.state.attack or "stays_emil" in w.state.characters[c].clues


async def test_letting_somebody_off_leaves_two_to_choose_between(tmp_path):
    w, c = await refusing(tmp_path, "cormac")
    for p in ("bea", "winifred"):
        out = await typed(w, c, text=f"say: {p.capitalize()} next")
    assert not w.state.attack and "Who goes next: Cormac or Emil?" in out
    for _ in range(12):  # a lot of talk first does not move the scene on under them
        actions.record(w, "They argued.", turn=True)
    assert "Cormac still won't" in await typed(w, c, text="say: Cormac next")
    out = await typed(w, c, text="say: hold him down")
    assert w.state.attack == "masks_emil" and "It has hold of you" in out and "Her thumb is dry" not in out
    assert w.state.running["stage"] == 1
    assert "the last one left" in await typed(w, c, text="say: what are you doing?") and w.state.stakes["named"][0] == "emil"


async def test_somebody_let_off_can_be_asked_again(tmp_path):
    w, c = await refusing(tmp_path, "winifred")
    await typed(w, c, text="say: ok whatever, leave it. Cormac's turn")
    look = await typed(w, c, direct={"action": "look"})
    assert "Cormac has worn a mask" in look and "{player}" not in look and "Who goes next: Bea, Winifred or Emil?" in look
    out = ""
    for _ in range(12):
        out = await typed(w, c, text="say: Winifred, please. Swap with mine, it came off wet")
        assert "Roll" in out
        if rounds.went(w)["winifred"] == "coaxed":
            break
    assert "I'll wear the one you wore" in out

    w, c = await refusing(tmp_path / "again", "winifred")
    await typed(w, c, text="say: Cormac next")
    assert "It comes off dripping" in await typed(w, c, text="say: hold her down")
