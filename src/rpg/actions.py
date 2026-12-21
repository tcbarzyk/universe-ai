"""Actions a character can take, and what they can see.

Every action is validated here and only then becomes an Event. This is the seam the
AI plugs into next: the interpreter turns free text into these calls, and the
narrator describes the resulting `Scene`. Neither one edits state directly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .save import World
from .world import CARRIED, Event, clock_text

MAX_WAIT = 24 * 60
MAX_LOOSE_FINDS = 8  # found things left lying in one place
# Backstop behind the model's judgement: things that would matter must be authored, not wished up.
NEVER_FOUND = {"coin", "coins", "money", "gold", "silver", "purse", "jewel", "gem", "ring", "key",
               "letter", "map", "deed", "charter", "sword", "dagger", "knife", "axe", "bow", "arrow"}


class ActionError(Exception):
    """The action isn't possible; the message is safe to show the player."""


class NotHere(ActionError):
    """Nothing by that name is here (it may still be an everyday thing worth finding)."""


@dataclass
class Thing:
    id: str
    name: str
    description: str


@dataclass
class Exit(Thing):
    minutes: int = 0
    aliases: tuple[str, ...] = ()


@dataclass
class Scene:
    """Exactly what a character can perceive right now. Nothing hidden belongs here."""

    time: str
    place_id: str
    place: str
    description: str
    exits: list[Exit]
    people: list[Thing]
    items: list[Thing]
    carried: list[Thing]


def observe(world: World, cid: str) -> Scene:
    m, s = world.module, world.state
    here = s.characters[cid].place
    def item(iid):
        if iid in s.found:
            return Thing(iid, s.found[iid]["name"], s.found[iid]["description"])
        return Thing(iid, m.items[iid].name, m.items[iid].description)

    return Scene(
        time=clock_text(s.minute),
        place_id=here,
        place=m.places[here].name,
        description=m.places[here].description,
        exits=[Exit(d, m.places[d].name, "", mins, tuple(m.places[d].aliases))
               for d, mins in m.exits(here).items()],
        people=[Thing(p, m.people[p].name, m.people[p].description)
                for p, at in s.people.items() if at == here],
        items=[item(i) for i, at in s.items.items() if at == here],
        carried=[item(i) for i, at in s.items.items() if at == CARRIED + cid],
    )


def match(query: str, things: list, what: str):
    """Find one thing by id, name or a word of its name. Ambiguity is an error."""
    q = re.sub(r"^(to |the |a |an |some )+", "", query.strip().lower())
    if not q:
        raise ActionError(f"Which {what}?")
    exact = [t for t in things if q in (t.id.lower(), t.name.lower(), t.name.lower().removeprefix("the "))]
    if exact:
        return exact[0]
    nick = [t for t in things if q in (a.lower() for a in getattr(t, "aliases", ()))]
    if len(nick) == 1:
        return nick[0]
    words = q.split()
    found = [t for t in things
             if all(any(w.startswith(x) for w in t.name.lower().replace(".", "").split()) or x == t.id
                    for x in words)]
    if len(found) == 1:
        return found[0]
    if found:
        raise ActionError(f"Which {what}: {', '.join(t.name for t in found)}?")
    raise NotHere(f"There's no {what} like '{query}' here.")


def join(world: World, name: str) -> str:
    """Add a character to the world. Returns the character id."""
    name = name.strip()
    if not name:
        raise ActionError("A character needs a name.")
    if any(c.name.lower() == name.lower() for c in world.state.characters.values()):
        raise ActionError(f"There is already a character called {name}.")
    cid = f"pc{len(world.state.characters) + 1}"
    world.commit(Event(type="character_joined", character=cid, data={"name": name}))
    return cid


def move(world: World, cid: str, where: str) -> Exit:
    dest = match(where, observe(world, cid).exits, "way")
    world.commit(Event(type="moved", character=cid, data={"to": dest.id, "minutes": dest.minutes}))
    return dest


def wait(world: World, cid: str, minutes: int = 60) -> None:
    if not 1 <= minutes <= MAX_WAIT:
        raise ActionError(f"You can wait between 1 and {MAX_WAIT} minutes.")
    world.commit(Event(type="waited", character=cid, data={"minutes": minutes}))


def portable(world: World, iid: str) -> bool:
    return iid in world.state.found or world.module.items[iid].portable


def names_it_exactly(what: str, thing: Thing) -> bool:
    q = what.strip().lower().removeprefix("the ")
    return q in (thing.id.lower(), thing.name.lower())


def add_found(world: World, cid: str, name: str, description: str) -> str:
    """Make an everyday thing real, lying where the character stands."""
    name, description = name.strip().lower()[:40], description.strip()[:300]
    words = set(name.replace("-", " ").split())
    if not name or not description or words & NEVER_FOUND:
        raise ActionError("You don't find anything like that just lying around.")
    here = world.state.characters[cid].place
    if sum(1 for i in world.state.found if world.state.items[i] == here) >= MAX_LOOSE_FINDS:
        raise ActionError("You've turned up enough odds and ends here already.")
    iid = f"found{len(world.state.found) + 1}"
    world.commit(Event(type="found", character=cid,
                       data={"item": iid, "name": name, "description": description}))
    return iid


def take(world: World, cid: str, what: str) -> Thing:
    scene = observe(world, cid)
    for held in scene.carried:
        if names_it_exactly(what, held):
            raise ActionError(f"You're already carrying the {held.name}.")
    thing = match(what, scene.items, "thing")
    if not portable(world, thing.id):
        raise ActionError(f"The {thing.name} isn't something you can carry off.")
    world.commit(Event(type="took", character=cid, data={"item": thing.id}))
    return thing


def drop(world: World, cid: str, what: str) -> Thing:
    thing = match(what, observe(world, cid).carried, "thing")
    world.commit(Event(type="dropped", character=cid, data={"item": thing.id}))
    return thing


def examine(world: World, cid: str, what: str) -> Thing:
    s = observe(world, cid)
    place = Thing(s.place_id, s.place, s.description)  # the place itself can be looked at
    place_words = tuple(world.module.places[s.place_id].aliases)
    if what.strip().lower().removeprefix("the ") in (s.place_id, s.place.lower(), *place_words, "here"):
        return place
    return match(what, s.people + s.items + s.carried, "person or thing")


def add_detail(world: World, cid: str, thing_id: str, text: str) -> None:
    """Remember a close-up detail so it stays true in this world."""
    world.commit(Event(type="detailed", character=cid, data={"thing": thing_id, "text": text.strip()}))
