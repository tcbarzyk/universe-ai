"""Spend ledger with a hard cap.

Callers `reserve` a worst-case estimate *before* a model call and `settle` with real
usage after. In-flight reservations count against the cap, so concurrent workers
cannot overshoot it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    pass


@dataclass
class Entry:
    task_id: str
    lane: str
    tokens_in: int
    tokens_out: int
    cost_usd: float


@dataclass
class Ledger:
    max_usd: float
    prices: dict[str, tuple[float, float]]  # lane -> (USD/MTok in, USD/MTok out)
    spent: float = 0.0
    reserved: float = 0.0
    entries: list[Entry] = field(default_factory=list)

    def cost(self, lane: str, tokens_in: int, tokens_out: int) -> float:
        pin, pout = self.prices.get(lane, (0.0, 0.0))
        return (tokens_in * pin + tokens_out * pout) / 1_000_000

    def estimate(self, lane: str, prompt: str, max_tokens: int) -> float:
        """Worst case: ~4 chars/token in, and the model uses every output token."""
        return self.cost(lane, len(prompt) // 4 + 1, max_tokens)

    def reserve(self, amount: float) -> float:
        if self.spent + self.reserved + amount > self.max_usd + 1e-12:
            raise BudgetExceeded(
                f"cap ${self.max_usd:.4f}: spent ${self.spent:.4f} + "
                f"in-flight ${self.reserved:.4f} + next ${amount:.4f}"
            )
        self.reserved += amount
        return amount

    def release(self, reservation: float) -> None:
        self.reserved = max(self.reserved - reservation, 0.0)

    def settle(self, reservation: float, task_id: str, lane: str,
               tokens_in: int, tokens_out: int) -> float:
        self.release(reservation)
        cost = self.cost(lane, tokens_in, tokens_out)
        self.spent += cost
        self.entries.append(Entry(task_id, lane, tokens_in, tokens_out, cost))
        return cost
