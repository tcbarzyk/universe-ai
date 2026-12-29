"""SPOILERS. Station Ten can be played through whoever the dice choose, and one oddity is never enough to settle it."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import accuse, actions, confront, npc, overrides, suspicion, sway, turn, verbs, writer
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).resolve().parents[1] / "packs" / "station_ten"
FIVE = ["cormac", "bea", "haruto", "winifred", "emil"]


def start(path, extra):
    """A game in which the dice have chosen this person."""
    for n in range(80):
        w = World.create(path / f"{extra}{n}.world", load_module(PACK), seed=f"g{n}")
        c = actions.join(w, "Jo")
        while w.state.running:
            actions.unfold(w, c)
        later(w, c, 1, 8, 50)
        if w.state.stakes["extra"][0] == extra:
            return w, c
    raise AssertionError(f"the dice never chose {extra}")


def later(w, c, day, hour, minute=0):
    due = (day - 1) * 1440 + hour * 60 + minute
    while w.state.minute < due and w.state.ending is None:
        verbs.pass_time(w, c, min(20, due - w.state.minute))
        list(sway.moves_due(w))
        sway.act_due(w)
        actions.unfold(w, c)
        actions.end_due(w)


def do(w, c, deed):
    try:
        return actions.change(w, c, deed)
    except actions.ActionError as e:
        if "(y/n)" not in str(e):
            raise
    return actions.change(w, c, deed)


def knows(w, c, *keys):
    for k in keys:
        actions.learn(w, c, k)
    return list(keys)


def bring(w, c, place, *people):
    w.state.characters[c].place = place
    for p in people:
        w.state.things[p].at = place


def name(w, c, who, keys):
    bring(w, c, "mess", "rosalind")
    out = accuse.make(w, c, "rosalind", who, "extra", knows(w, c, *keys))
    if w.state.stakes["named"][0] == "nobody":
        out = accuse.make(w, c, "rosalind", who, "extra", keys)
    list(sway.moves_due(w))
    later(w, c, w.state.minute // 1440 + 1, w.state.minute % 1440 // 60, w.state.minute % 60 + 5)
    return out


@pytest.mark.parametrize("who", FIVE)
def test_anybody_can_be_the_one_and_be_found(tmp_path, who):
    w, c = start(tmp_path, who)
    name(w, c, who, ["seats", "roster", f"wrong_{who}", f"swings_{who}"])
    assert w.state.stakes["verdict"][0] == "right"
    assert w.state.things[who].at == "garage"


def test_one_odd_thing_is_not_enough(tmp_path):
    w, c = start(tmp_path, "bea")
    name(w, c, "bea", ["seats", "roster", "wrong_bea"])
    assert w.state.stakes["named"][0] == "nobody"


def test_the_wrong_person_can_be_named_on_what_was_planted(tmp_path):
    w, c = start(tmp_path, "emil")
    later(w, c, 2, 9)
    framed = w.state.stakes["framed"][0]
    assert framed in FIVE and framed != "emil"
    name(w, c, framed, ["seats", "roster", f"gone_{framed}", f"glove_{framed}"])
    assert w.state.stakes["verdict"][0] == "wrong"


@pytest.mark.parametrize("to, title", [("gone", "Six seats"), ("left", "Leave the radio on"), ("flown", "Your seat")])
def test_what_is_decided_is_the_ending(tmp_path, to, title):
    w, c = start(tmp_path, "winifred")
    name(w, c, "winifred", ["seats", "drills", "wrong_winifred", "pulse_winifred"])
    bring(w, c, "garage", "winifred")
    do(w, c, next(x.deed for x in w.module.stakes["fate"].changes if x.to == to and x.when["named"] == "winifred"))
    later(w, c, 4, 11)
    assert w.module.endings[w.state.ending].title == title


def test_naming_nobody_still_ends(tmp_path):
    w, c = start(tmp_path, "haruto")
    later(w, c, 4, 11)
    assert w.module.endings[w.state.ending].title == "Six for six"  # somebody was killed, and there is a seat for everybody


def test_naming_the_wrong_one_is_put_right_by_the_radio(tmp_path):
    w, c = start(tmp_path, "haruto")
    later(w, c, 2, 9)
    framed = w.state.stakes["framed"][0]
    name(w, c, framed, ["seats", "roster", f"gone_{framed}", f"glove_{framed}"])
    w.state.stakes["aerial"][0] = "up"
    later(w, c, 4, 11)
    assert w.module.endings[w.state.ending].title in ("Read it again", "Six on the list")
    assert w.state.stakes["fate"][0] == "fled"


def test_somebody_locked_in_does_nothing_that_night(tmp_path):
    w, c = start(tmp_path, "bea")
    later(w, c, 1, 21)
    w.commit(Event(type="locked_up", data={"who": "bea", "at": "storeroom", "until": 1440 + 390}))
    later(w, c, 2, 8)
    assert w.state.stakes["night"][0] == "quiet"
    assert w.state.stakes["framed"][0] == "nobody_yet"


def test_the_compass_is_no_use_until_the_sky_is_quiet(tmp_path):
    w, c = start(tmp_path, "cormac")
    w.commit(Event(type="took", character=c, data={"item": "compass"}))
    bring(w, c, "flags", "cormac", "emil")
    deed = {p: w.module.stakes[f"test_{p}"].changes[0].deed for p in FIVE}
    with pytest.raises(actions.ActionError):
        do(w, c, deed["cormac"])
    w.state.stakes["sky"][0] = "quiet"
    do(w, c, deed["cormac"])
    bring(w, c, "flags", "emil")
    do(w, c, deed["emil"])
    assert {"swings_cormac", "still_emil"} <= set(w.state.characters[c].clues)


def test_nothing_is_given_away_in_passing_and_a_close_look_tells(tmp_path):
    w, c = start(tmp_path, "bea")
    w.state.characters[c].place = "mess"
    assert "varnish" not in w.state.things["draughts_board"].description
    actions.study(w, c, "draughts_board")
    assert "wrong_bea" in w.state.characters[c].clues


def test_a_second_look_still_shows_what_the_first_one_did(tmp_path):
    w, c = start(tmp_path, "bea")
    w.state.characters[c].place = "mess"
    look = lambda: actions.look_at(w, c, actions.examine(w, c, "draughts board"))
    assert "varnish" not in actions.facts(w, "draughts_board")  # nobody brings it up first
    assert "varnish" in look()[1][0]
    assert "varnish" in look()[0] and actions.NOTHING_MORE in look()[0]
    assert "varnish" in actions.facts(w, "draughts_board")  # so that no model says otherwise


def test_what_has_to_be_seen_is_never_told_by_asking(tmp_path):
    w, c = start(tmp_path, "bea")
    for p in FIVE:
        bring(w, c, "mess", p)
        assert not {f"saw_{p}", f"night_{p}"} & set(actions.clues_on_offer(w, c, p))


def test_taking_the_shovel_is_not_digging():
    assert not overrides.FORCES.search("take the snow shovel")
    assert overrides.FORCES.search("shovel the snow away") and overrides.FORCES.search("dig through with the shovel")


def test_a_clue_the_model_leaves_out_is_still_said(tmp_path):
    w, _ = start(tmp_path, "bea")
    say = w.module.clues["claim_cormac"].say
    assert npc.left_out(say, "Six. I will swear to six.")
    assert not npc.left_out(say, "I mended that ladder in May.")


@pytest.mark.anyio
@pytest.mark.parametrize("reply,added", [('"The plane is the least of it, Joe," says Haruto Endo. "Six seats, and there is no list."', True),
                                         ('"Bea smelled of cigarettes," says Haruto Endo.', False)])
async def test_a_suspicion_is_said_before_it_is_on_record(tmp_path, reply, added):
    w, c = start(tmp_path, "emil")
    bring(w, c, "garage", "haruto")
    w.state.suspects["haruto"] = []
    r = w.module.reasons["bea_smoke"]
    suspicion.take_up(w, "haruto", "bea_smoke", "bea", 9, r.say)
    assert suspicion.asked(w, c, "haruto", "what do you make of the whole plane situation?") == (None, "")
    assert suspicion.asked(w, c, "haruto", "what do you make of the others?")[0]
    model = MockLLM(default=reply)
    events = [e async for e in writer.scene(w, c, "so who do you suspect?", [], [], "haruto", model, None)]
    asked = str(model.calls[0])
    assert "gives this reason in full" in asked and "have already told" not in asked.split("MUST APPEAR")[0][-9000:]
    shown = "".join(e.get("t", "") + e.get("say", "") for e in events)
    assert (r.say in shown) is added
    at = next(i for i, e in enumerate(events) if "cigarettes" in e.get("notice", ""))
    assert any("cigarettes" in e.get("t", "") for e in events[:at])
    assert "smell_bea" in w.state.characters[c].clues
    again = [e async for e in writer.scene(w, c, "so who do you suspect?", [], [], "haruto", MockLLM(default='"I said," says Haruto Endo.'), None)]
    assert r.say not in str(again)


@pytest.mark.anyio
async def test_seeing_somebody_do_a_thing_is_something_to_put_to_them(tmp_path):
    w, c = start(tmp_path, "emil")
    move = w.module.moves["saw_bea"]
    bring(w, c, move.at, "bea")
    w.commit(Event(type="resolves", character=c, data={"move": "saw_bea", "due": w.state.minute, "now": True}))
    list(sway.moves_due(w))
    out = [e async for e in turn.meetings(w, c, MockLLM(default="Hm."), None)]
    assert any(move.seen in e.get("t", "") for e in out)
    assert "saw_bea" in w.state.characters[c].clues


def test_the_first_day_points_at_all_five_alike():
    m = load_module(PACK)
    for p in FIVE:
        assert f"lie_{p}" in m.clues and m.clues[f"owns_{p}"].breaks and f"saw_{p}" in m.clues
        first = [r for k, r in m.reasons.items() if r.of == p and not {"extra", "framed", "murder", "killed", f"trace_{p}", f"test_{p}"} & set(r.when) and r.by > 0
                 and not k.startswith("odd_")]  # those have to be bargained for, and there is one against each of them from everybody
        assert len(first) == 2, p


def test_who_is_locked_in_changes_from_game_to_game(tmp_path):
    chosen = set()
    for n in range(16):
        w = World.create(tmp_path / f"v{n}.world", load_module(PACK), seed=f"v{n}")
        c = actions.join(w, "Jo")
        while w.state.running:
            actions.unfold(w, c)
        w.state.characters[c].place = "generator_shed"
        while w.state.minute < 1440 + 300:
            later(w, c, 1, 0, w.state.minute + 20)
            suspicion.missed(w, c)
            suspicion.come_up(w)
            suspicion.spread(w, c)
        chosen |= {e.data["chosen"] for e in w.history() if e.type == "counted"}
    assert len(chosen) >= 3


# two pieces at once (D-075)
def facing(tmp_path, who, *keys):
    w, c = start(tmp_path, "cormac")
    knows(w, c, *keys)
    bring(w, c, "mess", who)
    return w, c


def regard(w, c, who):
    return [e.data["delta"] for e in w.history() if e.type == "regarded" and e.character == c and e.data["person"] == who]


def test_either_half_is_explained_away_and_both_together_are_not(tmp_path):
    w, c = facing(tmp_path, "bea", "smell_bea", "butt_seen")
    for key in ("smell_bea", "butt_seen"):
        notices, said, _ = confront.put(w, c, "bea", key)
        assert said and "On its own, that settles nothing." in notices and "owns_bea" not in w.state.characters[c].clues
    assert not regard(w, c, "bea")
    notices, said, _ = confront.put(w, c, "bea", ["butt_seen", "smell_bea"])
    assert "You have caught Bea Novak out." in notices and said == w.module.clues["owns_bea"].say
    assert {"lie_bea", "owns_bea"} <= set(w.state.characters[c].clues)
    assert confront.put(w, c, "bea", "smell_bea")[1] == ""  # no excuses once it is owned up to


def test_half_right_gets_half_the_result(tmp_path):
    w, c = facing(tmp_path, "bea", "smell_bea", "drills")
    notices, said, _ = confront.put(w, c, "bea", ["drills", "smell_bea"])
    assert said == next(a.say for a in w.module.answers if a.who == "bea" and "smell_bea" in a.to)
    assert any(n.startswith("This gets you nowhere") and "drill" in n for n in notices) and regard(w, c, "bea") == [-1]
    bring(w, c, "mess", "winifred")
    knows(w, c, "tins_seen")  # one that is enough, and one that is nothing to do with it
    notices, said, cue = confront.put(w, c, "winifred", ["tins_seen", "drills"])
    assert said == w.module.clues["owns_winifred"].say and "caught out" in cue
    assert regard(w, c, "winifred") == [-1, -1]


def test_two_wrong_ones_cost_what_they_would_one_at_a_time(tmp_path):
    w, c = facing(tmp_path, "bea", "seats", "drills", "sweep")
    notices, said, _ = confront.put(w, c, "bea", ["seats", "drills", "sweep"])
    assert not said and regard(w, c, "bea") == [-1, -1] and not any("coins" in n for n in notices)  # two at the most


async def test_two_picked_on_the_page_and_the_line_it_leaves_mean_the_same(tmp_path):
    w, c = facing(tmp_path, "bea", "smell_bea", "butt_seen")
    have = confront.evidence(w, c, "bea")
    line = f"confront Bea Novak with: {have['smell_bea']}; and: {have['butt_seen']} \u2014 well?"
    assert confront.typed(w, c, line) == ("bea", ["smell_bea", "butt_seen"], "well?")
    assert confront.typed(w, c, "confront Bea with what Haruto said about her hair and the cigarette end in the sand bucket") \
        == ("bea", ["smell_bea", "butt_seen"], "")
    model = MockLLM(default="She looks at the floor.")
    bring(w, c, "surgery", "bea")  # where her day has her
    out = [e async for e in turn.play_turn(w, c, direct={"action": "confront", "target": "bea", "with": ["smell_bea", "butt_seen"]},
                                           interpreter=model, narrator=model, speaker=model)]
    assert any("caught Bea Novak out" in e.get("notice", "") for e in out)


def test_somebody_you_send_can_use_both(tmp_path):
    w, c = facing(tmp_path, "bea", "smell_bea", "butt_seen")
    w.commit(Event(type="armed", data={"person": "emil", "evidence": ["smell_bea"]}))
    assert not confront.relay(w, "emil", "bea")["truth"]
    w.commit(Event(type="armed", data={"person": "emil", "evidence": ["butt_seen"]}))
    assert confront.relay(w, "emil", "bea")["truth"] == "owns_bea"


def test_an_accusation_of_lying_needs_the_pair_too(tmp_path):
    w, c = facing(tmp_path, "bea", "lie_bea", "smell_bea", "butt_seen")
    assert not accuse._caught_lying(w, c, "bea", ["smell_bea"])
    assert accuse._caught_lying(w, c, "bea", ["butt_seen", "smell_bea"]) == ("lie_bea", ["smell_bea", "butt_seen"])


# a thing that can be tried here says what it shows, however that is put
async def tried(w, c, text, step):
    model = MockLLM(default=json.dumps({"actions": [step]}))
    out = [e async for e in turn.play_turn(w, c, text=text, interpreter=model, narrator=model, speaker=model)]
    return "".join(e.get("t") or e.get("notice") or "" for e in out)


@pytest.mark.parametrize("text", ["use compass", "use compass on Rosalind", "hold the compass up to Rosalind", "try the compass on Rosalind", "check compass"])
async def test_the_compass_says_what_it_shows_however_it_is_tried(tmp_path, text):
    w, c = start(tmp_path, "cormac")
    w.commit(Event(type="took", character=c, data={"item": "compass"}))
    step = {"action": "examine" if text.startswith("check") else "use_on", "target": "compass" if "Rosalind" not in text else "Rosalind Achterberg", "uses": "compass"}
    bring(w, c, "flags", "rosalind")
    shown = await tried(w, c, text, step)
    assert "green light" in shown and "nothing more to find" not in shown.lower()
    bring(w, c, "yard", "rosalind")
    w.state.stakes["iron_test"][0] = "yes"
    assert "too much iron" in await tried(w, c, text, step)
    bring(w, c, "flags", "rosalind")
    w.state.stakes["sky"][0] = "quiet"
    shown = await tried(w, c, text, step)
    assert "green light" not in shown
    if not text.startswith("check"):
        assert "steady march" in shown and w.state.stakes["test_rosalind"][0] == "still"


async def test_the_compass_asks_who_when_there_are_two_people(tmp_path):
    w, c = start(tmp_path, "cormac")
    w.commit(Event(type="took", character=c, data={"item": "compass"}))
    bring(w, c, "flags", "rosalind", "emil")
    w.state.stakes["sky"][0] = "quiet"
    step = {"action": "use", "target": "compass"}
    assert "Say who" in overrides.not_yet(w, c, "use compass")
    for p in ("rosalind", "emil"):
        w.state.things[p].at = "mess"
    assert "nobody here" in await tried(w, c, "use compass", step)
    assert "stays there" in await tried(w, c, "use the compass on myself", step)


def test_everybody_is_told_that_the_afternoon_is_dark(tmp_path):
    w, c = start(tmp_path, "cormac")
    assert "dark outside at every hour" in actions.hour(w)
    w.state.characters[c].light = 0
    gone = turn._lamp(w, c, 10)[-1]
    assert "gone out" in gone and "can of lamp oil" in gone and "until Friday" in gone


# somebody sent to another person for something has it done
def sent(w, c, place, what="Go and have your hands dressed by Bea."):
    bring(w, c, place)
    for p in ("haruto", "bea"):
        w.state.things[p].at = "surgery"
    w.commit(Event(type="acted", data={"there": False, "person": "haruto", "target": "bea", "act": "visit", "at": "surgery",
                                       "until": w.state.minute + 30, "text": what, "purpose": what, "tone": "friendly", "words": what}))


async def met(w, c, model):
    return [e async for e in turn.meetings(w, c, model, None, True, model)]


async def test_haruto_has_his_hands_dressed_when_he_is_sent_for_it(tmp_path):
    for place in ("surgery", "mess"):
        (tmp_path / place).mkdir()
        w, c = start(tmp_path / place, "cormac")
        sent(w, c, place)
        out = await met(w, c, MockLLM(default='{"number": 1}'))
        assert w.state.stakes["burns"][0] == "treated"
        shown = "".join(e.get("t") or e.get("notice") or "" for e in out)
        assert ("You daft man" if place == "surgery" else "Word reaches you: Bea has dressed") in shown
        assert not await met(w, c, MockLLM(default='{"number": 1}'))


async def test_a_visit_about_something_else_is_only_talk(tmp_path):
    w, c = start(tmp_path, "cormac")
    sent(w, c, "surgery", "Ask Bea about her cigarettes.")
    w.commit(Event(type="scene", data={"text": 'Emil Sandoval said: "Spelling."'}))  # said in the weather room
    w.commit(Event(type="moved", character=c, data={"to": "surgery", "minutes": 1}))
    for p in ("haruto", "bea"):
        w.state.things[p].at = "surgery"
    model = MockLLM(default='{"number": 0}')
    await met(w, c, model)
    assert w.state.stakes["burns"][0] == "raw"
    asked = "\n".join(str(x) for x in model.calls)
    assert "has come to see Bea Novak" in asked and "having it out" not in asked and "Spelling." not in asked


async def test_what_you_look_at_by_yourself_is_not_heard_by_everybody(tmp_path):
    w, c = start(tmp_path, "cormac")
    bring(w, c, "surgery", "bea")
    await tried(w, c, "look at Bea", {"action": "examine", "target": "Bea Novak"})
    assert not [e for e in w.history() if e.type == "scene"]


async def test_telling_him_to_let_her_do_it_is_enough(tmp_path):
    w, c = start(tmp_path, "cormac")
    bring(w, c, "surgery", "haruto", "bea")
    talk_ = [{"action": "talk", "target": "Haruto Endo"}]
    got = await verbs.told_in_words(w, c, "say to Haruto Endo: sit down and let her do your bandages", talk_, MockLLM(default='{"number": 1}'))
    assert got == [{"action": "change", "target": "get Haruto to let Bea dress his burned hands"}]
    assert await verbs.told_in_words(w, c, "say to Haruto Endo: do they hurt?", talk_, MockLLM(default='{"number": 0}')) == talk_


async def test_once_it_is_done_they_do_not_go_back_to_the_quarrel(tmp_path):
    w, c = start(tmp_path, "cormac")
    sent(w, c, "surgery")
    await verbs.perform(w, c, [{"action": "change", "target": "get Haruto to let Bea dress his burned hands"}], MockLLM())
    assert w.state.stakes["burns"][0] == "treated" and all(m["beat"] == 3 for m in w.state.meetings)


# asking the whole room at once (D-077)
def reads(monkeypatch, **reasons):
    async def read(world, cid, pid, said, judge):
        return confront.wanted(world, cid, pid, said, world.pressing, {"reason": reasons.get(pid, reasons.get("rest", "some"))}, [])
    monkeypatch.setattr(sway, "read", read)


def together(tmp_path, extra="cormac"):
    """Everybody in the garage, and staying there."""
    from rpg.world import _send
    w, c = start(tmp_path, extra)
    w.state.characters[c].place = "garage"
    for p in ("rosalind", "cormac", "bea", "haruto", "winifred", "emil"):
        _send(w.state, p, "garage", 5000, "for the test")
        w.state.things[p].at = "garage"
    return w, c


async def ask_all(w, c, **kwargs):
    model = MockLLM(default="All right.")
    return [e async for e in turn.play_turn(w, c, interpreter=model, narrator=model, speaker=model, **kwargs)]


ROOM = {"action": "persuade", "target": "*all", "want": "come", "words": "Coats on.", "with": ""}


async def test_everybody_is_asked_at_once_and_each_answers_for_themselves(tmp_path, monkeypatch):
    w, c = together(tmp_path)
    reads(monkeypatch, bea="eager", emil="eager", rest="none")
    before = w.state.minute
    out = await ask_all(w, c, direct=ROOM)
    said = [e["notice"] for e in out if "notice" in e]
    assert "Coming with you: Bea Novak, Emil Sandoval. Set off, and they will follow." in said and "Not coming: Rosalind Achterberg, Cormac Daly, Haruto Endo, Winifred Tate." in said
    assert set(w.state.company) == {"bea", "emil"} and w.state.minute - before <= 5
    asked = [e["speaker"] for e in out if "speaker" in e][:2]  # one who will and one who will not, and not a speech from each
    assert asked == ["Bea Novak", "Rosalind Achterberg"]
    actions_ = [{"action": "move", "target": "the yard"}]
    await verbs.perform(w, c, actions_, MockLLM())
    assert {w.state.things[p].at for p in ("bea", "emil")} == {"yard"} and w.state.things["haruto"].at == "garage"


async def test_each_roll_is_the_one_they_would_have_had_alone(tmp_path, monkeypatch):
    reads(monkeypatch)
    came = []
    for i, asks in enumerate(([ROOM], [{**ROOM, "target": p} for p in ("rosalind", "cormac", "bea", "haruto", "winifred", "emil")])):
        (tmp_path / str(i)).mkdir()
        w, c = together(tmp_path / str(i))
        w.state.seed = "same"
        for a in asks:
            await ask_all(w, c, direct=a)
        came.append(set(w.state.company))
    assert came[0] == came[1]


async def test_a_room_can_be_sent_somewhere_and_asked_for_nothing_else(tmp_path, monkeypatch):
    w, c = together(tmp_path)
    reads(monkeypatch, bea="eager", emil="eager", rest="none")
    out = await ask_all(w, c, direct={**ROOM, "want": "believe"})
    assert "one person at a time" in out[0]["notice"] and not w.state.company
    out = await ask_all(w, c, direct={**ROOM, "want": "go", "what": "kitchen"})
    assert any(e.get("notice") == "Going to the kitchen: Bea Novak, Emil Sandoval." for e in out)
    assert {w.state.things[p].at for p in ("bea", "emil")} == {"kitchen"}


def test_everybody_can_be_typed(tmp_path):
    w, c = start(tmp_path, "cormac")
    bring(w, c, "garage", "bea", "emil")
    ask = lambda line: confront.asked_to_persuade(w, c, line) or {}  # noqa: E731
    got = ask("persuade Everybody here: come with me \u2014 coats on")
    assert (got["target"], got["want"], got["words"]) == ("*all", "come", "coats on")
    assert ask("persuade everyone to go to the kitchen")["target"] == "*all"
    assert ask("say: Everyone come with me to the flags")["target"] == "*all"
    assert ask("say to Bea Novak: come with me, everybody else is mad")["target"] == "bea"
    assert not ask("say: does everyone want to come with me?") and not ask("say: everyone has gone mad")


async def test_asked_again_they_stay_on(tmp_path, monkeypatch):
    w, c = together(tmp_path)
    reads(monkeypatch, rest="eager")
    await ask_all(w, c, direct=ROOM)
    until = w.state.company["bea"]["until"]
    w.commit(Event(type="waited", character=c, data={"minutes": 60}))
    out = await ask_all(w, c, direct=ROOM)
    assert out[0]["notice"].startswith("Staying with you: ") and w.state.company["bea"]["until"] > until


async def test_the_lights_can_be_seen_until_they_stop(tmp_path):
    w, c = start(tmp_path, "cormac")
    look = lambda text: tried(w, c, text, {"action": "look", "target": ""})  # noqa: E731
    w.state.characters[c].place = "yard"
    seen = actions.observe(w, c)
    assert "green and red light" in seen.description and seen.sky == "Lights in the sky"
    for text in ("look at the sky", "look up", "look around"):
        assert "green and red light" in await look(text)
    w.state.characters[c].place = "mess"
    seen = actions.observe(w, c)
    assert "green and red light" not in seen.description and seen.sky == "Lights in the sky"
    assert "cannot see the sky" in await look("look at the sky")
    w.state.stakes["sky"][0] = "quiet"
    w.state.characters[c].place = "flags"
    seen = actions.observe(w, c)
    assert "no coloured lights" in seen.description and not seen.sky and "no coloured lights" in await look("look up")


def test_a_case_can_be_made_a_piece_at_a_time(tmp_path):
    w, c = start(tmp_path, "emil")
    keys = knows(w, c, "base_six", "wrong_emil", "swings_emil")
    first, _, show = accuse.make(w, c, "rosalind", "emil", "extra", keys[1:])
    assert "It does not show that only six of you came here." in first and "bring the rest" in " ".join(first)
    assert "That shows that it is Emil Sandoval." in show  # and she knows it when she answers
    assert writer.been_shown(w, c, "rosalind")
    assert "Go ahead" in accuse.make(w, c, "rosalind", "emil", "extra", keys[:1])[0][0]


def test_another_listener_has_not_seen_what_the_first_was_shown(tmp_path):
    w, c = start(tmp_path, "emil")
    keys = knows(w, c, "base_six", "wrong_emil", "swings_emil")
    accuse.make(w, c, "cormac", "emil", "extra", keys[1:])
    assert "Go ahead" not in accuse.make(w, c, "rosalind", "emil", "extra", keys[:1])[0][0]


async def test_those_who_watch_a_test_know_what_it_showed(tmp_path):
    w, c = start(tmp_path, "emil")
    w.commit(Event(type="took", character=c, data={"item": "compass"}))
    w.state.stakes["sky"][0] = "quiet"
    from rpg.world import _send
    for p in ("rosalind", "emil"):
        _send(w.state, p, "flags", 5000, "for the test")
    bring(w, c, "flags", "rosalind", "emil")
    said = await tried(w, c, "use compass on Emil", {"action": "use_on", "target": "Emil Sandoval", "uses": "compass"})
    assert w.state.stakes["test_emil"][0] == "swings", said
    assert any("needle swung round to point at Emil" in m.text for m in w.state.held("rosalind", "memory"))
    assert suspicion.score(w, "rosalind", "emil") >= 6


async def test_once_somebody_is_proved_everybody_knows_it_and_the_player_is_told_what_to_decide(tmp_path):
    from rpg import talk
    w, c = together(tmp_path, "emil")
    keys = knows(w, c, "base_six", "wrong_emil", "swings_emil")
    accuse.make(w, c, "rosalind", "emil", "extra", keys[1:])
    assert not accuse.outcome(w, "rosalind") and not accuse.choices(w)
    accuse.make(w, c, "rosalind", "emil", "extra", keys)
    accuse.make(w, c, "rosalind", "emil", "extra", keys)
    assert w.state.stakes["named"][0] == "emil"
    assert all("proved it in front of everybody" in w.state.held(p, "memory")[-1].text for p in ("rosalind", "cormac", "emil"))
    w.state.stakes["verdict"][0] = "right"
    assert "There was never any Emil" in accuse.outcome(w, "rosalind")
    prompt = writer.brief(w, c, "So what now?", [], [], "rosalind", [])
    assert "SETTLED NOW" in prompt and "It was not proved" not in prompt
    ways = accuse.choices(w)
    assert len(ways) == 3 and {x["at"] for x in ways} == {"garage"}
    got = await talk.weigh(w, c, "rosalind", "I think we should just kill him", MockLLM(default="{}"))
    assert "That is yours to decide, in the garage." in got.notices and "use Accuse" not in " ".join(got.notices)
    bring(w, c, "garage", "emil")
    step = {"action": "change", "target": ways[1]["deed"]}
    out = [e async for e in turn.play_turn(w, c, direct=step, interpreter=MockLLM(default="{}"), narrator=MockLLM(default="x"), speaker=MockLLM(default="x"))]
    assert "Go ahead" in str(out)
    [e async for e in turn.play_turn(w, c, text="y", interpreter=MockLLM(default="{}"), narrator=MockLLM(default="x"), speaker=MockLLM(default="x"))]
    assert w.state.stakes["fate"][0] == "left" and not accuse.choices(w)


@pytest.mark.parametrize("text, read, meant", [
    ("leave him behind when the plane goes", 2, 1), ("let's just leave Emil here when we fly home", 2, 1),
    ("give him my seat", 2, 2), ("send him back out onto the ice", 0, 0), ("do it", 2, 2)])
def test_the_way_it_is_decided_is_the_way_it_was_put(tmp_path, text, read, meant):
    w, c = together(tmp_path, "emil")
    w.state.stakes |= {"named": ["emil", 5], "verdict": ["right", 6]}
    ways = [x["deed"] for x in accuse.choices(w)]
    assert overrides._which_way_it_goes(w, c, text, [{"action": "change", "target": ways[read]}])[0]["target"] == ways[meant]
