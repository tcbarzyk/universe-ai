"""Records the tokens, cost and time of every model call made through a wrapped client."""

from __future__ import annotations

import time

from .config import ModelSpec
from .events import EventLog
from .llm import USAGE, LLMClient

CHARS_PER_TOKEN = 2.8  # measured over logged Haiku replies


class Metered:
    """An LLMClient that logs each call: what it was told, what it said, and the price. All of it stays on this machine."""

    def __init__(self, client: LLMClient, spec: ModelSpec, log: EventLog, role: str, task: str):
        self.client, self.spec, self.events, self.role, self.task = client, spec, log, role, task

    def _record(self, tokens_in: int, tokens_out: int, started: float, error: str | None = None,
                output: str | None = None, prompt: str | None = None) -> None:
        cost = (tokens_in * self.spec.price_in + tokens_out * self.spec.price_out) / 1e6
        self.events.log("call", task_id=self.task, lane=self.spec.name, model=self.spec.model, tokens_in=tokens_in,
                        tokens_out=tokens_out, cost_usd=cost, ms=int((time.time() - started) * 1000),
                        note=self.role, error=error, output=output, prompt=prompt)

    async def complete(self, prompt, *, system=None, schema=None, max_tokens=1024):
        box, started = [0, 0], time.time()
        USAGE.set(box)  # catches the tokens of a reply that arrives and then fails to parse
        told = f"{system}\n\n{prompt}" if system else prompt
        try:
            r = await self.client.complete(prompt, system=system, schema=schema, max_tokens=max_tokens)
        except Exception as e:
            self._record(box[0], box[1], started, type(e).__name__, prompt=told)
            raise
        self._record(r.tokens_in or box[0], r.tokens_out or box[1], started, output=r.text, prompt=told)
        return r

    async def stream(self, messages, *, system=None, max_tokens=1024):
        box, started, failed, said = [0, 0], time.time(), None, []
        USAGE.set(box)
        told = "\n\n".join([*([system] if system else []), *(str(m.get("content", "")) for m in messages)])
        try:
            async for piece in self.client.stream(messages, system=system, max_tokens=max_tokens):
                said.append(piece)
                yield piece
        except Exception as e:
            failed = type(e).__name__
            raise
        finally:  # also when the reader stops early: what was sent is still paid for
            text = "".join(said)
            # The model gives its count last, so a reply stopped early never gets one: go by its length.
            self._record(box[0], box[1] or round(len(text) / CHARS_PER_TOKEN), started, failed, text, told)
