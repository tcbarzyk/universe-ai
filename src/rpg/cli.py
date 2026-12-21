"""Terminal play (milestone 1: no AI).  ./play [world-name]"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path

from . import actions
from .module import load_module
from .save import World

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACK = ROOT / "packs" / "hollin_ford"
SAVES = ROOT / "saves"

HELP = """Commands:
  look (l)            where you are
  go <place>          travel (or just type the place name after 'go')
  examine <x> (x)     look closely at a person or thing
  take <thing> / drop <thing> / inventory (i)
  wait [minutes]      let time pass (default 60)
  help / quit         progress is saved automatically"""


def describe(scene: actions.Scene) -> str:
    out = [f"\n== {scene.place} ==  ({scene.time})", scene.description]
    if scene.people:
        out.append("Here: " + ", ".join(p.name for p in scene.people))
    if scene.crowd:
        out.append(scene.crowd)
    if scene.items:
        out.append("You notice: " + ", ".join(i.name for i in scene.items))
    out.append("Ways on: " + ", ".join(f"{e.name} ({e.minutes} min)" for e in scene.exits))
    return "\n".join(out)


def handle(world: World, cid: str, line: str) -> str | None:
    """Run one command and return the text to show. None means quit."""
    verb, _, rest = line.strip().partition(" ")
    verb = verb.lower()
    try:
        if verb in ("quit", "q", "exit"):
            return None
        if verb in ("", "help", "?"):
            return HELP
        if verb in ("look", "l"):
            return describe(actions.observe(world, cid))
        if verb == "go":
            actions.move(world, cid, rest)
            return describe(actions.observe(world, cid))
        if verb in ("examine", "x"):
            t = actions.examine(world, cid, rest)
            return f"{t.name}: {t.description}"
        if verb == "take":
            return f"You take the {actions.take(world, cid, rest).name}."
        if verb == "drop":
            return f"You put down the {actions.drop(world, cid, rest).name}."
        if verb in ("inventory", "i"):
            carried = actions.observe(world, cid).carried
            return "You carry: " + (", ".join(t.name for t in carried) or "nothing")
        if verb == "wait":
            if rest and not re.fullmatch(r"\d+", rest.strip()):
                return "Wait how many minutes? For example: wait 30"
            actions.wait(world, cid, int(rest) if rest else 60)
            return f"Time passes. It is now {actions.observe(world, cid).time}."
        return "I don't understand that yet (free text arrives in milestone 2). Type 'help'."
    except actions.ActionError as e:
        return str(e)


def run(name: str = "default", *, saves: Path = SAVES, pack: Path = DEFAULT_PACK,
        read: Callable[[str], str] = input, write: Callable[[str], None] = print) -> None:
    if not re.fullmatch(r"[\w-]+", name):
        write("World names may use letters, numbers, '-' and '_' only.")
        return
    path = saves / f"{name}.world"
    if path.exists():
        world = World.load(path)
    else:
        saves.mkdir(parents=True, exist_ok=True)
        world = World.create(path, load_module(pack))
        write(f"A new world: {world.module.name}. {world.module.intro}")

    try:
        chars = world.state.characters
        if chars:
            write("Characters in this world: " + ", ".join(c.name for c in chars.values()))
            who = read("Play which one? (name, or a new name) ").strip() or next(iter(chars.values())).name
        else:
            who = read("Your name? ").strip() or "Stranger"
        cid = next((i for i, c in chars.items() if c.name.lower() == who.lower()), None)
        cid = cid or actions.join(world, who)

        write(describe(actions.observe(world, cid)))
        write("\nType 'help' for commands.")
        while (out := handle(world, cid, read("\n> "))) is not None:
            write(out)
    except (EOFError, KeyboardInterrupt):
        write("")
    finally:
        world.close()
    write("Saved.")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "default")
