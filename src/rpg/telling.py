"""Reading the writer's telling back and dropping what it says happened that did not.

The model only reports what the text claims: who does what, to what, in which words. Whether that is so is decided
here, against the state of the world. Speech is left alone: people may be wrong or lie, the telling may not.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions
from .save import World
from .world import CARRIED

# each thing that can be claimed, and the verbs that can claim it: a report quoting none of them is the reader's own
VERBS = {
    "leaves": r"leav|left|goes|go |went|walk|head|sets? (off|out)|out (of|through|the)|away|no longer|gone|hurr|run|"
              r"slip|shuffl|storm|exit|starts? (walking|toward|for)",
    "takes": r"take|took|pick|lift|grab|snatch|seiz|gather|draw|drew|pull|tuck|pocket|reach|accept|claim|catch",
    "gives": r"give|gave|hand|pass|toss|offer|press",
    "puts_down": r"put|set|lay|laid|drop|leav|left|place|toss|hang|hung|rest|clatter|fall|lower",
    "opens": r"open|unlock|gives way|lift",
    "breaks": r"br[eo]a?k|crack|smash|split|snap|shatter",
    "calls_away": r"phone|telephon|call|dial|radio|text|messag|send|sent|report",
}
SCHEMA = {"type": "object", "properties": {"claims": {"type": "array", "items": {
    "type": "object", "properties": {"sentence": {"type": "integer"}, "words": {"type": "string"},
                                     "who": {"type": "string"}, "does": {"type": "string", "enum": list(VERBS)},
                                     "what": {"type": "string"},
                                     "how": {"type": "string", "enum": ["done", "asked", "not", "meant"]}},
    "required": ["sentence", "words", "who", "does", "what", "how"]}}}, "required": ["claims"]}
QUOTED = re.compile(r'["\u201c][^"\u201c\u201d]*["\u201d]')

READ = """Sentences from a story, numbered. What is spoken shows as "...".
{sentences}

The people: {people}. "you" is a person too. The things: {things}.

List what the sentences say physically happens, one entry for each:
leaves: someone goes right out of this place, or starts off for another one. Getting up, turning away, stepping closer \
or moving about here is not leaving. For "you": you walk somewhere else.
takes: someone picks up or takes hold of one of the things to have it
gives: someone hands one of the things over
puts_down: someone puts down, drops, lets go of or sets on something one of the things
opens: one of the things comes open
breaks: one of the things breaks
calls_away: someone telephones, or sends a message off to somebody who is not there. Speaking to somebody here is not \
this, whatever it asks of them.
Nothing about things not in the list. Looking at, touching or turning over a thing is nothing. Most sentences have no \
entry, and an empty list is the usual answer.
For each: sentence (its number), words (copied exactly from that sentence: the few that say it), who, does, what (the \
thing, or ""), how: done (it happens there and then), asked (someone is told or asked to), not (refused or does not \
happen) or meant (offered, intended or about to).
Reply as JSON."""


def _person(world: World, cid: str, name: str) -> str:
    said = actions.norm(name)
    if said in ("you", actions.norm(world.state.characters[cid].name)):
        return cid
    people = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items() if e.kind == "person"]
    try:
        return actions.match(name, people, "person").id if said else ""
    except actions.ActionError:
        return ""


def _things(world: World, cid: str) -> tuple[list[actions.Thing], list[actions.Thing]]:
    """(what is at hand, everything anyone could be said to handle)."""
    scene = actions.observe(world, cid)
    near = [*scene.items, *scene.carried]
    seen = {t.id for t in near}
    return near, near + [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items()
                         if e.kind == "item" and e.hidden is None and i not in seen]


def _item(world: World, cid: str, name: str) -> str:
    if not actions.norm(name):
        return ""
    for things in _things(world, cid):
        try:
            return actions.match(name, things, "thing").id
        except actions.ActionError:
            pass
    return ""


def happened(world: World, cid: str, claim: dict, new: list) -> bool:
    """Is this so? `new` is what the game has recorded this turn. What cannot be told either way is let stand."""
    s, does = world.state, claim.get("does")
    who, iid = _person(world, cid, str(claim.get("who") or "")), _item(world, cid, str(claim.get("what") or ""))
    holder = CARRIED + cid if who == cid else who
    if does == "leaves":
        if who == cid:
            return any(e.type == "moved" for e in new)
        return not who or s.things[who].at != s.characters[cid].place
    if does == "calls_away":
        return not who or any(e.type in ("intends", "tasked", "called") for e in new)
    if not iid or does in ("takes", "gives", "puts_down") and not actions.portable(world, iid):
        return True
    if does == "puts_down" and who != cid:  # somebody setting their own thing beside them still has it
        return True
    if does == "takes":
        # a tool used and left where it was has been in somebody's hands, without becoming theirs
        used = s.things[iid].at in world.module.places and any(
            e.type == "ruled" and e.data.get("item") == iid for e in new)
        return used or not who or s.things[iid].at == holder
    if does in ("gives", "puts_down"):
        return not who or s.things[iid].at != holder
    if does == "breaks" and any(e.type == "opened" and e.data.get("item") == iid for e in new):
        return True  # forced open: something gave way
    return iid in (s.opened if does == "opens" else s.broken)


def _sentences(paragraph: str) -> list[tuple[int, int, str]]:
    """(start, end, as shown) of each sentence that tells something. A stop inside speech marks ends a sentence only
    where the speech ends on it."""
    bare = QUOTED.sub(lambda m: "\0" * (len(m[0]) - 1) + ("\1" if m[0][-2] in ".!?" else "\0"), paragraph)
    out = []
    for m in re.finditer(r"[^.!?\1]+[.!?\1]*", bare):
        if re.search(r"\w{3}", m[0].replace("\0", "")):
            shown = QUOTED.sub('"..."', paragraph[m.start():m.end()]).strip()
            out.append((m.start(), m.end(), shown))
    return out


def _wrong(world: World, cid: str, claims: list[dict], found: list, new: list) -> set[int]:
    done = []
    for c in claims:
        i, words = c.get("sentence", 0), str(c.get("words") or "").strip().lower()
        if c.get("how") == "done" and 0 < i <= len(found) and words and words in found[i - 1][2].lower() \
                and re.search(rf"\b({VERBS.get(c.get('does'), '$^')})", words):
            done.append(c)
    key = lambda c: (c["sentence"], c["who"], c["what"])  # noqa: E731
    # picked up and put straight back is nothing, if it is still lying where it was
    lying = lambda c: (i := _item(world, cid, c["what"])) and world.state.things[i].at in world.module.places  # noqa: E731
    undone = {key(c) for c in done if c["does"] == "takes" and lying(c)} \
        & {key(c) for c in done if c["does"] == "puts_down"}
    return {c["sentence"] for c in done if key(c) not in undone and not happened(world, cid, c, new)}


async def true_only(world: World, cid: str, paragraph: str, new: list, judge: LLMClient) -> str:
    """The paragraph without any telling that claims something that did not happen. Speech in it is kept."""
    if not (found := _sentences(paragraph)):
        return paragraph
    scene = actions.observe(world, cid)
    prompt = READ.format(sentences="\n".join(f"{i}. {x[2]}" for i, x in enumerate(found, 1)),
                         people=", ".join(p.name for p in scene.people) or "nobody else",
                         things=", ".join(t.name for t in _things(world, cid)[1]) or "none")
    try:
        claims = (await judge.complete(prompt, schema=SCHEMA, max_tokens=500)).parsed["claims"]
        bad = _wrong(world, cid, claims, found, new)
    except Exception:  # an unchecked telling is better than none
        return paragraph
    if not bad:
        return paragraph
    for i in sorted(bad, reverse=True):
        start, end, _ = found[i - 1]
        kept = " ".join(q[0] for q in QUOTED.finditer(paragraph[start:end]))
        paragraph = f"{paragraph[:start].rstrip()} {kept} {paragraph[end:].lstrip()}"
    paragraph = re.sub(r"\s{2,}", " ", paragraph).strip()
    return paragraph if re.search(r"\w", paragraph) else ""
