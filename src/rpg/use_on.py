"""One thing used on another: the single way through, however the line was worded or read.

The reader only has to say what is used, what on, and what is wanted. Which verb it picked does not matter. What then
happens is settled here from what the two things are, by the rules of rpg/craft.py; a pairing those rules do not cover
goes on to be judged like any other free-form act.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions, craft, deeds as wrongs
from .save import World
from .world import CARRIED, Event

AIMS = ["get", "open", "damage", "burn", "put_out", "tie", ""]
# readings that may really be one thing used on another
READ_AS = {"use_on", "use", "take", "break", "pry", "open", "burn", "light", "attempt", "other", "use_up",
           "knock_down", "put"}
AIM_OF = {"take": "get", "break": "damage", "burn": "burn", "light": "burn", "open": "open", "pry": "open",
          "knock_down": "get"}
USING = re.compile(r"(?i)\b(use|using|poke|reach|fish|lever)\b")
HARM = re.compile(r"(?i)\b(smash|break|destroy|damage|wreck|hit|strike|chop|bash|kick|knock (?:it |them )?(?:down|over)"
                  r"|pull down|cut (?:up|down|through))\b")
OPENING = re.compile(r"(?i)\b(unlock|open|force|pry|prise|prize|lever)\b")
GETTING = re.compile(r"(?i)\b(get|take|fetch|grab|retrieve|pull .+ (?:down|out))\b")
PLAIN = re.compile(r"(?i)^\s*(?:i )?use (?:the |my |a |an )?(.+?) (?:on|with) (?:the |a |an )?(.+?)\s*[.!]?\s*$")


def _names(world: World, iid: str) -> list[str]:
    spec, thing = world.module.items.get(iid), world.state.things[iid]
    return [actions.norm(n) for n in (thing.name, *(spec.aliases if spec else []))]


def _named(world: World, ids: list[str], said: str) -> tuple[str, int]:
    """(the one of these the words name, how many letters of them matched). Spaces are not counted against anyone:
    "prybar" is the pry bar."""
    said = f" {actions.norm(said)} "
    best, length, tied = "", 0, False
    for iid in ids:
        full = _names(world, iid)
        short = [n.split()[-1] for n in full]  # "the bar" for a window bar, when nothing fuller fits
        closed = [n.replace(" ", "") for n in full]
        hit = max([len(n) * 2 for n in (*full, *closed) if f" {n} " in said]
                  + [len(n) for n in short if len(n) > 2 and f" {n} " in said] + [0])
        if hit > length:
            best, length, tied = iid, hit, False
        elif hit and hit == length:
            tied = True
    return ("" if tied else best), length


def _about(world: World, cid: str) -> tuple[list[str], list[str]]:
    """(what could be used, what it could be used on): the second includes what is up high or fixed inside something,
    which can be named before it has been seen."""
    s, scene = world.state, actions.observe(world, cid)
    seen = [t.id for t in (*scene.carried, *scene.items)]
    here = s.characters[cid].place
    unseen = [i for i, it in world.module.items.items()
              if s.things[i].hidden is not None and (it.high and s.things[i].at == here or it.within in seen)]
    return seen, [*seen, *unseen]


def _person_meant(world: World, cid: str, said: str) -> bool:
    return any(actions.norm(p.name).split()[0] in actions.norm(said).split()
               for p in actions.observe(world, cid).people)


def plain(world: World, cid: str, text: str) -> list[dict]:
    """"Use X on Y", with both of them here: nothing needs to be read."""
    if not (craft.active(world.module) and (m := PLAIN.match(text))):
        return []
    tools, targets = _about(world, cid)
    tool = _named(world, tools, m[1])[0]
    target = _named(world, [i for i in targets if i != tool], m[2])[0]
    return [{"action": "use_on", "target": target, "uses": tool, "aim": ""}] if tool and target else []


def _one(world: World, cid: str, text: str, step: dict) -> dict | None:
    do = step["action"]
    if do not in READ_AS:
        return None
    if do == "put" and not USING.search(text):  # putting a thing somewhere stays putting it there
        return None
    if do == "use_up" and re.search(r"(?i)\b(eat|drink|finish|swallow|devour|chew|sip|use (?:it |them |the .+ )?up)\b", text):
        return None
    if do == "use_on" and {step.get("target"), step.get("uses")} <= set(world.state.things):
        return step  # already settled, by `plain`: reading it again could only muddle it
    tools, targets = _about(world, cid)
    carried = [t.id for t in actions.observe(world, cid).carried]
    said = str(step.get("uses") or "")
    tool = (_named(world, tools, said)[0] if said else "") if _named(world, tools, text)[1] else ""
    if not tool and re.search(r"(?i)\b(with|use|using)\b", text):  # "take the tag from the coat" uses no coat
        tool = _named(world, carried, text)[0]
    # the thing acted on is what the words name; the reader's own pick only when the words name nothing else
    others = [i for i in targets if i != tool]
    target = _named(world, others, text)[0] or _named(world, others, str(step.get("target") or ""))[0]
    if not target or _person_meant(world, cid, str(step.get("target") or "")):
        return None
    aim = step.get("aim") if step.get("aim") in AIMS else ""
    aim = aim or AIM_OF.get(do, "")
    if OPENING.search(text):
        aim = "open"
    elif GETTING.search(text):
        aim = "get"
    if aim == "damage" and not HARM.search(text):  # nothing is broken that nobody said to break
        aim = ""
    if not tool:  # only a key in hand can be taken for granted
        key = getattr(world.module.items.get(target), "key", "")
        if not (aim == "open" and key in carried):
            return None
        tool = key
    return {"action": "use_on", "target": target, "uses": tool, "aim": aim}


def one_way(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """The reader's steps, with every one that is a thing used on a thing put the same way."""
    if not craft.active(world.module):
        return steps
    out: list[dict] = []
    for step in steps:
        same = _one(world, cid, text, step)
        if same is None:
            out.append(step)
        elif not any(o.get("action") == "use_on" and o["target"] == same["target"] for o in out):
            out.append(same)
    return out


async def carry_out(world: World, cid: str, step: dict, judge: LLMClient, rolls: list) -> list[str] | None:
    """What happens, settled from what the two things are. None if these rules have nothing to say about the pair."""
    target, tool, aim = str(step["target"]), str(step.get("uses") or ""), str(step.get("aim") or "")
    if target not in world.state.things or tool not in world.state.things:
        return None
    s = world.state
    name, means = s.things[target].name, s.things[tool].name
    can = craft.abilities(world, tool)
    spec = world.module.items.get(target)
    long = "reaches" in can
    held = s.things[target].at.startswith(CARRIED)

    async def use(how: str, on: str = name) -> list[str]:
        return await craft.use(world, cid, on, how, means, judge, rolls)

    # fixed inside something, and an edge to get it out with
    sewn = craft.sewn(world, cid)
    inner = next((i for i, h in sewn if target in (i, h)), "")
    if inner and ("cuts" in can and aim != "burn" or aim in ("open", "damage") or target == inner):  # it takes an edge
        return craft.cut_free(world, cid, inner, means, rolls)

    # something up out of reach: the thing itself, or what is stuck in the thing named
    high = target if craft.out_of_reach(world, target, cid) else next(
        (i for i in actions.stowed_high(world, cid, target) if craft.out_of_reach(world, i, cid)), "")
    if high and aim != "burn" and (long or high == target) and not (aim == "damage" and high != target):
        found = []
        if s.things[high].hidden is not None:
            world.commit(Event(type="revealed", character=cid, data={"items": [high], "minutes": 0}))
            found = [f"You feel about with the {means} and there is something up there: {s.things[high].name}."]
        how = "strikes" if aim == "damage" and not long else "raises" if "raises" in can else "reaches"
        return found + await use(how, s.things[high].name)

    if aim == "burn":
        return await use("flame")
    if aim == "put_out":
        return craft.douse(world, cid, name, means)
    if aim == "tie":
        return await use("ties")
    if aim == "open":
        key = spec and spec.key == tool
        return await use("opens" if key else "pries")
    if aim == "damage":
        return await use("strikes")
    if aim == "get" and not held and actions.portable(world, target) and not high:
        return [(await wrongs.take(world, cid, name, judge))[0]]
    # nothing was said of what for: let what the things are decide it
    if spec and spec.key == tool:
        return await use("opens")
    if "flame" in can and craft.catches(world, target):
        return await use("flame")
    if spec and "pries" in can and ("locked" in spec.props or "breaks" in spec.props or target in s.shut):
        return await use("pries")
    if "ties" in can or "ties" in craft.abilities(world, target):
        return await use("ties")
    return None
