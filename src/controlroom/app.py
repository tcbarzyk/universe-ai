"""Control Room web app (FastAPI). Run with ./controlroom -> http://127.0.0.1:8090

Panes: Design chat (built), Dashboard and Master chat (coming).
Models come from orchestrator.toml roles, so swapping local -> Claude is a config edit.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from orchestrator.board import TaskBoard
from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.router import Router

from . import designer, master
from .brain import EDITABLE, Brain
from .runs import RunManager
from .store import Store

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).parent / "static"
CHAT_MAX_TOKENS = 2000


class ChatIn(BaseModel):
    message: str


class DecisionIn(BaseModel):
    title: str
    decision: str
    why: str = ""
    alternatives: str = ""


class TextIn(BaseModel):
    text: str


class TaskIn(BaseModel):
    id: str | None = None
    title: str
    role: str
    prompt: str
    depends_on: list[str] = []


def create_app(cfg: Config, router: Router, brain: Brain, store: Store,
               board: TaskBoard | None = None, events: EventLog | None = None) -> FastAPI:
    app = FastAPI(title="Control Room")
    board = board or TaskBoard()
    events = events or EventLog()
    board.reset_running()  # recover tasks orphaned by a previous crash
    runs = RunManager(cfg, router, board, events)
    app.state.runs = runs

    def designer_client():
        return router.client(router.lane_for("designer", 0))

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/info")
    def info():
        lane = router.lane_for("designer", 0)
        spec = cfg.models[lane]
        return {"designer": {"lane": lane, "provider": spec.provider, "model": spec.model}}

    # -- brain -----------------------------------------------------------------

    @app.get("/api/brain")
    def get_brain():
        return {
            "vision": brain.read("VISION.md"),
            "open_questions": brain.read("OPEN_QUESTIONS.md"),
            "decisions": brain.decisions(),
        }

    @app.put("/api/brain/{name}")
    def put_brain(name: str, body: TextIn):
        if name not in EDITABLE or name == "DECISIONS.md":  # decisions only via accept
            raise HTTPException(404, "not an editable file")
        brain.write(name, body.text)
        return {"ok": True}

    # -- design chat -----------------------------------------------------------

    @app.get("/api/design/messages")
    def design_messages():
        return store.messages("design")

    @app.delete("/api/design/messages")
    def clear_design():
        store.clear_messages("design")
        return {"ok": True}

    @app.post("/api/design/chat")
    async def design_chat(body: ChatIn):
        text = body.message.strip()
        if not text:
            raise HTTPException(400, "empty message")
        store.add_message("design", "user", text)
        window = designer.chat_window(store.messages("design"))
        system = designer.build_system(brain.snapshot())

        async def gen():
            chunks: list[str] = []
            try:
                async for piece in designer_client().stream(
                        window, system=system, max_tokens=CHAT_MAX_TOKENS):
                    chunks.append(piece)
                    yield json.dumps({"t": piece}) + "\n"
            except Exception as e:  # show model/connection problems in the UI
                yield json.dumps({"error": f"{type(e).__name__}: {e}"}) + "\n"
            reply = "".join(chunks).strip()
            if reply:
                store.add_message("design", "assistant", reply)
                lane = router.lane_for("designer", 0)
                tin = (len(system) + sum(len(m["content"]) for m in window)) // 4  # estimated
                events.log("chat", lane=lane, model=cfg.models[lane].model, note="design chat (estimated tokens)",
                           tokens_in=tin, tokens_out=len(reply) // 4, prompt=text, output=reply)
            yield json.dumps({"done": True}) + "\n"

        return StreamingResponse(gen(), media_type="application/x-ndjson")

    @app.post("/api/design/propose")
    async def propose():
        msgs = store.messages("design", 30)
        if not msgs:
            raise HTTPException(422, "Nothing to propose yet: talk it through first.")
        prompt = designer.PROPOSAL_PROMPT.format(transcript=designer.transcript(msgs))
        try:
            resp = await designer_client().complete(
                prompt, schema=designer.PROPOSAL_SCHEMA, max_tokens=600)
        except Exception as e:
            raise HTTPException(502, f"{type(e).__name__}: {e}") from e
        p = resp.parsed or {}
        title = str(p.get("title", "")).strip()
        decision = str(p.get("decision", "")).strip()
        if not title or title.upper() == "NONE" or not decision:
            raise HTTPException(422, "No clear decision found in the conversation yet.")
        pid = store.add_proposal(title, decision, str(p.get("why", "")).strip(),
                                 str(p.get("alternatives", "")).strip())
        return store.proposal(pid)

    # -- proposals / decisions -------------------------------------------------

    @app.get("/api/proposals")
    def list_proposals(status: str | None = None):
        return store.proposals(status)

    @app.post("/api/proposals/{pid}/accept")
    def accept(pid: int, edits: DecisionIn | None = Body(default=None)):
        p = store.proposal(pid)
        if p is None or p["status"] != "pending":
            raise HTTPException(404, "no such pending proposal")
        e = edits.model_dump() if edits else {}
        did = brain.append_decision(
            e.get("title") or p["title"], e.get("decision") or p["decision"],
            e.get("why") or p["why"], e.get("alternatives") or p["alternatives"])
        store.resolve_proposal(pid, "accepted", did)
        return {"decision_id": did}

    @app.post("/api/proposals/{pid}/reject")
    def reject(pid: int):
        p = store.proposal(pid)
        if p is None or p["status"] != "pending":
            raise HTTPException(404, "no such pending proposal")
        store.resolve_proposal(pid, "rejected")
        return {"ok": True}

    @app.post("/api/decisions")
    def add_decision(body: DecisionIn):
        """Record a decision directly (you decided it yourself, no AI proposal needed)."""
        return {"decision_id": brain.append_decision(
            body.title, body.decision, body.why, body.alternatives)}

    # -- dashboard -------------------------------------------------------------

    @app.get("/api/dash")
    async def dash():
        tasks = board.all()
        counts = {s: sum(t.status == s for t in tasks) for s in ("pending", "running", "done", "failed")}
        return {
            "run": runs.state(),
            "counts": counts,
            "total_cost": board.total_cost(),
            "roles": [r for r in cfg.roles if r not in master.RESERVED_ROLES],
            "tasks": [{
                "id": t.id, "title": t.title, "role": t.role, "status": t.status,
                "depends_on": t.depends_on, "attempts": t.attempts, "cost_usd": t.cost_usd,
                "result": (t.result or "")[:600],
            } for t in tasks],
        }

    @app.get("/api/events")
    async def get_events(since: int = 0, limit: int = 100):
        return events.recent(min(limit, 500), since)

    @app.get("/api/events/{event_id}")
    async def get_event(event_id: int):
        e = events.get(event_id)
        if e is None:
            raise HTTPException(404, "no such event")
        return e

    @app.post("/api/run/start")
    async def run_start():
        if not runs.start():
            raise HTTPException(409, "a run is already in progress")
        return runs.state()

    @app.post("/api/run/stop")
    async def run_stop():
        if not runs.stop():
            raise HTTPException(409, "nothing is running")
        return runs.state()

    @app.post("/api/tasks")
    async def add_task(body: TaskIn):
        r = master.execute([{"type": "add_task", **body.model_dump()}], cfg, board, runs)[0]
        if not r["ok"]:
            raise HTTPException(422, r["msg"])
        return r

    @app.post("/api/tasks/{task_id}/retry")
    async def retry_task(task_id: str):
        if not board.retry(task_id):
            raise HTTPException(409, "only failed or finished tasks can be retried")
        return {"ok": True}

    # -- master chat -----------------------------------------------------------

    def _text(m: dict) -> str:
        if m["role"] == "assistant":
            try:
                return json.loads(m["content"]).get("reply", "")
            except ValueError:
                pass
        return m["content"]

    @app.get("/api/master/messages")
    async def master_messages():
        return store.messages("master")

    @app.delete("/api/master/messages")
    async def clear_master():
        store.clear_messages("master")
        return {"ok": True}

    @app.post("/api/master/chat")
    async def master_chat(body: ChatIn):
        text = body.message.strip()
        if not text:
            raise HTTPException(400, "empty message")
        store.add_message("master", "user", text)
        history = [{"role": m["role"], "text": _text(m)} for m in store.messages("master", 40)]
        lane = router.lane_for("master", 0)
        system = master.build_system(cfg, board, runs, brain)
        try:
            resp = await router.client(lane).complete(
                master.build_prompt(history), system=system, schema=master.SCHEMA, max_tokens=1500)
        except Exception as e:
            raise HTTPException(502, f"{type(e).__name__}: {e}") from e
        parsed = resp.parsed if isinstance(resp.parsed, dict) else {}
        reply = str(parsed.get("reply", "")).strip() or "(no reply)"
        actions = [a for a in parsed.get("actions", []) if isinstance(a, dict)][:master.MAX_ACTIONS]
        content = json.dumps({"reply": reply, "actions": actions,
                              "status": "pending" if actions else "none", "results": []})
        mid = store.add_message("master", "assistant", content)
        events.log("chat", lane=lane, model=cfg.models[lane].model, note="master chat",
                   tokens_in=resp.tokens_in, tokens_out=resp.tokens_out,
                   cost_usd=ledger_cost(lane, resp), prompt=text, output=reply)
        return store.message(mid)

    def ledger_cost(lane: str, resp) -> float:
        m = cfg.models[lane]
        return (resp.tokens_in * m.price_in + resp.tokens_out * m.price_out) / 1_000_000

    def _pending_master(mid: int) -> tuple[dict, dict]:
        m = store.message(mid)
        if m is None or m["pane"] != "master" or m["role"] != "assistant":
            raise HTTPException(404, "no such message")
        j = json.loads(m["content"])
        if j.get("status") != "pending":
            raise HTTPException(409, f"already {j.get('status')}")
        return m, j

    @app.post("/api/master/messages/{mid}/apply")
    async def master_apply(mid: int):
        _, j = _pending_master(mid)
        j["results"] = master.execute(j["actions"], cfg, board, runs)
        j["status"] = "applied"
        store.update_message(mid, json.dumps(j))
        return {"results": j["results"]}

    @app.post("/api/master/messages/{mid}/dismiss")
    async def master_dismiss(mid: int):
        _, j = _pending_master(mid)
        j["status"] = "dismissed"
        store.update_message(mid, json.dumps(j))
        return {"ok": True}

    return app


def build() -> FastAPI:
    """uvicorn factory: `uvicorn controlroom.app:build --factory`"""
    cfg = Config.load(os.environ.get("CR_CONFIG", ROOT / "orchestrator.toml"))
    return create_app(
        cfg, Router(cfg),
        Brain(os.environ.get("CR_BRAIN", ROOT / "design")),
        Store(os.environ.get("CR_DB", str(ROOT / "control.db"))),
        TaskBoard(os.environ.get("CR_TASKS", str(ROOT / "tasks.db"))),
        EventLog(os.environ.get("CR_EVENTS", str(ROOT / "events.db"))),
    )
