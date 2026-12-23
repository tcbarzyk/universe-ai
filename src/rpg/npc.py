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
Your past (this is true of you; answer questions about yourself from it, briefly and in your own words, and add no \
major facts beyond it):
{background}
What you want: {want}
People and ties in your life:
{ties}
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
Never claim to have seen or done anything with this person that is not in your memories. You cannot hand \
over, take or fetch anything yourself, follow anyone or leave; don't claim to. {deals} Never mention being an AI or a game.
You don't know whether the person before you is a man or a woman unless they have said, so avoid gendered \
forms of address. Use their name if you know it, or a neutral word suited to your world.

The whole town (only these exist; never send anyone to a shop, trade, person or road not on this list, and if asked \
for something not here, say you know of nowhere that has it):
{directory}

{now}

{refers}

Where you are: {place}. It is {time}.
You are talking with {speaker}{carrying}. They may describe what they say rather than quote it
(for example "ask about their work"): answer as if they had said it.

What you remember (oldest first):
{memories}"""


def ties(world: World, pid: str) -> str:
    out = []
    for text in world.state.ties(pid):
        other = next((t for t in world.state.statements if t.kind == "link" and t.text == text), None)
        absent = [world.state.things[o].name for o in (other.about if other else []) if o != pid
                  and world.state.things[o].kind == "person" and not world.state.things[o].at]
        out.append(f"- {text}" + (f" ({', '.join(absent)} is not here and out of reach for now.)" if absent else ""))
    return "\n".join(out) or "- None that matter."


def recent_exchanges(world: World, cid: str, pid: str):
    return [s for s in world.state.held(pid, "memory") if s.source == cid and s.reply][-TURNS:]


def _regard(world: World, cid: str, pid: str) -> str:
    name = world.state.characters[cid].name
    return f"Right now you are {actions.regard_label(world.state.regard_of(pid, cid))} {name}."


def directory(world: World) -> str:
    m = world.module
    places = ", ".join(p.name for p in m.places.values())
    people = "; ".join(f"{p.name} ({m.places[p.place].name})" for p in m.people.values() if p.place)
    return f"Places: {places}. People: {people}."


def deals(world: World, pid: str) -> str:
    lines = actions.offer_lines(world, pid)
    if not lines:
        return "You have nothing to trade or give."
    return ("The only exchanges you will make are: " + "; ".join(lines) + ". Say so plainly if asked or if it suits you; "
            "nothing else can be bought, bartered or earned from you, and the player agrees by saying they accept.")


MANNER = {
    "free": "You have time to talk.",
    "busy": "You are busy: keep it short, carry on with your work, and put them off if it is not worth stopping for. "
            "You will next have time in about {hours}.",
    "asleep": "They have just woken you. You are groggy and not pleased to be disturbed.",
}


def now_lines(world: World, pid: str) -> str:
    block = world.module.block_at(pid, world.state.minute)
    if block is None:
        return ""
    hours = ""
    if block.state == "busy":
        minutes, _ = actions.next_free(world, pid)
        hours = f"{max(1, round(minutes / 60))} hour(s)"
    day = "; ".join(actions.day_lines(world, pid))
    return (f"Right now you are {block.doing}. {MANNER[block.state].format(hours=hours)}\n"
            f"Your usual day (answer truthfully if asked when or where to find you): {day}.")


def _refers(world: World, pid: str) -> str:
    person = world.module.people.get(pid)
    if not person or not person.refers:
        return ""
    return ("If asked about something you know little of, do not just deny it: say what little you can and name who "
            f"would know better. {person.refers}")


def persona(world: World, cid: str, pid: str) -> str:
    person = world.state.things[pid]
    scene = actions.observe(world, cid)
    carried = ", ".join(t.name for t in scene.carried)
    shown = {id(s) for s in recent_exchanges(world, cid, pid)}  # these go in as dialogue turns instead
    memories = [m for m in world.state.held(pid, "memory") if id(m) not in shown][-MEMORY_WINDOW:]
    beliefs = [s.text for s in world.state.held(pid, "belief")] + world.module.threads
    return PERSONA.format(
        setting=world.module.setting.description, speech=world.module.setting.speech, name=person.name, description=person.description,
        ties=ties(world, pid), directory=directory(world), deals=deals(world, pid), now=now_lines(world, pid), refers=_refers(world, pid),
        background=person.background or "Nothing remarkable; say little about where you came from.", want=person.want or "to get by",
        private=person.private or "nothing in particular", place=scene.place,
        temperament=person.temperament or "ordinary", voice=person.voice or "plainly",
        lines="\n".join(f'- "{l}"' for l in person.lines) or "- (none)",
        regard=_regard(world, cid, pid), time=scene.time,
        knows="\n".join(f"- {k}" for k in beliefs) or "- Nothing much.",
        speaker=world.state.characters[cid].name, carrying=f", who is carrying: {carried}" if carried else "",
        memories="\n".join(f"- {m.text}" for m in memories) or "- You have not met them before.")


ASKED_SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}}, "required": ["subject"]}

ASKED = """In a conversation, decide whether the player's latest line asks about, or presses on, one of these subjects. \
Read past spelling mistakes, and use the earlier lines to work out what "it", "there" or "that" mean. Greetings, \
trade and unrelated chat match nothing.

Subjects (id: words that belong to it):
{subjects}

Earlier: {earlier}
Player now says: {said}

Reply as JSON: {{"subject": "<id, or empty>"}}"""


async def asked_about(world: World, cid: str, pid: str, said: str, judge: LLMClient | None) -> str | None:
    """Which clue, if any, this line draws out. Code limits the choice; the model only reads the question."""
    offered = actions.clues_on_offer(world, cid, pid)
    if not offered:
        return None
    if named := actions.clue_named(world, offered, said):
        return named
    if judge is None:
        return None
    earlier = " / ".join(f"Player: {e.said} Reply: {e.reply}" for e in recent_exchanges(world, cid, pid)) or "(nothing)"
    subjects = "\n".join(f"{k}: {', '.join(world.module.clues[k].topics)}" for k in offered)
    try:
        resp = await judge.complete(ASKED.format(subjects=subjects, earlier=earlier, said=said),
                                    schema=ASKED_SCHEMA, max_tokens=60)
        found = resp.parsed.get("subject") if isinstance(resp.parsed, dict) else None
    except Exception:
        return None
    return found if found in offered else None


async def converse(world: World, cid: str, pid: str, said: str, model: LLMClient,
                   judge: LLMClient | None = None) -> AsyncIterator[dict]:
    """Stream the person's reply, then remember the exchange."""
    person = world.state.things[pid]
    name = world.state.characters[cid].name
    said = re.sub(r"^\s*say to [^:]{1,40}:\s*", "", said, flags=re.I).strip() or "(says nothing)"
    turns = []
    for ex in recent_exchanges(world, cid, pid):
        turns += [{"role": "user", "content": ex.said}, {"role": "assistant", "content": ex.reply}]
    turns.append({"role": "user", "content": said})
    reply = ""
    clue = await asked_about(world, cid, pid, said, judge)
    system = persona(world, cid, pid)
    if clue:  # placed beside the question: further up, in the persona, it gets skipped
        c = world.module.clues[clue]
        turns[-1] = {"role": "user", "content": f"{said}\n\n[Note to you, not spoken aloud: answer them, and your answer MUST "
                     "include the following, in your own words and manner, adding nothing to it. You do know it, whatever "
                     f"else you have been told: {c.say or c.text}]"}
    try:
        yield {"speaker": person.name}
        async for chunk in model.stream(turns, system=system, max_tokens=250):
            reply += chunk
            yield {"say": chunk}
    except Exception as e:
        yield {"notice": f"{person.name} can't answer right now ({type(e).__name__})."}
        return  # nothing is remembered for a failed exchange
    if reply.strip():
        note = actions.speak(world, cid, pid, said, reply.strip())
        if note:
            yield {"notice": note}
        if clue:
            yield {"notice": actions.learn(world, cid, clue)}
        if judge is not None:
            claims, told = await extract_claims(world, pid, said, reply, judge)
            for text in ([] if clue else claims):  # the clue is already noted, in exact words
                actions.claim(world, cid, pid, text)
            for text in told:
                actions.disclose(world, cid, pid, text)


CLAIMS_SCHEMA = {"type": "object",
                 "properties": {"claims": {"type": "array", "items": {"type": "string"}},
                                "told": {"type": "array", "items": {"type": "string"}}},
                 "required": ["claims", "told"]}

CLAIMS = """Below is what a person said in reply to someone. List up to {n} specific pieces of information the speaker \
stated or implied that the listener could investigate or act on: facts, rumours, accusations, named places or people, \
things they have seen. Skip greetings, small talk, vague remarks, feelings about the listener and anything the \
listener said themselves. Only concrete, new information counts: who, what, where or when. Ignore anything that \
is already common knowledge in town: {common}
Combine points about the same thing into ONE sentence. Write each as one short third-person sentence beginning \
with the speaker's name, such as "{name} says ...". If nothing qualifies, return an empty list.

Also list, under "told", up to {n} specific pieces of new information that the LISTENER gave the speaker in what they \
said (something they saw, did, know or accuse someone of). Write each as one short sentence about the listener, \
for example "saw lantern light at the mill". Not questions, greetings or opinions. Empty if none.

{name} was asked: {said}
{name} replied: {reply}"""


async def extract_claims(world: World, pid: str, said: str, reply: str,
                         judge: LLMClient) -> tuple[list[str], list[str]]:
    """(what the player was just told, what the player just told them). Quietly empty on any failure."""
    try:
        resp = await judge.complete(
            CLAIMS.format(n=actions.MAX_CLAIMS_PER_REPLY, common=" ".join(world.module.threads) or "nothing",
                          name=world.state.things[pid].name, said=said, reply=reply),
            schema=CLAIMS_SCHEMA, max_tokens=250)
        p = resp.parsed if isinstance(resp.parsed, dict) else {}
        pick = lambda k: [c for c in p.get(k, []) if isinstance(c, str)][:actions.MAX_CLAIMS_PER_REPLY]
        return pick("claims"), pick("told")
    except Exception:
        return [], []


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
