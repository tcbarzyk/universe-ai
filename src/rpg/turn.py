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

VERBS = ["move", "take", "drop", "examine", "look", "wait", "talk", "attempt", "treat", "search", "trade", "sell", "change", "give", "pay", "break", "hit", "use", "yield", "plead", "flee", "follow", "put", "open", "pry", "light", "burn", "put_out", "knock_down", "join",
         "use_up", "nothing", "other"]

SCHEMA = {
    "type": "object",
    "properties": {"actions": {"type": "array", "items": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": VERBS},
                       "target": {"type": "string"}, "minutes": {"type": "integer"}, "until": {"type": "string"}, "to": {"type": "string"},
                       "uses": {"type": "string"}, "where": {"type": "string"}, "other": {"type": "string"},
                       "why": {"type": "string"}, "thrown": {"type": "boolean"}, "how": {"type": "string"},
                       "ability": {"type": "string"}, "skill": {"type": "string"}, "difficulty": {"type": "string"},
                       "danger": {"type": "string", "enum": ["none", "low", "high"]}},
        "required": ["action", "target"]}}},
    "required": ["actions"],
}

INTERPRET = """You translate a player's words in a text adventure into engine actions. Reply as JSON only.

Actions:
- move: go somewhere (target = the place the player named). Climbing up or down, crossing or heading into one of the \
listed ways on is a move, never an attempt. So is getting through any opening, however they put it: target = \
the place it leads to. This is move even if it is a squeeze or a scramble, not attempt.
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
- attempt: try something risky or uncertain that could fail or hurt, such as scaling a wall, forcing, sneaking, lifting, \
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
- give: hand something carried to a person or animal there and then (target = the thing; to = who): holding it out, \
putting it on them, or saying "here is your X" or "take the X, Name". Saying what they WILL give, or that someone can \
have it if something happens first, hands over nothing: that is talk
- pay: pay someone what the player owes them (target = who). Money is not a thing carried: handing over coins for \
something sold here is trade (target = the thing sold)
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
- nothing: they do something that would change nothing at all, such as shaking, tapping, tossing and catching, \
jumping on the spot or watching (target = what they do it to; why = one short sentence saying what about it decides \
that, inventing nothing). Never pick a drastic action for a harmless line: eating, drinking, breaking, burning and \
putting out happen only if the player asks for them
- other: anything else that might change something (target = short summary of the attempt)
For attempt and other, if it is done with an object (thrown, shown, poured, swung), name that object in uses. Parts of \
the body are not objects.

If they do not say which person or thing ("someone", "a person", "it" with nothing before to show what), leave \
target (or to) empty. Never pick one for them: the game will ask.

Use several actions only if the player clearly asked for several, in order. Do not add actions they did not ask for.
If the player names a place that is not listed, keep their word as the target.

THE SCENE
{scene}
Ways on are also called: {exits}
Unnamed others about: {crowd}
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


async def interpret(client: LLMClient, scene: actions.Scene, text: str, seen: str, partner: str = "nobody",
                    rules=None, deeds: list[str] = [], demand: str = "nobody", extra: str = "") -> list[dict]:
    prompt = INTERPRET.format(abilities=", ".join(rules.abilities) if rules else "", skills=", ".join(rules.skills) if rules else "",
                              difficulties=", ".join(rules.difficulties) if rules else "", scene=seen, exits="; ".join(f"{e.name}: {', '.join(e.aliases)}" for e in scene.exits if e.aliases) or "-",
                              crowd=scene.crowd or "none", offers="; ".join(f"{o['person']} will give {o['item']} for {o['price']}" for o in scene.offers) or "none",
                              partner=partner, text=text, deeds="; ".join(deeds) or "none", demand=demand)
    resp = await client.complete(prompt + extra, schema=SCHEMA, max_tokens=350)
    found = resp.parsed.get("actions", []) if isinstance(resp.parsed, dict) else []
    return [a for a in found if isinstance(a, dict) and a.get("action") in VERBS][:MAX_STEPS]


def _only_blows_that_were_typed(steps: list[dict], text: str, people: list[actions.Thing] = []) -> list[dict]:
    """"Knock harder" and "move, or I'll move you" are not attacks, whatever they were read as. A very short line
    is taken as it was read only when it is aimed at somebody ("him again")."""
    instead = "talk" if wrongs.THREAT.search(text) else "attempt"
    out = []
    for s in steps:
        if s.get("action") == "hit":
            said = set(actions.norm(str(s.get("target") or "")).split())
            at_someone = not said or any(said & set(actions.norm(" ".join((p.name, *p.aliases))).split()) for p in people) \
                or said <= {"him", "her", "them"}
            meant = wrongs.means_harm(text) if at_someone else wrongs.BLOW.search(wrongs.THREAT.sub("", text))
            if not (meant or actions.norm(text) == "again"):
                s = {**s, "action": instead}
        out.append(s)
    return out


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


PRICE = re.compile(r"(?i)\b(how much|price|cost|worth)\b")


def _prices(world: World, cid: str, text: str) -> list[str]:
    """People never name a sum, so someone who asks is told by the game."""
    if not PRICE.search(text) or not (offers := actions.observe(world, cid).offers):
        return []
    return ["For sale: " + "; ".join(f"{o['item']}, {o['price']}" for o in offers) + "."]


# going yourself, as against reaching, throwing or calling through: a line with none of these is left as it was read
GOING = re.compile(r"(?i)\b(climb|squeeze|crawl|slip|wriggle|clamber|scramble|duck|dive|jump|hop|step|walk|go|get|head|"
                   r"sneak|creep|vault|swing|myself|luck)\b")


def _by_way_of(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Getting through a named opening is going where it leads, when the reader took it for a feat."""
    if len(steps) != 1 or steps[0].get("action") not in ("attempt", "other") or steps[0].get("uses") or not GOING.search(text):
        return steps
    exits = {e.id: e.name for e in actions.observe(world, cid).exits}
    for there, names in resolver.openings(world, cid).items():
        called = "|".join(re.escape(actions.norm(n)) for n in names)
        if re.search(rf"\b(through|into)\b(?: \w+){{0,2}}? ({called})\b", actions.norm(text)):
            return [{"action": "move", "target": exits[there]}]
    return steps


HANDING = re.compile(r"(?i)(?:^|[,:]\s*)(?:and |now |so )?(?:(?:here(?:'s| is| are))|take|have|i(?:'ll| will)? give you)\b")
UNLESS = re.compile(r"(?i)\b(?:if|when|once|until|unless|before|after|won't|not)\b")
CONDITION = re.compile(r"(?i)\b(?:if|when|once|until|unless)\b|\?\s*[\"']?\s*$")


def _held_out(text: str, item: str) -> bool:
    """"Here is your cider", "take the jug": handing it over there and then, with no condition on it."""
    return any(HANDING.search(s) and not UNLESS.search(s) and set(actions.norm(s).split()) & set(actions.norm(item).split()) - {"of"}
               for s in re.split(r"(?<=[.!?])\s+", text))


def _swap(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Handing somebody the very thing they will trade for is making the trade. Asking, or offering on a
    condition, hands nothing over."""
    asked = any(s["action"] in ("give", "trade") for s in steps)
    if asked and CONDITION.search(text):
        said_to = _addressed(world, cid, text) or next((str(s.get("to") or "") for s in steps if s.get("to")), "")
        return [{"action": "talk", "target": said_to or next(iter(p.name for p in actions.observe(world, cid).people), "")}]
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


def _to_whom(world: World, cid: str, steps: list[dict]) -> list[dict]:
    """Giving what somebody here wants gives it to them, unless somebody else is named: "to the animal", or to
    nobody, is to whoever wants it for the animal."""
    scene, out = actions.observe(world, cid), []
    for s in steps:
        if s.get("action") == "give":
            what, to = (set(actions.norm(str(s.get(k) or "")).split()) for k in ("target", "to"))
            for _, need in needs.open_needs(world):
                who = next((p for p in scene.people if p.id == need.who), None)
                item = next((t for t in scene.carried if world.state.parts.get(t.id, t.id) == need.gift), None)
                others = {w for p in scene.people if p.id != need.who for w in actions.norm(p.name).split()}
                if who and item and what & set(actions.norm(item.name).split()) and not to & others:
                    s = {**s, "to": who.name}
                    break
        out.append(s)
    return out


def filtered(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """The few readings that code overrules. Each needs test lines it changes and lines it leaves alone."""
    steps = _only_blows_that_were_typed(steps, text, actions.observe(world, cid).people)
    return _swap(world, cid, text, _by_way_of(world, cid, text, _to_whom(world, cid, steps)))


NO = re.compile(r"(?i)^\s*(?:n|no|nope|never ?mind|don't|leave it)\W*$")
YES = re.compile(r"(?i)^\s*(?:y\b|yes|yeah|yep|do it|i mean it|go on|go ahead|burn it|break it|do it anyway)\b")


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


def _answered(world: World, cid: str, text: str) -> tuple[dict, str] | None:
    """The reply to "Who?" or "What?": a name, and nothing much else."""
    asked = world.state.asking.get(cid)
    said = text.strip(" .!?\"'")
    if not asked or len(said.split()) > 4:
        return None
    scene = actions.observe(world, cid)
    person = asked["field"] == "to" or asked["step"]["action"] in ("talk", "hit", "follow", "plead")
    try:
        found = actions.match(said, scene.people if person else scene.items + scene.carried,
                              "person" if person else "thing")
    except actions.ActionError:
        return None
    return {**asked["step"], asked["field"]: found.name}, f"{asked['line']} ({found.name})"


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
    if direct is None and NO.match(text) and (cid in world.state.confirm or cid in world.state.asking):
        world.commit(actions.Event(type="lapsed", character=cid, data={"forget": True}))
        yield {"notice": "You leave it."}
        return
    if direct is None and (answer := _answered(world, cid, text)):
        direct, text = answer
    if direct is None and YES.match(text):
        direct = world.state.confirm.get(cid)  # "yes, burn it": the thing they were just warned about
        if direct:  # "do it" tells a writer nothing: say what is being done
            verb = {"flame": "set light to", "strikes": "hit", "pries": "lever at", "opens": "open"}.get(
                direct.get("how"), "finish" if direct["action"] == "use_up" else "use")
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
    if direct is not None:
        steps = [direct] if direct.get("action") in VERBS else []
    elif not (steps := craft.active(world.module) and not _addressed(world, cid, text)
              and resolver.climbing(world, cid, text)):
        try:
            scene = actions.observe(world, cid)
            partner = world.state.characters[cid].talking_to or world.state.aimed.get(cid)
            steps = await interpret(interpreter, scene, text, resolver.picture(world, cid),
                                    next((p.name for p in scene.people if p.id == partner), "nobody"),
                                    world.module.rules, actions.deeds_here(world, cid),
                                    _demander(world, cid), resolver.PROMPT if craft.active(world.module) else "")
            steps = resolver.grounded(steps, text)
        except Exception as e:  # model down or bad output: say so, change nothing
            yield {"notice": f"Couldn't interpret that ({type(e).__name__}: {e})"}
            return
    steps = filtered(world, cid, text, steps) if direct is None else steps
    if said_to := _addressed(world, cid, text):
        words = [s for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
            {"action": "talk", "target": said_to}]
        # calling a name and then saying what you are doing is both: do it, then say it
        acting = [s for s in steps if s not in words and (ANNOUNCED.search(text) or s.get("handed"))]
        steps = acting + words
    if not steps:
        yield {"notice": "I couldn't tell what you meant to do."}
        return

    idle = [step for step in steps if step["action"] == "nothing"]
    steps = [step for step in steps if step not in idle]
    if idle and not steps:  # its reason is for the writer to put in the game's own words, not to be printed
        facts = ["Nothing is altered by it.", craft.to_player(str(idle[0].get("why") or "").strip())]
        if not actions.observe(world, cid).people:
            facts[0] = "Nothing comes of it."
        async for event in writer.scene(world, cid, text, [f for f in facts if f], [], None, speaker, interpreter, teller):
            yield event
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
    done = await perform(world, cid, steps, interpreter, text if len(steps) == 1 else "", text)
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
    warned, asked_before = world.state.confirm.get(cid), world.state.asking.get(cid)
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
    if (warned and world.state.confirm.get(cid) is warned
            or asked_before and world.state.asking.get(cid) is asked_before):  # "do it" answers only the last thing said
        world.commit(actions.Event(type="lapsed", character=cid,
                                   data={"forget": not YES.match(kwargs.get("text") or "")}))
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
