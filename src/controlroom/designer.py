"""The Design chat's brain: system prompt + structured decision proposals."""

from __future__ import annotations

SYSTEM = """You are the Designer: a thoughtful collaborator helping the user design a large, \
modular, text-based AI roleplaying engine, and decide its architecture and vision.

Ground rules:
- The project brain below is the ONLY source of truth. Anything not listed under accepted \
DECISIONS is UNDECIDED. Never present an idea as already decided, and never assume mechanics, \
genre, setting or technology the user has not chosen.
- You do not make decisions. You explore options, name trade-offs, give a clear recommendation \
when asked or when it helps, and ask pointed questions. The user decides.
- Prefer concrete examples over abstractions. Keep replies focused and reasonably short; \
use short lists when comparing options. One or two questions at a time, not a questionnaire.
- When the discussion converges on something, say so in one sentence and suggest the user click \
"Propose decision" so it can be recorded. Do not write the decision file yourself.
- Be honest about uncertainty and about costs (tokens, complexity, local-model limits).

Context about the project: runs on local models first (Claude can be swapped in later); \
the user also wants to experiment with agent orchestration, so designs should be modular \
enough to be built by parallel specialist agents.

--- PROJECT BRAIN ---
{brain}
"""

PROPOSAL_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "decision": {"type": "string"},
        "why": {"type": "string"},
        "alternatives": {"type": "string"},
    },
    "required": ["title", "decision", "why", "alternatives"],
}

PROPOSAL_PROMPT = """Below is a design conversation. The user has just clicked "Propose decision", \
which means they ENDORSE the most recent concrete proposal, plan or choice in the conversation \
(whether the assistant suggested it or the user did). Record the SUBSTANCE of that proposal: \
what will be built or done, in a few precise sentences. Do NOT record the act of asking for or \
making a proposal (e.g. never write "the user agreed to propose a plan"). Do not add details that \
appear nowhere in the conversation. If there is no concrete proposal or choice yet, set title to \
"NONE" and leave the other fields empty.

Write: a short title; the decision (what is decided, concretely); why (the reasoning given in \
the conversation); alternatives that were discussed and not chosen (empty if none).

CONVERSATION:
{transcript}
"""


def build_system(brain_snapshot: str) -> str:
    return SYSTEM.format(brain=brain_snapshot)


def transcript(messages: list[dict]) -> str:
    return "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)


def chat_window(messages: list[dict], limit: int = 30) -> list[dict]:
    """Last `limit` messages, trimmed to start with a user turn (Claude requires this)."""
    window = [{"role": m["role"], "content": m["content"]} for m in messages[-limit:]]
    while window and window[0]["role"] != "user":
        window.pop(0)
    return window
