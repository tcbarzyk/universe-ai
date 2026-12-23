"""LLM client contract + mock + Ollama + Anthropic providers.

All model access in the project goes through LLMClient, so swapping a lane from
local to Claude is a config change (see orchestrator.toml), not a code change.

Two call styles:
  complete(prompt, ...)  -> LLMResponse   (one-shot; supports a JSON schema)
  stream(messages, ...)  -> async iterator of text chunks (chat UIs)
"""

from __future__ import annotations

import json
import time
from contextvars import ContextVar
import subprocess
import os
import re
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


@dataclass
class LLMResponse:
    text: str
    parsed: Any | None = None  # set when a schema was requested and output parsed
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    model: str = ""


# A caller that wants token counts puts a [tokens_in, tokens_out] list here; clients add to it as they learn them.
USAGE: ContextVar[list[int] | None] = ContextVar("llm_usage", default=None)


def _used(tokens_in: int = 0, tokens_out: int = 0) -> None:
    box = USAGE.get()
    if box is not None:
        box[0] += tokens_in
        box[1] += tokens_out


def _input_tokens(usage: dict) -> int:
    return sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


class LLMClient(Protocol):
    async def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        schema: dict | None = None,
        max_tokens: int = 1024,
    ) -> LLMResponse: ...

    def stream(
        self,
        messages: list[dict],
        *,
        system: str | None = None,
        max_tokens: int = 1024,
    ) -> AsyncIterator[str]: ...


def parse_json_text(text: str) -> Any:
    """Parse JSON from model text, tolerating ```json fences and surrounding prose."""
    t = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.DOTALL)
    if fence:
        t = fence.group(1)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start = t.find("{")
        if start != -1:  # the first whole object; small models sometimes add prose or a second one after it
            return json.JSONDecoder().raw_decode(t[start:])[0]
        raise


# ----------------------------------------------------------------------------


@dataclass
class MockLLM:
    """Deterministic fake. Queue scripted replies; falls back to `default`.

    Used in every test so nothing depends on a live model.
    """

    replies: deque[str] = field(default_factory=deque)
    default: str = "[mock reply]"
    calls: list[dict] = field(default_factory=list)

    def script(self, *texts: str) -> "MockLLM":
        self.replies.extend(texts)
        return self

    def _next(self) -> str:
        return self.replies.popleft() if self.replies else self.default

    async def complete(self, prompt, *, system=None, schema=None, max_tokens=1024):
        self.calls.append({"prompt": prompt, "system": system, "schema": schema})
        text = self._next()
        parsed = json.loads(text) if schema is not None else None
        return LLMResponse(
            text=text, parsed=parsed,
            tokens_in=len(prompt) // 4, tokens_out=len(text) // 4, model="mock",
        )

    async def stream(self, messages, *, system=None, max_tokens=1024):
        self.calls.append({"messages": messages, "system": system})
        text = self._next()
        for i in range(0, len(text), 8):
            yield text[i : i + 8]


# ----------------------------------------------------------------------------


@dataclass
class OllamaClient:
    model: str = "dolphin3"
    base_url: str = "http://127.0.0.1:11434"
    timeout: float = 600.0
    think: bool | None = None  # False disables thinking on reasoning models (e.g. qwen3)
    temperature: float | None = None  # None = the model's own default
    transport: Any = None  # httpx transport override, for tests

    def _body(self, messages, system, max_tokens, stream, schema=None) -> dict[str, Any]:
        msgs = ([{"role": "system", "content": system}] if system else []) + list(messages)
        body: dict[str, Any] = {
            "model": self.model, "messages": msgs, "stream": stream,
            "options": {"num_predict": max_tokens},
        }
        if self.temperature is not None:
            body["options"]["temperature"] = self.temperature
        if self.think is not None:
            body["think"] = self.think
        if schema is not None:
            body["format"] = schema  # Ollama constrains output to the JSON schema
        return body

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, transport=self.transport)

    async def complete(self, prompt, *, system=None, schema=None, max_tokens=1024):
        body = self._body([{"role": "user", "content": prompt}], system, max_tokens, False, schema)
        async with self._http() as http:
            r = await http.post(f"{self.base_url}/api/chat", json=body)
            r.raise_for_status()
            data = r.json()
        text = data["message"]["content"]
        return LLMResponse(
            text=text,
            parsed=parse_json_text(text) if schema is not None else None,
            tokens_in=data.get("prompt_eval_count", 0),
            tokens_out=data.get("eval_count", 0),
            cost_usd=0.0,  # local = free
            model=self.model,
        )

    async def stream(self, messages, *, system=None, max_tokens=1024):
        body = self._body(messages, system, max_tokens, True)
        async with self._http() as http:
            async with http.stream("POST", f"{self.base_url}/api/chat", json=body) as r:
                if r.status_code >= 400:
                    raise RuntimeError(f"ollama {r.status_code}: {(await r.aread()).decode()[:300]}")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if chunk.get("done"):
                        _used(chunk.get("prompt_eval_count", 0), chunk.get("eval_count", 0))
                        break


# ----------------------------------------------------------------------------


_TOKEN: tuple[float, str] = (0.0, "")


def cli_access_token() -> str:
    """The sign-in token from `ant auth login` (the CLI refreshes it). Empty if the CLI or sign-in is missing."""
    global _TOKEN
    if _TOKEN[1] and time.time() - _TOKEN[0] < 300:
        return _TOKEN[1]
    try:
        out = subprocess.run(["ant", "auth", "print-credentials", "--access-token"], capture_output=True,
                             text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    token = out.stdout.strip() if out.returncode == 0 else ""
    _TOKEN = (time.time(), token) if token else (0.0, "")
    return token


@dataclass
class AnthropicClient:
    """Claude via the Messages API. Uses ANTHROPIC_API_KEY (or api_key=), else the `ant auth login` sign-in."""

    model: str = "claude-sonnet-5-5"
    api_key: str | None = None
    base_url: str = "https://api.anthropic.com"
    timeout: float = 300.0
    transport: Any = None  # httpx transport override, for tests
    thinking: bool = False  # leave hidden reasoning off (Haiku, Sonnet 5.5) so small max_tokens limits still leave an answer

    def _headers(self) -> dict[str, str]:
        key = self.api_key or os.environ.get("ANTHROPIC_API_KEY")
        if key:
            return {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        token = cli_access_token()
        if not token:
            raise RuntimeError("No Claude credentials: export ANTHROPIC_API_KEY, or install the `ant` CLI and run "
                               "`ant auth login`")
        return {"authorization": f"Bearer {token}", "anthropic-version": "2023-06-01",
                "content-type": "application/json"}

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, transport=self.transport)

    def _body(self, messages, system, max_tokens, stream) -> dict[str, Any]:
        body: dict[str, Any] = {"model": self.model, "max_tokens": max_tokens,
                                "messages": list(messages)}
        if system:
            body["system"] = system
        if stream:
            body["stream"] = True
        # Hidden thinking comes out of max_tokens (and the bill) and can cut a reply off, so it is left off.
        if not self.thinking and "haiku" in self.model:
            body["thinking"] = {"type": "disabled"}
        elif not self.thinking and self.model == "claude-sonnet-5-5":
            body["thinking"] = {"type": "between_tools"}  # how this one model turns it off; others reject it
        return body

    async def complete(self, prompt, *, system=None, schema=None, max_tokens=1024):
        if schema is not None:
            system = (system + "\n\n" if system else "") + (
                "Respond with ONLY a JSON object matching this JSON schema, no prose:\n"
                + json.dumps(schema))
        body = self._body([{"role": "user", "content": prompt}], system, max_tokens, False)
        async with self._http() as http:
            r = await http.post(f"{self.base_url}/v1/messages", json=body, headers=self._headers())
            if r.status_code >= 400:
                raise RuntimeError(f"anthropic {r.status_code}: {r.text[:300]}")
            data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage", {})
        _used(_input_tokens(usage), usage.get("output_tokens", 0))
        return LLMResponse(
            text=text,
            parsed=parse_json_text(text) if schema is not None else None,
            tokens_in=usage.get("input_tokens", 0),
            tokens_out=usage.get("output_tokens", 0),
            model=self.model,
        )

    async def stream(self, messages, *, system=None, max_tokens=1024):
        body = self._body(messages, system, max_tokens, True)
        async with self._http() as http:
            async with http.stream("POST", f"{self.base_url}/v1/messages", json=body,
                                   headers=self._headers()) as r:
                if r.status_code >= 400:
                    raise RuntimeError(f"anthropic {r.status_code}: {(await r.aread()).decode()[:300]}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    evt = json.loads(line[5:].strip())
                    if evt.get("type") == "message_start":
                        _used(_input_tokens(evt.get("message", {}).get("usage", {})))
                    elif evt.get("type") == "message_delta":  # the final, total output count
                        _used(0, evt.get("usage", {}).get("output_tokens", 0))
                    if evt.get("type") == "content_block_delta":
                        delta = evt.get("delta", {})
                        if delta.get("type") == "text_delta":
                            yield delta.get("text", "")
