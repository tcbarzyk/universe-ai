"""One writer for a whole moment: what you did, and how everyone there takes it (a town opts in with `scene_writer`).

Code has already decided what happened; this only tells it. The writer is never given anybody's secret, and only the
person being spoken to is given what they know, so nobody present can blurt out somebody else's business.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, confront, agency, deeds, grounding, npc, sway, catching, onair
from . import tasks, telling
from .save import World

KEPT = 300  # characters of any one memory or line that goes to an onlooker
SO_FAR = 6  # lines of a gathering that whoever answers is reminded of
STAGED = re.compile(r"\*[^*\n]{0,200}\*\s*")  # *sets down the cup*: the telling is not marked up
QUOTED = re.compile(r'["\u201c]([^"\u201c\u201d]*)["\u201d]')
TITLES = {"old", "young", "mr", "mrs", "master", "mistress", "sir", "lady", "brother", "sister", "the"}
ASKING = re.compile(r"(?i)\b(who|why|where|when|what happened|how did|did you|have you|tell me|about|remember)\b")  # facts are wanted
NUMBER = (r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|"
          r"hundred|half a|a few|[a-z]+ty-[a-z]+)")
BRIEFING = re.compile(r"WHAT HAPPENED|PEOPLE HERE|THINGS HERE|FOR SALE|MUST APPEAR|THE PLAYER|(?i:\bnarrat|the player's)")
MAX_TOKENS = 600  # room to finish; the length asked for in the prompt is what keeps it short

SYSTEM = """You write one moment of a text adventure set in {setting}. Tell what happens as the player, \
"you", does or says something: first what they did, then how the people there take it. Always call the player "you" \
in the telling (people speaking may use their name); if they only spoke, do not repeat their words back. They may answer each other, \
tease, argue or join in, each in their own way. {speech}

Write plain, everyday English that anyone can follow. Explain any unusual word by what it does. Show feeling by what \
people say and do; never remark on somebody's tone, and no clever figures of speech. At most 80 words, ending on a \
finished sentence. Start a new paragraph for each person who speaks or acts, and put speech in quotation marks with \
the speaker named. Only the one or two people it concerns react. A habit or pet subject shows only now and then, never \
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
Free to invent: opinions, jokes, grumbles, gossip about each other, tall tales, moods, and small harmless things that \
happen around what the player did."""


def _person(world: World, cid: str, pid: str, addressed: bool, fresh: set[str] = frozenset()) -> str:
    """One person's sheet. Whoever is spoken to gets all of it; an onlooker only how things are with them."""
    thing, mine = world.state.things[pid], npc.sheet(world, cid, pid, fresh=fresh)
    out = [f"### {thing.name}: {thing.description} {actions.showing(world, pid)} {actions.posture(world, pid)}".rstrip(),
           f"Manner: {mine.temperament} Talks: {mine.voice}"]
    if mine.character:
        out.append(mine.character)
    block = actions.current_block(world, pid)
    out.append(f"Right now they are {actions.seen_doing(world, pid, block.doing)}." if block else
               f"Told to them, about themselves: {why}" if (why := actions.why_here(world, pid)) else "")
    player = world.state.characters[cid].name
    out.append(f"Towards {player}: {actions.regard_label(world.state.regard_of(pid, cid))}.")
    if known := actions.known_as(world, cid, pid):
        out.append(f"About {player}: {known}")
    out += [x for x in (mine.trouble, mine.hurt, mine.meaning.strip(), npc.holding(world, pid)) if x]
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
    if mine.samples:
        out.append("How they sound (never quote or echo these): " + " / ".join(mine.samples))
    out.append("Spoken to, so may draw on this (and on nothing else for facts; otherwise they dodge, joke or "
               "admit ignorance in their own way, never with a bare \"I don't know\"):")
    about = [mine.background, mine.account, *mine.beliefs, *mine.revealed, mine.out]
    out += [f"- {a}" for a in about if a] + [mine.ties, mine.deals]
    if mine.thoughts:
        out.append(f"What has been put to them lately: {mine.thoughts}")
    return "\n".join(x for x in out if x)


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


def _called(name: str) -> list[str]:
    return [name, *(w for w in name.split() if w.lower() not in TITLES)]


def present(world: World, cid: str, paragraph: str, also: str = "") -> bool:
    """False if somebody who is not here speaks or acts in it. Being talked about, inside quotes, is fine."""
    here = {p.id for p in actions.observe(world, cid).people} | ({also} - {""})
    telling = " ".join(s for s in re.split(r"(?<=[.!?])\s+", QUOTED.sub(" ", paragraph)) if not s.startswith("You "))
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


def spoken(world: World, cid: str, told: str, addressed: str = "") -> dict[str, str]:
    """What each person here said aloud: the only part of a moment that anyone carries away."""
    people = [(p.id, p.name) for p in actions.observe(world, cid).people]
    if addressed and addressed not in {i for i, _ in people}:  # leaving as they answer
        people.append((addressed, world.state.things[addressed].name))
    out: dict[str, str] = {}
    last = addressed  # a paragraph that names nobody carries on with whoever was last in view
    for paragraph in told.split("\n\n"):
        quotes = QUOTED.findall(paragraph)
        telling = QUOTED.sub(" ", paragraph).strip()
        named = [(m.start(), pid) for pid, name in people for w in _called(name)
                 if (m := re.search(rf"\b{re.escape(w)}\b", telling))]
        if named:
            last = min(named)[1]
        if quotes and last and not telling.startswith("You "):  # those are the player's own words
            out[last] = f"{out.get(last, '')} {' '.join(quotes)}".strip()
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


def brief(world: World, cid: str, text: str, facts: list[str], wronged: list[tuple[str, str]],
          addressed: str, musts: list[str], room: tuple[str, ...] | None = None) -> str:
    """Everything the writer is told about this moment."""
    scene = actions.observe(world, cid)
    chosen = _taking_part(world, scene, wronged, addressed, room or ())
    new = " ".join(f for f in facts if f.startswith(("You take", "You pick")) or f.endswith(  # not so before this moment
        ("is alight.", "burns.", "breaks.", "comes open.")))
    described = lambda things: "\n".join(  # noqa: E731
        f"- {t.name}{' (changed or picked up only just now)' if t.name in new else ''}: {actions.known(world, t)}"
        for t in things) or "- nothing"
    moved, fresh = just_now(world, cid)
    visible = {t.id for t in (*scene.items, *scene.carried)}
    away = [world.state.things[i].name for i, spec in world.module.items.items()
            if i not in visible and world.state.things[i].hidden is None
            and world.state.things[i].at in world.module.places and world.state.things[i].at != scene.place_id]
    people = "\n\n".join(_person(world, cid, p.id, p.id == addressed, fresh) for p in scene.people if p.id in chosen)
    if addressed and addressed not in {p.id for p in scene.people}:
        people = "\n\n".join(x for x in (people, _person(world, cid, addressed, True, fresh)
                                         + "\nThey are on their way out as they answer.") if x)
    must = [f"- {world.state.things[pid].name} {_cue(world, cid, pid, act)}"
            for pid, act in wronged if act != "ignore"]
    must += [f"- {world.state.things[addressed].name} {m}" for m in musts] if addressed else []
    changed = actions.changed_for(world, addressed) if addressed else []  # by the question: old answers outweigh it above
    return "\n\n".join(part for part in (
        "ALL THE PLACES THERE ARE: " + ", ".join(p.name for p in world.module.places.values()),
        "WAYS between them, and there are no others: " + actions.ways(world) + ".",
        f"WHERE: {scene.place}. {scene.description} {actions.facts(world, scene.place_id)} It is {scene.time}.",
        f"THINGS HERE:\n{described(scene.items)}\nCARRIED BY THE PLAYER:\n{described(scene.carried)}",
        "FOR SALE: " + ("; ".join(o["item"] for o in scene.offers) or "nothing"),
        "SOMEWHERE ELSE, so nobody here can see, hold or use them: " + ", ".join(away) if away else "",
        "COMMON TALK: " + " ".join((npc.heard_about(world, addressed) if addressed else actions.common_talk(world))
                                   + ([world.state.news] if world.state.news else [])),
        npc.elsewhere(world, cid, addressed).strip(),
        f"PEOPLE HERE:\n{people or 'nobody'}",
        "MUST APPEAR:\n" + "\n".join(must) if must else "",
        f"THE PLAYER (\"you\"; people call them {world.state.characters[cid].name}) typed: {text}",
        "HOW THE PLAYER LOOKS NOW (true whatever was said of them before): " + actions.appearance(world, cid) if actions.appearance(world, cid) else "",
        ("They say it to everyone here. " + world.state.things[addressed].name + " answers"
         + "".join(f", and {world.state.things[p].name} may too" for p in room) + "." if room is not None else
         f"They say or do it to {world.state.things[addressed].name}, and it is {world.state.things[addressed].name} "
         "who answers.") if addressed else "",
        f"WHAT HAS CHANGED for {world.state.things[addressed].name}. If it bears on what is said to them they answer from "
        "this, and take back anything they are remembered saying that no longer fits it: " + " ".join(changed)
        if changed else "",
        unknown(world, cid, text),
        named(world, cid, addressed, text),
        "WHAT HAPPENED: " + (actions.briefed(facts) or "Only what was said."),
        "CHANGED HANDS IN THIS VERY MOMENT (it was otherwise until now, so tell it happening): " + "; ".join(moved) + "."
        if moved else "NOTHING CHANGES HANDS in this moment. Whatever is offered or held out stays where CARRIED and "
        "THINGS HERE have it: nobody takes, drinks, eats or pockets anything.",
    ) if part)


def named(world: World, cid: str, addressed: str, text: str) -> str:
    """Who the people named are, so that nothing untrue said of them is taken up as though it were news."""
    words = f" {actions.norm(text)} "
    out = []
    for pid, spec in world.module.people.items():
        person = world.state.things[pid]
        parts = [n for n in actions.norm(person.name).split() if len(n) > 2 and n not in ("old", "the", "mrs")]
        if pid != addressed and any(f" {n} " in words or f" {n}s " in words for n in parts):
            out.append(f"{person.name}: {spec.known_as or person.description}")
    return ("Who is named, as everyone concerned knows them: " + " ".join(out) + " If what the player says of any of "
            "them does not fit this or anything else known, whoever answers says so and does not build on it: no one "
            "invents details to go with it.") if out else ""


def unknown(world: World, cid: str, text: str) -> str:
    """A line about any name the player has used that belongs to nobody, so that nobody plays along."""
    names = grounding.strangers(world, cid, text)
    return (f"The player names {' and '.join(names)}. There is nobody and nothing of that name here: whoever answers "
            "says they do not know it, and nobody goes along with it.") if names else ""


def _gave_way(world: World, cid: str, pid: str) -> bool:
    """Has a threat, this very moment, got them to answer?"""
    return any(e.type == "held" and e.character == cid and e.data["person"] == pid and e.data["outcome"] == "gave"
               and e.data["ask"] == "answer" for e in _this_turn(world, cid))


async def scene(world: World, cid: str, text: str, facts: list[str], wronged: list[tuple[str, str]],
                addressed: str, writer: LLMClient, judge: LLMClient | None, teller: LLMClient | None = None,
                in_scene: bool = False, room: tuple[str, ...] | None = None) -> AsyncIterator[dict]:
    """Stream the moment, then let those present remember it."""
    if not addressed and not actions.observe(world, cid).people:  # alone: just say what happened
        yield {"t": actions.printed(facts)}
        return
    if teller and addressed and ASKING.search(text):  # questions about people and the past get the better model
        writer = teller
    musts, clue, offered, pressed, faced = [], None, [], False, None
    if addressed:
        nobody = unknown(world, cid, text)  # nothing said about someone who does not exist is weighed
        strict, pressing = world.module.rules.confront, getattr(world, "pressing", None)
        chat = strict and pressing is None  # asking and talking: nothing is weighed (sway.read sees to it)
        if strict and (heard := confront.hear(world, cid, addressed) if "?" in text or ASKING.search(text) else []):
            for note in heard:
                yield {"notice": note}
        faced = await catching.put(world, cid, addressed, text, judge) if judge is not None and not nobody else None
        tried = None
        if judge is not None and not faced and not nobody:
            tried = await sway.read(world, cid, addressed, text, judge)
        if chat and not tried and confront.ATTEMPT.search(text):
            yield {"notice": confront.HINT.format(name=world.state.things[addressed].name)}
        # asked to do a job, they are not being told where to go
        if tried and strict and (chosen := (pressing or {}).get("with")) in (ids := confront.found_ids(world, cid)):
            tried = {**tried, "proof": [*(tried.get("proof") or []), ids.index(chosen) + 1]}
        going = judge is not None and (tried or {}).get("act") != "task" \
            and await agency.told_where(world, cid, addressed, text, judge)
        if pressing is not None and not tried and not going:  # they chose to persuade: the game says how it went
            yield {"notice": f"Nothing changes with {world.state.things[addressed].name}."}
            musts.append("You have not agreed to anything. Do not agree to do anything, and do not set off.")
            pressing["nothing"] = True
        elif chat and not tried and not going:
            musts.append("You are only being talked to. Promise nothing and do not set off to do anything.")
        if going:  # news they were after, not something to be talked into
            musts.append(going)
        elif faced:
            notices, show = faced
            pressed = True
            for note in notices:
                yield {"notice": note}
            musts.append(f"shows this outcome: {show}")
        elif tried:
            notices, show = sway.sway(world, cid, addressed, tried)
            pressed = True
            for note in notices:
                yield {"notice": note}
            if tried.get("act") == "part":  # a set line: left to a model, they repeat whatever they said to it last time
                stays = "nods, and stays put" if tried["stay"] else "nods, and lets you go on alone"
                yield {"t": f"{world.state.things[addressed].name} {stays}."}
                return
            here = world.state.things[addressed].at == world.state.characters[cid].place  # not if they have gone off
            if here and (other := sway.turns_to(world, addressed)):  # what they do next is the answer: it is told once
                yield {"t": f"{world.state.things[addressed].name} hears you out, and turns to {other}."}
                return
            if show:
                musts.append(f"shows this outcome: {show}")
        offered = actions.clues_on_offer(world, cid, addressed)
        if not npc.has_account(world, addressed) and not faced and not going:
            clue = await npc.asked_about(world, cid, addressed, text, judge)
            if clue and _gave_way(world, cid, addressed):  # made to answer truthfully, they do not get to lie
                clue = next((k for k, c in world.module.clues.items() if c.catches == clue), clue)
            if clue:
                musts.append(npc.clue_note(world, cid, clue))
                if clue in world.state.characters[cid].clues:
                    clue = None  # said before: nothing new to learn
    system = SYSTEM.format(setting=world.module.setting.description, speech=world.module.setting.speech)
    prompt = brief(world, cid, text, facts, wronged, addressed, musts, room)
    if in_scene and (so_far := world.state.scene_log[-SO_FAR:]):
        prompt += "\n\nSAID AND DONE SO FAR, which everyone here saw and heard:\n" + "\n".join(f"- {x[:KEPT]}" for x in so_far)
    told, waiting = "", ""
    new = _this_turn(world, cid)

    async def passed(paragraph: str) -> str:
        """What of it may be shown."""
        paragraph = unpriced(paragraph, world.module.rules.coin)
        if not paragraph or BRIEFING.search(paragraph) or not present(world, cid, paragraph, addressed or ""):
            return ""
        paragraph = STAGED.sub("", paragraph).strip()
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
    if (clue or pressed) and addressed not in said and world.state.things[addressed].at == world.state.characters[cid].place:
        # what they had to say was never written, or was struck out: they still have to say it
        name, answer = world.state.things[addressed].name, ""
        yield {"speaker": name}
        try:
            async for chunk in npc.line(world, cid, addressed, f"{world.state.characters[cid].name} said or did this to you: {text}",
                                        " ".join(f"{name} {m}." for m in musts) + " Say it now.", writer):
                answer += chunk
                yield {"say": chunk}
        except Exception as e:
            yield {"notice": f"({type(e).__name__})"}
        if answer.strip():
            said[addressed] = answer.strip()
    me = world.state.characters[cid].name
    names = {i: world.state.things[i].name for i in said}
    to = f", to {world.state.things[addressed].name}" if addressed else ""
    actions.overhear(world, cid, [(cid, f"{me} said or did{to}", text),
                                  *((i, f"{names[i]} said", line) for i, line in said.items())],
                     but=(addressed,) if addressed else (), weighty=pressed)
    for note in onair.heard(world, cid, [(cid, f"{me} said on air", text),
                                         *((i, f"{names[i]} said on air", line) for i, line in said.items())]):
        yield {"notice": note}
    if judge is not None:  # whoever says they will, will
        for i, line in said.items():
            if i == addressed and any(sway.turned_down(x) for x in musts):
                continue
            for note in await tasks.promised(world, cid, i, line, judge, text if i == addressed else ""):
                yield {"notice": note}
        for i, line in said.items():
            await npc.voiced(world, cid, i, line, judge)
    if in_scene:
        for i, line in said.items():
            if i != addressed:
                actions.record(world, f'{names[i]} said: "{line}"')
    if judge is not None and world.module.rules.records_claims:
        for i, line in said.items():
            for note in await npc.on_record(world, cid, i, text, line, judge):
                yield {"notice": note}
    if not addressed:
        return
    if world.state.things[addressed].at != world.state.characters[cid].place:
        actions.remember(world, cid, addressed, f"{world.state.characters[cid].name} said or did: {text}. "
                                                f"You said: {said.get(addressed) or '(nothing)'}")
        return
    reply = said.get(addressed) or "(nothing)"
    if in_scene:  # a scene keeps its own record, and talking in it takes no time
        actions.record(world, f'{world.state.things[addressed].name} said: "{reply}"')
        actions.remember(world, cid, addressed, f"{world.state.characters[cid].name} said or did: {text}. You said: {reply}")
    elif note := actions.speak(world, cid, addressed, text, reply):
        yield {"notice": note}
    if clue and addressed in said:  # the notes never get ahead of the talk
        yield {"notice": actions.learn(world, cid, clue)}
    elif npc.has_account(world, addressed) and judge is not None and addressed in said:
        for k in await npc.conveyed(world, offered, said[addressed], judge):
            yield {"notice": actions.learn(world, cid, k)}
