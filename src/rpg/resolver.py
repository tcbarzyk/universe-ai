"""Reading a physical act against the whole scene (on where a module sets `[rules] resolver`).

A model sees what is here and in what state, and says which changes the player's line would make, from a fixed list.
It never tells the story. Code checks each change and records it; anything that opens, breaks, burns or reaches goes
through the rules of rpg/craft.py. Speech, travel, looking, waiting and dealing are left to the ordinary reader.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import actions, craft, deeds as wrongs
from .resolve import find
from .save import World
from .world import CARRIED, Event

DO = ["take", "drop", "put", "open", "break", "burn", "light", "knock_down", "join", "use_up", "put_out"]
WHERE = ["on", "under", "against", "in", "beside", "behind"]
MAX_CHANGES = 3
CLIMBING = re.compile(r"(?i)\b(climb|jump|stand|step|clamber|hop|get)\b.*\b(on|onto|up)\b")
TAKING = re.compile(r"(?i)\b(take|grab|get|pick|carry|pull|lift|pocket|steal)\b")
DOUSING = re.compile(r"(?i)\b(put\w* (?:it |the fire )?out|out|stamp\w*|smother\w*|douse\w*|extinguish\w*|snuff\w*|beat\w*|quench\w*|pour\w*)\b")
KINDLE = re.compile(r"(?i)\b(light|lit|kindle|fire|flame|burn\w*|ignite|torch|spark|alight|ablaze)\b")
# what anyone has about them: never a thing in its own right
BODY = {"hand", "hands", "fist", "fists", "boot", "boots", "foot", "feet", "finger", "fingers", "shoulder", "body",
        "my", "your", "their", "own", "bare", "and"}

SCHEMA = {"type": "object", "required": ["kind", "changes", "why"], "properties": {
    "kind": {"type": "string", "enum": ["act", "other"]}, "why": {"type": "string"},
    "changes": {"type": "array", "items": {"type": "object", "required": ["do", "thing"], "properties": {
        "do": {"type": "string", "enum": DO}, "thing": {"type": "string"}, "with": {"type": "string"},
        "where": {"type": "string", "enum": WHERE}, "other": {"type": "string"}}}}}}

PROMPT = """A player in an adventure game types: "{text}"

{scene}

First decide kind. "other": speaking to someone, going somewhere (including through a door or window), only looking or \
examining, searching, waiting, buying, trading, or giving something to someone. "act": doing something physical to \
things. Give only what they set out to do, never a side effect they did not ask for: shaking, sniffing, tapping or \
weighing a thing changes nothing. A question or a thought ("could this work?") is "other". For "other", give no changes.

For "act", say what would change, as at most {limit} changes in order, only what the player's words ask for:
- climbing, jumping or standing on something changes nothing unless it gets them a thing that is out of reach (then it \
is take, with = what they climb)
- throwing, pushing or laying something into or onto a fire or what holds one is put (on or in it), never put_out\n\
- put_out: a fire on the thing is stamped, smothered or doused; with = what they use
- take: they end up holding the thing. If it is out of reach, `with` = what they use to get to it (stand on, climb, \
hook, poke)
- drop: they put down something carried
- put: they move a thing to a place by another thing (where, other)
- open: unlock, prise open, uncork or unfasten it. `with` = the tool, "" for their hands
- break: damage it. `with` = what they hit or lever it with, "" for body alone
- burn: destroy it with fire.  light: set a fire going in it.  `with` = what gives the flame
- knock_down: get a high thing to fall (with = what is thrown or swung)
- join: tie or fit the thing to `other`
- use_up: eat or drink it all
Name things exactly as listed. Name something unlisted only if the scene or the last reply mentions it.
If what they try would change nothing (a jump, a shove at solid stone, something impossible), give no changes and put \
one short plain sentence to the player in `why`, saying what about the thing decides it, without inventing anything. \
Otherwise why = "".
Reply as JSON."""


@dataclass
class Outcome:
    facts: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    rolls: list[dict] = field(default_factory=list)
    reactions: list[tuple[str, str]] = field(default_factory=list)


def picture(world: World, cid: str) -> str:
    """Everything that bears on what an act would do."""
    s = actions.observe(world, cid)
    listed = lambda xs: "\n".join(f"- {t.name}: {actions.known(world, t)}" for t in xs) or "- nothing"  # noqa: E731
    things = "\n".join(f"- {t.name}{' (OUT OF REACH)' if craft.out_of_reach(world, t.id) else ''}: {actions.known(world, t)}"
                       for t in s.items) or "- nothing"
    before = [said for place, said in world.state.told.get(cid, []) if place == s.place_id][-1:]
    return (f"Place: {s.place}. {s.description} {actions.facts(world, s.place_id)}\nWays on: {', '.join(e.name for e in s.exits)}\n"
            f"People here: {', '.join(p.name for p in s.people) or 'nobody'}\nThings here:\n{things}\n"
            f"They carry:\n{listed(s.carried)}" + (f"\nThe last reply they read: {before[0][-600:]}" if before else ""))


def _climb(world: World, cid: str, text: str) -> dict | None:
    """Getting up on something made for it is settled here, so that it goes the same way every time."""
    if not CLIMBING.search(text):
        return None
    scene, said = actions.observe(world, cid), set(actions.norm(text).split())
    stand = next((t for t in scene.items if "raises" in craft.abilities(world, t.id)
                  and said & set(actions.norm(t.name).split())), None)
    up = next((t for t in scene.items if craft.out_of_reach(world, t.id)), None)
    if not stand or not up:
        return None
    return {"changes": [{"do": "take", "thing": up.name, "with": stand.name}], "why": "", "text": f"{text} ({stand.name})"}


def _attacks_someone(world: World, cid: str, text: str) -> bool:
    """A blow aimed at a person is not a change to a thing: the ordinary reader knows how to strike."""
    if not (blow := wrongs.BLOW.search(wrongs.THREAT.sub("", text))):
        return False
    after = actions.norm(text[blow.end():]).split()
    names = {w for p in actions.observe(world, cid).people for n in (p.name, *p.aliases) for w in actions.norm(n).split()}
    return bool(names & set(after[:2])) or after in (["him"], ["her"], ["them"])


async def read(world: World, cid: str, text: str, judge: LLMClient) -> dict | bool | None:
    """What the line would change; False if it changes no thing; None if the model gave nothing usable."""
    if _attacks_someone(world, cid, text):
        return None
    if climbed := _climb(world, cid, text):
        return climbed
    try:
        resp = await judge.complete(PROMPT.format(text=text, scene=picture(world, cid), limit=MAX_CHANGES),
                                    schema=SCHEMA, max_tokens=350)
        got = resp.parsed
        if got["kind"] != "act":
            return False
        changes = [c for c in got["changes"] if c.get("do") in DO and str(c.get("thing") or "").strip()]
        return {"changes": changes[:MAX_CHANGES], "why": craft.to_player(str(got.get("why") or "").strip()), "text": text}
    except Exception:
        return None


async def _thing(world: World, cid: str, name: str, judge: LLMClient):
    """The thing meant, here or in hand; something only spoken of becomes real first."""
    for _ in range(2):
        scene = actions.observe(world, cid)
        try:
            return actions.match(name, scene.carried + scene.items, "thing")
        except actions.NotHere:
            if not await find(world, cid, name, judge):
                break
    raise actions.NotHere(f"There's no {name} here.", name)


def _raiser(world: World, cid: str) -> str:
    """Something already set under something, that can be stood on."""
    return next((t.name for t in actions.observe(world, cid).items
                 if world.state.placed.get(t.id, [""])[0] == "under" and "raises" in craft.abilities(world, t.id)), "")


def _asked_for(tool: str, text: str) -> str:
    """The tool, if the player named one. Choosing it for them would be solving it for them."""
    words = set(actions.norm(tool).split()) - BODY - {"the", "a", "an", "of"}
    said = set(actions.norm(text).split())
    return tool if words & (said | {w.rstrip("s") for w in said}) else ""


async def _apply(world: World, cid: str, change: dict, text: str, judge: LLMClient, out: Outcome) -> None:
    do, tool = change["do"], _asked_for(str(change.get("with") or "").strip(), text)
    thing = await _thing(world, cid, str(change["thing"]), judge)
    held = world.state.things[thing.id].at.startswith(CARRIED)
    use = lambda how, by: craft.use(world, cid, thing.name, how, by, judge, out.rolls)  # noqa: E731

    if do == "put_out":
        out.facts += craft.douse(world, cid, thing.name, tool)
    elif do == "take":
        if held:
            raise actions.ActionError(f"You're already carrying the {thing.name}.")
        if craft.out_of_reach(world, thing.id):
            by = tool or _raiser(world, cid)
            if not by:
                raise actions.ActionError(f"The {thing.name} is out of your reach.")
            means = await _thing(world, cid, by, judge)
            out.facts += await use("raises" if "raises" in craft.abilities(world, means.id) else "reaches", means.name)
            return
        if not actions.portable(world, thing.id) and not TAKING.search(text):  # climbing about, with nothing left up there
            raise actions.ActionError("That gets you nothing you could not already reach.")
        said, reactions = await wrongs.take(world, cid, thing.name, judge)
        out.facts.append(said)
        out.reactions += reactions
    elif do == "drop":
        if not held:
            raise actions.ActionError(f"You aren't holding the {thing.name}.")
        actions.drop(world, cid, thing.name)
        out.facts.append(f"You put down the {thing.name}.")
    elif do == "put":
        other = await _thing(world, cid, str(change.get("other") or ""), judge)
        if other.id == thing.id:
            raise actions.ActionError("Put it where?")
        # too big to carry off is not too big to drag, if it is there to be stood on
        if not actions.portable(world, thing.id) and "raises" not in craft.abilities(world, thing.id):
            raise actions.ActionError(f"The {thing.name} will not be shifted.")
        where = change.get("where") if change.get("where") in WHERE else "beside"
        world.commit(Event(type="placed", character=cid, data={"item": thing.id, "where": where, "other": other.id}))
        out.facts.append(f"You put the {thing.name} {where} the {other.name}.")
        out.facts += craft.fed(world, cid, other.id)
    elif do == "join":
        other = await _thing(world, cid, str(change.get("other") or change.get("with") or ""), judge)
        out.facts += await craft.use(world, cid, thing.name, "ties", other.name, judge, out.rolls)
    elif do == "use_up":
        if craft.needed(world, thing.id):
            raise actions.ActionError(f"You think better of it: you may yet need the {thing.name}.")
        world.commit(Event(type="lost", character=cid, data={"items": [thing.id]}))
        out.facts.append(f"You finish the {thing.name}; none of it is left.")
    elif do == "knock_down":
        out.facts += await use("strikes", tool)
    else:
        spec = world.module.items.get(thing.id)
        how = {"break": "strikes", "burn": "flame", "light": "flame", "open": "opens"}[do]
        if do == "open" and tool and spec and "breaks" in spec.props:
            named = await _thing(world, cid, tool, judge)
            how = "opens" if named.id == spec.key else "pries"
        out.facts += await use(how, tool)


async def carry_out(world: World, cid: str, got: dict, judge: LLMClient) -> Outcome:
    out, text = Outcome(), got["text"]
    # nobody starts a fire by accident, and a part of the body is not a thing to be moved about
    changes = [c for c in got["changes"] if not (c["do"] in ("light", "burn") and not KINDLE.search(text))
               and not (c["do"] == "put_out" and not DOUSING.search(text))
               and set(actions.norm(c["thing"]).split()) - BODY]
    for change in changes:
        try:
            await _apply(world, cid, change, text, judge, out)
        except actions.ActionError as e:  # this cannot be done, so nothing meant to follow it happens either
            if isinstance(e, actions.NotHere) and (who := actions.person_here(world, cid, e.query)):
                said, reactions = wrongs.handled(world, who.id)
                out.facts.append(said)
                out.reactions += reactions
            else:
                out.notices.append(actions.refusal(world, cid, e))
            break
    if not changes:
        out.notices.append(got["why"] or "Nothing comes of it.")
    return out
