import pytest

from rpg import actions, onair, phones
from rpg.lint import problems
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/switchboard"))
    c = actions.join(w, "Joe", [])
    actions.move(w, c, "studio")
    return w, c


def remembers(w, pid):
    return " ".join(s.text for s in w.state.held(pid, "memory"))


def test_only_what_is_said_on_air_is_heard(town, tmp_path):
    w, c = town
    onair.announce(w, c, "the kettle is broken")
    assert not remembers(w, "col")
    onair.switch(w, c, True)
    onair.announce(w, c, "say to the listeners: the kettle is broken")
    assert 'said on air: "the kettle is broken"' in remembers(w, "col")
    assert World.load(tmp_path / "s.world").state.on_air == "studio"


def test_somebody_named_on_air_rings_in_once(town):
    w, c = town
    onair.switch(w, c, True)
    assert onair.announce(w, c, "Mr. Lusk has a parcel here")[-1] == "The telephone is ringing."
    assert "heard my name" in phones.answer(w, c)[-1]
    phones.hang_up(w, c)
    assert "The telephone is ringing." not in onair.announce(w, c, "Mr. Lusk again")


def test_playing_a_tape_on_air_tells_everyone(town):
    w, c = town
    onair.switch(w, c, True)
    assert onair.play(w, c, "tape")[0].startswith("You play the cassette tape")
    assert "gloves" in remembers(w, "col")


def test_the_switch_and_lines_it_leaves_alone(town):
    w, c = town
    assert onair.plain(w, c, "go on air") == [{"action": "on_air"}]
    assert onair.plain(w, c, "switch the mic off") == [{"action": "off_air"}]
    assert onair.plain(w, c, "what goes on air tonight?") == []
    assert problems(w.module) == []


async def test_alone_on_air_whatever_is_said_goes_out(town):
    from orchestrator.llm import MockLLM
    from rpg.verbs import perform
    w, c = town
    onair.switch(w, c, True)
    done = await perform(w, c, [{"action": "talk", "target": "anyone"}], MockLLM(), "good evening all")
    assert done.authored == ["Out it goes: \u201cgood evening all\u201d"] and "good evening all" in remembers(w, "col")
