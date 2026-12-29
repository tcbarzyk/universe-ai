"""Errands of several steps: go, take, give, open, pass a message on, bring someone.

A request, or a promise, is read into steps. `check` says whether they can all be done, adding what is plainly needed
on the way (a long tool, a key). Nothing is rolled once it starts: `run` carries the steps out as time passes, and
only something having changed stops it.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import phones, actions, agency, craft, needs, orders
from .save import World
from .world import CARRIED, Event

DO = ["go", "take", "give", "open", "say", "bring", "break", "pry"]
WORK = {"break": "strikes", "pry": "pries"}  # a step that does something to a thing, and how
MAX_STEPS = 4
BEAT = 2  # minutes a thing takes to do
AWAY = 12 * 60  # how long their day is set aside while they are at it
AFTER = 30  # how long they stay where it left them
PROMISE = re.compile(r"(?i)\b(i['\u2019]ll|i will|i['\u2019]m going to|i am going to|let me)\b(?! (?:not|never|no longer|do no such)\b)")

SCHEMA = {"type": "object", "properties": {"steps": {"type": "array", "items": {
    "type": "object", "properties": {"do": {"type": "string", "enum": DO}, "thing": {"type": "string"},
                                     "to": {"type": "string"}, "place": {"type": "string"}, "what": {"type": "string"}},
    "required": ["do", "thing", "to", "place", "what"]}}}, "required": ["steps"]}

PROMPT = """{situation}

Put that into the steps {doer} is to carry out, in order. At most {most}. Each is one of:
go (to a place: "place")
take (pick up a thing: "thing")
give (hand a thing to somebody: "thing", "to")
open (unlock or open a thing: "thing")
break (dig through, smash or knock down a thing with a tool: "thing", and in "what" the tool if one was named)
pry (force or lever a thing open with a tool: "thing", and in "what" the tool if one was named)
say (pass a message to somebody: "to", and "what" as a short instruction to {doer}, who is "you" in it)
bring (fetch a person along: "to")
Fetching something for somebody is take, then give. Other work done to a thing (lifting, mending, tying, burning, \
cutting, climbing) is none of these: give no steps for it. Only what was actually asked or said: no steps of your own. If it \
is only talk, or hangs on a condition not yet met ("if you pay me, I'll..."), give no steps.
"{player}" is the player. Use these exact names.
Places: {places}
People, and where they are: {people}
Things, and where they are: {things}

Reply as JSON: steps, a list of objects with do, thing, to, place, what ("" where it does not apply)."""


CONDITIONAL = re.compile(r"(?i)\b(if|when|once|unless|until|after|not before|not till)\b")


def unconditional(reply: str) -> str:
    """What is said with no condition hung on it: "I'll go when I've seen the coins" promises nothing yet."""
    return " ".join(x for x in re.split(r"(?<=[.!?])\s+", reply) if not CONDITIONAL.search(x))


def _name(world: World, key: str) -> str:
    s = world.state
    if key in s.characters:
        return s.characters[key].name
    return world.module.places[key].name if key in world.module.places else s.things[key].name


def _whereabouts(world: World, iid: str) -> str:
    at = world.state.things[iid].at
    if at.startswith(CARRIED):
        return f"carried by {world.state.characters[at.removeprefix(CARRIED)].name}"
    if at in world.module.places:
        return world.module.places[at].name
    return f"with {world.state.things[at].name}" if at in world.state.things else "gone"


async def read(world: World, cid: str, pid: str, said: str, judge: LLMClient, promise: bool = False) -> list[dict]:
    """The steps asked of them, or that they have just said they will take. Unchecked."""
    s, doer, player = world.state, world.state.things[pid].name, world.state.characters[cid].name
    situation = (f'In a story, {doer} has just said this to {player}: "{said}"\nOnly what {doer} says that {doer} is '
                 "going to do counts: what somebody else did, where somebody may have gone, or what could be done is no step."
                 if promise else
                 f'In a story, {player} says this to {doer}: "{said}"')
    prompt = PROMPT.format(
        situation=situation, doer=doer, player=player, most=MAX_STEPS,
        places=", ".join(p.name for p in world.module.places.values()),
        people="; ".join(f"{e.name} ({world.module.places[e.at].name if e.at in world.module.places else 'away'})"
                         for i, e in s.things.items() if i in world.module.people and i not in s.gone),
        things="; ".join(f"{e.name} ({_whereabouts(world, i)})" for i, e in s.things.items()
                         if e.kind == "item" and e.hidden is None and e.at and e.at != "gone"))
    try:
        steps = (await judge.complete(prompt, schema=SCHEMA, max_tokens=300)).parsed["steps"]
        return [x for x in steps if isinstance(x, dict) and x.get("do") in DO][:MAX_STEPS]
    except Exception:
        return []


def _find(world: World, name: str, ids: list[str]) -> str:
    if not str(name or "").strip():
        return ""
    things = [actions.Thing(i, world.state.things[i].name, "", tuple(world.state.things[i].aliases)) for i in ids]
    try:
        return actions.match(name, things, "thing").id
    except actions.ActionError:
        return ""


def _who(world: World, cid: str, name: str) -> str:
    said = actions.norm(str(name or ""))
    if said in (actions.norm(world.state.characters[cid].name), "you", "me", "the player", "player"):
        return cid
    return _find(world, name, [i for i in world.module.people if i not in world.state.gone])


def _place(world: World, name: str) -> str:
    said = actions.norm(str(name or ""))
    return next((k for k, p in world.module.places.items() if said and said in actions.norm(p.name)), "")


def check(world: World, cid: str, pid: str, raw: list[dict]) -> tuple[list[dict] | None, str]:
    """(the steps as they will be done, what they come to in words), or (None, why not). Words complete "You ..."."""
    s = world.state
    if actions.confined(world, pid):
        return None, "are shut in and cannot go anywhere"
    items = [i for i, e in s.things.items() if e.kind == "item" and e.hidden is None]
    holding = {i for i in items if s.things[i].at == pid}
    out: list[dict] = []
    words: list[str] = []

    def take(iid: str, for_whom: str = "") -> str:
        """Add picking it up, and whatever is needed to. Returns why not."""
        if iid in holding:
            return ""
        thing, spec = s.things[iid], world.module.items.get(iid)
        if thing.at == CARRIED + cid:  # you hand it over for them to take somewhere
            if not for_whom or for_whom == cid or s.things[pid].at != s.characters[cid].place:
                return f"cannot: {s.characters[cid].name} already has the {thing.name}"
            holding.add(iid)
            out.append({"do": "take", "thing": iid, "yours": True})
            words.append(f"take the {thing.name} from {s.characters[cid].name}")
            return ""
        if thing.at not in world.module.places:
            return f"cannot: the {thing.name} is not lying anywhere you could pick it up"
        if not thing.portable:
            return f"cannot carry off the {thing.name}"
        owner = spec.owner if spec else ""
        if owner and owner not in (pid, for_whom) and owner in s.things:
            return f"will not: the {thing.name} is {s.things[owner].name}'s, not yours to take"
        if spec and spec.high and iid not in s.lowered and not any(craft.abilities(world, h) & {"reaches", "raises"}
                                                                   for h in holding):
            tools = [t for t in items if "reaches" in craft.abilities(world, t) and s.things[t].portable
                     and s.things[t].at in world.module.places
                     and getattr(world.module.items.get(t), "owner", "") in ("", pid)]
            tool = max(tools, key=lambda t: getattr(world.module.items.get(t), "owner", "") == pid, default="")
            if not tool:
                return f"could not reach the {thing.name}"
            holding.add(tool)
            out.append({"do": "take", "thing": tool})
            words.append(f"get the {s.things[tool].name}")
        holding.add(iid)
        out.append({"do": "take", "thing": iid})
        words.append(f"take the {thing.name}")
        return ""

    home = s.characters[cid].place
    fetched = {_who(world, cid, x.get("to")) for x in raw if x.get("do") == "bring"}
    def tool_for(iid: str, how: str, named: str) -> str:
        """The thing they would do it with: the one named, else what they hold, what lies by it, or what you carry."""
        near = (pid, s.things[iid].at, CARRIED + cid if s.things[pid].at == s.characters[cid].place else pid)
        if str(named or "").strip() and (meant := _find(world, named, items)):
            return meant if craft.serves(world, meant, how, iid) else ""
        fit = [i for i in items if i != iid and s.things[i].at in near and craft.serves(world, i, how, iid)]
        return min(fit, key=lambda i: near.index(s.things[i].at), default="")

    for i, step in enumerate(raw):
        do = step.get("do")
        if do == "go" and i + 1 < len(raw) and raw[i + 1].get("do") in WORK:
            continue  # the work takes them to where the thing is, which may be this side of where it leads
        if do == "say" and _who(world, cid, step.get("to")) in fetched:
            continue  # asking them along is part of bringing them
        if do == "go":
            if not (place := _place(world, step.get("place"))):
                return None, "do not know the place meant"
            later = next((x for x in raw[i + 1:] if x.get("do") in ("bring", "go")), {})
            if later.get("do") == "bring":
                continue
            at = s.things[pid].at
            through = {x["thing"] for x in out if x["do"] in ("open", *WORK)}
            if at in world.module.places and not actions.walkable(world, at, place, through):
                return None, f"cannot get to {world.module.places[place].name}"
            out.append({"do": "go", "place": place})
            words.append(f"go to {_name(world, place)}")
        elif do in ("take", "give", "open"):
            if not (iid := _find(world, step.get("thing"), items)):
                return None, f"know of no {step.get('thing') or 'such thing'}"
            if do == "take":  # "take this to her": who it ends up with says whether you may be asked to hand it over
                bound = next((_who(world, cid, x.get("to")) for x in raw[i + 1:]
                              if x.get("do") == "give" and _find(world, x.get("thing"), items) == iid), "")
                if why := take(iid, bound):
                    return None, why
            elif do == "give":
                if not (to := _who(world, cid, step.get("to"))) or to == pid:
                    return None, "do not know who it is for"
                if why := take(iid, to):
                    return None, why
                holding.discard(iid)
                out.append({"do": "give", "thing": iid, "to": to})
                words.append(f"give the {s.things[iid].name} to {_name(world, to)}")
            else:
                spec = world.module.items.get(iid)
                if not spec or iid in s.opened or iid in s.broken or ("locked" not in spec.props and s.shut.get(iid) is None):
                    return None, f"see nothing about the {s.things[iid].name} to open"
                if "locked" in spec.props:
                    if not spec.key or spec.key not in items or take(spec.key):
                        return None, f"have no way of opening the {s.things[iid].name}"
                out.append({"do": "open", "thing": iid})
                words.append(f"open the {s.things[iid].name}")
        elif do in WORK:
            if not (iid := _find(world, step.get("thing"), items)):
                return None, f"know of no {step.get('thing') or 'such thing'}"
            how, thing = WORK[do], s.things[iid]
            if why := craft.against(world, pid, iid, how):
                return None, why
            if not (tool := tool_for(iid, how, step.get("what"))):
                return None, f"have nothing that would do it to the {thing.name}"
            lent = s.things[tool].at == CARRIED + cid
            if take(tool, pid):
                return None, f"cannot get hold of the {s.things[tool].name}"
            out.append({"do": do, "thing": iid, "tool": tool})
            words.append(f"{do} the {thing.name} with the {s.things[tool].name}" if do == "break"
                         else f"force the {thing.name} with the {s.things[tool].name}")
            if lent:  # what you lend, you get back
                out.append({"do": "give", "thing": tool, "to": cid})
                words.append(f"give you back the {s.things[tool].name}")
        elif do in ("say", "bring"):
            if not (to := _who(world, cid, step.get("to"))) or to == pid:
                return None, "do not know who is meant"
            if do == "bring" and to == cid:
                continue  # that is coming along, which is its own thing
            what = " ".join(str(step.get("what") or "").split())[:200]
            if do == "say" and not what:
                return None, "have not been told what to say"
            out.append({"do": do, "to": to, **({"what": what} if do == "say" else {})})
            words.append(f"tell {_name(world, to)}: {what.rstrip('.!')}" if do == "say" else f"bring {_name(world, to)}")
            if do == "bring" and not any(x.get("do") in ("go", "give") for x in raw[i + 1:]):
                out.append({"do": "go", "place": home})
                words.append(f"come back to {_name(world, home)}")
    if not out:
        return None, "have no way of doing that"
    return out, ", then ".join(words).replace(" The ", " the ")


def current(world: World, pid: str) -> dict | None:
    return next((p for p in world.state.plans if p["who"] == pid and p["do"] == "task"), None)


def start(world: World, cid: str, pid: str, steps: list[dict], doing: str) -> None:
    world.commit(Event(type="tasked", character=cid, data={"who": pid, "steps": steps, "doing": doing,
                                                           "due": world.state.minute}))


def describe(p: dict) -> str:
    return p["doing"]


OFF = re.compile(r"(?i)\b(?:i'm (?:off|on it|going now|on my way)|(?:be |straight |right )back\b|back (?:before|in (?:a|two|five|ten)\b)|"
                 r"i'll (?:go (?:for|and|now)|fetch|run and))")


def only_says_so(world: World, cid: str, pid: str, reply: str) -> bool:
    """They say that they are off, and nothing has sent them: they are still standing there."""
    return bool(OFF.search(reply)) and world.state.things[pid].at == world.state.characters[cid].place \
        and pid not in world.state.company and not any(p["who"] == pid for p in world.state.plans)


async def promised(world: World, cid: str, pid: str, reply: str, judge: LLMClient, asked: str = "") -> list[str]:
    """Somebody has said unasked that they will do something. If it can be done, they are now bound to; and if it is
    something new they are to make for you, it is written down."""
    pressing = getattr(world, "pressing", None)
    if world.module.rules.confront and (pressing is None or pressing.get("nothing")):
        return [f"{_name(world, pid)} stays here for now. To get somebody to do something, choose Persuade."] \
            if only_says_so(world, cid, pid, reply) else []  # talk commits nobody (D-067)
    if errand := await _errand(world, cid, pid, reply, judge):
        return errand
    return await orders.take(world, cid, pid, asked, reply, judge)


async def _errand(world: World, cid: str, pid: str, reply: str, judge: LLMClient) -> list[str]:
    reply = unconditional(reply)
    if not PROMISE.search(reply) or any(p["who"] == pid for p in world.state.plans) or pid in world.state.company:
        return []
    steps = await read(world, cid, pid, reply, judge, promise=True)
    # telling you what they are even now telling you is no errand
    here, at = world.state.things[pid].at, lambda who: world.state.things[who].at if who in world.state.things else None
    steps = [x for x in steps if not (x["do"] == "say" and ((to := _who(world, cid, x.get("to"))) == cid or at(to) == here))]
    # "Ask Ned" is for you to do: it is nothing they are to go and say to Ned
    steps = [x for x in steps if not (x["do"] == "say" and (to := _who(world, cid, x.get("to"))) in world.state.things
                                      and re.match(rf"(?:go and |go )?(?:ask|see|try|speak to|talk to) (?:{'|'.join(map(re.escape, actions.norm(_name(world, to)).split()))})\b",
                                                   actions.norm(str(x.get("what") or ""))))]
    if not steps:
        return []
    done, words = check(world, cid, pid, steps)
    if not done:
        return []
    start(world, cid, pid, done, words)
    return [f"{world.state.things[pid].name} means to {words}."]


def _target(world: World, cid: str, pid: str, step: dict) -> str:
    """Where this step is done. "" while whoever it is for is on the road."""
    s = world.state
    if step["do"] == "go":
        return step["place"]
    if step["do"] in ("take", "open", *WORK):
        at = s.things[step["thing"]].at
        if at == CARRIED + cid:
            return s.characters[cid].place
        return at if at in world.module.places else s.things[pid].at
    to = step["to"]
    if step["do"] == "say" and to in s.characters and _by_telephone(world, to, pid):
        return s.things[pid].at  # no need to walk over
    return s.characters[to].place if to in s.characters else s.things[to].at


def _by_telephone(world: World, cid: str, pid: str) -> bool:
    return (world.state.things[pid].at != world.state.characters[cid].place and phones.reachable(world, pid)
            and phones.has_telephone(world, cid))


def run(world: World, cid: str) -> list[str]:
    """Take each errand as far as the clock allows. Returns what the player sees or is told of it."""
    seen: list[str] = orders.ripen(world, cid)
    seen += phones.due(world, cid)
    for pid, why in list(world.state.owed.items()):
        if world.state.things[pid].at == world.state.characters[cid].place:
            seen.append(f"{world.state.things[pid].name} could not do as they said: {why}.")
            world.commit(Event(type="accounted", character=cid, data={"who": pid}))
    for who in [p["who"] for p in world.state.plans if p["do"] == "task"]:
        seen += _advance(world, cid, who)
    return seen


def _advance(world: World, cid: str, pid: str) -> list[str]:
    seen: list[str] = []
    name = world.state.things[pid].name
    for _ in range(MAX_STEPS * 4):
        s = world.state
        p = current(world, pid)
        if p is None or pid in s.gone or pid in actions.seated(world) or actions.confined(world, pid) or s.minute < p["due"] \
                or agency.free_at(world, pid, s.minute) != s.minute:
            return seen
        here = s.characters[cid].place
        if p.get("leg"):  # on the road: they get there
            _move(world, cid, p, p["leg"], s.minute + AWAY)
            _step(world, cid, pid, p["i"], s.minute, "")
            if world.state.characters[cid].place == p["leg"]:
                seen.append(f"{name} arrives.")
            continue
        if p["i"] >= len(p["steps"]):
            _finish(world, cid, p)
            return seen
        step = p["steps"][p["i"]]
        target = _target(world, cid, pid, step)
        if not target:
            _step(world, cid, pid, p["i"], s.minute + 10, "")
            return seen
        if s.things[pid].at != target:
            start_at = s.things[pid].at
            minutes = max(2, agency.travel(world, start_at, target)) if start_at else 5
            if start_at == here:
                seen.append(f"{name} goes off towards {_name(world, target)}. You could follow.")
            _move(world, cid, p, "", s.minute + AWAY)
            _step(world, cid, pid, p["i"], s.minute + minutes, target)
            return seen
        why, shown = _perform(world, cid, p, step)
        if why:
            world.commit(Event(type="task_ended", character=cid, data={"who": pid, "ok": False, "why": why}))
            if s.things[pid].at == here:
                seen.append(f"{name} cannot do as they said: {why}.")
                world.commit(Event(type="accounted", character=cid, data={"who": pid}))
            return seen
        seen += shown
        if p["i"] + 1 >= len(p["steps"]):
            _finish(world, cid, p)
        else:
            _step(world, cid, pid, p["i"] + 1, world.state.minute + BEAT, "")
        return seen
    return seen


def _finish(world: World, cid: str, p: dict) -> None:
    _move(world, cid, p, world.state.things[p["who"]].at, world.state.minute + AFTER)
    world.commit(Event(type="task_ended", character=cid, data={"who": p["who"], "ok": True, "why": p["doing"]}))


def _step(world: World, cid: str, pid: str, i: int, due: int, leg: str) -> None:
    world.commit(Event(type="task_step", character=cid, data={"who": pid, "i": i, "due": due, "leg": leg}))


def _move(world: World, cid: str, p: dict, to: str, until: int) -> None:
    for who in (p["who"], *p.get("with", [])):
        if to or who == p["who"] or world.state.things[who].at:
            world.commit(Event(type="task_moved", character=cid, data={"who": who, "to": to, "until": until}))


def _perform(world: World, cid: str, p: dict, step: dict) -> tuple[str, list[str]]:
    """(why it cannot be done after all, what the player sees of it)."""
    s, pid, do = world.state, p["who"], step["do"]
    name, here = s.things[pid].name, s.things[pid].at == s.characters[cid].place
    if do == "go":
        return "", []
    if do in WORK:
        why, lines = craft.work(world, cid, pid, step["thing"], WORK[do], step["tool"])
        if why:
            return why, []
        seen = f"{name} sets to work on the {s.things[step['thing']].name} with the {s.things[step['tool']].name}."
        return "", [seen, *lines] if here else []
    if do in ("take", "open"):
        thing = s.things[step["thing"]]
        if do == "take":
            handed = step.get("yours") and thing.at == CARRIED + cid and s.things[pid].at == s.characters[cid].place
            if thing.at != s.things[pid].at and not handed:
                return f"the {thing.name} was not there", []
            world.commit(Event(type="npc_took", character=cid, data={"who": pid, "item": step["thing"]}))
            if handed:
                return "", [f"You hand {name} the {thing.name}."]
            return "", [f"{name} takes the {thing.name}."] if here else []
        spec = world.module.items.get(step["thing"])
        inside = [i for i in (spec.inside if spec else []) if world.state.things[i].hidden is not None]
        world.commit(Event(type="opened", character=cid, data={"item": step["thing"]}))
        if inside:
            world.commit(Event(type="revealed", character=cid, data={"items": inside, "minutes": 0}))
        return "", [f"{name} opens the {thing.name}."] if here else []
    to = step["to"]
    whom = _name(world, to)
    if do == "give":
        thing = s.things[step["thing"]]
        if thing.at != pid:
            return f"they no longer have the {thing.name}", []
        world.commit(Event(type="npc_gave", character=cid, data={"who": pid, "item": step["thing"], "to": to}))
        if to == cid:
            return "", [f"{name} hands you the {thing.name}."]
        notes = needs.gift(world, cid, to, step["thing"], "wanted", False)
        return "", ([f"{name} gives the {thing.name} to {whom}.", *notes] if here else [])
    if do == "say":
        if to == cid and _by_telephone(world, cid, pid):
            said = f"It's {name}. {step['what']}"
            actions.remember(world, cid, pid, f"You rang {whom} to say: {step['what']}")
            return "", phones.rings(world, cid, {"key": f"errand{s.minute}{pid}", "who": pid, "say": said,
                                                 "message": said, "place": s.characters[cid].place, "due": s.minute})
        if to == cid:
            actions.remember(world, cid, pid, f"You told {whom}: {step['what']}")
            return "", [f"{name} comes to tell you: {step['what']}"]
        world.commit(Event(type="intends", data={
            "person": pid, "act": "visit", "target": to, "text": step["what"], "from": s.characters[cid].name,
            "due": s.minute, "matter": "", "hearsay": True, "purpose": step["what"]}))
        return "", []
    if to in actions.seated(world) or actions.confined(world, to):
        return f"{whom} would not come away", []
    world.commit(Event(type="task_joined", character=cid, data={"who": pid, "other": to}))
    return "", [f"{whom} goes along with {name}."] if here else []
