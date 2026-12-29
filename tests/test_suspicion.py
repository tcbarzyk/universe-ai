"""SPOILERS for Station Nine. People suspect each other for reasons the game holds, and act on them (D-071)."""

import asyncio
import sys
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, confront, npc, overrides, resolve, suspicion, verbs, writer
from rpg.module import ModuleDef, load_module
from rpg.save import World
from rpg.world import Event

sys.path.insert(0, str(Path(__file__).parent))
from test_station_nine import PACK, accuse, at, copy_of, deed, do, game, knows, later, play, settle  # noqa: E402, F401


def test_somebody_asked_whom_they_suspect_has_a_name_and_a_reason(game):
    w, c = game
    suspicion.come_up(w)
    of, _, best = suspicion.top(w, "halvard")
    assert of == "desmond" and best["say"] in "\n".join(suspicion.lines(w, "halvard"))
    got, show = suspicion.asked(w, c, "halvard", "so who do you suspect then")
    assert best["say"] in show and got == best and "halvard_saw_desmond" not in w.state.characters[c].clues
    assert suspicion.air(w, c, "halvard", got) and "halvard_saw_desmond" in w.state.characters[c].clues  # once said
    assert suspicion.asked(w, c, "halvard", "pass the salt") == (None, "")
    assert any("Suspects Desmond" in x for x in suspicion.journal(w, c, "halvard"))


def test_what_was_only_heard_is_never_told_as_seen(game):
    w, c = game
    suspicion.come_up(w)
    best = suspicion.top(w, "halvard")[2]
    assert suspicion.pass_on(w, "yusuf", best, "halvard")
    theirs = next(h for h in w.state.suspects["yusuf"] if h["key"] == best["key"])
    assert theirs["say"].startswith("Halvard came back") and theirs["by"] < best["by"]


def test_a_first_hand_reason_needs_words_for_passing_on():
    raw = load_module(PACK).model_dump()
    raw["reasons"]["odd_h"]["told"] = ""
    with pytest.raises(ValueError, match="odd_h"):
        ModuleDef.model_validate(raw)


def test_evidence_put_in_front_of_people_turns_them(game):
    w, c = game
    notes = suspicion.shown(w, c, ["rota_seen"], ["lorna", "priya"])
    assert suspicion.top(w, "lorna")[0] == "tully" and any("now suspects Tully" in n for n in notes)


def test_what_the_player_persuades_them_of_counts(game):
    w, c = game
    assert suspicion.told(w, c, "lorna", "yusuf", "Yusuf broke the radio himself", 1, True, [])
    assert suspicion.top(w, "lorna")[0] == "yusuf"


def test_a_vote_is_read_from_plain_words(game):
    w, c = game
    later(w, c, 1, 18, 59)
    at(w, c, "mess")
    for _ in range(6):
        if suspicion.asking(w, c):
            break
        play(w, c, action="wait", minutes=5)
    assert suspicion.asking(w, c)
    assert suspicion.ballot(w, c, "vote for the tractor") is False
    assert suspicion.ballot(w, c, "what do you think lorna") is None
    for line, of in [("tully", "tully"), ("lorna, I think it's Tully", "tully"), ("it's halvard", "halvard"), ("nobody", ""),
                     ("none of them", ""), ("i'd say Priya Sen", "priya"), ("lock up yusuf", "yusuf"), ("lorna", "lorna")]:
        assert suspicion.ballot(w, c, line) and w.state.votes[c]["for"] == of, line
    for line in ("tully what were you doing last night", "tully?", "halvard sit down", "I think we should talk"):
        assert suspicion.ballot(w, c, line) is None, line
    out = play(w, c, line="i vote tully")
    assert "You: Tully" in out and w.state.counted


def test_whoever_is_voted_in_is_let_out_in_the_morning_and_not_taken_for_the_same_again(game):
    w, c = game
    suspicion.come_up(w)
    w.commit(Event(type="locked_up", data={"who": "desmond", "at": "storeroom", "until": 1440 + 420}))
    assert actions.confined(w, "desmond") and w.state.things["desmond"].at == "storeroom"
    assert suspicion.top(w, "halvard") is None
    later(w, c, 2, 9)
    assert not actions.confined(w, "desmond") and w.state.things["desmond"].at != "storeroom"


def test_nobody_locked_in_is_taken_in_the_night(tmp_path):
    for seed in "abcdefgh":
        w = World.create(tmp_path / f"{seed}.world", load_module(PACK), seed=seed)
        c = actions.join(w, "Jo")
        for who in ("halvard", "priya", "yusuf"):
            w.commit(Event(type="locked_up", data={"who": who, "at": "storeroom", "until": 1440 + 420}))
        at(w, c, "bunkroom")
        later(w, c, 2, 1)
        assert copy_of(w) == "desmond"


def test_the_player_can_be_locked_in_by_the_vote(game):
    w, c = game
    for p in ("lorna", "halvard", "yusuf"):
        suspicion.take_up(w, p, "x", suspicion.PLAYER, 9, "They did it.")
    at(w, c, "mess")
    suspicion.count(w, c, "k", ["lorna", "halvard", "yusuf", "priya"], True)
    assert c in w.state.held_until and w.state.characters[c].place == "storeroom"


def test_suspecting_the_player_makes_them_harder_to_talk_round(game):
    w, c = game
    assert suspicion.wary(w, "priya", c) == 0
    suspicion.take_up(w, "priya", "x", suspicion.PLAYER, 3, "They did it.")
    assert suspicion.wary(w, "priya", c) == -3


def test_how_somebody_takes_the_player_can_be_seen_in_a_word(game):
    from play import app
    w, c = game
    at(w, c, w.state.things["lorna"].at)
    seen = lambda: {p["id"]: p["feels"] for p in app.seen(w, c)["people"]}  # noqa: E731
    assert seen()["lorna"] == ""  # nothing in particular: nothing shown
    w.commit(Event(type="regarded", character=c, data={"person": "lorna", "delta": 2}))
    assert seen()["lorna"] == "likes you"
    suspicion.take_up(w, "lorna", "x", suspicion.PLAYER, 5, "They did it.")
    assert seen()["lorna"] == "suspects you"  # it counts for more than liking them, and is what they should know
    w.state.minute, w.state.things["lorna"].at = 24 * 60 + 60, "bunkroom"
    assert suspicion.shows(w, "lorna", c) == ""  # asleep


@pytest.mark.parametrize("who", ["halvard", "desmond", "yusuf", "priya"])
def test_whoever_was_taken_can_be_told_by_what_they_said_and_by_the_card(game, who):
    w, c = game
    w.commit(Event(type="resolved", data={"move": "taken", "done": True, "until": 0, "drawn": {f"{who}_is": "copy"}}))
    assert copy_of(w) == who
    at(w, c, "garage")
    w.commit(Event(type="took", character=c, data={"item": "colour_card"}))
    w.state.things[who].at = "garage"
    d = deed(w, f"test2_{who}", "warm", "garage")
    assert w.state.stakes[f"test2_{who}"][0] == "no"
    do(w, c, d)
    assert w.state.stakes[f"test2_{who}"][0] == "refused"  # not with only the two of them
    for p in ("lorna", who):
        w.state.things[p].at = "garage"
    do(w, c, d)
    assert f"cold_{who}" in w.state.characters[c].clues
    keys = knows(w, c, "sleeper", f"cold_{who}")
    for _ in range(2):
        got = accuse.make(w, c, "lorna", who, "swapped", keys)
    assert w.state.stakes["named"][0] == who, got


def test_everything_in_the_night_comes_back_the_same_on_replay(game):
    w, c = game
    at(w, c, "bunkroom")
    later(w, c, 3, 6)
    again = World.load(Path(w.db.execute("PRAGMA database_list").fetchone()[2]))
    assert again.state.suspects == w.state.suspects and again.state.stakes == w.state.stakes


def test_the_first_thing_asked_already_has_an_answer(game):
    w, c = game
    play(w, c, action="look")
    assert all(suspicion.top(w, p) for p in ("lorna", "halvard", "desmond", "yusuf", "priya"))


def test_the_journal_opens_after_people_have_said_whom_they_suspect(game):
    w, c = game
    later(w, c, 1, 12, 29)
    at(w, c, "mess")
    for _ in range(3):
        play(w, c, action="wait", minutes=5)
    assert w.state.aired[c] and any("Suspects" in n["text"] for lead in actions.leads(w, c) for n in lead["notes"])


@pytest.mark.parametrize("line,who", [
    ("lorna, come with me to the yard", "lorna"), ("yusuf, thanks for the scrap. lorna, come with me", "lorna"),
    ("lorna, ok. going to the yard now. halvard, you come too", "halvard"), ("lorna, grab your coat. we're going to the yard", "lorna"),
    ("come with me lorna", "lorna"), ("did halvard come with me lorna?", None), ("lorna, who came with me", None),
    ("lorna, it's cold out", None)])
def test_come_with_me_in_plain_talk_is_asked_and_not_only_talked_about(game, line, who):
    w, c = game
    at(w, c, "mess")
    for p in ("lorna", "halvard"):
        w.state.things[p].at = "mess"
    got = confront.asked_to_persuade(w, c, line)
    assert (got and got["target"]) == who and (not got or got["want"] == "come")


def test_what_is_meant_for_a_thing_in_another_room_does_not_fall_on_the_players_clothes(game):
    w, c = game
    at(w, c, "surgery")
    from rpg.world import CARRIED, Entity
    w.state.things["coat"] = Entity(kind="item", name="smart jacket", at=CARRIED + c, slot="over", wearer=CARRIED + c)
    with pytest.raises(actions.ActionError, match="stranger's red jacket"):
        verbs._own_clothes(w, c, "smart jacket", "cut the lining with the scissors")
    verbs._own_clothes(w, c, "smart jacket", "cut my jacket")
    verbs._own_clothes(w, c, "smart jacket", "cut the smart jacket's lining")


def test_an_answer_after_an_echo_is_not_lost():
    assert npc.aloud_only('"Clean hands." I washed every one of them, and I would do it again.').endswith("again.")
    assert npc.aloud_only('"Go." My voice is steady. "Now."') == "Go. Now."


def test_the_dead_man_lies_as_people_say_he_does(game):
    w, c = game
    at(w, c, "garage")
    assert "fists are up" in next(t.description for t in actions.observe(w, c).items if t.id == "stranger")
    w.commit(Event(type="resolved", data={"move": "taken", "done": True, "until": 0,
                                          "drawn": {"priya_is": "copy", "hands": "folded"}}))
    assert "folded his hands" in next(t.description for t in actions.observe(w, c).items if t.id == "stranger")


def test_the_writer_is_told_what_is_not_here_and_what_nobody_has_seen(game):
    w, c = game
    at(w, c, "generator_shed")
    told, away = writer.not_here(w, c, "halvard, cut the lining and show me the card")
    assert "It is in The garage" in told and "Nobody has seen it" in told and away[0] == "stranger's red jacket"
    at(w, c, "garage")
    assert writer.not_here(w, c, "halvard, cut the lining")[1] == []
    assert writer.not_here(w, c, "halvard, how are your girls")[0] == ""


@pytest.mark.parametrize("said,left", [
    ("Actually, per the rules, I must not begin with glasses; so I start with speech.", ""),
    ('She sits down. Actually, the spec forbids that habit; so instead: "Six," Lorna says.', '"Six," Lorna says.'),
    ("The rules of the station say nobody goes out alone.", "The rules of the station say nobody goes out alone.")])
def test_a_model_talking_to_itself_is_not_shown(said, left):
    assert writer.META.sub("", said).strip().endswith(left) and ("per the" not in writer.META.sub("", said))


def test_nothing_is_made_up_here_that_was_asked_for_in_another_room(game):
    w, c = game
    at(w, c, "kitchen")
    judge = MockLLM(default='{"plausible": true, "name": "garage bench", "description": "A bench.", "fixed": true}')
    assert asyncio.run(resolve.find(w, c, "garage bench", judge)) is None


def test_bringing_the_sleeper_in_takes_you_there_and_everybody_comes(game):
    w, c = game
    later(w, c, 2, 9)
    at(w, c, "flags")
    do(w, c, deed(w, "sleeper", "in", "flags"))
    assert w.state.characters[c].place == "surgery"
    said = "".join(play(w, c, action="wait", minutes=5) for _ in range(2))
    assert "Nobody's missing" in said


def test_people_call_the_storekeeper_by_name(game):
    w, c = game
    talk = " ".join(actions.common_talk(w))
    assert "Jo looks after the stores" in talk and "storekeeper" not in talk and "{player}" not in talk


@pytest.mark.parametrize("line", [
    "lorna, fine, come look with us then", "lorna, i'm going to the garage. you coming or not?",
    "come on, we're going to the garage now", "lorna come to the garage", "ok lorna, walking you to the garage now"])
def test_asking_somebody_along_is_heard_however_it_is_put(game, line):
    w, c = game
    for p in w.state.things:
        if p in w.module.people and p != "lorna":
            w.state.things[p].at = "surgery"
    asked = confront.asked_to_persuade(w, c, line)
    assert asked and (asked["target"], asked["want"]) == ("lorna", "come")


@pytest.mark.parametrize("line", ["lorna, did halvard come to the garage", "lorna, who has come along the flags", "lorna, he's coming back at six"])
def test_talk_of_coming_is_not_asking_them_along(game, line):
    w, c = game
    assert confront.asked_to_persuade(w, c, line) is None


def test_setting_off_with_somebody_who_said_they_would_come_goes_there(game):
    w, c = game
    at(w, c, "mess")
    said = [{"action": "talk", "target": "Lorna Cade"}]
    line = "ok lorna, you lead to the garage. i'm right on your boots"
    assert overrides.apply(w, c, line, said) == said
    w.commit(Event(type="favour", character=c, data={"who": "lorna", "act": "come", "until": w.state.minute + 60}))
    assert overrides.apply(w, c, line, said) == [{"action": "move", "target": w.module.places["garage"].name}]
    assert overrides.apply(w, c, "lorna, don't go to the garage, stop there", said) == said
    play(w, c, action="move", target="garage")
    assert w.state.things["lorna"].at == "garage"


def test_nobody_is_told_handling_what_is_in_another_room(game):
    w, c = game
    at(w, c, "yard")
    told = 'She crouches and lifts the edge of the red jacket. "Not yet," she says.'
    assert writer.elsewhere_told(w, c, "lorna, you open the jacket", told) == '"Not yet," she says.'
    at(w, c, "garage")
    assert writer.elsewhere_told(w, c, "lorna, you open the jacket", told) == told


def test_waiting_for_somebody_is_not_the_deed_it_mentions(game):
    w, c = game
    at(w, c, "garage")
    t = asyncio.run(verbs.perform(w, c, [{"action": "wait", "target": "", "minutes": 5}], MockLLM(),
                                  "i'm not touching that jacket till lorna is here, just waiting by it"))
    assert not any("have to do that from" in n for n in t.notices)


def test_holding_the_card_out_to_somebody_is_the_test_and_not_talk(game):
    w, c = game
    at(w, c, "garage")
    w.state.things["colour_card"].at = f"character:{c}"
    w.state.things["lorna"].at = "garage"
    talk = [{"action": "talk", "target": "Lorna Cade"}]
    for line in ("lorna, hold this card in your closed hand for a minute", "lorna can you hold the card"):
        got = overrides.apply(w, c, line, talk)
        assert got[0]["action"] == "change" and "Lorna" in got[0]["target"], line
    for line in ("lorna, don't hold the card yet", "lorna, what does the card do if you hold it"):
        assert overrides.apply(w, c, line, talk) == talk, line


def test_telling_tully_what_you_have_decided_is_deciding_it(game):
    w, c = game
    later(w, c, 1, 10)
    from test_station_nine import charge
    charge(w, c, "tully", knows(w, c, "rota_seen"))
    at(w, c, "kitchen")
    step = [{"action": "change", "target": deed(w, "fate", "kept", "kitchen")}]
    assert overrides.apply(w, c, "tully, i've made up my mind. you can stay here with us", step) == step


def test_undoing_the_cover_is_a_look_and_bringing_them_in_is_not(game):
    w, c = game
    later(w, c, 2, 9)
    at(w, c, "flags")
    other = [{"action": "use_on", "target": "motor sledge"}]
    assert overrides.apply(w, c, "unlace the cover on the sledge and look", other) == [{"action": "examine", "target": "motor sledge"}]
    assert overrides.apply(w, c, "undo the cover and bring them in", other) == other
    do(w, c, deed(w, "sleeper", "in", "flags"))
    assert "sleeper" in w.state.characters[c].clues


def test_few_words_put_to_somebody_mean_what_was_seen_of_them(game):
    w, c = game
    later(w, c, 2, 9)
    knows(w, c, "odd_halvard", "why_yusuf")
    assert confront._meant(w, c, "halvard", "what they were seen doing last night") == "odd_halvard"


def test_a_claim_of_yours_is_passed_on_as_yours(game):
    w, c = game
    suspicion.told(w, c, "lorna", "yusuf", "Yusuf broke the radio", 1, True, [])
    assert suspicion.top(w, "lorna")[2]["say"] == "Jo says that Yusuf broke the radio."


def test_nobody_sleeps_through_a_vote_they_are_sitting_at(game):
    w, c = game
    at(w, c, "mess")
    later(w, c, 2, 19, 0)
    actions.unfold(w, c)
    if w.state.running:
        assert actions.vote_ahead(w)


def test_somebody_who_came_along_is_not_called_away_by_something_else(game):
    w, c = game
    later(w, c, 2, 9)
    at(w, c, "garage")
    w.commit(Event(type="changed", character=c, data={"stake": "sleeper", "to": "in", "news": "", "gone": []}))
    w.commit(Event(type="favour", character=c, data={"who": "lorna", "act": "come", "until": w.state.minute + 60}))
    play(w, c, action="wait", minutes=10)
    assert w.state.things["lorna"].at == "garage"


@pytest.mark.parametrize("line,who", [("priya, hold this card in your hand, with lorna watching", "Priya"),
                                      ("lorna, get priya to hold the card", "Priya"), ("lorna, hold the card. priya, watch", "Lorna")])
def test_with_two_there_it_is_the_one_told_to_hold_it(game, line, who):
    w, c = game
    later(w, c, 2, 9)
    at(w, c, "garage")
    w.state.things["colour_card"].at = f"character:{c}"
    for p in ("lorna", "priya"):
        w.state.things[p].at = "garage"
    assert f"give {who}" in overrides.apply(w, c, line, [{"action": "talk", "target": "Lorna Cade"}])[0]["target"]


def test_being_locked_in_is_seen(game):
    w, c = game
    assert all(w.module.people[p].taken for p in w.module.people)


# ---- the same argument is not gone over again and again ----


TEN = Path(__file__).parent.parent / "packs" / "station_ten"


@pytest.fixture
def ten(tmp_path):
    from test_station_ten import start
    w, c = start(tmp_path, "emil")
    suspicion.come_up(w)
    return w, c


def against(w, pid, key):
    return next(h for h in w.state.suspects[pid] if h["key"] == key)


def test_what_the_player_has_heard_from_one_is_not_told_again_by_another(ten):
    w, c = ten
    sack = against(w, "cormac", "winifred_sack")
    got, must = suspicion.asked(w, c, "cormac", "who do you suspect")
    assert got == sack and "gives this reason in full" in must
    suspicion.air(w, c, "cormac", sack)
    suspicion.pass_on(w, "rosalind", sack, "cormac")
    assert suspicion.top(w, "rosalind")[0] == "winifred"
    _, must = suspicion.asked(w, c, "rosalind", "who do you suspect")
    assert "do not recite it again" in must and "Winifred" in must
    assert "has heard that one already" in "\n".join(suspicion.lines(w, "rosalind"))


def test_a_new_reason_comes_before_one_already_heard(ten):
    w, c = ten
    suspicion.air(w, c, "cormac", against(w, "cormac", "winifred_sack"))
    suspicion.take_up(w, "cormac", "said:x", "winifred", 1, "Winifred would not look at me.")
    assert suspicion.asked(w, c, "cormac", "who do you suspect")[0]["say"] == "Winifred would not look at me."


def test_nobody_goes_on_about_what_has_been_explained_to_them(ten):
    w, c = ten
    truth = w.module.reasons["winifred_sack"].answered
    suspicion.caught(w, c, "winifred", "lie_winifred", ["cormac"], truth)
    assert suspicion.explained(w, "cormac", against(w, "cormac", "winifred_sack"))
    assert suspicion.top(w, "cormac")[2]["key"] == f"owned:{truth}"
    assert not suspicion.explained(w, "emil", {"key": "winifred_sack"})  # who was not there still goes by the sack


def test_two_people_do_not_go_to_somebody_over_the_same_thing(ten):
    w, c = ten
    suspicion.pass_on(w, "rosalind", against(w, "cormac", "winifred_sack"), "cormac")
    w.commit(Event(type="pressed", data={"person": "cormac", "of": "winifred", "key": "winifred_sack"}))
    for _ in range(12):
        w.state.last_pressed = -999
        suspicion.act(w, c)
    assert "rosalind|winifred|winifred_sack" not in w.state.pressed


def test_a_table_with_nothing_new_to_say_says_where_it_stands(ten, monkeypatch):
    w, c = ten
    there = ["cormac", "bea", "emil", "haruto", "winifred"]
    monkeypatch.setattr(actions, "seated_in", lambda *a: there)
    w.state.running = {"id": next(iter(w.module.happenings)), "stage": 0}
    at_ = w.module.happenings[w.state.running["id"]].at
    for p in there:
        w.state.things[p].at = at_
        for h in w.state.suspects.get(p, []):
            suspicion.air(w, c, p, h)
        suspicion.take_up(w, p, "accused:rosalind", "rosalind", 1, "Rosalind came and accused me.")
    said = "".join(x.get("t", "") for x in suspicion.round_of(w, c, True, 5))
    assert "sack that would break" not in said and said.count("Rosalind came and accused me.") == 1
    names = [n.split()[0] for n in (w.state.things[p].name for p in w.module.people)]
    assert sum(f'"{s.format(n)}"' in said for s in suspicion.STANDS for n in names) == 2


def test_a_reason_can_only_be_answered_by_a_clue_there_is():
    raw = load_module(TEN).model_dump()
    raw["reasons"]["winifred_sack"]["answered"] = "nonsense"
    with pytest.raises(ValueError, match="winifred_sack"):
        ModuleDef.model_validate(raw)


def test_somebody_who_brings_up_one_person_and_suspects_another_says_so(ten, monkeypatch):
    w, c = ten
    monkeypatch.setattr(actions, "seated_in", lambda *a: ["cormac"])
    w.state.running = {"id": next(iter(w.module.happenings)), "stage": 0}
    w.state.things["cormac"].at = w.module.happenings[w.state.running["id"]].at
    suspicion.air(w, c, "cormac", against(w, "cormac", "winifred_sack"))
    suspicion.take_up(w, "cormac", "saw:y", "bea", 1, "Bea smelled of smoke.")
    said = "".join(x.get("t", "") for x in suspicion.round_of(w, c, True, 5))
    assert "Bea smelled of smoke. But it's still Winifred for me." in said
