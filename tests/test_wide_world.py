"""SPOILERS for Station Ten. People know the world they come from, and a joke is a joke (D-084)."""

import sys
from pathlib import Path

from rpg import confront, npc, writer
from rpg.module import load_module

sys.path.insert(0, str(Path(__file__).parent))
from test_station_ten import start  # noqa: E402


def test_nobody_is_told_that_a_country_does_not_exist(tmp_path):
    w, c = start(tmp_path, "emil")
    for line in ("What about the United States of America?", "Name any continent other than Antarctica", "I miss Las Vegas"):
        told = writer.brief(w, c, f"say to Rosalind Achterberg: {line}", [], [], "rosalind", [])
        assert "says they do not know it" not in told and line in told and "typed: say to" not in told
    assert "1986" in npc.outside(w) and npc.outside(w) in npc.persona(w, c, "bea")


def test_a_made_up_neighbour_is_still_not_gone_along_with(tmp_path):
    w, c = start(tmp_path, "emil")
    assert "nobody here goes along" in writer.unknown(w, c, "I was talking to Barnaby last night")
    w.module.setting.outside = ""
    assert "says they do not know it" in writer.unknown(w, c, "I was talking to Barnaby last night")


def test_a_made_up_world_has_no_real_one_outside(tmp_path):
    assert not load_module(Path(__file__).parents[1] / "packs" / "carrick").setting.outside


def test_can_you_is_not_the_can(tmp_path):
    w, c = start(tmp_path, "emil")
    assert writer.not_here(w, c, "Can you name them?")[1] == []
    assert writer.not_here(w, c, "Who had the can on Monday?")[1] == ["can of lamp oil"]


def test_asking_for_a_name_is_not_an_attempt_to_persuade():
    assert confront.ASKS_FACT.search("say to Rosalind Achterberg: Can you name them?")
    assert not confront.ASKS_FACT.search("Can you come with me?")


def test_nobody_in_a_modern_town_is_written_stiffly():
    """The model talks as the written lines do, so three people without a single "don't" made everybody sound like a century ago."""
    import re
    m = load_module(Path(__file__).parents[1] / "packs" / "station_ten")
    stiff = re.compile(r"(?i)\b(?:(?:do|did|does|will|would|could|was|is|has|have) not\b|cannot|I am \w)")
    said = [(c.source, c.say) for c in m.clues.values() if c.source in m.people] + [(a.who, a.say) for a in m.answers]
    assert not [x for x in said if stiff.search(x[1] or "")]
