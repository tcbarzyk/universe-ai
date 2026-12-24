"""Whatever happens to someone is put where whoever speaks for them will read it."""

import re
from pathlib import Path

from rpg import actions, npc, record, sway
from rpg.module import load_module
from rpg.save import World
from rpg.world import Event

SRC = Path(__file__).resolve().parents[1] / "src" / "rpg"


def kinds() -> set[str]:
    source = (SRC / "world.py").read_text()
    found = re.findall(r'event\.type == "(\w+)"', source)
    for group in re.findall(r"event\.type in \(([^)]*)\)", source):
        found += re.findall(r'"(\w+)"', group)
    return set(found)


def test_every_kind_of_event_is_written_down_or_accounted_for():
    silent = {k for group in record.SILENT.values() for k in group.split()}
    assert kinds() - set(record.WRITERS) - silent == set()


def test_what_happens_to_someone_reaches_what_is_said_for_them(tmp_path):
    w = World.create(tmp_path / "w.world", load_module(SRC.parents[1] / "packs" / "gallow_cross"))
    c = actions.join(w, "Ash", [])
    w.commit(Event(type="intends", data={"person": "tib", "act": "confront", "target": "odo", "text": "You sold it.",
                                         "from": "Ash", "due": 610}))
    w.commit(Event(type="refused", character=c, data={"who": "bram", "what": "open the iron gate"}))
    w.commit(Event(type="resolves", data={"move": "odo_confesses", "due": 660}))
    assert "have it out with Father Odo" in " ".join(actions.stands(w, "tib"))
    assert "open the iron gate, and you would not" in " ".join(actions.stands(w, "bram"))
    assert "you will go to" in " ".join(actions.stands(w, "odo"))
    w.commit(Event(type="waited", character=c, data={"minutes": 60}))
    assert sway.moves_due(w)
    assert "did this" in " ".join(actions.stands(w, "odo"))
    assert "saw this with your own eyes" in " ".join(actions.stands(w, "reeve"))
    assert "saw this" in sway._knowledge(w, "reeve")


def confessed(tmp_path):
    """Ash has told Tib that Odo stole the silver, and Odo then owns up to selling it."""
    w = World.create(tmp_path / "w.world", load_module(SRC.parents[1] / "packs" / "gallow_cross"))
    c = actions.join(w, "Ash", [])
    w.commit(Event(type="believed", data={"person": "tib", "text": "Odo stole the silver.", "held": "believe",
                                          "about": "odo", "from": "Ash", "backing": 0, "matter": "theft"}))
    w.commit(Event(type="believed", data={"person": "tib", "text": "The gaoler snores.", "held": "believe",
                                          "about": "bram", "from": "Ash", "backing": 0, "matter": ""}))
    w.commit(Event(type="resolves", data={"move": "odo_confesses", "due": 660}))
    w.commit(Event(type="waited", character=c, data={"minutes": 60}))
    assert sway.moves_due(w)
    return w, c


def fact(w, who, start):
    return next(f for f in w.state.facts if f.who == who and f.text.startswith(start))


def test_news_ends_what_people_were_told_about_the_matter_and_nothing_else(tmp_path):
    w, _ = confessed(tmp_path)
    over = fact(w, "tib", "Odo stole")
    assert over.ended is not None and "Nothing was ever stolen" in over.ended_by
    assert (over.source, over.how) == ("Ash", "told")  # kept, with who said it
    assert fact(w, "tib", "The gaoler").ended is None
    assert fact(w, "", "Father Odo has told").how == "news"  # once, for everyone


def test_a_plan_is_over_once_it_is_carried_out(tmp_path):
    w, _ = confessed(tmp_path)
    mine = " ".join(record.lately(w.state, "odo"))
    assert "did this" in mine and "you will go to" not in mine
    assert fact(w, "odo", "You gave in").ended_by == "it was done"


def test_saying_a_thing_again_does_not_say_it_twice(tmp_path):
    w, _ = confessed(tmp_path)
    again = {"person": "bram", "text": "It will rain.", "held": "believe", "about": "", "from": "Ash", "matter": ""}
    w.commit(Event(type="believed", data=again))
    w.commit(Event(type="believed", data=again))
    assert [f.text for f in w.state.facts if f.who == "bram"].count("It will rain.") == 1


def test_facts_come_back_the_same_when_the_world_is_loaded_again(tmp_path):
    w, _ = confessed(tmp_path)
    assert World.load(tmp_path / "w.world").state.facts == w.state.facts


def test_a_confessed_secret_is_no_longer_guarded(tmp_path):
    w, c = confessed(tmp_path)
    assert "no longer hide it" in npc.persona(w, c, "odo") and "Guard your secret" not in npc.persona(w, c, "odo")
    assert "Guard your secret" in npc.persona(w, c, "aveline")


def test_nobody_is_told_they_believe_what_has_been_settled(tmp_path):
    w, _ = confessed(tmp_path)
    assert "Odo stole" not in sway.mind(w, "tib") and "The gaoler snores" in sway.mind(w, "tib")
