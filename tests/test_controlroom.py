"""Brain, store and Control Room API. MockLLM only; no live model."""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from controlroom.app import create_app
from controlroom.brain import Brain
from controlroom.store import Store
from orchestrator.config import Config
from orchestrator.llm import MockLLM
from orchestrator.router import Router


# --- brain -------------------------------------------------------------------

def test_brain_decision_roundtrip(tmp_path):
    b = Brain(tmp_path)
    assert b.decisions() == [] and b.next_decision_id() == "D-001"
    d1 = b.append_decision("Solo play", "One player character.\nNo parties.", "Simpler.",
                           "Party play", today=date(2026, 12, 20))
    d2 = b.append_decision("Local first", "Local models by default.", "No cost.")
    assert (d1, d2) == ("D-001", "D-002")
    ds = b.decisions()
    assert [d["id"] for d in ds] == ["D-001", "D-002"]
    assert ds[0]["title"] == "Solo play" and "No parties." in ds[0]["decision"]
    assert ds[0]["date"] == "2026-12-20" and ds[0]["alternatives"] == "Party play"
    assert "alternatives" not in ds[1]


def test_brain_snapshot_and_file_guard(tmp_path):
    b = Brain(tmp_path)
    b.write("VISION.md", "A big world.")
    assert "A big world." in b.snapshot()
    with pytest.raises(KeyError):
        b.read("../secrets.txt")


# --- store -------------------------------------------------------------------

def test_store_messages_and_proposals():
    s = Store()
    for i in range(5):
        s.add_message("design", "user", f"m{i}")
    assert [m["content"] for m in s.messages("design", limit=2)] == ["m3", "m4"]
    s.clear_messages("design")
    assert s.messages("design") == []
    pid = s.add_proposal("T", "D", "W")
    assert s.proposals("pending")[0]["id"] == pid
    s.resolve_proposal(pid, "accepted", "D-001")
    assert s.proposals("pending") == [] and s.proposal(pid)["decision_id"] == "D-001"


# --- API ---------------------------------------------------------------------

@pytest.fixture
def env(tmp_path):
    cfg = Config.from_dict({
        "models": {"m": {"provider": "ollama", "model": "fake"}},
        "roles": {"designer": ["m"]},
    })
    llm = MockLLM()
    brain = Brain(tmp_path)
    brain.write("VISION.md", "Vision text.")
    store = Store()
    client = TestClient(create_app(cfg, Router(cfg, {"m": llm}), brain, store))
    return client, llm, brain, store


def stream_text(resp) -> tuple[str, list[dict]]:
    events = [json.loads(line) for line in resp.text.splitlines() if line]
    return "".join(e.get("t", "") for e in events), events


def test_chat_streams_persists_and_grounds_in_brain(env):
    client, llm, _, store = env
    llm.script("Here is a thought about combat.")
    r = client.post("/api/design/chat", json={"message": "How should combat work?"})
    text, events = stream_text(r)
    assert text == "Here is a thought about combat." and events[-1] == {"done": True}
    msgs = client.get("/api/design/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    call = llm.calls[0]
    assert "Vision text." in call["system"] and "UNDECIDED" in call["system"]
    assert call["messages"][0] == {"role": "user", "content": "How should combat work?"}


def test_chat_reports_model_errors(env):
    client, llm, _, _ = env

    async def boom(*a, **k):
        raise ConnectionError("ollama down")
        yield  # pragma: no cover

    llm.stream = boom
    _, events = stream_text(client.post("/api/design/chat", json={"message": "hi"}))
    assert any("ollama down" in e.get("error", "") for e in events)
    assert [m["role"] for m in client.get("/api/design/messages").json()] == ["user"]


def test_empty_message_rejected(env):
    assert env[0].post("/api/design/chat", json={"message": "  "}).status_code == 400


def test_propose_then_accept_writes_decision(env):
    client, llm, brain, _ = env
    client.post("/api/design/chat", json={"message": "Let's go solo only."})
    llm.script(json.dumps({"title": "Solo only", "decision": "Single player.",
                           "why": "Simpler scope.", "alternatives": "Multiplayer"}))
    p = client.post("/api/design/propose").json()
    assert p["status"] == "pending" and brain.decisions() == []  # nothing recorded yet

    r = client.post(f"/api/proposals/{p['id']}/accept",
                    json={"title": "Solo play only", "decision": "Single player only.",
                          "why": "Simpler.", "alternatives": ""})
    assert r.json()["decision_id"] == "D-001"
    d = client.get("/api/brain").json()["decisions"][0]
    assert d["title"] == "Solo play only" and d["decision"] == "Single player only."
    assert client.get("/api/proposals?status=pending").json() == []
    assert client.post(f"/api/proposals/{p['id']}/accept").status_code == 404  # no double accept


def test_propose_with_nothing_agreed_is_refused(env):
    client, llm, _, _ = env
    client.post("/api/design/chat", json={"message": "hmm, thinking"})
    llm.script(json.dumps({"title": "NONE", "decision": "", "why": "", "alternatives": ""}))
    r = client.post("/api/design/propose")
    assert r.status_code == 422 and client.get("/api/proposals").json() == []


def test_propose_without_chat_is_refused(env):
    assert env[0].post("/api/design/propose").status_code == 422


def test_reject_proposal(env):
    client, _, brain, store = env
    pid = store.add_proposal("T", "D", "W")
    assert client.post(f"/api/proposals/{pid}/reject").status_code == 200
    assert store.proposal(pid)["status"] == "rejected" and brain.decisions() == []


def test_decisions_file_only_changes_via_accept(env):
    client = env[0]
    assert client.put("/api/brain/DECISIONS.md", json={"text": "hax"}).status_code == 404
    assert client.put("/api/brain/VISION.md", json={"text": "New vision"}).status_code == 200
    assert client.get("/api/brain").json()["vision"] == "New vision"


def test_direct_decision_and_info(env):
    client = env[0]
    assert client.post("/api/decisions", json={"title": "A", "decision": "B"}).json()["decision_id"] == "D-001"
    assert client.get("/api/info").json()["designer"]["model"] == "fake"
    assert client.get("/").status_code == 200
