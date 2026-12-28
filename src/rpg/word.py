"""Word getting about: what a character hears about you, who they had it from, and what they do then (D-051).

Two things are worth repeating: what the player is seen doing, and what the player says about somebody. Whoever was
there has it first hand. Later, standing with someone who was not, they pass it on. Whoever has it second hand says so
when the player next speaks to them, and if it is about them they come looking. Code decides all of it.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, agency, npc
from .save import World
from .world import Event

LAG = 10  # minutes before what someone has heard can go any further
BROOD = 15  # minutes before someone who hears they are talked about comes looking
HOPS = 2  # how many times it is passed along
KEPT = 3  # how much of it is in anyone's head at once


FACES = {"told": "It was yours to tell, and not theirs. ", "broke": "They had given you their word. You are hurt, and angry. ",
         "blackmail": "You want to know what sort of person does that. "}


def _name(world: World, pid: str) -> str:
    return world.state.things[pid].name


def _up(world: World, pid: str) -> bool:
    """Awake, loose and not taken up with a scene."""
    s = world.state
    return (pid not in s.gone and bool(s.things[pid].at) and pid not in actions.seated(world)
            and not actions.confined(world, pid) and agency.free_at(world, pid, s.minute) == s.minute)


def heard(world: World, pid: str) -> list[str]:
    """For their instructions: what has reached them second hand."""
    out = []
    for word in world.state.words:
        had = word.heard.get(pid)
        if not had or not had["from"]:
            continue
        line = f"{_name(world, had['from'])} told you this: {word.text}"
        if not had.get("raised"):
            player = world.state.characters[word.by].name
            line += (f" {player} does not know that you have heard. Bring it up in what you say now, in your own words, "
                     f"adding nothing to it, and say that you had it from {_name(world, had['from'])}.")
        out.append(line)
    return out[-KEPT:]


def _named(world: World, pid: str, text: str) -> bool:
    return any(re.search(rf"\b{re.escape(part)}\b", text) for part in _name(world, pid).split() if len(part) > 2)


def said(world: World, cid: str, speakers: set[str], text: str) -> None:
    """What they had heard has been brought up: they answered, or are in a scene's telling, and the one they had it from
    is named. Until then they still mean to."""
    from . import writer  # it builds on what is here
    aloud = writer.spoken(world, cid, text)  # two names in one telling is not somebody bringing it up
    for word in list(world.state.words):
        for pid, had in list(word.heard.items()):
            if (word.by == cid and had["from"] and not had.get("raised")
                    and _named(world, had["from"], text if speakers == {_name(world, pid)} else aloud.get(pid, ""))):
                world.commit(Event(type="raised", character=cid, data={"id": word.id, "who": pid}))


def _kept_from(world: World, pid: str, word) -> bool:
    """Is this about them, and something nobody is to let them hear?"""
    said = actions.norm(word.text).split()
    names = {n for full in (_name(world, pid), *world.state.things[pid].aliases) for n in actions.norm(full).split() if len(n) > 3}
    return any(s.kept_from == pid and actions.stake_state(world, k) == s.initial for k, s in world.module.stakes.items()) \
        and (pid in word.about or bool(names & set(said)))


def _noticed(world: World, teller: str, pid: str) -> bool:
    """Have these two been seen at it within the hour? Then it is not worth saying again."""
    pair = {teller, pid}
    return any(had["from"] and {had["from"], who} == pair and had["minute"] < world.state.minute and world.state.minute - had["minute"] < 60
               for w in world.state.words for who, had in w.heard.items())


def _met(world: World, teller: str, pid: str, word) -> bool:
    """Have these two sat through the same scene, or had it out, since the teller heard? A long wait passes over all of that."""
    for e in reversed(world.history()):
        if e.type == "word_out" and word.wrong and e.data["text"] == word.text or \
                e.type == "passed" and e.data["id"] == word.id and e.data["to"] == teller:
            return False
        if e.type == "finished" and {teller, pid} <= set(e.data.get("present", ())) or \
                e.type == "acted" and {teller, pid} == {e.data["person"], e.data["target"]}:
            return True
    return False


def travel(world: World, cid: str) -> list[str]:
    """Those standing together pass on what one of them has not heard. Returns what the player sees of it."""
    s, here, seen, told = world.state, world.state.characters[cid].place, [], actions.hidden_away(world)
    for word in list(s.words):
        for teller, had in sorted(word.heard.items()):
            if teller in told or had["hops"] >= HOPS or s.minute - had["minute"] < LAG or teller in word.about or not _up(world, teller):
                continue
            for pid in sorted(world.module.people, key=lambda p: (p not in word.about, p)):  # the one it is about before anybody else
                if (pid in word.heard or pid in told or s.things[pid].at != s.things[teller].at
                        and not (word.wrong and pid in word.about and _met(world, teller, pid, word))
                        or s.regard.get(f"{teller}|{pid}", 0) < 0 or not _up(world, pid) or _kept_from(world, pid, word)):
                    continue
                told |= {pid, teller}
                world.commit(Event(type="passed", character=cid, data={"id": word.id, "from": teller, "to": pid}))
                if word.wrong and pid in word.about:
                    from . import leverage  # it builds on what is here
                    leverage.found_out(world, cid, pid, word.wrong)
                if s.things[pid].at == here == s.things[teller].at and not _noticed(world, teller, pid):
                    seen.append(f"{_name(world, teller)} has a quiet word with {_name(world, pid)}.")
                break
    return seen


def _seeker(world: World, cid: str):
    """Someone who has heard they are being talked about, and can get to the player."""
    s = world.state
    here = s.characters[cid].place
    if s.running or s.ending is not None or world.module.places[here].wild:
        return None
    for word in s.words:
        for pid in word.about:
            had = word.heard.get(pid)
            if (word.by == cid and had and had["from"] and not had.get("raised") and s.minute - had["minute"] >= BROOD
                    and _up(world, pid) and agency.reachable(world, s.things[pid].at, here)
                    and not any(p["who"] == pid for p in s.plans)):
                return word, pid, had["from"]
    return None


def faced(world: World, cid: str, pid: str) -> bool:
    """Did they come to the player with something a moment ago, that has not been answered yet?"""
    turns = 0
    for e in reversed(world.history()):
        turns += e.type == "told"
        if turns > 1:
            return False
        if e.type == "sought" and e.character == cid:
            return e.data["who"] == pid
    return False


async def seek(world: World, cid: str, speaker: LLMClient, teller: LLMClient | None) -> AsyncIterator[dict]:
    """They come and have it out."""
    if not (found := _seeker(world, cid)):
        return
    word, pid, source = found
    player, name = world.state.characters[cid].name, _name(world, pid)
    with_you = world.state.things[pid].at == world.state.characters[cid].place
    world.commit(Event(type="sought", character=cid, data={
        "who": pid, "at": world.state.characters[cid].place, "until": world.state.minute + 30}))
    yield {"t": f"\n\n{name} has something to say to you." if with_you else f"\n\n{name} comes looking for you."}
    yield {"speaker": name}
    voice = teller or speaker  # it does not happen often, and it matters
    cue = (f"You have come to find {player} because {_name(world, source)} told you this: {word.text} Where that names "
           f"{name}, it means you. {FACES.get(word.wrong, '')}Have it out with them, in your own words, and say that you had it from "
           f"{_name(world, source)}. Then ask them what they have to say for themselves, and stop there.")
    line = ""
    try:
        async for chunk in npc.line(world, cid, pid, f"{name} has come looking for {player}.", cue, voice):
            line += chunk
            yield {"say": chunk}
    except Exception as e:
        yield {"notice": f"({type(e).__name__})"}
    world.commit(Event(type="raised", character=cid, data={"id": word.id, "who": pid}))
    if line.strip():
        actions.record(world, f'{name} said: "{line.strip()}"')
        actions.remember(world, cid, pid, f"You came looking for {player} and said: {line.strip()}")
        actions.overhear(world, cid, [(pid, f"{name} said to {player}", line)], but=(pid,))
    if word.wrong == "broke":
        yield {"notice": f"{name} will do nothing more for you while this stands. Saying sorry may help a little."}
