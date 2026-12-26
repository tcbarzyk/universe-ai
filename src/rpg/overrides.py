"""Every place where code overrules or adjusts what the reader made of a line.

Each one is here because the model cannot be relied on for it, or because it guards the player against something they
did not ask for. Each needs test lines it changes and lines it leaves alone. Before adding one, try giving the reader
the fact it is missing; before keeping one, check against the real model that it is still needed.
"""

from __future__ import annotations

import re

from . import actions, deeds as wrongs, needs, phones, use_on
from .save import World

# what anyone has about them: never a thing in its own right
BODY = {"hand", "hands", "fist", "fists", "boot", "boots", "foot", "feet", "finger", "fingers", "shoulder", "body",
        "my", "your", "their", "own", "bare", "and"}
DOUSING = re.compile(r"(?i)\b(put\w* (?:it |the fire )?out|out|stamp\w*|smother\w*|douse\w*|extinguish\w*|snuff\w*|beat\w*|quench\w*|pour\w*)\b")
KINDLE = re.compile(r"(?i)\b(light|lit|kindle|fire|flame|burn\w*|ignite|torch|spark|alight|ablaze)\b")


def openings(world: World, cid: str) -> dict[str, list[str]]:
    """For each way out of here, what the way itself is called: the opening, the steps, the hole."""
    here = world.state.characters[cid].place
    exits = {e.id for e in actions.observe(world, cid).exits}
    out = {}
    for path in world.module.paths:
        if here in path.between and path.aliases:
            there = path.between[1] if path.between[0] == here else path.between[0]
            if there in exits:
                out[there] = path.aliases
    return out


ANNOUNCED = re.compile(r"(?i)\bI(?:'m| am)\s+(?:now\s+|just\s+)?\w+ing\b")


def called(opening: str, people: list):
    """Who is called by name: the words before the comma must BE the name, not a phrase that happens to hold it."""
    said = actions.norm(re.sub(r"(?i)^(?:(?:hey|oi|so|well|and|but|now|listen|right|ok|okay|alright)[,]?\s+)+", "", opening.strip()))
    for p in people:
        names = [actions.norm(n) for n in (p.name, *p.aliases)]
        if said and (said in names or set(said.split()) <= set(names[0].split())):
            return p
    return None


# off somewhere now, and not once something else has happened
OFF_NOW = re.compile(r"(?i)\b(?:I(?:'ll| will|'m going to| am going to)|let me)\s+(?:just\s+|now\s+)?(?:go|head|walk|run|take a look|have a look|look in)\b"
                     r"|\bI(?:'m| am)\s+(?:now\s+|just\s+)?(?:going|heading|off|leaving)\b")
NOT_YET = re.compile(r"(?i)\b(?:after|once|when|later|before|first|if|until|unless|tomorrow|tonight|soon|with me|with you)\b|\?")


# what comes after a name when the name is being spoken to: "wren take this to her", but not "wren says you won't"
ASKED = (r"(?:go|take|get|fetch|bring|give|tell|ask|come|open|unlock|put|climb|carry|follow|show|wait|pick|help|stop|"
         r"look|listen|leave|find|search|check|hook|pull|push|move|read|meet|please|pls|can (?:u|you)|could (?:u|you)|"
         r"will (?:u|you)|would (?:u|you)|are (?:u|you)|do (?:u|you)|did (?:u|you)|have (?:u|you)|what|whats|where|"
         r"wheres|why|how|u|you)")
BARE = re.compile(rf"(?i)\s*(?:(?:hey|oi|ok|okay|so|and|now)[, ]+)?([a-z']+(?: [a-z']+)??)(?:\s+mate)?(?:\s*[.!,]\s*|\s+(?={ASKED}\b))")


def addressed(world: World, cid: str, text: str) -> str:
    """The name of someone here whom the words open by calling on ("Name, ..." or "say to Name: ...")."""
    opening = re.match(r"(?i)\s*(?:say to |tell )?([\w' ]{2,30}?)\s*[,:]", text)
    line = phones.on_line(world, cid)
    people = actions.observe(world, cid).people + ([line] if line else [])
    who = opening and called(opening[1], people)
    if not who and (bare := BARE.match(text)):
        who = called(bare[1], people)
    return who.name if who else ""


FOLLOWING = re.compile(r"(?i)^\s*(?:i )?(?:follow|go after|run after)\s+(?:after )?([\w' ]{2,30}?)\s*[.!]*\s*$")


def _following(world: World, text: str, steps: list[dict]) -> list[dict]:
    """"Follow Barnaby" is said of someone who has just left, which the reader takes for talking to nobody."""
    if not (m := FOLLOWING.match(text)):
        return steps
    known = [actions.Thing(i, e.name, "", tuple(e.aliases)) for i, e in world.state.things.items() if e.kind == "person"]
    who = called(m[1], known)
    return [{"action": "follow", "target": who.name}] if who else steps


def _no_unasked_fire(steps: list[dict], text: str) -> list[dict]:
    """Nobody starts or stops a fire by accident."""
    return [{"action": "nothing", "target": s.get("target") or ""}
            if s.get("action") in ("light", "burn") and not KINDLE.search(text)
            or s.get("action") == "put_out" and not DOUSING.search(text) else s for s in steps]


def _only_blows_that_were_typed(steps: list[dict], text: str, people: list[actions.Thing] = []) -> list[dict]:
    """"Knock harder" and "move, or I'll move you" are not attacks, whatever they were read as. A very short line
    is taken as it was read only when it is aimed at somebody ("him again")."""
    instead = "talk" if wrongs.THREAT.search(text) else "attempt"
    out = []
    for s in steps:
        if s.get("action") == "hit":
            said = set(actions.norm(str(s.get("target") or "")).split())
            at_someone = not said or any(said & set(actions.norm(" ".join((p.name, *p.aliases))).split()) for p in people) \
                or said <= {"him", "her", "them"}
            meant = wrongs.means_harm(text) if at_someone else wrongs.BLOW.search(wrongs.THREAT.sub("", text))
            if not (meant or actions.norm(text) == "again"):
                s = {**s, "action": instead}
        out.append(s)
    return out


# going yourself, as against reaching, throwing or calling through: a line with none of these is left as it was read
GOING = re.compile(r"(?i)\b(climb|squeeze|crawl|slip|wriggle|clamber|scramble|duck|dive|jump|hop|step|walk|go|get|head|"
                   r"sneak|creep|vault|swing|myself|luck)\b")


def _by_way_of(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Getting through a named opening is going where it leads, when the reader took it for a feat."""
    if len(steps) != 1 or steps[0].get("action") not in ("attempt", "other") or steps[0].get("uses") or not GOING.search(text):
        return steps
    exits = {e.id: e.name for e in actions.observe(world, cid).exits}
    for there, names in openings(world, cid).items():
        called = "|".join(re.escape(actions.norm(n)) for n in names)
        if re.search(rf"\b(through|into)\b(?: \w+){{0,2}}? ({called})\b", actions.norm(text)):
            return [{"action": "move", "target": exits[there]}]
    return steps


HANDING = re.compile(r"(?i)(?:^|[,:]\s*)(?:and |now |so )?(?:(?:here(?:'s| is| are))|take|have|i(?:'ll| will)? give you)\b")
UNLESS = re.compile(r"(?i)\b(?:if|when|once|until|unless|before|after|won't|not)\b")
CONDITION = re.compile(r"(?i)\b(?:if|when|once|until|unless)\b|\?\s*[\"']?\s*$")


def _held_out(text: str, item: str) -> bool:
    """"Here is your cider", "take the jug": handing it over there and then, with no condition on it."""
    return any(HANDING.search(s) and not UNLESS.search(s) and set(actions.norm(s).split()) & set(actions.norm(item).split()) - {"of"}
               for s in re.split(r"(?<=[.!?])\s+", text))


def _swap(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Handing somebody the very thing they will trade for is making the trade. Asking, or offering on a
    condition, hands nothing over."""
    asked = any(s["action"] in ("give", "trade") for s in steps)
    if asked and CONDITION.search(text):
        said_to = addressed(world, cid, text) or next((str(s.get("to") or "") for s in steps if s.get("to")), "")
        return [{"action": "talk", "target": said_to or next(iter(p.name for p in actions.observe(world, cid).people), "")}]
    scene = actions.observe(world, cid)
    words = set(actions.norm(f"{text} " + " ".join(str(s.get("target") or "") for s in steps)).split())
    for person in scene.people:
        for offer in actions.open_offers(world, person.id):
            held = next((t for t in scene.carried if t.id == offer.wants), None)
            if not held:
                continue
            handed = _held_out(text, held.name)
            if handed or asked and words & set(actions.norm(held.name).split()) - {"of"}:
                return [{"action": "trade", "target": world.state.things[offer.item].name, "handed": handed}]
    return steps


def _to_whom(world: World, cid: str, steps: list[dict]) -> list[dict]:
    """Giving what somebody here wants gives it to them, unless somebody else is named: "to the animal", or to
    nobody, is to whoever wants it for the animal."""
    scene, out = actions.observe(world, cid), []
    for s in steps:
        if s.get("action") == "give":
            what, to = (set(actions.norm(str(s.get(k) or "")).split()) for k in ("target", "to"))
            for _, need in needs.open_needs(world):
                who = next((p for p in scene.people if p.id == need.who), None)
                item = next((t for t in scene.carried if world.state.parts.get(t.id, t.id) == need.gift), None)
                others = {w for p in scene.people if p.id != need.who for w in actions.norm(p.name).split()}
                if who and item and what & set(actions.norm(item.name).split()) and not to & others:
                    s = {**s, "to": who.name}
                    break
        out.append(s)
    return out


CONSUMING = re.compile(r"(?i)\b(eat|eats|drink|drinks|finish|swallow|devour|chew|sip|gulp|use (?:it |them |the .+ )?up)\b")
PUTTING_DOWN = re.compile(r"(?i)^\s*(?:put|set|lay|place)\s+(down\s+)?(?:the |my |a |an )?(.+?)"
                          r"(\s+down)?(\s+(?:on|onto) (?:the )?(?:ground|floor|earth))?\s*[.!]?\s*$")


def consumes(text: str) -> bool:
    """Only words about eating, drinking or finishing a thing can use it up."""
    return bool(CONSUMING.search(text))


def _put_down(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Put the rope down", "set down the lamp": letting go of something carried, with nowhere else named."""
    m = PUTTING_DOWN.match(text)
    if not m or not (m[1] or m[3] or m[4]):
        return steps
    said = actions.norm(m[2])
    for thing in actions.observe(world, cid).carried:
        if said in map(actions.norm, (thing.name, *thing.aliases)) or said == actions.norm(thing.name).split()[-1]:
            return [{"action": "drop", "target": thing.name}]
    return steps


def named_tool(tool: str, text: str) -> str:
    """A tool is only used if the player named it: choosing one for them would be solving it for them."""
    words = set(actions.norm(tool).split()) - BODY - {"the", "a", "an", "of"}
    said = set(actions.norm(text).split())
    return tool if words & (said | {w.rstrip("s") for w in said}) else ""


def _tells(deed: str, name: str) -> bool:
    """Is this deed done by saying something to this person: "tell Ned that ...", "show Ned that ..."?"""
    return bool(re.match(rf"(?:tell|show) {re.escape(actions.norm(name))}\b", actions.norm(deed)))


def _called_by_name(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A line that opens with somebody's name is said to them, whatever it tells them."""
    if not (said_to := addressed(world, cid, text)):
        return steps
    if any(s.get("action") == "change" and _tells(str(s.get("target") or ""), said_to) for s in steps):
        return steps  # saying it to them is the deed
    words = [{**s, "target": said_to} if s.get("action") == "talk" else s  # whoever else it is about
             for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
        {"action": "talk", "target": said_to}]
    if OFF_NOW.search(text) and not NOT_YET.search(text) and (gone := [s for s in steps if s.get("action") == "move"]):
        return gone  # said in going: waiting on an answer would keep them where they are
    # calling a name and then saying what you are doing is both: do it, then say it. Buying is done with the one named
    return [s for s in steps if s not in words and
            (ANNOUNCED.search(text) or s.get("handed") or s.get("action") == "trade")] + words


QUOTED = re.compile(r'\s*["“][^"“”]+["”]\s*')


def _said_aloud(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A line wholly in speech marks, read as nothing at all, is said to whoever you were talking to."""
    if any(s.get("action") != "nothing" for s in steps) or not QUOTED.fullmatch(text):
        return steps
    people = actions.observe(world, cid).people
    partner = world.state.characters[cid].talking_to
    to = next((p for p in people if p.id == partner), people[0] if people else None)
    return [{"action": "talk", "target": to.name}] if to else steps


def _said(world: World, iid: str, said: str) -> bool:
    spec, thing = world.module.items.get(iid), world.state.things[iid]
    return any(re.search(rf"\b{re.escape(actions.norm(n))}\b", said)
               for n in (thing.name, *(spec.aliases if spec else [])))


SEARCHING = re.compile(r"(?i)\b(search|look|rummage|hunt|feel|check|dig|part|comb|go(?:ing)? through|sift|find|"
                       r"turn over|ransack|inspect|examine|peer)")


HANDING_OVER = re.compile(r"(?i)^\s*(?:i )?(?:give|hand|offer)\s+(?!(?:me|us)\b)")


OFFERS = re.compile(r"(?i)\b(?:I(?:'ll| will| can| could|'d be glad to|'m here to| want to)|let me|happy to|glad to)\s+(?:\w+\s+)?(?:help|give you a hand|lend (?:you )?a hand)\b")
IN_RETURN = re.compile(r"(?i)\b(?:if|but|then|in return|in exchange|unless|first|so (?:you|can)|you (?:can|could|go|fix|do|should|must|need|have))\b|\?")


def offers_help(said: str) -> bool:
    """"I'll help you with the engines" asks nothing of them, though the work it names reads like a job for them."""
    return bool(OFFERS.search(said)) and not IN_RETURN.search(said)


def giving_not_asking(said: str, got: dict) -> dict:
    """"Give Wren the mouse and ask what she saw" is a present and a question, never a request for the mouse."""
    return {**got, "act": "none", "target": ""} if got.get("act") == "give" and HANDING_OVER.match(said) else got


TO_FETCH = re.compile(r"(?i)^\s*(?:take|pick up|grab)\s+(?:the |a |an )?(.+?)\s+to\s+(?:fetch|get|reach|hook)\b")


def _take_first(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Take the ladder to reach it", said where "it" is not: the ladder is still taken."""
    if not (m := TO_FETCH.match(text)) or any(s["action"] == "take" for s in steps):
        return steps
    scene = actions.observe(world, cid)
    for thing in scene.items:
        said = {actions.norm(n) for n in (thing.name, *thing.aliases)}
        here = {t.name for t in (*scene.items, *scene.carried)}
        if actions.norm(m[1]) in said and all(str(s.get("target") or "") not in here for s in steps):
            return [{"action": "take", "target": thing.name}]
    return steps


OR_I_TELL = re.compile(r"(?i)(\bor\b.{0,40}\b(i(?:'ll| will| am going to)? (?:tell|report)|hears?|knows?|finds? out)\b"
                       r"|\bi(?:'ll| will) keep quiet\b.{0,80}\bif\b|^\s*pay up\b|\band i(?:'ll| will)? keep (?:it )?quiet\b"
                       r"|\bor\b.{0,30}\b(i(?:'ll| will)? show|sees? (?:it|this|them))\b)")


def _threatened(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Hand it over or everyone hears" is said to somebody: nothing is taken, paid or sneaked by saying it."""
    if not OR_I_TELL.search(text) or any(s["action"] in ("move", "follow") for s in steps):
        return steps
    people = actions.observe(world, cid).people
    named = [p for p in people if any(re.search(rf"(?i)\b{re.escape(n)}\b", text)
                                      for n in (p.name, p.name.split()[0], p.name.split()[-1], *p.aliases))]
    who = addressed(world, cid, text) or next((p.name for p in people if p.id == world.state.characters[cid].talking_to),
                                              (named or list(people))[0].name if len(named or people) == 1 else "")
    return [{"action": "talk", "target": who}] if who else steps


def _as_typed(text: str, steps: list[dict]) -> list[dict]:
    """One thing typed is not two done: no search nobody asked for, and a present is not also something else."""
    if len(steps) > 1 and not SEARCHING.search(text):
        steps = [s for s in steps if s["action"] != "search"] or steps
    given = {str(s.get("target") or "").lower() for s in steps if s["action"] == "give"} - {""}
    return [s for s in steps if s["action"] not in ("other", "attempt", "put")
            or str(s.get("target") or "").lower() not in given]


def _examine_named(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Look over the long grass", read as a look around: it is that thing they are looking at."""
    if len(steps) != 1 or steps[0]["action"] != "look" or steps[0].get("target"):
        return steps
    said = actions.norm(text)
    named = next((t for t in actions.observe(world, cid).items if _said(world, t.id, said)), None)
    return [{"action": "examine", "target": named.name}] if named else steps


def _shown_not_given(text: str, steps: list[dict]) -> list[dict]:
    """Showing is not handing over."""
    if not re.match(r"(?i)\s*(?:i )?show\b", text) or re.search(r"(?i)\b(give|hand)\b", text):
        return steps
    kept = [s for s in steps if s["action"] != "give"]
    if not kept:
        return [{"action": "talk", "target": str(s.get("to") or "")} for s in steps[:1]]
    return kept


BARE_TIME = re.compile(r"(?i)\b(?:until|till|til)\s+(1[0-2]|0?[1-9])(?:[:.]([0-5]\d))?(?![\d:.])"
                       r"(?!\s*(?:a\.?m|p\.?m|days?|hours?|minutes?|mins?)\b)")
WHICH_HALF = re.compile(r"(?i)\b(morning|afternoon|evening|tonight|night|tomorrow|next day)\b")


def _bare_time(world: World, text: str, steps: list[dict]) -> list[dict]:
    """"Until 8:15" names neither morning nor evening: it is whichever comes first."""
    if not (m := BARE_TIME.search(text)) or WHICH_HALF.search(text):
        return steps
    hour, minute, now = int(m[1]) % 12, int(m[2] or 0), world.state.minute % (24 * 60)
    if any((now - (hour + half) * 60 - minute) % (24 * 60) <= 5 for half in (0, 12)):  # it is that time already
        return [{"action": "wait", "minutes": 1} if s.get("action") == "wait" else s for s in steps]
    soonest = min(((hour + half) * 60 + minute for half in (0, 12)), key=lambda at: (at - now) % (24 * 60))
    return [{**s, "until": f"{soonest // 60:02d}:{soonest % 60:02d}", "target": ""} if s.get("action") == "wait" else s
            for s in steps]


def _no_tool_chosen_for_you(world: World, text: str, steps: list[dict]) -> list[dict]:
    """"Open the door" is not "lever it with the bar": a lock is only forced with something the player named."""
    out = []
    for s in steps:
        item = world.module.items.get(str(s.get("target") or ""))
        tool = world.module.items.get(str(s.get("uses") or ""))
        if s.get("action") == "use_on" and s.get("aim") == "open" and item and "locked" in item.props and tool \
                and item.key != s.get("uses") and not any(named_tool(n, text) for n in (tool.name, *tool.aliases)):
            s = {"action": "open", "target": item.name}
        out.append(s)
    return out


def _said_down_the_line(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A question on the telephone that names nothing here is put to whoever is on it."""
    line = phones.on_line(world, cid)
    asked = text.rstrip().endswith("?")
    looking = ("examine", "other") if asked else ("examine",)
    if not line or not steps or any(s.get("action") not in looking for s in steps):
        return steps
    scene, said = actions.observe(world, cid), f" {actions.norm(text)} "
    if any(f" {actions.norm(n)} " in said
           for t in (*scene.items, *scene.carried, *scene.people) if t.id != line.id for n in (t.name, *t.aliases)):
        return steps
    return [{"action": "talk", "target": line.name}]


WITH_THE_CALL = re.compile(r"(?i)^\s*(?:ring|call|phone|telephone)\s+[^.,;:\"]+?(?:[.,;:]\s*(?:and )?(?:(?:say|tell (?:him|her|them)|ask (?:him|her|them))\b)?|"
                           r"\s+and (?:say|tell (?:him|her|them)|ask(?: (?:him|her|them))?)\b)[\s,:\"']*(?=\S{2,}\s+\S)")


def _words_with_the_call(text: str, steps: list[dict]) -> list[dict]:
    """"Ring Ned and say the bread is burnt": the words are said once he answers, not lost with the dialling."""
    if len(steps) == 1 and steps[0].get("action") == "call" and WITH_THE_CALL.match(text):
        return [steps[0], {"action": "talk", "target": steps[0].get("target")}]
    return steps


def _take_what_is_read(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Read the notebook" when it is already in your hand is a look at it, not another taking."""
    if not re.search(r"(?i)\bread\b", text):
        return steps
    carried = [n for t in actions.observe(world, cid).carried for n in (t.name, *t.aliases, t.id)]
    wanted = {actions.norm(n) for n in carried}
    return [{**s, "action": "examine"} if s.get("action") == "take" and actions.norm(str(s.get("target") or "")) in wanted
            else s for s in steps]


def _knocking(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Knocking at a shut door with somebody behind it calls through: it is not an attempt on the lock."""
    if not re.search(r"(?i)\b(?:knock|bang|rap|thump|tap)(?:s|ing|ed)?\b", text) or len(steps) != 1 \
            or steps[0].get("uses") or steps[0].get("action") not in ("open", "attempt", "other", "break"):
        return steps
    if (door := actions.behind_the_door(world, cid)) and re.search(r"(?i)\b(?:door|open up|knock knock|anyone|someone)\b", text):
        return [{"action": "talk", "target": door}]
    return steps


NAMING = re.compile(r"(?i)^\s*(?:say:\s*)?(?:i (?:think|say|reckon) )?(?:it was|it's|it is|it must (?:be|have been)|it has to be)\b|\b(?:did it|done it|killed (?:him|her|them)|is the (?:killer|murderer))\b")


def _naming_them(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """At the last scene, "it was Ned" is the answer to whoever is asking, not chat with whoever stands nearest."""
    run = world.state.running
    if not run or not world.module.happenings[run["id"]].final or not steps \
            or any(s.get("action") not in ("talk", "other", "attempt") for s in steps):  # said to one or to all
        return steps
    said = f" {actions.norm(text)} "
    names = [[actions.norm(n) for n in (p.name, *p.aliases)] for p in world.module.people.values()]
    named = [ns for ns in names if any(f" {n} " in said for n in ns)]
    if len(named) != 1 or not (NAMING.search(text) or said.strip() in named[0]):
        return steps
    # only what answers the last scene: other things that could be done here may name them too
    deeds = [d for d in actions.answers(world, cid) if any(f" {n} " in f" {actions.norm(d)} " for n in named[0])]
    return [{"action": "change", "target": deeds[0]}] if len(deeds) == 1 else steps


def _own_words_on_air(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Words naming someone, said into a microphone, go out as said and not as a set announcement that leaves them out."""
    if not world.module.places[world.state.characters[cid].place].studio or not re.match(r"(?i)\s*(?:say|tell|announce)\b", text):
        return steps
    said = f" {actions.norm(text)} "
    names = [actions.norm(n) for p in world.module.people.values() for n in (p.name, *p.name.split(), *p.aliases)]
    named = [n for n in names if f" {n} " in said]
    out = []
    for step in steps:
        if step.get("action") == "change" and named and not any(f" {n} " in f" {actions.norm(str(step.get('target')))} " for n in named):
            step = {"action": "talk", "target": "listeners"}
        out.append(step)
    return out


PART = r"(?:page|leaf|sheet|corner|half|strip)"
PARTED = re.compile(rf"(?i)\b(?:tear|rip|cut|snap|pull)(?:s|ing)?\b[^.?!]*\b{PART}\b|"
                    rf"\b(?:give|hand|pass)(?:s|ing)?\b(?:\s+\w+){{0,2}}?\s+(?:the|that|a|her|his|their|my)\s+(?:\w+\s+)?{PART}\b")
HANDLING = {"give", "break", "pry", "open", "use_on"}


def _whole_things(world: World, text: str, steps: list[dict]) -> list[dict]:
    """A page or half of something is not a thing of its own: better to say so than to hand over the whole."""
    if not PARTED.search(text) or not any(s["action"] == "give" for s in steps) \
            or any(spec.portion and spec.portion.lower() in text.lower() for spec in world.module.items.values()):
        return steps
    target = next(str(s.get("target") or "") for s in steps if s["action"] == "give")
    return [{"action": "whole", "target": target}, *(s for s in steps if s["action"] not in HANDLING)]


FITTING = {"use_on", "use", "put", "join", "take", "give", "attempt", "other"}


def _does_the_job(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Put the pin in the coupling": a thing in hand that a deed calls for, used on what that deed names, is the deed.
    The reader sees two things and calls it using one on the other, though the deed is listed in front of it."""
    if len(steps) != 1 or steps[0].get("action") not in FITTING or use_on.HARM.search(text) or KINDLE.search(text) \
            or text.rstrip().endswith("?"):
        return steps
    scene = actions.observe(world, cid)
    carried = [t.id for t in scene.carried]
    tool = use_on._named(world, carried, text)[0]
    gives = world.module.items[tool].gives if tool in world.module.items else []
    target = use_on._named(world, [t.id for t in scene.items], text)[0]
    if not gives or not target:
        return steps
    fits = [c.deed for _, c in actions._possible(world, cid) if c.needs in gives and _said(world, target, actions.norm(c.deed))]
    return [{"action": "change", "target": fits[0]}] if len(fits) == 1 else steps


WORKED = re.compile(r"(?i)^\s*(?:i )?(?:use|start|pull|push|throw|turn|crank|work|flip|press|operate|shift|move)\b")


def _works_it(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Use the lever", where a deed that can be done here names the lever, is that deed: never one that takes a tool,
    a risk or being sure, which the player has to say for themselves."""
    if len(steps) != 1 or steps[0].get("action") in ("talk", "change", "move") or not WORKED.search(text) \
            or use_on.HARM.search(text) or text.rstrip().endswith("?"):
        return steps
    scene = actions.observe(world, cid)
    if use_on._named(world, [t.id for t in scene.carried], text)[0]:
        return steps
    target = use_on._named(world, [t.id for t in scene.items], text)[0]
    fits = [c.deed for _, c in actions._possible(world, cid) if target and _said(world, target, actions.norm(c.deed))]
    plain = [c.deed for _, c in actions._possible(world, cid) if c.deed in fits and not (c.needs or c.ability or c.confirm or c.cost)]
    return [{"action": "change", "target": fits[0]}] if len(fits) == 1 and plain else steps


def not_yet(world: World, cid: str, text: str) -> str:
    """What is seen when they work the right thing before it can do anything, or "". """
    if not WORKED.search(text) or use_on.HARM.search(text) or text.rstrip().endswith("?"):
        return ""
    target = use_on._named(world, [t.id for t in actions.observe(world, cid).items], text)[0]
    here = world.state.characters[cid].place
    return next((c.not_yet for k, s in world.module.stakes.items() for c in s.changes
                 if target and c.not_yet and c.at == here and c.to != actions.stake_state(world, k)
                 and not actions.holds(world, c.when) and _said(world, target, actions.norm(c.deed))), "")


def apply(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """The reader's steps, as the game will carry them out."""
    steps = _whole_things(world, text, steps)
    steps = _own_words_on_air(world, cid, text, _bare_time(world, text, steps))
    steps = _said_aloud(world, cid, text, _no_unasked_fire(steps, text))
    steps = _only_blows_that_were_typed(steps, text, actions.observe(world, cid).people)
    steps = _by_way_of(world, cid, text, _to_whom(world, cid, steps))
    steps = _put_down(world, cid, text, _called_by_name(world, cid, text, _swap(world, cid, text, steps)))
    steps = _works_it(world, cid, text, _does_the_job(world, cid, text, _following(world, text, steps)))
    steps = use_on.one_way(world, cid, text, _shown_not_given(text, steps))
    steps = _words_with_the_call(text, _take_what_is_read(world, cid, text, steps))
    steps = _naming_them(world, cid, text, _knocking(world, cid, text, steps))
    steps = _said_down_the_line(world, cid, text, _no_tool_chosen_for_you(world, text, steps))
    return _threatened(world, cid, text, _take_first(world, cid, text, _as_typed(text, _examine_named(world, cid, text, steps))))

# Going at a thing to make it give way, which a reader may take for a gesture and so change nothing
FORCES = re.compile(r"(?i)\b(shoulder|kick|barge|batter|ram|bash|smash|force)(s|es|d|ed|ing)?\b|\bweight (against|into)\b|\b(dig|digs|digging|dug|shovel)\b")


def forces(text: str) -> bool:
    return bool(FORCES.search(text))


# Asking to see something of your own is not an act in the story: the reader has no verb for it, and made a search of
# it, inventing what was found. Whole lines only, so that "read the letter in my bag" still goes to the reader.
_SHOW = r"(?:(?:check|open|show|see|view|look in|look through)(?: me)? )?(?:(?:the|my) )?"
OPENS = {
    "map": re.compile(rf"{_SHOW}map"),
    "journal": re.compile(rf"(?:read )?{_SHOW}(?:journal|clues)"),
    "bag": re.compile(rf"i|inv|{_SHOW}(?:inventory|bag|pockets)|what (?:am i|do i have) (?:carrying|holding|on me)"),
    "you": re.compile(rf"{_SHOW}(?:stats|character sheet)"),
}


def opens(text: str) -> str:
    """Which of the player's own pages a line asks to see, or ""."""
    line = " ".join(text.lower().split()).strip(" .?!")
    return next((page for page, said in OPENS.items() if said.fullmatch(line)), "")
