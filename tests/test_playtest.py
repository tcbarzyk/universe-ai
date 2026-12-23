import importlib.util
import json
from pathlib import Path

from orchestrator.llm import MockLLM
from rpg.module import load_module

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("playtest", ROOT / "scripts" / "playtest.py")
playtest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(playtest)


async def test_a_model_player_takes_turns_and_leaves_a_transcript(tmp_path):
    fakes = {"player": MockLLM(default=json.dumps({"say": "go to the market"})),
             "interpreter": MockLLM(default=json.dumps({"actions": [{"action": "move", "target": "market"}]}))}
    record = await playtest.play("explorer", 2, tmp_path, load_module(ROOT / "packs" / "hollin_ford"),
                                 lambda role, who: fakes.get(role, MockLLM(default="Aye.")), lambda: 0.0, 1.0)
    assert len(record) == 2 and not record[0]["error"]
    assert "> go to the market" in (tmp_path / "explorer.txt").read_text()
    assert playtest.signs([{"typed": "x", "shown": "(You can't do that here.)", "error": ""}])


async def test_the_spending_cap_stops_the_run(tmp_path):
    record = await playtest.play("helper", 5, tmp_path, load_module(ROOT / "packs" / "hollin_ford"),
                                 lambda role, who: MockLLM(), lambda: 2.0, 1.0)
    assert record == []


def test_every_persona_can_be_created():
    traits = load_module(ROOT / "packs" / "hollin_ford").traits
    for name, (picked, _) in playtest.PERSONAS.items():
        assert set(picked) <= set(traits), name
