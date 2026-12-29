"""Stirring people into doing something about what they want. Code decides whether, which way and when.

What stirs someone is one of a short list of things that have happened in the world, so nobody acts on a whim a model
made up. The dice are seeded by the game and the outcome is stored in the event, so a save replays exactly and two
games of one town need not.
"""

from __future__ import annotations

import random

from . import actions
from .module import Move
from .save import World
from .world import Event


def _dice(world: World, key: str) -> random.Random:
    return random.Random(f"{world.state.seed}:{key}")


def _triggered(world: World, move: Move, stir: str) -> bool:
    s, m = world.state, world.module
    kind, _, what = stir.partition(":")
    if kind == "missing":  # no longer where it was left
        return what in s.things and s.things[what].at != m.items[what].place
    if kind == "arrives":
        here = s.things[move.who].at
        if what == "player":
            return bool(here) and any(c.place == here for c in s.characters.values())
        return bool(here) and s.things[what].at == here
    if kind == "suspects":  # sure enough of it to act
        from . import suspicion  # it builds on what is here
        mine = suspicion.top(world, move.who)
        return bool(mine) and mine[0] == what and mine[1] >= suspicion.ACTS
    if kind == "after":
        return s.minute - m.start_minute >= int(what)
    return bool(move.when)  # "state": `when` is checked with the rest


def _open(world: World, key: str) -> bool:
    """Not already chosen or done, and nothing else under the same want is."""
    s, move = world.state, world.module.moves[key]
    taken = [k for k, other in world.module.moves.items()
             if k == key or move.want and other.want == move.want]
    return (move.who not in s.gone and not _overtaken(world, move)
            and not any(k in s.pending or k in s.made for k in taken))


def _overtaken(world: World, move: Move) -> bool:
    """What they would do it for is already settled, or what they would do it with is no longer there to be had."""
    nid = move.meets_want
    if not nid:
        return False
    need = world.module.needs[nid]
    return nid in world.state.needs_met or bool(
        need.gift and world.state.things[need.gift].at != world.module.items[need.gift].place)


def resolve(world: World, cid: str, key: str) -> None:
    move = world.module.moves[key]
    delay = move.delay + _dice(world, key).randint(0, move.spread)
    from . import agency  # it builds on this
    world.commit(Event(type="resolves", character=cid, data={
        "move": key, "due": world.state.minute + delay, "now": agency.free_at(world, move.who, world.state.minute)
        == world.state.minute}))


def pick(world: World, keys: list[str]) -> list[str]:
    """One for each want, chosen by this game's dice."""
    by_want: dict[str, list[str]] = {}
    for key in keys:
        if _open(world, key):
            by_want.setdefault(world.module.moves[key].want or key, []).append(key)
    return [_dice(world, want).choice(sorted(found)) for want, found in sorted(by_want.items())]


def stir_world(world: World) -> None:
    """Whatever has happened may have set somebody off."""
    if world.state.ending is not None or not world.state.characters:
        return
    stirred = [k for k, mv in world.module.moves.items()
               if actions.holds(world, mv.when) and any(_triggered(world, mv, x) for x in mv.stirs)]
    for key in pick(world, stirred):
        resolve(world, next(iter(world.state.characters)), key)


def _abed(world: World, pid: str) -> bool:
    """Asleep where they are, or supposed to be: nobody sees them get up and go."""
    block = world.module.block_at(pid, world.state.minute)
    return bool(block and block.state == "asleep" and block.place == world.state.things[pid].at)


def lot(world: World, key: str) -> str:
    """Whom the lot falls on, or "". Whoever is locked in, or gone, is out of it; and nobody is killed at the player's side."""
    move = world.module.moves[key]
    near = {c.place for c in world.state.characters.values()} if move.kills else set()
    awake = {p for p in move.draws if not _abed(world, p)}
    able = sorted(p for p in move.draws if p not in world.state.gone and not actions.confined(world, p)
                  and not (world.state.things[p].at in near and p in awake))
    able = [p for p in able if not move.spares or world.state.stakes[move.spares][0] != p]
    dice = _dice(world, f"draw:{key}")
    if not able:
        return ""
    if move.hunts:
        from . import suspicion  # it builds on what is here
        dice.shuffle(able)  # between two who are as close, either
        close = sorted((p for p in able if suspicion.score(world, p, move.who) > 0), key=lambda p: -suspicion.score(world, p, move.who))
        if close:
            return close[1] if len(close) > 1 and dice.random() < 1 / 3 else close[0]
    return dice.choice(able)


def not_yet(world: World, key: str, due: int) -> bool:
    """They are waiting for a better moment, and have patience left."""
    move = world.module.moves[key]
    if not move.moment or world.state.minute >= due + move.patience:
        return False
    theirs = world.state.things[move.who].at if move.who and not _abed(world, move.who) else move.at
    watched = any(c.place in (move.at, theirs) for c in world.state.characters.values())
    return watched if move.moment == "unwatched" else not watched
