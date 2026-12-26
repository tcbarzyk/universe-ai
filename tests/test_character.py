"""Who you are: stats, skills, talents, flaws, looks and clothes, town backgrounds, and going to another town."""

import json
from pathlib import Path

import pytest

from fastapi.testclient import TestClient
from orchestrator.llm import MockLLM
from rpg import actions, creation, npc, writer
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

PACKS = Path(__file__).resolve().parents[1] / "packs"


def town(tmp_path, pack="night_shift", name="w"):
    return World.create(tmp_path / f"{name}.world", load_module(PACKS / pack))


def said(events):
    return " ".join(str(e.get("notice") or e.get("t") or "") for e in events)


async def type_in(w, cid, text):
    return said([e async for e in play_turn(w, cid, interpreter=MockLLM(), narrator=MockLLM(), speaker=MockLLM(), text=text)])


def make(w, name="Ada", background="", **build):
    return actions.join(w, name, build=build or {"stats": {}}, background=background)


def test_every_town_uses_the_same_six_stats_and_one_skill_list():
    for p in PACKS.glob("*/module.toml"):
        r = load_module(p.parent).rules
        assert tuple(r.abilities) == creation.STATS and list(r.skills) == list(creation.SKILLS), p.parent.name


def test_every_ready_made_character_is_allowed_and_a_draft_is_bent_to_fit():
    for preset in creation.PRESETS.values():
        assert not creation.check(preset)
    wild = creation.tidy({"stats": {s: 9 for s in creation.STATS}, "skills": ["Sneaking", "Flying", "Lore", "Craft"],
                          "talent": "god", "wear": {"tail": "bow", "head": "cap"}, "appearance": {"height": "tall", "mood": "sour"}})
    assert not creation.check(wild) and wild["skills"] == ["Sneaking", "Lore"] and not wild["talent"]
    assert wild["wear"] == {"head": "cap"} and wild["appearance"] == {"height": "tall"}


async def test_a_described_character_becomes_a_sheet(tmp_path):
    reply = json.dumps({"name": "Mo", "appearance": {"hair": "curly red"}, "stats": {"Charisma": 3}, "skills": ["Persuasion"]})
    got = await creation.draft(MockLLM(default=reply), load_module(PACKS / "night_shift"), "a short redhead who talks")
    assert got["name"] == "Mo" and got["stats"]["Charisma"] == 3 and got["skills"] == ["Persuasion"]


def test_the_skill_decides_which_stat_is_rolled(tmp_path):
    w = town(tmp_path)
    c = make(w, stats={"Charisma": 3, "Strength": 1}, skills=["Persuasion"])
    r = actions.attempt(w, c, "talk my way past", "Strength", "Persuasion", "routine")
    assert r["ability"] == "Charisma" and r["ability_value"] == 3 and r["skill_value"] == 1


def test_appearance_is_only_what_can_be_seen(tmp_path):
    w = town(tmp_path)
    c = make(w, appearance={"age": "mid-thirties", "build": "heavy", "skin": "brown", "hair": "shaved head", "eyes": "green"})
    assert actions.appearance(w, c) == "Mid-thirties, heavy build, brown skin, shaved head, green eyes."
    with pytest.raises(actions.ActionError):
        make(w, name="Bo", appearance={"temper": "short"})


async def test_clothes_are_real_things_that_people_see(tmp_path):
    w = town(tmp_path)
    c = make(w, wear={"over": "red coat", "body": "white shirt"})
    assert "Wearing: red coat." in actions.appearance(w, c) and "shirt" not in actions.appearance(w, c)  # under the coat
    assert "red coat" in npc._persona(w, c, "dot")
    assert "take off the red coat" in await type_in(w, c, "take off the red coat")
    assert "white shirt" in actions.appearance(w, c) and "red coat" not in actions.appearance(w, c)
    await type_in(w, c, "put on my coat")
    assert "red coat" in actions.appearance(w, c)


def test_one_thing_to_a_place_and_two_rings(tmp_path):
    w = town(tmp_path)
    c = make(w, wear={"head": "old cap", "ring1": "tin ring", "ring2": "brass ring"})
    w.commit(actions.Event(type="wore", character=c, data={"item": f"worn_{c}_head", "slot": ""}))
    assert "put on the old cap" in actions.dress(w, c, "cap", "wear")
    assert "taking off" not in actions.dress(w, c, "brass ring", "take off")
    assert set(actions.outfit(w, "character:" + c)) == {"head", "ring1"}
    assert "take hold of the old cap" in actions.dress(w, c, "cap", "hold")  # from head to hand
    assert set(actions.outfit(w, "character:" + c)) == {"held1", "ring1"}
    with pytest.raises(actions.ActionError):
        actions.dress(w, c, "crown", "wear")


def test_what_is_dropped_is_no_longer_worn(tmp_path):
    w = town(tmp_path)
    c = make(w, wear={"head": "old cap"})
    actions.drop(w, c, "old cap")
    assert not actions.outfit(w, "character:" + c)


def test_having_taken_everything_off_is_said_outright(tmp_path):
    w = town(tmp_path)
    c = make(w, wear={"body": "shirt", "legs": "jeans", "feet": "boots"})
    for name in ("shirt", "jeans", "boots"):
        actions.dress(w, c, name, "take off")
    assert "no clothes on at all" in actions.appearance(w, c) and "no clothes" in npc._persona(w, c, "dot")
    d = make(w, name="Cy", wear={"neck": "pendant", "body": "shirt"})
    actions.dress(w, d, "shirt", "take off")
    assert "Wearing: pendant. Apart from that, they have no clothes on." in actions.appearance(w, d)
    assert not actions.bare(w, make(w, name="Bo"))  # nobody said what Bo wore


def test_other_people_wear_real_things(tmp_path):
    for p in PACKS.glob("*/module.toml"):
        assert all(person.wears for person in load_module(p.parent).people.values()), p.parent.name
    w = town(tmp_path)
    c = make(w)
    w.state.characters[c].place = w.state.things["dot"].at
    dot = next(p for p in actions.observe(w, c).people if p.id == "dot")
    assert "Wearing: blue overall" in actions.examine(w, c, "dot").description and "Wearing" not in dot.description and "overall" not in load_module(PACKS / "night_shift").people["dot"].description
    w.state.things["wears_dot_over"].at = "studio"  # off her and on the floor
    w.commit(actions.Event(type="told", character=c, data={"place": "studio", "text": "x"}))
    assert "blue overall" not in actions.showing(w, "dot")


def test_a_background_gives_people_who_know_you(tmp_path):
    w = town(tmp_path)
    c = actions.join(w, "Ada", background="local")
    assert w.state.regard_of("lorraine", c) >= 1 and "lived on your street" in npc._persona(w, c, "lorraine")
    assert actions.sheet(w, c)["knows"] and actions.sheet(w, c)["past"]


def test_good_name_warms_strangers(tmp_path):
    w = town(tmp_path)
    plain, liked = make(w, name="Bo"), make(w, talent="good_name")
    assert w.state.regard_of("dot", liked) == w.state.regard_of("dot", plain) + 1


def test_still_breathing_saves_you_once_a_day(tmp_path):
    w = town(tmp_path)
    c = make(w, talent="still_breathing")
    first = actions.harm(w, c, 9) + actions.harm(w, c, 9)
    assert any("still breathing" in line for line in first)
    actions.harm(w, c, 9)
    actions.harm(w, c, 9)
    assert w.state.characters[c].dead


def test_silver_tongue_rolls_a_failed_persuasion_again_once_a_day(tmp_path):
    w = town(tmp_path)
    c = make(w, talent="silver_tongue")
    rolls = [actions.attempt(w, c, f"talk round {n}", "Charisma", "Persuasion", "extreme") for n in range(6)]
    assert [bool(r.get("again")) for r in rolls].count(True) == 1


async def test_read_them_says_only_that_something_is_held_back(tmp_path):
    w = town(tmp_path)
    c = make(w, talent="read_them")
    w.state.characters[c].place = w.state.things["dot"].at
    here = actions.observe(w, c).people[0]
    got = await type_in(w, c, f"read {here.name}")
    private = w.state.things[here.id].private
    assert ("holding something back" in got or "hiding nothing" in got) and (not private or private not in got)
    assert "already read" in await type_in(w, c, f"read {here.name}")


async def test_a_level_is_spent_on_a_talent(tmp_path):
    w = town(tmp_path)
    c = make(w)
    assert "when you go up a level" in await type_in(w, c, "learn sharp eyes")
    w.commit(actions.Event(type="milestone", character=c, data={"mark": "x"}))
    assert w.state.characters[c].level == 2
    assert "learned Sharp eyes" in await type_in(w, c, "learn sharp eyes")
    assert w.state.characters[c].advances == 0


async def test_the_testing_commands_set_level_and_talents(tmp_path):
    w = town(tmp_path)
    c = make(w)
    await type_in(w, c, "debug level 4")
    await type_in(w, c, "debug talent quiet feet")
    assert (w.state.characters[c].level, w.state.characters[c].advances, w.state.characters[c].talents) == (4, 3, ["quiet_feet"])


def test_a_character_goes_to_another_town_with_themselves_and_not_their_money(tmp_path):
    a, b = town(tmp_path), town(tmp_path, "otters_weir", "v")
    c = make(a, stats={"Charisma": 3}, skills=["Lore"], talent="sharp_eyes", appearance={"height": "tall"}, wear={"over": "red coat"})
    a.state.characters[c].purse = 99
    name, brought = actions.carry_over(a, c)
    d = actions.join(b, name, carried=brought)
    there = b.state.characters[d]
    assert there.talents == ["sharp_eyes"] and there.skills == ["Lore"] and there.purse != 99
    assert "red coat" in actions.appearance(b, d) and there.history == [f"Has been to {a.module.name}."]
    assert World.load(tmp_path / "v.world").state.characters[d].stats["Charisma"] == 3  # it replays the same


def test_the_page_offers_and_takes_a_character(tmp_path):
    from play.app import create_app
    from orchestrator.config import Config
    from orchestrator.router import Router
    cfg = Config.load(PACKS.parent / "orchestrator.toml")
    web = TestClient(create_app(Router(cfg), tmp_path, PACKS / "night_shift"))
    r = web.get("/api/rules").json()
    assert "talker" in r["presets"] and [b["id"] for b in r["backgrounds"]] == ["local", "hospital_radio"]
    web.post("/api/worlds", json={"name": "one"})
    build = {k: v for k, v in r["presets"]["talker"].items() if k != "label"}
    cid = web.post("/api/worlds/one/characters", json={"name": "Ada", "build": build, "background": "local"}).json()["id"]
    sheet = web.get(f"/api/worlds/one/sheet?character={cid}").json()
    assert sheet["level"] == 1 and [x["name"] for x in sheet["wearing"]][-1] == "polished shoes"
    web.post("/api/worlds", json={"name": "two"})
    got = web.post("/api/worlds/two/characters", json={"name": "", "bring": {"world": "one", "character": cid}})
    assert got.status_code == 200
    assert web.post("/api/worlds/one/characters", json={"name": "Zed", "build": {"talent": "flight"}}).status_code == 422
