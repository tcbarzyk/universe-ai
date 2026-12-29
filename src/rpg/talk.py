"""What a line settles before anyone answers it, and what an answer then binds or teaches.

Every way of speaking to somebody comes through here: the scene writer, one person alone (at a door or on the
telephone too), and a scene in progress. Only how the reply gets written differs, so a rule about talking goes in
this file and nowhere else."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import accuse, actions, agency, blackmail, catching, confront, npc, suspicion, sway, tasks, theory, word
from .save import World


NOT_AGREED = "You have not agreed to anything. Do not agree to do anything, and do not set off."


WILL_NOT = re.compile(r"(?i)\b(?:not (?:going to |gonna )?|won't |don't (?:want to |wanna )?|can't |refuse to |rather not )accus")
ACCUSING = re.compile(r"(?i)\b(kill(?:ed|er|ing)?|murder\w*|poison\w*|drugged|sabotag\w*|stole|thief|did it|is guilty|i accuse|accuse \w+)\b")
LOOSE = ("This was said casually, and you take it as loose talk, whoever it is about. If it is a charge against somebody, "
         "answer in your own way that if they really mean it they had better say it like they mean it. Nothing is decided "
         "by it: you do not act on it, promise nothing and do not set off.")


@dataclass
class Weighed:
    pid: str
    asked: str = ""  # the player's line
    notices: list[str] = field(default_factory=list)  # what the game says, ahead of the reply
    show: str = ""  # settled: the reply has to show it
    going: str = ""  # news they were after, which they are to get across as they set off
    limit: str = ""  # what they are not to agree to
    clue: str | None = None  # what they were asked for, to be put into the reply
    again: bool = False  # ...and have told before
    airs: dict | None = None  # whom they suspect and why, which their answer gives
    offered: list = field(default_factory=list)  # what somebody with an account may let out unasked
    pressed: bool = False  # something was weighed
    part: str = ""  # asked to stop coming along: a set line that says they will
    turns_to: str = ""  # their answer is what they now do to somebody else


def _forced(world: World, cid: str, pid: str, since: int) -> bool:
    """Has a threat, this very moment, got them to answer?"""
    return any(e.type == "held" and e.character == cid and e.data["person"] == pid and e.data["outcome"] == "gave"
               and e.data["ask"] == "answer" for e in world.history()[since:])


async def weigh(world: World, cid: str, pid: str, text: str, judge: LLMClient | None) -> Weighed:
    """Everything a line to this person changes, before they answer it."""
    from . import writer  # it builds on this
    got = Weighed(pid, text)
    since = len(world.history())
    strict, pressing = world.module.rules.confront, getattr(world, "pressing", None)
    chat = strict and pressing is None  # asking and talking: nothing is weighed (sway.read sees to it)
    name = world.state.things[pid].name
    nobody = writer.unknown(world, cid, text)  # nothing said about someone who does not exist is weighed
    faced = tried = None
    if judge is not None and not nobody:
        faced = await catching.put(world, cid, pid, text, judge)
        if not faced:
            tried = await sway.read(world, cid, pid, text, judge)
    if chat and not tried and confront.ATTEMPT.search(text) and not ("?" in text and confront.ASKS_FACT.search(text)) and not ACCUSING.search(text):
        got.notices.append(confront.HINT.format(name=name))
    if theory.uproar(world, cid):  # nobody wants a word about buttons in the middle of that
        got.notices = [n for n in got.notices if n != confront.HINT.format(name=name)]
    picked = (pressing or {}).get("want") not in (None, "believe")  # they asked for something: that is what is weighed
    if judge is not None and not picked and (tried or {}).get("act") != "task":  # asked to do a job, they are not being told where to go
        got.going = await agency.told_where(world, cid, pid, text, judge)
    if pressing is not None and not tried and not got.going:  # they chose to persuade: the game says how it went
        got.notices.append(f"Nothing changes with {name}.")
        got.limit = NOT_AGREED
        pressing["nothing"] = True
    elif chat and not tried and ACCUSING.search(text) and "?" not in text and not WILL_NOT.search(text):  # said casually: it is taken casually (D-069)
        if accuse.decided(world):  # it is no charge any more, but what to do about it
            places = " or ".join(dict.fromkeys(x["place"] for x in accuse.choices(world)))
            got.notices += [f"That is yours to decide, in {places[:1].lower() + places[1:]}."] if places else []
            got.limit = "Say what you think of it. The decision is theirs to make, and it is not made by saying it to you."
        else:
            if not theory.uproar(world, cid) or suspicion.about(world, text):
                got.notices.append("To make that count, use Accuse.")
            got.limit = LOOSE
    elif chat and not tried and not got.going:
        got.limit = "You are only being talked to. Promise nothing and do not set off to do anything."
    if faced:
        notices, got.show = faced
        got.notices += notices
        got.pressed = True
    elif tried and not got.going:
        notices, got.show = sway.sway(world, cid, pid, tried)
        got.notices += notices
        if pressing is not None and not notices:  # weighed and came to nothing: said all the same
            got.notices.append(f"Nothing changes with {name}.")
            if not got.show:
                got.limit, pressing["nothing"] = NOT_AGREED, True
        got.pressed = True
        if tried.get("act") == "part":
            got.part = f"{name} {'nods, and stays put' if tried['stay'] else 'nods, and lets you go on alone'}."
            return got
        if other := sway.turns_to(world, pid):
            got.turns_to = f"{name} hears you out, and turns to {other}."
            return got
    if chat and not tried and not got.show and (caught := confront.just_seen(world, cid, pid)):  # out where they should not be: that is what they are asked about
        got.show, got.limit = f"is asked about what they have just been seen doing here, and answers that and nothing else, in words like these: {caught}", ""
        return got
    if chat and not tried and not got.show and not got.going:
        got.notices += theory.tell(world, cid, pid, text)
    if not got.show and not got.going and word.faced(world, cid, pid):  # they came with something, and this is the answer to it (D-086)
        got.limit = ("They are answering what you have just come to them about. Take that up and nothing else: say whether it is good enough for "
                     "you, and why. Promise nothing and do not set off to do anything.")
        return got
    if strict and not got.show and not got.going and ("?" in text or writer.ASKING.search(text)) and (owed := confront.owed(world, cid, pid, text)):
        clues = world.module.clues  # noted only when it is what was asked after, and then it is what they say
        got.notices += confront.hear(world, cid, pid, [k for _, k in owed])
        got.show = " ".join(f"owns up to this, in their own words: {clues[k].say or clues[k].text}" if who == pid else
                            f"says outright that {world.state.things[who].name} has admitted this to them: {clues[k].text}" for who, k in owed)
        got.limit = ""
        return got
    if not got.show and not got.going:  # asked what they make of it all, they say (D-071)
        got.airs, got.show = suspicion.asked(world, cid, pid, text)
        if got.show:
            got.limit = ""
            return got
    offered = actions.clues_on_offer(world, cid, pid)
    seen_off = bool(tried) and blackmail.is_one(tried) and world.state.holds.get(pid, {}).get("outcome") != "gave"
    if npc.has_account(world, pid):
        got.offered = offered
    elif not faced and not got.going and not seen_off:  # a threat seen off gets nothing
        clue = await npc.asked_about(world, cid, pid, text, judge)
        if clue and _forced(world, cid, pid, since):  # made to answer truthfully, they do not get to lie
            clue = next((k for k, c in world.module.clues.items() if c.catches == clue), clue)
        got.clue, got.again = clue, clue in world.state.characters[cid].clues
    return got


async def bind(world: World, cid: str, pid: str, line: str, judge: LLMClient | None, asked: str,
               show: str = "") -> list[str]:
    """What somebody has said aloud holds them: a job they took on, and what they have now stated."""
    if judge is None:
        return []
    notes = []
    if not sway.turned_down(show):
        notes += await tasks.promised(world, cid, pid, line, judge, asked)
    await npc.voiced(world, cid, pid, line, judge)
    if world.module.rules.records_claims:
        notes += await npc.on_record(world, cid, pid, asked, line, judge)
    return notes


def unsaid(world: World, cid: str, got: Weighed, reply: str) -> str:
    """What the player is about to be given in their notes and has not been told, in the town's own words: it is added to
    the reply, so that nothing goes in the journal that nobody said."""
    if got.airs:
        say = "" if suspicion.heard(world, cid, got.pid, got.airs) else got.airs["say"]
    else:
        say = world.module.clues[got.clue].say if got.clue and not got.again else ""
    if got.asked and not say and got.clue and not got.again and not got.pressed and npc.left_out(world.module.clues[got.clue].text, reply):
        got.clue = None  # nothing is written for them to say, and they have not said it
        return ""
    if not reply.strip() or not npc.left_out(say, reply):
        return ""
    if got.asked and not got.pressed and not _to_the_point(world, got):  # better not said at all than out of nowhere: it keeps for another time
        got.clue = got.airs = None
        return ""
    return say


def _to_the_point(world: World, got: Weighed) -> bool:
    """Is what they have to tell an answer to the line it would be an answer to?"""
    if got.airs:
        return bool(suspicion.ASKS.search(got.asked))
    clue, said = world.module.clues[got.clue], f" {actions.norm(got.asked)} "
    return any(f" {actions.norm(t)} " in said for t in clue.topics) or npc.touches(clue.say, got.asked)


async def teach(world: World, cid: str, got: Weighed, reply: str, judge: LLMClient | None) -> list[str]:
    """What the answer puts in the player's notes. The notes never get ahead of the talk."""
    if got.airs:
        return suspicion.air(world, cid, got.pid, got.airs)
    if got.clue and not got.again:
        return [actions.learn(world, cid, got.clue)]
    if got.offered and judge is not None:
        return [actions.learn(world, cid, k) for k in await npc.conveyed(world, got.offered, reply, judge)]
    return []
