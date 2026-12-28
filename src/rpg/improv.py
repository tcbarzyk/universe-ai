"""Anything with no action of its own: a model says what it would do, from a short list of effects; code decides
whether each can happen, rolls if it must, and only what really happens is told."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import actions, deeds, needs, overrides, rules, resolver, use_on
from .save import World
from .world import Event

KINDS = ["take", "move", "break", "burn", "consume", "mend", "hurt", "handle", "heard", "opinion"]
SIDE_EFFECTS = ("heard", "opinion")  # these count only when nothing else was to happen
MAX_EFFECTS = 3
PART = re.compile(r"(?i)\b(slice|piece|bit|portion|mouthful|corner|strip|handful)\b")
HANDING = re.compile(r"(?i)\b(give|gives|giving|hand|hands|offer|pass|present)\b")

SCHEMA = {"type": "object", "properties": {
    "possible": {"type": "boolean"}, "why_not": {"type": "string"}, "risky": {"type": "boolean"},
    "unseen": {"type": "boolean"},
    "effects": {"type": "array", "items": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": KINDS}, "thing": {"type": "string"}, "person": {"type": "string"},
        "to": {"type": "string"}, "delta": {"type": "integer"}}, "required": ["kind"]}}},
    "required": ["possible", "why_not", "risky", "effects"]}

PROMPT = """In a story, the player tries: "{text}"
Their whole line was: "{line}"
Say what it would really change if it worked. Use only these effects, at most {limit}, and only what the player's \
words ask for:
- take: the player gets a thing (thing = the very thing they end up holding, never the shelf, rack or bag it comes \
off or out of; person = whom it is taken from, if anyone)
- move: a thing carried or lying here ends up elsewhere (thing; to = "here", "gone" if lost for good, or a person)
- break: a thing is visibly damaged (thing)
- burn: a thing is set alight (thing)
- mend: something broken is put back together (thing)
- consume: a thing is eaten, drunk or used up, so that none of it is left (thing)
- hurt: a person is struck or injured on purpose (person; thing = what it is done with, if anything)
- handle: a person is touched, held, helped or pulled at with no harm meant (person)
- (a tool or part that plainly belongs to something listed here is there to be taken)
- heard: the people here see or hear it, and nothing else comes of it
- opinion: a person thinks better or worse of the player (person; delta = 1 or -1)
possible: false if it cannot be done at all here, by one person, now: it needs something that is not here or carried, \
it is far too big or slow, or it cannot happen in this world. Then why_not = one short sentence to the player, and no \
effects.
A stunt that changes nothing but could go wrong (climbing something, a jump) is possible: effect heard, risky true.
risky: it could fail. unseen: the player is trying to do it without being noticed.

THE SCENE
{scene}
For sale, in the seller's keeping: {wares}
Reply as JSON."""


@dataclass
class Result:
    facts: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    reactions: list[tuple[str, str]] = field(default_factory=list)  # who speaks up, and how
    seen: str = ""  # what those present saw, when nobody else is prompted to speak


async def judge_effects(world: World, cid: str, text: str, judge: LLMClient, line: str = "") -> dict | None:
    scene = actions.observe(world, cid)
    prompt = PROMPT.format(text=text, line=line or text, limit=MAX_EFFECTS, scene=resolver.picture(world, cid),
                           wares="; ".join(f"{o['item']} ({o['person']})" for o in scene.offers) or "none")
    try:
        got = (await judge.complete(prompt, schema=SCHEMA, max_tokens=400)).parsed
        return got if isinstance(got, dict) and isinstance(got.get("effects"), list) else None
    except Exception:
        return None


def _find(things: list, name: str):
    if not name.strip():
        return None
    try:
        return actions.match(name, things, "thing")
    except actions.ActionError:
        return None


def _flame(world: World, cid: str) -> bool:
    scene = actions.observe(world, cid)
    return any("fire" in spec.gives for t in scene.carried + scene.items
               if (spec := world.module.items.get(t.id)))


def _exists(world: World, name: str) -> bool:
    """Is there already a thing called this? Then it is somewhere else, and there is no second one to be had."""
    wanted = actions.norm(name).removeprefix("the ")
    return any(wanted in map(actions.norm, (t.name, *t.aliases)) for t in world.state.things.values() if t.kind == "item")


def _new_thing(world: World, cid: str, name: str, of: str) -> str:
    iid = f"part{sum(1 for i in world.state.things if i.startswith('part')) + 1}"
    world.commit(Event(type="made", character=cid, data={"item": iid, "name": name[:60], "of": of,
                                                         "description": f"Taken from {world.state.things[of].name}."}))
    return iid


def _forced(world: World, cid: str, text: str, step: dict) -> str:
    """The name of a locked or breakable-open thing here that they are going at, or ""."""
    if not overrides.forces(text):
        return ""
    for t in actions.observe(world, cid).items:
        spec = world.module.items.get(t.id)
        if spec and {"locked", "breaks"} & set(spec.props) and not craft_done(world, t.id):
            names = [actions.norm(n) for n in (t.name, *spec.aliases)]
            said = actions.norm(f"{text} {step.get('target') or ''} {step.get('uses') or ''}")
            if any(n in said for n in names):
                return t.name
    return ""


def craft_done(world: World, iid: str) -> bool:
    return iid in world.state.broken or iid in world.state.opened


async def _can_happen(world: World, cid: str, plans: list, judge: LLMClient, out: Result) -> list:
    """Settle what cannot be done before any dice are thrown: a roll that succeeds has to change something.
    Forcing what is locked or made to give way follows the same rules as breaking it any other way."""
    from . import craft  # it builds on this
    keep = []
    for e, thing, person in plans:
        kind = e["kind"]
        if kind == "mend" and (thing.id not in world.state.broken or thing.id in world.state.burnt):
            out.notices.append(f"There is no mending the {thing.name}." if thing.id in world.state.burnt
                               else f"The {thing.name} is not broken.")
            continue
        if kind == "break" and (spec := world.module.items.get(thing.id)) and {"locked", "breaks"} & set(spec.props):
            try:
                rolls: list = []
                said = await craft.use(world, cid, thing.name, "strikes", "", judge, rolls)
                out.notices += [_roll_text(r) for r in rolls]
                out.facts += said
            except actions.ActionError as e_:
                out.notices.append(str(e_))
            continue
        if kind in ("break", "burn") and (thing.id in world.state.broken
                                          or not (await deeds.traits(world, thing.id, judge))[0]):
            out.notices.append(f"The {thing.name} will not {'burn' if kind == 'burn' else 'break'}.")
            continue
        keep.append((e, thing, person))
    return keep


async def perform(world: World, cid: str, text: str, step: dict, judge: LLMClient,
                  line: str = "") -> Result | None:
    """Carry out a free-form action. None if the model gave nothing usable."""
    from . import craft  # it builds on this
    got = await judge_effects(world, cid, text, judge, line)
    if got is None:
        return None
    effects = [e for e in got["effects"] if isinstance(e, dict) and e.get("kind") in KINDS][:MAX_EFFECTS]
    out = Result()
    if (forced := _forced(world, cid, line or text, step)) and not any(e["kind"] in ("break", "burn", "take")
                                                                      for e in effects):
        got, effects = {**got, "possible": True, "risky": False}, [{"kind": "break", "thing": forced}]
    if not got.get("possible") or not effects:
        out.notices.append(str(got.get("why_not") or "").strip() or "That would change nothing.")
        return out

    scene = actions.observe(world, cid)
    # what they think of it follows from what was done, so the model's guess is only kept when nothing else was
    if any(e["kind"] not in SIDE_EFFECTS for e in effects):
        effects = [e for e in effects if e["kind"] not in SIDE_EFFECTS]
    plans, unlisted = [], set()  # (effect, thing, person), only those that can happen
    for e in effects:
        kind, name = e["kind"], str(e.get("thing") or "")
        person = _find(scene.people, str(e.get("person") or ""))
        thing = _find(scene.items + scene.carried, name)
        if kind == "take" and thing is None and not person:  # wares are in the seller's hands, not lying here
            person = next((_find(scene.people, o["person"]) for o in scene.offers if _find([actions.Thing(o["item"], o["item"], "")], name)), None)
        if kind in ("take", "move") and thing is None and (who := actions.person_here(world, cid, name)):
            kind, person = "handle", who  # a person is not a thing to be picked up
        elif kind == "hurt" and not deeds.means_harm(line or text):  # nobody is struck who was not meant to be
            kind = "handle"
        e = {**e, "kind": kind}
        said = line or text
        if kind in ("break", "move") and re.search(r"(?i)\bunlock", said) and not use_on.HARM.search(said):
            out.notices.append("That does not unlock it. You need a key that fits, used on the lock itself.")
            continue
        if kind == "break" and thing and PART.search(said) and not use_on.HARM.search(said):  # a slice is not ruin
            kind, e = "take", {**e, "kind": "take", "off": thing.id, "thing": f"{PART.search(said)[1].lower()} of {thing.name}"}
        if kind == "handle":
            if person:
                plans.append((e, None, person))
            continue
        if kind == "take":
            if person:  # out of their hands or pockets
                theirs = [actions.Thing(i, t.name, "") for i, t in world.state.things.items() if t.at == person.id
                          and t.kind == "item"]
                thing = _find(theirs, name)
                if not name.strip():
                    continue
            elif thing is None and name.strip():  # part of the furniture: a hammer on a rack
                from .resolve import find
                if iid := await find(world, cid, name, judge):
                    thing = actions.Thing(iid, world.state.things[iid].name, "")
                    if world.state.things[iid].origin != "authored":
                        unlisted.add(iid)
            if not person and (thing is None or thing in scene.carried):
                # not by a name they have not heard: it may be something they have yet to find
                heard = set(actions.norm(name).split()) & set(actions.norm(line or text).split())
                out.notices.append(f"There is no {name if heard else 'such thing'} here to take.")
                continue
            if not person and not actions.portable(world, thing.id) and name.strip().lower() not in thing.name.lower():
                e = {**e, "off": thing.id}  # a hammer off the rack, not the rack
        elif kind in ("move", "break", "burn", "consume", "mend") and thing is None:
            from .resolve import find
            try:
                if name.strip() and (iid := await find(world, cid, name, judge)):
                    thing = actions.Thing(iid, world.state.things[iid].name, "")
            except actions.ActionError:
                pass
        if kind in ("move", "break", "burn", "consume", "mend") and thing is None:
            out.notices.append(f"There is no {name or 'such thing'} here.")
            continue
        elif kind in ("hurt", "opinion") and person is None:
            continue
        if kind == "move" and thing not in scene.carried and not actions.portable(world, thing.id):
            out.notices.append(f"The {thing.name} will not be shifted.")
            continue
        if kind == "burn" and not _flame(world, cid):
            return Result(notices=["You have nothing to light it with."])  # nothing else was asked for
        if kind == "hurt" and name.strip() and thing is None:
            out.notices.append(f"You have no {name}.")
            continue
        if kind == "break" and thing and any(h == thing.id for _, h in craft.sewn(world, cid)):
            out.notices.append(f"That does not get you into the {thing.name}. You would need something sharp.")
            continue
        plans.append((e, thing, person))
    plans = await _can_happen(world, cid, plans, judge, out)
    if not plans:
        return out

    mending = [x for x in plans if x[0]["kind"] == "mend"]
    stealing = any(e["kind"] == "take" and p for e, _, p in plans)
    won, full, rolled = True, False, False
    if stealing and not mending and actions.ready(world, cid, "light_fingers"):
        actions.spend(world, cid, "light_fingers")
        out.notices.append("Light fingers: no roll needed.")
    elif got.get("risky") and any(e["kind"] != "handle" for e, _, _ in plans) or stealing or mending:  # a repair can always be botched
        ability = "Dexterity" if stealing else str(step.get("ability") or "") or world.module.rules.abilities[0]
        skill = "Sneaking" if stealing else str(step.get("skill") or "")
        roll = actions.attempt(world, cid, text, ability, skill, str(step.get("difficulty") or ""),
                               str(step.get("danger") or "none"))
        rolled = True
        out.notices.append(_roll_text(roll))
        if roll["harm"]:
            out.notices += actions.harm(world, cid, roll["harm"])
        won, full = roll["tier"] in rules.TIERS[2:], roll["tier"] == rules.TIERS[3]
    name = world.state.characters[cid].name
    if not won:
        out.facts.append(f"You try to {text}, and fail. Nothing changes.")
        out.seen = f"{name} tried to {text}, and failed."
        for _, _, person in plans:  # caught with a hand where it should not be
            if stealing and person:
                out.reactions += deeds.offence(world, cid, "theft", "tried to steal from them", person.id)
                break
        return out

    quiet = bool(got.get("unseen")) and full
    for e, thing, person in plans:
        kind = e["kind"]
        if kind == "mend":
            if thing.id not in world.state.broken or thing.id in world.state.burnt:
                out.notices.append(f"There is no mending the {thing.name}." if thing.id in world.state.burnt
                                   else f"The {thing.name} is not broken.")
                continue
            world.commit(Event(type="mended", character=cid, data={"item": thing.id}))
            out.facts.append(f"You put the {thing.name} back together.")
            for g in [g for g in world.state.grudges if g["by"] == cid and g["item"] == thing.id]:
                needs.ease(world, cid, g["who"], g["weight"], ("damage",), thing.id)
                out.notices.append(f"{world.state.things[g['who']].name} will see that it is mended.")
        elif kind == "consume":
            if thing not in scene.carried and not actions.portable(world, thing.id):
                out.notices.append(f"You cannot make away with the {thing.name} like that.")
                continue
            if craft.needed(world, thing.id):
                out.notices.append(f"You think better of it: you may yet need the {thing.name}.")
                continue
            theirs = deeds.owner(world, thing.id)
            world.commit(Event(type="shifted", character=cid, data={"item": thing.id, "to": ""}))
            out.facts.append(f"The {thing.name} is used up. None of it is left.")
            if theirs:
                _wrong(world, cid, "theft", f"used up the {thing.name}", theirs, quiet, out)
        elif kind == "take":
            keeper = world.module.places[world.state.characters[cid].place].keeper
            if (e.get("off") or person and not thing) and _exists(world, str(e["thing"])):
                out.notices.append(f"There is no {e['thing']} to be had there.")
                continue
            if e.get("off"):
                _new_thing(world, cid, str(e["thing"]), e["off"])
                out.facts.append(f"You take a {e['thing']} from the {thing.name}. You now carry it.")
                if victim := deeds.owner(world, e["off"]) or keeper:
                    _wrong(world, cid, "theft", f"took a {e['thing']}", victim, quiet, out)
            elif person:
                iid = thing.id if thing else _new_thing(world, cid, str(e["thing"]), person.id)
                label = world.state.things[iid].name
                if thing:
                    world.commit(Event(type="taken", character=cid, data={"item": iid}))
                out.facts.append(f"You take the {label} from {person.name}. You now carry it.")
                _wrong(world, cid, "theft", f"took the {label}", person.id, quiet, out)
            else:
                said, reactions = await deeds.take(world, cid, thing.name, judge)
                out.facts.append(said)
                out.reactions += reactions
                if thing.id in unlisted and keeper:  # off someone's premises
                    _wrong(world, cid, "theft", f"took the {thing.name}", keeper, quiet, out)
        elif kind == "move":
            to = str(e.get("to") or "here")
            holder = _find(scene.people, to)
            where = holder.id if holder else "" if to == "gone" else world.state.characters[cid].place
            if thing not in scene.carried and not actions.portable(world, thing.id):
                out.notices.append(f"The {thing.name} will not be shifted.")
                continue
            if thing in scene.carried and not holder and to != "gone" and not overrides.lets_go(text):
                out.facts.append(f"You still have the {thing.name}.")  # using a thing is not putting it down
                continue
            if to == "gone" and craft.needed(world, thing.id):
                out.notices.append(f"You think better of it: you may yet need the {thing.name}.")
                continue
            theirs = deeds.owner(world, thing.id)
            if holder and thing in scene.carried and HANDING.search(line or text):  # that is a present, however read
                said, who, how = await deeds.give(world, cid, thing.name, holder.name, judge)
                took = next(k for k, words in deeds.TAKEN.items() if words == how)
                out.facts.append(said)
                out.notices += needs.gift(world, cid, who, thing.id, took, False)
                out.reactions.append((who, f"given:{how}"))
                continue
            world.commit(Event(type="shifted", character=cid, data={"item": thing.id, "to": where}))
            out.facts.append(f"The {thing.name} " + (f"is now with {holder.name}." if holder else
                                                    "is gone for good." if to == "gone" else "lies here."))
            if theirs and to == "gone":
                _wrong(world, cid, "damage", f"made away with the {thing.name}", theirs, quiet, out)
        elif kind in ("break", "burn"):
            keeper = world.module.places[world.state.characters[cid].place].keeper
            theirs = deeds.owner(world, thing.id) or keeper
            world.commit(Event(type="broke", character=cid, data={"item": thing.id, "burnt": kind == "burn"}))
            done = "burnt" if kind == "burn" else "broke"
            if kind == "burn" and (thing in scene.carried or actions.portable(world, thing.id)) \
                    and "fire" not in getattr(world.module.items.get(thing.id), "gives", []):
                world.commit(Event(type="shifted", character=cid, data={"item": thing.id, "to": ""}))
                out.facts.append(f"The {thing.name} burns to nothing.")
            else:
                out.facts.append(f"The {thing.name} " + ("goes up in flames, and is left burnt." if kind == "burn"
                                                         else "breaks."))
            if theirs or kind == "burn":  # a fire is everyone's business
                _wrong(world, cid, "damage", f"{done} the {thing.name}", theirs, False, out)
        elif kind == "handle":
            said, reactions = deeds.handled(world, person.id)
            out.facts.append(said)
            out.reactions += reactions
        elif kind == "hurt":
            pid = person.id
            said, reactions, roll, hurts = deeds.strike(world, cid, pid, thing.name if thing else "")
            out.notices += [_roll_text(roll), *hurts]
            out.facts.append(said)
            out.reactions += reactions
        elif kind == "opinion":
            delta = max(-1, min(1, int(e.get("delta") or 0)))
            if delta:
                world.commit(Event(type="regarded", character=cid, data={"person": person.id, "delta": delta}))
                out.notices.append(f"{person.name} thinks {'better' if delta > 0 else 'worse'} of you.")
                out.reactions.append((person.id, "noticed"))
        elif kind == "heard":
            out.facts.append(f"You manage it, just as you meant to.{actions.ASIDE}Do not say that it fails, sticks or goes wrong. "
                             "Nothing else changes because of it." if rolled else "You try it, and nothing comes of it.")
            out.seen = f"{name} did this: {text}."
    if out.facts:  # what was refused must not be told as if it happened
        out.facts += [f"{actions.ASIDE}This did NOT happen, so do not say that it did: {n}" for n in out.notices
                      if not n.startswith(("Roll", "Nobody", "WARNING", "You are")) and "thinks" not in n]
    if out.seen:
        for pid in deeds.awake_here(world, cid):
            actions.remember(world, cid, pid, f"You saw it: {out.seen}")
    return out


def _wrong(world: World, cid: str, kind: str, what: str, victim: str, quiet: bool, out: Result) -> None:
    if quiet:  # nobody saw; the owner finds out later
        if victim:
            world.commit(Event(type="missed", data={"person": victim, "who": cid, "what": what,
                                                    "due": world.state.minute + deeds.NOTICED_AFTER}))
        out.notices.append("Nobody seems to have noticed.")
    else:
        out.reactions += deeds.offence(world, cid, kind, what, victim)


def _roll_text(got: dict) -> str:
    from .verbs import roll_line  # the one place rolls are worded
    return roll_line(got)
