"""What each person has been through and been told, as a list of facts written from the event log.

A fact is never deleted. When something makes it no longer so, it is marked as ended, and whoever speaks for the person
is not told it as current. News that everyone knows is one fact with no holder.

Every kind of event is either written down (`WRITERS`) or listed in `SILENT` with the reason it needs no fact. A test
fails for a kind that is in neither, so nothing new can be left out by accident.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

SAID = 3  # how many of the player's own words and deeds at a scene are remembered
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
    "apologised grudged fulfilled unmet needed filled lied exposed claimed verified asked "
    "remembered spoke suspects aired argued whispered pressed leverage pledged unpledged hinted",
    "told through how things stand now": "task_step task_joined task_moved accounted npc_took "
    "extorted exposed_hold learned opened lost taken broke lit caught flared doused fell shifted "
    "mounted unseated struck gifted revealed pardoned charged released warned demanded confiscated reclaimed deferred settled",
    "the player's own affair, seen by nobody in particular": "on_air rang_in caught_out brushed confronted armed admitted ringing answered unanswered listened ordered readied numbered rang hung_up crossed cut_off came_out character_joined moved waited took paid "
    "fuelled milestone improved attempted harmed healed met found detailed judged made ruled joined cautioned woken "
    "took_turn attacked fought_off glimpsed chased missed lapsed heard_of told talent_used learned_talent debugged wore",
    "kept with the word that is going about": "word_out passed raised sought",
    "told when it is played out": "voted counted noticed called scene staged unmasked beat hastened hurried planned carried "
    "overtaken found_way",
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


def _intends(state, module, event):
    d = event.data
    doing = {"confront": "have it out with {}", "tell": "take something to {}", "visit": "go and see {}", "shun": "have no more to do with {}", "find": "go and find {}"}
    about = f" ({d['text']})" if d.get("text") else ""
    _done_with(state, f"{d['person']}:{d['target']}", "they changed their mind")
    _add(state, d["person"], f"You made up your mind to {doing[d['act']].format(_name(state, d['target']))}{about}, "
                             f"after what {d['from']} said.",
         about=[d["target"]], plan="" if d["act"] == "shun" else f"{d['person']}:{d['target']}")


def _unintended(state, module, event):
    who = event.data["person"]
    _end(state, "they thought better of it", lambda f: f.plan.split(":")[0] == who)


def _acted(state, module, event):
    d = event.data
    _done_with(state, f"{d['person']}:{d['target']}", "they did it")
    if d["act"] == "shun":
        return
    about = f": {d['text']}" if d.get("text") else "."
    _add(state, d["person"], f"You went to {_name(state, d['target'])} about this{about}", weight=2, about=[d["target"]])
    _add(state, d["target"], f"{_name(state, d['person'])} came to you about this{about}", weight=2,
         about=[d["person"]])


def _resolves(state, module, event):
    move = module.moves[event.data["move"]]
    if not move.who:
        return
    _add(state, move.who, f"You gave in, or made up your mind: you will go to {module.places[move.at].name} about it.",
         weight=2, plan=f"move {event.data['move']}")


def _resolved(state, module, event):
    d = event.data
    move = module.moves[d["move"]]
    _done_with(state, f"move {d['move']}", "it was done" if d["done"] else "events overtook it")
    if not move.who:
        if d["done"]:
            _news(state, move.news, move.settles)
        return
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
    said = f' What {asker} said: "{d["words"]}"' if d.get("words") else ""
    _add(state, d["who"], f"Because {asker} asked, you {what}. That is done.{said}", weight=2, about=[event.character])


def _parted(state, module, event):
    asker = _player(state, event)
    _add(state, event.data["who"], f"You had been going about with {asker}. They asked you to "
         + ("wait here, and you agreed." if event.data["stay"] else "stop, and you did."), weight=2, about=[event.character])


def _looked(state, module, event):
    d = event.data
    names = lambda ids: " and ".join(f"the {_name(state, i)}" for i in ids)  # noqa: E731
    came = (f"You found {names(d['found'])} there." if d["found"] else
            f"You looked for {names(d['sought'])} and did not find it there.")
    _add(state, d["who"], f"You looked about {module.places[d['place']].name}. {came}", weight=2, about=d["sought"])


def _came_upon(state, module, event):
    d = event.data
    where = f"You came upon the {_name(state, d['item'])} at {module.places[d['place']].name}, and you have it now."
    if d["culprit"]:
        where += f" As you see it, {_name(state, d['culprit'])} had it."
    _add(state, d["who"], where, weight=3, about=[d["item"], *([d["culprit"]] if d["culprit"] else [])])


def _minded(module, item: str) -> bool:
    """A thing somebody owns or lacks: what becomes of it is worth remembering."""
    spec = module.items.get(item)
    return bool(spec and spec.owner) or any(n.gift == item for n in module.needs.values())


def _traded(state, module, event):
    d = event.data
    if not d.get("kept") and _minded(module, d["item"]):
        _add(state, d["person"], f"You sold {_player(state, event)} the {_name(state, d['item'])}. You saw it go "
                                 "with them.", "saw", weight=2, about=[event.character, d["item"]])


def _put_down(state, module, event):
    item = event.data["item"]
    if not _minded(module, item):
        return
    place = state.characters[event.character].place
    for pid in module.people:
        if state.things[pid].at == place and pid not in state.gone:
            _add(state, pid, f"You saw {_player(state, event)} put the {_name(state, item)} down at "
                             f"{module.places[place].name} with your own eyes.", "saw", weight=2,
                 about=[event.character, item])


def _doubted(state, module, event):
    d = event.data
    cleared = _name(state, d["about"])
    _end(state, d["text"], lambda f: f.who == d["person"] and f.how in TOLD and d["about"] in f.about)
    _add(state, d["person"], f"You no longer believe it of {cleared}: {d['text']}", weight=3, about=[d["about"]])


def _refused(state, module, event):
    d = event.data
    _add(state, d["who"], f"{_player(state, event)} asked you to {d['what']}, and you would not.",
         about=[event.character])


def _departed(state, module, event):
    who = event.data["who"]
    _add(state, who, "You left to see to something you had decided on.", plan=who)


def _forgone(state, module, event):
    who = event.data["who"]
    _end(state, "they were talked out of it", lambda f: f.plan.split(":")[0] == who)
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


def _agreed(state, module, event):
    deal = module.deals[event.data["deal"]]
    _add(state, deal.who, f"{_player(state, event)} asked you to {deal.asks}, and you gave your word that you would.",
         weight=4, about=[event.character])


def _held(state, module, event):
    d, asker = event.data, _player(state, event)
    want = {"money": "you paid them", "silence": "you kept quiet about them", "deal": "you gave your word",
            "errand": "you did an errand for them", "give": "you handed something over", "open": "you opened something",
            "come": "you went with them", "go": "you went where they said", "answer": "you told them what they asked",
            "task": "you did an errand for them"}[d["ask"]]
    end = {"broke": "You had nothing to give.", "gave": "You gave way.", "stalled": "You have not answered.", "called": "You told them it would not stick.",
           "refused": "You refused.", "confessed": "You mean to tell it yourself first."}[d["outcome"]]
    _add(state, d["person"], f"{asker} threatened to tell {d['to']} this unless {want}: {d['secret']} {end}",
         weight=4, about=[event.character])


def _npc_gave(state, module, event):
    d = event.data
    thing, giver = state.things[d["item"]].name, state.things[d["who"]].name
    whom = _player(state, event) if d["to"] == event.character else state.things[d["to"]].name
    _add(state, d["who"], f"You gave the {thing} to {whom} yourself: {whom} has it now, and it is no longer where you "
         "kept or saw it before.", weight=2, about=[d["item"]])
    if d["to"] != event.character:
        _add(state, d["to"], f"{giver} gave you the {thing}. You have it now.", weight=2, about=[d["item"]])


def _tasked(state, module, event):
    d = event.data
    _add(state, d["who"], f"You told {_player(state, event)} you would {d['doing']}.", weight=2,
         about=[event.character])


def _task_ended(state, module, event):
    d = event.data
    _add(state, d["who"], f"Since then you have done all of it, and it is over: you were to {d['why']}." if d["ok"] else
         f"You could not finish what you said you would: {d['why']}.", weight=2, about=[event.character])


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


PIECE = re.compile(r"\{(!?)([\w, ]+): ((?:[^{}]|\{\w+\})*)\}\s?")


def pieces(text: str, there) -> str:
    """"{bea: 'Forty,' says Bea.}" is told only with Bea there, "{!bea: ...}" only without. With two names, both are needed."""
    return PIECE.sub(lambda m: f"{m[3]} " if all(there(p.strip()) for p in m[2].split(",")) != bool(m[1]) else "", text).strip()


def _finished(state, module, event):
    """What everyone at a scene came away with: that it happened, and what the player did in it."""
    d = event.data
    if d.get("news"):
        _news(state, d["news"], [])
    if who := d.get("blamed"):
        _add(state, who, "You were blamed for it, in front of everyone.", weight=3)
    if not (there := d.get("present")):
        return
    happening = module.happenings[d["key"].split("@")[0]]
    shown = [line for line in state.scene_log if " said or did, for all to see: " in line]
    told = [pieces(happening.stages[0].text, there.__contains__), *(line[:160] for line in shown[-SAID:])]
    text = f"You were there for {happening.title.lower()} at {module.places[happening.at].name}. " + " ".join(told)
    for pid in there:
        _add(state, pid, text, "saw", weight=3)


def _assaulted(state, module, event):
    """Violence is seen: the one it was done to remembers it, and so does everyone who was standing there."""
    d, who = event.data, _player(state, event)
    name, place = _name(state, d["person"]), state.characters[event.character].place
    how = f" with the {d['with']}" if d.get("with") else ""
    did = "struck" if d["landed"] else "went for"
    _add(state, d["person"], f"{who} {did} you{how}.", weight=3, about=[event.character])
    for pid, thing in state.things.items():
        if thing.kind == "person" and thing.at == place and pid != d["person"] and pid not in state.gone:
            _add(state, pid, f"You saw {who} {'strike' if d['landed'] else 'go for'} {name}{how} with your own eyes.",
                 "saw", weight=3, about=[event.character, d["person"]])


def _ended(state, module, event):
    ending = module.endings[event.data["ending"]]
    if ending.news:
        _news(state, ending.news, ending.settles)


def _rescheduled(state, module, event):
    _news(state, event.data["news"], [])


def _locked_up(state, module, event):
    who, room = event.data["who"], module.places[event.data["at"]].name
    _add(state, who, f"They asked everybody for a name, and most of them said yours. They locked you in {room} for the night.", weight=3)
    _news(state, f"The others voted to lock {_name(state, who)} in {room} for the night. {_name(state, who)} is bolted in there until morning, and cannot be anywhere else that night.", [])


WRITERS = {"locked_up": _locked_up, "rescheduled": _rescheduled, "believed": _believed, "intends": _intends, "unintended": _unintended,
           "acted": _acted, "resolves": _resolves, "resolved": _resolved, "favour": _favour, "parted": _parted, "refused": _refused, "looked": _looked, "came_upon": _came_upon, "traded": _traded, "dropped": _put_down,
           "placed": _put_down, "doubted": _doubted,
           "departed": _departed, "forgone": _forgone, "detained": _detained, "gave": _gave, "sold": _sold,
           "agreed": _agreed, "changed": _changed, "stood": _stood, "ended": _ended,
           "held": _held, "tasked": _tasked, "npc_gave": _npc_gave, "task_ended": _task_ended, "finished": _finished, "assaulted": _assaulted}


def note(state, module, event) -> None:
    if writer := WRITERS.get(event.type):
        writer(state, module, event)
