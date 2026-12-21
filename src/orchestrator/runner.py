"""Async worker pool that drains the task board.

Per task: pick a lane from the role (escalating with attempts), reserve budget,
call the model, settle real cost, validate, then done / retry / fail.
Hitting the budget cap (or `stop()`) ends the run cleanly: in-flight calls finish,
nothing new starts, and remaining tasks stay pending.
Every step is written to the EventLog when one is supplied.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .board import Task, TaskBoard
from .config import Config
from .events import EventLog
from .ledger import BudgetExceeded, Ledger
from .llm import LLMResponse
from .router import Router

UPSTREAM_CHARS = 4000  # max chars of each prerequisite's output passed downstream

Validator = Callable[[Task, LLMResponse], str | None]  # returns an error message, or None if OK


def default_validate(task: Task, resp: LLMResponse) -> str | None:
    if not resp.text.strip():
        return "empty response"
    if task.schema is not None and resp.parsed is None:
        return "expected structured output"
    return None


@dataclass
class RunSummary:
    done: int = 0
    failed: int = 0
    pending: int = 0
    spent: float = 0.0
    stopped: str | None = None  # "budget" | "user"


@dataclass
class PlanLine:
    task_id: str
    role: str
    lane: str
    est_usd: float


class Runner:
    def __init__(self, board: TaskBoard, router: Router, ledger: Ledger, cfg: Config,
                 validate: Validator = default_validate, log: Callable[[str], None] = print,
                 events: EventLog | None = None):
        self.board, self.router, self.ledger, self.cfg = board, router, ledger, cfg
        self.validate, self.log, self.events = validate, log, events
        self._sem = asyncio.Semaphore(cfg.concurrency)
        self._stopped: str | None = None

    def stop(self) -> None:
        """Graceful: in-flight calls finish, no new work starts."""
        if not self._stopped:
            self._stopped = "user"

    def _ev(self, kind: str, **kw) -> None:
        if self.events:
            self.events.log(kind, **kw)

    # -- helpers ---------------------------------------------------------------

    def _prompt(self, t: Task) -> str:
        parts = []
        if t.spec_path:
            parts.append(Path(t.spec_path).read_text())
        upstream = []
        for dep in t.depends_on:  # a task sees the outputs of the tasks it depends on
            d = self.board.get(dep)
            if d.result:
                upstream.append(f"### Output of task '{d.id}' ({d.title})\n{d.result[:UPSTREAM_CHARS]}")
        if upstream:
            parts.append("RESULTS OF PREREQUISITE TASKS:\n\n" + "\n\n".join(upstream))
        parts.append(t.prompt)
        return "\n\n---\n\n".join(parts) if len(parts) > 1 else t.prompt

    def plan(self) -> list[PlanLine]:
        """Dry run: what would run, on which lane, at worst-case cost. Makes no model calls."""
        lines = []
        for t in self.board.all():
            if t.status != "pending":
                continue
            lane = self.router.lane_for(t.role, t.attempts)
            est = self.ledger.estimate(lane, self._prompt(t), self.cfg.max_tokens)
            lines.append(PlanLine(t.id, t.role, lane, est))
        return lines

    # -- execution -------------------------------------------------------------

    async def _work(self, t: Task) -> None:
        async with self._sem:
            if self._stopped:
                self.board.release(t.id)
                return
            lane = self.router.lane_for(t.role, t.attempts - 1)  # claim already counted this attempt
            model = self.cfg.models[lane].model
            prompt = self._prompt(t)
            try:
                token = self.ledger.reserve(self.ledger.estimate(lane, prompt, self.cfg.max_tokens))
            except BudgetExceeded as e:
                self._stopped = "budget"
                self.log(f"budget stop: {e}")
                self._ev("budget_stop", task_id=t.id, lane=lane, note=str(e))
                self.board.release(t.id)
                return

            self._ev("task_started", task_id=t.id, lane=lane, model=model, note=f"attempt {t.attempts}")
            t0 = time.perf_counter()
            try:
                resp = await self.router.client(lane).complete(
                    prompt, schema=t.schema, max_tokens=self.cfg.max_tokens)
            except Exception as e:  # network/model/parse errors are retryable task failures
                self.ledger.release(token)
                err = f"{type(e).__name__}: {e}"
                self._ev("error", task_id=t.id, lane=lane, model=model, error=err,
                         ms=int((time.perf_counter() - t0) * 1000), prompt=prompt)
                self._retry_or_fail(t, err, 0.0)
                return

            ms = int((time.perf_counter() - t0) * 1000)
            cost = self.ledger.settle(token, t.id, lane, resp.tokens_in, resp.tokens_out)
            self._ev("call", task_id=t.id, lane=lane, model=model, tokens_in=resp.tokens_in,
                     tokens_out=resp.tokens_out, cost_usd=cost, ms=ms, prompt=prompt, output=resp.text)
            err = self.validate(t, resp)
            if err is None:
                self.board.complete(t.id, resp.text, cost)
                self.log(f"done   {t.id} [{lane}] ${cost:.4f}")
                self._ev("task_done", task_id=t.id, lane=lane, model=model, cost_usd=0)
            else:
                self._retry_or_fail(t, f"validation: {err}", cost)

    def _retry_or_fail(self, t: Task, reason: str, cost: float) -> None:
        retry = t.attempts < self.cfg.max_attempts
        self.board.fail(t.id, reason, cost_usd=cost, retry=retry)
        self.log(f"{'retry ' if retry else 'FAILED'} {t.id}: {reason}")
        self._ev("task_retry" if retry else "task_failed", task_id=t.id, note=reason)

    async def run(self) -> RunSummary:
        self._ev("run_started", note=f"{len(self.board.ready())} ready, cap ${self.ledger.max_usd:.2f}")
        running: set[asyncio.Task] = set()
        while True:
            if not self._stopped:
                for t in self.board.ready():
                    if self.board.claim(t.id, "runner"):
                        # claim() bumped attempts in the DB; reflect that on our copy
                        t.attempts += 1
                        running.add(asyncio.create_task(self._work(t)))
            if not running:
                break
            finished, running = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for f in finished:
                f.result()  # surface programming errors instead of hiding them

        tasks = self.board.all()
        summary = RunSummary(
            done=sum(t.status == "done" for t in tasks),
            failed=sum(t.status == "failed" for t in tasks),
            pending=sum(t.status == "pending" for t in tasks),
            spent=self.ledger.spent,
            stopped=self._stopped,
        )
        self._ev("run_finished", cost_usd=0, note=(
            f"done={summary.done} failed={summary.failed} pending={summary.pending} "
            f"spent=${summary.spent:.4f}" + (f" stopped={summary.stopped}" if summary.stopped else "")))
        return summary
