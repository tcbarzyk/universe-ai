"""One player turn: free text -> interpreter -> validated actions -> narrator.

The interpreter only *chooses* actions; `rpg.actions` decides whether they happen.
The narrator only receives the facts and the Scene, never private module data.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions
from .save import World

MAX_STEPS = 4
FIND_SCHEMA = {
    "type": "object",
    "properties": {"listed": {"type": "string"}, "plausible": {"type": "boolean"},
                   "name": {"type": "string"}, "description": {"type": "string"}},
    "required": ["listed", "plausible", "name", "description"],
}

FIND = """A player in a late medieval world reaches for something by a name the game doesn't recognise.

FIRST: are they referring to one of the LISTED things, using another word for it or naming a part of it \
(for example "board" or "sign" for a posted notice)? If so, put its exact listed name in "listed" and set \
plausible to false. Otherwise leave "listed" empty.

OTHERWISE decide whether an ordinary example of it would plausibly be lying around at this place, free for anyone, and
small enough to carry. Yes: stones, pebbles, sticks, branches, leaves, straw, mud, feathers, bits of rope,
broken pottery, weeds, flowers, litter typical of the place. No: money, valuables, weapons, keys, documents,
food or tools that belong to someone, animals, people, large fixtures, anything magical or important to a story,
and anything that would not be found at such a place.

Place: {place}. {description}
LISTED things here:{listed}
Player wants: {target}

A new thing must be exactly the kind of thing they asked for, never a substitute.

Reply as JSON. If plausible, give a short lowercase name (for example "forked branch") and a one-sentence
description. If not, set plausible to false and leave the others empty."""

KEEP_DETAILS = 8  # most recent close-up details per thing fed back to the model

CLOSEUP = """You describe one thing up close in a text adventure, second person, present tense, 3 to 5 sentences.
Answer what the player actually asked. Add new, specific, grounded sensory detail about THIS thing only: material, \
wear, marks, smell, how it was made, what it suggests. Setting: late medieval, very little magic.
Rules: stay consistent with KNOWN details and do not repeat them back. Do not describe the rest of the scene. \
Do not introduce any new person, creature or object that could be picked up or talked to. Nobody speaks. \
The player has not moved or touched anything: describe only what can be perceived from where they stand (no touching, entering or wading). \
Nothing happens or changes. If the player cannot tell something just by looking, say so."""

VERBS = ["move", "take", "drop", "examine", "look", "wait", "talk", "other"]

SCHEMA = {
    "type": "object",
    "properties": {"actions": {"type": "array", "items": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": VERBS},
                       "target": {"type": "string"}, "minutes": {"type": "integer"}},
        "required": ["action", "target"]}}},
    "required": ["actions"],
}

INTERPRET = """You translate a player's words in a text adventure into engine actions. Reply as JSON only.

Actions:
- move: go somewhere (target = the place the player named)
- take / drop: pick up, grab, collect or put down ANY thing, listed or not, e.g. a rock or stick off the ground (target = just the thing)
- examine: look closely at, or ask about, one person, thing or feature (target = it)
- look: look around in general (target = "")
- wait: let time pass (target = "", minutes = how long)
- talk: say something to someone (target = who)
- other: anything else (target = short summary of the attempt)

Use several actions only if the player clearly asked for several, in order. Do not add actions they did not ask for.
If the player names a place that is not listed, keep their word as the target.

Ways on: {exits}
People here: {people}
Things here: {items}
Carried: {carried}

Player: {text}"""

NARRATOR = """You narrate a text adventure in second person, present tense, in vivid but plain prose.
Follow the LENGTH instruction. Every person and thing named in SCENE is something the player can interact with: when \
describing a place, mention each of them naturally, using their names, drawing on the details given.
Strict rules:
- Describe ONLY what is in FACTS and SCENE. Do not add people, objects, places, exits or events.
- Never add weather, clothing, expressions, actions or details that FACTS and SCENE do not state.
- There is no compass: never say north, south, east, west, left or right.
- No sounds, animals or crowds unless stated. End after describing what is there; no closing flourish.
- Nobody speaks. Do not invent dialogue, motives or secrets.
- Do not decide that an attempt succeeded or had consequences unless FACTS say so.
- No purple prose, no questions to the player, no list of options."""


def _detailed(things) -> str:
    return "".join(f"\n  * {t.name}: {t.description}" for t in things) or " none"


def _names(things) -> str:
    return ", ".join(t.name for t in things) or "none"


async def interpret(client: LLMClient, scene: actions.Scene, text: str) -> list[dict]:
    prompt = INTERPRET.format(exits=", ".join(e.name + (f" (also called: {', '.join(e.aliases)})" if e.aliases else "")
                                              for e in scene.exits), people=_names(scene.people),
                              items=_names(scene.items), carried=_names(scene.carried), text=text)
    resp = await client.complete(prompt, schema=SCHEMA, max_tokens=300)
    found = resp.parsed.get("actions", []) if isinstance(resp.parsed, dict) else []
    return [a for a in found if isinstance(a, dict) and a.get("action") in VERBS][:MAX_STEPS]


async def find(world: World, cid: str, target: str, judge: LLMClient) -> str | None:
    """Resolve an unrecognised name: an existing thing under another word, or a new everyday one.

    Returns its id, or None if there's nothing to find."""
    scene = actions.observe(world, cid)
    try:
        resp = await judge.complete(
            FIND.format(place=scene.place, description=scene.description, target=target,
                        listed=_detailed(scene.people + scene.items + scene.carried)),
            schema=FIND_SCHEMA, max_tokens=200)
        p = resp.parsed
        if isinstance(p, dict) and str(p.get("listed", "")).strip():
            try:
                return actions.match(str(p["listed"]), scene.people + scene.items + scene.carried, "thing").id
            except actions.ActionError:
                return None
        if not (isinstance(p, dict) and p.get("plausible") is True):
            return None
        return actions.add_found(world, cid, str(p.get("name", "")), str(p.get("description", "")))
    except actions.ActionError:
        raise
    except Exception:  # model down or bad output: simply find nothing
        return None


async def reach_for(world: World, cid: str, target: str, judge: LLMClient) -> str:
    """Before taking: if nothing listed fits, see whether an everyday one is lying around."""
    scene = actions.observe(world, cid)
    try:
        thing = actions.match(target, scene.items, "thing")
        # "a stone" shouldn't mean the stone well
        if actions.portable(world, thing.id) or actions.names_it_exactly(target, thing):
            return target
    except actions.NotHere:
        pass
    return await find(world, cid, target, judge) or target


async def perform(world: World, cid: str, steps: list[dict],
                  judge: LLMClient) -> tuple[list[str], list[str]]:
    """Run steps in order, stopping at the first impossible one.

    Returns (facts for the narrator, notices shown to the player as-is).
    """
    facts, notices = [], []
    for step in steps:
        verb, target = step["action"], str(step.get("target") or "")
        try:
            if verb == "move":
                dest = actions.move(world, cid, target)
                facts.append(f"You walk to {dest.name} ({dest.minutes} minutes).")
            elif verb == "take":
                target = await reach_for(world, cid, target, judge)
                got = actions.take(world, cid, target)
                facts.append(f"You pick up the {got.name}. It is: {got.description}")
            elif verb == "drop":
                facts.append(f"You put down the {actions.drop(world, cid, target).name}.")
            elif verb == "examine":
                t = actions.examine(world, cid, target)
                facts.append(f"You look closely at {t.name}: {t.description}")
            elif verb == "wait":
                minutes = step.get("minutes")
                minutes = minutes if isinstance(minutes, int) and minutes > 0 else 60
                actions.wait(world, cid, min(minutes, actions.MAX_WAIT))
                facts.append(f"You wait. {minutes} minutes pass.")
            elif verb == "look":
                facts.append("You look around.")
            elif verb == "talk":
                notices.append("People can't answer yet: conversation arrives in milestone 3.")
                break
            else:
                facts.append(f"You try this: {target or 'something'}. Nothing in the world changes.")
        except actions.ActionError as e:
            notices.append(str(e))
            break
    return facts, notices


async def play_turn(world: World, cid: str, *, interpreter: LLMClient, narrator: LLMClient,
                    text: str = "", direct: dict | None = None) -> AsyncIterator[dict]:
    """Yields {"notice": str} and {"t": narration chunk}. `direct` (a panel click) skips the interpreter."""
    if direct is not None:
        steps = [direct] if direct.get("action") in VERBS else []
    else:
        try:
            steps = await interpret(interpreter, actions.observe(world, cid), text)
        except Exception as e:  # model down or bad output: say so, change nothing
            yield {"notice": f"Couldn't interpret that ({type(e).__name__}: {e})"}
            return
    if not steps:
        yield {"notice": "I couldn't tell what you meant to do."}
        return

    if len(steps) == 1:
        step = steps[0]
        if step["action"] == "look" and str(step.get("target") or "").strip():
            step = {**step, "action": "examine"}
        if step["action"] == "examine":
            async for ev in close_up(world, cid, str(step.get("target") or ""), text, narrator, interpreter):
                yield ev
            return

    facts, notices = await perform(world, cid, steps, interpreter)
    for n in notices:
        yield {"notice": n}
    if not facts:
        return

    s = actions.observe(world, cid)
    arrived = any(step["action"] in ("move", "look") for step in steps)
    length = ("two short paragraphs describing the whole place, every person and every thing, and the ways on."
              if arrived else "1 or 2 sentences about only what just happened.")
    prompt = "FACTS:\n" + "\n".join(f"- {f}" for f in facts)
    if arrived:
        prompt += (f"\n\nSCENE:\nPlace: {s.place}. {s.description}\nTime: {s.time}\n"
                   f"People here:{_detailed(s.people)}\nThings here:{_detailed(s.items)}\n"
                   f"Ways on: {_names(s.exits)}")
    else:
        prompt += f"\n\nPlace (for context only, do not describe it): {s.place}"
    prompt += f"\n\nLENGTH: {length}"
    wrote = False
    try:
        async for chunk in narrator.stream([{"role": "user", "content": prompt}],
                                           system=NARRATOR, max_tokens=700):
            wrote = True
            yield {"t": chunk}
    except Exception as e:
        yield {"notice": f"Narrator unavailable ({type(e).__name__})."}
    if not wrote:
        yield {"t": " ".join(facts)}  # the facts still reach the player


async def close_up(world: World, cid: str, target: str, asked: str,
                   narrator: LLMClient, judge: LLMClient) -> AsyncIterator[dict]:
    """Elaborate on one thing, then save what was said so it stays consistent."""
    try:
        try:
            thing = actions.examine(world, cid, target)
        except actions.NotHere:
            found = await find(world, cid, target, judge)
            if found is None:
                raise
            thing = actions.examine(world, cid, found)
    except actions.ActionError as e:
        yield {"notice": str(e)}
        return
    known = [thing.description, *world.state.details.get(thing.id, [])[-KEEP_DETAILS:]]
    prompt = (f"PLAYER IS AT: {actions.observe(world, cid).place}\nTHING: {thing.name}\nKNOWN:\n" + "\n".join(f"- {k}" for k in known)
              + f"\n\nPLAYER ASKED: {asked or 'look closely at ' + thing.name}")
    said = ""
    try:
        async for chunk in narrator.stream([{"role": "user", "content": prompt}],
                                           system=CLOSEUP, max_tokens=350):
            said += chunk
            yield {"t": chunk}
    except Exception as e:
        yield {"notice": f"Narrator unavailable ({type(e).__name__})."}
        said = ""  # never save a half-finished detail
    else:
        if said.strip():
            actions.add_detail(world, cid, thing.id, said)
    if not said:
        yield {"t": thing.description}
