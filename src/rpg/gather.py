"""Asking everybody in the room at once to come along or to go somewhere. Each is weighed and rolled for alone, as if asked alone."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from orchestrator.llm import LLMClient

from . import actions, confront, favours, npc, sway
from .favours import mid
from .save import World

WANTS = ("come", "go")  # what can be asked of a whole room


def asked(world: World, cid: str) -> list[str]:
    """Whoever is here to be asked: awake, and not going about with the player already."""
    out = []
    for p in actions.observe(world, cid).people:
        block = actions.current_block(world, p.id) if p.id in world.module.people else None
        if p.id in world.module.people and world.state.company.get(p.id, {}).get("with") != cid \
                and not (block and block.state == "asleep"):
            out.append(p.id)
    return out


async def persuade(world: World, cid: str, chosen: dict, judge: LLMClient, speaker: LLMClient) -> AsyncIterator[dict]:
    want, what, me = str(chosen.get("want") or ""), str(chosen.get("what") or ""), world.state.characters[cid].name
    if want not in WANTS:
        yield {"notice": "You can ask everybody to come with you or to go somewhere. Anything else is for one person at a time."}
        return
    words = confront.request(world, want, what, confront.ADDRESSED.sub("", " ".join(str(chosen.get("words") or "").split())[:400]))
    if not words:
        yield {"notice": "Say what you want of them."}
        return
    people = asked(world, cid)
    along = [p.id for p in actions.observe(world, cid).people if world.state.company.get(p.id, {}).get("with") == cid] if want == "come" else []
    for p in along:  # they said yes once: asked again, they stay on
        favours.do(world, cid, p, {"act": "come"})
    if along:
        yield {"notice": f"Staying with you: {', '.join(world.state.things[p].name for p in along)}."}
    if not people:
        if not along:
            yield {"notice": "There is nobody here to ask."}
        return
    names = {p: world.state.things[p].name for p in people}
    world.pressing = {"with": str(chosen.get("with") or ""), "want": want, "what": what}
    try:
        read = await asyncio.gather(*(sway.read(world, cid, p, words, judge) for p in people))
    finally:
        world.pressing = None
    actions.record(world, f'{me} said or did, for all to see: "{words}"', turn=True)
    actions.wait(world, cid, 2)
    since, rolls = len(world.history()), []
    for p, tried in zip(people, read):
        rolls += [n for n in sway.sway(world, cid, p, tried or {})[0]
                  if n.startswith("Roll:") or not n.startswith((f"{names[p]} will", f"{names[p]} sets off"))]
    willing = [e.data["who"] for e in world.history()[since:] if e.type == "favour" and e.data["who"] in names]
    refusing = [p for p in people if p not in willing]
    for n in rolls:
        yield {"notice": n}
    listed = lambda ids: ", ".join(names[p] for p in ids)  # noqa: E731
    place = mid(world.module.places[what].name) if want == "go" else ""
    if willing:
        yield {"notice": f"Going to {place}: {listed(willing)}." if place else f"Coming with you: {listed(willing)}. Set off, and they will follow."}
    if refusing:
        yield {"notice": f"{'Not going' if place else 'Not coming'}: {listed(refusing)}."}
    for p in people:
        actions.remember(world, cid, p, f"{me} asked everybody there: {words} You said that you {'would' if p in willing else 'would not'}.")
    errand = f"go to {place}" if place else f"go along with {me}"
    for p, cue in [*((p, f"You have agreed to {errand}. Say so in your own way, and put no condition on it.") for p in willing[:1]),
                   *((p, f"You will not {errand}. Say so, and why, as your own temper has you, and state nothing new about any place or "
                         "what happened there.") for p in refusing[:1])]:
        said = ""
        yield {"speaker": names[p]}
        try:
            async for chunk in npc.line(world, cid, p, f"{me} has asked everybody here: {words}", cue, speaker):
                said += chunk
                yield {"say": chunk}
        except Exception as e:  # what was settled still is
            yield {"notice": f"({type(e).__name__})"}
        if said.strip():
            actions.record(world, f'{names[p]} said: "{said.strip()}"')
            actions.remember(world, cid, p, f"You answered: {said.strip()}")
            actions.overhear(world, cid, [(p, f"{names[p]} said", said)], but=(p,))
