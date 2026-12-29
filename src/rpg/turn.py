"""One player turn: free text -> interpreter -> validated actions -> narrator.

The interpreter only *chooses* actions; `rpg.actions` decides whether they happen.
The narrator only receives the facts and the Scene, never private module data.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, creation, agency, check, deeds as wrongs, needs, npc, overrides, resolver, sway, writer, craft, fire, use_on, phones, onair, talk
from . import accuse, ambush, confront, gather, leverage, rounds, suspicion, tasks, theory, word
from .grounding import Checked
from .resolve import _detailed, _names, find
from .save import World
from .world import CARRIED
from .verbs import WHERE_AM_I, errand, perform, roll_line, told_in_words

MAX_STEPS = 4
SCENE_TURNS = 2  # how often the player can speak or act before a scene moves on anyway

VERBS = ["move", "take", "drop", "examine", "look", "wait", "talk", "attempt", "treat", "search", "trade", "sell", "change", "give", "pay", "break", "hit", "use", "yield", "plead", "flee", "follow", "put", "open", "pry", "light", "burn", "put_out", "knock_down", "join",
         "use_up", "climb", "use_on", "call", "hang_up", "answer", "messages", "on_air", "off_air", "play", "nothing", "other"]

SCHEMA = {
    "type": "object",
    "properties": {"actions": {"type": "array", "items": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": VERBS},
                       "target": {"type": "string"}, "minutes": {"type": "integer"}, "until": {"type": "string"}, "to": {"type": "string"},
                       "uses": {"type": "string"}, "where": {"type": "string"}, "other": {"type": "string"},
                       "why": {"type": "string"}, "aim": {"type": "string", "enum": use_on.AIMS}, "thrown": {"type": "boolean"}, "how": {"type": "string"},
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
- talk: say or ask something to a person (target = who it is said to, never merely whom it is about). Quoted speech and questions put to a person are talk. \
If the player speaks without naming anyone, target the person they are talking with. Showing somebody a thing, with \
or without saying something, is talk (uses = the thing): they keep hold of it, so it is never give.
The People listed here are not the only ones about: there may be unnamed others. If the player asks for one of those, \
or for "another" or "other" someone, the target is the player's own words ("another one of the guards"), never a \
listed person.
- attempt: try something risky or uncertain that could fail or hurt, such as scaling a wall, forcing, sneaking, lifting, \
persuading under pressure (target = short summary; ability = one of: {abilities}; skill = one of: {skills}, or ""; \
difficulty = one of: {difficulties}. Say what they are doing: a skill, when one fits, is what counts; with no skill, \
Strength is forcing and lifting, Dexterity moving carefully, Constitution holding out, Intelligence working something \
out, Wisdom noticing, Charisma getting round people; danger = what a failure could cost you physically: none, low (bruises, \
scrapes), high (a fall, a blade, fire, drowning)). Things that cannot fail are not attempts.
- search: look carefully for hidden or overlooked things in the place you are standing in ("search this room", "look for anything hidden"); not a move (skill = one of: {skills}, or "")
- sell: sell something carried for money (target = the thing; to = who, if named)
- trade: ONLY when the player clearly accepts or asks to buy a listed Offer here ("I accept", "deal", "I'll do it", \
"I'll buy that"); target = the thing offered. Asking about an offer or whether something is possible is talk, \
not a trade.
- change: do one of the listed Deeds, in any words that mean the same (target = the deed, exactly as listed). Choose this \
over attempt or talk whenever what they say or do carries out a listed deed, even if they address one person while \
doing it, and also when the deed is to take or lead that person somewhere and the player calls on them to come. Only asking about it is talk.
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


def _further(world: World, scene: actions.Scene) -> str:
    """Known places that are not next door: without these the reader swaps one for a neighbour."""
    near = {e.id for e in scene.exits} | {world.state.characters[c].place for c in world.state.characters}
    names = [p.name for k, p in world.module.places.items() if p.known and k not in near]
    out = ("\nPlaces further off that can also be walked to, by name (moving to one has its name as target): "
           + "; ".join(names)) if names else ""
    cs = world.state.characters.values()
    been, here = {p for c in cs for p in c.visited}, {c.place for c in cs}
    met = [f"{e.name} is in {world.module.places[e.at].name}" for e in world.state.things.values()
           if e.kind == "person" and e.at in been and e.at not in here]
    return out + (f"\nPeople met elsewhere (going to one of them is a move to their place): {'; '.join(met)}" if met else "")


async def interpret(client: LLMClient, scene: actions.Scene, text: str, seen: str, partner: str = "nobody",
                    rules=None, deeds: list[str] = [], demand: str = "nobody", extra: str = "") -> list[dict]:
    prompt = INTERPRET.format(abilities=", ".join(rules.abilities) if rules else "", skills=", ".join(rules.skills) if rules else "",
                              difficulties=", ".join(rules.difficulties) if rules else "", scene=seen, exits="; ".join(f"{e.name}: {', '.join(e.aliases)}" for e in scene.exits if e.aliases) or "-",
                              crowd=scene.crowd or "none", offers="; ".join(f"{o['person']} will give {o['item']} for {o['price']}" for o in scene.offers) or "none",
                              partner=partner, text=text, deeds="; ".join(deeds) or "none", demand=demand)
    resp = await client.complete(prompt + extra, schema=SCHEMA, max_tokens=700)  # a long line read as several steps must not be cut off part way
    found = resp.parsed.get("actions", []) if isinstance(resp.parsed, dict) else []
    # "pull", say, is none of ours: it is something they try to do all the same
    return [a if a["action"] in VERBS else {**a, "action": "attempt"} for a in found if isinstance(a, dict) and a.get("action")][:MAX_STEPS]


KNOCK = re.compile(r"(?i)^\s*(?:i )?(?:knock|bang|tap)\b.*?\b(?:say|call|shout|ask)\w*\s*[:,]?\s+(.+)$")


def _at_the_door(world: World, cid: str, text: str) -> tuple[str, str] | None:
    """Words for someone shut away within earshot, when the player has worked out who it is and names them."""
    if not (near := actions.through_door(world, cid)) or overrides.addressed(world, cid, text):
        return None  # nobody there, or they are speaking to somebody in the room, who may share a surname
    knocked = KNOCK.match(text)
    words = knocked[1] if knocked else text
    opening = text if knocked else text.split(",")[0].split(":")[0]
    if not knocked and opening == text:
        return None
    for pid in near:
        name = world.state.things[pid].name
        if any(re.search(rf"(?i)\b{re.escape(part)}\b", opening) for part in name.split() if len(part) > 2):
            return pid, words
    return None


SELF = re.compile(r"(?i)^\s*(?:i )?(learn|debug|read|put on|wear|take off|remove|put away|hold|wield)\s+(?:my\s+|the\s+)?(.+?)\.?\s*$")


def _about_self(world: World, cid: str, text: str, direct: dict | None) -> str:
    """Talents, clothes and testing switches: exact commands, no model needed. "" hands the line on."""
    if direct is not None:
        verb, what = str(direct.get("action")), str(direct.get("target") or "")
    elif found := SELF.match(text):
        verb, what = found[1].lower(), found[2]
    else:
        return ""
    try:
        if verb == "debug":
            return actions.debug(world, cid, what)
        if verb == "learn" and (direct is not None or what.lower().replace(" ", "_") in creation.TALENTS):
            return actions.take_talent(world, cid, what)
        if verb == "read" and "read_them" in world.state.characters[cid].talents:
            return actions.read_person(world, cid, what)
        if verb in ("put on", "wear", "take off", "remove", "put away", "hold", "wield"):
            return actions.dress(world, cid, what, verb)
    except actions.ActionError as e:  # "take off the lid" is not about clothes: typed lines go on to the reader
        return str(e) if direct is not None or verb in ("debug", "learn") else ""
    return ""


def _absent(world: World, cid: str, text: str) -> str:
    """The name of someone the words call on who is not here, so that nobody else answers for them."""
    opening = re.match(r"(?i)\s*(?:say to |tell |ask )?([\w' ]{2,30}?)\s*[,:]", text) \
        or re.match(r"(?i)\s*(?:i )?(?:talk|speak|chat) (?:to|with) ([\w' ]{2,30}?)(?: about\b|\s*[.!?]*$)", text)
    if not opening or overrides.addressed(world, cid, text):
        return ""
    known = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items() if e.kind == "person"]
    who = overrides.called(opening[1], known)
    return who.name if who and who.id not in {p.id for p in actions.observe(world, cid).people} else ""  # "talk to Ned", who is right there


PRICE = re.compile(r"(?i)\b(how much|price|cost|worth)\b")


def _prices(world: World, cid: str, text: str) -> list[str]:
    """People never name a sum, so someone who asks is told by the game."""
    if not PRICE.search(text) or not (offers := actions.observe(world, cid).offers):
        return []
    return ["For sale: " + "; ".join(f"{o['item']}, {o['price']}" for o in offers) + "."]


NO = re.compile(r"(?i)^\s*(?:n|no|nope|never ?mind|don't|leave it)\W*$")
YES = re.compile(r"(?i)^\s*(?:y\b|yes|yeah|yep|do it|i mean it|go on|go ahead|burn it|break it|do it anyway)\b")


# wanting more than the printed line: a question, or a look that is meant to be a good one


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


SUN = re.compile(r"(?i)^\s*(?:i )?(?:look|gaze|stare|glance|watch|examine)(?: up)?(?: at| for)?(?: the)? sun[\s.!]*$")
LOOK_AT = re.compile(r"(?i)^\s*(?:i )?(?:look|gaze|stare|glance)(?: up)? at (.{3,40}?)[\s.!]*$|^\s*(?:i )?(?:watch|examine) (.{3,40}?)[\s.!]*$")
UP = re.compile(r"(?i)^\s*(?:i )?(?:look|gaze|stare|glance|watch|check|examine|see)(?: up)?(?: at| into| to)?(?: the)?(?: night)? (?:sky|stars)[\s.!]*$|^\s*(?:i )?look up[\s.!]*$")


async def _play_turn(world: World, cid: str, *, interpreter: LLMClient, narrator: LLMClient,
                    speaker: LLMClient, text: str = "", direct: dict | None = None,
                    teller: LLMClient | None = None, checker: LLMClient | None = None) -> AsyncIterator[dict]:
    """Yields {"notice"}, {"t"} narration chunks, and {"speaker"} followed by {"say"} chunks.

    `direct` (a panel click) skips the interpreter."""
    if checker is not None:  # every spoken line is checked against what the speaker knows
        speaker = Checked(speaker, checker)
        teller = Checked(teller, checker) if teller else None
    if world.module.rules.ends and world.state.ending is not None:
        yield {"notice": "This story is over. Undo to try it another way, or begin a new game."}
        return
    if world.state.characters[cid].dead:
        yield {"notice": f"{world.state.characters[cid].name} is dead. Begin again with a new character."}
        return
    heard_before = {c.id for c in world.state.held(cid, "claim")}
    if world.state.ending is None:
        suspicion.come_up(world)  # so that whoever is asked already has a view
    if suspicion.asking(world, cid) and (cast := suspicion.ballot(world, cid, str((direct or {}).get("target") or "") if direct else text)) is not None:
        yield {"t": "You give your answer."} if cast else {"notice": "Vote for whom? Give one name from the table, or say nobody."}
        return
    if direct is None and NO.match(text) and (cid in world.state.confirm or cid in world.state.asking):
        world.commit(actions.Event(type="lapsed", character=cid, data={"forget": True}))
        yield {"notice": "You leave it."}
        return
    if direct is None and (answer := _answered(world, cid, text)):
        direct, text = answer
    if direct is None and YES.match(text):
        direct = world.state.confirm.get(cid)  # "yes, burn it": the thing they were just warned about
        if direct and direct.get("words"):  # they said what they were doing, before being asked if they meant it
            text = direct["words"]
        elif direct and direct["action"] == "change":  # already named in the town's words: "use the ..." would be read as working something
            text = direct["target"]
        elif direct:  # "do it" tells a writer nothing: say what is being done
            verb = {"flame": "set light to", "strikes": "hit", "pries": "lever at", "opens": "open"}.get(
                direct.get("how"), "finish" if direct["action"] == "use_up" else "use")
            text = f"{verb} the {direct['target']}" + (f" with the {direct['uses']}" if direct.get("uses") else "")
    if (took := rounds.take(world, cid, text, direct)) is not None:
        for event in took:
            yield event
        return
    if direct is None and (said_so := overrides.assenting(world, cid, text)):
        for c in world.module.stakes[accuse.case_stake(world, said_so["charge"], said_so["who"])].changes:
            if c.to == said_so["who"] and f"deed:{c.deed}" not in world.state.warned_of:  # they have been asked already
                world.commit(actions.Event(type="cautioned", character=cid, data={"item": f"deed:{c.deed}", "step": said_so}))
        direct = said_so
    if direct is None and (put := overrides.what_now(world, cid, text)):
        me, name = world.state.characters[cid].name, world.state.things[put.to].name
        actions.record(world, f'{me} said or did, for all to see: "{text}"', turn=True)
        actions.record(world, f'{name} said: "{put.wants}"')
        yield {"t": f'{name}: "{put.wants}"'}
        return
    if direct is None and overrides.urges(world, cid, text):
        said = f'{world.state.characters[cid].name} said or did, for all to see: "{text}"'
        world.commit(actions.Event(type="scene", data={"text": " ".join(said.split()), "urged": True}))
        direct = {"action": "wait", "minutes": 1}
    if direct is None and (deed := overrides.shouting(world, cid, text)):
        direct = {"action": "change", "target": deed}
    if direct is None and (deed := overrides.proposing(world, cid, text)):
        direct = {"action": "change", "target": deed}
    elif direct and direct.get("action") == "persuade" and (deed := overrides.proposing(world, cid, str(direct.get("words") or ""), str(direct.get("target") or ""))):
        direct = {"action": "change", "target": deed}
    if direct is None and (asker := overrides.answering(world, cid, text)):
        text = f"say to {world.state.things[asker].name}: {text}"
    if direct is None and re.match(r"(?i)\s*(?:y|yes|n|no)\W*$", text) and not actions.observe(world, cid).people:
        yield {"notice": "Nothing is waiting for a yes or a no."}
        return
    if direct is None and world.module.rules.resolver and re.match(r"(?i)\s*do it(?: anyway)?\W*$", text):
        yield {"notice": "Do what? Say it again."}
        return
    if direct is None and (bargain := leverage.typed(world, cid, text)):
        if isinstance(bargain, str):
            yield {"notice": bargain}
            return
        direct = bargain
    if direct is None and (pid := leverage.offering(world, cid, text)):  # a bargain in their own words (D-085)
        direct = await leverage.read(world, cid, pid, text, interpreter)
        if direct and direct["give"] == leverage.DO and world.state.leverage.get(pid, {}).get("taken"):  # agreed already: now they do it, or it is talk
            deed = leverage.deed_for(world, cid, pid, text)
            direct = {"action": "change", "target": deed} if deed else None
    if direct and direct.get("action") in ("bargain", "force"):
        async for event in leverage.told(world, cid, direct, speaker, interpreter):
            yield event
        return
    pressing = None  # in a town that holds its evidence strictly, talk settles nothing unless you chose it (D-067)
    if world.module.rules.confront:
        here = {p.id for p in actions.observe(world, cid).people} | set(actions.through_door(world, cid))
        chosen = direct if direct and direct.get("action") in ("confront", "persuade", "accuse") else None
        if chosen is None and direct is None:
            if meant := confront.typed(world, cid, text):
                chosen = {"action": "confront", "target": meant[0], "with": meant[1], "words": meant[2]}
            elif asked := confront.asked_to_persuade(world, cid, text):
                chosen = asked
        if chosen:
            pid, words = str(chosen.get("target") or ""), " ".join(str(chosen.get("words") or "").split())[:400]
            words = confront.ADDRESSED.sub("", words)
            if pid == confront.ALL and chosen["action"] == "persuade":
                async for event in gather.persuade(world, cid, chosen, interpreter, speaker):
                    yield event
                return
            if pid not in here:
                yield {"notice": "They are not here."}
                return
            if chosen["action"] == "accuse":
                keys = [str(k) for k in chosen.get("with") or []]
                async for event in accuse.told(world, cid, pid, str(chosen.get("who") or ""),
                                               str(chosen.get("charge") or ""), keys, speaker):
                    yield event
                return
            if chosen["action"] == "confront":
                brought = chosen.get("with") or []
                brought = [brought] if isinstance(brought, str) else brought[:confront.PIECES]
                async for event in confront.told(world, cid, pid, [str(k) for k in brought], speaker, words):
                    yield event
                return
            want, what = str(chosen.get("want") or "believe"), str(chosen.get("what") or "")
            words = confront.request(world, want, what, words)
            if not words:
                yield {"notice": "Say what you want of them."}
                return
            name = world.state.things[pid].name
            pressing = {"with": str(chosen.get("with") or ""), "want": want, "what": what}
            text, direct = f"say to {name}: {words}", {"action": "talk", "target": name}
    world.pressing = pressing
    if direct is None and (behind := _at_the_door(world, cid, text)):
        pid, words = behind
        voice = teller if teller and npc.has_account(world, pid) else speaker
        async for event in npc.converse(world, cid, pid, words, voice, interpreter):
            yield event
        return
    if direct is None and (gone := _absent(world, cid, text)):
        yield {"notice": f"{gone} isn't here."}
        if not (text := overrides.rest_for_others(world, cid, text)):
            return
    if direct is None and world.module.rules.light and overrides.FILL_LAMP.search(text):  # taking the oil fills it, and it is no item
        oil = next((t.name for t in actions.observe(world, cid).items if getattr(world.module.items.get(t.id), "fuel", 0)), "")
        if not oil:
            yield {"notice": f"Your lamp will burn for another {actions.minutes(world.state.characters[cid].light)}. There is nothing here to fill it with."}
            return
        direct, text = {"action": "take", "target": oil}, f"take the {oil}"
    if direct is None and (paper := overrides.read_out(world, cid, text)):
        reader, iid = paper
        thing = world.state.things[iid]
        if not actions.at_hand(world, cid, iid):
            yield {"notice": f"The {thing.name} is not here."}
            return
        direct, text = {"action": "examine", "target": thing.name}, f"look at {thing.name}"  # what it says is written down: nobody makes it up
        yield {"notice": f"{reader} holds the {thing.name} so that you can both read it."}
    if direct is None and (shut := overrides.opened_together(world, cid, text)):
        direct, text = {"action": "open", "target": shut}, f"open the {shut}"  # and so is what is in it
    if direct is None and (iid := actions.try_on(world, cid, text)):
        run = actions.attending(world, cid)
        if run and world.module.happenings[run["id"]].uses == iid:
            direct = {"action": "wait", "minutes": 1}
        else:
            actions.wait(world, cid, 1)
            yield {"t": world.module.items[iid].put_on}
            return
    if said := _about_self(world, cid, text, direct):
        yield {"notice": said}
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
    if direct is None and (ask := overrides.names_nobody(world, cid, text) or overrides.use_on_what(world, cid, text)):
        yield {"notice": ask}
        return
    if world.module.setting.skies and (UP.match(text) or (at := str((direct or {}).get("target") or "") if (direct or {}).get("action") == "examine"
                                                        else (LOOK_AT.match(text) or ["", ""])[1] if direct is None else "") and actions.looks_up(world, cid, at)):
        yield {"t": actions.sky(world, world.state.characters[cid].place) or "You cannot see the sky from here."}
        return
    if world.module.setting.sun and SUN.match(text if direct is None else f"look at {direct.get('target')}" if direct.get("action") == "examine" else ""):
        yield {"t": world.module.setting.sun}
        return
    if direct is None and (seen := craft.view(world, cid, text)):
        yield {"t": seen}
        return
    async def read_here() -> list[dict]:
        """What the words ask for, read with the room the player is in now."""
        scene = actions.observe(world, cid)
        partner = world.state.characters[cid].talking_to or world.state.aimed.get(cid)
        line = phones.on_line(world, cid)
        return await interpret(interpreter, scene, text, resolver.picture(world, cid),
                               f"{line.name}, on the telephone" if line else
                               next((p.name for p in scene.people if p.id == partner), "nobody"),
                               world.module.rules, actions.deeds_here(world, cid),
                               _demander(world, cid), _further(world, scene)
                               + (resolver.PROMPT if craft.active(world.module) else "")
                               + (phones.PROMPT if phones.enabled(world.module) else "")
                               + (onair.PROMPT if onair.enabled(world.module) else ""))

    async def reread() -> list[dict]:
        try:
            again = overrides.apply(world, cid, text, await read_here())
        except Exception:
            return []
        return [step for step in again if step["action"] not in ("move", "follow", "nothing")]

    if direct is not None:
        steps = [direct] if direct.get("action") in VERBS else []
    elif steps := phones.plain(world, cid, text) or onair.plain(world, cid, text) or use_on.plain(world, cid, text):
        pass
    else:
        try:
            steps = await read_here()
        except Exception as e:  # model down or bad output: say so, change nothing
            yield {"notice": f"Couldn't interpret that ({type(e).__name__}: {e})"}
            return
    if direct is None:
        steps = overrides.apply(world, cid, text, steps)
        steps = await told_in_words(world, cid, text, steps, interpreter)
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
        if step["action"] in ("look", "examine", "search") and str(step.get("target") or "").strip():
            whole = actions.whole_room(world, cid, str(step["target"]))  # "look at the room" is a look round it
            step = {**step, "action": "look", "target": ""} if whole else {**step, "action": "examine"}
            steps = [step]
        if step["action"] == "examine":
            said = ""
            async for ev in close_up(world, cid, str(step.get("target") or ""), interpreter):
                said += ev.get("t", "")
                yield ev
            if said:
                for note in await check.check_claims(world, cid, f"looked closely at {step.get('target')}: {said}", interpreter, heard_before):
                    yield {"notice": note}
            return

    for step in steps:
        for note in actions.unmask(world, cid, str(step.get("target") or "")):
            yield {"notice": note}
    run = actions.attending(world, cid)
    calling = phones.on_line(world, cid) and all(step["action"] == "talk" for step in steps)
    if run and text and not calling and any(step["action"] in ("talk", "other", "change", "attempt") for step in steps):
        async for event in in_public(world, cid, steps, text, interpreter, speaker, teller):
            yield event
        return
    if run and all(step["action"] == "look" or step["action"] == "wait" and (not step.get("until") or actions.vote_ahead(world) or theory.quiet(world, cid))
                   and actions.still_to_come(world) for step in steps):
        if any(step["action"] == "look" for step in steps):  # the everyday description of the place would be wrong now
            if not WHERE_AM_I.search(text):
                result, notes = actions.look_round(world, cid)
                yield {"t": f"{result}\n"}
                for note in notes:
                    yield {"notice": note}
            yield {"t": actions.going_on(world, cid)}
            return
        if left := actions.played_out(world):  # nothing more is coming but the end of it: the time asked for goes by
            asked = max((int(step.get("minutes") or 0) for step in steps), default=0) or 5
            gone = actions.wait(world, cid, min(asked, left))
            yield {"t": f"You wait {actions.minutes(gone)}. {actions.going_on(world, cid)}"}
            return
        actions.wait(world, cid, 5)  # waiting mid-scene just lets it go on
        return
    if all(step["action"] == "wait" and not step.get("until") for step in steps) and _talking_here(world, cid):
        actions.wait(world, cid, 1)  # waiting on people who are having it out is listening to them
        yield {"t": "You listen."}
        return
    room = None
    if direct is None and (heard := await _said_to_all(world, cid, steps, text, interpreter)):
        steps, room = [{"action": "talk", "target": world.state.things[heard[0]].name}], tuple(heard[1:])
    done = await perform(world, cid, steps, interpreter, text if len(steps) == 1 else "", text,
                         reread if direct is None else None)
    facts, notices, deeds, talk_to, arrivals, authored, wronged = (
        done.facts, done.notices, done.deeds, done.talk_to, done.arrivals, done.authored, done.wronged)
    for meeting in list(world.state.meetings):
        if talk_to in (meeting["who"], meeting.get("with")) and 0 < meeting["beat"] < 3:
            world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": 3}))
    for n in notices:
        yield {"notice": n}
    shown = []
    for line in (line for words in authored for line in words.split("\n")):
        if not line or line not in shown:  # looked at twice in one line, told once
            shown.append(line)
    if shown:
        yield {"t": "\n".join(shown) + ("\n\n" if facts or talk_to or wronged or deeds else "")}
    if not facts and not notices and not talk_to and not authored:
        yield {"notice": "You are already here."}
        return
    if all(step["action"] == "wait" for step in steps):
        # Waiting is not something to react to: no model is asked. What happens meanwhile is told after this.
        if facts:
            yield {"t": actions.printed(facts)}
        return
    happened = (f"said: \"{text}\". " if text else "") + actions.printed(facts)
    full = any(step["action"] == "look" for step in steps) or any(a.first_visit for a in arrivals)
    moving = bool(steps) and all(step["action"] in ("move", "follow") for step in steps)
    phoned = talk_to and phones.apart(world, cid, talk_to)  # the scene writer only voices the room
    if world.module.rules.scene_writer and (talk_to or facts) and not full and not moving and not phoned:
        touched = [(pid, act) for pid, act in wronged[:3]
                   if not any(x["who"] == pid and x["do"] == "arrest" and x["due"] <= world.state.minute
                              for x in world.state.plans)]
        async for ev in writer.scene(world, cid, text, facts, touched, talk_to, speaker, interpreter, teller,
                                     room=room if talk_to else None):
            yield ev
        for note in await check.check_claims(world, cid, happened, interpreter, heard_before,
                                             {talk_to} if talk_to else frozenset()):
            yield {"notice": note}
        return
    if facts and arrivals and not full and all(step["action"] == "move" for step in steps):
        yield {"t": back_again(world, cid, arrivals)}  # been here before: a short line, no model call
    elif facts and moving and not full:
        yield {"t": actions.printed(facts)}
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
        if world.state.things[pid].at != world.state.characters[cid].place:
            yield {"notice": f"{world.state.things[pid].name} calls after you as you go."}
            cue += " They are already walking off: call it after them."
        yield {"speaker": world.state.things[pid].name}
        said = ""
        try:
            async for chunk in npc.line(world, cid, pid, actions.briefed(facts), cue, voice):
                said += chunk
                yield {"say": chunk}
        except Exception as e:
            yield {"notice": f"({type(e).__name__})"}
        if said.strip():
            actions.remember(world, cid, pid, f"You said to them: {said.strip()}")
            actions.overhear(world, cid, [(pid, f"{world.state.things[pid].name} said", said)], but=(pid,))
    if talk_to:
        voice = teller if teller and npc.has_account(world, talk_to) else speaker
        async for ev in npc.converse(world, cid, talk_to, done.words or text, voice, interpreter):
            happened += " " + ev.get("say", "")
            yield ev
        happened = f"spoke with {world.state.things[talk_to].name}. {happened}"
    # in a scene, the scene gives people their lines; after the answer, the ending does
    elif deeds and not actions.attending(world, cid) and not actions.answered(world):
        watchers = [p for p in actions.observe(world, cid).people if p.id not in done.had_say]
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
    was_away = (world.state.running or {}).get("away")
    notices, stage, hid = actions.unfold(world, cid)
    for note in notices:
        if not note.startswith("Clue:"):
            yield {"notice": note}
    if stage is None:
        for note in notices:
            if note.startswith("Clue:"):
                yield {"notice": note}
        if was_away and (line := actions.going_on(world, cid)):  # walking back into it
            yield {"t": "\n\n" + line}
        return
    now = world.module.happenings[hid].stages[stage]
    for nid in now.tells:
        needs.hear(world, cid, nid)
    h = world.module.happenings[hid]
    if not now.present or any(world.state.things[actions.cast(world.state, h, p)].at == h.at for p in now.present):
        said_of = actions.told_of(world, hid, now.text)
        yield {"t": "\n\n" + said_of}
        actions.record(world, said_of)
    for note in notices:
        if note.startswith("Clue:"):
            yield {"notice": note}
    for k in now.shows:
        if k not in world.state.characters[cid].clues:
            yield {"notice": actions.learn(world, cid, k)}
    if now.shows:
        suspicion.shown(world, cid, now.shows, [p.id for p in actions.observe(world, cid).people if p.id in world.module.people])
    if now.settles and (came := accuse.unsaid(world, cid, hid)):
        yield {"t": "\n\n" + came.done}
        actions.record(world, came.done)
    if now.puts and not accuse.decided(world):
        yield {"notice": f"To accuse {world.state.things[now.puts.who].name} in front of everybody, say yes. You can talk first."}
    for event in rounds.what_next(world, cid):
        yield event
    for said in now.lines:
        who = actions.cast(world.state, world.module.happenings[hid], said.who)
        if world.state.things[who].at != world.module.happenings[hid].at:
            continue  # gone off about something else: nobody speaks from where they are not
        async for event in aloud(world, cid, who, actions.told_of(world, hid, said.cue), speaker, teller):
            yield event
    here = world.module.happenings[hid].at == world.state.characters[cid].place
    if now.votes in ("round", "count"):
        there = [p for p in now.present if world.state.things[p].at == h.at]
        for event in (suspicion.round_of(world, cid, here) if now.votes == "round" else
                      suspicion.count(world, cid, world.state.running["key"], there, here)):
            yield event
    if now.votes == "ask":
        yield {"notice": "You can talk to anybody first. When you are ready, type \"vote for\" and a name, or \"vote for nobody\"."}
    if stage == 0 and not now.votes:
        yield {"notice": "Speak or act now; things will not wait long. You can also just wait."}


async def aloud(world: World, cid: str, pid: str, cue: str, speaker: LLMClient,
                teller: LLMClient | None, weighty: bool = False,
                got: talk.Weighed | None = None) -> AsyncIterator[dict]:
    """One person speaks up in a scene, and everyone present has heard it."""
    run, name = world.state.running, world.state.things[pid].name
    happening = world.module.happenings[run["id"]]
    voice = teller if teller and npc.has_account(world, pid) else speaker
    yield {"speaker": name}
    reply = ""
    try:
        async for chunk in npc.line(world, cid, pid, actions.told_of(world, run["id"], happening.stages[run["stage"]].text),
                                    cue, voice):
            reply += chunk
            yield {"say": chunk}
        if got and (more := talk.unsaid(world, cid, got, reply)):
            reply += f" {more}"
            yield {"say": f" {more}"}
    except Exception as e:  # the scene goes on without them
        yield {"notice": f"({type(e).__name__})"}
    if reply.strip():
        actions.record(world, f'{name} said: "{reply.strip()}"')
        actions.remember(world, cid, pid, f"During {happening.title}, you said: {reply.strip()}")
        actions.overhear(world, cid, [(pid, f"{name} said", reply)], but=(pid,), weighty=weighty)


async def _said_to_all(world: World, cid: str, steps: list[dict], text: str, judge: LLMClient) -> list[str] | None:
    """A line that calls on nobody is heard by the room: who answers it. None when it is not such a line."""
    scene = actions.observe(world, cid)
    if (not world.module.rules.scene_writer or len(scene.people) < 2 or scene.crowd or phones.on_line(world, cid)
            or not text or any(step["action"] != "talk" for step in steps)):
        return None
    said = f" {actions.norm(text)} "
    if any(f" {actions.norm(n)} " in said for p in scene.people
           for n in (p.name, *p.name.split(), *world.state.things[p.id].aliases)):
        return None
    partner = world.state.characters[cid].talking_to
    before = next((f" (just before, they were speaking with {p.name})" for p in scene.people if p.id == partner), "")
    return await npc.who_answers(world, cid, f'"{text}"{before}', judge)


async def _carry_out(world: World, cid: str, steps: list[dict], judge: LLMClient) -> tuple[list, list, list]:
    """Do what was done at a scene. Returns what to show, what happened (to be narrated) and whom it wronged."""
    if not steps:
        return [], [], []
    try:
        did = await perform(world, cid, steps, judge)
    except actions.ActionError as e:
        return [{"notice": str(e)}], [], []
    if came := [*did.facts, *did.authored]:
        name = world.state.characters[cid].name
        actions.record(world, f"What came of it, as {name} sees it: {actions.printed(came)}")
    return [*({"notice": n} for n in did.notices), *({"t": a} for a in did.authored)], did.facts, did.wronged[:3]


def _spoken_to(world: World, cid: str, steps: list[dict]) -> list[str]:
    """Those the line was said to, if it was said to anyone here: they answer, and nobody is picked for them."""
    people, out = actions.observe(world, cid).people, []
    for step in steps:
        if step["action"] == "talk":
            try:
                out.append(actions.match(str(step.get("target") or ""), people, "person").id)
            except actions.ActionError:
                pass  # said to the company
    return list(dict.fromkeys(out))[:2]


async def in_public(world: World, cid: str, steps: list[dict], text: str, judge: LLMClient,
                    speaker: LLMClient, teller: LLMClient | None) -> AsyncIterator[dict]:
    """Speaking or acting at a scene: everyone hears it, those it concerns answer, and the scene waits."""
    name = world.state.characters[cid].name
    if all(step["action"] in ("talk", "other") for step in steps):
        text = theory.to_whom(world, cid, text)
    actions.record(world, f'{name} said or did, for all to see: "{text}"', turn=True)
    if not world.module.happenings[world.state.running["id"]].final:
        actions.wait(world, cid, 3)  # the evening goes on while you talk; only the last scene stands still
    for step in steps:
        if step["action"] == "examine":
            async for event in close_up(world, cid, str(step.get("target") or ""), judge):
                yield event
    if any(step["action"] == "look" for step in steps):
        yield {"t": actions.going_on(world, cid)}
    leaving = [s for s in steps if s["action"] in ("move", "follow")]  # said first, then gone
    now = [s for s in steps if s not in leaving and s["action"] not in ("talk", "other", "look", "examine")]
    shown, facts, wronged = await _carry_out(world, cid, now, judge)
    for event in shown:
        yield event
    if any(step["action"] == "change" for step in steps):  # a thing done, not a remark for anyone to take up
        answering = []
    else:
        answering = _spoken_to(world, cid, steps) or await npc.who_answers(world, cid, f'"{text}"', judge)
    asked_for = world.state.running and any(st.votes for st in world.module.happenings[world.state.running["id"]].stages)
    if asked_for and not answering and text and all(s["action"] in ("talk", "other") for s in steps):  # whoever is asking for names hears what is said to all
        answering = [p.id for p in actions.observe(world, cid).people if p.id == world.module.law]
    minds = list(theory.uproar(world, cid))
    if minds and not answering and text and not now and not any(s["action"] in ("change", "look", "examine", "wait", "move", "follow") for s in steps):
        answering = minds[:1]  # nothing said in the middle of this goes by in silence
    if world.module.rules.scene_writer and (answering or wronged):
        run = world.state.running
        stage = actions.told_of(world, run["id"], world.module.happenings[run["id"]].stages[run["stage"]].text)
        room = None
        if theory.quiet(world, cid) and answering and not _spoken_to(world, cid, steps):  # said to nobody in particular: two of them take it up
            others = [p for p in theory.quiet(world, cid) if p not in answering and p in {x.id for x in actions.observe(world, cid).people}]
            room = tuple(others[world.state.minute % len(others):][:1]) if others else None
        if minds and answering:  # nobody chairs it: whoever was named, or else each in turn, and others break in
            said, at = f" {actions.norm(text)} ", world.state.minute // 3
            named = [p for p in minds if f" {actions.norm(world.state.things[p].name.split()[0])} " in said]
            turns = [*minds[at % len(minds):], *minds[:at % len(minds)]]
            asks = world.module.happenings[run["id"]].stages[run["stage"]].asks
            first, *others = dict.fromkeys([*named, *turns])
            answering = [first]
            room = tuple(dict.fromkeys([p for p in (*named[1:], asks, *others) if p in minds and p != first]))[:2]
        async for event in writer.scene(world, cid, text, [*facts, *([] if actions.overtaken(world, run["id"]) else [f"Meanwhile: {stage}"])], wronged,
                                        answering[0] if answering else "", speaker, judge, teller, in_scene=True, room=room):
            yield event
    else:
        if facts:
            yield {"t": actions.printed(facts)}
        actions.overhear(world, cid, [(cid, f"{name} said or did, for all to see", text)])
        if text and not (answering or facts or shown) and all(step["action"] in ("talk", "other") for step in steps):
            for note in onair.announce(world, cid, text) if onair.live(world, cid) else ["Nobody answers."]:
                yield {"notice": note}
        for pid in answering:
            got = await talk.weigh(world, cid, pid, text, judge)
            for note in got.notices:
                yield {"notice": note}
            if set_line := got.part or got.turns_to:
                yield {"t": set_line}
                continue
            before = len(world.state.scene_log)
            settled = " ".join(x for x in (got.limit, got.going, got.show and f"This is settled, so show it: {got.show}",
                                           got.clue and npc.clue_note(world, cid, got.clue)) if x)
            async for event in aloud(world, cid, pid, f"Answer {name}. {settled}".strip(), speaker, teller,
                                     weighty=got.pressed, got=got):
                yield event
            if len(world.state.scene_log) > before:  # they did answer
                line = world.state.scene_log[-1]
                for note in [*await talk.teach(world, cid, got, line, judge),
                             *await talk.bind(world, cid, pid, line.split(": ", 1)[-1].strip('"'), judge, text, got.show)]:
                    yield {"notice": note}
    shown, facts, _ = await _carry_out(world, cid, leaving, judge)
    for event in shown:
        yield event
    if facts:
        yield {"t": "\n\n" + actions.printed(facts)}


def _talking_here(world: World, cid: str) -> bool:
    """Is a meeting part told, in front of this player?"""
    here = world.state.characters[cid].place
    return any(m["at"] == here and 0 < m["beat"] < 3 and m["until"] > world.state.minute and "with" in m
               and all(world.state.things[p].at == here for p in (m["who"], m["with"]))
               for m in world.state.meetings)


def _beats(world: World, meeting: dict) -> list[tuple[str, str]]:
    """(person, what they are to do) for the three parts of a meeting. How it goes was settled when they met."""
    a, b, about = meeting["who"], meeting["with"], meeting["about"] or "what has been on your mind"
    first, other = world.state.things[a].name, world.state.things[b].name
    if asked := meeting.get("asked"):
        answer = (f"You give in: you {asked}, now, as you speak. Say so in your own way." if meeting["gives"]
                  else f"You will not {asked}. Say why.")
        opening = f"You have come to get {other} to {asked}, because of this: {about} Ask it."
    elif meeting["act"] == "tell":
        answer = ("You believe it. Say so and say what you make of it." if meeting["gives"]
                  else "You are not persuaded. Say so, and why.")
        opening = f"You have come to tell {other} this: {about} Tell them."
    else:
        answer = ("You cannot keep it up: you admit what is true in it, as much as you must and no more." if meeting["gives"]
                  else "You stand your ground. Answer as your interest and temper would have you, conceding nothing.")
        opening = f"You have come to have it out with {other} about this: {about} Say it to their face."
    last = ("Have the last word on it and say what you will do now, promising nothing you have not already made up your mind to.")
    if (got := meeting.get("settled", {})).get("how"):
        them = f'You say what you have against them: "{got["with"]}" ' if got.get("with") else ""
        answer, last = {
            "truce": (f"{them}You are saying it to {first}, so it is \"you\" and not \"{first}\". You offer to leave it alone if they will.",
                      f"What {other} has against you is about you, and not about {other}. You agree to that, and do not like it. Say so shortly, and explain nothing about yourself."),
            "turned": (f"You deny it, and tell them who they ought to be looking at. {them.replace('against them', 'against that one')}",
                       "You had not thought of that, and it changes your mind. Say so."),
            "feud": ("You are furious to be asked. You concede nothing, and you give them back as good as you get.",
                     "You have had enough of them. Say so to their face, and finish it."),
        }.get(got["how"], (answer, last))
        clues = world.module.clues  # or the model makes up an alibi for them
        story = [clues[c.catches].say or clues[c.catches].text for c in clues.values()
                 if c.source == b and c.catches in clues and not c.admits and actions.holds(world, c.when)]
        if story:
            answer += (' What you have always said about yourself, and keep to: "' + '" And: "'.join(dict.fromkeys(story[:2])) +
                       '" Say nothing else about where you were, when, or what you did.')
        last += " Claim nothing about them, or about anybody, that has not been said here."
    if purpose := meeting.get("purpose"):
        if meeting["act"] == "visit":
            answer = "Answer it as your own interest and temper would have you, telling only what you know."
            opening = f"You have come to see {other} to do this, and you begin with it, in your own words: {purpose}"
        else:
            opening += f" What you mean to do: {purpose}"
        opening += f" Your manner is {meeting.get('tone', 'asking')}."
    opening += " Keep who did what, and who stood where, exactly as it is put there."
    opening += f" You are {first}: where any of this names {first}, it means you, so say \"I\"."
    if meeting.get("words"):
        opening += f' This is how it was put to you: "{meeting["words"]}"'
    if meeting.get("threatened"):
        opening += f" You are only here because {meeting['threatened']} threatened you, and you may let it show."
    return [(a, opening), (b, f"{first} has just said this to you, {other}. {answer} Do not call yourself by name."),
            (a, f"You have heard {other} out. {last}")]


async def meetings(world: World, cid: str, speaker: LLMClient, teller: LLMClient | None,
                   answered: bool = True, judge: LLMClient | None = None) -> AsyncIterator[dict]:
    """Whoever walks in on people who have got together hears it: the opening, then next turn how it ends."""
    here = world.state.characters[cid].place
    for meeting in list(world.state.meetings):
        if (key := meeting.get("move")) and not meeting["beat"] and meeting["until"] <= world.state.minute:
            world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": 3}))
            if (news := world.module.moves[key].news) and meeting["at"] != here:
                yield {"notice": f"Word reaches you: {news}"}
        if judge is not None and meeting.get("act") == "visit" and "deed" not in meeting and "with" in meeting and meeting["beat"] < 3 \
                and meeting["until"] > world.state.minute and all(world.state.things[p].at == meeting["at"] for p in (meeting["who"], meeting["with"])):
            found = await errand(world, meeting, judge)
            world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": 3 if found else meeting["beat"],
                                                          "deed": found[1].deed if found else ""}))
            if found:  # they came to have something done, and it is done, whether or not anybody is there to see it
                stake, c = found
                if meeting["at"] == here:
                    yield {"t": f"\n\n{actions.change(world, cid, c.deed)[1]}"}
                else:
                    world.commit(actions.Event(type="changed", character=cid, data={"stake": stake, "to": c.to, "news": c.news,
                                                                                   "gone": c.gone, "shut_in": c.shut_in}))
                    if c.news:
                        yield {"notice": f"Word reaches you: {c.news}"}
                continue
        how = meeting.get("settled", {}).get("how", "")
        if how and not meeting["settled"]["say"] and meeting["at"] == here:
            pass  # they find the words for it themselves, and the game says what came of it
        elif how and meeting["beat"] >= 3:
            continue
        elif "settled" in meeting:
            if not meeting["beat"] or how:
                world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": 3}))
                for event in confront.witnessed(world, cid, meeting):
                    yield event
            continue
        if meeting["at"] != here or meeting["until"] <= world.state.minute or meeting["beat"] >= 3 or (meeting["beat"] and not answered):
            continue
        if "move" in meeting:
            world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": 3}))
            move = world.module.moves[meeting["move"]]
            yield {"t": "\n\n" + move.seen}
            for clue in move.tells:  # seen with your own eyes, it is something you can put to people
                if clue not in world.state.characters[cid].clues:
                    yield {"notice": actions.learn(world, cid, clue)}
            others = [p for p in world.module.people if p != move.who and world.state.things[p].at == here]
            if not others:
                continue
            pid = max(others, key=lambda p: len(world.module.people[p].powers))  # whoever can do most about it
            voice = teller if teller and npc.has_account(world, pid) else speaker
            yield {"speaker": world.state.things[pid].name}
            said = ""
            try:
                cue = "You have just seen this happen. Say what you make of it and what follows from it, now."
                if settled := actions.stands(world, pid):
                    cue += " This has changed where you stand, and you speak accordingly: " + " ".join(settled)
                async for chunk in npc.line(world, cid, pid, move.seen, cue, voice):
                    said += chunk
                    yield {"say": chunk}
            except Exception as e:
                yield {"notice": f"({type(e).__name__})"}
            if said.strip():
                actions.record(world, f'{world.state.things[pid].name} said: "{said.strip()}"')
                actions.remember(world, cid, pid, f"When you saw it, you said: {said.strip()}")
                actions.overhear(world, cid, [(pid, f"{world.state.things[pid].name} said", said)], but=(pid,))
            continue
        a, b = meeting["who"], meeting["with"]
        if any(world.state.things[p].at != here for p in (a, b)):
            continue
        beats, start = _beats(world, meeting), meeting["beat"]
        first, other = world.state.things[a].name, world.state.things[b].name
        happening = {"visit": f"{first} has come to see {other}, with others by.", "tell": f"{first} has come to tell {other} something, with others by."
                     }.get(meeting.get("act"), f"{first} and {other} are having it out, with others by.")
        if not start and not meeting.get("there"):
            yield {"t": f"\n\n{first} comes looking for {other}."}
        end = 2 if not start else 3
        world.commit(actions.Event(type="beat", data={"meeting": meeting["id"], "beat": end}))
        note = meeting.get("note") if not start else ""
        for pid, cue in beats[start:end]:
            voice = teller if teller and npc.has_account(world, pid) else speaker
            yield {"speaker": world.state.things[pid].name}
            said = ""
            try:
                async for chunk in npc.line(world, cid, pid, happening,
                                            cue, voice):
                    said += chunk
                    yield {"say": chunk}
            except Exception as e:
                yield {"notice": f"({type(e).__name__})"}
            if said.strip():
                actions.record(world, f'{world.state.things[pid].name} said: "{said.strip()}"')
                to, name = other if pid == a else first, world.state.things[pid].name
                for heard in (a, b):
                    actions.remember(world, cid, heard, f"You said to {to}: {said.strip()}" if heard == pid else
                                     f"{name} said to you: {said.strip()}")
                actions.overhear(world, cid, [(pid, f"{name} said to {to}", said)], but=(a, b), weighty=True)
                # where evidence is held strictly, nothing a model made up counts as evidence (D-065)
                if judge is not None and not world.module.rules.confront:
                    for line in await sway.overheard(world, cid, pid, b if pid == a else a, said.strip(), judge):
                        yield {"notice": line}
            if how and pid == a and not start and (k := meeting["settled"]["evidence"]) and k not in world.state.characters[cid].clues:
                yield {"notice": actions.learn(world, cid, k)}
        if note:
            yield {"notice": note}
        if how and end == 3:
            yield {"notice": suspicion.came_of(world, a, b, meeting["settled"])}


async def to_your_face(world: World, cid: str, pid: str, reason: dict, speaker: LLMClient,
                       teller: LLMClient | None) -> AsyncIterator[dict]:
    """Somebody who suspects the player comes and says so."""
    name, player = world.state.things[pid].name, world.state.characters[cid].name
    yield {"t": f"\n\n{name} comes to have it out with you."}
    yield {"speaker": name}
    line = ""
    try:
        async for chunk in npc.line(world, cid, pid, f"{name} has come to face {player}.",
                                    f"You suspect {player}, and you have come to say so to their face and to hear what they say to it. Your "
                                    f"reason, which you give in full in your own words: {reason['say']}", teller or speaker):
            line += chunk
            yield {"say": chunk}
    except Exception as e:
        yield {"notice": f"({type(e).__name__})"}
    if line.strip():
        actions.record(world, f'{name} said: "{line.strip()}"')
        for note in suspicion.air(world, cid, pid, reason):
            yield {"notice": note}
        actions.remember(world, cid, pid, f"You faced {player} and said: {line.strip()}")
        actions.overhear(world, cid, [(pid, f"{name} said to {player}", line)], but=(pid,))


async def deeds_of_others(world: World, cid: str, speaker: LLMClient,
                          teller: LLMClient | None, answered: bool = True, since: int = 0,
                          judge: LLMClient | None = None) -> AsyncIterator[dict]:
    """People carry out what they decided on. Seen and heard only by someone who is there."""
    here = world.state.characters[cid].place
    wrongs.lost_things(world)
    for line in needs.expose(world, cid):
        yield {"notice": line}
    if agency.release(world, cid):
        yield {"notice": "Morning comes. You are let out."}
    for line in agency.arrive(world, cid):
        yield {"notice": line}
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
            waiting = any(m.get("move") == key for m in world.state.meetings)  # still to be heard being done
            if (move.at != here or not move.who) and move.news and not waiting:  # some things are done quietly
                yield {"notice": f"Word reaches you: {move.news}"}
    for note in sway.noticing(world, cid, since):
        yield {"notice": note}
    for note in tasks.run(world, cid):
        yield {"notice": note}
    if world.module.reasons and world.state.ending is None:
        for event in suspicion.missed(world, cid):
            yield event
        suspicion.come_up(world)
        accuser = suspicion.act(world, cid)
        for event in ([] if accuser else suspicion.spread(world, cid)):
            yield event
        if accuser:
            async for event in to_your_face(world, cid, *accuser, speaker, teller):
                yield event
    sway.act_due(world)
    for note in word.travel(world, cid):
        yield {"notice": note}
    async for event in word.seek(world, cid, speaker, teller):
        yield event
    async for event in meetings(world, cid, speaker, teller, answered, judge):
        yield event


def _departures(world: World, cid: str) -> list[dict]:
    return [{"notice": f"{world.state.things[p['who']].name} hurries away, meaning to {agency.intention(world, p)}."
                       + (" You could follow." if agency.heading(world, p["who"]) else "")}
            for p in agency.depart(world, cid)]


LOW = 30  # minutes of lamp left at which the player is warned


def _lamp(world: World, cid: str, before: int) -> list[str]:
    """Fill the lamp from anything just come by, and warn as it runs down."""
    if not world.module.rules.light:
        return []
    notes = [n for t in actions.observe(world, cid).carried if (n := actions.fuel(world, cid, t.id))]
    now = world.state.characters[cid].light
    oil = next((s.name for s in world.module.items.values() if s.fuel), "")
    more = "".join(f" {x}" for x in (oil and f"To fill it you need the {oil}.", world.module.setting.sun) if x)
    if before > 0 and not now:
        notes.append("WARNING: your lamp has gone out. In the dark every roll is at -3, and moving about is dangerous." + more)
    elif before > LOW >= now:
        notes.append(f"WARNING: your lamp is burning low. About {now} minutes of light are left." + more)
    return notes


GOING = ("hurries away", "goes off", "goes to", "sets off", "has left")


def _came_and_went(world: World, cid: str, before: set, shown: set, told: list[str], spoke: set = frozenset()) -> list[str]:
    """Who is no longer here, or newly is, and has not been spoken of already."""
    after = set(world.state.people_at(world.state.characters[cid].place))
    names = {pid: world.state.things[pid].name for pid in (before | shown) - after}
    def gone(pid: str, name: str) -> str:
        there = world.module.places.get(world.state.things[pid].at)
        where = there.name[0].lower() + there.name[1:] if there and there.name.startswith("The ") else there and there.name
        return f"{name} goes to {where}." if where else f"{name} has left."
    out = [gone(pid, name) for pid, name in sorted(names.items())
           if not any(name in line and any(g in line for g in GOING) for line in told)]
    return out + [f"{world.state.things[pid].name} arrives." for pid in sorted(after - before)
                  if world.state.things[pid].origin == "authored" and world.state.things[pid].name not in spoke]  # those called out of the crowd are not arrivals


def _own_page(world: World, cid: str, text: str) -> list[dict]:
    """What to show for "inventory" and the like: no model, no time, nothing changed. [] if it is not one."""
    page = overrides.opens(text)
    if not page:
        return []
    scene = actions.observe(world, cid)
    named = {actions.norm(n) for t in scene.items + scene.carried for n in (t.name, *t.aliases)}
    if set(actions.norm(text).split()) & named:  # there is a real map, journal or bag to hand: that is meant
        return []
    if page != "bag":
        return [{"open": page}]
    sheet = actions.sheet(world, cid)
    worn = [w["name"] for w in sheet["wearing"]]
    held = [t.name for t in scene.carried if not world.state.things[t.id].slot]
    lines = [f"You are carrying: {', '.join(held)}." if held else "You are carrying nothing."]
    lines += [f"Wearing: {', '.join(worn)}."] if worn else []
    lines += [f"Money: {sheet['purse']} {sheet['coin']}."] if sheet["purse"] is not None else []
    return [{"open": page}, {"notice": " ".join(lines)}]


async def play_turn(world: World, cid: str, **kwargs) -> AsyncIterator[dict]:
    """One turn, followed by a line for anyone who came or went while you stayed where you were."""
    if not kwargs.get("direct") and (shown := _own_page(world, cid, kwargs.get("text") or "")):
        for event in shown:
            yield event
        return
    if world.state.attack:
        key, there = world.state.attack, set(world.state.people_at(world.state.characters[cid].place))
        for event in [*ambush.settle(world, cid, kwargs.get("text") or "", kwargs.get("direct")), *rounds.caught(world, cid, key), *_departures(world, cid)]:
            yield event
        for note in _came_and_went(world, cid, there, there, []):
            yield {"notice": note}
        return
    if not kwargs.get("direct") and (after := ambush.chase(world, cid, kwargs.get("text") or "")):
        for event in after:
            yield event
        return
    told: set[str] = set()
    async for event in _told_turn(world, cid, **kwargs):
        if (news := event.get("notice", "")).startswith("Word reaches you:"):
            if news in told:
                continue
            told.add(news)
        yield event


async def _told_turn(world: World, cid: str, **kwargs) -> AsyncIterator[dict]:
    place = world.state.characters[cid].place
    before = set(world.state.people_at(place))
    stood, left = actions.whereabouts(world), []
    happened, minute, running = len(world.history()), world.state.minute, world.state.running
    demand = world.state.demands.get(cid)
    answered = False  # a turn that did anything at all, not one that was only refused
    heard, light, spoke = [], world.state.characters[cid].light, set()
    said, said_or_tried = "", False
    warned, asked_before = world.state.confirm.get(cid), world.state.asking.get(cid)
    burning = list(world.state.fires)  # what was alight before this turn gets on with burning after it
    async for event in _play_turn(world, cid, **kwargs):
        left += [event["notice"]] if "notice" in event else []
        said += event.get("t") or event.get("say") or ""
        answered = answered or "t" in event or "say" in event
        said_or_tried = True
        heard.append(event.get("say", ""))
        spoke.add(event.get("speaker", ""))
        yield event
    arrived_at = world.state.characters[cid].place
    for event in ambush.glimpse(world, cid):
        said += event.get("t", "")
        yield event
    if line := lying_here(world, cid, said, arrived_at != place):
        said += "\n\n" + line
        yield {"t": "\n\n" + line}
    found_there = set(world.state.people_at(arrived_at))  # who the reply itself could show
    word.said(world, cid, spoke, said)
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
    still = running and (world.state.running or {}).get("key") == running["key"]  # not ended during the turn
    if still and world.state.characters[cid].place == place:
        lingering = [e for e in world.history()[happened:] if e.type != "waited" and not e.data.get("urged")]
        lingering = lingering or ([True] if world.state.minute == minute else [])
    if answered and agency.under_way(world) and (short := minute + agency.BEAT - world.state.minute) > 0:
        world.commit(actions.Event(type="waited", character=cid, data={"minutes": short}))
    for line in _departures(world, cid):
        left.append(line["notice"])
        yield line
    turns_in = (world.state.running or {}).get("turns", 0)
    # nor do they break up round someone who is mid-conversation, though not for ever
    talking = any(e.type in ("spoke", "scene", "remembered") for e in world.history()[happened:])
    ending = talking and not actions.still_to_come(world)
    spent = turns_in >= (SCENE_TURNS * 3 if ending else SCENE_TURNS)  # events do not wait for ever
    if suspicion.awaited(world, cid):  # nobody counts the names while the player is still making up their mind (D-081)
        did = any(e.character == cid and e.type != "waited" for e in world.history()[happened:])
        lingering = [True]
        spent = actions.time_up(world) or world.state.minute > minute and not did  # they chose to wait
    if rounds.left(world, cid):  # it waits for them to pick
        lingering, spent = [True], actions.time_up(world)
    elif any(e.type == "took_turn" for e in world.history()[happened:]) and not world.state.attack:
        lingering = []  # that was the one it was all for
    away = world.state.running and not actions.attending(world, cid)  # then it goes by the clock
    settled = actions.scene_settled(world) or any(e.type == "voted" for e in world.history()[happened:])  # the answer a scene was waiting for has been given: it ends now
    if not world.state.attack and len(world.history()) > happened and (not lingering or spent or away or settled):  # otherwise waiting or leaving moves a scene on
        async for event in scene_turn(world, cid, kwargs["speaker"], kwargs.get("teller")):
            spoke.add(event.get("speaker", ""))
            yield event
    finished = world.module.rules.ends and any(world.module.happenings[k.split("@")[0]].final for k in world.state.over)
    if not finished and not world.state.attack:  # once the last scene is done nobody else goes about their business
        async for event in deeds_of_others(world, cid, kwargs["speaker"], kwargs.get("teller"), answered, happened,
                                           kwargs.get("interpreter")):
            spoke.add(event.get("speaker", ""))  # seen and heard already: they do not "arrive" after that
            yield event
    for line in needs.come_about(world, cid):
        yield {"notice": line}
    for line in [*needs.notice(world, cid), *leverage.notice(world, cid)]:
        yield {"notice": line}
    for line in _departures(world, cid):  # anyone who has just arrived and been sent on again
        left.append(line["notice"])
        yield line
    for note in actions.sounds(world, cid, stood):
        yield {"notice": note}
    if world.state.characters[cid].place == arrived_at and not world.state.attack:  # nobody has gone anywhere
        for note in _came_and_went(world, cid, before if arrived_at == place else found_there, found_there, left, spoke):
            yield {"notice": note}
    if arrived_at != place and world.state.characters[cid].place == arrived_at \
            and "sharp_eyes" in world.state.characters[cid].talents \
            and actions.overlooked(world, cid):
        yield {"notice": "Sharp eyes: something here is worth searching for."}
    for event in ambush.glimpse(world, cid):  # done just now, with them there
        said += event.get("t", "")
        yield event
    if line := lying_here(world, cid, said, False):  # killed in front of them, just now
        said += "\n\n" + line
        yield {"t": "\n\n" + line}
    if said:  # kept, so that what was spoken of can be acted on
        place = world.state.characters[cid].place
        world.commit(actions.Event(type="told", character=cid, data={"place": place, "text": said[:1500]}))
    if ending := actions.end_due(world):
        yield {"t": "\n\n" + ending}
    elif answered and (comes := ambush.comes(world, cid)):
        yield {"t": "\n\n" + comes}
        yield {"notice": "What do you do?"}


LYING = re.compile(r"(?i)\b(?:body|dead|lying|lies|corpse)\b")


def lying_here(world: World, cid: str, said: str, arrived: bool) -> str:
    """Whoever has been killed is not one more thing in a list: told in full the first time, and in a few words on each return."""
    here = world.state.characters[cid].place
    out = []
    for move in world.module.moves.values():
        if not move.kills or world.state.things[move.kills].at != here:
            continue
        for p in move.draws:
            name = world.state.things[p].name.split()[0]
            tells = lambda text: name in text and bool(LYING.search(text))
            if p not in world.state.gone or tells(said) or any(tells(line) for line in out):
                continue
            if not any(e.type == "told" and e.character == cid and e.data["place"] == here and tells(e.data["text"]) for e in world.history()):
                out += [i.description for i in actions.observe(world, cid).items if i.id == move.kills]
            elif arrived:
                out.append(f"{name}'s body is still lying here.")
    return "\n\n".join(out)


def back_again(world: World, cid: str, arrivals: list[actions.Exit]) -> str:
    """The short line for returning somewhere familiar. The side panel still lists everything."""
    s = actions.observe(world, cid)
    via = [v for a in arrivals for v in a.via]
    text = f"You head back to {s.place}{' via ' + ', '.join(via) if via else ''} ({actions.minutes(sum(a.minutes for a in arrivals))})."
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
    prompt = "FACTS:\n" + "\n".join(f"- {actions.briefed([f])}" for f in facts)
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
        yield {"t": actions.printed(facts)}  # the facts still reach the player


async def close_up(world: World, cid: str, target: str, judge: LLMClient) -> AsyncIterator[dict]:
    """A look at one thing, in the town's own words."""
    try:
        try:
            thing = actions.examine(world, cid, target)
        except actions.NotHere:  # looking for something not in plain view is a search
            craft.still_sewn(world, cid, target)
            _, notes = actions.look_round(world, cid)
            for note in notes:
                yield {"notice": note}
            found = await find(world, cid, target, judge)
            if found is None:
                raise
            thing = actions.examine(world, cid, found)
    except actions.ActionError as e:
        yield {"notice": str(e)}
        return
    text, notes = actions.look_at(world, cid, thing)
    if shown := overrides.reading(world, cid, thing.id) if thing.id in {t.id for t in actions.observe(world, cid).carried} else "":
        text = f"{text.replace(actions.NOTHING_MORE, '').rstrip()}\n{shown}"
    yield {"t": text}
    if actions.attending(world, cid):  # at a gathering everybody sees what you look at; otherwise it is only yours to know
        actions.record(world, text)
    for note in notes:
        yield {"notice": note}

