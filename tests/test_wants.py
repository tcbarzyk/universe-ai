"""What people want, what stirs them to act on it, and how one game differs from another."""
import pytest

from rpg import actions, sway
from rpg.module import ModuleDef, load_module
from rpg.save import World


def town(tmp_path, does, need=None, seed="one", name="w"):
    """Night Shift with one extra thing somebody may do."""
    raw = load_module("packs/night_shift").model_dump(mode="json")
    raw["wants"] = {"test": {"who": "pell", **(need or {}), "does": does}}
    w = World.create(tmp_path / f"{name}.world", ModuleDef.model_validate(raw), seed=seed)
    c = actions.join(w, "Sam", [])
    w.state.running = None
    return w, c


ACT = {"at": "lobby", "seen": "Pell walks in.", "stirs": ["after:60"], "delay": 10, "spread": 40}


def run(w, c, minutes):
    w.state.minute += minutes
    return [k for k, done in sway.moves_due(w) if done]


def test_nothing_happens_until_something_stirs_them(tmp_path):
    w, c = town(tmp_path, ACT)
    assert run(w, c, 30) == [] and "test" not in w.state.pending
    run(w, c, 40)
    assert "test" in w.state.pending


def test_the_same_game_replays_and_another_game_differs(tmp_path):
    due = []
    for n, seed in enumerate("abcdefgh"):
        w, c = town(tmp_path, ACT, seed=seed, name=f"w{n}")
        run(w, c, 70)
        due.append(w.state.pending["test"])
        assert World.load(tmp_path / f"w{n}.world").state.pending["test"] == due[-1]
    assert len(set(due)) > 2


def test_only_one_of_the_ways_is_taken_and_which_varies(tmp_path):
    two = [{**ACT, "id": "walks"}, {**ACT, "id": "drives"}]
    chosen = set()
    for n, seed in enumerate("abcdefghij"):
        w, c = town(tmp_path, two, seed=seed, name=f"w{n}")
        run(w, c, 70)
        ways = set(w.state.pending) & {"walks", "drives"}
        assert len(ways) == 1
        chosen |= ways
    assert chosen == {"walks", "drives"}


def test_they_wait_for_the_moment_and_not_for_ever(tmp_path):
    w, c = town(tmp_path, {**ACT, "spread": 0, "moment": "unwatched", "patience": 60})
    w.state.characters[c].place = "lobby"
    run(w, c, 60)
    assert run(w, c, 20) == []  # due, but Sam is standing there
    assert run(w, c, 60) == ["test"]


def test_something_of_theirs_being_moved_stirs_them(tmp_path):
    w, c = town(tmp_path, {**ACT, "stirs": ["missing:tape_l"]})
    run(w, c, 0)
    assert "test" not in w.state.pending
    w.state.things["tape_l"].at = f"character:{c}"
    run(w, c, 0)
    assert "test" in w.state.pending


def test_they_may_see_to_it_themselves_and_the_player_gets_nothing(tmp_path):
    need = {"title": "Pell wants the glasses.", "gift": "glasses", "reward": ["book"],
            "phases": [{"day": 0, "seen": "Pell squints."}]}
    w, c = town(tmp_path, {**ACT, "fills": True, "spread": 0}, need)
    run(w, c, 60)
    assert run(w, c, 10) == ["test"]
    assert w.state.needs_met["test"] == "theirs" and w.state.things["glasses"].at == "pell"


def test_not_if_the_player_got_there_first(tmp_path):
    need = {"title": "Pell wants the glasses.", "gift": "glasses", "phases": [{"day": 0, "seen": "Pell squints."}]}
    w, c = town(tmp_path, {**ACT, "fills": True, "spread": 0}, need)
    run(w, c, 60)
    w.state.things["glasses"].at = f"character:{c}"
    assert run(w, c, 10) == [] and "test" not in w.state.needs_met


@pytest.mark.parametrize("stir", ["missing:nothing", "after:soon", "whenever"])
def test_a_stir_that_cannot_happen_is_refused(tmp_path, stir):
    with pytest.raises(ValueError):
        town(tmp_path, {**ACT, "stirs": [stir]})


def test_somebody_next_door_is_heard_and_not_named(tmp_path):
    w, c = town(tmp_path, ACT)
    w.state.characters[c].place = "studio"
    stood = actions.whereabouts(w)
    assert actions.sounds(w, c, stood) == []
    w.state.things["pell"].at = "lobby"
    assert actions.sounds(w, c, stood) == ["You hear someone moving about over towards the front desk."]
    stood = actions.whereabouts(w)
    w.state.things["pell"].at = "pell_flat"
    assert actions.sounds(w, c, stood) == ["You hear someone moving off from the front desk."]
    stood = actions.whereabouts(w)
    w.state.things["pell"].at = "studio"  # in the same room they are seen, not heard
    assert actions.sounds(w, c, stood) == []
