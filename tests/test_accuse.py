import pytest

from orchestrator.llm import MockLLM
from rpg import accuse, actions, lint, turn
from rpg.module import load_module
from rpg.save import World

PACK = "packs/marguerite"


@pytest.fixture
def game(tmp_path):
    w = World.create(tmp_path / "m.world", load_module(PACK))
    cid = actions.join(w, "Joe", [])
    while w.state.running:
        actions.unfold(w, cid)
    return w, cid


def found(w, c, *keys):
    w.state.characters[c].clues.extend(keys)
    return list(keys)


def test_one_proof_for_each_part_holds_and_is_asked_before_it_is_done(game):
    w, c = game
    keys = found(w, c, "bottle_match")
    notices, done, _ = accuse.make(w, c, "aske", "teague", "killed", keys)
    assert "Go ahead" in notices[0] and not done and w.state.stakes["killer"][0] == "none"
    notices, done, _ = accuse.make(w, c, "aske", "teague", "killed", keys)
    assert done and w.state.stakes["killer"][0] == "teague"


def test_pointers_count_only_as_the_town_pairs_them(game):
    w, c = game
    keys = found(w, c, "cup_dust", "tape_heard", "t_smokes")  # one pointer, and two things that are not paired
    notices, done, show = accuse.make(w, c, "aske", "teague", "killed", keys)
    assert not done and show and w.state.stakes["killer"][0] == "none"
    assert any("how it was done. It is not enough" in n for n in notices), notices
    keys = found(w, c, "cup_dust", "h_drops", "n_tray")
    assert any("does not show that it was Corin Teague" in n or "wonder that it was Corin Teague" in n
               for n in accuse.make(w, c, "aske", "teague", "killed", keys)[0])
    keys = ["cup_dust", "h_drops", found(w, c, "bottle_found")[0]]
    assert "Go ahead" in accuse.make(w, c, "aske", "teague", "killed", keys)[0][0]


def test_only_what_was_found_counts_and_a_bare_charge_costs_something(game):
    w, c = game
    before = w.state.regard.get(f"lunt|{c}", 0)
    notices, done, _ = accuse.make(w, c, "aske", "lunt", "stole", ["bottle_match"])  # never found
    assert not done and notices[-1] == "You have shown Mr Aske nothing."
    after = w.state.regard.get(f"lunt|{c}", 0)
    assert after < before
    accuse.make(w, c, "aske", "lunt", "stole", [])
    assert w.state.regard.get(f"lunt|{c}", 0) == after  # saying it over costs no more


def test_somebody_who_can_do_nothing_about_it_says_who_can(game):
    w, c = game
    notices, _, _ = accuse.make(w, c, "nico", "teague", "killed", found(w, c, "bottle_match"))
    assert "Somebody who can is Mr Aske or Vivian Garrow" in notices[-1], notices


def test_a_charge_is_offered_only_once_something_bears_on_it(game):
    w, c = game
    assert "killed" not in accuse.charges(w, c)
    found(w, c, "cup_dust")
    assert "killed" in accuse.charges(w, c)


def test_a_town_whose_case_cannot_be_proved_fails_the_check():
    m = load_module(PACK)
    assert not accuse.provable(m.cases)
    m.cases[0].parts["who"].proof = []
    m.cases[0].parts["who"].pointers = []
    assert any("cannot be proved" in p for p in lint.problems(m))


@pytest.mark.parametrize("line,casual", [("Teague killed the captain.", True), ("Who killed the captain?", False)])
async def test_saying_it_is_taken_casually(game, line, casual):
    w, c = game
    w.state.characters[c].place = w.state.things["aske"].at
    out = [e async for e in turn.play_turn(
        w, c, text=line, direct={"action": "talk", "target": "aske"}, interpreter=MockLLM(default="{}"),
        narrator=MockLLM(default="{}"), speaker=MockLLM(default="He shrugs."))]
    assert casual == any("use Accuse" in e.get("notice", "") for e in out), out


async def test_saying_yes_finishes_an_accusation(game):
    w, c = game
    keys = found(w, c, "bottle_match")
    w.state.characters[c].place = w.state.things["aske"].at
    model = MockLLM(default="{}")

    async def play(**kwargs):
        return [e async for e in turn.play_turn(w, c, interpreter=model, narrator=model, speaker=model, **kwargs)]

    out = await play(direct={"action": "accuse", "target": "aske", "who": "teague", "charge": "killed", "with": keys})
    assert any("Go ahead" in e.get("notice", "") for e in out), out
    out = await play(text="yes")
    assert w.state.stakes["killer"][0] == "teague", out
