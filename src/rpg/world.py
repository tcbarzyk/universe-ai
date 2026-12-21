"""World state and the events that change it.

The state of a world is *derived*: start from the module, apply every event in order.
That is what makes saving simple and forking possible (copy events up to a point).
`apply` is the only code that changes state. It trusts its events; validation
happens in `rpg.actions` before an event is ever created.
"""

from __future__ import annotations

from pydantic import BaseModel

from .module import ModuleDef

CARRIED = "character:"  # item location prefix when a character holds it


class Character(BaseModel):
    name: str
    place: str
    talking_to: str | None = None  # person id of the current conversation


class WorldState(BaseModel):
    minute: int  # one forward clock per world
    people: dict[str, str]  # person id -> place id
    items: dict[str, str]  # item id -> place id, or "character:<id>"
    characters: dict[str, Character] = {}  # one world, many characters
    memories: dict[str, list[dict]] = {}  # person id -> [{minute, text}], only what they saw or heard
    extras: dict[str, dict] = {}  # people who became real by being spoken to
    found: dict[str, dict] = {}  # everyday things that became real in play: id -> {name, description}
    details: dict[str, list[str]] = {}  # thing/person/place id -> close-up details now true in this world

    @classmethod
    def initial(cls, module: ModuleDef) -> "WorldState":
        return cls(
            minute=module.start_minute,
            people={pid: p.place for pid, p in module.people.items()},
            items={iid: i.place for iid, i in module.items.items()},
        )


class Event(BaseModel):
    type: str  # character_joined | moved | waited | took | dropped
    character: str | None = None
    data: dict = {}


def apply(state: WorldState, module: ModuleDef, event: Event) -> None:
    d, cid = event.data, event.character
    if event.type == "character_joined":
        state.characters[cid] = Character(name=d["name"], place=module.start)
    elif event.type == "moved":
        state.characters[cid].place = d["to"]
        state.characters[cid].talking_to = None
        state.minute += d["minutes"]
    elif event.type == "waited":
        state.minute += d["minutes"]
    elif event.type == "took":
        state.items[d["item"]] = CARRIED + cid
    elif event.type == "dropped":
        state.items[d["item"]] = state.characters[cid].place
    elif event.type == "remembered":
        state.memories.setdefault(d["person"], []).append({"minute": state.minute, "text": d["text"]})
    elif event.type == "spoke":
        state.characters[cid].talking_to = d["person"]
        state.minute += d["minutes"]
        state.memories.setdefault(d["person"], []).append({
            "minute": state.minute,
            "text": f"{state.characters[cid].name} said (or did): {d['said']} -- you answered: {d['reply']}"})
    elif event.type == "met":
        state.extras[d["person"]] = d["sheet"]
        state.people[d["person"]] = state.characters[cid].place
    elif event.type == "found":
        state.found[d["item"]] = {"name": d["name"], "description": d["description"]}
        state.items[d["item"]] = state.characters[cid].place
    elif event.type == "detailed":
        state.details.setdefault(d["thing"], []).append(d["text"])
    else:
        raise ValueError(f"unknown event type {event.type!r}")


def clock_text(minute: int) -> str:
    days, rest = divmod(minute, 24 * 60)
    return f"Day {days + 1}, {rest // 60:02d}:{rest % 60:02d}"
