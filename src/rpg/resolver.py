"""Physical acts on things: the reader in rpg/turn.py names one, and code here allows or refuses it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import actions, craft, overrides, needs, deeds as wrongs
from .resolve import find
from .save import World
from .world import CARRIED, Event

DO = ["take", "drop", "put", "open", "pry", "break", "burn", "light", "knock_down", "join", "use_up", "put_out", "climb"]
WHERE = ["on", "under", "against", "in", "beside", "behind"]
MAX_CHANGES = 3
CLIMBING = re.compile(r"(?i)\b(climb|stand|get up|clamber|scramble|hop|jump)\w*\b")
TAKING = re.compile(r"(?i)\b(take|grab|get|pick|carry|pull|lift|pocket|steal)\b")
# what anyone has about them: never a thing in its own right
BODY = {"hand", "hands", "fist", "fists", "boot", "boots", "foot", "feet", "finger", "fingers", "shoulder", "body",
        "my", "your", "their", "own", "bare", "and"}

# what the reader is told about acting on things, in places where things can be worked
PROMPT = """

This place has things that can be worked. For doing something to them, use these (target = the thing acted on; uses = \
what it is done with, only if the player named it). Prefer these over attempt and other for anything done to a thing. \
move is only the player going somewhere: shifting a thing is put. But look at the listed Deeds first: when what the \
player does to a thing, in one step or several, comes to one of them (mending, fitting, starting, lifting or closing \
what it names), the answer is that one change and none of these:
- use_on: use one thing on another, in whatever words (use, poke, hook, lever, cut, unlock with, set about with). \
Choose this whenever two things are involved, except putting or throwing one somewhere (put), or showing or handing one \
to a person. target = the thing acted on, uses = the thing used, aim = what they want of it: get, open, damage, burn, \
put_out, tie, or "" if they did not say
- take: they end up holding it, including getting out what is sewn or fixed into something (uses = what they cut, \
stand on, hook or poke it with)
- climb: get up onto a thing and stay there (target = that thing), or get down again (target = "")
- put: move a thing to a place by another thing (where = on, in, under, against or beside; other = that thing). \
Throwing or laying something into or onto a fire, or what holds one, is put
- pry: lever, prise or pry something open or loose, such as a lid, a board, a bar or its nails
- open: unlock, force, uncork or unfasten something that is shut. Opening or leafing through a book or paper in order to \
read it is examine
- break: damage it
- light: set a fire going in it.  burn: destroy it with fire where it is (throwing it on a fire is put)
- put_out: stamp, smother or douse a fire on it
- knock_down: get a high thing to fall, or knock what someone is sitting or standing on out from under them (target = \
that thing)
- join: tie or fit the thing to `other`
- use_up: eat or drink all of it (using one thing on another is never this)"""

@dataclass
class Outcome:
    facts: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    rolls: list[dict] = field(default_factory=list)
    reactions: list[tuple[str, str]] = field(default_factory=list)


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
    things = "\n".join(f"- {t.name}{' (OUT OF REACH)' if craft.out_of_reach(world, t.id, cid) else ''}: {actions.known(world, t, close=True)}"
                       for t in s.items) or "- nothing"
    things += "".join(f"\n- {world.state.things[i].name}: sewn into the {world.state.things[h].name}"
                      for i, h in craft.sewn(world, cid))
    if link := world.state.placed.get(cid):
        things += f"\nThe player is standing on the {world.state.things[link[1]].name}."
    before = [said for place, said in world.state.told.get(cid, []) if place == s.place_id][-1:]
    through = overrides.openings(world, cid)
    ways = ", ".join(e.name + (f" (by the {', '.join(through[e.id])})" if e.id in through else "") for e in s.exits)
    return (f"Place: {s.place}. {s.description} {actions.facts(world, s.place_id)}\nWays on: {ways}\n"
            f"People here:\n{listed(s.people)}{wanted(world, cid)}\nThings here:\n{things}\n"
            f"They carry:\n{listed(s.carried)}" + (f"\nThe last reply they read: {before[0][-600:]}" if before else ""))


def _underfoot(world: World, cid: str, name: str) -> bool:
    """Is it the ground, or the place itself, that is being named?"""
    bare = lambda x: " ".join(w for w in actions.norm(x).split() if w not in ("the", "a", "an"))  # noqa: E731
    return bare(name) in ("ground", "floor", "earth", bare(actions.observe(world, cid).place))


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


def _out_of(world: World, cid: str, named: str) -> tuple[str, str] | None:
    """(the part, what it is in): a part that can be seen in something a hand will open, and is asked for by name."""
    scene, said = actions.observe(world, cid), actions.norm(named).removeprefix("the ")
    for t in (*scene.items, *scene.carried):
        if world.state.shut.get(t.id) == "loose" and t.id not in world.state.opened:
            for i in craft.shut_away(world, t.id):
                names = [actions.norm(n) for n in (world.state.things[i].name, *world.state.things[i].aliases)]
                if any(n in said and n.split()[-1] in actions.norm(t.description).split() for n in names):
                    return i, t.id
    return None


async def _apply(world: World, cid: str, change: dict, text: str, judge: LLMClient, out: Outcome) -> None:
    do, tool = change["do"], overrides.named_tool(str(change.get("with") or "").strip(), text)
    if do == "climb" and not actions.norm(str(change["thing"])):
        if cid not in world.state.placed:
            raise actions.ActionError("You are on the ground already.")
        world.commit(Event(type="mounted", character=cid, data={"on": ""}))
        out.facts.append("You get down.")
        return
    if freed := _sewn_meant(world, cid, do, str(change["thing"]), tool, text):
        out.facts += craft.cut_free(world, cid, freed, tool, out.rolls)
        return
    if do == "take" and (got := _out_of(world, cid, str(change["thing"]))):
        part, whole = got
        world.commit(Event(type="opened", character=cid, data={"item": whole}))
        if world.state.things[whole].at.startswith(CARRIED):
            world.commit(Event(type="took", character=cid, data={"item": part}))
            out.facts.append(f"You open the {world.state.things[whole].name} and take out the {world.state.things[part].name}.")
            return
        change = {**change, "thing": world.state.things[part].name}
    thing = await _thing(world, cid, str(change["thing"]), judge)
    held = world.state.things[thing.id].at.startswith(CARRIED)
    use = lambda how, by: craft.use(world, cid, thing.name, how, by, judge, out.rolls)  # noqa: E731

    if do == "put" and _underfoot(world, cid, str(change.get("other") or "")):
        if not held and thing.id in world.state.placed:
            raise actions.ActionError(f"Pick the {thing.name} up first.")
        do = "drop"  # putting something down where you are is letting go of it

    riders = [p.id for p in actions.observe(world, cid).people
              if world.state.placed.get(p.id, ["", ""])[1] == thing.id]
    if do == "put" and craft.out_of_reach(world, thing.id, cid):
        do = "take"  # nothing up there can be moved about without first being got hold of
    if riders and do in ("break", "put", "take", "knock_down"):
        _unseat(world, cid, thing, riders[0], out)
    elif do == "climb":
        if thing.id in world.state.broken:
            raise actions.ActionError(f"The {thing.name} is broken; it will not bear you.")
        steps = next((t for t in actions.observe(world, cid).items if t.id != thing.id and "raises" in craft.abilities(world, t.id)
                      and any(f" {actions.norm(n)} " in f" {actions.norm(text)} " for n in (t.name, *t.aliases))), None)
        if steps and "raises" not in craft.abilities(world, thing.id):  # "use the steps to reach the shelf": the steps are climbed
            thing = steps
        if "raises" not in craft.abilities(world, thing.id) and any(
                world.state.placed.get(t.id, ["", ""])[1] == thing.id and craft.out_of_reach(world, t.id)
                for t in actions.observe(world, cid).items):
            raise actions.ActionError(f"There is no way up the {thing.name}. You would need something to stand on.")
        world.commit(Event(type="mounted", character=cid, data={"on": thing.id}))
        out.facts.append(f"You climb up onto the {thing.name}. You are standing on it now.")
        if actions.raised(world, cid):
            out.facts += [f"The {t.name} is within your reach now, though not yet in your hand."
                          for t in actions.observe(world, cid).items if craft.out_of_reach(world, t.id)]
    elif do == "put_out":
        out.facts += craft.douse(world, cid, thing.name, tool)
    elif do == "take":
        if held:
            raise actions.ActionError(f"You're already carrying the {thing.name}.")
        if craft.out_of_reach(world, thing.id, cid):
            by = tool or _raiser(world, cid)
            if not by:
                raise actions.ActionError(f"The {thing.name} is out of your reach: you would need something to stand on, or something long to get it with.")
            means = await _thing(world, cid, by, judge)
            out.facts += await use("raises" if "raises" in craft.abilities(world, means.id) else "reaches", means.name)
            return
        if not actions.portable(world, thing.id) and not TAKING.search(text):  # climbing about, with nothing left up there
            raise actions.ActionError("That gets you nothing you could not already reach." if CLIMBING.search(text)
                                      else f"The {thing.name} isn't something you can carry off.")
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
    elif do == "use_up" and not overrides.consumes(text):  # one thing used on another is not used up
        out.facts.append("You try it, and nothing comes of it.")
    elif do == "use_up":
        if craft.needed(world, thing.id):
            raise actions.ActionError(f"You think better of it: you may yet need the {thing.name}.")
        if thing.id not in world.state.warned_of:
            world.commit(Event(type="cautioned", character=cid, data={
                "item": thing.id, "step": {"action": "use_up", "target": thing.name, "words": text}}))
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


def _sewn_meant(world: World, cid: str, do: str, named: str, tool: str, text: str = "") -> str:
    """The thing sewn in that the player is after: named, or what cutting into its holder would get out."""
    words = set(actions.norm(named).split()) - {"the", "a", "an", "my", "of"}
    held = craft._tool(world, cid, tool) if tool else None
    for iid, holder in craft.sewn(world, cid):
        called = lambda i: {w for n in (world.state.things[i].name, *world.state.things[i].aliases)  # noqa: E731
                            for w in actions.norm(n).split()} - {"the", "a", "of"}
        if do in ("take", "break", "pry", "open", "knock_down") and words & (called(iid) - called(holder)):
            return iid
        if overrides.CUTTING.search(text) and words & called(holder):  # with nothing sharp, that is what they are told
            return iid
        if words & called(holder) and (do in ("break", "pry") or do == "open" and held or do == "take" and overrides.SEWN.search(text)):
            return iid
    return ""


def _unseat(world: World, cid: str, thing, pid: str, out: Outcome) -> None:
    """Going for what somebody is on is a roll. Either way they take it badly."""
    name = world.state.things[pid].name
    roll = actions.attempt(world, cid, f"get the {thing.name} out from under {name}", world.module.rules.abilities[0],
                           "", "routine")
    out.rolls.append(roll)
    if "failure" in roll["tier"]:
        out.facts.append(f"You go for the {thing.name}, but {name} keeps their seat.")
    else:
        world.commit(Event(type="unseated", character=cid, data={"person": pid, "from": thing.id}))
        out.facts.append(f"The {thing.name} goes out from under {name}, who is off it now.")
    world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -1}))
    actions.witness(world, cid, f"{world.state.characters[cid].name} went for the {thing.name} you were on.")
    out.reactions.append((pid, "handled"))


async def act(world: World, cid: str, step: dict, text: str, judge: LLMClient) -> Outcome:
    """One physical step. Raises ActionError with the reason when it cannot be done."""
    out = Outcome()
    change = {"do": step["action"], "thing": str(step.get("target") or ""), "with": str(step.get("uses") or ""),
              "where": step.get("where"), "other": str(step.get("other") or "")}
    await _apply(world, cid, change, text, judge, out)
    return out
