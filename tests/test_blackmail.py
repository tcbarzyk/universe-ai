import asyncio

from orchestrator.llm import MockLLM
from rpg import actions, overrides, sway, verbs
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event


def start(tmp_path, traits=()):
    w = World.create(tmp_path / "w.world", load_module("packs/otters_weir"))
    c = actions.join(w, "Rowan", list(traits))
    return w, c


def put(w, c, who):
    w.state.characters[c].place = w.state.things[who].at


def threat(secret, about, **more):
    return {"trying": True, "threat": True, "tell": "Jessamy", "claim": secret, "about": about, "harms": True,
            "act": "none", "price": "silence", "fits": "supports", "proof": [], "matter": "", "said": "keep quiet", **more}


def outcome(tmp_path, who, **more):
    w, c = start(tmp_path)
    put(w, c, who)
    notices, show = sway.sway(w, c, who, threat("Something shameful is so.", who, **more))
    return w, c, notices, show


def test_a_threat_of_exposure_is_not_weighed_as_violence(tmp_path):
    w, c, notices, _ = outcome(tmp_path, "perpetua")
    assert "holding" not in notices[0] and "whether it is so" in notices[0]
    assert w.state.holds["perpetua"]["to"] == "Jessamy Reed"


def test_the_timid_give_way_to_what_is_so_and_it_goes_in_the_journal(tmp_path):
    w, c, notices, show = outcome(tmp_path, "perpetua", proof=[])
    assert w.state.holds["perpetua"]["outcome"] in ("gave", "stalled")
    assert any(lead["kind"] == "hold" for lead in actions.leads(w, c))


def test_a_bluff_they_know_is_false_gets_nothing(tmp_path):
    w, c, notices, show = outcome(tmp_path, "lambert", fits="contradicts", price="money")
    assert w.state.holds["lambert"]["outcome"] == "called"
    assert w.state.characters[c].purse == w.module.rules.purse


def test_money_comes_out_of_their_purse_once(tmp_path):
    w, c, *_ = outcome(tmp_path, "perpetua", price="money", tell="everyone")
    before = w.state.characters[c].purse
    again, _ = sway.sway(w, c, "perpetua", threat("Something shameful is so.", "perpetua", price="money", tell="everyone"))
    if w.state.holds["perpetua"]["outcome"] == "gave":
        assert "had your price" in again[0] and w.state.characters[c].purse == before


def test_a_deal_can_be_forced(tmp_path):
    w, c = start(tmp_path)
    put(w, c, "constance")
    w.state.regard[f"constance|{c}"] = 3
    for key in list(w.module.clues)[:2]:
        w.state.characters[c].clues.append(key)
    notices, show = sway.sway(w, c, "constance", threat("Constance has gambled everything away.", "constance",
                                                         deal="savings", proof=[1, 2], price=""))
    assert w.state.holds["constance"]["ask"] == "deal"
    assert ("savings" in w.state.deals) == (w.state.holds["constance"]["outcome"] == "gave")


def test_telling_it_spends_it(tmp_path):
    w, c, *_ = outcome(tmp_path, "perpetua")
    put(w, c, "jessamy")
    notices, _ = sway.sway(w, c, "jessamy", {"trying": True, "claim": "Perpetua did something shameful.",
                                             "about": "perpetua", "harms": True, "act": "none", "fits": "unknown"})
    assert w.state.holds["perpetua"]["spent"] and any("out now" in n for n in notices)


def test_asking_for_nothing_holds_nothing(tmp_path):
    w, c, notices, show = outcome(tmp_path, "perpetua", price="")
    assert not w.state.holds and "what they want" in show


def test_something_asked_for_counts_before_keeping_quiet(tmp_path):
    w, c, notices, _ = outcome(tmp_path, "wren", price="silence", act="give", target="writing desk key")
    assert w.state.holds["wren"]["ask"] == "give"


def test_hand_it_over_or_i_tell_is_something_said(tmp_path):
    w, c = start(tmp_path)
    put(w, c, "constance")
    steps = overrides.apply(w, c, "give me the comb or everyone hears you're broke", [{"action": "take", "target": "comb"}])
    assert [s["action"] for s in steps] == ["talk"]
    kept = overrides.apply(w, c, "take the comb or the key", [{"action": "take", "target": "comb"}])
    assert [s["action"] for s in kept] == ["take"]


def test_wanting_an_answer_does_not_use_up_the_hold(tmp_path):
    w, c, *_ = outcome(tmp_path, "perpetua", price="answer")
    if w.state.holds["perpetua"]["outcome"] == "gave":
        again, _ = sway.sway(w, c, "perpetua", threat("Something shameful is so.", "perpetua", price="money"))
        assert "had your price" not in again[0]


def test_wait_until_a_named_scene(tmp_path):
    w, c = start(tmp_path)
    assert actions.minutes_until(w, "supper") == 19 * 60 - w.state.minute


def test_what_costs_them_nothing_is_no_hold(tmp_path):
    w, c, notices, _ = outcome(tmp_path, "perpetua", theirs=False)
    assert not w.state.holds and "does not care" in notices[0]


def test_a_later_try_does_not_wipe_out_what_was_got(tmp_path):
    w, c = start(tmp_path)
    data = {"person": "wren", "secret": "x", "matter": "", "to": "everyone", "ask": "give", "so": True, "got": "a key"}
    for how in ("gave", "called"):
        w.commit(Event(type="held", character=c, data={**data, "outcome": how}))
    assert w.state.holds["wren"]["outcome"] == "gave"


def test_the_rest_of_a_line_is_read_again_on_arriving(tmp_path):
    w, c = start(tmp_path)
    seen = []

    async def reread():
        seen.append(w.state.characters[c].place)
        return [{"action": "take", "target": "little brass key"}]

    w.state.characters[c].place = "green"
    steps = [{"action": "move", "target": "kitchen"}, {"action": "other", "target": "rake"}]
    asyncio.run(verbs.perform(w, c, steps, MockLLM(), line="go and take it", reread=reread))
    assert seen == ["kitchen"]
