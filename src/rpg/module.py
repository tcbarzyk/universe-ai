"""Load a game module (a data package) and validate it. Nothing here is setting-specific."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # catch typos in module files


class Place(_Strict):
    name: str
    wild: bool = False  # out of the law's reach: nobody comes here to take you
    keeper: str = ""  # person who can bar the door
    description: str
    aliases: list[str] = []  # other words people use for it
    facts: str = ""  # true of it, for the models to work from. Never printed as written
    crowd: str = ""  # unnamed people visibly about; any of them can become a person
    known: bool = False  # part of the basic local layout: every character knows it exists and where it is
    dark: bool = False  # nothing to see by but what you carry
    milestone: bool = False  # getting here for the first time teaches you something
    x: float | None = None  # where it sits on the player's map (any units); all or none of the places need them
    y: float | None = None
    phone: bool = False  # there is a telephone here
    studio: bool = False  # there is a microphone that goes out on air
    sky: bool = False  # the sky can be seen from here (see Setting.skies)


class Hazard(_Strict):
    """Something dangerous on a path. Crossing it for the first time makes a roll; failing costs wounds."""

    text: str  # what the danger is, in a few words
    ability: str
    skill: str = ""
    difficulty: str = "hard"
    danger: str = "high"  # "low" or "high": how badly a failure can hurt


class PathDef(_Strict):
    between: tuple[str, str]
    minutes: int = Field(gt=0)
    hazard: Hazard | None = None
    guard: str = ""  # person who can close this way to someone, while they are at one end of it
    aliases: list[str] = []  # what a player might call the way itself ("the ladder"), so that using it takes it
    barred: list[str] = []  # items across this way: getting past any one of them opens it


class Offer(_Strict):
    """Something a person will hand over, and what they want for it. The engine keeps the deal, not the talk."""

    item: str  # an item id the person holds (the item's `place` is the person's id)
    wants: str = "work"  # "work" (a stretch of labour), "coin", or the id of an item the buyer must give up
    price: int = 0  # coins, when wants is "coin"
    minutes: int = 480  # how long the work takes


class Block(_Strict):
    """One stretch of a person's day, lasting until the next block starts (the last one runs past midnight)."""

    at: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    place: str
    doing: str  # "working the bellows"
    state: str = Field(default="free", pattern="^(free|busy|asleep)$")

    @property
    def start(self) -> int:
        return int(self.at[:2]) * 60 + int(self.at[3:])


class Clue(_Strict):
    """A piece of a mystery. Code decides when it is learned; the model only puts it into a person's mouth."""

    source: str  # a person id (learned by asking) or an item id (learned by examining or finding it)
    text: str  # what goes in the player's notes
    say: str = ""  # what a person is told to convey; defaults to `text`
    topics: list[str] = []  # words that go with it: they choose it only when no model can be asked
    asks: str = ""  # what has to be asked to be told it, as the judge and the person are given it
    needs: list[str] = []  # clue ids that must be known first
    needs_any: list[str] = []  # at least one of these must be known first
    when: dict[str, str] = {}  # only said while the story stands this way: a lie nobody keeps up once all is known
    reveal: str = ""  # for a person with an account: added to it only while the gates above are open
    regard: int = -3  # the least this person must think of the player
    free: bool = False  # only when they are not busy
    played: bool = False  # from a recording: only by playing it, never by looking at it
    afar: bool = False  # only ever said down a telephone, by someone who cannot be seen
    truth: str = Field(default="true", pattern="^(legend|partly|true)$")
    supports: str = ""  # the conclusion it points towards
    about: str = ""  # which further question it bears on (see Question); empty means the main one
    concerns: str = ""  # who or what the journal files it under: only what its text names, never a conclusion
    points: list[str] = []  # where to go next: places, people or things, each named in `text`
    admits: bool = False  # learning it from them is them owning up to what they did
    over: str = ""  # an item: once it has been moved from where the module put it, this is no longer so
    numbers: list[str] = []  # people whose numbers it gives you
    catches: str = ""  # a lie (another clue of theirs) that this is the truth behind: got only by catching them out
    maybe: list[str] = []  # guesses at what it means, that somebody talking it over may make: never the truth given away
    breaks: list[str] = []  # clues or things, any one of which disproves that lie
    # ...or one from each of these lists, side by side: either alone can be explained away (see Answer) (D-075)
    together: list[list[str]] = []

    def against(self) -> set[str]:
        """Everything that tells against the lie, whether or not it is enough alone."""
        return {*self.breaks, *(k for part in self.together for k in part)}

    def enough(self, brought) -> list[str]:
        """The least of what was brought that disproves the lie; [] if it does not."""
        if alone := next((k for k in brought if k in self.breaks), ""):
            return [alone]
        pair = [next((k for k in brought if k in part), "") for part in self.together]
        return pair if pair and all(pair) else []


class Answer(_Strict):
    """What somebody says when a thing is put to them that does not break a story of theirs (D-066)."""

    who: str
    to: list[str]  # clues or things, any one of which draws it
    say: str  # their own words, printed as written
    tells: str = ""  # a clue they give away in saying it
    when: dict[str, str] = {}


class Change(_Strict):
    """A way a stake can be altered: what a player must do, where, with what, and how hard it is."""

    to: str  # the state it leaves the stake in
    deed: str  # the act in plain words; a model matches what the player says to one of these
    at: str  # place
    needs: str = ""  # something carried must give this (see Item.gives)
    spends: bool = False  # what gave it is used up, or stays where it was fitted: they no longer have it
    ability: str = ""  # "" means it is simply done: nothing is rolled
    skill: str = ""
    difficulty: str = ""
    danger: str = "none"
    done: str  # what the player sees on success
    failed: str = ""
    news: str = ""  # what everyone knows once it is done
    knows: list[str] = []  # any one of these clues is needed to back it up
    during: str = ""  # a happening: only possible while that is going on
    cost: int = 0  # coins it takes; paying needs no roll
    when: dict[str, str] = {}  # only while the story stands this way
    after: list[str] = []  # items that must first be got past: opened, broken or burnt
    present: list[str] = []  # it takes these people: only where they all are
    spoken: bool = False  # something put to the `present` in words: heard in talk, wherever they are
    unwatched: list[str] = []  # not while any of these is here and awake
    gone: list[str] = []  # people who leave for good once it is done
    shut_in: dict[str, str] = {}  # person -> place they are kept in from then on: found there, and going nowhere
    tells: list[str] = []  # clues that doing it gives
    words: list[list[str]] = []  # `spoken`: a line with one of each of these in it is this deed, however it was meant to be put to them
    starts: str = ""  # a happening that begins there and then, in place of whatever scene was going on
    called: bool = False  # shouting for anybody, with nobody there to talk to, does it
    goes: str = ""  # the place it leaves you in, by the ordinary way there
    confirm: str = ""  # it cannot be undone: said, with (y/n), before it is tried
    not_yet: str = ""  # what is seen when it is tried while `when` does not hold
    already: str = ""  # what is seen when it is tried and is done already
    settles: list[str] = []  # matters its news closes: what anyone had been told about them no longer stands


class Stake(_Strict):
    """Something the story turns on. Endings read its state, however the player brought it about."""

    name: str
    initial: str
    changes: list[Change]
    item: str = ""  # an item whose description follows the state...
    looks: dict[str, str] = {}  # ...state -> description
    also: dict[str, dict[str, str]] = {}  # other items it changes the look of -> state -> description
    lasts: int = 0  # minutes after which it falls back to its initial state (0 = it stays)
    others: list[str] = []  # states only an ending leaves it in
    kept_from: str = ""  # while it stands as it began, nobody passes on to this person what is being said of them


class Line(_Strict):
    """Something a person says in a scene. The module says what it is about; a model finds the words."""

    who: str
    cue: str


class Put(_Strict):
    """An accusation that a scene has made for the player, who has only to say it."""

    to: str
    who: str
    charge: str
    key: str  # the clue it rests on
    wants: str = ""  # what `to` says when asked what to do now


class Rounds(_Strict):
    """Something each of them does in turn, in whatever order the player picks (rpg/rounds.py). Whoever a later stage `puts` is the one it shows up."""

    does: dict[str, str]  # person -> their turn, when there is nothing to show
    done: str  # how somebody who has been is spoken of: "worn a mask, and it came off wet"
    chosen: str  # said when the player leaves it to the rest: {who} is whoever they pick
    balks: dict[str, str] = {}  # one of these, drawn by the dice, will not, and says why
    ability: str = "Charisma"
    skill: str = "Persuasion"
    difficulty: str = "routine"
    coaxed: dict[str, str] = {}
    unmoved: dict[str, str] = {}
    forced: dict[str, str] = {}
    excused: dict[str, str] = {}
    balked_reason: str = ""  # what everybody has against {who} once they are let off
    cornered: dict[str, str] = {}  # person -> the attack they make when nobody else is left to go


class Stage(_Strict):
    text: str  # what the player sees
    now: str = ""  # what is going on by then, for anyone who arrives or looks round
    when: dict[str, str] = {}  # stake states it needs; a stage that does not fit is skipped
    present: list[str] = []  # people brought here, whatever their schedules say
    asks: str = ""  # who turns to the player: what is next said to nobody by name is said to them
    tells: list[str] = []  # needs its words make plain, which go in the journal
    shows: list[str] = []  # clues that whoever is there has from it
    # it has shown who did it, and `to` is waiting for the player to say so: "yes" does it, or any plain words for it
    puts: "Put | None" = None
    settles: bool = False  # the player has not said it, so whoever an earlier stage `puts` it to says it for them
    rounds: "Rounds | None" = None  # it waits here until everybody has had their turn
    lines: list[Line] = []
    # everybody present says whom they suspect; the player is asked for a name; the names are counted (rpg/suspicion.py)
    votes: Literal["", "round", "ask", "count"] = ""


class Mask(_Strict):
    """How someone looks in a scene to a player who has not yet gone up to them."""

    name: str  # "cloaked figure"
    description: str
    aliases: list[str] = []
    clue: str = ""  # learned by seeing who it is


class Shift(_Strict):
    """A reason a scene's time moves, earlier or later. It moves once, before it has begun, and everyone hears."""

    day: int
    minute: int
    news: str  # what everyone knows, and the player is told: why, as far as anyone can say
    when: dict[str, str] = {}
    doubts: str = ""  # only once this person has been persuaded of something against somebody
    after: tuple[int, int] | None = None  # (day, minute): not decided before then


class Outcome(_Strict):
    """How a scene came out, read from what is true when it ends. The first that fits applies."""

    when: dict[str, str] = {}
    met: str = ""  # a need that has been filled
    sets: dict[str, str] = {}
    news: str = ""


class After(_Strict):
    """What became of somebody, said after the ending. The first line for each person that fits is used."""

    who: str
    text: str
    when: dict[str, str] = {}
    blamed: str = ""  # only if this person had the blame
    met: str = ""  # only if this need was filled
    did: str = ""  # only if this move was carried out: it came about by their doing, not the player's


class Mind(_Strict):
    """What is going through somebody in the middle of a scene, while `when` is so."""

    text: str
    when: dict[str, str] = {}
    faced: bool = False  # in place of the rest, once the scene has turned to them (`Stage.asks`)


class Happening(_Strict):
    """Something that takes place at a set time whether or not anyone watches, played a stage per turn to who does."""

    title: str
    at: str  # place
    days: list[int]
    minute: int  # time of day it starts
    window: int = 60  # how long after that someone arriving still catches it
    when: dict[str, str] = {}
    stages: list[Stage]
    stays: bool = False  # a gathering: people stay its whole time, however soon the watcher has heard it all
    call: str = ""  # what the player hears if they are elsewhere when it starts
    clue: str = ""  # learned by being there
    waits: list[str] = []  # stakes that must be decided too, before `closes` ends it
    closes: str = ""  # a stake: once it is decided there is nothing left to wait for, and the scene ends
    final: bool = False  # the story's ending is decided when it is over
    early: str = ""  # a person who may be told what `closes` settles before then, wherever they are
    shifts: list[Shift] = []
    outcomes: list[Outcome] = []
    blames: bool = False  # it ends with whoever the company believes ill of carrying the blame
    culprit: str = ""  # who "culprit" stands for in this scene if nobody has been blamed
    unless_met: str = ""  # it never happens once this need is filled
    warn: str = ""  # the journal's notice that it is coming; {when} is its time
    parting: str = ""  # said as it breaks up, so nobody leaves without a reason
    masks: dict[str, Mask] = {}  # person -> how they look until the player goes up to them
    leaves: dict[str, str] = {}  # person -> where they go when it is over, so nobody is left standing there
    uses: str = ""  # an item it is all about: while it goes on, putting that on is taking your turn
    once: bool = False  # played out on one of its days, it does not come again on another
    everybody: bool = False  # it takes all of them: whoever the others had locked in is let out for it
    hushed: bool = False  # nobody has a thought for their own small affairs while it is on
    minds: dict[str, list[Mind]] = {}  # person -> what is going through them: a scene in which everything else is forgotten (theory.uproar)
    quiet: dict[str, str] = {}  # person -> what is on their mind: a scene in which nobody works anything out (rpg/theory.py)


WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TRIGGERS = ("missing:", "arrives:", "after:", "state", "suspects:")  # what may stir somebody, besides believing a matter


class Turned(_Strict):
    """Who somebody proves to be once they are found out, in place of everything written for whom they passed as (D-089)."""

    who: dict[str, dict[str, str]]  # person -> the stake states in which it is so of them
    persona: str
    temperament: str
    voice: str
    want: str
    doing: str  # after "they are"
    lines: list[str] = []
    mind: list[str]  # what they know, and what they think, now that there is nothing to hide


class Move(_Strict):
    """Something a person may do about what they want: once stirred, after a while, when the moment suits them."""

    who: str = ""  # nobody: it happens, and no one is seen to do it
    matter: str = ""  # stirred by being convinced or accused of this
    at: str  # where they go to do it
    meets: str = ""  # who it is done to: it waits until they are there
    delay: int = Field(default=30, ge=0)  # minutes before they act; 0 is in the same breath
    when: dict[str, str] = {}  # only if this is still so by then
    sets: dict[str, str] = {}
    # person -> what it sets if the lot falls on them. One is drawn by this game's dice, never anybody locked in
    draws: dict[str, dict[str, str]] = {}
    seen: str = ""  # what a player who is there sees
    tells: list[str] = []  # clues a player who is there has from seeing it
    without: list[str] = []  # what they have left off while they are at it, by where it is worn: "over" is a coat
    news: str = ""  # what everyone knows afterwards; empty if it is done quietly
    pardons: bool = False  # whatever is being done about the player is dropped
    settles: list[str] = []  # matters its news closes (see Change.settles)
    confesses: bool = False  # doing it gives away what they were keeping to themselves
    stirs: list[str] = []  # also stirred by: "missing:<item>", "arrives:<person or player>", "after:<minutes>", "state"
    spread: int = Field(default=0, ge=0)  # up to this many minutes more, different from game to game
    moment: Literal["", "unwatched", "watched"] = ""  # they wait for it, for `patience`, then act whatever
    patience: int = Field(default=120, gt=0)
    want: str = ""  # of the things stirred under one want at once, only one is done
    meets_want: str = ""  # doing it fills this need without the player, who gets nothing for it
    masked: bool = False  # nobody can tell who it is: `seen` must not say, and they are simply missing from where they should be
    pressed: bool = False  # only if somebody has begun to suspect whoever does it, or the player has accused them; otherwise it is let go
    before: int = Field(default=0, ge=0)  # minutes from the start: not done by then, it is let go
    hunts: bool = False  # the lot falls on whoever is closest to suspecting them, or now and then the next closest
    spares: str = ""  # a stake: whoever it names is out of the lot
    onto: str = ""  # `kills`: what the rest say, once it is known, of whoever the dead one suspected: {dead}, {who}
    kills: str = ""  # whoever the lot falls on dies, and this item, their body, lies there from then on
    leaves: str = ""  # an item nobody had seen until then, left where it was done
    chased: str = ""  # masked: what comes of going after them. They are never caught
    leads: str = ""  # the place where that ends
    trail: list[str] = []  # clues to be had there
    besides: dict[str, str] = {}  # person -> a clue: going after them also gives one of these, drawn by the dice, so that it is not plain who


class Attack(_Strict):
    """Somebody who cannot be made out comes at the player, alone in the wrong place at the wrong time. What the player does next
    settles it: every way it can end is written here, so nothing about it is made up (rpg/ambush.py, D-090)."""

    who: str
    when: dict[str, str]
    begins: int  # minutes from the story's first midnight
    ends: int
    places: list[str]
    comes: str  # what is seen
    won: str  # they fought and got the better of it
    marked: str  # they fought and were hurt, but got something from it
    lost: str  # they fought badly, or did nothing
    armed: dict[str, str] = {}  # won, marked and lost again, with {weapon} in the player's hand
    fled: str
    caught: str  # they ran, not fast enough
    called: str  # they shouted for help
    tells: list[str]  # clues from having had hold of it
    sets: dict[str, str] = {}
    news: str = ""


class Phase(_Strict):
    """How an unfilled need looks and sounds from a given day on."""

    day: int = Field(ge=0)
    seen: str
    heard: str = ""  # what troubles them, in their own terms; kept from the last phase that says


class Need(_Strict):
    """A real lack. It names what would settle it, not what anyone must do."""

    who: str
    title: str
    gift: str = ""  # handing them this item, or part of it, fills it
    also: dict[str, str] = {}  # others who may be handed it in their place -> what they say on getting it
    stake: dict[str, str] = {}  # or this coming to be so
    put: tuple[str, str] | None = None  # or this item being on that one
    matters: dict[str, bool] = {}  # or their believing one of these; False marks a comforting untruth
    deny: str = ""  # who would know it for one
    phases: list[Phase] = Field(min_length=1)
    reward: list[str] = []
    sets: dict[str, str] = {}  # how the story stands once it is filled
    thanks: str = ""
    tells: list[str] = []  # clues that filling it puts on record: what is owned up to in handing over


class Ending(_Strict):
    title: str
    when: dict[str, str] = {}  # stake id -> state; all must hold
    text: str
    sets: dict[str, str] = {}  # what it leaves true
    gone: list[str] = []  # people who leave for good
    news: str = ""  # what everyone knows from then on
    settles: list[str] = []  # matters its news closes (see Change.settles)


class Ease(_Strict):
    """A reason that makes agreeing easier, while it holds."""

    why: str  # shown beside the number in the roll
    by: int
    when: dict[str, str] = {}
    who: str = ""  # someone who has to be at one of `at`
    at: list[str] = []


class Deal(_Strict):
    """Something a person can be brought to agree to. These are the only promises that count: once struck it is
    recorded, changes how the story stands, and goes in the journal."""

    who: str
    asks: str  # what they would be agreeing to, in plain words
    entry: str  # the journal line once they have, which everyone also comes to know
    knows: list[str] = []  # any one of these clues is needed before they will hear of it
    when: dict[str, str] = {}
    hard: int = 0  # added to what it takes to be believed
    sets: dict[str, str] = {}
    opens: str = ""  # a shut way they open from their own side on agreeing; a threat never gets it
    to: str = ""  # where they come to then
    eases: list[Ease] = []


class Secret(_Strict):
    """What somebody would not have known, which can be kept, held over them, or sold (D-082)."""

    knows: list[str] = Field(min_length=1)  # any one of these clues is enough to know it
    matter: str  # what it is, to go after "about": "the tins under the bunkroom floor"
    hurts: str  # who they would least like to hear it


class Trade(_Strict):
    """Something somebody has noticed and will not say for nothing (D-082)."""

    who: str
    tells: str  # the clue they give up, whose `say` is printed as they say it
    hint: str  # what shows, with only the two of them there, that they are keeping something back
    when: dict[str, str] = {}


class Reason(_Strict):
    """Something that tells against somebody, in the words of whoever holds it (D-071)."""

    of: str  # who it tells against: a person, or "player"
    who: list[str] = []  # who has it for themselves; everybody else has to be told, or shown
    say: str  # said aloud as written; {player} is filled in. True, or honestly believed
    told: str = ""  # how somebody puts it who only heard of it: needed when `say` speaks of what "I" saw or did
    by: int = 2  # how much it weighs
    after: int = 0  # minutes into the story before it comes up
    when: dict[str, str] = {}  # it counts only while the story stands this way
    seen: list[str] = []  # clues or things: whoever is shown one takes it up
    tells: str = ""  # a clue the player has from hearing it said
    answered: str = ""  # the clue that explains it: whoever has heard that puts forward what came out instead
    loose: bool = False  # it happened in the night: not if they were locked in then
    maybe: list[str] = []  # what else could explain it, said as a guess


class Goal(_Strict):
    title: str
    question: str
    deadline_day: int = Field(gt=0)
    deadline: str  # what happens then, as the player knows it
    deadline_minute: int = 18 * 60  # time of day on the deadline day when the ending is decided
    seen_in: list[str] = []  # places or things in plain view that show the player what the goal is about


class Question(_Strict):
    """A second thing to get to the bottom of, with its own place in the journal."""

    title: str
    question: str
    shown: str = ""  # a clue: until it is known the question has not occurred to anyone
    settled: dict[str, str] = {}  # stake states that answer it
    known: str = ""  # a clue that answers it too
    answered: str = ""  # what the journal says once it is


class Known(_Strict):
    """Something held true only while the story stands a certain way."""

    text: str
    when: dict[str, str] = {}  # stake id -> state
    after: list[str] = []  # items: only once every one of them has been opened or broken
    before: list[str] = []  # items: only while none of them has been


class Weight(_Strict):
    """Something that sits on everybody, from a given time and while the story stands a certain way."""

    text: str
    from_minute: int = 0
    when: dict[str, str] = {}
    who: list[str] = []  # who it is on; empty means everyone


class Claim(_Strict):
    """Where somebody says they were, when it is not where they were."""

    place: str
    doing: str
    state: Literal["awake", "asleep"] = "awake"
    until: str = ""  # the clue in which they own up
    when: dict[str, str] = {}  # stake id -> state: told only while this holds


class Was(_Strict):
    """What somebody was doing before the story opened, from `at` until their next one."""

    at: str = Field(pattern=r"^(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d\d:\d\d$")
    place: str
    doing: str  # after "you were in the mess,"
    state: Literal["awake", "asleep"] = "awake"
    notices: bool = True  # false: too busy, or too dark, to say who else was about
    claims: Claim | None = None


class Person(_Strict):
    name: str
    place: str
    description: str  # looks only: what a stranger would see at any hour. Not what they are doing
    doing: str = ""  # what they are busy with as the story opens, after "you are": "making a list"
    post: str = ""  # why they are at their own place, after "you are": "on shift at your desk"
    want: str = ""
    private: str = ""  # never shown to the player
    aliases: list[str] = []
    knows: list[str | Known] = []  # what they know or believe (not all of it true)
    background: str = ""  # their past as plain fact: origin, family, how they came to be here
    temperament: str = ""  # how they carry themselves and treat people
    voice: str = ""  # how they talk
    lines: list[str] = []  # two or three sample lines in their own voice
    lies: tuple[Literal["on", "in", "under", "against", "beside", "behind"], str] | None = None  # what they are on
    found: str = ""  # the same, as told, while it is still so
    persona: str = ""  # loves, grudges, habits and a few fixed facts, for the scene writer. No secrets or clues
    habit: str = ""  # a tic or pet subject, shown to the model only now and then so that it does not wear out
    # A person with an account talks freely from it (on the "teller" model) instead of being fed one line at a time.
    account: str = ""  # everything they will say to anyone, in prose, addressed to them ("You ...")
    offers: list[Offer] = []
    purse: int = 0  # coins that can be got out of them
    taken: str = ""  # what is seen as the others vote to lock them in
    bold: int = Field(default=0, ge=-2, le=2)  # -2 runs for help .. 2 settles things themselves
    powers: list[Literal["order", "detain"]] = []  # can order someone seized, or can do the seizing
    buys: bool = False  # pays coin for anything that has a value
    wants: list[str] = []  # items they would be truly glad to be given, or a part of one
    feels: dict[str, int] = {}  # other person -> -3 .. 3, how they start out feeling about them
    refers: dict[str, str] = {}  # person id -> what they would send you to that person for
    listed: bool = False  # anyone can ring them
    listens: bool = False  # has the radio on
    seeks: str = ""  # a person or thing they are looking for: told where, they go
    shaken: str = ""  # how what has happened has taken them, and what it makes them do
    rings_back: str = ""  # what they say on ringing again after putting the telephone down
    hiding: dict[str, str] = {}  # stake -> state: while it stands so only the player finds them, and company waits outside
    known_as: str = ""  # what the player already knows of them going in: their line in the journal's who's who
    poses: str = ""  # where they let on to be, to anyone who cannot see them
    poses_until: str = ""  # the clue that ends the pretence
    poses_then: str = ""  # what they say of it afterwards; empty means they own where they are

    @field_validator("refers", mode="before")
    @classmethod
    def _old_refers(cls, v):
        return {} if isinstance(v, str) else v  # saves carry their module; early ones held a sentence here
    schedule: list[Block] = []  # empty = always where `place` says
    wears: dict[str, str] = {}  # slot -> what they have on as the story opens; never also in the description


class Item(_Strict):
    name: str
    place: str
    description: str
    portable: bool = True
    hidden: int | None = None  # unseen until looked for (D-058); the number is no longer read
    tucked: bool = False  # never found by searching the room, whatever it `lies` against
    spot_known_to: list[str] = []  # who knows where it was put
    gives: list[str] = []  # what carrying it lets you do, as named by Change.needs
    owner: str = ""  # person whose it is; taking or breaking it wrongs them
    known_to: list[str] | None = None  # who else would know it for theirs; unset means anyone in the town
    breakable: bool | None = None  # None: judged once, when someone tries
    portion: str = ""  # what a takeable part of it is called
    weapon: bool = False  # taken off you if you are locked up
    aliases: list[str] = []  # other words people use for it
    value: int = 0  # coins a buyer pays for it
    fuel: int = 0  # minutes of light it gives; poured into your lamp as you get it. A seller never runs out
    milestone: bool = False  # getting hold of it teaches you something
    in_hand: bool = False  # its `place` is a person, and anyone with them can see it: looked at, but not read
    writing: str = ""  # what is written on it, shown word for word to whoever looks
    # doing things to things (rpg/craft.py)
    props: list[Literal["locked", "burns", "breaks"]] = []
    abilities: list[Literal["opens", "pries", "strikes", "flame", "reaches", "raises", "ties", "hooks", "cuts", "calls"]] = []
    shut: Literal["", "loose", "sealed"] = ""  # closed without a lock: loose opens by hand, sealed takes a tool
    crude: bool = False  # makeshift: doing its work with it is a roll
    within: str = ""  # sewn or fixed into that item (keep it `hidden`): it takes something sharp to get out
    shows: str = ""  # what is noticed about the item it is within, while it is still there
    key: str = ""  # the item that unlocks it
    high: bool = False  # out of reach until reached, climbed to or brought down
    drops: list[str] = []  # high items that come down when this gives way (it holds them up)
    inside: list[str] = []  # hidden items shown once it is got past
    lose: list[str] = []  # items that burn with it, unless carried off first
    worked: str = ""  # said when it is got past
    put_on: str = ""  # what comes of putting it on for a minute, for a thing that hangs here for anybody to use
    then: str = ""  # its description once opened, broken or burnt
    # what it rests on, in, under, against or beside: (how, item id). Position relative to another thing is data, never only prose
    lies: tuple[Literal["on", "in", "under", "against", "beside", "behind"], str] | None = None
    facts: str = ""  # true of it while it is whole, for the models to work from. Never printed as written
    see_through: bool = False  # across a way, but the far side can be seen past it
    flammable: bool = False  # catches from something burning that it touches
    found: str = ""  # where it lies. Told only until it is handled or brought down, never part of the thing itself
    # person -> matter: whoever misses it and finds it in that person's room is convinced of the matter
    astray: dict[str, str] = {}
    numbers: list[str] = []  # people whose numbers are on it
    recording: str = ""  # what it says when played


STATS = ("Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma")
SKILL_STAT = {"Fighting": "Strength", "Sneaking": "Dexterity", "Craft": "Dexterity", "Lore": "Intelligence",
              "Healing": "Wisdom", "Survival": "Wisdom", "Persuasion": "Charisma"}


class Tie(_Strict):
    relation: str  # told to that person: "You have known them since they were small."
    regard: int = 0


# one thing in each
SLOTS = {"head": "Head", "face": "Face", "neck": "Necklace", "body": "Body", "over": "Over", "hands": "Hands",
         "ring1": "Ring", "ring2": "Ring", "legs": "Legs", "feet": "Feet", "held1": "Held", "held2": "Held"}


class Background(_Strict):
    """A way of belonging to a town: what someone who starts with it already has."""

    name: str
    description: str
    past: str = ""
    aim: str = ""
    purse: int = 0  # on top of what everyone starts with
    knows: list[str] = []  # told to the player at the start
    items: list[str] = []
    people: dict[str, Tie] = {}  # person id -> how they know you


class Part(_Strict):
    """One thing a case has to show (D-069)."""

    label: str  # "how it was done"; {who} is the person accused
    proof: list[str] = []  # clues, any one of which shows it
    pointers: list[list[str]] = []  # pairs that add up to showing it

    def evidence(self) -> list[str]:
        return [*self.proof, *(k for pair in self.pointers for k in pair)]

    def met(self, brought: set[str]) -> bool:
        return bool(brought & set(self.proof)) or any(set(pair) <= brought for pair in self.pointers)


class Case(_Strict):
    """An accusation the town can judge: of whom, what it needs, and what comes of it."""

    charge: str
    who: str
    stake: str  # the outcome is the stake's change to `to`, by whoever that change needs present
    to: str
    parts: dict[str, Part]


class Rules(_Strict):
    """The dice rules a module uses. The roll itself (2d6 + ability + skill vs a difficulty) lives in the engine."""

    confront: bool = False  # putting what you know to people is settled by the game, without dice (D-066)

    abilities: list[str] = list(STATS)
    skills: list[str] = list(SKILL_STAT)
    base: int = 2  # every ability starts here
    max_traits: int = 2
    difficulties: dict[str, int] = {"easy": 6, "routine": 8, "hard": 10, "extreme": 12}
    wounds: list[str] = ["Fine", "Scratched", "Wounded", "Badly wounded", "Dying"]  # last one is "dying", then death
    wound_penalties: list[int] = [0, 0, -1, -2, -3]  # added to every roll at that level
    purse: int = 0  # coins a new character starts with
    coin: str = "coins"
    light: int = 0  # minutes of light a new character starts with
    grope: str = ""  # ability rolled to move about a dark place with no light
    advances: bool = True  # milestones raise the player's level
    resolver: bool = False  # physical acts are read against the whole scene (rpg/resolver.py)
    scene_writer: bool = False  # one writer tells each moment, everyone present reacting together
    rest_minutes: int = 480  # rest this long to recover one level; also the wait between tending attempts
    records_claims: bool = False  # what people say about themselves goes in the journal, and they stand by it
    ends: bool = False  # the story is over once its ending is told: nothing more is played
    hang_ups: bool = False  # people put the telephone down on whoever abuses, threatens or keeps accusing them


class Trait(_Strict):
    name: str
    description: str
    bonuses: dict[str, int] = {}  # ability or skill name -> bonus


class Link(_Strict):
    """An authored fact tying two people or things together, e.g. kinship."""

    a: str
    b: str
    text: str  # one plain sentence naming both, e.g. "Rafe is Isa's younger brother."


class Sky(_Strict):
    """How the sky looks while the story stands a certain way."""

    text: str  # seen from every place with `sky`, after its description
    when: dict[str, str]
    label: str = ""  # shown beside the time while it is so, for a sky that matters


class Setting(_Strict):
    """What the engine's prompts need to know about this module's world. All wording lives here, not in the engine."""

    rumours: bool = True  # record what people say in passing as claims to check; off where authored clues carry the story

    description: str = "a place in a story world"  # completes "a person in ..."
    speech: str = "Speak plainly and naturally, in the way this person and their world would."
    look: str = ""  # extra guidance for describing things up close (era, tone, magic level)
    outside: str = ""  # "1986", where the world beyond is the real one: people know of it what anybody then would (D-084)
    sun: str = ""  # when it is light and dark, where that is not what the hour would lead anybody to think
    skies: list[Sky] = []
    never_in_crowds: list[str] = []  # last words of people who must never be picked out of a crowd
    never_found: list[str] = []  # words for things that must be authored, never improvised


class Call(_Strict):
    """A telephone call somebody makes to the player, at a set time (D-045)."""
    who: str
    at: str  # the place whose telephone rings
    day: int = 1
    minute: int  # time of day
    say: str  # what they open with
    message: str = ""  # what they leave if nobody answers
    tells: list[str] = []  # clues that hearing them say it puts on record
    message_tells: list[str] = []  # and the same for the message left instead
    unless: str = ""  # a clue that shows the talk has been had already: then they do not ring about it
    when: dict[str, str] = {}


class Theme(_Strict):
    """How this module looks on the player's page. Anything left out keeps the default look."""

    paper: str = Field(default="", pattern="^(#[0-9a-fA-F]{6})?$")
    ink: str = Field(default="", pattern="^(#[0-9a-fA-F]{6})?$")
    soft: str = Field(default="", pattern="^(#[0-9a-fA-F]{6})?$")  # quieter text
    line: str = Field(default="", pattern="^(#[0-9a-fA-F]{6})?$")  # dividing lines
    font: str = Field(default="", pattern=r"^[\w ,'-]*$")
    map: str = Field(default="", pattern="^(contours)?$")  # what is drawn behind the map


class ModuleDef(_Strict):
    id: str
    name: str
    intro: str  # the written lead-in: who is who, what is at stake, and how it starts
    opening: str = ""  # a happening played in front of the player as soon as they arrive
    start: str
    start_minute: int = 480
    first_day: Literal["", *WEEKDAYS] = ""  # what day of the week day 1 is; empty counts "Day 1", "Day 2"
    setting: Setting = Setting()
    theme: Theme = Theme()
    rules: Rules = Rules()
    traits: dict[str, Trait] = {}
    backgrounds: dict[str, Background] = {}
    about_player: str = ""  # what people here may know of whoever is playing; {name} is filled in
    strangers: bool = True  # nobody had met the player before the story, unless a background says otherwise
    links: list[Link] = []
    threads: list[str | Known] = []  # troubles everyone has heard of; new people are tied to them
    weighs: list[Weight] = []  # what is on everyone's mind, such as a death or a danger
    places: dict[str, Place]
    paths: list[PathDef]
    people: dict[str, Person] = {}
    items: dict[str, Item] = {}
    past: dict[str, list[Was]] = {}  # person id, or "player" -> the hours before the opening (rpg/past.py)
    clues: dict[str, Clue] = {}
    answers: list[Answer] = []
    turned: list[Turned] = []
    attacks: dict[str, Attack] = {}
    reasons: dict[str, Reason] = {}
    cunning: dict[str, dict[str, str]] = {}  # who has something to hide, and while what is so: they vote with the crowd
    charges: dict[str, str] = {}  # id -> what is said they did: "killed Captain Garrow"
    cases: list[Case] = []
    goal: Goal | None = None
    questions: dict[str, Question] = {}
    stakes: dict[str, Stake] = {}
    endings: list[Ending] = []  # the first whose conditions hold wins
    aftermath: list[After] = []
    happenings: dict[str, Happening] = {}
    law: str = ""  # person who hears of wrongs done in the open
    lockup: str = ""  # where the seized are shut
    matters: dict[str, str] = {}  # id -> a fact that would move people, in plain words
    moves: dict[str, Move] = {}
    needs: dict[str, Need] = {}
    deals: dict[str, Deal] = {}
    secrets: dict[str, Secret] = {}  # person -> what they hide
    trades: dict[str, Trade] = {}
    decides: int = 0  # how many people's promised names settle a case without proof (D-083); 0 for never
    calls: dict[str, Call] = {}

    @model_validator(mode="before")
    @classmethod
    def _split_wants(cls, raw):
        """[wants.x] is what somebody is after: what would settle it (a need) and what they may do about it (`does`)."""
        if not isinstance(raw, dict) or not raw.get("wants"):
            return raw
        raw = dict(raw)
        needs, moves = dict(raw.get("needs", {})), dict(raw.get("moves", {}))
        for wid, want in raw.pop("wants").items():
            lack = {k: v for k, v in want.items() if k != "does"}
            does = want.get("does") or []
            does = [does] if isinstance(does, dict) else does
            if set(lack) - {"who"}:
                needs[wid] = lack
            for n, act in enumerate(does, 1):
                act = dict(act)
                mid = act.pop("id", wid if len(does) == 1 else f"{wid}_{n}")
                if act.pop("fills", False):
                    act["meets_want"] = wid
                if mid in moves:
                    raise ValueError(f"want {wid!r}: {mid!r} is already something somebody may do")
                moves[mid] = {"who": want.get("who"), "want": wid, **act}
        return {**raw, "needs": needs, "moves": moves}

    @model_validator(mode="after")
    def _stakes_make_sense(self) -> "ModuleDef":
        states = {k: {s.initial, *(c.to for c in s.changes), *s.others} for k, s in self.stakes.items()}
        for k, s in self.stakes.items():
            if {s.item, *s.also} - {""} - set(self.items):
                raise ValueError(f"stake {k!r} describes unknown item {s.item!r}")
            for c in s.changes:
                if c.at not in self.places:
                    raise ValueError(f"stake {k!r} is changed at unknown place {c.at!r}")
                if (c.ability or c.difficulty) and (
                        c.ability not in self.rules.abilities or c.difficulty not in self.rules.difficulties):
                    raise ValueError(f"stake {k!r} uses an unknown ability or difficulty")
        for k, h in self.happenings.items():
            people = {p for s in h.stages for p in [*s.present, *(l.who for l in s.lines)]}
            if h.culprit:
                people = (people - {"culprit"}) | {h.culprit}
            if h.at not in self.places or people - set(self.people):
                raise ValueError(f"happening {k!r} has an unknown place or person")
            if set(h.masks) - set(self.people) or set(h.leaves) - set(self.people) or set(h.leaves.values()) - set(self.places):
                raise ValueError(f"happening {k!r} hides or sends away an unknown person or place")
            if any(m.clue and m.clue not in self.clues for m in h.masks.values()):
                raise ValueError(f"happening {k!r} has a mask with an unknown clue")
            if h.clue and h.clue not in self.clues:
                raise ValueError(f"happening {k!r} teaches unknown clue {h.clue!r}")
        for k, d in self.deals.items():
            if d.who not in self.people or set(d.knows) - set(self.clues):
                raise ValueError(f"deal {k!r} names an unknown person or clue")
            for stake, v in [*d.sets.items(), *d.when.items()]:
                if v not in states.get(stake, ()):
                    raise ValueError(f"deal {k!r} has {stake}={v}, which is not a state of it")
        for k, mv in self.moves.items():
            if set(mv.tells) - set(self.clues):
                raise ValueError(f"move {k!r} tells an unknown clue")
            for stir in mv.stirs:
                kind, _, what = stir.partition(":")
                if (f"{kind}:" not in TRIGGERS and stir != "state"
                        or kind == "missing" and what not in self.items
                        or kind == "suspects" and what not in {*self.people, "player"}
                        or kind == "arrives" and what != "player" and what not in self.people
                        or kind == "after" and not what.isdigit() or stir == "state" and not mv.when):
                    raise ValueError(f"move {k!r} is stirred by {stir!r}, which can never happen")
            if mv.meets_want and mv.meets_want not in self.needs:
                raise ValueError(f"move {k!r} fills an unknown need {mv.meets_want!r}")
            if (mv.who not in self.people and mv.who or mv.at not in self.places or mv.matter and mv.matter not in self.matters
                    or mv.meets and mv.meets not in self.people):
                raise ValueError(f"move {k!r} names an unknown person, place or matter")
            if set(mv.draws) - set(self.people) or not mv.who and any(x.startswith(("arrives:", "suspects:")) for x in mv.stirs):
                raise ValueError(f"move {k!r} draws an unknown person, or needs somebody to make it")
            for stake, v in [*mv.sets.items(), *(x for d in mv.draws.values() for x in d.items())]:
                if v not in states.get(stake, ()):
                    raise ValueError(f"move {k!r} sets {stake}={v}, which is not a state of it")
        closing = [*self.moves.values(), *self.endings, *(c for s in self.stakes.values() for c in s.changes)]
        if unknown := {m for x in closing for m in x.settles} - set(self.matters):
            raise ValueError(f"settles unknown matters {sorted(unknown)}")
        named = [("law", self.law)] + [(f"item {k!r} owner", i.owner) for k, i in self.items.items()]
        named += [(f"item {k!r} known_to", p) for k, i in self.items.items() for p in i.known_to or []]
        named += [(f"item {k!r} spot_known_to", p) for k, i in self.items.items() for p in i.spot_known_to]
        named += [(f"place {k!r} keeper", p.keeper) for k, p in self.places.items()]
        for pid, person in self.people.items():
            if unknown := [w for w in person.wants if w not in self.items]:
                raise ValueError(f"person {pid!r} wants unknown items {unknown}")
        for k, item in self.items.items():
            if set(item.astray) - set(self.people) or set(item.astray.values()) - set(self.matters):
                raise ValueError(f"item {k!r} goes astray to an unknown person or matter")
        if self.lockup and self.lockup not in self.places:
            raise ValueError(f"lockup is an unknown place {self.lockup!r}")
        for what, who in named:
            if who and who not in self.people:
                raise ValueError(f"{what} is an unknown person {who!r}")
        for k, need in self.needs.items():
            unknown = [x for x in (need.who, need.deny) if x and x not in self.people]
            unknown += [x for x in [need.gift, *need.reward] if x and x not in self.items]
            unknown += [x for x in need.matters if x not in self.matters]
            unknown += [f"{s}={v}" for s, v in [*need.stake.items(), *need.sets.items()] if v not in states.get(s, ())]
            if unknown:
                raise ValueError(f"need {k!r} names unknown things: {unknown}")
        conditions = [(f"move {k!r}", mv.when) for k, mv in self.moves.items()]
        for x in [*self.threads, *(y for p in self.people.values() for y in p.knows)]:
            if isinstance(x, Known) and (set(x.after + x.before) - set(self.items) or not (x.when or x.after or x.before)):
                raise ValueError(f"something known needs a condition, on things that exist: {x.text!r}")
        conditions += [("something known", x.when) for x in [*self.threads, *(y for p in self.people.values() for y in p.knows)]
                       if isinstance(x, Known)]
        conditions += [("a sky", x.when) for x in self.setting.skies]
        conditions += [(f"deed {c.deed!r}", c.when) for s in self.stakes.values() for c in s.changes]
        conditions += [(f"happening {k!r}", h.when) for k, h in self.happenings.items()]
        conditions += [(f"a stage of {k!r}", s.when) for k, h in self.happenings.items() for s in h.stages]
        for k, h in self.happenings.items():
            conditions += [(f"a shift of {k!r}", x.when) for x in h.shifts]
            conditions += [(f"an outcome of {k!r}", y) for x in h.outcomes for y in (x.when, x.sets)]
            needs = {x.met for x in h.outcomes} | {h.unless_met} | {n for s in h.stages for n in s.tells}
            if needs - set(self.needs) - {""} or {x.doubts for x in h.shifts} - set(self.people) - {""}:
                raise ValueError(f"happening {k!r} names an unknown need or person")
        conditions += [("an aftermath line", a.when) for a in self.aftermath]
        conditions += [(f"reason {k!r}", r.when) for k, r in self.reasons.items()] + [("cunning", w) for w in self.cunning.values()]
        conditions += [(f"an answer of {a.who}", a.when) for a in self.answers]
        for k, r in self.reasons.items():
            if r.of != "player" and r.of not in self.people or set(r.who) - set(self.people) or r.of in r.who \
                    or set(r.seen) - set(self.clues) - set(self.items) or r.tells and r.tells not in self.clues:
                raise ValueError(f"reason {k!r} names an unknown person, clue or thing")
        for k, r in self.reasons.items():
            if r.who and not r.told and re.search(r"\bI\b|\bI'|\b[Mm]e\b|\b[Mm]y\b", r.say):
                raise ValueError(f"reason {k!r} says what somebody saw for themselves: say in `told` how others pass it on")
        if any(c.goes and c.goes not in self.places or set(c.tells) - set(self.clues) for s in self.stakes.values() for c in s.changes):
            raise ValueError("a change goes to an unknown place, or tells an unknown clue")
        if set(self.cunning) - set(self.people) or any(s.votes == "count" for h in self.happenings.values() for s in h.stages) and not (self.lockup and self.law):
            raise ValueError("a vote needs a lockup and a law, and only people here can be cunning")
        conditions += [(f"clue {k!r}", c.when) for k, c in self.clues.items()] + [(f"trade {k!r}", t.when) for k, t in self.trades.items()]
        for k, t in self.trades.items():
            if t.who not in self.people or t.tells not in self.clues:
                raise ValueError(f"trade {k!r} names an unknown person or clue")
        for k, x in self.secrets.items():
            if {k, x.hurts} - set(self.people) or set(x.knows) - set(self.clues):
                raise ValueError(f"the secret of {k!r} names an unknown person or clue")
        for a in self.aftermath:
            if {a.who, a.blamed} - set(self.people) - {""} or a.met and a.met not in self.needs or a.did and a.did not in self.moves:
                raise ValueError("an aftermath line names an unknown person, need or move")
        for k, s in self.stakes.items():
            if s.kept_from and s.kept_from not in self.people:
                raise ValueError(f"stake {k!r} is kept from an unknown person {s.kept_from!r}")
        conditions += [(f"{p.name}'s hiding", p.hiding) for p in self.people.values()]
        for what, when in conditions:
            for k, v in when.items():
                if v not in states.get(k, ()):
                    raise ValueError(f"{what} waits for {k}={v}, which can never be")
        for s in self.stakes.values():
            for c in s.changes:
                if set(c.after) - set(self.items) or set(c.shut_in.values()) - set(self.places) \
                        or set([*c.unwatched, *c.gone, *c.present, *c.shut_in]) - set(self.people):
                    raise ValueError(f"deed {c.deed!r} names an unknown item, place or person")
                if (c.during and c.during not in self.happenings) or set(c.knows) - set(self.clues):
                    raise ValueError(f"deed {c.deed!r} names an unknown happening or clue")
        for k, a in self.attacks.items():
            if set(a.armed) - {"won", "marked", "lost"}:
                raise ValueError(f"attack {k!r} can be met with a weapon only as won, marked or lost")
            if a.who not in self.people or set(a.places) - set(self.places) or set(a.tells) - set(self.clues) \
                    or any(s not in self.stakes for s in (*a.when, *a.sets)):
                raise ValueError(f"attack {k!r} names an unknown person, place, clue or stake")
        for k, mv in self.moves.items():
            if (mv.pressed or mv.hunts) and not mv.who or mv.spares and mv.spares not in self.stakes:
                raise ValueError(f"move {k!r} needs somebody to be suspected, and stakes that exist")
            if mv.leaves and mv.leaves not in self.items or mv.kills and (mv.kills not in self.items or not mv.draws):
                raise ValueError(f"move {k!r} needs a body and somebody for the lot to fall on")
            if (mv.leads and mv.leads not in self.places) or {*mv.trail, *mv.besides.values()} - set(self.clues) or set(mv.besides) - set(self.people):
                raise ValueError(f"move {k!r} leads to an unknown place or clue")
        for t in self.turned:
            if set(t.who) - set(self.people) or {k for w in t.who.values() for k in w} - set(self.stakes):
                raise ValueError("somebody turned out to be something else names an unknown person or stake")
        for k, r in self.reasons.items():
            if r.answered and r.answered not in self.clues:
                raise ValueError(f"reason {k!r} is answered by an unknown clue")
        for hid, h in self.happenings.items():
            if {k for st in h.stages for k in st.shows} - set(self.clues):
                raise ValueError(f"happening {hid!r} shows an unknown clue")
            if set(h.minds) - set(self.people):
                raise ValueError(f"happening {hid!r} has the minds of unknown people: {sorted(set(h.minds) - set(self.people))}")
            if set(h.quiet) - set(self.people):
                raise ValueError(f"happening {hid!r} is quiet for an unknown person")
            for p in (st.puts for st in h.stages if st.puts):
                if {p.to, p.who} - set(self.people) or p.key not in self.clues or not any(c.who == p.who and c.charge == p.charge for c in self.cases):
                    raise ValueError(f"happening {hid!r} puts an accusation that the town cannot judge")
            for r in (st.rounds for st in h.stages if st.rounds):
                if {*r.does, *r.balks, *r.cornered} - set(self.people) or set(r.cornered.values()) - set(self.attacks):
                    raise ValueError(f"happening {hid!r} gives a turn to somebody unknown, or an unknown attack")
                if any(set(r.balks) - set(x) for x in (r.does, r.coaxed, r.unmoved, r.forced, r.excused)):
                    raise ValueError(f"happening {hid!r} does not say what comes of somebody's refusing")
            if h.uses and h.uses not in self.items:
                raise ValueError(f"happening {hid!r} uses an unknown item")
            if set(h.waits) - set(self.stakes):
                raise ValueError(f"happening {hid!r} waits for an unknown stake")
            if h.early and (h.early not in self.people or h.closes not in self.stakes):
                raise ValueError(f"happening {hid!r} can be answered early by a known person, and only if it closes a stake")
        for e in self.endings:
            if set(e.gone) - set(self.people):
                raise ValueError(f"ending {e.title!r} sends away unknown people")
            for k, v in [*e.when.items(), *e.sets.items()]:
                if v not in states.get(k, ()):
                    raise ValueError(f"ending {e.title!r} waits for {k}={v}, which can never be")
        return self

    @model_validator(mode="after")
    def _references_exist(self) -> "ModuleDef":
        def need(place: str, what: str) -> None:
            if place not in self.places:
                raise ValueError(f"{what} refers to unknown place {place!r}")

        for kind, group in (("item", self.items), ("clue", self.clues)):
            for key, spec in group.items():
                if unknown := [p for p in spec.numbers if p not in self.people]:
                    raise ValueError(f"{kind} {key!r} gives numbers for unknown people {unknown}")
        for key, call in self.calls.items():
            if call.who not in self.people:
                raise ValueError(f"call {key!r} is from unknown person {call.who!r}")
            need(call.at, f"call {key!r}")
            if not self.places[call.at].phone:
                raise ValueError(f"call {key!r} rings at {call.at!r}, which has no telephone")
        need(self.start, "start")
        for p in self.paths:
            for end in p.between:
                need(end, "path")
        for pid, person in self.people.items():
            if person.place:  # an empty place means off-stage: real, but not anywhere you can walk to yet
                need(person.place, f"person {pid!r}")
        for pid, person in self.people.items():
            starts = [b.start for b in person.schedule]
            if starts != sorted(set(starts)):
                raise ValueError(f"person {pid!r} has schedule blocks out of order")
            for b in person.schedule:
                need(b.place, f"the schedule of {pid!r}")
        for pid, person in self.people.items():
            if unknown := [o for o in person.feels if o not in self.people]:
                raise ValueError(f"person {pid!r} has feelings about unknown people {unknown}")
            if unknown := [o for o in person.refers if o not in self.people]:
                raise ValueError(f"person {pid!r} refers to unknown people {unknown}")
        for kid, c in self.clues.items():
            if c.source not in self.people and c.source not in self.items and c.source not in self.happenings:
                raise ValueError(f"clue {kid!r} comes from unknown {c.source!r}")
            if c.source in self.people and not c.catches and not c.topics and not any(r.tells == kid for r in self.reasons.values()) \
                    and not any(kid in mv.tells for mv in (*self.moves.values(), *self.attacks.values())) and not any(kid == t.tells for t in self.trades.values()) \
                    and not any(a.tells == kid for a in self.answers) and not self.people[c.source].account:
                raise ValueError(f"clue {kid!r} comes from a person and needs topics")
            if unknown := [n for n in c.needs + c.needs_any if n not in self.clues]:
                raise ValueError(f"clue {kid!r} needs unknown clues {unknown}")
            if c.catches and (c.catches not in self.clues or self.clues[c.catches].source != c.source or not c.against()
                              or c.source not in self.people):
                raise ValueError(f"clue {kid!r} must catch a lie told by the same person, and say what breaks it")
            if unknown := [b for b in sorted(c.against()) if b not in self.clues and b not in self.items]:
                raise ValueError(f"clue {kid!r} is broken by unknown {unknown}")
            if c.together and (len(c.together) != 2 or not all(c.together) or set(c.together[0]) & set(c.together[1])
                               or c.against() - set(c.breaks) != {k for part in c.together for k in part}):
                raise ValueError(f"clue {kid!r}: `together` is two lists of different things, none of them enough alone")
        for n, a in enumerate(self.answers):
            if a.who not in self.people:
                raise ValueError(f"answer {n} is given by nobody: {a.who!r}")
            if unknown := [k for k in [*a.to, *([a.tells] if a.tells else [])]
                           if k not in self.clues and k not in self.items]:
                raise ValueError(f"answer {n} by {a.who!r} names unknown {unknown}")
        for iid, item in self.items.items():
            if item.place not in self.people and not (item.place == "" and any(iid in (mv.kills, mv.leaves) for mv in self.moves.values())):
                need(item.place, f"item {iid!r}")
        for pid, person in self.people.items():
            for o in person.offers:
                if o.item not in self.items or self.items[o.item].place != pid:
                    raise ValueError(f"person {pid!r} offers {o.item!r}, which they do not hold")
                if o.wants not in ("work", "coin") and o.wants not in self.items:
                    raise ValueError(f"person {pid!r} wants {o.wants!r}, which is not an item")

        if len(self.rules.wounds) != len(self.rules.wound_penalties) or len(self.rules.wounds) < 3:
            raise ValueError("rules.wounds and rules.wound_penalties must match and have at least three levels")
        known = set(self.rules.abilities) | set(self.rules.skills)
        for tid, trait in self.traits.items():
            for name in trait.bonuses:
                if name not in known:
                    raise ValueError(f"trait {tid!r} gives a bonus to unknown ability or skill {name!r}")
        for pid, person in self.people.items():
            if unknown := set(person.wears) - set(SLOTS):
                raise ValueError(f"person {pid!r} wears something in no such place: {', '.join(unknown)}")
        for bid, back in self.backgrounds.items():
            if missing := [p for p in back.people if p not in self.people] + [i for i in back.items if i not in self.items]:
                raise ValueError(f"background {bid!r} names unknown people or things: {', '.join(missing)}")
        for p in self.paths:
            h = p.hazard
            if h and (h.ability not in self.rules.abilities or h.difficulty not in self.rules.difficulties
                      or (h.skill and h.skill not in self.rules.skills) or h.danger not in ("low", "high")):
                raise ValueError(f"path {p.between} has a hazard that does not fit the module's rules")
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
        # somewhere with a telephone and no way to it at all is elsewhere: it is only ever rung
        remote = {k for k, p in self.places.items() if p.phone and not any(k in x.between for x in self.paths)}
        unreachable = set(self.places) - seen - remote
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

    @model_validator(mode="after")
    def _past_makes_sense(self) -> "ModuleDef":
        if self.past and not self.first_day:
            raise ValueError("a past is told by the day of the week: say which `first_day` is")
        for who, row in self.past.items():
            if who != "player" and who not in self.people:
                raise ValueError(f"the past has a row for {who!r}, who is nobody here")
            for w in row:
                if {w.place, w.claims.place if w.claims else w.place} - set(self.places):
                    raise ValueError(f"the past of {who!r} has an unknown place at {w.at}")
                if w.claims and (w.claims.until and w.claims.until not in self.clues or set(w.claims.when) - set(self.stakes)):
                    raise ValueError(f"the past of {who!r} has a story at {w.at} that ends on something unknown")
        return self

    def day_name(self, day: int) -> str:
        """What the story's nth day is called: "Thursday", or "Day 2" where no weekday is given."""
        return WEEKDAYS[(WEEKDAYS.index(self.first_day) + day - 1) % 7] if self.first_day else f"Day {day}"

    def block_at(self, person: str, minute: int) -> Block | None:
        """What this person is scheduled to be doing at this minute of the world clock."""
        p = self.people.get(person)
        if p is None or not p.schedule:
            return None
        now = minute % (24 * 60)
        return next((b for b in reversed(p.schedule) if b.start <= now), p.schedule[-1])

    def hazard_between(self, a: str, b: str) -> Hazard | None:
        return next((p.hazard for p in self.paths if set(p.between) == {a, b}), None)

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
