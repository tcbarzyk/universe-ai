"""One player turn: free text -> interpreter -> validated actions -> narrator.

The interpreter only *chooses* actions; `rpg.actions` decides whether they happen.
The narrator only receives the facts and the Scene, never private module data.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, agency, check, deeds as wrongs, needs, npc, resolver, sway, writer, craft, fire
from .grounding import Checked
from .resolve import _detailed, _names, find
from .save import World
from .world import CARRIED
from .verbs import perform, roll_line

MAX_STEPS = 4
SCENE_TURNS = 2  # how often the player can speak or act before a scene moves on anyway
KEEP_DETAILS = 8  # most recent close-up details per thing fed back to the model

CLOSEUP = """You describe one thing up close in a text adventure, second person, present tense, 3 to 5 sentences.
Answer what the player actually asked. Add plain sensory detail about THIS thing only: material, shape, weight, \
ordinary wear, smell. {look}
Never add a mark, stain, symbol, writing, damage, trace or sign that someone has used it, unless it is in KNOWN: the \
player would take it for a clue. Do not say what it might mean.
Rules: stay consistent with KNOWN details and do not repeat them back. Do not describe the rest of the scene. \
Do not introduce any new person, creature or object that could be picked up or talked to. Nobody speaks. \
Never say where the thing is, what it rests on or what holds it: things get moved. \
The player has not moved or touched anything: describe only what can be perceived from where they stand (no touching, entering or wading). \
Nothing happens or changes. Never suggest that something might be hidden, inside or underneath, or that looking or \
reaching another way would show more: if they ask for what is not in KNOWN, say plainly that they find nothing more."""

VERBS = ["move", "take", "drop", "examine", "look", "wait", "talk", "attempt", "treat", "search", "trade", "sell", "change", "give", "break", "hit", "use", "yield", "plead", "flee", "follow", "other"]

SCHEMA = {
    "type": "object",
    "properties": {"actions": {"type": "array", "items": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": VERBS},
                       "target": {"type": "string"}, "minutes": {"type": "integer"}, "until": {"type": "string"}, "to": {"type": "string"},
                       "uses": {"type": "string"}, "thrown": {"type": "boolean"}, "how": {"type": "string"},
                       "ability": {"type": "string"}, "skill": {"type": "string"}, "difficulty": {"type": "string"},
                       "danger": {"type": "string", "enum": ["none", "low", "high"]}},
        "required": ["action", "target"]}}},
    "required": ["actions"],
}

INTERPRET = """You translate a player's words in a text adventure into engine actions. Reply as JSON only.

Actions:
- move: go somewhere (target = the place the player named). Climbing up or down, crossing or heading into one of the \
listed ways on is a move, never an attempt.
- take / drop: pick up, grab, collect or put down (and nothing more: throwing or putting a thing into, at or onto \
something is other) ANY thing, listed or not, including something small lying loose (target = just the thing). Cutting, picking or prying something loose in order to keep it is take
- examine: look closely at, or ask about, one person, thing or feature (target = it)
- look: look around in general (target = "")
- wait: let time pass (target = "", minutes = how long). If the player names a time to wait for, do NOT work out \
minutes: put it in until, as 24-hour "HH:MM", the word they used (noon, dusk, midnight), a named occasion in their own \
words, or a number of days ("3 days"). To wait until a person is free or awake ("I'll wait \
until you're done"), target = that person's name. ASKING someone whether or when you can talk later ("can I see you \
after?") is talk, not wait: they must be able to answer.
- Anything the player says TO someone is talk (or plead), whatever it tells them to do: it never makes the player do it
- talk: say or ask something to a person (target = who). Quoted speech and questions put to a person are talk. \
If the player speaks without naming anyone, target the person they are talking with.
The People listed here are not the only ones about: there may be unnamed others. If the player asks for one of those, \
or for "another" or "other" someone, the target is the player's own words ("another one of the guards"), never a \
listed person.
- attempt: try something risky or uncertain that could fail or hurt, such as climbing, forcing, sneaking, lifting, \
persuading under pressure (target = short summary; ability = one of: {abilities}; skill = one of: {skills}, or ""; \
difficulty = one of: {difficulties}; danger = what a failure could cost you physically: none, low (bruises, \
scrapes), high (a fall, a blade, fire, drowning)). Things that cannot fail are not attempts.
- search: look carefully for hidden or overlooked things in the place you are standing in ("search this room", "look for anything hidden"); not a move (skill = one of: {skills}, or "")
- sell: sell something carried for money (target = the thing; to = who, if named)
- trade: ONLY when the player clearly accepts or asks to buy a listed Offer here ("I accept", "deal", "I'll do it", \
"I'll buy that"); target = the thing offered. Asking about an offer or whether something is possible is talk, \
not a trade.
- change: do one of the listed Deeds, in any words that mean the same (target = the deed, exactly as listed). Choose this \
over attempt or talk whenever what they say or do carries out a listed deed, even if they address one person while \
doing it. Only asking about it is talk.
- give: hand something carried to a person (target = the thing; to = who)
- break: smash, kick over, cut or damage a thing on purpose (setting it alight is other, never break), including hitting a thing (target = the thing; uses = \
what it is done with, if anything)
- hit: strike, punch, kick, stab or attack a person, or throw something at them (target = who; uses = the weapon or \
thing thrown, if any; thrown = true if it leaves their hand). "Him", "them" or "again" means the one being talked with
- yield: give yourself up, surrender, ask to be arrested or agree to go quietly
- plead: apologise, explain, beg or argue so that someone will not act against you (target = who). A bare greeting or \
a question is talk, not this
- flee: run from someone who has come for you, or break out of where you are shut in (target = where to, or "")
- follow: go after a person who has left or is leaving (target = who)
- treat: tend your own wounds (bandage, clean, set a limb)
- other: anything else (target = short summary of the attempt)
For attempt and other, if it is done with an object (thrown, shown, poured, swung), name that object in uses. Parts of \
the body are not objects.

Use several actions only if the player clearly asked for several, in order. Do not add actions they did not ask for.
If the player names a place that is not listed, keep their word as the target.

Ways on: {exits}
People here: {people}
Unnamed others about: {crowd}
Things here: {items}
Carried: {carried}
Offers here: {offers}
Deeds possible here: {deeds}
Currently talking with: {partner}
Demanding that the player come with them: {demand}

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
- Do not decide that an attempt succeeded or had consequences unless FACTS say so. When FACTS give a result, \
the outcome you describe must match it exactly.
- No purple prose, no questions to the player, no list of options."""


async def interpret(client: LLMClient, scene: actions.Scene, text: str, partner: str = "nobody",
                    rules=None, deeds: list[str] = [], demand: str = "nobody", extra: str = "") -> list[dict]:
    prompt = INTERPRET.format(abilities=", ".join(rules.abilities) if rules else "", skills=", ".join(rules.skills) if rules else "",
                              difficulties=", ".join(rules.difficulties) if rules else "", exits=", ".join(e.name + (f" (also called: {', '.join(e.aliases)})" if e.aliases else "")
                                              for e in scene.exits), people=_names(scene.people), crowd=scene.crowd or "none",
                              items=_names(scene.items), carried=_names(scene.carried), offers="; ".join(f"{o['person']} will give {o['item']} for {o['price']}" for o in scene.offers) or "none",
                              partner=partner, text=text, deeds="; ".join(deeds) or "none", demand=demand)
    resp = await client.complete(prompt + extra, schema=SCHEMA, max_tokens=300)
    found = resp.parsed.get("actions", []) if isinstance(resp.parsed, dict) else []
    return [a for a in found if isinstance(a, dict) and a.get("action") in VERBS][:MAX_STEPS]


BLOW = re.compile(r"(?i)\b(hit|punch|kick|stab|strike|attack|slash|swing|throw|hurl|shoot|slap|shove|push|beat|smash|"
                  r"kill|cut|headbutt|bash|club|tackle|choke|trip|break|fight|lunge|charge|whack|clobber)\w*|"
                  r"\bknock\w* (him|her|them|\w+) (out|down|over)\b|\bthrew\b|\bstruck\b")
THREAT = re.compile(r"(?i)\b(or (i'll|i will)|or else)\b.*")


def _only_blows_that_were_typed(steps: list[dict], text: str) -> list[dict]:
    """"Knock harder" and "move, or I'll move you" are not attacks, whatever they were read as."""
    if len(text.split()) < 3 or BLOW.search(THREAT.sub("", text)):
        return steps
    instead = "talk" if THREAT.search(text) else "attempt"
    return [{**s, "action": instead} if s.get("action") == "hit" else s for s in steps]


ANNOUNCED = re.compile(r"(?i)\bI(?:'m| am)\s+(?:now\s+|just\s+)?\w+ing\b")


def _addressed(world: World, cid: str, text: str) -> str:
    """The name of someone here whom the words open by calling on ("Name, ..." or "say to Name: ...")."""
    opening = re.match(r"(?i)\s*(?:say to |tell )?([\w' ]{2,30}?)\s*[,:]", text)
    if not opening:
        return ""
    people = actions.observe(world, cid).people
    try:
        return actions.match(opening[1], people, "person").name
    except actions.ActionError:
        return ""


def _absent(world: World, cid: str, text: str) -> str:
    """The name of someone the words call on who is not here, so that nobody else answers for them."""
    opening = re.match(r"(?i)\s*(?:say to |tell |ask )?([\w' ]{2,30}?)\s*[,:]", text)
    if not opening or _addressed(world, cid, text):
        return ""
    known = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items() if e.kind == "person"]
    try:
        return actions.match(opening[1], known, "person").name
    except actions.ActionError:
        return ""


BUY = re.compile(r"(?i)^\s*(?:i(?:'ll| will| want to)? )?(?:buy|purchase)\b")
PAY = re.compile(r"(?i)^\s*(?:i(?:'ll| will| want to)? )?(?:pay\b|(?:give|hand)\b.*\b(?:coins?|money|penn(?:y|ies))\b)")


def _trade_or_pay(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Buy the oil" must never turn out to be helping yourself to it, and a debt can be paid off."""
    scene = actions.observe(world, cid)
    words = set(actions.norm(text).split())
    if BUY.search(text):
        for offer in scene.offers:
            if words & set(actions.norm(offer["item"]).split()):
                return [{"action": "trade", "target": offer["item"]}]
    if PAY.search(text):
        owed = [p.id for p in scene.people if actions.debts(world, cid, p.id)]
        if owed and "rent" not in words:
            return [{"action": "pay", "target": owed[0]}]
    return steps


PUT = re.compile(r"(?i)^\s*(?:i )?(?:put|give|hand|return)\b")


def _meant_for(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Put the hat on the pony": a thing somebody needs, used on what they need it for, is given to them."""
    if not PUT.search(text):
        return steps
    scene = actions.observe(world, cid)
    parts = re.split(r"(?i)\b(?:on|onto|to)\b", text, maxsplit=1)
    what, onto = set(actions.norm(parts[0]).split()), set(actions.norm(parts[-1]).split())
    here = {p.id: p.name for p in scene.people}
    for _, need in needs.open_needs(world):
        others = {w for pid, name in here.items() if pid != need.who for w in actions.norm(name).split()}
        if need.who not in here or not need.gift or onto & others:  # handed to somebody else by name
            continue
        for item in scene.carried:
            thing = actions.norm(item.name).split()
            mine = {thing[-1]} if len(parts) > 1 else set(thing)  # "give bishop the hat": bishop is what it is for
            purpose = set(actions.norm(need.title).split()) - mine - {"the", "a", "his", "her", "their", "of", "want"}
            if world.state.parts.get(item.id, item.id) == need.gift and what & set(thing) and onto & purpose:
                return [{"action": "give", "target": item.name, "to": here[need.who]}]
    return steps


PRICE = re.compile(r"(?i)\b(how much|price|cost|worth)\b")


def _prices(world: World, cid: str, text: str) -> list[str]:
    """People never name a sum, so someone who asks is told by the game."""
    if not PRICE.search(text) or not (offers := actions.observe(world, cid).offers):
        return []
    return ["For sale: " + "; ".join(f"{o['item']}, {o['price']}" for o in offers) + "."]


THROUGH = re.compile(r"(?i)^\s*(?:i )?(?:(?:try|want) to )?(?:squeeze|crawl|climb|slip|wriggle|duck|go|get|head|walk|step)\b")


def _by_way_of(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Squeeze through the gap": naming the way itself takes it, rather than looking for a thing called that."""
    if not THROUGH.search(text):
        return steps
    here, said = world.state.characters[cid].place, f" {actions.norm(text)} "
    exits = {e.id: e.name for e in actions.observe(world, cid).exits}
    for path in world.module.paths:
        if here in path.between and any(f" {actions.norm(a)} " in said for a in path.aliases):
            there = path.between[1] if path.between[0] == here else path.between[0]
            if there in exits:
                return [{"action": "move", "target": exits[there]}]
    return steps


HANDING = re.compile(r"(?i)(?:^|[,:]\s*)(?:and |now |so )?(?:(?:here(?:'s| is| are))|take|have|i(?:'ll| will)? give you)\b")
UNLESS = re.compile(r"(?i)\b(?:if|when|once|until|unless|before|after|won't|not)\b")


def _held_out(text: str, item: str) -> bool:
    """"Here is your cider", "take the jug": handing it over there and then, with no condition on it."""
    return any(HANDING.search(s) and not UNLESS.search(s) and set(actions.norm(s).split()) & set(actions.norm(item).split()) - {"of"}
               for s in re.split(r"(?<=[.!?])\s+", text))


def _swap(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Handing somebody the very thing they will trade for is making the trade."""
    asked = any(s["action"] in ("give", "trade") for s in steps)
    scene = actions.observe(world, cid)
    words = set(actions.norm(f"{text} " + " ".join(str(s.get("target") or "") for s in steps)).split())
    for person in scene.people:
        for offer in actions.open_offers(world, person.id):
            held = next((t for t in scene.carried if t.id == offer.wants), None)
            if not held:
                continue
            handed = _held_out(text, held.name)
            if handed or asked and words & set(actions.norm(held.name).split()) - {"of"}:
                return [{"action": "trade", "target": world.state.things[offer.item].name, "handed": handed}]
    return steps


PICK_UP = re.compile(r"(?i)^\s*(?:i )?(?:take|grab|pick up|get)\b(?!.*\b(?:with|using|off|apart|down)\b)")


def _just_taking(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Take the hook" is picking it up, not doing something to it."""
    if not PICK_UP.search(text) or len(steps) != 1 or steps[0]["action"] not in ("use", "break"):
        return steps
    scene = actions.observe(world, cid)
    try:
        thing = actions.match(str(steps[0].get("target") or ""), scene.items, "thing")
    except actions.ActionError:
        return steps
    if actions.portable(world, thing.id) and not craft.out_of_reach(world, thing.id):
        return [{"action": "take", "target": thing.name}]
    return steps


YES = re.compile(r"(?i)^\s*(?:yes|yeah|yep|do it|i mean it|go on|go ahead|burn it|break it|do it anyway)\b")


# wanting more than the printed line: a question, or a look that is meant to be a good one
MORE = re.compile(r"(?i)\?|^\s*(?:what|how|is|are|does|do|can)\b|\b(closely|carefully|inside|smell|sniff|feel|listen)\b")


def _at_the_fire(world: World, cid: str, text: str, target: str) -> str:
    """"Watch the fire" means the one that is burning, not the cold hearth that sounds like it."""
    scene = actions.observe(world, cid)
    burning = [t for t in scene.items + scene.carried if t.id in world.state.fires]
    said = f" {actions.norm(text)} "
    if not burning or not re.search(r"\b(fire|flames?|blaze|burn\w*)\b", said):
        return target
    named = [t for t in burning if f" {actions.norm(t.name)} " in said]
    return (named or burning)[0].name


def _demander(world: World, cid: str) -> str:
    demand = dict(world.state.demands.get(cid) or {})
    return world.state.things[demand["by"]].name if demand else "nobody"


async def _play_turn(world: World, cid: str, *, interpreter: LLMClient, narrator: LLMClient,
                    speaker: LLMClient, text: str = "", direct: dict | None = None,
                    teller: LLMClient | None = None, checker: LLMClient | None = None) -> AsyncIterator[dict]:
    """Yields {"notice"}, {"t"} narration chunks, and {"speaker"} followed by {"say"} chunks.

    `direct` (a panel click) skips the interpreter."""
    if checker is not None:  # every spoken line is checked against what the speaker knows
        speaker = Checked(speaker, checker)
        teller = Checked(teller, checker) if teller else None
    if world.state.characters[cid].dead:
        yield {"notice": f"{world.state.characters[cid].name} is dead. Begin again with a new character."}
        return
    heard_before = {c.id for c in world.state.held(cid, "claim")}
    if direct is None and YES.match(text):
        direct = world.state.confirm.get(cid)  # "yes, burn it": the thing they were just warned about
        if direct:  # "do it" tells a writer nothing: say what is being done
            verb = {"flame": "set light to", "strikes": "hit", "pries": "lever at", "opens": "open"}.get(direct["how"], "use")
            text = f"{verb} the {direct['target']}" + (f" with the {direct['uses']}" if direct.get("uses") else "")
    if direct is None and world.module.rules.resolver and re.match(r"(?i)\s*do it(?: anyway)?\W*$", text):
        yield {"notice": "Do what? Say it again."}
        return
    if direct is None and (gone := _absent(world, cid, text)):
        yield {"notice": f"{gone} isn't here."}
        return
    skill = (direct or {}).get("target") if (direct or {}).get("action") == "improve" else None
    if direct is None and world.module.rules.advances:
        if found := re.match(r"(?i)\s*(?:improve|raise|train)\s+(?:my\s+)?(\w+)\s*$", text):
            skill = found[1]
    if skill is not None:
        try:
            yield {"notice": actions.improve(world, cid, str(skill))}
        except actions.ActionError as e:
            yield {"notice": str(e)}
        return
    if direct is None and (seen := craft.view(world, cid, text)):
        yield {"t": seen}
        return
    got = None
    if (direct is None and world.module.rules.resolver and not world.state.running
            and not (YES.match(text) and len(text.split()) <= 3)  # "do it", with nothing waiting to be confirmed
            and not _addressed(world, cid, text)):
        got = await resolver.read(world, cid, text, interpreter)
    if got and not got["changes"]:  # its reason is for the writer to put in the game's own words, not to be printed
        facts = ["Nothing comes of it."]
        if actions.observe(world, cid).people:
            facts = ["Nothing is altered by it.", got["why"]]
        async for event in writer.scene(world, cid, text, [f for f in facts if f], [], None, speaker, interpreter, teller):
            yield event
        return
    if got:
        async for event in _acted(world, cid, text, got, interpreter, narrator, speaker, teller):
            yield event
        return
    if direct is not None:
        steps = [direct] if direct.get("action") in VERBS else []
    else:
        try:
            scene = actions.observe(world, cid)
            partner = world.state.characters[cid].talking_to or world.state.aimed.get(cid)
            steps = await interpret(interpreter, scene, text,
                                    next((p.name for p in scene.people if p.id == partner), "nobody"),
                                    world.module.rules, actions.deeds_here(world, cid),
                                    _demander(world, cid), craft.PROMPT if craft.active(world.module) else "")
        except Exception as e:  # model down or bad output: say so, change nothing
            yield {"notice": f"Couldn't interpret that ({type(e).__name__}: {e})"}
            return
    steps = _just_taking(world, cid, text, _swap(world, cid, text, _by_way_of(world, cid, text, _meant_for(world, cid, text, _trade_or_pay(world, cid, text, _only_blows_that_were_typed(steps, text)))))) if direct is None else steps
    if got is False and steps and all(s.get("action") in ("use", "break") for s in steps):
        # the whole scene was read and nothing in it changes: a narrower reading may not decide otherwise
        async for ev in writer.scene(world, cid, text, ["Nothing is altered by it."], [], None, speaker, interpreter, teller):
            yield ev
        return
    if said_to := _addressed(world, cid, text):
        words = [s for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
            {"action": "talk", "target": said_to}]
        # calling a name and then saying what you are doing is both: do it, then say it
        acting = [s for s in steps if s not in words and (ANNOUNCED.search(text) or s.get("handed"))]
        steps = acting + words
    if not steps:
        yield {"notice": "I couldn't tell what you meant to do."}
        return

    if len(steps) == 1:
        step = steps[0]
        if step["action"] == "look" and str(step.get("target") or "").strip():
            step = {**step, "action": "examine"}
        if step["action"] == "examine":
            said = ""
            step = {**step, "target": _at_the_fire(world, cid, text, str(step.get("target") or ""))}
            async for ev in close_up(world, cid, str(step.get("target") or ""), text, narrator, interpreter):
                said += ev.get("t", "")
                yield ev
            if said:
                for note in await check.check_claims(world, cid, f"looked closely at {step.get('target')}: {said}", interpreter, heard_before):
                    yield {"notice": note}
            return

    run = world.state.running
    if run and text and any(step["action"] in ("talk", "other", "change", "attempt") for step in steps):
        async for event in in_public(world, cid, steps, text, interpreter, speaker, teller):
            yield event
        return
    if run and all(step["action"] in ("look", "wait") for step in steps):
        if any(step["action"] == "look" for step in steps):  # the everyday description of the place would be wrong now
            yield {"t": world.module.happenings[run["id"]].stages[run["stage"]].text}
            return
        actions.wait(world, cid, 5)  # waiting mid-scene just lets it go on
        return
    done = await perform(world, cid, steps, interpreter, text if len(steps) == 1 else "")
    facts, notices, deeds, talk_to, arrivals, authored, wronged = (
        done.facts, done.notices, done.deeds, done.talk_to, done.arrivals, done.authored, done.wronged)
    for n in notices:
        yield {"notice": n}
    for line in authored:
        yield {"t": line}
    if not facts and not notices and not talk_to and not authored:
        yield {"notice": "You are already here."}
        return
    happened = (f"said: \"{text}\". " if text else "") + " ".join(facts)
    full = any(step["action"] == "look" for step in steps) or any(a.first_visit for a in arrivals)
    moving = bool(steps) and all(step["action"] == "move" for step in steps)
    if world.module.rules.scene_writer and (talk_to or facts) and not full and not moving:
        touched = [(pid, act) for pid, act in wronged[:3]
                   if not any(x["who"] == pid and x["do"] == "arrest" and x["due"] <= world.state.minute
                              for x in world.state.plans)]
        async for ev in writer.scene(world, cid, text, facts, touched, talk_to, speaker, interpreter, teller):
            yield ev
        for note in await check.check_claims(world, cid, happened, interpreter, heard_before,
                                             {talk_to} if talk_to else frozenset()):
            yield {"notice": note}
        return
    if facts and arrivals and not full and all(step["action"] == "move" for step in steps):
        yield {"t": back_again(world, cid, arrivals)}  # been here before: a short line, no model call
    elif facts:
        async for ev in narrate(world, cid, facts, narrator, full):
            yield ev
    for pid, act in wronged[:3]:  # those it touches speak up
        if act == "ignore" or any(x["who"] == pid and x["do"] == "arrest" and x["due"] <= world.state.minute
                                  for x in world.state.plans):  # they are about to speak as they come for you
            continue
        woke = "You were asleep and this has woken you. " if wrongs.asleep(world, pid) else ""
        said_back = {"relent": "You have been talked round and will let it go. Say so, grudging or not.",
                     "refuse": "You are not talked round. Say so."}
        cue = woke + said_back.get(act, "") if act in said_back else woke + (f"{world.state.characters[cid].name} has just handed you something. {act[6:]}" if act.startswith("given:")
               else wrongs.REACTION.get(act, "You saw what they just did. Say what you make of it."))
        voice = teller if teller and npc.has_account(world, pid) else speaker
        yield {"speaker": world.state.things[pid].name}
        said = ""
        try:
            async for chunk in npc.line(world, cid, pid, " ".join(facts), cue, voice):
                said += chunk
                yield {"say": chunk}
        except Exception as e:
            yield {"notice": f"({type(e).__name__})"}
        if said.strip():
            actions.remember(world, cid, pid, f"You said to them: {said.strip()}")
    if talk_to:
        voice = teller if teller and npc.has_account(world, talk_to) else speaker
        async for ev in npc.converse(world, cid, talk_to, text, voice, interpreter):
            happened += " " + ev.get("say", "")
            yield ev
        happened = f"spoke with {world.state.things[talk_to].name}. {happened}"
    elif deeds and not world.state.running:  # in a scene, the scene gives people their lines
        watchers = actions.observe(world, cid).people
        if watchers:  # one of those present may speak up
            async for ev in npc.react(world, cid, watchers[0].id, " ".join(deeds), speaker):
                yield ev
    if happened.strip():
        for note in await check.check_claims(world, cid, happened, interpreter, heard_before,
                                             {talk_to} if talk_to else frozenset()):
            yield {"notice": note}


async def _acted(world: World, cid: str, text: str, got: dict, judge: LLMClient, narrator: LLMClient,
                 speaker: LLMClient, teller: LLMClient | None) -> AsyncIterator[dict]:
    """Make the changes the line asked for, as far as they can be made, and tell only those."""
    done = await resolver.carry_out(world, cid, got, judge)
    for note in [*map(roll_line, done.rolls), *done.notices]:
        yield {"notice": note}
    if not done.facts:
        return
    if world.module.rules.scene_writer:
        async for event in writer.scene(world, cid, text, done.facts, done.reactions[:3], None, speaker, judge, teller):
            yield event
    else:
        async for event in narrate(world, cid, done.facts, narrator, False):
            yield event


async def scene_turn(world: World, cid: str, speaker: LLMClient,
                     teller: LLMClient | None) -> AsyncIterator[dict]:
    """Play the next stage of whatever is going on where the player stands."""
    notices, stage, hid = actions.unfold(world, cid)
    for note in notices:
        if not note.startswith("Clue:"):
            yield {"notice": note}
    if stage is None:
        return
    now = world.module.happenings[hid].stages[stage]
    yield {"t": "\n\n" + now.text}
    actions.record(world, now.text)
    for note in notices:
        if note.startswith("Clue:"):
            yield {"notice": note}
    for said in now.lines:
        async for event in aloud(world, cid, said.who, said.cue, speaker, teller):
            yield event
    if stage == 0:
        yield {"notice": "Speak or act now; things will not wait long. You can also just wait."}


async def aloud(world: World, cid: str, pid: str, cue: str, speaker: LLMClient,
                teller: LLMClient | None) -> AsyncIterator[dict]:
    """One person speaks up in a scene, and everyone present has heard it."""
    run, name = world.state.running, world.state.things[pid].name
    happening = world.module.happenings[run["id"]]
    voice = teller if teller and npc.has_account(world, pid) else speaker
    yield {"speaker": name}
    reply = ""
    try:
        async for chunk in npc.line(world, cid, pid, happening.stages[run["stage"]].text, cue, voice):
            reply += chunk
            yield {"say": chunk}
    except Exception as e:  # the scene goes on without them
        yield {"notice": f"({type(e).__name__})"}
    if reply.strip():
        actions.record(world, f'{name} said: "{reply.strip()}"')
        actions.remember(world, cid, pid, f"During {happening.title}, you said: {reply.strip()}")


async def in_public(world: World, cid: str, steps: list[dict], text: str, judge: LLMClient,
                    speaker: LLMClient, teller: LLMClient | None) -> AsyncIterator[dict]:
    """Speaking or acting at a scene: everyone hears it, those it concerns answer, and the scene waits."""
    name = world.state.characters[cid].name
    actions.record(world, f'{name} said or did, for all to see: "{text}"', turn=True)
    done = [s for s in steps if s["action"] == "change"]
    if done:
        try:
            _, notices, _, _, _, authored = await perform(world, cid, done, judge)
        except actions.ActionError as e:
            notices, authored = [str(e)], []
        for note in notices:
            yield {"notice": note}
        for told in authored:
            yield {"t": told}
            actions.record(world, f"What came of it, as {name} sees it: {told}")
    answering = await npc.who_answers(world, cid, f'"{text}"', judge)
    if world.module.rules.scene_writer and answering:
        run = world.state.running
        stage = world.module.happenings[run["id"]].stages[run["stage"]].text
        async for event in writer.scene(world, cid, text, [f"Meanwhile: {stage}"], [], answering[0], speaker, judge,
                                        teller, in_scene=True):
            yield event
        return
    for pid in answering:
        offered = actions.clues_on_offer(world, cid, pid) if npc.has_account(world, pid) else []
        before, show = len(world.state.scene_log), ""
        if tried := await sway.read(world, cid, pid, text, judge):
            notices, show = sway.sway(world, cid, pid, tried)
            for note in notices:
                yield {"notice": note}
            before = len(world.state.scene_log)
        cue = f"Answer {name}." + (f" This is settled, so show it: {show}" if show else "")
        async for event in aloud(world, cid, pid, cue, speaker, teller):
            yield event
        if len(world.state.scene_log) > before:
            for k in await npc.conveyed(world, offered, world.state.scene_log[-1], judge):
                yield {"notice": actions.learn(world, cid, k)}


async def deeds_of_others(world: World, cid: str, speaker: LLMClient,
                          teller: LLMClient | None) -> AsyncIterator[dict]:
    """People carry out what they decided on. Seen and heard only by someone who is there."""
    here = world.state.characters[cid].place
    wrongs.lost_things(world)
    for line in needs.expose(world, cid):
        yield {"notice": line}
    if agency.release(world, cid):
        yield {"notice": "Morning comes. You are let out."}
    for done in agency.run_against_you(world):
        if not done["seen"]:
            continue
        actor = world.state.things[done["who"]].name
        if done["do"] != "arrest":
            yield {"t": f"\n\n{actor} finds {world.state.things[done['to']].name} and speaks low and fast, "
                        "pointing your way."}
            continue
        yield {"t": f"\n\n{actor} comes for you."}
        voice = teller if teller and npc.has_account(world, done["who"]) else speaker
        yield {"speaker": actor}
        player = world.state.characters[cid].name
        cue = (f"You have come to take {player} in hand because they {done['text']}. Tell them so, and that they "
               "come quietly, explain themselves, or make it worth your while.")
        try:
            async for chunk in npc.line(world, cid, done["who"], f"{actor} has come for {player}.", cue, voice):
                yield {"say": chunk}
        except Exception as e:
            yield {"notice": f"({type(e).__name__})"}
        yield {"notice": f"{actor} is waiting for your answer. You can go quietly, talk your way out, offer "
                         "something, run, or fight."}
    for key, happened in sway.moves_due(world):
        if happened:
            move = world.module.moves[key]
            if move.at == here:
                yield {"t": "\n\n" + move.seen}
            elif move.news:  # some things are done quietly
                yield {"notice": f"Word reaches you: {move.news}"}
    for done in sway.act_due(world):
        if done["at"] != here or done["act"] == "shun":
            continue
        actor, other = (world.state.things[done[k]].name for k in ("person", "target"))
        yield {"t": f"\n\n{actor} comes looking for {other}."}
        about = done["text"] or "what has been on your mind"
        for pid, cue in ((done["person"], f"You have come to {other} about this: {about} Say it to their face."),
                         (done["target"], f"{actor} has just come to you about this: {about} Answer them.")):
            voice = teller if teller and npc.has_account(world, pid) else speaker
            yield {"speaker": world.state.things[pid].name}
            said = ""
            try:
                async for chunk in npc.line(world, cid, pid, f"{actor} has come to {other}.", cue, voice):
                    said += chunk
                    yield {"say": chunk}
            except Exception as e:
                yield {"notice": f"({type(e).__name__})"}
            if said.strip():
                actions.record(world, f'{world.state.things[pid].name} said: "{said.strip()}"')


def _departures(world: World, cid: str) -> list[dict]:
    return [{"notice": f"{world.state.things[p['who']].name} hurries away, meaning to {agency.intention(world, p)}."}
            for p in agency.depart(world, cid)]


LOW = 30  # minutes of lamp left at which the player is warned


def _lamp(world: World, cid: str, before: int) -> list[str]:
    """Fill the lamp from anything just come by, and warn as it runs down."""
    if not world.module.rules.light:
        return []
    notes = [n for t in actions.observe(world, cid).carried if (n := actions.fuel(world, cid, t.id))]
    now = world.state.characters[cid].light
    if before > 0 and not now:
        notes.append("WARNING: your lamp has gone out. In the dark every roll is at -3, and moving about is dangerous.")
    elif before > LOW >= now:
        notes.append(f"WARNING: your lamp is burning low. About {now} minutes of light are left.")
    return notes


async def play_turn(world: World, cid: str, **kwargs) -> AsyncIterator[dict]:
    """One turn, followed by a line for anyone who came or went while you stayed where you were."""
    place = world.state.characters[cid].place
    before = set(world.state.people_at(place))
    happened, minute, running = len(world.history()), world.state.minute, world.state.running
    demand = world.state.demands.get(cid)
    answered = False  # a turn that did anything at all, not one that was only refused
    heard, light = [], world.state.characters[cid].light
    said, said_or_tried = "", False
    warned = world.state.confirm.get(cid)
    burning = list(world.state.fires)  # what was alight before this turn gets on with burning after it
    async for event in _play_turn(world, cid, **kwargs):
        said += event.get("t") or event.get("say") or ""
        answered = answered or "t" in event or "say" in event
        said_or_tried = True
        heard.append(event.get("say", ""))
        yield event
    if burning and said_or_tried:
        turns = max(1, min((world.state.minute - minute) // 5, fire.OUT))
        seen = (world.state.characters[cid].place, CARRIED + cid)  # burning here, or in your own hands
        here = [i for i in burning if world.state.things[i].at in seen]
        for line in craft.burn_on(world, cid, burning, turns):
            if here:
                said += "\n\n" + line
                yield {"t": "\n\n" + line}
    if warned and world.state.confirm.get(cid) is warned:  # "do it" answers the last thing said, not an old warning
        world.commit(actions.Event(type="lapsed", character=cid, data={}))
    actions.hear_of_places(world, cid, "".join(heard))
    asked = _prices(world, cid, kwargs.get("text") or "") if answered else []
    for note in [*asked, *_lamp(world, cid, light), *actions.growth(world, cid)]:
        yield {"notice": note}
    if demand and world.state.demands.get(cid) == demand and answered:
        if demand.get("warned"):  # no answer that served, twice over: they take you
            yield {"notice": agency.detain(world, cid, demand["by"])}
        else:
            world.commit(actions.Event(type="warned", character=cid, data={}))
            yield {"notice": f"{world.state.things[demand['by']].name} will not ask again."}
    if line := await agency.disarm(world, cid, kwargs["interpreter"]):
        yield {"notice": line}
    lingering = []  # set when a turn was spent on the scene itself
    if running and world.state.characters[cid].place == place:
        lingering = [e for e in world.history()[happened:] if e.type != "waited"]
        lingering = lingering or ([True] if world.state.minute == minute else [])
    if world.state.characters[cid].place == place:
        after = set(world.state.people_at(place))
        for gone in sorted(before - after):
            yield {"notice": f"{world.state.things[gone].name} has left."}
        for came in sorted(after - before):
            if world.state.things[came].origin == "authored":  # newcomers you called out of the crowd are not arrivals
                yield {"notice": f"{world.state.things[came].name} arrives."}
    if answered and agency.under_way(world) and (short := minute + agency.BEAT - world.state.minute) > 0:
        world.commit(actions.Event(type="waited", character=cid, data={"minutes": short}))
    for line in _departures(world, cid):
        yield line
    spent = (world.state.running or {}).get("turns", 0) >= SCENE_TURNS  # events do not wait for ever
    if len(world.history()) > happened and (not lingering or spent):  # otherwise waiting or leaving moves a scene on
        async for event in scene_turn(world, cid, kwargs["speaker"], kwargs.get("teller")):
            yield event
    async for event in deeds_of_others(world, cid, kwargs["speaker"], kwargs.get("teller")):
        yield event
    for line in needs.come_about(world, cid):
        yield {"notice": line}
    for line in needs.notice(world, cid):
        yield {"notice": line}
    for line in _departures(world, cid):  # anyone who has just arrived and been sent on again
        yield line
    if said:  # kept, so that what was spoken of can be acted on
        place = world.state.characters[cid].place
        world.commit(actions.Event(type="told", character=cid, data={"place": place, "text": said[:1500]}))
    if ending := actions.end_due(world):
        yield {"t": "\n\n" + ending}


def back_again(world: World, cid: str, arrivals: list[actions.Exit]) -> str:
    """The short line for returning somewhere familiar. The side panel still lists everything."""
    s = actions.observe(world, cid)
    via = [v for a in arrivals for v in a.via]
    text = f"You head back to {s.place}{' via ' + ', '.join(via) if via else ''} ({sum(a.minutes for a in arrivals)} minutes)."
    if s.people:
        names = ", ".join(p.name for p in s.people)
        text += f" {names} {'is' if len(s.people) == 1 else 'are'} here."
    return text


async def narrate(world: World, cid: str, facts: list[str], narrator: LLMClient,
                  arrived: bool) -> AsyncIterator[dict]:
    """`arrived`: describe the whole place (first visit or an explicit look), not just what happened."""
    s = actions.observe(world, cid)
    length = ("two short paragraphs describing the whole place, every person and every thing, and the ways on."
              if arrived else "1 or 2 sentences about only what just happened.")
    prompt = "FACTS:\n" + "\n".join(f"- {f}" for f in facts)
    if arrived:
        prompt += (f"\n\nSCENE:\nPlace: {s.place}. {s.description}\nTime: {s.time}\n"
                   f"People here:{_detailed(s.people)}\nThings here:{_detailed(s.items)}\n"
                   f"Others about (unnamed): {s.crowd or 'no one'}\n"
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
    facts = [c.text for c in world.module.clues.values() if c.source == thing.id]  # a close-up may not contradict these
    spec = world.module.items.get(thing.id) or world.module.places.get(thing.id)
    more = [spec.facts] if spec and spec.facts and thing.id not in world.state.broken else []
    known = list(dict.fromkeys([thing.description, *more, *facts, *world.state.details(thing.id)[-KEEP_DETAILS:]]))
    prompt = (f"PLAYER IS AT: {actions.observe(world, cid).place}\nTHING: {thing.name}\nKNOWN:\n" + "\n".join(f"- {k}" for k in known)
              + f"\n\nPLAYER ASKED: {asked or 'look closely at ' + thing.name}")
    done = actions.exhausted(world, cid, thing.id)
    for note in actions.study(world, cid, thing.id):
        yield {"notice": note}
    if done:
        yield {"notice": done}
    item = world.module.items.get(thing.id)
    changed = any(s.item == thing.id and actions.stake_state(world, k) in s.looks for k, s in world.module.stakes.items())
    if changed or thing.id in [*world.state.broken, *world.state.opened, *world.state.burnt, *world.state.alight] or item and "{days_left}" in item.description:  # it changes by the day: never embroidered or remembered
        yield {"t": thing.description}
        return
    # A first look gets what the author wrote; the narrator only adds to it on later looks, and is told not to repeat it
    known_thing = world.state.things.get(thing.id)  # None for the place itself, described on arrival
    if known_thing and known_thing.origin == "authored" and not world.state.details(thing.id) and not (more and MORE.search(asked)):
        actions.add_detail(world, cid, thing.id, known_thing.description)  # the thing itself, not where it lies
        yield {"t": thing.description}
        return
    said = ""
    try:
        async for chunk in narrator.stream([{"role": "user", "content": prompt}],
                                           system=CLOSEUP.format(look=world.module.setting.look), max_tokens=350):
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
