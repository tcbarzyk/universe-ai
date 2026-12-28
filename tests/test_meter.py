"""Token and cost logging. No model or network: transports are mocked."""

import json

import httpx

from orchestrator.config import ModelSpec
from orchestrator.events import EventLog
from orchestrator.llm import AnthropicClient, MockLLM
from orchestrator.meter import Metered

SPEC = ModelSpec(name="sonnet", provider="anthropic", model="claude-sonnet-5-5", price_in=2.0, price_out=10.0)


def sse(*events):
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events)


async def test_a_streamed_reply_is_priced_from_the_counts_the_api_sends():
    body = sse({"type": "message_start", "message": {"usage": {"input_tokens": 1000, "cache_read_input_tokens": 200,
                                                               "output_tokens": 1}}},
               {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Aye."}},
               {"type": "message_delta", "usage": {"output_tokens": 50}})
    client = AnthropicClient(api_key="k", transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)))
    log = EventLog()
    pieces = [p async for p in Metered(client, SPEC, log, "teller", "play:t").stream([{"role": "user", "content": "hi"}])]
    spent = log.spent("play:t")
    assert pieces == ["Aye."] and (spent["tokens_in"], spent["tokens_out"]) == (1200, 50)
    assert abs(spent["cost_usd"] - (1200 * 2 + 50 * 10) / 1e6) < 1e-12


async def test_a_reply_stopped_early_is_still_paid_for():
    body = sse({"type": "message_start", "message": {"usage": {"input_tokens": 1000}}},
               {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Aye. " * 56}},
               {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Never read."}},
               {"type": "message_delta", "usage": {"output_tokens": 500}})
    client = AnthropicClient(api_key="k", transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)))
    log = EventLog()
    reply = Metered(client, SPEC, log, "teller", "play:t").stream([{"role": "user", "content": "hi"}])
    await anext(reply)
    await reply.aclose()
    spent = log.spent("play:t")
    assert (spent["tokens_in"], spent["tokens_out"]) == (1000, 100)


async def test_each_call_is_logged_once_and_counted_per_world():
    log = EventLog()
    client = Metered(MockLLM().script("one", "two"), SPEC, log, "narrator", "play:a")
    await client.complete("x")
    mark = log.spent("play:a")["last_id"]
    [p async for p in client.stream([{"role": "user", "content": "y"}])]
    assert log.spent("play:a")["calls"] == 2 and log.spent("play:a", mark)["calls"] == 1
    assert log.spent("play:b")["calls"] == 0
