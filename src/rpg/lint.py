"""Checks that a module can be played, beyond being well formed. For hand-written and generated modules alike."""

from __future__ import annotations

import re

from .module import Item, ModuleDef
from .record import PIECE

WAYS = 3  # separate sources for each conclusion, so that one missed or refused does not stall the player


# a verb of position followed by where: "hangs from", "lies in", "tucked behind". Not "made for hanging a pot"
PLACED = re.compile(r"(?i)\b(hangs?|hung|hanging|lies|lying|sits?|sitting|stands?|standing|leans?|leaning|tucked|wedged|propped)"
                    r"\s+(?:just\s+)?(on|in|from|by|behind|under|against|beside|near|inside|above|below|at)\b")


# what somebody is up to, or a mood of the moment: true when written and not for long
BUSY = re.compile(r"(?i)\b(sitting|sits|standing|stands|holding|winding|unwinding|watching|watches|bent|bending|"
                  r"hammering|mending|tying|counting|chewing|minding|minds|washes|sheltering|hugging|clutching|"
                  r"works|narrat\w+|listens|glancing|already)\b")


def _names(item: Item, text: str) -> str:
    """The name the text uses for this thing, if it does."""
    for name in (item.name, item.name.split()[-1], *item.aliases):
        if re.search(rf"(?i)\b{re.escape(name)}s?\b", text):
            return name
    return ""


CLOSED = re.compile(r"(?i)\b(corked|stoppered|lidded|cork|stopper|lid)\b")


def stale(m: ModuleDef) -> list[str]:
    """Descriptions that will turn untrue once the player does something: they say where a thing is, or name one
    that can be taken, handed over or changed."""
    found = []
    offered = {o.item for p in m.people.values() for o in p.offers}
    for k, item in m.items.items():
        movable = item.portable or k in offered
        if movable and (word := PLACED.search(item.description)):
            found.append(f"Item {k!r} says where it is ({word[0]!r}) in its description: move that to `found`.")
    for k, item in m.items.items():
        if (item.portable or k in offered) and (word := PLACED.search(item.facts)):
            found.append(f"Item {k!r} says where it is ({word[0]!r}) in its facts: use lies or found.")
    for k, item in m.items.items():
        if not item.shut and "locked" not in item.props and (word := CLOSED.search(f"{item.description} {item.facts}")):
            found.append(f"Item {k!r} is closed only in words ({word[0]!r}): set shut to loose or sealed.")
    for k, item in m.items.items():
        if item.hidden is not None and not (item.lies or item.within or any(k in o.inside for o in m.items.values())):
            found.append(f"Item {k!r} is hidden nowhere in particular: say what it lies in, on, under or behind.")
        if item.tucked and (item.hidden is None or not (item.lies or item.within)):
            found.append(f"Item {k!r} is tucked away but not hidden in anything: give it hidden, and lies or within.")
        if item.lies and (item.lies[1] == k or item.lies[1] not in m.items or m.items[item.lies[1]].place != item.place):
            found.append(f"Item {k!r} lies {item.lies[0]} {item.lies[1]!r}, which is not another item in the same place.")
        if item.place in m.places:  # where it is relative to another thing must be data, or nothing can act on it
            for i, other in m.items.items():
                if i != k and other.place == item.place and (name := _names(other, item.found)) \
                        and not (item.lies and item.lies[1] == i):
                    found.append(f"Item {k!r} is placed by {name!r} only in words: add lies = [how, {i!r}].")
    for k, place in m.places.items():
        for i, item in m.items.items():
            changes = item.portable or item.props
            if item.place == k and changes and (name := _names(item, place.description)):
                found.append(f"Place {k!r} names {name!r}, which can be taken or changed: leave it to item {i!r}.")
    for k, person in m.people.items():
        if word := BUSY.search(person.description):
            found.append(f"Person {k!r} is described by what they are doing ({word[0]!r}): a description is looks only; "
                         f"use `doing`.")
    for k, person in m.people.items():
        for i, item in m.items.items():
            if (item.place == k or any(o.item == i for o in person.offers)) and (name := _names(item, person.description)):
                found.append(f"Person {k!r} is described with {name!r}, which they can part with: use `found` on item {i!r}.")
    return found + absent(m)


WORKING = re.compile(  # "throw the lever over": a thing somebody works, so a player will try to
    r"(?i)\b(?:throw|pull|push|turn|crank|flip|press|work|open|lift|use|unscrew|unlock|undo|untie|let go|switch on|switch off|"
    r"light|ring|wind|unhook|shut|close)(?:s|es)? (?:up |down |over |back )?(?:the|a|an|its|his|her|that) "
    r"((?:[\w'-]+ ){0,2}?(?!inch|little|moment|corner|page)[\w'-]+)"
    r"(?= (?:over|down|up|back|to|on|off|out|in|into|with|by|and|from|again)\b|[.,;:'\"?!]|$)")


SMALL = {"the", "a", "an", "of", "in", "on", "at", "to", "with", "and", "old", "my", "her", "his", "s", "mr", "mrs", "miss", "dr", "over"}


def unreal(m: ModuleDef) -> list[str]:
    """What is only words: a deed done to nothing that is in the game, or a thing people are told to work, or are shown
    working, that a player who tries it will not find."""
    people = {w for p in m.people.values() for n in (p.name, *p.aliases) for w in n.lower().split()} - SMALL
    words = lambda i: {w.rstrip("s") for n in (i.name, *i.aliases) for w in re.findall(r"[a-z]+", n.lower())} - SMALL  # noqa: E731
    found = []
    for k, stake in m.stakes.items():
        for c in stake.changes:
            near = [i for i in m.items.values() if i.place == c.at or i.portable or i.place in m.people]
            near += [m.items[stake.item]] if stake.item in m.items else []
            said = set(re.findall(r"[a-z]+", c.deed.lower()))
            if not said & people and not {w.rstrip("s") for w in said} & {w for i in near for w in words(i)}:
                found.append(f"Deed {c.deed!r} names nothing that is at {c.at!r}: make what it is done to, or with, an item.")
    texts = [(f"What is told of {c.deed!r}", c.done, c.deed) for s in m.stakes.values() for c in s.changes]
    for k, p in m.people.items():
        said = [x if isinstance(x, str) else x.text for x in p.knows] + [p.private, *p.lines]
        texts += [(f"Person {k!r}", x, "") for x in said]
    texts += [(f"Clue {k!r}", c.text, "") for k, c in m.clues.items()]
    named = [*m.items.values(), *m.people.values(), *m.places.values()]
    for who, text, deed in texts:
        for got in WORKING.finditer(text):
            if not set(got[1].lower().split()) & set(deed.lower().split()) and not any(_names(x, got[1]) for x in named):
                found.append(f"{who} says {got[0]!r}, and there is no such thing: make it an item, or an alias of one.")
    return found + absent(m)


QUOTED = re.compile(r"(?<!\w)'(?:[^']|'(?=\w))*'")


def absent(m: ModuleDef) -> list[str]:
    """Scenes held after a vote the same day, telling of somebody who may be locked in by then (D-081)."""
    counts = [(day, h.minute) for h in m.happenings.values() for day in h.days if any(s.votes == "count" for s in h.stages)]
    out = []
    for hid, h in m.happenings.items():
        if not any(day == d and h.minute > at and not (at < 6 * 60 and h.minute >= 7 * 60)  # locked in before dawn, they are out by seven
                   for day in h.days for d, at in counts):
            continue
        for s in h.stages:
            if len(s.present) < 2:  # with nobody else there it is not played at all
                continue
            bare = QUOTED.sub("", PIECE.sub("", s.text))
            out += [f"Scene {hid!r} tells of {m.people[p].name}, who may be locked in: put it in {{{p}: ...}}."
                    for p in s.present if p in m.people and p != m.law and re.search(rf"\b{m.people[p].name.split()[0]}\b", bare)]
    return out


def problems(m: ModuleDef) -> list[str]:
    """What is wrong, in plain words. Empty when nothing is."""
    found = stale(m) + unreal(m)
    from . import accuse, past  # they use what uses this
    found += past.problems(m)
    found += [f"The case against {x}." for x in accuse.provable(m.cases)]
    found += [f"{x!r} names both a {a} and a {b}: they would be taken for one another."
              for a, b, ids in (("place", "person", set(m.places) & set(m.people)),
                                ("place", "thing", set(m.places) & set(m.items)),
                                ("person", "thing", set(m.people) & set(m.items))) for x in sorted(ids)]
    found += [f"Clue {k!r} is about {c.about!r}, which is not one of the town's questions."
              for k, c in m.clues.items() if c.about and c.about not in m.questions]
    found += [f"Question {k!r} appears on {q.shown!r}, which is not a clue."
              for k, q in m.questions.items() if q.shown and q.shown not in m.clues]
    found += [f"Person {k!r} seeks {p.seeks!r}, which is neither a person nor a thing here."
              for k, p in m.people.items() if p.seeks and p.seeks not in m.people and p.seeks not in m.items]
    if m.intro and m.people and not m.about_player:
        found.append("No `about_player` line: nobody would know who the player is, and would make it up.")
    found += [f"Happening {k!r} moves people away with no `parting` line: they would leave without a word."
              for k, h in m.happenings.items() if h.leaves and not h.parting]
    found += [f"Happening {k!r}, stage {i + 1}, has no `now` line saying what is going on for someone who walks in."
              for k, h in m.happenings.items() for i, st in enumerate(h.stages) if not st.now]
    shown = {(k, v) for t in m.threads if not isinstance(t, str) for k, v in t.when.items()}
    for k, v in sorted({(k, v) for e in m.endings for k, v in e.when.items() if v != m.stakes[k].initial} - shown):
        found.append(f"An ending turns on {k}={v}, which the journal can never show: add a thread with that `when`.")
    found += [f"Ending {e.title!r} has no `news`: nobody in the town would know it had happened."
              for e in m.endings if not e.news]
    abilities = {a for i in m.items.values() for a in i.abilities}
    for k, item in m.items.items():
        if item.within and (item.within not in m.items or item.hidden is None):
            found.append(f"Item {k!r} is within {item.within!r}: that must be an item, and this one kept `hidden`.")
        if item.within and "cuts" not in abilities:
            found.append(f"Item {k!r} is sewn or fixed in, and nothing has the ability to cut.")
        if item.high and not abilities & {"raises", "reaches", "hooks"} and not any(k in i.drops for i in m.items.values()):
            found.append(f"Item {k!r} is out of reach, and nothing gets a player up to it or brings it down.")
    for k, person in m.people.items():
        if person.lies and (person.lies[1] not in m.items or m.items[person.lies[1]].place != person.place
                            or not person.found):
            found.append(f"Person {k!r} is on something: it must be an item where they are, and `found` must say so.")
    found += [f"The barred way between {a!r} and {b!r} needs aliases: what the opening is called."
              for a, b, barred, names in ((*p.between, p.barred, p.aliases) for p in m.paths) if barred and not names]
    if any(c.points for c in m.clues.values()):
        named = {**{k: [p.name, *p.aliases] for k, p in m.places.items()},
                 **{k: [p.name, *p.aliases] for k, p in m.people.items()},
                 **{k: [p.name, *p.aliases] for k, p in m.items.items()}}
        for k, c in m.clues.items():
            if not c.points:
                found.append(f"Clue {k!r} does not say where to go next (`points`).")
            for x in c.points:
                if x not in named or not any(n.lower() in c.text.lower() for n in named[x]):
                    found.append(f"Clue {k!r} points to {x!r}, which its text does not name.")
    for k, h in m.happenings.items():
        for pid in {p for s in h.stages for p in s.present if p != "culprit"} & set(h.leaves) | set(h.masks):
            if any(b.place == h.at for b in m.people[pid].schedule
                   if h.minute <= b.start < h.minute + h.window) or \
                    (block := m.block_at(pid, h.minute)) and block.place == h.at:
                found.append(f"Happening {k!r} brings {pid!r} somewhere their day already has them.")
        if set(h.masks) & {line.who for s in h.stages for line in s.lines}:
            found.append(f"Happening {k!r} gives a line to someone unrecognised, which would name them.")
    if m.goal:
        visible = {p for p, place in m.places.items() if place.known}
        visible |= {i for i, item in m.items.items() if item.hidden is None and item.place in visible}
        if not m.goal.seen_in:
            found.append("Nothing in view shows what the goal is about (goal.seen_in is empty).")
        found += [f"goal.seen_in names {x!r}, which a new player cannot see." for x in m.goal.seen_in if x not in visible]

    known: set[str] = set()
    while more := {k for k, c in m.clues.items() if k not in known and set(c.needs) <= known
                   and (not c.needs_any or known & set(c.needs_any))
                   and (not c.catches or c.catches in known and c.enough([b for b in c.against() if b in known or b in m.items]))}:
        known |= more
    found += [f"Clue {k!r} can never be found: what it needs cannot be found first." for k in m.clues if k not in known]

    found += [f"{m.people[c.source].name} has no answer to {b!r}, which goes against clue {c.catches!r} but is not enough alone: "
              "write how they explain it away." for c in m.clues.values() if m.rules.confront for part in c.together for b in part
              if not any(a.who == c.source and b in a.to and not a.when for a in m.answers)]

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
    found += [f"Nothing ever stirs {k!r}: give it a matter, something in stirs, or confesses."
              for k, mv in m.moves.items() if not (mv.matter or mv.stirs or mv.confesses)]
    for mv in m.moves.values():
        for k, v in mv.sets.items():
            reach[k].add(v)
    for e in m.endings:  # an ending may not wait for what nothing brings about
        found += [f"Ending {e.title!r} waits for {k}={v}, which nothing brings about." for k, v in e.when.items()
                  if v != m.stakes[k].initial and not any(c.to == v for c in m.stakes[k].changes)
                  and not any(mv.sets.get(k) == v for mv in [*m.moves.values(), *m.needs.values(), *m.deals.values(),
                                                           *(o for h in m.happenings.values() for o in h.outcomes)])]
    dark = any(p.dark for p in m.places.values())
    if dark and not (m.rules.light and any(i.fuel for i in m.items.values())):
        found.append("There are dark places: a character needs light to start with and somewhere to get more.")
    valuable = [k for k, i in m.items.items() if i.value]
    if valuable and not any(p.buys for p in m.people.values()):
        found.append("Things have a value but nobody buys them.")
    earnable = m.rules.purse + sum(i.value for i in m.items.values())
    found += [f"Deed {c.deed!r} costs {c.cost}, more than the {earnable} there is to be had." for s in m.stakes.values()
              for c in s.changes if c.cost > earnable]
    taught = {h.clue for h in m.happenings.values()} | {x.clue for h in m.happenings.values() for x in h.masks.values()}
    found += [f"Clue {k!r} comes from a happening that does not teach it." for k, c in m.clues.items()
              if c.source in m.happenings and k not in taught]
    if m.goal and (not m.endings or m.endings[-1].when):
        found.append("The goal needs a last ending with no conditions, for when the player does nothing.")
    return found + absent(m)
