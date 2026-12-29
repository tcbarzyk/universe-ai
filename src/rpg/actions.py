"""Actions a character can take, and what they can see.

Every action is validated here and only then becomes an Event. This is the seam the
AI plugs into next: the interpreter turns free text into these calls, and the
narrator describes the resulting `Scene`. Neither one edits state directly.
"""

from __future__ import annotations

import heapq
import random
import re
from dataclasses import dataclass, replace

from . import creation, rules, accuse
from .module import SLOTS, Person
from . import fire
from .record import lately, pieces
from .lint import PLACED
from .save import World
from .world import CARRIED, Event, KEPT_IN, cast, clock_text, time_of_day

BARRED = 2  # a grudge this heavy and they will not have you, or deal with you
MAX_WAIT = 14 * 24 * 60
MAX_CLAIMS_PER_REPLY = 2
VERDICTS = ('true', 'partly', 'disproved')
MAX_STRANGERS = 4  # people met out of one place's crowd
MAX_LOOSE_FINDS = 8  # found things left lying in one place



class ActionError(Exception):
    """The action isn't possible; the message is safe to show the player."""


class Barred(ActionError):
    """The way is kept shut against you."""


class Unclear(ActionError):
    """Too vague to act on: the player is asked, and their next line may answer."""

    def __init__(self, message: str, query: str = ""):
        super().__init__(message)
        self.query = query


class Unbacked(ActionError):
    """It can be tried, and be seen to be tried; what is lacking only keeps it from changing anything."""


class Unargued(Unbacked):
    """Said without the knowledge to prove it: still something said, to be weighed like any other."""


class NotHere(ActionError):
    """Nothing by that name is here (it may still be an everyday thing worth finding)."""

    def __init__(self, message: str, query: str = ""):
        super().__init__(message)
        self.query = query  # what was asked for, so that a refusal can be made true


@dataclass
class Thing:
    id: str
    name: str
    description: str
    aliases: tuple[str, ...] = ()


@dataclass
class Exit(Thing):
    minutes: int = 0
    first_visit: bool = True  # set by move(): has this character not been there before?
    via: tuple[str, ...] = ()  # names of the places passed through on a longer trip
    mishaps: tuple = ()  # hazards faced on the way: (hazard text, roll, notices)
    stopped: bool = False  # the character died on the way and never arrived
    door: str = ""  # why they got no further than the doorstep
    waits: tuple[str, ...] = ()  # company who would not come in, by name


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
    offers: list = ()  # exchanges on offer here: {person, item, price}
    busy: list = ()  # ids of people here who are busy or asleep
    mystery: dict | None = None  # the question in hand, the time left and the clues found
    map: dict | None = None  # what this character knows of the world's layout
    purse: str = ""  # "12 coins", where the module has money
    light: str = ""  # how long the lamp will last, where the module has dark places
    going_on: str = ""  # an event under way here, in a line
    sky: str = ""  # a few words on a sky that matters, wherever they are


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


def known_places(world: World, cid: str) -> set[str]:
    """Places this character knows of: the module's basic local layout, plus anywhere they have been."""
    return ({i for i, p in world.module.places.items() if p.known} | set(world.state.characters[cid].visited)
            | set(world.state.heard_of.get(cid, [])))


def minutes(n: int) -> str:
    return "1 minute" if n == 1 else f"{n} minutes"


def whereabouts(world: World) -> dict[str, str]:
    return {i: e.at for i, e in world.state.things.items() if e.kind == "person"}


def sounds(world: World, cid: str, before: dict[str, str]) -> list[str]:
    """Somebody coming or going next door is heard, not seen: which way, never who."""
    here = world.state.characters[cid].place
    beside = {p for path in world.module.paths if here in path.between for p in path.between if p != here}
    known, heard = known_places(world, cid), {}
    for pid, at in whereabouts(world).items():
        was = before.get(pid, at)
        if at == was or here in (at, was):  # seen to come or go, if at all
            continue
        place, way = (at, "moving about over towards") if at in beside else (was, "moving off from")
        if place in beside:
            name = world.module.places[place].name
            name = name[0].lower() + name[1:] if name.startswith("The ") else name
            heard[place] = f"You hear someone {way} {name}." if place in known else "You hear someone moving close by."
    return list(dict.fromkeys(heard.values()))


def _places_in(world: World, text: str) -> set[str]:
    said = f" {norm(text)} "
    return {i for i, p in world.module.places.items()
            if any(f" {norm(n).removeprefix('the ')} " in said for n in (p.name, *p.aliases) if len(n) > 4)}


def hear_of_places(world: World, cid: str, text: str) -> None:
    """Being told of a place is enough to find your way there."""
    if new := _places_in(world, text) - known_places(world, cid):
        world.commit(Event(type="heard_of", character=cid, data={"places": sorted(new)}))


def map_view(world: World, cid: str) -> dict:
    """Known places by name, plus the unexplored places next to them as '?'. Nothing else is shown."""
    m, c = world.module, world.state.characters[cid]
    seen = known_places(world, cid)
    near = {n for p in seen for n in m.exits(p)} - seen
    pos = m.positions()
    nodes = [{"id": i, "name": m.places[i].name if i in seen else None, "x": pos[i][0], "y": pos[i][1],
              "state": "here" if i == c.place else "visited" if i in c.visited else "known" if i in seen else "unknown"}
             for i in m.places if (i in seen or i in near) and i in pos]  # a telephone-only place is nowhere
    shown = {n["id"] for n in nodes}
    return {"nodes": nodes, "edges": [list(p.between) for p in m.paths
                                       if p.between[0] in shown and p.between[1] in shown
                                       and (p.between[0] in seen or p.between[1] in seen)]}


def closed(world: World, cid: str, a: str, b: str) -> str:
    """Who is keeping this character from going straight from one place to the other, if anyone."""
    for path in world.module.paths:
        if path.guard and set(path.between) == {a, b} and world.state.things[path.guard].at in path.between \
                and barred(world, cid, path.guard):
            return path.guard
    return ""


def route(world: World, cid: str, goal: str) -> tuple[int, list[str]]:
    """Quickest way from where the character is to `goal`, walking only through places they know."""
    m, start = world.module, world.state.characters[cid].place
    seen = known_places(world, cid) | {start, goal, *m.exits(start)}
    best, queue = {start: (0, [])}, [(0, start, [])]
    shut: list[str] = []  # doors that turned the search back
    while queue:
        cost, here, via = heapq.heappop(queue)
        if here == goal:
            return cost, via
        for nxt, minutes in m.exits(here).items():
            if bars := _bolted(world, here, nxt):
                shut += bars
                continue
            if nxt in seen and not closed(world, cid, here, nxt) and (nxt not in best or cost + minutes < best[nxt][0]):
                best[nxt] = (cost + minutes, via + ([here] if here != start else []))
                heapq.heappush(queue, (cost + minutes, nxt, best[nxt][1]))
    if shut:
        raise ActionError(f"The way is shut: the {world.state.things[shut[0]].name} will not let you by.")
    raise ActionError("You don't know a way there.")


def _bolted(world: World, a: str, b: str) -> list[str]:
    """What stands shut between two places, so that no way can be taken through it."""
    s = world.state
    return [i for p in world.module.paths if set(p.between) == {a, b} and p.barred
            and not any(x in s.opened or x in s.broken for x in p.barred)
            and not any(s.shut.get(x) == "loose" for x in p.barred) for i in p.barred]


def walkable(world: World, a: str, b: str, opened: set[str] = frozenset()) -> bool:
    """Is there any way on foot from one place to the other that is not shut? `opened`: bars about to be got past."""
    seen, queue = {a}, [a]
    while queue:
        here = queue.pop()
        for nxt in world.module.exits(here):
            bars = set(_bolted(world, here, nxt))
            if nxt not in seen and (not bars or bars & opened):  # any one of them got past opens the way
                seen.add(nxt)
                queue.append(nxt)
    return b in seen


def _wearing(world: World, person: Thing) -> Thing:
    """What can be seen on somebody is told only while it is still on them."""
    seen = [spec.found for i, spec in world.module.items.items()
            if spec.found and spec.place == person.id and world.state.things[i].at == person.id]
    # what you have seen go into their hands, so that it can be spoken of and got back
    seen += [f"They have the {e.name} now." for i, e in world.state.things.items()
             if e.kind == "item" and e.at == person.id and i in world.state.handled and not e.slot
             and not ((spec := world.module.items.get(i)) and spec.found and spec.place == person.id)]
    return replace(person, description=" ".join([person.description, *seen])) if seen else person


def masks(world: World) -> dict:
    """People here in a scene whom the player has not yet made out: person -> how they look."""
    run = world.state.running
    if not run:
        return {}
    return {p: m for p, m in world.module.happenings[run["id"]].masks.items() if p not in world.state.unmasked}


def unmask(world: World, cid: str, named: str) -> list[str]:
    """Going up to a figure shows who it is. Returns what to tell the player."""
    hidden = masks(world)
    if not hidden or not named.strip():
        return []
    who = person_here(world, cid, named)
    if not who or who.id not in hidden:
        return []
    world.commit(Event(type="unmasked", character=cid, data={"person": who.id}))
    out = [f"Close to, you can see who it is: {world.state.things[who.id].name}."]
    clue = hidden[who.id].clue
    if clue and clue not in world.state.characters[cid].clues:
        out.append(learn(world, cid, clue))
    return out


def looks_now(world: World) -> dict[str, str]:
    """What the story has changed the look of -> how it looks now."""
    out = {}
    for k, stake in world.module.stakes.items():
        state = stake_state(world, k)
        out |= {i: looks[state] for i, looks in {stake.item: stake.looks, **stake.also}.items() if i and state in looks}
    return out


def observe(world: World, cid: str) -> Scene:
    scene = _observe(world, cid)
    if keeper := doorkeeper(world, cid):  # only the doorway, and whoever fills it
        name = world.state.things[keeper].name
        scene = replace(scene, items=[], people=[p for p in scene.people if p.id == keeper], crowd="",
                        description=f"You are on the doorstep of {scene.place}. {name} stands in the doorway.")
    return scene


def _observe(world: World, cid: str) -> Scene:
    m, s = world.module, world.state
    here = s.characters[cid].place

    looks = looks_now(world)

    def _far_side(here: str, things) -> list[Thing]:
        bars = {i for path in m.paths if here in path.between for i in path.barred}
        others = {s.things[i].at for i in bars} - {here}
        return [t for at in others for t in things("item", at) if t.id in bars]

    def told(i: str, e) -> str:
        """What it is like now, and where it lies if nobody has touched it."""
        spec = m.items.get(i) or m.people.get(i)
        base = looks.get(i) or (spec.then if getattr(spec, "then", "") and (i in s.opened or i in s.broken)
                                else f"What is left of the {e.name}." if e.kind == "item" and (i in s.broken or i in s.burnt)
                                else e.description)
        base += "".join(f" {it.shows}" for k, it in m.items.items()
                        if it.within == i and it.shows and s.things[k].hidden is not None)
        if e.kind == "person" and (how := posture(world, i)):
            return f"{base} {how}"
        link = s.placed.get(i)
        untouched = bool(spec) and e.at == spec.place and i not in s.handled and i not in s.lowered
        if spec and spec.found and untouched and link == (list(spec.lies) if spec.lies else None):
            return f"{base} {spec.found}"
        if link and link[1] in s.things and (e.kind == "item" or s.things[link[1]].at == e.at):  # the position as it is now, told from the record of it
            name = s.things[link[1]].name
            base += f" It is {link[0]} {'' if name.split()[0].lower() in ('your', 'the', 'my') else 'the '}{name}."
        return base

    def things(kind: str, at: str) -> list[Thing]:
        return [Thing(i, e.name, told(i, e).replace("{days_left}", str(days_left(world)))
                      + ("" if i in m.items and m.items[i].then else " It has been burnt." if i in s.burnt
                         else " It has been broken." if i in s.broken else " It stands open." if i in s.opened else "")
                      + (" It is alight." if i in s.alight else "")
                      + (f" It is on fire: {fire.stage(s.fires[i])}." if i in s.fires else "")
                      + (" They are hurt." if s.hurt.get(i, 0) > s.minute else ""),
                      tuple(e.aliases) + (("fire", "flames", "blaze") if i in s.fires else ()))
                for i, e in s.things.items()
                if e.kind == kind and e.at == at]

    return Scene(
        going_on=going_on(world, cid),
        time=clock_text(world.module, s.minute),
        place_id=here,
        place=m.places[here].name,
        description=" ".join(x for x in (m.places[here].description, sky(world, here)) if x),
        sky=now_.label if (now_ := _sky(world)) else "",
        exits=[Exit(d, m.places[d].name, "", tuple(m.places[d].aliases), mins)
               for d, mins in m.exits(here).items()],
        people=[Thing(p.id, (m_ := masks(world)[p.id]).name, m_.description, (*m_.aliases, "figure", "stranger"))
                if p.id in masks(world) else _at_work(world, _wearing(world, p)) for p in things("person", here)],
        items=[t for t in things("item", here) if s.things[t.id].hidden is None] + _far_side(here, things),
        carried=[t for t in things("item", CARRIED + cid) if not sealed_away(world, t.id)],
        mystery=mystery(world, cid),
        busy=[p.id for p in things("person", here) if (b := current_block(world, p.id)) and b.state != "free"],
        offers=[{"person": p.name, "item": s.things[o.item].name, "price": _price(world, o)}
                for p in things("person", here) for o in open_offers(world, p.id)
                if not barred(world, cid, p.id)],
        crowd=m.places[here].crowd,
        map=map_view(world, cid),
        purse=f"{s.characters[cid].purse} {m.rules.coin}" if m.rules.purse or m.rules.coin != "coins" else "",
        light=(f"{s.characters[cid].light} minutes" if s.characters[cid].light else "out") if m.rules.light else "",
    )


def _sky(world: World):
    return next((x for x in world.module.setting.skies if holds(world, x.when)), None)


def sky(world: World, place: str) -> str:
    """What is seen overhead from a place, or ""."""
    return now.text if world.module.places[place].sky and (now := _sky(world)) else ""


OVERHEAD = {"sky", "in", "the", "up", "above", "overhead"}  # words that go with anything seen in it


def looks_up(world: World, cid: str, what: str) -> bool:
    """Is it the sky they mean, or what a town says is in it? That changes, so it is never made up as a thing of its own."""
    said = set(norm(re.sub(r"(?i)^\s*(?:the|those|these)\s+", "", what)).split())
    if said == {"sky"}:
        return True
    if not said or not world.module.places[world.state.characters[cid].place].sky:
        return False
    here = [t for i, t in world.state.things.items() if t.at == world.state.characters[cid].place and t.kind == "item" and t.origin == "authored"]
    if any(" ".join(sorted(said)) == " ".join(sorted(norm(n).split())) for t in here for n in (t.name, *t.aliases)):
        return False
    skies = world.module.setting.skies
    named, told = (set(norm(" ".join(words)).split()) for words in ([x.label for x in skies], [f"{x.label} {x.text}" for x in skies]))
    return bool(said & (named - OVERHEAD)) and said <= told


def norm(text: str) -> str:
    """Compare names the way a person reads them: no case, punctuation, apostrophes, or plural/possessive 's'."""
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019`]", "", text.lower())).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)


def _heads(name: str) -> set[str]:
    """The words a thing is, as against those that only say which: the last, and the last before "of"."""
    words = norm(name).split()
    cut = words.index("of") if "of" in words[1:] else len(words)
    return {words[-1], words[cut - 1]} if words else set()


def match(query: str, things: list, what: str, strict: bool = False):
    """Find one thing by id, name, alias or a word of its name. Ambiguity is an error."""
    q = re.sub(r"^(to |the |a |an |some )+", "", norm(query))
    ask = {"person": "Who?", "thing": "What?"}.get(what)
    if not q:
        raise Unclear(ask or f"Which {what}?", query)
    exact = [t for t in things if q in (norm(t.id), norm(t.name), norm(t.name).removeprefix("the "))]
    if exact:
        return exact[0]
    nick = [t for t in things if q in (norm(a) for a in getattr(t, "aliases", ()))]
    if len(nick) == 1:
        return nick[0]
    inside = [t for t in things if any(f" {norm(a)} " in f" {q} " for a in getattr(t, "aliases", ()) if norm(a))]
    if len(inside) > 1:  # "log for 1953" holds "log", and the longer "log for 1953"
        longest = {t.id: max(len(norm(a)) for a in t.aliases if norm(a) and f" {norm(a)} " in f" {q} ") for t in inside}
        inside = [t for t in inside if longest[t.id] == max(longest.values())]
    if len(inside) == 1:  # "the stair to the top" contains the alias "top"
        return inside[0]
    words = q.split()
    found = [t for t in things
             if all(any(w.startswith(x) for w in norm(t.name).split()) or x == norm(t.id) for x in words)]
    only_says_which = strict and len(words) == 1 and len(found) == 1 and words[0] != norm(found[0].id) \
        and words[0].removesuffix("s") not in {h.removesuffix("s") for h in _heads(found[0].name)}
    if len(found) == 1 and not only_says_which:
        return found[0]
    if len(found) > 1:
        raise Unclear(ask or f"Which {what}: {', '.join(t.name for t in found)}?", query)
    raise NotHere(f"There's no {what} like '{query}' here.", query)


def person_here(world: World, cid: str, name: str) -> Thing | None:
    """The person those words name, if they are standing here. Stricter than match: "Wenna's key" is not Wenna."""
    q = re.sub(r"^(to |the |a |an )+", "", norm(name))
    for p in observe(world, cid).people:
        if q and (q in map(norm, (p.name, *p.aliases)) or set(q.split()) <= set(norm(p.name).split())):
            return p
    return None


def refusal(world: World, cid: str, error: ActionError) -> str:
    """Never say a thing is not here when it is lying in front of you."""
    if isinstance(error, NotHere) and error.query:
        try:
            thing = match(error.query, observe(world, cid).items, "thing")
            return f"You aren't holding the {thing.name}."
        except ActionError:
            pass
        try:
            people = observe(world, cid).people
            given = [Thing(i, e.name, e.description, tuple(e.aliases)) for p in people for i in world.state.handled
                     if (e := world.state.things.get(i)) and e.at == p.id]
            held = match(error.query, [*{t.id: t for t in (*in_hands(world, people), *given)}.values()], "thing")
            return f"{world.state.things[world.state.things[held.id].at].name} has it, and is not letting go of it."
        except ActionError:
            pass
        words = set(norm(error.query).split()) - {"a", "an", "the", "some"}
        been = world.state.characters[cid].visited
        known = [Thing(i, e.name, e.description, tuple(e.aliases)) for i, e in world.state.things.items()
                 if i in world.module.people or i in world.module.items and e.hidden is None
                 # what has never been come across is named only to someone who named it
                 and (i in world.state.handled or world.module.items[i].place in been or words <= set(norm(e.name).split()))]
        try:  # somebody or something real, just not where you are
            name = match(error.query, known, "thing").name
            if not any(name == t.name for t in (*observe(world, cid).items, *observe(world, cid).people)):
                proper = name[0].isupper()
                verb = "aren't" if not proper and re.search(r"[^s]s$", name) else "isn't"
                return f"{name if proper else 'The ' + name} {verb} here."
        except ActionError:
            pass
    return str(error)


def join(world: World, name: str, traits: list[str] | None = None, build: dict | None = None,
         background: str = "", carried: dict | None = None) -> str:
    """Add a character to the world. Returns the character id."""
    name, traits = name.strip(), list(traits or [])
    for t in traits:
        if t not in world.module.traits:
            raise ActionError(f"There is no trait {t!r}.")
    if len(set(traits)) != len(traits) or len(traits) > world.module.rules.max_traits:
        raise ActionError(f"Choose up to {world.module.rules.max_traits} different traits.")
    if not name:
        raise ActionError("A character needs a name.")
    if any(c.name.lower() == name.lower() for c in world.state.characters.values()):
        raise ActionError(f"There is already a character called {name}.")
    made = dict(build or {})
    if background and background not in world.module.backgrounds:
        raise ActionError("This town has no such background.")
    if made and (wrong := creation.check(made)):
        raise ActionError(wrong)
    data = {"name": name, "traits": traits}
    if made or background:
        data |= {"stats": creation.stats(made.get("stats")), "skills": list(made.get("skills") or []),
                 "talents": [made["talent"]] if made.get("talent") else [], "background": background,
                 "appearance": dict(made.get("appearance") or {}), "looks": creation.describe(made.get("appearance") or {}),
                 "wear": {k: " ".join(str(v).split())[:60] for k, v in (made.get("wear") or {}).items() if str(v).strip()},
                 **{k: " ".join(str(made.get(k) or "").split())[:500] for k in ("past", "aim")}}
    data |= carried or {}
    cid = f"pc{len(world.state.characters) + 1}"
    world.commit(Event(type="character_joined", character=cid, data=data))
    if world.module.opening:  # it begins in front of them, before they have typed anything
        unfold(world, cid)
    return cid


def carry_over(world: World, cid: str) -> tuple[str, dict]:
    """What goes with someone to another town: themselves, their clothes and their story. Not money or things."""
    c = world.state.characters[cid]
    return c.name, {"stats": c.stats, "skills": c.skills, "talents": c.talents, "looks": c.looks,
                    "appearance": c.appearance, "past": c.past, "aim": c.aim, "level": c.level, "advances": c.advances,
                    "wear": {slot: e.name for slot, e in outfit(world, CARRIED + cid).items()},
                    "history": [*c.history, f"Has been to {world.module.name}."]}


def outfit(world: World, holder: str) -> dict:
    """slot -> the thing there, for a character (CARRIED + id) or a person (their id)."""
    on = {e.slot: e for e in world.state.things.values() if e.slot and e.at == holder}
    return {slot: on[slot] for slot in SLOTS if slot in on}


def showing(world: World, holder: str) -> str:
    """What someone looking at them sees on them. What is under a coat does not show."""
    on = outfit(world, holder)
    for m in world.state.meetings:  # out in the snow in their shirtsleeves, say
        if m["who"] == holder and m["until"] > world.state.minute and (move := world.module.moves.get(m.get("move") or "")):
            on = {s: e for s, e in on.items() if s not in move.without}
    hidden = {"body", "neck"} if "over" in on else set()
    wears = ", ".join(e.name for s, e in on.items() if s not in hidden and not s.startswith("held"))
    holds = ", ".join(e.name for s, e in on.items() if s.startswith("held"))
    return " ".join(x for x in (f"Wearing: {wears}." if wears else "", f"Holding: {holds}." if holds else "") if x)


def appearance(world: World, cid: str) -> str:
    """What anyone looking at them can see."""
    c = world.state.characters[cid]
    looks = c.looks.rstrip(".")
    worn = showing(world, CARRIED + cid)
    return " ".join(x for x in (looks[:1].upper() + looks[1:] + "." if looks else "", worn, bare(world, cid)) if x)


def bare(world: World, cid: str) -> str:
    """What someone who dressed this morning now has nothing on. Unsaid, a model carries on seeing the clothes."""
    if not any(i.startswith(f"worn_{cid}_") for i in world.state.things):
        return ""  # never said what they wore
    on = set(outfit(world, CARRIED + cid))
    top, legs, feet = not on & {"body", "over"}, "legs" not in on and "body" not in on, "feet" not in on
    if top and legs and feet:  # a necklace or a hat is not being dressed
        rest = any(not s.startswith("held") for s in on)
        return f"{'Apart from that, they' if rest else 'They'} have no clothes on{'' if rest else ' at all'}."
    missing = [words for gone, words in ((top, "nothing on top"), (legs, "nothing on their legs"), (feet, "bare feet")) if gone]
    return f"They have {', '.join(missing)}." if missing else ""


def known_as(world: World, cid: str, pid: str) -> str:
    """How this person knows them from before, if the town says so."""
    m, c = world.module, world.state.characters[cid]
    if not m.about_player:  # saved before towns said
        back = m.backgrounds.get(c.background)
        return back.people[pid].relation if back and pid in back.people else ""
    back = m.backgrounds.get(c.background)
    tie = back.people[pid].relation if back and pid in back.people else \
        f"You had never met {c.name} before the story began." if m.strangers else ""
    return f"{m.about_player.replace('{name}', c.name)} {tie}".strip()


TRY_ON = re.compile(r"(?i)^\W*(?:i )?(?:(?:put on|wear|try on|pull on|try) (?:the |a |an |one of the |my )?(.+?)|(?:put|pull|try) (?:the |a |an |one of the |my )?(.+?) on)"
                    r"(?: for a (?:minute|bit|while|second))?\W*$")


def dress(world: World, cid: str, what: str, verb: str) -> str:
    """Put on or take off something worn, or take something in hand or put it away. One thing to a place."""
    mine, on = CARRIED + cid, outfit(world, CARRIED + cid)
    off, held = verb in ("take off", "remove", "put away"), verb in ("hold", "wield")
    thing = world.state.things.get(what)
    wanted = norm(thing.name if thing else what)
    pool = [e for e in (on.values() if off else world.state.things.values()) if e.at == mine]
    named = [i for i, e in world.state.things.items() if e in pool and e.at == mine
             and (wanted == norm(e.name) or wanted == norm(e.name).split()[-1])]
    if not named:
        raise ActionError(f"You are not {'wearing' if off else 'carrying'} any {what}.")
    found = next((i for i in named if not world.state.things[i].slot or off), named[0])
    thing = world.state.things[found]
    if off:
        world.commit(Event(type="wore", character=cid, data={"item": found, "slot": ""}))
        return f"You {'put away' if verb == 'put away' else 'take off'} the {thing.name}."
    spec = world.module.items.get(found)
    slot = "held1" if held else creation.slot_for(spec.name if spec else thing.name)
    if not slot:
        raise ActionError(f"The {thing.name} is not something you can wear.")
    if slot in ("held1", "ring1"):  # two of each: fill the free one, else swap out the first
        slot = next((s for s in (slot, slot[:-1] + "2") if s not in on), slot)
    swapped = f", taking off the {on[slot].name}" if slot in on and not held else \
        f", putting away the {on[slot].name}" if slot in on else ""
    if slot in on:
        old = next(i for i, e in world.state.things.items() if e is on[slot])
        world.commit(Event(type="wore", character=cid, data={"item": old, "slot": ""}))
    world.commit(Event(type="wore", character=cid, data={"item": found, "slot": slot}))
    return f"You {'take hold of' if held else 'put on'} the {thing.name}{swapped}."


def ready(world: World, cid: str, talent: str, key: str = "") -> bool:
    """Whether they have this talent and have not yet used it today."""
    c = world.state.characters[cid]
    return talent in c.talents and c.used.get(key or talent) != world.state.minute // 1440 + 1


def spend(world: World, cid: str, key: str) -> None:
    world.commit(Event(type="talent_used", character=cid, data={"key": key, "day": world.state.minute // 1440 + 1}))


def take_talent(world: World, cid: str, talent: str) -> str:
    c, key = world.state.characters[cid], "_".join(talent.lower().split())
    if key not in creation.TALENTS:
        raise ActionError(f"Talents: {', '.join(n for n, _ in creation.TALENTS.values())}.")
    name = creation.TALENTS[key][0]
    if key in c.talents:
        raise ActionError(f"You already have {name}.")
    if not c.advances:
        raise ActionError("You learn a talent when you go up a level.")
    if len(c.talents) >= creation.MOST_TALENTS:
        raise ActionError(f"Nobody holds more than {creation.MOST_TALENTS} talents.")
    world.commit(Event(type="learned_talent", character=cid, data={"talent": key, "cost": 1}))
    return f"You have learned {name}. {creation.TALENTS[key][1]}"


def debug(world: World, cid: str, what: str) -> str:
    """For trying things out: set the level, or take or drop any talent."""
    c, words = world.state.characters[cid], " ".join(what.lower().replace("_", " ").split())
    if found := re.fullmatch(r"level (\d+)", words):
        level = max(1, min(20, int(found[1])))
        data = {"level": level, "advances": max(0, level - 1)}
    else:
        key = words.removeprefix("talent ").replace(" ", "_")
        if key not in creation.TALENTS:
            raise ActionError("Try \"debug level 4\" or \"debug talent sharp eyes\".")
        data = {"talents": [t for t in c.talents if t != key] if key in c.talents else [*c.talents, key]}
    world.commit(Event(type="debugged", character=cid, data=data))
    c = world.state.characters[cid]
    return f"(Debug) Level {c.level}; talents: {', '.join(creation.TALENTS[t][0] for t in c.talents) or 'none'}."


def read_person(world: World, cid: str, who: str) -> str:
    """The Read them talent: whether they hold something back, never what."""
    near = [p.id for p in observe(world, cid).people] + [world.state.characters[cid].call]
    wanted = norm(who)
    pid = next((p for p in near if p and wanted in {norm(world.state.things[p].name),
                                                     *norm(world.state.things[p].name).split()}), "")
    if not pid:
        return ""
    if not ready(world, cid, "read_them", f"read:{pid}"):
        return f"You have already read {world.state.things[pid].name} as well as you can today."
    spec, c = world.module.people.get(pid), world.state.characters[cid]
    theirs = [i for i, k in world.module.clues.items() if k.source == pid]
    # where what they keep is written down as clues, having them all is having got it out of them
    holding = any(i not in c.clues for i in theirs) if theirs else \
        bool(world.state.things[pid].private) or bool(spec and spec.account)
    spend(world, cid, f"read:{pid}")
    name = world.state.things[pid].name
    return f"{name} is holding something back." if holding else f"As far as you can tell, {name} is hiding nothing."


def opening_words(world: World, cid: str) -> str:
    """The first words of the opening scene, while it is still at its start."""
    run = attending(world, cid)
    if not run or run["id"] != world.module.opening or run["stage"]:
        return ""
    return told_of(world, run["id"], world.module.happenings[run["id"]].stages[0].text)


DARK = -3  # to every roll made with nothing to see by
CAP = 2  # the most growth can add to one skill


def hour(world: World) -> str:
    """The day and time as whoever writes or speaks is told them, with whether it is light where the hour would mislead."""
    return clock_text(world.module, world.state.minute) + (f". {sun.rstrip('.')}" if (sun := world.module.setting.sun) else "")


def blind(world: World, cid: str) -> bool:
    c = world.state.characters[cid]
    return world.module.places[c.place].dark and not c.light


def fuel(world: World, cid: str, item: str) -> str:
    """Pour a found flask into the lamp. Returns what to tell the player, or ""."""
    spec = world.module.items.get(item)
    if not spec or not spec.fuel:
        return ""
    seller = next((p for p, who in world.module.people.items() if any(o.item == item for o in who.offers)), "")
    world.commit(Event(type="fuelled", character=cid, data={"item": item, "minutes": spec.fuel, "used": True,
                                                            "back": seller}))
    return f"You fill your lamp from the {spec.name}. It will burn for {world.state.characters[cid].light} minutes."


def growth(world: World, cid: str) -> list[str]:
    """Count what this character has newly achieved. Worked out from the state, so no action has to remember to."""
    m, c = world.module, world.state.characters[cid]
    if not m.rules.advances:
        return []
    reached = [f"need:{n}" for n in world.state.needs_met] + [f"stake:{s}" for s in c.done]
    reached += [f"place:{p}" for p in c.visited if m.places[p].milestone]
    reached += [f"item:{i}" for i, spec in m.items.items()
                if spec.milestone and world.state.things[i].at == CARRIED + cid]
    new = [x for x in dict.fromkeys(reached) if x not in c.marks]
    for mark in new:
        world.commit(Event(type="milestone", character=cid, data={"mark": mark}))
    level = world.state.characters[cid].level
    how = ' When you like, type "learn" and a talent, or "improve" and a skill.' if level - len(new) < 2 else ""  # said once
    return [f"You are now level {level}.{how}"] if new else []


def improve(world: World, cid: str, skill: str) -> str:
    c, name = world.state.characters[cid], skill.strip().title()
    if name not in world.module.rules.skills:
        raise ActionError(f"Choose one of: {', '.join(world.module.rules.skills).lower()}.")
    if not c.advances:
        raise ActionError("You have nothing to build on yet. Do something worth learning from.")
    if c.gains.get(name, 0) >= CAP:
        raise ActionError(f"Your {name.lower()} is as good as experience alone will make it.")
    world.commit(Event(type="improved", character=cid, data={"skill": name}))
    return f"Your {name.lower()} improves: {rules.sheet(world.module, c.traits, c.gains, c.stats, c.skills)['skills'][name]:+d}."


def sell(world: World, cid: str, what: str, to: str = "") -> str:
    scene = observe(world, cid)
    thing = match(what, scene.carried, "thing")
    buyers = [p for p in scene.people if p.id in world.module.people and world.module.people[p.id].buys]
    buyer = match(to, scene.people, "person") if to else next(iter(buyers), None)
    if buyer is None or buyer not in buyers:
        raise ActionError(f"{buyer.name} is not buying." if buyer else "Nobody here is buying.")
    if barred(world, cid, buyer.id):
        raise ActionError(f"{buyer.name} will not deal with you.")
    spec = world.module.items.get(thing.id)
    if not spec or not spec.value:
        raise ActionError(f"{buyer.name} will give nothing for the {thing.name}.")
    world.commit(Event(type="sold", character=cid, data={"item": thing.id, "person": buyer.id, "coins": spec.value}))
    return (f"{buyer.name} gives you {spec.value} {world.module.rules.coin} for the {thing.name}. "
            f"You now have {world.state.characters[cid].purse}.")


def debts(world: World, cid: str, pid: str) -> int:
    """What it would cost to square what this person says you took from them."""
    offers = {o.item: o.price for o in world.module.people[pid].offers} if pid in world.module.people else {}
    owed = 0
    for g in world.state.grudges:
        if g["who"] == pid and g["by"] == cid and g["kind"] == "theft":
            spec = world.module.items.get(g["item"])
            owed += offers.get(g["item"]) or (spec.value if spec else 0) or 1
    return owed


def condition(world: World, cid: str) -> dict:
    r, c = world.module.rules, world.state.characters[cid]
    return {"wound": c.wound, "name": r.wounds[c.wound], "penalty": r.wound_penalties[c.wound], "dead": c.dead}


def sheet(world: World, cid: str) -> dict:
    c = world.state.characters[cid]
    r = world.module.rules
    named = lambda key, table: {"id": key, "name": table[key][0], "description": table[key][1]}
    return {**rules.sheet(world.module, c.traits, c.gains, c.stats, c.skills), "condition": condition(world, cid),
            "level": c.level,
            "learnable": [named(t, creation.TALENTS) for t in creation.TALENTS if t not in c.talents] if c.advances else [],
            "talents": [named(t, creation.TALENTS) for t in c.talents],
            "looks": c.looks, "past": c.past, "aim": c.aim, "history": c.history,
            "wearing": [{"slot": SLOTS[s], "name": e.name} for s, e in outfit(world, CARRIED + cid).items()],
            "knows": back.knows if (back := world.module.backgrounds.get(c.background)) else [],
            "purse": c.purse if r.purse or r.coin != "coins" else None, "coin": r.coin,
            "light": c.light if r.light else None, "advances": c.advances,
            "rolls": [r for r in world.state.rolls if r["character"] == cid][-5:]}


def alive(world: World, cid: str) -> None:
    if world.state.characters[cid].dead:
        raise ActionError(f"{world.state.characters[cid].name} is dead. Begin again with a new character.")


def _roll(world: World, cid: str, what: str, ability: str, skill: str, difficulty: str, minutes: int) -> dict:
    alive(world, cid)
    state = world.state
    seed = f"{cid}:{state.minute}:{len(state.rolls)}:{what}"
    c = state.characters[cid]
    mine = {k: v for k, v in (("gains", c.gains), ("stats", c.stats), ("trained", c.skills)) if v}
    modifier = condition(world, cid)["penalty"] + (DARK if blind(world, cid) else 0)
    result = rules.roll(world.module, c.traits, ability, skill, difficulty, seed, modifier, **mine)
    talent = {"Persuasion": "silver_tongue", "Sneaking": "quiet_feet"}.get(skill)
    if talent and result["tier"] not in rules.TIERS[2:] and ready(world, cid, talent):
        spend(world, cid, talent)
        again = rules.roll(world.module, c.traits, ability, skill, difficulty, seed + ":again", modifier, **mine)
        result = {**max(result, again, key=lambda r: r["total"]), "again": creation.TALENTS[talent][0]}
    result.update(what=" ".join(what.split())[:120], minutes=minutes)
    world.commit(Event(type="attempted", character=cid, data=result))
    return result


def harm(world: World, cid: str, steps: int) -> list[str]:
    """Hurt the character by up to `steps` levels. Returns the notices to show, including any warning."""
    r, c = world.module.rules, world.state.characters[cid]
    new, dead = rules.settle(c.wound, steps, len(r.wounds) - 1)
    if new == c.wound and not dead:
        return []
    saved = []
    if (dead or new == len(r.wounds) - 1) and ready(world, cid, "still_breathing"):
        spend(world, cid, "still_breathing")
        new, dead = len(r.wounds) - 2, False
        saved = ["You should have gone down. You are still breathing."]
    world.commit(Event(type="harmed", character=cid, data={"from": c.wound, "to": new, "dead": dead}))
    if dead:
        return [f"{c.name} dies."]
    out = [*saved, f"You are now {r.wounds[new].lower()} ({r.wound_penalties[new]:+d} to rolls)."]
    if new == len(r.wounds) - 2:
        out.append("WARNING: you are badly hurt. One more serious injury will leave you dying.")
    elif new == len(r.wounds) - 1:
        out.append("WARNING: you are dying. Any further injury will kill you. Rest, or tend your wounds.")
    return out


def heal(world: World, cid: str, steps: int, treated: bool = False) -> bool:
    r, c = world.module.rules, world.state.characters[cid]
    new = max(0, c.wound - steps)
    if c.dead or new == c.wound:
        return False
    world.commit(Event(type="healed", character=cid, data={"from": c.wound, "to": new, "treated": treated}))
    return True


def rest(world: World, cid: str, minutes: int) -> bool:
    """Long rest mends wounds one level per `rest_minutes`, except that someone dying cannot just sleep it off."""
    r, c = world.module.rules, world.state.characters[cid]
    if c.dead or c.wound == 0 or c.wound >= len(r.wounds) - 1:
        return False
    return heal(world, cid, minutes // r.rest_minutes)


def treat(world: World, cid: str) -> tuple[dict, bool]:
    """Tend your own wounds: a Healing roll, harder the worse you are. Returns (roll, healed)."""
    r, c = world.module.rules, world.state.characters[cid]
    alive(world, cid)
    if c.wound == 0:
        raise ActionError("You have no wounds to tend.")
    if world.state.minute - c.treated_at < r.rest_minutes:
        raise ActionError("You have tended your wounds recently; give it time.")
    levels = len(r.wounds) - 1
    difficulty = "routine" if c.wound < levels - 1 else "hard" if c.wound == levels - 1 else "extreme"
    ability = rules.ability_for(world.module, "Wisdom")
    result = _roll(world, cid, "tend your wounds", ability, "Healing" if "Healing" in r.skills else "", difficulty, 30)
    steps = {"success": 1, "full success": 2}.get(result["tier"], 0)
    healed = heal(world, cid, steps, treated=True) if steps else False
    if not healed:  # a failed attempt still counts as having tried
        world.commit(Event(type="healed", character=cid, data={"from": c.wound, "to": c.wound, "treated": True}))
    return result, healed


def attempt(world: World, cid: str, what: str, ability: str, skill: str, difficulty: str,
            danger: str = "none") -> dict:
    """Try something risky. Validates the choices against the module's rules, rolls once, stores the result."""
    r = world.module.rules
    ability, skill, difficulty = ability.strip().title(), skill.strip().title(), difficulty.strip().lower()
    if ability in rules.OLDER:
        ability = rules.ability_for(world.module, ability)
    if skill in r.skills:
        ability = rules.stat_of(world.module, skill, ability)
    if ability not in r.abilities:
        raise ActionError(f"There is no ability called {ability!r}.")
    if skill and skill not in r.skills:
        skill = ""  # an unknown skill just means untrained
    if difficulty not in r.difficulties:
        difficulty = "routine"
    result = _roll(world, cid, what, ability, skill, difficulty, 5)
    result["harm"] = rules.harm_steps(danger.strip().lower(), result["tier"])
    return result


def _named_place(world: World, words: str) -> str:
    """The one place in town whose name holds every one of these words, or "". Without this "the Ashbys' cellar" was
    taken for the cellar next door, which goes by "cellar"."""
    if words in world.module.places:
        return ""  # already a place's own id
    called = [i for i, p in world.module.places.items() if any(norm(words) == norm(a) for a in p.aliases)]
    if called:
        return called[0] if len(called) == 1 else ""
    said = [w for w in norm(words).split() if w not in ("to", "the", "a", "an")]
    found = [i for i, p in world.module.places.items()
             if said and all(any(n.startswith(w) for n in norm(p.name).split()) for w in said)]
    return found[0] if len(found) == 1 else ""


def move(world: World, cid: str, where: str, slip: bool = False) -> Exit:
    """Go to a place next to you, or to any place you know of, by the quickest known way."""
    where = _named_place(world, where) or where
    try:
        dest = match(where, observe(world, cid).exits, "way")
        via: list[str] = []
    except NotHere:
        c, m = world.state.characters[cid], world.module
        known = [Thing(i, m.places[i].name, "", tuple(m.places[i].aliases)) for i in known_places(world, cid) if i != c.place]
        target = match(where, known, "way")  # raises NotHere if it isn't somewhere you know
        minutes, via = route(world, cid, target.id)
        dest = Exit(target.id, target.name, "", target.aliases, minutes)
    here = world.state.characters[cid].place
    for path in world.module.paths:  # nobody walks through a shut door, by any route
        if {here, dest.id} == set(path.between) and path.barred and not any(
                i in world.state.opened or i in world.state.broken for i in path.barred):
            if loose := next((i for i in path.barred if world.state.shut.get(i) == "loose"), ""):
                world.commit(Event(type="opened", character=cid, data={"item": loose}))  # only pushed to
                continue
            names = " and the ".join(world.state.things[i].name for i in path.barred)
            raise ActionError(f"The way is shut: the {names} will not let you by.")
    if not via and not slip and (guard := closed(world, cid, here, dest.id)):
        try:  # go round, if a way round is known
            minutes, via = route(world, cid, dest.id)
        except ActionError:
            name = world.state.things[guard].name
            raise Barred(f"{name} has the way shut and will not open it for you: "
                         f"{barred(world, cid, guard).replace('them', name)}. You could try to slip past, "
                         "or find another way round.") from None
        dest = Exit(dest.id, dest.name, "", dest.aliases, minutes)
    if cid in world.state.held_until:
        raise ActionError("You are shut in. You can wait to be let out, or try to break out.")
    keeper = world.module.places[dest.id].keeper
    door = ""
    if keeper and world.state.things[keeper].at == dest.id and (why := barred(world, cid, keeper)):
        who = world.state.things[keeper].name
        door = (f"{who} comes to the door and will not let you into {world.module.places[dest.id].name}: "
                f"{why.replace('them', who)}. You can still speak to them, or hand something over, from the doorstep.")
    partner = world.state.characters[cid].talking_to
    if partner and world.state.things[partner].at == world.state.characters[cid].place:
        remember(world, cid, partner, f"{world.state.characters[cid].name} ended your talk by walking away.")
    dest.first_visit = dest.id not in world.state.characters[cid].visited
    dest.via = tuple(world.module.places[p].name for p in via)
    crossed, mishaps = _hazards(world, cid, [world.state.characters[cid].place, *via, dest.id])
    dest.mishaps = tuple(mishaps)
    if any(n.endswith("dies.") for _, _, notes in mishaps for n in notes):
        dest.stopped = True  # they never get there
        return dest
    waits = [who for who, c in world.state.company.items() if c["with"] == cid and world.state.minute < c["until"]
             and who not in hidden_away(world)] if any(world.state.things[p].at == dest.id for p in hidden_away(world)) else []
    world.commit(Event(type="moved", character=cid, data={"to": dest.id, "minutes": dest.minutes, "via": via,
                                                          "crossed": crossed, "door": bool(door)} | ({"waits": waits} if waits else {})))
    dest.waits = tuple(world.state.things[p].name for p in waits)
    dest.door = door
    return dest


def doorkeeper(world: World, cid: str) -> str:
    """Who is holding you on their doorstep, if anyone."""
    here = world.state.characters[cid].place
    keeper = world.module.places[here].keeper
    if world.state.doors.get(cid) == here and keeper and world.state.things[keeper].at == here \
            and barred(world, cid, keeper):
        return keeper
    return ""


def _hazards(world: World, cid: str, route: list[str]) -> tuple[list[str], list[tuple]]:
    """Roll for each unfaced hazard on the route. Returns (hazards now faced, [(text, roll, notices)])."""
    crossed, mishaps = [], []
    for a, b in zip(route, route[1:]):
        h = world.module.hazard_between(a, b)
        key = "|".join(sorted((a, b)))
        if h is None or key in world.state.characters[cid].crossed or key in crossed:
            continue
        result = _roll(world, cid, h.text, h.ability, h.skill, h.difficulty, 5)
        steps = rules.harm_steps(h.danger, result["tier"])
        notes = harm(world, cid, steps) if steps else []
        mishaps.append((h.text, result, notes))
        crossed.append(key)
        if world.state.characters[cid].dead:
            break
    return crossed, mishaps


def overlooked(world: World, cid: str) -> bool:
    """Is something lying hidden here that searching the room would turn up?"""
    here = world.state.characters[cid].place
    return any(e.kind == "item" and e.at == here and e.hidden is not None and loose(world, i)
               for i, e in world.state.things.items())


def sealed_away(world: World, iid: str) -> bool:
    """Is it unseen inside something nobody has got open yet? Carrying the container does not show it."""
    return world.state.things[iid].hidden is not None and any(
        iid in spec.inside for spec in world.module.items.values())


def lying_in(world: World, cid: str, holder: str) -> list[str]:
    """Hidden things here that are in, on or under this one."""
    s = world.state
    where = s.things[holder].at if holder in s.things else s.characters[cid].place  # it may be in your hands
    return [i for i, e in s.things.items()
            if e.kind == "item" and e.at == where and e.hidden is not None
            and (s.placed.get(i, ["", ""])[1] == holder
                 or (i in world.module.items and world.module.items[i].within == holder))]


SEARCH = 10  # minutes a proper look takes
NOTHING_MORE = "There is nothing more to find."
SHUT_AWAY = {"sealed": "It is sealed tight. You would need something to break the seal.",
             "loose": "It is shut. A hand will open it.", "locked": "It is locked.",
             "breaks": "You can get no further into it without breaking it."}
LOOSE = {"behind", "beside", "against"}  # out of sight, but not in or under anything
WHOLE_ROOM = {"", "room", "the room", "this room", "area", "the area", "around", "place", "the place", "here"}


def whole_room(world: World, cid: str, what: str) -> bool:
    """Is it the room as a whole that is to be searched, and no one thing in it?"""
    s = observe(world, cid)
    names = (s.place_id, s.place, *world.module.places[s.place_id].aliases)
    return norm(what).removeprefix("the ") in {norm(n).removeprefix("the ") for n in (*WHOLE_ROOM, *names)}


def loose(world: World, iid: str) -> bool:
    """Hidden, but turned up by searching the room: not in, under or fixed into a thing, and not up out of reach."""
    spec = world.module.items.get(iid)
    if spec and (spec.tucked or spec.within or spec.high) or sealed_away(world, iid):
        return False
    link = world.state.placed.get(iid)
    return not link or link[0] in LOOSE


def search(world: World, cid: str, holder: str = "") -> list[Thing]:
    """What looking turns up, with no roll (D-058). Of the room: what lies loose out of sight. Of a thing: what is
    in, on or under it, short of what has to be got open, cut out or climbed to."""
    here, items = world.state.characters[cid].place, world.module.items
    if holder:
        found = [i for i in lying_in(world, cid, holder) if not sealed_away(world, i)
                 and not (i in items and (items[i].within or items[i].high))]
    else:
        found = [i for i, e in world.state.things.items()
                 if e.kind == "item" and e.at == here and e.hidden is not None and loose(world, i)]
    if found or not holder:  # a room takes a while to go over; a thing does only when there is something to take out
        world.commit(Event(type="revealed", character=cid, data={"items": found, "minutes": SEARCH}))
    return [Thing(i, world.state.things[i].name, world.state.things[i].description) for i in found]


def _named(found: list[Thing]) -> str:
    return f"You find: {', '.join(f.name for f in found)}."


def surroundings(world: World, cid: str) -> str:
    """The room as written, and who and what is in plain sight."""
    s = observe(world, cid)
    lines = [s.description] if not s.people else [s.description, *(f"{p.name} is here." for p in s.people)]
    if s.items:
        lines.append(f"Here: {', '.join(t.name for t in s.items)}.")
    return "\n".join(lines)


def look_round(world: World, cid: str) -> tuple[str, list[str]]:
    """Searching the room. Returns (what came of it, what it taught)."""
    found = search(world, cid)
    notes = [n for f in found for n in study(world, cid, f.id)]
    return _named(found) if found else "You find nothing lying hidden.", notes


def _still_shut(world: World, tid: str) -> str:
    """What stops a look going further into a thing, or "" if nothing does."""
    spec = world.module.items.get(tid)
    if not spec or not any(world.state.things[i].hidden is not None for i in spec.inside):
        return ""
    how = world.state.shut.get(tid) or ("locked" if "locked" in spec.props else "breaks")
    return "It is shut fast." if how == "locked" and not spec.key else SHUT_AWAY[how]  # no key, so no lock


def _had_something(world: World, tid: str) -> bool:
    spec = world.module.items.get(tid)
    return bool(spec and spec.inside) or any(c.source == tid for c in world.module.clues.values()) or any(
        i.within == tid or i.lies and i.lies[1] == tid for i in world.module.items.values())


def look_at(world: World, cid: str, thing: Thing) -> tuple[str, list[str]]:
    """A look at one person or thing, however it was asked for. Returns (what is printed, what it taught).
    Everything printed is the town's own writing: no model has a say."""
    s, tid = world.state, thing.id
    spec = world.module.items.get(tid)
    lines = [thing.description]
    if spec and spec.in_hand and (who := s.things.get(s.things[tid].at)) and who.kind == "person":
        return f"{thing.description} {who.name} has it.", []
    if spec and spec.facts and tid not in (*s.opened, *s.broken, *s.burnt, *s.alight):
        lines.append(spec.facts)
    if said := writing(world, tid):
        lines.append(said)
    if len(lines) == 1:  # what a close look told them once is still there to be seen
        lines += [c.text for k, c in world.module.clues.items() if c.source == tid and k in s.characters[cid].clues
                  and not c.played and not c.over and holds(world, c.when)]
    if tid not in s.things or s.things[tid].kind != "item":
        from . import phones  # it builds on this
        if (person := world.module.people.get(tid)) and person.known_as:  # who they are, as the journal has it
            lines.append(person.known_as)
        # looking at somebody gets nothing they would have to be asked for (D-059)
        return "\n".join(lines), phones.noted(world, cid, tid) if tid in s.things else []
    found = search(world, cid, holder=tid)
    notes = [n for f in found for n in study(world, cid, f.id)]
    notes += study(world, cid, tid)
    if up := look_from_above(world, cid, tid):
        lines.append(up)
    if found:
        lines.append(_named(found))
    if shut := _still_shut(world, tid):
        lines.append(shut)
    known = s.characters[cid].clues
    spent = all(k in known or c.catches or not holds(world, c.when) for k, c in world.module.clues.items() if c.source == tid)
    if not (found or notes or shut or up) and spent and not lying_in(world, cid, tid) and _had_something(world, tid):
        lines.append(NOTHING_MORE)
    return "\n".join(lines), notes


CLOCK_WORDS = {"dawn": 6 * 60, "morning": 8 * 60, "noon": 12 * 60, "midday": 12 * 60, "afternoon": 14 * 60,
               "evening": 18 * 60, "dusk": 19 * 60, "nightfall": 20 * 60, "night": 21 * 60, "midnight": 0}


def minutes_until(world: World, when: str) -> int | None:
    """Minutes from now to the next time the clock reads `when` ("14:30", "noon", "dusk"). None if it isn't a time."""
    text = " ".join(when.lower().replace(".", ":").split())
    if days := re.search(r"\b(\d{1,2}) days?\b", text):
        return int(days[1]) * 24 * 60 or None
    goal = world.module.goal
    if goal and re.sub(r"^(the|a) ", "", goal.deadline.lower()) in text:  # "until <what the deadline is called>"
        due = (goal.deadline_day - 1) * 24 * 60 + goal.deadline_minute
        if due > world.state.minute:
            return due - world.state.minute
    for hid in world.module.happenings:  # "until supper": when that is now set for
        if re.search(rf"\b{re.escape(hid.replace('_', ' '))}\b", text):
            days, at = slot(world, hid)
            if ahead := [due for d in days if (due := (d - 1) * 24 * 60 + at) > world.state.minute]:
                return min(ahead) - world.state.minute
    exact = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    now = world.state.minute
    for ahead in range(8) if world.module.first_day else ():  # "Saturday", "Saturday night": the next one there is
        if re.search(rf"\b{world.module.day_name(now // (24 * 60) + 1 + ahead).lower()}\b", text):
            word = next((w for w in CLOCK_WORDS if re.search(rf"\b{w}\b", text)), "morning")
            at = int(exact[1]) * 60 + int(exact[2]) if exact else CLOCK_WORDS[word]
            if (due := (now // (24 * 60) + ahead) * 24 * 60 + at) > now:
                return due - now
    if re.search(r"\b(tomorrow|next day)\b", text):  # that time on the following day, the morning if none is named
        word = next((w for w in CLOCK_WORDS if re.search(rf"\b{w}\b", text)), "morning")
        at = int(exact[1]) * 60 + int(exact[2]) if exact else CLOCK_WORDS[word]
        return 24 * 60 - world.state.minute % (24 * 60) + at
    if exact:
        target = int(exact[1]) * 60 + int(exact[2])
    else:
        word = next((w for w in CLOCK_WORDS if re.search(rf"\b{w}\b", text)), None)
        if word is None:
            return None
        target = CLOCK_WORDS[word]
    return (target - world.state.minute) % (24 * 60) or 24 * 60


def wait(world: World, cid: str, minutes: int = 60) -> int:
    if not 1 <= minutes <= MAX_WAIT:
        raise ActionError(f"You can wait between 1 and {MAX_WAIT} minutes.")
    if (start := _next_start(world, cid)) is not None:
        minutes = min(minutes, start)
    world.commit(Event(type="waited", character=cid, data={"minutes": minutes}))
    return minutes


def portable(world: World, iid: str) -> bool:
    return world.state.things[iid].portable


def names_it_exactly(what: str, thing: Thing) -> bool:
    q = norm(what).removeprefix("the ")
    return q in (norm(thing.id), norm(thing.name))


def add_found(world: World, cid: str, name: str, description: str, portable: bool = True,
              lies: tuple[str, str] | None = None, flammable: bool = False, shut: str = "", told: bool = False) -> str:
    """Make an everyday thing real, where the character stands."""
    name, description = name.strip().lower()[:40], description.strip()[:300]
    # where it is belongs in `lies`: a sentence saying so would stay after it had been moved
    kept = [x for x in re.split(r"(?<=[.!?])\s+", description) if not PLACED.search(x)]
    description = " ".join(kept) or (f"A {name}." if description else "")
    words = set(name.replace("-", " ").split())
    if not name or not description or words & set(world.module.setting.never_found):
        raise ActionError("You don't find anything like that just lying around.")
    here = world.state.characters[cid].place
    if not told and len(world.state.improvised("item", here)) >= MAX_LOOSE_FINDS:  # what they were told of is here
        raise ActionError("You've turned up enough odds and ends here already.")
    iid = f"found{len(world.state.improvised('item')) + 1}"
    world.commit(Event(type="found", character=cid,
                       data={"item": iid, "name": name, "description": description, "portable": portable,
                             "lies": list(lies) if lies else None, "flammable": flammable,
                             "shut": shut if shut in CLOSED else ""}))
    return iid


def posture(world: World, pid: str) -> str:
    """What somebody is on, or what they were on and are not now. Told from the record, never from their description."""
    s, spec = world.state, world.module.people.get(pid)
    if not spec or not spec.lies:
        return ""
    if s.placed.get(pid) == list(spec.lies) and s.things[pid].at == spec.place:
        return spec.found
    return f"Not {spec.lies[0]} the {s.things[spec.lies[1]].name} now."


def stowed_high(world: World, cid: str, holder: str, hidden: bool = False) -> list[str]:
    """What is up in or on this thing, here: only what is still unseen, if `hidden`."""
    s, here = world.state, world.state.characters[cid].place
    return [k for k, i in world.module.items.items()
            if i.high and i.lies and i.lies[1] == holder and s.things[k].at == here
            and (not hidden or s.things[k].hidden is not None)]


def look_from_above(world: World, cid: str, holder: str) -> str:
    """Up on something, a look finds what is up there: no separate search is wanted."""
    if not (raised(world, cid) and (up := stowed_high(world, cid, holder, hidden=True))):
        return ""
    world.commit(Event(type="revealed", character=cid, data={"items": up, "minutes": 0}))
    return "From up here you can see: " + ", ".join(world.state.things[i].name for i in up) + "."


def raised(world: World, cid: str) -> bool:
    """Is this character up on something that gets them to what is high?"""
    s = world.state
    link = s.placed.get(cid)
    spec = world.module.items.get(link[1]) if link and link[0] == "on" else None
    return bool(spec and "raises" in spec.abilities and link[1] not in s.broken
                and s.things[link[1]].at == s.characters[cid].place)


def take(world: World, cid: str, what: str) -> Thing:
    scene = observe(world, cid)
    for held in scene.carried:
        if names_it_exactly(what, held):
            raise ActionError(f"You're already carrying the {held.name}.")
    thing = match(what, scene.items, "thing")
    if not portable(world, thing.id):
        raise ActionError(f"The {thing.name} isn't something you can carry off.")
    if (spec := world.module.items.get(thing.id)) and spec.high and thing.id not in world.state.lowered \
            and not raised(world, cid):
        raise ActionError(f"The {thing.name} is out of your reach: you would need something to stand on, or something long to get it with.")
    world.commit(Event(type="took", character=cid, data={"item": thing.id}))
    return thing


def _price(world: World, o) -> str:
    if o.wants == "coin":
        return f"{o.price} {world.module.rules.coin}"
    if o.wants == "work":
        return f"{o.minutes // 60} hours of work" if o.minutes >= 120 else f"{o.minutes} minutes of work"
    return f"the {world.module.items[o.wants].name}"


def open_offers(world: World, pid: str) -> list:
    """The person's exchanges that have not been taken up yet."""
    return [o for o in world.module.people[pid].offers if world.state.things[o.item].at == pid] \
        if pid in world.module.people else []


def offer_lines(world: World, pid: str) -> list[str]:
    """For a person's own instructions. Money is left out: the game shows prices, and models make them up."""
    return [world.state.things[o.item].name + ("" if o.wants == "coin" else f" for {_price(world, o)}")
            for o in open_offers(world, pid)]


def trade(world: World, cid: str, what: str) -> tuple[Thing, str, str]:
    """Take up an offer from someone here. Returns (item, person name, what it cost)."""
    scene = observe(world, cid)
    c = world.state.characters[cid]
    options = [(p.id, o) for p in scene.people for o in open_offers(world, p.id)]
    if not options:
        raise ActionError("Nobody here has anything to trade.")
    willing = [(p, o) for p, o in options
               if not barred(world, cid, p)]
    if not willing:
        raise ActionError(f"{world.state.things[options[0][0]].name} will not deal with you.")
    options = willing
    item = match(what, [Thing(o.item, world.state.things[o.item].name, "") for _, o in options], "thing")
    pid, offer = next((p, o) for p, o in options if o.item == item.id)
    pay, coins = "", 0
    if offer.wants == "coin":
        if c.purse < offer.price:
            raise ActionError(f"{world.state.things[pid].name} wants {_price(world, offer)}, and you have {c.purse}.")
        pay, coins, gave = _price(world, offer), offer.price, None
    elif offer.wants == "work":
        if condition(world, cid)["wound"] >= 3:
            raise ActionError("You are in no state to work.")
        pay = f"{offer.minutes // 60} hours of work"
        gave = None
    else:
        have = next((t for t in scene.carried if t.id == offer.wants), None)
        if have is None:
            raise ActionError(f"{world.state.things[pid].name} wants {_price(world, offer)} for that, and you don't have it.")
        pay, gave = f"the {have.name}", offer.wants
    spec = world.module.items[offer.item]
    world.commit(Event(type="traded", character=cid, data={
        "item": offer.item, "person": pid, "gave": gave, "coins": coins, "kept": bool(spec.fuel),
        "minutes": offer.minutes if offer.wants == "work" else 0}))
    if spec.fuel:
        world.commit(Event(type="fuelled", character=cid, data={"item": offer.item, "minutes": spec.fuel}))
    return item, world.state.things[pid].name, pay


def drop(world: World, cid: str, what: str) -> Thing:
    thing = match(what, observe(world, cid).carried, "thing")
    world.commit(Event(type="dropped", character=cid, data={"item": thing.id}))
    return thing


def is_here(world: World, cid: str, name: str) -> bool:
    """Does `name` refer to the place the character is standing in?"""
    s = observe(world, cid)
    place = world.module.places[s.place_id]
    return norm(name).removeprefix("the ") in (norm(s.place_id), norm(s.place), *map(norm, place.aliases), "here")


# never conjured just because a sentence named one: they are worth something, or stories turn on them
GUARDED = {"key", "coin", "coins", "money", "purse", "gold", "silver", "jewel", "knife", "sword", "letter", "book", "map"}


def mentioned(world: World, cid: str, what: str) -> str:
    """The sentence that told the player of such a thing here (a description, or what was just narrated), else ""."""
    words = norm(what).removeprefix("the ").split()
    if not words or GUARDED & set(words):
        return ""
    named = [n for p in world.module.people.values() for n in (p.name, *p.aliases)]
    named += [n for p in world.module.places.values() for n in (p.name, *p.aliases)]
    if " ".join(words) in (norm(n).removeprefix("the ") for n in named):
        return ""  # a person or a place, not a thing
    scene = observe(world, cid)
    here = world.state.characters[cid].place
    texts = [scene.description, *(t.description for t in scene.items + scene.people + scene.carried),
             *(said for place, said in world.state.told.get(cid, []) if place == here)]
    wanted = re.compile(rf"(?i)\b{re.escape(words[-1].rstrip('s'))}s?\b")
    return next((line.strip() for text in texts for line in re.split(r"(?<=[.!?])\s+", text) if wanted.search(line)), "")


def exists(world: World, what: str) -> bool:
    """Is this the name of something already in the world, wherever it is? Then no second one gets made."""
    q = norm(what).removeprefix("the ")
    return any(q in (norm(n) for n in (i.name, *i.aliases)) for i in world.module.items.values())


def hides(world: World, cid: str, what: str) -> bool:
    """Is there an unfound hidden thing here that this name would refer to?"""
    here = world.state.characters[cid].place
    hidden = [Thing(i, e.name, e.description) for i, e in world.state.things.items()
              if e.kind == "item" and e.at == here and e.hidden is not None]
    try:
        match(what, hidden, "thing")
        return True
    except ActionError:
        return False


def writing(world: World, iid: str) -> str:
    spec = world.module.items.get(iid)
    return f"It reads: \u201c{spec.writing}\u201d" if spec and spec.writing else ""


def in_hands(world: World, people: list[Thing]) -> list[Thing]:
    """What those people are holding where anyone can see it."""
    held = [i for i, spec in world.module.items.items() if spec.in_hand]
    return [Thing(i, e.name, e.description, tuple(e.aliases)) for p in people for i in held if (e := world.state.things[i]).at == p.id]


def examine(world: World, cid: str, what: str) -> Thing:
    s = observe(world, cid)
    place = Thing(s.place_id, s.place, s.description)  # the place itself can be looked at
    place_words = tuple(world.module.places[s.place_id].aliases)
    said = re.sub(r"^(?:the|a|an) ", "", what.strip().lower())
    if one := next((i for i in s.items if i.name.lower() == said != place.name.lower().removeprefix("the ")), None):
        return one  # the "marker flag" that stands at the marker flags
    if norm(what).removeprefix("the ") in (norm(s.place_id), norm(s.place), *map(norm, place_words), "here"):
        return place
    found = match(what, in_hands(world, s.people) + s.people + s.items + s.carried, "person or thing",
                  strict=True)  # to look at "the sea" is not to look at the sea strainer
    if found in s.people and (on := showing(world, found.id)):  # outfits are told on a close look, not in every line
        return replace(found, description=f"{found.description} {on}")
    return found


KNOWN_CHARS = 900


# how a thing without a lock is closed, said so that nobody takes a cork for a padlock
CLOSED = {"loose": "It is closed only loosely: a hand will open it.",
          "sealed": "It is sealed tight: hands alone will not open it."}


def facts(world: World, tid: str, close: bool = False) -> str:
    """What is true of a thing or place, while it is whole and shut, beyond what is printed: the author's facts and what has since been said of it
    close up. Every model that has to say or judge something about it reads this, so that they agree."""
    s = world.state
    if tid in looks_now(world) or tid in s.broken or tid in s.opened or tid in s.alight or tid in s.fires:  # written of it whole and shut: no longer true
        return ""
    spec = world.module.items.get(tid) or world.module.places.get(tid)
    shown = e.description if (e := world.state.things.get(tid)) else getattr(spec, "description", "")
    said = [d for d in world.state.details(tid)[-2:] if d not in shown]
    closed = CLOSED.get(s.shut.get(tid, ""), "")
    learned = {k for c in s.characters.values() for k in c.clues}  # until it is looked at, only what is done to it brings it up
    now = [c.text for k, c in world.module.clues.items() if (close or k in learned) and c.source == tid and c.when and not c.played and holds(world, c.when)
           and tid in world.module.items]
    text = " ".join(t.strip() for t in [closed] + ([spec.facts] if spec else []) + now + said if t)
    if len(text) <= KNOWN_CHARS:
        return text
    cut = text[:KNOWN_CHARS]
    return cut[:max(cut.rfind(mark) for mark in ".!?") + 1] or cut


def known(world: World, thing: Thing, close: bool = False) -> str:
    return f"{thing.description} {facts(world, thing.id, close)}".strip()


def add_detail(world: World, cid: str, thing_id: str, text: str) -> None:
    """Remember a close-up detail so it stays true in this world."""
    world.commit(Event(type="detailed", character=cid, data={"thing": thing_id, "text": text.strip()}))


def remember(world: World, cid: str, person: str, text: str, said: str = "", reply: str = "") -> None:
    """`said` and `reply` when it was something the player said or put to them and what they answered: it is part of the
    conversation between the two, wherever it was had."""
    world.commit(Event(type="remembered", character=cid, data={
        "person": person, "text": text, **({"said": said, "reply": reply} if reply else {})}))


HEARD_WORDS = 120  # what a bystander keeps of any one thing said, so a question and its answer both fit


def overhear(world: World, cid: str, parts: list[tuple[str, str, str]], but: tuple = (), weighty: bool = False) -> None:
    """The one rule for anything said aloud: everyone in the room keeps who said what. `parts` is (who is speaking,
    how to put it, their words); `but` are those who are writing down their own side of it. `weighty` is for when
    somebody was pressed, and is kept ahead of small talk."""
    for p in observe(world, cid).people:
        heard = " ".join(f'{label}: "{" ".join(words.split())[:HEARD_WORDS]}"'
                         for who, label, words in parts if who != p.id and words.strip())
        own = " ".join(" ".join(words.split())[:HEARD_WORDS] for who, _, words in parts if who == p.id)
        if p.id not in but and heard:
            world.commit(Event(type="remembered", character=cid, data={
                "person": p.id, "text": heard + (f' You said: "{own}"' if own else ""),
                **({"weighty": True} if weighty else {})}))


def witness(world: World, cid: str, deed: str, regard: int = 0, tell: bool = False) -> list[str]:
    """Everyone present remembers what they saw, and may think better or worse of the doer. `tell`: worth repeating."""
    seen_by = [p.id for p in observe(world, cid).people]
    for pid in seen_by:
        remember(world, cid, pid, f"You saw it: {deed}")
        if regard:
            world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": regard}))
    if tell and seen_by:
        world.commit(Event(type="word_out", character=cid, data={"text": deed, "holders": seen_by}))
    return seen_by


def barred(world: World, cid: str, pid: str) -> str:
    """Why this person will have nothing to do with you, or ""."""
    against = [g for g in world.state.grudges if g["who"] == pid and g["by"] == cid]
    if sum(g["weight"] for g in against) >= BARRED:
        return f"you {max(against, key=lambda g: g['weight'])['what']}"
    if pid in world.state.forgiven.get(cid, []):  # someone who has forgiven you does not go by the talk
        return ""
    return "you have an outlaw's name in this town" if world.state.standing.get(cid, 0) >= 8 else ""


def regard_label(n: int) -> str:
    return {-3: "hostile to", -2: "angry with", -1: "wary of", 0: "undecided about",
            1: "warming to", 2: "fond of", 3: "devoted to"}[n]


OPENING = 30  # minutes the thing they were busy with as the story opened goes on for, if nothing stirs them


def opening_activity(world: World, pid: str) -> str:
    s, spec = world.state, world.module.people.get(pid)
    if (not spec or not spec.doing or s.things[pid].at != spec.place or pid in s.why or lately(s, pid)
            or s.minute - world.module.start_minute >= OPENING):
        return ""
    return spec.doing


def why_here(world: World, pid: str) -> str:
    """What someone with no scheduled task is doing where they are, or why they are there. Every way of moving a person
    records a reason, and their own place is a reason by itself."""
    s, spec = world.state, world.module.people.get(pid)
    if pid not in s.things or not (here := s.things[pid].at):
        return ""
    place, why = s.why.get(pid, ("", ""))
    if s.running and here == world.module.happenings[s.running["id"]].at and pid in seated_in(world, s.running):
        return "You are here for what is going on around you now."
    if place == here and why:
        errand = s.errands.get(pid)
        if errand and errand[0] == here and s.minute < errand[1]:
            return f"You are here {why}."
        return f"You came here {why}. You have not left yet."
    if spec and here == spec.place:
        if doing := opening_activity(world, pid):
            return f"Right now you are {doing}."
        return f"You are {spec.post or 'where you are usually to be found'}."
    return ""


PRONOUNS = {"he": ("him", "his", "himself"), "she": ("her", "her", "herself"), "they": ("them", "their", "themselves")}


def seen_doing(world: World, pid: str, doing: str) -> str:
    """What a pack tells a person they are doing ("pouring your tea"), as somebody looking on would put it."""
    persona = getattr(world.module.people.get(pid), "persona", "")
    found = re.search(r"\b(he|she|they)/(?:him|her|them)\b", persona, re.I)
    them, their, themselves = PRONOUNS[found[1].lower() if found else "they"]
    subject = {"him": "he", "her": "she", "them": "they"}[them]
    doing = re.sub(r"\byou have\b", f"{subject} {'have' if subject == 'they' else 'has'}", doing)
    for word, other in (("yourself", themselves), ("your", their), ("you", them)):
        doing = re.sub(rf"\b{word}\b", other, doing)
    return doing


def _at_work(world: World, person: Thing) -> Thing:
    block = current_block(world, person.id)
    doing = block.doing if block else opening_activity(world, person.id)
    return replace(person, description=f"{person.description} Right now: {seen_doing(world, person.id, doing)}.") if doing else person


def stake_state(world: World, stake: str) -> str:
    spec, (state, since) = world.module.stakes[stake], world.state.stakes[stake]
    lapsed = spec.lasts and world.state.minute - since > spec.lasts and not world.state.running  # not mid-scene
    return spec.initial if lapsed else state


ASIDE = "\x1f"  # in a fact: what follows is for whoever writes the moment up, never for the player


def printed(facts: list[str]) -> str:
    """The facts as the player may read them."""
    return " ".join(said for f in facts if (said := f.split(ASIDE)[0].strip()))


def briefed(facts: list[str]) -> str:
    """The facts as a model is given them."""
    return " ".join(f.replace(ASIDE, " ").strip() for f in facts)


def _possible(world: World, cid: str) -> list:
    here, running = world.state.characters[cid].place, world.state.running
    return [(k, c) for k, s in world.module.stakes.items() for c in s.changes
            if c.to != stake_state(world, k) and holds(world, c.when) and not accuse.decides(world, k, c.to)
            and (c.at == here and (not c.during or running and running["id"] == c.during)
                 or told_early(world, cid, k, c) or put_to(world, cid, c))]


def put_to(world: World, cid: str, c) -> bool:
    """Something said to people, who need only be in front of you, wherever that is."""
    here = world.state.characters[cid].place
    return c.spoken and bool(c.present) and all(world.state.things[p].at == here for p in c.present)


def told_early(world: World, cid: str, stake: str, c) -> bool:
    """An answer somebody is waiting for can be given to them before the appointment, wherever they are. Only once."""
    h = world.module.happenings.get(c.during)
    if not h or not h.early or h.closes != stake or world.state.ending is not None:
        return False
    if world.state.running and world.state.running["id"] == c.during:
        return False  # the appointment itself: it is given there in the usual way
    return (world.state.things[h.early].at == world.state.characters[cid].place
            and stake_state(world, stake) == world.module.stakes[stake].initial)


def ways(world: World) -> str:
    """How places join, so that nobody has to make up a way anywhere."""
    s, m, out = world.state, world.module, []
    for p in m.paths:
        a, b = (m.places[x].name for x in p.between)
        if p.barred and not {*p.barred} & {*s.opened, *s.broken}:
            out.append(f"{a} - {b}: ONLY through the {' or the '.join(s.things[i].name for i in p.barred)}, still shut")
        else:
            out.append(f"{a} - {b}")
    return "; ".join(out)


def _unheard(world: World) -> list:
    """Moves only just made, out of the player's sight: nobody speaks of them until word has gone round."""
    return [world.module.moves[x["move"]] for x in world.state.meetings
            if x.get("move") and not x["beat"] and x["until"] > world.state.minute]


def by_name(world: World, text: str) -> str:
    """A town's words about the player, whose name it cannot know: {player}."""
    return text if "{player}" not in text else text.replace("{player}", next(iter(world.state.characters.values())).name
                                                            if world.state.characters else "the newcomer")


def common_talk(world: World) -> list[str]:
    """What everyone has heard of, as things stand now."""
    secret = {k for move in _unheard(world) for k in move.sets}
    return [by_name(world, t if isinstance(t, str) else t.text) for t in world.module.threads
            if isinstance(t, str) or still_so(world, t) and not secret & set(t.when)]


def news(world: World) -> str:
    """What has happened since the story opened, as far as anyone has heard."""
    out = world.state.news
    for move in _unheard(world):
        out = out.replace(move.news, "") if move.news else out
    return out.strip()


def _caught_at(world: World, pid: str) -> int:
    """When they were last caught out: what they had said before then is no longer theirs to keep up."""
    caught = (e for e in reversed(world.history()) if e.type == "caught_out" and e.data["person"] == pid)
    last = next(caught, None)
    if not last:
        return -1
    seen = [s.minute for c in world.state.characters for s in world.state.held(c, "claim") if s.source == pid]
    return last.data.get("minute", max(seen, default=-1))


def stands(world: World, pid: str) -> list[str]:
    """What is so for this person because of what has happened. It overrides what was written beforehand."""
    person, s = world.module.people.get(pid), world.state
    out = [w.text for w in world.module.weighs if s.minute >= w.from_minute and holds(world, w.when) and (not w.who or pid in w.who)]
    out += [person.shaken.strip()] if person and person.shaken and s.ending is None else []
    out += [by_name(world, k.text) for k in (person.knows if person else []) if not isinstance(k, str) and still_so(world, k)]
    if world.module.rules.records_claims:
        dropped = _caught_at(world, pid)
        for key, c in s.characters.items():
            out += [f"You have said this to {c.name} yourself, and you stand by it: {x.text}"
                    for x in s.held(key, "claim")[-12:] if x.source == pid and x.status == "claim" and x.minute > dropped]
    for tie in world.module.links:  # someone close to them, in the same room
        other = tie.b if tie.a == pid else tie.a if tie.b == pid else ""
        if other in s.things and pid in s.things and s.things[pid].at and s.things[other].at == s.things[pid].at:
            out.append(f"{s.things[other].name} is here with you now, face to face: nothing stands between you.")
    for c in s.characters.values():  # what they have admitted or told stays told
        lies = {k for k in c.clues if any(o.catches == k for o in world.module.clues.values())}
        mine = [(k, x) for k, x in world.module.clues.items() if x.source == pid and k in c.clues and k not in c.caught]
        # a cover story is held word for word, so that it does not drift; what is true is only named, because what
        # is shown in full every turn gets said every turn
        if any(case.to == pid for case in accuse.decided(world)):  # named in front of everybody: nobody goes on with a story after that
            if mine:
                out.append(f"Before you were named you told {c.name} this. Keep up none of it that does not fit with what is known "
                           f"of you now, and say so plainly if it comes up: {' '.join(x.say or x.text for _, x in mine)}")
            mine = []
        out += [f"You have told {c.name} this, and stand by it if it comes up, without bringing it up yourself: "
                f"{x.say or x.text}" for k, x in mine if k in lies]
        if named := [x.asks or ", ".join(x.topics[:3]) or x.text for k, x in mine if k not in lies]:
            out.append(f"You have already told {c.name} what you know on this: {'; '.join(named)}. Do not bring it up "
                       "again unless they ask about it, and do not deny it.")
        for k in c.caught:  # where the truth is out only that is said: a withdrawn claim, read out again, gets repeated
            if world.module.clues[k].source == pid:
                truth = next((x.text for x in world.module.clues.values() if x.catches == k and x.source == pid
                              and any(y is x for _, y in mine)), "")
                out.append(f"{c.name} has caught you out. " + (
                    f"You no longer claim what you did before. What you have admitted, and never go back on: {truth}" if truth
                    else f"You no longer claim this: {world.module.clues[k].text}"))
    from . import orders  # it builds on this
    out += orders.told(world, pid)
    spec = person
    if spec and spec.poses and pid in s.things:
        out += [f"You are standing in {world.module.places[s.things[pid].at].name}, in front of {c.name}, who can see you: "
                "you do not say you are anywhere else." for c in s.characters.values() if c.place == s.things[pid].at]
    here = s.things[pid].at
    for iid in s.opened:  # what stands open in front of them
        if iid in s.things and here and s.things[iid].at == here:
            out.append(f"The {s.things[iid].name} is open now.")
    for iid, item in world.module.items.items():  # what was theirs to carry and no longer is
        if item.place == pid and iid in s.things and s.things[iid].at != pid:
            out.append(f"You no longer have the {s.things[iid].name}, whatever is said above.")
    if person and person.lies and person.lies[0] == "behind" and person.lies[1] in s.opened:
        out.append(f"The {s.things[person.lies[1]].name} is open: nothing keeps you in, and you could walk out.")
    for key, move in world.module.moves.items():
        if move.who != pid:
            continue
        if key in s.pending:
            out.append(f"You have given in and you do not go back on it or deny it: you are going to "
                       f"{world.module.places[move.at].name} to put it right." + (
                           f" What really happened, which you now admit if it comes up: {s.things[pid].private}"
                           if s.things[pid].private else ""))
        elif key in s.made and move.news and all(s.stakes.get(k, [""])[0] == v for k, v in move.sets.items()):
            out.append(f"You have done it, and it is known: {move.news}")
    if happened := lately(s, pid):
        out.append("What has happened to you lately, latest last, which you remember and never deny: " +
                   " ".join(f"({n}) {line}" for n, line in enumerate(happened, 1)))
    if confined(world, pid):
        out.append("You are locked in and cannot go anywhere until someone lets you out.")
        out += [f"{c.name} is in the same room as you: there is no door or bars between you."
                for c in s.characters.values() if c.place and c.place == s.things[pid].at]
    return out


def owned_up(world: World, pid: str) -> bool:
    """What they were hiding is out: they have done the thing that gives it away."""
    return any(m.who == pid and m.confesses and k in world.state.made
               and all(world.state.stakes.get(s, [""])[0] == v for s, v in m.sets.items())  # not if events overtook it
               for k, m in world.module.moves.items())


def confined(world: World, pid: str) -> bool:
    """Not free to go anywhere: shut in for good, or behind something locked that nobody has yet got past."""
    return world.state.errands.get(pid, ["", 0])[1] >= KEPT_IN or world.state.kept.get(pid, 0) > world.state.minute or _behind_a_lock(world, pid)


def _behind_a_lock(world: World, pid: str) -> bool:
    person, s = world.module.people.get(pid), world.state
    if not person or not person.lies or person.lies[0] != "behind" or s.placed.get(pid) != list(person.lies):
        return False
    bar = person.lies[1]
    return "locked" in world.module.items[bar].props and bar not in s.opened and bar not in s.broken


def at_hand(world: World, cid: str, iid: str) -> bool:
    """In plain view here, or carried."""
    scene = observe(world, cid)
    return iid in {t.id for t in (*scene.items, *scene.carried)}


def deeds_here(world: World, cid: str) -> list[str]:
    """What could be done in this place to something the story turns on, whether or not the player has the means."""
    return [c.deed for _, c in _possible(world, cid)]


def lent(world: World, cid: str, pid: str, item: str) -> bool:
    """A tool or material this player handed to somebody for a job of theirs, which is given back when asked for."""
    jobs = [n for n in world.module.needs.values() if n.who == pid]
    spec = world.module.items.get(item)
    if not jobs or not spec or not spec.gives or any(n.gift == item for n in jobs):
        return False
    last = next((e for e in reversed(world.history()) if e.type == "gave" and e.data.get("item") == item), None)
    return bool(last) and last.character == cid and last.data.get("person") == pid


def giver(world: World, cid: str, need: str, using: str = "") -> str:
    """The carried thing that serves for this, the one they named first. What works inside a bigger thing is meant
    itself, not the bigger thing, which no longer serves once that has been taken out."""
    s, items = world.state, world.module.items
    gives = lambda i: need in getattr(items.get(i), "gives", ())  # noqa: E731
    fits = []
    for t in observe(world, cid).carried:
        if gives(t.id):
            parts = [i for i in items[t.id].inside if gives(i)]
            fits += [i for i in parts if s.placed.get(i) == ["in", t.id] and s.things[i].at == s.things[t.id].at] if parts else [t.id]
    return using if using in fits else next(iter(fits), "")


def change(world: World, cid: str, deed: str, using: str = "") -> tuple[dict | None, str]:
    """Try one of the deeds, with the carried thing `using` if they said which. Returns (the roll, what happened).
    Raises if it cannot be attempted at all."""
    alive(world, cid)
    found = [(k, c) for k, c in _possible(world, cid) if norm(c.deed) == norm(deed)]
    here = world.state.characters[cid].place  # the same deed may go one way with a witness and another without
    found.sort(key=lambda x: -len(x[1].present) if all(world.state.things[p].at == here for p in x[1].present) else 1)
    if not found:
        raise ActionError("You can't do that here.")
    stake, c = found[0]
    for pid in c.present:
        if world.state.things[pid].at != world.state.characters[cid].place:
            raise ActionError(f"{world.state.things[pid].name} isn't here.")
    if c.knows and not set(c.knows) & set(world.state.characters[cid].clues):
        raise Unargued("You have nothing to back that up with.")
    means = giver(world, cid, c.needs, using) if c.needs else ""
    if c.needs and not means:
        raise Unbacked(f"You have nothing that gives you {c.needs}.")
    for iid in c.after:
        if iid not in world.state.opened and iid not in world.state.broken:
            raise Unbacked(f"The {world.state.things[iid].name} is still shut.")
    for pid in c.unwatched:
        if pid in world.state.allowed:
            continue
        block = current_block(world, pid)
        if world.state.things[pid].at == world.state.characters[cid].place and not (block and block.state == "asleep"):
            raise Unbacked(f"{world.state.things[pid].name} is watching you.")
    if c.confirm and f"deed:{c.deed}" not in world.state.warned_of:
        world.commit(Event(type="cautioned", character=cid,
                           data={"item": f"deed:{c.deed}", "step": {"action": "change", "target": c.deed}}))
        raise ActionError(f"You would {c.deed}. {c.confirm} Go ahead? (y/n)")
    if c.cost:
        purse = world.state.characters[cid].purse
        if purse < c.cost:
            raise Unbacked(f"That takes {c.cost} {world.module.rules.coin}, and you have {purse}.")
        world.commit(Event(type="paid", character=cid, data={"coins": c.cost}))
        got = None
    else:
        got = attempt(world, cid, c.deed, c.ability, c.skill, c.difficulty, c.danger) if c.ability else None
    if got and got["tier"] not in rules.TIERS[2:]:
        return got, c.failed or "It does not work."
    world.commit(Event(type="changed", character=cid, data={"stake": stake, "to": c.to, "news": c.news, "gone": c.gone,
                                                               "shut_in": c.shut_in}))
    if c.starts:
        begin(world, cid, c.starts)
    if c.goes and c.goes != here:
        took, _ = route(world, cid, c.goes)
        world.commit(Event(type="moved", character=cid, data={"to": c.goes, "minutes": took}))
    told = "".join(f"\n({learn(world, cid, k)})" for k in c.tells if k not in world.state.characters[cid].clues)
    if c.spends and means:
        world.commit(Event(type="lost", character=cid, data={"items": [means]}))
    spec, goal = world.module.stakes[stake], world.module.goal
    if spec.lasts and goal and (goal.deadline_day - 1) * 24 * 60 + goal.deadline_minute - world.state.minute > spec.lasts:
        return got, f"{c.done} It will not last until {goal.deadline}."
    return got, c.done + told


def current_block(world: World, person: str):
    """What the schedule has them doing now, unless a scene has taken them away from it."""
    run = world.state.running
    if run and person in seated_in(world, run):
        return None
    if (along := world.state.company.get(person)) and world.state.minute < along["until"]:
        return None  # walking about with someone, even through the place their day would have them in
    block = world.module.block_at(person, world.state.minute)
    if block and world.state.things[person].at != block.place:
        return None  # they have gone somewhere: what they had been doing is not what they are doing
    return block


def still_so(world: World, known) -> bool:
    """Does something that is only true for a time hold now?"""
    done = lambda i: i in world.state.opened or i in world.state.broken  # noqa: E731
    return holds(world, known.when) and all(map(done, known.after)) and not any(map(done, known.before))


def changed_for(world: World, pid: str) -> list[str]:
    """What this person knows now that was not so when the story opened."""
    person, stakes = world.module.people.get(pid), world.module.stakes
    return [by_name(world, k.text) for k in (person.knows if person else []) if not isinstance(k, str) and still_so(world, k)
            and (k.after or any(stakes[i].initial != state for i, state in k.when.items()))]


def hidden_away(world: World) -> set[str]:
    """Who is in hiding: only the player has found them."""
    return {p for p, spec in world.module.people.items() if spec.hiding and holds(world, spec.hiding)}


def holds(world: World, when: dict[str, str]) -> bool:
    return all(stake_state(world, k) == v for k, v in when.items())


def slot(world: World, hid: str) -> tuple[list[int], int]:
    """(days, time of day) a scene is now set for."""
    h = world.module.happenings[hid]
    moved = world.state.times.get(hid)
    return ([moved[0]], moved[1]) if moved else (h.days, h.minute)


def told_of(world: World, hid: str, text: str) -> str:
    """A scene's words, with whoever it is about named, and nothing in them of anybody who is not there (D-081)."""
    h = world.module.happenings[hid]
    text = pieces(text, lambda p: world.state.things[cast(world.state, h, p)].at == h.at)
    who = cast(world.state, h, "culprit")
    return text.replace("{culprit}", world.state.things[who].name) if who else text


def _toward(world: World, person: str) -> bool:
    """Has anyone talked them into thinking ill of somebody, or of a matter?"""
    return any(b.get("harms") or b.get("matter") for b in world.state.beliefs.get(person, []) if b["held"] == "believe")


def reschedule(world: World, cid: str) -> list[str]:
    """Move any scene something has given cause to move. Returns what the player hears of it."""
    s, out = world.state, []
    for hid, h in world.module.happenings.items():
        first = (h.days[0] - 1) * 24 * 60 + h.minute
        if (not h.shifts or hid in s.times or s.ending is not None or s.minute > first or not holds(world, h.when)
                or any(k.split("@")[0] == hid for k in s.over) or s.running and s.running["id"] == hid):
            continue
        for x in h.shifts:
            ready = not x.after or s.minute >= (x.after[0] - 1) * 24 * 60 + x.after[1]
            if (ready and (x.day - 1) * 24 * 60 + x.minute > s.minute and holds(world, x.when)
                    and (not x.doubts or _toward(world, x.doubts))):
                world.commit(Event(type="rescheduled", data={"id": hid, "day": x.day, "minute": x.minute, "news": x.news}))
                with_them = x.doubts and s.things[x.doubts].at == s.characters[cid].place
                out.append(x.news if with_them else f"Word reaches you: {x.news}")
                break
    return out


def _blamed_at(world: World, there: list[str]) -> str:
    """Whom the company believes ill of: the one most of them have been persuaded against, the latest if level."""
    s, against = world.state, []
    for pid in there:
        against += [b["about"] for b in s.beliefs.get(pid, []) if b["held"] == "believe" and b.get("harms")
                    and b["about"] != pid and b["about"] in world.module.people]
    against += [lie_["about"] for lie_ in s.lies if lie_["to"] in there and lie_["about"] in world.module.people]
    return max(reversed(against), key=against.count) if against else ""


def _conclude(world: World, cid: str, hid: str, there: list[str]) -> tuple[dict, list[str]]:
    """What a scene settles as it ends: (what goes into the event, the news it makes)."""
    h, s = world.module.happenings[hid], world.state
    out, news = {}, []
    for o in h.outcomes:
        if holds(world, o.when) and (not o.met or o.met in s.needs_met):
            out["sets"] = o.sets
            news += [o.news] if o.news else []
            break
    if h.blames and (who := _blamed_at(world, there)):
        out["blamed"] = who
        news.append(f"At {h.title[0].lower() + h.title[1:]}, the blame fell on {s.things[who].name}.")
        for pid in there:
            if pid != who:
                world.commit(Event(type="felt", data={"person": pid, "toward": who, "delta": -1}))
    if news:
        out["news"] = " ".join(news)
    return out, news


def _heard_already(world: World, h) -> bool:
    """A scene set for several days has nothing left to say to those who have what it tells."""
    return len(h.days) > 1 and bool(h.clue) and all(h.clue in c.clues for c in world.state.characters.values())


def due(world: World) -> tuple[str, str] | None:
    """(id, key) of a happening that is on now and has not been played out."""
    s = world.state
    if s.ending is not None:
        return None
    day, clock = s.minute // (24 * 60) + 1, s.minute % (24 * 60)
    for hid, h in world.module.happenings.items():
        key = f"{hid}@{day}"
        days, minute = slot(world, hid)
        if (day in days and minute <= clock < minute + h.window and key not in s.over and holds(world, h.when)
                and not (h.once and any(k.split("@")[0] == hid for k in s.over))
                and h.unless_met not in s.needs_met and not _heard_already(world, h)):
            return hid, key
    return None


def overtaken(world: World, happening: str) -> bool:
    """Was somebody named while this scene, which is about who it could be, was going on? None of the rest of it is said then."""
    when = world.module.happenings[happening].when
    return any(c.stake in when for c in accuse.decided(world)) and not holds(world, when)


def _stage_from(world: World, happening: str, first: int) -> int | None:
    if overtaken(world, happening):
        return None
    stages = world.module.happenings[happening].stages
    return next((i for i in range(first, len(stages)) if holds(world, stages[i].when)), None)


def _span(world: World, hid: str, key: str) -> tuple[int, int]:
    """(when it began, when its time is up), in minutes since the story's first midnight."""
    h = world.module.happenings[hid]
    start = (int(key.split("@")[1]) - 1) * 24 * 60 + slot(world, hid)[1]
    return start, start + h.window


def _by_clock(world: World, hid: str, key: str) -> int:
    """How far along it is for anyone not watching: its stages are spread over its time."""
    start, end = _span(world, hid, key)
    count = len(world.module.happenings[hid].stages)
    return max(0, min(count - 1, (world.state.minute - start) * count // (end - start)))


def attending(world: World, cid: str) -> dict | None:
    """The scene going on where the character stands, if any."""
    run = world.state.running
    here = world.state.characters[cid].place
    return run if run and world.module.happenings[run["id"]].at == here else None


def seated(world: World) -> set[str]:
    """Who a scene has hold of just now: everybody else gets on with their own affairs."""
    run = world.state.running
    if not run:
        return set()
    h = world.module.happenings[run["id"]]
    return {p for p in seated_in(world, run) if world.state.things[p].at == h.at}


def seated_in(world: World, run: dict) -> list[str]:
    h = world.module.happenings[run["id"]]
    return [cast(world.state, h, p) for p in h.stages[run["stage"]].present]


def played_out(world: World) -> int:
    """Minutes left of a last scene that has nothing more to show and only waits to be answered. 0 if it is not so."""
    run = world.state.running
    if not run or not world.module.happenings[run["id"]].final or _stage_from(world, run["id"], run["stage"] + 1) is not None:
        return 0
    return max(0, _span(world, run["id"], run["key"])[1] - world.state.minute)


def time_up(world: World) -> bool:
    """Has the scene going on run past its time?"""
    run = world.state.running
    return bool(run) and world.state.minute >= _span(world, run["id"], run["key"])[1]


def still_to_come(world: World) -> bool:
    """Is there more of the scene to see? A gathering that has said everything is just people sitting together."""
    run = world.state.running
    return bool(run) and (world.module.happenings[run["id"]].final
                          or _stage_from(world, run["id"], run["stage"] + 1) is not None)


def vote_ahead(world: World) -> bool:
    """Is a count of names still to come in what is going on? Nobody sits it out by asking for tomorrow."""
    run = world.state.running
    return bool(run) and any(s.votes == "count" for s in world.module.happenings[run["id"]].stages[run["stage"] + 1:]) \
        and _stage_from(world, run["id"], run["stage"] + 1) is not None


def going_on(world: World, cid: str) -> str:
    """What anyone arriving or looking round is told is happening here."""
    if not (run := attending(world, cid)) or overtaken(world, run["id"]):
        return ""
    stage = world.module.happenings[run["id"]].stages[run["stage"]]
    if stage.rounds:
        from . import rounds  # it builds on what is here
        if line := rounds.seen(world, cid):
            return line
    return by_name(world, told_of(world, run["id"], stage.now or stage.text))


def begin(world: World, cid: str, hid: str) -> None:
    """Have a scene start now. Whatever was going on is broken off: nobody goes on to count names in it."""
    if world.state.running and world.state.running["id"] != hid:
        _finish(world, cid, broken_off=True)
    now = world.state.minute
    world.commit(Event(type="rescheduled", data={"id": hid, "day": now // (24 * 60) + 1, "minute": now % (24 * 60), "news": ""}))


def try_on(world: World, cid: str, text: str) -> str:
    """The item here that they are putting on, if it is one that hangs there for anybody, and is still fit for it; or ""."""
    if not (said := TRY_ON.match(text)):
        return ""
    fit = [t for t in observe(world, cid).items if (spec := world.module.items.get(t.id)) and spec.put_on and t.id not in looks_now(world)]
    try:
        return match(said[1] or said[2], fit, "thing").id
    except ActionError:
        return ""


def _finish(world: World, cid: str, broken_off: bool = False) -> list[str]:
    """End the running scene and settle what it settles. Returns what the player hears of it."""
    run = world.state.running
    h = world.module.happenings[run["id"]]
    present = world.state.characters[cid].place == h.at
    there = [i for i, e in world.state.things.items() if e.kind == "person" and e.at == h.at]
    if not present and (seen := [k for st in h.stages if holds(world, st.when) for k in st.shows]):  # it was played out all the same
        from . import suspicion  # it builds on what is here
        suspicion.shown(world, cid, seen, [p for p in there if p in world.module.people])
    result, news = _conclude(world, cid, run["id"], there)
    world.commit(Event(type="finished", data={"key": run["key"], "present": there, **result, **({"broken_off": True} if broken_off else {}),
                                              "leaves": {k: v for k, v in h.leaves.items() if not h.culprit or k in there}}))
    if any(st.settles and holds(world, st.when) for st in h.stages) and (came := accuse.unsaid(world, cid, run["id"])) and came.news:
        news = [*news, came.news]
    said = [h.parting] if present and h.parting and h.leaves else []
    return said + [n if present else f"Word reaches you: {n}" for n in news]


def waited_out(world: World, cid: str) -> list[str]:
    """A wait that ran past a scene's time has seen it out: nothing of it is left to play."""
    run = world.state.running
    over = run and world.state.minute >= _span(world, run["id"], run["key"])[1]
    return _finish(world, cid) if over else []


def unfold(world: World, cid: str) -> tuple[list[str], int | None, str]:
    """Move any scene's time, then the scene. Returns (notices, the stage to play now or None, the happening's id)."""
    moved = found_out(world, cid) + reschedule(world, cid)
    notices, stage, hid = _unfold(world, cid)
    return moved + notices, stage, hid


def _unfold(world: World, cid: str) -> tuple[list[str], int | None, str]:
    """Move any scene on. It runs by the clock whether or not the player is there; while they are, it moves a stage
    a turn. Returns (notices, the stage to play now or None, the happening's id)."""
    s, m, here = world.state, world.module, world.state.characters[cid].place
    if run := s.running:
        hid, h = run["id"], m.happenings[run["id"]]
        present, over = here == h.at, s.minute >= _span(world, hid, run["key"])[1]
        over = over or decided(world, h) or not present and overtaken(world, hid)
        nxt = _stage_from(world, hid, run["stage"] + 1)
        # watched to its end it is over, unless it is a gathering, which keeps its seats until its time is up
        # (walking out on its last words ends it too, or its people would be kept there for nobody)
        seen = nxt is None and not h.stays and not run.get("away") and (present or not (h.final or h.closes))
        if over and not (present and nxt is not None and not h.closes) or seen:
            word = _finish(world, cid)
            then = _unfold(world, cid)  # whatever starts next is not kept waiting
            return (word + then[0], then[1], then[2]) if then[2] else (word, None, hid)
        kept = {k: run[k] for k in ("id", "key", "stage")}
        if not present:
            notices = []
            # said only of something worth coming back to: not of a few words you walked out on. A scene's title is
            # not put in a sentence, as it may be one already ("The heron is gone")
            if not run.get("away") and (h.stays or h.final or h.closes):
                by = _span(world, hid, run["key"])[1] % (24 * 60)
                notices = [f"Things carry on at {re.sub('^The ', 'the ', m.places[h.at].name)} without you."
                           + (f" If you are not back by {time_of_day(by)} it will be settled without you."
                              if h.final else "")]
            stage = max(run["stage"], _by_clock(world, hid, run["key"]))
            if not run.get("away") or stage != run["stage"]:
                world.commit(Event(type="staged", data={**kept, "stage": stage, "away": True}))
            return notices, None, hid
        if run.get("away"):  # come back: take it up where it now stands, or begin it if none of it has been seen
            fresh = run["key"] not in s.heard
            world.commit(Event(type="staged", data=kept))
            notices = [learn(world, cid, h.clue)] if h.clue and h.clue not in s.characters[cid].clues else []
            return notices, kept["stage"] if fresh and kept["stage"] == _stage_from(world, hid, 0) else None, hid
        if nxt is None:
            return [], None, hid
        world.commit(Event(type="staged", character=cid, data={**kept, "stage": nxt}))
        return [], nxt, hid
    if not (found := due(world)):
        return [], None, ""
    hid, key = found
    h = m.happenings[hid]
    present = here == h.at
    stage = _stage_from(world, hid, 0 if present else _by_clock(world, hid, key))
    if stage is None:
        return [], None, hid
    freed = [p for p, until in s.kept.items() if h.everybody and until > s.minute and p not in s.gone]
    world.commit(Event(type="staged", character=cid, data={"id": hid, "key": key, "stage": stage, **({"freed": freed} if freed else {}),
                                                           **({} if present else {"away": True})}))
    notices = [f"{s.things[p].name} is let out for this." for p in freed]
    if not present:
        if h.call and key not in s.called:
            world.commit(Event(type="called", data={"key": key}))
            notices.append(told_of(world, hid, h.call))
        return notices, None, hid
    if h.clue and h.clue not in s.characters[cid].clues:
        notices.append(learn(world, cid, h.clue))
    return notices, stage, hid


def _next_start(world: World, cid: str) -> int | None:
    """Minutes until the next happening the player would want to be told of, so that waiting does not skip it."""
    s, here = world.state, world.state.characters[cid].place
    starts = [(day - 1) * 24 * 60 + slot(world, hid)[1] - s.minute for hid, h in world.module.happenings.items()
              if (h.at == here or h.call) and holds(world, h.when) and h.unless_met not in s.needs_met
              and not _heard_already(world, h)
              for day in slot(world, hid)[0]]
    return min((x for x in starts if x > 0), default=None) if s.ending is None else None


def decided(world: World, h) -> bool:
    """Has everything this scene was waiting for been decided?"""
    return bool(h.closes) and all(stake_state(world, k) != world.module.stakes[k].initial for k in (h.closes, *h.waits))


def answered(world: World) -> bool:
    """Has the answer the last scene waits for been given, there or before it?"""
    m = world.module
    return any(h.final and decided(world, h)
               for h in m.happenings.values())


def end_due(world: World) -> str:
    """Decide the ending, once, when the deadline has passed. Returns its text the one time, else empty."""
    m, s = world.module, world.state
    if s.ending is not None or not m.goal or not m.endings:
        return ""
    finale = any(m.happenings[k.split("@")[0]].final for k in s.over) or answered(world)
    if not finale and s.minute < _deadline(world):
        return ""
    due_now = due(world)
    waiting = s.running and (m.happenings[s.running["id"]].final or not answered(world))  # an answer waits for nothing
    if waiting or due_now and m.happenings[due_now[0]].final:
        return ""  # the last scene decides it
    return _decide(world)


def _deadline(world: World) -> int:
    """When the story is settled whatever has happened: later if the last scene has been put off."""
    m, goal = world.module, world.module.goal
    at = (goal.deadline_day - 1) * 24 * 60 + goal.deadline_minute
    moved = [(d - 1) * 24 * 60 + t for hid, (d, t) in world.state.times.items()
             if m.happenings[hid].final and holds(world, m.happenings[hid].when)]
    return max([at, *moved])


def the_dead(world: World) -> dict[str, bool]:
    """Whoever has been killed, and whether it is known: the town's common talk says "<name> is dead" once it is."""
    killed = [p for mv in world.module.moves.values() if mv.kills for p in mv.draws if p in world.state.gone]
    talk = " ".join(common_talk(world)) if killed else ""
    return {p: f"{world.state.things[p].name} is dead" in talk for p in killed}


def _afterwards(world: World) -> str:
    """A line each for what became of people, chosen from what is on record."""
    s, lines = world.state, {}
    killed = the_dead(world)
    for a in world.module.aftermath:
        if a.who not in lines and (a.who not in killed or "killed" in a.when) and holds(world, a.when) and a.blamed in ("", s.blamed) \
                and (not a.met or a.met in s.needs_met) and (not a.did or a.did in s.made):
            lines[a.who] = a.text
    return "\n".join(lines.values())


def _decide(world: World) -> str:
    m = world.module
    for i, e in enumerate(m.endings):
        if all(stake_state(world, k) == v for k, v in e.when.items()):
            after = _afterwards(world)  # before the ending's own effects, which say what comes later
            world.commit(Event(type="ended", data={"ending": i}))
            return f"{e.title}. {e.text}" + (f"\n\n{after}" if after else "")
    return ""


def _source_name(world: World, source: str) -> str:
    return world.state.things[source].name if source in world.state.things else world.module.happenings[source].title


def days_left(world: World) -> int:
    goal = world.module.goal
    return max(0, goal.deadline_day - (world.state.minute // (24 * 60) + 1)) if goal else 0


def _noted(world: World, clue, truth: str) -> dict:
    """A clue as the journal shows it."""
    return {"text": clue.text, "truth": truth, "from": _source_name(world, clue.source), "concerns": clue.concerns}


def _main_question(world: World, cid: str) -> dict | None:
    goal = world.module.goal
    if goal is None:
        return None
    s, clues = world.state, world.module.clues
    ids = list(s.characters[cid].clues)
    found = [clues[k] for k in s.characters[cid].clues]
    found = [c.model_copy(update={"truth": "over"}) if c.over and s.things[c.over].at != world.module.items[c.over].place
             else c for c in found]
    broken = s.characters[cid].caught
    found = [c.model_copy(update={"truth": "lie"}) if k in broken else c
             for k, c in zip(s.characters[cid].clues, found)]
    word = [{"text": s.news, "truth": "true", "from": "word in town"}] if s.news else []
    if s.ending is not None:
        return {"title": goal.title, "question": f"It is over: {world.module.endings[s.ending].title}.",
                "deadline": goal.deadline, "days_left": 0,
                "clues": word + [_noted(world, c, c.truth) for c in reversed(found)
                                 if not c.about]}
    at = _deadline(world)
    for hid, (d, t) in s.times.items():  # brought forward counts too
        if world.module.happenings[hid].final and holds(world, world.module.happenings[hid].when):
            at = (d - 1) * 24 * 60 + t
    today = at // (24 * 60) == s.minute // (24 * 60)
    return {"title": goal.title, "question": goal.question, "days_left": max(0, at // (24 * 60) - s.minute // (24 * 60)),
            "deadline": goal.deadline + (f", today at {time_of_day(at)}" if today else ""),
            "clues": word + [_noted(world, c, c.truth) for c in reversed(found)
                                 if not c.about]}


def mystery(world: World, cid: str) -> dict | None:
    """What the journal shows: the main question, and any further ones that have come up."""
    main = _main_question(world, cid)
    if main is None:
        return None
    s, clues, also = world.state, world.module.clues, []
    known = s.characters[cid].clues
    for key, q in world.module.questions.items():
        if q.shown and q.shown not in known and not any(clues[k].about == key for k in known):
            continue
        done = bool(q.settled) and holds(world, q.settled) or bool(q.known) and q.known in world.state.characters[cid].clues
        also.append({"title": q.title, "done": done, "question": q.answered if done else q.question,
                     "clues": [_noted(world, clues[k], "lie" if k in s.characters[cid].caught else clues[k].truth)
                               for k in reversed(known) if clues[k].about == key]})
    return {**main, "done": s.ending is not None, "also": also}

def found_out(world: World, cid: str) -> list[str]:
    """Somebody who claimed down the line to be elsewhere, and is stood in front of you, has been caught at it."""
    m, s, out = world.module, world.state, []
    c = s.characters[cid]
    for pid, spec in m.people.items():
        if not spec.poses_until or pid not in s.things or s.things[pid].at != c.place:
            continue
        told = [k for k in c.clues if m.clues[k].source == pid and m.clues[k].afar and k not in c.caught]
        if told:
            name = s.things[pid].name
            for k in told:
                world.commit(Event(type="caught_out", character=cid, data={"person": pid, "lie": k}))
            out.append(f"{name} told you they were somewhere else, and here they are.")
            if spec.poses_until not in c.clues:
                if said := m.clues[spec.poses_until].say:
                    out.append(f"{name}: \u201c{said}\u201d")
                    remember(world, cid, pid, f"{c.name} found you here, and you said: {said}")
                out.append(learn(world, cid, spec.poses_until))
    return out


def behind_the_door(world: World, cid: str) -> str:
    """The name of a shut way out of here with somebody on the far side of it, within earshot."""
    here, m, s = world.state.characters[cid].place, world.module, world.state
    for path in m.paths:
        if here not in path.between or not path.barred:
            continue
        far = path.between[1] if path.between[0] == here else path.between[0]
        shut = [i for i in path.barred if i not in s.opened and i not in s.broken]
        if shut and any(t.kind == "person" and t.at == far and i not in s.gone for i, t in s.things.items()):
            return s.things[shut[0]].name
    return ""


def through_door(world: World, cid: str) -> dict[str, str]:
    """Who is within earshot on the far side of something shut, and what is shut."""
    here, m, s = world.state.characters[cid].place, world.module, world.state
    out = {}
    for path in m.paths:
        if here in path.between and path.barred:
            far = path.between[1] if path.between[0] == here else path.between[0]
            if shut := [i for i in path.barred if i not in s.opened and i not in s.broken]:
                out |= {i: s.things[shut[0]].name for i, t in s.things.items()
                        if t.kind == "person" and t.at == far and i not in s.gone}
    for pid, spec in m.people.items():
        if _behind_a_lock(world, pid) and s.things[spec.lies[1]].at == here:
            out[pid] = s.things[spec.lies[1]].name
    return out


def scene_settled(world: World) -> bool:
    """Has what the running scene was waiting for happened?"""
    run = world.state.running
    return bool(run) and decided(world, world.module.happenings[run["id"]])


def answers(world: World, cid: str) -> list[str]:
    """What can be given in answer at a last scene: the deeds that belong to it."""
    run = attending(world, cid)
    from . import suspicion  # it builds on what is here
    if suspicion.asking(world, cid):
        return suspicion.choices(world, cid)
    if not run or not world.module.happenings[run["id"]].final:
        return []
    return [c.deed for _, c in _possible(world, cid) if c.during == run["id"]]


def claimed(world: World, pid: str, cid: str = "") -> str:
    """Where someone lets on to be. Empty once the pretence is over, or for anyone standing with them."""
    spec, s = world.module.people.get(pid), world.state
    if not spec or not spec.poses or cid and s.things[pid].at == s.characters[cid].place:
        return ""
    if any(spec.poses_until in c.clues for c in s.characters.values()):
        return spec.poses_then  # shown up: they own where they are, or will not say
    return spec.poses


def _open(world: World, cid: str, source: str) -> list[str]:
    """Clue ids from this source that are not yet known and whose earlier clues are."""
    known = world.state.characters[cid].clues
    seen_only = {k for mv in world.module.moves.values() for k in mv.tells}  # got by being there, never by asking
    seen_only |= {k for a in world.module.attacks.values() for k in a.tells}
    seen_only |= {t.tells for t in world.module.trades.values()}  # nor is what they want something for
    return [k for k, c in world.module.clues.items()
            if c.source == source and k not in known and k not in seen_only and not c.catches and all(n in known for n in c.needs)
            and holds(world, c.when)
            # a story already shown up is not told again
            and not any(o.catches == k and i in known for i, o in world.module.clues.items())
            and not (c.afar and source in world.state.things
                     and world.state.things[source].at == world.state.characters[cid].place)
            and (not c.needs_any or any(n in known for n in c.needs_any))]


def record(world: World, text: str, turn: bool = False) -> None:
    """Something said or done in front of everyone at a scene."""
    world.commit(Event(type="scene", data={"text": " ".join(text.split()), "turn": turn}))


def said_here(world: World, cid: str) -> list[str]:
    """What has been said and done since this player came to where they are: nobody here heard what went on elsewhere."""
    out = []
    for e in reversed(world.history()):
        if e.type == "moved" and e.character == cid:
            break
        if e.type == "scene":
            out.append(e.data["text"])
    return out[::-1]


def brought_about(world: World, place: str, people: set[str]) -> list[tuple[str, object]]:
    """(stake, change) for what these people being together here is enough for: no tool, luck, proof or second thoughts."""
    return [(k, c) for k, s in world.module.stakes.items() for c in s.changes
            if c.present and set(c.present) <= people and c.at == place and c.to != stake_state(world, k) and holds(world, c.when)
            and not (c.needs or c.ability or c.knows or c.confirm or c.cost or c.during or c.after or c.unwatched or c.spoken or c.goes)]


def clues_on_offer(world: World, cid: str, person: str) -> list[str]:
    """Clues this person would give this player right now, if asked about them. The gates are all here."""
    if accuse.turned(world, person):  # what they had to tell was told by somebody they were not
        return []
    if world.state.ending is not None:  # what was worth finding out before is settled now
        return []
    now_, run = current_block(world, person), world.state.running
    if run and person in seated_in(world, run):  # in the middle of a scene they are as busy as the hour would have them
        now_ = world.module.block_at(person, world.state.minute)
        now_ = now_ if now_ and now_.state == "busy" else None  # but awake, whatever the hour
    state = now_.state if now_ else "free"
    if state == "asleep":
        return []
    return [k for k in _open(world, cid, person)
            if world.state.regard_of(person, cid) >= world.module.clues[k].regard
            and not (world.module.clues[k].free and state != "free")]


def clue_named(world: World, clues: list[str], said: str) -> str | None:
    """The first of these whose topic the player plainly named. Anything subtler is for a model to judge."""
    asked = f" {norm(said)} "
    return next((k for k in clues if any(f" {norm(t)} " in asked for t in world.module.clues[k].topics)), None)


def secrets_open(world: World, cid: str, person: str) -> tuple[list[str], int]:
    """(the gated passages this person will speak of to this player, how many they are still holding back)."""
    gated = {k: c.reveal for k, c in world.module.clues.items() if c.source == person and c.reveal}
    willing = set(world.state.characters[cid].clues) | set(clues_on_offer(world, cid, person))
    return [text for k, text in gated.items() if k in willing], len([k for k in gated if k not in willing])


def learn(world: World, cid: str, clue: str) -> str:
    world.commit(Event(type="learned", character=cid, data={"clue": clue}))
    return f"Clue: {world.module.clues[clue].text}"


def exhausted(world: World, cid: str, item: str) -> str:
    """Said when a thing that had something to tell has told it all, so that nobody goes on digging."""
    sources = [k for k, c in world.module.clues.items() if c.source == item]
    if not sources or set(sources) - set(world.state.characters[cid].clues):
        return ""
    name = world.state.things[item].name
    return f"There is nothing more to learn from {name if item in world.module.people else 'the ' + name}."


def study(world: World, cid: str, item: str, played: bool = False) -> list[str]:
    """Looking closely at a thing gives up whatever it has to tell. Returns notices."""
    from . import phones  # it builds on this
    return [learn(world, cid, k) for k in _open(world, cid, item)
            if played or not world.module.clues[k].played] + phones.noted(world, cid, item)


def next_free(world: World, person: str) -> tuple[int, str]:
    """(minutes until this person is next free, where they will be then). (0, here) if free now."""
    m, now = world.module, world.state.minute
    block = m.block_at(person, now)
    if block is None or block.state == "free":
        return 0, world.state.things[person].at
    waits = [((b.start - now) % (24 * 60), b.place) for b in m.people[person].schedule if b.state == "free"]
    if not waits:
        raise ActionError(f"{world.state.things[person].name} never seems to have a free moment.")
    return min(waits)


def day_lines(world: World, person: str) -> list[str]:
    blocks = world.module.people[person].schedule if person in world.module.people else []
    return [f"from {b.at}, {b.doing} at {world.module.places[b.place].name} ({b.state})" for b in blocks]


def wait_for(world: World, cid: str, who: str) -> tuple[str, int, str]:
    """Pass the time until someone is free. Returns (name, minutes waited, the place they will be)."""
    known = [Thing(i, p.name, "", tuple(p.aliases)) for i, p in world.module.people.items() if p.schedule]
    person = match(who, known, "person")
    minutes, place = next_free(world, person.id)
    if not minutes:
        raise ActionError(f"{person.name} is free now.")
    wait(world, cid, minutes)
    return person.name, minutes, world.module.places[place].name


PATIENCE = 2  # exchanges a busy person will put up with before it starts to tell


def speak(world: World, cid: str, person: str, said: str, reply: str) -> str:
    """Record an exchange with someone who is here, or on the line."""
    from . import phones  # it builds on this
    line = phones.on_line(world, cid)
    if (world.state.things[person].at != world.state.characters[cid].place and not (line and line.id == person)
            and person not in through_door(world, cid)):
        raise ActionError("They aren't here.")
    now = world.state.minute
    block_ = current_block(world, person)
    cost = False
    if block_ and block_.state != "free":
        began = now - (now % (24 * 60) - block_.start) % (24 * 60)
        before = [s for s in world.state.held(person, "memory") if s.source == cid and s.said and s.minute >= began]
        cost = len(before) == (0 if block_.state == "asleep" else PATIENCE)  # once per stretch
    world.commit(Event(type="spoke", character=cid,
                       data={"person": person, "said": said, "reply": reply, "minutes": 2}))
    if not cost:
        return ""
    world.commit(Event(type="regarded", character=cid, data={"person": person, "delta": -1}))
    name = world.state.things[person].name
    return f"{name} did not thank you for waking them." if block_.state == "asleep" else \
        f"{name} is losing patience: they have work to do."


def claim(world: World, cid: str, person: str, text: str) -> bool:
    """Record something this character was told. Returns False if it was empty or already recorded."""
    text = " ".join(text.split())[:200]
    if len(text) < 12 or any(norm(s.text) == norm(text) for s in world.state.held(cid, "claim")):
        return False
    world.commit(Event(type="claimed", character=cid, data={"person": person, "text": text}))
    return True


def journal(world: World, cid: str) -> list[dict]:
    """Everything this character has been told, newest first. Never the truth, only what they heard."""
    s = world.state
    return [{"id": c.id, "text": c.text, "from": s.things[c.source].name, "when": clock_text(world.module, c.minute),
             "status": c.status, "note": c.note} for c in reversed(s.held(cid, "claim"))]


def _coming(world: World) -> list[str]:
    """What the journal warns of: each scene still ahead, at the time it is now set for, soonest first."""
    s, today, out = world.state, world.state.minute // (24 * 60) + 1, []
    for hid, h in world.module.happenings.items():
        days, minute = slot(world, hid)
        ahead = [d for d in days if f"{hid}@{d}" not in s.over and (d - 1) * 24 * 60 + minute > s.minute]
        unheard = h.unless_met and h.unless_met not in s.voiced  # not until the trouble is known of
        if not h.warn or not ahead or unheard or h.unless_met in s.needs_met or not holds(world, h.when):
            continue
        day = "today" if ahead[0] == today else "tomorrow" if ahead[0] == today + 1 else f"on {world.module.day_name(ahead[0]).replace('Day', 'day')}"
        text = told_of(world, hid, h.warn.replace("{when}", f"{day} at {time_of_day(minute)}"))
        out.append(((ahead[0], minute), text))
    return [text for _, text in sorted(out)]


def leads(world: World, cid: str) -> list[dict]:
    """Leads: real places, people and things this character has been told about, with what was said.

    Talk that points at nothing real in the world is not a lead and is left out. Never the truth, only what
    was heard. `go` is a place id the character can travel to now, or "" ."""
    s, m, c = world.state, world.module, world.state.characters[cid]
    subjects = [(i, p.name, "place", [p.name, *p.aliases]) for i, p in m.places.items()]
    subjects += [(i, p.name, "person", [p.name, *p.aliases]) for i, p in m.people.items() if p.place]
    subjects += [(i, p.name, "thing", [p.name]) for i, p in m.items.items() if p.portable or p.place in m.places]
    leads: dict[str, dict] = {}
    kept = m.rules.records_claims or m.setting.rumours  # else a save may still hold some from before
    for claim in reversed(s.held(cid, "claim")) if kept else ():  # oldest first
        speaker = s.things[claim.source]
        text = f" {norm(claim.text.replace(speaker.name, ' '))} "
        for sid, name, kind, names in subjects:
            if sid == claim.source:
                continue
            if not any(len(norm(n)) >= 4 and f" {norm(n)} " in text for n in names):
                continue
            lead = leads.setdefault(sid, {"id": sid, "name": name, "kind": kind, "go": "", "notes": [], "seen": set()})
            key = norm(claim.text)
            if key in lead["seen"]:
                continue
            lead["seen"].add(key)
            lead["notes"].append({"id": claim.id, "text": claim.text, "from": speaker.name,
                                  "when": clock_text(world.module, claim.minute), "status": claim.status, "note": claim.note})
    for nid in dict.fromkeys([*s.voiced, *s.needs_met]):  # a hint of it is not enough: somebody has said it, or it is done
        need = m.needs[nid]
        done = nid in s.needs_met
        leads[f"need:{nid}"] = {"id": need.who, "name": s.things[need.who].name, "kind": "trouble", "go": "",
                                "seen": set(), "notes": [{"id": nid, "text": need.title, "from": "", "when": "",
                                                          "status": "true" if done else "claim",
                                                          "note": ("they saw to it themselves" if s.needs_met.get(nid) == "theirs"
                                                                   else "settled") if done else ""}]}
    for key in s.deals:
        deal = m.deals[key]
        leads[f"deal:{key}"] = {"id": deal.who, "name": s.things[deal.who].name, "kind": "agreed", "go": "", "seen": set(),
                                "notes": [{"id": f"deal:{key}", "text": deal.entry, "from": "", "when": "",
                                           "status": "true", "note": ""}]}
    from . import blackmail, leverage, orders, phones  # they build on what is here
    for n, (pid, text) in enumerate(leverage.journal(world, cid)):
        leads[f"leverage:{n}"] = {"id": pid, "name": s.things[pid].name, "kind": "agreed", "go": "", "seen": set(),
                                  "notes": [{"id": f"leverage:{pid}:{n}", "text": text, "from": "", "when": "", "status": "true", "note": ""}]}
    for n, pid, text in phones.journal(world, cid):
        leads[f"message:{n}"] = {"id": pid, "name": s.things[pid].name, "kind": "message", "go": "", "seen": set(),
                                 "notes": [{"id": f"message:{n}", "text": text, "from": "", "when": "", "status": "true",
                                            "note": ""}]}
    for n, (pid, text) in enumerate(orders.journal(world, cid)):
        leads[f"order:{n}"] = {"id": pid, "name": s.things[pid].name, "kind": "agreed", "go": "", "seen": set(),
                               "notes": [{"id": f"order:{n}", "text": text, "from": "", "when": "", "status": "true",
                                          "note": ""}]}
    for pid, hold in s.holds.items():
        if hold["by"] == cid:
            leads[f"hold:{pid}"] = {"id": pid, "name": s.things[pid].name, "kind": "hold", "go": "", "seen": set(),
                                    "notes": [{"id": f"hold:{pid}", "text": blackmail.journal_line(world, hold),
                                               "from": "", "when": "", "status": "true", "note": ""}]}
    if coming := _coming(world):
        leads["coming"] = {"id": "coming", "name": "What is coming", "kind": "story", "go": "", "seen": set(),
                           "notes": [{"id": f"coming:{i}", "text": text, "from": "", "when": "", "status": "true",
                                      "note": ""} for i, text in enumerate(coming)][::-1]}
    # how things stand: what the town says only while the story is a certain way
    if stands := [by_name(world, t.text) for t in m.threads if not isinstance(t, str) and still_so(world, t)]:
        leads["story"] = {"id": "story", "name": "How things stand", "kind": "story", "go": "", "seen": set(),
                          "notes": [{"id": f"story:{i}", "text": text, "from": "", "when": "", "status": "true",
                                     "note": ""} for i, text in enumerate(stands)][::-1]}
    for pid, p in m.people.items():
        if p.known_as:
            from . import suspicion
            leads[f"who:{pid}"] = {"id": pid, "name": p.name, "kind": "who", "go": "", "seen": set(),
                                   "notes": [{"id": f"who:{pid}", "text": text, "from": "", "when": "", "status": "true", "note": ""}
                                             for text in [*suspicion.journal(world, cid, pid), p.known_as]]}
    out = []
    for lead in leads.values():
        lead.pop("seen")
        place = lead["id"] if lead["kind"] == "place" else (m.people[lead["id"]].place if lead["kind"] == "person" else "")
        if place and place != c.place and place in known_places(world, cid):
            lead["go"] = place
        lead["notes"].reverse()  # newest first
        out.append(lead)
    rank = {"story": 0, "agreed": 1, "who": 3}  # who people are comes after what has happened
    return sorted(sorted(out, key=lambda l: l["notes"][0]["id"], reverse=True), key=lambda l: rank.get(l["kind"], 2))


def verify(world: World, cid: str, claim_id: str, verdict: str, evidence: str) -> bool:
    """Settle a claim the character has heard. Settled claims stay settled."""
    claim = next((c for c in world.state.held(cid, "claim") if c.id == claim_id), None)
    evidence = " ".join(evidence.split())[:240]
    if claim is None or claim.status != "claim" or verdict not in VERDICTS or len(evidence) < 8:
        return False
    world.commit(Event(type="verified", character=cid, data={"claim": claim_id, "verdict": verdict,
                                                              "evidence": evidence}))
    return True
