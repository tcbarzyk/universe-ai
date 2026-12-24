"""Changing minds: what someone believes, how they feel about others, and what they then mean to do.

A model only *reads* the player's words. Code weighs them, rolls, and records what changed; the person's reply is
then made to match. What they mean to do is carried out later, whether or not the player is there to see it.
"""

from __future__ import annotations

import re
import random

from orchestrator.llm import LLMClient

from . import actions, agency, favours, needs
from .save import World
from .record import TOLD
from .world import Event

ACTS = ("confront", "tell", "visit", "shun")
TONES = ("friendly", "asking", "hostile")
REASONS = ("eager", "some", "none", "against")
ARMED, NERVE, WATCHED = 3, 2, 2  # what a threat gains from a weapon, and loses to boldness and to help nearby
FITS = {"contradicts": -4, "unknown": 0, "supports": 2}
SUITS = {"hurts": -2, "neutral": 0, "helps": 2}
BELIEVES, UNSURE = 10, 7  # totals needed
OWN = 6  # how much harder than being believed it is to make someone own up to their own doing
DELAY = 60  # minutes before someone gets round to what they mean to do
STAY = 30  # minutes they stay where it took them
PASS_ON, PASS_DELAY = 0.5, 240  # how often, and how soon, something believed is mentioned to someone close

SCHEMA = {
    "type": "object",
    "properties": {
        "trying": {"type": "boolean"}, "claim": {"type": "string"}, "about": {"type": "string"},
        "harms": {"type": "boolean"}, "threat": {"type": "boolean"},
        "act": {"type": "string", "enum": ["none", *ACTS, *favours.ACTS]}, "target": {"type": "string"},
        "doer": {"type": "string"}, "purpose": {"type": "string"}, "tone": {"type": "string", "enum": list(TONES)},
        "reason": {"type": "string", "enum": list(REASONS)},
        "fits": {"type": "string", "enum": list(FITS)}, "suits": {"type": "string", "enum": list(SUITS)},
        "same_as": {"type": "string"}, "corrects": {"type": "boolean"},
        "proof": {"type": "array", "items": {"type": "integer"}}, "matter": {"type": "string"}, "blames": {"type": "string"}},
    "required": ["trying", "claim", "about", "harms", "threat", "act", "target", "doer", "purpose", "tone", "reason",
                 "fits", "suits", "same_as",
                 "corrects", "proof", "matter", "blames"],
}

READ = """A player in a story says something to {listener}. Work out whether their LATEST line is trying to change \
what {listener} believes, how {listener} feels about someone, or what {listener} will do. A plain question, a greeting, \
small talk or asking to hear something is NOT trying, and neither is thanking them, taking leave, or saying where the \
player is going or what they will do next, unless it is a threat. A hint that names no particular \
deed ("I know your secret") asserts nothing: leave claim and matter empty. Never fill in what was left unsaid from \
what {listener} privately knows; use that only to judge fits. Asking whether {listener} has heard or seen something is a \
question, not a claim, even when it names a person and a deed.

What {listener} knows and believes:
{knows}
What {listener} wants: {want}
What {listener} hides: {private}
How {listener} feels about people: {feels}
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

Reply as JSON. Keep what is so apart from what to do about it. \
Telling {listener} to confess, to admit it or to tell the truth about something they did is trying: claim that they did \
it, about them, harms true, act none.
trying: true or false.
claim: a statement about the world that they want {listener} to accept, as one plain sentence naming people. It is \
never a request or a "should". "" if their latest line states nothing.
about: the one person the claim or request is chiefly about, other than the player ("" if nobody).
harms: true if it reflects badly on that person or turns {listener} against them.
threat: true if they back it with a threat.
act: what they ask {listener} to do, if anything, even put as a question or with an offer attached (that is trying): \
confront (go and have it out with someone), tell (take the news to someone else; "tell me what you saw" asks {listener} something and is not this), visit \
(go to a person and do anything else with them: ask them something, insult them, make peace, check on them), shun (have nothing more to do with \
someone), give (hand the player something {listener} has), open (open or unlock something, or let someone out), come \
(go along with the player), go (go to a place with nobody in particular to see), or none.
target: for confront, tell, visit and shun, the person; for give, the thing; for open, the thing, or the person to be let out; \
for go, the place; else "".
doer: for give, open, come and go only: the person who is to do it, when that is not {listener} but someone {listener} \
is asked to go and get it out of ("go and get her to unlock the box": act open, target the box, doer her). Else "".
purpose: for confront, tell and visit, what they are to do once there, in a short plain sentence that keeps the \
player's meaning ("Ask him what is in the daybook."). Else "".
tone: the manner they are asked to do it in: friendly, asking or hostile.
reason: if act is not none, how much cause {listener} has to do it, from what they know, want and feel and from what \
the player has said: eager (they would be glad to, or already mean to), some (they might, it could go either way), \
none (nothing gives them cause, such as being told to insult somebody they have no quarrel with), against (it cuts \
against what they care about). With no act, say some.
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
                         private=person.private or "nothing",
                         feels=", ".join(f"{world.state.things[o].name}: {actions.regard_label(world.state.regard_of(pid, o))}"
                                         for o in _people(world) if o != pid and world.state.regard_of(pid, o)) or "nothing strong",
                         people=", ".join(_called(world, i) for i in _people(world)), said=said,
                         talk=_talk(world, cid, pid),
                         matters="\n".join(f"{k}: {v}" for k, v in world.module.matters.items()) or "none",
                         found="\n".join(f"{i + 1}. {t}" for i, t in enumerate(_found(world, cid))) or "nothing",
                         before="\n".join(f"{i + 1}. {b['text']}" for i, b in enumerate(held)) or "nothing")
    try:
        resp = await judge.complete(prompt, schema=SCHEMA, max_tokens=300)
        got = resp.parsed
        if not (isinstance(got, dict) and got.get("trying") is True):
            return None
        if not any(got.get(k) for k in ("about", "matter", "threat", "blames", "harms")) and got.get("act") not in (*ACTS, *favours.ACTS):
            return None  # "I found it": nothing hangs on it, so nothing is rolled
        if "?" in said and got.get("claim"):
            earlier = "\n".join(s.said for s in world.state.held(pid, "memory") if s.source == cid)[-400:]
            if await _only_asked(judge, earlier, said, str(got["claim"])):
                got = {**got, "claim": "", "about": "", "matter": "", "proof": [], "blames": "", "harms": False}
                if not got.get("threat") and got.get("act") not in (*ACTS, *favours.ACTS):
                    return None
        return {**got, "said": said}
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
    deed = got.get("act") if got.get("act") in favours.ACTS else ""
    what = str(got.get("target") or "").strip()
    if deed == "go" and target and target != pid:  # "go to Pardew" is going to see him
        act, deed = "visit", ""
    purpose = " ".join(str(got.get("purpose") or "").split())[:200] if act in ("confront", "tell", "visit") else ""
    tone = got.get("tone") if got.get("tone") in TONES else "asking"
    then, then_what = "", ""
    if deed and (doer := _find(world, str(got.get("doer") or ""))) and doer != pid:  # they are to get it out of someone
        then, then_what, deed, act, target = deed, what, "", "confront", doer
    matter = got.get("matter") if got.get("matter") in world.module.matters else ""
    threat, harms = bool(got.get("threat")), bool(got.get("harms"))
    backing = len({n for n in got.get("proof") or [] if isinstance(n, int) and 0 < n <= len(_found(world, cid))})
    if got.get("corrects"):  # what they meant before is withdrawn
        world.commit(Event(type="unintended", data={"person": pid}))
    same = str(got.get("same_as") or "").strip()
    old = held[int(same) - 1] if same.isdigit() and 0 < int(same) <= len(held) else None
    if old and not deed and backing <= old.get("backing", 0):  # saying it again, with nothing new, buys no second roll
        if not act:
            return [], f"You have heard this already and your mind has not changed: you {old['held']} it."
        if old["held"] != "believe" and not threat:
            return [], f"You still {old['held']} it, so you will not do what they ask."
        return _decide(world, cid, pid, act, target, old["text"], [])
    if not claim and not act and not deed:
        return [], ""
    owns = ("", "")
    moves_them = any(m.who == pid and m.matter == matter for m in world.module.moves.values())  # that way is settled
    if claim and about == pid and harms and not act and not deed and not moves_them:  # will they own to it?
        owns = admission(world, cid, pid)
    if about == pid and not matter and not act and not deed and not owns[0]:  # nothing they could give up
        return [], ""

    sheet = actions.sheet(world, cid)
    skill = sheet["skills"].get("Persuasion", 0)
    ability = sheet["abilities"].get("Might" if threat else "Presence", 0)
    loyalty = -feeling(world, pid, about) if about and about != pid and harms else 0
    mods = {"what they know": 0 if owns[0] else FITS.get(got.get("fits"), 0),
            "what suits them": 0 if owns[0] else SUITS.get(got.get("suits"), 0),
            "what you can back it with": 2 * min(backing, 2),
            "what they think of you": s.regard_of(pid, cid), "what they think of the other": loyalty}
    # a favour is weighed the same however often it is asked: only something new changes the answer
    if threat:  # fear weighs other things than reasons do
        bold = world.module.people[pid].bold
        armed = any(i in world.module.items and world.module.items[i].weapon
                    for i, e in s.things.items() if e.at == f"character:{cid}")
        watched = any(p.id != pid and world.module.people[p.id].powers for p in actions.observe(world, cid).people
                      if p.id in world.module.people)
        mods = {"what you are holding": ARMED if armed else 0, "their nerve": -NERVE * bold,
                "help is close by": -WATCHED if watched else 0, "what you can back it with": 2 * min(backing, 2)}
    # asked to do something on no new fact: their own cause decides it, and only a doubtful case goes to the dice
    settled = None
    if (act and act != "shun" or deed) and not claim and not threat and not owns[0]:
        cause = got.get("reason")
        settled = True if cause == "eager" else False if cause == "none" or (cause == "against" and not backing) else None
    dice = _dice(f"{cid}:{pid}:{deed}:{what}" if deed else f"{cid}:{pid}:{s.minute}:{claim}:{act}")
    total = dice + ability + skill + sum(mods.values())
    held_as = "believe" if total >= BELIEVES else "are not sure about" if total >= UNSURE else "do not believe"
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
               f"(needs {BELIEVES}): {name} {held_as.replace('are', 'is').replace('believe', 'believes')} you."
               .replace("do not believes", "does not believe")]
    if settled is not None:
        notices = [f"{name} {'will' if settled else 'will not'}."]
    if threat and (act or deed):  # nobody is persuaded at knifepoint: they give way or not
        notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
                   f"(needs {BELIEVES}): {name} {'gives way' if total >= BELIEVES else 'stands firm'}."]
    if deed:
        plan, words = favours.can(world, cid, pid, deed, what)
        if not plan:  # nothing of the sort they could do: take it as ordinary talk
            if not claim and not act and not threat:  # a threat is felt whatever it asks
                return [], ""
            deed = ""
    if deed:
        need = BELIEVES + favours.COST[deed]
        agreed = bool(plan) and (total >= need if settled is None else settled)
        if plan and not agreed:
            world.commit(Event(type="refused", character=cid, data={"who": pid, "what": words}))
        if not claim and settled is None:
            notices = [] if not plan else [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = "
                                           f"{total} (needs {need}): {name} {'will' if agreed else 'will not'}."]
        elif claim and plan:
            notices.append(f"To do as you ask takes {need}: {name} {'will' if agreed else 'will not'}.")

    accused = about == pid and harms
    if owns[0]:
        need = BELIEVES + OWN
        notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
                   f"(needs {need}): {name} {'gives in' if total >= need else 'will not own to it'}."]
        world.commit(Event(type="felt", data={"person": pid, "toward": cid, "delta": -1}))
        world.commit(Event(type="believed", data={"person": pid, "text": claim, "held": "are accused of", "about": about,
                                                  "from": player, "backing": backing, "matter": matter}))
        if total < need:
            return notices, "You are accused of this and you will not own to it. Deny it or dodge, as your temper has you."
        more, show = own_up(world, cid, pid, *owns)
        return notices + more, show
    feels: list[tuple[str, int]] = []
    if threat:
        feels.append((cid, -1 if total >= BELIEVES else -2))
    elif accused:
        feels.append((cid, -1))
    elif claim and held_as == "do not believe" and harms:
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
    if deed:
        if agreed:
            favours.do(world, cid, pid, plan)
            notices.append(favours.told(world, cid, pid, plan))
    if claim and held_as == "believe":
        notices += needs.told(world, cid, pid, matter)
        if culprit := _find(world, str(got.get("blames") or "")):
            notices += needs.blamed(world, cid, pid, culprit)
    willing = total >= BELIEVES and (held_as == "believe" or threat or not claim) if settled is None else settled
    if act == "visit" and tone == "asking" and claim and not threat:  # doubt is reason enough to go and find out
        willing = total >= UNSURE
    if not act and held_as == "believe" and harms and about and about != pid:
        if feeling(world, pid, about) <= -2:
            act, target, willing = "confront", about, True  # nobody had to ask
    elif act and not willing:
        act = ""
    show = []
    moved = any("means to do something about it" in n for n in notices)
    if claim:
        show.append(f"You {held_as} this: {claim}" if not accused else
                    f"You are being accused: {claim} Answer it as your own interest and temper would have you.")
    if moved:
        show.append("It has got to you and you are going to act on it: you do not deny it, though you need not say more.")
    if deed:
        show.append(f"It happens now, in this very moment, as your answer to them and never before: you {words}. Show "
                    f"yourself doing it as you speak. ({favours.done(world, cid, pid, plan)})" if agreed else
                    f"You will not {words}.")
    if act:
        force = max(0, total - BELIEVES) if settled is None else 0
        ask = {"act": then, "what": then_what, "force": force} if then else None
        # an errand never goes out empty: with no statement drawn from it, it carries the player's own words
        words = re.sub(r"^\s*say to [^:]{1,40}:\s*", "", got.get("said", ""), flags=re.I)
        reason = claim or purpose or (f'what {player} said to {name}: "{words}"' if words else "")
        notices, decided = _decide(world, cid, pid, act, target, reason, notices, ask, force,
                                   target if act == "confront" and (harms or got.get("blames")) else "",
                                   hearsay=not claim or (act == "visit" and tone != "hostile"), purpose=purpose, tone=tone,
                                   threatened=player if threat else "")
        show.append(decided)
    elif got.get("act") in ACTS or then:
        show.append("You will not do what they ask.")
    elif claim and held_as == "believe":
        _pass_on(world, cid, pid, claim, about)
    if threat and (act or deed or got.get("act") not in (None, "none")):
        done = bool(act) or (bool(deed) and agreed)
        if done:
            show.append(f"You do it because you are frightened of {player}, not because you agree, and it shows.")
        elif not deed and total >= BELIEVES:  # frightened, but it is nothing they can do standing here
            show.append(f"{player} has frightened you. You cannot do what they ask here and now: say what you will, "
                        "as a frightened person would.")
        else:
            show.append("You are not cowed. Answer the threat as your temper has you.")
            notices += _report(world, cid, pid)
    return notices, " ".join(show)


def _report(world: World, cid: str, pid: str) -> list[str]:
    """Someone who stood up to a threat, and is not timid, takes it to whoever can give orders."""
    s = world.state
    law = agency.with_power(world, "order")
    if world.module.people[pid].bold < 0 or not law or law == pid or any(i["person"] == pid for i in s.intents):
        return []
    there = s.things[law].at
    if not there:
        return []
    world.commit(Event(type="intends", data={
        "person": pid, "act": "tell", "target": law, "text": f"{s.characters[cid].name} threatened me.",
        "from": s.characters[cid].name, "now": _free(world, pid), "matter": "", "force": OWN, "about": "",
        "due": s.minute + (0 if there == s.things[pid].at else agency.hurry(world, pid, there))}))
    return [f"{s.things[pid].name} means to take this to {s.things[law].name}."]


def _decide(world: World, cid: str, pid: str, act: str, target: str, claim: str,
            notices: list[str], ask: dict | None = None, force: int = 0, over: str = "",
            hearsay: bool = False, purpose: str = "", tone: str = "", threatened: str = "") -> tuple[list[str], str]:
    decided = f"You have decided to {_plan(world, act, target)}, and you say so."
    if any(i["person"] == pid and (i["act"], i["target"]) == (act, target) for i in world.state.intents):
        return notices, decided  # already settled: the first, fuller reason and its time stand
    there = world.state.things[target].at
    for key in world.state.pending:
        if not ask and world.module.moves[key].who == pid and world.module.moves[key].at == there:
            due = world.state.minute + (0 if there == world.state.things[pid].at else agency.hurry(world, pid, there))
            world.commit(Event(type="hurried", data={"move": key, "due": due}))
            notices.append(f"{world.state.things[pid].name} will not put it off any longer.")
            return notices, f"You are going there now, to {world.module.places[there].name}, and you say so."
    about_target = [b["text"] for b in world.state.beliefs.get(pid, []) if b["about"] == target]
    world.commit(Event(type="intends", data={"person": pid, "act": act, "target": target,
                                             "text": claim or (about_target or [b["text"] for b in world.state.beliefs.get(pid, [])] or [""])[-1],
                                             "from": world.state.characters[cid].name, "now": _free(world, pid),
                                             "due": world.state.minute + (0 if world.state.things[target].at == world.state.things[pid].at
                                                          else agency.hurry(world, pid, world.state.things[target].at)),
                                             "matter": _matter(world, pid, claim or (about_target or [""])[-1]),
                                             "force": force,
                                             "about": next((b["about"] for b in reversed(world.state.beliefs.get(pid, []))
                                                            if b["text"] == claim), over),
                                             **({"ask": ask} if ask else {}), **({"hearsay": True} if hearsay else {}),
                                             **({"purpose": purpose, "tone": tone} if purpose else {}),
                                             **({"threatened": threatened} if threatened else {})}))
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


def admission(world: World, cid: str, pid: str) -> tuple[str, str]:
    """What this person could still be made to own up to: ("move", key), ("clue", id) or ("", "")."""
    s = world.state
    for key, move in world.module.moves.items():
        if move.who == pid and key not in s.pending and key not in s.made and actions.holds(world, move.when):
            return "move", key
    for key, clue in world.module.clues.items():
        if clue.admits and clue.source == pid and key not in s.characters[cid].clues:
            return "clue", key
    return "", ""


def own_up(world: World, cid: str, pid: str, kind: str, key: str) -> tuple[list[str], str]:
    """They give in. Returns (notices, what they are to show)."""
    name = world.state.things[pid].name
    if kind == "clue":
        c = world.module.clues[key]
        return [actions.learn(world, cid, key)], f"You give in and admit it, now, in your own words: {c.say or c.text}"
    move = world.module.moves[key]
    world.commit(Event(type="resolves", data={"move": key, "due": world.state.minute + move.delay, "now": _free(world, pid)}))
    hidden = world.state.things[pid].private
    return ([f"{name} gives in, and means to do something about it."],
            "You give in. You admit it is true, plainly and in your own words, and that you mean to put it right. Give "
            "no reason or detail beyond what really happened" + (f", which is this: {hidden}" if hidden else "."))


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
    return {"confront": f"have it out with {name}", "tell": f"take this to {name}", "visit": f"go and see {name}",
            "shun": f"have nothing more to do with {name}"}[act]


def _over(world: World, pid: str) -> set[str]:
    """What they were told that has since been settled."""
    return {f.text for f in world.state.facts if f.who == pid and f.how in TOLD and f.ended is not None}


def mind(world: World, pid: str) -> str:
    """What has been put into this person's head since, for their instructions."""
    s = world.state
    over = _over(world, pid)
    lines = [f"You {b['held']} this, which {b['from']} told you: {b['text']}"
             for b in [b for b in s.beliefs.get(pid, []) if b["text"] not in over][-6:]]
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


def turns_to(world: World, pid: str) -> str:
    """The name of someone standing with them whom they are about to take something up with."""
    s = world.state
    for i in s.intents:
        if (i["person"] == pid and i["act"] != "shun" and i["due"] <= s.minute and not s.running
                and s.things[i["target"]].at == s.things[pid].at and i["target"] not in s.gone
                and not actions.confined(world, pid) and agency.free_at(world, pid, s.minute) == s.minute):
            return s.things[i["target"]].name
    return ""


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
        meet = {"there": s.things[pid].at == where, "person": pid, "target": target, "act": act, "at": where, "until": s.minute + STAY,
                "text": intent["text"], **{k: intent[k] for k in ("purpose", "tone", "threatened") if k in intent}}
        if act == "shun":
            world.commit(Event(type="acted", data=meet))
            world.commit(Event(type="felt", data={"person": pid, "toward": target, "delta": -3}))
        else:
            verb = {"confront": "had it out with you over", "tell": "came to tell you",
                    "visit": "came to see you about"}[act]
            held = "are accused of"  # hearing a charge against yourself is not believing it
            if act == "tell":
                roll = _dice(f"{pid}:{target}:{intent['due']}") + feeling(world, target, pid) + intent.get("force", 0)
                held = "believe" if roll >= 8 else "are not sure about"
            gives = act == "tell" and held == "believe"
            if intent["text"] and not intent.get("hearsay"):  # only a statement is something to be accused of
                world.commit(Event(type="believed", data={"person": target, "text": text, "held": held,
                                                          "about": "", "from": names[pid],
                                                          "matter": intent.get("matter", "")}))
                if held != "are not sure about" and stir(world, target, intent.get("matter", "")):
                    gives = True
            if act == "confront":
                for a, b in ((target, pid), (pid, target)):
                    world.commit(Event(type="felt", data={"person": a, "toward": b, "delta": -1}))
                # whoever is confronted learns who set it going
                for c, character in s.characters.items():
                    if character.name == intent["from"]:
                        world.commit(Event(type="felt", data={"person": target, "toward": c, "delta": -1}))
            if (warmth := {"friendly": 1, "hostile": -1}.get(intent.get("tone", ""), 0)) and act != "confront":
                for a, b in ((target, pid), (pid, target)):
                    world.commit(Event(type="felt", data={"person": a, "toward": b, "delta": warmth}))
            cid = next(iter(s.characters))
            if (intent.get("about") == target and intent.get("force", 0) >= OWN and not intent.get("ask")
                    and (owns := admission(world, cid, target))[0]):  # fired up enough to wring it out of them
                said, _ = own_up(world, cid, target, *owns)
                meet["note"], gives = said[0], True
            if ask := intent.get("ask"):  # sent to get something out of them: how well they were fired up counts
                plan, words = favours.can(world, cid, target, ask["act"], ask["what"])
                push = _dice(f"{pid}:{target}:{ask['act']}:{ask['what']}") + feeling(world, target, pid) + ask["force"]
                gives = bool(plan) and push >= 8 + favours.COST[ask["act"]]
                meet["asked"] = words if plan else ""
            world.commit(Event(type="acted", data={**meet, "gives": gives}))
            if intent.get("ask") and gives:
                favours.do(world, cid, target, plan)
            actions.remember(world, cid, target, f"{names[pid]} {verb}: {text} "
                                                 f"They had it from {intent['from']}.")
            actions.remember(world, cid, pid, f"You went to {names[target]} about this: {text}")
        done.append({**intent, "at": where})
    return done
