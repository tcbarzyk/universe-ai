"""Working out who or what the player means, and calling unnamed things and people into being."""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions, phones
from .save import World

FIND_SCHEMA = {
    "type": "object",
    "properties": {"listed": {"type": "string"}, "plausible": {"type": "boolean"},
                   "name": {"type": "string"}, "description": {"type": "string"}, "fixed": {"type": "boolean"}, "shut": {"type": "string", "enum": ["", "loose", "sealed"]},
                   "rests": {"type": "string", "enum": ["", "on", "in", "under", "against", "beside", "behind"]},
                   "support": {"type": "string"}, "burns": {"type": "boolean"}},
    "required": ["listed", "plausible", "name", "description"],
}

FIND = """A player in {setting} reaches for something by a name the game doesn't recognise.

FIRST: are they referring to one of the LISTED things, using another word for it or naming a part of it \
(a shorter or different word, a synonym, or a part of it)? If so, put its exact listed name in "listed" and set \
plausible to false. Otherwise leave "listed" empty.

OTHERWISE decide whether an ordinary example of it would plausibly be lying around at this place, free for anyone, and
small enough to carry. Yes: loose natural bits, scraps and ordinary litter typical of this kind of place. No: money, valuables, weapons, keys, documents,
food or tools that belong to someone, animals, people, large fixtures, anything magical or important to a story,
and anything that would not be found at such a place.

{mentioned}Place: {place}. {description}
LISTED things here:{listed}
Player wants: {target}

If the thing has been MENTIONED to the player (see below), it is here, even if large or fixed in place: set plausible \
to true, unless it is alive, or is money, a valuable, a weapon, a key, a document, magical or important to a story. \
Set fixed to true if it could not be carried off.

A new thing must be exactly the kind of thing they asked for, never a substitute.

Reply as JSON. If plausible, give a short lowercase name (an adjective and a noun) and a one-sentence
description. If it rests on, in, under, against, beside or behind one of the LISTED things, give that in "rests" and \
the thing's listed name in "support"; otherwise leave both empty. The description says what it is like and never where \
it is. burns = it would readily catch fire. shut = if it is closed without a lock, "loose" (a cork, lid or flap a hand opens) or "sealed". If not plausible, set plausible to false and leave the others empty."""

MEET_SCHEMA = {
    "type": "object",
    "properties": {"listed": {"type": "string"}, "plausible": {"type": "boolean"}, "name": {"type": "string"},
                   "description": {"type": "string"}, "want": {"type": "string"}, "private": {"type": "string"},
                   "knows": {"type": "array", "items": {"type": "string"}},
                   "background": {"type": "string"}, "temperament": {"type": "string"}, "voice": {"type": "string"},
                   "lines": {"type": "array", "items": {"type": "string"}}},
    "required": ["listed", "plausible", "name", "description", "want", "private", "knows",
                 "background", "temperament", "voice", "lines"],
}

MEET = """A player wants to speak to someone in {setting}.

FIRST: did the player name one of the LISTED people, or a role that only that person has (such as {roles})? \
A general word such as woman, man, child, worker or stranger is NOT a listed person: leave \"listed\" empty. \
If it is a listed person, put that exact name in \"listed\".
OTHERWISE decide whether such a person could plausibly be among the crowd here. No one of high importance \
and no one who would not be there. If plausible, invent an ordinary individual.

Place: {place}. Crowd: {crowd}
LISTED people here: {listed}
Troubles here: {threads}
Player wants to speak to: {target}

Reply as JSON. name: a plain name that fits the setting (not one already listed). description: one \
sentence of appearance and what they are doing. want: an everyday want. private: a small personal worry. \
knows: two short things they know or believe, at least one touching one of the troubles here from their own life. \
background: two plain sentences of their past: where they were born or come from (a real-sounding \
place), family, and how they ended up here. temperament: one sentence on how they carry themselves and treat strangers (be specific: gruff, nervous, \
chatty, sly, tired, proud). voice: one sentence on how they talk (short, plain, everyday words, never poetic; habits), suited to their \
trade and unlike the other people listed. lines: two short example lines in that voice."""

def _detailed(things) -> str:
    return "".join(f"\n  * {t.name}: {t.description}" for t in things) or " none"


def _names(things) -> str:
    return ", ".join(t.name for t in things) or "none"


def _roles(world: World) -> str:
    """Examples of role words, taken from the module's own people."""
    words = [f'"the {p.aliases[0]}"' for p in world.module.people.values() if p.aliases][:2]
    return " or ".join(words) or '"the keeper"'


def _support(world: World, cid: str, p: dict) -> tuple[str, str] | None:
    """What a new thing rests on, if the model named something that really is here."""
    how, name = str(p.get("rests") or ""), str(p.get("support") or "").strip()
    if how not in ("on", "in", "under", "against", "beside", "behind") or not name:
        return None
    try:
        return how, actions.match(name, actions.observe(world, cid).items, "thing").id
    except actions.ActionError:
        return None


async def find(world: World, cid: str, target: str, judge: LLMClient) -> str | None:
    """Resolve an unrecognised name: an existing thing under another word, or a new everyday one.

    Returns its id, or None if there's nothing to find."""
    scene = actions.observe(world, cid)
    said, place = f" {actions.norm(target)} ", world.state.characters[cid].place
    if any(k != place and f" {actions.norm(n)} " in said for k, p in world.module.places.items() for n in (p.name, *p.aliases)):
        return None  # "the garage bench", asked for in the kitchen
    if actions.hides(world, cid, target) or actions.exists(world, target):
        return None  # authored, hidden here or already somewhere else: not ours to make up
    mentioned = actions.mentioned(world, cid, target)
    seen = f"It HAS been mentioned to the player here: {target}.\n" if mentioned else ""
    try:
        resp = await judge.complete(
            FIND.format(setting=world.module.setting.description, place=scene.place, description=scene.description, target=target,
                        listed=_detailed(scene.people + scene.items + scene.carried), mentioned=seen),
            schema=FIND_SCHEMA, max_tokens=200)
        p = resp.parsed
        if isinstance(p, dict) and str(p.get("listed", "")).strip():
            try:
                return actions.match(str(p["listed"]), scene.people + scene.items + scene.carried, "thing").id
            except actions.NotHere:
                pass
            except actions.ActionError:
                return None
        named = isinstance(p, dict) and p.get("plausible") is True and p.get("name") and p.get("description")
        if named:
            return actions.add_found(world, cid, str(p["name"]), str(p["description"]), portable=p.get("fixed") is not True,
                                     lies=_support(world, cid, p), flammable=p.get("burns") is True,
                                     shut=str(p.get("shut") or ""), told=bool(mentioned))
        if not mentioned:
            return None
        # the player was told of it, so it is here whatever the model says; it just stays where it is
        word = actions.norm(target).removeprefix("the ")
        if len(word.split()) > 5:
            return None  # "chase after someone who has left": what they are doing, and not the name of a thing
        return actions.add_found(world, cid, word, mentioned, portable=False, told=True)
    except actions.ActionError:
        raise
    except Exception:  # model down or bad output: simply find nothing
        return None


async def reach_for(world: World, cid: str, target: str, judge: LLMClient) -> str:
    """Before taking: if nothing listed fits, see whether an everyday one is lying around."""
    scene = actions.observe(world, cid)
    try:
        thing = actions.match(target, scene.items, "thing")
        # "a stone" shouldn't mean the stone well
        if actions.portable(world, thing.id) or actions.names_it_exactly(target, thing):
            return target
    except actions.NotHere:
        pass
    return await find(world, cid, target, judge) or target


async def find_person(world: World, cid: str, target: str, judge: LLMClient) -> str:
    """Who is being addressed. Falls back to the current partner, or the only person here."""
    scene = actions.observe(world, cid)
    people = scene.people
    vague = target.strip().lower() in ("", "them", "him", "her", "someone", "anyone")
    if line := phones.on_line(world, cid):  # said into the telephone unless somebody in the room is named
        try:
            return line.id if vague else actions.match(target, [line], "person").id
        except actions.ActionError:
            pass
    if not people and (vague or not scene.crowd):
        raise actions.ActionError("There's nobody here to talk to.")
    partner = world.state.characters[cid].talking_to
    if vague:
        for p in people:
            if p.id == partner:
                return p.id
        if len(people) == 1:
            return people[0].id
        raise actions.Unclear("Who?", target)
    # "a soldier" or "the other guard" asks for someone from the crowd, even where a named person answers to that word
    if scene.crowd and (some := re.match(r"(?:the )?(a|an|another|other|some|any|one of the) (.+)", target.strip(), re.I)):
        article, wanted = some.group(1).lower(), some.group(2)
        if article not in ("another", "other"):
            try:  # someone already called out of this crowd
                return actions.match(wanted, [p for p in people if world.state.things[p.id].origin != "authored"],
                                     "person").id
            except actions.ActionError:
                pass
        return await meet(world, cid, wanted, judge, anyone=True)
    try:
        return actions.match(target, people, "person").id
    except actions.NotHere:
        if not scene.crowd:
            raise
        return await meet(world, cid, target, judge)


def _unshared(world: World, name: str) -> str:
    """A passer-by must not be mistaken for somebody: no first name that is already in use."""
    taken = {w.name.lower().split()[-1 if w.name.lower().startswith("old ") else 0]
             for w in world.state.things.values() if w.kind == "person"}
    words = name.split()
    if not words or words[0].lower() not in taken:
        return name
    return " ".join(words[1:]) or f"Young {name}"


async def meet(world: World, cid: str, target: str, judge: LLMClient, anyone: bool = False) -> str:
    """Pick someone out of the crowd and make them a real, lasting person."""
    scene = actions.observe(world, cid)
    nobody = actions.ActionError(f"You don't see anyone like '{target}' here.")
    # "the miller" or "Piers" means that particular person, never a stand-in from the crowd
    elsewhere = []
    for pid, p_ in world.state.things.items():
        if p_.kind == "person":
            elsewhere.append(actions.Thing(pid, p_.name, p_.description, tuple(p_.aliases)))
    try:
        if not anyone:
            raise actions.ActionError(f"{actions.match(target, elsewhere, 'person').name} isn't here.")
    except actions.NotHere:
        pass
    if target.lower().split()[-1:] and target.lower().split()[-1] in world.module.setting.never_in_crowds:
        raise nobody
    try:
        resp = await judge.complete(
            MEET.format(setting=world.module.setting.description, roles=_roles(world), place=scene.place, crowd=scene.crowd, listed=_names(scene.people),
                        threads=" ".join(actions.common_talk(world)) or "none", target=target),
            schema=MEET_SCHEMA, max_tokens=800)  # a whole person; 350 cut it off mid-reply
        p = resp.parsed
        if str(p.get("listed", "")).strip():
            try:
                return actions.match(str(p["listed"]), scene.people, "person").id
            except actions.NotHere:
                pass
        if p.get("plausible") is not True:
            raise nobody
        words = [w for w in target.lower().split() if w not in ("a", "an", "the", "some")]
        return actions.add_person(world, cid, {
            "name": _unshared(world, str(p["name"]).strip()[:40]), "description": str(p["description"]).strip()[:300],
            "want": str(p.get("want", ""))[:200], "private": str(p.get("private", ""))[:200],
            "knows": [str(k)[:200] for k in p.get("knows", [])][:3],
            "background": str(p.get("background", ""))[:400], "temperament": str(p.get("temperament", ""))[:200], "voice": str(p.get("voice", ""))[:200],
            "lines": [str(k)[:160] for k in p.get("lines", [])][:3],
            "aliases": [" ".join(words)]})  # so "the onion seller" finds them again
    except actions.ActionError:
        raise
    except Exception as e:  # model down or bad output: not the same as there being no such person
        raise actions.ActionError(f"Nobody answered; try again. ({type(e).__name__})") from None
