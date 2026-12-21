"""Event log, run control, master-chat actions and the dashboard API. MockLLM only."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from controlroom.app import create_app
from controlroom.brain import Brain
from controlroom import master
from controlroom.runs import RunManager
from controlroom.store import Store
from orchestrator.board import TaskBoard
from orchestrator.config import Config
from orchestrator.events import PREVIEW, EventLog
from orchestrator.ledger import Ledger
from orchestrator.llm import LLMResponse, MockLLM
from orchestrator.router import Router
from orchestrator.runner import Runner

CFG = {
    "run": {"concurrency": 1, "max_attempts": 2, "max_tokens": 50},
    "models": {"chat": {"provider": "ollama", "model": "chat-model"},
               "w": {"provider": "ollama", "model": "worker-model"}},
    "roles": {"designer": ["chat"], "master": ["chat"], "worker": ["w"]},
}


def cfg() -> Config:
    return Config.from_dict(json.loads(json.dumps(CFG)))


# --- event log ---------------------------------------------------------------

def test_event_log_since_and_truncation():
    ev = EventLog()
    ids = [ev.log("call", task_id=f"t{i}", prompt="p" * (PREVIEW + 50), output="ok") for i in range(5)]
    assert [e["id"] for e in ev.recent(limit=3)] == ids[2:]  # latest 3, oldest first
    assert [e["id"] for e in ev.recent(since_id=ids[2])] == ids[3:]
    assert ev.recent(limit=1)[0]["prompt"].endswith("…")
    assert len(ev.get(ids[0])["prompt"]) == PREVIEW + 50  # full on demand
    assert ev.get(9999) is None


# --- board additions ---------------------------------------------------------

def test_board_retry_and_crash_recovery():
    b = TaskBoard()
    b.add("a", "A", "worker")
    b.add("b", "B", "worker")
    b.claim("a", "x")
    assert b.reset_running() == 1 and b.get("a").status == "pending" and b.get("a").attempts == 0
    assert not b.retry("a")  # pending tasks can't be retried
    b.claim("b", "x"); b.fail("b", "bad")
    assert b.retry("b") and b.get("b").status == "pending" and b.get("b").attempts == 0


# --- runner logging and stop -------------------------------------------------

async def test_runner_writes_events():
    c, ev, board = cfg(), EventLog(), TaskBoard()
    board.add("t", "T", "worker", prompt="do it")
    runner = Runner(board, Router(c, {"w": MockLLM(default="done!")}),
                    Ledger(1.0, {}), c, log=lambda _m: None, events=ev)
    await runner.run()
    kinds = [e["kind"] for e in ev.recent()]
    assert kinds == ["run_started", "task_started", "call", "task_done", "run_finished"]
    call = next(e for e in ev.recent() if e["kind"] == "call")
    assert call["prompt"] == "do it" and call["output"] == "done!" and call["model"] == "worker-model"


async def test_stop_is_graceful():
    c, board = cfg(), TaskBoard()
    for i in range(3):
        board.add(f"t{i}", "T", "worker", prompt="x")
    holder = {}

    class StopsRun(MockLLM):
        async def complete(self, *a, **k):
            holder["runner"].stop()  # user clicks Stop while the first call is in flight
            return await super().complete(*a, **k)

    runner = Runner(board, Router(c, {"w": StopsRun()}), Ledger(1.0, {}), c, log=lambda _m: None)
    holder["runner"] = runner
    s = await runner.run()
    assert s.stopped == "user" and s.done == 1 and s.pending == 2 and s.failed == 0
    assert all(t.attempts == 0 for t in board.all() if t.status == "pending")


# --- master actions ----------------------------------------------------------

def make_env():
    c, board, ev = cfg(), TaskBoard(), EventLog()
    runs = RunManager(c, Router(c, {"chat": MockLLM(), "w": MockLLM()}), board, ev)
    return c, board, runs


def test_execute_validates_every_action():
    c, board, runs = make_env()
    ok = {"type": "add_task", "id": "Tavern Names!", "title": "T", "role": "worker", "prompt": "list names"}
    r = master.execute([
        ok,
        {**ok},  # duplicate id
        {**ok, "id": "x", "role": "ghost"},
        {**ok, "id": "y", "role": "designer"},  # chat roles are not worker roles
        {**ok, "id": "z", "prompt": "  "},
        {**ok, "id": "w", "depends_on": ["missing"]},
        {**ok, "id": "big", "prompt": "a" * (master.MAX_PROMPT + 1)},
        {"type": "set_budget", "max_usd": 500},
        {"type": "set_budget", "max_usd": 2.5},
        {"type": "retry", "id": "tavern-names"},  # still pending
        {"type": "explode"},
    ], c, board, runs)
    assert [x["ok"] for x in r] == [True, False, False, False, False, False, False, False, True, False, False]
    assert [t.id for t in board.all()] == ["tavern-names"]  # slugged, only the valid one queued
    assert c.max_usd == 2.5


def test_execute_dependencies_within_a_batch():
    c, board, runs = make_env()
    r = master.execute([
        {"type": "add_task", "id": "a", "title": "A", "role": "worker", "prompt": "p"},
        {"type": "add_task", "id": "b", "title": "B", "role": "worker", "prompt": "p", "depends_on": ["a"]},
    ], c, board, runs)
    assert all(x["ok"] for x in r) and board.get("b").depends_on == ["a"]


def test_master_system_prompt_is_grounded(tmp_path):
    c, board, runs = make_env()
    brain = Brain(tmp_path)
    s = master.build_system(c, board, runs, brain)
    assert "nothing about the game is decided" in s and "worker:" in s
    assert "designer:" not in s  # chat roles hidden from the task-role list
    brain.append_decision("Solo", "Single player.", "scope")
    assert "D-001 Solo: Single player." in master.build_system(c, board, runs, brain)


# --- API ---------------------------------------------------------------------

@pytest.fixture
def api(tmp_path):
    c = cfg()
    chat, worker = MockLLM(), MockLLM(default="worker output")
    app = create_app(c, Router(c, {"chat": chat, "w": worker}), Brain(tmp_path), Store())
    with TestClient(app) as client:  # keeps one event loop alive for background runs
        yield client, chat, worker


def wait_idle(client, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if not client.get("/api/dash").json()["run"]["running"]:
            return
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_tasks_run_and_events_via_api(api):
    client, _, worker = api
    assert client.post("/api/tasks", json={"title": "T", "role": "ghost", "prompt": "x"}).status_code == 422
    assert client.post("/api/tasks", json={"id": "t1", "title": "T", "role": "worker", "prompt": "x"}).status_code == 200
    assert client.post("/api/run/stop").status_code == 409  # nothing running
    assert client.post("/api/run/start").status_code == 200
    wait_idle(client)
    d = client.get("/api/dash").json()
    assert d["counts"]["done"] == 1 and d["tasks"][0]["result"] == "worker output"
    assert d["roles"] == ["worker"] and d["run"]["last"]["done"] == 1
    evs = client.get("/api/events").json()
    assert "call" in [e["kind"] for e in evs]
    first = evs[0]["id"]
    assert client.get(f"/api/events/{first}").status_code == 200
    assert all(e["id"] > first for e in client.get(f"/api/events?since={first}").json())
    assert client.post("/api/tasks/t1/retry").status_code == 200
    assert client.post("/api/tasks/t1/retry").status_code == 409  # now pending again


def test_master_chat_propose_apply_dismiss(api):
    client, chat, _ = api
    chat.script(json.dumps({"reply": "Queued one.", "actions": [
        {"type": "add_task", "id": "names", "title": "Names", "role": "worker", "prompt": "5 names"}]}))
    m = client.post("/api/master/chat", json={"message": "make a names task"}).json()
    j = json.loads(m["content"])
    assert j["status"] == "pending" and j["reply"] == "Queued one."
    assert client.get("/api/dash").json()["tasks"] == []  # nothing happens before Apply

    r = client.post(f"/api/master/messages/{m['id']}/apply").json()
    assert r["results"][0]["ok"] and client.get("/api/dash").json()["tasks"][0]["id"] == "names"
    assert client.post(f"/api/master/messages/{m['id']}/apply").status_code == 409  # no double apply

    chat.script(json.dumps({"reply": "Just a question answer.", "actions": []}))
    m2 = client.post("/api/master/chat", json={"message": "how many tasks?"}).json()
    assert json.loads(m2["content"])["status"] == "none"
    chat.script(json.dumps({"reply": "ok", "actions": [{"type": "stop"}]}))
    m3 = client.post("/api/master/chat", json={"message": "stop"}).json()
    assert client.post(f"/api/master/messages/{m3['id']}/dismiss").status_code == 200
    assert json.loads(client.get("/api/master/messages").json()[-1]["content"])["status"] == "dismissed"


def test_master_chat_model_failure_is_a_clean_error(api):
    client, chat, _ = api

    async def boom(*a, **k):
        raise ConnectionError("ollama down")

    chat.complete = boom
    r = client.post("/api/master/chat", json={"message": "hi"})
    assert r.status_code == 502 and "ollama down" in r.json()["detail"]
