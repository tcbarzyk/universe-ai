"""Load a game module (a data package) and validate it. Nothing here is setting-specific."""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # catch typos in module files


class Place(_Strict):
    name: str
    description: str
    aliases: list[str] = []  # other words people use for it
    crowd: str = ""  # unnamed people visibly about; any of them can become a person
    known: bool = False  # part of the basic local layout: every character knows it exists and where it is
    x: float | None = None  # where it sits on the player's map (any units); all or none of the places need them
    y: float | None = None


class PathDef(_Strict):
    between: tuple[str, str]
    minutes: int = Field(gt=0)


class Person(_Strict):
    name: str
    place: str
    description: str
    want: str = ""
    private: str = ""  # never shown to the player
    aliases: list[str] = []
    knows: list[str] = []  # what they know or believe (not all of it true)
    background: str = ""  # their past as plain fact: origin, family, how they came to be here
    temperament: str = ""  # how they carry themselves and treat people
    voice: str = ""  # how they talk
    lines: list[str] = []  # two or three sample lines in their own voice


class Item(_Strict):
    name: str
    place: str
    description: str
    portable: bool = True


class Rules(_Strict):
    """The dice rules a module uses. The roll itself (2d6 + ability + skill vs a difficulty) lives in the engine."""

    abilities: list[str] = []
    skills: list[str] = []
    base: int = 2  # every ability starts here
    max_traits: int = 2
    difficulties: dict[str, int] = {"easy": 6, "routine": 8, "hard": 10, "extreme": 12}
    wounds: list[str] = ["Fine", "Scratched", "Wounded", "Badly wounded", "Dying"]  # last one is "dying", then death
    wound_penalties: list[int] = [0, 0, -1, -2, -3]  # added to every roll at that level
    rest_minutes: int = 480  # rest this long to recover one level; also the wait between tending attempts


class Trait(_Strict):
    name: str
    description: str
    bonuses: dict[str, int] = {}  # ability or skill name -> bonus


class Link(_Strict):
    """An authored fact tying two people or things together, e.g. kinship."""

    a: str
    b: str
    text: str  # one plain sentence naming both, e.g. "Rafe is Isa's younger brother."


class Setting(_Strict):
    """What the engine's prompts need to know about this module's world. All wording lives here, not in the engine."""

    description: str = "a place in a story world"  # completes "a person in ..."
    speech: str = "Speak plainly and naturally, in the way this person and their world would."
    look: str = ""  # extra guidance for describing things up close (era, tone, magic level)
    never_in_crowds: list[str] = []  # last words of people who must never be picked out of a crowd
    never_found: list[str] = []  # words for things that must be authored, never improvised


class ModuleDef(_Strict):
    id: str
    name: str
    intro: str
    start: str
    start_minute: int = 480
    setting: Setting = Setting()
    rules: Rules = Rules()
    traits: dict[str, Trait] = {}
    links: list[Link] = []
    threads: list[str] = []  # troubles everyone has heard of; new people are tied to them
    places: dict[str, Place]
    paths: list[PathDef]
    people: dict[str, Person] = {}
    items: dict[str, Item] = {}

    @model_validator(mode="after")
    def _references_exist(self) -> "ModuleDef":
        def need(place: str, what: str) -> None:
            if place not in self.places:
                raise ValueError(f"{what} refers to unknown place {place!r}")

        need(self.start, "start")
        for p in self.paths:
            for end in p.between:
                need(end, "path")
        for pid, person in self.people.items():
            if person.place:  # an empty place means off-stage: real, but not anywhere you can walk to yet
                need(person.place, f"person {pid!r}")
        for iid, item in self.items.items():
            need(item.place, f"item {iid!r}")

        if len(self.rules.wounds) != len(self.rules.wound_penalties) or len(self.rules.wounds) < 3:
            raise ValueError("rules.wounds and rules.wound_penalties must match and have at least three levels")
        known = set(self.rules.abilities) | set(self.rules.skills)
        for tid, trait in self.traits.items():
            for name in trait.bonuses:
                if name not in known:
                    raise ValueError(f"trait {tid!r} gives a bonus to unknown ability or skill {name!r}")
        for link in self.links:
            for end in (link.a, link.b):
                if end not in self.people and end not in self.items:
                    raise ValueError(f"link refers to unknown thing {end!r}")

        seen, frontier = {self.start}, [self.start]
        while frontier:
            here = frontier.pop()
            for p in self.paths:
                if here in p.between:
                    other = p.between[1] if p.between[0] == here else p.between[0]
                    if other not in seen:
                        seen.add(other)
                        frontier.append(other)
        unreachable = set(self.places) - seen
        if unreachable:
            raise ValueError(f"places unreachable from start: {sorted(unreachable)}")
        return self

    def positions(self) -> dict[str, tuple[float, float]]:
        """Map positions: the author's x,y if every place has them, else a simple layout by distance from the start."""
        if all(p.x is not None and p.y is not None for p in self.places.values()):
            return {i: (p.x, p.y) for i, p in self.places.items()}
        depth, frontier = {self.start: 0}, [self.start]
        while frontier:
            here = frontier.pop(0)
            for nxt in self.exits(here):
                if nxt not in depth:
                    depth[nxt] = depth[here] + 1
                    frontier.append(nxt)
        rows: dict[int, list[str]] = {}
        for i, d in depth.items():
            rows.setdefault(d, []).append(i)
        return {i: (k * 2.0, d * 2.0) for d, ids in rows.items() for k, i in enumerate(ids)}

    def exits(self, place: str) -> dict[str, int]:
        """destination place id -> travel minutes."""
        out: dict[str, int] = {}
        for p in self.paths:
            a, b = p.between
            if a == place:
                out[b] = p.minutes
            elif b == place:
                out[a] = p.minutes
        return out


def load_module(directory: str | Path) -> ModuleDef:
    return ModuleDef.model_validate(tomllib.loads((Path(directory) / "module.toml").read_text()))
