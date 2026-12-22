"""Actions a character can take, and what they can see.

Every action is validated here and only then becomes an Event. This is the seam the
AI plugs into next: the interpreter turns free text into these calls, and the
narrator describes the resulting `Scene`. Neither one edits state directly.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

from .module import Person
from .save import World
from .world import CARRIED, Event, clock_text

MAX_WAIT = 24 * 60
MAX_CLAIMS_PER_REPLY = 2
VERDICTS = ('true', 'partly', 'disproved')
MAX_OPEN_ENDS = 12  # loose ends open per world; beyond this, new ones are dropped
PASS_ON_CHANCE = 0.6
MAX_STRANGERS = 4  # people met out of one place's crowd
MAX_LOOSE_FINDS = 8  # found things left lying in one place



class ActionError(Exception):
    """The action isn't possible; the message is safe to show the player."""


class NotHere(ActionError):
    """Nothing by that name is here (it may still be an everyday thing worth finding)."""


@dataclass
class Thing:
    id: str
    name: str
    description: str
    aliases: tuple[str, ...] = ()


@dataclass
class Exit(Thing):
    minutes: int = 0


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
    crowd: str = ""


def add_person(world: World, cid: str, sheet: dict) -> str:
    """Someone steps out of the crowd and is a permanent person from now on."""
    here = world.state.characters[cid].place
    if not world.module.places[here].crowd:
        raise ActionError("There's nobody like that here.")
    if len(world.state.improvised("person", here)) >= MAX_STRANGERS:
        raise ActionError("Nobody else here seems inclined to talk just now.")
    sheet = Person(**{**sheet, "place": here}).model_dump()  # validates
    taken = {e.name.lower() for e in world.state.things.values() if e.kind == "person"}
    if not sheet["name"].strip() or sheet["name"].lower() in taken:
        raise ActionError("You can't pick that person out.")
    pid = f"extra{len(world.state.improvised('person')) + 1}"
    world.commit(Event(type="met", character=cid, data={"person": pid, "sheet": sheet}))
    return pid


def observe(world: World, cid: str) -> Scene:
    m, s = world.module, world.state
    here = s.characters[cid].place

    def things(kind: str, at: str) -> list[Thing]:
        return [Thing(i, e.name, e.description, tuple(e.aliases)) for i, e in s.things.items()
                if e.kind == kind and e.at == at]

    return Scene(
        time=clock_text(s.minute),
        place_id=here,
        place=m.places[here].name,
        description=m.places[here].description,
        exits=[Exit(d, m.places[d].name, "", tuple(m.places[d].aliases), mins)
               for d, mins in m.exits(here).items()],
        people=things("person", here),
        items=things("item", here),
        carried=things("item", CARRIED + cid),
        crowd=m.places[here].crowd,
    )


def norm(text: str) -> str:
    """Compare names the way a person reads them: no case, punctuation, apostrophes, or plural/possessive 's'."""
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019`]", "", text.lower())).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)


def match(query: str, things: list, what: str):
    """Find one thing by id, name, alias or a word of its name. Ambiguity is an error."""
    q = re.sub(r"^(to |the |a |an |some )+", "", norm(query))
    if not q:
        raise ActionError(f"Which {what}?")
    exact = [t for t in things if q in (norm(t.id), norm(t.name), norm(t.name).removeprefix("the "))]
    if exact:
        return exact[0]
    nick = [t for t in things if q in (norm(a) for a in getattr(t, "aliases", ()))]
    if len(nick) == 1:
        return nick[0]
    words = q.split()
    found = [t for t in things
             if all(any(w.startswith(x) for w in norm(t.name).split()) or x == norm(t.id) for x in words)]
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
    partner = world.state.characters[cid].talking_to
    if partner and world.state.things[partner].at == world.state.characters[cid].place:
        remember(world, cid, partner, f"{world.state.characters[cid].name} ended your talk by walking away.")
    world.commit(Event(type="moved", character=cid, data={"to": dest.id, "minutes": dest.minutes}))
    return dest


def wait(world: World, cid: str, minutes: int = 60) -> None:
    if not 1 <= minutes <= MAX_WAIT:
        raise ActionError(f"You can wait between 1 and {MAX_WAIT} minutes.")
    world.commit(Event(type="waited", character=cid, data={"minutes": minutes}))


def portable(world: World, iid: str) -> bool:
    return world.state.things[iid].portable


def names_it_exactly(what: str, thing: Thing) -> bool:
    q = norm(what).removeprefix("the ")
    return q in (norm(thing.id), norm(thing.name))


def add_found(world: World, cid: str, name: str, description: str) -> str:
    """Make an everyday thing real, lying where the character stands."""
    name, description = name.strip().lower()[:40], description.strip()[:300]
    words = set(name.replace("-", " ").split())
    if not name or not description or words & set(world.module.setting.never_found):
        raise ActionError("You don't find anything like that just lying around.")
    here = world.state.characters[cid].place
    if len(world.state.improvised("item", here)) >= MAX_LOOSE_FINDS:
        raise ActionError("You've turned up enough odds and ends here already.")
    iid = f"found{len(world.state.improvised('item')) + 1}"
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


def is_here(world: World, cid: str, name: str) -> bool:
    """Does `name` refer to the place the character is standing in?"""
    s = observe(world, cid)
    place = world.module.places[s.place_id]
    return norm(name).removeprefix("the ") in (norm(s.place_id), norm(s.place), *map(norm, place.aliases), "here")


def examine(world: World, cid: str, what: str) -> Thing:
    s = observe(world, cid)
    place = Thing(s.place_id, s.place, s.description)  # the place itself can be looked at
    place_words = tuple(world.module.places[s.place_id].aliases)
    if norm(what).removeprefix("the ") in (norm(s.place_id), norm(s.place), *map(norm, place_words), "here"):
        return place
    return match(what, s.people + s.items + s.carried, "person or thing")


def add_detail(world: World, cid: str, thing_id: str, text: str) -> None:
    """Remember a close-up detail so it stays true in this world."""
    world.commit(Event(type="detailed", character=cid, data={"thing": thing_id, "text": text.strip()}))


def remember(world: World, cid: str, person: str, text: str) -> None:
    world.commit(Event(type="remembered", character=cid, data={"person": person, "text": text}))


def witness(world: World, cid: str, deed: str, regard: int = 0) -> list[str]:
    """Everyone present remembers what they saw, and may think better or worse of the doer."""
    seen_by = [p.id for p in observe(world, cid).people]
    for pid in seen_by:
        remember(world, cid, pid, f"You saw it: {deed}")
        if regard:
            world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": regard}))
    return seen_by


def regard_label(n: int) -> str:
    return {-3: "hostile to", -2: "angry with", -1: "wary of", 0: "undecided about",
            1: "warming to", 2: "fond of", 3: "devoted to"}[n]


def speak(world: World, cid: str, person: str, said: str, reply: str) -> None:
    """Record an exchange with someone who is here."""
    if world.state.things[person].at != world.state.characters[cid].place:
        raise ActionError("They aren't here.")
    world.commit(Event(type="spoke", character=cid,
                       data={"person": person, "said": said, "reply": reply, "minutes": 2}))


def claim(world: World, cid: str, person: str, text: str) -> bool:
    """Record something this character was told. Returns False if it was empty or already recorded."""
    text = " ".join(text.split())[:200]
    if len(text) < 12 or any(norm(s.text) == norm(text) for s in world.state.held(cid, "claim")):
        return False
    world.commit(Event(type="claimed", character=cid, data={"person": person, "text": text}))
    return True


def journal(world: World, cid: str) -> list[dict]:
    """What this character has been told, newest first. Never the truth, only what they heard."""
    s = world.state
    return [{"id": c.id, "text": c.text, "from": s.things[c.source].name, "when": clock_text(c.minute),
             "status": c.status, "note": c.note} for c in reversed(s.held(cid, "claim"))]


def verify(world: World, cid: str, claim_id: str, verdict: str, evidence: str) -> bool:
    """Settle a claim the character has heard. Settled claims stay settled."""
    claim = next((c for c in world.state.held(cid, "claim") if c.id == claim_id), None)
    evidence = " ".join(evidence.split())[:240]
    if claim is None or claim.status != "claim" or verdict not in VERDICTS or len(evidence) < 8:
        return False
    world.commit(Event(type="verified", character=cid, data={"claim": claim_id, "verdict": verdict,
                                                              "evidence": evidence}))
    return True


def disclose(world: World, cid: str, person: str, text: str) -> bool:
    """The character told someone something. It may spread; that is worked out later, once."""
    text = " ".join(text.split())[:200]
    open_ends = [e for e in world.state.loose_ends if not e.resolved]
    if len(text) < 12 or len(open_ends) >= MAX_OPEN_ENDS or any(
            e.person == person and norm(e.text) == norm(text) for e in world.state.loose_ends):
        return False
    delay = random.Random(f"{len(world.state.loose_ends)}:{person}:{text}").randint(120, 720)
    world.commit(Event(type="disclosed", character=cid, data={"person": person, "text": text, "delay": delay}))
    return True


def catch_up(world: World) -> list[tuple[str, str | None]]:
    """Work out every loose end that has fallen due. Returns (holder, recipient or None) for each."""
    s, out = world.state, []
    for end in [e for e in s.loose_ends if not e.resolved and e.due <= s.minute]:
        rng = random.Random(f"{end.id}:{end.person}:{end.due}")  # same history, same outcome
        candidates = sorted({o for t in s.statements if t.kind == "link" and end.person in t.about
                             for o in t.about if o != end.person and s.things[o].kind == "person"})
        to = rng.choice(candidates) if candidates and rng.random() < PASS_ON_CHANCE else None
        teller = s.characters[end.source].name
        text = f"{s.things[end.person].name} told you that {teller} said: {end.text}" if to else ""
        world.commit(Event(type="gossiped", character=end.source, data={"end": end.id, "to": to, "text": text}))
        out.append((end.person, to))
    return out
