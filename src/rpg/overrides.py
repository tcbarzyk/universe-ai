"""Every place where code overrules or adjusts what the reader made of a line.

Each one is here because the model cannot be relied on for it, or because it guards the player against something they
did not ask for. Each needs test lines it changes and lines it leaves alone. Before adding one, try giving the reader
the fact it is missing; before keeping one, check against the real model that it is still needed.
"""

from __future__ import annotations

import re

from . import actions, craft, deeds as wrongs, needs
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
    said = actions.norm(re.sub(r"(?i)^(?:(?:hey|oi|so|well|and|but|now|listen)\s+)+", "", opening.strip()))
    for p in people:
        names = [actions.norm(n) for n in (p.name, *p.aliases)]
        if said and (said in names or set(said.split()) <= set(names[0].split())):
            return p
    return None


def addressed(world: World, cid: str, text: str) -> str:
    """The name of someone here whom the words open by calling on ("Name, ..." or "say to Name: ...")."""
    opening = re.match(r"(?i)\s*(?:say to |tell )?([\w' ]{2,30}?)\s*[,:]", text)
    who = opening and called(opening[1], actions.observe(world, cid).people)
    return who.name if who else ""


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


def _called_by_name(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A line that opens with somebody's name is said to them, whatever it tells them."""
    if not (said_to := addressed(world, cid, text)):
        return steps
    words = [{**s, "target": said_to} if s.get("action") == "talk" else s  # whoever else it is about
             for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
        {"action": "talk", "target": said_to}]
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


LONG = {"reaches", "hooks", "raises"}
HARM = re.compile(r"(?i)\b(smash|break|destroy|burn|hit|strike|chop|cut|kick|knock (?:it |them )?(?:down|over)|pull down)\b")
GETTING = {"attempt", "break", "take", "use", "use_up", "pry", "knock_down", "put", "open", "other"}


def _said(world: World, iid: str, said: str) -> bool:
    spec, thing = world.module.items.get(iid), world.state.things[iid]
    return any(re.search(rf"\b{re.escape(actions.norm(n))}\b", said)
               for n in (thing.name, *(spec.aliases if spec else [])))


def _reaching(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A long thing put to what holds something high up is reaching for it, not trying to break or use up the holder."""
    if not steps or any(s["action"] not in GETTING for s in steps) or HARM.search(text):
        return steps
    carried = actions.observe(world, cid).carried
    given = next((str(s["uses"]) for s in steps if s.get("uses")), "")
    named = named_tool(given, text)
    short = [w for w in actions.norm(text).split() if len(w) > 3]  # "the hook" for a boathook
    tool = next((t for t in carried if LONG & set(craft.abilities(world, t.id))
                 and (_said(world, t.id, actions.norm(text)) or actions.norm(t.name) == actions.norm(named)
                      or actions.norm(given) == actions.norm(t.name)
                      and any(actions.norm(t.name).endswith(w) for w in short))), None)
    if tool is None or any(s["action"] == "put" for s in steps) and not re.search(r"(?i)\b(use|reach|poke|get|fish)\b", text):
        return steps
    said = actions.norm(" ".join([text, *(str(s.get("target") or "") for s in steps)]))
    here = world.state.characters[cid].place
    for iid, item in world.module.items.items():
        if not (item.high and world.state.things[iid].at == here and craft.out_of_reach(world, iid, cid)):
            continue
        holder = item.lies[1] if item.lies else ""
        seen = world.state.things[iid].hidden is None
        if (seen and _said(world, iid, said)) or (holder in world.module.items and _said(world, holder, said)):
            return [{"action": "reach", "target": iid, "uses": tool.name}]
    return steps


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


def apply(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """The reader's steps, as the game will carry them out."""
    steps = _said_aloud(world, cid, text, _no_unasked_fire(steps, text))
    steps = _only_blows_that_were_typed(steps, text, actions.observe(world, cid).people)
    steps = _by_way_of(world, cid, text, _to_whom(world, cid, steps))
    steps = _put_down(world, cid, text, _called_by_name(world, cid, text, _swap(world, cid, text, steps)))
    return _examine_named(world, cid, text, _reaching(world, cid, text, _shown_not_given(text, steps)))
