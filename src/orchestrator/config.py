"""Orchestrator configuration: model lanes, role routing, budget, concurrency.

Loaded from `orchestrator.toml`. Prices are USD per million tokens; local models are 0.
A *role* maps to an ordered list of lanes; attempt N uses lane min(N, last), so a
failing task escalates to a stronger model on retry.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelSpec:
    name: str  # lane name, e.g. "local", "haiku"
    provider: str  # "ollama" today; "anthropic" / "gemini" later
    model: str
    price_in: float = 0.0
    price_out: float = 0.0
    base_url: str | None = None
    think: bool | None = None  # ollama only: False turns off thinking for reasoning models
    temperature: float | None = None  # ollama only: higher = more varied wording; None = the model's default


@dataclass
class Config:
    models: dict[str, ModelSpec]
    roles: dict[str, list[str]]
    max_usd: float = 1.0
    concurrency: int = 2
    max_attempts: int = 3
    max_tokens: int = 1024

    @classmethod
    def from_dict(cls, d: dict) -> "Config":
        models = {n: ModelSpec(name=n, **m) for n, m in d.get("models", {}).items()}
        roles = {r: list(v) for r, v in d.get("roles", {}).items()}
        for role, lanes in roles.items():
            if not lanes:
                raise ValueError(f"role {role!r} has no lanes")
            for lane in lanes:
                if lane not in models:
                    raise ValueError(f"role {role!r} references unknown model {lane!r}")
        budget, run = d.get("budget", {}), d.get("run", {})
        return cls(
            models=models,
            roles=roles,
            max_usd=float(budget.get("max_usd", 1.0)),
            concurrency=int(run.get("concurrency", 2)),
            max_attempts=int(run.get("max_attempts", 3)),
            max_tokens=int(run.get("max_tokens", 1024)),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        return cls.from_dict(tomllib.loads(Path(path).read_text()))
