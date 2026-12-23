"""Doing things to things: a few properties, a few abilities, and rules between them (design/PUZZLES.md).

A town labels its things. What happens is decided here, in code; a model is asked only whether an unlabelled thing could
serve as a tool, once, and that ruling is kept. A puzzle states a problem, so any route the rules allow will do.
"""

from __future__ import annotations

from orchestrator.llm import LLMClient

from . import actions
from .save import World
from .world import CARRIED, Event

# what a thing can be used for, and how it reads to the player
ABILITIES = {"opens": "unlock", "pries": "prise", "strikes": "break", "flame": "set light to", "reaches": "reach",
             "raises": "get up to", "ties": "tie on to", "hooks": "hook on to"}
JOINS = {frozenset({"ties", "hooks"}): "reaches"}  # what two abilities make when joined

PROMPT = """

This place has things that can be worked. Add the action "use" for doing something to a thing, with or without another \
thing, including breaking, burning, opening, tying two things together, or getting hold of something out of reach:
- use: target = the thing acted on; uses = what it is done with, in the player's words ("" for bare hands); how = one \
of: opens (unlock with a key), pries (lever or force open), strikes (hit, kick, smash, knock down), flame (set alight), \
reaches (get something from a distance), raises (stand on or climb something to get at it), ties (join one thing to \
another: target one, uses the other).
Prefer use over take, break, attempt and other for these. Simply picking up something within reach is still take."""

REFEREE = """In an adventure game, the player wants to use "{tool}" to {how} the {target}.
{detail}
Would this work, as a sensible person would judge it? Jokes and wild stretches do not work: a feather prises nothing, \
and a wet thing lights nothing. weak = it might work but could easily fail. have = false if the thing is not one an \
ordinary traveller would have on them or could be lying about such a place. why = one short sentence to the player, \
saying what about the thing decides it. Reply as JSON."""
REFEREE_SCHEMA = {"type": "object", "required": ["have", "works", "weak", "why"], "properties": {
    "have": {"type": "boolean"}, "works": {"type": "boolean"}, "weak": {"type": "boolean"}, "why": {"type": "string"}}}


def active(module) -> bool:
    return any(i.props or i.abilities or i.high for i in module.items.values())


def done(world: World, iid: str) -> bool:
    """Has it been got past: opened, broken or burnt?"""
    s = world.state
    return iid in s.opened or iid in s.broken


def out_of_reach(world: World, iid: str) -> bool:
    spec = world.module.items.get(iid)
    return bool(spec and spec.high and iid not in world.state.lowered and world.state.things[iid].kind == "item"
                and not world.state.things[iid].at.startswith(CARRIED))


def shut(world: World, here: str, there: str) -> str:
    """The name of what bars this way, or "". Getting past any one of them opens it."""
    for path in world.module.paths:
        if {here, there} == set(path.between) and path.barred and not any(done(world, i) for i in path.barred):
            return " and ".join(world.state.things[i].name for i in path.barred)
    return ""


def _whole(text: str, limit: int = 240) -> str:
    """Cut a long reason at the end of a sentence, never inside a word."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(mark) for mark in ".!?")
    return cut[:end + 1] if end > 40 else cut.rsplit(" ", 1)[0].rstrip(",;") + "."


def _abilities(world: World, iid: str) -> set[str]:
    spec = world.module.items.get(iid)
    return set(spec.abilities if spec else world.state.made_abilities.get(iid, []))


def _tool(world: World, cid: str, named: str):
    """The thing meant, if it is in hand or in sight."""
    scene = actions.observe(world, cid)
    try:
        return actions.match(named, scene.carried + scene.items, "thing")
    except actions.NotHere:
        return None


async def _ruled(world: World, cid: str, tool_name: str, how: str, target, judge: LLMClient) -> tuple[str, dict]:
    """(the tool's id, the ruling on using it so). Asked once, then remembered."""
    tool = _tool(world, cid, tool_name)
    iid = tool.id if tool else "own_" + "_".join(actions.norm(tool_name).split())
    use_on = f"{how}:{target.id}"  # what shifts a bar need not shift a door
    if held := world.state.rulings.get(iid, {}).get(use_on):
        return iid, held
    held = " (the player has it in hand)" if tool and world.state.things[tool.id].at.startswith(CARRIED) else ""
    detail = f"The {tool.name}{held}: {tool.description}\n" if tool else ""
    detail += f"The {target.name}: {target.description}"
    try:
        resp = await judge.complete(REFEREE.format(tool=tool.name if tool else tool_name, how=ABILITIES[how],
                                                   target=target.name, detail=detail),
                                    schema=REFEREE_SCHEMA, max_tokens=150)
        got = {k: resp.parsed[k] for k in ("have", "works", "weak", "why")}
    except Exception:
        raise actions.ActionError("You can't see how that would work.") from None
    if not tool and not got["have"]:
        raise actions.ActionError(f"You have nothing of the kind. {got['why']}")
    ruling = {"works": bool(got["works"]), "weak": bool(got["weak"]), "why": _whole(str(got["why"]))}
    if not tool:
        world.commit(Event(type="made", character=cid, data={
            "item": iid, "name": actions.norm(tool_name), "description": "Something of your own.", "of": cid}))
    world.commit(Event(type="ruled", character=cid, data={"item": iid, "ability": use_on, **ruling}))
    return iid, ruling


def _join(world: World, cid: str, first, second) -> list[str]:
    """Two things made one, with what both can do."""
    a, b = _abilities(world, first.id), _abilities(world, second.id)
    extra = {made for pair, made in JOINS.items() if pair <= a | b and not pair <= a and not pair <= b}
    if not extra:
        raise actions.ActionError(f"Joining the {first.name} to the {second.name} gets you nothing you did not have.")
    iid = f"{first.id}+{second.id}"
    name = f"{second.name} on a {first.name}" if "ties" in a else f"{first.name} on a {second.name}"
    world.commit(Event(type="joined", character=cid, data={
        "item": iid, "of": [first.id, second.id], "name": name, "description": f"The {name}, tied fast.",
        "abilities": sorted(a | b | extra)}))
    return [f"You tie them together. You now have the {name}."]


def _settle(world: World, cid: str, target, how: str) -> list[str]:
    """It worked: change the thing, and whatever hangs on it."""
    spec = world.module.items.get(target.id)
    out = []
    if how == "flame":
        lost = [i for i in spec.lose if not world.state.things[i].at.startswith(CARRIED) and world.state.things[i].at]
        world.commit(Event(type="broke", character=cid, data={"item": target.id, "burnt": True}))
        if lost:
            world.commit(Event(type="lost", character=cid, data={"items": lost}))
        out.append(f"The {target.name} burns." + "".join(f" The {world.state.things[i].name} goes with it."
                                                          for i in lost))
    elif how == "strikes" or (how == "pries" and "locked" not in spec.props):
        world.commit(Event(type="broke", character=cid, data={"item": target.id}))
        out.append(f"The {target.name} gives way and breaks.")
    else:
        world.commit(Event(type="opened", character=cid, data={"item": target.id}))
        out.append(f"The {target.name} comes open.")
    if spec.worked:
        out.append(spec.worked)
    if found := [i for i in spec.inside if world.state.things[i].hidden is not None]:
        world.commit(Event(type="revealed", character=cid, data={"items": found, "minutes": 0}))
        out.append("You can now see: " + ", ".join(world.state.things[i].name for i in found) + ".")
    if how != "opens":
        for iid in spec.drops:
            if out_of_reach(world, iid):
                world.commit(Event(type="fell", character=cid, data={"item": iid}))
                out.append(f"The {world.state.things[iid].name} comes down within reach.")
    return out


async def use(world: World, cid: str, target_name: str, how: str, tool_name: str, judge: LLMClient,
              rolls: list | None = None) -> list[str]:
    """What happens. Raises ActionError with the reason when nothing does. Dice thrown are added to `rolls`."""
    how = how if how in ABILITIES else "strikes"
    target = _tool(world, cid, target_name)
    if target is None:
        raise actions.ActionError(f"There's no {target_name} here.")
    spec = world.module.items.get(target.id)
    tool_name = tool_name.strip()

    if how == "ties":
        other = _tool(world, cid, tool_name) if tool_name else None
        if other is None or other.id == target.id:
            raise actions.ActionError("Tie it to what?")
        for thing in (target, other):
            if not world.state.things[thing.id].at.startswith(CARRIED):
                actions.take(world, cid, thing.name)
        return _join(world, cid, target, other)

    reaching = how in ("reaches", "raises")
    if reaching and not out_of_reach(world, target.id) and how in _abilities(world, target.id):
        # "climb on the crate": the crate is the means, and what it gets you to is whatever is up there
        if up := [t for t in actions.observe(world, cid).items if out_of_reach(world, t.id)]:
            tool_name, target = target.name, up[0]
            spec = world.module.items.get(target.id)
    if how == "strikes" and tool_name and out_of_reach(world, target.id):  # something thrown or swung at it
        roll = actions.attempt(world, cid, f"knock down the {target.name}", world.module.rules.abilities[0], "", "easy")
        if rolls is not None:
            rolls.append(roll)
        if "failure" in roll["tier"]:
            return [f"You miss the {target.name}."]
        world.commit(Event(type="fell", character=cid, data={"item": target.id}))
        return [f"You knock the {target.name} down. It is within reach now."]
    if how == "raises" and not out_of_reach(world, target.id):
        raise actions.ActionError("There is nothing up there that you cannot already reach.")
    if reaching and not out_of_reach(world, target.id):
        raise actions.ActionError(f"The {target.name} is within your reach already.")
    if not reaching:
        needed = {"opens": "locked", "pries": "breaks", "strikes": "breaks", "flame": "burns"}[how]
        props = spec.props if spec else []
        if done(world, target.id):
            raise actions.ActionError(f"The {target.name} has been dealt with already.")
        if needed not in props and not (how == "pries" and "locked" in props and "breaks" in props):
            why = {"locked": "has no lock", "burns": "will not burn", "breaks": "will not give way to that"}[needed]
            raise actions.ActionError(f"The {target.name} {why}.")

    ruling = None
    if how == "opens" and not tool_name:
        tool_name = next((t.name for t in actions.observe(world, cid).carried if t.id == spec.key), "")
        if not tool_name:
            raise actions.ActionError(f"You have nothing that fits the {target.name}.")
    elif how == "strikes" and not tool_name:
        tool_name = "your boots and fists"
    elif not tool_name:
        raise actions.ActionError("You need something to do that with. Bare hands will not.")
    tool = _tool(world, cid, tool_name)
    fits = tool is not None and (tool.id == spec.key if how == "opens" else how in _abilities(world, tool.id))
    if not fits:  # nobody labelled it for this: would it serve?
        iid, ruling = await _ruled(world, cid, tool_name, how, target, judge)
        if not ruling["works"]:
            raise actions.ActionError(ruling["why"])

    if how == "flame" and spec.lose and target.id not in world.state.warned_of:
        at_risk = [world.state.things[i].name for i in spec.lose if not world.state.things[i].at.startswith(CARRIED)]
        if at_risk:
            world.commit(Event(type="cautioned", character=cid, data={"item": target.id}))
            raise actions.ActionError(f"If the {target.name} burns, the {' and the '.join(at_risk)} will burn with it. "
                                      "Do it again if you mean to.")
    out = [ruling["why"]] if ruling else []
    if (ruling and ruling["weak"]) or how == "strikes":
        abilities = world.module.rules.abilities
        roll = actions.attempt(world, cid, f"{ABILITIES[how]} the {target.name}", abilities[0], "",
                               "hard" if ruling and ruling["weak"] else "easy")
        if rolls is not None:
            rolls.append(roll)
        if "failure" in roll["tier"]:
            return out + [f"You try, and the {target.name} holds. You could try again, or another way."]
    if reaching:
        world.commit(Event(type="fell", character=cid, data={"item": target.id}))
        actions.take(world, cid, target.name)
        return out + [f"You get hold of the {target.name}. It is yours to carry now."]
    return out + _settle(world, cid, target, how)
