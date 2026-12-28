"""A formal charge (D-069). Only this decides a case: talk and persuasion never convict anyone.

The town says what a case needs, in parts (how it was done, that it was them). Each part is met by one proof, or by
a pair of pointers the town says add up. Nothing is scored, so a pile of weak pieces never makes a strong one."""

from __future__ import annotations

import re
from itertools import combinations

from orchestrator.llm import LLMClient

from . import actions, catching
from .save import World
from .world import Event

PIECES = 4  # how much can be brought to one accusation
EVERYDAY = {"stole": "stole something", "lied": "lied to us", "broke": "broke something"}  # no town case needed


def charges(world: World, cid: str) -> dict[str, str]:
    """What can be accused of. A town's own charge is offered once something bearing on it has been found."""
    known = set(world.state.characters[cid].clues)
    out = {}
    for case in world.module.cases:
        if known & {k for part in case.parts.values() for k in part.evidence()}:
            out[case.charge] = world.module.charges[case.charge]
    return {**out, **EVERYDAY}


def decides(world: World, stake: str, to: str) -> bool:
    """Is this outcome one that only an accusation brings about?"""
    return world.module.rules.confront and any(c.stake == stake and c.to == to for c in world.module.cases)


def _case(world: World, charge: str, who: str):
    return next((c for c in world.module.cases if c.charge == charge and c.who == who), None)


def _outcomes(world: World, case) -> list:
    return [c for c in world.module.stakes[case.stake].changes if c.to == case.to]


def _missing(world: World, case, brought: set[str], name: str, listener: str) -> list[str]:
    """What to tell somebody whose case falls short: the part that is not shown, never which piece would do."""
    short, shown = [], []
    for part in case.parts.values():
        label = part.label.replace("{who}", name)
        if part.met(brought):
            shown.append(label)
        elif brought & set(part.evidence()):
            short.append(f"It makes {listener} wonder {label}. It is not enough.")
        else:
            short.append(f"It does not show {label}.")
    return [*(f"That shows {x}." for x in shown), *short]


def judge(world: World, cid: str, listener: str, who: str, charge: str, keys: list[str]) -> dict:
    """What comes of it, before anything is done. `holds` names the outcome; otherwise `notices` says why not."""
    clues = world.state.characters[cid].clues
    brought = {k for k in keys[:PIECES] if k in clues}
    name, hearer = world.state.things[who].name, world.state.things[listener].name
    case = _case(world, charge, who)
    if not brought:
        return {"notices": [f"You have shown {hearer} nothing."], "empty": True}
    if not case:
        if charge == "lied" and any(world.module.clues[k].source == who for k in world.state.characters[cid].caught):
            return {"notices": [f"You have caught {name} in a lie already. A lie settles nothing by itself: accuse them of what it hides."]}
        if charge == "lied":
            return {"notices": [f"What you have shown does not go against anything {name} has told you."]}
        return {"notices": ["Nothing you have shows that."]}
    if actions.stake_state(world, case.stake) != world.module.stakes[case.stake].initial:
        return {"notices": ["That is settled already."], "settled": True}
    if short := [p for p in case.parts.values() if not p.met(brought)]:
        return {"notices": _missing(world, case, brought, name, hearer), "short": len(short)}
    for outcome in _outcomes(world, case):
        if listener in outcome.present:
            return {"notices": [], "holds": outcome, "stake": case.stake}
    able = sorted({world.state.things[p].name for c in _outcomes(world, case) for p in c.present})
    return {"notices": [f"{hearer} can do nothing about it. Somebody who can is {' or '.join(able)}."], "settled": True}


def _caught_lying(world: World, cid: str, who: str, keys: list[str]) -> tuple[str, str] | None:
    """(what they told the player that is not true, the piece brought that shows it)."""
    clues, known = world.module.clues, world.state.characters[cid].clues
    return next(((lie, key) for lie, truths in catching.standing(world, cid, who).items() for key in keys[:PIECES]
                 if key in known and any(key in clues[t].breaks and actions.holds(world, clues[t].when) for t in truths)), None)


def _lied(world: World, cid: str, listener: str, who: str, lie: str, key: str, head: str) -> tuple[list[str], str, str]:
    """A lie shown for one. In the room, they have to answer it, as if it had been put to them; behind their back, it
    only counts against them with whoever hears it, and they can still be caught in it."""
    from . import confront, suspicion  # they build on what is here
    clues, name = world.module.clues, world.state.things[who].name
    near = [p.id for p in actions.observe(world, cid).people if p.id in world.module.people]
    if who in near:
        notices, said, _ = confront.put(world, cid, who, key)
        actions.overhear(world, cid, [(who, f"{name} said", said)], but=(who,), weighty=True)
        if world.state.running:
            actions.record(world, f'{name} was caught out and said: "{said}"')
        return [head, *notices], f'{name}: "{said}"', ""
    actions.remember(world, cid, listener, f"{world.state.characters[cid].name} showed you that {name} lied. {clues[lie].text} "
                     f"Against that: {clues[key].text}")
    return ([head, f"That shows it. {clues[lie].text} That does not fit with this: {clues[key].text}",
             *suspicion.caught(world, cid, who, lie, near)], "",
            f"that they see {name} has told a lie. It does not say what the lie hides, and you do not act on it yet")


def make(world: World, cid: str, listener: str, who: str, charge: str, keys: list[str]) -> tuple[list[str], str, str]:
    """(what the game says, what happens in the town's words, what the listener is to show)."""
    title = world.module.charges.get(charge) or EVERYDAY.get(charge)
    name, hearer = world.state.things[who].name, world.state.things[listener].name
    head = f"You tell {hearer} that {name} {title}." if who != listener else f"You tell {name} to their face that they {re.sub(r'^was ', 'were ', title)}."
    if charge == "lied" and (lie := _caught_lying(world, cid, who, keys)):
        return _lied(world, cid, listener, who, *lie, head)
    got = judge(world, cid, listener, who, charge, keys)
    if outcome := got.get("holds"):
        if outcome.confirm and f"deed:{outcome.deed}" not in world.state.warned_of:  # it cannot be taken back, so it is asked first
            step = {"action": "accuse", "target": listener, "who": who, "charge": charge, "with": keys, "words": "yes"}
            world.commit(Event(type="cautioned", character=cid, data={"item": f"deed:{outcome.deed}", "step": step}))
            return [f"Your case holds. {outcome.confirm} Go ahead? (y/n)"], "", ""
        world.commit(Event(type="changed", character=cid, data={
            "stake": got["stake"], "to": outcome.to, "news": outcome.news, "gone": outcome.gone,
            "shut_in": outcome.shut_in}))
        return [head], outcome.done, ""
    said = f"{who}:{charge}"
    again = f"{listener}:accuse:{said}" in world.state.characters[cid].confronted
    world.commit(Event(type="confronted", character=cid, data={"person": listener, "evidence": f"accuse:{said}"}))
    if not again and not got.get("settled"):  # once: saying it over costs no more
        if not (case := _case(world, charge, who)) or got.get("empty") or got.get("short", 0) == len(case.parts):
            world.commit(Event(type="regarded", character=cid, data={"person": who, "delta": -1}))
            if got.get("empty") and listener != who:
                world.commit(Event(type="regarded", character=cid, data={"person": listener, "delta": -1}))
        from . import suspicion  # it builds on what is here
        near = [p.id for p in actions.observe(world, cid).people if p.id in world.module.people]
        for pid in near:
            if got.get("empty"):
                suspicion.take_up(world, pid, f"slander:{said}", suspicion.PLAYER, 2, f"{world.state.characters[cid].name} accused {name} and had nothing at all to show for it.")
        got["notices"] += suspicion.shown(world, cid, keys, near)
    player = world.state.characters[cid].name
    actions.remember(world, cid, listener, f"{player} accused {name} to you: {name} {title}. It was not proved.")
    if who != listener:
        actions.remember(world, cid, who, f"You have heard that {player} accused you to {hearer}: that you {title}.")
    show = ("that the case is not made out. You do not act on it, and you promise nothing"
            + (". It is you who are accused" if who == listener else ""))
    return [head, *got["notices"]], "", show


async def told(world: World, cid: str, listener: str, who: str, charge: str, keys: list[str], model: LLMClient):
    """The whole moment, as events for the page."""
    from . import confront, writer  # they build on what this is used by
    before = set(world.state.characters[cid].clues)
    if who not in world.module.people or listener not in world.module.people \
            or not (charge in EVERYDAY or charge in world.module.charges):
        yield {"notice": "Say who did it, and what they did."}
        return
    notices, done, show = make(world, cid, listener, who, charge, keys)
    for note in notices:
        yield {"notice": note}
    if done:
        yield {"t": done}
        if truth := confront.owned_up(world, cid, before):
            async for event in confront.react(world, cid, who, truth, model, first=listener):
                yield event
    if not show:
        return
    text = notices[0]
    prompt = writer.brief(world, cid, text, [], [], listener, [f"shows this outcome: {show}"])
    try:
        manner, said = await writer.voice_result(world, cid, listener, prompt, model)
    except Exception:  # the game has said what came of it: only how they sound is lost
        return
    if manner:
        yield {"t": manner + "\n\n"}
    if world.state.running:
        actions.record(world, f"{world.state.characters[cid].name}, to {world.state.things[listener].name}: {' '.join(notices)}")
    for pid, line in said.items():
        if world.state.running:
            actions.record(world, f'{world.state.things[pid].name} said: "{line}"')
        if pid == listener:
            actions.remember(world, cid, pid, f'You answered: "{line}"', f"({' '.join(notices)})", line)
        actions.overhear(world, cid, [(pid, f"{world.state.things[pid].name} said", line)], but=(pid,))
        yield {"t": f'{world.state.things[pid].name}: "{line}"\n\n'}


def provable(cases: list) -> list[str]:
    """Town checking: every case must be one that can be made with what can be brought."""
    out = []
    for case in cases:
        pool = sorted({k for part in case.parts.values() for k in part.evidence()})
        if not any(all(p.met(set(c)) for p in case.parts.values()) for n in range(1, PIECES + 1)
                   for c in combinations(pool, n)):
            out.append(f"{case.who} ({case.charge}) cannot be proved with {PIECES} pieces")
    return out
