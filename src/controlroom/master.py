"""Master chat: a model that turns your requests into orchestrator *actions*.

It never acts on its own. Each reply carries a list of proposed actions; nothing
runs until you click Apply. Actions are validated here, server-side, before executing.
"""

from __future__ import annotations

import re
import sqlite3

from orchestrator.board import TaskBoard
from orchestrator.config import Config

from .brain import Brain
from .runs import RunManager

RESERVED_ROLES = {"designer", "master", "interpreter", "narrator", "npc"}  # not task workers
MAX_ACTIONS = 50
MAX_PROMPT = 4000

SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string",
                             "enum": ["add_task", "run", "stop", "retry", "set_budget"]},
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "role": {"type": "string"},
                    "prompt": {"type": "string"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "max_usd": {"type": "number"},
                },
                "required": ["type"],
            },
        },
    },
    "required": ["reply", "actions"],
}

SYSTEM = """You are the Master: the operator console for an agent orchestrator. The user talks to \
you to queue and manage work for cheap worker models. You answer questions about the current state \
and propose actions. You never perform actions yourself: the user reviews and applies them.

Reply ONLY as JSON: {{"reply": "<short message to the user>", "actions": [ ... ]}}.
Use an empty actions list when the user is just asking a question.

Action types:
- add_task: {{"type":"add_task","id":"short-slug","title":"...","role":"<one of the roles below>","prompt":"<complete, self-contained instructions for the worker model>","depends_on":["task-id", ...]}}
- run: start a run on all ready tasks (uses the run budget cap)
- stop: stop the current run gracefully
- retry: {{"type":"retry","id":"task-id"}} re-queue a failed or finished task
- set_budget: {{"type":"set_budget","max_usd":1.5}} change the per-run spend cap

Rules:
- Worker prompts must be self-contained: workers cannot see this chat or the design files. Put everything they need in the prompt.
- A task automatically receives the output of every task in its depends_on, so use depends_on to chain work (and refer to "the prerequisite output"); do not paste results by hand.
- Only queue work the user asked for, or that directly follows from ACCEPTED DECISIONS. Never invent game design: anything not in the accepted decisions is undecided; if the user asks for something that depends on an undecided choice, say so in your reply and ask instead of guessing.
- Do not propose `run` unless the user asked to run or start. Never exceed {max_actions} actions.
- Task ids must be unique, lowercase slugs. Do not reuse an existing id.
- Be brief.

ROLES (role -> model lanes in escalation order): {roles}
Per-run budget cap: ${cap:.2f}. Run state: {run_state}.

ACCEPTED DECISIONS:
{decisions}

CURRENT TASKS:
{tasks}
"""


def build_system(cfg: Config, board: TaskBoard, runs: RunManager, brain: Brain) -> str:
    roles = {r: " -> ".join(f"{l} ({cfg.models[l].model})" for l in lanes)
             for r, lanes in cfg.roles.items() if r not in RESERVED_ROLES}
    tasks = [
        f"- {t.id} [{t.status}] role={t.role} tries={t.attempts} ${t.cost_usd:.4f}"
        + (f" deps={','.join(t.depends_on)}" if t.depends_on else "")
        + f" :: {t.title}"
        for t in board.all()[-40:]
    ]
    decs = [f"- {d['id']} {d['title']}: {d.get('decision', '')}" for d in brain.decisions()]
    st = runs.state()
    run_state = "RUNNING" if st["running"] else "idle"
    return SYSTEM.format(
        max_actions=MAX_ACTIONS,
        roles="; ".join(f"{r}: {v}" for r, v in roles.items()) or "(none)",
        cap=cfg.max_usd, run_state=run_state,
        decisions="\n".join(decs) or "(none yet: nothing about the game is decided)",
        tasks="\n".join(tasks) or "(no tasks yet)",
    )


def build_prompt(history: list[dict], limit: int = 16) -> str:
    """history items: {"role": "user"|"assistant", "text": str}"""
    lines = [f"{m['role'].upper()}: {m['text']}" for m in history[-limit:]]
    return "\n\n".join(lines) + "\n\nRespond with the JSON object only."


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", s.lower()).strip("-")[:48]


def execute(actions: list[dict], cfg: Config, board: TaskBoard, runs: RunManager) -> list[dict]:
    """Validate and apply actions. Returns one {ok, msg} per action; bad ones never raise."""
    results = []
    for a in actions[:MAX_ACTIONS]:
        t = a.get("type")
        try:
            if t == "add_task":
                role = a.get("role", "")
                if role not in cfg.roles or role in RESERVED_ROLES:
                    raise ValueError(f"unknown role {role!r}")
                tid = _slug(a.get("id") or a.get("title") or "")
                if not tid:
                    raise ValueError("task needs an id or title")
                prompt = (a.get("prompt") or "").strip()
                if not prompt:
                    raise ValueError("task has no prompt")
                if len(prompt) > MAX_PROMPT:
                    raise ValueError(f"prompt too long ({len(prompt)} > {MAX_PROMPT})")
                deps = [_slug(d) for d in a.get("depends_on", [])]
                for d in deps:
                    board.get(d)  # KeyError if missing
                try:
                    board.add(tid, a.get("title") or tid, role, deps, None, prompt)
                except sqlite3.IntegrityError:
                    raise ValueError(f"task id {tid!r} already exists") from None
                results.append({"ok": True, "msg": f"queued {tid}"})
            elif t == "run":
                ok = runs.start()
                results.append({"ok": ok, "msg": "run started" if ok else "a run is already in progress"})
            elif t == "stop":
                ok = runs.stop()
                results.append({"ok": ok, "msg": "stopping after in-flight calls" if ok else "nothing running"})
            elif t == "retry":
                tid = a.get("id", "")
                ok = board.retry(tid)
                results.append({"ok": ok, "msg": f"re-queued {tid}" if ok else f"{tid}: not failed/done"})
            elif t == "set_budget":
                v = float(a.get("max_usd"))
                if not 0 <= v <= 100:
                    raise ValueError("max_usd must be between 0 and 100")
                cfg.max_usd = v
                results.append({"ok": True, "msg": f"budget cap set to ${v:.2f} (until restart)"})
            else:
                raise ValueError(f"unknown action {t!r}")
        except (ValueError, KeyError, TypeError) as e:
            results.append({"ok": False, "msg": f"{t}: {e}"})
    return results
