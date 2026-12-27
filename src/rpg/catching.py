"""Catching somebody out in what they said (D-045).

The town writes the lies that matter. The person says one when asked, and it is noted like anything else they say. The
player puts it to them in their own words: with something that disproves it they cannot shrug it off, and no dice are
thrown. With the wrong thing, or nothing, they brush it off, and pressing again with nothing gets nowhere for a while.
"""

from __future__ import annotations

from orchestrator.llm import LLMClient

from . import actions
from .save import World
from .world import CARRIED, Event

SORE = 60  # minutes before they will hear the same point again

SCHEMA = {"type": "object", "properties": {"disputes": {"type": "string"},
                                           "points": {"type": "array", "items": {"type": "string"}}},
          "required": ["disputes", "points"]}

PROMPT = """In a story, the player is speaking to {name}. Earlier {name} claimed:
{claims}

The player has found out, or is carrying:
{found}

The player now says to {name}: "{said}"

Is the player saying that one of those claims is not true, challenging it, or putting to {name} something that goes \
against it? Test it this way: if what the player says were so, would that claim have to be false? If both could be so \
at once, it disputes nothing. So telling {name} news or a theory about what happened to somebody else, however much of \
the same people and places it names, disputes nothing unless it puts {name} somewhere, or has {name} doing or knowing \
something, that the claim rules out. Asking about the matter, or asking them to repeat it, is not a challenge. An \
accusation or a question about some other matter disputes none of the claims.
Reply as JSON: disputes = the id of the claim challenged, or "" for none; points = ids of the found things that the \
player's words mention or plainly refer to in making the challenge (empty if they give nothing)."""


def standing(world: World, cid: str, pid: str) -> dict[str, list[str]]:
    """Lies this person has told the player and can still be caught in: lie -> what would be admitted."""
    known, out = world.state.characters[cid].clues, {}
    for k, c in world.module.clues.items():
        if c.catches and c.source == pid and c.catches in known and k not in known:
            out.setdefault(c.catches, []).append(k)
    return out


async def disputed(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> tuple[str, set[str], dict] | None:
    """(the lie being challenged, what was put against it, everything that could have been), or None."""
    lies = standing(world, cid, pid)
    if not lies:
        return None
    clues, c = world.module.clues, world.state.characters[cid]
    found = {k: clues[k].text for k in c.clues if k not in lies}
    found |= {i: f"the {t.name}, in their hand" for i, t in world.state.things.items() if t.at == CARRIED + cid and not actions.sealed_away(world, i)}
    async def ask(listed: dict) -> tuple[str, set[str]]:
        got = (await judge.complete(PROMPT.format(
            name=world.state.things[pid].name, said=said[:400],
            claims="\n".join(f"{k}: {clues[k].text}" for k in lies),
            found="\n".join(f"{k}: {v}" for k, v in listed.items()) or "(nothing)"), schema=SCHEMA, max_tokens=80)).parsed
        return str(got.get("disputes") or ""), {str(p) for p in got.get("points") or []}

    try:
        lie, points = await ask(found)
        # shown what they hold, it reads a challenge into any mention of it: with no proof in play, ask without
        if lie in lies and not any(points & set(clues[k].breaks) & set(found) for k in lies[lie]):
            lie = (await ask({}))[0]
    except Exception:
        return None
    if lie not in lies:
        return None
    return lie, points, found


async def put(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> tuple[list[str], str] | None:
    """None when nothing they claimed is being challenged. Otherwise (what the player is told, how they answer)."""
    if world.module.rules.confront:  # there, catching somebody is something you choose to do (rpg/confront.py)
        return None
    got = await disputed(world, cid, pid, said, judge)
    if got is None:
        return None
    lie, points, found = got
    lies, clues, c = standing(world, cid, pid), world.module.clues, world.state.characters[cid]
    name = world.state.things[pid].name
    for truth in lies[lie]:
        if points & set(clues[truth].breaks) & set(found):
            world.commit(Event(type="caught_out", character=cid, data={"person": pid, "lie": lie}))
            notice = actions.learn(world, cid, truth)
            world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -1}))
            return [f"You have caught {name} out.", notice], (
                f"They have caught you in it and you cannot shrug it off. Give up what you claimed, and in your own words "
                f"and manner: {clues[truth].say or clues[truth].text}")
    # proof is always heard, and so is anything new; only the same point pressed again with nothing more is not
    shown = points & set(found)
    if world.state.minute < c.brushed.get(lie, 0):
        if shown - set(c.offered.get(lie, [])):
            return None  # not proof, but not the same again either: answer it as anything else said
        return [f"{name} has had enough of that point for now."], \
            "You have just been over this. Refuse, shortly, to go into it again."
    world.commit(Event(type="brushed", character=cid, data={"lie": lie, "until": world.state.minute + SORE,
                                                      "points": sorted(shown)}))
    world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -1}))
    return [f"{name} brushes it off."], \
        "They have shown you nothing that counts. Stand by what you said, offended or amused as you are, and give nothing away. \
Add nothing new to back it up: no alibi, no witness, no account of where anyone else was."
