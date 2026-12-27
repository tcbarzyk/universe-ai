"""Being on air (D-045).

A studio has a switch. While it is on, what is said there, and by whoever is on the line into it, is heard by everyone
listening: they remember it, and somebody who hears their own name may ring about it. A recording is a thing, and
playing it says its words aloud, to the room and to whoever is listening.
"""

from __future__ import annotations

import re

from . import actions
from .module import ModuleDef
from .save import World
from .world import Event

AGAIN = 30  # minutes before the same listener rings in again
PROMPT = """
There is a broadcasting studio here. Three more actions:
- on_air: switch the microphone on, go live. off_air: switch it off.
- play: play a recording or tape (target = the thing).
Addressing the listeners, or everyone out there, is talk (target = "listeners")."""
LISTENERS = {"listeners", "everyone", "everybody", "radio", "the radio", "microphone", "the microphone", "town", "the town",
             "audience", "them all", ""}
SWITCH = re.compile(r"(?i)^\s*(?:i )?(?:(?:go|switch (?:us )?to|turn (?:it )?)\s*(on|off)[ -]air"
                    r"|(?:switch|turn|flick)\s+(on|off)\s+the\s+(?:mic|microphone|on[ -]air (?:light|switch))"
                    r"|(?:switch|turn|flick)\s+the\s+(?:mic|microphone|on[ -]air (?:light|switch))\s+(on|off))\s*[.!]*\s*$")


AND_SAY = re.compile(r"(?i)^\s*(?:i )?go on[ -]air and (?:say|tell|announce)\b")


def enabled(module: ModuleDef) -> bool:
    return any(p.studio for p in module.places.values())


def live(world: World, cid: str) -> bool:
    return world.state.on_air == world.state.characters[cid].place


def plain(world: World, cid: str, text: str) -> list[dict]:
    if enabled(world.module) and AND_SAY.match(text):
        return [{"action": "on_air"}, {"action": "talk", "target": "listeners"}]
    if not enabled(world.module) or not (m := SWITCH.match(text)):
        return []
    return [{"action": f"{next(g for g in m.groups() if g).lower()}_air"}]


def switch(world: World, cid: str, on: bool) -> list[str]:
    here = world.state.characters[cid].place
    if not world.module.places[here].studio:
        studios = " or ".join(p.name for p in world.module.places.values() if p.studio)
        raise actions.ActionError(f"There is no microphone here. The live one is in {studios}.")
    if live(world, cid) == on:
        return ["You are already on air." if on else "You are not on air."]
    world.commit(Event(type="on_air", character=cid, data={"place": here if on else ""}))
    return ["The red light comes on. You are on air: whatever is said here is heard." if on else "You are off air."]


def heard(world: World, cid: str, parts: list[tuple[str, str, str]]) -> list[str]:
    """What has just gone out. `parts` is (who is speaking, how to put it, their words)."""
    if not live(world, cid) or not (parts := [p for p in parts if p[2].strip()]):
        return []
    s, here = world.state, world.state.characters[cid].place
    out: list[str] = []
    for pid, spec in world.module.people.items():
        block = actions.current_block(world, pid)
        if not spec.listens or s.things[pid].at == here or pid in s.gone or block and block.state == "asleep":
            continue
        text = " ".join(f'{label}: "{" ".join(words.split())[:actions.HEARD_WORDS]}"'
                        for who, label, words in parts if who != pid)
        if not text:
            continue
        actions.remember(world, cid, pid, f"You heard it on the radio. {text}")
        said = actions.norm(" ".join(words for who, _, words in parts if who != pid))
        named = any(f" {actions.norm(n)} " in f" {said} " for n in (s.things[pid].name, *s.things[pid].aliases))
        if named and not out and s.minute >= s.rang_in.get(pid, 0):
            out += _rings_in(world, cid, pid)
    return out


def _rings_in(world: World, cid: str, pid: str) -> list[str]:
    from . import phones  # it builds on what imports this
    line = phones.on_line(world, cid)
    if not phones.reachable(world, pid) or line and line.id == pid:
        return []
    name, s = world.state.things[pid].name, world.state
    world.commit(Event(type="rang_in", character=cid, data={"person": pid, "until": s.minute + AGAIN}))
    said = f"It's {name}. I have just heard my name on your programme."
    return phones.rings(world, cid, {"key": f"air{s.minute}{pid}", "who": pid, "say": said, "message": said,
                                     "place": s.characters[cid].place, "due": s.minute})


def announce(world: World, cid: str, words: str) -> list[str]:
    name = world.state.characters[cid].name
    words = re.sub(r"(?is)^.*?\b(?:say|tell|announce)\b[^:\"\u201c]{0,40}:\s*(?=\S)", "", words)
    words = re.sub(r"(?i)^\s*(?:(?:i )?go on[ -]air and )?(?:say|tell|announce)(?:\s+to)?(?:\s+(?:the\s+)?(?:listeners|everyone|town|radio))?\s*[,:]?\s*", "", words)
    out = heard(world, cid, [(cid, f"{name} said on air", words)])
    actions.overhear(world, cid, [(cid, f"{name} said on air", words)])
    return [f"Out it goes: \u201c{words.strip()}\u201d", *out]


def play(world: World, cid: str, target: str) -> list[str]:
    scene = actions.observe(world, cid)
    thing = actions.match(target, scene.items + scene.carried, "thing")
    spec = world.module.items.get(thing.id)
    if not spec or not spec.recording:
        raise actions.ActionError(f"There is nothing to play on the {thing.name}.")
    for i in spec.inside:  # it runs on what is in it
        if world.state.things[i].at != world.state.things[thing.id].at or world.state.placed.get(i) != ["in", thing.id]:
            raise actions.ActionError(f"The {thing.name} will not play without the {world.state.things[i].name} in it.")
    parts = [("", f"A recording was played ({thing.name}). It said", spec.recording)]
    out = [f"You play the {thing.name}: \u201c{spec.recording}\u201d", *heard(world, cid, parts)]
    actions.overhear(world, cid, parts)
    return out + actions.study(world, cid, thing.id, played=True)
