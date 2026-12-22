"""Checking what the player has been told against what they have just done or seen.

The game picks the outcome when a claim could really be settled, leaning on what is already established
(D-016), and the result is stored as an event so it never changes afterwards.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions
from .save import World

MAX_CHECKED = 3  # claims put to the model per turn
STOP = {"says", "said", "that", "this", "with", "from", "they", "have", "been", "were", "what", "your", "their",
        "there", "about", "some", "very", "much", "into", "than", "then", "will", "would", "could"}

SCHEMA = {"type": "object", "properties": {"verdicts": {"type": "array", "items": {
    "type": "object",
    "properties": {"id": {"type": "string"}, "verdict": {"type": "string", "enum": ["unknown", *actions.VERDICTS]},
                   "evidence": {"type": "string"}},
    "required": ["id", "verdict", "evidence"]}}}, "required": ["verdicts"]}

VERIFY = """A player in {setting} has heard these CLAIMS. They are rumours, so they may be true, exaggerated or false.
{claims}

Just now the player: {happened}
Place: {place}. {description}
Already established, never contradict: {facts}
Hidden truths about the people involved (use them, never contradict them): {secrets}

For each claim decide whether what the player just did or saw could actually settle it. If not, verdict "unknown" \
(this is the usual answer). If yes, choose "true", "partly" or "disproved" and give "evidence": ONE short sentence, \
in second person, of what the player directly sees or learns that shows it. Rumours are often exaggerated or wrong, \
so do not confirm by default, and do not reveal a hidden truth unless the player's action would really uncover it.
Someone saying or repeating a claim, including the person who made it, NEVER settles it: it needs something the \
player sees for themselves, or a clear contradiction or confirmation from a different person who would really know."""


def words(text: str) -> set[str]:
    return {w for w in actions.norm(text).split() if len(w) >= 4 and w not in STOP}


def related(a: set[str], b: set[str]) -> bool:
    return any(x.startswith(y[:4]) or y.startswith(x[:4]) for x in a for y in b)


def candidates(world: World, cid: str, context: str, only: set[str] | None = None, not_from: set[str] = frozenset()) -> list:
    """Unsettled claims that share a content word with what is going on now."""
    scene = actions.observe(world, cid)
    here = words(" ".join([context, scene.place, scene.description, scene.crowd,
                           *(f"{t.name} {t.description}" for t in scene.people + scene.items)]))
    out = []
    for c in world.state.held(cid, "claim"):
        if c.status == "claim" and c.source not in not_from and (only is None or c.id in only) and related(words(c.text) - words(world.state.things[c.source].name), here):
            out.append(c)
    return out[:MAX_CHECKED]


async def check_claims(world: World, cid: str, happened: str, judge: LLMClient,
                       only: set[str] | None = None, not_from: set[str] = frozenset()) -> list[str]:
    """Returns journal notices for claims that were settled. Quietly nothing on any failure.

    `only` limits this to claims heard before the current turn: what you were just told is never its own proof.
    `not_from` skips claims made by people the player is talking to right now: someone repeating themselves proves nothing."""
    picked = candidates(world, cid, happened, only, not_from)
    if not picked:
        return []
    scene = actions.observe(world, cid)
    named = " ".join(c.text for c in picked).lower()
    secrets = [f"{e.name}: {e.private}" for e in world.state.things.values()
               if e.kind == "person" and e.private
               and any(w in named for w in (e.name.split()[0].lower(), *(a.lower() for a in e.aliases)))]
    facts = [f"{s.text} ({s.status})" for s in world.state.statements if s.kind == "fact"][-8:]
    try:
        resp = await judge.complete(VERIFY.format(
            setting=world.module.setting.description, claims="\n".join(f"- {c.id}: {c.text}" for c in picked),
            happened=happened, place=scene.place, description=scene.description,
            facts="; ".join(facts) or "nothing yet", secrets="; ".join(secrets) or "none"),
            schema=SCHEMA, max_tokens=300)
        out = []
        for v in resp.parsed.get("verdicts", []) if isinstance(resp.parsed, dict) else []:
            claim = next((c for c in picked if c.id == v.get("id")), None)
            if claim and actions.verify(world, cid, claim.id, str(v.get("verdict")), str(v.get("evidence", ""))):
                label = {"true": "Confirmed", "partly": "Partly true", "disproved": "Disproved"}[v["verdict"]]
                out.append(f"Journal: {label}. {claim.text}")
        return out
    except Exception:
        return []
