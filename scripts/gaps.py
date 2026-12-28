"""What is still unwritten in a town's voices (design/town_forms/4-voices.md). A report, not a pass or fail.

    PYTHONPATH=src uv run python scripts/gaps.py packs/marguerite
"""

import re
import sys

from rpg.module import ModuleDef, load_module

TITLES = {"mr", "mrs", "miss", "dr", "captain", "old", "young", "the"}


def _named(person, text: str) -> bool:
    names = [w for n in (person.name, *person.aliases) for w in n.lower().split() if w not in TITLES]
    return any(re.search(rf"\b{re.escape(w)}\b", text.lower()) for w in names[:1] or [person.name.lower()])


def gaps(m: ModuleDef) -> dict[str, dict[str, list[str]]]:
    out = {}
    for pid, p in m.people.items():
        said = [k if isinstance(k, str) else k.text for k in p.knows] + [p.account]
        said += [c.text for c in m.clues.values() if c.source == pid]
        text = " ".join(said)
        answered = {t for a in m.answers if a.who == pid for t in a.to}
        for c in m.clues.values():  # what would break one of their lies has its answer: they are caught
            if c.catches and (lie := m.clues.get(c.catches)) and lie.source == pid:
                answered.update(c.against())
        found = {
            "says nothing about": [q.name for k, q in m.people.items() if k != pid and not _named(q, text)],
            "no answer when shown": [k for k, c in m.clues.items()
                                     if c.source != pid and _named(p, c.text) and k not in answered],
            "missing": [f for f in ("voice", "lines", "background") if not getattr(p, f)],
        }
        out[pid] = {k: v for k, v in found.items() if v}
    return out


if __name__ == "__main__":
    town = load_module(sys.argv[1])
    found = gaps(town)
    for pid, what in found.items():
        print(town.people[pid].name)
        for label, items in what.items():
            print(f"  {label}: {', '.join(items)}")
    print(f"\n{sum(len(v) for what in found.values() for v in what.values())} empty boxes")
