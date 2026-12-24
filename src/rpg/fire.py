"""Burning, as something that goes on for a while: it can be watched, spreads to what it touches, and can be put out."""

from __future__ import annotations

SPREADS, DYING, OUT = 2, 3, 4  # turns a thing has been burning
TOUCHING = ("on", "in", "under", "against")  # beside and behind are near, not touching


def stage(age: int) -> str:
    return "only just caught" if not age else "burning fiercely" if age < DYING else "dying down"


def touching(placed: dict[str, list[str]], iid: str) -> list[str]:
    """Everything recorded as touching it, whichever rests on the other."""
    out = [k for k, (how, other) in placed.items() if other == iid and how in TOUCHING]
    if iid in placed and placed[iid][0] in TOUCHING:
        out.append(placed[iid][1])
    return out
