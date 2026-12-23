"""The dice: character sheet, difficulty, and the roll. Pure functions; no model, no setting words.

A roll is 2d6 + ability + skill (+ bonuses) against a difficulty number. How far the total is from the number
decides the tier. The dice come from a seeded generator and are stored in the event, so replays never re-roll.
"""

from __future__ import annotations

import random

from .module import ModuleDef

TIERS = ("bad failure", "failure with a cost", "success", "full success")


def tier(total: int, target: int) -> str:
    margin = total - target
    return TIERS[3] if margin >= 4 else TIERS[2] if margin >= 0 else TIERS[1] if margin >= -3 else TIERS[0]


HARM = {  # (danger, tier) -> wound steps
    ("low", "bad failure"): 1,
    ("high", "failure with a cost"): 1, ("high", "bad failure"): 2,
}


def harm_steps(danger: str, result_tier: str) -> int:
    return HARM.get((danger, result_tier), 0)


def settle(wound: int, steps: int, last: int) -> tuple[int, bool]:
    """New wound level and whether it killed. One mishap can never jump past the level just before dying;
    from that level any further harm leaves you dying, and harm while dying kills."""
    if steps <= 0:
        return wound, False
    if wound >= last:
        return last, True
    return min(wound + steps, last - 1) if wound < last - 1 else last, False


def sheet(module: ModuleDef, traits: list[str], gains: dict[str, int] | None = None) -> dict:
    """Abilities, skills and the traits behind them. Everything is derived, nothing is stored but the traits."""
    r = module.rules
    abilities = {a: r.base for a in r.abilities}
    skills = {s: 0 for s in r.skills}
    for tid in traits:
        for name, bonus in module.traits[tid].bonuses.items():
            if name in abilities:
                abilities[name] += bonus
            else:
                skills[name] += bonus
    for name, bonus in (gains or {}).items():
        skills[name] = skills.get(name, 0) + bonus
    return {"abilities": abilities, "skills": skills,
            "traits": [{"id": t, "name": module.traits[t].name, "description": module.traits[t].description,
                        "bonuses": module.traits[t].bonuses} for t in traits]}


def roll(module: ModuleDef, traits: list[str], ability: str, skill: str, difficulty: str, seed: str,
         modifier: int = 0, gains: dict[str, int] | None = None) -> dict:
    """Make one roll. Returns the full breakdown to store in the event."""
    s = sheet(module, traits, gains)
    dice = random.Random(seed)
    d1, d2 = dice.randint(1, 6), dice.randint(1, 6)
    a, k = s["abilities"][ability], s["skills"].get(skill, 0) if skill else 0
    target = module.rules.difficulties[difficulty]
    total = d1 + d2 + a + k + modifier
    return {"ability": ability, "skill": skill, "difficulty": difficulty, "target": target,
            "dice": [d1, d2], "ability_value": a, "skill_value": k, "modifier": modifier, "total": total, "tier": tier(total, target)}
