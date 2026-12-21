"""People: how they speak, and what they know.

A person's prompt contains only their own persona (including their secret), their own
memories, and what they can see. They never get other people's secrets or memories.
The model only produces words: it cannot move things or change the world.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions
from .save import World

MEMORY_WINDOW = 14  # most recent memories put in the prompt (older ones are not yet summarised)
SILENT = "SILENT"

PERSONA = """You are {name}, a person in a late medieval market town. {description}
What you want: {want}
What you know or believe (you may be mistaken):
{knows}
Your secret: {private}
Guard your secret. Never volunteer it. Deflect, change the subject or lie about it; let something slip only \
if the other person has real evidence or has earned deep trust.

Stay in character. Speak plainly, as this person would, in 1 to 3 sentences. You may add one short action in \
*asterisks*. Share what you know naturally when it comes up; you may hold opinions, repeat hearsay as hearsay, \
be wrong, or lie if it serves you. Beyond what is written here, don't make up new events; say you haven't heard. \
Never claim to have seen or done anything with this person that is not in your memories. You cannot give or take \
items, follow anyone or leave; don't claim to. Never mention being an AI or a game.
You don't know whether the person before you is a man or a woman unless they have said: never call them lass, lad, \
girl, boy, sir or mistress. Use their name if you know it, or "stranger" or "friend".

Where you are: {place}. It is {time}.
You can see {speaker}{carrying}.

What you remember (oldest first):
{memories}"""


def persona(world: World, cid: str, pid: str) -> str:
    person = actions.person_of(world, pid)
    scene = actions.observe(world, cid)
    carried = ", ".join(t.name for t in scene.carried)
    memories = world.state.memories.get(pid, [])[-MEMORY_WINDOW:]
    return PERSONA.format(
        name=person.name, description=person.description, want=person.want or "to get by",
        private=person.private or "nothing in particular",
        knows="\n".join(f"- {k}" for k in [*person.knows, *world.module.threads]) or "- Nothing much.", place=scene.place, time=scene.time,
        speaker=world.state.characters[cid].name, carrying=f", who is carrying: {carried}" if carried else "",
        memories="\n".join(f"- {m['text']}" for m in memories) or "- You have not met them before.")


async def converse(world: World, cid: str, pid: str, said: str, model: LLMClient) -> AsyncIterator[dict]:
    """Stream the person's reply, then remember the exchange."""
    person = actions.person_of(world, pid)
    name = world.state.characters[cid].name
    prompt = (f"{name} is speaking to you. What the player typed (they may describe it rather than quote it, "
              f"e.g. 'ask about the toll'): {said}\n\nReply as {person.name}.")
    reply = ""
    try:
        yield {"speaker": person.name}
        async for chunk in model.stream([{"role": "user", "content": prompt}],
                                        system=persona(world, cid, pid), max_tokens=250):
            reply += chunk
            yield {"say": chunk}
    except Exception as e:
        yield {"notice": f"{person.name} can't answer right now ({type(e).__name__})."}
        return  # nothing is remembered for a failed exchange
    if reply.strip():
        actions.speak(world, cid, pid, said, reply.strip())


async def react(world: World, cid: str, pid: str, deed: str, model: LLMClient) -> AsyncIterator[dict]:
    """Someone present may say something about what they just saw, or stay quiet."""
    person = actions.person_of(world, pid)
    prompt = (f"In front of you: {deed}\nIf {person.name} would say something about it, reply with that in one "
              f"sentence. If they would ignore it, reply with exactly {SILENT}.")
    try:
        resp = await model.complete(prompt, system=persona(world, cid, pid), max_tokens=120)
    except Exception:
        return
    line = resp.text.strip()
    if line and SILENT not in line.upper():
        yield {"speaker": person.name}
        yield {"say": line}
        actions.remember(world, cid, pid, f"You said to them: {line}")
