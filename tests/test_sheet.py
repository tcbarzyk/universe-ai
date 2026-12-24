"""The scene writer and a person's own prompt are filled from one sheet, so neither can know less than the other."""

import pytest

from rpg import actions, npc, writer
from rpg.world import Event

from tests.test_record import confessed


def both(w, c, pid) -> tuple[str, str]:
    w.state.characters[c].place = w.state.things[pid].at
    return npc.persona(w, c, pid), writer.brief(w, c, "hello", [], [], pid, [])


def facts(mine: npc.Sheet) -> list[str]:
    single = [mine.character, mine.want, mine.background, mine.account, mine.out, mine.ties, mine.deals, mine.thoughts,
              mine.trouble, mine.hurt, mine.meaning.strip()]
    return [x for x in [*single, *mine.samples, *mine.beliefs, *mine.revealed, *mine.stands, *mine.memories] if x]


@pytest.mark.parametrize("pid", ["odo", "tib", "reeve", "nye"])
def test_both_prompts_carry_the_whole_sheet(tmp_path, pid):
    w, c = confessed(tmp_path)
    w.commit(Event(type="regarded", character=c, data={"person": pid, "delta": 1}))
    actions.remember(w, c, pid, "Ash gave you a turnip.")
    w.commit(Event(type="told", character=c, data={"place": "square", "text": ""}))  # that moment is over
    conversation, scene = both(w, c, pid)
    for fact in facts(npc.sheet(w, c, pid)):
        assert fact in conversation, fact
        assert fact in scene, fact


def test_a_confession_reaches_both(tmp_path):
    w, c = confessed(tmp_path)
    conversation, scene = both(w, c, "odo")
    assert "no longer hide it" in conversation and "no longer hide it" in scene


def test_the_writer_is_never_given_an_unrevealed_secret(tmp_path):
    w, c = confessed(tmp_path)
    for pid, person in w.module.people.items():
        if person.private and not actions.owned_up(w, pid):
            conversation, scene = both(w, c, pid)
            assert person.private in conversation and person.private not in scene, pid


def test_speech_in_a_paragraph_of_its_own_is_still_theirs(tmp_path):
    w, c = confessed(tmp_path)
    w.state.characters[c].place = w.state.things["odo"].at
    told = ('You say, "How are you," to Father Odo.\n\nFather Odo glances at the altar.\n\n"The candles. Yes."')
    assert writer.spoken(w, c, told, "odo") == {"odo": "The candles. Yes."}
    assert writer.spoken(w, c, '"Cold, is it not?"', "odo") == {"odo": "Cold, is it not?"}
