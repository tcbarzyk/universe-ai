"""The report on what people do with each other (scripts/between.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from between import dealings, report  # noqa: E402
from test_leverage import room, start  # noqa: E402

from rpg import suspicion  # noqa: E402
from rpg.world import Event  # noqa: E402


def path(w):
    return w.db.execute("pragma database_list").fetchone()[2]


def test_gossip_that_changes_a_mind_is_real_and_the_same_again_is_not(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "haruto")
    for _ in range(2):
        w.commit(Event(type="whispered", data={"person": "winifred", "to": "haruto"}))
        suspicion.take_up(w, "haruto", "x", "cormac", 6, "Cormac lied.", "winifred")
    got = [x for x in dealings(path(w))[1] if x["kind"] == "gossip"][-2:]
    assert [x["heap"] for x in got] == ["real", "empty"] and "cormac" in got[0]["real"]


def test_an_argument_nobody_learns_from_is_empty(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "haruto")
    before = len(w.history())
    w.commit(Event(type="acted", data={"there": True, "person": "haruto", "target": "winifred", "act": "confront", "at": "kitchen",
                                       "until": w.state.minute + 30, "text": "You did it.", "gives": False}))
    assert dealings(path(w))[1][-1]["heap"] == "empty" and "argument" in report(path(w), True)
    assert len(w.history()) == before + 1  # looking changes nothing
