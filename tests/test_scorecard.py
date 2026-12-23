"""The scorecard itself needs a live model; that its moments can still be set up does not."""

import importlib.util
import tomllib
from pathlib import Path

from rpg.module import load_module

ROOT = Path(__file__).resolve().parents[1]


def test_every_moment_on_the_scorecard_can_be_set_up():
    spec = importlib.util.spec_from_file_location("scorecard", ROOT / "scripts" / "scorecard.py")
    card = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(card)
    for path in sorted((ROOT / "scripts" / "scorecard").glob("*.toml")):
        suite = tomllib.loads(path.read_text())
        module = load_module(ROOT / "packs" / suite["pack"])
        for case in suite["case"]:
            world, cid = card.set_up(module, case)
            assert world.state.characters[cid].place == case["at"], case["type"]
            assert case.get("need", "hat") in module.needs and case.get("clue", "tag") in module.clues
