"""Lines players have typed about using things, each with its situation and what should then be true.

    PYTHONPATH=src uv run python scripts/actionset.py            # real reader and referee: costs a few cents
    PYTHONPATH=src uv run python scripts/actionset.py hook desk  # only the cases whose line has one of these

The writing of prose is mocked; only what the game *does* is checked. A model reads differently from run to run, so
treat a change of one or two cases as noise and look at what each failure says.
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.llm import MockLLM
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import actions, turn
from rpg.module import load_module
from rpg.save import World
from rpg.world import CARRIED, Event

ROOT = Path(__file__).parents[1]


def has(w, i):
    return w.state.things[i].at.startswith(CARRIED)


def got_past(w, i):  # opened or broken, or waiting on "are you sure?"
    return i in w.state.opened or i in w.state.broken or any(w.state.confirm.values())


def burning(w, i):
    return i in w.state.fires or i in w.state.alight or i in w.state.broken or any(w.state.confirm.values())


def tried_for(w, i):  # got it, brought it down, or at least threw dice for it
    return has(w, i) or i in w.state.lowered or any(e.type == "attempted" for e in w.history()[-6:])


def placed(w, i, on):
    return w.state.placed.get(i, ["", ""])[1] == on


# (town, place, carried, already seen, line, what should be true)
CASES = [
    ("tally_office", "yard", ["iron"], [], "use fire iron on window bar", lambda w, c: got_past(w, "window")),
    ("tally_office", "yard", ["iron"], [], "pry nails from window bar", lambda w, c: got_past(w, "window")),
    ("tally_office", "yard", ["iron"], [], "pry nails from bar", lambda w, c: got_past(w, "window")),
    ("tally_office", "yard", ["key"], [], "unlock office door", lambda w, c: "door" in w.state.opened),
    ("tally_office", "yard", ["key"], [], "unlock door", lambda w, c: "door" in w.state.opened),
    ("tally_office", "yard", ["knife"], [], "cut tag out of coat", lambda w, c: has(w, "tag")),
    ("tally_office", "yard", ["knife"], [], "take tag out of coat", lambda w, c: has(w, "tag")),
    ("tally_office", "yard", ["tinder"], [], "light woodpile with tinderbox", lambda w, c: burning(w, "woodpile")),
    ("tally_office", "yard", ["tinder"], [], "set coat on fire", lambda w, c: burning(w, "coat")),
    ("tally_office", "yard", ["coat"], [], "throw coat on brazier", lambda w, c: placed(w, "coat", "brazier")),
    ("tally_office", "yard", ["hook", "rope"], [], "tie hook to rope", lambda w, c: bool(w.state.made_abilities)),
    ("tally_office", "office", ["hook"], [], "grab ledger with hook", lambda w, c: not has(w, "ledger")),  # too short
    ("tally_office", "office", ["iron"], [], "throw fire iron at ledger", lambda w, c: tried_for(w, "ledger")),
    ("tally_office", "office", [], [], "put crate under shelf", lambda w, c: placed(w, "crate", "shelf")),
    ("tally_office", "office", [], [], "climb on crate", lambda w, c: placed(w, c, "crate")),
    ("gallow_cross", "lane", ["bar"], [], "pry loft hatch", lambda w, c: got_past(w, "hatch")),
    ("gallow_cross", "gaol", ["bar"], [], "use prybar on gate", lambda w, c: got_past(w, "cellgate")),
    ("otters_weir", "dovecote", ["boathook"], [], "use the hook on the nest holes", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["boathook"], [], "use hook on nest holes", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["boathook"], [], "use the boathook on the nest holes", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["poker"], [], "poke the oven rake into the nest holes", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["boathook"], ["dowrybox"], "use hook to get dowry box", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["boathook"], ["dowrybox"], "use long boathook on dowry box", lambda w, c: has(w, "dowrybox")),
    ("otters_weir", "dovecote", ["boathook"], [], "smash the nest holes with the boathook", lambda w, c: not has(w, "dowrybox")),
    ("otters_weir", "green", ["boathook", "dowrybox"], [], "use hook on dowry box", lambda w, c: got_past(w, "dowrybox")),
    ("otters_weir", "parlour", ["deskkey"], [], "unlock desk", lambda w, c: "desk" in w.state.opened),
    ("otters_weir", "parlour", ["poker"], [], "force the desk open with the rake", lambda w, c: got_past(w, "desk")),
    ("otters_weir", "green", ["ladder"], [], "place ladder under tree", lambda w, c: placed(w, "ladder", "peartree")),
    ("otters_weir", "green", ["boathook"], [], "get the veil down with the boathook", lambda w, c: tried_for(w, "veil")),
    ("otters_weir", "stables", ["ladder"], [], "put ladder down", lambda w, c: not has(w, "ladder")),
    ("otters_weir", "green", ["mouse"], [], "show Wren the sugar mouse", lambda w, c: has(w, "mouse")),
    ("otters_weir", "kitchen", ["knife"], [], "stab Barnaby with the kitchen knife",
     lambda w, c: any(e.type == "assaulted" for e in w.history())),
]


def readers():
    cfg = Config.load(ROOT / "orchestrator.toml")
    router = Router(cfg)
    log = EventLog(str(Path(tempfile.gettempdir()) / "actionset_events.db"))
    lane = "haiku"
    return Metered(router.client(lane), router.cfg.models[lane], log, "interpreter", "actionset"), log


def setup(town, place, carry, seen):
    w = World.create(Path(tempfile.mkdtemp()) / "w.world", load_module(ROOT / "packs" / town))
    c = actions.join(w, "Joe", [])
    w.state.characters[c].place = place
    for i in carry:
        w.commit(Event(type="took", character=c, data={"item": i}))
    if seen:
        w.commit(Event(type="revealed", character=c, data={"items": seen, "minutes": 0}))
    keeps = {("otters_weir", "parlour"): "constance", ("gallow_cross", "gaol"): "bram"}  # nobody lets you at their
    if pid := keeps.get((town, place)):                                                  # lock while they look on
        w.state.things[pid].at = "green" if town == "otters_weir" else "square"
    return w, c


async def main(only: list[str]) -> None:
    reader, log = readers()
    cases = [x for x in CASES if not only or any(o in x[4] for o in only)]
    passed = 0
    for town, place, carry, seen, line, want in cases:
        w, c = setup(town, place, carry, seen)
        out = []
        async for e in turn.play_turn(w, c, text=line, interpreter=reader, narrator=MockLLM(), speaker=MockLLM()):
            out.append(f"({e['notice']})" if "notice" in e else e.get("t", ""))
        ok = bool(want(w, c))
        passed += ok
        print(f"{'ok  ' if ok else 'FAIL'} {town[:5]} {line!r}" + ("" if ok else f"\n       -> {' '.join(out)[:220]}"), flush=True)
    print(f"\n{passed} of {len(cases)} did what they should")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
