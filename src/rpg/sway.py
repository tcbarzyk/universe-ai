"""Changing minds: what someone believes, how they feel about others, and what they then mean to do.

A model only *reads* the player's words. Code weighs them, rolls, and records what changed; the person's reply is
then made to match. What they mean to do is carried out later, whether or not the player is there to see it.
"""

from __future__ import annotations

import random

from orchestrator.llm import LLMClient

from . import actions, agency, needs
from .save import World
from .world import Event

ACTS = ("confront", "tell", "shun")
FITS = {"contradicts": -4, "unknown": 0, "supports": 2}
SUITS = {"hurts": -2, "neutral": 0, "helps": 2}
BELIEVES, UNSURE = 10, 7  # totals needed
DELAY = 60  # minutes before someone gets round to what they mean to do
STAY = 30  # minutes they stay where it took them
PASS_ON, PASS_DELAY = 0.5, 240  # how often, and how soon, something believed is mentioned to someone close

SCHEMA = {
    "type": "object",
    "properties": {
        "trying": {"type": "boolean"}, "claim": {"type": "string"}, "about": {"type": "string"},
        "harms": {"type": "boolean"}, "threat": {"type": "boolean"},
        "act": {"type": "string", "enum": ["none", *ACTS]}, "target": {"type": "string"},
        "fits": {"type": "string", "enum": list(FITS)}, "suits": {"type": "string", "enum": list(SUITS)},
        "same_as": {"type": "string"}, "corrects": {"type": "boolean"},
        "proof": {"type": "array", "items": {"type": "integer"}}, "matter": {"type": "string"}, "blames": {"type": "string"}},
    "required": ["trying", "claim", "about", "harms", "threat", "act", "target", "fits", "suits", "same_as",
                 "corrects", "proof", "matter", "blames"],
}

READ = """A player in a story says something to {listener}. Work out whether their LATEST line is trying to change \
what {listener} believes, how {listener} feels about someone, or what {listener} will do. A plain question, a greeting, \
small talk or asking to hear something is NOT trying. A hint that names no particular \
deed ("I know your secret") asserts nothing: leave claim and matter empty. Never fill in what was left unsaid from \
what {listener} privately knows; use that only to judge fits. Asking whether {listener} has heard or seen something is a \
question, not a claim, even when it names a person and a deed.

What {listener} knows and believes:
{knows}
What {listener} wants: {want}
What {listener} hides: {private}
Already put to {listener} before:
{before}
What the player has found out for themselves:
{found}
People (use these exact names; in brackets, other things each is called): {people}
Matters that would move people:
{matters}

The conversation so far (use it to work out who "he", "she", "him" or "there" mean):
{talk}

The player's latest line: "{said}"

Reply as JSON. Keep what is so apart from what to do about it.
trying: true or false.
claim: a statement about the world that they want {listener} to accept, as one plain sentence naming people. It is \
never a request or a "should". "" if their latest line states nothing.
about: the one person the claim or request is chiefly about, other than the player ("" if nobody).
harms: true if it reflects badly on that person or turns {listener} against them.
threat: true if they back it with a threat.
act: what they ask {listener} to do to someone: confront (go and have it out with them), tell (take the news to \
them), shun (have nothing more to do with them), or none.
target: whom that is to be done to ("" if none). For "tell", the person to be told.
fits: does the claim square with what {listener} knows: supports, contradicts, or unknown.
suits: would accepting it help what {listener} wants or hides, hurt it, or neither.
same_as: the number of an item already put to them, if the claim is that same one again, else "".
corrects: true if they are taking back or putting right who or what they meant a moment ago.
proof: the numbers of the things the player has found out that back the claim up ([] if none do).
matter: the name of the matter above that the claim asserts, else "".
blames: if they say that someone else, not the player, did something, that person's name, else ""."""


ASSERTS = """A player in a story said this:
{said}

Does it actually state or clearly imply the following? Asking for information does not imply it, but a leading or \
accusing question, one that already takes it to be so, does.
"{claim}"

Reply as JSON: asserts is true or false."""
ASSERTS_SCHEMA = {"type": "object", "properties": {"asserts": {"type": "boolean"}}, "required": ["asserts"]}


async def _only_asked(judge: LLMClient, talk: str, said: str, claim: str) -> bool:
    """Whether the reader put words in the player's mouth. It is shown only what was said, not what they have found."""
    try:
        resp = await judge.complete(ASSERTS.format(said=f"{talk}\n{said}", claim=claim), schema=ASSERTS_SCHEMA,
                                    max_tokens=30)
        return resp.parsed.get("asserts") is False
    except Exception:
        return False


def _people(world: World) -> dict[str, str]:
    return {i: e.name for i, e in world.state.things.items() if e.kind == "person" and i in world.module.people}


def _called(world: World, pid: str) -> str:
    entity = world.state.things[pid]
    return f"{entity.name} ({', '.join(entity.aliases)})" if entity.aliases else entity.name


def _find(world: World, name: str) -> str:
    people = [actions.Thing(i, n, "", tuple(world.state.things[i].aliases)) for i, n in _people(world).items()]
    try:
        return actions.match(name, people, "person").id if name.strip() else ""
    except actions.ActionError:
        return ""


def _knowledge(world: World, pid: str) -> str:
    person = world.module.people.get(pid)
    lines = [person.account.strip()] if person and person.account else []
    lines += [f"- {s.text}" for s in world.state.held(pid, "belief")]
    lines += [f"- {x}" for x in actions.stands(world, pid)]
    return "\n".join(lines) or "- nothing in particular"


def _dice(seed: str) -> int:
    rng = random.Random(seed)
    return rng.randint(1, 6) + rng.randint(1, 6)


def feeling(world: World, pid: str, other: str) -> int:
    return world.state.regard_of(pid, other)


TURNS_READ = 4  # exchanges the reader is shown, enough to follow "him" and a correction


def _talk(world: World, cid: str, pid: str) -> str:
    player, name = world.state.characters[cid].name, world.state.things[pid].name
    if world.state.running:
        return "\n".join(world.state.scene_log[-TURNS_READ * 2:]) or "(nothing yet)"
    spoken = [s for s in world.state.held(pid, "memory") if s.source == cid and s.reply][-TURNS_READ:]
    return "\n".join(f'{player}: "{s.said}"\n{name}: "{s.reply}"' for s in spoken) or "(they have only just begun)"


def _found(world: World, cid: str) -> list[str]:
    held = [f"You are holding {e.name}. {e.description}" for e in world.state.things.values()
            if e.kind == "item" and e.at == f"character:{cid}"]
    return [world.module.clues[k].text for k in world.state.characters[cid].clues] + held


async def read(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> dict | None:
    """What the player is trying to do to this person, or None for ordinary talk or if the model fails."""
    held = world.state.beliefs.get(pid, [])
    person = world.state.things[pid]
    prompt = READ.format(listener=person.name, knows=_knowledge(world, pid), want=person.want or "to get by",
                         private=person.private or "nothing", people=", ".join(_called(world, i) for i in _people(world)), said=said,
                         talk=_talk(world, cid, pid),
                         matters="\n".join(f"{k}: {v}" for k, v in world.module.matters.items()) or "none",
                         found="\n".join(f"{i + 1}. {t}" for i, t in enumerate(_found(world, cid))) or "nothing",
                         before="\n".join(f"{i + 1}. {b['text']}" for i, b in enumerate(held)) or "nothing")
    try:
        resp = await judge.complete(prompt, schema=SCHEMA, max_tokens=300)
        got = resp.parsed
        if not (isinstance(got, dict) and got.get("trying") is True):
            return None
        if not any(got.get(k) for k in ("about", "matter", "threat", "blames", "harms")) and got.get("act") not in ACTS:
            return None  # "I found it": nothing hangs on it, so nothing is rolled
        if "?" in said and got.get("claim"):
            earlier = "\n".join(s.said for s in world.state.held(pid, "memory") if s.source == cid)[-400:]
            if await _only_asked(judge, earlier, said, str(got["claim"])):
                got = {**got, "claim": "", "about": "", "matter": "", "proof": [], "blames": "", "harms": False}
                if not got.get("threat") and got.get("act") not in ACTS:
                    return None
        return got
    except Exception:
        return None


def sway(world: World, cid: str, pid: str, got: dict) -> tuple[list[str], str]:
    """Weigh one attempt and record what came of it. Returns (notices, what the person is now to show)."""
    s, name = world.state, world.state.things[pid].name
    player = s.characters[cid].name
    held = s.beliefs.get(pid, [])
    claim = " ".join(str(got.get("claim") or "").split())[:200]
    about, target = _find(world, str(got.get("about") or "")), _find(world, str(got.get("target") or ""))
    act = got.get("act") if got.get("act") in ACTS and target and target != pid else ""
    matter = got.get("matter") if got.get("matter") in world.module.matters else ""
    threat, harms = bool(got.get("threat")), bool(got.get("harms"))
    backing = len({n for n in got.get("proof") or [] if isinstance(n, int) and 0 < n <= len(_found(world, cid))})
    if got.get("corrects"):  # what they meant before is withdrawn
        world.commit(Event(type="unintended", data={"person": pid}))
    same = str(got.get("same_as") or "").strip()
    old = held[int(same) - 1] if same.isdigit() and 0 < int(same) <= len(held) else None
    if old and backing <= old.get("backing", 0):  # saying it again, with nothing new, buys no second roll
        if not act:
            return [], f"You have heard this already and your mind has not changed: you {old['held']} it."
        if old["held"] != "believe" and not threat:
            return [], f"You still {old['held']} it, so you will not do what they ask."
        return _decide(world, cid, pid, act, target, old["text"], [])
    if not claim and not act:
        return [], ""
    if about == pid and not matter and not act:  # a hint about themself: they know the truth, there is nothing to roll
        return [], ""

    sheet = actions.sheet(world, cid)
    skill = sheet["skills"].get("Persuasion", 0)
    ability = sheet["abilities"].get("Might" if threat else "Presence", 0)
    loyalty = -feeling(world, pid, about) if about and about != pid and harms else 0
    mods = {"what they know": FITS.get(got.get("fits"), 0), "what suits them": SUITS.get(got.get("suits"), 0),
            "what you can back it with": 2 * min(backing, 2),
            "what they think of you": s.regard_of(pid, cid), "what they think of the other": loyalty}
    dice = _dice(f"{cid}:{pid}:{s.minute}:{claim}:{act}")
    total = dice + ability + skill + sum(mods.values())
    held_as = "believe" if total >= BELIEVES else "are not sure about" if total >= UNSURE else "do not believe"
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
               f"(needs {BELIEVES}): {name} {held_as.replace('are', 'is').replace('believe', 'believes')} you."
               .replace("do not believes", "does not believe")]

    accused = about == pid and harms
    feels: list[tuple[str, int]] = []
    if threat:
        feels.append((cid, -1 if total >= BELIEVES else -2))
    elif accused:
        feels.append((cid, -1))
    elif held_as == "do not believe" and harms:
        feels.append((cid, -1))  # thought a slanderer
    if claim and held_as == "believe" and harms and about and about != pid:
        feels.append((about, -2 if got.get("suits") == "helps" else -1))
    for other, delta in feels:
        world.commit(Event(type="felt", data={"person": pid, "toward": other, "delta": delta}))
        if other != cid:
            notices.append(f"{name} thinks worse of {s.things[other].name}.")

    if claim:
        world.commit(Event(type="believed", data={"person": pid, "text": claim, "held": held_as, "about": about,
                                                  "from": player, "backing": backing,
                                                  "matter": matter}))
        if held_as == "believe" or accused:
            notices += stir(world, pid, matter)
    if claim and held_as == "believe":
        notices += needs.told(world, cid, pid, matter)
        if culprit := _find(world, str(got.get("blames") or "")):
            notices += needs.blamed(world, cid, pid, culprit)
    willing = total >= BELIEVES and (held_as == "believe" or threat or not claim)
    if not act and held_as == "believe" and harms and about and about != pid:
        if feeling(world, pid, about) <= -2:
            act, target, willing = "confront", about, True  # nobody had to ask
    elif act and not willing:
        act = ""
    show = []
    if claim:
        show.append(f"You {held_as} this: {claim}" if not accused else
                    f"You are being accused: {claim} Answer it as your own interest and temper would have you.")
    if act:
        notices, decided = _decide(world, cid, pid, act, target, claim, notices)
        show.append(decided)
    elif got.get("act") in ACTS:
        show.append("You will not do what they ask.")
    elif claim and held_as == "believe":
        _pass_on(world, cid, pid, claim, about)
    return notices, " ".join(show)


def _decide(world: World, cid: str, pid: str, act: str, target: str, claim: str,
            notices: list[str]) -> tuple[list[str], str]:
    decided = f"You have decided to {_plan(world, act, target)}, and you say so."
    if any(i["person"] == pid and (i["act"], i["target"]) == (act, target) for i in world.state.intents):
        return notices, decided  # already settled: the first, fuller reason and its time stand
    about_target = [b["text"] for b in world.state.beliefs.get(pid, []) if b["about"] == target]
    world.commit(Event(type="intends", data={"person": pid, "act": act, "target": target,
                                             "text": claim or (about_target[-1] if about_target else ""),
                                             "from": world.state.characters[cid].name, "now": _free(world, pid),
                                             "due": world.state.minute + agency.hurry(world, pid, world.state.things[target].at),
                                             "matter": _matter(world, pid, claim or (about_target or [""])[-1])}))
    notices.append(f"{world.state.things[pid].name} means to {_plan(world, act, target)}.")
    return notices, decided


def _matter(world: World, pid: str, text: str) -> str:
    return next((b["matter"] or "" for b in reversed(world.state.beliefs.get(pid, [])) if b["text"] == text), "")


def _pass_on(world: World, cid: str, pid: str, claim: str, about: str) -> None:
    """Talk gets about: in time they may mention it to someone they are tied to, unasked."""
    s = world.state
    near = sorted({o for t in s.statements if t.kind == "link" and pid in t.about for o in t.about
                   if o not in (pid, about) and o in s.things and s.things[o].kind == "person"})
    if not near or any(i["person"] == pid for i in s.intents):
        return
    rng = random.Random(f"pass:{pid}:{claim}")
    if rng.random() < PASS_ON:
        world.commit(Event(type="intends", data={"person": pid, "act": "tell", "target": rng.choice(near),
                                                 "text": claim, "from": s.characters[cid].name,
                                                 "due": s.minute + PASS_DELAY, "matter": _matter(world, pid, claim)}))


def _free(world: World, pid: str) -> bool:
    """Able to set off this minute: up and about."""
    return agency.free_at(world, pid, world.state.minute) == world.state.minute


def stir(world: World, pid: str, matter: str) -> list[str]:
    """Being convinced of a matter, or accused of it, may set someone doing something about it."""
    s, notices = world.state, []
    for key, move in world.module.moves.items():
        if move.who == pid and move.matter == matter and key not in s.pending and key not in s.made \
                and pid not in s.gone:
            world.commit(Event(type="resolves", data={"move": key, "due": s.minute + move.delay, "now": _free(world, pid)}))
            notices.append(f"{s.things[pid].name} looks like someone who means to do something about it.")
    return notices


def moves_due(world: World) -> list[tuple[str, bool]]:
    """Make the moves whose time has come. Returns (move id, whether it still could be done)."""
    out = []
    for key, due in sorted(world.state.pending.items(), key=lambda x: (x[1], x[0])):
        s, move = world.state, world.module.moves[key]
        if s.running or s.ending is not None or s.minute < due or actions.confined(world, move.who):
            continue
        done = move.who not in s.gone and actions.holds(world, move.when)
        world.commit(Event(type="resolved", data={"move": key, "done": done, "until": s.minute + STAY}))
        if done and move.pardons:
            for character in list(s.characters):
                world.commit(Event(type="pardoned", character=character, data={}))
        out.append((key, done))
    return out


def _plan(world: World, act: str, target: str) -> str:
    name = world.state.things[target].name
    return {"confront": f"have it out with {name}", "tell": f"take this to {name}",
            "shun": f"have nothing more to do with {name}"}[act]


def mind(world: World, pid: str) -> str:
    """What has been put into this person's head since, for their instructions."""
    s = world.state
    lines = [f"You {b['held']} this, which {b['from']} told you: {b['text']}" for b in s.beliefs.get(pid, [])[-6:]]
    planned = [_plan(world, i["act"], i["target"]) for i in s.intents if i["person"] == pid]
    planned += [f"go to {world.module.places[m.at].name} and deal with it yourself"
                for k, m in world.module.moves.items() if m.who == pid and k in s.pending]
    planned += [agency.intention(world, p) for p in s.plans if p["who"] == pid and p["do"] in agency.AGAINST_YOU]
    lines += [f"You mean to {plan}." for plan in planned]
    for key, value in sorted(s.regard.items()):
        who, other = key.split("|", 1)
        if who == pid and other in world.module.people and value:
            lines.append(f"You are {actions.regard_label(value)} {s.things[other].name}.")
    lines.append(("Beyond that you" if planned else "You") + " have not agreed to go anywhere or do anything about "
                 "anyone, so do not say that you will.")
    return "\n".join(f"- {line}" for line in lines)


def act_due(world: World) -> list[dict]:
    """Carry out whatever people had decided on and have now got round to. Returns what was done."""
    done = []
    for intent in list(world.state.intents):
        s = world.state
        pid, target = intent["person"], intent["target"]
        if s.running or s.minute < intent["due"] or pid in s.gone or target in s.gone or actions.confined(world, pid):
            continue
        if agency.free_at(world, pid, s.minute) != s.minute:
            continue
        act, text = intent["act"], intent["text"] or "something that has been on their mind"
        where = s.things[target].at
        if not where:
            continue  # they are on the road themselves
        names = {p: s.things[p].name for p in (pid, target)}
        world.commit(Event(type="acted", data={"person": pid, "target": target, "act": act, "at": where,
                                               "until": s.minute + STAY}))
        if act == "shun":
            world.commit(Event(type="felt", data={"person": pid, "toward": target, "delta": -3}))
        else:
            verb = "had it out with you over" if act == "confront" else "came to tell you"
            held = "are accused of"  # hearing a charge against yourself is not believing it
            if act == "tell":
                roll = _dice(f"{pid}:{target}:{intent['due']}") + feeling(world, target, pid)
                held = "believe" if roll >= 8 else "are not sure about"
            if intent["text"]:
                world.commit(Event(type="believed", data={"person": target, "text": text, "held": held,
                                                          "about": "", "from": names[pid],
                                                          "matter": intent.get("matter", "")}))
                if held != "are not sure about":
                    stir(world, target, intent.get("matter", ""))
            if act == "confront":
                for a, b in ((target, pid), (pid, target)):
                    world.commit(Event(type="felt", data={"person": a, "toward": b, "delta": -1}))
                # whoever is confronted learns who set it going
                for c, character in s.characters.items():
                    if character.name == intent["from"]:
                        world.commit(Event(type="felt", data={"person": target, "toward": c, "delta": -1}))
            cid = next(iter(s.characters))
            actions.remember(world, cid, target, f"{names[pid]} {verb}: {text} "
                                                 f"They had it from {intent['from']}.")
            actions.remember(world, cid, pid, f"You went to {names[target]} about this: {text}")
        done.append({**intent, "at": where})
    return done
