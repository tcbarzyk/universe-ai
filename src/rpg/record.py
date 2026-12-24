"""What each person has been through and been told, as a list of facts written from the event log.

A fact is never deleted. When something makes it no longer so, it is marked as ended, and whoever speaks for the person
is not told it as current. News that everyone knows is one fact with no holder.

Every kind of event is either written down (`WRITERS`) or listed in `SILENT` with the reason it needs no fact. A test
fails for a kind that is in neither, so nothing new can be left out by accident.
"""

from __future__ import annotations

from pydantic import BaseModel

KEPT = 8  # how many of the latest things that happened to someone go into their prompt
TOLD = ("told", "accused", "news")  # word that reached them, as against what happened to them


class Fact(BaseModel):
    who: str  # person id; "" for what everyone knows
    text: str
    how: str  # "happened" | "saw" | "told" | "accused" | "news"
    minute: int
    weight: int = 1  # 3 changes a life, 2 matters, 1 passing
    source: str = ""  # who told them
    about: list[str] = []  # who and what it concerns
    matter: str = ""  # the module matter it asserts: what lets later news end it
    plan: str = ""  # whose unfinished business this is, so that finishing it ends the fact
    ended: int | None = None
    ended_by: str = ""


SILENT = {
    "told through how they feel or what they were told": "felt regarded heard_of noted eased mended "
    "apologised grudged fulfilled unmet needed filled lied exposed claimed verified disclosed asked "
    "remembered spoke",
    "told through how things stand now": "learned opened lost taken broke lit caught flared doused fell placed shifted "
    "mounted unseated struck gifted revealed pardoned charged released warned demanded confiscated reclaimed deferred settled",
    "the player's own affair, seen by nobody in particular": "character_joined moved waited took paid traded dropped "
    "fuelled milestone improved attempted harmed healed met found detailed judged made ruled joined cautioned woken "
    "missed lapsed heard_of told",
    "told when it is played out": "noticed called scene staged finished unmasked beat hastened hurried planned carried "
    "overtaken",
}


def _add(state, pid: str, text: str, how: str = "happened", **more) -> None:
    if pid and not (pid in state.things and state.things[pid].kind == "person"):
        return
    state.facts = [f for f in state.facts if (f.who, f.text) != (pid, text)]  # said again, not said twice
    state.facts.append(Fact(who=pid, text=text, how=how, minute=state.minute, **more))


def _end(state, by: str, which) -> None:
    for fact in state.facts:
        if fact.ended is None and which(fact):
            fact.ended, fact.ended_by = state.minute, by


def _done_with(state, plan: str, by: str) -> None:
    _end(state, by, lambda f: f.plan == plan)


def _news(state, text: str, settles) -> None:
    """Everyone hears it: what anyone had been told about the matters it settles is over."""
    _end(state, text, lambda f: f.how in TOLD and f.matter in settles)
    _add(state, "", text, "news", weight=3)


def lately(state, pid: str) -> list[str]:
    """The latest things that happened to them and still stand, oldest first."""
    return [f.text for f in state.facts if f.who == pid and f.how not in TOLD and f.ended is None][-KEPT:]


def _name(state, i: str) -> str:
    return state.things[i].name if i in state.things else i


def _player(state, event) -> str:
    who = state.characters.get(event.character)
    return who.name if who else "someone"


def _believed(state, module, event):
    d = event.data
    how = "accused" if d["held"] == "are accused of" else "told"
    _add(state, d["person"], d["text"], how, weight=2, source=d["from"], matter=d.get("matter") or "",
         about=[d["about"]] if d.get("about") else [])


def _gossiped(state, module, event):
    d = event.data
    if d["to"]:
        end = next(e for e in state.loose_ends if e.id == d["end"])
        _add(state, d["to"], d["text"], "told", source=_name(state, end.person), about=[end.person])


def _intends(state, module, event):
    d = event.data
    doing = {"confront": "have it out with {}", "tell": "take something to {}", "visit": "go and see {}", "shun": "have no more to do with {}"}
    about = f" ({d['text']})" if d.get("text") else ""
    _done_with(state, d["person"], "they changed their mind")
    _add(state, d["person"], f"You made up your mind to {doing[d['act']].format(_name(state, d['target']))}{about}, "
                             f"after what {d['from']} said.",
         about=[d["target"]], plan="" if d["act"] == "shun" else d["person"])


def _unintended(state, module, event):
    _done_with(state, event.data["person"], "they thought better of it")


def _acted(state, module, event):
    d = event.data
    _done_with(state, d["person"], "they did it")
    if d["act"] == "shun":
        return
    about = f": {d['text']}" if d.get("text") else "."
    _add(state, d["person"], f"You went to {_name(state, d['target'])} about this{about}", weight=2, about=[d["target"]])
    _add(state, d["target"], f"{_name(state, d['person'])} came to you about this{about}", weight=2,
         about=[d["person"]])


def _resolves(state, module, event):
    move = module.moves[event.data["move"]]
    _add(state, move.who, f"You gave in, or made up your mind: you will go to {module.places[move.at].name} about it.",
         weight=2, plan=f"move {event.data['move']}")


def _resolved(state, module, event):
    d = event.data
    move = module.moves[d["move"]]
    _done_with(state, f"move {d['move']}", "it was done" if d["done"] else "events overtook it")
    if not d["done"]:
        _add(state, move.who, "What you had meant to do was overtaken by events, and you did not do it.", weight=2)
        return
    _add(state, move.who, f"You went to {module.places[move.at].name} and did this: {move.seen}", weight=3)
    for pid in module.people:
        if pid != move.who and state.things[pid].at == move.at:
            _add(state, pid, f"You saw this with your own eyes: {move.seen}", "saw", weight=3, about=[move.who])
    _news(state, move.news, move.settles)


def _favour(state, module, event):
    d, asker = event.data, _player(state, event)
    what = {"give": lambda: f"gave them your {_name(state, d['item'])}",
            "open": lambda: f"opened the {_name(state, d['item'])}",
            "come": lambda: "agreed to go along with them",
            "go": lambda: f"agreed to go to {module.places[d['place']].name}"}[d["act"]]()
    _add(state, d["who"], f"Because {asker} asked, you {what}. That is done.", weight=2, about=[event.character])


def _refused(state, module, event):
    d = event.data
    _add(state, d["who"], f"{_player(state, event)} asked you to {d['what']}, and you would not.",
         about=[event.character])


def _departed(state, module, event):
    who = event.data["who"]
    _add(state, who, "You left to see to something you had decided on.", plan=who)


def _forgone(state, module, event):
    _done_with(state, event.data["who"], "they were talked out of it")
    _add(state, event.data["who"], f"{_player(state, event)} talked you out of what you meant to do about them.",
         weight=2, about=[event.character])


def _detained(state, module, event):
    if by := event.data.get("by"):
        _add(state, by, f"You locked {_player(state, event)} up.", weight=3, about=[event.character])


def _gave(state, module, event):
    d = event.data
    _add(state, d["person"], f"{_player(state, event)} gave you the {_name(state, d['item'])}.", weight=2,
         about=[event.character, d["item"]])


def _sold(state, module, event):
    d = event.data
    _add(state, d["person"], f"You bought the {_name(state, d['item'])} from {_player(state, event)}.",
         about=[event.character, d["item"]])


def _changed(state, module, event):
    d = event.data
    if not (news := d.get("news")):
        return
    here = state.characters[event.character].place if event.character in state.characters else ""
    for pid in module.people:
        if here and state.things[pid].at == here:
            _add(state, pid, f"{_player(state, event)} did it in front of you: {news}", "saw", weight=3,
                 about=[event.character])
    settles = [m for c in module.stakes[d["stake"]].changes if c.to == d["to"] for m in c.settles]
    _news(state, news, settles)


def _stood(state, module, event):
    if event.data.get("news"):
        _news(state, event.data["news"], [])


def _ended(state, module, event):
    ending = module.endings[event.data["ending"]]
    if ending.news:
        _news(state, ending.news, ending.settles)


WRITERS = {"believed": _believed, "gossiped": _gossiped, "intends": _intends, "unintended": _unintended,
           "acted": _acted, "resolves": _resolves, "resolved": _resolved, "favour": _favour, "refused": _refused,
           "departed": _departed, "forgone": _forgone, "detained": _detained, "gave": _gave, "sold": _sold,
           "changed": _changed, "stood": _stood, "ended": _ended}


def note(state, module, event) -> None:
    if writer := WRITERS.get(event.type):
        writer(state, module, event)
