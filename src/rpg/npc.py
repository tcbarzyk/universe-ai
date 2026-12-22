"""People: how they speak, and what they know.

A person's prompt contains only their own persona (including their secret), their own
memories, and what they can see. They never get other people's secrets or memories.
The model only produces words: it cannot move things or change the world.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions
from .save import World

TURNS = 2  # recent exchanges fed back as dialogue turns. More makes the model imitate and copy its own replies (6: half copied one, tested)
MEMORY_WINDOW = 14  # most recent memories put in the prompt (older ones are not yet summarised)
SILENT = "SILENT"

PERSONA = """You are {name}, a person in {setting}. {description}
What you want: {want}
How you are: {temperament}
How you talk: {voice}
Samples of your style (never quote or echo them; say new things in this manner):
{lines}
{regard}
What you know or believe (you may be mistaken):
{knows}
Your secret: {private}
Guard your secret. Never volunteer it. Deflect, change the subject or lie about it; let something slip only \
if the other person has real evidence or has earned deep trust.

{speech} Let your temperament and voice shape every reply, in 1 to 3 sentences, spoken words only \
(no stage directions, no actions in asterisks). Answer what you were asked. Let your feelings about this person and anything you remember \
about them show in how you answer, and never repeat an earlier reply of yours. You may hold opinions, repeat \
hearsay as hearsay, be wrong, or lie if it serves you. Beyond what is written here, don't make up new events; say you haven't heard. \
Never claim to have seen or done anything with this person that is not in your memories. You cannot give or take \
items, follow anyone or leave; don't claim to. Never mention being an AI or a game.
You don't know whether the person before you is a man or a woman unless they have said, so avoid gendered \
forms of address. Use their name if you know it, or a neutral word suited to your world.

Where you are: {place}. It is {time}.
You are talking with {speaker}{carrying}. They may describe what they say rather than quote it
(for example "ask about their work"): answer as if they had said it.

What you remember (oldest first):
{memories}"""


def recent_exchanges(world: World, cid: str, pid: str):
    return [s for s in world.state.held(pid, "memory") if s.source == cid and s.reply][-TURNS:]


def _regard(world: World, cid: str, pid: str) -> str:
    name = world.state.characters[cid].name
    return f"Right now you are {actions.regard_label(world.state.regard_of(pid, cid))} {name}."


def persona(world: World, cid: str, pid: str) -> str:
    person = world.state.things[pid]
    scene = actions.observe(world, cid)
    carried = ", ".join(t.name for t in scene.carried)
    shown = {id(s) for s in recent_exchanges(world, cid, pid)}  # these go in as dialogue turns instead
    memories = [m for m in world.state.held(pid, "memory") if id(m) not in shown][-MEMORY_WINDOW:]
    beliefs = [s.text for s in world.state.held(pid, "belief")] + world.module.threads
    return PERSONA.format(
        setting=world.module.setting.description, speech=world.module.setting.speech, name=person.name, description=person.description, want=person.want or "to get by",
        private=person.private or "nothing in particular", place=scene.place,
        temperament=person.temperament or "ordinary", voice=person.voice or "plainly",
        lines="\n".join(f'- "{l}"' for l in person.lines) or "- (none)",
        regard=_regard(world, cid, pid), time=scene.time,
        knows="\n".join(f"- {k}" for k in beliefs) or "- Nothing much.",
        speaker=world.state.characters[cid].name, carrying=f", who is carrying: {carried}" if carried else "",
        memories="\n".join(f"- {m.text}" for m in memories) or "- You have not met them before.")


async def converse(world: World, cid: str, pid: str, said: str, model: LLMClient) -> AsyncIterator[dict]:
    """Stream the person's reply, then remember the exchange."""
    person = world.state.things[pid]
    name = world.state.characters[cid].name
    said = re.sub(r"^\s*say to [^:]{1,40}:\s*", "", said, flags=re.I).strip() or "(says nothing)"
    turns = []
    for ex in recent_exchanges(world, cid, pid):
        turns += [{"role": "user", "content": ex.said}, {"role": "assistant", "content": ex.reply}]
    turns.append({"role": "user", "content": said})
    reply = ""
    try:
        yield {"speaker": person.name}
        async for chunk in model.stream(turns, system=persona(world, cid, pid), max_tokens=250):
            reply += chunk
            yield {"say": chunk}
    except Exception as e:
        yield {"notice": f"{person.name} can't answer right now ({type(e).__name__})."}
        return  # nothing is remembered for a failed exchange
    if reply.strip():
        actions.speak(world, cid, pid, said, reply.strip())


async def react(world: World, cid: str, pid: str, deed: str, model: LLMClient) -> AsyncIterator[dict]:
    """Someone present may say something about what they just saw, or stay quiet."""
    person = world.state.things[pid]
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
