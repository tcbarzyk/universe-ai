"""Checking what someone is about to say against what they actually know, so talk does not invent the world."""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions
from .save import World

CHECK_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "problem": {"type": "string"},
                                                 "line": {"type": "string"}},
                "required": ["ok", "problem", "line"]}

CHECK = """Below is everything a character in a story has been told, what was just put to them, and the line they are \
about to say. Look for anything in the line that the information does not support and that would mislead the listener \
about what exists or what happened:
- a person, place, door, room, object or document that is not mentioned
- a payment, price, fee or bargain that is not written there
- saying they saw, did or were told something that is not recorded
- agreeing that something exists or happened only because the listener says so
Opinions, moods, greetings, guesses worded as guesses, refusals and not knowing are all fine. Judge strictly only the \
four things above.
If nothing is unsupported, ok is true and line is empty. Otherwise ok is false, problem names what was unsupported, and \
line is the same speech in the same voice, no longer, with that part taken out or turned into not knowing.

WHAT THEY HAVE BEEN TOLD:
{knows}

PUT TO THEM:
{asked}

THEIR LINE:
{line}

Reply as JSON."""


class Checked:
    """A voice whose lines are checked before anyone hears them. The whole line is held until it has been."""

    def __init__(self, voice: LLMClient, checker: LLMClient, changed: list | None = None):
        self.voice, self.checker, self.changed = voice, checker, changed

    async def complete(self, prompt, **kwargs):
        return await self.voice.complete(prompt, **kwargs)

    async def stream(self, messages, *, system=None, max_tokens=1024):
        said = "".join([piece async for piece in self.voice.stream(messages, system=system, max_tokens=max_tokens)])
        yield await self.check(said, system or "", messages[-1]["content"])

    async def check(self, said: str, knows: str, asked: str) -> str:
        if not said.strip():
            return said
        try:
            got = (await self.checker.complete(CHECK.format(knows=knows, asked=asked, line=said.strip()),
                                               schema=CHECK_SCHEMA, max_tokens=700)).parsed
            better = str(got.get("line") or "").strip()
            if got.get("ok") is False and better:
                if self.changed is not None:
                    self.changed.append((said.strip(), str(got.get("problem", "")), better))
                return better
        except Exception:  # an unchecked line is better than a silent person
            pass
        return said


COMMON = {"i", "im", "ive", "ill", "id", "god", "christ", "jesus", "oh", "ok", "okay", "mr", "mrs", "miss", "dr", "monday",
          "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "am", "pm"}


def strangers(world: World, cid: str, text: str) -> list[str]:
    """Names in the player's words that belong to nobody and nothing in this story."""
    said = re.sub(r"(?i)^\s*(?:say(?: to [^:]{1,40})?:)\s*", "", text)
    known = set(re.findall(r"[a-z]+", world.module.model_dump_json().lower().replace("'", "")))
    known |= COMMON | set(actions.norm(world.state.characters[cid].name).split())
    out = []
    for run in re.finditer(r"(?<![.!?:\n\"] )(?<=[a-z,;] )([A-Z][a-z']+(?: [A-Z][a-z']+)*)", said):
        words = [w.lower().replace("'", "").removesuffix("s") for w in run[1].split()]
        if any(w and w not in known and w + "s" not in known for w in words):
            out.append(run[1])
    return out
