"""Who was where before the story opened, written once as a table, and what each person therefore knows.

A town gives each person (and "player") a row: what they were doing, where, from when. Code works out from the rows who
was with whom, who was asleep and who was alone, so nobody has to make it up and no two people disagree by accident. A
cover story goes in the same row, beside what is true. `problems` finds holes in the table and cover stories that somebody
awake would have seen through. From the opening on, the game keeps the table itself (`WorldState.been`)."""

from __future__ import annotations

import re

from .module import WEEKDAYS, ModuleDef, Was

PLAYER = "player"
DAY = 24 * 60
ASKED = re.compile(r"(?i)\?|\b(who|why|where|when|what happened|how did|did you|have you|were you|was (?:he|she|it|anyone)|tell me|about|remember|"
                   r"last night|yesterday|this morning|alone|alibi)\b")


def minute(m: ModuleDef, at: str) -> int:
    """"Monday 22:30" on the story's clock, on which the first day starts at 0. It is the last such day before the opening."""
    day, clock = at.split()
    hours, minutes = clock.split(":")
    back = (WEEKDAYS.index(m.first_day) - WEEKDAYS.index(day)) % 7
    return int(hours) * 60 + int(minutes) - back * DAY


def rows(m: ModuleDef, who: str) -> list[tuple[int, int, Was]]:
    """(from, to, what) for the whole of their row, up to the opening."""
    row = m.past.get(who, [])
    starts = [minute(m, w.at) for w in row]
    return [(a, b, w) for a, b, w in zip(starts, [*starts[1:], m.start_minute], row)]


def _where(m: ModuleDef, place: str) -> str:
    name = m.places[place].name
    return "the " + name[4:] if name.startswith("The ") else name


def _clock(m: ModuleDef, at: int, day: bool = True) -> str:
    from .world import time_of_day
    said = time_of_day(at).replace(":00", "")
    return f"{m.day_name(at // DAY + 1)} {said}" if day else said


def _name(m: ModuleDef, who: str) -> str:
    return "{player}" if who == PLAYER else m.people[who].name


def _open(world, w: Was) -> bool:
    """Do they still give out the cover story?"""
    from . import actions
    if w.claims is None or not actions.holds(world, w.claims.when):
        return False
    return not any(w.claims.until in c.clues for c in world.state.characters.values())


def told(world, who: str) -> list[tuple[int, int, Was, bool]]:
    """Their row as they give it: (from, to, what, whether it is a cover story). One story told of several stretches is one."""
    out = []
    for a, b, w in rows(world.module, who):
        cover = _open(world, w)
        said = Was(at=w.at, place=w.claims.place, doing=w.claims.doing, state=w.claims.state) if cover else w
        if out and cover and out[-1][3] and (out[-1][2].place, out[-1][2].doing) == (said.place, said.doing):
            out[-1] = (out[-1][0], b, out[-1][2], True)
        else:
            out.append((a, b, said, cover))
    return out


def company(m: ModuleDef, who: str, a: int, b: int, place: str) -> list[tuple[str, int, int, Was]]:
    """Who else was really there in that time."""
    return [(other, max(a, x), min(b, y), w) for other in m.past if other != who for x, y, w in rows(m, other)
            if w.place == place and min(b, y) > max(a, x)]


def _with(m: ModuleDef, who: str, a: int, b: int, w: Was, cover: bool) -> str:
    if w.state == "asleep":
        return "You saw and heard nothing, and did not notice who was or was not in the other beds."
    if not w.notices:
        return "You did not notice who came and went."
    if cover:
        return "You name nobody who could bear it out."
    there: dict[str, list[int]] = {}
    for other, x, y, seen in company(m, who, a, b, w.place):
        if seen.state == "awake":
            there.setdefault(other, []).extend((x, y))
    if not there:
        return "You were alone."
    names = [_name(m, o) + ("" if min(t) <= a and max(t) >= b else f" ({_clock(m, min(t), False)} to {_clock(m, max(t), False)})")
             for o, t in there.items()]
    return f"With you: {', '.join(names)}."


def lines(world, who: str) -> list[str]:
    """What they can say of where they were, a line for each stretch."""
    m = world.module
    from . import actions
    return [actions.by_name(world, f"{_clock(m, a)} to {_clock(m, b, a // DAY != b // DAY)}: in {_where(m, w.place)}, {w.doing}. "
                                   f"{_with(m, who, a, b, w, cover)}") for a, b, w, cover in told(world, who)]


def since(world, who: str) -> list[str]:
    """Where the game itself has had them since it opened, the last few places."""
    m, s = world.module, world.state
    been = [(a, p) for a, p in s.been.get(who, []) if p in m.places]
    if who in m.cunning:  # where they went on the quiet they do not say: only what is on the day's round
        been = [(a, p) for a, p in been if (block := m.block_at(who, a)) is None or block.place == p]
    out = []
    for i, (a, p) in enumerate(been):
        end = been[i + 1][0] if i + 1 < len(been) else None
        until = f"to {_clock(m, end, a // DAY != end // DAY)}" if end is not None else "until now"
        out.append(f"{_clock(m, a)} {until}: {_where(m, p)}")
    return out[-6:]


def brief(world, who: str, text: str) -> str:
    """The table for whoever is asked, when the words ask for anything of the kind."""
    if who not in world.module.past or not ASKED.search(text):
        return ""
    name = world.state.things[who].name
    return (f"WHERE {name} WAS (\"you\" is {name}). Asked about any of these times, they answer from this, however the question is put, "
            "and add no other person, sound, sight or talk beyond this and what is written above. Those named as with them are everybody "
            "they saw. Where anybody else was at any other time they do not know:\n" + "\n".join(f"- {x}" for x in lines(world, who))
            + ("\nSince then: " + "; ".join(now) + "." if (now := since(world, who)) else ""))


def grid(m: ModuleDef, step: int = 30) -> list[list[str]]:
    """The whole table, a line for each half hour. SPOILERS."""
    if not m.past:
        return []
    out = [["", *(_name(m, w).strip("{}") for w in m.past)]]
    for t in range(min(a for w in m.past for a, _, _ in rows(m, w)), m.start_minute, step):
        cells = [next((w for a, b, w in rows(m, who) if a <= t < b), None) for who in m.past]
        out.append([_clock(m, t), *("-" if w is None else w.place + (" (asleep)" if w.state == "asleep" else "")
                                    + (f" SAYS {w.claims.place}" if w.claims else "") for w in cells)])
    return out


def _through(m: ModuleDef, a: str, b: str) -> list[str]:
    """The places somebody passes on the shortest way from one to the other."""
    ways, seen = [[a]], {a}
    while ways:
        way = ways.pop(0)
        if way[-1] == b:
            return way[1:-1]
        for to in m.exits(way[-1]):
            if to not in seen:
                seen.add(to)
                ways.append([*way, to])
    return []


def problems(m: ModuleDef) -> list[str]:
    """Holes in the table, and cover stories that somebody would have seen through."""
    if not m.past:
        return []
    found = [f"The past has no row for {who!r}: asked where they were, they would make it up."
             for who in [*m.people, PLAYER] if not m.past.get(who)]
    first = min(minute(m, row[0].at) for row in m.past.values() if row)
    for who, row in m.past.items():
        starts = [minute(m, w.at) for w in row]
        if starts and starts[0] != first:
            found.append(f"The past of {who!r} starts at {row[0].at}, later than somebody else's: there is a hole before it.")
        if starts != sorted(set(starts)) or starts and starts[-1] >= m.start_minute:
            found.append(f"The past of {who!r} is out of order, or runs on past the opening.")
    if found:
        return found
    witness = lambda who, t0, t1, place: {  # noqa: E731
        o for o, _, _, w in company(m, who, t0, t1, place) if w.state == "awake" and w.notices and o != PLAYER}
    for who in m.past:
        before = ""
        for a, b, w in rows(m, who):
            claim = w.claims
            if claim:
                breaks = m.clues[claim.until].against() if claim.until else set()
                known = {m.clues[k].source for k in breaks if k in m.clues}  # they are meant to have seen it, and there is a clue that says so
                seen = {o: f"was with them in {w.place!r}" for o in witness(who, a, b, w.place)} if w.place != claim.place else {}
                if w.place != claim.place:
                    seen |= {o: f"was in {claim.place!r} and did not see them there" for o in witness(who, a, b, claim.place)}
                if before and before != claim.place:
                    for place in _through(m, before, claim.place):
                        seen |= {o: f"was in {place!r}, which they say they walked through" for o in witness(who, a, a + 1, place)}
                found += [f"{who!r} says they were in {claim.place!r} at {w.at}, but {o!r} {how}: give {o!r} a clue that breaks the "
                          "story, or a reason not to have noticed (`notices = false`)." for o, how in sorted(seen.items()) if o not in known]
            before = claim.place if claim else w.place
    return found
