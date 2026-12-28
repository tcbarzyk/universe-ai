"""Doing things to things: several routes to one goal, refusals that say why, and a referee asked only once."""

import json
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, craft
from rpg.module import load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "tally_office"


@pytest.fixture
def world(tmp_path):
    module = load_module(PACK)
    module.rules.resolver = False  # these check the ordinary reader and the rules; tests/test_resolver.py has the rest
    return World.create(tmp_path / "w.world", module)


def ruling(have=True, works=True, weak=False, why="It is stiff enough.", outcome="nothing"):
    return MockLLM(default=json.dumps({"have": have, "works": works, "weak": weak, "why": why, "outcome": outcome}))


async def use(world, cid, target, how, tool="", judge=None):
    return await craft.use(world, cid, target, how, tool, judge or MockLLM(default="{}"))


def has(world, cid, item):
    return world.state.things[item].at == f"character:{cid}"


async def test_the_window_can_be_prised_and_the_ledger_hooked_down(world):
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.ActionError, match="shut"):
        actions.move(world, cid, "office")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    await use(world, cid, "rope", "ties", "hook")
    actions.move(world, cid, "office")
    with pytest.raises(actions.ActionError, match="out of your reach"):
        actions.take(world, cid, "ledger")
    await use(world, cid, "ledger", "reaches", "pot hook on a length of rope")
    assert has(world, cid, "ledger")


async def test_the_key_can_be_had_for_cider_and_the_crate_climbed(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    actions.trade(world, cid, "office key")
    await use(world, cid, "door", "opens")
    actions.move(world, cid, "office")
    await use(world, cid, "ledger", "raises", "crate")
    assert has(world, cid, "ledger")


async def test_fire_warns_of_what_it_takes_and_the_shelf_drops_what_it_holds(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    with pytest.raises(actions.ActionError, match="old coat will burn"):
        await use(world, cid, "door", "flame", "tinder")
    await use(world, cid, "door", "flame", "tinder")
    assert world.state.things["coat"].at == "gone"
    actions.move(world, cid, "office")
    await use(world, cid, "shelf", "flame", "tinder")
    actions.take(world, cid, "ledger")
    assert has(world, cid, "ledger")


async def test_an_idea_nobody_wrote_is_ruled_once_and_replays_the_same(world, tmp_path):
    cid = actions.join(world, "Ada")
    judge = ruling(why="A stout belt buckle will lever a rusty nail.")
    said = await use(world, cid, "window", "pries", "my belt buckle", judge)
    assert "window" in world.state.opened + world.state.broken and said[0] == "The window bar gives way and breaks."
    again = World.load(tmp_path / "w.world")
    assert again.state.rulings["own_my_belt_buckle"]["pries:window"]["works"] and len(judge.calls) == 1


async def test_a_silly_idea_is_refused_with_a_reason_and_not_asked_twice(world):
    cid = actions.join(world, "Ada")
    judge = ruling(works=False, why="A feather prises nothing.")
    for _ in range(2):
        with pytest.raises(actions.ActionError, match="feather prises nothing"):
            await use(world, cid, "window", "pries", "a feather", judge)
    assert len(judge.calls) == 1 and not world.state.broken


async def test_a_ruling_is_for_one_thing_and_a_lock_can_be_picked(world):
    cid = actions.join(world, "Ada")
    judge = ruling(why="Thin enough to work a ward.")
    await use(world, cid, "door", "opens", "a hairpin", judge)
    assert "door" in world.state.opened and len(judge.calls) == 1
    assert list(world.state.rulings["own_a_hairpin"]) == ["opens:door"]


async def test_handing_over_what_is_wanted_makes_the_swap(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [
        {"action": "give", "target": "jug of cider", "to": "Old Wenna"}, {"action": "trade", "target": "office key"}]}))
    [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=MockLLM(),
                                text="give Wenna the cider for the key")]
    assert has(world, cid, "key")


async def test_a_writer_thinking_aloud_is_not_shown(world):
    from rpg import writer
    cid = actions.join(world, "Ada")
    leak = MockLLM(default="The player's action was to take it. WHAT HAPPENED says so.")
    got = [e async for e in writer.scene(world, cid, "take it", ["You take the jug."], [], "", leak, None)]
    assert "".join(e.get("t", "") for e in got) == "You take the jug."


async def test_those_present_are_given_to_the_writer_when_nobody_is_spoken_to(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    judge = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [{"action": "take", "target": "jug"}]}))
    seen = MockLLM()
    [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(), speaker=seen, text="take the jug")]
    assert "### Old Wenna" in str(seen.calls[0])
    assert 'on this sheet mean Old Wenna, never the player' in str(seen.calls[0])


def test_what_is_written_to_somebody_says_who_you_is():
    from rpg import talk, writer
    assert writer.told_to("Old Wenna", talk.NOT_AGREED).startswith('Old Wenna ("you" here is Old Wenna, not the player): You have')
    assert writer.told_to("Old Wenna", "gives in") == "Old Wenna gives in"
    assert writer.told_to("Old Wenna", 'is asked again about "I saw you."') == 'Old Wenna is asked again about "I saw you."'


def seen(world, cid, item):
    s = actions.observe(world, cid)
    return next(t.description for t in s.items + s.carried if t.id == item)


async def test_descriptions_follow_what_has_happened(world):
    cid = actions.join(world, "Ada")
    assert "woodpile" in seen(world, cid, "rope")
    actions.take(world, cid, "rope")
    assert "woodpile" not in seen(world, cid, "rope")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    assert "bar is gone" in seen(world, cid, "window") and "stout" not in seen(world, cid, "window")


async def test_climbing_the_crate_and_throwing_at_the_shelf_do_what_was_meant(world):
    from rpg.overrides import _by_way_of
    cid = actions.join(world, "Ada")
    step = [{"action": "attempt", "target": "window"}]
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    assert _by_way_of(world, cid, "climb through window", step)[0]["action"] == "move"
    actions.move(world, cid, "office")
    for _ in range(8):
        said = await use(world, cid, "ledger", "strikes", "fire iron")
        if "ledger" in world.state.lowered:
            break
    assert "ledger" not in world.state.broken and "out of reach" not in seen(world, cid, "ledger")


async def test_climbing_on_the_crate_gets_the_ledger(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    for _ in range(2):
        try:
            await use(world, cid, "door", "flame", "tinder")
        except actions.ActionError:
            pass
    actions.move(world, cid, "office")
    await use(world, cid, "crate", "raises")
    assert has(world, cid, "ledger")


async def test_the_door_and_window_are_there_from_inside_too(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "fire iron")
    await use(world, cid, "window", "pries", "iron")
    actions.move(world, cid, "office")
    assert {"door", "window"} <= {t.id for t in actions.observe(world, cid).items}


async def test_the_key_is_round_her_neck_only_until_she_hands_it_over(world):
    cid = actions.join(world, "Ada")
    worn = lambda: actions.observe(world, cid).people[0].description  # noqa: E731
    assert "round her neck" in worn()
    actions.take(world, cid, "jug")
    actions.trade(world, cid, "office key")
    assert "key" not in worn()


async def test_something_nobody_labelled_can_still_be_changed_and_stays_so(world, tmp_path):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    judge = ruling(why="Old ash and kindling catch.", outcome="lights")
    await use(world, cid, "brazier", "flame", "tinder", judge)
    assert "brazier" in world.state.alight and "alight" in seen(world, cid, "brazier")
    with pytest.raises(actions.ActionError, match="alight already"):
        await use(world, cid, "brazier", "flame", "tinder", judge)


async def test_destroying_warns_first_and_never_takes_what_is_needed(world):
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    burns = ruling(why="Old wool burns.", outcome="burns")
    with pytest.raises(actions.ActionError, match="y/n"):
        await use(world, cid, "coat", "flame", "tinder", burns)
    await use(world, cid, "coat", "flame", "tinder", burns)
    assert "coat" in world.state.burnt and len(burns.calls) == 1
    with pytest.raises(actions.ActionError, match="may yet need"):
        await use(world, cid, "jug", "strikes", "", ruling(why="It is stone.", outcome="breaks"))
    assert "jug" not in world.state.broken


async def test_an_outcome_that_does_not_fit_changes_nothing(world):
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.ActionError, match="Stone does not care"):
        await use(world, cid, "brazier", "strikes", "", ruling(why="Stone does not care.", outcome="lights"))
    assert not world.state.alight and not world.state.broken


async def test_yes_means_the_thing_just_warned_about(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "tinder box")
    with pytest.raises(actions.ActionError, match="y/n"):
        await use(world, cid, "coat", "flame", "", ruling(why="Old wool burns.", outcome="burns"))
    [e async for e in play_turn(world, cid, interpreter=MockLLM(default="{}"), narrator=MockLLM(),
                                speaker=MockLLM(), text="yes burn it")]
    assert "coat" in world.state.burnt and cid not in world.state.confirm


def maker(**over):
    made = {"listed": "", "plausible": True, "name": "stone step", "description": "A worn stone step.", "fixed": True}
    return MockLLM(default=json.dumps({**made, **over}))


async def test_what_was_spoken_of_can_be_acted_on(world):
    from rpg.turn import play_turn
    cid = actions.join(world, "Ada")
    step = MockLLM(default=json.dumps({})).script(json.dumps({"actions": [
        {"action": "use", "target": "stone step", "how": "strikes", "uses": ""}]}))
    both = step.script(json.dumps({"listed": "", "plausible": True, "name": "stone step",
                                   "description": "A worn stone step.", "fixed": True}),
                       json.dumps({"have": True, "works": False, "weak": False, "why": "It is solid stone.",
                                   "outcome": "nothing"}))
    events = [e async for e in play_turn(world, cid, interpreter=both, narrator=MockLLM(), speaker=MockLLM(),
                                         text="kick the step")]
    assert any("solid stone" in str(e) for e in events)
    made = next(t for t in actions.observe(world, cid).items if t.name == "stone step")
    assert not actions.portable(world, made.id)  # it was in the yard's description, so it may be a fixture


async def test_nothing_already_somewhere_is_made_twice(world):
    from rpg.resolve import find
    cid = actions.join(world, "Ada")
    assert await find(world, cid, "tally ledger", maker(name="tally ledger")) is None
    made = await find(world, cid, "step", maker(plausible=False, name="", description="", listed="step"))
    assert made and "stone step" in world.state.things[made].description  # in the words the player was given
    assert not actions.mentioned(world, cid, "her key") and not actions.mentioned(world, cid, "Wenna")
    assert actions.mentioned(world, cid, "the stone step") and not actions.mentioned(world, cid, "gold chest")


def reading(*steps):
    return MockLLM(default=json.dumps({})).script(json.dumps({"actions": list(steps)}))


async def say(world, cid, text, judge, speaker=None):
    from rpg.turn import play_turn
    return [e async for e in play_turn(world, cid, interpreter=judge, narrator=MockLLM(),
                                       speaker=speaker or MockLLM(), text=text)]


def told(events):
    return " ".join(e.get("notice", "") + e.get("t", "") for e in events)


@pytest.mark.parametrize("steps", [
    [{"action": "take", "target": "jug of cider"}, {"action": "give", "target": "jug of cider", "to": "Old Wenna"},
     {"action": "trade", "target": "office key"}],
    [{"action": "give", "target": "jug of cider", "to": "Old Wenna"}],
    [{"action": "trade", "target": "office key"}, {"action": "give", "target": "jug of cider", "to": "Old Wenna"}],
])
async def test_the_cider_buys_the_key_however_the_line_is_read(world, steps):
    cid = actions.join(world, "Ada")
    if steps[0]["action"] == "trade":
        actions.take(world, cid, "jug")
    events = await say(world, cid, "Take the jug, then. Wenna, here's your cider. Now the key, please", reading(*steps))
    assert has(world, cid, "key") and world.state.things["jug"].at == "clerk"
    assert "holding" not in told(events) and "thinks" not in told(events)


async def test_a_thing_lying_there_is_not_called_absent(world):
    cid = actions.join(world, "Ada")
    events = await say(world, cid, "drop the cider", reading({"action": "drop", "target": "jug of cider"}))
    assert "aren't holding the jug of cider" in told(events)


@pytest.mark.parametrize("action", ["take", "drop"])
async def test_a_person_asked_for_as_a_thing_is_still_here(world, action):
    cid = actions.join(world, "Ada")
    writer = MockLLM(default="She stays put.")
    events = await say(world, cid, "lift wenna off her pail", reading({"action": action, "target": "Old Wenna"}), writer)
    assert "There's no" not in told(events) and "does not go anywhere" in writer.calls[0]["messages"][0]["content"]


async def test_nobody_is_struck_who_was_not_meant_to_be(world):
    cid = actions.join(world, "Ada")
    judge = MockLLM(default=json.dumps({})).script(
        json.dumps({"actions": [{"action": "attempt", "target": "lift Old Wenna out of her seat"},
                                {"action": "talk", "target": "Old Wenna"}]}),
        json.dumps({"possible": True, "why_not": "", "risky": True,
                    "effects": [{"kind": "hurt", "person": "Old Wenna"}]}))
    await say(world, cid, "Wenna, I'm going to look under your seat. Stand up for a moment.", judge)
    assert not world.state.hurt


async def test_walking_up_to_somebody_beside_you_is_not_grabbing_them(world):
    cid = actions.join(world, "Ada")
    events = await say(world, cid, "go to old wenna", reading({"action": "move", "target": "Old Wenna"}))
    assert "Old Wenna is right here." in told(events) and "handle" not in told(events)


@pytest.mark.parametrize("line", ["wenna, would you like some cider?", "you can have the cider when i get the key",
                                  "if you open the door the cider is yours"])
async def test_asking_or_offering_on_a_condition_hands_nothing_over(world, line):
    from rpg.overrides import apply as filtered
    cid = actions.join(world, "Ada")
    actions.take(world, cid, "jug")
    assert [s["action"] for s in filtered(world, cid, line, [{"action": "trade", "target": "office key"}])] == ["talk"]


@pytest.mark.parametrize("line,target,becomes", [
    ("knock harder", "plank door", "attempt"), ("bang on the door", "plank door", "attempt"),
    ("kick door", "plank door", "hit"), ("smash the door in", "plank door", "hit"),
    ("punch wenna", "Old Wenna", "hit"), ("her again", "her", "hit"),
    ("say to wenna: move or i'll move you", "Old Wenna", "talk")])
def test_only_typed_blows_are_blows(world, line, target, becomes):
    from rpg.overrides import apply as filtered
    cid = actions.join(world, "Ada")
    assert filtered(world, cid, line, [{"action": "hit", "target": target}])[0]["action"] == becomes



def test_more_than_one_thing_comes_open_in_good_english():
    from rpg import craft
    assert [craft._verb(n, "comes") for n in ("boards behind the stove", "flour bin", "tin of plums", "pane of glass", "shutters")] == \
        ["come", "comes", "comes", "comes", "come"]
