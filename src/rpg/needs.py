"""What people lack and what they hold against you, and the ways either is put right.

A need names what would settle it, not what you must do. What shows of it is noticed by being there, but it is known,
and in the journal, only once somebody has said it. It worsens slowly where you can see. A grudge remembers its cause. Lies settle things until someone who knows better hears.
"""

from __future__ import annotations

from . import accuse, actions
from .save import World
from .world import Event

BARRED = actions.BARRED  # a grudge this heavy and they will not have you, or deal with you
WEIGHT = {"theft": 1, "damage": 2, "violence": 4}
BY_FAVOUR = 4  # what filling their need makes up for
BY_BRIBE = 2
FOUND_OUT_AFTER = 6 * 60


def held(world: World, cid: str, pid: str) -> list[dict]:
    return [g for g in world.state.grudges if g["who"] == pid and g["by"] == cid]


def grudge(world: World, cid: str, pid: str, kind: str, what: str, item: str = "") -> None:
    world.commit(Event(type="grudged", character=cid, data={
        "person": pid, "kind": kind, "what": what, "item": item, "weight": WEIGHT[kind]}))


def ease(world: World, cid: str, pid: str, weight: int, kinds: tuple[str, ...] = (), item: str = "") -> int:
    """Make up for some of what they hold against you, oldest first. Returns how much was made up."""
    done = 0
    for g in list(held(world, cid, pid)):
        if done >= weight or (kinds and g["kind"] not in kinds) or (item and g["item"] != item):
            continue
        step = min(g["weight"], weight - done)
        world.commit(Event(type="eased", character=cid, data={"person": pid, "id": g["id"], "weight": step}))
        done += step
    if done:  # your name in the town mends along with it
        world.commit(Event(type="stood", character=cid,
                           data={"to": max(0, world.state.standing.get(cid, 0) - done), "news": ""}))
        if not held(world, cid, pid) and (cold := world.state.regard_of(pid, cid)) < 0:
            world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": -cold}))
    return done


def _outcome(world: World, cid: str, pid: str) -> str:
    name = world.state.things[pid].name
    if not held(world, cid, pid):
        return f"{name} holds nothing against you now."
    return f"{name} holds less against you, but has not forgotten."


def apologise(world: World, cid: str, pid: str) -> str:
    """Words make up for a little, once for each wrong."""
    mine = [e.name.lower() for i, e in world.state.things.items() if e.at == f"character:{cid}"]
    for g in held(world, cid, pid):
        if not g.get("sorry"):
            if kept := g["kind"] == "theft" and next((n for n in mine if n in g["what"].lower()), ""):
                return f"{world.state.things[pid].name} will not hear sorry while you still have the {kept}."
            world.commit(Event(type="apologised", character=cid, data={"id": g["id"]}))
            ease(world, cid, pid, 1)
            return _outcome(world, cid, pid)
    return f"{world.state.things[pid].name} has heard you say sorry already. Words will not do any more."


def gift(world: World, cid: str, pid: str, item: str, took: str, lifted: bool) -> list[str]:
    """What handing something over settles, beyond how they feel about it."""
    out = []
    source = world.state.parts.get(item, item)
    had = bool(held(world, cid, pid))
    if took == "returned":
        ease(world, cid, pid, 9, ("theft",), source)
    elif took == "wanted" and not lifted:
        ease(world, cid, pid, BY_BRIBE)
    for nid, need in world.module.needs.items():
        if pid in (need.who, *need.also) and need.gift == source and nid not in world.state.needs_met and not lifted:
            out += settle(world, cid, nid, thanks=need.also.get(pid, ""))
    if had and not out and took in ("returned", "wanted") and not lifted:
        out.append(_outcome(world, cid, pid))
    return out


# --- needs

def phase(world: World, nid: str) -> int:
    days = (world.state.minute - world.module.start_minute) // (24 * 60)
    phases = world.module.needs[nid].phases
    return max((i for i, p in enumerate(phases) if p.day <= days), default=0)


def open_needs(world: World) -> list[tuple[str, object]]:
    days = (world.state.minute - world.module.start_minute) // (24 * 60)
    return [(nid, n) for nid, n in world.module.needs.items()
            if nid not in world.state.needs_met and n.who not in world.state.gone and days >= n.phases[0].day
            and not _beyond(world, n)]


def _beyond(world: World, need) -> bool:
    """It cannot be filled any more: every way of doing it needs somebody who is gone."""
    ways = [c.present for stake, to in (need.stake or {}).items() for c in world.module.stakes[stake].changes if c.to == to]
    return bool(ways) and all(set(w) & set(world.state.gone) for w in ways)


def settle(world: World, cid: str, nid: str, how: str = "done", thanks: str = "") -> list[str]:
    """A need is filled. Returns what the player is told."""
    need = world.module.needs[nid]
    name = world.state.things[need.who].name
    given = [i for i in need.reward if not world.state.things[i].at.startswith("character:")]
    world.commit(Event(type="fulfilled", character=cid, data={"need": nid, "how": how, "reward": given}))
    world.commit(Event(type="regarded", character=cid, data={"person": need.who, "delta": 2}))
    for clue in need.tells:
        if clue not in world.state.characters[cid].clues:
            world.commit(Event(type="learned", character=cid, data={"clue": clue}))
    for stake, to in need.sets.items():
        world.commit(Event(type="changed", character=cid, data={"stake": stake, "to": to, "news": "", "gone": []}))
    ease(world, cid, need.who, BY_FAVOUR)
    paid = " and your ".join(world.state.things[i].name for i in given)
    actions.remember(world, cid, need.who, f"Thanks to {world.state.characters[cid].name} this is no longer a worry: "
                     f"{need.title}" + (f" You have just put your {paid} into their hands in return." if paid else ""))
    out = [thanks or need.thanks or f"{name} is grateful to you."]
    out += [f"{name} puts the {world.state.things[i].name} in your hands." for i in given]
    if how == "done":
        from . import leverage  # it builds on what is here
        out += leverage.due(world, cid, need.who)
    return out


def come_about(world: World, cid: str) -> list[str]:
    """Needs that something in the world has filled. A reward waits until you are with the one giving it."""
    out, here = [], world.state.characters[cid].place
    for nid, need in open_needs(world):
        done = need.stake and actions.holds(world, need.stake) or need.put and world.state.placed.get(need.put[0]) == ["on", need.put[1]]
        if done and (not need.reward or world.state.things[need.who].at == here):
            out += settle(world, cid, nid)
    return out


def unvoiced(world: World, pid: str) -> list[str]:
    """What troubles them that they could speak of, and have not yet."""
    return [nid for nid, need in open_needs(world) if need.who == pid and nid not in world.state.voiced
            and any(p.heard for p in need.phases[:phase(world, nid) + 1])]


def hear(world: World, cid: str, nid: str) -> None:
    """The player has been told of it: now it is in the journal."""
    if nid not in world.state.voiced:
        world.commit(Event(type="noted", character=cid, data={"need": nid, "phase": -1}))


def told(world: World, cid: str, pid: str, matter: str) -> list[str]:
    """They have been brought to believe something that answers their need, truly or not."""
    out = []
    for nid, need in open_needs(world):
        if need.who == pid and matter in need.matters:
            out += settle(world, cid, nid, "told")
            if not need.matters[matter]:
                lie(world, cid, to=pid, about=need.deny, need=nid)
    return out


def blamed(world: World, cid: str, pid: str, other: str) -> list[str]:
    """Persuaded that someone else did what they held against you."""
    weight = sum(g["weight"] for g in held(world, cid, pid))
    if not weight or other == pid:
        return []
    ease(world, cid, pid, weight)
    lie(world, cid, to=pid, about=other, weight=weight)
    return [_outcome(world, cid, pid)]


def lie(world: World, cid: str, to: str, about: str, need: str = "", weight: int = 0) -> None:
    world.commit(Event(type="lied", character=cid, data={
        "to": to, "about": about, "need": need, "weight": weight, "due": world.state.minute + FOUND_OUT_AFTER}))


def expose(world: World, cid: str) -> list[str]:
    """In time, whoever knows better is heard from."""
    out = []
    for lie_ in list(world.state.lies):
        if world.state.minute < lie_["due"] or lie_["by"] != cid:
            continue
        world.commit(Event(type="exposed", character=cid, data={"id": lie_["id"]}))
        to, about = lie_["to"], lie_["about"]
        if to in world.state.gone or (about and about in world.state.gone):
            continue
        name = world.state.things[to].name
        if lie_["need"]:
            world.commit(Event(type="unmet", character=cid, data={"need": lie_["need"]}))
        world.commit(Event(type="grudged", character=cid, data={
            "person": to, "kind": "lie", "what": "lied to them", "item": "",
            "weight": max(lie_["weight"], 0) + BARRED}))
        world.commit(Event(type="regarded", character=cid, data={"person": to, "delta": -2}))
        actions.remember(world, cid, to, f"You have found out that {world.state.characters[cid].name} lied to you.")
        if about in world.module.people:  # and they come and say so (D-086)
            text = f"{world.state.characters[cid].name} lied to {name}: what they said about {world.state.things[about].name} was not true."
            world.commit(Event(type="word_out", character=cid, data={"text": text, "holders": [about], "about": [to]}))
            if word := next((w for w in world.state.words if w.text == text and to not in w.heard), None):
                world.commit(Event(type="passed", character=cid, data={"id": word.id, "from": about, "to": to}))
        source = f" from {world.state.things[about].name}" if about else ""
        out.append(f"Word reaches you: {name} has heard the truth{source}, and knows you lied.")
    return out


# --- what can be seen and said

AT_ONCE = 2  # hints given in one turn: a full room is taken in a little at a time


def notice(world: World, cid: str) -> list[str]:
    """What plainly shows, here, that has not been remarked before. The rest keeps for the next turn."""
    from . import theory  # it builds on this
    out, here = [], world.state.characters[cid].place
    run = actions.attending(world, cid)
    hushed = theory.quiet(world, cid) or run and world.module.happenings[run["id"]].hushed
    for nid, need in ([] if hushed else [x for x in open_needs(world) if not accuse.turned(world, x[1].who)]):  # in a quiet scene they are not at any of it
        at = phase(world, nid)
        if world.state.things[need.who].at == here and world.state.noted.get(nid) != at:
            world.commit(Event(type="noted", character=cid, data={"need": nid, "phase": at}))
            out.append(need.phases[at].seen)
            if len(out) == AT_ONCE:
                break
    return out


EVERY = 4  # one reply in this many is given their habit and their trouble


def now_and_then(world: World, cid: str, pid: str) -> bool:
    return sum(s.source == cid for s in world.state.held(pid, "memory")) % EVERY == 0


def on_their_mind(world: World, cid: str, pid: str) -> str:
    """For a person's instructions: their trouble, and what they hold against the player."""
    lines = []
    person = world.module.people.get(pid)
    due = now_and_then(world, cid, pid)
    if due and person and person.habit:
        lines.append(f"A habit of yours, which may show this once: {person.habit}")
    untold = unvoiced(world, pid)  # asked how they are, they can always say it until they have
    for nid, need in open_needs(world):
        if not due and nid not in untold:
            continue
        said = next((p.heard for p in reversed(need.phases[:phase(world, nid) + 1]) if p.heard), "")
        if need.who == pid and said:
            lines.append(f"What troubles you just now: {said}. Bring it up in your own words when you are greeted or "
                         "asked how things are, without asking the other person to fix it." if nid in untold else
                         f"Still on your mind, and they have heard it from you already: {said}. Leave it unless they "
                         "ask about it or what they say bears on it.")
    name = world.state.characters[cid].name
    for nid, need in world.module.needs.items():
        given = [world.state.things[i].name for i in need.reward
                 if world.state.things[i].at.startswith("character:")] if need.who == pid else []
        if given:  # otherwise they go on as though they still had it
            lines.append(f"You have already handed {name} your {' and your '.join(given)}. They are no longer yours "
                         "to give, and you do not deny having given them.")
    for g in held(world, cid, pid):
        lines.append(f"You hold this against {name}: they {g['what']}. It has not been put right, and you do not "
                     "pretend otherwise. Do not ask for coin or payment, since none can be handed over: it is put right "
                     "only if they give back what they took, mend it, do you a favour, hand you something you value, "
                     "or say they are sorry.")
    return "".join(f"\n\n{line}" for line in lines)
