"""A thing that each of them has to do in turn, in the order the player picks (`Stage.rounds`, D-094). What each turn shows is settled by
the town; who goes, what to do about somebody who won't, and how long whoever has most to hide is left to think, is up to the player."""

import random
import re

from . import accuse, actions, suspicion
from .save import World
from .world import Event

DONE = ("did", "coaxed", "forced")
PICKS = re.compile(r"(?i)\b(?:next|first|go|goes|turn|test|try|pick|choose|start|mask|step up|you're up)\b")
OFFERS = re.compile(r"(?i)\b(?:what about|how about|why (?:don't|doesn't|not)|(?:will|would|can|could) you (?:please )?(?:go|put|wear|try|do|be)|next|your turn|go first)\b")
GOES_ON = re.compile(r"(?i)\b(?:next|go on|go ahead|start|begin|get on with it|let's (?:go|do|see|get)|hurry up|anyone|anybody|somebody|someone|whoever|you (?:pick|choose|decide)|"
                     r"(?:put|get) (?:\w+ ){0,3}(?:mask|masks|on)|do (?:it|the test))\b")
NOT = re.compile(r"(?i)\b(?:not|don't|doesn't|isn't|wasn't|never|didn't|if)\b")
FORCES = re.compile(r"(?i)\b(?:force|hold (?:him|her|them) down|grab|make (?:him|her|them|you)|put it on (?:him|her|them|you)|pin|no choice|or else|we'll (?:do it for you|make you)|"
                    r"hold (?:him|her|them)|drag|do it anyway|strap)\b")
EXCUSES = re.compile(r"(?i)\b(?:leave (?:him|her|them|you)|let (?:him|her|them|you) (?:off|be|go|sit)|never ?mind|skip|(?:he|she|they|you) (?:doesn't|don't) have to|move on|"
                     r"(?:some(?:one|body)|any(?:one|body)) else|come back to|later|sit (?:it|this) out|that's (?:fine|ok|okay)|all right then|fine then)\b")


def _stage(world: World, cid: str):
    run = actions.attending(world, cid)
    return world.module.happenings[run["id"]].stages[run["stage"]] if run else None


def went(world: World) -> dict[str, str]:
    return world.state.rounds.get((world.state.running or {}).get("key", ""), {})


def _shows_up(world: World) -> str:
    """Whose turn ends it: the one that a later stage is written for."""
    h = world.module.happenings[world.state.running["id"]]
    return next((st.puts.who for st in h.stages if st.puts and actions.holds(world, st.when)), "")


def left(world: World, cid: str) -> list[str]:
    """Who has still to go, while the scene waits for it; [] when it does not."""
    stage = _stage(world, cid)
    if not stage or not stage.rounds or accuse.decided(world) or world.state.ending is not None:
        return []
    had, it = went(world), _shows_up(world)
    if had.get(it) in DONE:
        return []
    here = set(world.state.people_at(world.state.characters[cid].place))
    return [p for p in stage.rounds.does if p in here and had.get(p) not in DONE]


def balking(world: World, cid: str) -> str:
    return next((p for p in left(world, cid) if went(world).get(p) == "balked"), "")


def _balks(world: World, cid: str) -> str:
    """The one of them who will not, this time. Never whoever it would show up: they have thought of that."""
    r, it = _stage(world, cid).rounds, _shows_up(world)
    able = [p for p in r.balks if p != it and p not in world.state.gone]
    return random.Random(f"{world.state.seed}:{world.state.running['key']}:balks").choice(able) if able else ""


def _first(world: World, p: str) -> str:
    return world.state.things[p].name.split()[0]


def _list(names: list[str], word: str = "or") -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _been(world: World, cid: str) -> list[str]:
    done = [_first(world, p) for p, how in went(world).items() if how in DONE]
    return [f"{_list(done, 'and')} {'has' if len(done) == 1 else 'have'} {_stage(world, cid).rounds.done}."] if done else []


def seen(world: World, cid: str) -> str:
    """How far it has got, for a player who looks round."""
    return " ".join([*_been(world, cid), *(e["notice"] for e in what_next(world, cid))])


def standing(world: World, cid: str) -> str:
    """How far it has got, for whoever writes what people say."""
    if not (to_go := left(world, cid)):
        return ""
    had, r = went(world), _stage(world, cid).rounds
    out = _been(world, cid)
    out.append(f"Still to go: {', '.join(_first(world, p) for p in to_go)}. {world.state.characters[cid].name} is picking who goes next.")
    if p := balking(world, cid):
        out.append(f"{_first(world, p)} has just refused, and this is why: {r.balks[p]}")
    out += [f"{_first(world, p)} refused, was let off, and is sitting by the wall. Nobody trusts them." for p, how in had.items() if how == "excused"]
    return " ".join(out)


def what_next(world: World, cid: str) -> list[dict]:
    if p := balking(world, cid):
        return [{"notice": f"{_first(world, p)} won't. You can talk them round, make them do it, or leave them and pick somebody else."}]
    if to_go := left(world, cid):
        return [{"notice": f"Who goes next: {_list([_first(world, p) for p in to_go])}?"}]
    return []


def _mark(world: World, cid: str, who: str, how: str) -> None:
    world.commit(Event(type="took_turn", character=cid, data={"key": world.state.running["key"], "who": who, "how": how}))


def _say(world: World, text: str) -> dict:
    text = actions.by_name(world, text)
    actions.record(world, text)
    return {"t": text + "\n\n"}


def _turn(world: World, cid: str, who: str) -> list[dict]:
    """They go, or will not. When it is the turn of the one it shows up, the scene goes on to say so."""
    r = _stage(world, cid).rounds
    if who == _shows_up(world):
        _mark(world, cid, who, "did")
        return []
    if who == _balks(world, cid):
        again = went(world).get(who) == "excused"
        _mark(world, cid, who, "balked")
        return [_say(world, f"{_first(world, who)} still won't." if again else r.balks[who]), *what_next(world, cid)]
    _mark(world, cid, who, "did")
    return [_say(world, r.does[who]), *_after(world, cid)]


def _after(world: World, cid: str) -> list[dict]:
    """The one with something to hide does not wait to be the last."""
    r, it = _stage(world, cid).rounds, _shows_up(world)
    if left(world, cid) == [it] and it in r.cornered:
        key = r.cornered[it]
        world.commit(Event(type="attacked", character=cid, data={"key": key}))
        return [_say(world, world.module.attacks[key].comes), {"notice": "It has hold of you. What do you do?"}]
    return what_next(world, cid)


def _named(world: World, text: str) -> list[str]:
    said = f" {actions.norm(text)} "
    at = {p: said.find(f" {actions.norm(_first(world, p))} ") for p in world.module.people}
    return sorted((p for p, i in at.items() if i >= 0), key=at.get)


def take(world: World, cid: str, text: str, direct: dict | None) -> list[dict] | None:
    """What a line does while they are taking turns, or None if it is only talk."""
    to_go = left(world, cid)
    if not to_go or world.state.attack:
        return None
    waits = bool(direct and direct.get("action") == "wait") or not direct and re.match(r"(?i)\W*wait\W*$", text)
    if direct and not waits:
        return None
    r, held = _stage(world, cid).rounds, balking(world, cid)
    told = re.match(r"(?i)\s*(?:say|tell|ask)(?: to)? ([^:]{2,40}):", text)
    words = re.sub(r"(?i)^\s*say(?: to [^:]{2,40})?:\s*", "", text).strip()
    named, asked, sure = _named(world, words), "?" in words, not NOT.search(re.sub(r"(?i)\bwhy (?:don't|doesn't|not)\b", "", words))
    if not named and told and (OFFERS.search(words) or re.search(r"(?i)\byou\b|^\W*(?:put|go|wear)\b", words)):
        named = _named(world, told[1])  # "say to Bea: you're next"
    who = next((p for p in named if p in to_go), named[0] if named else "")
    offered = OFFERS.search(words) and (PICKS.search(words) or not re.search(r"(?i)\bwhy\b", words))
    picked = who in to_go and sure and (offered if asked else PICKS.search(words) or len(words.split()) == 1)
    let_off = [p for p in to_go if went(world).get(p) == "excused"]
    if not held and not picked and let_off and (who in let_off or not who and FORCES.search(words)):
        held = who or let_off[0]  # they have another go at somebody who was let off
    pleads = asked and re.search(r"(?i)\b(?:please|for (?:me|us)|(?:can|will|could|would) you (?:just )?(?:do|put|wear|try))\b", words)
    said = f'{world.state.characters[cid].name} said or did, for all to see: "{text}"'

    def heard():
        if text and not waits:
            world.commit(Event(type="scene", data={"text": " ".join(said.split())}))
        actions.wait(world, cid, 2)

    if held:
        if picked and who != held:
            heard()
            return [*_let_off(world, cid, held), *_turn(world, cid, who)]
        if waits or FORCES.search(words):
            heard()
            _mark(world, cid, held, "forced")
            if not waits:
                world.commit(Event(type="regarded", character=cid, data={"person": held, "delta": -2}))
            return [_say(world, r.forced[held]), *_after(world, cid)]
        if EXCUSES.search(words) and not asked:
            heard()
            return [*_let_off(world, cid, held), *what_next(world, cid)]
        if asked and not pleads or len(words.split()) < 3 or who and who != held:
            return None
        heard()
        roll = actions.attempt(world, cid, f"talk {_first(world, held)} round", r.ability, r.skill, r.difficulty)
        from .verbs import roll_line  # it builds on this
        out = [{"notice": roll_line(roll)}]
        if roll["tier"] in actions.rules.TIERS[2:]:
            _mark(world, cid, held, "coaxed")
            return [*out, _say(world, f"{r.coaxed[held]} {r.does[held]}"), *_after(world, cid)]
        return [*out, _say(world, r.unmoved[held]), *what_next(world, cid)]
    if picked:
        heard()
        return _turn(world, cid, who)
    if who and who not in to_go and not asked and sure and PICKS.search(words) and went(world).get(who) in DONE:
        return [{"notice": f"{_first(world, who)} has done it already."}, *what_next(world, cid)]
    if waits or not who and not asked and sure and GOES_ON.search(words):  # left to the rest of them
        heard()
        fresh = [p for p in to_go if went(world).get(p) != "excused"] or to_go
        who = random.Random(f"{world.state.seed}:{len(went(world))}:goes").choice(fresh)
        return [_say(world, r.chosen.replace("{who}", _first(world, who))), *_turn(world, cid, who)]
    return None


def _let_off(world: World, cid: str, who: str) -> list[dict]:
    r = _stage(world, cid).rounds
    _mark(world, cid, who, "excused")
    for p in actions.observe(world, cid).people:
        suspicion.take_up(world, p.id, f"balked:{who}", who, 3, r.balked_reason.replace("{who}", _first(world, who)))
    return [_say(world, r.excused[who])]


def caught(world: World, cid: str, key: str) -> list[dict]:
    """The one who came at the player in front of everybody has settled it."""
    run = world.state.running
    h = world.module.happenings[run["id"]] if run else None
    stage = h.stages[run["stage"]] if h else None
    if not stage or not stage.rounds or key not in stage.rounds.cornered.values():
        return []
    put = next(st.puts for st in h.stages if st.puts and st.puts.who == world.module.attacks[key].who)
    case = accuse._case(world, put.charge, put.who)
    outcome = accuse._outcomes(world, case)[0]
    world.commit(Event(type="changed", character=cid, data={"stake": case.stake, "to": outcome.to, "news": outcome.news,
                                                               "gone": outcome.gone, "shut_in": outcome.shut_in}))
    notices, _, _ = actions.unfold(world, cid)
    return [{"notice": n} for n in notices]
