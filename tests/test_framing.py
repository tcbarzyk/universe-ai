"""You can plant a thing on somebody: whoever misses it, finding it in their room, draws the obvious conclusion."""

import asyncio

from orchestrator.llm import MockLLM
from rpg import actions, sway, turn
from rpg.world import Event

from tests.test_gallow_cross import go, new


def play(w, c, step):
    judge = MockLLM(default="{}")

    async def run():
        return [e async for e in turn.play_turn(w, c, interpreter=judge, narrator=judge, speaker=MockLLM(default="Well."),
                                                direct=step, teller=MockLLM(default="Well."))]

    return " ".join(e.get("notice") or "" for e in asyncio.run(run()))


def with_the_bell(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "shed", at=600)
    w.state.things["bell"].at = f"character:{c}"  # bought or lifted
    return w, c


def believes(w, pid):
    return [b["text"] for b in w.state.beliefs.get(pid, [])]


def lead_tib(w, c):
    w.commit(Event(type="favour", character=c, data={"act": "go", "place": "shed", "who": "tib",
                                                    "until": w.state.minute + 60}))


def test_the_bell_left_in_the_shed_is_blamed_on_the_tinker(tmp_path):
    w, c = with_the_bell(tmp_path)
    play(w, c, {"action": "drop", "item": "bell", "target": "bell"})
    assert w.state.things["bell"].at == "shed"
    lead_tib(w, c)
    said = play(w, c, {"action": "wait", "minutes": 1})
    assert "Tib sees the small brass bell" in said, said
    assert w.state.things["bell"].at == "tib" and w.state.needs_met["bell"] == "found"
    assert "Wat Sorrel had the small brass bell." in believes(w, "tib")
    assert w.state.regard_of("tib", "wat") < 0
    reeve = [i["target"] for i in w.state.intents if i["person"] == "tib"] + \
        [m["with"] for m in w.state.meetings if m["who"] == "tib"]
    assert "reeve" in reeve, reeve  # Tib is timid: they run to tell rather than face him
    assert any("Wat Sorrel had it" in f.text for f in w.state.facts if f.who == "tib")


def test_somebody_who_watched_you_put_it_down_does_not_blame_the_room(tmp_path):
    w, c = with_the_bell(tmp_path)
    lead_tib(w, c)
    play(w, c, {"action": "drop", "item": "bell", "target": "bell"})
    assert w.state.things["bell"].at == "tib" and not believes(w, "tib")


def test_nobody_finds_what_has_not_been_moved(tmp_path):
    w, c = new(tmp_path)
    go(w, c, "shop", at=600)
    since = len(w.history())
    assert not sway.noticing(w, c, since)


def facts(w, pid):
    return " ".join(f.text for f in w.state.facts if f.who == pid)


def test_people_remember_what_they_see_and_sell(tmp_path):
    w, c = with_the_bell(tmp_path)
    w.commit(Event(type="traded", character=c, data={"item": "bell", "person": "gyles", "coins": 0}))
    assert "You sold Ash the small brass bell." in facts(w, "gyles")
    play(w, c, {"action": "drop", "item": "bell", "target": "bell"})
    assert "You saw Ash put the small brass bell down" in facts(w, "wat")


def test_a_witness_who_is_believed_clears_the_one_accused(tmp_path):
    w, c = with_the_bell(tmp_path)
    play(w, c, {"action": "drop", "item": "bell", "target": "bell"})
    w.commit(Event(type="believed", data={"person": "reeve", "text": "Wat had the small brass bell.",
                                          "held": "believe", "about": "wat", "from": "Tib", "matter": ""}))
    w.commit(Event(type="felt", data={"person": "reeve", "toward": "wat", "delta": 3}))  # enough to take their word
    w.commit(Event(type="felt", data={"person": "reeve", "toward": "wat", "delta": 3}))
    assert sway.testify(w, c, "wat", "reeve", "Wat had the small brass bell.")
    beliefs = w.state.beliefs["reeve"]
    assert any(b["about"] == c for b in beliefs) and not any(b["about"] == "wat" for b in beliefs), beliefs
    assert "no longer believe it of Wat Sorrel" in facts(w, "reeve")


def test_what_one_character_tells_another_is_read_and_weighed(tmp_path):
    import json
    w, c = new(tmp_path)
    for n in range(20):
        judge = MockLLM().script(json.dumps({"claim": f"Aveline lit the lamp {n}.", "did": "Aveline Crouch",
                                             "cleared": "", "saw": True}))
        if asyncio.run(sway.overheard(w, c, "wat", "tib", "I saw her do it.", judge)):
            break
    assert any(b["about"] == "aveline" for b in w.state.beliefs.get("tib", []))
