"""SPOILERS for Station Ten. What the blind game of 2026-12-29 tripped over."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_ambush import typed  # noqa: E402
from test_station_ten import start  # noqa: E402

from orchestrator.llm import MockLLM  # noqa: E402
from rpg import actions, leverage, npc, overrides, tasks, turn  # noqa: E402
from rpg.world import CARRIED, Event  # noqa: E402


def together(tmp_path, place, *people, extra="winifred"):
    """Only these are with the player, wherever that is."""
    w, c = start(tmp_path, extra)
    w.state.running = None
    for p in w.module.people:
        w.state.things[p].at = place if p in people else "garage"
        w.state.errands[p] = [w.state.things[p].at, w.state.minute + 120, "bunkroom"]  # or their day's round takes them off
    w.state.characters[c].place = place
    w.state.characters[c].visited.append(place)
    return w, c


@pytest.mark.parametrize("line", ["talk to Cormac about who arrived when", "talk to Cormac", "speak with cormac daly", "Cormac, hello"])
def test_somebody_who_is_here_is_not_said_to_be_away(tmp_path, line):
    w, c = together(tmp_path, "mess", "cormac")
    assert turn._absent(w, c, line) == ""
    w.state.things["cormac"].at = "garage"
    assert turn._absent(w, c, line) == "Cormac Daly"


def test_a_line_to_several_people_goes_on_to_whoever_is_here(tmp_path):
    w, c = together(tmp_path, "mess", "bea")
    assert overrides.rest_for_others(w, c, "Rosalind, where were you? Bea, what about you? Tell me.") == "Bea, what about you? Tell me."
    assert overrides.rest_for_others(w, c, "Rosalind, where were you? I asked Bea too.") == ""


@pytest.mark.parametrize("line", ["Bea, read the log out loud, word for word", "say to Bea Novak: read me the radio log", "Bea, go on, read the February arrivals from page one of the log",
                                  "Rosalind, sit. Bea, could you read the radio log?"])
async def test_a_paper_read_out_says_only_what_is_written(tmp_path, line):
    w, c = together(tmp_path, "radio_room", "bea")
    out = await typed(w, c, text=line)
    assert "MON 18 AUG" in out.upper() and "Bea Novak holds the radio log" in out
    (tmp_path / "away").mkdir()
    w, c = together(tmp_path / "away", "mess", "bea")
    assert "The radio log is not here." in await typed(w, c, text=line)


@pytest.mark.parametrize("line", ["Bea, did you read the radio log?", "Bea, I read the radio log", "read the radio log", "Bea, what have you read?", "Bea, can you read my mind?", "Bea, somebody read the log before me"])
def test_talk_about_reading_is_talk(tmp_path, line):
    w, c = together(tmp_path, "radio_room", "bea")
    assert overrides.read_out(w, c, line) is None


async def test_a_hiding_place_opened_by_asking_holds_what_it_holds(tmp_path):
    w, c = together(tmp_path, "bunkroom", "cormac")
    assert overrides.opened_together(w, c, "Cormac, have you ever lifted that board?") == ""
    await typed(w, c, text="Cormac, lift the board carefully and tell me what's under it")
    assert "floorboard" in w.state.opened and "hidden_tins" in {t.id for t in actions.observe(w, c).items}


def agreed(w, c):
    leverage._mark(w, c, "emil", deal=leverage.TELL)
    assert "It is agreed" in leverage.strike(w, c, "emil", leverage.DO, leverage.TELL)[0][0]


async def test_a_favour_is_agreed_once_and_then_done_in_the_players_words(tmp_path):
    w, c = together(tmp_path, "flags", "emil")
    assert leverage.trade(w, c, "emil")
    agreed(w, c)
    judge = MockLLM(default='{"bargain": true, "offer": 1, "want": 1, "else": "", "put": 0}')

    async def says(line):
        return "".join([e.get("t", "") + e.get("notice", "") async for e in turn.play_turn(w, c, text=line, interpreter=judge, narrator=judge, speaker=judge)])
    assert "It is agreed" not in await says("Emil, go on, I'll wait here. Be quick.") and actions.stake_state(w, "runway") == "rough"
    assert "walk away from each other into the dark" in await says("Emil, I'll take the other end of the tape.")
    assert actions.stake_state(w, "runway") == "paced"


async def test_somebody_who_only_says_that_they_are_off_is_still_here(tmp_path):
    w, c = together(tmp_path, "flags", "emil")
    judge = MockLLM(default="{}")
    line = "Right, I'm off. Cormac's tin, then straight back."
    notes = await tasks.promised(w, c, "emil", line, judge, "go and get it")
    assert notes == ["Emil Sandoval stays here for now. To get somebody to do something, choose Persuade."]
    for talk in ("I'll go along with that.", "Come back tomorrow.", "I was off that day.", "I'll tell you."):
        assert not tasks.OFF.search(talk), talk
    actions.speak(w, c, "emil", "go and get it", line)
    assert "you have not gone" in npc._meaning_to(w, c, "emil")


def test_somebody_who_came_along_has_left_their_job(tmp_path):
    w, c = together(tmp_path, "mast", "cormac")
    w.commit(Event(type="favour", character=c, data={"who": "cormac", "act": "come", "until": w.state.minute + 60}))
    w.commit(Event(type="moved", character=c, data={"to": "yard", "minutes": 9}))
    assert w.state.things["cormac"].at == "yard" and "Whatever job you were at before, you have left it" in npc._meaning_to(w, c, "cormac")


async def test_filling_the_lamp_takes_the_oil_or_says_how_long_is_left(tmp_path):
    w, c = together(tmp_path, "storeroom")
    before = w.state.characters[c].light
    assert "You fill your lamp" in await typed(w, c, text="fill the lamp with the oil") and w.state.characters[c].light > before
    out = await typed(w, c, text="fill the lamp with the oil")
    assert "Your lamp will burn for another" in out and "no lamp" not in out


def test_a_price_you_are_carrying_is_only_to_be_handed_over(tmp_path):
    w, c = together(tmp_path, "old_hut", "haruto")
    log = leverage.need(w, "haruto").gift
    assert "old hut" in leverage.price(w, c, "haruto")
    w.state.things[log].at = CARRIED + c
    assert leverage.price(w, c, "haruto") == f"You have the {w.state.things[log].name} that Haruto Endo wants. Give it to Haruto Endo."


def test_what_the_player_does_before_calling_on_somebody_is_the_players_doing(tmp_path):
    w, c = together(tmp_path, "bunkroom", "cormac")
    assert overrides.opened_together(w, c, "I lift the board. Cormac, look at this.") == ""
