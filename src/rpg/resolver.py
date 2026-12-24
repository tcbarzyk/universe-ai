"""Physical acts on things: the reader in rpg/turn.py names one, and code here allows or refuses it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import actions, craft, needs, deeds as wrongs
from .resolve import find
from .save import World
from .world import CARRIED, Event

DO = ["take", "drop", "put", "open", "pry", "break", "burn", "light", "knock_down", "join", "use_up", "put_out"]
WHERE = ["on", "under", "against", "in", "beside", "behind"]
MAX_CHANGES = 3
CLIMBING = re.compile(r"(?i)\b(climb|jump|stand|step|clamber|hop|get)\b.*\b(on|onto|up)\b")
TAKING = re.compile(r"(?i)\b(take|grab|get|pick|carry|pull|lift|pocket|steal)\b")
DOUSING = re.compile(r"(?i)\b(put\w* (?:it |the fire )?out|out|stamp\w*|smother\w*|douse\w*|extinguish\w*|snuff\w*|beat\w*|quench\w*|pour\w*)\b")
KINDLE = re.compile(r"(?i)\b(light|lit|kindle|fire|flame|burn\w*|ignite|torch|spark|alight|ablaze)\b")
# what anyone has about them: never a thing in its own right
BODY = {"hand", "hands", "fist", "fists", "boot", "boots", "foot", "feet", "finger", "fingers", "shoulder", "body",
        "my", "your", "their", "own", "bare", "and"}

# what the reader is told about acting on things, in places where things can be worked
PROMPT = """

This place has things that can be worked. For doing something to them, use these (target = the thing acted on; uses = \
what it is done with, only if the player named it). Prefer these over attempt and other for anything done to a thing. \
move is only the player going somewhere: shifting a thing is put:
- take: they end up holding it. If it is out of reach, uses = what they stand on, climb, hook or poke it with. Climbing, \
jumping or standing on something is take only if that gets them a thing that is out of reach
- put: move a thing to a place by another thing (where = on, in, under, against or beside; other = that thing). \
Throwing or laying something into or onto a fire, or what holds one, is put
- pry: lever, prise or pry something open or loose, such as a lid, a board, a bar or its nails
- open: unlock, force, uncork or unfasten something that is shut. Opening or leafing through a book or paper in order to \
read it is examine
- break: damage it
- light: set a fire going in it.  burn: destroy it with fire where it is (throwing it on a fire is put)
- put_out: stamp, smother or douse a fire on it
- knock_down: get a high thing to fall
- join: tie or fit the thing to `other`
- use_up: eat or drink all of it"""

@dataclass
class Outcome:
    facts: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    rolls: list[dict] = field(default_factory=list)
    reactions: list[tuple[str, str]] = field(default_factory=list)


def openings(world: World, cid: str) -> dict[str, list[str]]:
    """For each way out of here, what the way itself is called: the opening, the steps, the hole."""
    here = world.state.characters[cid].place
    exits = {e.id for e in actions.observe(world, cid).exits}
    out = {}
    for path in world.module.paths:
        if here in path.between and path.aliases:
            there = path.between[1] if path.between[0] == here else path.between[0]
            if there in exits:
                out[there] = path.aliases
    return out


def wanted(world: World, cid: str) -> str:
    """Who here is after something the player has in their hands."""
    scene = actions.observe(world, cid)
    here = {p.id: p.name for p in scene.people}
    carried = {world.state.parts.get(t.id, t.id): t.name for t in scene.carried}
    return "".join(f"\nWanted: {n.title} Handing over the {carried[n.gift]} for that is give, to = {here[n.who]}."
                   for _, n in needs.open_needs(world) if n.who in here and n.gift in carried)


def picture(world: World, cid: str) -> str:
    """Everything that bears on what an act would do."""
    s = actions.observe(world, cid)
    listed = lambda xs: "\n".join(f"- {t.name}: {actions.known(world, t)}" for t in xs) or "- nothing"  # noqa: E731
    things = "\n".join(f"- {t.name}{' (OUT OF REACH)' if craft.out_of_reach(world, t.id) else ''}: {actions.known(world, t)}"
                       for t in s.items) or "- nothing"
    before = [said for place, said in world.state.told.get(cid, []) if place == s.place_id][-1:]
    through = openings(world, cid)
    ways = ", ".join(e.name + (f" (by the {', '.join(through[e.id])})" if e.id in through else "") for e in s.exits)
    return (f"Place: {s.place}. {s.description} {actions.facts(world, s.place_id)}\nWays on: {ways}\n"
            f"People here:\n{listed(s.people)}{wanted(world, cid)}\nThings here:\n{things}\n"
            f"They carry:\n{listed(s.carried)}" + (f"\nThe last reply they read: {before[0][-600:]}" if before else ""))


def climbing(world: World, cid: str, text: str) -> list[dict]:
    """Getting up on something made for it is settled here, so that it goes the same way every time."""
    if not CLIMBING.search(text):
        return []
    scene, said = actions.observe(world, cid), set(actions.norm(text).split())
    stand = next((t for t in scene.items if "raises" in craft.abilities(world, t.id)
                  and said & set(actions.norm(t.name).split())), None)
    up = next((t for t in scene.items if craft.out_of_reach(world, t.id)), None)
    return [{"action": "take", "target": up.name, "uses": stand.name}] if stand and up else []


def grounded(steps: list[dict], text: str) -> list[dict]:
    """Nobody starts or stops a fire by accident, and a part of the body is not a thing to be moved about."""
    out = []
    for s in steps:
        act, target = s.get("action"), set(actions.norm(str(s.get("target") or "")).split())
        if act in DO and target and target <= BODY:
            continue
        if act in ("light", "burn") and not KINDLE.search(text) or act == "put_out" and not DOUSING.search(text):
            s = {"action": "nothing", "target": s.get("target") or ""}
        out.append(s)
    return out


async def _thing(world: World, cid: str, name: str, judge: LLMClient):
    """The thing meant, here or in hand; something only spoken of becomes real first."""
    for _ in range(2):
        scene = actions.observe(world, cid)
        try:
            return actions.match(name, scene.carried + scene.items, "thing")
        except actions.NotHere:
            if not await find(world, cid, name, judge):
                break
    raise actions.NotHere(f"There's no {name} here.", name)


def _raiser(world: World, cid: str) -> str:
    """Something already set under something, that can be stood on."""
    return next((t.name for t in actions.observe(world, cid).items
                 if world.state.placed.get(t.id, [""])[0] == "under" and "raises" in craft.abilities(world, t.id)), "")


def _asked_for(tool: str, text: str) -> str:
    """The tool, if the player named one. Choosing it for them would be solving it for them."""
    words = set(actions.norm(tool).split()) - BODY - {"the", "a", "an", "of"}
    said = set(actions.norm(text).split())
    return tool if words & (said | {w.rstrip("s") for w in said}) else ""


async def _apply(world: World, cid: str, change: dict, text: str, judge: LLMClient, out: Outcome) -> None:
    do, tool = change["do"], _asked_for(str(change.get("with") or "").strip(), text)
    thing = await _thing(world, cid, str(change["thing"]), judge)
    held = world.state.things[thing.id].at.startswith(CARRIED)
    use = lambda how, by: craft.use(world, cid, thing.name, how, by, judge, out.rolls)  # noqa: E731

    if do == "put_out":
        out.facts += craft.douse(world, cid, thing.name, tool)
    elif do == "take":
        if held:
            raise actions.ActionError(f"You're already carrying the {thing.name}.")
        if craft.out_of_reach(world, thing.id):
            by = tool or _raiser(world, cid)
            if not by:
                raise actions.ActionError(f"The {thing.name} is out of your reach.")
            means = await _thing(world, cid, by, judge)
            out.facts += await use("raises" if "raises" in craft.abilities(world, means.id) else "reaches", means.name)
            return
        if not actions.portable(world, thing.id) and not TAKING.search(text):  # climbing about, with nothing left up there
            raise actions.ActionError("That gets you nothing you could not already reach.")
        said, reactions = await wrongs.take(world, cid, thing.name, judge)
        out.facts.append(said)
        out.reactions += reactions
    elif do == "drop":
        if not held:
            raise actions.ActionError(f"You aren't holding the {thing.name}.")
        actions.drop(world, cid, thing.name)
        out.facts.append(f"You put down the {thing.name}.")
    elif do == "put":
        other = await _thing(world, cid, str(change.get("other") or ""), judge)
        if other.id == thing.id:
            raise actions.ActionError("Put it where?")
        # too big to carry off is not too big to drag, if it is there to be stood on
        if not actions.portable(world, thing.id) and "raises" not in craft.abilities(world, thing.id):
            raise actions.ActionError(f"The {thing.name} will not be shifted.")
        where = change.get("where") if change.get("where") in WHERE else "beside"
        world.commit(Event(type="placed", character=cid, data={"item": thing.id, "where": where, "other": other.id}))
        out.facts.append(f"You put the {thing.name} {where} the {other.name}.")
        out.facts += craft.fed(world, cid, other.id)
    elif do == "join":
        other = await _thing(world, cid, str(change.get("other") or change.get("with") or ""), judge)
        out.facts += await craft.use(world, cid, thing.name, "ties", other.name, judge, out.rolls)
    elif do == "use_up":
        if craft.needed(world, thing.id):
            raise actions.ActionError(f"You think better of it: you may yet need the {thing.name}.")
        if thing.id not in world.state.warned_of:
            world.commit(Event(type="cautioned", character=cid, data={
                "item": thing.id, "step": {"action": "use_up", "target": thing.name}}))
            raise actions.ActionError(f"That would be the last of the {thing.name}. Go ahead? (y/n)")
        world.commit(Event(type="lost", character=cid, data={"items": [thing.id]}))
        out.facts.append(f"You finish the {thing.name}; none of it is left.")
    elif do == "knock_down":
        out.facts += await use("strikes", tool)
    else:
        spec = world.module.items.get(thing.id)
        how = {"break": "strikes", "burn": "flame", "light": "flame", "open": "opens", "pry": "pries"}[do]
        if do == "open" and tool and spec and "breaks" in spec.props:
            named = await _thing(world, cid, tool, judge)
            how = "opens" if named.id == spec.key else "pries"
        out.facts += await use(how, tool)


async def act(world: World, cid: str, step: dict, text: str, judge: LLMClient) -> Outcome:
    """One physical step. Raises ActionError with the reason when it cannot be done."""
    out = Outcome()
    change = {"do": step["action"], "thing": str(step.get("target") or ""), "with": str(step.get("uses") or ""),
              "where": step.get("where"), "other": str(step.get("other") or "")}
    await _apply(world, cid, change, text, judge, out)
    return out
