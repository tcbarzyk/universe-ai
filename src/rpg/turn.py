"""One player turn: free text -> interpreter -> validated actions -> narrator.

The interpreter only *chooses* actions; `rpg.actions` decides whether they happen.
The narrator only receives the facts and the Scene, never private module data.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, agency, check, deeds as wrongs, improv, npc, sway
from .save import World

MAX_STEPS = 4
SCENE_TURNS = 2  # how often the player can speak or act before a scene moves on anyway
FIND_SCHEMA = {
    "type": "object",
    "properties": {"listed": {"type": "string"}, "plausible": {"type": "boolean"},
                   "name": {"type": "string"}, "description": {"type": "string"}},
    "required": ["listed", "plausible", "name", "description"],
}

FIND = """A player in {setting} reaches for something by a name the game doesn't recognise.

FIRST: are they referring to one of the LISTED things, using another word for it or naming a part of it \
(a shorter or different word, a synonym, or a part of it)? If so, put its exact listed name in "listed" and set \
plausible to false. Otherwise leave "listed" empty.

OTHERWISE decide whether an ordinary example of it would plausibly be lying around at this place, free for anyone, and
small enough to carry. Yes: loose natural bits, scraps and ordinary litter typical of this kind of place. No: money, valuables, weapons, keys, documents,
food or tools that belong to someone, animals, people, large fixtures, anything magical or important to a story,
and anything that would not be found at such a place.

Place: {place}. {description}
LISTED things here:{listed}
Player wants: {target}

A new thing must be exactly the kind of thing they asked for, never a substitute.

Reply as JSON. If plausible, give a short lowercase name (an adjective and a noun) and a one-sentence
description. If not, set plausible to false and leave the others empty."""

MEET_SCHEMA = {
    "type": "object",
    "properties": {"listed": {"type": "string"}, "plausible": {"type": "boolean"}, "name": {"type": "string"},
                   "description": {"type": "string"}, "want": {"type": "string"}, "private": {"type": "string"},
                   "knows": {"type": "array", "items": {"type": "string"}},
                   "background": {"type": "string"}, "temperament": {"type": "string"}, "voice": {"type": "string"},
                   "lines": {"type": "array", "items": {"type": "string"}}},
    "required": ["listed", "plausible", "name", "description", "want", "private", "knows",
                 "background", "temperament", "voice", "lines"],
}

MEET = """A player wants to speak to someone in {setting}.

FIRST: did the player name one of the LISTED people, or a role that only that person has (such as {roles})? \
A general word such as woman, man, child, worker or stranger is NOT a listed person: leave \"listed\" empty. \
If it is a listed person, put that exact name in \"listed\".
OTHERWISE decide whether such a person could plausibly be among the crowd here. No one of high importance \
and no one who would not be there. If plausible, invent an ordinary individual.

Place: {place}. Crowd: {crowd}
LISTED people here: {listed}
Troubles here: {threads}
Player wants to speak to: {target}

Reply as JSON. name: a plain name that fits the setting (not one already listed). description: one \
sentence of appearance and what they are doing. want: an everyday want. private: a small personal worry. \
knows: two short things they know or believe, at least one touching one of the troubles here from their own life. \
background: two plain sentences of their past: where they were born or come from (a real-sounding \
place), family, and how they ended up here. temperament: one sentence on how they carry themselves and treat strangers (be specific: gruff, nervous, \
chatty, sly, tired, proud). voice: one sentence on how they talk (short, plain, everyday words, never poetic; habits), suited to their \
trade and unlike the other people listed. lines: two short example lines in that voice."""

KEEP_DETAILS = 8  # most recent close-up details per thing fed back to the model

CLOSEUP = """You describe one thing up close in a text adventure, second person, present tense, 3 to 5 sentences.
Answer what the player actually asked. Add new, specific, grounded sensory detail about THIS thing only: material, \
wear, marks, smell, how it was made, what it suggests. {look}
Rules: stay consistent with KNOWN details and do not repeat them back. Do not describe the rest of the scene. \
Do not introduce any new person, creature or object that could be picked up or talked to. Nobody speaks. \
The player has not moved or touched anything: describe only what can be perceived from where they stand (no touching, entering or wading). \
Nothing happens or changes. If the player cannot tell something just by looking, say so."""

VERBS = ["move", "take", "drop", "examine", "look", "wait", "talk", "attempt", "treat", "search", "trade", "change", "give", "break", "hit", "yield", "plead", "flee", "follow", "other"]

SCHEMA = {
    "type": "object",
    "properties": {"actions": {"type": "array", "items": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": VERBS},
                       "target": {"type": "string"}, "minutes": {"type": "integer"}, "until": {"type": "string"}, "to": {"type": "string"},
                       "uses": {"type": "string"}, "thrown": {"type": "boolean"},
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
- trade: ONLY when the player clearly accepts a listed Offer here ("I accept", "deal", "I'll do it", "I'll take that, \
for your price"); target = the thing offered. Asking about an offer or whether something is possible is talk, \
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


OUTCOME = {
    "full success": "It goes very well: cleanly, with room to spare.",
    "success": "You manage it.",
    "failure with a cost": "It does not work, and something small goes wrong: a delay, a stumble, a scrape. Nothing is lost, broken or found.",
    "bad failure": "It goes badly wrong: describe a real setback, but nobody is killed and nothing is destroyed.",
}


def roll_line(r: dict) -> str:
    skill = f" + {r['skill']} {r['skill_value']}" if r["skill"] else ""
    hurt = f" - {abs(r['modifier'])} wounds" if r.get("modifier", 0) < 0 else ""
    return (f"Roll: {r['dice'][0]} + {r['dice'][1]} + {r['ability']} {r['ability_value']}{skill}{hurt} = {r['total']} "
            f"vs {r['target']} ({r['difficulty']}): {r['tier']}.")


def _roles(world: World) -> str:
    """Examples of role words, taken from the module's own people."""
    words = [f'"the {p.aliases[0]}"' for p in world.module.people.values() if p.aliases][:2]
    return " or ".join(words) or '"the keeper"'


def _detailed(things) -> str:
    return "".join(f"\n  * {t.name}: {t.description}" for t in things) or " none"


def _names(things) -> str:
    return ", ".join(t.name for t in things) or "none"


async def interpret(client: LLMClient, scene: actions.Scene, text: str, partner: str = "nobody",
                    rules=None, deeds: list[str] = [], demand: str = "nobody") -> list[dict]:
    prompt = INTERPRET.format(abilities=", ".join(rules.abilities) if rules else "", skills=", ".join(rules.skills) if rules else "",
                              difficulties=", ".join(rules.difficulties) if rules else "", exits=", ".join(e.name + (f" (also called: {', '.join(e.aliases)})" if e.aliases else "")
                                              for e in scene.exits), people=_names(scene.people), crowd=scene.crowd or "none",
                              items=_names(scene.items), carried=_names(scene.carried), offers="; ".join(f"{o['person']} will give {o['item']} for {o['price']}" for o in scene.offers) or "none",
                              partner=partner, text=text, deeds="; ".join(deeds) or "none", demand=demand)
    resp = await client.complete(prompt, schema=SCHEMA, max_tokens=300)
    found = resp.parsed.get("actions", []) if isinstance(resp.parsed, dict) else []
    return [a for a in found if isinstance(a, dict) and a.get("action") in VERBS][:MAX_STEPS]


async def find(world: World, cid: str, target: str, judge: LLMClient) -> str | None:
    """Resolve an unrecognised name: an existing thing under another word, or a new everyday one.

    Returns its id, or None if there's nothing to find."""
    scene = actions.observe(world, cid)
    if actions.hides(world, cid, target):
        return None  # something authored is hidden here under that name: not ours to make up
    try:
        resp = await judge.complete(
            FIND.format(setting=world.module.setting.description, place=scene.place, description=scene.description, target=target,
                        listed=_detailed(scene.people + scene.items + scene.carried)),
            schema=FIND_SCHEMA, max_tokens=200)
        p = resp.parsed
        if isinstance(p, dict) and str(p.get("listed", "")).strip():
            try:
                return actions.match(str(p["listed"]), scene.people + scene.items + scene.carried, "thing").id
            except actions.NotHere:
                pass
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


async def find_person(world: World, cid: str, target: str, judge: LLMClient) -> str:
    """Who is being addressed. Falls back to the current partner, or the only person here."""
    scene = actions.observe(world, cid)
    people = scene.people
    vague = target.strip().lower() in ("", "them", "him", "her", "someone", "anyone")
    if not people and (vague or not scene.crowd):
        raise actions.ActionError("There's nobody here to talk to.")
    partner = world.state.characters[cid].talking_to
    if vague:
        for p in people:
            if p.id == partner:
                return p.id
        if len(people) == 1:
            return people[0].id
        raise actions.ActionError(f"Who do you mean: {', '.join(p.name for p in people)}?")
    # "a soldier" or "the other guard" asks for someone from the crowd, even where a named person answers to that word
    if scene.crowd and (some := re.match(r"(?:the )?(a|an|another|other|some|any|one of the) (.+)", target.strip(), re.I)):
        article, wanted = some.group(1).lower(), some.group(2)
        if article not in ("another", "other"):
            try:  # someone already called out of this crowd
                return actions.match(wanted, [p for p in people if world.state.things[p.id].origin != "authored"],
                                     "person").id
            except actions.ActionError:
                pass
        return await meet(world, cid, wanted, judge, anyone=True)
    try:
        return actions.match(target, people, "person").id
    except actions.NotHere:
        if not scene.crowd:
            raise
        return await meet(world, cid, target, judge)


async def meet(world: World, cid: str, target: str, judge: LLMClient, anyone: bool = False) -> str:
    """Pick someone out of the crowd and make them a real, lasting person."""
    scene = actions.observe(world, cid)
    nobody = actions.ActionError(f"You don't see anyone like '{target}' here.")
    # "the miller" or "Piers" means that particular person, never a stand-in from the crowd
    elsewhere = []
    for pid, p_ in world.state.things.items():
        if p_.kind == "person":
            elsewhere.append(actions.Thing(pid, p_.name, p_.description, tuple(p_.aliases)))
    try:
        if not anyone:
            raise actions.ActionError(f"{actions.match(target, elsewhere, 'person').name} isn't here.")
    except actions.NotHere:
        pass
    if target.lower().split()[-1:] and target.lower().split()[-1] in world.module.setting.never_in_crowds:
        raise nobody
    try:
        resp = await judge.complete(
            MEET.format(setting=world.module.setting.description, roles=_roles(world), place=scene.place, crowd=scene.crowd, listed=_names(scene.people),
                        threads=" ".join(world.module.threads) or "none", target=target),
            schema=MEET_SCHEMA, max_tokens=800)  # a whole person; 350 cut it off mid-reply
        p = resp.parsed
        if str(p.get("listed", "")).strip():
            try:
                return actions.match(str(p["listed"]), scene.people, "person").id
            except actions.NotHere:
                pass
        if p.get("plausible") is not True:
            raise nobody
        words = [w for w in target.lower().split() if w not in ("a", "an", "the", "some")]
        return actions.add_person(world, cid, {
            "name": str(p["name"]).strip()[:40], "description": str(p["description"]).strip()[:300],
            "want": str(p.get("want", ""))[:200], "private": str(p.get("private", ""))[:200],
            "knows": [str(k)[:200] for k in p.get("knows", [])][:3],
            "background": str(p.get("background", ""))[:400], "temperament": str(p.get("temperament", ""))[:200], "voice": str(p.get("voice", ""))[:200],
            "lines": [str(k)[:160] for k in p.get("lines", [])][:3],
            "aliases": [" ".join(words)]})  # so "the onion seller" finds them again
    except actions.ActionError:
        raise
    except Exception as e:  # model down or bad output: not the same as there being no such person
        raise actions.ActionError(f"Nobody answered; try again. ({type(e).__name__})") from None


def pass_time(world: World, cid: str, minutes: int) -> tuple[int, list[str]]:
    """Wait, while others get on with what they meant to do. Returns (minutes waited, what you hear of)."""
    s, goal, notices, morning = world.state, world.module.goal, [], None
    if goal and s.ending is None:  # no single wait skips the last day
        morning = (goal.deadline_day - 1) * 24 * 60 + 8 * 60
        if s.minute < morning < s.minute + minutes:
            minutes = morning - s.minute
        else:
            morning = None
    waited = 0
    while waited < minutes:
        here = world.state.characters[cid].place
        when, seen = agency.next_due(world, here)
        step = minutes - waited if when is None else min(minutes - waited, when - world.state.minute)
        got = actions.wait(world, cid, step)
        waited += got
        if got < step or seen and waited < minutes:  # something is about to happen in front of you
            notices.append("You stop waiting: something is happening." if got < step else
                           "You stop waiting: someone is coming this way.")
            break
        if waited < minutes:
            wrongs.lost_things(world)
            notices += [f"Word reaches you: {world.module.moves[k].news}" for k, done in sway.moves_due(world) if done]
            sway.act_due(world)
            agency.run_against_you(world)
            if agency.release(world, cid):
                notices.append("The hatch is opened. You are free to go.")
                break
    if morning and world.state.minute == morning:  # only if nothing stopped the wait first
        notices.append(f"The day of {goal.deadline} has come. There is still time to act.")
    return waited, notices


FIRE = re.compile(r"(?i)\b(on fire|set fire|alight|burn|ignite|torch)\b")

BODY = {"fist", "fists", "hand", "hands", "foot", "feet", "head", "knee", "elbow", "shoulder", "boot", "boots",
        "teeth", "finger", "fingers", "arm", "leg", "palm"}


def _lacking(world: World, cid: str, step: dict) -> str:
    """A thing the action is done with that is neither carried nor here, else empty."""
    wanted = str(step.get("uses") or "").strip()
    if not wanted:
        return ""
    scene = actions.observe(world, cid)
    try:
        actions.match(wanted, scene.items + scene.carried, "thing")
    except actions.NotHere:
        return wanted
    except actions.ActionError:
        pass  # more than one would do
    return ""


def _would_take(world: World, cid: str) -> str:
    """Someone beside you with the power to take you in, when you are wanted for something."""
    wanted = world.state.standing.get(cid, 0) >= agency.KNOWN_FOR or any(
        p["do"] in agency.AGAINST_YOU and p["target"] == cid for p in world.state.plans)
    force = agency.with_power(world, "detain")
    here = world.state.characters[cid].place
    return force if wanted and force and world.state.things[force].at == here else ""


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


def _demander(world: World, cid: str) -> str:
    demand = dict(world.state.demands.get(cid) or {})
    return world.state.things[demand["by"]].name if demand else "nobody"


def _on_the_road(world: World, who: str) -> str:
    """The person of that name, if they have just set off and are not yet anywhere."""
    s = world.state
    people = [actions.Thing(p["who"], s.things[p["who"]].name, "", tuple(s.things[p["who"]].aliases))
              for p in s.plans if not s.things[p["who"]].at and p["who"] not in s.gone]
    try:
        return actions.match(who, people, "person").id
    except actions.ActionError:
        return ""


async def _person_or_thing(world: World, cid: str, target: str, judge: LLMClient) -> tuple[str, str]:
    """("hit", person id) or ("break", thing) for whatever is being struck at."""
    scene = actions.observe(world, cid)
    try:
        actions.match(target, scene.items + scene.carried, "thing")
        return "break", target
    except actions.NotHere:
        pass
    except actions.ActionError:
        return "break", target  # more than one thing: let breaking ask which
    try:
        return "hit", await find_person(world, cid, target, judge)
    except actions.ActionError:
        if found := await find(world, cid, target, judge):  # a thing under another name
            return "break", found
        raise


def _whereabouts(world: World, cid: str, who: str) -> str:
    """The place a person is in, or is on their way to."""
    s = world.state
    people = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in s.things.items() if e.kind == "person"]
    pid = actions.match(who, people, "person").id
    heading = next((p["at"] for p in s.plans if p["who"] == pid and p.get("at")), "") or s.things[pid].at
    if not heading or heading == s.characters[cid].place:
        raise actions.ActionError(f"{s.things[pid].name} is right here." if heading else
                                  f"You can't tell where {s.things[pid].name} has gone.")
    return world.module.places[heading].name


async def perform(world: World, cid: str, steps: list[dict],
                  judge: LLMClient, wronged: list | None = None, text: str = "") -> tuple[list[str], list[str], list[str], str | None, list[actions.Exit]]:
    """Run steps in order, stopping at the first impossible one.

    Returns (facts for the narrator, notices for the player, noteworthy deeds that were
    witnessed, person id to talk to, places arrived at). Talking ends the chain.
    """
    facts, notices, deeds, talk_to, arrivals = [], [], [], None, []
    authored: list[str] = []
    wronged = [] if wronged is None else wronged
    name = world.state.characters[cid].name
    for step in steps:
        verb, target = step["action"], str(step.get("target") or "")
        if verb in ("break", "hit") and FIRE.search(text):
            verb = "other"
        try:
            if verb == "hit":  # "hit the straw man": if it is a thing and not somebody, that is breaking it
                verb, target = await _person_or_thing(world, cid, target, judge)
            if verb == "move":
                if actions.is_here(world, cid, target):
                    continue  # "wait at the mill" while standing in it: not a trip
                if cid in world.state.held_until or cid in world.state.demands:
                    locked = cid in world.state.held_until
                    got, ran = agency.slip_away(world, cid, "break out" if locked else "run for it",
                                                "hard" if locked else "routine")
                    notices.append(roll_line(got))
                    if not ran:
                        if locked:
                            notices.append("The way out holds. You are still shut in.")
                        else:
                            notices.append(agency.detain(world, cid, world.state.demands[cid]["by"]))
                        break
                    notices.append("You are out, and wanted." if locked else "You get clear, and are now wanted.")
                dest = actions.move(world, cid, target)
                for text, got, hurt in dest.mishaps:
                    notices.append(f"Hazard: {text}. " + roll_line(got))
                    notices += hurt
                    facts.append(f"On the way, {text}. Result: {got['tier']}. {OUTCOME[got['tier']]}"
                                 + (f" You are hurt: {hurt[0]}" if hurt else ""))
                if dest.stopped:
                    facts.append(f"You never reach {dest.name}.")
                    break
                facts.append(f"You walk to {dest.name} ({dest.minutes} minutes)"
                             + (f", going by way of {', '.join(dest.via)}." if dest.via else "."))
                arrivals.append(dest)
            elif verb == "take":
                if not re.match(r"(?i)(a |an |some )?(handful|piece|bit|chunk|part|sample) ", target):
                    target = await reach_for(world, cid, target, judge)
                try:
                    said, reactions = await wrongs.take(world, cid, target, judge)
                    facts.append(said)
                    wronged += reactions
                except actions.ActionError as e:  # not simply lying there: see what it would take
                    got = await improv.perform(world, cid, text or f"take {target}", step, judge)
                    if got is None:
                        raise e
                    facts += got.facts
                    notices += got.notices
                    wronged += got.reactions
            elif verb == "break":
                here_now = actions.observe(world, cid)
                try:
                    actions.match(target, here_now.items + here_now.carried, "thing")
                except actions.NotHere:  # an everyday thing nobody listed: a stool, a jug
                    target = await find(world, cid, target, judge) or target
                said, reactions, got = await wrongs.smash(world, cid, target, judge, str(step.get("uses") or ""))
                notices += [roll_line(got)] if got else []
                facts.append(said)
                wronged += reactions
            elif verb == "give":
                said, who, how = await wrongs.give(world, cid, target, str(step.get("to") or ""), judge)
                facts.append(said)
                if world.state.demands.get(cid, {}).get("by") == who and "better" in said:
                    world.commit(actions.Event(type="settled", character=cid, data={}))
                    notices.append(f"{world.state.things[who].name} takes it, and lets the matter drop.")
                if "think" in said:
                    name_ = world.state.things[who].name
                    notices.append(f"{name_} thinks {'better' if 'better' in said else 'worse'} of you.")
                wronged.append((who, f"given:{how}"))
            elif verb == "hit":
                pid = target  # already resolved above
                using = str(step.get("uses") or "")
                if (lacking := _lacking(world, cid, step)) and lacking.lower().split()[-1] not in BODY:
                    notices.append(f"You have no {lacking}.")
                    break
                said, reactions, got, hurts = wrongs.strike(world, cid, pid, using, bool(step.get("thrown")))
                notices += [roll_line(got), *hurts]
                facts.append(said)
                wronged += reactions
            elif verb == "drop":
                left = actions.drop(world, cid, target)
                facts.append(f"You put down the {left.name}.")
                actions.witness(world, cid, f"{name} put down the {left.name}.")
            elif verb == "examine":
                t = actions.examine(world, cid, target)
                facts.append(f"You look closely at {t.name}: {t.description}")
                notices += actions.study(world, cid, t.id)
            elif verb == "wait":
                who = str(step.get("target") or "").strip()
                until = actions.minutes_until(world, f"{step.get('until') or ''} {who}")  # a clock time beats a guess
                if until is None and who:
                    name_, minutes, where = actions.wait_for(world, cid, who)
                    ending = f"{name_} is free now; {name_} is at {where}."
                else:
                    minutes = until or step.get("minutes")
                    minutes = minutes if isinstance(minutes, int) and minutes > 0 else 60
                    minutes = min(minutes, actions.MAX_WAIT)
                    minutes, heard = pass_time(world, cid, minutes)
                    notices += heard
                    ending = ""
                scene = actions.observe(world, cid)
                here = ", ".join(p.name for p in scene.people) or "nobody you know"
                facts.append(f"You wait, without moving from where you are, for {minutes // 60} hours and {minutes % 60} "
                             f"minutes. It is now {scene.time}. Here now: {here}. {ending}")
                if actions.rest(world, cid, minutes):
                    notices.append(f"Rested: you are now {actions.condition(world, cid)['name'].lower()}.")
                    facts.append("The rest does you good.")
            elif verb == "search":
                got, found = actions.search(world, cid, str(step.get("skill") or ""))
                notices.append(roll_line(got))
                for f in found:
                    notices += actions.study(world, cid, f.id)
                facts.append("You search carefully. " + (f"You find: {', '.join(f.name for f in found)}." if found
                                                          else "You find nothing you had not already seen."))
            elif verb == "trade":
                got, who, paid = actions.trade(world, cid, target)
                facts.append(f"You agree with {who}: you give {paid}, and you are handed the {got.name}. It is: {got.description}")
                actions.witness(world, cid, f"{name} traded with {who} for the {got.name}.")
            elif verb == "change":
                before = world.state.characters[cid].wound
                got, happened = actions.change(world, cid, target)
                notices.append(roll_line(got))
                if got["harm"]:
                    notices += actions.harm(world, cid, got["harm"])
                authored.append(happened)  # said in the author's words: a narrator must not decide what was changed
                outcome = "It worked." if got["tier"] in actions.rules.TIERS[2:] else "It came to nothing."
                deed = f"{name} tried to {target}. {outcome}"
                if actions.witness(world, cid, deed):
                    deeds.append(deed)
            elif verb == "treat":
                got, healed = actions.treat(world, cid)
                notices.append(roll_line(got))
                facts.append("You tend your wounds. " + ("They are easier for it." if healed else "It does little good."))
            elif verb == "flee":
                held = cid in world.state.held_until
                if not held and cid not in world.state.demands:
                    notices.append("Nothing is holding you. Just say where you want to go.")
                    break
                got, ran = agency.slip_away(world, cid, "break out" if held else "run for it",
                                            "hard" if held else "routine")
                notices.append(roll_line(got))
                if not ran:
                    notices.append("The way out holds. You are still shut in." if held else
                                   agency.detain(world, cid, world.state.demands[cid]["by"]))
                    break
                exits = actions.observe(world, cid).exits
                wanted = next((e for e in exits if target and target.lower() in e.name.lower()), exits[0])
                dest = actions.move(world, cid, wanted.name)
                arrivals.append(dest)
                facts.append(f"You {'break out' if held else 'run for it'} and get clear, to {dest.name}. "
                             "You are now wanted.")
            elif verb == "follow":
                runner = _on_the_road(world, target)
                if runner:  # just gone: you may catch them up
                    got = actions.attempt(world, cid, "catch up with them", "Nimble", "", "routine", "none")
                    notices.append(roll_line(got))
                    if got["tier"] in actions.rules.TIERS[2:]:
                        world.commit(actions.Event(type="overtaken", character=cid, data={
                            "who": runner, "at": world.state.characters[cid].place,
                            "until": world.state.minute + 15}))
                        facts.append(f"You catch {world.state.things[runner].name} up before they are out of reach.")
                        continue
                dest = actions.move(world, cid, _whereabouts(world, cid, target))
                arrivals.append(dest)
                facts.append(f"You go after them, to {dest.name}.")
            elif verb == "yield":
                by = world.state.demands.get(cid, {}).get("by") or _would_take(world, cid)
                if not by:
                    notices.append("There is nobody here who has come for you.")
                    break
                notices.append(agency.detain(world, cid, by))
                break
            elif verb == "plead":
                who = world.state.demands.get(cid, {}).get("by") or await find_person(world, cid, target, judge)
                if cid not in world.state.demands and not any(
                        p["who"] == who and p.get("target") == cid for p in world.state.plans):
                    talk_to = who  # nothing to talk them out of: it is just talk
                    break
                got, won = agency.plead(world, cid, who)
                notices.append(roll_line(got))
                who_name = world.state.things[who].name
                facts.append(f"You plead with {who_name}. " + ("They let it go." if won else "They are unmoved."))
                wronged.append((who, "relent" if won else "refuse"))
            elif verb == "look":
                facts.append("You look around.")
            elif verb == "talk":
                talk_to = await find_person(world, cid, target, judge)
                break
            elif verb in ("attempt", "other") and (
                    got := await improv.perform(world, cid, text or target, step, judge)) is not None:
                facts += got.facts
                notices += got.notices
                wronged += got.reactions
                if got.seen and not got.reactions:
                    deeds.append(got.seen)
                if not got.facts:
                    break  # it could not be done, so nothing that was to follow it happens either
            # only reached when the model gave nothing usable: roll if it was risky, and claim no change
            elif verb == "attempt" and world.module.rules.abilities:
                got = actions.attempt(world, cid, target, str(step.get("ability") or ""),
                                      str(step.get("skill") or ""), str(step.get("difficulty") or ""),
                                      str(step.get("danger") or "none"))
                notices.append(roll_line(got))  # the numbers are shown for now (D-018)
                hurt = actions.harm(world, cid, got["harm"]) if got["harm"] else []
                notices += hurt
                facts.append(f"You attempt this: {target}. Result: {got['tier']}. {OUTCOME[got['tier']]}"
                             + (f" You are hurt in the attempt: {hurt[0]}" if hurt else "")
                             + " Nothing is picked up, broken, opened or handed over by this: do not say that it is.")
                deed = f"{name} tried this: {target}."
                if actions.witness(world, cid, deed):
                    deeds.append(deed)
            else:
                facts.append(f"You try this: {target or 'something'}. Nothing in the world changes.")
                deed = f"{name} did this: {target or 'something odd'}."
                if actions.witness(world, cid, deed):
                    deeds.append(deed)
        except actions.ActionError as e:
            notices.append(str(e))
            break
    return facts, notices, deeds, talk_to, arrivals, authored


async def _play_turn(world: World, cid: str, *, interpreter: LLMClient, narrator: LLMClient,
                    speaker: LLMClient, text: str = "", direct: dict | None = None,
                    teller: LLMClient | None = None) -> AsyncIterator[dict]:
    """Yields {"notice"}, {"t"} narration chunks, and {"speaker"} followed by {"say"} chunks.

    `direct` (a panel click) skips the interpreter."""
    if world.state.characters[cid].dead:
        yield {"notice": f"{world.state.characters[cid].name} is dead. Begin again with a new character."}
        return
    heard_before = {c.id for c in world.state.held(cid, "claim")}
    if direct is not None:
        steps = [direct] if direct.get("action") in VERBS else []
    else:
        try:
            scene = actions.observe(world, cid)
            partner = world.state.characters[cid].talking_to or world.state.aimed.get(cid)
            steps = await interpret(interpreter, scene, text,
                                    next((p.name for p in scene.people if p.id == partner), "nobody"),
                                    world.module.rules, actions.deeds_here(world, cid),
                                    _demander(world, cid))
        except Exception as e:  # model down or bad output: say so, change nothing
            yield {"notice": f"Couldn't interpret that ({type(e).__name__}: {e})"}
            return
    if said_to := _addressed(world, cid, text):
        steps = [s for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
            {"action": "talk", "target": said_to}]
    if not steps:
        yield {"notice": "I couldn't tell what you meant to do."}
        return

    if len(steps) == 1:
        step = steps[0]
        if step["action"] == "look" and str(step.get("target") or "").strip():
            step = {**step, "action": "examine"}
        if step["action"] == "examine":
            said = ""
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
    wronged: list = []
    facts, notices, deeds, talk_to, arrivals, authored = await perform(world, cid, steps, interpreter, wronged,
                                                                      text if len(steps) == 1 else "")
    for n in notices:
        yield {"notice": n}
    for line in authored:
        yield {"t": line}
    if not facts and not notices and not talk_to and not authored:
        yield {"notice": "You are already here."}
        return
    happened = (f"said: \"{text}\". " if text else "") + " ".join(facts)
    full = any(step["action"] == "look" for step in steps) or any(a.first_visit for a in arrivals)
    if facts and arrivals and not full and all(step["action"] == "move" for step in steps):
        yield {"t": back_again(world, cid, arrivals)}  # been here before: a short line, no model call
    elif facts:
        async for ev in narrate(world, cid, facts, narrator, full):
            yield ev
    for pid, act in wronged[:3]:  # those it touches speak up
        if act == "ignore":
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
        yield {"notice": note}
    if stage is None:
        return
    now = world.module.happenings[hid].stages[stage]
    yield {"t": "\n\n" + now.text}
    actions.record(world, now.text)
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
    for pid in await npc.who_answers(world, cid, f'"{text}"', judge):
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
            yield {"t": "\n\n" + move.seen} if move.at == here else {"notice": f"Word reaches you: {move.news}"}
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


async def play_turn(world: World, cid: str, **kwargs) -> AsyncIterator[dict]:
    """One turn, followed by a line for anyone who came or went while you stayed where you were."""
    place = world.state.characters[cid].place
    before = set(world.state.people_at(place))
    happened, minute, running = len(world.history()), world.state.minute, world.state.running
    demand = world.state.demands.get(cid)
    answered = False  # a turn that did anything at all, not one that was only refused
    async for event in _play_turn(world, cid, **kwargs):
        answered = answered or "t" in event or "say" in event
        yield event
    if demand and world.state.demands.get(cid) == demand and answered:
        if demand.get("warned"):  # no answer that served, twice over: they take you
            yield {"notice": agency.detain(world, cid, demand["by"])}
        else:
            world.commit(actions.Event(type="warned", character=cid, data={}))
            yield {"notice": f"{world.state.things[demand['by']].name} will not ask again."}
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
    for line in _departures(world, cid):  # anyone who has just arrived and been sent on again
        yield line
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
    known = list(dict.fromkeys([thing.description, *facts, *world.state.details(thing.id)[-KEEP_DETAILS:]]))
    prompt = (f"PLAYER IS AT: {actions.observe(world, cid).place}\nTHING: {thing.name}\nKNOWN:\n" + "\n".join(f"- {k}" for k in known)
              + f"\n\nPLAYER ASKED: {asked or 'look closely at ' + thing.name}")
    for note in actions.study(world, cid, thing.id):
        yield {"notice": note}
    item = world.module.items.get(thing.id)
    changed = any(s.item == thing.id and actions.stake_state(world, k) in s.looks for k, s in world.module.stakes.items())
    if changed or item and "{days_left}" in item.description:  # it changes by the day: never embroidered or remembered
        yield {"t": thing.description}
        return
    # A first look gets what the author wrote; the narrator only adds to it on later looks, and is told not to repeat it
    known_thing = world.state.things.get(thing.id)  # None for the place itself, described on arrival
    if known_thing and known_thing.origin == "authored" and not world.state.details(thing.id):
        actions.add_detail(world, cid, thing.id, thing.description)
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
