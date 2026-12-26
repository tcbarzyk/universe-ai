"""Telephones: who can be rung, who is on the line, and who hears what (D-045).

A line joins two places. Nobody on it can see the other end, and nothing but words goes along it.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions
from .module import ModuleDef
from .save import World
from .world import CARRIED, Event, clock_text

RINGS = 10  # minutes a telephone rings before whoever it is gives up
ANSWER = re.compile(r"(?i)^\s*(?:i )?(?:answer|pick ?up|get)(?: (?:the |that )?(?:tele)?phone| it| that| the call)?\s*[.!]*\s*$")
MESSAGES = re.compile(r"(?i)\b(?:play|listen to|check|hear)\b.{0,20}\b(?:messages?|answering machine|answerphone)\b")

PROMPT = """
There are telephones here. Two more actions:
- call: ring somebody who is elsewhere on the telephone (target = who). Calling out to somebody in the room is talk.
- hang_up: end a telephone call.
- answer: pick up a telephone that is ringing.
- messages: play back messages left on a telephone.
When "Currently talking with" is somebody on the telephone, anything the player says aloud is talk to that person,
statements and questions alike, even about a thing in front of the player ("it's here, what's in it?"). Only something
plainly done by hand ("open it", "look at the card") is anything else."""


def enabled(module: ModuleDef) -> bool:
    return any(p.phone for p in module.places.values()) or any("calls" in i.abilities for i in module.items.values())


def carries(world: World, holder: str) -> bool:
    return any(world.state.things[i].at == holder for i, spec in world.module.items.items()
               if "calls" in spec.abilities and i in world.state.things)


def has_telephone(world: World, cid: str) -> bool:
    return world.module.places[world.state.characters[cid].place].phone or carries(world, CARRIED + cid)


def reachable(world: World, pid: str) -> bool:
    at = world.state.things[pid].at
    return pid not in world.state.gone and at in world.module.places and (
        world.module.places[at].phone or carries(world, pid))


def numbers(world: World, cid: str) -> list[str]:
    listed = [p for p, spec in world.module.people.items() if spec.listed]
    return list(dict.fromkeys(listed + world.state.characters[cid].numbers))


def on_line(world: World, cid: str) -> actions.Thing | None:
    """Who is on the line, so long as neither end has left its telephone."""
    c = world.state.characters[cid]
    if not c.call or world.state.things[c.call].at != c.call_at or not reachable(world, c.call) \
            or not has_telephone(world, cid) or world.state.things[c.call].at == c.place:  # face to face now
        return None
    person = world.state.things[c.call]
    return actions.Thing(c.call, person.name, person.description, tuple(person.aliases))


BY_HAND = ("give", "come")  # what cannot be done for somebody at the other end of a line


def apart(world: World, cid: str, pid: str) -> bool:
    return world.state.things[pid].at != world.state.characters[cid].place


def noted(world: World, cid: str, item: str) -> list[str]:
    """Numbers written on a thing that has been looked over."""
    spec = world.module.items.get(item)
    out = []
    for pid in spec.numbers if spec else []:
        if pid not in numbers(world, cid):
            world.commit(Event(type="numbered", character=cid, data={"person": pid}))
            out.append(f"You note down a number for {world.state.things[pid].name}.")
    return out


def _who(world: World, target: str) -> str:
    said = actions.norm(re.sub(r"(?i)\b(up|the|on the (?:tele)?phone|again|back)\b", " ", target))
    for pid in world.module.people:
        thing = world.state.things[pid]
        names = [actions.norm(n) for n in (thing.name, *thing.aliases)]
        if said and (said in names or set(said.split()) <= set(names[0].split())):
            return pid
    return ""


def ring(world: World, cid: str, target: str) -> list[str]:
    if not has_telephone(world, cid):
        raise actions.ActionError("There is no telephone here.")
    pid = _who(world, target)
    if not pid:
        raise actions.ActionError("Ring who?" if not target.strip() else f"You know of nobody called {target} to ring.")
    name = world.state.things[pid].name
    if world.state.things[pid].at == world.state.characters[cid].place:
        raise actions.ActionError(f"{name} is right here.")
    if pid not in numbers(world, cid):
        raise actions.ActionError(f"You don't have a number for {name}.")
    out = [] if not (line := on_line(world, cid)) else hang_up(world, cid)
    if line and line.id == pid:
        return [f"You are already speaking to {name}."]
    if world.state.minute < world.state.cut_off.get(pid, [0])[0]:
        world.commit(Event(type="rang", character=cid, data={"person": pid, "answered": False, "minutes": 1}))
        return out + [f"You ring {name}. They will not pick up, not yet."]
    block = actions.current_block(world, pid)
    answered = reachable(world, pid) and not (block and block.state == "asleep")
    refused = answered and bool(actions.barred(world, cid, pid))
    world.commit(Event(type="rang", character=cid,
                       data={"person": pid, "answered": answered and not refused, "minutes": 1}))
    if not answered:
        return out + [f"You ring {name}. It rings and rings."]
    if refused:
        return out + [f"You ring {name}. They hear your voice and hang up."]
    return out + [f"You ring {name}. They answer."]


AWAY = 15  # minutes before someone who has put the telephone down will pick it up again
STRAIN = {"insult": 2, "threat": 2, "accusation": 1}
TEMPER_SCHEMA = {"type": "object", "properties": {"line": {"type": "string", "enum": [*STRAIN, "neither"]}},
                 "required": ["line"]}
TEMPER = """In a story somebody says this to {name} down the telephone:
{said}

Is it an insult (calling them names, mocking or swearing at them), a threat (telling them what will happen to them if \
they do not do something), an accusation (saying they have done something wrong or are lying), or neither? A blunt \
question, a demand or bad news is neither. Reply as JSON: {{"line": "..."}}"""


async def crosses(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> bool:
    """Is this more than they will take? The line is only sorted by the model; what they will stand is theirs."""
    try:
        resp = await judge.complete(TEMPER.format(name=world.state.things[pid].name, said=said[:300]),
                                    schema=TEMPER_SCHEMA, max_tokens=20)
        points = STRAIN.get(str(resp.parsed.get("line")), 0)
    except Exception:
        return False
    if not points:
        return False
    spec = world.module.people.get(pid)
    limit = max(2, 3 + (spec.bold if spec else 0) + max(0, world.state.regard_of(pid, cid)))
    world.commit(Event(type="crossed", character=cid, data={"person": pid, "points": points}))
    return world.state.strain[pid] >= limit


def cut_off(world: World, cid: str, pid: str) -> list[str]:
    """They put the telephone down."""
    if not (line := on_line(world, cid)) or line.id != pid:
        return []
    world.commit(Event(type="cut_off", character=cid, data={"person": pid, "until": world.state.minute + AWAY,
                                                            "place": world.state.characters[cid].place}))
    return [f"{line.name} hangs up on you."]


def hang_up(world: World, cid: str) -> list[str]:
    if not (line := on_line(world, cid)):
        raise actions.ActionError("You are not on the telephone.")
    world.commit(Event(type="hung_up", character=cid, data={"person": line.id}))
    return [f"You hang up on {line.name}."]


def their_end(world: World, cid: str, pid: str) -> str:
    """What the person at the other end is told about the call."""
    at = world.state.things[pid].at
    with_them = [e.name for i, e in world.state.things.items() if e.kind == "person" and e.at == at and i != pid]
    speaker = world.state.characters[cid].name
    poses = actions.claimed(world, pid)  # where they claim to be, whatever the truth
    with_them = [] if poses else with_them
    return (f"\n\nYou are speaking on the telephone, {poses or 'at ' + world.module.places[at].name}. {speaker} is somewhere else: you "
            f"cannot see them or anything where they are, they cannot see you, and nothing can be handed across. You know "
            f"of their surroundings only what they tell you. "
            + (f"In the room with you: {', '.join(with_them)}." if with_them else "You are alone."))


def overheard(world: World, cid: str, pid: str, said: str, reply: str) -> None:
    """Each end of the line hears its own half. Into a live studio, everybody listening hears both."""
    from . import onair  # it builds on what imports this
    name, them = world.state.characters[cid].name, world.state.things[pid].name
    actions.overhear(world, cid, [(cid, f"{name} said on the telephone to {them}", said)])
    at = world.state.things[pid].at
    for i, e in world.state.things.items():
        if e.kind == "person" and e.at == at and i != pid:
            actions.remember(world, cid, i, f'{them} said on the telephone to {name}: "{" ".join(reply.split())[:actions.HEARD_WORDS]}"')
    return onair.heard(world, cid, [(cid, f"{name} said on air", said), (pid, f"{them} said on air, by telephone", reply)])


def plain(world: World, cid: str, text: str) -> list[dict]:
    """The two things said to a telephone that need no reading."""
    if not enabled(world.module):
        return []
    if world.state.characters[cid].ringing and ANSWER.match(text):
        return [{"action": "answer"}]
    return [{"action": "messages"}] if MESSAGES.search(text) else []


def _hears(world: World, cid: str, place: str) -> bool:
    """Whether the player would hear the telephone in this place ring."""
    return world.state.characters[cid].place == place or carries(world, CARRIED + cid)


def _expected(world: World, cid: str) -> list[dict]:
    """Calls not yet made: those the town has timed, and word that an order placed by telephone is ready."""
    had, out = world.state.characters[cid].calls_had, []
    for key, c in world.module.calls.items():
        if key not in had and actions.holds(world, c.when) and c.unless not in world.state.characters[cid].clues:
            out.append({"key": key, "who": c.who, "place": c.at, "say": c.say, "message": c.message or c.say,
                        "due": (c.day - 1) * 24 * 60 + c.minute})
    for n, o in enumerate(world.state.orders):
        if o["by"] == cid and o.get("phoned") and f"order{n}" not in had and world.state.characters[cid].place != o["place"]:
            said = f"It's {world.state.things[o['who']].name}. Your order's ready: {o['name']}."
            out.append({"key": f"order{n}", "who": o["who"], "place": o["from"], "say": said, "message": said,
                        "due": o["due"]})
    for pid, (until, place) in world.state.cut_off.items():  # they still want something: they ring again
        spec, key = world.module.people.get(pid), f"back{pid}{until}"
        if spec and spec.rings_back and key not in had and world.state.things[pid].at != world.state.characters[cid].place:
            out.append({"key": key, "who": pid, "place": place, "say": spec.rings_back, "message": spec.rings_back,
                        "due": until})
    return [x for x in out if x["who"] not in world.state.gone]


def next_due(world: World, cid: str) -> int | None:
    """When the telephone will next ring where the player would hear it, so that waiting stops there."""
    now = world.state.minute
    return min((x["due"] for x in _expected(world, cid) if x["due"] > now and _hears(world, cid, x["place"])), default=None)


def rings(world: World, cid: str, call: dict) -> list[str]:
    """Somebody rings the player now, or as good as: unheard, engaged or too late, it is a message."""
    c, now = world.state.characters[cid], world.state.minute
    if not c.ringing and not on_line(world, cid) and _hears(world, cid, call["place"]) and now < call["due"] + RINGS:
        world.commit(Event(type="ringing", character=cid, data={**call, "until": call["due"] + RINGS}))
        return ["The telephone is ringing."]
    world.commit(Event(type="unanswered", character=cid, data={**call, "at": call["due"]}))
    return []


def due(world: World, cid: str) -> list[str]:
    """Whatever the clock has brought to the telephone."""
    out, c = [], world.state.characters[cid]
    if c.ringing and (world.state.minute >= c.ringing["until"] or not _hears(world, cid, c.ringing["place"])):
        world.commit(Event(type="unanswered", character=cid, data={**c.ringing, "at": c.ringing["due"]}))
        out.append("The telephone stops ringing.")
    for call in _expected(world, cid):
        if call["due"] <= world.state.minute:
            out += rings(world, cid, call)
    return out


def answer(world: World, cid: str) -> list[str]:
    c = world.state.characters[cid]
    if not c.ringing:
        raise actions.ActionError("Nothing is ringing.")
    if not _hears(world, cid, c.ringing["place"]):
        raise actions.ActionError("You cannot reach that telephone from here.")
    who, said, c_key = c.ringing["who"], c.ringing["say"], c.ringing["key"]
    out = hang_up(world, cid) if on_line(world, cid) else []
    world.commit(Event(type="answered", character=cid, data={"person": who, "minutes": 1}))
    if who not in numbers(world, cid):  # having rung you, they can be rung back
        world.commit(Event(type="numbered", character=cid, data={"person": who}))
    actions.remember(world, cid, who, f'You rang {world.state.characters[cid].name} and said: "{said}"')
    out.append(f"{world.state.things[who].name}, on the telephone: \u201c{said}\u201d")
    call = world.module.calls.get(c_key)
    return out + _on_record(world, cid, call.tells if call else [])


def _on_record(world: World, cid: str, clues: list[str]) -> list[str]:
    """What somebody claimed down the line can be held against them."""
    return [actions.learn(world, cid, k) for k in dict.fromkeys(clues) if k not in world.state.characters[cid].clues]


def waiting(world: World, cid: str) -> list[int]:
    """Messages not yet heard on a telephone within reach."""
    return [n for n, m in enumerate(world.state.messages)
            if m["to"] == cid and not m["heard"] and _hears(world, cid, m["place"])]


def play(world: World, cid: str) -> list[str]:
    heard = waiting(world, cid)
    if not heard:
        raise actions.ActionError("There are no new messages here.")
    out = [f"{world.state.things[m['who']].name}, {clock_text(world.module, m['minute'])}: \u201c{m['text']}\u201d"
           for m in (world.state.messages[n] for n in heard)]
    told = [clue for m in (world.state.messages[n] for n in heard) for call in world.module.calls.values()
            if call.who == m["who"] and call.message == m["text"] for clue in call.message_tells]
    world.commit(Event(type="listened", character=cid, data={"messages": heard, "minutes": 1}))
    return out + _on_record(world, cid, told)


def journal(world: World, cid: str) -> list[tuple[int, str, str]]:
    """(number, who, what they said) for every message that has been heard: it can be held against them."""
    return [(n, m["who"], f"Message left {clock_text(world.module, m['minute'])}: \u201c{m['text']}\u201d")
            for n, m in enumerate(world.state.messages) if m["to"] == cid and m["heard"]]
