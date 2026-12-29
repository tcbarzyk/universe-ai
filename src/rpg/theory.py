"""Talking the trouble over with somebody, and the moments when nobody is to be talking of it (D-088).

What people say follows from what they are given. Turning it over with the player, somebody gets what both of them know,
what they have against people and what else might explain it. Out of that, their reasons are left off their sheet, or
everything is turned back to them; in a quiet scene they get something of their own to think about instead."""

from __future__ import annotations

import re

from . import accuse, actions, npc, rounds, suspicion
from .save import World

# setting-neutral: names of people and what the player has found out are matched beside it
CASE = re.compile(
    r"(?i)\b(suspect\w*|suspicio\w*|suspects?|theor(?:y|ies|ise|ize)|evidence|proof|prove[sdn]?|clues?|culprit|guilty|innocent|alibi|"
    r"l(?:ie|ies|ied|ying|iar)|accus\w*|blam\w*|motive|who (?:did|do|does|is|was|could|would|might|else)|whoever|"
    r"why would (?:any|some)\w+|did (?:it|this)|some kind of test|figure (?:it|this) out|make sense of|(?:it )?(?:has|have|got) to be (?:some|one))\b")
FOLLOWS = re.compile(r"(?i)\b(why|how|so|but|and|then|sure|really|maybe|that|it|he|she|they|him|her|them|what)\b")
LATELY = 20  # minutes for which a short line still follows on from the one before it


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower())} - {w[:5] for w in npc.COMMON} - {
        "that", "this", "with", "from", "have", "were", "what", "when", "been", "they", "them", "then", "says", "said", "your", "youve",
        "like", "well", "just", "know", "will", "some", "more", "into", "over", "here", "only", "than", "each", "went", "want", "make"}


def _names(world: World) -> set[str]:
    return {w[:5] for p in world.module.people for w in actions.norm(world.state.things[p].name).split()}


def mentions(world: World, cid: str, text: str, least: int) -> list[str]:
    """What the player has found out that these words speak of, going by how many telling words they share."""
    said, names = _stems(text), _names(world)
    return [k for k in world.state.characters[cid].clues if len(said & (_stems(world.module.clues[k].text) - names)) >= least]


def about_case(world: World, cid: str, pid: str, text: str) -> bool:
    """Is this line about the trouble, or does it follow straight on from one that was? In doubt, it is."""
    text = re.sub(r"(?i)^\s*say(?: to [^:]{1,40})?:", "", text)

    def plainly(line: str) -> bool:
        said = f" {actions.norm(line)} "
        return bool(CASE.search(line) or suspicion.ASKS.search(line) or mentions(world, cid, line, 2)
                    or any(f" {n} " in said for p in world.module.people if p != pid
                           for n in actions.norm(world.state.things[p].name).split() if len(n) > 2))
    if plainly(text):
        return True
    before = [x for x in npc.recent_exchanges(world, cid, pid, 1) if world.state.minute - x.minute <= LATELY] if pid else []
    return bool(before) and len(text.split()) <= 8 and bool(FOLLOWS.search(text)) and plainly(before[0].said)


def quiet(world: World, cid: str) -> dict[str, str]:
    """What each person has on their mind in the quiet scene going on around the player; {} if there is none."""
    run = actions.attending(world, cid)
    return world.module.happenings[run["id"]].quiet if run and not accuse.decided(world) else {}


def uproar(world: World, cid: str) -> dict[str, str]:
    """What is going through each person here in the middle of a scene that has driven out everything else; {} if there is none."""
    run = actions.attending(world, cid)
    if not run or accuse.decided(world) or world.state.ending is not None:
        return {}
    here = {p.id for p in actions.observe(world, cid).people}
    faced = world.module.happenings[run["id"]].stages[run["stage"]].asks
    turned = {p for p, minds in world.module.happenings[run["id"]].minds.items()
              if p == faced and any(x.faced and actions.holds(world, x.when) for x in minds)}
    return {p: " ".join(actions.told_of(world, run["id"], x.text) for x in minds if actions.holds(world, x.when) and x.faced == (p in turned))
            for p, minds in world.module.happenings[run["id"]].minds.items() if p in here and not actions.confined(world, p)}


ONE_YOU = re.compile(r"(?i)\b(?:you|you're|you've|your|yourself)\b(?! (?:all|lot|two|guys|people|both)\b)")


def to_whom(world: World, cid: str, text: str) -> str:
    """In an uproar, a line that says "you" and names nobody is to whoever everybody is looking at; then it says so."""
    minds, run = uproar(world, cid), world.state.running
    who = (rounds.balking(world, cid) or world.module.happenings[run["id"]].stages[run["stage"]].asks) if minds else ""
    said = f" {actions.norm(text)} "
    if who not in minds or not ONE_YOU.search(re.sub(r"(?i)\ball of you\b", "", text)) or re.match(r"(?i)\s*say to ", text) \
            or any(f" {actions.norm(world.state.things[p].name.split()[0])} " in said for p in minds):
        return text
    words = re.sub(r"(?i)^\s*say:\s*", "", text)
    return f"say to {world.state.things[who].name}: {words}"


def takes_it(world: World, cid: str, pid: str, text: str) -> str:
    """What somebody has to say of a clue that this line tells them of, where the town has given them something, or ""."""
    keys = mentions(world, cid, text, 4)
    return next((a.say for a in world.module.answers if a.who == pid and set(keys) & set(a.to) and actions.holds(world, a.when)), "")


def mood(world: World, cid: str, pid: str, text: str, settled: bool = False) -> str:
    """What is left off somebody's sheet for this line: "quiet", "light", or "" for nothing. `settled` when the game has decided how it goes
    (they were confronted, accused or talked round): then they have all of it."""
    if world.state.ending is not None or not world.module.reasons and not quiet(world, cid):
        return ""
    case = settled or getattr(world, "pressing", None) is not None or about_case(world, cid, pid, text)
    return "" if case else "quiet" if quiet(world, cid) else "light"


def _both_know(world: World, cid: str, pid: str) -> list[str]:
    """What the player has told them, shown them or had from them."""
    c, clues = world.state.characters[cid], world.module.clues
    out = [k for k in c.clues if clues[k].source == pid or f"{pid}:{k}" in c.confronted]
    said = " ".join(x.said for x in npc.recent_exchanges(world, cid, pid, 12))
    return list(dict.fromkeys([*out, *(k for k in mentions(world, cid, said, 3))])) if said else out


def against_them(world: World, pid: str, key: str) -> bool:
    """Does this tell against the very person being spoken to: does it break a lie of theirs, or is it a reason to suspect them?"""
    clues = world.module.clues
    return any(c.catches and clues[c.catches].source == pid and key in {*c.breaks, *(k for side in c.together for k in side)}
               for c in clues.values()) \
        or any(r.of == pid and r.by > 0 and key in r.seen and actions.holds(world, r.when) for r in world.module.reasons.values())


def _story(world: World, pid: str, key: str) -> str:
    """What they say for themselves when this is only mentioned: what the town wrote for it, or the lie that it tells against."""
    from . import confront
    clues, answer = world.module.clues, confront._answer(world, pid, key)
    if answer and not answer.tells:
        return actions.by_name(world, answer.say)
    lie = next((c.catches for c in clues.values() if c.catches and clues[c.catches].source == pid
                and key in {*c.breaks, *(k for side in c.together for k in side)}), "")
    return clues[lie].say or clues[lie].text if lie else ""


def _said(world: World, clue: str) -> str:
    return world.module.clues[clue].text


def brief(world: World, cid: str, pid: str, text: str, settled: bool = False, taking_part: set[str] = frozenset()) -> str:
    """For whoever writes the answer: what there is to think with, or what else is on their mind."""
    minds = quiet(world, cid)
    if pid not in world.module.people:  # said to nobody: under a quiet sky, whoever is given to the writer may still take it up
        pid = next((p for p in minds if p in taking_part), "")
    if not pid or world.state.ending is not None:
        return ""
    who, me = world.state.things[pid].name, world.state.characters[cid].name
    settled = settled or getattr(world, "pressing", None) is not None
    case = settled or about_case(world, cid, pid, text)
    if minds:
        there = [p for p in minds if p == pid or p in taking_part]  # the rest keep their thoughts to themselves
        run = world.state.running
        now = actions.by_name(world, actions.told_of(world, run["id"], world.module.happenings[run["id"]].stages[run["stage"]].now))
        out = (f"A QUIET MOMENT. {now} That is all that anybody here is doing: whatever they were at before is somewhere else, and their hands are "
               f"empty. It is what {me} means by \"it\" or \"they\", if nothing else has just been named. For a few minutes nobody is working anything out. What is on their minds, which they may talk about in their own "
               "words:\n" + "\n".join(f"- {world.state.things[p].name}: {minds[p]}" for p in there))
        return out + (f"\n{me} has brought up the trouble here all the same, and {who} takes in what was said and answers it: they may say that "
                      "this is not the time, or give it a short, straight answer. If anything is settled under MUST APPEAR, that comes first."
                      if case else
                      f"\n{who} is as taken with it as {me} is, is in no hurry to go in, and answers with something true of their own out of what is on "
                      "their mind. Nobody turns the talk to who is to blame.")
    if not settled and accuse.decided(world) and (ways := accuse.choices(world)):
        return (f"STILL TO BE DECIDED, by {me} and nobody else, is {ways[0]['about']}. What can be done: {'; '.join(w['deed'] for w in ways)}. "
                f"{who} has a view of their own on it. Asked what should happen, they say which of these they want or dread, and the real reason, "
                "as somebody who has to live with it. It is what they think, not an order. If they have said it to {me} before, they do not say it over: "
                f"they answer what {me} has said back, and it may move them. Asked anything else, they answer that.")
    if not case or settled or not world.module.reasons or accuse.decided(world) \
            or world.state.regard_of(pid, cid) < 0:
        return ""
    clues, reasons = world.module.clues, world.module.reasons
    both = _both_know(world, cid, pid)
    raised = mentions(world, cid, text, 2)
    if not raised and len(text.split()) <= 8 and FOLLOWS.search(text) and not suspicion.ASKS.search(text):  # "so what does that mean?"
        raised = [k for x in npc.recent_exchanges(world, cid, pid, 1) if world.state.minute - x.minute <= LATELY
                  for k in mentions(world, cid, x.said, 2) if against_them(world, pid, k)]
    if theirs := [k for k in raised if against_them(world, pid, k)]:  # no bystander to this: it is about them
        story = _story(world, pid, theirs[0])
        return (f"THIS IS ABOUT {who} THEMSELF. What {me} is speaking of tells against {who}. It is said in passing, and {who} is not caught out by it. They know very well that it touches them, and it shows: they are put out, "
                "short, careful, or make light of it. They own up to nothing, not even in part, and say nothing that shows it was them. "
                + (f"All they have to say on it is this, in their own words, and past it they say that they cannot explain it: \"{story}\"" if story else
                   "They say that they cannot explain it, or do not want to talk about it, and nothing more."))
    lies = {c.catches for c in clues.values() if c.catches}
    both = [k for k in both if not against_them(world, pid, k) and not (k in lies and clues[k].source == pid)]  # not for them to muse on
    now = [k for k in raised if k not in both]
    against = [h for h in suspicion.held(world, pid) if h["by"] > 0][-5:]
    against_of = [f"{'the player' if h['of'] == suspicion.PLAYER else suspicion.name(world, h['of'])}: {h['say']}" for h in against]
    keys = [*raised, *both[::-1]]
    guesses = list(dict.fromkeys(g for g in [*(g for k in keys for g in clues[k].maybe),
                                             *(g for h in against[::-1] if h["key"] in reasons for g in reasons[h["key"]].maybe)]))[:5]
    if not (both or now or against):
        return ""
    lines = lambda xs: "\n".join(f"- {actions.by_name(world, x)}" for x in xs)  # noqa: E731
    return "\n".join(x for x in (
        f"TURNING IT OVER TOGETHER. {me} is talking about the trouble here, and {who} thinks it through with them, as two people do who have both "
        "lost sleep over it.",
        f"Both of them know:\n{lines(_said(world, k) for k in both[-8:])}" if both else "",
        f"{me} has found this out, and may be telling {who} of it now. If so it is news to {who}, and it matters:\n{lines(_said(world, k) for k in now[:3])}"
        if now else "",
        f"What {who} has against people:\n{lines(against_of)}" if against_of else "",
        f"What might explain some of it. These are guesses, nobody knows them to be so, and they are said as guesses:\n{lines(guesses)}" if guesses else "",
        f"{who} takes up the very thing {me} has just said and gets somewhere with it: what it would mean if it is so, who it fits and who it does "
        "not, what does not add up, or a harmless reason for it. They can be unsure, disagree, or say that it worries them. Two or three sentences "
        f"of real thinking. It is talk, not a hearing: {who} sends nobody to look, count or fetch, and does not ask for proof.") if x)


def tell(world: World, cid: str, pid: str, text: str) -> list[str]:
    """What the player has found out, told in plain talk, counts with whoever hears it: for less than being shown it."""
    if not world.module.rules.confront or not world.module.reasons or pid not in world.module.people or accuse.decided(world):
        return []
    text = re.sub(r"(?i)^\s*say(?: to [^:]{1,40})?:", "", text)
    stated = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not s.rstrip().endswith("?"))
    keys = set(mentions(world, cid, stated, 3))
    before, out = suspicion.top(world, pid), []
    for key, r in world.module.reasons.items():
        if keys & set(r.seen) and r.by > 0 and actions.holds(world, r.when):
            if suspicion.take_up(world, pid, key, r.of, max(1, r.by - 1), suspicion.words(world, r.told or r.say), suspicion.PLAYER):
                out = [f"{suspicion.name(world, pid)} will bear that in mind about {suspicion.name(world, r.of)}."]
    return suspicion._changed(world, pid, before) or out
