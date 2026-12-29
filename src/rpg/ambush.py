"""Somebody comes at the player in the dark (D-090). It is met in one turn, however they put it: fight, run, shout, or stand there."""

import random
import re

from . import accuse, actions
from .world import Event
from .save import World

RUNS = re.compile(r"(?i)\b(?:run|flee|escape|get away|bolt|sprint|leg it|back away|dodge|duck|hide|leave|head (?:for|to|back)|go (?:to|back|in|inside)|get (?:in|inside|out))\b")
SHOUTS = re.compile(r"(?i)\b(?:shout|scream|yell|call (?:for|out)|cry out|help)\b")
FIGHTS = re.compile(r"(?i)\b(?:hit|swing|fight|punch|kick|stab|grab|hold|throw|tackle|pull|tear|rip|shoot|push|shove|bite|use|whack|smash|"
                    r"strike|attack|headbutt|elbow|wrestle|unmask|mask|goggles|hood|kill|knee|bash)\b")


def comes(world: World, cid: str) -> str:
    """What is seen as it starts, or "" if nobody comes."""
    s, m = world.state, world.module
    if s.running or s.ending is not None or s.attack or accuse.decided(world):
        return ""
    if s.characters[cid].dead or actions.observe(world, cid).people:
        return ""  # not in front of anybody
    for key, a in m.attacks.items():
        if key not in s.attacked and a.begins <= s.minute < a.ends and s.characters[cid].place in a.places \
                and a.who not in s.gone and not actions.confined(world, a.who) and actions.holds(world, a.when):
            world.commit(Event(type="attacked", character=cid, data={"key": key}))
            return actions.by_name(world, a.comes)
    return ""


NEAR = 5  # minutes: whoever comes along this soon still finds them there, and can go after them
THEM = r"(?:them|it|him|her|they|he|she|that|figure|person|killer|murderer|attacker|man|woman|suit|mask|masked|whoever|someone|somebody|thing)"
CHASE = re.compile(r"(?i)^\W*(?:(?:ok(?:ay)?|right|then|quickly|i|i'll|we|try to|let me|go|and|immediately|will|want to)\W+)*"
                   r"(?:chase|pursue|run after|go after|sprint after|race after|hurry after|get after|"
                   rf"(?:follow|catch|stop|grab|tackle|attack|hit|fight|charge|unmask|run (?:at|to|towards?))\b(?:\W+\w+){{0,3}}?\W+{THEM})\b")


def glimpsing(world: World, cid: str) -> str:
    """The move whose doer, covered up, is still to be seen where the player is."""
    s = world.state
    c = s.characters[cid]
    return next((k for k, at in s.masked.items() if (mv := world.module.moves[k]).seen and mv.at == c.place and s.minute - at <= NEAR
                 and (s.glimpsed.get(cid) or [""])[0] != k and not set(mv.tells) & set(c.clues)), "")


def glimpse(world: World, cid: str) -> list[dict]:
    if not (key := glimpsing(world, cid)):
        return []
    move = world.module.moves[key]
    world.commit(Event(type="glimpsed", character=cid, data={"move": key}))
    return [{"t": "\n\n" + move.seen}, *({"notice": actions.learn(world, cid, k)} for k in move.tells)]


def chase(world: World, cid: str, text: str) -> list[dict]:
    """Going after whoever was just seen covered up. They get away, always, but they may leave something behind them."""
    s = world.state
    key, at = s.glimpsed.get(cid) or ("", 0)
    named = any(re.search(rf"\b{re.escape(p.name.split()[0])}\b", text, re.I) for p in world.module.people.values())
    if not key or not CHASE.search(text) or s.ending is not None or s.minute - at > 30 or named or actions.observe(world, cid).people:
        return []
    world.commit(Event(type="chased", character=cid, data={}))
    if s.minute - at > NEAR:
        return [{"notice": "Whoever it was is long gone."}]
    move = world.module.moves.get(key)
    said = "You run after them. By the time you get there, there is nobody to be seen, and nothing to show which way they went."
    if move and move.chased:
        try:
            if move.leads and move.leads != s.characters[cid].place:
                actions.move(world, cid, move.leads)
            said = move.chased
        except actions.ActionError:
            move = None
    out = [{"t": said}]
    if move and said == move.chased:
        others = [k for p, k in move.besides.items() if p not in s.gone and s.things[p].at and not actions.confined(world, p)]
        more = random.Random(f"{s.seed}:{key}:besides").choice(others) if others else ""
        found = sorted({*move.trail, more} - {"", *s.characters[cid].clues})  # in an order that says nothing
        out += [{"notice": actions.learn(world, cid, k)} for k in found]
    world.commit(Event(type="told", character=cid, data={"place": s.characters[cid].place, "text": said}))
    return out


SWINGS = re.compile(r"(?i)\b(?:hit|swing|fight|stab|whack|smash|strike|attack|bash|kill)\b")
BARE = re.compile(r"(?i)\b(?:punch|kick|elbow|headbutt|knee|bite|fists?|bare hands)\b")


def _strikes(world: World, tid: str) -> bool:
    spec = world.module.items.get(tid)
    return bool(spec and (spec.weapon or "strikes" in spec.abilities))


def _wields(world: World, cid: str, text: str):
    """What they meet it with: the thing they name, if it is to hand, or the weapon they carry when they only say that they hit out."""
    scene, said = actions.observe(world, cid), f" {actions.norm(text)} "
    named = [t for t in (*scene.carried, *scene.items) if any(f" {actions.norm(n)} " in said for n in (t.name, *t.aliases))]
    named = [t for t in named if actions.portable(world, t.id)]
    if named:
        return max(named, key=lambda t: _strikes(world, t.id))
    if BARE.search(text) or not SWINGS.search(text):
        return None
    return next((t for t in scene.carried if _strikes(world, t.id)), None)


def settle(world: World, cid: str, text: str, direct: dict | None) -> list[dict]:
    """How it ends. Nobody dies of it: somebody always hears."""
    s, r = world.state, world.module.rules
    key = s.attack
    a, act = world.module.attacks[key], str((direct or {}).get("action") or "")
    if direct and act != "move":  # a button, or a step already read, says it in its parts
        text = " ".join([text, *(str(direct.get(k) or "") for k in ("action", "target", "uses"))])
    way = ("ran" if act == "move" else "fought" if FIGHTS.search(text) else "called" if SHOUTS.search(text)
           else "ran" if RUNS.search(text) else "froze")
    out, hurt, tells, roll = [], 0, [], None
    held = _wields(world, cid, text) if way == "fought" else None
    if way in ("fought", "ran"):
        skill = next((k for k in (("Fighting",) if way == "fought" else ("Athletics", "Sneaking")) if k in r.skills), "")
        hard = "routine" if way == "ran" or held and _strikes(world, held.id) else "hard"
        roll = actions.attempt(world, cid, "fight it off" if way == "fought" else "get away", "Strength" if way == "fought" else "Dexterity",
                               skill, hard)
        well = roll["tier"] in actions.rules.TIERS[2:]
        close = roll["tier"] == actions.rules.TIERS[1]
        if way == "ran":
            said, hurt = (a.fled, 0) if well else (a.caught, 1)
        else:
            how, hurt = ("won", 0) if well else ("marked", 2) if close else ("lost", 2)
            said = (a.armed.get(how) if held else "") or getattr(a, how)
            if held:
                said = said.replace("{weapon}", held.name if re.match(r"(?i)(?:the|a|an|your)\b|\w+'s\b", held.name) else f"the {held.name}")
            tells = a.tells if well or close else []
    else:
        said, hurt = (a.called, 1) if way == "called" else (a.lost, 2)
    said = actions.by_name(world, said)
    world.commit(Event(type="fought_off", character=cid, data={"key": key, "way": way}))
    if roll:
        from .verbs import roll_line  # it builds on this
        out.append({"notice": roll_line(roll)})
    out.append({"t": said})
    actions.record(world, said)
    # the last level but one is as bad as this can leave anybody
    room = max(0, len(r.wounds) - 2 - s.characters[cid].wound)
    out += [{"notice": n} for n in actions.harm(world, cid, min(hurt, room))]
    out += [{"notice": actions.learn(world, cid, k)} for k in tells if k not in s.characters[cid].clues]
    world.commit(Event(type="told", character=cid, data={"place": s.characters[cid].place, "text": said}))
    return out
