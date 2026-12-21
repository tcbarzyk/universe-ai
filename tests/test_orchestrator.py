"""Config, ledger, router and runner behaviour. No live models."""

import asyncio
import json

import pytest

from orchestrator.board import TaskBoard
from orchestrator.config import Config
from orchestrator.ledger import BudgetExceeded, Ledger
from orchestrator.llm import LLMResponse, MockLLM
from orchestrator.router import Router
from orchestrator.runner import Runner


def cfg(**over) -> Config:
    d = {
        "budget": {"max_usd": over.pop("max_usd", 1.0)},
        "run": {"concurrency": over.pop("concurrency", 2), "max_attempts": over.pop("max_attempts", 3),
                "max_tokens": 100},
        "models": {
            "cheap": {"provider": "ollama", "model": "m1"},
            "pricey": {"provider": "ollama", "model": "m2", "price_in": 1000.0, "price_out": 1000.0},
        },
        "roles": {"worker": ["cheap", "pricey"], "solo": ["cheap"]},
    }
    return Config.from_dict(d)


def make(c: Config, clients: dict, validate=None):
    board = TaskBoard()
    ledger = Ledger(c.max_usd, {n: (m.price_in, m.price_out) for n, m in c.models.items()})
    kw = {"validate": validate} if validate else {}
    runner = Runner(board, Router(c, clients), ledger, c, log=lambda _m: None, **kw)
    return board, ledger, runner


# --- config / ledger / router ------------------------------------------------

def test_config_rejects_unknown_lane():
    with pytest.raises(ValueError, match="unknown model"):
        Config.from_dict({"models": {}, "roles": {"x": ["ghost"]}})


def test_ledger_cost_and_cap():
    led = Ledger(1.0, {"p": (1000.0, 1000.0)})  # $0.001 per token
    assert led.cost("p", 100, 100) == pytest.approx(0.2)
    led.reserve(0.6)
    with pytest.raises(BudgetExceeded):
        led.reserve(0.5)  # 0.6 in flight + 0.5 > 1.0
    led.settle(0.6, "t", "p", 100, 100)
    assert led.spent == pytest.approx(0.2) and led.reserved == pytest.approx(0)
    led.reserve(0.8)  # fits now


def test_free_lane_works_with_zero_budget():
    led = Ledger(0.0, {})
    led.reserve(led.estimate("local", "x" * 400, 1000))  # costs 0, must not raise


def test_router_escalates_and_clamps():
    r = Router(cfg(), {})
    assert [r.lane_for("worker", a) for a in (0, 1, 5)] == ["cheap", "pricey", "pricey"]
    with pytest.raises(KeyError):
        r.lane_for("nope", 0)


# --- runner ------------------------------------------------------------------

async def test_runs_dag_in_dependency_order():
    c = cfg()
    cheap = MockLLM()
    board, _, runner = make(c, {"cheap": cheap, "pricey": MockLLM()})
    board.add("a", "A", "solo", prompt="first")
    board.add("b", "B", "solo", depends_on=["a"], prompt="second")
    s = await runner.run()
    assert (s.done, s.failed, s.pending) == (2, 0, 0)
    prompts = [call["prompt"] for call in cheap.calls]
    assert prompts[0] == "first" and prompts[1].endswith("second")  # order respected; 2nd also gets upstream output


async def test_dependent_task_receives_upstream_output():
    c = cfg()
    cheap = MockLLM().script("Gilded Stag, Rusty Anchor", "described")
    board, _, runner = make(c, {"cheap": cheap, "pricey": MockLLM()})
    board.add("names", "Names", "solo", prompt="list names")
    board.add("desc", "Describe", "solo", depends_on=["names"], prompt="describe each")
    await runner.run()
    second = cheap.calls[1]["prompt"]
    assert "Gilded Stag, Rusty Anchor" in second and "describe each" in second
    assert cheap.calls[0]["prompt"] == "list names"  # no prerequisites -> prompt unchanged


async def test_failed_validation_retries_on_stronger_lane():
    c = cfg()
    cheap, pricey = MockLLM().script("bad"), MockLLM().script("good")
    board, _, runner = make(c, {"cheap": cheap, "pricey": pricey},
                            validate=lambda t, r: None if r.text == "good" else "not good")
    board.add("t", "T", "worker", prompt="x")
    s = await runner.run()
    assert s.done == 1
    assert len(cheap.calls) == 1 and len(pricey.calls) == 1
    assert board.get("t").attempts == 2


async def test_gives_up_after_max_attempts():
    c = cfg(max_attempts=2)
    cheap, pricey = MockLLM(default="bad"), MockLLM(default="bad")
    board, _, runner = make(c, {"cheap": cheap, "pricey": pricey}, validate=lambda t, r: "nope")
    board.add("t", "T", "worker", prompt="x")
    s = await runner.run()
    assert s.failed == 1 and board.get("t").attempts == 2


async def test_client_exception_is_a_retryable_failure():
    class Boom:
        async def complete(self, *a, **k):
            raise ConnectionError("ollama down")

    c = cfg(max_attempts=2)
    board, _, runner = make(c, {"cheap": Boom(), "pricey": MockLLM()})
    board.add("t", "T", "worker", prompt="x")
    s = await runner.run()
    assert s.done == 1  # second attempt escalated to the working lane


async def test_budget_cap_stops_run_and_leaves_tasks_pending():
    c = cfg(max_usd=0.0001, concurrency=1)  # pricey lane estimate far exceeds this
    board, ledger, runner = make(c, {"cheap": MockLLM(), "pricey": MockLLM()},
                                 validate=lambda t, r: "force escalation to pricey")
    board.add("t1", "T1", "worker", prompt="x")
    board.add("t2", "T2", "worker", prompt="y")
    s = await runner.run()
    assert s.stopped == "budget"
    assert s.pending >= 1 and ledger.spent <= c.max_usd
    # released tasks are retryable later: attempts must not be burned by the budget stop
    assert all(t.attempts <= 1 for t in board.all() if t.status == "pending")


async def test_concurrency_cap_is_respected():
    live = peak = 0

    class Slow:
        async def complete(self, prompt, **k):
            nonlocal live, peak
            live += 1
            peak = max(peak, live)
            await asyncio.sleep(0.02)
            live -= 1
            return LLMResponse(text="ok")

    c = cfg(concurrency=3)
    board, _, runner = make(c, {"cheap": Slow(), "pricey": Slow()})
    for i in range(10):
        board.add(f"t{i}", "T", "solo", prompt="x")
    s = await runner.run()
    assert s.done == 10 and peak == 3


async def test_structured_output_required_when_schema_given():
    c = cfg()
    cheap = MockLLM().script(json.dumps({"ok": 1}))
    board, _, runner = make(c, {"cheap": cheap, "pricey": MockLLM()})
    board.add("t", "T", "solo", prompt="x", schema={"type": "object"})
    s = await runner.run()
    assert s.done == 1 and cheap.calls[0]["schema"] == {"type": "object"}


def test_dry_run_plans_without_calling_models():
    c = cfg()
    cheap = MockLLM()
    board, _, runner = make(c, {"cheap": cheap, "pricey": MockLLM()})
    board.add("a", "A", "worker", prompt="hello")
    board.add("b", "B", "solo", prompt="hi")
    plan = runner.plan()
    assert [(p.task_id, p.lane) for p in plan] == [("a", "cheap"), ("b", "cheap")]
    assert cheap.calls == []
