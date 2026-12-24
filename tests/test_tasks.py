from rpg import actions, overrides, sway, tasks, verbs
from rpg.module import load_module
from rpg.save import World


def start(tmp_path):
    w = World.create(tmp_path / "w.world", load_module("packs/otters_weir"))
    c = actions.join(w, "Rowan", [])
    return w, c


def give(thing, to="Rowan"):
    return {"do": "give", "thing": thing, "to": to}


def set_going(w, c, who, *raw):
    steps, words = tasks.check(w, c, who, list(raw))
    assert steps, words
    tasks.start(w, c, who, steps, words)
    return words


def wait(w, c, minutes):
    return verbs.pass_time(w, c, minutes, named=True)[1] + tasks.run(w, c)


def test_fetching_is_going_taking_coming_back_and_handing_over(tmp_path):
    w, c = start(tmp_path)
    set_going(w, c, "ulf", give("long boathook"))
    seen = []
    for _ in range(8):
        seen += wait(w, c, 10)
        if tasks.current(w, "ulf") is None:
            break
    assert w.state.things["boathook"].at == f"character:{c}", seen
    assert any("hands you the long boathook" in n for n in seen)


def test_a_thing_up_high_is_got_with_a_tool_fetched_first(tmp_path):
    w, c = start(tmp_path)
    w.state.things["dowrybox"].hidden = None
    steps, words = tasks.check(w, c, "ulf", [{"do": "take", "thing": "dowry box"}])
    assert [s["thing"] for s in steps][-1] == "dowrybox" and len(steps) == 2 and "boathook" in words


def test_what_cannot_be_done_is_refused_before_anything_starts(tmp_path):
    w, c = start(tmp_path)
    assert tasks.check(w, c, "wren", [give("long boathook")])[1].startswith("will not")
    assert tasks.check(w, c, "wren", [{"do": "take", "thing": "writing desk"}])[0] is None
    assert not w.state.plans


def test_something_changed_on_the_way_stops_it_and_they_say_why(tmp_path):
    w, c = start(tmp_path)
    set_going(w, c, "ulf", give("long boathook"))
    w.state.things["boathook"].at = f"character:{c}"
    seen = []
    for _ in range(6):
        seen += wait(w, c, 10)
    w.state.characters[c].place = w.state.things["ulf"].at
    seen += tasks.run(w, c)
    assert tasks.current(w, "ulf") is None and any("could not do" in n or "cannot do" in n for n in seen), seen


def test_asked_for_and_agreed_it_is_under_way_and_not_yet_done(tmp_path):
    w, c = start(tmp_path)
    w.state.characters[c].place = w.state.things["ulf"].at
    got = {"trying": True, "claim": "", "about": "", "act": "task", "reason": "eager",
           "steps": [give("long boathook")], "said": "fetch me the boathook"}
    notices, show = sway.sway(w, c, "ulf", got)
    assert tasks.current(w, "ulf") and "None of it has happened yet" in show, (notices, show)
    assert w.state.things["boathook"].at != f"character:{c}"


def test_replaying_an_errand_gives_the_same_state(tmp_path):
    w, c = start(tmp_path)
    set_going(w, c, "ulf", give("long boathook"), {"do": "say", "to": "Jessamy", "what": "Come to the green."})
    for _ in range(6):
        wait(w, c, 10)
    state = w.state.model_dump()
    w.close()
    assert World.load(tmp_path / "w.world").state.model_dump() == state


def test_a_person_fetched_is_brought_back_to_you(tmp_path):
    w, c = start(tmp_path)
    here = w.state.characters[c].place
    set_going(w, c, "wren", {"do": "go", "place": "green"}, {"do": "bring", "to": "Ulf"})
    for _ in range(10):
        wait(w, c, 10)
        if tasks.current(w, "wren") is None:
            break
    assert w.state.things["ulf"].at == here == w.state.things["wren"].at


def test_what_you_hold_can_be_handed_over_to_be_delivered(tmp_path):
    w, c = start(tmp_path)
    w.state.characters[c].place = w.state.things["wren"].at
    w.state.things["veil"].at = f"character:{c}"
    set_going(w, c, "wren", give("veil", "Jessamy"))
    assert tasks.run(w, c)[0].startswith("You hand Wren")
    for _ in range(8):
        wait(w, c, 10)
    assert w.state.things["veil"].at == "jessamy"


def test_a_name_then_an_order_is_said_to_them_and_talk_about_them_is_not(tmp_path):
    w, c = start(tmp_path)
    w.state.characters[c].place = w.state.things["wren"].at
    for line in ("wren take this to jessamy", "Wren can u go find it", "wren. come here", "oi wren mate, where is it",
                 "wren are u gonna take it"):
        assert overrides.addressed(w, c, line) == "Wren", line
    for line in ("wren says you won't", "wren will be furious", "take wren the mouse", "ulf fetch the hook"):
        assert not overrides.addressed(w, c, line), line


def test_follow_means_follow_even_when_they_have_left(tmp_path):
    w, c = start(tmp_path)
    talk = [{"action": "talk", "target": "Barnaby Stitch"}]
    assert overrides.apply(w, c, "follow barnaby", talk) == [{"action": "follow", "target": "Barnaby Stitch"}]
    assert overrides.apply(w, c, "follow the river", talk)[0]["action"] == "talk"


def test_a_promise_with_a_condition_on_it_does_not_bind():
    assert tasks.unconditional("I'll count it. I'll have it out with her when I've seen the coins.") == "I'll count it."
    assert tasks.unconditional("I'm going to tell Gran. Keep quiet till then.").startswith("I'm going to tell Gran.")


def test_the_last_step_done_is_the_errand_done(tmp_path):
    w, c = start(tmp_path)
    w.state.characters[c].place = w.state.things["ulf"].at
    set_going(w, c, "ulf", give("long boathook"))
    for _ in range(4):
        tasks.run(w, c)
        if w.state.things["boathook"].at == f"character:{c}":
            break
        wait(w, c, 5)
    assert tasks.current(w, "ulf") is None
