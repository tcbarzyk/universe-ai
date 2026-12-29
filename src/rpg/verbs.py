"""What each action does: one handler per verb, all writing into the same record of the turn."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from orchestrator.llm import LLMClient

from . import overrides, actions, agency, craft, deeds as wrongs, improv, needs, resolver, sway, phones, onair
from . import ambush, suspicion, tasks
from .resolve import find, find_person, reach_for
from .save import World
from . import use_on
from .world import Event

OUTCOME = {
    "full success": "It goes very well: cleanly, with room to spare.",
    "success": "You manage it.",
    "failure with a cost": "It does not work, and something small goes wrong: a delay, a stumble, a scrape. Nothing is lost, broken or found.",
    "bad failure": f"It goes badly wrong.{actions.ASIDE}Describe a real setback, but nobody is killed and nothing is destroyed.",
}


def roll_line(r: dict) -> str:
    skill = f" + {r['skill']} {r['skill_value']}" if r["skill"] else ""
    hurt = f" - {abs(r['modifier'])} against you" if r.get("modifier", 0) < 0 else ""
    hurt += f" (rolled twice: {r['again']})" if r.get("again") else ""
    return (f"Roll: {r['dice'][0]} + {r['dice'][1]} + {r['ability']} {r['ability_value']}{skill}{hurt} = {r['total']} "
            f"vs {r['target']} ({r['difficulty']}): {r['tier']}.")


AT_THE_DOOR = ("move", "talk", "plead", "give", "hit", "wait", "look", "examine", "yield", "flee", "drop", "follow")
RECLAIM = re.compile(r"(?i)\b(back|return|have)\b.*\b(weapons?|blades?|things|belongings)\b|\b(weapons?|things|belongings)\b.*\bback\b")
OFFER = re.compile(r"(?i)\b(i(?:'ll| will| can)? (?:give|hand|offer)|you can (?:have|take|keep)|take (?:this|these|my)|here(?:'s| is| are))\b")
RETURNS = re.compile(r"(?i)\b(put(ting)?|giv(e|ing)|hand(ing)?)\b.{0,40}\bback\b|\breturn(ing)?\b")
SLIP = re.compile(r"(?i)\b(slip|sneak|creep|duck|dash|run|vault|climb|past)\b")
SORRY = re.compile(r"(?i)\b(sorry|apologi[sz]e|forgive me|my apologies)\b")


@dataclass
class Doing:
    """One turn's actions as they are carried out."""

    world: World
    cid: str
    judge: LLMClient
    text: str = ""  # the player's own words, when the turn is a single action
    verb: str = ""
    target: str = ""
    step: dict = field(default_factory=dict)
    facts: list[str] = field(default_factory=list)  # what happened, for the narrator
    notices: list[str] = field(default_factory=list)  # said to the player as it is
    deeds: list[str] = field(default_factory=list)  # witnessed, and someone may remark on it
    authored: list[str] = field(default_factory=list)  # in the town's own words
    wronged: list[tuple[str, str]] = field(default_factory=list)  # who answers, and how
    arrivals: list[actions.Exit] = field(default_factory=list)
    talk_to: str | None = None
    stop: bool = False  # nothing after this step happens
    then_talk: bool = False  # something is to be said after this step
    words: str = ""  # what is said, where that is only part of what was typed
    line: str = ""  # everything they typed, however many actions were read from it
    had_say: set[str] = field(default_factory=set)  # took part in a deed whose own words tell how they took it
    paid: list[str] = field(default_factory=list)  # names of what this turn's trades took and gave

    @property
    def name(self) -> str:
        return self.world.state.characters[self.cid].name


def pass_time(world: World, cid: str, minutes: int, named: bool = False) -> tuple[int, list[str]]:
    """Wait, while others get on with what they meant to do. Returns (minutes waited, what you hear of)."""
    s, goal, notices, morning = world.state, world.module.goal, [], None
    if goal and s.ending is None and not named:  # no single vague wait skips the last day
        morning = (goal.deadline_day - 1) * 24 * 60 + 8 * 60
        early = goal.deadline_minute <= 8 * 60  # a dawn deadline: do not wait past it for the morning
        if not early and s.minute < morning < s.minute + minutes:
            minutes = morning - s.minute
        else:
            morning = None
    waited = 0
    while waited < minutes:
        here = world.state.characters[cid].place
        when, seen = agency.next_due(world, here)
        if (ring := phones.next_due(world, cid)) is not None and (when is None or ring < when):
            when, seen = ring, False
        step = minutes - waited if when is None else min(minutes - waited, when - world.state.minute)
        got = actions.wait(world, cid, step)
        waited += got
        if got < step or seen and waited < minutes:  # something is about to happen in front of you
            notices.append("You stop waiting: something is happening." if got < step else
                           "You stop waiting: someone is coming this way.")
            break
        if waited < minutes:
            wrongs.lost_things(world)
            news = [f"Word reaches you: {world.module.moves[k].news}" for k, done in sway.moves_due(world) if done and world.module.moves[k].news
                    and not any(m.get("move") == k for m in s.meetings)]  # that is told when it is heard being done
            notices += news
            if ambush.glimpsing(world, cid):
                break  # it is told as the turn ends
            notices += tasks.run(world, cid)
            sway.act_due(world)
            agency.run_against_you(world)
            if world.state.characters[cid].ringing:
                notices.append("You stop waiting.")
                break
            if agency.release(world, cid):
                notices.append("The hatch is opened. You are free to go.")
                break
    if morning and world.state.minute == morning:  # only if nothing stopped the wait first
        notices.append(f"The day of {goal.deadline} has come. There is still time to act.")
    return waited, notices



BODY = {"fist", "fists", "hand", "hands", "foot", "feet", "head", "knee", "elbow", "shoulder", "boot", "boots",
        "teeth", "finger", "fingers", "arm", "leg", "palm"}


def _lacking(world: World, cid: str, step: dict) -> str:
    """A thing the action is done with that is neither carried nor here, else empty."""
    wanted = str(step.get("uses") or "").strip()
    if not wanted:
        return ""
    scene = actions.observe(world, cid)
    try:
        actions.match(wanted, scene.items + scene.carried, "thing")
    except actions.NotHere:
        return wanted
    except actions.ActionError:
        pass  # more than one would do
    return ""


def _would_take(world: World, cid: str) -> str:
    """Someone beside you with the power to take you in, when you are wanted for something."""
    wanted = world.state.standing.get(cid, 0) >= agency.KNOWN_FOR or any(
        p["do"] in agency.AGAINST_YOU and p["target"] == cid for p in world.state.plans)
    force = agency.with_power(world, "detain")
    here = world.state.characters[cid].place
    return force if wanted and force and world.state.things[force].at == here else ""


async def _person_or_thing(world: World, cid: str, target: str, judge: LLMClient) -> tuple[str, str]:
    """("hit", person id) or ("break", thing) for whatever is being struck at."""
    scene = actions.observe(world, cid)
    try:
        actions.match(target, scene.items + scene.carried, "thing")
        return "break", target
    except actions.NotHere:
        pass
    except actions.ActionError:
        return "break", target  # more than one thing: let breaking ask which
    try:
        return "hit", await find_person(world, cid, target, judge)
    except actions.ActionError:
        if found := await find(world, cid, target, judge):  # a thing under another name
            return "break", found
        raise


def _whereabouts(world: World, cid: str, who: str) -> str:
    """The place a person is in, or is on their way to."""
    s = world.state
    people = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in s.things.items() if e.kind == "person"]
    pid = actions.match(who, people, "person").id
    heading = next((p["at"] for p in s.plans if p["who"] == pid and p.get("at")), "") or s.things[pid].at
    if not heading or heading == s.characters[cid].place:
        raise actions.ActionError(f"{s.things[pid].name} is right here." if heading else
                                  f"You can't tell where {s.things[pid].name} has gone.")
    return world.module.places[heading].name


def _grope(t: Doing) -> None:
    """Moving about with no light, where there is none, can hurt."""
    r = t.world.module.rules
    if r.grope and actions.blind(t.world, t.cid):
        got = actions.attempt(t.world, t.cid, "feel your way in the dark", r.grope, "", "routine", "low")
        t.notices.append(roll_line(got))
        if got["harm"]:
            t.notices += actions.harm(t.world, t.cid, got["harm"])


async def _move(t: Doing) -> None:
    _grope(t)
    world = t.world
    cid = t.cid
    target = t.target
    if actions.is_here(world, cid, target):
        return
    if cid in world.state.held_until or cid in world.state.demands:
        locked = cid in world.state.held_until
        got, ran = agency.slip_away(world, cid, "break out" if locked else "run for it",
                                    "hard" if locked else "routine")
        t.notices.append(roll_line(got))
        if not ran:
            if locked:
                t.notices.append("The way out holds. You are still shut in.")
            else:
                t.notices.append(agency.detain(world, cid, world.state.demands[cid]["by"]))
            t.stop = True
            return
        t.notices.append("You are out, and wanted." if locked else "You get clear, and are now wanted.")
    try:
        try:
            dest = actions.move(world, cid, target)
        except actions.Barred as shut:
            if not SLIP.search(t.text):
                raise
            got = actions.attempt(world, cid, "slip past", "Dexterity", "Sneaking", "routine", "none")
            t.notices.append(roll_line(got))
            if got["tier"] not in actions.rules.TIERS[2:]:
                raise shut from None
            dest = actions.move(world, cid, target, slip=True)
    except actions.NotHere:
        scene = actions.observe(world, cid)
        try:
            actions.match(target, scene.items, "thing")
        except actions.ActionError:
            word = actions.norm(target).removeprefix("the ")
            if not word or f" {word} " not in f" {actions.norm(scene.description)} ":
                if any(word in map(actions.norm, (p.name, *p.aliases)) for p in world.module.places.values()):
                    raise actions.NotHere(f"You do not know the way to {target} yet. Someone may tell you.")
                raise
            t.facts.append(f"You are already beside the {word}: it is part of this place.")
            return
        await _examine(t)
        return
    for hazard, got, hurt in dest.mishaps:
        t.notices.append(f"Hazard: {hazard}. " + roll_line(got))
        t.notices += hurt
        t.facts.append(f"On the way, {hazard}. Result: {got['tier']}. {OUTCOME[got['tier']]}"
                     + (f" You are hurt: {hurt[0]}" if hurt else ""))
    if dest.stopped:
        t.facts.append(f"You never reach {dest.name}.")
        t.stop = True
        return
    t.facts.append(f"You walk to {dest.name} ({actions.minutes(dest.minutes)})"
                 + (f", going by way of {', '.join(dest.via)}." if dest.via else "."))
    if dest.door:
        t.facts.append("You are stopped on the doorstep and do not go in.")
        t.notices.append(dest.door)
        t.stop = True
        return
    t.arrivals.append(dest)
    t.notices += [f"{who} waits outside for you." for who in dest.waits]
    if world.module.places[dest.id].wild:
        t.notices += [f"{world.state.things[p['who']].name} will not follow you out here. You are safe from them "
                      "until you go back into town." for p in world.state.plans
                      if p["do"] == "arrest" and p.get("target") == cid]

async def _take(t: Doing) -> None:
    world = t.world
    cid = t.cid
    judge = t.judge
    target = t.target
    named = target
    if not re.match(r"(?i)(a |an |some )?(handful|piece|bit|chunk|part|sample) ", target):
        target = await reach_for(world, cid, target, judge)
    try:
        said, reactions = await wrongs.take(world, cid, target, judge)
        t.facts.append(said)
        t.wronged += reactions
    except actions.ActionError as e:  # not simply lying there: see what it would take
        got = await improv.perform(world, cid, t.text or f"take {named}", t.step, judge, t.line)
        if got is None:
            raise e
        t.facts += got.facts
        t.notices += got.notices
        t.wronged += got.reactions

async def _use_on(t: Doing) -> None:
    """One thing on another: by what the two things are, and failing that, judged like any free-form act."""
    rolls: list = []
    said = await use_on.carry_out(t.world, t.cid, {**t.step, "target": t.target}, t.judge, rolls)
    if said is None:
        names = {k: t.world.state.things[v].name for k, v in (("target", t.target), ("uses", str(t.step.get("uses") or "")))
                 if v in t.world.state.things}
        t.step, t.verb, t.target = {**t.step, "action": "other", **names}, "other", names.get("target", t.target)
        await _freeform(t)
        return
    t.notices += [roll_line(r) for r in rolls]
    t.facts += said


async def _use(t: Doing) -> None:
    rolls: list = []
    how, tool = str(t.step.get("how") or ""), str(t.step.get("uses") or "")
    if how == "flame" and t.text and not set(actions.norm(tool).split()) & set(actions.norm(t.text).split()):
        tool = ""  # the reader guessed what to light it with; the player did not say
    scene = actions.observe(t.world, t.cid)
    try:
        actions.match(t.target, scene.items + scene.carried, "thing")
    except actions.NotHere:  # spoken of but never listed: it becomes a real thing, then is acted on
        t.target = await find(t.world, t.cid, t.target, t.judge) or t.target
    said = await craft.use(t.world, t.cid, t.target, how, tool, t.judge, rolls)
    t.notices += [roll_line(r) for r in rolls]
    t.facts += said


def _workable(world: World, cid: str, named: str) -> str:
    """The id of a thing here that the rules of rpg/craft.py apply to, or ""."""
    scene = actions.observe(world, cid)
    try:
        thing = actions.match(named, scene.items, "thing")
    except actions.ActionError:
        return ""
    spec = world.module.items.get(thing.id)
    return thing.id if spec and (spec.props or spec.high) else ""


async def _break(t: Doing) -> None:
    world = t.world
    cid = t.cid
    judge = t.judge
    target = t.target
    here_now = actions.observe(world, cid)
    try:
        actions.match(target, here_now.items + here_now.carried, "thing")
    except actions.NotHere:  # an everyday thing nobody listed: a stool, a jug
        target = await find(world, cid, target, judge) or target
    said, reactions, got = await wrongs.smash(world, cid, target, judge, str(t.step.get("uses") or ""))
    t.notices += [roll_line(got)] if got else []
    t.facts.append(said)
    t.wronged += reactions

def _lifted(world: World, cid: str, what: str) -> bool:
    """Is it something taken off somebody's person?"""
    try:
        thing = actions.match(what, actions.observe(world, cid).carried, "thing")
    except actions.ActionError:
        return False
    source = world.state.things.get(world.state.parts.get(thing.id, ""))
    return bool(source and source.kind == "person")


async def _give(t: Doing) -> None:
    world = t.world
    cid = t.cid
    judge = t.judge
    target = t.target
    if _done(t):
        return
    if _money(world, target):
        await _pay(t)
        return
    scene = actions.observe(world, cid)
    try:
        actions.match(target, scene.carried, "thing")
    except actions.NotHere:  # handing over what lies beside you begins with picking it up
        lying = actions.match(target, scene.items, "thing")
        if not actions.portable(world, lying.id) or craft.out_of_reach(world, lying.id):
            raise actions.NotHere(f"You aren't holding the {lying.name}.", target) from None
        said, reactions = await wrongs.take(world, cid, lying.name, judge)
        t.facts.append(said)
        t.wronged += reactions
    lifted = _lifted(world, cid, target)
    to = str(t.step.get("to") or "")
    scene = actions.observe(world, cid)
    if to and scene.crowd:
        try:
            actions.match(to, scene.people, "person")
        except actions.NotHere:
            to = world.state.things[await find_person(world, cid, to, judge)].name
    gave = actions.match(target, actions.observe(world, cid).carried, "thing").id
    # giving somebody the very thing they will trade for is the trade, however the line was put
    for offer in actions.open_offers(world, wrongs.recipient(world, cid, to).id):
        if offer.wants == gave:
            _bargain(t, world.state.things[offer.item].name)
            return
    said, who, how = await wrongs.give(world, cid, target, to, judge)
    t.facts.append(said)
    took = next(k for k, words in wrongs.TAKEN.items() if words == how)
    met = set(world.state.needs_met)
    got = needs.gift(world, cid, who, gave, took, lifted)
    if any(n.thanks or who in n.also for k, n in world.module.needs.items() if k in world.state.needs_met and k not in met):
        t.facts.remove(said)  # the town has written how they take it: nobody is asked to write it again
        t.authored.append(" ".join([f"You give the {world.state.things[gave].name} to {world.state.things[who].name}.", *got]))
    else:
        t.notices += got
        t.facts += got  # whoever tells of the handing over must not tell it some other way
    if world.state.demands.get(cid, {}).get("by") == who:
        if how == wrongs.TAKEN["wanted"] and not lifted:
            world.commit(actions.Event(type="settled", character=cid, data={}))
            t.notices.append(f"{world.state.things[who].name} takes it, and lets the matter drop.")
        else:
            t.notices.append(f"{world.state.things[who].name} is not to be bought off with that.")
    if "think" in said:
        name_ = world.state.things[who].name
        t.notices.append(f"{name_} thinks {'better' if 'better' in said else 'worse'} of you.")
    if said in t.facts:
        t.wronged.append((who, f"given:{how}"))

async def _hit(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    pid = target  # already resolved above
    using = str(t.step.get("uses") or "")
    if not using and re.search(r"(?i)\bagain\b", t.text):  # the same as last time, if it is still in your hand
        last = world.state.wielded.get(cid, "")
        if any(x.name == last for x in actions.observe(world, cid).carried):
            using = last
    if (lacking := _lacking(world, cid, t.step)) and lacking.lower().split()[-1] not in BODY:
        t.notices.append(f"You have no {lacking}.")
        t.stop = True
        return
    said, reactions, got, hurts = wrongs.strike(world, cid, pid, using, bool(t.step.get("thrown")))
    t.notices += [roll_line(got), *hurts]
    t.facts.append(said)
    t.wronged += reactions

async def _drop(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    name = t.name
    left = actions.drop(world, cid, target)
    t.facts.append(f"You put down the {left.name}.")
    actions.witness(world, cid, f"{name} put down the {left.name}.")

async def _examine(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    try:
        seen = actions.examine(world, cid, target)
    except actions.NotHere:  # something the description mentions but nobody listed: looking for it is a search
        craft.still_sewn(world, cid, target)
        _looked(t)
        found = await find(world, cid, target, t.judge)
        if not found:
            raise
        seen = actions.examine(world, cid, found)
    _seen(t, seen)

def _seen(t: Doing, thing) -> None:
    text, notes = actions.look_at(t.world, t.cid, thing)
    t.authored.append(text)
    t.notices += notes

async def _sell(t: Doing) -> None:
    t.facts.append(actions.sell(t.world, t.cid, t.target, str(t.step.get("to") or "")))


COUNTED = "one two three four five six seven eight nine ten eleven twelve".split()


def _sums(line: str) -> set[int]:
    """The amounts of money named in what was typed."""
    words = re.findall(r"[a-z]+|\d+", line.lower())
    return {int(w) for w in words if w.isdigit()} | {COUNTED.index(w) + 1 for w in words if w in COUNTED}


def _money(world: World, said: str) -> bool:
    """Is it coin that is being named, however much of it?"""
    coin = actions.norm(world.module.rules.coin)
    words = actions.norm(said).split()
    return bool(words) and words[-1] in {coin, coin.rstrip("s"), "penny", "pennies", "coin", "coins", "money"}


async def _pay(t: Doing) -> None:
    world, cid = t.world, t.cid
    if _money(world, t.target):  # "a penny" names what is paid, not who
        t.target = str(t.step.get("to") or world.state.characters[cid].talking_to or "")
    pid = t.target if t.target in world.state.things else (await find_person(world, cid, t.target, t.judge))
    owed, name = actions.debts(world, cid, pid), world.state.things[pid].name
    coin, purse = world.module.rules.coin, world.state.characters[cid].purse
    if not owed:  # money offered with nothing to square: it buys what they sell at that price
        for offer in actions.open_offers(world, pid):
            if offer.wants == "coin" and offer.price in _sums(t.line):
                _bargain(t, world.state.things[offer.item].name)
                return
        sells = any(o.wants == "coin" for o in actions.open_offers(world, pid))
        raise actions.ActionError(f"You owe {name} nothing. " + ("Say what you want to buy." if sells else
                                                                  f"{name} has nothing to sell for {coin}."))
    if purse < owed:
        raise actions.ActionError(f"{name} wants {owed} {coin} to put it right, and you have {purse}.")
    world.commit(Event(type="paid", character=cid, data={"coins": owed}))
    needs.ease(world, cid, pid, 9, ("theft",))
    t.notices.append(f"You pay {name} {owed} {coin} for what you took. You have {purse - owed} left.")


async def _wait(t: Doing) -> None:
    world = t.world
    cid = t.cid
    who = str(t.step.get("target") or "").strip()
    later = " ".join(re.findall(r"\b(?:tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", t.text.lower())[:1])
    until = actions.minutes_until(world, f"{t.step.get('until') or ''} {who} {later}")  # a clock time beats a guess
    if until is None and who:
        name_, minutes, where = actions.wait_for(world, cid, who)
        ending = f"{name_} is free now; {name_} is at {where}."
    else:
        minutes = until or t.step.get("minutes")
        minutes = minutes if isinstance(minutes, int) and minutes > 0 else 60
        minutes = min(minutes, actions.MAX_WAIT)
        minutes, heard = pass_time(world, cid, minutes, named=until is not None)
        t.notices += heard
        ending = ""
    t.notices += actions.waited_out(world, cid)  # before saying who is here: some may just have gone home
    scene = actions.observe(world, cid)
    here = ", ".join(p.name for p in scene.people) or "nobody"
    span = " and ".join(f"{n} {unit}{'s' * (n != 1)}" for n, unit in ((minutes // 60, "hour"), (minutes % 60, "minute")) if n)
    t.facts.append(f"You wait {span}. It is now {scene.time}. Here now: {here}. {ending}".strip())
    if actions.rest(world, cid, minutes):
        t.notices.append(f"Rested: you are now {actions.condition(world, cid)['name'].lower()}.")
        t.facts.append("The rest does you good.")

async def _search(t: Doing) -> None:
    if actions.whole_room(t.world, t.cid, str(t.target or "")):
        _looked(t)
    else:  # searching a thing is looking at it
        await _examine(t)


def _looked(t: Doing) -> None:
    result, notes = actions.look_round(t.world, t.cid)
    t.authored.append(f"{actions.surroundings(t.world, t.cid)}\n{result}")
    t.notices += notes


async def _trade(t: Doing) -> None:
    if _done(t):
        return
    _bargain(t, t.target)

def _done(t: Doing) -> bool:
    """Was this thing already bought or handed over by an earlier step of the same line?"""
    return actions.norm(t.target).removeprefix("the ") in t.paid

def _bargain(t: Doing, target: str) -> None:
    world = t.world
    cid = t.cid
    name = t.name
    offered = {o["item"] for o in actions.observe(world, cid).offers}
    held = {x.id: x.name for x in actions.observe(world, cid).carried}
    got, who, paid = actions.trade(world, cid, target)
    gone = set(held) - {x.id for x in actions.observe(world, cid).carried}
    t.paid += [actions.norm(n) for n in (got.name, *(held[i] for i in gone), *(offered & {got.name}))]
    t.facts.append(f"You agree with {who}: you give {paid}, and you are handed the {got.name}. It is: {world.state.things[got.id].description}")
    actions.witness(world, cid, f"{name} traded with {who} for the {got.name}.")

def _means(t: Doing) -> str:
    """Which carried thing they said they were doing it with, if they did."""
    named = str(t.step.get("uses") or "")
    carried = [x.id for x in actions.observe(t.world, t.cid).carried]
    return named if named in carried else use_on._named(t.world, carried, named or t.line)[0]


async def _change(t: Doing) -> None:
    if actions.norm(t.target) not in map(actions.norm, actions.deeds_here(t.world, t.cid)):
        await _freeform(t)  # not one of the deeds the story turns on: something else they want to do
        return
    world = t.world
    cid = t.cid
    target = t.target
    name = t.name
    knew = set(world.state.characters[cid].clues)
    at = world.state.characters[cid].place
    try:
        got, happened = actions.change(world, cid, target, _means(t))
    except actions.Unargued:  # only a claim so far: whoever hears it makes of it what they will
        if any(actions.norm(c.deed) == actions.norm(target) and actions.told_early(world, cid, k, c)
               for k, s in world.module.stakes.items() for c in s.changes):
            t.notices.append("You have nothing that shows that, so it is not taken down as your answer.")
        if actions.answers(world, cid):  # an answer that does not count must say that it does not
            t.notices.append("You have nothing that shows that, so it is not taken down as your answer.")
            return
        if actions.observe(world, cid).people:
            listener = actions.person_here(world, cid, str(t.step.get("to") or ""))
            t.target = listener.name if listener else actions.observe(world, cid).people[0].name
            await _talk(t)
            return
        t.facts.append("There is nobody here to put it to.")
        return
    except actions.Unbacked as e:  # it is still done where it can be seen: those there answer it
        why = str(e).rstrip(".")
        t.facts.append(f"You try it, but {why[0].lower()}{why[1:]}, so nothing is changed by it.")
        if watching := actions.observe(world, cid).people:
            t.wronged.append((watching[0].id, "unbacked"))
        return
    if got:
        t.notices.append(roll_line(got))
        if got["harm"]:
            t.notices += actions.harm(world, cid, got["harm"])
    t.authored.append(happened)  # said in the author's words: a narrator must not decide what was changed
    came_off = not got or got["tier"] in actions.rules.TIERS[2:]
    showed = [k for k in world.state.characters[cid].clues if k not in knew]  # what it showed, everybody there saw too
    # what came of it, and never only that it "worked": a test that showed nothing would be passed on as proof (D-081)
    outcome = " ".join(world.module.clues[k].text for k in showed) or (
        f"What everybody there saw, told to {name} as \"you\": {happened}" if came_off else "It came to nothing.")
    deed = f"{name} tried to {target}. {outcome}"
    took_part = {p for s in world.module.stakes.values() for c in s.changes
                 if actions.norm(c.deed) == actions.norm(target) and (c.at == at or c.spoken) for p in c.present}
    watched = actions.witness(world, cid, deed, tell=True)
    if showed:
        t.notices += suspicion.shown(world, cid, showed, watched)
    if set(watched) - took_part:
        t.deeds.append(deed)  # those it takes have had their say in what was just told
    t.had_say |= took_part
    for m in list(world.state.meetings):  # what they came together over is done: they do not go back to it
        if m.get("with") and {m["who"], m["with"]} <= took_part and m["beat"] < 3:
            world.commit(Event(type="beat", data={"meeting": m["id"], "beat": 3}))

async def _treat(t: Doing) -> None:
    world = t.world
    cid = t.cid
    got, healed = actions.treat(world, cid)
    t.notices.append(roll_line(got))
    t.facts.append("You tend your wounds. " + ("They are easier for it." if healed else "It does little good."))

async def _flee(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    held = cid in world.state.held_until
    if not held and cid not in world.state.demands:  # nobody has hold of you: running is leaving
        exits = actions.observe(world, cid).exits
        said = actions.norm(target)
        meant = [e for e in exits if said and said in map(actions.norm, (e.name, *e.aliases))] or (
            exits if len(exits) == 1 else [])
        if not meant:
            t.notices.append("Where?")
            t.stop = True
            return
        t.target = meant[0].name
        await _move(t)
        return
    got, ran = agency.slip_away(world, cid, "break out" if held else "run for it",
                                "hard" if held else "routine")
    t.notices.append(roll_line(got))
    if not ran:
        t.notices.append("The way out holds. You are still shut in." if held else
                       agency.detain(world, cid, world.state.demands[cid]["by"]))
        t.stop = True
        return
    exits = actions.observe(world, cid).exits
    wanted = next((e for e in exits if target and target.lower() in e.name.lower()), exits[0])
    dest = actions.move(world, cid, wanted.name)
    t.arrivals.append(dest)
    t.facts.append(f"You {'break out' if held else 'run for it'} and get clear, to {dest.name}. "
                 "You are now wanted.")

async def _follow(t: Doing) -> None:
    """Going with someone: you get there as they do, and see it from the start."""
    world = t.world
    cid = t.cid
    people = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items() if e.kind == "person"]
    pid = actions.match(t.target, people, "person").id
    name, to = world.state.things[pid].name, agency.heading(world, pid)
    if to and not actions.confined(world, pid):
        if to != world.state.characters[cid].place:
            t.arrivals.append(actions.move(world, cid, world.module.places[to].name))
        world.commit(actions.Event(type="hastened", character=cid, data={"who": pid}))
        t.facts.append(f"You go with {name} to {world.module.places[to].name}, and get there together.")
        return
    dest = actions.move(world, cid, _whereabouts(world, cid, t.target))
    t.arrivals.append(dest)
    t.facts.append(f"You go after them, to {dest.name}.")

def _give_back(t: Doing) -> None:
    """"I'm putting it back" moves it: to its owner if they are here, and the wrong is made good."""
    if not RETURNS.search(t.text):
        return
    world, cid = t.world, t.cid
    here = [p.id for p in actions.observe(world, cid).people]
    for thing in actions.observe(world, cid).carried:
        if not re.search(rf"(?i)\b{re.escape(thing.name.split()[-1])}\b", t.text):
            continue
        source = world.state.parts.get(thing.id, thing.id)
        owner = wrongs.owner(world, thing.id) or next(  # or whoever holds the taking of it against you
            (g["who"] for g in world.state.grudges if g["by"] == cid and g["item"] == source and g["kind"] == "theft"), "")
        if not owner:
            continue
        if owner in here:
            world.commit(actions.Event(type="gave", character=cid, data={"item": thing.id, "person": owner}))
        else:
            world.commit(actions.Event(type="shifted", character=cid,
                                       data={"item": thing.id, "to": world.state.characters[cid].place}))
        needs.ease(world, cid, owner, 9, ("theft",), source)
        t.notices.append(f"You give back the {thing.name}.")


async def _yield(t: Doing) -> None:
    _give_back(t)
    world = t.world
    cid = t.cid
    by = world.state.demands.get(cid, {}).get("by") or _would_take(world, cid)
    if not by:
        t.notices.append("There is nobody here who has come for you.")
        t.stop = True
        return
    t.notices.append(agency.detain(world, cid, by))
    t.stop = True
    return

async def _plead(t: Doing) -> None:
    _give_back(t)
    world = t.world
    cid = t.cid
    judge = t.judge
    target = t.target
    who = world.state.demands.get(cid, {}).get("by") or await find_person(world, cid, target, judge)
    if cid not in world.state.demands and not any(
            p["who"] == who and p.get("target") == cid for p in world.state.plans):
        t.talk_to = who  # nothing to talk them out of: it is just talk
        t.stop = True
        return
    got, won = agency.plead(world, cid, who)
    t.notices.append(roll_line(got))
    who_name = world.state.things[who].name
    t.facts.append(f"You plead with {who_name}. " + ("They let it go." if won else "They are unmoved."))
    if won and OFFER.search(t.text):  # what was offered to sweeten it really changes hands
        for thing in actions.observe(world, cid).carried:
            if re.search(rf"(?i)\b{re.escape(thing.name.split()[-1])}\b", t.text):
                world.commit(actions.Event(type="gave", character=cid, data={"item": thing.id, "person": who}))
                t.facts.append(f"You hand over the {thing.name}.")
                t.notices.append(f"{who_name} takes the {thing.name}.")
    t.wronged.append((who, "relent" if won else "refuse"))

WHERE_AM_I = re.compile(r"(?i)\bwhere(?:'s| is| am i| are we)\b")


async def _look(t: Doing) -> None:
    # asking where you are is not looking for anything, and nobody searches with someone come to take them
    if WHERE_AM_I.search(t.line) or t.world.state.demands.get(t.cid):
        t.authored.append(actions.surroundings(t.world, t.cid))
    else:
        _looked(t)

async def _talk(t: Doing) -> None:
    world = t.world
    cid = t.cid
    judge = t.judge
    target = t.target
    # alone in a live studio there is nobody else it could be said to
    if onair.live(world, cid) and not phones.on_line(world, cid) \
            and (not actions.observe(world, cid).people or actions.norm(target) in onair.LISTENERS - {""}):
        went, *then = onair.announce(world, cid, t.text or t.line)
        t.authored.append(went)
        t.notices += then
        t.stop = True
        return
    if not actions.observe(world, cid).people and not phones.on_line(world, cid) \
            and (stirred := actions.behind_the_door(world, cid)):
        t.notices.append(f"Nothing answers through the {stirred}, but someone moves on the other side of it.")
        t.stop = True
        return
    t.talk_to = await find_person(world, cid, target, judge)
    t.stop = True
    return

async def _feat(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    name = t.name
    got = actions.attempt(world, cid, target, str(t.step.get("ability") or ""),
                          str(t.step.get("skill") or ""), str(t.step.get("difficulty") or ""),
                          str(t.step.get("danger") or "none"))
    t.notices.append(roll_line(got))  # the numbers are shown for now (D-018)
    hurt = actions.harm(world, cid, got["harm"]) if got["harm"] else []
    t.notices += hurt
    t.facts.append(f"You attempt this: {target}. Result: {got['tier']}. {OUTCOME[got['tier']]}"
                 + (f" You are hurt in the attempt: {hurt[0]}" if hurt else "")
                 + f"{actions.ASIDE}Nothing is picked up, broken, opened or handed over by this: do not say that it is.")
    deed = f"{name} tried this: {target}."
    if actions.witness(world, cid, deed):
        t.deeds.append(deed)

async def _weird(t: Doing) -> None:
    world = t.world
    cid = t.cid
    target = t.target
    name = t.name
    t.facts.append(f"You try this: {target or 'something'}. Nothing in the world changes.")
    deed = f"{name} did this: {target or 'something odd'}."
    if actions.witness(world, cid, deed, tell=True):
        t.deeds.append(deed)


async def _freeform(t: Doing) -> None:
    """Anything without an action of its own."""
    _left_behind(t.world, t.cid, t.target)
    scene = actions.observe(t.world, t.cid)
    if t.target:
        try:
            actions.match(t.target, scene.items + scene.people + scene.carried, "thing")
        except actions.NotHere:
            if actions.mentioned(t.world, t.cid, t.target):  # spoken of: make it real before judging what happens
                try:
                    await find(t.world, t.cid, t.target, t.judge)
                except actions.ActionError:
                    pass
                scene = actions.observe(t.world, t.cid)
        except actions.ActionError:
            pass
    try:
        aimed = actions.match(t.target, scene.items + scene.carried, "thing")
        if done := actions.exhausted(t.world, t.cid, aimed.id):
            t.notices.append(done)
    except actions.ActionError:
        pass
    got = await improv.perform(t.world, t.cid, t.text or t.target, t.step, t.judge, t.line)
    if got is None:  # nothing usable from the model: roll if it was risky, and claim no change
        risky = t.verb == "attempt" and t.world.module.rules.abilities
        await (_feat if risky else _weird)(t)
        return
    t.facts += got.facts
    t.notices += got.notices
    t.wronged += got.reactions
    if got.seen and not got.reactions:
        t.deeds.append(got.seen)
    if not got.facts:
        t.stop = True  # it could not be done, so nothing that was to follow it happens either


async def _physical(t: Doing) -> None:
    """Acting on things where things can be worked: reach, locks, fire and the rest are settled by rpg/resolver.py."""
    out = await resolver.act(t.world, t.cid, {**t.step, "action": t.verb, "target": t.target}, t.line, t.judge)
    t.notices += [*map(roll_line, out.rolls), *out.notices]
    t.facts += out.facts
    t.wronged += out.reactions


def _by_craft(plain):
    """Where things can be worked, the one set of rules for doing so; elsewhere, what it has always been."""
    async def handle(t: Doing) -> None:
        # kicked in is not unlocked, and digging something out is not shifting it
        forced = t.verb in ("open", "put", "take", "pry") and improv._forced(t.world, t.cid, t.line, t.step)
        if forced and not (t.verb in ("open", "pry") and t.step.get("uses")):
            t.verb, t.target = "break", forced
            return await HANDLERS["break"](t)
        opening = t.verb in ("open", "pry") and _workable(t.world, t.cid, t.target) in t.world.state.shut
        await (_physical if craft.active(t.world.module) or opening else plain)(t)
    return handle


async def _call(t: Doing) -> None:
    if not phones.enabled(t.world.module):  # "call them on the radio", where the town has a set and no telephones
        near = actions.observe(t.world, t.cid).items
        if on := use_on._named(t.world, [x.id for x in near], t.line)[0]:
            raise actions.ActionError(f"Nobody answers on the {t.world.state.things[on].name} just now.")
    t.notices += phones.ring(t.world, t.cid, t.target)
    t.stop = not t.then_talk  # words that came with the call are said once they answer
    if t.then_talk and (start := overrides.WITH_THE_CALL.match(t.line)):
        t.words = t.line[start.end():]  # the dialling is not part of what is said


async def _hang_up(t: Doing) -> None:
    t.notices += phones.hang_up(t.world, t.cid)


async def _answer(t: Doing) -> None:
    for line in phones.answer(t.world, t.cid):
        (t.notices if line.startswith("Clue: ") or "\u201c" not in line else t.authored).append(line)
    t.stop = True


async def _messages(t: Doing) -> None:
    for line in phones.play(t.world, t.cid):
        (t.notices if line.startswith("Clue: ") else t.authored).append(line)


async def _whole(t: Doing) -> None:
    raise actions.ActionError("You can't part with a piece of that: it is one thing here. Nothing has changed hands.")


async def _on_air(t: Doing) -> None:
    t.notices += onair.switch(t.world, t.cid, True)


async def _off_air(t: Doing) -> None:
    t.notices += onair.switch(t.world, t.cid, False)


async def _play(t: Doing) -> None:
    words, *then = onair.play(t.world, t.cid, t.target)
    t.authored.append(words)
    t.notices += then


HANDLERS = {"whole": _whole, "on_air": _on_air, "off_air": _off_air, "play": _play, "answer": _answer, "messages": _messages, "call": _call, "hang_up": _hang_up, "use_on": _use_on, "use": _use, "pay": _pay, "sell": _sell, "move": _move, "take": _by_craft(_take), "break": _by_craft(_break), **{v: _by_craft(_freeform) for v in ("put", "open", "pry", "light", "burn", "put_out", "knock_down", "join", "use_up", "climb")}, "give": _give, "hit": _hit, "drop": _drop, "examine": _examine, "wait": _wait, "search": _search, "trade": _trade, "change": _change, "treat": _treat, "flee": _flee, "follow": _follow, "yield": _yield, "plead": _plead, "look": _look, "talk": _talk, "attempt": _freeform, "other": _freeform}


DEED = """A player in a story types: "{text}"

Here is what could be done in this place:
{deeds}

If what they typed is an attempt to do one of these, even in quite different words or by naming only the thing to be \
worked (the handle, lever or gate that does it), give its number. Looking, asking or talking about it is not doing it, \
and nor is doing something else to the same thing. Reply as JSON with number, 0 if none."""
DEED_SCHEMA = {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}


TELLING = """Somebody is waiting to be told what happened, and the player is speaking to them. The player says:
"{text}"
The answers that can be given:
{deeds}
Is the player now stating, as what they have concluded, what happened? A question, a guess they are asking about, news \
of one thing they have found, or asking whether they may tell it, is not. Saying outright who did it is stating it, \
whether or not they begin "I think", and whatever reasons they give after. If they are, give the number of the answer \
their account comes to. Go by what the account says brought the thing about: who did it, or that nobody did and it was \
an accident. Somebody who only found, moved, hid, lied or wrote afterwards is not who did it. Reply as JSON with number, 0 if none."""


ERRAND = """In a story, {who} has gone to see {other}. This is what they were asked to go for: "{purpose}"

Here is what could come of the two of them being together:
{deeds}

If one of these is what they were sent for, even in quite different words, give its number. Reply as JSON with number, 0 if none."""


async def errand(world: World, meeting: dict, judge: LLMClient):
    """(stake, change) for what somebody was sent to another person to have done, or None."""
    can = actions.brought_about(world, meeting["at"], {meeting["who"], meeting["with"]})
    can = [(k, c) for k, c in can if len(c.present) == 2]
    if not can or not (purpose := " ".join(x for x in (meeting.get("purpose"), meeting.get("words")) if x)):
        return None
    try:
        resp = await judge.complete(ERRAND.format(who=world.state.things[meeting["who"]].name, other=world.state.things[meeting["with"]].name,
                                                  purpose=purpose, deeds="\n".join(f"{i}. {c.deed}" for i, (_, c) in enumerate(can, 1))),
                                    schema=DEED_SCHEMA, max_tokens=20)
        n = int(resp.parsed.get("number") or 0)
    except Exception:
        return None
    return can[n - 1] if 0 < n <= len(can) else None


BY_ASKING = re.compile(r"(?i)^(?:get|persuade|talk|ask|let)\b")
ASKING = """A player in a story says to the people with them: "{text}"

Here is what they could bring about by asking for it:
{deeds}

If they are telling or asking somebody to do one of these now, or to let it be done, even in quite different words, give its \
number. Only asking about it, or remarking on it, is not that. Reply as JSON with number, 0 if none."""


async def asked_for(world: World, cid: str, text: str, judge: LLMClient) -> list[dict]:
    """"Let her see to those hands, now": a deed that is done by getting somebody here to agree to it."""
    here = {p.id for p in actions.observe(world, cid).people}
    deeds = [c.deed for _, c in actions.brought_about(world, world.state.characters[cid].place, here) if BY_ASKING.match(c.deed)]
    if not deeds or not text:
        return []
    try:
        resp = await judge.complete(ASKING.format(text=text, deeds="\n".join(f"{i}. {d}" for i, d in enumerate(deeds, 1))),
                                    schema=DEED_SCHEMA, max_tokens=20)
        n = int(resp.parsed.get("number") or 0)
    except Exception:
        return []
    return [{"action": "change", "target": deeds[n - 1]}] if 0 < n <= len(deeds) else []


async def told_in_words(world: World, cid: str, text: str, steps: list[dict], judge: LLMClient) -> list[dict]:
    """An answer given before the appointment, or an accusation, is given in talk: hear it as what it is."""
    if steps and all(s["action"] == "talk" for s in steps) and (asked := await asked_for(world, cid, text, judge)):
        return asked
    known = set(world.state.characters[cid].clues)
    deeds = [c.deed for k, c in actions._possible(world, cid) if actions.told_early(world, cid, k, c)
             or actions.put_to(world, cid, c) and (not c.knows or known & set(c.knows))]
    if not deeds or not any(s["action"] in ("talk", "other", "change", "attempt") for s in steps):
        return steps
    try:
        resp = await judge.complete(TELLING.format(text=text, deeds="\n".join(f"{i}. {d}" for i, d in enumerate(deeds, 1))),
                                    schema=DEED_SCHEMA, max_tokens=20)
        n = int(resp.parsed.get("number") or 0)
    except Exception:
        return steps
    return [{"action": "change", "target": deeds[n - 1]}] if 0 < n <= len(deeds) else steps


async def _as_deed(world: World, cid: str, text: str, judge: LLMClient) -> str:
    deeds = actions.deeds_here(world, cid)
    if not deeds or not text:
        return ""
    try:
        resp = await judge.complete(DEED.format(text=text, deeds="\n".join(f"{i}. {d}" for i, d in enumerate(deeds, 1))),
                                    schema=DEED_SCHEMA, max_tokens=20)
        n = int(resp.parsed.get("number") or 0)
    except Exception:
        return ""
    return deeds[n - 1] if 0 < n <= len(deeds) else ""


# words that point at somebody or something without saying who or what
VAGUE = {"", "it", "them", "him", "her", "that", "this", "something", "someone", "somebody", "anyone", "anybody",
         "anything", "thing", "person"}
AT_SOMEONE = {"hit", "follow", "plead"}
AT_SOMETHING = {"take", "break", "put", "open", "pry", "light", "burn", "knock_down", "use_up", "join", "put_out",
                "drop", "sell", "give"}


def _vague(said) -> bool:
    return " ".join(w for w in actions.norm(str(said or "")).split() if w not in ("a", "an", "the", "some")) in VAGUE


def _fill_or_ask(world: World, cid: str, t: Doing) -> None:
    """With one thing it could mean, that is what is meant. With several, the player is asked."""
    scene = actions.observe(world, cid)
    partner = world.state.characters[cid].talking_to
    someone = next((p.name for p in scene.people if p.id == partner), None)
    for verbs, field in ((AT_SOMEONE, "target"), ({"give"}, "to"), (AT_SOMETHING, "target")):
        if t.verb not in verbs or not _vague(t.step.get(field) if field == "to" else t.target):
            continue
        if verbs is AT_SOMETHING:
            found = [x.name for x in (scene.carried if t.verb in ("give", "drop", "sell") else scene.items + scene.carried)]
        else:
            found = [someone] if someone else [p.name for p in scene.people]
        if len(found) > 1:
            raise actions.Unclear("What?" if verbs is AT_SOMETHING else "Who?", str(t.step.get(field) or ""))
        if found:
            t.step = {**t.step, field: found[0]}
            t.target = str(t.step.get("target") or "") if field == "to" else found[0]


WORKS = {"use", "open", "put", "pry", "climb", "light"}


def _made_up(world: World, cid: str, named: str) -> bool:
    """Is this something the pack does not have: a thing only spoken of, or one made real in play? Then it may be the
    handle or lever that some deed here is done with."""
    if _vague(named):
        return False
    scene = actions.observe(world, cid)
    try:
        return actions.match(named, scene.items + scene.people + scene.carried, "thing").id.startswith("found")
    except actions.NotHere:
        return not actions.exists(world, named)
    except actions.ActionError:
        return False


def _hold(world: World, cid: str, t: Doing, unclear: actions.Unclear) -> None:
    """Keep what was to be done, so that the next line can say who or what."""
    step = {**t.step, "action": t.verb, "target": t.target}
    asked = actions.norm(unclear.query)
    field = next((k for k in ("uses", "to", "other") if step.get(k) is not None and actions.norm(str(step[k])) == asked
                  and str(unclear) == ("Who?" if k == "to" else "What?")), "target")
    if str(unclear) in ("Who?", "What?"):
        world.commit(Event(type="asked", character=cid, data={"step": step, "field": field, "line": t.line}))


def _left_behind(world: World, cid: str, what: str) -> None:
    """Refuse work on a fixed thing they have seen in another room, rather than let a model tell of it being done here."""
    here = world.state.characters[cid].place
    try:
        actions.match(what, [*(s := actions.observe(world, cid)).items, *s.carried, *s.people], "thing")
        return
    except actions.NotHere:
        pass
    except actions.ActionError:
        return
    word = actions.norm(what).removeprefix("the ")
    if f" {word} " in f" {actions.norm(world.module.places[here].description)} ":
        return
    for iid, spec in world.module.items.items():
        at = world.state.things[iid].at
        if spec.props and not spec.portable and at != here and at in world.state.characters[cid].visited \
                and word in (actions.norm(spec.name), *map(actions.norm, spec.aliases)):
            raise actions.ActionError(f"The {spec.name} isn't here.")


def _own_clothes(world: World, cid: str, what: str, line: str) -> None:
    """"Cut the lining", meant for something in another room, must not fall on what the player has on."""
    said = f" {actions.norm(line)} "
    try:
        found = actions.match(what, actions.observe(world, cid).carried, "thing")
    except actions.ActionError:
        return
    if found.id not in world.state.things or not world.state.things[found.id].slot:
        return
    own = actions.norm(found.name)
    if f" {own} " in said or " my " in said:
        return
    here = {x.id for x in actions.observe(world, cid).items}
    for iid, spec in world.module.items.items():
        if iid not in here and not spec.hidden and any(
                f" {n} " in said and n not in own.split() for n in map(actions.norm, (spec.name, *spec.aliases))):
            raise actions.ActionError(f"The {spec.name} isn't here.")


async def perform(world: World, cid: str, steps: list[dict], judge: LLMClient, text: str = "",
                  line: str = "", reread=None) -> Doing:
    """Run steps in order, stopping at the first that cannot go on. Talking ends the chain."""
    t = Doing(world, cid, judge, text, line=line or text)
    if text and len(steps) > 1 and all(s["action"] in ("attempt", "other") for s in steps):
        steps = steps[:1]  # one free-form sentence is judged once, whole
    steps = list(steps)
    for i, step in enumerate(steps):
        t.step, t.verb, t.target = step, step["action"], str(step.get("target") or "")
        t.then_talk = any(s["action"] == "talk" for s in steps[i + 1:])
        free = t.verb in ("attempt", "other", "break") or t.verb in WORKS and _made_up(world, cid, t.target)
        if free and (deed := await _as_deed(world, cid, t.text, judge)):
            t.verb, t.target = "change", deed
        if t.verb == "break" and _workable(world, cid, t.target):
            t.verb, step["how"] = "use", "strikes"
        try:
            if t.verb not in ("talk", "wait", "look") and len(steps) == 1 and (
                    early := overrides.not_yet(world, cid, t.text) or t.verb != "change" and overrides.elsewhere(world, cid, t.text)):
                raise actions.ActionError(early)
            if free or t.verb in WORKS:
                _own_clothes(world, cid, t.target, t.line)
            _fill_or_ask(world, cid, t)
            if t.verb == "hit":  # "hit the straw man": if it is a thing and not somebody, that is breaking it
                t.verb, t.target = await _person_or_thing(world, cid, t.target, judge)
            if t.verb not in AT_THE_DOOR and (keeper := actions.doorkeeper(world, cid)):
                raise actions.ActionError(f"{world.state.things[keeper].name} is in the doorway. You are not let in.")
            await HANDLERS.get(t.verb, _weird)(t)
            if t.verb == "move" and reread and not t.stop and i + 1 < len(steps):
                again = await reread()  # what came next was read from the last room: read it from this one
                if any(s["action"] == "wait" for s in steps[:i]):  # the whole line is read again, but time already let pass has passed
                    again = [s for s in again if s["action"] != "wait"]
                if again:
                    steps[i + 1:] = again
        except actions.Unclear as e:
            _hold(world, cid, t, e)
            t.notices.append(str(e))
            break
        except actions.ActionError as e:
            who = actions.person_here(world, cid, e.query) if isinstance(e, actions.NotHere) else None
            if who and t.verb == "move":  # "go to her", and she is beside you: walking up is not laying hands on
                t.notices.append(f"{who.name} is right here.")
            elif who:
                said, reactions = wrongs.handled(world, who.id)  # a person, asked for as though a thing
                t.facts.append(said)
                t.wronged += reactions
            else:
                t.notices.append(actions.refusal(world, cid, e))
            break
        if t.stop:
            break
    if t.talk_to:
        if SORRY.search(text) and needs.held(world, cid, t.talk_to):
            t.notices.append(needs.apologise(world, cid, t.talk_to))
        if held := world.state.seized.get(cid):
            names = "|".join(re.escape(world.state.things[i].name.split()[-1]) for i in held["items"])
            if held["by"] == t.talk_to and not phones.apart(world, cid, t.talk_to) and (RECLAIM.search(text) or re.search(rf"(?i)\b({names})\b.*\bback\b|"
                                                                             rf"\bback\b.*\b({names})\b", text)):
                t.notices.append(agency.reclaim(world, cid))
    return t
