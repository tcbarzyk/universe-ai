"""CLI:  uv run python -m orchestrator <status|add|run> [options]"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .board import TaskBoard
from .config import Config
from .ledger import Ledger
from .router import Router
from .runner import Runner


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="orchestrator")
    p.add_argument("--config", default="orchestrator.toml")
    p.add_argument("--db", default="tasks.db")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="list tasks and spend")

    a = sub.add_parser("add", help="add a task")
    a.add_argument("id")
    a.add_argument("--title", required=True)
    a.add_argument("--role", required=True)
    a.add_argument("--prompt", default="")
    a.add_argument("--spec", help="path to a spec file prepended to the prompt")
    a.add_argument("--depends", nargs="*", default=[])
    a.add_argument("--schema", help="path to a JSON schema file for structured output")

    r = sub.add_parser("run", help="run ready tasks until done or budget/limits hit")
    r.add_argument("--dry-run", action="store_true", help="show plan and worst-case cost; no calls")

    args = p.parse_args(argv)
    board = TaskBoard(args.db)

    if args.cmd == "add":
        schema = json.load(open(args.schema)) if args.schema else None
        board.add(args.id, args.title, args.role, args.depends, args.spec, args.prompt, schema)
        print(f"added {args.id}")
        return 0

    if args.cmd == "status":
        for t in board.all():
            deps = f" <- {','.join(t.depends_on)}" if t.depends_on else ""
            print(f"{t.status:8} {t.id:20} {t.role:10} tries={t.attempts} ${t.cost_usd:.4f}{deps}")
        print(f"total spent: ${board.total_cost():.4f}")
        return 0

    cfg = Config.load(args.config)
    ledger = Ledger(cfg.max_usd, {n: (m.price_in, m.price_out) for n, m in cfg.models.items()})
    runner = Runner(board, Router(cfg), ledger, cfg)

    if args.dry_run:
        plan = runner.plan()
        total = sum(line.est_usd for line in plan)
        for line in plan:
            print(f"{line.task_id:20} {line.role:10} -> {line.lane:10} worst-case ${line.est_usd:.4f}")
        print(f"{len(plan)} pending task(s); worst-case first-attempt cost ${total:.4f} "
              f"(cap ${cfg.max_usd:.2f})")
        return 0

    s = asyncio.run(runner.run())
    print(f"done={s.done} failed={s.failed} pending={s.pending} spent=${s.spent:.4f}"
          + (f" STOPPED: {s.stopped}" if s.stopped else ""))
    return 1 if s.failed else 0


if __name__ == "__main__":
    sys.exit(main())
