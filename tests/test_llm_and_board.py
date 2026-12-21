"""MockLLM behaviour and the task board DAG."""

import json

import pytest

from orchestrator.board import TaskBoard
from orchestrator.llm import MockLLM


async def test_mock_returns_scripted_then_default():
    llm = MockLLM().script("one", "two")
    assert (await llm.complete("a")).text == "one"
    assert (await llm.complete("b")).text == "two"
    assert (await llm.complete("c")).text == "[mock reply]"
    assert len(llm.calls) == 3


async def test_mock_parses_schema_replies():
    llm = MockLLM().script(json.dumps({"ok": True}))
    r = await llm.complete("x", schema={"type": "object"})
    assert r.parsed == {"ok": True}


def test_board_dependencies_gate_readiness():
    b = TaskBoard()
    b.add("contracts", "Write contracts", "architect")
    b.add("dice", "Build dice", "builder", depends_on=["contracts"])
    b.add("tests", "Gen tests", "test_gen", depends_on=["contracts"])

    assert [t.id for t in b.ready()] == ["contracts"]
    assert b.claim("contracts", "me")
    assert b.ready() == []  # running tasks are not ready, dependents still blocked
    b.complete("contracts", "ok", cost_usd=0.5)
    assert {t.id for t in b.ready()} == {"dice", "tests"}


def test_claim_is_exclusive():
    b = TaskBoard()
    b.add("t", "task", "builder")
    assert b.claim("t", "agent-1")
    assert not b.claim("t", "agent-2")
    assert b.get("t").owner == "agent-1"


def test_fail_with_retry_returns_to_pending_and_costs_accumulate():
    b = TaskBoard()
    b.add("t", "task", "builder")
    b.claim("t", "a")
    b.fail("t", "bad json", cost_usd=0.01, retry=True)
    assert b.get("t").status == "pending"
    b.claim("t", "a")
    b.fail("t", "gave up", cost_usd=0.02)
    t = b.get("t")
    assert t.status == "failed" and t.attempts == 2
    assert b.total_cost() == pytest.approx(0.03)
