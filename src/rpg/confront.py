"""Putting what you know to one person: one piece, or two side by side (D-066, D-075).

No dice. It breaks their story (the game prints what they now admit), they explain it (in the town's words), or it
gets you nowhere. Every word that settles anything is the town's; a model only says how they take it.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions, catching, favours, suspicion
from .save import World
from .world import CARRIED, Event

LINE = re.compile(r"(?i)^\s*(?:i\s+)?(?:confront\s+(?P<who>.+?)\s+(?:with|about)\s+(?P<what>.+?)|"
                  r"put\s+(?P<what2>.+?)\s+to\s+(?P<who2>.+?))[.!]*\s*$")
PIECES = 2  # with more, bringing everything would be the way to play
ALSO = "; and: "  # between two pieces, in the line the page writes for what was picked
PICKED_LINE = re.compile(r"(?i)^\s*confront\s+(?P<who>[^:]{2,40}?)\s+with:\s*(?P<what>.+?)\s*$")
SECOND = re.compile(r"(?i)^(?:the|my|his|her|their|what|that|how|where|when|who)\b")
PERSUADE = re.compile(r"(?i)^\s*persuade\s+(?P<who>[^:,]{2,40}?)(?:\s*[:,]\s*|\s+(?=to\s))(?P<words>.+?)\s*$")
# the page writes what was picked as a line, and undo gives that line back: it has to mean the same when sent again
PICKED = {"believe": "believe this", "come": "come with me", "go": "go to", "see": "go and see",
          "confront": "have it out with", "give": "give me", "open": "open", "help": "help me with a job"}
# "Lorna, come with me", said in the middle of talk, asks for something plain: it is weighed as if it had been picked
COMES = re.compile(r"(?i)\b(?:come (?:on )?(?:with (?:me|us)|along)|you(?:'re| are)? com(?:e|ing) (?:too|with (?:me|us)|along)|follow me|walk with me|"
                   r"(?:go|walk|head) (?:[\w']+ ){0,6}with me|(?:grab|get|fetch|put) (?:on )?your coats?(?: on)?|meet me (?:in|at|by|out)|lead the way|"
                   r"come (?:and |on and )?(?:look|see|check|help)\b(?! me)|(?:are )?you coming(?! from| back)|come on,? (?:now,? )?(?:we(?:'re| are)|let's|to the)|"
                   r"walking you (?:to|over|out)|let's (?:both )?(?:go|walk|head) (?:to|over|out|back)|come (?:out |over |down |back )?to the)\b")
ALONG = re.compile(r"(?i)\b(?:com(?:e|ing) (?!from|back from)|follow|with me|with us|join (?:me|us))\b|\bcoming\b")  # worth having read
NOT_ASKED = re.compile(r"(?i)\b(?:did|does|who|has|have|had|don't|do not|never|won't|if)\b")
ADDRESSED = re.compile(r"(?i)^\s*say to [^:]{2,40}:\s*")  # left in the box from talking to them
# only ever suggests the other two: it settles nothing
ATTEMPT = re.compile(r"(?i)\b(accus\w+|liar|you(?:'re| are)? (?:lying|lied)|you did it|will you|would you|can you|could you|"
                     r"may i|help me|give me|you must|you have to|you should)\b")
ASKS_FACT = re.compile(r"(?i)^\W*(?:say(?: to [^:]{2,40})?:\s*)?(?:(?:so|well|but|and|ok|okay)\b[\s,]*)?(?:who|what|when|where|why|how|which|do|did|does|is|are|was|were)\b"
                       r"|\b(?:can|could|would) you (?:even|really|just imagine|name|say|tell me|spell|count|remember|hear|see|smell|feel|think of|guess)\b")
HINT = "Saying it settles nothing. To talk {name} into something, choose Persuade; to put something you know to them, choose Confront."
SHOW = re.compile(r"(?i)^\s*(?:i\s+)?show\s+(?P<who>.+?)\s+(?P<what>(?:the|my|his|her|a|an)\s+.+?)[.!]*\s*$")
COMMON = {"the", "and", "what", "that", "said", "says", "about", "with", "his", "her", "you", "your", "was", "were",
          "night", "last", "doing", "for", "from", "had", "has", "have", "they", "them", "their", "him", "she", "who", "told"}

HANDLES = re.compile(r"(?i)\b(takes?|took|taking|snatch\w*|grabs?|pockets (it|the))\b")  # nothing changes hands here

MANNER = """{name} is {temperament} {persona}
{speaker} has just put this to them: {label}
What {name} does now: {cue}
Write ONE short sentence, plain and everyday, saying only what {name} does or how they look as they take it. No speech, \
no quotation marks, no new facts, no other people. Call {speaker} "you". Nothing changes hands: they take and \
touch nothing of yours."""


def evidence(world: World, cid: str, pid: str = "") -> dict[str, str]:
    """What can be put to somebody: what you have seen or been told, and what you are carrying. Not their own words."""
    clues, c = world.module.clues, world.state.characters[cid]
    out = {k: clues[k].text for k in c.clues if not pid or clues[k].source != pid}
    out |= {i: f"the {t.name}" for i, t in world.state.things.items()
            if t.at == CARRIED + cid and not t.slot and not actions.sealed_away(world, i)}
    return out


def _words(text: str) -> set[str]:
    return {w.removesuffix("s") for w in actions.norm(text).split() if len(w) > 2 and w not in COMMON}


def _person(world: World, cid: str, phrase: str) -> str:
    said = f" {actions.norm(phrase)} "
    for pid in [*(p.id for p in actions.observe(world, cid).people), *actions.through_door(world, cid)]:
        spec = world.module.people.get(pid)
        names = [world.state.things[pid].name, *(spec.aliases if spec else ())]
        if any(f" {actions.norm(n)} " in said for n in names):
            return pid
    return ""


def _meant(world: World, cid: str, pid: str, phrase: str) -> str:
    """The one piece of evidence the words pick out, or "" if none or more than one does."""
    said, scores = _words(phrase), {}
    for key, label in evidence(world, cid, pid).items():
        clue, spec = world.module.clues.get(key), world.module.items.get(key)
        source = world.state.things.get(clue.source) if clue else None
        names = [label, source.name if source else "", *(spec.aliases if spec else ())]
        whole = spec is not None and any(_words(n) and _words(n) <= said for n in (spec.name, *spec.aliases))
        if score := len(said & _words(" ".join(names))) + (10 if whole else 0):
            scores[key] = score
    if pid and max(scores.values(), default=0) <= 1:  # so few words only mean what was seen of the person they are said to
        them = _words(world.state.things[pid].name)
        about = [k for k, label in evidence(world, cid, pid).items() if k in world.module.clues and them & _words(label)]
        scores = {k: v for k, v in scores.items() if k in about} or (
            {about[0]: 1} if len(about) == 1 and re.search(r"(?i)\b(?:saw|seen|see|heard)\b", phrase) else {})
    best = [k for k, v in scores.items() if v == max(scores.values())]
    return best[0] if len(best) == 1 else ""


def _meant_all(world: World, cid: str, pid: str, phrase: str) -> list[str]:
    """One piece, or two joined by "and" where each half is plainly a piece of its own."""
    halves = re.split(r"(?i),?\s+and\s+(?:also\s+|with\s+|about\s+)?", phrase)
    for at in range(1, len(halves)):
        first, second = " and ".join(halves[:at]), " and ".join(halves[at:])
        keys = [_meant(world, cid, pid, first), _meant(world, cid, pid, second)]
        if all(keys) and keys[0] != keys[1] and all(SECOND.match(h.strip()) for h in (first, second)):
            return keys
    return [k for k in [_meant(world, cid, pid, phrase)] if k]


def _picked_line(world: World, cid: str, text: str) -> tuple[str, list[str], str] | None:
    """The line the page wrote for what was picked, given back by undo: (who, which pieces, what was said with it)."""
    if not (found := PICKED_LINE.match(text)) or not (pid := _person(world, cid, found["who"])):
        return None
    have, rest = evidence(world, cid, pid), found["what"]
    keys: list[str] = []
    while key := max((k for k, label in have.items() if k not in keys and rest.startswith(label)), key=lambda k: len(have[k]), default=""):
        keys.append(key)
        rest = rest[len(have[key]):]
        if not rest.startswith(ALSO):
            break
        rest = rest[len(ALSO):]
    return (pid, keys, rest.strip().removeprefix("\u2014").strip()) if keys else None


def _lies_broken(world: World, pid: str, keys: list[str], lies) -> list[tuple[str, str]]:
    return [(c.catches, k) for k, c in world.module.clues.items()
            if actions.holds(world, c.when) and c.source == pid and c.catches in lies and c.enough(keys)]


def _against(world: World, pid: str, key: str, lies) -> bool:
    """Does it tell against one of these lies, enough or not?"""
    return any(actions.holds(world, c.when) and c.source == pid and c.catches in lies and key in c.against()
               for c in world.module.clues.values())


ALL = "*all"  # everybody in the room, where a person would be named
EVERYBODY = re.compile(r"(?i)\b(?:every(?:one|body)(?! else)(?: here)?|all of you|you all|the lot of you)\b")


def _asked_along(world: World, cid: str, text: str) -> dict | None:
    for clause in re.split(r"(?<=[.!?;])\s+", re.sub(r"(?i)^\s*say to ([^:]{2,40}):", r"\1,", text)):
        if not (asks := COMES.search(clause)) or NOT_ASKED.search(clause):
            continue
        here = [p for p in actions.observe(world, cid).people if p.id in world.module.people]
        before, after = f" {actions.norm(clause[:asks.start()])} ", f" {actions.norm(clause[asks.end():])} "
        if len(here) > 1 and EVERYBODY.search(clause):
            return {"action": "persuade", "target": ALL, "want": "come", "words": re.sub(r"(?i)^\s*(?:say(?: to [^:]{2,40})?|shout):\s*", "", text), "with": ""}
        called = lambda p, said: max((said.rfind(f" {actions.norm(n)} ") for n in (p.name, *p.name.split(), *world.module.people[p.id].aliases)), default=-1)  # noqa: E731
        named = [(at, p.id) for p in here if (at := called(p, before)) >= 0] \
            or [(-at, p.id) for p in here if (at := called(p, after)) >= 0 and len(after.split()) <= 3]
        pid = max(named)[1] if named else here[0].id if len(here) == 1 else ""
        if pid and world.state.company.get(pid, {}).get("with") != cid:
            return {"action": "persuade", "target": pid, "want": "come", "words": text, "with": ""}
    return None


def asked_to_persuade(world: World, cid: str, text: str) -> dict | None:
    """What a typed "persuade Aske: ..." or "persuade Aske to ..." asks, as if it had been picked."""
    found = PERSUADE.match(text)
    if not found:
        return _asked_along(world, cid, text)
    pid = ALL if EVERYBODY.fullmatch(found["who"].strip()) else _person(world, cid, found["who"])
    if not pid:
        return None
    asked, _, words = found["words"].partition(" \u2014 ")
    asked, _, shown = asked.partition(" with: ")
    asked = re.sub(r"(?i)^to\s+", "", asked).strip()
    out = {"action": "persuade", "target": pid, "want": "believe", "words": words or asked,
           "with": next((k for k, label in evidence(world, cid).items() if shown and label == shown.strip()), "")}
    want = next((w for w, label in PICKED.items() if re.match(rf"{label}\b", asked, re.I)), "")
    rest = asked[len(PICKED[want]):].strip(" .!") if want else ""
    if want == "come":
        return {**out, "want": want, "words": words or rest}
    if want in ("go", "see", "confront"):
        among = world.module.places if want == "go" else world.module.people
        said = f" {actions.norm(rest)} "
        named = [(len(n), k) for k, x in among.items() for n in map(actions.norm, (x.name, *x.aliases)) if f" {n} " in said]
        return {**out, "want": want, "what": max(named)[1], "words": words} if named else out
    return {**out, "want": want} if want else out


def owes(world: World, cid: str, pid: str) -> bool:
    """Whether they have something of yours, or are going about with you: asking for that back persuades nobody."""
    return world.state.company.get(pid, {}).get("with") == cid or any(
        e.at == pid and actions.lent(world, cid, pid, i) for i, e in world.state.things.items())


def free(world: World, cid: str, pid: str, tried: dict | None) -> dict | None:
    """Of what plain talk was read as, only what needs no persuading."""
    if (tried or {}).get("act") == "part":
        return tried
    # asked along in words nobody thought of: left as talk, they say "Fine, I'll come" and stay where they are
    if (tried or {}).get("act") == "come" and tried.get("trying") and not tried.get("threat") \
            and world.state.company.get(pid, {}).get("with") != cid:
        return {**tried, "claim": "", "proof": [], "deal": ""}
    if (tried or {}).get("act") == "give" and not tried.get("threat"):
        plan, _ = favours.can(world, cid, pid, "give", str(tried.get("target") or ""))
        if plan and actions.lent(world, cid, pid, plan["item"]):
            return {**tried, "claim": "", "proof": [], "deal": ""}
    return None


# what somebody can be asked for. The choice is the player's; only how it is put is read from their words (D-068)
WANTS = {"believe": "", "come": "Come with me.", "go": "Go to {}.", "see": "Go and see {}.",
         "confront": "Go and have it out with {}.", "give": "", "open": "", "help": ""}


def request(world: World, want: str, what: str, words: str) -> str:
    """The line as they hear it: what was picked, then anything typed. "" if something is still missing."""
    if not (form := WANTS.get(want, "")):
        return words if want in WANTS else ""
    if "{}" in form:
        if want == "go" and what not in world.module.places or want != "go" and what not in world.module.people:
            return ""
        form = form.format(world.module.places[what].name if want == "go" else world.state.things[what].name)
    return f"{form} {words}".strip()


def _thing_meant(world: World, holder: str, words: str) -> str:
    """The thing named in the words, among what they have (or what is where they are)."""
    said = f" {actions.norm(words)} "
    found = [(len(n), e.name) for i, e in world.state.things.items() if e.kind == "item" and e.at == holder
             and e.hidden is None for n in map(actions.norm, (e.name, *e.aliases)) if f" {n} " in said]
    return max(found)[1] if found else words


def wanted(world: World, cid: str, pid: str, words: str, pressing: dict, read: dict | None, steps: list) -> dict:
    """What the player picked decides what is asked. The reading of their words only says how strong a case they
    made: what they claim, whether they threaten, and how willing anyone would be."""
    got, want, what = dict(read or {}), pressing["want"], pressing.get("what", "")
    got.update(act="none", target="", doer="", chore=False, same_as="", corrects=False, said=words,
               reason=got.get("reason") if got.get("reason") in ("eager", "some", "none", "against") else "some")
    if want == "believe":
        got["claim"] = got.get("claim") or words
        return got
    if not pressing.get("with"):  # a bare request: nothing is being argued, so nothing they claim is weighed
        got["claim"] = ""
    got.update(about="", harms=False, matter="", blames="")
    if want == "come":
        got["act"] = "come"
    elif want == "go":
        got.update(act="go", target=world.module.places[what].name)
    elif want in ("see", "confront"):
        got.update(act="visit" if want == "see" else "confront", target=world.state.things[what].name, purpose=words)
        if want == "confront":
            got.update(about=world.state.things[what].name, harms=True)
    elif want == "give":
        got.update(act="give", target=_thing_meant(world, pid, words))
    elif want == "open":
        got.update(act="open", target=_thing_meant(world, world.state.things[pid].at, words))
    elif want == "help":
        got.update(act="task", steps=steps)
    return got


def found_ids(world: World, cid: str) -> list[str]:
    """Everything found out or carried, in the order the judge of a persuasion is shown it."""
    held = [i for i, e in world.state.things.items() if e.kind == "item" and e.at == CARRIED + cid]
    return [*world.state.characters[cid].clues, *held]


def label(world: World, key: str) -> str:
    return world.module.clues[key].text if key in world.module.clues else f"the {world.state.things[key].name}"


def bears(world: World, target: str, key: str) -> bool:
    """Has this anything to do with them? Nobody is sent to somebody with a clue about something else (D-081)."""
    clue = world.module.clues.get(key)
    if any(key in c.against() for c in world.module.clues.values() if c.source == target) or _answer(world, target, key):
        return True
    said = f" {actions.norm(clue.text)} " if clue and clue.source != target else ""  # what they told you themselves is not held against them
    return any(f" {n} " in said for n in actions.norm(world.state.things[target].name).split())


def relay(world: World, pid: str, target: str) -> dict | None:
    """Somebody won over has it out with another, with what you gave them. Settled as if you had: no dice."""
    if pid not in world.state.armed or target not in world.module.people:
        return None  # not sent by you
    keys = world.state.armed[pid][::-1]  # what they were given last comes to mind first
    if not keys:
        return {"evidence": "", "truth": "", "say": ""}
    clues = world.module.clues
    known = {k for c in world.state.characters.values() for k in c.clues}
    known |= {a["truth"] for a in world.state.admitted.get(target, [])}
    for upto in range(1, len(keys) + 1):
        for k, c in clues.items():
            if c.source == target and c.catches and k not in known and (shows := c.enough(keys[:upto])):
                world.commit(Event(type="admitted", data={"person": target, "truth": k, "to": pid}))
                return {"evidence": shows[0], "also": shows[1:], "truth": k, "say": c.say or c.text}
    owned = {clues[k].catches for k in known if clues[k].catches}
    for key in keys:
        if (a := _answer(world, target, key)) and not _against(world, target, key, owned):
            if a.tells and a.tells not in known:  # said out of your hearing, it can still be had from them
                world.commit(Event(type="admitted", data={"person": target, "truth": a.tells, "to": pid}))
            return {"evidence": key, "truth": "", "say": a.say, "tells": a.tells}
    key = next((k for k in keys if bears(world, target, k)), "")
    return {"evidence": key, "truth": "", "say": ""} if key else None  # what you gave them was for something else: they go on their own account


def hear(world: World, cid: str, pid: str, only: list[str] | None = None) -> list[str]:
    """What was admitted when you were not there, learned from the one who admitted it or the one who heard it."""
    out = []
    for who, said in world.state.admitted.items():
        for got in said:
            truth = got["truth"]
            if pid in (who, got["to"]) and truth not in world.state.characters[cid].clues and (only is None or truth in only):
                if lie := world.module.clues[truth].catches:
                    world.commit(Event(type="caught_out", character=cid, data={"person": who, "lie": lie}))
                out.append(actions.learn(world, cid, truth))
    return out


def owed(world: World, cid: str, pid: str, asked: str) -> list[tuple[str, str]]:
    """(who, what) was admitted out of your hearing and is what this line asks after: about whoever admitted it, or about the thing."""
    from . import npc  # it builds on this
    said = f" {actions.norm(re.sub(r'(?i)^[ ]*say to [^:]{1,40}:', '', asked))} "
    out = []
    for who, admitted in world.state.admitted.items():
        named = who != pid and any(f" {n} " in said for n in actions.norm(world.state.things[who].name).split())
        for got in admitted:
            clue = world.module.clues[got["truth"]]
            words = f"{clue.say} {clue.text if who == pid else ''}" if clue.say else clue.text
            for n in world.state.things[who].name.split():  # calling them by name is not asking about it
                words = words.replace(n, "")
            if pid in (who, got["to"]) and got["truth"] not in world.state.characters[cid].clues and (
                    named or any(f" {actions.norm(t)} " in said for t in clue.topics) or npc.touches(words, said)):
                out.append((who, got["truth"]))
    return out


def _heard_that(world: World, cid: str, meeting: dict, line: str) -> bool:
    """Has the player had this very answer from them already, before now or earlier in this same turn?"""
    for e in reversed(world.history()):
        if e.type == "told" and e.character == cid and line in e.data["text"]:
            return True
    return any(m is not meeting and m.get("with") == meeting["with"] and m["at"] == meeting["at"] and m["beat"] >= 3
               and m.get("settled", {}).get("say") == line for m in world.state.meetings)


def witnessed(world: World, cid: str, meeting: dict):
    """One person having it out with another: the game's words if you are there, only that it happened if not."""
    a, b, got = meeting["who"], meeting["with"], meeting["settled"]
    first, other = world.state.things[a].name, world.state.things[b].name
    answer = ({"notice": f"{other} gives the same answer as before."} if got["say"] and _heard_that(world, cid, meeting, got["say"])
              else {"t": "\n\n" + _spoken(world, b, got["say"])})
    if got.get("how"):  # over something of their own (D-086)
        came = suspicion.came_of(world, a, b, got)
        if meeting["at"] != world.state.characters[cid].place:
            yield {"notice": f"Word reaches you: {first} has had it out with {other}. {came}"}
            return
        if not meeting.get("there"):
            yield {"t": f"\n\n{first} comes looking for {other}."}
        yield {"t": "\n\n" + _spoken(world, a, meeting["about"])}
        yield answer
        for k in (got["evidence"], got["truth"]):
            if k and k not in world.state.characters[cid].clues:
                yield {"notice": actions.learn(world, cid, k)}
        yield {"notice": came}
        return
    if meeting["at"] != world.state.characters[cid].place:
        yield {"notice": f"Word reaches you: {first} has had it out with {other}."}
        return
    if not got["evidence"]:
        yield {"notice": f"{first} has nothing to show {other}, and gets nowhere."}
        return
    yield {"notice": f"{first} puts it to {other}: {' And: '.join(label(world, k) for k in [got['evidence'], *got.get('also', [])])}"}
    if not got["say"]:
        yield {"notice": f"It gets {first} nowhere with {other}."}
        return
    yield answer
    if got["truth"]:
        for note in hear(world, cid, b):
            yield {"notice": note}
    elif got.get("tells") and got["tells"] not in world.state.characters[cid].clues:
        yield {"notice": actions.learn(world, cid, got["tells"])}


def typed(world: World, cid: str, text: str) -> tuple[str, list[str], str] | None:
    """(who, what, words said with it) when the line is plainly putting something to somebody here; no `what` if it is not clear.
    Showing a thing counts only where it would get somewhere, so that showing is otherwise what it was."""
    if again := _picked_line(world, cid, text):
        return again
    if found := LINE.match(text):
        pid = _person(world, cid, found["who"] or found["who2"])
        return (pid, _meant_all(world, cid, pid, found["what"] or found["what2"]), "") if pid else None
    if (found := SHOW.match(text)) and (pid := _person(world, cid, found["who"])):
        key = _meant(world, cid, pid, found["what"])
        if key in world.module.items and (_against(world, pid, key, catching.standing(world, cid, pid))
                                          or _answer(world, pid, key)):
            return pid, [key], ""
    return None


def _answer(world: World, pid: str, key: str):
    return next((a for a in world.module.answers
                 if a.who == pid and key in a.to and actions.holds(world, a.when)), None)


def just_seen(world: World, cid: str, pid: str) -> str:
    """What the player has walked in on, and what the person says for themselves the first time they are spoken to about it; "" if it is not so."""
    from . import npc
    from .world import MEETING
    spoken = max((x.minute for x in npc.recent_exchanges(world, cid, pid, 1)), default=-1)
    here, c = world.state.characters[cid].place, world.state.characters[cid]
    for m in world.state.meetings:
        move = world.module.moves.get(m.get("move") or "")
        if move and move.who == pid and m["at"] == here and m["until"] > world.state.minute and spoken < m["until"] - MEETING:
            for key in move.tells:
                if key in c.clues and (a := _answer(world, pid, key)):
                    return (f"{a.say} What was seen is so, and nothing they do or say shows otherwise: "
                            f"\"{world.module.clues[key].text}\" (\"you\" there is the player)")
    return ""


def _spoken(world: World, pid: str, line: str) -> str:
    return f'{world.state.things[pid].name}: "{line}"'


def put(world: World, cid: str, pid: str, keys: str | list[str]) -> tuple[list[str], str, str]:
    """(what the game says, what they say in the town's words, what they are doing as they say it). Of two pieces, each
    counts for what it is: what tells is answered, and what has nothing to do with it costs what it would cost alone."""
    name, clues, c = world.state.things[pid].name, world.module.clues, world.state.characters[cid]
    have = evidence(world, cid, pid)
    keys = [k for k in dict.fromkeys([keys] if isinstance(keys, str) else keys) if k in have][:PIECES]
    if not keys:
        return [f"Put what to {name}? Pick it in your journal or your bag, or name something you have."], "", ""
    notices = [f"You put to {name}: {have[keys[0]]}", *(f"And: {have[k]}" for k in keys[1:])]
    standing = catching.standing(world, cid, pid)
    untold = next((k for k in actions.clues_on_offer(world, cid, pid) if _lies_broken(world, pid, keys, [k])), None)
    if untold and not _lies_broken(world, pid, keys, standing):  # they commit themselves, and are caught at once
        notices.append(actions.learn(world, cid, untold))
        if clues[untold].say:  # the lie has to be heard, or being caught in it makes no sense
            notices.append(f'{name} says: "{clues[untold].say}" That does not fit with what you have just put to them.')
        standing = catching.standing(world, cid, pid)
    said, cues, answered = [], [], []
    broken = _lies_broken(world, pid, keys, standing)
    if broken:
        lie, truth = broken[0]
        world.commit(Event(type="caught_out", character=cid, data={"person": pid, "lie": lie}))
        notices += [f"You have caught {name} out.", actions.learn(world, cid, truth)]
        world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -1}))
        said.append(clues[truth].say or clues[truth].text)
        cues.append("is caught out and gives up what they claimed")
        answered = [k for k in keys if k in clues[truth].against()]
    # what they claim now, or would if asked: what goes against it is not lost on them, even when it is not enough
    claims = [*standing, *(k for k in actions.clues_on_offer(world, cid, pid) if any(x.catches == k for x in clues.values()))]
    for key in [k for k in keys if k not in answered]:
        if not _against(world, pid, key, claims) and _against(world, pid, key, c.caught):
            notices.append(f"{name} has already owned up to that.")
        elif broken and (_against(world, pid, key, claims) or _answer(world, pid, key)):
            notices.append(f"{name} has not answered this: {have[key]}")  # it can still be put to them
            continue
        elif (a := _answer(world, pid, key)) and any(x.startswith(f"{pid}:") and x.split(":", 1)[1] in a.to for x in c.confronted) \
                and (not a.tells or a.tells in c.clues):  # the town's words for it are said once (D-081)
            notices.append(f"{name} has given you their answer to that already: \u201c{a.say}\u201d")
            answered.append(key)
            continue
        elif a := _answer(world, pid, key):
            said.append(a.say)
            cues.append("explains it")
            if a.tells and a.tells not in c.clues:
                notices.append(actions.learn(world, cid, a.tells))
            if _against(world, pid, key, claims):
                notices.append("On its own, that settles nothing." if len(keys) == 1 else f"On its own, this settles nothing: {have[key]}")
        elif f"{pid}:{key}" in c.confronted:
            notices.append(f"You have put that to {name} before. It gets you nowhere." if len(keys) == 1 else
                           f"You have put this to {name} before, and it gets you nowhere: {have[key]}")
            continue
        else:
            world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -1}))
            notices.append(f"It gets you nowhere with {name}." if len(keys) == 1 else f"This gets you nowhere with {name}: {have[key]}")
            cues.append("has nothing to say to it and does not care for being asked" if len(keys) == 1 else
                        f"cannot see what this has to do with them: {have[key]}")
        answered.append(key)
    if not cues:
        return notices, "", ""
    for key in answered:
        if f"{pid}:{key}" not in c.confronted:
            world.commit(Event(type="confronted", character=cid, data={"person": pid, "evidence": key}))
    from . import leverage, suspicion  # they build on what is here
    others = [p.id for p in actions.observe(world, cid).people if p.id in world.module.people and p.id != pid]
    notices += suspicion.shown(world, cid, keys, [pid, *others])
    if broken:
        notices += suspicion.caught(world, cid, pid, broken[0][0], others, broken[0][1])
        notices += leverage.out(world, cid, pid, others)
        if not others and leverage.known(world, cid, pid) and leverage.standing(world, pid) == "":  # said between the two of them, it stays there
            notices.append("Nobody else heard. Use Bargain to keep it quiet, or to get something for it.")
    shown, answer = " And: ".join(have[k] for k in keys), " ".join(said)
    actions.remember(world, cid, pid, f"{world.state.characters[cid].name} put this to you: {shown} "
                     + (f'You answered: "{answer}"' if said else "You had nothing to say to it."), f"(puts this to them: {shown})", answer)
    return notices, answer, ", and ".join(dict.fromkeys(cues))


def owned_up(world: World, cid: str, before: set[str]) -> str:
    """What somebody has just been caught out in and admitted, if anything."""
    clues, c = world.module.clues, world.state.characters[cid]
    return next((k for k in c.clues if k not in before and clues[k].catches and clues[k].catches in c.caught), "")


async def react(world: World, cid: str, who: str, truth: str, speaker: LLMClient, first: str = ""):
    """Somebody has been caught out in front of others, who do not sit there and say nothing: two of them answer."""
    from . import suspicion, writer  # they build on what is here
    near = [p.id for p in actions.observe(world, cid).people if p.id in world.module.people and p.id != who]
    turned = [p for p in near if (t := suspicion.top(world, p)) and t[0] == who]
    name, clue = world.state.things[who].name, world.module.clues[truth]
    text = clue.text + (f' {name}\'s own words: "{clue.say}"' if clue.say else "")
    spoke: list[str] = []
    for pid in list(dict.fromkeys([*([first] if first in near else []), *turned, *near]))[:2]:
        if pid in spoke:
            continue
        must = (f"{writer.OUTCOME}: they answer what {name} has just owned up to in front of everybody ({text}), to {name} or to the room: what they make of "
                f"it. It is news to them, and matters. They add no facts of their own")
        if now := suspicion.top(world, pid):
            must += (f". It has settled it for them: they now suspect {name} most" if now[0] == who else
                     f". It has not changed whom they suspect most, which is still {suspicion.name(world, now[0])}")
        try:
            manner, said = await writer.voice_result(
                world, cid, pid, writer.brief(world, cid, f"{name} has been caught out. {text}", [], [], pid, [must]), speaker)
        except Exception:  # what it did to them is settled: only how they sound is lost
            return
        if manner:
            yield {"t": "\n\n" + manner}
        for i, line in said.items():
            if i == who or i in spoke:
                continue
            spoke.append(i)
            label = f"{world.state.things[i].name} said"
            actions.overhear(world, cid, [(i, label, line)], but=(i,))
            actions.remember(world, cid, i, f'{name} owned up: {clue.text} You said: "{line}"', f"(caught {name} out in front of them: {clue.text})", line)
            if world.state.running:
                actions.record(world, f'{label}: "{line}"')
            yield {"t": "\n\n" + _spoken(world, i, line)}
        if len(spoke) > 1:
            return


async def told(world: World, cid: str, pid: str, keys: str | list[str], speaker: LLMClient, words: str = ""):
    """The whole moment, as events for the page."""
    before = set(world.state.characters[cid].clues)
    have = evidence(world, cid, pid)
    shown = " And: ".join(have[k] for k in dict.fromkeys([keys] if isinstance(keys, str) else keys) if k in have)
    notices, said, cue = put(world, cid, pid, keys)
    for note in notices:
        yield {"notice": note}
    if not cue:
        return
    person, spec = world.state.things[pid], world.module.people.get(pid)
    prompt = MANNER.format(name=person.name, temperament=(person.temperament or "ordinary.").lower(),
                           persona=spec.persona if spec else "", speaker=world.state.characters[cid].name,
                           label=shown, cue=cue)
    if words:
        prompt += f'\n{world.state.characters[cid].name} said as they did it: "{words[:300]}"'
    manner = ""
    try:
        async for piece in speaker.stream([{"role": "user", "content": prompt}], max_tokens=200):
            manner += piece
    except Exception:  # how they look is the only thing lost
        manner = ""
    manner = " ".join(manner.split())
    if manner and not re.search(r'["\u201c\u201d]', manner) and not HANDLES.search(manner):
        yield {"t": manner + ("\n\n" if said else "")}
    if said:
        truth = owned_up(world, cid, before)
        actions.overhear(world, cid, [(pid, f"{world.state.things[pid].name} said", said)], but=(pid,), weighty=bool(truth))
        if world.state.running:
            me = world.state.characters[cid].name
            actions.record(world, f'{me} put this to {world.state.things[pid].name}: {shown}' + (f' {me} said: "{words[:300]}"' if words else ""))
            actions.record(world, f'{world.state.things[pid].name} {"was caught out and " if truth else ""}said: "{said}"')
        yield {"t": _spoken(world, pid, said)}
        if truth:
            async for event in react(world, cid, pid, truth, speaker):
                yield event
