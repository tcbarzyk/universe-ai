"""Changing minds: what someone believes, how they feel about others, and what they then mean to do.

A model only *reads* the player's words. Code weighs them, rolls, and records what changed; the person's reply is
then made to match. What they mean to do is carried out later, whether or not the player is there to see it.
"""

from __future__ import annotations

import re
import random

from orchestrator.llm import LLMClient

from . import rules, accuse, actions, agency, favours, needs, overrides, phones, wants
from . import tasks, word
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
NOT_DOING, CANNOT = "You will not ", "They ask something of you that will not happen: "  # how a no is put to them
OWN = 6  # how much harder than being believed it is to make someone own up to their own doing
DELAY = 60  # minutes before someone gets round to what they mean to do
STAY = 30  # minutes they stay where it took them
PASS_ON, PASS_DELAY = 0.5, 240  # how often, and how soon, something believed is mentioned to someone close

SCHEMA = {
    "type": "object",
    "properties": {
        "trying": {"type": "boolean"}, "claim": {"type": "string"}, "about": {"type": "string"},
        "harms": {"type": "boolean"}, "threat": {"type": "boolean"},
        "act": {"type": "string", "enum": ["none", *ACTS, *(a for a in favours.ACTS if a != "task"), "work"]},
        "target": {"type": "string"},
        "doer": {"type": "string"}, "purpose": {"type": "string"}, "tone": {"type": "string", "enum": list(TONES)},
        "reason": {"type": "string", "enum": list(REASONS)},
        "fits": {"type": "string", "enum": list(FITS)}, "suits": {"type": "string", "enum": list(SUITS)},
        "same_as": {"type": "string"}, "corrects": {"type": "boolean"},
        "proof": {"type": "array", "items": {"type": "integer"}}, "matter": {"type": "string"}, "blames": {"type": "string"},
        "deal": {"type": "string"}, "tell": {"type": "string"},
        "price": {"type": "string", "enum": ["", "money", "silence"]}, "chore": {"type": "boolean"}},
    "required": ["trying", "claim", "about", "harms", "threat", "act", "target", "doer", "purpose", "tone", "reason",
                 "fits", "suits", "same_as",
                 "corrects", "proof", "matter", "blames"],
}

READ = """A player in a story says something to {listener}. Work out whether their LATEST line is trying to change \
what {listener} believes, how {listener} feels about someone, or what {listener} will do. Asking or telling {listener} to do something, or to help do it, is trying, however it is put. \
A plain question, a greeting, \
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
What {listener} could be brought to agree to:
{deals}

The conversation so far (use it to work out who "he", "she", "him" or "there" mean):
{talk}

The player's latest line, said to {listener}, so that "you" in it means {listener}: "{said}"

Reply as JSON. Keep what is so apart from what to do about it. \
Telling {listener} to confess, to admit it or to tell the truth about something they did is trying: claim that they did \
it, about them, harms true, act none.
trying: true or false.
claim: a statement about the world that they want {listener} to accept, as one plain sentence naming people. It is \
never a request or a "should". "" if their latest line states nothing.
about: the one person the claim or request is chiefly about, other than the player ("" if nobody).
harms: true if it reflects badly on that person or turns {listener} against them.
threat: true if they back it with a threat.
tell: if they threaten to tell, show, expose or report something unless {listener} does what they want ("or I tell Ned", \
"unless you want this known"): who would hear it, by name, or "everyone". Else "". The claim is then the thing they \
would tell, and act is what they want {listener} to do, never the telling.
chore: true if they ask {listener} to fetch, carry, deliver or open a thing, to bring someone, to take a message to \
someone, or to do several things in turn. Coming along with the player, and telling the player something, are not chores.
price: if they want money, "money"; if they want {listener} to keep quiet or report nothing, "silence"; else "".
act: what they ask {listener} to do, if anything, even put as a question or with an offer attached (that is trying). Only \
{listener}'s own doing counts: the player offering to do something for {listener}, or asking whether {listener} wants \
help, asks nothing of them: none. A \
question {listener} can simply answer where they stand asks them to do nothing: none. Otherwise one of: \
confront (go and have it out with someone), tell (take the news to someone else; "tell me what you saw" asks {listener} something and is not this), visit \
(go to a person and do anything else with them: ask them something, insult them, make peace, check on them), shun (have nothing more to do with \
someone), give (hand the player something {listener} has), open (open or unlock something, or let someone out), come \
(go along with the player: "come with me", "follow me", "walk with me and see" are all this), go (go off to a \
place by themselves, without the player, with nobody in particular to see, including to look at or search something \
there: opening is only when they are asked to open), work (do something to a thing with their hands or a tool, \
alone or helping the player: dig, break, force, prise, cut, lift, carry, mend, tie, burn, climb, or use one thing on \
another), or none.
target: for confront, tell, visit and shun, the person; for give, the thing; for open, the thing, or the person to be let out; \
for go, the place; else "".
doer: for give, open, come and go only: the person who is to do it, when that is not {listener} but someone {listener} \
is asked to go and get it out of ("go and get her to unlock the box": act open, target the box, doer her). Else "".
purpose: for confront, tell, visit and go, what they are to do once there, as a short instruction to {listener}, who is \
"you" in it; name everybody else, never "him" or "her" ("Ask Ned what you saw him take."). Else "".
tone: the manner they are asked to do it in: friendly, asking or hostile.
reason: if act is not none, how much cause {listener} has to do it, from what they know, want and feel and from what \
the player has said: eager (they would be glad to, or already mean to), some (they might, it could go either way), \
none (nothing gives them cause, such as being told to insult somebody they have no quarrel with), against (it cuts \
against what they care about). With no act, say some.
fits: does the claim square with what {listener} knows: supports, contradicts, or unknown.
suits: would accepting it help what {listener} wants or hides, hurt it, or neither.
same_as: the number of an item already put to them, if the claim is that same one again, else "".
corrects: true if they are taking back or putting right who or what they meant a moment ago.
proof: the numbers of the things the player has found out that back the claim up ([] if none do). Only one that itself shows the claim: something about the same people is not proof. That the player says someone told them, or that they saw it, is not proof either.
matter: the name of the matter above that the claim asserts, else "".
blames: if they say that someone else, not the player, did something, that person's name, else "".
deal: if the latest line asks {listener} to agree to, promise or sign up to one of the things listed above, its name, \
else "". Asking only what they think of it is not asking them to agree. Nor is offering to buy, sell or swap something, \
or asking some other favour of them: the line must ask for that very thing."""


ASSERTS = """A player in a story said this:
{said}

Does it actually state or clearly imply the following? Asking for information does not imply it, but a leading or \
accusing question, one that already takes it to be so, does.
"{claim}"

Reply as JSON: asserts is true or false."""
ASSERTS_SCHEMA = {"type": "object", "properties": {"asserts": {"type": "boolean"}}, "required": ["asserts"]}


SAME_DEAL = """A player in a story said this to {listener}:
{said}

Is the player asking {listener} to agree to this: "{asks}"? Offering to buy, sell or swap something else, or asking \
some other favour, is not asking for it.

Reply as JSON: same is true or false."""
SAME_DEAL_SCHEMA = {"type": "object", "properties": {"same": {"type": "boolean"}}, "required": ["same"]}


async def _asks_for(judge: LLMClient, listener: str, said: str, asks: str) -> bool:
    """A deal changes the story, so the line is held up against it once more on its own."""
    try:
        resp = await judge.complete(SAME_DEAL.format(listener=listener, said=said, asks=asks),
                                    schema=SAME_DEAL_SCHEMA, max_tokens=20)
        return resp.parsed.get("same") is not False
    except Exception:
        return True


THREAT = """A player in a story said this to {listener}:
{said}

What the player has found out for themselves:
{found}

"threat": is the player telling {listener} to do something, pay something or keep quiet, or else the player will tell or \
report something? Asking {listener}'s advice, or merely saying who the player will talk to, is not that.
"what": the thing they say they would tell or report, as one plain sentence about the people concerned, by name, \
never "you" or "the player" ("you" in their line means {listener}; the player is {player}). Use only what the line \
says and what is listed above: add nothing. "" if the line does not say what it is.
"answer": true if what they demand is to be told something.
"theirs": true if it would shame, cost or trouble {listener}, or somebody of theirs, for that to get out.

Reply as JSON: threat, answer and theirs are true or false, what is a sentence."""
THREAT_SCHEMA = {"type": "object", "properties": {"threat": {"type": "boolean"}, "what": {"type": "string"},
                 "answer": {"type": "boolean"}, "theirs": {"type": "boolean"}},
                 "required": ["threat", "what", "answer", "theirs"]}
HELD_OVER = """In a story, these things are really so:
{truth}

Somebody says: {what}

Do the things above bear that out ("supports"), rule it out ("contradicts"), or not say ("unknown")? A vague hint that \
names no particular deed or fact is "unknown".

Reply as JSON: so is one of supports, contradicts, unknown."""
HELD_SCHEMA = {"type": "object", "properties": {"so": {"type": "string", "enum": list(FITS)}}, "required": ["so"]}


async def _held_over(world: World, cid: str, judge: LLMClient, listener: str, said: str, got: dict) -> dict:
    """A threat to tell is looked at once more: is it one, and is the thing so, whoever happens to know it? What it
    says is worded by a reader that is not told the truth, since the player is shown those words."""
    player = world.state.characters[cid].name
    try:
        resp = await judge.complete(THREAT.format(listener=listener, said=said, player=player,
                                                  found="\n".join(_found(world, cid)) or "nothing"),
                                    schema=THREAT_SCHEMA, max_tokens=120)
        read = resp.parsed
        if read.get("threat") is False:
            return {**got, "threat": False, "tell": ""}
        what = re.sub(r"(?i)\bthe player\b", player, str(read.get("what") or "").strip())
        price = "answer" if read.get("answer") and got.get("price") != "money" else got.get("price")
        if what:
            truth = [f"{world.state.things[p].name}: {world.state.things[p].private}" for p in _people(world)
                     if world.state.things[p].private] + [c.text for c in world.module.clues.values()]
            judged = await judge.complete(HELD_OVER.format(truth="\n".join(truth), what=what), schema=HELD_SCHEMA,
                                          max_tokens=40)
            so = judged.parsed.get("so") or got.get("fits")
        else:  # nothing was named: it can only be a bluff
            what, so = f"something {listener} has done", "unknown"
        return {**got, "claim": what, "price": price, "fits": so, "theirs": read.get("theirs") is not False}
    except Exception:
        return got


ASKS_DEED = """A player in a story said this to {listener}:
{said}

Which does the player want?
"deed": {listener} to get up and go somewhere, or do something with their hands or to somebody else. "Go and tell Ned", \
"come with me", "fetch it", "have it out with her" and "you should apologise to him" are all this.
"words": only for {listener} to tell the player something, here and now. "Tell me who did it" and "did you see her?" \
are this, even with a threat or a mention of other people.

Reply as JSON: want is "deed" or "words"."""
ASKS_SCHEMA = {"type": "object", "properties": {"want": {"type": "string", "enum": ["deed", "words"]}},
               "required": ["want"]}


async def _only_wants_an_answer(judge: LLMClient, listener: str, said: str) -> bool:
    try:
        resp = await judge.complete(ASKS_DEED.format(listener=listener, said=said), schema=ASKS_SCHEMA, max_tokens=30)
        return resp.parsed.get("want") == "words"
    except Exception:
        return False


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


def _place_of(world: World, text: str, person: str) -> str:
    """A place named in the words that carries this person's name."""
    first = actions.norm(world.state.things[person].name).split()[0]
    words = f" {actions.norm(text)} "
    for place in world.module.places.values():
        name = actions.norm(place.name).removeprefix("the ")
        if first in (w.rstrip("s") for w in name.split()) and f" {name} " in words:
            return place.name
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


GOING = 3  # the most that other people's going counts for


def going(world: World, cid: str, pid: str) -> int:
    """Whoever is with the player already, and would see them stay behind: one for each, two for whoever gives the orders."""
    here, law = world.state.things[pid].at, agency.with_power(world, "order")
    along = [p for p, c in world.state.company.items() if p != pid and c.get("with") == cid and world.state.things[p].at == here]
    return min(GOING, len(along) + (law in along))


PARTING = 3  # minutes before somebody told to stop following has gone: long enough to say so
TURNS_READ = 4  # exchanges the reader is shown, enough to follow "him" and a correction


def _talk(world: World, cid: str, pid: str) -> str:
    player, name = world.state.characters[cid].name, world.state.things[pid].name
    if actions.attending(world, cid):
        return "\n".join(world.state.scene_log[-TURNS_READ * 2:]) or "(nothing yet)"
    spoken = [s for s in world.state.held(pid, "memory") if s.source == cid and s.reply][-TURNS_READ:]
    return "\n".join(f'{player}: "{s.said}"\n{name}: "{s.reply}"' for s in spoken) or "(they have only just begun)"


def _found(world: World, cid: str) -> list[str]:
    held = [f"You are holding {e.name}. {e.description}" for e in world.state.things.values()
            if e.kind == "item" and e.at == f"character:{cid}"]
    return [world.module.clues[k].text for k in world.state.characters[cid].clues] + held


async def read(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> dict | None:
    """What is to be weighed in a line. Where evidence is held strictly, talk has nothing weighed in it unless the
    player chose to persuade (D-067): it can only have back what is theirs, or send off who came along."""
    if not world.module.rules.confront:
        return await _read(world, cid, pid, said, judge)
    from . import confront  # it builds on what is here
    pressing = getattr(world, "pressing", None)
    if pressing is None:
        if not confront.owes(world, cid, pid) and not confront.ALONG.search(said):
            return None
        return confront.free(world, cid, pid, await _read(world, cid, pid, said, judge))
    tried = await _read(world, cid, pid, said, judge)
    if want := pressing.get("want"):
        words = re.sub(r"(?i)^\s*say to [^:]{1,40}:\s*", "", said)
        steps = await tasks.read(world, cid, pid, words, judge) if want == "help" else []
        tried = confront.wanted(world, cid, pid, words, pressing, tried, steps)
    if tried and pressing["with"] in (ids := confront.found_ids(world, cid)):
        tried = {**tried, "proof": [*(tried.get("proof") or []), ids.index(pressing["with"]) + 1]}
    return tried


async def _read(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> dict | None:
    """What the player is trying to do to this person, or None for ordinary talk or if the model fails."""
    said = re.sub(r"(?i)^\s*(?:say to|tell) [^:]{1,40}:\s*", "", said) or said  # who it is said to is known already
    if gone := overrides.dismisses(said):
        if world.state.company.get(pid, {}).get("with") == cid:
            return {"act": "part", "stay": gone == "stay", "said": said}
        if overrides.STOP_FOLLOWING.search(said):
            return None  # they are not with the player: there is nothing to talk them into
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
                         deals="\n".join(f"{k}: {d.asks}" for k, d in _open_deals(world, pid).items()) or "nothing",
                         before="\n".join(f"{i + 1}. {b['text']}" for i, b in enumerate(held)) or "nothing")
    try:
        resp = await judge.complete(prompt, schema=SCHEMA, max_tokens=300)
        got = resp.parsed
        if isinstance(got, dict) and got.get("act") in ("work", "open", "go") and not got.get("threat") \
                and overrides.offers_help(said):
            got = {**got, "act": "none", "chore": False}
            if not got.get("claim") and not got.get("deal"):
                return None  # they are offering, not asking: ordinary talk
        if not (isinstance(got, dict) and (got.get("trying") is True or got.get("act") == "work")):
            return None
        if got.get("threat") and str(got.get("tell") or "").strip():
            got = await _held_over(world, cid, judge, person.name, said, got)
        if got.get("act") in ("work", "open", "go"):  # breaking and forcing get read as any of these
            steps = await tasks.read(world, cid, pid, said, judge)
            if got["act"] == "work" or any(x["do"] in tasks.WORK for x in steps):
                # no steps: it is not something anyone can do for you
                got = {**got, "act": "task", "steps": steps, "chore": False}
        deals = _open_deals(world, pid)
        if got.get("deal") not in deals or not await _asks_for(judge, person.name, said, deals[got["deal"]].asks):
            got = {**got, "deal": ""}
        if not (any(got.get(k) for k in ("matter", "threat", "blames", "deal")) or _find(world, str(got.get("about") or ""))) \
                and got.get("act") not in (*ACTS, *favours.ACTS):  # nobody living is meant, so nobody can be turned
            return None  # "I found it": nothing hangs on it, so nothing is rolled
        sends = got.get("act") in (*ACTS, "go")
        if (sends or "?" in said and got.get("act") not in (None, "none")) and not got.get("threat") \
                and await _only_wants_an_answer(judge, person.name, said):
            got = {**got, "act": "none", "target": "", "purpose": ""}
            if not got.get("claim"):
                return None
        if "?" in said and got.get("claim") and not got.get("deal") and not (got.get("threat") and got.get("tell")):
            earlier = "\n".join(s.said for s in world.state.held(pid, "memory") if s.source == cid)[-400:]
            if await _only_asked(judge, earlier, said, str(got["claim"])):
                got = {**got, "claim": "", "about": "", "matter": "", "proof": [], "blames": "", "harms": False}
                if not got.get("threat") and got.get("act") not in (*ACTS, *favours.ACTS):
                    return None
        got = {**overrides.giving_not_asking(said, got), "said": said}
        if got.get("chore") and not got.get("deal"):
            got = await _chore(world, cid, pid, said, judge, got)
        return got
    except Exception:
        return None


async def _chore(world: World, cid: str, pid: str, said: str, judge: LLMClient, got: dict) -> dict:
    """What takes more than one of the plain favours is read into steps."""
    steps = await tasks.read(world, cid, pid, said, judge)
    plain = len(steps) == 1 and (steps[0]["do"] in ("go", "open") or steps[0]["do"] == "give"
                                 and tasks._who(world, cid, steps[0]["to"]) == cid)
    if not steps or plain:
        return got
    return {**got, "act": "task", "steps": steps}


def _open_deals(world: World, pid: str) -> dict:
    return {k: d for k, d in world.module.deals.items()
            if d.who == pid and k not in world.state.deals and actions.holds(world, d.when)
            and not (d.opens and (d.opens in world.state.opened or d.opens in world.state.broken))}


def bargain(world: World, cid: str, pid: str, key: str) -> tuple[list[str], str]:
    """Asked to agree to something that counts. Weighed the same however often: only something new changes it."""
    s, deal, name = world.state, world.module.deals[key], world.state.things[pid].name
    known = [k for k in deal.knows if k in s.characters[cid].clues]
    if deal.knows and not known:
        return ([f"{name} will not hear of it. You have nothing yet to press them with."],
                f"You will not agree to {deal.asks}, and see no reason why you should.")
    sheet = actions.sheet(world, cid)
    mods = {"what you can back it with": 2 * min(len(known), 2), "what they think of you": s.regard_of(pid, cid)}
    mods |= {e.why: e.by for e in deal.eases if actions.holds(world, e.when)
             and (not e.who or e.who in s.things and s.things[e.who].at in e.at)}
    dice = _dice(f"{cid}:{pid}:deal:{key}")
    mine = sheet["skills"].get("Persuasion", 0) + sheet["abilities"].get(rules.ability_for(world.module, "Charisma"), 0)
    if dice + mine + sum(mods.values()) < BELIEVES + deal.hard and actions.ready(world, cid, "silver_tongue"):
        actions.spend(world, cid, "silver_tongue")
        dice = max(dice, _dice(f"{cid}:{pid}:deal:{key}:again"))
    total, need = dice + mine + sum(mods.values()), BELIEVES + deal.hard
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    notices = [f"Roll: {dice} + {mine}{'; ' + against if against else ''} = {total} (needs {need}): "
               f"{name} {'agrees' if total >= need else 'will not agree'}."]
    if total < need:
        return notices, f"You will not agree to {deal.asks}. Refuse in your own way, and promise nothing."
    return (notices + agree(world, cid, key),
            f"You agree to {deal.asks}, here and now and without new conditions. Give your word as your temper has it.")


def agree(world: World, cid: str, key: str) -> list[str]:
    """What was agreed to is now so."""
    deal = world.module.deals[key]
    world.commit(Event(type="agreed", character=cid, data={"deal": key}))
    for stake, to in deal.sets.items():
        world.commit(Event(type="changed", character=cid,
                           data={"stake": stake, "to": to, "news": deal.entry, "gone": []}))
    out = [f"Journal: {deal.entry}"]
    if deal.opens:
        world.commit(Event(type="opened", character=cid, data={"item": deal.opens}))
        bar, name = world.state.things[deal.opens].name, world.state.things[deal.who].name
        if deal.to:
            world.commit(Event(type="came_out", character=cid, data={"person": deal.who, "to": deal.to}))
        here = world.state.characters[cid].place == deal.to
        out.insert(0, f"The lock of the {bar} turns, and {name} comes out." if here
                   else f"Somewhere behind {name}'s voice a lock turns: they have opened the {bar}.")
    return out


def turned_down(show: str) -> bool:
    """Has this answer just refused what was asked? Then nothing in it binds them to doing it."""
    return NOT_DOING in show or CANNOT in show


def sway(world: World, cid: str, pid: str, got: dict) -> tuple[list[str], str]:
    """Weigh one attempt and record what came of it. Returns (notices, what the person is now to show)."""
    from . import blackmail  # it builds on what is here
    if got.get("act") == "part":  # they came because they were asked to, so being asked to stop is enough
        world.commit(Event(type="parted", character=cid, data={"who": pid, "stay": got["stay"], "until": world.state.minute
                                                               + (favours.THERE if got["stay"] else PARTING)}))
        name = world.state.things[pid].name
        return [f"{name} {'will wait here' if got['stay'] else 'will stop following you'}."], (
            "You have been going about with them because they asked you to, and now they ask you to "
            + ("wait here. You agree to." if got["stay"] else "stop. You do, and go back to your own business.")
            + " Say so in a sentence, in your own way. Do not deny that you were with them.")
    if blackmail.is_one(got):
        return blackmail.weigh(world, cid, pid, got)
    if (key := str(got.get("deal") or "")) in _open_deals(world, pid):  # whatever else was said is weighed first
        notices, show = sway(world, cid, pid, {**got, "deal": "", "act": "none"})
        if got.get("threat") and world.module.deals[key].opens:
            return notices, f"{show} You will not open up for a threat: you stay where you are.".strip()
        more, settled = bargain(world, cid, pid, key)
        if key in world.state.deals and world.module.deals[key].opens:
            show = ""  # they have opened up: what they make of each thing said no longer shapes the reply
        return notices + more, " ".join(x for x in (show, settled) if x)
    s, name = world.state, world.state.things[pid].name
    player = s.characters[cid].name
    held = s.beliefs.get(pid, [])
    claim = " ".join(str(got.get("claim") or "").split())[:200]
    about, target = _find(world, str(got.get("about") or "")), _find(world, str(got.get("target") or ""))
    act = got.get("act") if got.get("act") in ACTS and target and target != pid else ""
    deed = got.get("act") if got.get("act") in favours.ACTS else ""
    what = str(got.get("target") or "").strip()
    theirs = _place_of(world, f"{what} {got.get('said') or ''}", target) if target else ""
    if deed == "task":
        what, act = got["steps"], ""
    if theirs and deed != "task" and (deed == "go" or act == "visit"):  # "go up to Ned's barn" is the barn, wherever Ned is
        deed, what, act = "go", theirs, ""
    elif deed == "go" and target and target != pid:  # "go to Pardew" is going to see him
        act, deed = "visit", ""
    purpose = " ".join(str(got.get("purpose") or "").split())[:200] if act in ("confront", "tell", "visit") or deed == "go" else ""
    purpose = re.sub(r"(?i)\bthe player\b", player, purpose)  # nobody in the story knows of a player
    tone = got.get("tone") if got.get("tone") in TONES else "asking"
    words = re.sub(r"^\s*say to [^:]{1,40}:\s*", "", str(got.get("said") or ""), flags=re.I)[:240]
    then, then_what = "", ""
    if deed and deed != "task" and (doer := _find(world, str(got.get("doer") or ""))) and doer != pid:  # they are to get it out of someone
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
    if act == "come" and s.company.get(pid, {}).get("with") == cid and not claim and not threat:
        return [], "You are already going along with them."
    if not claim and not act and not deed:
        return [], ""
    owns = ("", "")
    moves_them = matter and any(m.who == pid and m.matter == matter for m in world.module.moves.values())  # that way is settled
    if claim and about == pid and harms and not act and not deed and not moves_them:  # will they own to it?
        owns = admission(world, cid, pid)
    if about == pid and not matter and not act and not deed and not owns[0]:  # nothing they could give up
        return [], ""

    sheet = actions.sheet(world, cid)
    skill = sheet["skills"].get("Persuasion", 0)
    ability = sheet["abilities"].get(rules.ability_for(world.module, "Strength" if threat else "Charisma"), 0)
    loyalty = -feeling(world, pid, about) if about and about != pid and harms else 0
    mods = {"what they know": 0 if owns[0] else FITS.get(got.get("fits"), 0),
            "what suits them": 0 if owns[0] else SUITS.get(got.get("suits"), 0),
            "what you can back it with": 2 * min(backing, 2),
            "what they think of you": s.regard_of(pid, cid), "what they think of the other": loyalty}
    if act == "come" or deed:
        from . import suspicion  # it builds on what is here
        if doubt := suspicion.wary(world, pid, cid):
            mods["they suspect you"] = doubt
    if deed == "come":
        mods["who is going already"] = going(world, cid, pid)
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
    if deed == "give" and not threat and (back := favours.can(world, cid, pid, deed, what)[0]) \
            and actions.lent(world, cid, pid, back["item"]):
        settled = True  # yours, lent for the job: no talking round is needed
    dice = _dice(f"{cid}:{pid}:{deed}:{what}" if deed else f"{cid}:{pid}:{s.minute}:{claim}:{act}")
    if settled is None and not threat and dice + ability + skill + sum(mods.values()) < BELIEVES \
            and actions.ready(world, cid, "silver_tongue"):
        actions.spend(world, cid, "silver_tongue")
        dice = max(dice, _dice(f"{cid}:{pid}:{deed}:{what}:{s.minute}:again"))
    total = dice + ability + skill + sum(mods.values())
    held_as = "believe" if total >= BELIEVES else "are not sure about" if total >= UNSURE else "do not believe"
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    if world.module.rules.confront and (held_as == "believe" or settled):  # won over, they take your evidence along
        from . import confront  # it builds on what is here
        ids = confront.found_ids(world, cid)
        given = [ids[n - 1] for n in got.get("proof") or [] if isinstance(n, int) and 0 < n <= len(ids)]
        if given or got.get("act") == "confront":  # sent with nothing, they get nowhere: no dice for that either
            world.commit(Event(type="armed", data={"person": pid, "evidence": list(dict.fromkeys(given))}))
    notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
               f"(needs {BELIEVES}): {name} {held_as.replace('are', 'is').replace('believe', 'believes')} you."
               .replace("do not believes", "does not believe")]
    if settled is not None:
        notices = [] if settled else [f"{name} will not."]
    if threat and (act or deed):  # nobody is persuaded at knifepoint: they give way or not
        notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
                   f"(needs {BELIEVES}): {name} {'gives way' if total >= BELIEVES else 'stands firm'}."]
    refused = ""
    if deed:
        plan, doing = favours.can(world, cid, pid, deed, what)
        if deed in phones.BY_HAND and phones.apart(world, cid, pid):
            plan, doing = None, "cannot do that from where you are"
        if not plan:  # nothing of the sort they could do: take it as ordinary talk
            if not claim and not act and not threat:  # a threat is felt whatever it asks
                # said by the game: a model told "cannot" has them do it anyway
                no = [f"{name} will not do that."] if world.module.rules.confront else []
                return [f"{name} cannot help with that."] if deed == "task" else no, (
                    f"{CANNOT}you {doing}. Say so in your own way, and do not "
                    "show yourself doing it or setting off. Give no other reason, and say nothing new about the thing, "
                    "what it is made of, what tool it would take or where else there might be a way.")
            if world.module.rules.confront:
                notices.append(f"{name} will not do that.")
                refused = f"{CANNOT}you {doing}. Say so in your own way, and do not agree to it or set off."
            deed = ""
            if threat and not act:  # frightened perhaps, but there is nothing for them to give way over
                notices = [n.replace("gives way", "is frightened, but cannot do what you ask") for n in notices]
    if deed:
        need = BELIEVES + favours.COST[deed]
        agreed = bool(plan) and (total >= need if settled is None else settled)
        again = f"{name} has turned this down before, and nothing has changed." if plan and not agreed and settled is None and any(
            e.type == "refused" and e.character == cid and e.data["who"] == pid and e.data["what"] == doing
            and e.data.get("total", total - 1) >= total for e in world.history()) else ""
        if plan and not agreed:
            world.commit(Event(type="refused", character=cid, data={"who": pid, "what": doing, "total": total}))
        if not claim and settled is None:
            notices = [] if not plan else [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = "
                                           f"{total} (needs {need}): {name} {'will' if agreed else 'will not'}."]
        elif claim and plan:
            notices.append(f"To do as you ask takes {need}: {name} {'will' if agreed else 'will not'}.")
        if again:
            helps = "something else to back it up, being better liked" + (", or more people already going with you" if deed == "come" else "")
            notices.append(f"{again} What could change it: {helps}.")

    accused = about == pid and harms
    if owns[0]:
        need = BELIEVES + OWN
        notices = [f"Roll: {dice} + {ability + skill}{'; ' + against if against else ''} = {total} "
                   f"(needs {need}): {name} {'gives in' if total >= need else 'will not own to it'}."]
        world.commit(Event(type="felt", data={"person": pid, "toward": cid, "delta": -1}))
        world.commit(Event(type="believed", data={"person": pid, "text": claim, "held": "are accused of", "about": about,
                                                  "from": player, "backing": backing, "matter": matter, "harms": True}))
        if total < need:
            return notices, "You are accused of this and you will not own to it. Deny it or dodge, as your temper has you."
        more, show = own_up(world, cid, pid, *owns)
        return notices + more, show
    if accused and not threat:  # nobody is told they "believe" they did it: their reply is the answer
        notices = []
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

    if claim and held_as == "believe" and about != pid and not accused:
        from . import confront, suspicion  # they build on what is here
        ids = confront.found_ids(world, cid)
        notices += suspicion.told(world, cid, pid, about, claim, backing, harms,
                                  [ids[n - 1] for n in got.get("proof") or [] if isinstance(n, int) and 0 < n <= len(ids)])
    if claim:
        world.commit(Event(type="believed", data={"person": pid, "text": claim, "held": held_as, "about": about,
                                                  "from": player, "backing": backing,
                                                  "matter": matter, "harms": harms}))
        if held_as == "believe" or accused:
            notices += stir(world, pid, matter)
    if claim and harms and about and about != pid:
        notices += blackmail.spend(world, cid, pid, about)
    if deed:
        if agreed:
            favours.do(world, cid, pid, {**plan, "words": words, **({"purpose": purpose} if purpose else {})})
            notices.append(favours.told(world, cid, pid, plan))
            if deed == "go" and purpose:
                notices += _arrive(world, cid, pid, plan["place"], purpose, words, tone, player if threat else "")
    if claim and held_as == "believe":
        notices += needs.told(world, cid, pid, matter)
        if culprit := _find(world, str(got.get("blames") or "")):
            notices += needs.blamed(world, cid, pid, culprit)
    willing = total >= BELIEVES and (held_as == "believe" or threat or not claim) if settled is None else settled
    if act == "visit" and tone == "asking" and claim and not threat:  # doubt is reason enough to go and find out
        willing = total >= UNSURE
    if not act and held_as == "believe" and harms and about and about != pid:
        here = s.things[pid].at == s.things[about].at and world.module.people[pid].bold > -2
        if here or feeling(world, pid, about) <= -2:
            act, target, willing = "confront", about, True  # nobody had to ask
    elif act and not willing:
        act = ""
    if act == "confront" and world.module.rules.confront and not threat and target in world.module.people \
            and not (claim and about == target and held_as == "believe"):
        from . import confront  # it builds on what is here
        if not any(confront.bears(world, target, k) for k in world.state.armed.get(pid, [])):  # nobody goes with nothing (D-081)
            act = ""
            notices.append(f"{name} will not have it out with {s.things[target].name} without something that has to do with them.")
    show = [refused] if refused else []
    moved = any("means to do something about it" in n for n in notices)
    if claim:
        show.append(f"You {held_as} this: {claim}" if not accused else
                    f"You are being accused: {claim} Answer it as your own interest and temper would have you.")
        if held_as == "believe" and not accused:
            show.append("Your words must say outright that you believe it, however careful you usually are: no doubting it and no "
                        "asking for more proof. What to do about it is another matter, and you may say so.")
    if moved:
        show.append("It has got to you and you are going to act on it: you take it as true: you do not deny or doubt it or ask to see for yourself, though you need not say more.")
    if deed:
        when = (f"You agree, now, to {doing}. You have not moved or started yet, so end where you are, before doing "
                "any of it." if deed == "task" else
                f"It happens now, in this very moment, as your answer to them and never before: you {doing}. Show "
                "yourself doing it as you speak.")
        show.append(f"{when} ({favours.done(world, cid, pid, plan)})" if agreed else
                    f"{NOT_DOING}{doing}. Give your own reason if you like, but state nothing new about the thing, the "
                    "place or what happened there.")
    if act:
        force = max(0, total - BELIEVES) if settled is None else 0
        ask = {"act": then, "what": then_what, "force": force} if then else None
        # an errand never goes out empty: with no statement drawn from it, it carries the player's own words
        reason = claim or purpose or (f'what {player} said to {name}: "{words}"' if words else "")
        notices, decided = _decide(world, cid, pid, act, target, reason, notices, ask, force,
                                   target if act == "confront" and (harms or got.get("blames")) else "",
                                   hearsay=not claim or (act == "visit" and tone != "hostile"), purpose=purpose, tone=tone,
                                   threatened=player if threat else "", words=words)
        show.append(f"{decided} Put no condition or price of your own on it.")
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
            notices += _report(world, cid, pid, words)
    return notices, " ".join(show)


def _named(world: World, pid: str, text: str) -> bool:
    entity = world.state.things[pid]
    return any(re.search(rf"\b{re.escape(n)}\b", text, re.I) for n in (entity.name, *entity.aliases))


def _arrive(world: World, cid: str, pid: str, place: str, purpose: str, words: str, tone: str,
            threatened: str) -> list[str]:
    """Sent to a place to do something: they take it up with whoever it concerns there, or else they look."""
    s = world.state
    asked = f"{purpose} {words}"
    there = [o for o in _people(world) if o != pid and s.things[o].at == place and o not in s.gone]
    blamed = {b["about"] for b in s.beliefs.get(pid, []) if b["held"] == "believe"}
    who = next((o for o in there if _named(world, o, asked)), "") or next((o for o in there if o in blamed), "")
    if who:
        act = "confront" if who in blamed else "visit"
        return _decide(world, cid, pid, act, who, purpose, [], purpose=purpose, tone=tone, hearsay=True,
                       threatened=threatened, words=words)[0]
    sought = [i for i, e in s.things.items() if e.kind == "item" and _named(world, i, asked)]
    if sought:  # what is in plain sight is found; what is hidden is not found for you
        found = [i for i in sought if s.things[i].at == place and s.things[i].hidden is None]
        world.commit(Event(type="looked", character=cid, data={"who": pid, "place": place, "sought": sought,
                                                               "found": found}))
    return []


def _report(world: World, cid: str, pid: str, said: str = "") -> list[str]:
    """Someone who stood up to a threat, and is not timid, takes it to whoever can give orders."""
    s = world.state
    law = agency.with_power(world, "order")
    if world.module.people[pid].bold < 0 or not law or law == pid or any(i["person"] == pid for i in s.intents):
        return []
    there = s.things[law].at
    if not there:
        return []
    world.commit(Event(type="intends", data={
        "person": pid, "act": "tell", "target": law, "text": f"{s.characters[cid].name} threatened me." + (
            f' It was just now, in front of both of us, and these were the words: "{said}"' if there == s.things[pid].at and said else ""),
        "from": s.characters[cid].name, "now": _free(world, pid), "matter": "", "force": OWN, "about": "",
        "due": s.minute + (0 if there == s.things[pid].at else agency.hurry(world, pid, there))}))
    return [f"{s.things[pid].name} means to take this to {s.things[law].name}."]


def _decide(world: World, cid: str, pid: str, act: str, target: str, claim: str,
            notices: list[str], ask: dict | None = None, force: int = 0, over: str = "",
            hearsay: bool = False, purpose: str = "", tone: str = "", threatened: str = "",
            words: str = "") -> tuple[list[str], str]:
    decided = f"You have decided to {_plan(world, act, target)}, and you say so."
    if act == "confront" and world.state.things[target].at == world.state.things[pid].at:  # it is the next thing that happens
        decided += (f" {world.state.things[target].name} is here, and you are about to do it here and now, in front of whoever is here. "
                    "Do not say that it will be later, somewhere else or in private.")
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
                                             **({"threatened": threatened} if threatened else {}),
                                             **({"words": words} if words else {})}))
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
        # giving in is owning up: only what gives away something they did, never whatever else they might do
        if move.who == pid and move.confesses and key not in s.pending and key not in s.made \
                and actions.holds(world, move.when):
            return "move", key
    for key, clue in world.module.clues.items():
        if clue.catches and world.module.rules.confront:
            continue  # there, only the evidence that breaks a lie gets the truth out of anybody (rpg/confront.py)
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
    if not matter:  # about nothing in particular: a move with no matter of its own is not set off by it
        return []
    stirred = [k for k, move in world.module.moves.items() if move.who == pid and move.matter == matter]
    for key in wants.pick(world, stirred):
        wants.resolve(world, "", key)
        notices.append(f"{s.things[pid].name} looks like someone who means to do something about it.")
    return notices


def with_player(world: World, move) -> bool:
    """Were they talking to the player too lately to have walked to where this is done?"""
    s, at = world.state, world.state.things[move.who].at if move.who else ""
    return bool(move.masked and move.at and at and at != move.at and any(
        c.talking_to == move.who and s.minute - c.spoke_at < agency.travel(world, at, move.at) for c in s.characters.values()))


def moves_due(world: World) -> list[tuple[str, bool]]:
    """Make the moves whose time has come. Returns (move id, whether it still could be done)."""
    out = []
    wants.stir_world(world)
    for key, due in sorted(world.state.pending.items(), key=lambda x: (x[1], x[0])):
        s, move = world.state, world.module.moves[key]
        if move.before and s.minute >= world.module.start_minute + move.before:
            world.commit(Event(type="resolved", data={"move": key, "done": False, "until": s.minute}))
            continue
        alone = move.meets and move.meets not in s.gone and s.things[move.meets].at != move.at
        along = s.company.get(move.who)
        if along and s.minute < along["until"] and s.things[move.who].at != move.at:
            continue  # they said that they would come with you, and they do that first
        if move.who in actions.seated(world) or s.ending is not None or s.minute < due or actions.confined(world, move.who) or alone:
            continue
        done = move.who not in s.gone and move.meets not in s.gone and actions.holds(world, move.when) and not wants._overtaken(world, move)
        if done and move.pressed:
            from . import suspicion  # it builds on this
            done = suspicion.pressed(world, move.who)
        if done and with_player(world, move):
            world.commit(Event(type="hurried", data={"move": key, "due": s.minute + agency.travel(world, s.things[move.who].at, move.at)}))
            continue
        if done and wants.not_yet(world, key, due):
            continue
        fell = wants.lot(world, key) if done and move.draws else ""
        if done and move.kills and not fell:
            continue  # nobody it can get at yet
        world.commit(Event(type="resolved", data={"move": key, "done": done, "until": s.minute + STAY,
                                                       **({"drawn": move.draws.get(fell, {})} if done and move.draws else {}),
                                                       **({"killed": fell} if move.kills and fell else {})}))
        if done and (nid := move.meets_want):  # they have seen to it themselves: nothing for the player
            if gift := world.module.needs[nid].gift:
                world.commit(Event(type="npc_took", data={"who": move.who, "item": gift}))
            world.commit(Event(type="fulfilled", data={"need": nid, "how": "theirs", "reward": []}))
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
    planned += [tasks.describe(p) for p in s.plans if p["who"] == pid and p["do"] == "task"]
    lines += [f"You mean to {plan}." for plan in planned]
    lines += word.heard(world, pid)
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
        if (i["person"] == pid and i["act"] != "shun" and i["due"] <= s.minute and pid not in actions.seated(world)
                and s.things[i["target"]].at == s.things[pid].at and i["target"] not in s.gone
                and not actions.confined(world, pid) and agency.free_at(world, pid, s.minute) == s.minute):
            return s.things[i["target"]].name
    return ""


def _home(world: World, place: str, but: str) -> str:
    """Whose room this is: who is blamed for what turns up in it. Where crowds go is nobody's."""
    if world.module.places[place].crowd:
        return ""
    return next((p for p, spec in world.module.people.items()
                 if p != but and spec.place == place and p not in world.state.gone), "")


def _cares(world: World, iid: str) -> list[str]:
    """Who would know this thing on sight, and mind where it is: whoever lacks it, then its owner if it has strayed."""
    spec, out = world.module.items.get(iid), [n.who for k, n in world.module.needs.items()
                                              if n.gift == iid and k not in world.state.needs_met]
    if spec and spec.owner and spec.owner in _people(world) and world.state.things[iid].at != spec.place:
        out.append(spec.owner)
    return out


SAW = 3  # what "I saw it myself" is worth, against a plain say-so

HEARD = """In a story, {speaker} has just said this to {listener}:
"{said}"

People (use these exact names): {people}

Does {speaker} state, as fact, that somebody did something, or that somebody did not? Questions, insults, refusals to \
talk and guesses are not statements of fact.

Reply as JSON.
claim: the fact stated, as one plain sentence naming people, "" if there is none.
did: the name of who it says did the thing ("" if nobody).
cleared: the name of who it says did not do it, or could not have ("" if nobody).
saw: true if {speaker} says they saw or did it themselves."""
HEARD_SCHEMA = {"type": "object", "properties": {"claim": {"type": "string"}, "did": {"type": "string"},
                                                  "cleared": {"type": "string"}, "saw": {"type": "boolean"}},
                "required": ["claim", "did", "cleared", "saw"]}


def _anyone(world: World, cid: str, name: str) -> str:
    return cid if name.strip().lower() == world.state.characters[cid].name.lower() else _find(world, name)


def weigh(world: World, cid: str, listener: str, source: str, claim: str, did: str, cleared: str,
          saw: bool) -> list[str]:
    """Whether somebody takes another character's word, and what follows if they do."""
    s = world.state
    if not claim or listener == did or any(b["text"] == claim for b in s.beliefs.get(listener, [])):
        return []
    fond = max(0, feeling(world, listener, did)) if did else 0
    total = _dice(f"{listener}:{source}:{claim}") + feeling(world, listener, source) + (SAW if saw else 0) - fond
    if total < BELIEVES:
        return []
    name = lambda i: s.characters[i].name if i in s.characters else s.things[i].name  # noqa: E731
    out, here = [], s.characters[cid].place
    if cleared and cleared != listener and any(b["about"] == cleared and b["held"] == "believe"
                                               for b in s.beliefs.get(listener, [])):
        world.commit(Event(type="doubted", data={"person": listener, "about": cleared, "text": claim}))
        world.commit(Event(type="felt", data={"person": listener, "toward": cleared, "delta": 2}))
        if s.things[listener].at == here:
            out.append(f"{name(listener)} thinks again about {name(cleared)}.")
    if not did or did == source:
        return out
    world.commit(Event(type="believed", data={"person": listener, "text": claim, "held": "believe", "about": did,
                                              "from": name(source), "matter": ""}))
    world.commit(Event(type="felt", data={"person": listener, "toward": did, "delta": -2}))
    out.append(f"{name(listener)} now thinks it was {'you' if did == cid else name(did)}.")
    # whoever gives orders does not let it lie: they put it to the one named, once
    if listener == agency.with_power(world, "order") and did != cid and s.things[did].at and not any(
            e.type == "acted" and e.data["person"] == listener and e.data["target"] == did for e in world.history()):
        _decide(world, cid, listener, "confront", did, claim, [], over=did)
    return out


async def overheard(world: World, cid: str, speaker: str, listener: str, said: str, judge: LLMClient) -> list[str]:
    """What one character says to another counts, as what the player says does."""
    names = [e.name for e in (world.state.things[p] for p in _people(world))] + [world.state.characters[cid].name]
    try:
        resp = await judge.complete(HEARD.format(speaker=world.state.things[speaker].name,
                                                 listener=world.state.things[listener].name, said=said,
                                                 people=", ".join(names)), schema=HEARD_SCHEMA, max_tokens=150)
        got = resp.parsed
        claim = " ".join(str(got.get("claim") or "").split())[:200]
        did, cleared = _anyone(world, cid, str(got.get("did") or "")), _anyone(world, cid, str(got.get("cleared") or ""))
    except Exception:
        return []
    return weigh(world, cid, listener, speaker, claim, did, cleared, bool(got.get("saw")))


def testify(world: World, cid: str, witness: str, listener: str, about_what: str) -> list[str]:
    """Asked or accused over a thing, whoever saw what became of it says so."""
    s, out = world.state, []
    things = {i for i, e in s.things.items() if e.kind == "item" and _named(world, i, about_what)}
    blamed = {b["about"] for b in s.beliefs.get(listener, []) if b["text"] == about_what}
    for fact in [f for f in s.facts if f.who == witness and f.how == "saw" and things & set(f.about)]:
        item = s.things[next(i for i in fact.about if i in things)].name
        if cid not in fact.about:
            continue
        did = s.characters[cid].name
        claim = f"{did} had the {item}: {s.things[witness].name} saw it in {did}'s hands."
        for cleared in blamed - {cid, ""} or {""}:
            out += weigh(world, cid, listener, witness, claim, cid, cleared, True)
    return out


def noticing(world: World, cid: str, since: int) -> list[str]:
    """People come upon what has been moved, and draw the obvious conclusion, true or not.

    `since` is how much had happened before this turn: whoever watched you put a thing down is not fooled about it."""
    s, out = world.state, []
    player = s.characters[cid].name
    put = {e.data["item"] for e in world.history()[since:] if e.type in ("dropped", "placed") and e.character == cid}
    for iid in sorted(set(s.handled)):
        thing = s.things.get(iid)
        if not thing or thing.hidden is not None or thing.at not in world.module.places:
            continue
        for pid in _cares(world, iid):
            if s.things[pid].at != thing.at or pid in s.gone or actions.confined(world, pid):
                continue
            place = thing.at
            seen = iid in put and s.characters[cid].place == place
            culprit = "" if seen else _home(world, place, pid)
            need = next((k for k, n in world.module.needs.items()
                         if n.who == pid and n.gift == iid and k not in s.needs_met), "")
            lay = s.placed.get(iid)
            world.commit(Event(type="came_upon", character=cid, data={
                "who": pid, "item": iid, "place": place, "culprit": culprit, "need": need}))
            name = s.things[pid].name
            if s.characters[cid].place == place:
                out.append(f"{name} sees the {thing.name} and takes it up.")
            if culprit:
                claim = f"{s.things[culprit].name} had the {thing.name}."
                if lay:  # where it was, or people talk as though it were in that one's hand
                    claim = (f"{s.things[culprit].name} had the {thing.name}: it was lying {lay[0]} the "
                             f"{s.things[lay[1]].name}, not in anyone's hand.")
                spec = world.module.items.get(iid)
                matter = spec.astray.get(culprit, "") if spec else ""  # some finds mean more than who had it
                world.commit(Event(type="believed", data={"person": pid, "text": claim, "held": "believe",
                                                          "about": culprit, "from": name, "matter": matter}))
                world.commit(Event(type="felt", data={"person": pid, "toward": culprit, "delta": -2}))
                out += stir(world, pid, matter)
                law = agency.with_power(world, "order")  # the timid do not have it out with anyone: they go to tell
                if world.module.people[pid].bold > -2:
                    out += _decide(world, cid, pid, "confront", culprit, claim, [], over=culprit)[0]
                elif law and law not in (pid, culprit) and s.things[law].at:
                    out += _decide(world, cid, pid, "tell", law, claim, [], over=culprit)[0]
            elif seen:
                actions.remember(world, cid, pid, f"You saw {player} leave the {thing.name} there, and took it up.")
            break
    return out


def act_due(world: World) -> list[dict]:
    """Carry out whatever people had decided on and have now got round to. Returns what was done."""
    done, busy = [], set()
    for intent in list(world.state.intents):
        s = world.state
        pid, target = intent["person"], intent["target"]
        if intent.get("key") and accuse.decided(world):  # they suspected somebody, and it is settled who it was
            world.commit(Event(type="unintended", data={"person": pid}))
            continue
        if pid in busy or pid in actions.seated(world) or s.minute < intent["due"] or pid in s.gone or target in s.gone or actions.confined(world, pid):
            continue
        if agency.free_at(world, pid, s.minute) != s.minute:
            continue
        act, text = intent["act"], intent["text"] or "something that has been on their mind"
        where = s.things[target].at
        if not where:
            continue  # they are on the road themselves
        names = {p: s.things[p].name for p in (pid, target)}
        meet = {"there": s.things[pid].at == where, "person": pid, "target": target, "act": act, "at": where, "until": s.minute + STAY,
                "text": intent["text"], **{k: intent[k] for k in ("purpose", "tone", "threatened", "words") if k in intent}}
        busy.add(pid)  # one errand at a time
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
                                                          "about": intent.get("about") if act == "tell" else "",
                                                          "from": names[pid],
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
            if act == "confront" and world.module.rules.confront:
                from . import confront  # it builds on this
                if settled := confront.relay(world, pid, target):
                    meet["settled"], gives = settled, bool(settled["truth"])
                if intent.get("key") and not (settled and settled["evidence"]):  # over something of their own
                    from . import suspicion
                    meet["settled"] = suspicion.settle(world, pid, target, intent["key"])
                    gives = meet["settled"]["how"] == "owned"
            world.commit(Event(type="acted", data={**meet, "gives": gives}))
            if intent.get("ask") and gives:
                favours.do(world, cid, target, plan)
            actions.remember(world, cid, target, f"{names[pid]} {verb}: {text}"
                             + ("" if intent.get("own") else f" They had it from {intent['from']}."))
            actions.remember(world, cid, pid, f"Since then you have been to {names[target]}, so that is done: you said "
                                              f"your piece to them about this: {text}")
            testify(world, cid, target, pid, text)  # the one come to says what they themselves saw
            if act == "tell" and held == "believe" and intent.get("about") not in ("", None, pid, target):
                if target == agency.with_power(world, "order") and s.things[intent["about"]].at:
                    _decide(world, cid, target, "confront", intent["about"], text, [], over=intent["about"])
        done.append({**intent, "at": where})
    return done
