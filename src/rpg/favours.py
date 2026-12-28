"""Things a person can be talked into doing: hand something over, open something, come along, go somewhere.

`can` says whether they are able to, `do` carries it out. Whether they are willing is decided by whoever persuaded them.
"""

from __future__ import annotations

from . import actions, agency, tasks
from .save import World
from .world import Event

ACTS = ("give", "open", "come", "go", "task")  # "task": an errand of several steps (see tasks.py)
COST = {"give": 3, "open": 4, "come": 2, "go": 0, "task": 2}  # how much harder than being believed
ALONG = 120  # minutes someone keeps you company
THERE = 30  # minutes someone stays where they were sent


def mid(name: str) -> str:
    """A place's name as it reads partway through a sentence: "the galley"."""
    return f"the{name[3:]}" if name.startswith("The ") else name


def _match(name: str, ids: list[str], world: World) -> str:
    things = [actions.Thing(i, world.state.things[i].name, "", tuple(world.state.things[i].aliases)) for i in ids]
    try:
        return actions.match(name, things, "thing").id
    except actions.ActionError:
        return ""


def _key_of(world: World, iid: str) -> str:
    spec = world.module.items.get(iid)
    return spec.key if spec else ""


def can(world: World, cid: str, pid: str, act: str, what: str) -> tuple[dict | None, str]:
    """(what doing it would take, in words), or (None, why they cannot). Words complete "You ..."."""
    s, here = world.state, world.state.things[pid].at
    items = [i for i, e in s.things.items() if e.kind == "item"]
    if act == "task":  # here `what` is the steps as read
        steps, words = tasks.check(world, cid, pid, what)
        return ({"act": act, "steps": steps, "doing": words}, words) if steps else (None, words)
    if act == "give":
        if not (item := _match(what, [i for i in items if s.things[i].at == pid], world)):
            return None, "have no such thing on you to hand over"
        return {"act": act, "item": item}, f"hand over the {s.things[item].name}"
    if act == "open":
        behind = _match(what, [i for i, p in world.module.people.items() if p.lies and p.lies[0] == "behind"], world)
        bar = world.module.people[behind].lies[1] if behind else _match(
            what, [i for i in items if s.things[i].at == here], world)
        spec = world.module.items.get(bar)
        if not spec or s.things[bar].at != here or bar in s.opened or bar in s.broken:
            return None, "see nothing there for you to open"
        if "locked" in spec.props and not (spec.key and s.things[spec.key].at == pid):
            return None, "have no way of opening it"
        if "locked" not in spec.props and s.shut.get(bar) is None:
            return None, "see nothing there for you to open"
        out = f" and let {s.things[behind].name} out" if behind else ""
        return {"act": act, "item": bar}, f"open the {s.things[bar].name}{out}"
    if act == "come":
        if actions.confined(world, pid):
            return None, "are shut in and cannot go anywhere"
        if any(pid in c.gone for stake in world.module.stakes.values() for c in stake.changes):
            return None, "will only leave here if you are getting away for good"
        return {"act": act}, f"go along with {s.characters[cid].name}"
    if act == "go":
        place = next((k for k, p in world.module.places.items()
                      if actions.norm(what) and actions.norm(what) in actions.norm(p.name)), "")
        if not place:  # not "cannot get there": they would make up why
            return None, "do not know what place is meant"
        if place == here or actions.confined(world, pid) \
                or here in world.module.places and not actions.walkable(world, here, place):
            return None, "cannot get there"
        return {"act": act, "place": place}, f"go to {mid(world.module.places[place].name)}"
    return None, "cannot do that"


def do(world: World, cid: str, pid: str, plan: dict) -> None:
    if plan["act"] == "task":
        tasks.start(world, cid, pid, plan["steps"], plan["doing"])
        return
    span = ALONG if plan["act"] == "come" else THERE
    world.commit(Event(type="favour", character=cid,
                       data={**plan, "who": pid, "until": world.state.minute + span}))
    if plan["act"] == "go":  # sent where they already meant to do something: they do it on getting there
        for key in world.state.pending:
            move = world.module.moves[key]
            if move.who == pid and move.at == plan["place"]:
                due = world.state.minute + agency.hurry(world, pid, move.at)
                world.commit(Event(type="hurried", data={"move": key, "due": due}))


def done(world: World, cid: str, pid: str, plan: dict) -> str:
    """The fact of it, for whoever writes the moment: who now has what, so that it is not told backwards."""
    name, s, you = world.state.things[pid].name, world.state, world.state.characters[cid].name
    if plan["act"] == "give":
        thing = s.things[plan["item"]].name
        return f"{name} has given the {thing} to {you}, who is holding it now. {name} no longer has it."
    if plan["act"] == "come":
        return (f"{name} will come with {you}. Only walking there together begins now: nothing is fetched, taken or "
                "used yet, so do not show that, or yourself holding anything you were not already holding.")
    if plan["act"] == "task":
        return (f"{name} is going to {plan['doing']}. None of it has happened yet: agree to it, adding no condition or price, and do not show any "
                "of it done.")
    return told(world, cid, pid, plan)


def told(world: World, cid: str, pid: str, plan: dict) -> str:
    """What the player is shown has been done."""
    name, s = world.state.things[pid].name, world.state
    if plan["act"] == "give":
        return f"{name} hands you the {s.things[plan['item']].name}."
    if plan["act"] == "open":
        return f"{name} opens the {s.things[plan['item']].name}."
    if plan["act"] == "come":
        return f"{name} will come with you. Set off, and {name.split()[0]} will follow."
    if plan["act"] == "task":
        return f"{name} means to {plan['doing']}."
    return f"{name} sets off for {mid(world.module.places[plan['place']].name)}."
