"""Role -> lane routing with escalation on retry."""

from __future__ import annotations

from .config import Config, ModelSpec
from .llm import AnthropicClient, LLMClient, OllamaClient


def make_client(spec: ModelSpec) -> LLMClient:
    if spec.provider == "ollama":
        kwargs = {"base_url": spec.base_url} if spec.base_url else {}
        return OllamaClient(model=spec.model, think=spec.think, temperature=spec.temperature, **kwargs)
    if spec.provider == "anthropic":
        kwargs = {"base_url": spec.base_url} if spec.base_url else {}
        return AnthropicClient(model=spec.model, **kwargs)  # key from ANTHROPIC_API_KEY
    raise ValueError(
        f"provider {spec.provider!r} (lane {spec.name!r}) is not implemented yet"
    )


class Router:
    def __init__(self, cfg: Config, clients: dict[str, LLMClient] | None = None):
        self.cfg = cfg
        self._clients = dict(clients or {})  # tests inject MockLLMs here

    def lane_for(self, role: str, attempt: int) -> str:
        """attempt is 0-based; later attempts escalate along the role's lane list."""
        try:
            lanes = self.cfg.roles[role]
        except KeyError:
            raise KeyError(f"no lanes configured for role {role!r}") from None
        return lanes[min(attempt, len(lanes) - 1)]

    def client(self, lane: str) -> LLMClient:
        if lane not in self._clients:
            self._clients[lane] = make_client(self.cfg.models[lane])
        return self._clients[lane]
