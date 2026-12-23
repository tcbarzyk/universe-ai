"""Ollama and Anthropic providers against fake HTTP servers (httpx.MockTransport)."""

import json

import httpx
import pytest

from orchestrator.config import Config
from orchestrator.llm import AnthropicClient, OllamaClient, parse_json_text
from orchestrator.router import Router


def test_temperature_is_sent_only_when_set():
    from orchestrator.llm import OllamaClient
    assert "temperature" not in OllamaClient()._body([], None, 10, False)["options"]
    assert OllamaClient(temperature=0.9)._body([], None, 10, False)["options"]["temperature"] == 0.9


def test_parse_json_text_tolerates_fences_and_prose():
    assert parse_json_text('{"a": 1}') == {"a": 1}
    assert parse_json_text('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_text('Sure! Here you go: {"a": 1} Hope that helps.') == {"a": 1}
    with pytest.raises(json.JSONDecodeError):
        parse_json_text("no json here")


async def test_anthropic_complete_request_and_response():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["headers"], seen["body"] = str(req.url), req.headers, json.loads(req.content)
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": '{"ok": true}'}],
            "usage": {"input_tokens": 12, "output_tokens": 5}})

    c = AnthropicClient(model="claude-haiku-5-5", api_key="k", transport=httpx.MockTransport(handler))
    r = await c.complete("hello", system="be brief", schema={"type": "object"}, max_tokens=50)
    assert r.parsed == {"ok": True} and (r.tokens_in, r.tokens_out) == (12, 5)
    assert seen["url"].endswith("/v1/messages")
    assert seen["headers"]["x-api-key"] == "k" and seen["headers"]["anthropic-version"]
    assert seen["body"]["model"] == "claude-haiku-5-5" and seen["body"]["max_tokens"] == 50
    assert "JSON schema" in seen["body"]["system"] and "be brief" in seen["body"]["system"]
    assert seen["body"]["messages"] == [{"role": "user", "content": "hello"}]


async def test_anthropic_stream_parses_sse():
    sse = (
        'event: message_start\ndata: {"type":"message_start"}\n\n'
        'event: content_block_delta\ndata: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hel"}}\n\n'
        'event: content_block_delta\ndata: {"type":"content_block_delta","delta":{"type":"text_delta","text":"lo"}}\n\n'
        'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    )
    c = AnthropicClient(api_key="k", transport=httpx.MockTransport(
        lambda req: httpx.Response(200, content=sse.encode())))
    out = [p async for p in c.stream([{"role": "user", "content": "hi"}])]
    assert "".join(out) == "Hello"


async def test_anthropic_errors_are_readable(monkeypatch):
    from orchestrator import llm
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "cli_access_token", lambda: "")  # no sign-in either: never touch the real one
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        await AnthropicClient().complete("x")
    c = AnthropicClient(api_key="k", transport=httpx.MockTransport(
        lambda req: httpx.Response(401, json={"error": {"message": "invalid x-api-key"}})))
    with pytest.raises(RuntimeError, match="401"):
        await c.complete("x")


async def test_ollama_stream_and_think_flag():
    seen = {}
    lines = [{"message": {"content": "Hi"}, "done": False},
             {"message": {"content": " there"}, "done": False},
             {"message": {"content": ""}, "done": True}]

    def handler(req: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    c = OllamaClient(model="qwen3:14b", think=False, transport=httpx.MockTransport(handler))
    out = [p async for p in c.stream([{"role": "user", "content": "yo"}], system="sys")]
    assert "".join(out) == "Hi there"
    assert seen["body"]["think"] is False and seen["body"]["stream"] is True
    assert seen["body"]["messages"][0] == {"role": "system", "content": "sys"}


def test_swapping_a_role_to_claude_is_config_only():
    cfg = Config.from_dict({
        "models": {"local": {"provider": "ollama", "model": "qwen3:14b"},
                   "sonnet": {"provider": "anthropic", "model": "claude-sonnet-5-5",
                              "price_in": 2.0, "price_out": 10.0}},
        "roles": {"designer": ["sonnet"]},
    })
    client = Router(cfg).client(Router(cfg).lane_for("designer", 0))
    assert isinstance(client, AnthropicClient) and client.model == "claude-sonnet-5-5"


def test_without_a_key_the_ant_sign_in_token_is_used(monkeypatch):
    from orchestrator import llm
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_TOKEN", (0.0, ""))
    monkeypatch.setattr(llm.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "tok123\n"})())
    h = llm.AnthropicClient()._headers()
    assert h["authorization"] == "Bearer tok123" and "x-api-key" not in h


def test_no_key_and_no_cli_is_a_clear_error(monkeypatch):
    from orchestrator import llm
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_TOKEN", (0.0, ""))
    def missing(*a, **k): raise FileNotFoundError("ant")
    monkeypatch.setattr(llm.subprocess, "run", missing)
    with pytest.raises(RuntimeError, match="ant auth login"):
        llm.AnthropicClient()._headers()


def test_thinking_is_switched_off_the_way_each_model_accepts():
    msg = [{"role": "user", "content": "x"}]
    assert AnthropicClient(model="claude-haiku-5-5")._body(msg, None, 10, False)["thinking"] == {"type": "disabled"}
    assert AnthropicClient(model="claude-sonnet-5-5")._body(msg, None, 10, False)["thinking"] == {"type": "between_tools"}
    assert "thinking" not in AnthropicClient(model="claude-opus-5-5")._body(msg, None, 10, False)
