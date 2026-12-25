"""Telephones: who can be rung, who is on the line, and who hears what (D-045).

A line joins two places. Nobody on it can see the other end, and nothing but words goes along it.
"""

from __future__ import annotations

import re

from . import actions
from .module import ModuleDef
from .save import World
from .world import CARRIED, Event

PROMPT = """
There are telephones here. Two more actions:
- call: ring somebody who is elsewhere on the telephone (target = who). Calling out to somebody in the room is talk.
- hang_up: end a telephone call.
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
            or not has_telephone(world, cid):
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
    return (f"\n\nYou are speaking on the telephone, at {world.module.places[at].name}. {speaker} is somewhere else: you "
            f"cannot see them or anything where they are, they cannot see you, and nothing can be handed across. You know "
            f"of their surroundings only what they tell you. "
            + (f"In the room with you: {', '.join(with_them)}." if with_them else "You are alone."))


def overheard(world: World, cid: str, pid: str, said: str, reply: str) -> None:
    """Each end of the line hears its own half."""
    name, them = world.state.characters[cid].name, world.state.things[pid].name
    actions.overhear(world, cid, [(cid, f"{name} said on the telephone to {them}", said)])
    at = world.state.things[pid].at
    for i, e in world.state.things.items():
        if e.kind == "person" and e.at == at and i != pid:
            actions.remember(world, cid, i, f'{them} said on the telephone to {name}: "{" ".join(reply.split())[:actions.HEARD_WORDS]}"')
