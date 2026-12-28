"""Arguments that end in something, and people who come to the player over what they were told (D-086)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_leverage import bargain, play, roll, room, shown  # noqa: E402
from test_station_ten import knows, start  # noqa: E402

from rpg import agency, leverage, needs, suspicion, sway, word  # noqa: E402
from rpg.world import Event  # noqa: E402


def argue(w, a, b, key, dice, monkeypatch):
    """A goes for B over a reason they have, with these dice."""
    class Fixed:
        def __init__(self, *_): self.left = [dice - dice // 2, dice // 2]
        def randint(self, *_): return self.left.pop()
        def choice(self, xs): return xs[0]
    monkeypatch.setattr(suspicion.random, "Random", Fixed)
    return suspicion.settle(w, a, b, key)


def test_an_argument_can_end_in_five_ways(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    got = argue(w, "winifred", "cormac", "cormac_talk", 12, monkeypatch)
    assert got["how"] == "owned" and w.state.admitted["cormac"][0]["to"] == "winifred"
    before = suspicion.score(w, "haruto", "bea")
    w.state.suspects["bea"] = []
    assert argue(w, "haruto", "bea", "bea_smoke", 9, monkeypatch)["how"] == "believed"
    assert suspicion.score(w, "haruto", "bea") < before
    suspicion.take_up(w, "winifred", "x", "emil", 5, "Emil hums.")
    got = argue(w, "cormac", "winifred", "winifred_sack", 8, monkeypatch)
    assert got["how"] in ("turned", "truce")
    assert argue(w, "bea", "emil", "emil_board", 12, monkeypatch)["how"] == "feud"
    assert suspicion.score(w, "emil", "bea") >= 2 and w.state.regard["bea|emil"] < 0


def test_nobody_is_talked_out_of_what_they_saw_proved(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    suspicion.take_up(w, "rosalind", "seen", "emil", 6, "The needle swung round to Emil.")
    for dice in (2, 5, 8, 9):
        assert argue(w, "rosalind", "emil", "seen", dice, monkeypatch)["how"] == "feud"
    assert suspicion.score(w, "rosalind", "emil") >= 6


def test_what_settles_the_story_is_never_owned_up_to_out_of_your_hearing(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    grave = {k for k, x in w.module.clues.items() if x.admits}
    for key, r in w.module.reasons.items():
        if r.of in w.module.people:
            for pid in w.module.people:
                if pid != r.of:
                    assert argue(w, pid, r.of, key, 12, monkeypatch)["truth"] not in grave


@pytest.mark.parametrize("there", [True, False])
async def test_you_hear_what_came_of_it_whether_or_not_you_were_there(tmp_path, monkeypatch, there):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "cormac")
    if not there:
        room(w, c, "surgery")
        for p in ("winifred", "cormac"):
            w.state.things[p].at = "kitchen"
    w.state.meetings, w.state.plans = [], []
    w.state.pressed = [f"{p}|{r.of}|{k}" for k, r in w.module.reasons.items() for p in w.module.people]
    w.commit(Event(type="intends", data={"person": "winifred", "act": "confront", "target": "cormac", "text": "I heard you.", "from": "Winifred Tate",
        "now": True, "matter": "", "force": 0, "about": "cormac", "hearsay": True, "own": True, "key": "cormac_talk", "due": w.state.minute}))
    out = "".join([shown(await play(w, c, text="wait 5 minutes")) for _ in range(3)])
    how = next(e.data["settled"]["how"] for e in w.history() if e.type == "acted" and e.data["target"] == "cormac")
    assert suspicion.came_of(w, "winifred", "cormac", next(e.data["settled"] for e in w.history() if e.type == "acted" and e.data["target"] == "cormac")) in out, (how, out)
    assert ("Word reaches you: Winifred Tate has had it out with Cormac Daly" in out) != there


async def test_a_promise_broken_comes_back_to_you(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    knows(w, c, "owns_winifred")
    room(w, c, "kitchen", "winifred")
    await play(w, c, bargain("quiet", "tell"))
    assert leverage.standing(w, "winifred") == "quiet"
    room(w, c, "radio_room", "cormac")
    roll(monkeypatch, 12)
    await play(w, c, bargain("sell:winifred", "tell", "cormac"))
    told = next(x for x in w.state.words if x.wrong == "broke")
    assert "winifred" not in told.heard and not needs.held(w, c, "winifred")
    room(w, c, "surgery")
    for p in ("winifred", "cormac"):
        w.state.things[p].at = "kitchen"
    w.commit(Event(type="waited", character=c, data={"minutes": word.LAG}))
    word.travel(w, c)
    assert told.id and next(x for x in w.state.words if x.wrong).heard["winifred"]["from"] == "cormac"
    assert needs.held(w, c, "winifred") and suspicion.score(w, "winifred", suspicion.PLAYER) >= 3
    w.commit(Event(type="waited", character=c, data={"minutes": word.BROOD}))
    monkeypatch.setattr(agency, "free_at", lambda world, pid, minute: minute)
    out = "".join([shown([e async for e in word.seek(w, c, model(), None)])])
    assert "Winifred Tate comes looking for you" in out and "nothing more for you" in out
    assert w.state.characters[c].talking_to == "winifred"
    asked = str(CALLS[-1])
    assert "Cormac Daly told you this" in asked and "given you their word" in asked and "hidden tins" in asked
    assert word._seeker(w, c) is None  # once
    from rpg import talk
    got = await talk.weigh(w, c, "winifred", "I had to. I needed to know what Cormac knew.", None)
    assert "come to them about" in got.limit and not got.airs and not got.clue  # their answer is not about anything else
    for _ in range(2):
        w.commit(Event(type="told", character=c, data={"place": "surgery", "text": "x"}))
    assert not word.faced(w, c, "winifred")


CALLS: list[dict] = []


def model():
    from orchestrator.llm import MockLLM
    m = MockLLM(default="Cormac told me. You gave me your word.")
    m.calls = CALLS
    return m


def test_two_names_in_one_telling_is_not_somebody_bringing_it_up(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "cormac")
    w.commit(Event(type="word_out", character=c, data={"text": "Jo lied.", "holders": ["cormac"], "about": ["winifred"]}))
    w.commit(Event(type="passed", character=c, data={"id": w.state.words[-1].id, "from": "cormac", "to": "winifred"}))
    word.said(w, c, set(), "Winifred scrubs a tin while Cormac winds cable.")
    assert not w.state.words[-1].heard["winifred"].get("raised")
    word.said(w, c, set(), 'Winifred looks up. "Cormac says you lied to me."')
    assert w.state.words[-1].heard["winifred"]["raised"]


def test_a_lie_found_out_is_something_they_can_come_to_you_with(tmp_path):
    w, c = start(tmp_path, "emil")
    needs.lie(w, c, to="bea", about="haruto")
    w.commit(Event(type="waited", character=c, data={"minutes": needs.FOUND_OUT_AFTER + 1}))
    assert needs.expose(w, c)
    assert w.state.words[-1].heard["bea"]["from"] == "haruto" and w.state.words[-1].about == ["bea"]


def test_a_falling_out_is_not_a_reason_for_the_next_one(tmp_path):
    w, c = start(tmp_path, "emil")
    w.state.suspects, w.state.plans, w.state.last_pressed = {}, [], -10**6
    suspicion.take_up(w, "bea", "feud:emil:x", "emil", 9, "Nothing but shouting.")
    suspicion.act(w, c)
    assert not any(e.type == "pressed" and e.data["person"] == "bea" and e.data["key"].startswith("feud") for e in w.history())


def test_the_accused_keeps_to_the_story_they_have_always_told(tmp_path):
    from rpg import turn
    w, c = start(tmp_path, "emil")
    beats = turn._beats(w, {"who": "haruto", "with": "bea", "about": "x", "act": "confront", "gives": False,
                            "settled": {"how": "feud", "evidence": "", "truth": "", "say": ""}})
    lie = next(w.module.clues[x.catches] for x in w.module.clues.values() if x.source == "bea" and x.catches and not x.admits)
    assert (lie.say or lie.text) in beats[1][1] and "furious" in beats[1][1]
