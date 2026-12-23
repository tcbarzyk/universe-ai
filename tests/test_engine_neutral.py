"""The engine must work for any module: its prompts may not borrow words from the pack we test with."""

import re
from pathlib import Path

from rpg import actions, agency, check, deeds, grounding, improv, needs, npc, resolve, sway, turn, verbs
from rpg.module import load_module

PACK = Path(__file__).resolve().parents[1] / "packs" / "hollin_ford"

# setting words that have crept into prompts before, on top of every townsperson's name
BORROWED = {"mill", "miller", "soldier", "soldiers", "lantern", "town", "village", "tower", "cellar", "toll", "drover",
            "knife", "straw", "smith", "harvest", "grain", "watchman", "beacon"}


def test_no_prompt_names_anything_from_the_pack():
    names = {w for p in load_module(PACK).people.values() for w in p.name.lower().split() if w not in {"old", "the"}}
    for module in (actions, agency, check, deeds, grounding, improv, needs, npc, resolve, sway, turn, verbs):
        for name, text in vars(module).items():
            if name.isupper() and isinstance(text, str):
                found = (names | BORROWED) & set(re.findall(r"[a-z]+", text.lower()))
                assert not found, f"{module.__name__}.{name} mentions {sorted(found)}"
