"""Start a game a few minutes before harvest night, with the beacon lit, to try the last scene.

    uv run python scripts/finale.py [name]      then open that world on the play page"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rpg import actions  # noqa: E402
from rpg.module import load_module  # noqa: E402
from rpg.save import World  # noqa: E402
from rpg.world import Event  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else "finale"
path = Path(os.environ.get("PLAY_SAVES", ROOT / "saves")) / f"{name}.world"
if path.exists():
    sys.exit(f"{path} already exists; pick another name.")
path.parent.mkdir(parents=True, exist_ok=True)
world = World.create(path, load_module(ROOT / "packs" / "hollin_ford"))
cid = actions.join(world, "Tester")
for clue in ("straw", "shutin", "sacks", "unpaid", "threemen"):
    actions.learn(world, cid, clue)
# Set up directly, skipping the eight days: the time, the beacon, and where the player stands.
due = 7 * 24 * 60 + 17 * 60 + 58
world.commit(Event(type="waited", character=cid, data={"minutes": due - world.state.minute}))
world.commit(Event(type="changed", character=cid, data={"stake": "beacon", "to": "lit"}))
world.commit(Event(type="moved", character=cid, data={"to": "market", "minutes": 0, "via": [], "crossed": []}))
world.close()
print(f"Made {path}. Open the world '{name}' and type: wait")
