"""Replay one scripted playthrough on a model lane and print the transcript.

    PLAY_LANE=haiku ANTHROPIC_API_KEY=... uv run python scripts/compare.py haiku
    uv run python scripts/compare.py local_big

Runs in a scratch save directory. Prints the transcript, then the cost from the events log."""
import asyncio, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from orchestrator.config import Config  # noqa: E402
from orchestrator.router import Router  # noqa: E402
from rpg import actions  # noqa: E402
from rpg.module import load_module  # noqa: E402
from rpg.save import World  # noqa: E402
from rpg.turn import play_turn  # noqa: E402

SCRIPT = ["look around", "go to the camp", "say to rooke: where could I get a weapon? I want to defend myself",
          "go to the smithy", "say to the smith: I need a knife. Can I work for it?", "I accept the offer",
          "say to the smith: is there an armorer in town?", "go to the old watchtower", "go to the mill",
          "go to the tower", "climb the stair to the top", "search the stone seat", "take a branch from the ground",
          "say to wat: have you seen anything odd at the mill?"]


async def main(lane: str) -> None:
    cfg = Config.load(ROOT / "orchestrator.toml")
    cfg.roles.update({r: [lane] for r in ("interpreter", "narrator", "npc", "judge")})
    router = Router(cfg)
    c = lambda role: router.client(router.lane_for(role, 1))
    world = World.create(Path(tempfile.mkdtemp()) / "cmp.world", load_module(ROOT / "packs" / "hollin_ford"))
    cid = actions.join(world, "Joe", ["silver_tongue", "herbwise"])
    for text in SCRIPT:
        print(f"\n> {text}")
        async for e in play_turn(world, cid, interpreter=c("interpreter"), narrator=c("narrator"),
                                 speaker=c("npc"), text=text):
            for k, v in e.items():
                print(("\n[" + v + "] ") if k == "speaker" else ("NOTICE: " + v + "\n") if k == "notice" else v, end="")
    print("\n\nLEADS:", [(l["name"], len(l["notes"])) for l in actions.leads(world, cid)])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "local_big"))
