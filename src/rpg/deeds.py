"""Doing things to the world and to people, and what comes of it: taking, giving, breaking, striking.

Code decides what is possible and what follows. A model is asked once what an unmarked thing is like, and the answer
is stored. Who saw it, whose it was and how they feel about you decide what each of them does.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions, agency, needs, rules
from .save import World
from .world import Event

# how much a thing done in front of people adds to your name in the town
WEIGHT = {"theft": 1, "damage": 1, "violence": 4}
KNOWN_FOR, OUTLAW = 4, 8
NOTICED_AFTER = 240  # minutes before an unseen loss is found
HURT_FOR = 24 * 60

SCHEMA = {"type": "object",
          "properties": {"breakable": {"type": "boolean"}, "portion": {"type": "string"}},
          "required": ["breakable", "portion"]}

# how a gift is taken -> what it does for their opinion of you
GIFT = {"returned": 1, "wanted": 2, "useful": 1, "junk": 0, "insult": -1}
TAKEN = {
    "returned": "It is your own, come back to you.",
    "wanted": "This is something you truly wanted or needed. Let them see it.",
    "useful": "It is a modest, useful thing. Take it as suits you.",
    "junk": "It is worth nothing to you, and you may say so.",
    "insult": "It is an insult or a foul thing to be handed. React to that.",
}

GIFT_SCHEMA = {"type": "object", "properties": {"took": {"type": "string", "enum": ["wanted", "useful", "junk", "insult"]}},
               "required": ["took"]}

GIFT_JUDGE = """In a story, someone hands {name} a thing.
{name}: {description} What they want most: {want}
The thing: {thing}. {about}
How would {name} take it?
wanted: they badly need it or would love it, given who they are. Rare.
useful: an ordinary thing of some use or value to them.
junk: worthless litter, such as stones, sticks or dirt.
insult: filth, a threat or a mockery.
Reply as JSON."""

JUDGE = """A thing in a story: {name}. {description}
breakable: could one person, with bare hands or a small hand tool, visibly damage it? Stone, masonry, earth, water \
and heavy iron: no.
portion: if a small part of it could be taken away in the hand, what that part is called ("a handful of ..."), \
else "". Only loose \
or divisible material has one (sand, soil, cloth, liquid); a whole object, or one of a set, does not.
Reply as JSON."""


async def traits(world: World, iid: str, judge: LLMClient) -> tuple[bool, str]:
    """(can it be damaged, what a takeable part of it is called)."""
    thing, spec = world.state.things[iid], world.module.items.get(iid)
    if spec and spec.breakable is not None:
        return spec.breakable, spec.portion
    if iid in world.state.judged:
        return world.state.judged[iid]["breakable"], world.state.judged[iid]["portion"]
    if thing.portable:
        return True, ""
    try:
        resp = await judge.complete(JUDGE.format(name=thing.name, description=thing.description), schema=SCHEMA,
                                    max_tokens=80)
        got = {"breakable": bool(resp.parsed["breakable"]), "portion": str(resp.parsed["portion"])[:60].strip()}
    except Exception:
        return False, ""  # not remembered: ask again another time
    world.commit(Event(type="judged", data={"item": iid, **got}))
    return got["breakable"], got["portion"]


def owner(world: World, iid: str) -> str:
    source = world.state.parts.get(iid, iid)
    if (thing := world.state.things.get(source)) and thing.kind == "person":
        return source
    spec = world.module.items.get(source)
    return spec.owner if spec else ""


def awake_here(world: World, cid: str) -> list[str]:
    return [p.id for p in actions.observe(world, cid).people
            if world.state.woken.get(p.id, 0) > world.state.minute or not asleep(world, p.id)]


def asleep(world: World, pid: str) -> bool:
    block = actions.current_block(world, pid)
    return bool(block and block.state == "asleep")


def rouse(world: World, cid: str) -> list[str]:
    """Noise wakes whoever is sleeping here. Returns who was woken."""
    woken = [p.id for p in actions.observe(world, cid).people if p.id not in awake_here(world, cid)]
    if woken:
        world.commit(Event(type="woken", character=cid, data={"people": woken, "until": world.state.minute + 60}))
    return woken


def shut_out(world: World, cid: str, pid: str) -> bool:
    return bool(actions.barred(world, cid, pid))


def offence(world: World, cid: str, kind: str, what: str, victim: str = "",
            item: str = "") -> list[tuple[str, str]]:
    """Record a wrong. Returns what each witness does about it: (person, "object"|"demand"|"call"|"flee"|"ignore")."""
    s, name = world.state, world.state.characters[cid].name
    if kind != "theft":  # blows and breakage are loud
        rouse(world, cid)
    seen_by = sorted(awake_here(world, cid), key=lambda p: p != victim)  # whoever it was done to speaks first
    reactions = []
    if seen_by:
        world.commit(Event(type="word_out", character=cid, data={
            "text": f"{name} {what}.", "holders": seen_by, "about": [victim] if victim in world.module.people else []}))
    for pid in seen_by:
        friend = s.regard_of(pid, cid) >= 2 and kind != "violence" and pid != victim
        actions.remember(world, cid, pid, f"You saw it: {name} {what}.")
        if friend:
            reactions.append((pid, "ignore"))
            continue
        delta = -3 if pid == victim and kind == "violence" else -2 if pid == victim or kind == "violence" else -1
        world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": delta}))
        act = ("flee" if pid == victim and kind == "violence" else "demand" if pid == victim
               else "call" if kind == "violence" else "object")
        reactions.append((pid, act))
    if any(act != "ignore" for _, act in reactions):
        _tally(world, cid, kind, what)
        if victim:  # seen done: word of it reaches whoever it was done to
            needs.grudge(world, cid, victim, kind, what, world.state.parts.get(item, item))
        agency.respond(world, cid, kind, what, victim, seen_by)
    elif victim and victim not in seen_by and kind != "violence":
        world.commit(Event(type="missed", data={"person": victim, "who": cid, "what": what,
                                                "due": s.minute + NOTICED_AFTER}))
    return reactions


def _tally(world: World, cid: str, kind: str, what: str) -> None:
    """Enough wrongs done in the open and the whole town knows your name."""
    s, name = world.state, world.state.characters[cid].name
    before = s.standing.get(cid, 0)
    after = before + WEIGHT[kind]
    news = ""
    if before < OUTLAW <= after:
        news = f"{name} is not to be traded with or let in anywhere: they have done too much harm here."
    elif before < KNOWN_FOR <= after:
        news = f"Word is going round that {name} takes, breaks and strikes as they please."
    world.commit(Event(type="stood", character=cid, data={"to": after, "news": news}))
    law = world.module.law
    if law and law not in s.gone:
        world.commit(Event(type="believed", data={"person": law, "text": f"{name} {what}.", "held": "believe",
                                                  "about": "", "from": "people in the town", "backing": 0,
                                                  "matter": ""}))


def lost_things(world: World) -> None:
    """Owners notice, in time, what went while nobody was looking. They do not yet know who."""
    for loss in list(world.state.missed):
        if world.state.minute >= loss["due"]:
            actions.remember(world, loss["who"], loss["person"], "Something of yours has been taken or broken. You did not see who.")
            world.commit(Event(type="noticed", data={"person": loss["person"], "due": loss["due"]}))


async def take(world: World, cid: str, what: str, judge: LLMClient) -> tuple[str, list[tuple[str, str]]]:
    """Take a thing, or a part of one. Returns (what happened, how witnesses react)."""
    scene, was = actions.observe(world, cid), ""
    part = re.match(r"(?:a |an |some )?(?:handful|piece|bit|little|some|chunk|part|sample) (?:of )?(?:the )?(.+)",
                    what.strip(), re.I)
    try:
        thing = actions.match(part.group(1) if part else what, scene.items, "thing")
    except actions.NotHere:
        thing = None
    if thing and (part or not actions.portable(world, thing.id)):
        _, portion = await traits(world, thing.id, judge)
        if not portion:
            raise actions.ActionError(f"The {thing.name} isn't something you can carry off.")
        if any(t.name == portion for t in scene.carried):
            raise actions.ActionError(f"You already have {portion}.")
        left = next((t for t in scene.items if t.name == portion and world.state.parts.get(t.id) == thing.id), None)
        if left:  # the piece put down earlier, not a fresh one
            world.commit(Event(type="took", character=cid, data={"item": left.id}))
        else:
            iid = f"part{sum(1 for i in world.state.things if i.startswith('part')) + 1}"
            known = [c.text for k, c in world.module.clues.items()
                     if c.source == thing.id and k in world.state.characters[cid].clues]
            world.commit(Event(type="made", character=cid, data={
                "item": iid, "name": portion, "of": thing.id,
                "description": " ".join([f"Taken from the {thing.name}.", *known])}))
        got_name, got_id = portion, thing.id
    else:
        lay, high = dict(world.state.placed), {i for i, x in world.module.items.items() if x.high and i not in world.state.lowered}
        got = actions.take(world, cid, what)
        got_name, got_id = f"the {got.name}", got.id
        if (link := lay.get(got.id)) and link[1] in world.state.things:
            was = f"It was {link[0]} the {world.state.things[link[1]].name}."
        elif got.id in high:
            was = "It was high up, out of ordinary reach."
    theirs = owner(world, got_id)
    spec = world.module.items.get(got_id)
    if spec and spec.high and any(n.gift == got_id and k not in world.state.needs_met
                                  for k, n in world.module.needs.items()):
        theirs = ""  # got down for them, who could not get it themselves
    said = f"You take {got_name}." + (f"{actions.ASIDE}{was}" if was else "")
    if not theirs:
        return said, []
    return said, offence(world, cid, "theft", f"took {got_name}", theirs, got_id)


async def smash(world: World, cid: str, what: str, judge: LLMClient, using: str = "") -> tuple[str, list[tuple[str, str]], dict | None]:
    scene = actions.observe(world, cid)
    thing = actions.match(what, scene.items + scene.carried, "thing")
    breakable, _ = await traits(world, thing.id, judge)
    if not breakable:
        raise actions.ActionError(f"You can do nothing to harm the {thing.name}.")
    if thing.id in world.state.broken:
        raise actions.ActionError(f"The {thing.name} is already broken.")
    got = actions.attempt(world, cid, f"break the {thing.name}", "Strength", "", "easy", "low")
    if got["tier"] not in rules.TIERS[2:]:
        return f"You go at the {thing.name}, and it holds.", [], got
    world.commit(Event(type="broke", character=cid, data={"item": thing.id}))
    # what is nobody's in particular still matters to whoever keeps the place
    theirs = owner(world, thing.id) or world.module.places[world.state.characters[cid].place].keeper
    wrong = offence(world, cid, "damage", f"broke the {thing.name}", theirs, thing.id) if theirs else []
    tool = next((t for t in actions.observe(world, cid).carried
                 if using and using.lower().removeprefix("the ") in t.name.lower()), None)
    return f"You break the {thing.name}{f' with the {tool.name}' if tool else ''}, and only that.", wrong, got


def recipient(world: World, cid: str, to: str) -> actions.Thing:
    """Who something is being handed to: named, or whoever you are dealing with."""
    scene = actions.observe(world, cid)
    person = actions.match(to, scene.people, "person") if to else None
    if person is None:
        partner = world.state.characters[cid].talking_to
        person = next((p for p in scene.people if p.id == partner), None) or (
            scene.people[0] if len(scene.people) == 1 else None)
    if person is None:
        raise actions.ActionError("Give it to whom?")
    return person


async def give(world: World, cid: str, what: str, to: str, judge: LLMClient) -> tuple[str, str, str]:
    """Hand something over. Returns (what happened, the person, how they are to take it)."""
    thing = actions.match(what, actions.observe(world, cid).carried, "thing")
    person = recipient(world, cid, to)
    key = f"{person.id}|{thing.name.lower()}"
    took = await _taken(world, person.id, thing.id, key, judge)
    world.commit(Event(type="gave", character=cid, data={"item": thing.id, "person": person.id}))
    # the same kind of present only wins them over the first time, so a pocketful is no better than one
    delta = 0 if key in world.state.gifts and took != "returned" else GIFT[took]
    world.commit(Event(type="gifted", character=cid, data={"key": key, "took": took}))
    if delta:
        world.commit(Event(type="regarded", character=cid, data={"person": person.id, "delta": delta}))
    actions.remember(world, cid, person.id, f"{world.state.characters[cid].name} gave you {thing.name}.")
    warmth = " They think better of you." if delta > 0 else " They think worse of you." if delta < 0 else ""
    return (f"You give the {thing.name} to {person.name}, who has it now and does not hand it back.{warmth}",
            person.id, TAKEN[took])


async def _taken(world: World, pid: str, iid: str, key: str, judge: LLMClient) -> str:
    """How this person takes this thing. The town decides where it says; otherwise a model, once."""
    if owner(world, iid) == pid:
        return "returned"
    spec = world.module.people.get(pid)
    if spec and world.state.parts.get(iid, iid) in spec.wants:
        return "wanted"
    if key in world.state.gifts:
        return world.state.gifts[key]
    them, thing = world.state.things[pid], world.state.things[iid]
    try:
        resp = await judge.complete(GIFT_JUDGE.format(name=them.name, description=them.description,
                                                      want=spec.want if spec else "nothing known",
                                                      thing=thing.name, about=thing.description),
                                    schema=GIFT_SCHEMA, max_tokens=60)
        return resp.parsed["took"] if resp.parsed["took"] in GIFT else "junk"
    except Exception:
        return "junk"


def strike(world: World, cid: str, pid: str, using: str = "",
           thrown: bool = False) -> tuple[str, list[tuple[str, str]], dict, list[str]]:
    """One blow. Nobody can be killed by it, on either side: that waits for real combat."""
    name = world.state.things[pid].name
    weapon = next((t for t in actions.observe(world, cid).carried
                   if using and using.lower().removeprefix("the ") in t.name.lower()), None)
    how = "" if not weapon else f" with the {weapon.name}"
    if weapon and thrown:
        actions.drop(world, cid, weapon.name)
        how = f" by throwing the {weapon.name}"
    got = actions.attempt(world, cid, f"strike {name}", "Strength", "Fighting", "routine", "none")
    hurts: list[str] = []
    landed = got["tier"] in rules.TIERS[2:]
    world.commit(Event(type="assaulted", character=cid, data={"person": pid, "landed": landed,
                                                              "with": weapon.name if weapon else ""}))
    if landed:
        world.commit(Event(type="struck", character=cid, data={"person": pid, "until": world.state.minute + HURT_FOR,
                                                            "using": using}))
        said = f"Your blow{how} lands on {name}."
    else:
        said = f"You go for {name}{how} and miss your mark."
        if got["tier"] == rules.TIERS[0] and world.state.characters[cid].wound < len(world.module.rules.wounds) - 2:
            hurts = actions.harm(world, cid, 1)
            said += f" {name} gives you one back."
    reactions = offence(world, cid, "violence", f"{'struck' if landed else 'attacked'} {name}{how}", pid)
    return said, reactions, got, hurts


BLOW = re.compile(r"(?i)\b(hit|punch|kick|stab|strike|attack|slash|swing|throw|hurl|shoot|slap|shove|push|beat|smash|"
                  r"kill|cut|headbutt|bash|club|smack|thump|thwack|tackle|choke|trip|break|fight|lunge|charge|whack|clobber)\w*|"
                  r"\bknock\w* (him|her|them|\w+) (out|down|over)\b|\bthrew\b|\bstruck\b")
THREAT = re.compile(r"(?i)\b(or (i'll|i will)|or else)\b.*")


def means_harm(words: str) -> bool:
    """Did they type a blow? Very short lines are taken as they were read."""
    return len(words.split()) < 3 or bool(BLOW.search(THREAT.sub("", words)))


def handled(world: World, pid: str) -> tuple[str, list[tuple[str, str]]]:
    """Laying hands on somebody without meaning harm: they stay put, and have something to say about it."""
    name = world.state.things[pid].name
    return f"You try to handle {name}, who is not hurt and does not go anywhere.", [(pid, "handled")]


REACTION = {
    "handled": "You will not be pushed or pulled about, and say so.",
    "object": "You do not like what you just saw, and say so.",
    "demand": "That was done to what is yours. Demand it be put right.",
    "call": "You shout for others, and say what you saw.",
    "unbacked": "They tried it with nothing to make it good. Answer as you would: doubt them or warn them off, without naming anything that would change your mind.",
    "flee": "You have been attacked. React as you would, and get clear.",
}


def standing_text(world: World, cid: str) -> str:
    n = world.state.standing.get(cid, 0)
    return "" if n <= 0 else "talked about" if n < KNOWN_FOR else "notorious" if n < OUTLAW else "outlaw"
