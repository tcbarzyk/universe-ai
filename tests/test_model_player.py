"""The model player in scripts/playtest.py: it must not talk in circles on somebody's money."""

import importlib.util
import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg import actions
from rpg.module import load_module
from rpg.save import World

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("model_player", ROOT / "scripts" / "playtest.py")
playtest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(playtest)


def test_a_long_line_is_cut_to_what_a_person_would_type():
    long = "Cormac, who rang the base last night? Rosalind, read the log out loud, word for word, and tell me whose initials are on it. Bea, sit down."
    assert playtest.shorter(long) == "Cormac, who rang the base last night?"
    assert playtest.shorter("go to the yard") == "go to the yard"
    offer = "bargain with Bea Novak: offer: Keep quiet about a thing with a very long name indeed that goes on; for: Tell me what you know"
    assert playtest.shorter(offer) == offer


def test_the_same_line_said_over_and_over_is_something_else():
    assert playtest.alike("Emil, go on. I'll wait by the flags and keep clear of the lip.", "Emil, go on. I'll wait by the flags and keep clear of the lip. Be quick.")
    assert not playtest.alike("look at the desk", "look at the shelves")


def pace(tmp_path, minutes=0):
    world = World.create(tmp_path / "a.world", load_module(ROOT / "packs" / "station_ten"), seed="1")
    cid = actions.join(world, "Robin")
    while world.state.running:
        actions.unfold(world, cid)
    return playtest.Pace(world, cid, minutes)


def test_after_a_lot_of_talk_it_is_told_and_then_moved_on(tmp_path):
    p = pace(tmp_path)
    for n in range(playtest.ENOUGH):
        assert bool(p.nudge()) == (n >= playtest.TALKED)
        line = f"say to Bea: {'abcdefghij'[n] * 4} {'klmnopqrst'[n] * 4}?"
        assert not p.instead(line)
        p.took(line)
    assert p.instead("say to Bea: and another thing").startswith(("look at ", "go to "))
    assert not p.instead("go to the yard")


def test_a_player_who_falls_far_behind_waits(tmp_path):
    p = pace(tmp_path, minutes=60)
    p.typed = ["look", "go out"] * 4
    assert "skip ahead" in p.nudge() and p.instead("look at the lamp") == "wait 3 hours"


async def test_a_player_going_nowhere_is_stopped(tmp_path):
    """One that types the same thing for ever gets moved on, and the run ends well before its turns do."""
    stuck = MockLLM(default=json.dumps({"say": "Emil, go on, I'll wait here. Be quick.", "notes": "waiting", "actions": [{"action": "talk", "target": "Emil Sandoval"}]}))
    record, how = await playtest.play("helper", 200, tmp_path, load_module(ROOT / "packs" / "station_ten"), lambda role, task: stuck, lambda: 0.0, 1.0, seed="1", minutes=0)
    typed = [t["typed"] for t in record]
    assert len(record) < 200 and "STOPPED" in how
    assert max(sum(x == t for x in typed[i:i + 9]) for i, t in enumerate(typed) if t.startswith("Emil")) <= 3


def test_a_player_walking_in_circles_skips_ahead(tmp_path):
    """It once went round five empty rooms at four in the morning."""
    p = pace(tmp_path)
    rooms = ["go to the mess", "go to the kitchen", "go to the yard", "go to the flags", "go to the hut", "go to the garage"]
    p.typed = rooms + rooms
    assert "nothing new for 12 turns" in p.nudge() and p.instead("go to the shed") == "wait 3 hours"
    p.last_new = 10
    assert not p.instead("go to the shed")
