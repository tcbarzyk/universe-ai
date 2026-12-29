"""One writer for a whole moment: what you did, and how everyone there takes it (a town opts in with `scene_writer`).

Code has already decided what happened; this only tells it. The writer is never given anybody's secret, and only the
person being spoken to is given what they know, so nobody present can blurt out somebody else's business.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import accuse, confront, actions, deeds, grounding, npc, onair, talk
from . import past as before_now
from . import rounds, suspicion, telling, theory
from .save import World
from .world import clock_text

KEPT = 300  # characters of any one memory or line that goes to an onlooker
THREAD = 14  # lines of the conversation that whoever answers has in front of them, whole and in order
LINE = 700  # characters of any one of them: enough that no question or answer is cut off part way
STAGED = re.compile(r"\*[^*\n]{0,200}\*\s*")  # *sets down the cup*: the telling is not marked up
# "Actually, per the rules, I must not begin with glasses": it is talking to itself
META = re.compile(r"(?i)(?:(?<=[.!?:\"\u201d])\s+|^)[^.!?\n\"\u201c]*\b(?:(?:per|by|under) the (?:rules|spec|brief|instructions)|the (?:spec|rules?|brief|instructions?|prompt) "
                  r"(?:forbids?|says?|say|bans?|asks?)|as instructed)\b[^.!?:\n\"\u201c]*(?:[.!?:]|$)")
QUOTED = re.compile(r'["\u201c]([^"\u201c\u201d]*)["\u201d]')
TITLES = {"old", "young", "mr", "mrs", "master", "mistress", "sir", "lady", "brother", "sister", "the"}
ASKING = re.compile(r"(?i)\b(who|why|where|when|what happened|how did|did you|have you|tell me|about|remember|name|which|how many)\b")  # facts are wanted
NUMBER = (r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|"
          r"hundred|half a|a few|[a-z]+ty-[a-z]+)")
BRIEFING = re.compile(r"WHAT HAPPENED|PEOPLE HERE|THINGS HERE|FOR SALE|MUST APPEAR|THE PLAYER|\bThe player\b|(?i:\bnarrat|the player's)")
UNKNOWN = """IF WHAT WAS SAID ASKS FOR A FACT (who, where, when, what somebody did, saw or heard, whose a thing is): \
whoever answers gives only what is written above about it. For whatever is not written above they say that they do not \
know, did not see or cannot remember. They never fill it in with a time, a name, a sight or a sound of their own, not even \
a small one: the player will go and look, and take it for a clue. That is answer enough, in their own manner."""
# what people are forever doing with their hands before they answer: once is a person, every time is a machine
STOCK = re.compile(r"(?i)\b(looks? up|sets? (?:down|aside)|sets? [^.]{1,60}? down|puts? (?:down|aside)|puts? [^.]{1,60}? (?:down|back on)|"
                   r"lays? [^.]{1,60}? down|takes? (?:off )?(?:\w+ ){0,4}(?:glasses|spectacles)|wip(?:es|ing)|rubs?|"
                   r"(?:long|a) moment|straightens?|pushes? (?:his|her|their) (?:plate|glasses))\b")
MAX_TOKENS = 600  # room to finish; the length asked for in the prompt is what keeps it short

SYSTEM = """You write one moment of a text adventure set in {setting}. Tell what happens as the player, \
"you", does or says something: first what they did, then how the people there take it. Always call the player "you" \
in the telling (people speaking may use their name); if they only spoke, do not repeat their words back. They may answer each other, \
tease, argue or join in, each in their own way. """ + npc.SWEARING + """ {speech}

Write plain, everyday English that anyone can follow. Explain any unusual word by what it does. Show feeling by what \
people say and do; never remark on somebody's tone, and no clever figures of speech. At most 80 words, ending on a \
finished sentence. Start a new paragraph for each person who speaks or acts, and put speech in quotation marks with \
the speaker named. Start with what they say more often than with what they do: no looking up, putting things down, wiping \
hands or taking off glasses before an answer. An answer says something about what was asked that only this person would say: \
their opinion of it, a joke, a worry or a disagreement. They do not tell the player to say it plainly or to go \
and find out. Only the one or two people it concerns react. A habit or pet subject shows only now and then, never \
if it shows in what they remember. Nobody makes the same speech twice or denies having said what they are shown to have said. Nobody says that \
something listed as theirs is not theirs. The only ways between places are those under WAYS: never another door, \
route or hiding place for a key. Someone who wants help with a job asks only for what their sheet says will get it done: \
never to hold something, to assist or to do it in stages unless it says so, and nobody makes up a condition for giving \
back what they were handed. Nobody denies, excuses or \
defends themselves over something they have not been asked about or accused of. Asked what they meant, or to say \
more, they never repeat their words: they put it another, plainer way and add what they can honestly add, such as who, \
where, when, or why they think so. Only PEOPLE HERE can be seen or heard: nobody else speaks, moves or calls out. Never say \
that nobody is there or that no one noticed; if nobody reacts, just tell what happened.

What is true, and you may not change it:
- THINGS HERE and CARRIED show how matters stand after it happened, so something just handed over is gone from them.
- WHAT HAPPENED has been decided. Do not undo it, repeat a roll or add a result to it.
- WHERE and THINGS HERE say more than the player has been told. Stay true to all of it, and use only the one or two \
facts that bear on this moment: never recite them.
- Only the people, places and things listed exist. Nobody gains, loses, hands over, sells, offers or prices anything \
unless WHAT HAPPENED or FOR SALE says so. Never name a price or a sum of money, even in a joke or a tale: the player is shown \
what things cost.
- There are no other people, places, shops or trades than the ones listed here: no extra customers, \
relatives, friends or villages, even in a tall tale or in passing.
- Asked for a thing that is not listed or for sale, nobody says who might have it, keeps it or sells it: they say \
there is none to be had, in their own way.
- No new keys, documents, doors, money, injuries or secrets, and nothing that solves a mystery.
People do not remark on every small thing the player does: picking something up usually passes without comment. \
Say where things are and what state they are in only as they are listed here.
Anyone asked what they meant by something they mentioned says in plain words what the thing is, though they may still \
refuse to say what is in it or why it matters to them.
People answer what was asked, or take up what was said, before anything else. What worries them shows in how they \
answer; they do not turn each reply back to it. Asked an everyday thing, they give an everyday answer, warmly or \
crossly as is their way, and may tell a little about their own life.
Nobody sets the player a condition: they do not say what they would need to see, hear or be brought before they \
will believe or help, unless their sheet says so. Not persuaded, they say they do not believe it, argue or are upset, \
and leave it there. Once they believe something, they take it as true: no doubting it, no asking who said so or where \
a thing came from, no wanting to see for themselves.
Asked what they think or whom they suspect, people here have an answer: their sheet says whom, and why. They say it \
outright, stick to it and argue, instead of saying that they do not know.
Free to invent: opinions, jokes, grumbles, gossip about each other, tall tales, moods, and small harmless things that \
happen around what the player did. None of that may say who was where, who did or saw what, who has the use of a thing or \
where it is kept: the player will go and look, and take it for a clue."""


def _as_said(me: str, typed: str) -> str:
    """What the player typed, as a line of talk: the words, without the command they came in."""
    if found := re.match(r"(?is)^\s*say(?: to ([^:]{2,40}))?:\s*(.+)$", typed):
        inner = re.sub(r"(?i)^say:\s*", "", found[2])
        return f"{me}{f', to {found[1]}' if found[1] else ''}: {inner}"
    if found := re.match(r"(?s)^((?:persuade|confront|accuse|show) .+?)(?: \u2014 (?:say to [^:]{2,40}:\s*)?(.+))?$", typed):
        return f"{me} ({found[1]})" + (f": {found[2]}" if found[2] else "")
    return f"{me}{' ' if typed.startswith('(') else ': '}{typed}"


def _tidy(me: str, entry: str) -> str:
    """One line of a gathering's record, as a line of talk."""
    if found := re.match(r'(?s)^(.{2,40}?) said or did, for all to see: "(.*)"$', entry):
        return _as_said(found[1], found[2])
    return re.sub(r'(?s)^(.{2,40}?) said: "(.*)"$', r'\1: "\2"', entry)


def thread(world: World, cid: str, addressed: str) -> list[str]:
    """The conversation as it went, latest last: everybody's at a gathering, otherwise the player's with this person."""
    me = world.state.characters[cid].name
    if actions.attending(world, cid):
        lines = [_tidy(me, x) for x in world.state.scene_log[-THREAD:]]
    elif addressed:
        name, lines, then = world.state.things[addressed].name, [], None
        for x in npc.recent_exchanges(world, cid, addressed, THREAD // 2):
            if then is not None and x.minute - then > 20:
                lines.append(f"(some time later, {clock_text(world.module, x.minute)})")
            then = x.minute
            lines += [_as_said(me, x.said), f'{name}: "{x.reply}"']
        if then is not None and world.state.minute - then > 20:
            lines.append("(some time later, now)")
    else:
        return []
    return [" ".join(x.split())[:LINE] for x in lines]


ASKED = re.compile(r"(?i)\?$|\b(?:tell me|show me|say (?:it|that) again|(?:give it|hand it|put it|bring me|give me|hand me)\b|i(?:'d| would) (?:like|want) (?:to know|you to|the)|i (?:want|need) to know|i'm asking)\b")


def asked_already(world: World, cid: str, pid: str) -> list[str]:
    """What this person has asked the player in this conversation, and the player has spoken since."""
    name, me, lines = world.state.things[pid].name, world.state.characters[cid].name, thread(world, cid, pid)
    last = max((i for i, x in enumerate(lines) if x.startswith(f"{name}: ")), default=-1)
    out = [s.strip() for x in lines[:last + 1] if x.startswith(f"{name}: ")
           for s in re.split(r"(?<=[.!?])\s+", x[len(name) + 2:].strip('"')) if ASKED.search(s.strip())]
    return out[-5:]


def _in_thread(world: World, cid: str, pid: str) -> set[int]:
    """The memories that are only that conversation over again."""
    said = actions.norm(" ".join(thread(world, cid, pid)))
    quoted = lambda s: s.reply or next(iter(re.findall(r'"([^"]{20,})', s.text)[-1:]), "")  # noqa: E731
    return {id(s) for s in world.state.held(pid, "memory") if (q := actions.norm(quoted(s))[:50]) and q in said}


def been_shown(world: World, cid: str, pid: str) -> list[str]:
    """What the player has put in front of them, which they know from then on."""
    out, clues = [], world.module.clues
    for key in [k.split(":", 1)[1] for k in world.state.characters[cid].confronted if k.startswith(f"{pid}:")]:
        if key in clues:
            out.append(clues[key].text)
        elif key in world.state.things:  # and what it says, if the player has read it
            read = [clues[k].text for k in world.state.characters[cid].clues if clues[k].source == key]
            out.append(" ".join(read) or f"{world.state.things[key].name}: {actions.known(world, world.state.things[key])}")
    return list(dict.fromkeys(out))


def _person(world: World, cid: str, pid: str, addressed: bool, fresh: set[str] = frozenset(), mood: str = "") -> str:
    """One person's sheet. Whoever is spoken to gets all of it; an onlooker only how things are with them."""
    thing = world.state.things[pid]
    mine = npc.sheet(world, cid, pid, _in_thread(world, cid, pid) if addressed else frozenset(), fresh=fresh, mood=mood)
    out = [f"### {thing.name}: {thing.description} {actions.showing(world, pid)} {actions.posture(world, pid)}".rstrip(),
           f'Outside quotation marks, "you" and "your" on this sheet mean {thing.name}, never the player.',
           f"Manner: {mine.temperament} Talks: {mine.voice}"]
    if mine.character:
        out.append(mine.character)
    block = actions.current_block(world, pid)
    new = accuse.turned(world, pid)
    out.append(f"Right now they are {new.doing}." if new else f"Right now they are {actions.seen_doing(world, pid, block.doing)}." if block else
               f"Told to them, about themselves: {why}" if (why := actions.why_here(world, pid)) else "")
    player = world.state.characters[cid].name
    out.append(f"Towards {player}: {actions.regard_label(world.state.regard_of(pid, cid))}.")
    if known := actions.known_as(world, cid, pid):
        out.append(f"About {player}: {known}")
    named_ = any(c.who == pid for c in accuse.decided(world)) or bool(accuse.choices(world))  # they have more to think of than their everyday troubles
    out += [x for x in ("" if named_ else mine.trouble, mine.hurt, mine.meaning.strip(), npc.holding(world, pid)) if x]
    if not new:
        out.append((npc.whose(world, pid) + npc.left_word(world, cid, pid) + npc.known_spots(world, pid)).strip())
    memories = npc.recalled(mine)
    if not addressed:  # the latest couple, and the last weighty thing they heard
        memories = [m[:KEPT] for m in dict.fromkeys([*mine.weighty[-1:], *mine.memories[-2:]])]
    if memories:
        out.append("Remembers: " + " / ".join(memories))
    if mine.stands:
        out.append("How things stand for them now, whatever is said above: " + " ".join(mine.stands))
    if not addressed:
        return "\n".join(x for x in out if x)
    if mine.want:
        out.append(f"What they want: {mine.want}")
    if mine.samples and not any(x.startswith(f"{thing.name}: ") for x in thread(world, cid, pid)):  # then their own words show it, and these get acted out
        out.append("How they sound (never quote or echo these): " + " / ".join(mine.samples))
    out.append("Spoken to, so may draw on this (and on nothing else for facts. Asked for anything else about who was "
               "where, who did or saw what, or where a thing is, they say in their own way that they do not know):")
    about = [mine.background, mine.account, *mine.beliefs, *mine.revealed, mine.out]
    out += [f"- {a}" for a in about if a] + [mine.ties, mine.deals]
    if mine.thoughts:
        out.append(f"What has been put to them lately: {mine.thoughts}")
    return "\n".join(x for x in out if x)


def told_to(name: str, must: str) -> str:
    """What somebody must do. Some of it is written to them, as "you", which in the writer's brief is the player."""
    if re.search(r"\b[Yy]ou(?:r|rself)?\b", re.sub(r'"[^"]*"', "", must)):
        return f'{name} ("you" here is {name}, not the player): {must}'
    return f"{name} {must}"


def _cue(world: World, cid: str, pid: str, act: str) -> str:
    """What somebody touched by the deed must do about it."""
    if act == "relent":
        return "has been talked round and will let it go, grudging or not"
    if act == "refuse":
        return "is not talked round, and says so"
    if act.startswith("given:"):
        return f"has just been handed something. {act[6:]}"
    return deeds.REACTION.get(act, "saw what was done and says what they make of it")


def _taking_part(world: World, scene, wronged: list[tuple[str, str]], addressed: str,
                 also: tuple[str, ...] = ()) -> set[str]:
    """Who the writer is given: whoever it concerns, and only sometimes someone else, so that not everyone chimes in."""
    concerned = {addressed, *also, *(pid for pid, act in wronged if act != "ignore")} - {"", None}  # nobody is spoken to in most moments
    others = [p.id for p in scene.people if p.id not in concerned]
    turn = world.state.minute // 2
    if others and (not concerned or (len(concerned) == 1 and turn % 2)):
        concerned.add(others[turn // 2 % len(others)])
    return concerned


OUTCOME = "shows this outcome"  # the game has settled how this goes, and says so


def _called(name: str) -> list[str]:
    return [name, *(w for w in name.split() if w.lower() not in TITLES)]


MISSED = re.compile(r"(?i)\b(?:used to|empty (?:place|chair|seat|bunk|bed)|where \w+(?: \w+)? (?:sat|slept|stood|died|lay|was found))\b")


def present(world: World, cid: str, paragraph: str, also: str = "") -> bool:
    """False if somebody who is not here speaks or acts in it. Being talked about, inside quotes, is fine."""
    here = {p.id for p in actions.observe(world, cid).people} | ({also} - {""})
    telling = " ".join(s for s in re.split(r"(?<=[.!?])\s+", QUOTED.sub(" ", paragraph)) if not s.startswith("You ")
                       and not MISSED.search(s))  # a look at the chair where somebody used to sit puts nobody in it
    local = {w for pid in here for w in _called(world.state.things[pid].name)}
    return not any(re.search(rf"\b{re.escape(w)}\b(?!['\u2019]s)", telling)
                   for pid, spec in world.module.people.items() if pid not in here
                   for w in _called(spec.name) if w not in local)


def unpriced(text: str, coin: str) -> str:
    """Take out any sentence that names a sum, spoken or told. What things cost is for the game to say."""
    one = re.sub(r"ies$", "y", coin) if coin.endswith("ies") else coin.rstrip("s")
    money = re.compile(rf"(?i)\b(?:{NUMBER}[ -](?:{re.escape(coin)}|{re.escape(one)}|coins?|shillings?|pence)|"
                       r"[a-z]+pence)\b")
    keep = lambda words: " ".join(s for s in re.split(r"(?<=[.!?])\s+", words) if not money.search(s))  # noqa: E731
    kept_quote = lambda m: f'"{said}"' if (said := keep(m[1]).strip()) else ""  # noqa: E731
    out, last, orphan = [], 0, False
    for m in [*QUOTED.finditer(text), None]:
        between = text[last:m.start() if m else len(text)]
        if orphan:  # the "says Hettie." belonging to words that have gone
            between = re.sub(r"^[^.!?]*[.!?]", "", between)
        lead, tail = between[:len(between) - len(between.lstrip())], between[len(between.rstrip()):]
        out.append(lead + keep(between.strip()) + tail)
        if m:
            out.append(kept := kept_quote(m))
            orphan = not kept and m[1].rstrip().endswith(",")
            last = m.end()
    return "".join(out).strip()


def quoted(world: World, cid: str, paragraph: str, addressed: str) -> str:
    """A line of talk set down as "Name: words" gets its quotation marks: without them it is taken for telling, and struck out."""
    names = {p.name for p in actions.observe(world, cid).people} | ({world.state.things[addressed].name} if addressed else set())
    for name in names:  # "Ned: Yes." and "Ned:"Yes." and "Ned" nods, with the name inside the marks
        paragraph = re.sub(rf'^[{QUOTES}]({re.escape(name)})(?:[{QUOTES}](?=\s)|:\s*(?:[{QUOTES}]\s*(?=\w))?)',
                           lambda m: m[1] if ":" not in m[0] else f'{m[1]}: "', paragraph.strip())
    if re.match(r'^[^:"\n]{2,40}: "[^"]+$', paragraph) and paragraph.split(":")[0] in names:  # never closed
        paragraph += '"'
    found = re.match(r"(?s)^\**([^:\n\"\u201c]{2,40}?)\**:\**\s*(.+)$", paragraph.strip())
    if not found or found[1] not in names or re.search(f"[{QUOTES}]", found[2]):
        return paragraph
    return f'{found[1]}: "{found[2].strip()}"'


def spoken(world: World, cid: str, told: str, addressed: str = "") -> dict[str, str]:
    """What each person here said aloud: the only part of a moment that anyone carries away."""
    people = [(p.id, p.name) for p in actions.observe(world, cid).people]
    if addressed and addressed not in {i for i, _ in people}:  # leaving as they answer
        people.append((addressed, world.state.things[addressed].name))
    out: dict[str, str] = {}
    last = addressed  # a paragraph that names nobody carries on with whoever was last in view
    for paragraph in told.split("\n\n"):
        while (own := re.match(r'You (?:[^"\u201c.!?]*[.!?]|[^"\u201c.!?]*["\u201c][^"\u201d]*["\u201d][.!?]?)\s+(?=[A-Z])', paragraph)):  # what you do first is not who speaks after it
            paragraph = paragraph[own.end():]
        quotes = QUOTED.findall(paragraph)
        telling = QUOTED.sub(" ", paragraph).strip()
        named = [(m.start(), pid) for pid, name in people for w in _called(name)
                 if (m := re.search(rf"\b{re.escape(w)}\b", telling))]
        if named:
            last = min(named)[1]
        if quotes and last and not telling.startswith("You "):  # those are the player's own words
            for quote in quotes:  # "Yes," she says. "It is." was two sentences
                so_far = out.get(last, "")
                if so_far.endswith(",") and quote[:1].isupper():
                    so_far = so_far[:-1] + "."
                out[last] = f"{so_far} {quote}".strip()
    return out


def just_now(world: World, cid: str) -> tuple[list[str], set[str]]:
    """What changed hands since the last moment was told, and the memories made of it meanwhile."""
    moved, fresh = [], set()
    for e in reversed(world.history()):
        if e.type in ("told", "character_joined") and e.character == cid:
            break
        if e.type == "remembered":
            fresh.add(e.data["text"])
        if e.character != cid:
            continue
        name = lambda key: world.state.things[e.data[key]].name  # noqa: E731, B023
        if e.type in ("took", "taken"):
            moved.append(f"you picked up the {name('item')}")
        elif e.type == "traded":
            moved.append(f"you came to hold the {name('item')}")
            if e.data.get("gave"):
                moved.append(f"the {name('gave')} left your hands for {name('person')}")
        elif e.type in ("gave", "dropped", "placed"):
            moved.append(f"the {name('item')} left your hands")
        elif e.type == "lost":
            moved += [f"the {world.state.things[i].name} is gone" for i in e.data["items"]]
    return moved[::-1], fresh


def _this_turn(world: World, cid: str) -> list:
    """What the game has recorded since the last moment was told."""
    new = []
    for e in reversed(world.history()):
        if e.type in ("told", "character_joined") and e.character == cid:
            break
        new.append(e)
    return new


LOOKS = re.compile(r"(?i)\b(hairs?|beard|moustache|eyes|tall|short|scars?|looks? like|describe)\b")


def looks_of_others(world: World, scene, text: str) -> str:
    """How those who are not here look, when the talk is of looks: or somebody makes it up."""
    here = {p.id for p in scene.people}
    if not LOOKS.search(text):
        return ""
    return "HOW THE OTHERS LOOK, as everybody here knows: " + " ".join(
        f"{p.name}: {p.description}" for i, p in world.module.people.items() if i not in here and i not in world.state.gone and p.description)


def brief(world: World, cid: str, text: str, facts: list[str], wronged: list[tuple[str, str]],
          addressed: str, musts: list[str], room: tuple[str, ...] | None = None) -> str:
    """Everything the writer is told about this moment."""
    scene = actions.observe(world, cid)
    chosen = _taking_part(world, scene, wronged, addressed, room or ())
    said = f" {actions.norm(text)} "  # spoken of to their face, they may answer, and must know what they say about it
    chosen |= {p.id for p in scene.people if p.id in world.module.people and f" {actions.norm(p.name.split()[0])} " in said}
    new = " ".join(f.split(actions.ASIDE)[0] for f in facts if f.startswith(("You take", "You pick")) or f.endswith(  # not so before this moment
        ("is alight.", "burns.", "breaks.", "comes open.", "come open.")))
    described = lambda things: "\n".join(  # noqa: E731
        f"- {t.name}{' (changed or picked up only just now)' if t.name in new else ''}: {actions.known(world, t)}"
        for t in things) or "- nothing"
    moved, fresh = just_now(world, cid)
    decided = any(m.startswith(OUTCOME) for m in musts)
    mood = theory.mood(world, cid, addressed, text, decided)
    visible = {t.id for t in (*scene.items, *scene.carried)}
    away = [world.state.things[i].name for i, spec in world.module.items.items()
            if i not in visible and world.state.things[i].hidden is None
            and world.state.things[i].at in world.module.places and world.state.things[i].at != scene.place_id]
    people = "\n\n".join(_person(world, cid, p.id, p.id == addressed, fresh, mood) for p in scene.people if p.id in chosen)
    if addressed and addressed not in {p.id for p in scene.people}:
        people = "\n\n".join(x for x in (people, _person(world, cid, addressed, True, fresh, mood)
                                         + "\nThey are on their way out as they answer.") if x)
    must = [f"- {world.state.things[pid].name} {_cue(world, cid, pid, act)}"
            for pid, act in wronged if act != "ignore"]
    must += [f"- {told_to(world.state.things[addressed].name, m)}" for m in musts] if addressed else []
    before = earlier(world, addressed, cid, text) if addressed else ""
    changed = actions.changed_for(world, addressed) if addressed else []  # by the question: old answers outweigh it above
    who, me = world.state.things[addressed].name if addressed else "", world.state.characters[cid].name
    shut = f"{who} is locked in here, at {scene.place}. {who} does not leave, set off or fetch anything, and nothing kept anywhere else can be seen, " \
           f"touched or read from here. Asked to come along, they say that they are locked in." if addressed and actions.confined(world, addressed) else ""
    talk_so_far, line = thread(world, cid, addressed), _as_said(me, text)
    if talk_so_far and actions.norm(talk_so_far[-1]) == actions.norm(line):  # a gathering has it already
        talk_so_far.pop()
    seen = been_shown(world, cid, addressed) if addressed else []
    asked = asked_already(world, cid, addressed) if addressed else []
    held = [world.state.things[k].name for k in (x.split(":", 1)[1] for x in world.state.characters[cid].confronted
                                                  if x.startswith(f"{addressed}:")) if k in world.state.things] if addressed else []
    settled = accuse.outcome(world, addressed) if addressed else ""
    hidden = untold(world, cid, addressed, text, " ".join(musts)) if addressed else ""
    words = re.match(r"(?is)^\s*say(?: to [^:]{2,40})?:\s*(?:say:\s*)?(.+)$", text)  # without the command it came in, which is not speech
    said_by = f"says{f' to {who}' if who else ''}: {words[1]}" if words else f"typed: {text}"
    return "\n\n".join(part for part in (
        looks_of_others(world, scene, text),
        "ALL THE PLACES THERE ARE: " + ", ".join(p.name for p in world.module.places.values()),
        "WAYS between them, and there are no others: " + actions.ways(world) + ".",
        f"WHERE: {scene.place}. {scene.description} {actions.facts(world, scene.place_id)} It is {actions.hour(world)}. "
        f"{world.module.day_name(world.state.minute // (24 * 60) + 1)} is today: people say this morning or tonight, not its name.",
        f"THINGS HERE:\n{described(scene.items)}\nCARRIED BY THE PLAYER:\n{described(scene.carried)}",
        "FOR SALE: " + ("; ".join(o["item"] for o in scene.offers) or "nothing"),
        "SOMEWHERE ELSE, so nobody here can see, hold or use them: " + ", ".join(away) if away else "",
        "" if mood == "quiet" else "COMMON TALK: " + " ".join((npc.heard_about(world, addressed) if addressed else actions.common_talk(world))
                                   + [actions.news(world)]).rstrip(),
        npc.elsewhere(world, cid, addressed).strip(),
        f"PEOPLE HERE:\n{people or 'nobody'}",
        "MUST APPEAR:\n" + "\n".join(must) if must else "",
        f"THE PLAYER (\"you\"; people call them {me}) {said_by}",
        "HOW THE PLAYER LOOKS NOW (true whatever was said of them before): " + actions.appearance(world, cid) if actions.appearance(world, cid) else "",
        ("They say it to everyone here. " + world.state.things[addressed].name + " answers"
         + "".join(f", and {world.state.things[p].name} may too" for p in room) + "." if room is not None else
         f"They say or do it to {world.state.things[addressed].name}, and it is {world.state.things[addressed].name} "
         "who answers.") if addressed else "",
        f"WHAT HAS CHANGED for {world.state.things[addressed].name}. If it bears on what is said to them they answer from "
        "this, and take back anything they are remembered saying that no longer fits it: " + " ".join(changed)
        if changed and mood != "quiet" else "",
        unknown(world, cid, text),
        f"ALREADY SAID BETWEEN THEM ON THIS. {world.state.things[addressed].name} remembers it, so what they were told then is not news to "
        f"them now, and they do not ask it again:\n{before}" if before else "",
        named(world, cid, addressed, text),
        "WHAT HAPPENED: " + (actions.briefed(facts) or "Only what was said."),
        untried(world, cid, text, facts),
        not_here(world, cid, text)[0],
        shut,
        not_moved(world, cid, text),
        "CHANGED HANDS IN THIS VERY MOMENT (it was otherwise until now, so tell it happening): " + "; ".join(moved) + "."
        if moved else "NOTHING CHANGES HANDS in this moment. Whatever is offered or held out stays where CARRIED and "
        "THINGS HERE have it: nobody takes, drinks, eats or pockets anything.",
        f"{who} KNOWS THIS AND HAS NOT TOLD {me}. It has not been asked for outright, so they do not bring it up, but nothing they say "
        f"goes against it:\n{hidden}" if hidden and mood != "quiet" else "",
        f"{who} HAS SEEN THIS WITH THEIR OWN EYES, because {me} showed it to them, and knows it, whatever the sheet above says they do not "
        "know. They do not ask to see it:\n" + "\n".join(f"- {x}" for x in seen)
        if seen else "",
        "THE CONVERSATION SO FAR, in order, latest last" + (" (everyone here heard it)" if actions.attending(world, cid) else "")
        + ":\n" + "\n".join(talk_so_far) if talk_so_far else "",
        before_now.brief(world, addressed, text) if addressed and mood != "quiet" and not accuse.turned(world, addressed) else "",
        theory.brief(world, cid, addressed, text, decided, chosen),
        f"AND NOW {line}\n\n{UNKNOWN}\n\n" + ANSWERING.format(who=who, me=me)
        + (f"\n- {who} has asked these already, and is done with them. Not one is asked again, in these words or others:\n"
           + "\n".join(f"  * {q}" for q in asked) if asked else "")
        + (f"\n- {who} has already held and read: {', '.join(held)}. They do not ask for it or to see it, and they take what it says as so."
           if held else "") if addressed else "",
        f"SETTLED NOW, IN FRONT OF EVERYBODY: {settled}\nThis is certain, and it is what {who} answers from. They do not doubt it, ask for "
        "proof of it, or talk as they did before it was known. Where anything above does not fit with it, this is right."
        if settled else "",
    ) if part)


UPROAR = """HOW TO TELL IT:
- Two or three of those listed under PEOPLE speak, {who} first, each in a paragraph of their own that starts with speech: one or two short sentences, the way \
people talk in the middle of this. Half sentences are fine here. They talk to each other as much as to {me}.
- {who} answers the very thing {me} has just said, in kind: shock with shock, grief with grief, anger with anger, a daft remark with disbelief. Then \
somebody else breaks in, on {me}, on {who} or on what was said.
- WHAT IS GOING ON is all that anybody has in their head, and it is what they talk about, and nothing that happened before it. It frightens them, and each \
of them shows it in their own way. \
{dead}
- Nobody goes through the evidence, lectures, sums up or gives orders about jobs. Nobody is at any job, or has anything in their hands that is not written above.
- Nobody asks {me} what they saw, where they stood, when, or to say it again. What {me} says of it, people believe or don't, and they say so, and \
what it does to them.
- NOTHING IS MADE UP. Of anybody who is dead, people say only what is written under "Going through them now", or cry out with no story to it: no \
other loan, gift, habit, job or day. Nobody says where anybody was tonight, asleep or awake, or vouches for anybody, but for what is written above about \
themselves. Nobody says that they saw, heard, touched or moved anything unless it is written above, and nobody owns up. A cry, a curse, a fear or an \
accusation needs no fact.
- Begin with somebody else speaking. {me}'s own words are not repeated, and {me} says and does nothing here.
- It is not news to them any more: they have all just heard who it is, and say what it does to them.
- Not a line that is in the conversation above is said again."""


VOUCHES = re.compile(r"(?i)\bI(?:'ve| have|'d| had)? (?:just |only |never )?(?:saw|seen|heard|watched|found|spotted|noticed)\b|"
                     r"\b(?:was|were|been) (?:\w+ ){0,2}(?:asleep|sleeping|snoring|awake|in (?:his|her|their|my) (?:bunk|bed)|with (?:me|us))\b|\bsnor(?:ing|ed)\b|\bon (?:the )?(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\bblood(?:stain(?:s|ed)?)?\b")


def unvouched(world: World, paragraph: str, given: str) -> str:
    """In an uproar people blurt out alibis and things they saw, which the player would take for clues. Those sentences go, unless
    the words were given to them to say."""
    at = "|".join(re.escape(re.sub(r"(?i)^the ", "", p.name).lower()) for p in world.module.places.values())
    placed = re.compile(rf"(?i)\b(?:was|were|been|went)\b[^.!?]{{0,25}}\b(?:in|at|to|out|by)\b[^.!?]{{0,12}}\b(?:{at}|workshop|out there)\b")
    given = set(re.findall(r"[a-z']{4,}", given.lower()))

    def kept(speech: re.Match) -> str:
        out = []
        for s in re.split(r"(?<=[.!?])\s+", speech[1]):
            words = set(re.findall(r"[a-z']{4,}", s.lower()))
            if not s.endswith("?") and (VOUCHES.search(s) or placed.search(s)) and (not words or len(words & given) < .6 * len(words)):
                continue
            out.append(s)
        return f'"{" ".join(out)}"' if out else ""

    told = re.sub(r'["\u201c]([^"\u201c\u201d]*)["\u201d]', kept, paragraph)
    return told.strip() if re.search(r'["\u201c]', told) or not re.search(r'["\u201c]', paragraph) else ""


def not_echoed(world: World, cid: str, paragraph: str, text: str, addressed: str) -> str:
    """The player's own line said back, and whatever is said about answering it, are left out: only the answer is kept."""
    start = re.match(r'(?:[^"\u201c:\n]{1,40}: ?)?["\u201c]([^"\u201d]+)["\u201d]', paragraph)
    line = re.sub(r"(?i)^\s*say(?: to [^:]{2,40})?:\s*", "", text)
    if not start or actions.norm(start[1]) != actions.norm(line):
        return paragraph
    answer = re.search(r'["\u201c].+', paragraph[start.end():], re.S)
    return f"{world.state.things[addressed].name}: {answer[0]}" if answer else ""


def uproar(world: World, cid: str, text: str, facts: list[str], addressed: str, musts: list[str], room: tuple[str, ...] | None) -> str:
    """The brief for a scene that has driven out everything else: only that, or people answer with yesterday's business."""
    minds = theory.uproar(world, cid)
    run, scene = world.state.running, actions.observe(world, cid)
    now = actions.by_name(world, actions.told_of(world, run["id"], world.module.happenings[run["id"]].stages[run["stage"]].now))
    who, me = world.state.things[addressed].name, world.state.characters[cid].name
    people = []
    for p in dict.fromkeys([addressed, *(room or ())]):
        mine, thing, top = npc.sheet(world, cid, p, mood="quiet"), world.state.things[p], suspicion.top(world, p)
        people.append("\n".join(x for x in (
            f"### {thing.name}", f"Manner: {mine.temperament} Talks: {mine.voice}", mine.character, npc.ties(world, p),
            f"Going through them now: {minds.get(p, '')}",
            f"Would blame, if anybody: {suspicion.name(world, top[0])}." if top else "",
            "Only if asked where they were or what they know of it, and nothing past this: " + " ".join(
                x for x in (mine.background, npc.sheet(world, cid, p).account) if x) if p == addressed and ASKING.search(text) else "") if x))
    talk_so_far, line = thread(world, cid, addressed), _as_said(me, text)
    if talk_so_far and actions.norm(talk_so_far[-1]) == actions.norm(line):
        talk_so_far.pop()
    gone = [world.state.things[p].name for p, known in actions.the_dead(world).items() if known]
    gone = [g for g in gone if g.split()[0] in now]  # only while it is about them
    done = [f for f in facts if not f.startswith("Meanwhile:")]
    if re.match(r"(?i)\s*say to ", text):  # or a "you" is taken for the one who says it
        line = re.sub(r"(?i)\byou\b(?!r)", lambda m: f"{m[0]} ({who.split()[0]})", line, count=1)
    return "\n\n".join(x for x in (
        f"WHERE: {scene.place}. It is {actions.hour(world)}. Everybody here: {', '.join(p.name for p in scene.people)}, and {me}. Nobody else is here, or "
        f"spoken of as if they were. {actions.known_as(world, cid, addressed) or ''} {me} is \"they\" to anybody who speaks of them.",
        f"WHAT IS GOING ON, and nobody has a thought for anything else: {now} {rounds.standing(world, cid)}".rstrip(),
        npc.elsewhere(world, cid, addressed).strip(),
        "PEOPLE:\n" + "\n\n".join(people),
        "THE CONVERSATION SO FAR, in order, latest last (everyone here heard it):\n" + "\n".join(talk_so_far) if talk_so_far else "",
        "WHAT HAPPENED: " + actions.briefed(done) if done else "",
        "MUST APPEAR:\n" + "\n".join(f"- {told_to(who, m)}" for m in musts) if musts else "",
        f"AND NOW {line}",
        UPROAR.format(who=who, me=me, dead=f"They call {' and '.join(g.split()[0] for g in gone)} by name, and it is somebody they knew and not a puzzle." if gone else ""),
    ) if x)


ANSWERING = """HOW {who} ANSWERS:
- As somebody following this conversation would: to what {me} means by that last line, coming after the ones before it.
- If it answers something {who} asked, then it is answered. {who} takes it in, says what they make of it, and does not ask for it, \
or for more of the same, again.
- A joke, a daft remark or idle talk is taken as that: they laugh, groan, tease or give one back, and answer the question if there is \
one. They do not treat it as a clue, a confession or a sign that {me} is ill, and do not turn it round to the trouble here.
- About what is going on here, {who} thinks: they put it together with one thing written above and say what they conclude or feel about it. The thinking is \
theirs, the facts are not: no event, date, object, habit or past dealing that is not written above, however small. Where the facts \
run out they say so in a few words and give their opinion.
- Every answer holds something: a fact, an opinion, a decision, or a refusal and the reason for it. Asking {me} to speak plainly, \
to prove it or to come back with more is not an answer.
- One point, made plainly, that follows from the one before. No riddles, no hints at something they will not explain, and nothing \
said to have happened or been said that is not written above.
- No pet phrase, gesture or object that is already in the conversation above.
- They end on what they think, not by giving {me} a job, asking for the story again or demanding an explanation."""


# "let's cut the lining": work on a thing, and not a question about it
WORKING = re.compile(r"(?i)\b(cut(?:ting)?|open(?:ing)?|rip|tear|pull|hold|lift|fetch|bring|tilt|turn|unpick|hand me|give me|show me|read)\b")


NOT_NOW = re.compile(r"(?i)\b(?:not|nobody|nothing|don't|won't|isn't|never|till|until|before|when|if)\b|\?")


def elsewhere_told(world: World, cid: str, text: str, paragraph: str) -> str:
    """The paragraph without any telling of a thing that is in another room, when the player has just named it. Speech stays."""
    away = not_here(world, cid, text)[1]
    words = {actions.norm(n) for i, spec in world.module.items.items() if world.state.things[i].name in away
             for n in (world.state.things[i].name, *spec.aliases)}
    if not words:
        return paragraph
    told = re.compile(rf"(?i)\b(?:the|that|this) (?:[\w']+ ){{0,2}}(?:{'|'.join(map(re.escape, sorted(words, key=len, reverse=True)))})\b")
    for start, end, shown in reversed(telling._sentences(paragraph)):
        if told.search(shown):
            kept = " ".join(q[0] for q in telling.QUOTED.finditer(paragraph[start:end]))
            paragraph = f"{paragraph[:start].rstrip()} {kept} {paragraph[end:].lstrip()}".strip()
    return paragraph if re.search(r"\w", paragraph) else ""


ALSO_VERBS = {"can", "saw", "will", "may", "might", "set", "left", "light", "watch", "book", "log", "bear", "rose", "drill", "match", "file", "record"}


def not_here(world: World, cid: str, text: str) -> tuple[str, list[str]]:
    """(what the writer must keep to about things the player names that are not in the room, their names). Told only that a
    thing is elsewhere, in a list, a model will still have somebody pick it up and read it out."""
    said, m, scene = f" {actions.norm(text)} ", world.module, actions.observe(world, cid)
    names = lambda i: {actions.norm(n) for n in (world.state.things[i].name, *(m.items[i].aliases if i in m.items else ()))}  # noqa: E731
    here = {n for t in (*scene.items, *scene.carried, *scene.people) for n in names(t.id)}
    # "can you", "I saw": such a word is the thing only with "the" or the like before it
    says = lambda n: any(f" {w} {n} " in said for w in ("the", "a", "that", "this", "your", "my")) if n in ALSO_VERBS else f" {n} " in said  # noqa: E731
    called = lambda i: any(says(n) for n in names(i) - here)  # noqa: E731
    out, away = [], []
    for i, spec in m.items.items():
        thing, holder = world.state.things[i], spec.within
        if thing.hidden is not None:
            if holder and spec.shows and (called(i) or called(holder)):
                out.append(f"What is shut up in the {world.state.things[holder].name} has never been got out. Nobody has seen it, holds "
                           "it or can say what it is or what is on it, whatever was said before.")
        elif thing.at in m.places and thing.at != scene.place_id and called(i):
            away.append((min(at for n in names(i) - here if (at := said.find(f" {n} ")) >= 0), thing.name))
            out.append(f"The {thing.name} is not here. It is in {m.places[thing.at].name}. Nobody here has it, holds it or works on it, "
                       "and if they are asked to they say where it is.")
    return " ".join(dict.fromkeys(out)), [n for _, n in sorted(away)]  # the first they name first


def not_moved(world: World, cid: str, text: str) -> str:
    """Said when somebody has agreed to come, or another place is named: or the walk there is told, and what is found, with nobody gone."""
    at, places, said = world.state.characters[cid].place, world.module.places, f" {actions.norm(text)} "
    bare = lambda n: re.sub(r"^the ", "", actions.norm(n))  # noqa: E731
    coming = [world.state.things[p].name for p, c in world.state.company.items() if c["with"] == cid and world.state.things[p].at == at]
    named = any(f" {w} " in said for i, p in places.items() if i != at for w in {bare(p.name), bare(p.name).split()[-1]})
    if not coming and not named:
        return ""
    return (f"{' and '.join(coming)} will go with the player when they set off. " if coming else "") + \
        f"NOBODY HAS SET OFF: everybody is still in {places[at].name}, whatever has been said. Nobody walks, arrives or finds anything elsewhere in this reply."


def untried(world: World, cid: str, text: str, facts: list[str]) -> str:
    """A thing that tells something when it is used the right way, only shown or spoken of: nobody makes up what it told."""
    if any(e.type == "changed" for e in _this_turn(world, cid)) or any(not f.startswith("You try to handle") for f in facts):
        return ""
    needs, items = {c.needs for s in world.module.stakes.values() for c in s.changes if c.needs}, world.module.items
    said = actions.norm(text)
    for t in actions.observe(world, cid).carried:
        spec = items.get(t.id)
        if spec and needs & set(spec.gives) and any(f" {actions.norm(n)} " in f" {said} " for n in (t.name, *spec.aliases)):
            anybody = next((c.already or c.done for _, c in actions._possible(world, cid) if c.needs in spec.gives
                            and re.search(r"(?i)\b(somebody|someone|anybody)\b", c.deed)), "")
            if anybody:  # what it does here, whoever touches it: the town has written that down
                return f"Whoever looks at the {t.name} or touches it here sees this and nothing else: {anybody}"
            return (f"The {t.name} is only held out or talked about in this moment. It is not tried on anybody, nobody touches it, and "
                    "it shows, changes and proves nothing: never tell what it does or what it says about anyone.")
    return ""


def earlier(world: World, addressed: str, cid: str, text: str) -> str:
    """What the player has already told or asked them on this. Far up among all they remember, it was taken for news."""
    words = lambda s: {w for w in actions.norm(s).split() if len(w) > 3 and w not in PLAIN_WORDS} - names  # noqa: E731
    person = world.state.things[addressed]
    names = set(actions.norm(f"{person.name} {world.state.characters[cid].name}").split())
    past = npc.recent_exchanges(world, cid, addressed, 12)
    hits = {i for i, x in enumerate(past) if words(text) & words(x.said)}
    hits |= {i + 1 for i in hits if i + 1 < len(past)}  # and what was said straight after, about "him" or "it"
    shown = actions.norm(" ".join(thread(world, cid, addressed)))  # whole, further down
    hits = {i for i in hits if actions.norm(past[i].reply)[:50] not in shown}
    return "\n".join(f'- "{past[i].said[:LINE]}" They answered: "{past[i].reply[:LINE]}"' for i in sorted(hits)[-3:])


def untold(world: World, cid: str, pid: str, text: str, told: str) -> str:
    """What they know that the player's words touch on without asking for it. Not knowing of it, a model says the opposite."""
    clues, said = world.module.clues, f" {actions.norm(text)} "
    near = [k for k in actions.clues_on_offer(world, cid, pid) if not clues[k].catches and (clues[k].say or clues[k].text) not in told
            and any(f" {actions.norm(t)} " in said for t in clues[k].topics)]
    return "\n".join(f"- {clues[k].text}" for k in near[:3])


PLAIN_WORDS = set("what when where which about there their they them this that with have from your been were will would could should does "
                  "didn know think tell said just like well okay want need some someone anything something".split())


def fresh_start(world: World, cid: str, paragraph: str) -> str:
    """Without the sentence of looking up and putting things down before an answer, if the last few tellings had one too."""
    first = QUOTED.search(paragraph)
    if not first or not (lead := paragraph[:first.start()]).strip() or lead.rstrip().endswith((",", ":")):
        return paragraph
    lately = [e.data["text"] for e in world.history() if e.type == "told" and e.character == cid and QUOTED.search(e.data["text"])][-3:]
    kept = [s for s in re.split(r"(?<=[.!?])\s+", lead.strip()) if not STOCK.search(s)]
    if not any(STOCK.search(QUOTED.sub(" ", t)) for t in lately) or len(kept) == len(re.split(r"(?<=[.!?])\s+", lead.strip())):
        return paragraph
    rest = paragraph[first.start():]
    after = QUOTED.sub(" ", rest)
    who = next((p.name for p in actions.observe(world, cid).people if any(re.search(rf"\b{re.escape(w)}\b", lead) for w in _called(p.name))), "")
    if kept or not who or any(re.search(rf"\b{re.escape(w)}\b", after) for w in _called(who)):
        return " ".join([*kept, rest])
    return f"{who}: {rest}"


def _now(world: World, cid: str, pid: str) -> str:
    """Whether they are here to be seen, so that nobody agrees that somebody has gone who is lying in front of them."""
    s, name = world.state, world.state.things[pid].name
    if pid in (dead := actions.the_dead(world)):
        return (f" ({name} IS DEAD, killed, and everybody knows it. Whoever answers says so if the player speaks as though {name} were alive.)" if dead[pid] else
                f" (Nobody has seen {name} for some hours, or knows where they are. Whoever answers has no idea, and does not make one up.)")
    if pid in s.gone or pid in actions.hidden_away(world):
        return ""
    if s.things[pid].at == s.characters[cid].place:
        block = world.module.block_at(pid, s.minute)
        asleep = block and block.state == "asleep" and block.place == s.things[pid].at and s.woken.get(pid, 0) <= s.minute
        return f" (At this moment {name} is here in this room{', asleep' if asleep else ''}, where everybody can see them.)"
    if actions.confined(world, pid):
        at = world.module.places.get(s.things[pid].at)
        return f" (At this moment {name} is locked in{f' at {at.name}' if at else ''} and cannot be anywhere else. Everybody knows it.)"
    return ""


MISSING = r"(?:(?:'s|s) (?:bunk|bed|chair|place|seat) is empty|(?: is|'s) (?:missing|gone|not (?:here|in)\b(?! on))| isn'?t (?:here|in)\b(?! on)|(?:'s| has) (?:disappeared|vanished))"


def right_here(world: World, cid: str, addressed: str, text: str) -> list[tuple[str, bool]]:
    """Whoever the player has just called missing who is in front of them, and whether they are asleep."""
    out = []
    said = text.replace("\u2019", "'")
    for p in actions.observe(world, cid).people:
        if p.id == addressed or p.id not in world.module.people:
            continue
        name = re.escape(p.name.split()[0])
        if re.search(rf"(?i)\b{name}{MISSING}|\bwhere(?:'s| is) {name}\b", said):
            out.append((p.name, "asleep" in _now(world, cid, p.id)))
    return out


def named(world: World, cid: str, addressed: str, text: str) -> str:
    """Who the people named are, so that nothing untrue said of them is taken up as though it were news."""
    words = f" {actions.norm(text)} "
    out, now = [], []
    for pid, spec in world.module.people.items():
        person = world.state.things[pid]
        parts = [n for n in actions.norm(person.name).split() if len(n) > 2 and n not in ("old", "the", "mrs")]
        if pid != addressed and any(f" {n} " in words or f" {n}s " in words for n in parts):
            out.append(f"{person.name}: {spec.known_as or person.description}")
            now.append(_now(world, cid, pid))
    return ("Who is named, as everyone concerned knows them: " + " ".join(out) + " If what the player says of any of "
            "them does not fit this or anything else known, whoever answers says so and does not build on it: no one "
            "invents details to go with it."
            + ("\n\nSO AT THIS MOMENT, and if the player has just said otherwise the player is wrong and is told so:" + "".join(now) if any(now) else "")) if out else ""


def unknown(world: World, cid: str, text: str) -> str:
    """A line about any name the player has used that belongs to nobody, so that nobody plays along."""
    names = grounding.strangers(world, cid, text)
    if names and world.module.setting.outside:
        return (f"The player names {' and '.join(names)}. Nobody and nothing here is called that, and nobody here goes along with it if they are told "
                "that it is. If it is something of the wide world, whoever answers knows it as anybody would.")
    return (f"The player names {' and '.join(names)}. There is nobody and nothing of that name here: whoever answers "
            "says they do not know it, and nobody goes along with it.") if names else ""


ANSWER = """You write how one person in a text adventure set in {setting} answers what the player has just asked of \
them. """ + npc.SWEARING + """ {speech} Write plain, everyday English that anyone can follow. Reply as JSON.
manner: one or two sentences on what {name} does or how they look as they take it. No speech, no quotation marks, no new \
facts, no other people. Call the player "you", and {name} "he" or "she" as their description makes plain. Nothing changes \
hands, and {name} does not leave or set off.
say: only the words {name} says aloud, about 55 at most, in their own voice, without quotation marks. It must agree with \
what is settled under MUST APPEAR. Promise nothing that is not settled there.
other: the name of ONE other person listed under PEOPLE HERE who would naturally put in a word, or "".
other_say: their words, at most 15, or "". They may tease, worry or take a side, but agree to nothing, promise nothing \
and state no new fact."""
ANSWER_SCHEMA = {"type": "object", "properties": {k: {"type": "string"} for k in ("manner", "say", "other", "other_say")},
                 "required": ["manner", "say", "other", "other_say"]}
QUOTES = '"\u201c\u201d'


async def voice_result(world: World, cid: str, pid: str, prompt: str, model: LLMClient) -> tuple[str, dict[str, str]]:
    """(how they take it, who says what). The game has printed what was decided: this is only its sound."""
    name = world.state.things[pid].name
    system = ANSWER.format(setting=world.module.setting.description, speech=world.module.setting.speech, name=name)
    got = (await model.complete(prompt, system=system, schema=ANSWER_SCHEMA, max_tokens=400)).parsed
    got = got if isinstance(got, dict) else {}
    clean = lambda k: " ".join(str(got.get(k) or "").split()).strip(QUOTES)  # noqa: E731
    manner = " ".join(x for x in re.split(r"(?<=[.!?])\s+", clean("manner"))
                      if x and not re.search(f"[{QUOTES}]", x) and not confront.HANDLES.search(x))
    said = {pid: clean("say")} if clean("say") else {}
    others = {p.name: p.id for p in actions.observe(world, cid).people if p.id != pid and p.id in world.module.people}
    if said and (other := others.get(clean("other"))) and clean("other_say"):
        said[other] = clean("other_say")
    return manner, said


async def scene(world: World, cid: str, text: str, facts: list[str], wronged: list[tuple[str, str]],
                addressed: str, writer: LLMClient, judge: LLMClient | None, teller: LLMClient | None = None,
                in_scene: bool = False, room: tuple[str, ...] | None = None) -> AsyncIterator[dict]:
    """Stream the moment, then let those present remember it."""
    if not addressed and not actions.observe(world, cid).people:  # alone: just say what happened
        yield {"t": actions.printed(facts)}
        return
    if teller and addressed and ASKING.search(text):  # questions about people and the past get the better model
        writer = teller
    musts, got = [], None
    if addressed:
        if seen := right_here(world, cid, addressed, text):  # told so in so many words, a small model still agreed that they had gone
            yield {"notice": " ".join(f"{name} is right here{', asleep' if asleep else ''}." for name, asleep in seen)}
            return
        got = await talk.weigh(world, cid, addressed, text, judge)
        for note in got.notices:
            yield {"notice": note}
        if getattr(world, "pressing", None) is None and not NOT_NOW.search(text) and (away := not_here(world, cid, text)[1]):
            words = {actions.norm(n) for i, spec in world.module.items.items() if world.state.things[i].name == away[0]
                     for n in (away[0], *spec.aliases)}
            if re.search(rf"{WORKING.pattern} (?:\w+ ){{0,3}}(?:{'|'.join(map(re.escape, words))})\b", actions.norm(text)):
                yield {"notice": f"The {away[0]} {'are' if re.search('[^s]s$', away[0]) else 'is'}n't here."}
        if set_line := got.part or got.turns_to:  # left to a model, they repeat whatever they said to it last time
            yield {"t": set_line}
            return
        musts = [m for m in (got.limit, got.going, got.show and f"{OUTCOME}: {got.show}",
                             got.clue and npc.clue_note(world, cid, got.clue)) if m]
    clue, pressed = got and not got.again and got.clue, bool(got and got.pressed)
    system = SYSTEM.format(setting=world.module.setting.description, speech=world.module.setting.speech) + npc.outside(world)
    up = addressed and not wronged and addressed in theory.uproar(world, cid) and not any(m.startswith(OUTCOME) for m in musts)
    if up and (takes := theory.takes_it(world, cid, addressed, text)):
        musts = [*musts, f'they take what they have just been told seriously, and say what it means, plainly and to the end, in close to these words: "{takes}"']
    written = " ".join([text, *musts, *(theory.uproar(world, cid).values() if up else [])])
    prompt = uproar(world, cid, text, facts, addressed, musts, room) if up else brief(world, cid, text, facts, wronged, addressed, musts, room)
    if addressed and getattr(world, "pressing", None) is not None:
        try:
            manner, said = await voice_result(world, cid, addressed, prompt, writer)
        except Exception as e:
            yield {"notice": f"({type(e).__name__})"}
            return
        if manner:
            yield {"t": manner + "\n\n"}
        for i, line in said.items():
            yield {"t": f'{world.state.things[i].name}: "{line}"\n\n'}
    else:
        told, waiting = "", ""
        new = _this_turn(world, cid)

        async def passed(paragraph: str) -> str:
            """What of it may be shown."""
            paragraph = re.sub(r"^\s*Paragraph for ([^:\n]{2,40}):", r"\1:", paragraph)
            paragraph = unpriced(quoted(world, cid, paragraph, addressed or ""), world.module.rules.coin)
            if not paragraph or BRIEFING.search(paragraph) or not present(world, cid, paragraph, addressed or ""):
                return ""
            paragraph = META.sub("", STAGED.sub("", paragraph)).strip()
            if up:
                paragraph = not_echoed(world, cid, paragraph, text, addressed)
                paragraph = unvouched(world, paragraph, written)
                if not paragraph:
                    return ""
            paragraph = elsewhere_told(world, cid, text, fresh_start(world, cid, paragraph))
            return await telling.true_only(world, cid, paragraph, new, judge) if judge is not None else paragraph

        try:
            async for chunk in writer.stream([{"role": "user", "content": prompt}], system=system, max_tokens=MAX_TOKENS):
                *done, waiting = (waiting + chunk).split("\n\n")
                for paragraph in done:
                    if shown := await passed(paragraph):
                        told += shown + "\n\n"
                        yield {"t": shown + "\n\n"}
            if shown := await passed(waiting):
                told += shown
                yield {"t": shown}
        except Exception as e:  # what happened still happened
            yield {"t": actions.printed(facts)}
            yield {"notice": f"({type(e).__name__})"}
            return
        told = told.strip()
        if not told:
            yield {"t": actions.printed(facts) or "Nothing comes of it."}
            return
        said = spoken(world, cid, told, addressed)
        if (clue or pressed or got and got.airs) and addressed not in said and world.state.things[addressed].at == world.state.characters[cid].place:
            # what they had to say was never written, or was struck out: they still have to say it
            name, answer = world.state.things[addressed].name, ""
            yield {"speaker": name}
            try:
                async for chunk in npc.line(world, cid, addressed, f"{world.state.characters[cid].name} said or did this to you: {text}",
                                            " ".join(f"{told_to(name, m.rstrip('.'))}." for m in musts) + " Say it now.", writer):
                    answer += chunk
                    yield {"say": chunk}
            except Exception as e:
                yield {"notice": f"({type(e).__name__})"}
            if answer.strip():
                said[addressed] = answer.strip()
    if addressed in said and (more := talk.unsaid(world, cid, got, said[addressed])):
        said[addressed] += f" {more}"
        yield {"t": f'\n\n{world.state.things[addressed].name}: "{more}"'}
    me = world.state.characters[cid].name
    names = {i: world.state.things[i].name for i in said}
    to = f", to {world.state.things[addressed].name}" if addressed else ""
    actions.overhear(world, cid, [(cid, f"{me} said or did{to}", text),
                                  *((i, f"{names[i]} said", line) for i, line in said.items())],
                     but=(addressed,) if addressed else (), weighty=pressed)
    for note in onair.heard(world, cid, [(cid, f"{me} said on air", text),
                                         *((i, f"{names[i]} said on air", line) for i, line in said.items())]):
        yield {"notice": note}
    for i, line in said.items():  # whoever says they will, will
        if i != addressed and getattr(world, "pressing", None) is not None:
            continue
        for note in await talk.bind(world, cid, i, line, judge, text, got.show if got and i == addressed else ""):
            yield {"notice": note}
    if in_scene:
        for i, line in said.items():
            if i != addressed:
                actions.record(world, f'{names[i]} said: "{line}"')
    if not addressed:
        return
    if world.state.things[addressed].at != world.state.characters[cid].place:
        actions.remember(world, cid, addressed, f"{world.state.characters[cid].name} said or did: {text}. "
                                                f"You said: {said.get(addressed) or '(nothing)'}")
        return
    reply = said.get(addressed) or "(nothing)"
    if in_scene:  # a scene keeps its own record, and talking in it takes no time
        actions.record(world, f'{world.state.things[addressed].name} said: "{reply}"')
        actions.remember(world, cid, addressed, f"{world.state.characters[cid].name} said or did: {text}. You said: {reply}", text, reply if addressed in said else "")
    elif note := actions.speak(world, cid, addressed, text, reply):
        yield {"notice": note}
    if addressed in said:
        for note in await talk.teach(world, cid, got, said[addressed], judge):
            yield {"notice": note}
