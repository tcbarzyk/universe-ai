"""Errands keep their words, a person's own cause decides them, and threats are a way to win that can cost you."""

from rpg import actions, sway, turn
from rpg.world import Event

from tests.test_gallow_cross import go, new


def got(**over) -> dict:
    return {"trying": True, "claim": "", "about": "", "harms": False, "threat": False, "act": "visit",
            "target": "Gyles Pardew", "doer": "", "purpose": "Ask what is in the daybook.", "tone": "asking",
            "reason": "some", "fits": "unknown", "suits": "neutral", "same_as": "", "corrects": False, "proof": [],
            "matter": "", "blames": "", "said": "say to Joan: go and ask Pardew", **over}


def at_the_hall(tmp_path, traits=()):
    w, c = new(tmp_path)
    go(w, c, "hall", at=600)
    return w, c


def intent(w, pid):
    return next((i for i in w.state.intents if i["person"] == pid), None)


def test_an_errand_keeps_what_was_asked_and_plants_no_accusation(tmp_path):
    w, c = at_the_hall(tmp_path)
    notices, _ = sway.sway(w, c, "reeve", got(reason="eager"))
    assert not any("Roll" in n for n in notices) and "go and see Gyles Pardew" in " ".join(notices)
    errand = intent(w, "reeve")
    assert errand["purpose"] == "Ask what is in the daybook." and errand["tone"] == "asking"
    w.commit(Event(type="waited", character=c, data={"minutes": 90}))
    assert sway.act_due(w) and not [b for b in w.state.beliefs.get("gyles", [])]
    meeting = next(m for m in w.state.meetings if m["who"] == "reeve")
    opening = turn._beats(w, meeting)[0][1]
    assert "Ask what is in the daybook." in opening and "asking" in opening


def test_with_no_cause_the_answer_is_no_without_a_roll(tmp_path):
    w, c = at_the_hall(tmp_path)
    for reason in ("none", "against"):
        notices, show = sway.sway(w, c, "reeve", got(reason=reason, tone="hostile", purpose="Insult him."))
        assert notices == ["Joan Harbin will not."] and "will not do what they ask" in show
    assert intent(w, "reeve") is None


def test_a_threat_needs_no_cause_and_a_weapon_helps(tmp_path):
    w, c = at_the_hall(tmp_path)
    bare, _ = sway.sway(w, c, "reeve", got(threat=True, reason="none"))
    assert any("Roll" in n for n in bare) and "what you are holding" not in bare[0]
    w2, c2 = at_the_hall(tmp_path / "armed")
    weapon = next(i for i, spec in w2.module.items.items() if spec.weapon)
    w2.state.things[weapon].at = f"character:{c2}"
    armed, _ = sway.sway(w2, c2, "reeve", got(threat=True, reason="none"))
    assert "what you are holding +3" in armed[0]


def test_someone_bold_who_stands_up_to_a_threat_reports_it_and_the_timid_do_not(tmp_path):
    w, c = at_the_hall(tmp_path)
    for pid, spec in w.module.people.items():
        if pid != "reeve":
            assert bool(sway._report(w, c, pid)) == (spec.bold >= 0), pid


def test_going_to_a_person_is_going_to_see_them(tmp_path):
    w, c = at_the_hall(tmp_path)
    sway.sway(w, c, "reeve", got(act="go", reason="eager"))
    assert intent(w, "reeve")["act"] == "visit"


def test_a_threat_over_something_they_cannot_do_on_the_spot_is_still_answered(tmp_path):
    w, c = at_the_hall(tmp_path)
    notices, show = sway.sway(w, c, "reeve", got(threat=True, act="open", target="the gaol", reason="against"))
    assert notices and not any("gives way" in n for n in notices) and ("frightened" in show or "not cowed" in show)


def test_doubt_is_reason_enough_to_go_and_ask(tmp_path):
    w, c = at_the_hall(tmp_path)
    for minute in range(600, 640):  # find a roll that leaves her unsure
        w2, c2 = new(tmp_path / str(minute))
        go(w2, c2, "hall", at=minute)
        notices, _ = sway.sway(w2, c2, "reeve", got(claim="Nye never touched the candlestick.", about="Nye Fletcher"))
        if "is not sure" in notices[0]:
            assert intent(w2, "reeve")["act"] == "visit"
            return
    raise AssertionError("no unsure roll found")
