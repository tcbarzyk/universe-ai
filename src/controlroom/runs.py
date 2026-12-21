"""Runs the orchestrator inside the web app, one run at a time, in the background."""

from __future__ import annotations

import asyncio
from dataclasses import asdict

from orchestrator.board import TaskBoard
from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.ledger import Ledger
from orchestrator.router import Router
from orchestrator.runner import Runner, RunSummary


class RunManager:
    def __init__(self, cfg: Config, router: Router, board: TaskBoard, events: EventLog):
        self.cfg, self.router, self.board, self.events = cfg, router, board, events
        self.task: asyncio.Task | None = None
        self.runner: Runner | None = None
        self.ledger: Ledger | None = None
        self.last: RunSummary | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self) -> bool:
        """Begin a run. False if one is already in progress."""
        if self.running:
            return False
        self.error = None
        self.ledger = Ledger(self.cfg.max_usd,
                             {n: (m.price_in, m.price_out) for n, m in self.cfg.models.items()})
        self.runner = Runner(self.board, self.router, self.ledger, self.cfg,
                             events=self.events, log=lambda _m: None)
        self.task = asyncio.create_task(self._run(self.runner))
        return True

    async def _run(self, runner: Runner) -> None:
        try:
            self.last = await runner.run()
        except Exception as e:  # keep the app alive; show the problem in the dashboard
            self.error = f"{type(e).__name__}: {e}"
            self.events.log("error", error=self.error, note="run crashed")
            self.board.reset_running()

    def stop(self) -> bool:
        if not self.running or self.runner is None:
            return False
        self.runner.stop()
        return True

    async def wait(self) -> None:
        if self.task:
            await self.task

    def state(self) -> dict:
        return {
            "running": self.running,
            "spent": self.ledger.spent if self.ledger else 0.0,
            "cap": self.cfg.max_usd,
            "stopping": bool(self.runner and self.runner._stopped and self.running),
            "stopped_reason": self.runner._stopped if self.runner else None,
            "last": asdict(self.last) if self.last else None,
            "error": self.error,
        }
