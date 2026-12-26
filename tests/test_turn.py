"""Milestone 2: interpreter -> actions -> narrator, and the play API. MockLLM only."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orchestrator.config import Config
from orchestrator.llm import MockLLM
from orchestrator.router import Router
from play.app import create_app
from rpg import actions
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"


def intent(*steps) -> str:
    return json.dumps({"actions": [{"action": a, "target": t} for a, t in steps]})


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


async def run(world, cid, interpreter, narrator, **kw):
    kw.setdefault("speaker", MockLLM(default="SILENT"))
    return [e async for e in play_turn(world, cid, interpreter=interpreter, narrator=narrator, **kw)]


async def test_multi_step_text_is_performed_and_narrated_without_secrets(world):
    cid = actions.join(world, "Ada")
    interp = MockLLM().script(intent(("move", "market"), ("move", "kettle")))
    narr = MockLLM().script("You push into the Kettle.")
    events = await run(world, cid, interp, narr, text="head to the inn")
    assert world.state.characters[cid].place == "kettle"
    assert "".join(e.get("t", "") for e in events) == "You push into the Kettle."
    seen = json.dumps(narr.calls[0]) + interp.calls[0]["prompt"]
    assert "Isa Tanner" in narr.calls[0]["messages"][0]["content"]
    assert "poachers" not in seen and "brother" not in seen


async def test_impossible_action_stops_and_changes_nothing_more(world):
    cid = actions.join(world, "Ada")
    narr = MockLLM()
    events = await run(world, cid, MockLLM().script(intent(("move", "tower"), ("move", "market"))), narr,
                       text="go to the tower then the market")
    assert world.state.characters[cid].place == "bridge"
    assert "notice" in events[0] and narr.calls == []  # nothing happened, nothing narrated


async def test_talk_to_absent_person_and_odd_actions_change_nothing(world):
    cid = actions.join(world, "Ada")
    before = world.state.model_dump()
    events = await run(world, cid, MockLLM().script(intent(("talk", "Piers"))), MockLLM(), text="hi")
    assert "Piers isn't here" in events[0]["notice"] and world.state.improvised("person") == []
    await run(world, cid, MockLLM().script(intent(("other", "burn the bridge"))), MockLLM(), text="burn it")
    after = world.state.model_dump()
    for state in (before, after):  # the clerk at the bridge saw it, and will remember: nothing else is changed
        state["statements"] = [x for x in state["statements"] if x["kind"] != "memory"]
        state.pop("told")  # what was narrated is kept, so it can be acted on
        state.pop("words")  # and it is something the clerk may repeat
    assert after == before


async def test_direct_click_skips_interpreter_and_narrator_failure_falls_back(world):
    cid = actions.join(world, "Ada")

    class Broken(MockLLM):
        async def stream(self, *a, **k):
            raise ConnectionError("down")
            yield  # pragma: no cover

    interp = MockLLM()
    events = await run(world, cid, interp, Broken(), direct={"action": "move", "target": "market"})
    assert interp.calls == [] and world.state.characters[cid].place == "market"
    assert any("Market square" in e.get("t", "") for e in events)


async def test_bad_interpreter_output_is_safe(world):
    cid = actions.join(world, "Ada")
    events = await run(world, cid, MockLLM().script("not json"), MockLLM(), text="x")
    assert "notice" in events[0] and len(world.history()) == 1


def test_places_answer_to_common_names(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "square")
    actions.move(world, cid, "the inn")
    assert world.state.characters[cid].place == "kettle"


async def test_close_up_is_focused_remembered_and_fed_back(world):
    cid = actions.join(world, "Ada")
    narr = MockLLM().script("A notch is cut near the pivot.", "The paint is flaking.")
    look = MockLLM().script(intent(("examine", "pole")), intent(("examine", "pole")), intent(("look", "pole")))
    written = world.state.things["barrier"].description
    events = await run(world, cid, look, narr, text="look at pole")
    assert {"t": written} in events and not narr.calls  # the first look is the author's own words
    await run(world, cid, look, narr, text="look at pole")
    await run(world, cid, look, narr, text="what colour is it?")
    assert world.state.details("barrier") == [written, "A notch is cut near the pivot.", "The paint is flaking."]
    second = narr.calls[1]["messages"][0]["content"]
    assert "A notch is cut near the pivot." in second and "what colour is it?" in second
    assert "toll notice" not in second  # only the thing asked about, not the whole scene


async def test_the_place_itself_can_be_examined(world):
    cid = actions.join(world, "Ada")
    await run(world, cid, MockLLM().script(intent(("examine", "toll house"))), MockLLM(), text="the toll house?")
    assert [r["what"] for r in world.state.rolls] == ["search carefully"]  # looking at a place is searching it


def found(name="forked branch", plausible=True) -> str:
    return json.dumps({"plausible": plausible, "name": name, "description": "A dry, forked stick."})


async def test_everyday_things_become_real_and_persist(world, tmp_path):
    cid = actions.join(world, "Ada")
    model = MockLLM().script(intent(("take", "branch")), found())
    await run(world, cid, model, MockLLM(), text="pick up a branch")
    assert [t.name for t in actions.observe(world, cid).carried] == ["forked branch"]
    actions.move(world, cid, "market")
    actions.drop(world, cid, "branch")
    assert "forked branch" in [t.name for t in actions.observe(world, cid).items]
    assert world.history()[1].type == "found"  # part of the save, so it replays


async def test_implausible_or_valuable_things_are_not_conjured(world):
    cid = actions.join(world, "Ada")
    no = MockLLM().script(intent(("take", "crown")), found(plausible=False))
    events = await run(world, cid, no, MockLLM(), text="take a crown")
    assert "notice" in events[0] and world.state.improvised("item") == []
    # even if the model says yes, code refuses valuables
    greedy = MockLLM().script(intent(("take", "gold coin")), found("gold coin"))
    await run(world, cid, greedy, MockLLM(), text="take a gold coin")
    assert world.state.improvised("item") == []


async def test_a_stone_does_not_mean_the_stone_well(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    model = MockLLM().script(intent(("take", "stone")), found("grey stone"))
    await run(world, cid, model, MockLLM(), text="pick up a stone")
    assert [t.name for t in actions.observe(world, cid).carried] == ["grey stone"]


async def test_another_word_for_a_listed_thing_does_not_invent_a_new_one(world):
    cid = actions.join(world, "Ada")
    same = json.dumps({"listed": "toll notice", "plausible": False, "name": "", "description": ""})
    await run(world, cid, MockLLM().script(intent(("take", "board")), same), MockLLM(), text="take board")
    assert [t.id for t in actions.observe(world, cid).carried] == ["notice"]
    assert world.state.improvised("item") == []


async def test_moving_to_where_you_already_are_is_ignored(world):
    cid = actions.join(world, "Ada")
    model = MockLLM().script(json.dumps({"actions": [{"action": "move", "target": "the bridge"},
                                                     {"action": "wait", "target": "", "minutes": 30}]}))
    events = await run(world, cid, model, MockLLM(), text="wait at the bridge for half an hour")
    assert not any("notice" in e for e in events) and world.state.minute == 480 + 30


async def test_first_visit_is_described_in_full_and_return_visits_are_short(world):
    cid = actions.join(world, "Ada")
    going = lambda place: MockLLM().script(intent(("move", place)))
    first = await run(world, cid, going("market"), MockLLM(default="A long description of the square."), text="go")
    assert "".join(e.get("t", "") for e in first) == "A long description of the square."
    actions.move(world, cid, "bridge")
    narrator = MockLLM(default="SHOULD NOT BE CALLED")
    again = await run(world, cid, going("market"), narrator, text="go back")
    text = "".join(e.get("t", "") for e in again)
    assert narrator.calls == [] and text.startswith("You head back to Market square (3 minutes).") and "Piers is here." in text
    looked = await run(world, cid, MockLLM().script(intent(("look", ""))), MockLLM(default="Full again."), text="look around")
    assert "Full again." in "".join(e.get("t", "") for e in looked)  # asking to look still gives everything
    mixed = await run(world, cid, MockLLM().script(intent(("move", "bridge"), ("take", "notice"))), MockLLM(default="Short."), text="go and grab the notice")
    assert "Short." in "".join(e.get("t", "") for e in mixed)  # a revisit with other business goes to the narrator


ATTEMPT = json.dumps({"actions": [{"action": "attempt", "target": "force the barrier pole up",
                                    "ability": "Strength", "skill": "", "difficulty": "hard"}]})


async def test_risky_actions_roll_visibly_and_the_outcome_is_stored(world):
    cid = actions.join(world, "Ada", build={"stats": {"Strength": 3}})
    narrator = MockLLM(default="You heave at the pole.")
    events = await run(world, cid, MockLLM().script(ATTEMPT), narrator, text="force the barrier pole up")
    line = next(e["notice"] for e in events if "notice" in e)
    r = world.state.rolls[0]
    assert line.startswith("Roll:") and f"= {r['total']} vs 10 (hard): {r['tier']}" in line
    assert r["ability_value"] == 3 and r["dice"][0] in range(1, 7)  # base 2 + Strong back
    assert f"Result: {r['tier']}" in narrator.calls[0]["messages"][0]["content"]
    assert world.state.minute == 480 + 5  # trying takes a few minutes


async def test_the_same_history_rolls_the_same_dice(tmp_path):
    totals = []
    for n in range(2):
        w = World.create(tmp_path / f"{n}.world", load_module(PACK))
        cid = actions.join(w, "Ada")
        await run(w, cid, MockLLM().script(ATTEMPT), MockLLM(), text="force the barrier pole up")
        totals.append(w.state.rolls[0]["dice"])
        w.close()
    assert totals[0] == totals[1]
    w = World.load(tmp_path / "0.world")  # and replaying the stored event does not roll again
    assert w.state.rolls[0]["dice"] == totals[0]
    w.close()


def test_the_sheet_comes_from_the_choices_and_they_are_validated(world):
    cid = actions.join(world, "Ada", build={"stats": {"Strength": 3, "Charisma": 3, "Wisdom": 1},
                                            "skills": ["Fighting", "Persuasion"], "talent": "sharp_eyes"})
    s = actions.sheet(world, cid)
    assert s["abilities"]["Strength"] == 3 and s["abilities"]["Dexterity"] == 2 and s["abilities"]["Wisdom"] == 1
    assert s["skills"]["Fighting"] == 1 and s["skills"]["Lore"] == 0 and [t["id"] for t in s["talents"]] == ["sharp_eyes"]
    for bad in ({"stats": {"Strength": 3, "Charisma": 3, "Wisdom": 3}}, {"stats": {"Luck": 3}},
                {"skills": ["Fighting", "Lore", "Healing"]}, {"talent": "flight"}, {"wear": {"tail": "bow"}}):
        with pytest.raises(actions.ActionError):
            actions.join(world, "Bo", build=bad)


def test_tiers_follow_the_margin():
    from rpg import rules
    assert [rules.tier(t, 10) for t in (5, 6, 7, 9, 10, 13, 14)] == [
        "bad failure", "bad failure", "failure with a cost", "failure with a cost", "success", "success", "full success"]


async def test_unknown_ability_or_missing_rules_changes_nothing_wild(world):
    cid = actions.join(world, "Ada")
    bad = json.dumps({"actions": [{"action": "attempt", "target": "x", "ability": "Luck", "difficulty": "hard"}]})
    events = await run(world, cid, MockLLM().script(bad), MockLLM(), text="try")
    assert any("no ability" in e.get("notice", "") for e in events) and world.state.rolls == []


def test_harm_never_jumps_past_the_warning_level_and_death_needs_a_second_blow():
    from rpg import rules
    last = 4  # Fine .. Dying
    assert rules.settle(0, 2, last) == (2, False)
    assert rules.settle(2, 2, last) == (3, False)  # would reach dying, stops at badly wounded
    assert rules.settle(3, 1, last) == (4, False)  # warned, now dying
    assert rules.settle(4, 1, last) == (4, True)  # only further harm while dying kills
    assert rules.settle(1, 0, last) == (1, False)
    assert [rules.harm_steps(d, t) for d, t in [("none", "bad failure"), ("low", "failure with a cost"),
                                                 ("low", "bad failure"), ("high", "failure with a cost"),
                                                 ("high", "bad failure")]] == [0, 0, 1, 1, 2]


def force_roll(world, monkeypatch, tier_total):
    """Make the dice give a chosen total, whatever the seed."""
    from rpg import rules
    real = rules.roll
    def fixed(module, traits, ability, skill, difficulty, seed, modifier=0):
        out = real(module, traits, ability, skill, difficulty, seed, modifier)
        out["total"] = tier_total
        out["tier"] = rules.tier(tier_total, out["target"])
        return out
    monkeypatch.setattr(rules, "roll", fixed)


async def test_a_dangerous_failure_hurts_with_a_warning_then_penalises_rolls(world, monkeypatch):
    cid = actions.join(world, "Ada")
    force_roll(world, monkeypatch, 3)  # a bad failure against anything
    risky = json.dumps({"actions": [{"action": "attempt", "target": "leap the gap", "ability": "Dexterity",
                                      "difficulty": "hard", "danger": "high"}]})
    seen = []
    for _ in range(3):
        events = await run(world, cid, MockLLM().script(risky), MockLLM(), text="leap")
        seen += [e["notice"] for e in events if "notice" in e]
    c = actions.condition(world, cid)
    assert c["name"] == "Dying" and not c["dead"]  # 2 steps (Wounded), then clamped at Badly, then Dying
    assert sum("WARNING: you are badly hurt" in n for n in seen) == 1 and sum("WARNING: you are dying" in n for n in seen) == 1
    again = await run(world, cid, MockLLM().script(risky), MockLLM(), text="leap again")  # ignored every warning
    assert actions.condition(world, cid)["dead"] and any("dies" in e.get("notice", "") for e in again)
    blocked = await run(world, cid, MockLLM().script(ATTEMPT), MockLLM(), text="anything")
    assert "is dead" in blocked[0]["notice"]


async def test_wounds_penalise_rolls_and_low_danger_failures_barely_hurt(world, monkeypatch):
    cid = actions.join(world, "Ada")
    world.commit(actions.Event(type="harmed", character=cid, data={"from": 0, "to": 2, "dead": False}))
    r = actions.attempt(world, cid, "lift", "Strength", "", "easy")
    assert r["modifier"] == -1 and r["total"] == r["dice"][0] + r["dice"][1] + 2 - 1
    force_roll(world, monkeypatch, 5)
    low = actions.attempt(world, cid, "scramble", "Dexterity", "", "hard", "low")
    assert low["tier"] == "bad failure" and low["harm"] == 1
    none = actions.attempt(world, cid, "scramble", "Dexterity", "", "hard", "none")
    assert none["harm"] == 0


async def test_rest_and_tending_heal_but_dying_cannot_sleep_it_off(world, monkeypatch):
    cid = actions.join(world, "Ada")
    world.commit(actions.Event(type="harmed", character=cid, data={"from": 0, "to": 3, "dead": False}))
    actions.wait(world, cid, 480)
    assert actions.rest(world, cid, 480) and actions.condition(world, cid)["wound"] == 2
    force_roll(world, monkeypatch, 14)
    result, healed = actions.treat(world, cid)
    assert healed and actions.condition(world, cid)["wound"] == 0  # full success mends two levels
    with pytest.raises(actions.ActionError):
        actions.treat(world, cid)  # nothing left to tend
    world.commit(actions.Event(type="harmed", character=cid, data={"from": 0, "to": 4, "dead": False}))
    assert not actions.rest(world, cid, 5000)  # dying: resting alone is not enough
    with pytest.raises(actions.ActionError, match="recently"):
        actions.treat(world, cid)  # tended a moment ago


def test_play_api(tmp_path):
    cfg = Config.from_dict({"models": {"m": {"provider": "ollama", "model": "fake"}},
                            "roles": {"interpreter": ["m"], "narrator": ["m"], "npc": ["m"]}})
    llm = MockLLM().script(intent(("move", "market")), "You arrive.")
    client = TestClient(create_app(Router(cfg, {"m": llm}), tmp_path, PACK))
    assert client.post("/api/worlds", json={"name": "../x"}).status_code == 400
    assert client.post("/api/worlds", json={"name": "w1"}).status_code == 200
    assert client.post("/api/worlds", json={"name": "w1"}).status_code == 409
    cid = client.post("/api/worlds/w1/characters", json={"name": "Ada"}).json()["id"]
    r = client.post("/api/worlds/w1/turn", json={"character": cid, "text": "to market"})
    events = [json.loads(line) for line in r.text.splitlines()]
    assert events[-1]["scene"]["place"] == "Market square"
    assert client.get(f"/api/worlds/w1/scene?character={cid}").json()["place"] == "Market square"
    assert client.get("/api/worlds").json()[0]["characters"][0]["name"] == "Ada"
    assert client.get("/api/worlds/w1/scene?character=nobody").status_code == 404
    assert client.get("/").status_code == 200


async def test_asking_for_a_one_of_the_crowd_never_lands_on_a_named_person(tmp_path, monkeypatch):
    from rpg import resolve as t
    w = World.create(tmp_path / "c.world", load_module(Path(__file__).parents[1] / "packs" / "hollin_ford"))
    cid = actions.join(w, "Ada")
    actions.move(w, cid, "camp")
    asked = []

    async def meet(world, cid_, target, judge, anyone=False):
        asked.append((target, anyone))
        return "new"

    monkeypatch.setattr(t, "meet", meet)
    for words in ("a soldier", "the other sergeant", "another soldier"):
        assert await t.find_person(w, cid, words, None) == "new"
    assert asked == [("soldier", True), ("sergeant", True), ("soldier", True)]
    assert await t.find_person(w, cid, "the sergeant", None) == "rooke"
    w.close()


async def test_examining_as_one_of_several_actions(tmp_path):
    import json
    from rpg.verbs import perform
    w = World.create(tmp_path / "e.world", load_module(Path(__file__).parents[1] / "packs" / "hollin_ford"))
    cid = actions.join(w, "Ada")
    done = await perform(w, cid, [{"action": "examine", "target": "toll notice"}, {"action": "look"}],
                         MockLLM(default=json.dumps({})))
    assert any("toll" in f.lower() for f in done.facts) and not any("here" in n for n in done.notices)
