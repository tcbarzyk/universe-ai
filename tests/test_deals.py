from pathlib import Path

from rpg import actions, needs, sway
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

PACK = Path(__file__).parents[1] / "packs" / "otters_weir"


def new(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(PACK))
    return w, actions.join(w, "Rowan", [])


def ask(w, c):
    return sway.sway(w, c, "constance", {"deal": "savings", "said": "will you let her keep it?"})


def journal(w, c):
    return [n["text"] for lead in actions.leads(w, c) for n in lead["notes"]]


def test_no_deal_without_something_to_press_with(tmp_path):
    w, c = new(tmp_path)
    notices, show = ask(w, c)
    assert "nothing yet" in notices[0] and "will not agree" in show
    assert not w.state.deals


def test_a_deal_struck_is_kept_written_down_and_decides_the_ending(tmp_path):
    w, c = new(tmp_path)
    for clue in ("glass", "wages"):
        w.commit(Event(type="learned", character=c, data={"clue": clue}))
    w.commit(Event(type="regarded", character=c, data={"person": "constance", "delta": 6}))
    notices, show = ask(w, c)
    entry = w.module.deals["savings"].entry
    assert w.state.deals == ["savings"] and actions.stake_state(w, "savings") == "kept"
    assert f"Journal: {entry}" in notices and "You agree" in show
    assert entry in journal(w, c) and "Jessamy keeps the Reeds' savings." in journal(w, c)
    assert ask(w, c) == ([], "")  # nothing left to ask
    assert World.load(tmp_path / "w.world").state.deals == ["savings"]
    assert actions._decide(w).startswith("A promise and no box")


def test_either_reed_can_take_the_box_back_and_the_journal_shows_it(tmp_path):
    w, c = new(tmp_path)
    w.commit(Event(type="took", character=c, data={"item": "dowrybox"}))
    w.commit(Event(type="gave", character=c, data={"item": "dowrybox", "person": "jessamy"}))
    said = needs.gift(w, c, "jessamy", "dowrybox", "useful", False)
    assert "Uncle Ulf" in said[0] and actions.stake_state(w, "dowry") == "returned"
    assert "The dowry box is back with Ulf Reed." in journal(w, c)


def test_one_thing_typed_is_not_two_done():
    from rpg import overrides
    jump = [{"action": "climb", "target": "pear tree"}, {"action": "search", "target": "long grass"}]
    assert overrides._as_typed("jump down to the grass", jump) == jump[:1]
    assert overrides._as_typed("climb down and search the grass", jump) == jump
    give = [{"action": "other", "target": "wedding veil"}, {"action": "give", "target": "wedding veil", "to": "Jessamy"}]
    assert overrides._as_typed("give the veil to Jessamy", give) == give[1:]


async def test_handing_it_over_counts_however_it_was_read_and_a_slice_leaves_the_cake(tmp_path):
    import json

    from orchestrator.llm import MockLLM
    from rpg import improv

    w, c = new(tmp_path)
    w.commit(Event(type="took", character=c, data={"item": "veil"}))
    w.state.characters[c].place = w.state.things["jessamy"].at = "cottage"

    def says(**effect):
        return MockLLM(default=json.dumps({"possible": True, "why_not": "", "risky": False, "effects": [effect]}))

    await improv.perform(w, c, "give the veil to Jessamy", {"action": "other"},
                         says(kind="move", thing="wedding veil", to="Jessamy Reed"))
    assert w.state.things["veil"].at == "jessamy" and "veil" in w.state.needs_met

    w.state.characters[c].place = "kitchen"
    out = await improv.perform(w, c, "cut myself a slice of the cake", {"action": "other"},
                               says(kind="break", thing="wedding cake"))
    assert "cake" not in w.state.broken and any("slice of wedding cake" in f for f in out.facts)
