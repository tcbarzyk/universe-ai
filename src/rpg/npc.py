"""People: how they speak, and what they know.

A person's prompt contains only their own persona (including their secret), their own
memories, and what they can see. They never get other people's secrets or memories.
The model only produces words: it cannot move things or change the world.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass

from orchestrator.llm import LLMClient

from . import accuse, actions, agency, leverage, needs, onair, phones, suspicion, sway
from .save import World
from .world import CARRIED

TURNS = 2  # recent exchanges fed back as dialogue turns. More makes the model imitate and copy its own replies (6: half copied one, tested)
WEIGHTY = 4  # such memories are kept however old they are
SINCE = 30  # minutes after which somebody is reminded that time has passed
MEMORY_WINDOW = 14  # most recent memories put in the prompt (older ones are not yet summarised)
SILENT = "SILENT"
ACCOUNT_TURNS = 6  # people with an account run on a stronger model, which can hold a longer thread without copying itself

SWEARING = ("Swearing is ordinary talk here: nobody remarks on it, minds it or asks for better language. "
            "They answer what was meant, and an insult still lands as an insult.")

PERSONA = """You are {name}, a person in {setting}. {description}{character}
Your past (this is true of you; answer questions about yourself from it, briefly and in your own words, and add no \
major facts beyond it):
{background}
What you want: {want}
People and ties in your life:
{ties}
How you are: {temperament}
How you talk: {voice}
Samples of your style (never quote or echo them; say new things in this manner):
{lines}
{regard}
What you know or believe (you may be mistaken):
{knows}
{secret}

""" + SWEARING + """ {speech} Let your temperament and voice shape every reply, in 1 to 3 sentences, spoken words only \
(no stage directions, no actions in asterisks). Answer what you were asked. Let your feelings about this person and anything you remember \
about them show in how you answer, and never repeat an earlier reply of yours. You may hold opinions, repeat \
hearsay as hearsay, be wrong, or lie if it serves you. Beyond what is written here, don't make up new events; say you haven't heard. \
Never claim to have seen or done anything with this person that is not in your memories. You cannot hand \
over, take or fetch anything yourself, follow anyone, leave, go and look at things or act later; don't claim to or promise to. Don't invent names, relatives, officers or old promises. If you want their help with a job, ask only for what you have been told will get it done. Never ask them to hold something, to assist you or to do it in stages unless you have been told that is how it is done, and never make up a condition for giving back what they handed you. {deals} Never mention being an AI or a game.
You don't know whether the person before you is a man or a woman unless they have said, so avoid gendered \
forms of address. Use their name if you know it, or a neutral word suited to your world.

Everything around here (only these exist; never send anyone to a place, service or person not on this list, and if asked \
for something not here, say you know of nowhere that has it):
{directory}

{now}

{refers}

Where you are: {place}. It is {time}.
You are talking with {speaker}{carrying}. They may describe what they say rather than quote it
(for example "ask about their work"): answer as if they had said it.

What you remember (oldest first):
{memories}"""


def ties(world: World, pid: str) -> str:
    out = []
    dead = {world.state.things[p].name for p, known in actions.the_dead(world).items() if known}
    for text in world.state.ties(pid):
        other = next((t for t in world.state.statements if t.kind == "link" and t.text == text), None)
        absent = [world.state.things[o].name for o in (other.about if other else []) if o != pid
                  and world.state.things[o].kind == "person" and not world.state.things[o].at]
        out.append(f"- {text}" + (f" ({', '.join(absent)} is {'dead' if set(absent) <= dead else 'not here and out of reach for now'}.)" if absent else ""))
    return "\n".join(out) or "- None that matter."


def recent_exchanges(world: World, cid: str, pid: str, turns: int = TURNS):
    return [s for s in world.state.held(pid, "memory") if s.source == cid and s.reply and s.minute > accuse.since(world)][-turns:]


def _ago(minutes: int) -> str:
    return f"{minutes} minutes" if minutes < 90 else f"{round(minutes / 60)} hours"


def _dated(world: World, memory) -> str:
    """A memory with its age: without it "ten more minutes" is said again hours later."""
    gone = world.state.minute - memory.minute
    return memory.text if gone < SINCE else f"({_ago(gone)} ago) {memory.text}"


def _since(world: World, cid: str, pid: str) -> str:
    """The same for the talk that goes in as turns of dialogue, which carry no times."""
    last = recent_exchanges(world, cid, pid, 1)
    if not last or (gone := world.state.minute - last[-1].minute) < SINCE:
        return ""
    return (f"\n\nYou last spoke with {world.state.characters[cid].name} {_ago(gone)} ago. Anything you said then "
            f"would happen in a while has had that long: it is no longer \"nearly\" or \"in a few minutes\".")


def _regard(world: World, cid: str, pid: str) -> str:
    name = world.state.characters[cid].name
    return f"Right now you are {actions.regard_label(world.state.regard_of(pid, cid))} {name}."


def directory(world: World) -> str:
    m = world.module
    places = ", ".join(p.name for p in m.places.values())
    people = "; ".join(f"{p.name} ({actions.claimed(world, k).replace("your", "their") or m.places[p.place].name})" for k, p in m.people.items() if p.place)
    return f"Places: {places}. People: {people}."


def deals(world: World, pid: str) -> str:
    lines = actions.offer_lines(world, pid)
    if not lines:
        return "You have nothing to trade or give."
    return ("The only exchanges you will make are: " + "; ".join(lines) + ". Say so plainly if asked or if it suits you; "
            "nothing else can be bought, bartered or earned from you, and the player agrees by saying they accept. Never name "
            "a price or a sum of money: the player is shown what things cost.")


MANNER = {
    "free": "You have time to talk.",
    "busy": "You are busy: keep it short, carry on with your work, and put them off if it is not worth stopping for. "
            "You will next have time in about {hours}.",
    "asleep": "They have just woken you. You are groggy and not pleased to be disturbed.",
}


def now_lines(world: World, pid: str) -> str:
    block = actions.current_block(world, pid)
    if block is None:
        run = world.state.running
        if not run or actions.overtaken(world, run["id"]) or world.state.things[pid].at != world.module.happenings[run["id"]].at:
            return actions.why_here(world, pid)
        happening = world.module.happenings[run["id"]]
        seen = " ".join(stage.text for stage in happening.stages[:run["stage"] + 1])
        scene = f"Right now, around you, this is happening: {actions.told_of(world, run['id'], seen)}"
        return "\n".join(x for x in (actions.why_here(world, pid), scene) if x)
    hours = ""
    if block.state == "busy":
        minutes, _ = actions.next_free(world, pid)
        hours = f"{max(1, round(minutes / 60))} hour(s)"
    day = "; ".join(actions.day_lines(world, pid))
    return (f"Right now you are {block.doing}. {MANNER[block.state].format(hours=hours)}\n"
            f"Your usual day (answer truthfully if asked when or where to find you): {day}.")


def _refers(world: World, cid: str, pid: str) -> str:
    """Who they may send the player to. Never someone already spoken with, so nobody is bounced back and forth."""
    person = world.module.people.get(pid)
    heard = {m.holder for m in world.state.statements if m.kind == "memory" and m.source == cid and m.said}
    left = [f"{world.module.people[o].name}, for {what}" for o, what in (person.refers.items() if person else ())
            if o not in heard]
    if not left:
        return "Do not send them on to anyone else: tell what little you can, or say you do not know."
    return ("Only if you truly have nothing to tell them yourself, you may name who would know better: "
            + "; ".join(left) + ". Name nobody else for this, and do not do it in every reply.")


TELLER = """You are {name}, a person in {setting}. {description}{character}
How you are: {temperament}
How you talk: {voice}
Your past: {background}
Samples of your style (never quote or echo them):
{lines}

What you know. This is all of it:
{account}
{revealed}
What you want: {want}
{secret}
People and ties in your life:
{ties}
{regard}

Everything around here (only these exist): {directory}
{deals}
{now}
Where you are: {place}. It is {time}. You are talking with {speaker}{carrying}.
What you remember (oldest first):
{memories}

Rules:
- """ + SWEARING + """
- Answer what they actually ask. If something you know bears directly on the question, including a version that differs \
from what people usually say, tell it. Do not wander into other matters they have not touched.
- One or two sentences. When they ask for a story, or ask you to go on with one, take what it needs, under 180 words.
- {speech} Write only the words you say aloud: no actions, gestures or asterisks.
- What is written above is all you know. For any other detail about the past, people, places or objects, say you do \
not know. You may guess if it plainly sounds like a guess. Never add to what someone else told you or saw.
- You cannot hand over or fetch anything, go anywhere, look into things or act later, so do not say or promise you will.
- If you want their help with a job, ask only for what you have been told will get it done. Never ask them to hold something, to assist you or to do it in stages unless you have been told that is how it is done, and never make up a condition for giving back what they handed you.
- You do not know whether they are a man or a woman unless they have said. Never mention being an AI or a game."""


OUT = "What you kept to yourself is out, and you no longer hide it: {}"
GUARDED = ("Your secret: {}\nGuard your secret. Never volunteer it. Deflect, change the subject or lie about it; let "
           "something slip only if the other person has real evidence or has earned deep trust.")
KEPT_BACK = ("What you keep to yourself: {} Guard it: never volunteer it, and let something slip only to someone with "
             "real evidence or deep trust.")


def _secret(world: World, pid: str, guarded: str, none: str) -> str:
    private = world.state.things[pid].private
    if private and actions.owned_up(world, pid):
        return OUT.format(private)
    return guarded.format(private or none)


@dataclass(frozen=True)
class Sheet:
    """What is so about one person just now. Every prompt that speaks for them is filled from this and nothing else
    about them, so that the two cannot tell different stories. They differ only in what they ask the model to do."""

    character: str  # the author's note on who they are
    temperament: str
    voice: str
    samples: list[str]
    want: str
    background: str
    account: str
    revealed: list[str]  # gated passages this player has now opened
    held_back: int
    beliefs: list[str]
    out: str  # what they were hiding, once it is known. An unrevealed secret is never on the sheet
    ties: str
    deals: str
    thoughts: str  # what they have been persuaded of, and mean to do
    stands: list[str]
    trouble: str
    hurt: str
    meaning: str
    memories: list[str]
    weighty: list[str]  # of what they heard, what was said when somebody was pressed


def sheet(world: World, cid: str, pid: str, skip: set[int] = frozenset(), fresh: set[str] = frozenset(), mood: str = "") -> Sheet:
    """`skip` and `fresh` are memories the prompt already carries some other way. `mood` leaves off whom they suspect when the talk is of
    something else ("light"), and what they are after and mean to bring up too ("quiet"; rpg/theory.py)."""
    thing, spec = world.state.things[pid], world.module.people.get(pid)
    told, held_back = actions.secrets_open(world, cid, pid)
    kept = [s for s in world.state.held(pid, "memory") if id(s) not in skip and s.text not in fresh and not accuse.over(world, s)]
    remembered = [_dated(world, s) for s in kept]
    weighty = [_dated(world, s) for s in kept if s.note == "weighty"]
    if quiet := mood == "quiet":  # a few minutes in which none of it is on their mind
        remembered = weighty = []
    if new := accuse.turned(world, pid):  # nothing written for whom they passed as is so: what was settled says the rest
        return Sheet(
            character=new.persona, temperament=new.temperament, voice=new.voice, samples=list(new.lines), want=new.want, background="",
            account="", revealed=[], held_back=0, beliefs=[actions.by_name(world, x) for x in new.mind], out="", ties="", deals="", thoughts="", stands=[],
            trouble="", hurt="", meaning="", memories=remembered[-MEMORY_WINDOW:], weighty=weighty[-WEIGHTY:])
    return Sheet(
        character=spec.persona.strip() if spec else "", temperament=thing.temperament or "ordinary",
        voice=thing.voice or "plainly", samples=list(thing.lines), want="" if quiet else _still_wants(world, pid), background=thing.background,
        account=spec.account.strip() if spec and not quiet else "", revealed=[] if quiet else told, held_back=held_back,
        beliefs=[] if quiet else [s.text for s in world.state.held(pid, "belief")],
        out=OUT.format(thing.private) if thing.private and actions.owned_up(world, pid) else "",
        ties=ties(world, pid), deals="" if quiet else deals(world, pid), thoughts="" if quiet else sway.mind(world, pid),
        stands=[] if quiet else [*actions.stands(world, pid), *([] if mood else suspicion.lines(world, pid))],
        trouble="" if quiet else (needs.on_their_mind(world, cid, pid) + leverage.on_their_mind(world, cid, pid)).strip(), hurt=_hurt(world, pid),
        meaning=_meaning_to(world, cid, pid), memories=remembered[-MEMORY_WINDOW:], weighty=weighty[-WEIGHTY:])


def _still_wants(world: World, pid: str) -> str:
    """What they are after. Once they have had the very thing it names, they are told so, or they go on asking."""
    want = world.state.things[pid].want
    for nid, need in world.module.needs.items():
        if need.who == pid and nid in world.state.needs_met and need.gift in world.state.things \
                and world.state.things[need.gift].name.split()[-1].lower() in want.lower():
            return f"You wanted this and have had it, so you ask for no more on that account: {want}"
    return want


def recalled(mine: Sheet) -> list[str]:
    """What comes to mind: the weighty things that have fallen out of the latest, then the latest."""
    return [w for w in mine.weighty if w not in mine.memories] + mine.memories


def _teller(world: World, cid: str, pid: str, history: int) -> str:
    person, m = world.state.things[pid], world.module
    scene = actions.observe(world, cid)
    mine = sheet(world, cid, pid, {id(s) for s in recent_exchanges(world, cid, pid, history)})
    told, held_back = mine.revealed, mine.held_back
    revealed = "".join(f"\nYou are now willing to tell this person, if the talk turns to it:\n{t}\n" for t in told)
    if held_back:
        revealed += ("\nThere is something more that you do not tell this person, who has given you no reason to. "
                     "Do not hint at what it is.\n")
    carried = ", ".join(t.name for t in scene.carried)
    return TELLER.format(
        name=person.name, setting=m.setting.description, description=f"{person.description} {actions.showing(world, pid)}".strip(),
        character=f" {mine.character}" if mine.character else "", temperament=mine.temperament, voice=mine.voice,
        lines="\n".join(f'- "{l}"' for l in mine.samples) or "- (none)",
        background=mine.background or "nothing remarkable", account=mine.account,
        revealed=revealed, want=mine.want or "to get by",
        secret=_secret(world, pid, KEPT_BACK, "nothing in particular."),
        ties=mine.ties, regard=_regard(world, cid, pid), directory=directory(world), deals=mine.deals,
        now=now_lines(world, pid), place=_where(world, cid, pid, scene), time=actions.hour(world), speaker=world.state.characters[cid].name,
        carrying=(f", who is carrying: {carried}" if carried and not _phoned(world, cid, pid) else "")
        + seen_of(world, cid, pid, _phoned(world, cid, pid)), speech=m.setting.speech,
        memories="\n".join(f"- {x}" for x in recalled(mine)) or "- You have not met them before.")


def seen_of(world: World, cid: str, pid: str, phoned: bool) -> str:
    """Who this person is speaking with, as far as they can tell: how they know them, and what they can see."""
    name, known = world.state.characters[cid].name, actions.known_as(world, cid, pid)
    see = "" if phoned else actions.appearance(world, cid)
    return "".join((f" About {name}: {known}" if known else "", f" How {name} looks now: {see}" if see else ""))


def has_account(world: World, pid: str) -> bool:
    return pid in world.module.people and bool(world.module.people[pid].account)


SAID_SCHEMA = {"type": "object", "properties": {"told": {"type": "array", "items": {"type": "string"}}},
               "required": ["told"]}

SAID = """Below is what someone just said, and a list of pieces of information. List the ids of those the speaker \
actually conveyed in substance. Hinting, mentioning the subject or saying less than the piece states does not count.

Pieces:
{pieces}

Speaker said: {reply}

Reply as JSON: {{"told": ["<id>"]}}"""


SCENE_MEMORY = 14  # entries of a scene each speaker is given; a ceiling, so a long night costs no more per line


ALOUD = re.compile(r'["\u201c]([^"\u201c\u201d]*)["\u201d]')


def aloud_only(said: str) -> str:
    """Asked for a line, a model may write it in speech marks and tell of itself between them ("Go." My voice is
    steady. "Now."): only what is in the marks was said. Marks round a single word inside a line are part of it."""
    said = re.sub(r"\*[^*\n]{12,300}\*\s*", "", said).strip()  # *sets the jacket down*
    first = ALOUD.match(said)
    if not first or first[1].rstrip()[-1:] not in tuple(".,!?\u2026-\u2014"):
        return said
    marked, rest = ALOUD.findall(said), ALOUD.sub("", said)
    if len(marked) == 1 and len(rest.split()) > len(marked[0].split()) and re.search(r"\b(?:I|me|my|you|your)\b", rest):
        return said  # they echo a word or two of what was said and then answer it: the answer is the line
    return " ".join(q.strip() for q in ALOUD.findall(said) if q.strip())


async def line(world: World, cid: str, pid: str, happening: str, cue: str, client: LLMClient) -> AsyncIterator[str]:
    """What one person says aloud in a scene, having heard what has been said and done so far."""
    log = world.state.scene_log if actions.attending(world, cid) else actions.said_here(world, cid)
    so_far = "\n".join(f"- {entry}" for entry in log[-SCENE_MEMORY:]) or "- nothing yet"
    prompt = (f"[Not spoken to you by anyone. This is happening now, in front of everyone: {happening}\n"
              f"Said and done so far, which you have all seen and heard:\n{so_far}\n\n{cue} "
              "If something just said or done concerns you, answer it. Do not repeat yourself. "
              f"You are {world.state.things[pid].name}: never call yourself by name or answer yourself. "
              "Say only the words you speak aloud, one or two sentences, without your name in front, no actions in asterisks.]")
    said = ""
    async for chunk in client.stream([{"role": "user", "content": prompt}], system=persona(world, cid, pid),
                                     max_tokens=700):  # room for a thinking model to think and still finish
        said += chunk
    if said := aloud_only(said):
        yield said


WHO_SCHEMA = {"type": "object", "properties": {"who": {"type": "array", "items": {"type": "string"}}},
              "required": ["who"]}

WHO = """Several people are gathered. {name} has just said or done this in front of them all: {what}
Present: {present}
Who answers aloud? Whoever is spoken to or accused comes first. Give one name, or two if two are directly concerned.
Reply as JSON: {{"who": ["<name>"]}}"""


async def who_answers(world: World, cid: str, what: str, judge: LLMClient) -> list[str]:
    """Ids of those present who reply to something done in public."""
    people = actions.observe(world, cid).people
    if not people:
        return []
    try:
        resp = await judge.complete(WHO.format(name=world.state.characters[cid].name, what=what,
                                               present=", ".join(p.name for p in people)),
                                    schema=WHO_SCHEMA, max_tokens=80)
        named = [str(x) for x in resp.parsed.get("who", [])] if isinstance(resp.parsed, dict) else []
    except Exception:
        named = []
    found = [p.id for x in named for p in people if actions.norm(x) == actions.norm(p.name)]
    return list(dict.fromkeys(found))[:2] or [people[0].id]


async def conveyed(world: World, offered: list[str], reply: str, judge: LLMClient) -> list[str]:
    """Which of the clues on offer were really spoken. The player's notes never get ahead of the talk."""
    if not offered:
        return []
    pieces = "\n".join(f"{k}: {world.module.clues[k].text}" for k in offered)
    try:
        resp = await judge.complete(SAID.format(pieces=pieces, reply=reply), schema=SAID_SCHEMA, max_tokens=120)
        told = resp.parsed.get("told", []) if isinstance(resp.parsed, dict) else []
    except Exception:
        return []
    return [k for k in offered if k in told]


TROUBLE = """Below is what someone just said aloud, and a list of things that trouble them. List the ids of those that \
the listener now knows about, because the speaker plainly said the main point of it: what they need, or what is worrying them. Small details may be left \
out. A hint, or a passing mention of the same subject, does not count.

Troubles:
{pieces}

Speaker said: {reply}

Reply as JSON: {{"told": ["<id>"]}}"""


async def voiced(world: World, cid: str, pid: str, reply: str, judge: LLMClient) -> None:
    """Put in the journal the troubles they have just spoken of. Asked only until each is known."""
    untold = needs.unvoiced(world, pid)
    if not untold or not reply.strip():
        return
    pieces = "\n".join(f"{k}: {world.module.needs[k].title}" for k in untold)
    try:
        resp = await judge.complete(TROUBLE.format(pieces=pieces, reply=reply), schema=SAID_SCHEMA, max_tokens=80)
        told = resp.parsed.get("told", []) if isinstance(resp.parsed, dict) else []
    except Exception:
        return
    for nid in untold:
        if nid in told:
            needs.hear(world, cid, nid)


# Chat models hand the turn back with a question by habit. Tested: 10 of 24 replies ended in one without this, 3 with it.
NOT_A_HELPER = ("\n\nIf they ask what you meant by something you mentioned, say in plain words what the thing is; you may still refuse to say what is in it or why it matters to you. \n\nYou are a person with your own day to get on with, not a helper. Say your piece and stop. Do not end "
                "by asking them something back or inviting them to say more; ask a question only when you cannot answer "
                "or act without knowing, which is rare. A statement, an opinion, a refusal or saying nothing about the "
                "rest are all good ways to finish. Do not name a price, offer work or set terms for anything unless what "
                "is written above says you do. Nothing is paid, opened or handed over because someone says so: "
                "count only what they are listed as carrying, and send nobody into a room or door that is not a listed "
                "place. Do not say again what you have already said: add to it, or answer "
                "shortly. Never deny having said something that is above as yours. Give only the words you speak: never narrate what you do, and use no "
                "asterisks.")


def _hurt(world: World, pid: str) -> str:
    s = world.state
    attackers = [s.characters[c].name for c, p in s.aimed.items() if p == pid]
    if s.hurt.get(pid, 0) <= s.minute or not attackers or not s.things[pid].at:
        return ""
    return (f"{attackers[0]} attacked you and you are still hurt. You are angry or afraid, and you do not chat or trade "
            "as if nothing had happened.")


def whose(world: World, pid: str) -> str:
    """What is theirs, and what is not, among the things they can see: nobody claims a thing for want of being told."""
    s = world.state
    here = s.things[pid].at
    with_them = {here, *(i for i, e in s.things.items() if e.kind == "person" and e.at == here),
                 *(CARRIED + cid for cid, c in s.characters.items() if c.place == here)}
    mine, theirs, unknown = [], [], []
    for i, e in s.things.items():
        spec = world.module.items.get(i)
        if not spec or spec.owner not in s.things or e.hidden is not None or e.at not in with_them:
            continue
        if spec.owner == pid:
            mine.append(e.name)
        elif pid in (world.module.people if spec.known_to is None else spec.known_to):
            theirs.append(f"the {e.name} is {s.things[spec.owner].name}'s")
        else:
            unknown.append(e.name)
    out = f" Yours, or in your keeping: {', '.join(mine)}." if mine else ""
    out += f" Whose things are whose (not yours): {'; '.join(theirs)}." if theirs else ""
    if unknown:
        out += f" Not yours, and you do not know whose: {', '.join(unknown)}."
    return out


def known_spots(world: World, pid: str) -> str:
    """Where things were put, for those who know: told from the facts, so that nobody has to make a place up."""
    out = []
    for spec in world.module.items.values():
        if pid in spec.spot_known_to and spec.lies:
            how, holder = spec.lies
            out.append(f"the {spec.name} was {how} the {world.module.items[holder].name} in {world.module.places[spec.place].name}")
    return f" Last you knew, {'; '.join(out)}." if out else ""


def left_word(world: World, cid: str, pid: str) -> str:
    """Messages they have left for this player, so that they do not deny them."""
    said = [m["text"] for m in world.state.messages if m["who"] == pid and m["to"] == cid][-2:]
    return "".join(f' You left {world.state.characters[cid].name} this message: "{x}"' for x in said)


def _right_now(world: World, pid: str) -> str:
    """Who is beside them, and whether someone has just hurt them: things nobody would fail to notice."""
    s = world.state
    here = s.things[pid].at
    if not here:  # already on the road
        return ""
    beside = [s.things[p].name for p in s.people_at(here) if p != pid] + \
             [c.name for c in s.characters.values() if c.place == here]
    out = f"\n\nIn the same place as you right now: {', '.join(beside) or 'nobody you know'}."
    mine = [e.name for e in s.things.values() if e.kind == "item" and e.at == pid and e.hidden is None and not e.slot]
    if mine:
        out += f" You have with you: {', '.join(mine)}."
    out += whose(world, pid)
    return out + (f" {hurt}" if (hurt := _hurt(world, pid)) else "")


def _meaning_to(world: World, cid: str, pid: str) -> str:
    """What they will really do about the player, so their talk promises nothing else."""
    s = world.state
    from . import tasks  # it builds on what is here
    if s.company.get(pid, {}).get("with") == cid and s.things[pid].at == s.characters[cid].place:
        return (f"\n\nYou have come along with {s.characters[cid].name}. You are both in {world.module.places[s.things[pid].at].name} now, side by side. "
                "Whatever job you were at before, you have left it, and you are not at it or on your way from it.")
    if (last := recent_exchanges(world, cid, pid, 1)) and world.module.rules.confront and tasks.only_says_so(world, cid, pid, last[-1].reply):
        return (f"\n\nYou said that you were off, and you have not gone: you are still here with {s.characters[cid].name}, and you are staying for now. "
                "Do not say again that you are going, or will be right back.")
    for plan in s.plans:
        if plan["who"] == pid and plan.get("target") == cid:
            return f"\n\nYou mean to {agency.intention(world, plan)}."
    if s.standing.get(cid, 0) or needs.held(world, cid, pid):
        return ("\n\nYou are not going off to report or fetch anyone over this, so do not say or threaten that you "
                "will.")
    return ""


FILLER = set("a an the and or but i you he she it we they is are was be to of in on at for my your his her that this "
             "not no do dont i'm im i'll ill have has had what with so as if me them am".split())


def worn(world: World, pid: str, most: int = 6) -> list[str]:
    """Turns of phrase they have used in more than one reply: what makes a character sound stuck."""
    seen: dict[str, set[int]] = {}
    said = [x.reply for x in world.state.statements if x.holder == pid and x.reply][-12:]
    for n, reply in enumerate(said):
        words = re.findall(r"[a-z']+(?:-[a-z]+)?", reply.lower())
        for i in range(len(words) - 2):
            gram = words[i:i + 3]
            if sum(w not in FILLER for w in gram) >= 2:
                seen.setdefault(" ".join(gram), set()).add(n)
    out: list[str] = []
    for gram, where in sorted(seen.items(), key=lambda kv: -len(kv[1])):
        if len(where) > 1 and not any(len(set(gram.split()) & set(o.split())) > 1 for o in out):
            out.append(gram)
    return out[:most]


def _phoned(world: World, cid: str, pid: str) -> bool:
    line = phones.on_line(world, cid)
    return bool(line) and line.id == pid


def _where(world: World, cid: str, pid: str, scene) -> str:
    """Where this person is speaking: on the telephone that is not where the player stands."""
    if not _phoned(world, cid, pid):
        return scene.place
    return actions.claimed(world, pid) or world.module.places[world.state.things[pid].at].name


def persona(world: World, cid: str, pid: str) -> str:
    """Everything a person is told before they speak."""
    if thoughts := sway.mind(world, pid):
        news_so_far = f"\n\nWhat has been put to you lately, and where you stand. Speak and behave accordingly:\n{thoughts}"
    else:
        news_so_far = ""
    if tired := worn(world, pid):
        news_so_far += ("\n\nYou have worn these out; do not use them again, or the point they make: "
                        + "; ".join(f'"{g}"' for g in tired) + ".")
    news = actions.news(world)  # last, and overriding: small models otherwise go on as if it had not happened
    if settled := [*actions.stands(world, pid), *suspicion.lines(world, pid)]:
        news_so_far += "\n\nHow things stand now. This overrides anything above that says otherwise:\n" + "\n".join(
            f"- {x}" for x in settled)
    if _phoned(world, cid, pid):
        news_so_far += phones.their_end(world, cid, pid)
    news_so_far += _since(world, cid, pid)
    return _persona(world, cid, pid) + news_so_far + _right_now(world, pid) + left_word(world, cid, pid) + known_spots(world, pid) + needs.on_their_mind(world, cid, pid) + leverage.on_their_mind(world, cid, pid) + _meaning_to(world, cid, pid) + NOT_A_HELPER + ANSWER_FIRST + outside(world) + NO_TERMS + "\n\n" + holding(world, pid) + elsewhere(world, cid, pid) + (f"\n\nWhat has happened lately, which everyone here knows. It overrides "
                                        f"anything above that says otherwise: {news}" if news else "")


NO_TERMS = ("\n\nNever set them a condition: do not say what you would need to see, hear or be brought before you will "
            "believe or help, unless you have been told that is so. Unconvinced, say you do not believe it, argue or be "
            "upset, and leave it there. What you believe you take as true: do not doubt it, ask who said so or want to "
            "see for yourself.")


def outside(world: World) -> str:
    """What they know of the wide world. Told only what exists here, a model has them never have heard of a country (D-084)."""
    if not (year := world.module.setting.outside):
        return ""
    return (f"\n\nTHE WORLD OUTSIDE is the real one, in {year}. People here know of it what any grown person would then: countries, cities, "
            "history, what is taught at school, sport, films, songs and well-known people, and nothing from later. Asked or told about "
            "such a thing, they know it, get it right and answer as they would over a meal. That they know only what is written is a rule about "
            "what has happened here and to the people here, not about this.")


ANSWER_FIRST = ("\n\nAnswer what was asked, or take up what was said, before anything else. What worries you shows in "
                "how you answer; do not turn each reply back to it. Asked an everyday thing, give an everyday answer in "
                "your own way, and tell a little about your own life if it fits.")


def elsewhere(world: World, cid: str, pid: str) -> str:
    """Where everyone who is not in the room is, so that nobody is spoken of as sitting at the table who has left it."""
    here = {p.id for p in actions.observe(world, cid).people} | {pid}
    hiding = actions.hidden_away(world)
    if pid in hiding:
        return ""
    away = [f"{world.state.things[i].name} ({world.module.places[at].name}{', locked in' if actions.confined(world, i) else ''})" for i in world.module.people
            if i not in here and i not in hiding and (at := world.state.things[i].at) in world.module.places]
    dead = [world.state.things[p].name for p, known in actions.the_dead(world).items() if known]
    return ("\n\nNOT IN THE ROOM, so they cannot see or hear this, and this is where each is: " + ", ".join(away) + "." if away else "") \
        + (f"\n\nDEAD, as everybody knows, whatever else is written of them here: {', '.join(dead)}. Nobody expects to see them, sends anybody "
           "to them or speaks of them as if they were about." if dead else "")


def holding(world: World, pid: str) -> str:
    """What they have on them, so that nobody sends somebody to look for the thing in their own hand."""
    has = [e.name for e in world.state.things.values() if e.kind == "item" and e.at == pid and e.hidden is None and not e.slot]
    return f"You have on you: {', '.join(has)}." if has else ""


def heard_about(world: World, pid: str) -> list[str]:
    """The town's common talk, which somebody in hiding has had no way to hear."""
    return [] if pid in actions.hidden_away(world) else actions.common_talk(world)


def _persona(world: World, cid: str, pid: str) -> str:
    if has_account(world, pid):
        return _teller(world, cid, pid, ACCOUNT_TURNS)
    person = world.state.things[pid]
    scene = actions.observe(world, cid)
    carried = ", ".join(t.name for t in scene.carried)
    shown = {id(s) for s in recent_exchanges(world, cid, pid)}  # these go in as dialogue turns instead
    mine = sheet(world, cid, pid, shown)
    beliefs = mine.beliefs + heard_about(world, pid) + [f"The only ways between places: {actions.ways(world)}."]
    return PERSONA.format(
        setting=world.module.setting.description, speech=world.module.setting.speech, name=person.name, description=f"{person.description} {actions.showing(world, pid)}".strip(),
        character=f" {mine.character}" if mine.character else "",
        ties=mine.ties, directory=directory(world), deals=mine.deals, now=now_lines(world, pid), refers=_refers(world, cid, pid),
        background=mine.background or "Nothing remarkable; say little about where you came from.", want=mine.want or "to get by",
        secret=_secret(world, pid, GUARDED, "nothing in particular"), place=_where(world, cid, pid, scene),
        temperament=mine.temperament, voice=mine.voice,
        lines="\n".join(f'- "{l}"' for l in mine.samples) or "- (none)",
        regard=_regard(world, cid, pid), time=actions.hour(world),
        knows="\n".join(f"- {actions.by_name(world, k)}" for k in beliefs) or "- Nothing much.",
        speaker=world.state.characters[cid].name,
        carrying=(f", who is carrying: {carried}" if carried and not _phoned(world, cid, pid) else "")
        + seen_of(world, cid, pid, _phoned(world, cid, pid)),
        memories="\n".join(f"- {x}" for x in recalled(mine)) or "- You have not met them before.")


ASKED_SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}}, "required": ["subject"]}

ASKED = """In a conversation, decide whether the player's latest line asks for one of these subjects. Each is \
described by what has to be asked to earn it. Match only a line that asks that, in any wording, or presses on it after \
what was just said. Naming a person, place or thing that the subject is about is not enough: asking whether they know \
someone, what someone was like, or about something in general is answered without any of these. Read past spelling \
mistakes, and use the earlier lines to work out what "it", "there", "he" or "that" mean. Greetings, trade and \
unrelated chat match nothing.

Subjects (id: what has to be asked -> the answer):
{subjects}

Earlier: {earlier}
Player now says: {said}

Reply as JSON: {{"subject": "<id, or empty>"}}"""


PRESSED = (" [a denial: match it only if the player asks them outright whether they did, saw or touched that very "
           "thing, or accuses them of it. A question about the night in general does not]")


def _denial(world: World, clue: str) -> bool:
    """A cover story that says something is not so: it can be caught out, and it says "no" or "never"."""
    c = world.module.clues[clue]
    return bool(DENIES.search(c.say or c.text)) and any(o.catches == clue for o in world.module.clues.values())


def clue_note(world: World, cid: str, clue: str) -> str:
    """What the one answering is to get across, the first time or when asked about it again."""
    c = world.module.clues[clue]
    if clue in world.state.characters[cid].clues:
        return (f"is being asked again about what they have already said: \"{c.say or c.text}\" They do not recite it. "
                "They answer what is asked about it, in other words, adding what they honestly can, such as when, where "
                "or why they think so")
    return ("gets this across in their own words, as part of what they are saying; they know what they mean by it and "
            f"can say so if asked: {c.say or c.text}")


COMMON = {"about", "after", "again", "anyone", "because", "before", "being", "could", "every", "might", "never", "nobody", "other",
          "since", "still", "night", "morning", "midnight", "anybody", "somebody", "everybody", "wouldn", "couldn", "didn", "their", "there", "these", "thing", "things", "think", "those", "where", "which", "while", "would"}


def left_out(say: str, reply: str) -> bool:
    """Hardly a telling word of what they were to get across is in what they said. Only where the town wrote their own words."""
    words = set(re.findall(r"[a-z]{5,}", say.lower())) - COMMON
    said = sum(w[:5] in reply.lower() for w in words)  # one word in common is chance: "kitchen", with nothing said of what is in it
    return bool(words) and said < (2 if len(words) > 6 else 1)


def touches(say: str, asked: str) -> bool:
    """Does a question have even one telling word of what they were to get across? A question is short, so one is enough."""
    return any(w[:5] in asked.lower() for w in set(re.findall(r"[a-z]{5,}", say.lower())) - COMMON)


async def asked_about(world: World, cid: str, pid: str, said: str, judge: LLMClient | None) -> str | None:
    """Which clue, new or already told, this line is asking for. Code limits the choice; the model only reads the
    question. A word on its own draws nothing out unless there is no model to ask."""
    if accuse.turned(world, pid):  # nor is what they used to say asked of them again
        return None
    offered = actions.clues_on_offer(world, cid, pid)
    known = world.state.characters[cid]
    told = [k for k, c in world.module.clues.items() if c.source == pid and k in known.clues and k not in known.caught
            and actions.holds(world, c.when)]
    if not offered and not told:
        return None
    pressed = [k for k in offered if _denial(world, k)]  # never drawn out by a passing word
    by_word = [k for k in offered if k not in pressed]
    if judge is None:
        return actions.clue_named(world, by_word, said)
    earlier = " / ".join(f"Player: {e.said} Reply: {e.reply}" for e in recent_exchanges(world, cid, pid)) or "(nothing)"
    clues = world.module.clues
    subjects = "\n".join(f"{k}: {clues[k].asks or ', '.join(clues[k].topics)} -> {clues[k].text}"
                         + (PRESSED if k in pressed else "") for k in [*offered, *told])
    try:
        resp = await judge.complete(ASKED.format(subjects=subjects, earlier=earlier, said=said),
                                    schema=ASKED_SCHEMA, max_tokens=60)
        found = resp.parsed.get("subject") if isinstance(resp.parsed, dict) else None
    except Exception:
        return actions.clue_named(world, by_word, said)  # no answer at all: do not leave them unable to get it
    return found if found in offered or found in told else None


async def converse(world: World, cid: str, pid: str, said: str, model: LLMClient,
                   judge: LLMClient | None = None) -> AsyncIterator[dict]:
    """Stream the person's reply, then remember the exchange."""
    person = world.state.things[pid]
    name = world.state.characters[cid].name
    said = re.sub(r"^\s*say to [^:]{1,40}:\s*", "", said, flags=re.I).strip() or "(says nothing)"
    turns = []
    teller = has_account(world, pid)
    for ex in recent_exchanges(world, cid, pid, ACCOUNT_TURNS if teller else TURNS):
        turns += [{"role": "user", "content": ex.said}, {"role": "assistant", "content": ex.reply}]
    turns.append({"role": "user", "content": said})
    reply = ""
    from . import talk  # it builds on this
    got = await talk.weigh(world, cid, pid, said, judge)
    for note in got.notices:
        yield {"notice": note}
    if got.turns_to:
        yield {"t": got.turns_to}
        return
    show, clue, again = got.show, got.clue, got.again
    angry = bool(world.module.rules.hang_ups and judge is not None and _phoned(world, cid, pid)
                 and await phones.crosses(world, cid, pid, said, judge))
    if angry:
        show = f"{show} You have had enough and are putting the telephone down: say one short thing and stop.".strip()
    system = persona(world, cid, pid)
    from . import writer  # it builds on this
    if facts := " ".join(x for x in (writer.unknown(world, cid, said), writer.named(world, cid, pid, said)) if x):
        turns[-1] = {"role": "user", "content": f"{turns[-1]['content']}\n\n[Note to you, not spoken aloud: {facts}]"}
    if pid in actions.through_door(world, cid):
        turns[-1] = {"role": "user", "content": f"{turns[-1]['content']}\n\n[Note to you, not spoken aloud: this comes "
                     f"to you through the shut {actions.through_door(world, cid)[pid]}. You cannot see who is there.]"}
    for told in (got.limit, got.going):
        if told:
            turns[-1] = {"role": "user", "content": f"{turns[-1]['content']}\n\n[Note to you, not spoken aloud: {told}]"}
    if clue:  # placed beside the question: further up, in the persona, it gets skipped
        c = world.module.clues[clue]
        note = (f"they are asking again about this, which you have told them: {c.say or c.text} Do not recite it. Answer "
                "what they ask about it, in other words, adding only what you honestly can" if again else
                "answer them, and your answer MUST include the following, in your own words and manner, adding nothing to "
                f"it. You do know it, whatever else you have been told: {c.say or c.text}")
        turns[-1] = {"role": "user", "content": f"{turns[-1]['content']}\n\n[Note to you, not spoken aloud: {note}]"}
    if show:  # the outcome is settled: the reply has to match it
        turns[-1] = {"role": "user", "content": f"{turns[-1]['content']}\n\n[Note to you, not spoken aloud. This is "
                     f"settled, so make your reply show it in your own words and manner: {show}]"}
    try:
        where = " (on the telephone)" if _phoned(world, cid, pid) else \
            " (through the door)" if pid in actions.through_door(world, cid) else ""
        yield {"speaker": person.name + where}
        async for chunk in model.stream(turns, system=system, max_tokens=600 if teller else 250):
            reply += chunk
            yield {"say": chunk}
        if more := talk.unsaid(world, cid, got, reply):
            reply += f" {more}"
            yield {"say": f" {more}"}
    except Exception as e:
        yield {"notice": f"{person.name} can't answer right now ({type(e).__name__})."}
        return  # nothing is remembered for a failed exchange
    if reply.strip():
        try:
            note = actions.speak(world, cid, pid, said, reply.strip())
        except actions.ActionError:  # they were on their way out as they answered
            actions.remember(world, cid, pid, f'{world.state.characters[cid].name} said: "{said}" You said: "{reply.strip()}"')
            return
        me = world.state.characters[cid].name
        if _phoned(world, cid, pid):
            for notice in phones.overheard(world, cid, pid, said, reply.strip()):
                yield {"notice": notice}
        else:
            for notice in onair.heard(world, cid, [(cid, f"{me} said on air to {person.name}", said),
                                                   (pid, f"{person.name} said on air", reply)]):
                yield {"notice": notice}
            actions.overhear(world, cid, [(cid, f"{me} said to {person.name}", said),
                                          (pid, f"{person.name} answered", reply)], but=(pid,), weighty=bool(show))
        if note:
            yield {"notice": note}
        for note in await talk.teach(world, cid, got, reply, judge):
            yield {"notice": note}
        for note in await talk.bind(world, cid, pid, reply, judge, said, show):
            yield {"notice": note}
        if judge is not None:
            if not world.module.rules.records_claims and world.module.setting.rumours and not clue:  # noted already
                for text in await extract_claims(world, pid, said, reply, judge):
                    actions.claim(world, cid, pid, text)
        if angry:
            for notice in phones.cut_off(world, cid, pid):
                yield {"notice": notice}


CLAIMS_SCHEMA = {"type": "object",
                 "properties": {"claims": {"type": "array", "items": {"type": "string"}}},
                 "required": ["claims"]}

CLAIMS = """Below is what a person said in reply to someone. List up to {n} specific pieces of information the speaker \
stated or implied that the listener could investigate or act on: facts, rumours, accusations, named places or people, \
things they have seen. Skip greetings, small talk, vague remarks, feelings about the listener and anything the \
listener said themselves. Only concrete, new information counts: who, what, where or when. Ignore anything that \
is already common knowledge here: {common}
Combine points about the same thing into ONE sentence. Write each as one short third-person sentence beginning \
with the speaker's name, such as "{name} says ...". If nothing qualifies, return an empty list.

{name} was asked: {said}
{name} replied: {reply}"""


async def extract_claims(world: World, pid: str, said: str, reply: str, judge: LLMClient) -> list[str]:
    """What the player was just told. Quietly empty on any failure."""
    try:
        resp = await judge.complete(
            CLAIMS.format(n=actions.MAX_CLAIMS_PER_REPLY, common=" ".join(actions.common_talk(world)) or "nothing",
                          name=world.state.things[pid].name, said=said, reply=reply),
            schema=CLAIMS_SCHEMA, max_tokens=250)
        found = resp.parsed.get("claims", []) if isinstance(resp.parsed, dict) else []
        return [c for c in found if isinstance(c, str)][:actions.MAX_CLAIMS_PER_REPLY]
    except Exception:
        return []


OWN_WORDS = """{name} said this aloud: {reply}
It was in answer to: {said}

Fill in two things, each only if {name} states it outright in those words, and otherwise "". Something they deny \
("I never went there", "it isn't mine") is "":
where: the place {name} says they themselves are or were (a place, such as a room or a building; a state of mind, the \
weather or somebody else's whereabouts is not one).
thing: an object {name} says they own or have with them, such as clothing, a key, a paper or a tool, even if they \\
own several.
Reply as JSON: {{"where": "", "thing": ""}}. Give a few words each, taken from what they said."""
OWN_SCHEMA = {"type": "object", "properties": {"where": {"type": "string"}, "thing": {"type": "string"}},
              "required": ["where", "thing"]}
NOTED = {"where": "says they were", "thing": "says they have"}
AT_HOME = {"home", "house", "flat", "kitchen", "bedroom"}
SMALL = {"the", "and", "own", "with", "from", "that", "this", "not", "here", "there", "says", "they", "were", "have", "home"}


def _could_be_theirs(world: World, pid: str, value: str) -> bool:
    """A thing merely spoken of is no claim to it: it must be on them, theirs, or in a place they keep."""
    from . import deeds  # it builds on this
    words = _key_words(value)
    named = [i for i, t in world.state.things.items() if t.kind == "item" and words and words <= _key_words(t.name)]
    return not named or any(
        world.state.things[i].at == pid or deeds.owner(world, i) == pid
        or (place := world.module.places.get(world.state.things[i].at)) and place.keeper == pid for i in named)


def _real(world: World, slot: str, value: str) -> str:
    """What they named, as the story knows it, or "" for anything that is not a place or a thing in it."""
    said = set(actions.norm(value).split()) - {"the", "a", "an", "my", "own", "in", "at", "on", "back", "room"}
    if slot == "where":
        if said & AT_HOME:
            return "at home"
        for place in world.module.places.values():
            if any(said & (set(actions.norm(n).split()) - {"the", "room", "back"}) for n in (place.name, *place.aliases)):
                name = place.name[0].lower() + place.name[1:] if place.name.startswith("The ") else place.name
                return f"at {name}"
        return ""
    for spec in world.module.items.values():
        if any((words := set(actions.norm(n).split()) - {"the", "a"}) and words <= said for n in (spec.name, *spec.aliases)):
            return f"the {spec.name}"
    return ""


def _key_words(text: str) -> set[str]:
    return {w for w in actions.norm(text).split() if len(w) > 2 and w not in SMALL}


DENIES = re.compile(r"(?i)\b(not|never|no|nowhere|nor|without)\b|n['\u2019]t\b")


def _denied(reply: str, value: str) -> bool:
    """Was it only named to say it was not so? Better to note nothing than to hold them to the opposite."""
    words = _key_words(value)
    naming = [s for s in re.split(r"(?<=[.!?;])\s+", reply) if words & _key_words(s)]
    return bool(naming) and all(DENIES.search(s) for s in naming)


async def on_record(world: World, cid: str, pid: str, said: str, reply: str, judge: LLMClient) -> list[str]:
    """Where somebody says they were, or what they say is theirs: noted so that they can be held to it.

    Only those two, since a list of everything said is no use to anybody."""
    if pid not in world.module.people or len(reply.split()) < 4:
        return []
    try:
        resp = await judge.complete(OWN_WORDS.format(name=world.state.things[pid].name, reply=reply, said=said or "nothing"),
                                    schema=OWN_SCHEMA, max_tokens=80)
        found = resp.parsed if isinstance(resp.parsed, dict) else {}
    except Exception:
        return []
    name = world.state.things[pid].name
    known = [c.text for c in world.state.held(cid, "claim") if c.source == pid]
    known += [c.text for c in world.module.clues.values() if c.source == pid]  # those are noted as clues
    out = []
    if world.module.people[pid].poses or any(k.startswith(f"{name} {NOTED['where']}") for k in known):
        found = {**found, "where": ""}  # a pretence is the story's own to note, and one account of a night is enough
    for slot, lead in NOTED.items():
        value = str(found.get(slot) or "").strip(" .\"'")
        value = _real(world, slot, value) if value and len(value) <= 80 and not _denied(reply, value) else ""
        if not value or f"{name} {lead} {value}." in known or slot == "thing" and not _could_be_theirs(world, pid, value):
            continue
        if actions.claim(world, cid, pid, f"{name} {lead} {value}."):
            out.append(f"Journal: {name} {lead} {value}.")
    return out


async def react(world: World, cid: str, pid: str, deed: str, model: LLMClient) -> AsyncIterator[dict]:
    """Someone present may say something about what they just saw, or stay quiet."""
    person = world.state.things[pid]
    prompt = (f"In front of you: {deed}\nReply with only the words you say aloud about it, in one sentence, with no "
              f"reasoning or description. If you would ignore it, reply with exactly {SILENT}.")
    try:
        resp = await model.complete(prompt, system=persona(world, cid, pid), max_tokens=120)
    except Exception:
        return
    line = aloud_only(resp.text)
    if line and SILENT not in line.upper():
        yield {"speaker": person.name}
        yield {"say": line}
        actions.remember(world, cid, pid, f"You said to them: {line}")
        actions.overhear(world, cid, [(pid, f"{person.name} said", line)], but=(pid,))
