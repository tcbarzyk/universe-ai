"""World state and the events that change it.

The state of a world is *derived*: start from the module, apply every event in order.
That is what makes saving simple and forking possible (copy events up to a point).
`apply` is the only code that changes state. It trusts its events; validation
happens in `rpg.actions` before an event is ever created.
"""

from __future__ import annotations

from pydantic import BaseModel

from . import record
from .module import ModuleDef

CARRIED = "character:"  # item location prefix when a character holds it


class Character(BaseModel):
    name: str
    place: str
    talking_to: str | None = None  # person id of the current conversation
    spoke_at: int = -100  # world minute of the last thing said face to face
    numbers: list[str] = []  # people they can ring, beyond the listed ones
    caught: list[str] = []  # lies they have caught people in
    brushed: dict[str, int] = {}  # lie -> when it can be raised again
    offered: dict[str, list[str]] = {}  # lie -> what has been put to them about it and did not count
    confronted: list[str] = []  # "person:evidence" already put to them
    ringing: dict = {}  # the call coming in to them
    calls_had: list[str] = []  # calls that have already been made to them
    call: str = ""  # who is on the line, and where that person is speaking from
    call_at: str = ""
    wound: int = 0  # index into the module's rules.wounds
    dead: bool = False
    treated_at: int = -10**9  # world minute of the last time wounds were tended
    crossed: list[str] = []  # hazards already faced ("a|b"); you learn the way
    clues: list[str] = []  # clue ids, in the order learned
    traits: list[str] = []  # chosen at creation; abilities and skills are derived from these and the module's rules
    stats: dict[str, int] = {}  # the six, as chosen
    skills: list[str] = []  # trained at creation
    looks: str = ""
    past: str = ""
    aim: str = ""
    appearance: dict[str, str] = {}
    talents: list[str] = []
    used: dict[str, int] = {}  # talent used -> the day it was last used
    level: int = 1
    background: str = ""  # one of the town's
    history: list[str] = []  # what they bring from other towns
    visited: list[str] = []  # places this character has been to (the first visit gets the full description)
    purse: int = 0
    light: int = 0  # minutes of lamp left
    advances: int = 0  # growth not yet spent
    gains: dict[str, int] = {}  # skill -> what has been added by growth
    marks: list[str] = []  # milestones already counted
    done: list[str] = []  # stakes this character has changed


class Entity(BaseModel):
    """A person or object that exists in this world, authored or made up in play."""

    kind: str  # "person" | "item"
    name: str
    description: str = ""
    aliases: list[str] = []
    at: str  # place id, or CARRIED + character id (items only)
    portable: bool = True
    hidden: int | None = None  # None = in plain view
    want: str = ""
    private: str = ""  # never shown to the player
    background: str = ""
    temperament: str = ""
    voice: str = ""
    lines: list[str] = []
    origin: str = "authored"  # "authored" | "improvised" (came into being in play)
    slot: str = ""  # where it is worn or held, while whoever put it there still has it
    wearer: str = ""  # the `at` that slot belongs to


class Statement(BaseModel):
    """One piece of knowledge, with who holds it and whether it is known to be so."""

    kind: str  # "link" (authored tie between things) | "claim" (something a character was told) | "belief" (what a person holds) | "memory" (what they saw or heard) | "detail" (now true of a thing)
    text: str
    holder: str  # entity id, or "world" for facts about the world itself
    about: list[str] = []  # entity ids it concerns
    status: str = "claim"  # "true" | "claim" | "disproved"
    source: str = ""  # who told them, or the character who did it
    minute: int = 0
    id: str = ""  # claims only: stable handle for the journal
    note: str = ""  # claims only: what the player found when it was checked
    said: str = ""  # for a spoken exchange: what the character said...
    reply: str = ""  # ...and what the person answered


class Word(BaseModel):
    """Something worth repeating about what a player did or said, and who has it (see word.py)."""

    id: str
    by: str  # the character it is about the doings of
    text: str
    claim: str = ""  # the words put to someone, if it was something said
    about: list[str] = []  # people it concerns
    wrong: str = ""  # what it is to the one it concerns, once they hear: "told", "broke" or "blackmail" (see leverage.found_out)
    heard: dict[str, dict] = {}  # person -> {"from": "" if first hand, "minute", "hops", "raised"}


class WorldState(BaseModel):
    minute: int  # one forward clock per world
    things: dict[str, Entity] = {}  # every person and object, by id
    statements: list[Statement] = []  # all knowledge and memory
    armed: dict[str, list[str]] = {}  # who has been given what evidence, to take with them
    admitted: dict[str, list[dict]] = {}  # who has owned up to whom, out of the player's hearing
    words: list[Word] = []
    rolls: list[dict] = []  # every dice roll, in order
    regard: dict[str, int] = {}  # "person|character" -> -3 (hostile) .. 3 (devoted); changed only by events
    characters: dict[str, Character] = {}  # one world, many characters
    stakes: dict[str, list] = {}  # stake id -> [state, minute it was set]
    ending: int | None = None  # index into the module's endings, once decided
    running: dict | None = None  # the happening being watched: {"id", "key", "stage"}
    over: list[str] = []  # keys of happenings that have finished
    unmasked: list[str] = []  # people seen for who they are in the scene now running
    called: list[str] = []  # keys the player has been told of from afar
    facts: list[record.Fact] = []  # what each person has been through and been told (see record.py)
    company: dict[str, dict] = {}  # person -> {"with": character, "until": minute}
    holds: dict[str, dict] = {}  # person -> what they have been threatened with, and what came of it
    extorted: dict[str, int] = {}  # person -> coins got out of them that way
    allowed: list[str] = []  # people who have let something be done, and so are not watching against it
    meetings: list[dict] = []  # people got together: what it was about and how it goes, until it is over
    scene_log: list[str] = []  # what has been said and done in the scene now (or last) being played
    gone: list[str] = []  # people who have left for good
    news: str = ""  # what everyone knows has happened
    judged: dict[str, dict] = {}  # item -> what a model said it is like
    broken: list[str] = []
    opened: list[str] = []
    handled: list[str] = []  # items that have been picked up: where they first lay no longer describes them
    lowered: list[str] = []  # high things that are in reach now
    rulings: dict[str, dict] = {}  # item -> ability -> {"works", "weak", "why"}, decided once
    made_abilities: dict[str, list[str]] = {}  # things the player put together
    warned_of: list[str] = []
    confirm: dict[str, dict] = {}  # character -> the warned-of act awaiting a yes
    shut: dict[str, str] = {}  # item -> "loose" or "sealed": closed, without a lock
    asking: dict[str, dict] = {}  # character -> an act missing who or what, awaiting the answer
    heard_of: dict[str, list[str]] = {}  # character -> places they have been told of
    forgiven: dict[str, list[str]] = {}  # character -> people who have let it all go
    wielded: dict[str, str] = {}  # what each character last struck with
    doors: dict[str, str] = {}  # character -> a place whose doorstep is as far as they got
    seized: dict[str, dict] = {}  # character -> {"by", "items", "victims"}
    grudges: list[dict] = []  # {"id", "who", "by", "kind", "what", "item", "weight", "sorry"}
    grudge_count: int = 0
    needs_met: dict[str, str] = {}  # need -> how
    noted: dict[str, int] = {}  # need -> the phase the player has seen
    voiced: list[str] = []  # needs the player has been told of, and so may read of in the journal
    lies: list[dict] = []  # not yet found out
    lie_count: int = 0
    burnt: list[str] = []
    alight: list[str] = []  # holding a fire
    fires: dict[str, int] = {}  # things being consumed by one -> how many turns it has had
    flammable: list[str] = []  # made-up things that would catch
    placed: dict[str, list[str]] = {}  # item -> [where, by what], while it stays put
    told: dict[str, list[list[str]]] = {}  # character -> the last few [place, text] they were shown
    woken: dict[str, int] = {}  # sleeper -> the minute they settle again
    aimed: dict[str, str] = {}  # character -> the last person they went for
    parts: dict[str, str] = {}  # something taken from something bigger -> what it came from
    gifts: dict[str, str] = {}  # "person|thing" -> how they took it the first time
    standing: dict[str, int] = {}  # character -> how much harm they are known for
    deals: list[str] = []  # agreements struck
    strain: dict[str, int] = {}  # person -> how much they have had to take down the telephone
    cut_off: dict[str, list] = {}  # person -> [when they will pick up again, the telephone they were rung on]
    times: dict[str, tuple[int, int]] = {}  # scene -> (day, minute) it was moved to
    blamed: str = ""  # who last had the blame fixed on them in front of everyone
    heard: list[str] = []  # scenes the player has seen any of
    missed: list[dict] = []  # losses not yet noticed
    hurt: dict[str, int] = {}  # person -> the minute they are over it
    plans: list[dict] = []  # what people mean to do and have not yet done: {"who", "do", "due", ...}
    demands: dict[str, dict] = {}  # character -> {"by", "text"}: someone waiting on their answer
    held_until: dict[str, int] = {}  # character -> the minute they are let out
    locked_by: dict[str, str] = {}
    made: list[str] = []  # moves already made
    attack: str = ""  # who is at the player this moment (module.attacks)
    attacked: list[str] = []  # attacks that are over
    masked: dict[str, int] = {}  # move done by somebody covered up -> minute it was done
    glimpsed: dict[str, list] = {}  # character -> [move or attack, minute]: whoever they last saw covered up, until they go after them
    beliefs: dict[str, list] = {}  # person -> [{"text", "held", "about", "from"}]: what has been put to them
    on_air: str = ""  # the studio whose microphone is live
    rang_in: dict[str, int] = {}  # listener -> when they might ring in again
    messages: list[dict] = []  # left for a player on a telephone
    orders: list[dict] = []  # ordinary things people have undertaken to supply (D-046)
    owed: dict[str, str] = {}  # person -> why they could not do what they said, until they have told you
    seed: str = ""  # this game's dice, for what people do of their own accord
    suspects: dict[str, list[dict]] = {}  # person -> what they have against whom (rpg/suspicion.py)
    argued: list[str] = []  # "person|reason": said at the table; "character|words": heard by the player
    heard_against: dict[str, list[str]] = {}  # character -> the reasons they have heard from anybody at all
    aired: dict[str, dict[str, dict]] = {}  # character -> person -> the last thing they were heard to say against anybody
    whispered: dict[str, int] = {}  # person -> when they last told somebody
    pressed: list[str] = []  # "person|suspect|reason": had out to their face
    last_pressed: int = -10**6
    leverage: dict[str, dict] = {}  # person -> {"secret", "owed", "pressed", "bought"}: what is between them and the player (rpg/leverage.py)
    pledges: dict[str, dict] = {}  # person -> {"of", "how"}: whom they have promised to name, and how that was got
    hinted: list[str] = []  # trades the player has been shown a sign of
    votes: dict[str, dict] = {}  # character -> the name they gave, and at which scene
    rounds: dict[str, dict[str, str]] = {}  # scene -> who has had their turn in it, and how (rpg/rounds.py)
    counted: list[str] = []  # scenes whose names have been counted
    kept: dict[str, int] = {}  # person -> the minute they are let out again
    kept_last: dict[str, int] = {}  # person -> the last minute they were locked in, whether or not that has passed
    why: dict[str, list] = {}  # person -> [place, what took them there]; every move records one
    been: dict[str, list] = {}  # person -> [[from what minute, place], ...] since the opening
    errands: dict[str, list] = {}  # person -> [place, until]: where acting on it has taken them

    @property
    def intents(self) -> list[dict]:
        return [p for p in self.plans if p["do"] in ("confront", "tell", "visit", "shun")]

    @property
    def pending(self) -> dict[str, int]:
        return {p["move"]: p["due"] for p in self.plans if p["do"] == "move"}

    @classmethod
    def initial(cls, module: ModuleDef) -> "WorldState":
        state = cls(minute=module.start_minute)
        for pid, p in module.people.items():
            state.things[pid] = Entity(kind="person", name=p.name, description=p.description, aliases=p.aliases,
                                       at=p.place, want=p.want, private=p.private,
                                       background=p.background, temperament=p.temperament, voice=p.voice, lines=p.lines)
            state.statements += [Statement(kind="belief", text=k, holder=pid) for k in p.knows if isinstance(k, str)]
            if p.lies:
                state.placed[pid] = list(p.lies)
        state.statements += [Statement(kind="link", text=l.text, holder="world", about=[l.a, l.b], status="true")
                             for l in module.links]
        for iid, i in module.items.items():
            state.things[iid] = Entity(kind="item", name=i.name, description=i.description, at=i.place,
                                       portable=i.portable, hidden=i.hidden, aliases=i.aliases)
            if i.lies:
                state.placed[iid] = list(i.lies)
            if i.shut:
                state.shut[iid] = i.shut
        state.stakes = {k: [v.initial, 0] for k, v in module.stakes.items()}
        state.regard = {f"{pid}|{other}": n for pid, p in module.people.items() for other, n in p.feels.items()}
        for pid, p in module.people.items():
            for slot, name in p.wears.items():
                state.things[f"wears_{pid}_{slot}"] = Entity(kind="item", name=name, at=pid, slot=slot, wearer=pid)
        _place_people(state, module)
        return state

    def regard_of(self, person: str, character: str) -> int:
        return self.regard.get(f"{person}|{character}", 0)

    def held(self, holder: str, kind: str | None = None) -> list[Statement]:
        return [s for s in self.statements if s.holder == holder and (kind is None or s.kind == kind)]

    def ties(self, thing: str) -> list[str]:
        return [s.text for s in self.statements if s.kind == "link" and thing in s.about]

    def details(self, thing: str) -> list[str]:
        return [s.text for s in self.statements if s.kind == "detail" and thing in s.about]

    def people_at(self, place: str) -> list[str]:
        return [i for i, e in self.things.items() if e.kind == "person" and e.at == place]

    def improvised(self, kind: str, at: str | None = None) -> list[str]:
        return [i for i, e in self.things.items()
                if e.kind == kind and e.origin == "improvised" and (at is None or e.at == at)]


class Event(BaseModel):
    type: str  # character_joined | moved | waited | took | dropped
    character: str | None = None
    data: dict = {}


LINGER = 45  # minutes someone stays where a scene sent them, before their day takes over


MEETING = 20  # minutes a meeting goes on, whether or not anyone is watching


def event_key(who: str, minute: int) -> str:
    return f"{who}@{minute}"


def _meet(state: WorldState, meeting: dict) -> None:
    state.meetings = [m for m in state.meetings if m["until"] > state.minute and m["who"] != meeting["who"]]
    state.meetings.append({**meeting, "beat": 0, "until": state.minute + MEETING})


def cast(state, happening, who: str) -> str:
    """"culprit" in a scene stands for whoever has the blame, or failing that whoever the scene names."""
    if who != "culprit":
        return who
    other = state.blamed and state.blamed not in {l.who for s in happening.stages for l in s.lines} | {
        p for s in happening.stages for p in s.present}
    return state.blamed if other else happening.culprit


HELD = 3  # minutes after being spoken to that someone stays before going about their day


def _place_people(state: WorldState, module: ModuleDef) -> None:
    """People with a schedule are wherever the clock says. A pure function of the time, so replays agree."""
    held = {c.talking_to for c in state.characters.values()  # nobody walks off in the middle of being talked to
            if c.talking_to in state.things and state.things[c.talking_to].at == c.place and state.minute - c.spoke_at <= HELD}
    for pid in module.people:
        block = module.block_at(pid, state.minute)
        if block and pid not in held:
            state.things[pid].at = block.place
    for pid, (place, until, home) in list(state.errands.items()):
        if state.minute < until:
            state.things[pid].at = place
            continue
        del state.errands[pid]
        person = module.people.get(pid)  # None for someone who came out of a crowd
        if person is None or not person.schedule:
            state.things[pid].at = home
    for pid in state.gone:
        state.things[pid].at = ""
    if state.running:  # a scene gathers its people, whatever the clock says
        happening = module.happenings[state.running["id"]]
        for pid in (cast(state, happening, who) for who in happening.stages[state.running["stage"]].present):
            # someone sent or talked into going elsewhere stays away, except from the story's last scene
            if pid not in state.gone and (happening.final or pid not in state.errands):
                if state.things[pid].at != happening.at:  # already there is already explained
                    state.why[pid] = [happening.at, f"because of this: {happening.title}"]
                state.things[pid].at = happening.at


def _note_where(state: WorldState, module: ModuleDef, before: int) -> None:
    """Keep where everybody has been, so that nobody has to make it up (rpg/past.py)."""
    if not module.past:
        return
    for pid, person in module.people.items():
        row = state.been.setdefault(pid, [[module.start_minute, state.things[pid].at]])
        if state.minute - before > 30 and pid not in state.errands and pid not in state.gone:  # a long wait: the day's round went on meanwhile
            for day in range(before // DAY, state.minute // DAY + 1):
                for b in person.schedule:
                    at = day * DAY + b.start
                    if before < at < state.minute and row[-1][1] != b.place:
                        row.append([at, b.place])
        if row[-1][1] != state.things[pid].at:
            row.append([state.minute, state.things[pid].at])


def _called(state: WorldState, who: str) -> str:
    if who in state.characters:
        return state.characters[who].name
    return state.things[who].name if who in state.things else "someone"


DAY = 24 * 60
KEPT_IN = 10 ** 9  # the minute somebody shut in for good would be free


def _send(state: WorldState, who: str, to: str, until: int, why: str) -> None:
    """Take someone to a place for a while ("" is on the road, out of sight), remembering where they belong."""
    home = state.errands[who][2] if who in state.errands else state.things[who].at
    state.errands[who] = [to, until, home]
    if to:  # on the road is out of sight: nothing to explain until they arrive
        state.why[who] = [to, why]


def _stay(state: WorldState, who: str) -> None:
    """Whatever had them on the road is off: they turn back."""
    if who in state.errands and not state.errands[who][0]:
        state.errands[who][1] = state.minute


DOING = ("confront", "tell", "visit", "shun")


def _forgo(state: WorldState, person: str) -> None:
    """Drop what they had meant to do about one another (one such thing at a time)."""
    if any(p["who"] == person and p["do"] in DOING for p in state.plans):
        _stay(state, person)
    state.plans = [p for p in state.plans if not (p["who"] == person and p["do"] in DOING)]


def _unsupport(state: WorldState, iid: str, keep: tuple[str, ...] = ()) -> None:
    """It is going: whatever rested on, in or against it no longer does."""
    for other, link in list(state.placed.items()):
        if link[1] == iid and link[0] not in keep:
            del state.placed[other]


def _moved(state: WorldState, event) -> None:
    """Things that have left where they were take their old position with them."""
    d = event.data
    gone = {"took": ["item"], "npc_took": ["item"], "npc_gave": ["item"], "taken": ["item"], "dropped": ["item"], "gave": ["item"], "shifted": ["item"],
            "traded": ["item", "gave"]}.get(event.type)
    ids = [d[k] for k in gone if d.get(k)] if gone else d.get("items", []) if event.type == "lost" else []
    for iid in ids:
        state.placed.pop(iid, None)
        _unsupport(state, iid, keep=("in",))
    if event.type == "broke":
        state.fires.pop(d["item"], None)
        _unsupport(state, d["item"])


def _packed(state: WorldState) -> list[tuple[str, str, str]]:
    """(thing, what it is in, where the two of them are), for whatever is in something."""
    return [(iid, holder, state.things[iid].at) for iid, (how, holder) in state.placed.items()
            if how == "in" and iid in state.things and holder in state.things
            and state.things[iid].at == state.things[holder].at]


def _contents(state: WorldState, module: ModuleDef, event: Event, packed: list[tuple[str, str, str]]) -> None:
    """What is in a thing goes where the thing goes, and is seen once the thing is got open."""
    for iid, holder, where in packed:
        if state.things[holder].at != where and state.things[iid].at == where:
            state.things[iid].at = state.things[holder].at
    for iid, spec in module.items.items():  # what is still sewn or fixed into a thing goes with it too
        if spec.within in state.things and iid in state.things and state.things[iid].hidden is not None:
            state.things[iid].at = state.things[spec.within].at
    got_past = event.type == "opened" or event.type == "broke" and not event.data.get("burnt")
    if got_past and (spec := module.items.get(event.data["item"])):
        for iid in spec.inside:
            state.things[iid].hidden = None


def apply(state: WorldState, module: ModuleDef, event: Event) -> None:
    _moved(state, event)
    before, were = state.minute, {cid: c.place for cid, c in state.characters.items()}
    packed = _packed(state)
    _apply(state, module, event)
    _contents(state, module, event, packed)
    if spent := state.minute - before:  # lamps burn wherever it is dark
        for cid, c in state.characters.items():
            if module.places[c.place].dark or module.places[were.get(cid, c.place)].dark:
                c.light = max(0, c.light - spent)
    _place_people(state, module)
    _note_where(state, module, before)
    for e in state.things.values():  # whatever leaves someone's hands is no longer on them
        if e.slot and e.at != e.wearer:
            e.slot = e.wearer = ""
    record.note(state, module, event)


def _made(state: WorldState, module: ModuleDef, cid: str, d: dict) -> None:
    """What a new character brings with them, and what a town's background gives them."""
    c = state.characters[cid]
    for key in ("stats", "skills", "looks", "appearance", "past", "aim", "talents", "level", "history", "background"):
        if d.get(key):
            setattr(c, key, d[key])
    c.advances = d.get("advances", 0)
    for slot, name in d.get("wear", {}).items():
        state.things[f"worn_{cid}_{slot}"] = Entity(kind="item", name=name, at=CARRIED + cid, slot=slot, wearer=CARRIED + cid)
    ties = {}
    if back := module.backgrounds.get(c.background):
        ties = {pid: tie.regard for pid, tie in back.people.items()}
        c.purse += back.purse
        c.past, c.aim = c.past or back.past, c.aim or back.aim
        for iid in back.items:
            state.things[iid].at, state.things[iid].hidden = CARRIED + cid, None
    for pid in module.people:
        warmth = ties.get(pid, int("good_name" in c.talents))
        if warmth:
            key = f"{pid}|{cid}"
            state.regard[key] = max(-3, min(3, state.regard.get(key, 0) + warmth))


def _apply(state: WorldState, module: ModuleDef, event: Event) -> None:
    d, cid = event.data, event.character
    if event.type == "character_joined":
        state.characters[cid] = Character(name=d["name"], place=module.start, visited=[module.start],
                                          traits=d.get("traits", []), purse=module.rules.purse, light=module.rules.light)
        _made(state, module, cid, d)
    elif event.type == "talent_used":
        state.characters[cid].used[d["key"]] = d["day"]
    elif event.type == "learned_talent":
        state.characters[cid].talents.append(d["talent"])
        state.characters[cid].advances -= d["cost"]
    elif event.type == "debugged":
        c = state.characters[cid]
        c.level = d.get("level", c.level)
        c.advances = d.get("advances", c.advances)
        c.talents = d.get("talents", c.talents)
    elif event.type == "wore":
        item = state.things[d["item"]]
        item.slot, item.wearer = d.get("slot", ""), item.at if d.get("slot") else ""
    elif event.type == "moved":
        if d.get("door"):
            state.doors[cid] = d["to"]
        else:
            state.doors.pop(cid, None)
        if state.characters[cid].place != d["to"]:
            state.placed.pop(cid, None)  # nobody takes the crate along
            if not any("calls" in i.abilities and state.things[k].at == CARRIED + cid for k, i in module.items.items()):
                state.characters[cid].call = ""  # the telephone stays behind
        state.characters[cid].place = d["to"]
        for who in d.get("waits", ()):
            _send(state, who, state.things[who].at, state.company[who]["until"], f"waiting for {state.characters[cid].name}")
        for who, with_ in state.company.items():
            if with_["with"] == cid and state.minute < with_["until"] and who not in d.get("waits", ()):
                _send(state, who, d["to"], with_["until"],
                      f"with {state.characters[cid].name}, who asked you to come")
        state.characters[cid].crossed += [p for p in d.get("crossed", []) if p not in state.characters[cid].crossed]
        if d["to"] not in state.characters[cid].visited:
            state.characters[cid].visited.append(d["to"])
        state.characters[cid].talking_to = None
        state.minute += d["minutes"]
    elif event.type == "waited":
        state.minute += d["minutes"]
    elif event.type == "took":
        state.handled.append(d["item"])
        state.placed.pop(d["item"], None)
        state.things[d["item"]].at = CARRIED + cid
        if spec := module.items.get(d["item"]):
            state.characters[cid].numbers += [p for p in spec.numbers if p not in state.characters[cid].numbers]
    elif event.type == "paid":
        state.characters[cid].purse -= d["coins"]
    elif event.type == "sold":
        state.things[d["item"]].at = d["person"]
        state.characters[cid].purse += d["coins"]
    elif event.type == "fuelled":
        state.characters[cid].light += d["minutes"]
        if d.get("used"):  # a seller's flask goes back on the shelf
            state.things[d["item"]].at = d.get("back") or "used"
    elif event.type == "milestone":
        state.characters[cid].marks.append(d["mark"])
        state.characters[cid].advances += 1
        state.characters[cid].level += 1
    elif event.type == "improved":
        c = state.characters[cid]
        c.gains[d["skill"]] = c.gains.get(d["skill"], 0) + 1
        c.advances -= 1
    elif event.type == "traded":
        state.characters[cid].purse -= d.get("coins", 0)
        if not d.get("kept"):
            state.handled.append(d["item"])
            state.things[d["item"]].at = CARRIED + cid
        if d.get("gave"):
            state.things[d["gave"]].at = d["person"]
        state.minute += d.get("minutes", 0)
    elif event.type == "dropped":
        state.handled.append(d["item"])
        state.placed.pop(d["item"], None)
        state.things[d["item"]].at = state.characters[cid].place
    elif event.type == "remembered":
        state.statements.append(Statement(kind="memory", text=d["text"], holder=d["person"],
                                          source=cid, status="true", minute=state.minute,
                                          note="weighty" if d.get("weighty") else "",
                                          said=d.get("said", ""), reply=d.get("reply", "")))
    elif event.type == "numbered":
        state.characters[cid].numbers.append(d["person"])
    elif event.type == "rang":
        state.minute += d["minutes"]
        if d["answered"]:
            c = state.characters[cid]
            c.call, c.call_at, c.talking_to = d["person"], state.things[d["person"]].at, d["person"]
    elif event.type == "ringing":
        state.characters[cid].ringing = dict(d)
        state.characters[cid].calls_had.append(d["key"])
    elif event.type == "answered":
        c = state.characters[cid]
        c.call, c.call_at, c.talking_to = c.ringing["who"], state.things[c.ringing["who"]].at, c.ringing["who"]
        c.ringing = {}
        state.minute += d["minutes"]
    elif event.type == "unanswered":
        c = state.characters[cid]
        if d["key"] not in c.calls_had:
            c.calls_had.append(d["key"])
        if d["message"]:
            state.messages.append({"to": cid, "who": d["who"], "place": d["place"], "text": d["message"],
                                   "minute": d["at"], "heard": False})
        if c.ringing.get("key") == d["key"]:  # a second caller getting nowhere does not silence the first
            c.ringing = {}
    elif event.type == "listened":
        for n in d["messages"]:
            state.messages[n]["heard"] = True
        state.minute += d["minutes"]
    elif event.type == "caught_out":
        state.characters[cid].caught.append(d["lie"])
    elif event.type == "armed":
        held = state.armed.setdefault(d["person"], [])
        held += [k for k in d["evidence"] if k not in held]
    elif event.type == "admitted":
        state.admitted.setdefault(d["person"], []).append({"truth": d["truth"], "to": d["to"]})
    elif event.type == "confronted":
        state.characters[cid].confronted.append(f"{d['person']}:{d['evidence']}")
    elif event.type == "brushed":
        state.characters[cid].brushed[d["lie"]] = d["until"]
        seen = state.characters[cid].offered.setdefault(d["lie"], [])
        seen += [p for p in d.get("points", []) if p not in seen]
    elif event.type == "on_air":
        state.on_air = d["place"]
    elif event.type == "rang_in":
        state.rang_in[d["person"]] = d["until"]
    elif event.type == "hung_up":
        state.characters[cid].call = ""
        state.characters[cid].talking_to = None
    elif event.type == "spoke":
        state.characters[cid].talking_to = d["person"]
        state.minute += d["minutes"]
        state.characters[cid].spoke_at = state.minute
        state.statements.append(Statement(
            kind="memory", holder=d["person"], source=cid, status="true", minute=state.minute,
            said=d["said"], reply=d["reply"],
            text=f"{state.characters[cid].name} said (or did): {d['said']} -- you answered: {d['reply']}"))
    elif event.type == "attempted":
        state.rolls.append({"character": cid, "minute": state.minute, **d})
        state.minute += d.get("minutes", 5)
    elif event.type == "learned":
        state.characters[cid].clues.append(d["clue"])
        state.characters[cid].numbers += [p for p in module.clues[d["clue"]].numbers
                                          if p not in state.characters[cid].numbers]
    elif event.type == "revealed":
        for iid in d["items"]:
            state.things[iid].hidden = None
        state.minute += d.get("minutes", 15)
    elif event.type == "harmed":
        state.characters[cid].wound = d["to"]
        state.characters[cid].dead = d["dead"]
    elif event.type == "healed":
        state.characters[cid].wound = d["to"]
        if d.get("treated"):
            state.characters[cid].treated_at = state.minute
    elif event.type == "claimed":
        state.statements.append(Statement(kind="claim", text=d["text"], holder=cid, about=[d["person"]],
                                          source=d["person"], status="claim", minute=state.minute,
                                          id=f"{cid}-{len(state.held(cid, 'claim')) + 1}"))
    elif event.type == "verified":
        claim = next(s for s in state.statements if s.kind == "claim" and s.holder == cid and s.id == d["claim"])
        claim.status, claim.note = d["verdict"], d["evidence"]
        state.statements.append(Statement(kind="fact", text=d["evidence"], holder="world", about=claim.about,
                                          status=d["verdict"], source=claim.id, minute=state.minute))
    elif event.type == "regarded":
        key = f"{d['person']}|{cid}"
        state.regard[key] = max(-3, min(3, state.regard.get(key, 0) + d["delta"]))
    elif event.type == "met":
        sheet = d["sheet"]
        state.things[d["person"]] = Entity(
            kind="person", name=sheet["name"], description=sheet.get("description", ""),
            aliases=sheet.get("aliases", []), at=state.characters[cid].place, want=sheet.get("want", ""),
            private=sheet.get("private", ""), background=sheet.get("background", ""),
            temperament=sheet.get("temperament", ""),
            voice=sheet.get("voice", ""), lines=sheet.get("lines", []), origin="improvised")
        state.statements += [Statement(kind="belief", text=k, holder=d["person"]) for k in sheet.get("knows", [])]
    elif event.type == "found":
        state.things[d["item"]] = Entity(kind="item", name=d["name"], description=d["description"],
                                         at=state.characters[cid].place, origin="improvised", portable=d.get("portable", True))
        if d.get("shut"):
            state.shut[d["item"]] = d["shut"]
        if d.get("lies"):
            state.placed[d["item"]] = list(d["lies"])
        if d.get("flammable"):
            state.flammable.append(d["item"])
    elif event.type == "detailed":
        state.statements.append(Statement(kind="detail", text=d["text"], holder="world", about=[d["thing"]],
                                          status="true", minute=state.minute))
    elif event.type == "ordered":
        state.orders.append({**d, "by": cid, "item": ""})
    elif event.type == "readied":
        order = state.orders[d["order"]]
        order["item"] = d["item"]
        state.things[d["item"]] = Entity(kind="item", name=order["name"], at=order["place"], origin="improvised",
                                         description=f"{order['name'].capitalize()}, put by for {state.characters[cid].name}.")
    elif event.type == "agreed":
        state.deals.append(d["deal"])
    elif event.type == "crossed":
        state.strain[d["person"]] = state.strain.get(d["person"], 0) + d["points"]
    elif event.type == "cut_off":
        state.strain.pop(d["person"], None)
        state.cut_off[d["person"]] = [d["until"], d["place"]]
        state.characters[cid].call = ""
        state.characters[cid].talking_to = None
    elif event.type == "came_out":
        by = state.characters[cid].name if cid in state.characters else "someone"
        _send(state, d["person"], d["to"], 10**9, f"because {by} talked you into coming out")
        state.things[d["person"]].at = d["to"]
        for c in state.characters.values():  # still on the line as they walk, unless that brings them face to face
            if c.call == d["person"]:
                c.call_at = d["to"]
    elif event.type == "changed":
        if cid in state.characters:
            state.characters[cid].done.append(d["stake"])
        state.stakes[d["stake"]] = [d["to"], state.minute]
        if d.get("news"):
            state.news = f"{state.news} {d['news']}".strip()
        state.gone += [x for x in d.get("gone", []) if x not in state.gone]
        for who, place in d.get("shut_in", {}).items():
            state.company.pop(who, None)
            _send(state, who, place, KEPT_IN, "because you have been shut in")
    elif event.type == "judged":
        state.judged[d["item"]] = {"breakable": d["breakable"], "portion": d["portion"]}
    elif event.type == "made":  # a part taken from something bigger
        state.things[d["item"]] = Entity(kind="item", name=d["name"], description=d["description"],
                                         at=CARRIED + cid, origin="improvised")
        state.parts[d["item"]] = d["of"]
    elif event.type == "opened":
        state.opened.append(d["item"])
    elif event.type == "fell":
        state.lowered.append(d["item"])
    elif event.type == "lost":
        for iid in d["items"]:
            state.things[iid].at = "gone"
    elif event.type == "ruled":
        state.rulings.setdefault(d["item"], {})[d["ability"]] = {k: d[k] for k in ("works", "weak", "why", "outcome") if k in d}
    elif event.type == "joined":
        state.things[d["item"]] = Entity(kind="item", name=d["name"], description=d["description"],
                                         at=CARRIED + cid, origin="improvised")
        for part in d["of"]:
            state.things[part].at = "used"
        state.made_abilities[d["item"]] = d["abilities"]
    elif event.type == "cautioned":
        state.warned_of.append(d["item"])
        step = d.get("step") or ({"action": "use", "target": d["target"], "how": d["how"], "uses": d["uses"]}
                                 if "how" in d else None)
        if step:  # what was warned about, so that "yes" can mean it
            state.confirm[cid] = {**step, "item": d["item"]}
    elif event.type == "mounted":  # got up on something, or down again
        if d["on"]:
            state.placed[cid] = ["on", d["on"]]
        else:
            state.placed.pop(cid, None)
    elif event.type == "unseated":
        state.placed.pop(d["person"], None)
        state.handled.append(d["from"])
    elif event.type == "asked":
        state.asking[cid] = {k: d[k] for k in ("step", "field", "line")}
    elif event.type == "gifted":
        state.gifts[d["key"]] = d["took"]
    elif event.type == "broke":
        state.confirm.pop(cid, None)
        state.broken.append(d["item"])
        if d.get("burnt"):
            state.burnt.append(d["item"])
    elif event.type == "lapsed":  # the warning or the question was not taken up straight away
        state.asking.pop(cid, None)
        warned = state.confirm.pop(cid, None)
        if warned and d.get("forget") and warned.get("item") in state.warned_of:
            state.warned_of.remove(warned["item"])  # turned down or let pass: ask again another time
    elif event.type == "caught":
        state.confirm.pop(cid, None)
        state.fires[d["item"]] = 0
    elif event.type == "flared":
        state.fires[d["item"]] += 1
    elif event.type == "doused":
        state.fires.pop(d["item"], None)
        if d["item"] in state.alight:
            state.alight.remove(d["item"])
    elif event.type == "placed":
        _unsupport(state, d["item"])
        state.things[d["item"]].at = state.characters[cid].place
        state.handled.append(d["item"])
        state.placed[d["item"]] = [d["where"], d["other"]]
    elif event.type == "told":
        state.told[cid] = (state.told.get(cid, []) + [[d["place"], d["text"]]])[-3:]
    elif event.type == "lit":
        state.confirm.pop(cid, None)
        state.alight.append(d["item"])
    elif event.type == "gave":
        state.things[d["item"]].at = d["person"]
    elif event.type == "taken":  # out of somebody's hands
        state.handled.append(d["item"])
        state.things[d["item"]].at = CARRIED + cid
    elif event.type == "shifted":
        state.things[d["item"]].at = d["to"]
    elif event.type == "assaulted":  # what it did is in `struck` and the grudge: this is for those who remember it
        pass
    elif event.type == "struck":
        state.hurt[d["person"]] = d["until"]
        state.aimed[cid] = d["person"]
        if d.get("using"):
            state.wielded[cid] = d["using"]
    elif event.type == "woken":
        state.woken.update({pid: d["until"] for pid in d["people"]})
    elif event.type == "stood":
        if d["to"] > state.standing.get(cid, 0):  # a new wrong: whoever had let it go thinks again
            state.forgiven.pop(cid, None)
        state.standing[cid] = d["to"]
        if d["news"]:
            state.news = f"{state.news} {d['news']}".strip()
    elif event.type == "missed":
        state.missed.append(d)
    elif event.type == "noticed":
        state.missed = [x for x in state.missed if (x["person"], x["due"]) != (d["person"], d["due"])]
    elif event.type == "took_turn":
        state.rounds.setdefault(d["key"], {})[d["who"]] = d["how"]
        if d["how"] in ("did", "coaxed", "forced"):  # whatever anybody had against them has been answered
            state.suspects = {p: [{**h, "by": min(h["by"], 0)} if h["of"] == d["who"] else h for h in had] for p, had in state.suspects.items()}
    elif event.type == "attacked":
        state.attack = d["key"]
        _send(state, module.attacks[d["key"]].who, "", state.minute + 40, "")
    elif event.type == "fought_off":
        attack, state.attack = module.attacks[state.attack], ""
        state.attacked.append(d["key"])
        state.glimpsed[cid] = [d["key"], state.minute]
        for stake, to in attack.sets.items():
            state.stakes[stake] = [to, state.minute]
        state.news = f"{state.news} {attack.news}".strip()
    elif event.type == "glimpsed":
        state.glimpsed[cid] = [d["move"], state.minute]
    elif event.type == "chased":
        state.glimpsed[cid] = [state.glimpsed[cid][0], state.minute - 10]  # gone now, if they try again
        who = module.moves[state.glimpsed[cid][0]].who if state.glimpsed[cid][0] in module.moves else ""
        if state.errands.get(who, ["out"])[0] == "" and who not in state.gone:  # and back where they belong before anybody can count
            del state.errands[who]
            if block := module.block_at(who, state.minute):
                state.things[who].at = block.place
    elif event.type == "resolves":
        state.plans.append({"who": module.moves[d["move"]].who, "do": "move", "move": d["move"], "due": d["due"]})
    elif event.type == "resolved":
        move = module.moves[d["move"]]
        state.plans = [p for p in state.plans if p.get("move") != d["move"]]
        state.made.append(d["move"])
        if d["done"]:  # not if events overtook them
            for stake, to in {**move.sets, **d.get("drawn", {})}.items():
                state.stakes[stake] = [to, state.minute]
            state.news = f"{state.news} {move.news}".strip()
            if dead := d.get("killed"):
                state.gone.append(dead)
                state.plans = [p for p in state.plans if dead not in (p["who"], p.get("target"))]
                state.things[dead].at = ""
                state.things[move.kills].at = move.at
            if move.leaves:
                state.things[move.leaves].at = move.at
            if not move.who:
                return
            if move.masked:  # out of sight, and missing from their bed
                state.masked[d["move"]] = state.minute
                _send(state, move.who, "", d["until"], "")
                return
            _send(state, move.who, move.at, d["until"], f"to see to it yourself. {module.needs[move.meets_want].title}" if move.meets_want
                  else f"because you made up your mind to. {move.news}".strip())
            _meet(state, {"id": event_key(move.who, state.minute), "move": d["move"], "who": move.who, "at": move.at})
        else:
            _stay(state, move.who)
    elif event.type == "favour":
        who = d["who"]
        if d["act"] == "give":
            state.placed.pop(d["item"], None)
            state.things[d["item"]].at = CARRIED + cid
            state.handled.append(d["item"])
            state.allowed.append(who)
        elif d["act"] == "open":
            state.opened.append(d["item"])
            state.allowed.append(who)
        elif d["act"] == "come":
            state.company[who] = {"with": cid, "until": d["until"]}
            _send(state, who, state.characters[cid].place, d["until"],
                  f"with {state.characters[cid].name}, who asked you to come")
        else:
            state.company.pop(who, None)
            _send(state, who, d["place"], d["until"], f"because {state.characters[cid].name} asked you to")
    elif event.type == "parted":  # no longer keeping the player company
        who = d["who"]
        state.company.pop(who, None)
        if d["stay"]:
            _send(state, who, state.things[who].at, d["until"], f"because {state.characters[cid].name} asked you to wait here")
        elif who in state.errands:
            state.errands[who][1] = min(state.errands[who][1], d["until"])
    elif event.type == "came_upon":
        state.things[d["item"]].at = d["who"]
        state.placed.pop(d["item"], None)
        if d["need"]:  # they have it back, and owe nobody for it
            state.needs_met[d["need"]] = "found"
    elif event.type == "doubted":
        state.beliefs[d["person"]] = [b for b in state.beliefs.get(d["person"], []) if b["about"] != d["about"]]
        state.plans = [p for p in state.plans if not (p["who"] == d["person"] and p.get("target") == d["about"])]
    elif event.type in ("refused", "looked"):
        pass  # changes nothing but what they remember
    elif event.type == "hurried":
        for p in state.plans:
            if p.get("move") == d["move"]:
                p["due"] = d.get("due", state.minute)
    elif event.type == "hastened":  # someone walked there with them: they arrive together
        for p in state.plans:
            if p["who"] == d["who"]:
                p["due"] = state.minute
    elif event.type == "beat":  # so much of a meeting has been seen
        for meeting in state.meetings:
            if meeting["id"] == d["meeting"]:
                meeting["beat"] = d["beat"]
                if "deed" in d:  # what they came to have done, "" once it is known to be nothing the story turns on
                    meeting["deed"] = d["deed"]
    elif event.type == "staged":
        if not state.running:
            state.scene_log = []
        state.running = {"id": d["id"], "key": d["key"], "stage": d["stage"], **({"away": True} if d.get("away") else {})}
        stage = module.happenings[d["id"]].stages[d["stage"]]
        for who in d.get("freed", []):
            state.kept.pop(who, None), state.errands.pop(who, None)
            state.things[who].at = module.happenings[d["id"]].at
        for who in stage.present:  # whoever was out covered up is back among the rest before anybody is counted
            if state.errands.get(who, ["out"])[0] == "" and who not in state.gone:
                state.things[who].at = module.happenings[d["id"]].at
                del state.errands[who]
        if stage.asks and not d.get("away") and event.character in state.characters:
            state.characters[event.character].talking_to = stage.asks
        if not d.get("away") and d["key"] not in state.heard:
            state.heard.append(d["key"])
    elif event.type == "rescheduled":
        state.times[d["id"]] = (d["day"], d["minute"])
        state.news = f"{state.news} {d['news']}".strip()
    elif event.type == "finished":
        for stake, to in d.get("sets", {}).items():
            state.stakes[stake] = [to, state.minute]
        state.blamed = d.get("blamed") or state.blamed
        state.news = f"{state.news} {d.get('news', '')}".strip()
        state.running = None
        state.over.append(d["key"])
        if d.get("broken_off"):
            state.counted.append(d["key"])
        state.unmasked = []
        for who, where in d.get("leaves", {}).items():
            if who in state.errands:  # they are somewhere else on business of their own
                continue
            # where they go is where they now belong: what they "came from" is only where the scene had put them
            state.errands[who] = [where, state.minute + LINGER, where]
            state.why[who] = [where, f"after this: {module.happenings[state.over[-1].split('@')[0]].title}"]
    elif event.type == "unmasked":
        state.unmasked.append(d["person"])
    elif event.type == "called":
        state.called.append(d["key"])
    elif event.type == "scene":
        state.scene_log.append(d["text"])
        if state.running and d.get("turn"):  # the player has had a say at this stage
            state.running["turns"] = state.running.get("turns", 0) + 1
    elif event.type == "believed":
        held = state.beliefs.setdefault(d["person"], [])
        held[:] = [b for b in held if b["text"] != d["text"]]
        held.append({k: d.get(k, 0) for k in ("text", "held", "about", "from", "backing", "matter", "harms")})
        _claim_heard(state, module, event)
    elif event.type == "word_out":
        _word(state, cid, d["text"], d.get("about", []), d["holders"], wrong=d.get("wrong", ""))
    elif event.type == "passed":
        word = next(w for w in state.words if w.id == d["id"])
        word.heard[d["to"]] = {"from": d["from"], "minute": state.minute, "hops": word.heard[d["from"]]["hops"] + 1}
    elif event.type == "raised":
        next(w for w in state.words if w.id == d["id"]).heard[d["who"]]["raised"] = True
    elif event.type == "sought":
        by = state.characters[cid].name if cid in state.characters else "someone"
        _send(state, d["who"], d["at"], d["until"], f"looking for {by}, because of what is being said about you")
        if cid in state.characters:
            state.characters[cid].talking_to = d["who"]  # what is said next is said to them
    elif event.type == "felt":  # how someone feels about a character or another person
        key = f"{d['person']}|{d['toward']}"
        state.regard[key] = max(-3, min(3, state.regard.get(key, 0) + d["delta"]))
    elif event.type == "suspects":
        state.suspects.setdefault(d["person"], []).append({k: d[k] for k in ("key", "of", "by", "say", "from")})
    elif event.type == "aired":
        state.argued.append(f"{cid}|{d['say']}")
        if d["key"] not in state.heard_against.setdefault(cid, []):
            state.heard_against[cid].append(d["key"])
        state.aired.setdefault(cid, {})[d["person"]] = {"of": d["of"], "say": d["say"], "key": d["key"]}
    elif event.type == "argued":
        state.argued.append(f"{d['person']}|{d['key']}")
    elif event.type == "whispered":
        state.whispered[d["person"]] = state.whispered[d["to"]] = state.minute
    elif event.type == "pressed":
        state.pressed.append(f"{d['person']}|{d['of']}|{d['key']}")
        state.last_pressed = state.minute
    elif event.type == "voted":
        state.votes[cid] = {"for": d["for"], "key": d["key"]}
    elif event.type == "counted":
        state.counted.append(d["key"])
        state.pledges = {p: v for p, v in state.pledges.items() if p not in d.get("votes", {})}  # a promise is good for one count
    elif event.type == "leverage":
        had = state.leverage.setdefault(d["person"], {})
        for k in ("owed", "pressed"):
            had[k] = max(0, had.get(k, 0) + d.get(k, 0))
        for k in ("secret", "deal", "taken"):
            if k in d:
                had[k] = d[k]
        if d.get("bought"):
            had["bought"] = [*had.get("bought", []), d["bought"]]
    elif event.type == "pledged":
        state.pledges[d["person"]] = {"of": d["of"], "how": d["how"]}
    elif event.type == "unpledged":
        state.pledges = {p: v for p, v in state.pledges.items() if p not in d["people"]}
    elif event.type == "hinted":
        state.hinted.append(d["trade"])
    elif event.type == "locked_up":  # by the rest of them, for the night. What they had against them has been answered
        state.company.pop(d["who"], None)
        state.kept[d["who"]] = state.kept_last[d["who"]] = d["until"]
        _send(state, d["who"], d["at"], d["until"], "because the others voted to lock you in until morning")
        state.suspects = {p: [{**h, "by": min(h["by"], 1)} if h["of"] == d["who"] else h for h in had]
                          for p, had in state.suspects.items()}
    elif event.type == "unintended":
        _forgo(state, d["person"])
    elif event.type == "held":  # threatened with being told on
        if state.holds.get(d["person"], {}).get("outcome") != "gave" or d["outcome"] == "gave":
            state.holds[d["person"]] = {k: d[k] for k in ("secret", "matter", "to", "outcome", "ask", "so", "got")} | {"by": cid}
        if d["outcome"] == "gave" and d["ask"] == "silence":
            _forgo(state, d["person"])
            state.plans = [p for p in state.plans if not (p["who"] == d["person"] and p.get("target") == cid)]
            state.demands.pop(cid, None) if state.demands.get(cid, {}).get("by") == d["person"] else None
    elif event.type == "exposed_hold":
        state.holds[d["person"]]["spent"] = True
    elif event.type == "extorted":
        state.extorted[d["person"]] = state.extorted.get(d["person"], 0) + d["coins"]
        state.characters[cid].purse += d["coins"]
    elif event.type == "tasked":  # a new errand takes the place of the last
        state.plans = [p for p in state.plans if not (p["who"] == d["who"] and p["do"] == "task")]
        state.plans.append({**d, "do": "task", "i": 0, "leg": "", "with": [], "now": True})
        state.company.pop(d["who"], None)
        state.owed.pop(d["who"], None)
    elif event.type in ("task_step", "task_joined"):
        for p in state.plans:
            if p["who"] == d["who"] and p["do"] == "task":
                if event.type == "task_joined":
                    p["with"] = [*p["with"], d["other"]]
                else:
                    p.update(i=d["i"], due=d["due"], leg=d["leg"])
    elif event.type == "task_moved":
        doing = next((p["doing"] for p in state.plans if p["who"] == d["who"] and p["do"] == "task"), "")
        _send(state, d["who"], d["to"], d["until"], f"to {doing}" if doing else "on an errand")
    elif event.type == "task_ended":
        state.plans = [p for p in state.plans if not (p["who"] == d["who"] and p["do"] == "task")]
        if not d["ok"]:
            state.owed[d["who"]] = d["why"]
    elif event.type == "accounted":
        state.owed.pop(d["who"], None)
    elif event.type == "npc_took":
        state.handled.append(d["item"])
        state.placed.pop(d["item"], None)
        state.things[d["item"]].at = d["who"]
    elif event.type == "npc_gave":
        state.things[d["item"]].at = CARRIED + cid if d["to"] == cid else d["to"]
    elif event.type == "intends":  # a new one about the same person replaces the old; others wait their turn
        state.plans = [p for p in state.plans if not (p["who"] == d["person"] and p["do"] in DOING
                                                      and p.get("target") == d["target"])]
        state.plans.append({**d, "who": d["person"], "do": d["act"]})
    elif event.type == "acted":
        state.plans = [p for p in state.plans if not (p["who"] == d["person"] and p["do"] in DOING
                                                      and p.get("target") == d.get("target"))]
        if d["act"] != "shun" and d["at"] and d.get("target"):
            _meet(state, {"id": event_key(d["person"], state.minute), "who": d["person"], "with": d["target"],
                          "at": d["at"], "about": d.get("text", ""), "act": d["act"], "gives": d.get("gives", False),
                          "there": d.get("there", False),
                          "asked": d.get("asked", ""), "note": d.get("note", ""),
                          **{k: d[k] for k in ("purpose", "tone", "threatened", "words", "settled") if k in d}})
        if d["act"] != "shun" and d["at"]:
            _send(state, d["person"], d["at"], d["until"], f"to take something up with {_called(state, d.get('target', ''))}")
    elif event.type == "confiscated":
        held = state.seized.get(cid, {"items": [], "victims": []})
        state.seized[cid] = {"by": d["by"], "items": held["items"] + d["items"],
                             "victims": sorted(set(held["victims"] + d["victims"]))}
        for iid in d["items"]:
            state.things[iid].at = d["by"]
    elif event.type == "reclaimed":
        for iid in state.seized.pop(cid, {}).get("items", []):
            if state.things[iid].at == d["by"]:
                state.things[iid].at = CARRIED + cid
    elif event.type == "deferred":
        for p in state.plans:
            if p["who"] == d["who"] and p["do"] == d["do"] and p.get("target") == cid:
                p["due"] = d["until"]
    elif event.type == "charged":
        for p in [*state.plans, *([state.demands[cid]] if cid in state.demands else [])]:
            if (p.get("target") == cid or "by" in p) and d["what"] not in p.get("text", d["what"]):
                p["text"] = f"{p['text']}, and {d['what']}"
    elif event.type == "pardoned":
        state.demands.pop(cid, None)
        for p in state.plans:
            if p.get("target") == cid and p["do"] in ("report", "summon", "arrest"):
                _stay(state, p["who"])
        state.plans = [p for p in state.plans
                       if not (p.get("target") == cid and p["do"] in ("report", "summon", "arrest"))]
    elif event.type == "heard_of":
        state.heard_of[cid] = sorted({*state.heard_of.get(cid, []), *d["places"]})
    elif event.type == "grudged":
        state.grudge_count += 1
        state.grudges.append({"id": state.grudge_count, "who": d["person"], "by": cid, "kind": d["kind"],
                              "what": d["what"], "item": d["item"], "weight": d["weight"], "sorry": False})
    elif event.type == "apologised":
        for g in state.grudges:
            if g["id"] == d["id"]:
                g["sorry"] = True
    elif event.type == "eased":
        for g in state.grudges:
            if g["id"] == d["id"]:
                g["weight"] -= d["weight"]
        state.grudges = [g for g in state.grudges if g["weight"] > 0]
        if not any(g["who"] == d["person"] and g["by"] == cid for g in state.grudges):
            state.forgiven[cid] = sorted({*state.forgiven.get(cid, []), d["person"]})
    elif event.type == "mended":
        state.broken = [i for i in state.broken if i != d["item"]]
    elif event.type == "fulfilled":
        state.needs_met[d["need"]] = d["how"]
        state.company.pop(module.needs[d["need"]].who, None)
        for iid in d["reward"]:
            state.things[iid].at = CARRIED + cid
    elif event.type == "unmet":
        state.needs_met.pop(d["need"], None)
    elif event.type == "noted":
        if d["phase"] >= 0:
            state.noted[d["need"]] = d["phase"]
        elif d["need"] not in state.voiced:
            state.voiced.append(d["need"])
    elif event.type == "lied":
        state.lie_count += 1
        state.lies.append({**d, "id": state.lie_count, "by": cid})
    elif event.type == "exposed":
        state.lies = [x for x in state.lies if x["id"] != d["id"]]
    elif event.type == "planned":
        state.plans.append(d)
    elif event.type == "found_way":  # there, and staying: they have what they came for
        state.plans = [p for p in state.plans if not (p["who"] == d["who"] and p["do"] == "find")]
        _send(state, d["who"], d["at"], d["until"], "looking for what you were told was here")
    elif event.type == "departed":  # said their piece, and gone
        _send(state, d["who"], "", d["until"], "")
        for p in state.plans:
            if p["who"] == d["who"]:
                p["left"] = True
    elif event.type == "overtaken":  # someone on the road, caught up with
        _send(state, d["who"], d["at"], d["until"], "on your way somewhere")
        for p in state.plans:
            if p["who"] == d["who"]:
                p["due"] = max(p["due"], d["until"])
    elif event.type == "carried":
        mine = next((p for p in state.plans if p["who"] == d["who"] and p["do"] == d["do"]), None)
        if mine:
            state.plans.remove(mine)
        if d["at"]:
            about = _called(state, mine.get("target", "")) if mine else ""
            to = _called(state, mine.get("to", "")) if mine else ""
            _send(state, d["who"], d["at"], d["until"], {
                "arrest": f"to take {about} in hand", "report": f"to tell {to} what {about} did",
                "summon": f"to have {about} taken in hand"}.get(d["do"], "to see to something you had decided on"))
    elif event.type == "forgone":
        state.plans = [p for p in state.plans if not (p["who"] == d["who"] and p.get("target") == cid)]
        _stay(state, d["who"])
    elif event.type == "demanded":
        state.demands[cid] = {"by": d["by"], "text": d["text"]}
    elif event.type == "warned":
        state.demands[cid]["warned"] = True
    elif event.type == "settled":
        state.demands.pop(cid, None)
    elif event.type == "detained":
        state.demands.pop(cid, None)
        for p in state.plans:
            if p.get("target") == cid and p["do"] not in ("confront", "tell", "visit", "shun"):
                _stay(state, p["who"])
        state.plans = [p for p in state.plans if p.get("target") != cid or p["do"] in ("confront", "tell", "visit", "shun")]
        state.held_until[cid] = d["until"]
        state.locked_by[cid] = d["by"]
        state.characters[cid].place = d["at"]
        state.characters[cid].talking_to = None
        if d["at"] not in state.characters[cid].visited:
            state.characters[cid].visited.append(d["at"])
    elif event.type == "released":
        state.held_until.pop(cid, None)
    elif event.type == "ended":
        state.ending = d["ending"]
        ending = module.endings[d["ending"]]
        for stake, to in ending.sets.items():
            state.stakes[stake] = [to, state.minute]
        state.gone += ending.gone
        state.news = f"{state.news} {ending.news}".strip()
    else:
        if event.type not in ("disclosed", "gossiped"):  # written by older saves; nothing to do now
            raise ValueError(f"unknown event type {event.type!r}")


def _word(state: WorldState, by: str, text: str, about: list, holders: list, claim: str = "", wrong: str = "") -> None:
    word = next((w for w in state.words if (w.by, w.text) == (by, text)), None)
    if not word:
        word = Word(id=f"w{len(state.words) + 1}", by=by, text=text, claim=claim, about=[a for a in about if a], wrong=wrong)
        state.words.append(word)
    for pid in holders:
        word.heard.setdefault(pid, {"from": "", "minute": state.minute, "hops": 0})


def _claim_heard(state: WorldState, module: ModuleDef, event: Event) -> None:
    """What the player says about somebody is worth repeating, by whoever hears it. When one of them takes it to
    someone else, that one has it from them."""
    d = event.data  # the record names who said it, not which character that is
    cid = event.character or next((k for k, c in state.characters.items() if c.name == d["from"]), "")
    player = state.characters.get(cid)
    if player and d["from"] == player.name:
        if not d.get("about"):
            return
        holders = [d["person"]]
        if state.things[d["person"]].at == player.place:  # said in a room, not down a line
            holders += [p for p in module.people if p not in state.gone and state.things[p].at == player.place]
        claim = d["text"].rstrip(". ")
        _word(state, cid, f'{player.name} is telling people, "{claim}."', [d["about"]], holders, d["text"])
        return
    teller = next((p for p in module.people if state.things[p].name == d["from"]), "")
    for word in state.words:
        if teller in word.heard and word.claim == d["text"] and d["person"] not in word.heard:
            word.heard[d["person"]] = {"from": teller, "minute": state.minute, "hops": word.heard[teller]["hops"] + 1}


def time_of_day(minute: int) -> str:
    """A time as people say it, so that it agrees with "half past nine" in what is written."""
    rest = minute % (24 * 60)
    if rest in (0, 12 * 60):
        return "noon" if rest else "midnight"
    return f"{(rest // 60) % 12 or 12}:{rest % 60:02d} {'am' if rest < 12 * 60 else 'pm'}"


def clock_text(module: ModuleDef, minute: int) -> str:
    """The day and time: the day of the week where the module says which it starts on, so that it agrees with talk."""
    return f"{module.day_name(minute // (24 * 60) + 1)}, {time_of_day(minute)}"
