"""Who a character is: the six stats, one list of skills, talents, appearance and ready-made characters.

The same in every town, so a character means the same thing wherever they go. Nothing setting-specific here.
A character's personality is never set: it is whatever the player does."""

from __future__ import annotations

from orchestrator.llm import LLMClient
from .module import SKILL_STAT as SKILLS
from .module import SLOTS, STATS, ModuleDef
AVERAGE, LOWEST, HIGHEST = 2, 1, 3
POINTS = AVERAGE * len(STATS) + 1  # all average, raise two, lower one
PICKS = 2  # skills trained at the start
MOST_TALENTS = 5

TALENTS = {
    "read_them": ("Read them", "Once a day for each person: learn whether they are holding something back, not what. "
                  "Type \"read\" and their name."),
    "silver_tongue": ("Silver tongue", "Once a day: a failed attempt to persuade is rolled again."),
    "good_name": ("Good name", "People meeting you for the first time are already friendly: they have heard of you."),
    "sharp_eyes": ("Sharp eyes", "Coming into a place, you are told when something there is worth searching for."),
    "light_fingers": ("Light fingers", "Once a day: a theft that needs no roll."),
    "quiet_feet": ("Quiet feet", "Once a day: a failed attempt to sneak is rolled again."),
    "still_breathing": ("Still breathing", "Once a day: stay on your feet when you should fall."),
}

# what a person looks like, and nothing about what they are like
APPEARANCE = {
    "age": ["late teens", "twenties", "mid-thirties", "fifties", "seventies"],
    "height": ["very short", "short", "average height", "tall", "very tall"],
    "build": ["thin", "slight", "average", "stocky", "muscular", "heavy"],
    "skin": ["pale", "fair", "olive", "light brown", "brown", "dark brown", "black"],
    "hair": ["short black", "long brown", "curly red", "straight blonde", "grey, tied back", "shaved head"],
    "eyes": ["brown", "blue", "green", "grey", "hazel"],
    "face": ["clean-shaven", "stubble", "full beard", "moustache", "freckles", "broken nose"],
    "marks": ["a scar through one eyebrow", "a burn scar on the left hand", "a tattoo on one forearm", "a gap tooth"],
}

# what goes where, by the last word of its name, for anything nobody has given a place
GOES = {"head": "hat cap helmet hood veil crown bonnet", "face": "glasses spectacles mask goggles eyepatch",
        "neck": "necklace pendant scarf amulet locket chain", "body": "shirt dress blouse tunic jumper sweatshirt vest gown",
        "over": "coat jacket cloak cardigan raincoat armour armor overall apron robe shawl habit mail",
        "hands": "gloves mittens gauntlets", "ring1": "ring signet", "legs": "trousers skirt jeans shorts breeches",
        "feet": "boots shoes sandals slippers"}


def slot_for(name: str) -> str:
    """Where this would be worn, or "" if it is not something worn."""
    last = (name.lower().split() or [""])[-1]
    return next((slot for slot, words in GOES.items() if last in words.split()), "")


def describe(appearance: dict) -> str:
    """One plain line of what someone looks like, from the parts that were filled in."""
    out = []
    for part in APPEARANCE:
        if not (v := " ".join(str(appearance.get(part) or "").split())[:80].rstrip(".")):
            continue
        v = v[0].lower() + v[1:]  # parts run on into one line
        low = v.lower()
        if part == "build" and "build" not in low:
            v += " build"
        elif part == "skin" and "skin" not in low:
            v += " skin"
        elif part == "hair" and not any(w in low for w in ("hair", "head", "bald")):
            v += " hair"
        elif part == "eyes" and "eye" not in low:
            v += " eyes"
        out.append(v)
    return ", ".join(out)


# pick and play; a town's own backgrounds add who knows you
PRESETS = {
    "talker": {"label": "The talker", "stats": {"Charisma": 3, "Wisdom": 3, "Strength": 1},
               "skills": ["Persuasion", "Lore"], "talent": "silver_tongue",
               "appearance": {"age": "twenties", "height": "average height", "build": "slight", "skin": "brown",
                              "hair": "short black", "eyes": "brown", "face": "clean-shaven"},
               "wear": {"over": "smart jacket", "body": "white shirt", "legs": "dark trousers", "feet": "polished shoes"}},
    "sneak": {"label": "The quiet one", "stats": {"Dexterity": 3, "Wisdom": 3, "Charisma": 1},
              "skills": ["Sneaking", "Craft"], "talent": "light_fingers",
              "appearance": {"age": "late teens", "height": "short", "build": "thin", "skin": "pale",
                             "hair": "straight mousy", "eyes": "grey", "face": "freckles"},
              "wear": {"over": "dark coat", "body": "grey jumper", "legs": "black jeans", "feet": "soft shoes"}},
    "fixer": {"label": "The fixer", "stats": {"Strength": 3, "Constitution": 3, "Intelligence": 1},
              "skills": ["Craft", "Fighting"], "talent": "still_breathing",
              "appearance": {"age": "forties", "height": "tall", "build": "heavy", "skin": "fair",
                             "hair": "shaved head", "eyes": "blue", "face": "greying stubble, broken nose"},
              "wear": {"over": "work jacket", "body": "check shirt", "legs": "canvas trousers", "feet": "heavy boots",
                       "hands": "leather gloves"}},
    "scholar": {"label": "The scholar", "stats": {"Intelligence": 3, "Wisdom": 3, "Constitution": 1},
                "skills": ["Lore", "Healing"], "talent": "sharp_eyes",
                "appearance": {"age": "fifties", "height": "tall", "build": "thin", "skin": "olive",
                               "hair": "grey, tied back", "eyes": "green", "face": "deep lines"},
                "wear": {"face": "round glasses", "over": "long cardigan", "body": "linen shirt", "legs": "wool skirt",
                         "feet": "flat shoes"}},
}


def stats(chosen: dict | None = None) -> dict[str, int]:
    return {s: (chosen or {}).get(s, AVERAGE) for s in STATS}


def check(build: dict) -> str:
    """Why these choices cannot make a character, or "" when they can."""
    chosen = build.get("stats") or {}
    if set(chosen) - set(STATS):
        return f"The stats are {', '.join(STATS)}."
    full = stats(chosen)
    if any(not isinstance(v, int) or not LOWEST <= v <= HIGHEST for v in full.values()):
        return f"Each stat is from {LOWEST} to {HIGHEST}."
    if sum(full.values()) > POINTS:
        return f"Too many points: the six stats may add up to {POINTS} at most."
    skills = build.get("skills") or []
    if len(set(skills)) != len(skills) or len(skills) > PICKS or set(skills) - set(SKILLS):
        return f"Choose up to {PICKS} different skills from: {', '.join(SKILLS)}."
    if build.get("talent") and build["talent"] not in TALENTS:
        return "There is no such talent."
    if set(build.get("wear") or {}) - set(SLOTS):
        return f"You can wear things on: {', '.join(dict.fromkeys(SLOTS.values())).lower()}."
    if set(build.get("appearance") or {}) - set(APPEARANCE):
        return f"Appearance is: {', '.join(APPEARANCE)}."
    return ""


def tidy(build: dict) -> dict:
    """Bend whatever was suggested into something allowed. Used on what a model drafts; a person is told instead."""
    chosen = build.get("stats") if isinstance(build.get("stats"), dict) else {}
    full = {s: max(LOWEST, min(HIGHEST, v)) if isinstance(v := chosen.get(s), int) else AVERAGE for s in STATS}
    while sum(full.values()) > POINTS:  # take from the highest, last listed first
        full[max(reversed(STATS), key=lambda s: full[s])] -= 1
    words = lambda key, n: " ".join(str(build.get(key) or "").split())[:n]
    part = lambda key: build.get(key) if isinstance(build.get(key), dict) else {}
    short = lambda x, n: " ".join(str(x or "").split())[:n]
    return {"name": words("name", 40), "past": words("past", 500), "aim": words("aim", 200), "stats": full,
            "skills": list(dict.fromkeys(s for s in build.get("skills") or [] if s in SKILLS))[:PICKS],
            "talent": build.get("talent") if build.get("talent") in TALENTS else "",
            "appearance": {k: short(v, 80) for k, v in part("appearance").items() if k in APPEARANCE and short(v, 80)},
            "wear": {k: short(v, 60) for k, v in part("wear").items() if k in SLOTS and short(v, 60)}}


DRAFT = """Turn a player's description of their character in a text adventure into a character sheet. Reply as JSON only.
The game is set in {setting}. Keep to what such a place allows: someone claiming powers it does not have is a person \
who claims them. Never invent facts about the town or the people in it.
stats: each of {stats} is 1 (weak), 2 (ordinary) or 3 (strong). Usually two are 3 and one is 1.
skills: up to {picks} of {skills}.
talent: one of {talents}; pick what fits.
appearance: only what a photograph would show ({parts}), never what they are like. Fill every part, inventing to \
fit what they wrote.
wear: what they have on or hold, as short names, by place: {slots}. Fill at least body, legs and feet.
past and aim: only what they said.

The player wrote: {text}"""

def _words(keys) -> dict:
    return {"type": "object", "properties": {k: {"type": "string"} for k in keys}}


SCHEMA = {"type": "object", "required": ["stats", "skills", "appearance", "wear"], "properties": {
    "name": {"type": "string"}, "past": {"type": "string"}, "aim": {"type": "string"},
    "stats": {"type": "object", "properties": {s: {"type": "integer"} for s in STATS}},
    "skills": {"type": "array", "items": {"type": "string"}}, "talent": {"type": "string"},
    "appearance": _words(APPEARANCE), "wear": _words(SLOTS)}}


async def draft(client: LLMClient, module: ModuleDef, text: str) -> dict:
    resp = await client.complete(DRAFT.format(
        setting=module.setting.description, stats=", ".join(STATS), skills=", ".join(SKILLS), picks=PICKS,
        talents="; ".join(f"{k} ({d})" for k, (_, d) in TALENTS.items()),
        parts=", ".join(APPEARANCE), slots=", ".join(SLOTS), text=text[:1500]),
        schema=SCHEMA, max_tokens=700)
    return tidy(resp.parsed if isinstance(resp.parsed, dict) else {})
