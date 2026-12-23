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
    reach = {k: {s.initial, *s.others, *(c.to for c in s.changes)} for k, s in m.stakes.items()}
    for mv in m.moves.values():
        for k, v in mv.sets.items():
            reach[k].add(v)
    for e in m.endings:  # an ending may not wait for what nothing brings about
        found += [f"Ending {e.title!r} waits for {k}={v}, which nothing brings about." for k, v in e.when.items()
                  if v != m.stakes[k].initial and not any(c.to == v for c in m.stakes[k].changes)
                  and not any(mv.sets.get(k) == v for mv in m.moves.values())]
    dark = any(p.dark for p in m.places.values())
    if dark and not (m.rules.light and any(i.fuel for i in m.items.values())):
        found.append("There are dark places: a character needs light to start with and somewhere to get more.")
    valuable = [k for k, i in m.items.items() if i.value]
    if valuable and not any(p.buys for p in m.people.values()):
        found.append("Things have a value but nobody buys them.")
    earnable = m.rules.purse + sum(i.value for i in m.items.values())
    found += [f"Deed {c.deed!r} costs {c.cost}, more than the {earnable} there is to be had." for s in m.stakes.values()
              for c in s.changes if c.cost > earnable]
    taught = {h.clue for h in m.happenings.values()}
    found += [f"Clue {k!r} comes from a happening that does not teach it." for k, c in m.clues.items()
              if c.source in m.happenings and k not in taught]
    if m.goal and (not m.endings or m.endings[-1].when):
        found.append("The goal needs a last ending with no conditions, for when the player does nothing.")
    return found
