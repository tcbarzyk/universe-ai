"""Checks that a module can be played, beyond being well formed. For hand-written and generated modules alike."""

from __future__ import annotations

from .module import ModuleDef

WAYS = 3  # separate sources for each conclusion, so that one missed or refused does not stall the player


def problems(m: ModuleDef) -> list[str]:
    """What is wrong, in plain words. Empty when nothing is."""
    found = []
    if m.goal:
        visible = {p for p, place in m.places.items() if place.known}
        visible |= {i for i, item in m.items.items() if item.hidden is None and item.place in visible}
        if not m.goal.seen_in:
            found.append("Nothing in view shows what the goal is about (goal.seen_in is empty).")
        found += [f"goal.seen_in names {x!r}, which a new player cannot see." for x in m.goal.seen_in if x not in visible]

    known: set[str] = set()
    while more := {k for k, c in m.clues.items() if k not in known and set(c.needs) <= known
                   and (not c.needs_any or known & set(c.needs_any))}:
        known |= more
    found += [f"Clue {k!r} can never be found: what it needs cannot be found first." for k in m.clues if k not in known]

    sources: dict[str, set[str]] = {}
    for c in m.clues.values():
        if c.supports:
            sources.setdefault(c.supports, set()).add(c.source)
    found += [f"Conclusion {name!r} has only {len(s)} source(s); it needs {WAYS}."
              for name, s in sources.items() if len(s) < WAYS]
    offered = {g for item in m.items.values() for g in item.gives}
    found += [f"Nothing gives {c.needs!r}, which changing {k!r} needs." for k, s in m.stakes.items()
              for c in s.changes if c.needs and c.needs not in offered]
    taught = {h.clue for h in m.happenings.values()}
    found += [f"Clue {k!r} comes from a happening that does not teach it." for k, c in m.clues.items()
              if c.source in m.happenings and k not in taught]
    if m.goal and (not m.endings or m.endings[-1].when):
        found.append("The goal needs a last ending with no conditions, for when the player does nothing.")
    return found
