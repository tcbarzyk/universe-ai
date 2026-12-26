"""Milestone 1: module loading, world state, actions, saving, terminal play."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from rpg import actions, cli
from rpg.module import ModuleDef, load_module
from rpg.save import World

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"

# A deliberately non-medieval module: the engine must not care about setting.
TINY = {
    "id": "station", "name": "Station", "intro": "A space station.", "start": "dock",
    "places": {"dock": {"name": "Dock", "description": "d"}, "lab": {"name": "Lab", "description": "l"}},
    "paths": [{"between": ["dock", "lab"], "minutes": 5}],
    "items": {"key": {"name": "key card", "place": "dock", "description": "k"}},
}


@pytest.fixture
def world():
    w = World.create(":memory:", load_module(PACK))
    yield w
    w.close()


def test_hollin_ford_loads_and_is_consistent():
    m = load_module(PACK)
    assert len(m.places) == 12 and len(m.people) == 11


@pytest.mark.parametrize("change", [
    {"start": "nowhere"},
    {"paths": []},  # lab becomes unreachable
    {"items": {"k": {"name": "k", "place": "moon", "description": "x"}}},
    {"typo_field": 1},
])
def test_bad_modules_are_rejected(change):
    with pytest.raises(ValidationError):
        ModuleDef.model_validate({**TINY, **change})


def test_move_advances_clock_and_only_along_paths(world):
    cid = actions.join(world, "Ada")
    start = world.state.minute
    actions.move(world, cid, "market")
    assert world.state.characters[cid].place == "market" and world.state.minute == start + 3
    with pytest.raises(actions.ActionError):
        actions.move(world, cid, "tower")  # unknown and not adjacent: no teleporting
    assert world.state.characters[cid].place == "market"


def test_scene_shows_only_what_is_here_and_no_secrets(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    actions.move(world, cid, "the kettle")
    scene = actions.observe(world, cid)
    assert [p.name for p in scene.people] == ["Isa Tanner"]
    assert "brother" not in repr(scene).lower()  # private info never reaches the player
    with pytest.raises(actions.ActionError):
        actions.examine(world, cid, "Piers")  # he is in the market, not here


def test_take_drop_and_fixed_items(world):
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.ActionError, match="carry"):
        actions.take(world, cid, "river")
    actions.move(world, cid, "market")
    actions.move(world, cid, "smithy")
    actions.take(world, cid, "horseshoe")
    actions.move(world, cid, "market")
    actions.drop(world, cid, "horseshoe")
    assert world.state.things["horseshoe"].at == "market"


def test_ambiguous_names_ask_instead_of_guessing():
    things = [actions.Thing("a", "red key", ""), actions.Thing("b", "red book", "")]
    with pytest.raises(actions.ActionError, match="What\\?"):
        actions.match("red", things, "thing")
    assert actions.match("red bo", things, "thing").id == "b"


def test_second_character_shares_the_world(world):
    a = actions.join(world, "Ada")
    actions.move(world, a, "market")
    actions.move(world, a, "smithy")
    actions.take(world, a, "horseshoe")
    actions.wait(world, a, 600)
    b = actions.join(world, "Bo")
    assert world.state.characters[b].place == "bridge"  # own position
    assert actions.observe(world, b).time == actions.observe(world, a).time  # one clock
    actions.move(world, b, "market")
    actions.move(world, b, "smithy")
    assert "horseshoe" not in [t.id for t in actions.observe(world, b).items]  # Ada already took it
    with pytest.raises(actions.ActionError):
        actions.join(world, "ada")


def test_save_and_load_replays_exactly(tmp_path):
    path = tmp_path / "w.world"
    w = World.create(path, ModuleDef.model_validate(TINY))
    cid = actions.join(w, "Ada")
    actions.take(w, cid, "key")
    actions.move(w, cid, "lab")
    actions.wait(w, cid, 30)
    before, events = w.state.model_dump(), len(w.history())
    w.close()
    loaded = World.load(path)
    assert loaded.state.model_dump() == before and len(loaded.history()) == events == 4
    with pytest.raises(FileExistsError):
        World.create(path, loaded.module)  # never overwrite a world


def test_terminal_session_and_resume(tmp_path):
    def play(*lines):
        feed, out = iter(lines), []

        def read(_prompt):
            try:
                return next(feed)
            except StopIteration:
                raise EOFError from None

        cli.run("t", saves=tmp_path, read=read, write=out.append)
        return "\n".join(out)

    first = play("Ada", "go market", "x piers", "dance", "wait 30", "quit")
    assert "Market square" in first and "pedlar" in first and "milestone 2" in first
    second = play("Ada", "look")
    assert "Characters in this world: Ada" in second and "Market square" in second and "08:33" in second


def test_links_must_point_at_real_things():
    import tomllib
    from rpg.module import ModuleDef
    d = tomllib.loads((PACK / "module.toml").read_text())
    d["links"] = [{"a": "isa", "b": "nobody", "text": "Isa knows nobody."}]
    with pytest.raises(ValueError, match="unknown thing"):
        ModuleDef.model_validate(d)


def test_names_match_despite_punctuation_case_and_plurals(world):
    cid = actions.join(world, "Ada")
    actions.move(world, cid, "market")
    exits = actions.observe(world, cid).exits
    for q in ["reeves hall", "Reeve's hall", "Reeve\u2019s Hall", "the reeve's hall", "REEVES HALL", "reeves"]:
        assert actions.match(q, exits, "way").id == "hall", q
    for q in ["st auds priory", "St. Aud's", "saint"[:0] + "st aud"]:
        assert actions.match(q, exits, "way").id == "priory", q
    assert actions.match("toll house", exits, "way").id == "bridge"
    with pytest.raises(actions.ActionError):
        actions.match("blacksmiths guild", exits, "way")


def test_you_can_travel_to_anywhere_you_know_by_the_quickest_known_way(world):
    cid = actions.join(world, "Ada")
    for place in ("market", "priory", "mill"):
        actions.move(world, cid, place)
    actions.move(world, cid, "market")  # back by the known way
    assert world.state.characters[cid].place == "market"
    before = world.state.minute
    dest = actions.move(world, cid, "mill")
    assert world.state.characters[cid].place == "mill" and dest.via == ("St. Aud's priory",)
    assert world.state.minute - before == dest.minutes > 0
    assert world.history()[-1].data["via"] == ["priory"]  # stored, so replaying gives the same trip


def test_you_cannot_travel_to_places_you_do_not_know(world):
    cid = actions.join(world, "Ada")
    with pytest.raises(actions.NotHere):
        actions.move(world, cid, "woods")  # not common knowledge, and not next to you
    with pytest.raises(actions.NotHere):
        actions.move(world, cid, "tower")


def test_the_basic_town_layout_is_known_from_the_start_and_the_unknown_is_a_question_mark(world):
    cid = actions.join(world, "Ada")
    nodes = {n["id"]: n for n in actions.observe(world, cid).map["nodes"]}
    assert nodes["bridge"]["state"] == "here"
    assert nodes["market"]["name"] == "Market square" and nodes["market"]["state"] == "known"  # not visited, but known
    assert nodes["mill"]["name"] == "The mill" and nodes["kettle"]["name"] is not None
    assert nodes["woods"]["name"] is None and nodes["woods"]["state"] == "unknown"  # beyond the town: just a '?'
    assert nodes["tower"]["state"] == "unknown" and nodes["tower"]["name"] is None  # next to the known mill: a '?'
    dest = actions.move(world, cid, "mill")  # known, so one command, by way of the town
    assert dest.first_visit and dest.via and world.state.characters[cid].place == "mill"
    nodes = {n["id"]: n for n in actions.observe(world, cid).map["nodes"]}
    assert nodes["mill"]["state"] == "here" and nodes["market"]["state"] == "known" and nodes["tower"]["state"] == "unknown"


def test_every_place_has_a_map_position_even_without_authored_ones(world):
    pos = world.module.positions()
    assert set(pos) == set(world.module.places)
    stripped = world.module.model_copy(update={"places": {i: p.model_copy(update={"x": None, "y": None})
                                                           for i, p in world.module.places.items()}})
    auto = stripped.positions()
    assert set(auto) == set(world.module.places) and len(set(auto.values())) == len(auto)  # no two stacked


def hazard_world(world, ability="Dexterity", danger="high"):
    from rpg.module import Hazard
    paths = [p.model_copy(update={"hazard": Hazard(text="the rotten stair gives way", ability=ability, difficulty="extreme",
                                                    danger=danger)}) if set(p.between) == {"bridge", "market"} else p
             for p in world.module.paths]
    world.module = world.module.model_copy(update={"paths": paths})


def test_hazards_roll_once_per_character_and_can_hurt(world, monkeypatch):
    hazard_world(world)
    cid = actions.join(world, "Ada")
    from rpg import rules
    real = rules.roll
    monkeypatch.setattr(rules, "roll", lambda *a, **k: {**real(*a, **k), "total": 3, "tier": "bad failure"})
    dest = actions.move(world, cid, "market")
    assert [m[0] for m in dest.mishaps] == ["the rotten stair gives way"] and actions.condition(world, cid)["name"] == "Wounded"
    assert world.state.characters[cid].place == "market"  # hurt, but got across
    again = actions.move(world, cid, "bridge")
    assert again.mishaps == ()  # you learn the way: no second roll
    other = actions.join(world, "Bo")
    assert len(actions.move(world, other, "market").mishaps) == 1  # each character faces it


def test_dying_on_a_hazard_means_never_arriving(world, monkeypatch):
    hazard_world(world)
    cid = actions.join(world, "Ada")
    world.commit(actions.Event(type="harmed", character=cid, data={"from": 0, "to": 4, "dead": False}))
    from rpg import rules
    real = rules.roll
    monkeypatch.setattr(rules, "roll", lambda *a, **k: {**real(*a, **k), "total": 3, "tier": "bad failure"})
    dest = actions.move(world, cid, "market")
    assert dest.stopped and world.state.characters[cid].dead and world.state.characters[cid].place == "bridge"


def test_search_reveals_hidden_things_only_when_the_roll_is_high_enough(world, monkeypatch):
    cid = actions.join(world, "Ada")
    world.state.things["lantern"].at = "bridge"  # put a hidden thing where we stand
    world.state.things["lantern"].hidden = 9
    assert "tin lantern" not in [t.name for t in actions.observe(world, cid).items]
    from rpg import rules
    real = rules.roll
    monkeypatch.setattr(rules, "roll", lambda *a, **k: {**real(*a, **k), "total": 8, "tier": "failure with a cost"})
    assert actions.search(world, cid)[1] == []
    monkeypatch.setattr(rules, "roll", lambda *a, **k: {**real(*a, **k), "total": 9, "tier": "success"})
    result, found = actions.search(world, cid)
    assert [t.name for t in found] == ["tin lantern"] and "tin lantern" in [t.name for t in actions.observe(world, cid).items]
    assert actions.search(world, cid)[1] == []  # already found
    assert world.history()[-2].type == "revealed" or world.history()[-1].type == "attempted"


def test_a_module_cannot_put_a_hazard_the_rules_do_not_know():
    import tomllib
    from rpg.module import ModuleDef
    d = tomllib.loads((PACK / "module.toml").read_text())
    d["paths"][0]["hazard"] = {"text": "x", "ability": "Luck"}
    with pytest.raises(ValueError, match="hazard"):
        ModuleDef.model_validate(d)
