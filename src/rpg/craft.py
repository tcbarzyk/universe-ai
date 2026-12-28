"""Doing things to things: a few properties, a few abilities, and rules between them (design/PUZZLES.md).

A town labels its things. What happens is decided here, in code; a model is asked only about what nobody labelled (would
this serve as a tool, and what would it do to that), once, and that ruling is kept. It chooses from a fixed list of
outcomes, so whatever it says stays true afterwards. A puzzle states a problem, so any route the rules allow will do.
"""

from __future__ import annotations

import re


from orchestrator.llm import LLMClient

from . import actions, fire
from .save import World
from .world import CARRIED, Event

# what a thing can be used for, and how it reads to the player
ABILITIES = {"opens": "unlock", "pries": "prise", "strikes": "break", "flame": "set light to", "reaches": "reach",
             "raises": "get up to", "ties": "tie on to", "hooks": "hook on to", "cuts": "cut"}
JOINS = {frozenset({"ties", "hooks"}): "reaches"}  # what two abilities make when joined

REFEREE = """In an adventure game, the player wants to use "{tool}" to {how} the {target}.
{detail}
Would this work, as a sensible person would judge it? Jokes and wild stretches do not work: a feather prises nothing, \
and a wet thing lights nothing. weak = it might work but could easily fail. have = false if the thing is not one an \
ordinary traveller would have on them or could be lying about such a place. why = one short sentence to the player, \
saying what about the thing decides it. Reply as JSON."""
REFEREE_SCHEMA = {"type": "object", "required": ["have", "works", "weak", "why"], "properties": {
    "have": {"type": "boolean"}, "works": {"type": "boolean"}, "weak": {"type": "boolean"}, "why": {"type": "string"}}}


OUTCOMES = {  # what may happen to a thing nobody labelled, by what was tried
    "flame": {"burns": "it is consumed or ruined by the fire", "lights": "it now holds a fire and is not harmed"},
    "strikes": {"breaks": "it is broken", "opens": "it comes open and is not broken"},
    "pries": {"breaks": "it is broken", "opens": "it comes open and is not broken"},
    "opens": {"opens": "it comes open"},
}
def _verb(name: str, verb: str) -> str:
    """"The boards behind the stove come open"."""
    head = re.split(r" (?:of|behind|on|in|under|over|by|for|with|from) ", name)[0]
    return verb.removesuffix("s") if re.search(r"[^su]s$", head) else verb


RESULTS = {"burns": "burns", "lights": "is alight", "breaks": "gives way and breaks", "opens": "comes open"}


BODY = {"your", "my", "and", "bare", "hand", "hands", "fist", "fists", "boot", "boots", "foot", "feet"}


LOOKING = re.compile(r"(?i)\b(look|peek|peer|see|glance|spy|squint)\b.*?\b(?:through|past|in through)\b(.*)")


def to_player(why: str) -> str:
    """A referee sometimes reasons about "the player" instead of speaking to them; that is not for printing."""
    return "That would not work." if re.search(r"(?i)\bthe player\b", why) else why


def active(module) -> bool:
    return any(i.props or i.abilities or i.high for i in module.items.values())


def done(world: World, iid: str) -> bool:
    """Has it been got past: opened, broken or burnt?"""
    s = world.state
    return iid in s.opened or iid in s.broken


def out_of_reach(world: World, iid: str, cid: str = "") -> bool:
    if cid and actions.raised(world, cid):
        return False
    spec = world.module.items.get(iid)
    return bool(spec and spec.high and iid not in world.state.lowered and world.state.things[iid].kind == "item"
                and not world.state.things[iid].at.startswith(CARRIED))


def view(world: World, cid: str, text: str) -> str:
    """"Peek through the door": what can be seen of the far side of a way, or "" if that was not asked."""
    if not (found := LOOKING.search(text)):
        return ""
    scene = actions.observe(world, cid)
    named = f" {actions.norm(found[2])} "
    for path in world.module.paths:
        if scene.place_id not in path.between:
            continue
        far = path.between[1] if path.between[0] == scene.place_id else path.between[0]
        place = world.module.places[far]
        for iid in path.barred:
            spec, thing = world.module.items[iid], world.state.things[iid]
            if not any(f" {actions.norm(n)} " in named for n in (thing.name, *thing.aliases)):
                continue
            if not (done(world, iid) or spec.see_through):
                return f"The {thing.name} is shut, and you cannot see past it."
            if place.dark:
                return f"Past the {thing.name} it is too dark to make anything out."
            there = [e.name for i, e in world.state.things.items() if e.at == far and e.hidden is None and i not in path.barred]
            return f"Through the {thing.name} you can see into {place.name}. {place.description}" + (
                f" You can make out: {', '.join(there)}." if there else "")
    return ""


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


def abilities(world: World, iid: str) -> set[str]:
    if iid in world.state.broken:  # nothing to stand on, lever with or tie
        return set()
    spec = world.module.items.get(iid)
    return set(spec.abilities if spec else world.state.made_abilities.get(iid, []))


def _tool(world: World, cid: str, named: str):
    """The thing meant, if it is in hand or in sight."""
    scene = actions.observe(world, cid)
    try:
        return actions.match(named, scene.carried + scene.items, "thing")
    except actions.NotHere:
        return None


async def _ruled(world: World, cid: str, tool_name: str, how: str, target, judge: LLMClient,
                 outcomes: dict[str, str] | None = None) -> tuple[str, dict]:
    """(the tool's id, the ruling on using it so). Asked once, then remembered."""
    tool = _tool(world, cid, tool_name)
    iid = tool.id if tool else "own_" + "_".join(actions.norm(tool_name).split())
    use_on = f"{how}:{target.id}"  # what shifts a bar need not shift a door
    if held := world.state.rulings.get(iid, {}).get(use_on):
        return iid, held
    held = " (the player has it in hand)" if tool and world.state.things[tool.id].at.startswith(CARRIED) else ""
    detail = f"The {tool.name}{held}: {actions.known(world, tool)}\n" if tool else ""
    detail += f"The {target.name}: {actions.known(world, target, close=True)}"
    prompt = REFEREE.format(tool=tool.name if tool else tool_name, how=ABILITIES[how], target=target.name,
                            detail=detail)
    schema, keys = REFEREE_SCHEMA, ["have", "works", "weak", "why"]
    if outcomes:
        choices = {"nothing": "no lasting change", **outcomes}
        prompt += "\nAlso give outcome, what is true of the " + target.name + " afterwards: " + "; ".join(
            f"{k} = {v}" for k, v in choices.items()) + "."
        schema = {**schema, "required": schema["required"] + ["outcome"],
                  "properties": {**schema["properties"], "outcome": {"type": "string", "enum": list(choices)}}}
        keys.append("outcome")
    try:
        resp = await judge.complete(prompt, schema=schema, max_tokens=170)
        got = {k: resp.parsed[k] for k in keys}
        got["why"] = to_player(str(got["why"]))
    except Exception:
        raise actions.ActionError("You can't see how that would work.") from None
    if not tool and not got["have"]:
        raise actions.ActionError(f"You have nothing of the kind. {got['why']}")
    # "it might work but could easily fail" is a chance to be rolled for, never a flat no
    ruling = {"works": bool(got["works"] or got["weak"] and got["have"]), "weak": bool(got["weak"]),
              "why": _whole(str(got["why"]))}
    if outcomes:
        ruling["outcome"] = got["outcome"] if ruling["works"] and got["outcome"] in outcomes else "nothing"
    if not tool and not set(actions.norm(tool_name).split()) <= BODY:  # hands and boots are not things to carry
        world.commit(Event(type="made", character=cid, data={
            "item": iid, "name": actions.norm(tool_name), "description": "Something of your own.", "of": cid}))
    world.commit(Event(type="ruled", character=cid, data={"item": iid, "ability": use_on, **ruling}))
    return iid, ruling


def _join(world: World, cid: str, first, second) -> list[str]:
    """Two things made one, with what both can do."""
    a, b = abilities(world, first.id), abilities(world, second.id)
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
    unseen = shut_away(world, target.id)
    if how == "flame" and world.module.rules.resolver and target.id not in world.state.fires:
        return ignite(world, cid, target.id)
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
        out.append(f"The {target.name} {_verb(target.name, "comes")} open.")
    if spec.worked:
        out.append(spec.worked)
    out += show(world, cid, unseen)
    if how != "opens":
        for iid in spec.drops:
            if out_of_reach(world, iid, cid):
                world.commit(Event(type="fell", character=cid, data={"item": iid}))
                out.append(f"The {world.state.things[iid].name} comes down within reach.")
    return out


def needed(world: World, iid: str) -> bool:
    """Does something depend on this thing lasting? Nothing made up on the spot may destroy it."""
    m = world.module
    spec = m.items.get(iid)
    traded = any(iid in (o.item, o.wants) for p in m.people.values() for o in p.offers)
    return bool(spec and (spec.milestone or spec.gives or spec.drops or spec.inside) or traded
                or any(i.key == iid for i in m.items.values()) or any(c.source == iid for c in m.clues.values())
                or any(s.item == iid for s in m.stakes.values()) or (m.goal and iid in m.goal.seen_in))


async def _unplanned(world: World, cid: str, target, how: str, tool_name: str, judge: LLMClient,
                     rolls: list | None) -> list[str]:
    """Doing to a thing what nobody labelled it for."""
    if how == "flame" and target.id in world.state.alight:
        raise actions.ActionError(f"The {target.name} is alight already.")
    if not tool_name and how == "opens":
        tool_name = "your hands"  # no lock: a cork, a lid, a knot
    if not tool_name and how != "strikes":
        raise actions.ActionError("You need something to do that with. Bare hands will not.")
    solid = world.module.items.get(target.id)
    if how == "pries" and solid and solid.breakable is False and not shut_away(world, target.id):
        raise actions.ActionError(f"There is nothing on the {target.name} to lever open.")
    _, ruling = await _ruled(world, cid, tool_name or "your boots and fists", how, target, judge, OUTCOMES[how])
    outcome = ruling.get("outcome", "nothing")
    if outcome == "nothing":
        raise actions.ActionError(ruling["why"])
    spec = world.module.items.get(target.id)
    if world.module.rules.resolver and outcome == "lights" and (
            target.id in world.state.flammable or spec and (spec.flammable or "burns" in spec.props)):
        outcome = "burns"  # what catches from a neighbour is consumed by it; only a hearth or a lamp just holds a flame
    if outcome in ("burns", "breaks"):
        if needed(world, target.id):
            raise actions.ActionError(f"You think better of it: you may yet need the {target.name}.")
        if target.id not in world.state.warned_of:
            world.commit(Event(type="cautioned", character=cid, data={
                "item": target.id, "target": target.name, "how": how, "uses": tool_name}))
            raise actions.ActionError(f"That would be the end of the {target.name}. Go ahead? (y/n)")
    if ruling["weak"]:
        roll = actions.attempt(world, cid, f"{ABILITIES[how]} the {target.name}", world.module.rules.abilities[0], "",
                               "hard")
        if rolls is not None:
            rolls.append(roll)
        if "failure" in roll["tier"]:
            return [f"You try {_with(tool_name)}, and nothing comes of it yet. The {target.name} is as it was."]
    if outcome == "burns" and world.module.rules.resolver:
        return ignite(world, cid, target.id)
    kind = {"burns": "broke", "breaks": "broke", "opens": "opened", "lights": "lit"}[outcome]
    unseen = [] if outcome == "burns" else shut_away(world, target.id) if kind != "lit" else []
    world.commit(Event(type=kind, character=cid,
                       data={"item": target.id, **({"burnt": True} if outcome == "burns" else {})}))
    lit = fed(world, cid, target.id) if kind == "lit" and world.module.rules.resolver else []
    return [f"The {target.name} {RESULTS[outcome].replace('comes', _verb(target.name, 'comes'))}.", *show(world, cid, unseen), *lit]


def shut_away(world: World, iid: str) -> list[str]:
    """What is still unseen inside this thing."""
    spec = world.module.items.get(iid)
    return [i for i in (spec.inside if spec else []) if world.state.things[i].hidden is not None]


def show(world: World, cid: str, found: list[str]) -> list[str]:
    if not found:
        return []
    world.commit(Event(type="revealed", character=cid, data={"items": found, "minutes": 0}))
    return ["You can now see: " + ", ".join(world.state.things[i].name for i in found) + "."]


def ignite(world: World, cid: str, iid: str) -> list[str]:
    """It catches. What that does to it comes later, unless somebody puts it out."""
    name = world.state.things[iid].name
    if iid in world.state.fires:
        raise actions.ActionError(f"The {name} is on fire already.")
    world.commit(Event(type="caught", character=cid, data={"item": iid}))
    return [f"The {name} catches fire."]


def catches(world: World, iid: str) -> bool:
    """Would it take light from a fire it touches?"""
    spec = world.module.items.get(iid)
    flammable = iid in world.state.flammable or bool(spec and (spec.flammable or "burns" in spec.props))
    return flammable and iid not in world.state.fires and not done(world, iid) and not needed(world, iid)


def fed(world: World, cid: str, hearth: str) -> list[str]:
    """Whatever is on or in a lit hearth takes light from it, at once."""
    if hearth not in world.state.alight:
        return []
    return [line for iid, (how, other) in list(world.state.placed.items())
            if other == hearth and how in ("on", "in") and catches(world, iid) for line in ignite(world, cid, iid)]


def burn_on(world: World, cid: str, iids: list[str], turns: int = 1) -> list[str]:
    """Time passing for things that were already on fire. Plain lines about what changed."""
    out: list[str] = []
    for _ in range(turns):
        for iid in [i for i in iids if i in world.state.fires]:
            world.commit(Event(type="flared", character=cid, data={"item": iid}))
            age, thing = world.state.fires[iid], world.state.things[iid]
            if age >= fire.OUT:
                out.append(f"The {thing.name} has burned away.")
                if iid in world.module.items:
                    out += _settle(world, cid, thing_of(iid, thing), "flame")[1:]
                else:
                    world.commit(Event(type="broke", character=cid, data={"item": iid, "burnt": True}))
                continue
            if fire.stage(age) != fire.stage(age - 1):  # said when it changes, not every turn
                out.append(f"The {thing.name} is {fire.stage(age)}.")
            if age == fire.SPREADS:
                for other in fire.touching(world.state.placed, iid):
                    there = world.state.things.get(other)
                    if there and there.at == thing.at and catches(world, other):
                        world.commit(Event(type="caught", character=cid, data={"item": other}))
                        out.append(f"The fire spreads to the {there.name}.")
    return out


def thing_of(iid: str, entity) -> actions.Thing:
    return actions.Thing(iid, entity.name, entity.description)


def douse(world: World, cid: str, target_name: str, with_name: str) -> list[str]:
    """Put a fire out. Bare hands will do for one that has only just caught."""
    target = _tool(world, cid, target_name)
    if target is None:
        raise actions.NotHere(f"There's no {target_name} here.", target_name)
    if target.id not in world.state.fires and target.id not in world.state.alight:
        raise actions.ActionError(f"The {target.name} is not on fire.")
    if world.state.fires.get(target.id, 0) >= fire.SPREADS and not (with_name and _tool(world, cid, with_name)):
        raise actions.ActionError(f"The {target.name} is too fierce to beat out with bare hands.")
    world.commit(Event(type="doused", character=cid, data={"item": target.id}))
    return [f"You put out the {target.name}."]


def _with(tool_name: str) -> str:
    """"with the fire iron", "with your boots and fists"."""
    return f"with {tool_name}" if not tool_name or tool_name.startswith(("your ", "my ", "a ", "the ")) else f"with the {tool_name}"


def sewn(world: World, cid: str) -> list[tuple[str, str]]:
    """What is still sewn or fixed into something here or in hand: (the thing, what it is in)."""
    scene = actions.observe(world, cid)
    about = {t.id for t in scene.items + scene.carried}
    return [(iid, it.within) for iid, it in world.module.items.items()
            if it.within in about and world.state.things[iid].hidden is not None]


def still_sewn(world: World, cid: str, what: str) -> None:
    """Refuse a look at something that can be felt inside a thing, but that nobody has got out yet."""
    for iid, holder in sewn(world, cid):
        if actions.norm(what).removeprefix("the ") in (actions.norm(world.state.things[iid].name), iid):
            raise actions.ActionError(f"It is still inside the {world.state.things[holder].name}. You would need something "
                                      "sharp to get it out.")


def cut_free(world: World, cid: str, iid: str, tool_name: str, rolls: list | None = None) -> list[str]:
    """Get out what is fixed into something. It takes an edge; a makeshift one may slip, and nothing is lost."""
    carried = actions.observe(world, cid).carried
    named = _tool(world, cid, tool_name) if tool_name else None
    edges = [t for t in carried if "cuts" in abilities(world, t.id)]
    if not edges:
        raise actions.ActionError("You would need something sharp for this.")
    clean = lambda t: not (world.module.items.get(t.id) and world.module.items[t.id].crude)  # noqa: E731
    edge = named if named and named.id in {t.id for t in edges} else sorted(edges, key=clean, reverse=True)[0]
    inside, holder = world.state.things[iid].name, world.state.things[world.module.items[iid].within].name
    if not clean(edge):
        roll = actions.attempt(world, cid, f"cut the {inside} free", world.module.rules.abilities[0], "", "routine")
        if rolls is not None:
            rolls.append(roll)
        if "failure" in roll["tier"]:
            return [f"The {edge.name} slips and the {holder} holds on to the {inside}. You could try again."]
    world.commit(Event(type="revealed", character=cid, data={"items": [iid], "minutes": 0}))
    world.commit(Event(type="took", character=cid, data={"item": iid}))
    return [f"You cut the {inside} out of the {holder} with the {edge.name}. You hold it now."]


NEEDS = {"opens": "locked", "pries": "breaks", "strikes": "breaks", "flame": "burns"}  # what a thing must be, to be got past


def takes(spec, how: str) -> bool:
    return bool(spec) and NEEDS[how] in spec.props


def guarded(world: World, iid: str, place: str) -> str:
    """Whose lock it is, if they are there to see it: nobody gets at it while they look on. Else ""."""
    spec = world.module.items.get(iid)
    owner = spec.owner if spec and "locked" in spec.props else ""
    if not owner or world.state.things[owner].at != place or owner in world.state.allowed:
        return ""
    block = actions.current_block(world, owner)
    return "" if block and block.state == "asleep" else owner


def serves(world: World, tool: str, how: str, target: str) -> bool:
    """Is this thing made for doing that to that one?"""
    spec = world.module.items.get(target)
    return bool(spec) and tool == spec.key if how == "opens" else how in abilities(world, tool)


def against(world: World, by: str, target: str, how: str) -> str:
    """Why this person cannot, or will not, break or force that. "" if they can. Words complete "You ..."."""
    spec, name = world.module.items.get(target), world.state.things[target].name
    if done(world, target):
        return f"can see that the {name} is {'open' if target in world.state.opened else 'broken'} already"
    if not takes(spec, how):
        return f"cannot see any way of doing that to the {name}"
    if spec.owner and spec.owner != by:
        return f"will not damage what belongs to {world.state.things[spec.owner].name}"
    return ""


def work(world: World, cid: str, by: str, target: str, how: str, tool: str) -> tuple[str, list[str]]:
    """Somebody other than the player breaks or forces a thing. (why not, what happens). No roll: whether they will
    was settled when they agreed, and only a thing made for the job will do."""
    at = world.state.things[target].at
    if why := against(world, by, target, how):
        return why, []
    if owner := guarded(world, target, at):
        return f"would not, with {world.state.things[owner].name} watching", []
    if world.state.things[tool].at != by or not serves(world, tool, how, target):
        return "have nothing to do it with", []
    return "", _settle(world, cid, actions.Thing(target, world.state.things[target].name, ""), how)


async def use(world: World, cid: str, target_name: str, how: str, tool_name: str, judge: LLMClient,
              rolls: list | None = None) -> list[str]:
    """What happens. Raises ActionError with the reason when nothing does. Dice thrown are added to `rolls`."""
    how = how if how in ABILITIES else "strikes"
    target = _tool(world, cid, target_name)
    if target is None:
        raise actions.NotHere(f"There's no {target_name} here.", target_name)
    spec = world.module.items.get(target.id)
    tool_name = tool_name.strip()
    if not tool_name and how in ("flame", "pries"):  # not named: whatever in hand is made for it
        tool_name = next((t.name for t in actions.observe(world, cid).carried if how in abilities(world, t.id)), "")

    if how == "ties":
        other = _tool(world, cid, tool_name) if tool_name else None
        if other is None or other.id == target.id:
            raise actions.ActionError("Tie it to what?")
        for thing in (target, other):
            if not world.state.things[thing.id].at.startswith(CARRIED):
                actions.take(world, cid, thing.name)
        return _join(world, cid, target, other)

    reaching = how in ("reaches", "raises")
    if reaching and tool_name and (means := _tool(world, cid, tool_name)) and means.id in world.state.broken:
        raise actions.ActionError(f"The {means.name} is broken; it will not get you up there.")
    if reaching and not out_of_reach(world, target.id, cid) and how in abilities(world, target.id):
        # "climb on the crate": the crate is the means, and what it gets you to is whatever is up there
        if up := [t for t in actions.observe(world, cid).items if out_of_reach(world, t.id, cid)]:
            tool_name, target = target.name, up[0]
            spec = world.module.items.get(target.id)
    if how == "strikes" and tool_name and out_of_reach(world, target.id, cid):  # something thrown or swung at it
        roll = actions.attempt(world, cid, f"knock down the {target.name}", world.module.rules.abilities[0], "", "easy")
        if rolls is not None:
            rolls.append(roll)
        if "failure" in roll["tier"]:
            return [f"You miss the {target.name}."]
        world.commit(Event(type="fell", character=cid, data={"item": target.id}))
        return [f"You knock the {target.name} down. It is within reach now."]
    if how == "raises" and not out_of_reach(world, target.id, cid):
        raise actions.ActionError("There is nothing up there that you cannot already reach.")
    if reaching and not out_of_reach(world, target.id, cid):
        raise actions.ActionError(f"The {target.name} is within your reach already.")
    if not reaching:
        needed = NEEDS[how]
        props = spec.props if spec else []
        if done(world, target.id):
            state = "open" if target.id in world.state.opened else "broken"
            raise actions.ActionError(f"The {target.name} is {state} already.")
        closed = world.state.shut.get(target.id) if how in ("opens", "pries") else ""
        if (how == "opens" and tool_name.lower() in ("", "hands", "your hands", "my hands", "hand") and not closed and spec and "locked" not in spec.props
                and (spec.facts or any(c.source == target.id for c in world.module.clues.values()))):
            # nothing shuts it: opening it is looking into it
            return [x for x in (f"The {target.name} is open already.", spec.facts) if x] + actions.study(world, cid, target.id)
        if closed == "loose":
            unseen = shut_away(world, target.id)
            world.commit(Event(type="opened", character=cid, data={"item": target.id}))
            return [f"The {target.name} {_verb(target.name, "comes")} open.", *show(world, cid, unseen)]
        if closed == "sealed" and not tool_name:
            raise actions.ActionError(f"The {target.name} is sealed tight. You would need something to break the seal.")
        if needed not in props and not (how == "pries" and "locked" in props and "breaks" in props):
            return await _unplanned(world, cid, target, how, tool_name, judge, rolls)

    if not reaching and (owner := guarded(world, target.id, world.state.characters[cid].place)):
        raise actions.ActionError(f"{world.state.things[owner].name} is watching, and will not have you at "
                                  f"the {target.name}.")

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
    fits = tool is not None and serves(world, tool.id, how, target.id)
    if not fits:  # nobody labelled it for this: would it serve?
        iid, ruling = await _ruled(world, cid, tool_name, how, target, judge)
        if not ruling["works"]:
            raise actions.ActionError(ruling["why"])

    if how == "flame" and spec.lose and target.id not in world.state.warned_of:
        at_risk = [world.state.things[i].name for i in spec.lose if not world.state.things[i].at.startswith(CARRIED)]
        if at_risk:
            world.commit(Event(type="cautioned", character=cid, data={
                "item": target.id, "target": target.name, "how": how, "uses": tool_name}))
            raise actions.ActionError(f"If the {target.name} burns, the {' and the '.join(at_risk)} will burn with it. "
                                      "Go ahead? (y/n)")
    out: list[str] = []  # the referee's reasoning is for refusals; what happened speaks for itself
    if how == "strikes" or (ruling and ruling["weak"]):
        out.append(f"You go at it {_with(tool_name)}.")
    if (ruling and ruling["weak"]) or how == "strikes":
        roll = actions.attempt(world, cid, f"{ABILITIES[how]} the {target.name}", world.module.rules.abilities[0], "",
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
