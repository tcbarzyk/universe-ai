"""Ordinary things somebody agrees to make or get for you (D-046).

A town does not list what a baker can bake. When somebody undertakes to supply something that goes with who they are,
it is written down with a time, it exists when the time comes, and they are told which of those is so.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import actions
from .save import World
from .world import Event, clock_text

UNDERTAKES = re.compile(r"(?i)\b(i['\u2019]ll|i will|i can|can do|will (?:be|have)|you['\u2019]ll|ready|put (?:it|you|that) down|"
                        r"come (?:by|back|round|in)|collect)\b")
SOONEST, LATEST = 5, 2 * 24 * 60

SCHEMA = {"type": "object", "properties": {
    "agreed": {"type": "boolean"}, "thing": {"type": "string"}, "clock": {"type": "string"},
    "tomorrow": {"type": "boolean"}, "minutes": {"type": "integer"}, "will_ring": {"type": "boolean"}},
    "required": ["agreed", "thing", "clock", "tomorrow", "minutes", "will_ring"]}

PROMPT = """{name}: {description}
{name} was asked: "{asked}"
{name} answered: "{reply}"
It is now {now}.

Did {name} agree to make, prepare or set aside a NEW ordinary object for the person asking, of a kind {name} would \
plausibly supply? Passing on a message, fetching a thing or person that already exists, giving information, a refusal, \
a "maybe" and an answer that waits on a condition are all agreed = false. Turning down what was asked but offering it \
later, or a different one, IS agreed = true: record what {name} says they will have, at the time {name} gives.
If true: thing = what they will have, as a short plain noun phrase ("a loaf of bread"); and when it will be ready, as \
either minutes from now (minutes), or a 24-hour time (clock, "HH:MM") with tomorrow = true if that is the next day. \
If no time was said, give what such a thing would ordinarily take.
will_ring = false only if {name} says they will not ring or let them know.
Reply as JSON: agreed, thing, clock, tomorrow, minutes, will_ring."""


def _words(name: str) -> str:
    return re.sub(r"^(?:a|an|the|some|your|my) ", "", " ".join(str(name or "").lower().split()).strip(" .\"'"))


def _waiting(world: World, order: dict) -> bool:
    """Still being made, or made and not yet taken away."""
    return not order.get("item") or world.state.things[order["item"]].at == order["place"]


def _due(world: World, got: dict) -> int:
    now = world.state.minute
    if m := re.fullmatch(r"\s*(\d{1,2}):(\d\d)\s*", str(got.get("clock") or "")):
        due = now - now % (24 * 60) + int(m[1]) % 24 * 60 + int(m[2]) % 60
        if got.get("tomorrow") or due <= now:
            due += 24 * 60
    else:
        due = now + max(0, int(got.get("minutes") or 0))
    return min(max(due, now + SOONEST), now + LATEST)


async def take(world: World, cid: str, pid: str, asked: str, reply: str, judge: LLMClient) -> list[str]:
    """Write down what has just been agreed to. One thing at a time from any one person."""
    if not asked or not UNDERTAKES.search(reply) \
            or any(o["who"] == pid and o["by"] == cid and _waiting(world, o) for o in world.state.orders):
        return []
    person, spec = world.state.things[pid], world.module.people.get(pid)
    try:
        got = (await judge.complete(PROMPT.format(
            name=person.name, description=f"{person.description} {spec.persona if spec else ''}".strip(),
            asked=asked[:300], reply=reply[:600], now=clock_text(world.module, world.state.minute)),
            schema=SCHEMA, max_tokens=80)).parsed
        if not got.get("agreed"):
            return []
        name, due = _words(got.get("thing")), _due(world, got)
    except Exception:
        return []
    words = set(name.replace("-", " ").split())
    # the same limits as anything made up: nothing a town keeps for itself, and no second one of a thing that matters
    taken = {actions.norm(n).split()[-1] for i in world.module.items.values() for n in (i.name, *i.aliases)}
    if not name or len(name) > 40 or words & set(world.module.setting.never_found) or words & taken:
        return []
    home = world.state.things[pid].at
    if home not in world.module.places:
        return []
    from . import phones  # it builds on what imports this
    line = phones.on_line(world, cid)
    phoned = bool(line) and line.id == pid and got.get("will_ring", True) is not False  # ordered by telephone: they will ring when it is ready
    world.commit(Event(type="ordered", character=cid, data={"who": pid, "name": name, "due": due, "place": home, "phoned": phoned,
                                                        "from": world.state.characters[cid].place}))
    return [f"{person.name} will have your {name} ready at {world.module.places[home].name} from {clock_text(world.module, due)}."]


def ripen(world: World, cid: str) -> list[str]:
    """Whatever has come due now exists. Said only to somebody standing there."""
    seen = []
    for n, o in enumerate(world.state.orders):
        if o.get("item") or world.state.minute < o["due"] or o["who"] in world.state.gone:
            continue
        iid = f"ordered{n + 1}"
        world.commit(Event(type="readied", character=o["by"], data={"order": n, "item": iid}))
        if o["by"] == cid and world.state.characters[cid].place == o["place"]:
            seen.append(f"{world.state.things[o['who']].name} sets out your {o['name']}.")
    return seen


def told(world: World, pid: str) -> list[str]:
    """What this person knows about what they have undertaken."""
    out = []
    for o in world.state.orders:
        if o["who"] != pid:
            continue
        name, where = world.state.characters[o["by"]].name, world.module.places[o["place"]].name
        if not o.get("item"):
            out.append(f"{name} ordered {o['name']} from you. It is NOT ready yet. It will be ready at {clock_text(world.module, o['due'])}, "
                       f"and it is now {clock_text(world.module, world.state.minute)}: give no other time.")
        elif _waiting(world, o):
            out.append(f"The {o['name']} {name} ordered is made and waiting at {where} for them to take. Say it is ready.")
        else:
            out.append(f"{name} has collected the {o['name']} they ordered.")
    return out


def journal(world: World, cid: str) -> list[tuple[str, str]]:
    """(who, the line) for what is still to be had."""
    return [(o["who"], f"Ordered: {o['name']} at {world.module.places[o['place']].name}, "
             + (f"ready from {clock_text(world.module, o['due'])}." if not o.get("item") else "ready now."))
            for o in world.state.orders if o["by"] == cid and _waiting(world, o)]
