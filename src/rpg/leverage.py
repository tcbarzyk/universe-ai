"""Working on people: secrets kept, held over them or sold, favours owed, what they know, and promised votes (D-082, D-083).

The player picks what they offer and what they want, or says it in their own words, and then a model reads only which of the
things on the list they meant and how well they put it (D-085). What it is worth to this person, and what comes of it, is settled
here. What somebody tells is in the town's words, and a model only says how they take the rest.
"""

from __future__ import annotations

import re

from orchestrator.llm import LLMClient

from . import accuse, actions, needs, overrides, rules, suspicion, sway
from .save import World
from .world import CARRIED, Event

ASK, FAVOUR, QUIET, THREAT, SELL, DO = "ask", "favour", "quiet", "threat", "sell", "do"
TELL, VOTE = "tell", "vote"
COST = 4  # what they know, or their vote, is worth this much to anybody
SHAKY = 5  # a vote got by a threat goes back on it at this throw of two dice or less


def on(world: World) -> bool:
    return bool(world.module.secrets or world.module.trades)


def standing(world: World, pid: str) -> str:
    """What has been done with what they hide: "", "quiet", "held" or "out"."""
    return world.state.leverage.get(pid, {}).get("secret", "")


def owed(world: World, pid: str) -> int:
    return world.state.leverage.get(pid, {}).get("owed", 0)


def known(world: World, cid: str, pid: str) -> bool:
    """Does the player know what they hide? What somebody else says of them is gossip, and holds nobody to anything (D-085)."""
    spec, mine, clues = world.module.secrets.get(pid), world.state.characters[cid].clues, world.module.clues
    return bool(spec) and any(k in mine and clues[k].source in (pid, *world.module.items) for k in spec.knows)


def aware(world: World, pid: str, other: str) -> bool:
    """Has this person heard already what the other one hides?"""
    knows, reasons = set(world.module.secrets[other].knows), world.module.reasons
    return any(h["of"] == other and h["key"] in reasons and knows & {*reasons[h["key"]].seen, reasons[h["key"]].tells}
               for h in suspicion.held(world, pid)) or any(a["to"] == pid for a in world.state.admitted.get(other, []))


def need(world: World, pid: str):
    """What they want done, that the player could do for them."""
    return next((n for _, n in needs.open_needs(world) if n.who == pid), None)


def price(world: World, cid: str, pid: str, told: bool = False) -> str:
    """What they want done, as the player reads it or as they are `told` it. Once the player is carrying the thing they
    want, only handing it over is left."""
    n = need(world, pid)
    if not n.gift or world.state.things[n.gift].at != CARRIED + cid:
        return n.title
    thing, name = world.state.things[n.gift].name, _name(world, pid)
    return (f"{world.state.characters[cid].name} has the {thing} with them now, and you want it put into your hands. Nothing else is left to do."
            if told else f"You have the {thing} that {name} wants. Give it to {name}.")


def deed_for(world: World, cid: str, pid: str, said: str) -> str:
    """The deed that does what they asked for, if it can be done here and the words are about it."""
    if not (n := need(world, pid)):
        return ""
    can = [c.deed for k, c in actions._possible(world, cid) if n.stake.get(k) == c.to
           and all(world.state.things[p].at == world.state.characters[cid].place for p in c.present)]
    about = set(actions.norm(said).split()) - overrides.SMALL
    fits = [d for d in can if len(about & (set(actions.norm(d).split()) - overrides.SMALL - set(actions.norm(_name(world, pid)).split()))) >= 2]
    return fits[0] if len(fits) == 1 else ""


def trade(world: World, cid: str, pid: str) -> str:
    """The thing they know and have not told, or ""."""
    for key, t in world.module.trades.items():
        if t.who == pid and actions.holds(world, t.when) and t.tells not in world.state.characters[cid].clues:
            return key
    return ""


def _name(world: World, pid: str) -> str:
    return world.state.things[pid].name


def _here(world: World, cid: str) -> list[str]:
    return [p.id for p in actions.observe(world, cid).people if p.id in world.module.people]


def settled(world: World) -> bool:
    return bool(accuse.decided(world)) or world.state.ending is not None


def accusable(world: World) -> list[str]:
    """Those a vote can be against: whoever the town has written an outcome for."""
    return list(dict.fromkeys(c.who for c in world.module.cases if c.who in world.module.people and c.who not in world.state.gone))


def offers(world: World, cid: str, pid: str) -> list[dict]:
    """What the player could put to this person, each with the words it is shown in."""
    out, spec, state = [{"id": ASK, "name": "Nothing"}], world.module.secrets.get(pid), standing(world, pid)
    if owed(world, pid):
        out.append({"id": FAVOUR, "name": "The favour they owe you"})
    if world.state.leverage.get(pid, {}).get("deal") and (n := need(world, pid)):  # they have named it as their price
        out.append({"id": DO, "name": f"Do what they asked for: {price(world, cid, pid)}"})
    if known(world, cid, pid) and state != "out":
        if not state:
            out.append({"id": QUIET, "name": f"Keep quiet about {spec.matter}"})
        out.append({"id": THREAT, "name": f"Threaten to tell {_name(world, spec.hurts)} about {spec.matter}"})
    for other, s in world.module.secrets.items():
        if other != pid and known(world, cid, other) and standing(world, other) != "out" \
                and other not in world.state.leverage.get(pid, {}).get("bought", []):
            out.append({"id": f"{SELL}:{other}", "name": f"Tell them about {s.matter}"})
    return out


def wants(world: World, cid: str, pid: str) -> list[dict]:
    """What could be asked of them in return."""
    out = [{"id": TELL, "name": "Tell me what you know"}] if trade(world, cid, pid) else []
    return out + [{"id": f"{VOTE}:{p}", "name": f"Vote against {_name(world, p)}"} for p in accusable(world)
                  if p != pid and world.state.pledges.get(pid, {}).get("of") != p]


def table(world: World, cid: str) -> list[dict]:
    """For the page: everybody here who can be bargained with."""
    if not on(world) or settled(world):
        return []
    return [{"id": p, "offers": offers(world, cid, p), "wants": wants(world, cid, p)}
            for p in _here(world, cid) if wants(world, cid, p)]


def promised(world: World) -> dict[str, list[str]]:
    """Who has promised a name against whom."""
    out: dict[str, list[str]] = {}
    for pid, p in world.state.pledges.items():
        if pid not in world.state.gone and p["of"] not in world.state.gone:
            out.setdefault(p["of"], []).append(pid)
    return out


# ---- striking a bargain

def _mark(world: World, cid: str, pid: str, **change) -> None:
    world.commit(Event(type="leverage", character=cid, data={"person": pid, **change}))


def _feel(world: World, cid: str, pid: str, delta: int) -> None:
    world.commit(Event(type="regarded", character=cid, data={"person": pid, "delta": delta}))


def owe(world: World, cid: str, pid: str) -> list[str]:
    """They owe the player one, and the player is told so there and then."""
    if not on(world) or pid not in {*world.module.secrets, *(t.who for t in world.module.trades.values())}:
        return []
    _mark(world, cid, pid, owed=1)
    return [f"{_name(world, pid)} owes you a favour. Use Bargain to ask for it."]


def out(world: World, cid: str, pid: str, hearers: list[str]) -> list[str]:
    """What somebody hides has been said in front of others. It can be used only once, and a promise is broken by it."""
    was = standing(world, pid)
    if pid not in world.module.secrets or was == "out" or not [p for p in hearers if p != pid]:
        return []
    _mark(world, cid, pid, secret="out")
    if was not in ("quiet", "held"):
        return []
    return _betrayed(world, cid, pid, was)


def found_out(world: World, cid: str, pid: str, wrong: str) -> None:
    """Somebody has told them what the player did behind their back. They come and say so themselves (rpg/word.py), if they get the chance."""
    me = world.state.characters[cid].name
    if wrong == "broke":
        _betrayed(world, cid, pid, "quiet")
    elif wrong == "told":
        _feel(world, cid, pid, -1)
    else:
        suspicion.take_up(world, pid, f"held:{cid}", suspicion.PLAYER, 2, f"{me} goes in for blackmail. I had it from the one they tried it on.")
    if wrong != "blackmail":
        world.commit(Event(type="grudged", character=cid, data={
            "person": pid, "kind": "lie", "what": "told something of theirs", "item": "", "weight": 2 if wrong == "broke" else 1}))


def _betrayed(world: World, cid: str, pid: str, was: str) -> list[str]:
    me = world.state.characters[cid].name
    _feel(world, cid, pid, -3)
    if owed(world, pid):
        _mark(world, cid, pid, owed=-owed(world, pid))
    if pid in world.state.pledges:
        world.commit(Event(type="unpledged", character=cid, data={"people": [pid]}))
    suspicion.take_up(world, pid, f"broke:{cid}", suspicion.PLAYER, 3, f"{me} gave me their word and then told everybody.")
    actions.remember(world, cid, pid, f"{me} had promised to keep something of yours quiet, and told it. You will not forget it.")
    return [f"{_name(world, pid)} knows that you broke your word, and will do nothing more for you."]


def _roll(world: World, cid: str, pid: str, seed: str, mods: dict[str, int], need: int) -> tuple[bool, str]:
    sheet = actions.sheet(world, cid)
    mine = sheet["skills"].get("Persuasion", 0) + sheet["abilities"].get(rules.ability_for(world.module, "Charisma"), 0)
    dice = sway._dice(f"{world.state.seed}:{cid}:{pid}:{seed}")
    total = dice + mine + sum(mods.values())
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    return total >= need, f"Roll: {dice} + {mine}{'; ' + against if against else ''} = {total} (needs {need}): {_name(world, pid)}"


def worth(world: World, pid: str, give: str) -> tuple[int, str]:
    """(what an offer is worth to this person, what they make of it if that is not much)."""
    if give in (FAVOUR, QUIET):
        return COST + 2, ""
    if not give.startswith(f"{SELL}:"):
        return 0, ""
    other = give.partition(":")[2]
    name = _name(world, other)
    if aware(world, pid, other):
        return 0, f"{_name(world, pid)} has heard that about {name} already."
    value = 2 + min(2, suspicion.score(world, pid, other)) + 2 * (world.module.secrets[other].hurts == pid) \
        - max(0, world.module.people[pid].feels.get(other, 0) - 1)
    return value, "" if value > 2 else f"{_name(world, pid)} does not much care what {name} gets up to."


def _price(world: World, cid: str, pid: str, want: str) -> tuple[str, str]:
    """(what the game says would do, the same for them to say). Doing it is then paid without asking again."""
    name = _name(world, pid)
    if n := need(world, pid):
        _mark(world, cid, pid, deal=want)
        return f"{name} would do it for this. {price(world, cid, pid)}", f"what you want for it is this, and that you will do as they ask once it is done: {price(world, cid, pid, told=True)}"
    if t := suspicion.top(world, pid):
        return f"{name} would want something for it, such as something new about {_name(world, t[0])}.", \
            f"that you would want something for it, such as something about {_name(world, t[0])} that you have not heard"
    return f"{name} would want something for it.", "that you would want something worth having for it"


def due(world: World, cid: str, pid: str) -> list[str]:
    """What they wanted has been done: they keep their side of it there and then, if there was a bargain."""
    want = world.state.leverage.get(pid, {}).get("deal", "")
    if not want or settled(world) or want not in [w["id"] for w in wants(world, cid, pid)]:
        return owe(world, cid, pid)
    _mark(world, cid, pid, deal="", taken=False)
    notices, said, _ = _give(world, cid, pid, want, FAVOUR)
    return [f"{_name(world, pid)} keeps their side of the bargain.", *([f'{_name(world, pid)}: "{said}"'] if said else []), *notices]


def _paid(world: World, cid: str, pid: str, give: str, want: str, put: int = 0) -> tuple[bool, list[str], str]:
    """(do they agree, what the game says, what a refusal is about). `put` is how well the player put it, -2 to 2."""
    s, name, me = world.state, _name(world, pid), world.state.characters[cid].name
    spec, of = world.module.secrets.get(pid), want.partition(":")[2]
    fond = max(0, world.module.people[pid].feels.get(of, 0) - 1) if of else 0
    if give == FAVOUR:
        _mark(world, cid, pid, owed=-1)
        return True, [f"{name} owed you one, and pays it."], ""
    if give == QUIET:
        _mark(world, cid, pid, secret="quiet")
        _feel(world, cid, pid, 1)
        return True, [f"You give your word to keep quiet about {spec.matter}."], ""
    if give == THREAT:
        used = s.leverage.get(pid, {}).get("pressed", 0)
        if not used:
            suspicion.take_up(world, pid, f"held:{cid}", suspicion.PLAYER, 3, f"{me} came to me with a threat. What sort of person does that?")
        good, line = _roll(world, cid, pid, f"threat:{want}", {
            "it is true": 3, "their nerve": -sway.NERVE * world.module.people[pid].bold, "pressed before": -2 * used,
            "how fond they are of them": -fond, "how you put it": put}, sway.BELIEVES)
        _feel(world, cid, pid, -2)
        _mark(world, cid, pid, secret="held", pressed=1)
        if good:
            return True, [f"{line} gives way."], ""
        _mark(world, cid, pid, secret="out")  # they would sooner have it known than be owned by it
        actions.remember(world, cid, pid, f"{me} tried to hold {spec.matter} over you. You told {_name(world, spec.hurts)} yourself instead.")
        if spec.hurts != pid:  # they hear of it when the two of them are next together
            world.commit(Event(type="word_out", character=cid, data={"holders": [pid], "about": [spec.hurts], "wrong": "blackmail",
                                                                     "text": f"{me} tried to blackmail {name} over {spec.matter}."}))
        return False, [f"{line} will not be owned.", f"{name} will tell {_name(world, spec.hurts)} about {spec.matter} first. It is no use to you now."], \
            f"to be blackmailed over {spec.matter}. You will tell {_name(world, spec.hurts)} yourself, today"
    if give.startswith(f"{SELL}:"):
        other = give.partition(":")[2]
        theirs = world.module.secrets[other]
        value, little = worth(world, pid, give)
        against = min(3, max(0, suspicion.score(world, pid, of))) if of else 0
        good, line = _bid(world, cid, pid, want, value + against - fond, put)
        if not good:  # they were told that there is something, and not what: it can still be used
            price, theirs_to_say = _price(world, cid, pid, want)
            return False, [*([line] if line else []), *([little] if little else []), price], f"that offer. You say {theirs_to_say}"
        was = standing(world, other)
        told = next(world.module.clues[k].text for k in reversed(s.characters[cid].clues) if k in theirs.knows)
        actions.remember(world, cid, pid, f"{me} told you this about {_name(world, other)}, in return for something: {told}")
        _mark(world, cid, pid, bought=other)
        suspicion.shown(world, cid, theirs.knows, [pid])
        suspicion.take_up(world, pid, f"sold:{other}", other, 2, f"I have heard about {theirs.matter}. I'd like to know what else {_name(world, other)} has kept quiet.")
        _mark(world, cid, other, secret="out")  # it can be spent once: from here it goes round
        broke = was in ("quiet", "held")
        world.commit(Event(type="word_out", character=cid, data={"holders": [pid], "about": [other], "wrong": "broke" if broke else "told",
            "text": f"{me} told {name} about {theirs.matter}" + (f", after giving {_name(world, other)} their word to keep quiet." if broke else ".")}))
        notices = [*([line] if line else []), f"You tell {name} about {theirs.matter}. It may get back to {_name(world, other)}."]
        return True, notices, ""
    against = min(4, max(0, suspicion.score(world, pid, of))) if of else 0
    good, line = _bid(world, cid, pid, want, against - fond, put)
    if good:
        return True, [line] if line else [], ""
    price, theirs_to_say = _price(world, cid, pid, want)
    return False, [line, price], f"to do that for nothing. You say {theirs_to_say}"


def _bid(world: World, cid: str, pid: str, want: str, value: int, put: int) -> tuple[bool, str]:
    """Is it enough? What falls short can still be talked over, once: asking again in other words throws no new dice."""
    if value >= COST:
        return True, ""
    good, line = _roll(world, cid, pid, f"bid:{want}", {
        "what they think of you": world.state.regard_of(pid, cid), "they suspect you": suspicion.wary(world, pid, cid),
        "how you put it": put, "what you offer is not enough": value - COST}, sway.BELIEVES)
    return good, f"{line} {'agrees' if good else 'will not'}."


def strike(world: World, cid: str, pid: str, give: str, want: str, put: int = 0) -> tuple[list[str], str, str]:
    """(what the game says, what they say in the town's words, what a model is to show of how they take it)."""
    if settled(world):
        return ["It has been settled. There is nothing left to bargain over."], "", ""
    if pid not in _here(world, cid):
        return ["They are not here."], "", ""
    offer = next((o for o in offers(world, cid, pid) if o["id"] == give), None)
    asked = next((w for w in wants(world, cid, pid) if w["id"] == want), None)
    if not offer or not asked:
        return ["That is not something you can offer them, or ask of them, now."], "", ""
    name, of, listening = _name(world, pid), want.partition(":")[2], [p for p in _here(world, cid) if p != pid]
    if give == DO:  # taken at their price: nothing is told until it is done, and `due` sees to it then
        _mark(world, cid, pid, deal=want, taken=True)
        title, theirs = price(world, cid, pid), price(world, cid, pid, told=True)
        actions.wait(world, cid, 1)
        return [f"It is agreed. {name} will keep their side when this is done: {title}"], "", \
            f"that it is a deal: you will do as they ask once this is done, and not before, so you tell them nothing of it yet: {theirs}"
    if listening and give not in (ASK, FAVOUR):  # a secret is not one with other people standing there
        return [f"{', '.join(_name(world, p) for p in listening)} would hear. Get {name} alone first: ask them to come somewhere with you, or find them by themselves."], "", ""
    if of and world.module.people[pid].feels.get(of, 0) >= 3 and give != THREAT:
        return [f"{name} will not give you {_name(world, of)}, whatever you offer."], "", f"that nothing would make you name {_name(world, of)}"
    agreed, notices, refusing = _paid(world, cid, pid, give, want, put)
    actions.wait(world, cid, 3)
    if not agreed:
        return notices, "", f"that you refuse {refusing}"
    more, said, show = _give(world, cid, pid, want, give)
    return [*notices, *more], said, show


def _give(world: World, cid: str, pid: str, want: str, give: str) -> tuple[list[str], str, str]:
    """They do what was asked of them: what the game says, what they say in the town's words, what a model is to show."""
    name, of, key, notices = _name(world, pid), want.partition(":")[2], trade(world, cid, pid), []
    under = " You do it because you have been threatened, and it shows." if give == THREAT else ""
    if of:
        world.commit(Event(type="pledged", character=cid, data={"person": pid, "of": of, "how": give.partition(":")[0]}))
        n = len(promised(world).get(of, []))
        notices.append(f"{name} will name {_name(world, of)} when names are asked for. That is {n} promised against {_name(world, of)}"
                       + (f", and {world.module.decides} are needed to settle it." if world.module.decides else "."))
        actions.remember(world, cid, pid, f"You have given {world.state.characters[cid].name} your word that you will name {_name(world, of)}.")
        return notices, "", f"that you give your word to name {_name(world, of)} when everybody is asked. You say it as a promise and put no condition on it.{under}"
    clue = world.module.trades[key].tells
    said = world.module.clues[clue].say or world.module.clues[clue].text
    actions.remember(world, cid, pid, f"You told {world.state.characters[cid].name} what you had been keeping to yourself: {said}")
    return [*notices, actions.learn(world, cid, clue)], said, ""


# ---- settling it with promised votes

def can_force(world: World, cid: str) -> list[dict]:
    """Who could be decided against here and now, by those in the room who have promised it."""
    need, here = world.module.decides, _here(world, cid)
    if not need or settled(world):
        return []
    return [{"id": of, "name": _name(world, of)} for of, who in promised(world).items()
            if len([p for p in who if p in here]) >= need and _outcome(world, here, of)]


def _outcome(world: World, here: list[str], of: str):
    for case in world.module.cases:
        if case.who == of and actions.stake_state(world, case.stake) == world.module.stakes[case.stake].initial:
            for way in accuse._outcomes(world, case):
                if set(way.present) <= set(here):
                    return case, way
    return None


def force(world: World, cid: str, of: str) -> tuple[list[str], str]:
    """Those who promised put up their hands, and it is decided, whether or not it is so."""
    here = _here(world, cid)
    if of not in [x["id"] for x in can_force(world, cid)]:
        n, need = len([p for p in promised(world).get(of, []) if p in here]), world.module.decides
        if n < need or not need:
            return [f"Not enough people here have promised to name {_name(world, of)}: {n} of the {need} it takes."], ""
        able = sorted({_name(world, p) for c in world.module.cases if c.who == of for w in accuse._outcomes(world, c) for p in w.present})
        return [f"{' and '.join(able)} would have to be here."], ""
    case, way = _outcome(world, here, of)
    if f"force:{of}" not in world.state.warned_of:
        world.commit(Event(type="cautioned", character=cid, data={"item": f"force:{of}", "step": {"action": "force", "target": of, "words": "yes"}}))
        return [f"Nothing has to be proved, and it cannot be taken back. If you are wrong about {_name(world, of)}, you will have to live with it. Go ahead? (y/n)"], ""
    hands, lost = [], []
    for p in [p for p in promised(world)[of] if p in here]:
        shaky = world.state.pledges[p]["how"] == THREAT and sway._dice(f"{world.state.seed}:{p}:{of}:holds") <= SHAKY
        (lost if shaky else hands).append(p)
    if lost:
        world.commit(Event(type="unpledged", character=cid, data={"people": lost}))
    if len(hands) < world.module.decides:
        me = world.state.characters[cid].name
        for p in here:
            suspicion.take_up(world, p, f"forced:{of}", suspicion.PLAYER, 2, f"{me} tried to have {_name(world, of)} thrown out, and had threatened people into it.")
        return [f"{' and '.join(_name(world, p) for p in lost)} will not do it, and says that you threatened them.",
                f"That leaves {len(hands)} against {_name(world, of)}. It is not enough, and everybody has heard."], ""
    world.commit(Event(type="changed", character=cid, data={"stake": case.stake, "to": way.to, "news": way.news, "gone": way.gone, "shut_in": way.shut_in}))
    for p in here:
        world.commit(Event(type="remembered", character=cid, data={"person": p, "weighty": True, "text":
                     f"{world.state.characters[cid].name} had it put to a show of hands, and it was decided against {_name(world, of)}. {way.news}"}))
    return [f"You ask for it to be settled now, by a show of hands. Against {_name(world, of)}: you, {', '.join(_name(world, p) for p in hands)}."], way.done


# ---- what can be seen, and what is typed

def notice(world: World, cid: str) -> list[str]:
    """That somebody here has something they are not saying. Said once, for one person at a time."""
    if settled(world) or world.state.running:
        return []
    for pid in _here(world, cid):
        key = trade(world, cid, pid)
        if key and key not in world.state.hinted and len(_here(world, cid)) == 1:
            world.commit(Event(type="hinted", character=cid, data={"trade": key}))
            return [world.module.trades[key].hint, f"{_name(world, pid)} knows something and is not saying it. Use Bargain to get it out of them."]
    return []


def journal(world: World, cid: str) -> list[tuple[str, str]]:
    """(person, line) for what stands between them and the player."""
    lines = []
    for pid, had in world.state.leverage.items():
        spec, mine = world.module.secrets.get(pid), []
        if had.get("owed"):
            mine.append("Owes you a favour.")
        if (want := had.get("deal")) and (n := need(world, pid)):
            mine.append(f"A bargain: {n.title} In return: "
                        + (f"a vote against {_name(world, want.partition(':')[2])}." if want.startswith(VOTE) else "what they know."))
        if spec and had.get("secret") in ("quiet", "held", "out"):
            mine.append({"quiet": f"You promised to keep quiet about {spec.matter}.", "held": f"You are holding {spec.matter} over them.",
                         "out": f"It is known now: {spec.matter}."}[had["secret"]])
        if mine:
            lines.append((pid, " ".join(mine)))
    if not settled(world):
        lines += [(pid, f"Has promised to name {_name(world, p['of'])}." + (" You got it by a threat, so it may not hold." if p["how"] == THREAT else ""))
                  for pid, p in world.state.pledges.items()]
    return lines


def on_their_mind(world: World, cid: str, pid: str) -> str:
    """For a person's own instructions: what is between them and the player, and what they are keeping back."""
    if not on(world) or settled(world):
        return ""
    me, spec, had, lines = world.state.characters[cid].name, world.module.secrets.get(pid), world.state.leverage.get(pid, {}), []
    if had.get("owed"):
        lines.append(f"You owe {me} a favour, and you know it.")
    if spec and had.get("secret") == "quiet":
        lines.append(f"{me} knows about {spec.matter} and has promised you to keep it quiet. You are grateful, and you trust them with it.")
    if spec and had.get("secret") == "held":
        lines.append(f"{me} is holding {spec.matter} over you. You resent it.")
    if p := world.state.pledges.get(pid):
        lines.append(f"You have promised {me} that you will name {_name(world, p['of'])} when names are asked for.")
    if trade(world, cid, pid):
        lines.append("There is something you have noticed about somebody here that you are keeping to yourself. You do not say what it is or whom it is about in "
                     "ordinary talk. Asked, you say that you would want something for it: a favour, or something worth knowing.")
    return "".join(f"\n\n{x}" for x in lines)


LINE = re.compile(r"(?i)^\s*bargain with (?P<who>[^:]{2,40}?): offer: (?P<give>.+?); for: (?P<want>.+?)(?: \u2014 (?P<words>.+))?\s*$")
FORCE = re.compile(r"(?i)^\s*(?:settle it (?:now )?against|call (?:a|the) vote (?:on|against)) (?P<who>.+?)[.!]*\s*$")
BLACKMAIL = re.compile(r"(?i)^\s*(?:i )?(?:blackmail|bargain with|threaten to expose) (?P<who>[\w' ]{2,40}?)[.!]*\s*$")


def typed(world: World, cid: str, text: str) -> dict | str | None:
    """The line the page writes, given back by undo; a call for a vote; or what to say to somebody who types the bare word."""
    if not on(world):
        return None
    of = lambda said, among: next((p for p in among if any(f" {actions.norm(n)} " in f" {actions.norm(said)} " for n in  # noqa: E731
                                                          (_name(world, p), *_name(world, p).split(), *world.module.people[p].aliases))), "")
    if (m := LINE.match(text)) and (pid := of(m["who"], _here(world, cid))):
        pick = lambda said, among: next((x["id"] for x in among if x["name"].lower() == said.strip().lower()), "")  # noqa: E731
        return {"action": "bargain", "target": pid, "give": pick(m["give"], offers(world, cid, pid)), "want": pick(m["want"], wants(world, cid, pid)),
                **({"words": m["words"]} if m["words"] else {})}
    if (m := FORCE.match(text)) and (pid := of(m["who"], world.module.people)):
        return {"action": "force", "target": pid}
    if BLACKMAIL.match(text):
        return "Choose Bargain, and pick what you offer and what you want for it."
    return None


# worth asking a model whether a bargain is meant: it decides nothing by itself
OFFERING = re.compile(r"(?i)\b(?:in (?:exchange|return)|trade|deal|bargain|swap|blackmail\w*|if (?:you|i)\b.*\b(?:i'?ll|i will|i won'?t|i can|you'?ll|tell|vote|help|quiet)|"
                      r"or (?:else )?i(?:'ll| will| might)|i(?:'ll| will| can) (?:keep|owe|make it worth)|i won'?t (?:tell|say)|(?:you|i) owe (?:me|you)|keep (?:quiet|your secret|it (?:quiet|between us))|"
                      r"between (?:us|you and me)|(?:vote|side) (?:against|with)|name (?:him|her|them)|what (?:do|would) you want for|(?:what|how much) (?:would|will|'?ll) it (?:take|cost)|"
                      r"what(?:'s| is) it worth|your price|(?:not|aren'?t) (?:telling|saying)|what (?:do you know|are you (?:hiding|keeping)|have you (?:seen|noticed|heard))|"
                      r"(?:nobody|no one|everybody|everyone) (?:else )?(?:has to|needs? to|will|'?ll|finds? out|hears?|knows?|gets? to)|what you'?(?:ve| have)? ?(?:seen|noticed|know))\b")
TELLING = re.compile(r"(?i)\b(?:about|something|news|secrets?|know|tell|gossip|word)\b")
TO_THEM = re.compile(r"(?i)\b(?:i|i'?ll|i'?m|me|my|we|you|your|you'?ll|deal|fine|okay|ok|yes|no)\b")
READ = """In a story, the player speaks to {name}. Is the player striking a bargain: offering something, threatening, calling in a \
favour or asking for a price, to get something from {name}?

What was said just before:
{before}

The player says: "{said}"

What the player has to offer or threaten with:
{offers}
What the player could want of {name}:
{wants}

- offer: the number of what they offer or threaten with, or 0 if it is nothing on the list. "Do it, or people find out" is the \
threat, whoever would be told, and not the promise to keep quiet. News about somebody on the list is the offer to tell about them, even \
if the player does not say yet what it is
- want: the number of what they want, or 0 if they do not say and it is not plain from what was said just before
- Saying yes to what {name} asked for, or promising to do it, is the offer to do what they asked for
- else: a thing or a piece of work they offer that is not on the list, in a few words, or "". Not a vague promise of a favour
- put: how well it is put to {name}: 2 clever or touching, with a reason that matters to {name}; 1 decent and friendly; 0 plain; -1 clumsy; -2 insulting
- bargain: false if it is ordinary talk or only a question about something else
Reply with those five filled in, as JSON, like this: {{"bargain": true, "offer": 2, "want": 1, "else": "", "put": 0}}"""
READ_SCHEMA = {"type": "object", "properties": {"bargain": {"type": "boolean"}, "offer": {"type": "integer"}, "want": {"type": "integer"},
                                                "else": {"type": "string"}, "put": {"type": "integer"}},
               "required": ["bargain", "offer", "want", "else", "put"]}


COMING = re.compile(r"(?i)\b(?:come|walk|step|go)(?: (?:over|out|outside|away|along|somewhere))? with me\b")


def offering(world: World, cid: str, text: str) -> str:
    """Whom a line that may be a bargain is said to, or ""."""
    if not on(world) or settled(world) or world.state.running:
        return ""
    here = [p for p in _here(world, cid) if wants(world, cid, p)]
    m = re.match(r"(?i)^\s*say to ([^:]{2,40}):", text)
    start = f" {actions.norm(m[1] if m else ' '.join(text.split()[:3]))} "
    called = [p for p in here if any(f" {actions.norm(n)} " in start for n in (*_name(world, p).split(), *world.module.people[p].aliases))]
    partner = world.state.characters[cid].talking_to
    pid = called[0] if called else partner if partner in here else here[0] if len(here) == 1 else ""
    if not pid or OFFERING.search(text):
        return pid
    if COMING.search(text):  # asking somebody to come away is not a bargain, whatever it is about
        return ""
    if not called and not m and not TO_THEM.search(text):  # "go to the storeroom" is something to do, and not an answer
        return ""
    if world.state.leverage.get(pid, {}).get("deal"):  # they have named a price: what is said next may be an answer
        return pid
    said = set(actions.norm(text).split())
    hidden = {x for p, s in world.module.secrets.items() if known(world, cid, p) for x in actions.norm(s.matter).split()} - overrides.SMALL
    return pid if said & hidden else ""


async def read(world: World, cid: str, pid: str, said: str, judge: LLMClient) -> dict | None:
    """The bargain in the player's own words, or None if it is not one."""
    from . import writer  # it builds on what is here
    said = re.sub(r"(?i)^\s*say(?: to [^:]{2,40})?:\s*", "", said)
    mine, asked = offers(world, cid, pid), wants(world, cid, pid)
    listed = lambda xs: "\n".join(f"{i}. {x['name']}" for i, x in enumerate(xs, 1)) or "nothing"  # noqa: E731
    prompt = READ.format(name=_name(world, pid), said=said, offers=listed(mine[1:]), wants=listed(asked),
                         before="\n".join(writer.thread(world, cid, pid)[-4:]) or "nothing")
    got = None
    for _ in range(2):  # a small model now and then hands the form back unfilled: it is asked once more, and no further
        try:
            got = (await judge.complete(prompt, schema=READ_SCHEMA, max_tokens=120)).parsed
            n, w = int(got["offer"]), int(got["want"])
            break
        except Exception:
            got = None
    if not got:
        return None
    if not got.get("bargain"):
        return None
    give, other = mine[n]["id"] if 0 < n < len(mine) else ASK, str(got.get("else") or "")[:80]
    if give == ASK and TELLING.search(other):  # "something about Cormac", when they have something about Cormac
        about = set(actions.norm(other).split())
        give = next((o["id"] for o in mine if o["id"].startswith(f"{SELL}:")
                     and about & set(actions.norm(_name(world, o["id"].partition(":")[2])).split())), ASK)
    if give.startswith(f"{SELL}:") and not overrides.brings_up(f"{said} {other}", _name(world, about := give.partition(":")[2]),
                                                               world.module.secrets[about].matter):
        give = ASK
    if give in (QUIET, THREAT) and not OFFERING.search(said) and not world.state.leverage.get(pid, {}).get("deal") and overrides.only_states_it(said):
        return None
    ids = [x["id"] for x in asked]
    usual = next((x for x in (world.state.leverage.get(pid, {}).get("deal"), TELL) if x in ids), "")  # what was being bargained for already, or what they know
    if not 0 < w <= len(ids) and not usual:  # they have nothing more to tell: it is talk, and they answer it as talk
        return None
    return {"action": "bargain", "target": pid, "give": give, "want": ids[w - 1] if 0 < w <= len(ids) else usual,
            "else": "" if give != ASK or "favour" in other or "favor" in other else other, "put": max(-2, min(2, int(got.get("put") or 0))), "words": said}


async def told(world: World, cid: str, chosen: dict, model: LLMClient, judge: LLMClient | None = None):
    """The whole moment, as events for the page."""
    from . import writer  # it builds on what is here
    pid = str(chosen.get("target") or "")
    if chosen["action"] == "force":
        notices, done = force(world, cid, pid) if pid in world.module.people else (["Say who."], "")
        for n in notices:
            yield {"notice": n}
        if done:
            yield {"t": done}
        return
    if pid not in world.module.people:
        yield {"notice": "They are not here."}
        return
    words = " ".join(str(chosen.get("words") or "").split())[:400]
    if words and judge is not None and "put" not in chosen and pid in _here(world, cid):  # typed under Bargain: what was picked stands
        got = await read(world, cid, pid, words, judge) or {}
        chosen = {**got, **{k: v for k, v in chosen.items() if v}}
    give, want = str(chosen.get("give") or (ASK if words else "")), str(chosen.get("want") or "")
    if words and not want:
        yield {"notice": f"Say what you want of {_name(world, pid)}: what they know, or their vote against somebody." if trade(world, cid, pid)
               else f"{_name(world, pid)} has nothing more to tell you now. You could ask for their vote against somebody."}
        return
    label = lambda i, among: next((x["name"] for x in among if x["id"] == i), "")  # noqa: E731
    offer, asked = label(give, offers(world, cid, pid)), label(want, wants(world, cid, pid))
    notices, said, show = strike(world, cid, pid, give, want, int(chosen.get("put") or 0))
    if (key := trade(world, cid, pid)) and key not in world.state.hinted:  # the player knows already, or would not be asking
        world.commit(Event(type="hinted", character=cid, data={"trade": key}))
    name = _name(world, pid)
    if other := chosen.get("else"):
        notices.insert(0, f"What you offer is no use to {name}: {other}.")
    for n in notices[:-1] if said else notices:
        yield {"notice": n}
    if said:  # heard first, and then written down
        yield {"t": f'{name}: "{said}"\n\n'}
        yield {"notice": notices[-1]}
    if not show:
        return
    text = f"say to {name}: {words}" if words else f"You bargain with {name}. You offer: {offer}. You want: {asked}."
    try:
        manner, lines = await writer.voice_result(world, cid, pid, writer.brief(world, cid, text, [], [], pid, [f"shows this outcome: {show}"]), model)
    except Exception:  # the game has said what came of it: only how they sound is lost
        return
    if manner:
        yield {"t": manner + "\n\n"}
    if line := lines.get(pid):
        actions.remember(world, cid, pid, f'You answered: "{line}"', f"({text})", line)
        yield {"t": f'{name}: "{line}"\n\n'}
