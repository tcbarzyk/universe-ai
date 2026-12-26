"""What people do of their own accord: one queue of what each means to do, and one loop that carries it out.

Something happens; those who saw it pick a response from what they are able to do; it takes real time; and when it
is done others may respond in turn. Code chooses. Models only supply the words.

Verbs: confront, tell, shun (from talk), move (a town's own change to what is at stake), report (take it to whoever
keeps order), summon (have someone with force act), arrest (go and demand that the player come).
"""

from __future__ import annotations

import heapq

from orchestrator.llm import LLMClient

from . import actions, rules
from .save import World
from .world import Event

SOCIAL = ("confront", "tell", "visit", "shun")
AGAINST_YOU = ("report", "summon", "arrest")
KNOWN_FOR = 4  # once you are known for this much, you are harder to forgive
HASTE = 8  # nobody with news to carry takes longer than this to get anywhere
BEAT = 5  # the least time a turn takes while someone is on their way, so that they arrive as you play
LIE_LOW = 30  # how long before they look again for someone who has gone where they will not follow
AGAIN = 240  # minutes after you slip away before they come again
SERVED = 8 * 60  # the hour a night in the lockup ends


def reachable(world: World, a: str, b: str) -> bool:
    """Is there any way on foot from one to the other?"""
    seen, queue = {a}, [a]
    while queue:
        for nxt in world.module.exits(queue.pop()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return b in seen


def travel(world: World, a: str, b: str) -> int:
    best, queue = {a: 0}, [(0, a)]
    while queue:
        cost, here = heapq.heappop(queue)
        if here == b:
            return cost
        for nxt, minutes in world.module.exits(here).items():
            if cost + minutes < best.get(nxt, 1 << 30):
                best[nxt] = cost + minutes
                heapq.heappush(queue, (cost + minutes, nxt))
    return 60


def hurry(world: World, who: str, to: str) -> int:
    start = world.state.things[who].at
    return max(2, min(HASTE, travel(world, start, to) if start and to else HASTE))


def under_way(world: World) -> bool:
    """Is anyone on the road to do something? While they are, time should be passing."""
    return any(p.get("now") and p["who"] not in world.state.gone for p in world.state.plans)


def depart(world: World, cid: str) -> list[dict]:
    """Those who have announced they are going, go. Returns the plans of those who left your side."""
    s, seen = world.state, []
    for p in list(s.plans):
        who = p["who"]
        if p["do"] == "task" or not p.get("now") or p.get("left") or who in s.gone or actions.confined(world, who) or not s.things[who].at or p["due"] <= s.minute:
            continue
        if s.things[who].at == s.characters[cid].place:
            seen.append(p)
        world.commit(Event(type="departed", character=cid, data={"who": who, "until": p["due"] + 720}))
    return seen


def with_power(world: World, power: str) -> str:
    return next((pid for pid, p in world.module.people.items()
                 if power in p.powers and pid not in world.state.gone), "")


WHERE_IS = """{teller} said this to {name}: {said}
{name} is looking for {sought}. Does it tell {name} where {sought} is, or that {sought} is here?
about: true only if these words are about {sought}. A question about something else, or a place named for another \
reason, is false.
place: the one of these places it says, or "here" for where {teller} is, or "" if it does not say. If it only names \
something it is in, on or by, give that thing's name.
Places: {places}
Reply as JSON: {{"about": false, "place": ""}}"""
WHERE_SCHEMA = {"type": "object", "properties": {"about": {"type": "boolean"}, "place": {"type": "string"}},
                "required": ["about", "place"]}


async def told_where(world: World, cid: str, who: str, said: str, judge: LLMClient) -> str:
    """Someone looking for a person has been spoken to. If that told them where, they set off.
    Returns what they should get across in their reply, or ""."""
    spec = world.module.people.get(who)
    sought = spec.seeks if spec else ""
    if not sought or sought in world.state.gone or who in world.state.gone or actions.confined(world, who):
        return ""
    s = world.state
    thing = s.things[sought].kind == "item"
    have = s.things[sought].at == who if thing else s.things[who].at == s.things[sought].at
    if have or any(p["who"] == who and p["do"] == "find" for p in s.plans):
        return ""
    name, lost = s.things[who].name, s.things[sought].name
    places = world.module.places
    try:
        resp = await judge.complete(WHERE_IS.format(teller=s.characters[cid].name, name=name, sought=lost, said=said,
                                                    places="; ".join(p.name for p in places.values())),
                                    schema=WHERE_SCHEMA, max_tokens=60)
        told = actions.norm(str(resp.parsed["place"])) if resp.parsed.get("about", True) else ""
    except Exception:
        return ""
    at = s.characters[cid].place if told == "here" else next(
        (k for k, p in places.items() if told and told in map(actions.norm, (p.name, *p.aliases))), "")
    if not at:  # "in the lost property box" is wherever the box is
        at = next((i.place for i in world.module.items.values()
                   if i.place in places and told in map(actions.norm, (i.name, *i.aliases))), "")
    # a way still shut: as far as their own side of it. Somewhere with no way on foot, the player is the guide
    start = s.things[who].at if world.module.exits(s.things[who].at) else s.characters[cid].place
    others = [x for p in world.module.paths if at in p.between and p.barred for x in p.between if x != at]
    if others and not actions.walkable(world, start, at):
        at = next((x for x in others if actions.walkable(world, start, x)), others[0])
    if not at or at == s.things[who].at and not thing:
        return ""
    world.commit(Event(type="planned", character=cid, data={
        "who": who, "do": "find", "target": sought, "to": sought, "at": at, "tries": 0, "now": True,
        "text": "you have been told where they are", "due": s.minute + hurry(world, who, at)}))
    return f"takes this as true without arguing, and says they are going to {lost} this moment"


def arrive(world: World, cid: str) -> list[str]:
    """Whoever set off to find somebody gets there."""
    out = []
    for p in [x for x in world.state.plans if x["do"] == "find" and x["due"] <= world.state.minute]:
        who, sought, at = p["who"], world.state.things[p["target"]], p["at"]
        name, here = world.state.things[who].name, at == world.state.characters[cid].place
        came = world.state.things[who].at != at
        # a thing is not something to stay beside: they are free again once they have looked
        world.commit(Event(type="found_way", character=cid, data={
            "who": who, "at": at, "until": world.state.minute + 30 if sought.kind == "item" else 10**9}))
        if here and came:
            out.append(f"{name} arrives, looking for {sought.name}.")
        if sought.kind != "item":
            continue
        if sought.at == at and sought.portable:  # told where it is, they know where to put their hand
            need = next((k for k, n in world.module.needs.items()
                         if n.who == who and n.gift == p["target"] and k not in world.state.needs_met), "")
            if sought.hidden is not None:
                world.commit(Event(type="revealed", character=cid, data={"items": [p["target"]], "minutes": 0}))
            world.commit(Event(type="came_upon", character=cid, data={
                "who": who, "item": p["target"], "place": at, "culprit": "", "need": need}))
            if here:
                out.append(f"{name} takes up the {sought.name}.")
        elif here:
            out.append(f"{name} looks for the {sought.name} and does not find it.")
    return out


def law(world: World) -> str:
    who = world.module.law
    return who if who and who not in world.state.gone else ""


def in_hand(world: World, cid: str) -> bool:
    """Something is already being done about this character."""
    s = world.state
    return cid in s.demands or cid in s.held_until or any(p["do"] in AGAINST_YOU and p["target"] == cid
                                                          for p in s.plans)


def plan(world: World, who: str, do: str, cid: str, what: str, to: str = "", tries: int = 0, delay: int = 0) -> None:
    """Set someone off: to another person, or to the player where they are now."""
    s = world.state
    there = s.things[to].at or world.module.people[to].place if to else s.characters[cid].place
    beside = do == "arrest" and not delay and s.things[who].at == s.characters[cid].place
    due = s.minute if beside else s.minute + delay + hurry(world, who, there)
    world.commit(Event(type="planned", character=cid, data={
        "who": who, "do": do, "target": cid, "to": to, "at": there, "text": what, "due": due, "tries": tries, "now": not delay and not beside}))


def take_further(world: World, who: str, cid: str, what: str) -> bool:
    """This person means to see something done about it. Returns whether that set anyone moving."""
    if in_hand(world, cid):
        return False
    person = world.module.people.get(who)
    powers = person.powers if person else []
    force, keeper = with_power(world, "detain"), law(world)
    if "detain" in powers:
        plan(world, who, "arrest", cid, what)
    elif "order" in powers and force:
        plan(world, who, "summon", cid, what, to=force)
    elif keeper and keeper != who:
        plan(world, who, "report", cid, what, to=keeper)
    else:
        return False
    return True


def respond(world: World, cid: str, kind: str, what: str, victim: str, witnesses: list[str]) -> None:
    """After a wrong done in the open, decide who does more than speak. One is enough to start it."""
    s = world.state
    # blows and breakage are taken further at once; a theft only when it is not the first thing
    grave = kind != "theft" or s.standing.get(cid, 0) >= 2
    if not grave:
        return
    people = world.module.people
    if kind != "theft" and in_hand(world, cid):
        world.commit(Event(type="charged", character=cid, data={"what": what}))
        keeper = law(world)
        if victim and keeper and victim != keeper and not any(
                p["who"] == victim and p.get("target") == cid for p in s.plans):
            plan(world, victim, "report", cid, what, to=keeper)
        return

    def rank(pid: str) -> tuple:
        person = people.get(pid)
        powers = person.powers if person else []
        return (0 if "detain" in powers else 1 if "order" in powers else 2, person.bold if person else 0)

    for pid in sorted(witnesses, key=rank):  # whoever has the power acts; failing that, whoever would rather run
        person = people.get(pid)
        friend = s.regard_of(pid, cid) >= 2 and kind != "violence"
        stays = person and person.bold >= 2 and not person.powers  # settles things themselves
        if not friend and not stays and take_further(world, pid, cid, what):
            return


def drop(world: World, cid: str, who: str) -> bool:
    """Talked out of it. Returns whether they had meant to do anything."""
    had = any(p["who"] == who and p["target"] == cid for p in world.state.plans)
    if had:
        world.commit(Event(type="forgone", character=cid, data={"who": who}))
    return had


def heading(world: World, pid: str) -> str:
    """Where someone who has something in mind is going to do it."""
    for p in world.state.plans:
        if p["who"] == pid and p["do"] == "task" and p["leg"]:
            return p["leg"]
        if p["who"] == pid and p["do"] == "move":
            return world.module.moves[p["move"]].at
        if p["who"] == pid and p["do"] in ("confront", "tell", "visit"):
            return world.state.things[p["target"]].at
    return ""


def next_due(world: World, here: str) -> tuple[int | None, bool]:
    """The next minute at which something happens of its own accord, and whether it would happen in front of you."""
    s, due = world.state, []
    later = lambda minute: minute if minute > s.minute else s.minute + 60  # overdue: they were busy, look again soon
    for p in s.plans:
        if p["who"] in s.gone or actions.confined(world, p["who"]):
            continue
        if p["do"] == "task":
            when = later(free_at(world, p["who"], max(p["due"], s.minute)))
            due.append((when, p["leg"] == here))  # worth stopping for only if they are coming to you
        elif p["do"] == "move":
            due.append((later(p["due"]), world.module.moves[p["move"]].at == here))
        elif p["do"] in SOCIAL:
            if p["target"] not in s.gone:
                when = later(free_at(world, p["who"], max(p["due"], s.minute)))
                due.append((when, s.things[p["target"]].at == here and p["do"] != "shun"))
        else:
            where = s.things[p["to"]].at if p["to"] else s.characters[p["target"]].place
            coming = where == here and not (p["do"] == "arrest" and world.module.places[here].wild)
            due.append((later(p["due"]), coming))  # someone leaving is no reason to stop waiting
    due += [(later(loss["due"]), False) for loss in s.missed]
    due += [(later(until), True) for until in s.held_until.values()]
    return min(due, default=(None, False))


def free_at(world: World, pid: str, minute: int) -> int:
    for later in range(minute, minute + 24 * 60, 15):
        block = world.module.block_at(pid, later)
        if block is None or block.state != "asleep":
            return later
    return minute


def release(world: World, cid: str) -> bool:
    s = world.state
    if cid not in s.held_until or s.minute < s.held_until[cid]:
        return False
    world.commit(Event(type="released", character=cid, data={}))
    world.commit(Event(type="stood", character=cid,  # the debt is paid, though not forgotten
                       data={"to": min(s.standing.get(cid, 0), KNOWN_FOR - 1), "news": ""}))
    return True


def detain(world: World, cid: str, by: str) -> str:
    s = world.state
    morning = (s.minute // (24 * 60)) * 24 * 60 + SERVED
    until = morning if morning - s.minute >= 4 * 60 else morning + 24 * 60
    lockup = world.module.lockup or s.characters[cid].place
    world.commit(Event(type="detained", character=cid, data={"at": lockup, "until": until, "by": by}))
    actions.remember(world, cid, by, f"You locked {s.characters[cid].name} up until morning.")
    return (f"{s.things[by].name} takes you by the arm. You are shut in {world.module.places[lockup].name} "
            f"until morning. You can wait it out, or try to break out.")


ARMS = {"type": "object", "properties": {"weapons": {"type": "array", "items": {"type": "string"}}},
        "required": ["weapons"]}
ARMS_JUDGE = """A prisoner is being searched. Which of these would be taken from them as a weapon? Only things made or
plainly fit for hurting people. Things: {things}
Reply as JSON: {{"weapons": ["<name>"]}}"""


async def disarm(world: World, cid: str, judge: LLMClient) -> str:
    """Whoever locked you up takes your weapons and keeps them."""
    s = world.state
    by = s.locked_by.get(cid)
    if cid not in s.held_until or not by:
        return ""
    carried = actions.observe(world, cid).carried
    flagged = [t for t in carried if getattr(world.module.items.get(t.id), "weapon", False)]
    unsure = [t for t in carried if t.id not in world.module.items]
    if unsure:
        try:
            resp = await judge.complete(ARMS_JUDGE.format(things=", ".join(t.name for t in unsure)),
                                        schema=ARMS, max_tokens=80)
            named = {actions.norm(str(x)) for x in resp.parsed.get("weapons", [])}
        except Exception:
            named = set()
        flagged += [t for t in unsure if actions.norm(t.name) in named]
    if not flagged:
        return ""
    victims = sorted({g["who"] for g in s.grudges if g["by"] == cid})
    world.commit(Event(type="confiscated", character=cid,
                       data={"by": by, "items": [t.id for t in flagged], "victims": victims}))
    what = ", ".join(t.name for t in flagged)
    actions.remember(world, cid, by, f"You took the {what} off {s.characters[cid].name} and are keeping it.")
    return f"{s.things[by].name} searches you and keeps your {what}."


def reclaim(world: World, cid: str) -> str:
    """Asked for them back: yes, once nobody who was wronged still turns you away."""
    s = world.state
    held = s.seized[cid]
    keeper = s.things[held["by"]].name
    sore = [s.things[p].name for p in held["victims"] if actions.barred(world, cid, p)]
    if sore:
        return f"{keeper} will not hand them back while {' and '.join(sore)} {'holds' if len(sore) == 1 else 'hold'} it against you."
    names = ", ".join(s.things[i].name for i in held["items"] if s.things[i].at == held["by"])
    world.commit(Event(type="reclaimed", character=cid, data={"by": held["by"]}))
    return f"{keeper} gives you back your {names}." if names else f"{keeper} no longer has them."


def plead(world: World, cid: str, who: str) -> tuple[dict, bool]:
    """Apologise, explain or argue someone out of acting against you."""
    harder = "hard" if world.state.standing.get(cid, 0) >= KNOWN_FOR else "routine"
    got = actions.attempt(world, cid, f"talk {world.state.things[who].name} round", "Charisma", "Persuasion",
                          harder, "none")
    won = got["tier"] in rules.TIERS[2:]
    if won:
        drop(world, cid, who)
        if world.state.demands.get(cid, {}).get("by") == who:
            world.commit(Event(type="settled", character=cid, data={}))
    return got, won


def slip_away(world: World, cid: str, roll_name: str, difficulty: str) -> tuple[dict, bool]:
    """Run from a demand, or break out of the lockup. Success leaves you wanted."""
    got = actions.attempt(world, cid, roll_name, "Dexterity", "", difficulty, "none")
    ran = got["tier"] in rules.TIERS[2:]
    if ran:
        demand = world.state.demands.get(cid)
        by = demand["by"] if demand else world.state.locked_by.get(cid) or with_power(world, "detain")
        if demand:
            world.commit(Event(type="settled", character=cid, data={}))
        if cid in world.state.held_until:
            world.commit(Event(type="released", character=cid, data={}))
        name = world.state.characters[cid].name
        world.commit(Event(type="stood", character=cid, data={
            "to": world.state.standing.get(cid, 0) + 2, "news": f"{name} ran from the law and is wanted."}))
        if by:
            plan(world, by, "arrest", cid, "running from the law", delay=AGAIN)
    return got, ran


def run_against_you(world: World) -> list[dict]:
    """Carry out what is due that concerns the player. Returns what was done, for telling."""
    done = []
    for p in [x for x in world.state.plans if x["do"] in AGAINST_YOU]:
        s = world.state
        who, cid, what = p["who"], p["target"], p["text"]
        if p not in s.plans or who in actions.seated(world) or s.ending is not None or s.minute < p["due"] or who in s.gone:
            continue
        name = s.characters[cid].name
        there = s.things[p["to"]].at if p["to"] else s.characters[cid].place
        if not there:
            continue  # whoever they want is on the road themselves
        here = s.characters[cid].place
        if p["do"] == "arrest":  # they follow you, wherever you have got to, except into the wild
            if world.module.places[here].wild:
                world.commit(Event(type="deferred", character=cid,
                                   data={"who": who, "do": p["do"], "until": s.minute + LIE_LOW}))
                continue
            there = here
        world.commit(Event(type="carried", character=cid, data={"who": who, "do": p["do"], "at": there,
                                                                "until": s.minute + 30}))
        if p["do"] in ("report", "summon"):
            to = p["to"]
            teller = s.things[who].name
            actions.remember(world, cid, to, f"{teller} came to you: {name} {what}.")
            world.commit(Event(type="believed", data={"person": to, "text": f"{name} {what}.", "held": "believe",
                                                      "about": "", "from": teller, "backing": 0, "matter": ""}))
            if p["do"] == "report":
                take_further(world, to, cid, what)
            else:
                plan(world, to, "arrest", cid, what)
        elif cid not in s.held_until and cid not in s.demands:
            world.commit(Event(type="demanded", character=cid, data={"by": who, "text": what}))
        done.append({**p, "at": there, "seen": there == here})
    return done


def intention(world: World, p: dict) -> str:
    """What someone says they mean to do, so that their talk matches what they will do."""
    s = world.state
    if p["do"] == "move":
        return f"go to {world.module.places[world.module.moves[p['move']].at].name}"
    if p["do"] == "find":
        return f"go and find {s.things[p['target']].name}"
    if p["do"] in SOCIAL:
        return f"take it up with {s.things[p['target']].name}"
    name = s.characters[p["target"]].name
    if p["do"] == "arrest":
        return f"find {name} and take them in hand for what they did"
    to = s.things[p["to"]].name
    if p["do"] == "summon":
        return f"go to {to} and have {name} taken in hand"
    return f"go to {to} and tell them what {name} did"
