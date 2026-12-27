# SPOILERS: plays parts of Night Shift by hand. Do not read this if you mean to play it.
import pytest

from rpg import actions, phones
from rpg.lint import problems
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "n.world", load_module("packs/night_shift"))
    return w, actions.join(w, "Sam", [])


def go(w, c, *places):
    for p in places:
        actions.move(w, c, p)


def until(w, c, minute):
    while w.state.minute < minute:
        actions.wait(w, c, minute - w.state.minute)
        actions.unfold(w, c)
        phones.due(w, c)


def name_them(w, c, who):
    w.state.characters[c].place = "lobby"
    until(w, c, 360)
    actions.unfold(w, c)
    deed = next(d for d in actions.deeds_here(w, c) if who in d)
    for _ in range(2):  # said once it warns, said again it is meant; a poor roll may be tried again
        for _ in range(8):
            try:
                actions.change(w, c, deed)
            except actions.ActionError:
                pass
            if w.state.stakes["verdict"][0] != "none":
                return


def ending(w, c):
    until(w, c, 395)
    for _ in range(6):
        actions.unfold(w, c)
    return actions.end_due(w)


def test_it_is_sound():
    assert problems(load_module("packs/night_shift")) == []


def test_doing_nothing_ends_it(town):
    w, c = town
    assert ending(w, c).startswith("No name")


def test_proof_is_needed_to_name_the_right_person_and_is_enough(town):
    w, c = town
    actions.learn(w, c, "in_b")
    name_them(w, c, "Lorraine")
    assert ending(w, c).startswith("The whole truth")


def test_anyone_else_can_be_named(town):
    w, c = town
    name_them(w, c, "Augie")
    assert ending(w, c).startswith("The owner")


def test_the_locked_room_opens_to_the_bar_or_the_keys(town):
    w, c = town
    w.state.characters[c].place = "corridor"
    with pytest.raises(actions.ActionError):
        actions.move(w, c, "studio_b")
    assert any(i.id == "stand" for i in actions.observe(w, c).items)


def test_people_elsewhere_are_only_rung(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.study(w, c, "calllog")
    assert phones.ring(w, c, "Benny")[-1].endswith("They answer.")
    phones.hang_up(w, c)
    assert phones.ring(w, c, "Lorraine")[-1].endswith("They answer.")  # she has a telephone on her


def test_a_lock_is_only_forced_with_something_the_player_named(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "corridor"
    step = [{"action": "use_on", "target": "b_door", "uses": "stand", "aim": "open"}]
    assert overrides.apply(w, c, "open the door to studio b", step) == [{"action": "open", "target": "Studio B door"}]
    for said in ("force the door with the mic stand", "lever it open with that steel bar"):
        assert overrides.apply(w, c, said, step)[0]["action"] == "use_on"


def test_what_is_said_only_down_a_line_is_not_said_to_your_face(town):
    w, c = town
    w.state.characters[c].place = "studio_b"
    assert "l_home" not in actions.clues_on_offer(w, c, "lorraine")
    assert actions.claimed(w, "lorraine", c) == ""
    w.state.characters[c].place = "lobby"
    assert "l_home" in actions.clues_on_offer(w, c, "lorraine")
    assert actions.claimed(w, "lorraine", c)
    actions.learn(w, c, "l_not_home")
    assert actions.claimed(w, "lorraine", c) == "somewhere you will not name"


def test_the_cleaner_hands_over_for_her_glasses(town):
    from rpg import needs
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.take(w, c, "glasses")
    w.state.characters[c].place = "closet"
    needs.gift(w, c, "dot", "glasses", "", False)
    assert any(t.name == "black book" for t in actions.observe(w, c).carried)


def test_hearing_of_somewhere_only_rung_does_not_break_the_map(town):
    w, c = town
    actions.hear_of_places(w, c, "she says she is at home on Ferry Terrace")
    assert "voss_house" not in {n["id"] for n in actions.observe(w, c).map["nodes"]}


def test_a_question_down_the_line_is_put_to_whoever_is_on_it(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.study(w, c, "calllog")
    phones.ring(w, c, "Benny")
    for said, step in (("where are you right now?", {"action": "examine", "target": ""}),
                       ("is that knocking i can hear?", {"action": "examine", "target": "front window"}),
                       ("where are you?", {"action": "other", "target": "asks where they are"})):
        assert overrides.apply(w, c, said, [step])[0]["action"] == "talk"
    for said, step in (("whats in the call log?", {"action": "examine", "target": "call log"}),
                       ("look around", {"action": "look"}),
                       ("shake the handset", {"action": "other", "target": "shake"})):
        assert overrides.apply(w, c, said, [step]) == [step]


def test_what_a_caller_claims_is_on_record(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    until(w, c, 90)
    phones.answer(w, c)
    assert {"l_home", "l_window"} <= set(w.state.characters[c].clues)


def test_and_so_is_what_they_leave_in_a_message(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    until(w, c, 125)
    phones.play(w, c)
    assert {"l_home", "a_home"} <= set(w.state.characters[c].clues)


def test_words_said_with_a_call_are_not_lost_in_the_dialling(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "lobby"
    call = {"action": "call", "target": "Augie"}
    for said in ("ring augie, say the police want you", "ring augie and tell him the police want him",
                 "call augie. the police want a word"):
        assert [s["action"] for s in overrides.apply(w, c, said, [call])] == ["call", "talk"]
    for said in ("ring augie", "call augie on the cordless", "phone augie at once"):
        assert overrides.apply(w, c, said, [call]) == [call]


def test_reading_what_you_hold_is_not_taking_it_again(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.take(w, c, "cordless telephone")
    step = [{"action": "take", "target": "cordless telephone"}]
    assert overrides.apply(w, c, "read the cordless telephone", step)[0]["action"] == "examine"
    assert overrides.apply(w, c, "take the cordless telephone", step) == step


def test_walking_up_to_whoever_you_rang_ends_the_call(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.take(w, c, "cordless telephone")
    actions.study(w, c, "calllog")
    phones.ring(w, c, "Augie")
    assert phones.on_line(w, c)
    w.state.characters[c].place = "backlot"
    assert phones.on_line(w, c) is None


def test_someone_is_heard_to_move_behind_a_shut_door(town):
    w, c = town
    w.state.characters[c].place = "corridor"
    assert actions.behind_the_door(w, c) == "Studio B door"
    w.state.opened.append("b_door")
    assert actions.behind_the_door(w, c) == ""


def test_nobody_rings_about_what_has_already_been_said(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.learn(w, c, "mum_out")
    assert "benny_first" not in [x["key"] for x in phones._expected(w, c)]


def test_no_route_goes_through_a_shut_door(town):
    w, c = town
    for start in ("studio", "lobby", "corridor"):
        w.state.characters[c].place = start
        with pytest.raises(actions.ActionError):
            actions.move(w, c, "Studio B")
    w.state.opened.append("b_door")
    w.state.characters[c].place = "studio"
    actions.move(w, c, "Studio B")
    assert w.state.characters[c].place == "studio_b"


def test_knocking_calls_through_the_door(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "corridor"
    step = [{"action": "open", "target": "Studio B door"}]
    assert overrides.apply(w, c, "bang on the studio b door", step)[0]["action"] == "talk"
    assert overrides.apply(w, c, "open the studio b door", step) == step


def test_being_found_in_person_ends_the_claim(town):
    w, c = town
    w.state.characters[c].place = "lobby"
    actions.learn(w, c, "l_home")
    assert any("I am at home" in x for x in actions.stands(w, "lorraine"))
    w.state.characters[c].place = "studio_b"
    notices = actions.unfold(w, c)[0]
    assert any("somewhere else" in n for n in notices)
    assert {"l_home"} <= set(w.state.characters[c].caught)
    stands = " ".join(actions.stands(w, "lorraine"))
    assert "You no longer claim" in stands and "I am at home" not in stands and "do not say you are anywhere else" in stands
    w.state.characters[c].place = "lobby"
    assert actions.claimed(w, "lorraine", c) == "somewhere you will not name"


def test_her_price_can_be_learned_and_paid_in_front_of_her(town):
    w, c = town
    for clue in ("l_page", "l_not_home"):
        actions.learn(w, c, clue)
    w.state.characters[c].place = "studio_b"
    assert "l_price" in actions.clues_on_offer(w, c, "lorraine")
    w.state.things["book"].at = f"character:{c}"
    assert "tear out Lorraine's page and burn it" in actions.deeds_here(w, c)


def test_waiting_until_the_hour_it_already_is_does_not_skip_half_a_day(town):
    from rpg import overrides
    w, c = town
    w.state.minute = 360
    step = [{"action": "wait", "until": "06:00"}]
    assert overrides.apply(w, c, "wait until 6", step) == [{"action": "wait", "minutes": 1}]


def test_at_the_end_a_name_is_an_answer(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "lobby"
    until(w, c, 360)
    actions.unfold(w, c)
    chat = [{"action": "talk", "target": "Ines"}]
    for said in ("it was augie marsh", "augie did it", "augie"):
        got = overrides.apply(w, c, said, chat)
        assert got[0]["action"] == "change" and "Augie" in got[0]["target"]
    for said in ("ines, was augie here tonight?", "it was augie or dot"):
        assert overrides.apply(w, c, said, chat)[0]["action"] == "talk"


def test_it_opens_on_a_scene_and_says_who_people_are(tmp_path):
    w = World.create(tmp_path / "o.world", load_module("packs/night_shift"))
    c = actions.join(w, "Sam", [])
    assert actions.opening_words(w, c)
    assert {t.name for t in actions.observe(w, c).people} >= {"Ines Ferreira", "Sunil Rao", "Dot Hibbert"}
    assert any(lead["kind"] == "who" and lead["name"] == "Ines Ferreira" for lead in actions.leads(w, c))
    for _ in range(4):
        actions.wait(w, c, 3)
        actions.unfold(w, c)
    assert w.state.running is None
    assert {w.state.things[p].at for p in ("ines", "sunil")} == {"booth"}
    assert w.state.things["dot"].at == "closet"


def test_a_name_is_still_an_answer_when_other_things_name_them_too(town):
    from rpg import overrides
    w, c = town
    w.state.characters[c].place = "lobby"
    until(w, c, 360)
    actions.unfold(w, c)
    assert sum("Lorraine" in d for d in actions.deeds_here(w, c)) > 1
    for said in ("say: Lorraine did it! She lied about where she was!", "say: It must be Lorraine!"):
        got = overrides.apply(w, c, said, [{"action": "talk", "target": "Ines"}, {"action": "talk", "target": "Sunil"}])
        assert got[0]["action"] == "change" and "Lorraine Voss killed" in got[0]["target"]
