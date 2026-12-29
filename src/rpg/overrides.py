"""Every place where code overrules or adjusts what the reader made of a line.

Each one is here because the model cannot be relied on for it, or because it guards the player against something they
did not ask for. Each needs test lines it changes and lines it leaves alone. Before adding one, try giving the reader
the fact it is missing; before keeping one, check against the real model that it is still needed.
"""

from __future__ import annotations

import re

from . import accuse, actions, craft, deeds as wrongs, needs, phones, use_on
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


def rest_for_others(world: World, cid: str, text: str) -> str:
    """What a line that opens by calling on somebody away goes on to say to somebody who is here, or ""."""
    said = re.split(r"(?<=[.!?])\s+", re.sub(r"(?i)^\s*say(?: to [^:]{2,40})?:\s*", "", text))
    return next((" ".join(said[i:]) for i in range(1, len(said)) if addressed(world, cid, said[i])), "")


READ_OUT = re.compile(r"(?i)(?:^|[,.;:!?]\s*|\b(?:and|then|please|go on|now|just|can you|could you|will you|would you)\s+)read\b(?!\s+(?:my|his|her|their|your) (?:mind|face|lips))")


def _asked_of(world: World, cid: str, text: str) -> tuple[str, str]:
    """Whoever here is being told to do something, and the line from where they are called on."""
    said = re.split(r"(?<=[.!?])\s+", re.sub(r"(?i)^\s*say to ([^:]{2,40}):\s*", r"\1, ", text))
    return next(((who, " ".join(said[n:])) for n, x in enumerate(said) if (who := addressed(world, cid, x))), ("", ""))


def read_out(world: World, cid: str, text: str) -> tuple[str, str] | None:
    """Somebody here is asked to read out a paper the town has written: (who, the paper). Left to a model, seven names were
    once read out of a log that holds none."""
    who, text = _asked_of(world, cid, text)
    if not who or not (m := READ_OUT.search(text)):
        return None
    after = f" {actions.norm(re.split(r'(?<=[.!?])', text[m.end():])[0])} "
    papers = [(after.rfind(f" {n} "), len(n), i) for i, spec in world.module.items.items() if spec.writing and i in world.state.things
              and (world.state.things[i].hidden is None or actions.at_hand(world, cid, i))
              for n in map(actions.norm, (spec.name, *spec.aliases)) if f" {n} " in after]
    if not papers:
        return None
    here = [x for x in papers if actions.at_hand(world, cid, x[2])]
    return who, max(here or papers)[2]  # "page one of the log" is the log


OPEN_IT = re.compile(r"(?i)(?:^|[,.;:!?]\s*|\b(?:and|then|please|now|just|can you|could you|will you|would you|let's|let us)\s+)(?:help me )?(?:open|lift|prise|pry|pull up|take up|get up)\b")
FILL_LAMP = re.compile(r"(?i)^\s*(?:i )?(?:re-?fill|fill|top up)(?: up)? (?:the |my |your )?(?:hand )?lamp\b(?! post)")


def opened_together(world: World, cid: str, text: str) -> str:
    """Something here that a hand will open, and somebody beside you is asked to open: it is opened, and what is in it is
    what the town put there. "" otherwise."""
    who, text = _asked_of(world, cid, text)
    if not who or not (m := OPEN_IT.search(text)):
        return ""
    after = f" {actions.norm(re.split(r'(?<=[.!?])', text[m.end():])[0])} "
    for t in actions.observe(world, cid).items:
        spec = world.module.items.get(t.id)
        if spec and spec.shut == "loose" and t.id not in (*world.state.opened, *world.state.broken) \
                and any(f" {actions.norm(n)} " in after for n in (spec.name, *spec.aliases)):
            return t.name
    return ""


SHOUTED = re.compile(r"(?i)^\W*(?:i )?(?:shout|scream|yell|call(?: out| for)|cry out|help)\b|\bhelp!|\bhelp me\b|\b(?:somebody|someone|anybody|anyone|everybody|"
                     r"everyone|hey|wake up|get up|get out here|come here|come quick(?:ly)?)\b[^?]*!")


def shouting(world: World, cid: str, text: str) -> str:
    """The deed that a shout does here, where there is nobody to say it to: "Help! Somebody!", "Rosalind!!"."""
    if actions.observe(world, cid).people or world.state.characters[cid].call:
        return ""
    names = "|".join(re.escape(p.name.split()[0]) for p in world.module.people.values())
    if not SHOUTED.search(text) and not re.search(rf"(?i)^\W*(?:{names})\W*!", text):
        return ""
    return next((c.deed for _, c in actions._possible(world, cid) if c.called), "")


ASKS_AFTER = re.compile(r"(?i)^\W*(?:say(?: to [^:]{2,40})?:\W*)?(?:[a-z]+, )?(?:did|do|does|was|were|is|are|has|have|who|whose|where|when|why|which|how)\b")


def proposing(world: World, cid: str, text: str, to: str = "") -> str:
    """The spoken deed that a line proposes to whoever it takes, in the words the town has listed for it, or ""."""
    if ASKS_AFTER.search(text):
        return ""
    said = f" {actions.norm(text)} "
    known = set(world.state.characters[cid].clues)
    return next((c.deed for _, c in actions._possible(world, cid) if c.words and c.spoken and actions.put_to(world, cid, c)
                 and (not to or to in c.present) and (not c.knows or known & set(c.knows))
                 and all(any(f" {actions.norm(w)} " in said for w in group) for group in c.words)), "")


ASSENT = re.compile(r"(?i)\b(?:yes|yeah|yep|do it|it's (?:him|her|them|you)|it is (?:him|her|them|you)|it was (?:him|her|them|you)|(?:he|she|they)(?:'s|'re| is| are) (?:the one|it|not human)|"
                    r"you(?:'re| are) (?:the one|it|not human)|did it|accuse|lock (?:him|her|them|it) (?:up|in|away)|grab (?:him|her|them|it)|get (?:him|her|them|it)|kill (?:him|her|them|it)|"
                    r"i say so|i'm saying it|guilty|the killer|the murderer|isn't human|not a person|not human)\b")
NOT_SO = re.compile(r"(?i)\b(?:not? (?:him|her|them|yet|sure)|don't|do not|isn't (?:him|her|them)|wait|if|maybe|leave (?:him|her|them)|wasn't)\b")


def assenting(world: World, cid: str, text: str) -> dict | None:
    """The accusation a scene has made for them (`Stage.puts`), when the line says it: "yes", "it's him", "lock him up"."""
    run = actions.attending(world, cid)
    put = world.module.happenings[run["id"]].stages[run["stage"]].puts if run else None
    if not put or accuse.decided(world) or "?" in text:
        return None
    said = f" {actions.norm(re.sub(r'(?i)^\\s*say to [^:]{2,40}:', '', text))} "
    named = lambda p: f" {actions.norm(world.state.things[p].name.split()[0])} " in said  # noqa: E731
    others = [p for p in world.module.people if p not in (put.to, put.who) and named(p)]
    plain = named(put.who) and re.search(r"(?i)\bit(?:'s| is| was)\b", text)
    if others or NOT_SO.search(text) or not (ASSENT.search(text) or plain):
        return None
    return {"action": "accuse", "target": put.to, "who": put.who, "charge": put.charge, "with": [put.key], "words": "yes"}


WHAT_NOW = re.compile(r"(?i)\bwhat (?:do|should|can|will|shall|are|is|'re)?\s*(?:we|i|you)?\s*(?:going to |gonna |supposed to )?(?:do|now|next)\b(?! you (?:think|have))|\bwhat happens (?:now|next)\b|"
                      r"\bwhat do you want\b|\bnow what\b")


def what_now(world: World, cid: str, text: str):
    """The accusation waiting to be made (`Stage.puts`), if they ask what is to be done: too much hangs on the answer to leave it to a model."""
    run = actions.attending(world, cid)
    put = world.module.happenings[run["id"]].stages[run["stage"]].puts if run else None
    here = {p.id for p in actions.observe(world, cid).people} if put else set()
    return put if put and put.wants and put.to in here and not accuse.decided(world) and WHAT_NOW.search(text) else None


URGES = re.compile(r"(?i)\b(?:next|go first|go ahead|go on|your turn|start|begin|get on with it|let's go|let's (?:do|see|get)|hurry up|(?:put|get) (?:\w+ ){0,3}(?:mask|on)|put(?:ting)? it on|do (?:it|the test)|test (?:him|her|them|everyone|everybody))\b")


def urges(world: World, cid: str, text: str) -> bool:
    """Telling them to get on with the thing that everybody here is in the middle of doing (`Happening.uses`): it goes on."""
    run = actions.attending(world, cid)
    h = world.module.happenings[run["id"]] if run else None
    return bool(h and h.uses and not h.stages[run["stage"]].puts and not h.stages[run["stage"]].rounds and "?" not in text and not NOT_SO.search(text) and URGES.search(text))


ACCOUNT = re.compile(r"(?i)^\W*(?:(?:well|look|no|yes|yeah|honestly|okay|ok|listen|so)\W+)*(?:i (?:was|wasn't|couldn't|could|saw|didn't|did|heard|found|had|hadn't|"
                     r"went|came|don't|swear|think|thought|only|just (?:went|saw|found|heard|wanted))|i've|somebody|someone|there (?:was|were)|it was|"
                     r"he|she|they|because|nobody|nothing)\b")


def answering(world: World, cid: str, text: str) -> str:
    """Whoever in a scene has just asked the player something, if the line is their account of it: "I was standing in the yard" is not a walk there."""
    if not (run := actions.attending(world, cid)) or not ACCOUNT.search(text):
        return ""
    who = world.module.happenings[run["id"]].stages[run["stage"]].asks
    c = world.state.characters[cid]
    return who if who and c.talking_to == who and world.state.things[who].at == c.place else ""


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


CUTTING = re.compile(r"(?i)\b(cut|slit|rip|tear|unpick|slice)(s|ting|ping|ing)?\b")
SEWN = re.compile(r"(?i)\b(sewn|sewed|stitch\w*|lining|seams?|hem)\b")
ON_YOURSELF = re.compile(r"(?i)\b(?:on|against) (?:me|myself|my own \w+)\b")


def _cuts_open(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Cutting into what has something sewn in it is one act, by one rule: never a feat of strength, nor two acts."""
    working = SEWN.search(text) and any(s.get("uses") for s in steps)  # going at the seam with something, whatever it is
    if not (CUTTING.search(text) or working) or not steps or any(s.get("action") in ("talk", "change", "move") for s in steps):
        return steps
    holders = [h for _, h in craft.sewn(world, cid)]
    holder = next((h for h in holders if _said(world, h, actions.norm(text))), "") or (holders[0] if working and holders else "")
    tool = next((s["uses"] for s in steps if s.get("uses")), "")
    return [{"action": "open", "target": world.state.things[holder].name, "uses": tool}] if holder else steps


def _goes_where_it_says(world: World, text: str, steps: list[dict]) -> list[dict]:
    """"Go to the stores", and nothing else, goes to the place called that, not to one on the way there."""
    said = re.fullmatch(r"\s*(?:go|walk|head|run)(?: back)? to (?:the )?(.+?)[\s.!]*", text, re.I)
    if not said or [s.get("action") for s in steps] != ["move"]:
        return steps
    called = [p.name for p in world.module.places.values()
              if actions.norm(said[1]) in {actions.norm(n).removeprefix("the ") for n in (p.name, *p.aliases)}]
    return [{**steps[0], "target": called[0]}] if len(called) == 1 else steps


def _tried_on_yourself(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Test the card on myself" is the listed deed that does that, however the reader took it."""
    if not ON_YOURSELF.search(text) or any(s.get("action") in ("talk", "change") for s in steps):
        return steps
    said = [i for i in world.module.items if _said(world, i, actions.norm(text))]
    fits = [c.deed for _, c in actions._possible(world, cid)
            if "on yourself" in c.deed and any(_said(world, i, actions.norm(c.deed)) for i in said)]
    return [{"action": "change", "target": fits[0]}] if len(fits) == 1 else steps


def _which_way_it_goes(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """Of the ways a thing can be decided for good, the one meant is the one whose words were used."""
    here = [x["deed"] for x in accuse.choices(world) if x["at"] == world.state.characters[cid].place]
    said = set(actions.norm(text).split())
    shares = lambda deed: len(said & {w for w in actions.norm(deed).split() if len(w) > 3})  # noqa: E731
    out = []
    for s in steps:
        if s.get("action") == "change" and actions.norm(str(s.get("target"))) in map(actions.norm, here):
            best = max(here, key=shares)
            if shares(best) > shares(str(s["target"])):
                s = {**s, "target": best}
        out.append(s)
    return out


def _climbs_to_a_place(world: World, cid: str, steps: list[dict]) -> list[dict]:
    """Climbing what is a place of its own is going there."""
    scene = actions.observe(world, cid)
    things = {actions.norm(t.name) for t in [*scene.items, *scene.carried]}
    out = []
    for s in steps:
        if s.get("action") == "climb" and (said := actions.norm(str(s.get("target") or ""))) and said not in things:
            there = next((e for e in scene.exits if said.removeprefix("the ") in
                          {actions.norm(n).removeprefix("the ") for n in (e.name, *world.module.places[e.id].aliases)}), None)
            s = {"action": "move", "target": there.name} if there else s
        out.append(s)
    return out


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


LETS_GO = re.compile(r"(?i)\b(put|set|lay|laid|place|drop|leave|throw|toss|chuck|fling|hurl|hide|roll|slide|stand|hang|stick|plant|prop|"
                     r"rest|bury|stash|tip|pour|dump|let go|get rid|abandon|discard|lean|kick|push|shove|empty|spread|scatter)\w*\b")


def lets_go(text: str) -> bool:
    """Could these words leave a thing somewhere, and not only use it?"""
    return bool(LETS_GO.search(text))


PLAYS = re.compile(r"(?i)^\s*(?:i )?(?:play|listen to|rewind|use|start|turn on|switch on|press play on)\s+(.+?)[\s.!]*$")


PRESSED = re.compile(r"(?i)^\s*(?:i )?(?:press|push|hit|flick|turn on|switch on)\s+(?:the |its )?(?:sw[itch]{3,5}|play|play button|button)[\s.!]*$")


def _plays(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Play the tape", "use the recorder": a thing with something recorded on it is played, if nothing else is named."""
    m, scene = PLAYS.match(text), actions.observe(world, cid)
    if PRESSED.match(text):  # the only switch in reach is the one on the thing that plays
        plays = [t.name for t in (*scene.carried, *scene.items)
                 if t.id in world.module.items and world.module.items[t.id].recording]
        if len(plays) == 1 and not any("switch" in actions.known(world, t).lower() for t in (*scene.carried, *scene.items)
                                       if t.name != plays[0]):
            return [{"action": "play", "target": plays[0]}]
    if not m or len(actions.norm(m[1]).split()) > 4 or any(s.get("action") == "talk" for s in steps):
        return steps
    iid = use_on._named(world, [t.id for t in (*scene.carried, *scene.items)], m[1])[0]
    spec = world.module.items.get(iid)
    return [{"action": "play", "target": spec.name}] if spec and spec.recording else steps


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


SETS_OFF = re.compile(r"(?i)\b(?:you lead|lead (?:the way|on)|right behind you|after you|on your (?:heels|boots)|in your prints|off we go|"
                      r"let's (?:go|walk|head|move)|(?:we(?:'re| are)|i'm|i am) (?:now )?(?:going|off|heading|walking)|going (?:out|through|over)|"
                      r"walking (?:you )?(?:to|over|out)|(?:go|walk|head) (?:to|over|out))\b")


def _off_together(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Ok Lorna, you lead to the garage", said to somebody already keeping you company, is setting off. Left as talk, the walk
    is told and nobody has gone anywhere."""
    s = world.state
    if not SETS_OFF.search(text) or re.search(r"(?i)\b(?:stop|not going|don't|do not|never)\b", text) or not any(
            c["with"] == cid and s.minute < c["until"] and s.things[p].at == s.characters[cid].place for p, c in s.company.items()):
        return []
    said, here = f" {actions.norm(text)} ", s.characters[cid].place
    going = [x for x in steps if x.get("action") == "move"]
    if going and "?" not in text:
        return going
    named = {k: max(at) for k, p in world.module.places.items() if k != here and k in actions.known_places(world, cid)
             and (at := [said.find(f" {w} {n} ") for n in {actions.norm(p.name).removeprefix("the "), *map(actions.norm, p.aliases)}
                         for w in ("to the", "to", "through the", "for the") if f" {w} {n} " in said])}
    return [{"action": "move", "target": world.module.places[min(named, key=named.get)].name}] if named else []


def _settles(world: World, cid: str, step: dict, name: str) -> bool:
    """Is this a deed done to the one spoken to, that is asked about first? "Tully, you can stay with us" decides it."""
    return any(c.confirm and actions.norm(c.deed) == actions.norm(str(step.get("target") or ""))
               and any(world.state.things[p].name == name for p in c.present) for _, c in actions._possible(world, cid))


HOLDS = re.compile(r"(?i)\b(?:hold|holding|take|try|touch|grip|squeeze|close your (?:hand|fist)|shut your (?:hand|fist)|in your (?:closed |bare )?(?:hand|fist))\b")
NOT_YET_HELD = re.compile(r"(?i)\b(?:not|don't|won't|never|did|why|if|later|before|after)\b|\bwhat (?:is|does|do)\b")


def _held_by_them(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Lorna, hold this card in your hand" is the deed of having Lorna hold it, whatever the reader made of the words. Left as
    talk, somebody makes up how it came out."""
    if not HOLDS.search(text) or NOT_YET_HELD.search(text):
        return steps
    said = f" {actions.norm(text)} "
    held = {g for t in actions.observe(world, cid).carried if (spec := world.module.items.get(t.id))
            and any(f" {actions.norm(n)} " in said for n in (t.name, *spec.aliases)) for g in spec.gives}
    fit = _tried_on(world, cid, text, list(held)) if held else ""
    return [{"action": "change", "target": fit}] if fit else steps


UNCOVERS = re.compile(r"(?i)\b(?:unlace|unbuckle|unfasten|undo|untie|pull back|peel back|throw back|look under|lift up)\b")


def _looks_under(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Unlace the cover on the sledge and look" is a close look at a thing that nothing is shut in."""
    if not UNCOVERS.search(text) or re.search(r"(?i)\b(?:bring|drag|carry|take|move)\b", text):
        return steps
    here = [t.id for t in actions.observe(world, cid).items if t.id in world.module.items
            and not world.module.items[t.id].portable and not world.module.items[t.id].inside and not world.state.shut.get(t.id)]
    found = use_on._named(world, here, text)[0]
    return [{"action": "examine", "target": world.state.things[found].name}] if found else steps


def _called_by_name(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A line that opens with somebody's name is said to them, whatever it tells them."""
    if not (said_to := addressed(world, cid, text)):
        return steps
    if any(s.get("action") == "change" and (_tells(str(s.get("target") or ""), said_to) or _settles(world, cid, s, said_to)) for s in steps):
        return steps  # saying it to them is the deed
    words = [{**s, "target": said_to} if s.get("action") == "talk" else s  # whoever else it is about
             for s in steps if s.get("action") in ("talk", "plead", "yield")] or [
        {"action": "talk", "target": said_to}]
    if walking := _off_together(world, cid, text, steps):
        return walking
    if OFF_NOW.search(text) and not NOT_YET.search(text) and (gone := [s for s in steps if s.get("action") == "move"]):
        return gone  # said in going: waiting on an answer would keep them where they are
    # calling a name and then saying what you are doing is both: do it, then say it. Buying is done with the one named
    return [s for s in steps if s not in words and
            (ANNOUNCED.search(text) or s.get("handed") or s.get("action") == "trade")] + words


QUOTED = re.compile(r'\s*["“][^"“”]+["”]\s*')


def _said_aloud(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """A line wholly in speech marks, read as nothing at all, is said to whoever you were talking to. So is one that was
    typed as speech, "say: I opened his coat. It was Owen", and read as a look at what it talks about."""
    typed = re.match(r"(?i)\s*say:", text) and all(s.get("action") in ("nothing", "examine", "look") for s in steps)
    if not typed and (any(s.get("action") != "nothing" for s in steps) or not QUOTED.fullmatch(text)):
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


# the player's own doing: "hold the lamp for Bello", "get the crowbar and help Bello", "ask if I should go"
OWN_DOING = re.compile(r"(?i)^\s*(?:i )?(?:help(?! (?:me|us)\b)|hold\b[^.?!]*\bfor (?!me\b|us\b)|(?:get|fetch|take|grab)\b"
                       r"[^.?!]*\band help(?! (?:me|us)\b)|ask (?:\w+ )?(?:if|whether) I\b)")
# nothing but the wish to talk
BARE_TALK = re.compile(r"(?i)^\s*(?:i )?(?:talk|speak|chat)(?: (?:to|with) [\w' ]{2,30})?\s*[.!]*$")


def offers_help(said: str) -> bool:
    """"I'll help you with the engines" asks nothing of them, though the work it names reads like a job for them."""
    return bool(OWN_DOING.search(said) or OFFERS.search(said) and not IN_RETURN.search(said))


FOLLOWED = r"(?:follow(?:ing)?|tail(?:ing)?|com(?:e|ing) (?:along )?with|tag(?:ging)? along(?: with)?|walk(?:ing)? (?:with|behind|after))"
STOP_FOLLOWING = re.compile(rf"(?i)\b(?:stop|quit|no need to(?: keep)?|(?:don't|do not|dont|needn't|no longer)(?: have to| need to)?(?: keep)?)\s+(?:\w+ly\s+)?{FOLLOWED}\b")
SENT_OFF = re.compile(r"(?i)\b(?:go away|get lost|leave me(?: alone| be)?|(?:go|be) (?:on )?(?:by myself|alone)|go (?:back|home)|"
                      r"you (?:can|may|should|could) (?:go|leave|head (?:back|off|home))(?: back| home)?(?: now)?)\s*(?:,?\s*(?:please|now)|,\s*\w+)?\s*(?:[.!?]|$)")
STAY_PUT = re.compile(r"(?i)\b(?:stay|wait|remain) (?:right )?(?:here|there|put|behind)\b")
COMING = re.compile(r"(?i)\b(?:come|coming|follow|join|with me|along|accompany|walk|lead|let'?s|after me|this way|show you|take you|bring you)\b")


def dismisses(said: str) -> str:
    """"Stop following me", "you can go now", "wait here": what someone keeping the player company is told. "leave",
    "stay", or "" when it is neither."""
    if re.search(r"(?i)\b(?:don't|do not|dont|never) (?:stop|quit|leave|go)\b|\bwhy\b", said):
        return ""
    return "leave" if STOP_FOLLOWING.search(said) or SENT_OFF.search(said) else "stay" if STAY_PUT.search(said) else ""


def _given_not_done(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Give the ring to Ned" is handing it over, never some other deed here that happens to name Ned."""
    if len(steps) != 1 or steps[0].get("action") != "change" or not HANDING_OVER.match(text) or text.rstrip().endswith("?"):
        return steps
    scene, deed = actions.observe(world, cid), str(steps[0].get("target") or "")
    thing = use_on._named(world, [t.id for t in scene.carried], text)[0]
    to = [p for p in scene.people if any(re.search(rf"\b{re.escape(actions.norm(n))}\b", actions.norm(text))
                                         for n in (p.name, *p.aliases))]
    if not thing or len(to) != 1 or _said(world, thing, actions.norm(deed)):
        return steps
    gives = world.module.items[thing].gives if thing in world.module.items else []
    if any(c.deed == deed and c.needs and c.needs in gives for _, c in actions._possible(world, cid)):
        return steps
    return [{"action": "give", "target": world.state.things[thing].name, "to": to[0].name}]


def giving_not_asking(said: str, got: dict) -> dict:
    """"Give Wren the mouse and ask what she saw" is a present and a question, never a request for the mouse. Nor is
    showing somebody a thing asking them to come along."""
    if got.get("act") == "come" and not COMING.search(said):
        return {**got, "act": "none", "target": ""}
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


LENDS_A_HAND = re.compile(r"(?i)^\s*(?:i )?(?:help|give (?:him|her|them|[\w']+) a hand|lend (?:him|her|them|[\w']+) a hand)\b(?! (?:me|us)\b)")


def _lends_a_hand(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Help Cormac", beside somebody who has a job there that takes two, is doing that job with them. So is climbing "with the cable",
    where the job is hauling the cable up. The reader took one for talk and the other for climbing and no more."""
    said = re.sub(r"(?i)^\s*say to [^:]{2,40}:\s*", "", text)
    if len(steps) != 1 or steps[0].get("action") not in ("talk", "other", "attempt", "climb") or "?" in text:
        return steps
    s, words = world.state, set(actions.norm(said).split())
    names = {w for e in s.things.values() if e.kind == "person" for w in actions.norm(e.name).split()}
    offered = bool(LENDS_A_HAND.search(said) or OFFERS.search(said) and not IN_RETURN.search(said))
    todo = {}
    for nid, need in world.module.needs.items():
        if nid in s.needs_met or need.who in s.gone:
            continue
        for stake, c in actions._possible(world, cid):
            if need.stake.get(stake) != c.to or need.who not in c.present or any(s.things[p].at != s.characters[cid].place for p in c.present):
                continue
            about = {w for w in actions.norm(c.deed).split() if len(w) > 3} - names
            climbed = set(actions.norm(str(steps[0].get("target") or "")).split())
            others = (words & names) - set(actions.norm(s.things[need.who].name).split())
            if offered and not others or steps[0]["action"] == "climb" and (words & about) - climbed:
                todo[c.deed] = True
    return [{"action": "change", "target": next(iter(todo))}] if len(todo) == 1 else steps


def _does_the_job(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Put the pin in the coupling": a thing in hand that a deed calls for, used on what that deed names, is the deed.
    The reader sees two things and calls it using one on the other, though the deed is listed in front of it."""
    if len(steps) != 1 or steps[0].get("action") not in FITTING or use_on.HARM.search(text) \
            or text.rstrip().endswith("?"):
        return steps
    scene = actions.observe(world, cid)
    carried = [t.id for t in scene.carried]
    tool = use_on._named(world, carried, text)[0]
    gives = world.module.items[tool].gives if tool in world.module.items else []
    rest = actions.norm(text)
    for name in sorted(use_on._names(world, tool) if tool else [], key=len, reverse=True):
        rest = rest.replace(name, " ")  # a fire hose sets nothing on fire, and the card is not the pack of cards
    target = use_on._named(world, [t.id for t in scene.items], rest)[0]
    if gives and not target and not KINDLE.search(rest) and (tried := _tried_on(world, cid, text, gives)):
        return [{"action": "change", "target": tried, "uses": tool}]
    if not gives or not target or KINDLE.search(rest):
        return steps
    fits = [c.deed for _, c in actions._possible(world, cid) if c.needs in gives and _said(world, target, actions.norm(c.deed))]
    return [{"action": "change", "target": fits[0], "uses": tool}] if len(fits) == 1 else steps


ANYBODY = re.compile(r"(?i)\b(somebody|someone|anybody)\b")
BARE_USE = re.compile(r"(?i)^\s*(?:i )?(?:use|try|test|check|consult|open|read|hold (?:up|out))\s+(?:up |out )?(?:the |my |this |that )?(?!.*\b(?:on|to|with|near|at|against|for)\b)[\w' ]{2,40}?(?: out)?(?: here| now| again)*[\s.!]*$")
TRIED = re.compile(r"(?i)^\s*(?:i )?(?:use|try|test|check|consult|open|read|hold|point|have|get|let)\b")


def reading(world: World, cid: str, tool: str) -> str:
    """What a carried thing shows here while it can do nothing: too soon, or done already. "" if it can be used, or has no use here."""
    gives, here = getattr(world.module.items.get(tool), "gives", ()), world.state.characters[cid].place
    uses = [(k, c) for k, s in world.module.stakes.items() for c in s.changes
            if c.needs and c.needs in gives and c.at == here and _said(world, tool, actions.norm(c.deed))]
    now = [(k, c) for k, c in uses if actions.holds(world, c.when)]
    if any(c.to != actions.stake_state(world, k) for k, c in now):
        return ""
    if now:
        return next((c.already for _, c in now if c.already and ANYBODY.search(c.deed)), "")
    return next((c.not_yet for _, c in uses if c.not_yet), "")


def _held_up(world: World, cid: str, text: str) -> str:
    """What to say when they try a carried thing that shows nothing yet, or do not say on whom, or ""."""
    if not TRIED.search(text):
        return ""
    scene = actions.observe(world, cid)
    tool = use_on._named(world, [t.id for t in scene.carried], text)[0]
    if not tool or use_on._named(world, [t.id for t in scene.items], text)[0]:
        return ""
    if shown := reading(world, cid, tool):
        return shown
    gives = getattr(world.module.items.get(tool), "gives", ())
    on = [c for _, c in actions._possible(world, cid) if c.needs and c.needs in gives and c.present
          and _said(world, tool, actions.norm(c.deed))]
    if not on or not BARE_USE.search(text) or _tried_on(world, cid, text, gives):
        return ""
    return f"Say who you would try the {world.state.things[tool].name} on." if scene.people else \
        f"There is nobody here to try the {world.state.things[tool].name} on."


def _tried_on(world: World, cid: str, text: str, gives: list[str]) -> str:
    """"Use the card on Tully": the deed here that takes this thing and is done to them, or to anybody, or ""."""
    said = actions.norm(text).split()
    here = actions.observe(world, cid).people
    who = [p for p in here if actions.norm(p.name).split()[0] in said]
    can = [c for _, c in actions._possible(world, cid) if c.needs in gives]
    if not who and BARE_USE.search(text):  # "use the compass", with one person there or where it does the same for anybody
        fits = [c.deed for c in can if ANYBODY.search(c.deed) and not c.present] or \
               [c.deed for c in can if c.present and len(here) == 1 and c.present == [here[0].id]]
        return fits[0] if len(set(fits)) == 1 else ""
    if len(who) > 1:  # "Priya, hold this card, with Lorna watching", "Lorna, get Priya to hold it"
        holds = lambda n: re.search(rf"\b{n} (?:(?:to|please|can|will|would|could|you|now|just) )*(?:hold|take|try|touch|grip|close|shut)\b"  # noqa: E731
                                    rf"|\b(?:give|hand|on|with) (?:the |this )?(?:\w+ )?{n}\b(?! watch| look| see| here| there)", " ".join(said))
        who = [p for p in who if holds(re.escape(actions.norm(p.name).split()[0]))]
    if len(who) != 1:
        return ""
    named = [c.deed for c in can if who[0].id in c.present and actions.norm(who[0].name).split()[0] in actions.norm(c.deed).split()]
    fits = list(dict.fromkeys(named)) or [c.deed for c in can if ANYBODY.search(c.deed)]
    return fits[0] if len(fits) == 1 else ""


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


NOT_DOING = re.compile(r"(?i)^\s*(?:i )?(?:look|examine|inspect|read|search|check|study|ask|say|tell|show|talk|go|wait|think)\b")


def _names_both(world: World, cid: str, text: str, changes: list) -> list:
    """The deeds that would be asked about first, and that work two different things this line names."""
    if NOT_DOING.search(text) or use_on.HARM.search(text) or text.rstrip().endswith("?"):
        return []
    said = actions.norm(text)
    named = [i for i in world.module.items if _said(world, i, said)]
    fits = [c for c in changes if c.confirm and sum(_said(world, i, actions.norm(c.deed)) for i in named) > 1]
    with_them = [c for c in fits if any(set(actions.norm(world.state.things[p].name).split()) & set(said.split())
                                        for p in c.present)]
    return with_them or [c for c in fits if not c.present] or fits


def _done_already(world: World, cid: str, text: str) -> str:
    target = use_on._named(world, [t.id for t in actions.observe(world, cid).items], text)[0]
    return next((c.already for k, s in world.module.stakes.items() for c in s.changes
                 if target and c.already and c.at == world.state.characters[cid].place
                 and c.to == actions.stake_state(world, k) and _said(world, target, actions.norm(c.deed))), "")


def _two_things_of_a_deed(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Hook the bell to the winch" is the deed that lifts the bell with the winch, though the bell is out of sight below.
    Only a deed that asks "go ahead?" first, so a wrong guess costs nothing."""
    if any(s.get("action") in ("talk", "change") for s in steps):
        return steps
    fits = _names_both(world, cid, text, [c for _, c in actions._possible(world, cid)])
    return [{"action": "change", "target": fits[0].deed}] if len(fits) == 1 else steps


def elsewhere(world: World, cid: str, text: str) -> str:
    """Where to stand for a deed whose two things they name from the wrong place, or ""."""
    here = world.state.characters[cid].place
    fits = _names_both(world, cid, text, [c for k, s in world.module.stakes.items() for c in s.changes
                                          if c.at and c.at != here and not c.spoken and c.to != actions.stake_state(world, k)
                                          and actions.holds(world, c.when)])
    if len({c.at for c in fits}) != 1:
        fits = _done_to_somebody(world, cid, text)
    if len({c.at for c in fits}) != 1:
        return ""
    place = world.module.places[fits[0].at].name
    return f"You would have to do that from {place[:1].lower()}{place[1:]}."


def use_on_what(world: World, cid: str, text: str) -> str:
    """"Use the compass", when several deeds here want it: ask which, rather than have a model say that nothing comes of it."""
    if not (m := re.match(r"(?i)\s*use\s+(?:the\s+|my\s+)?([\w' -]+?)[.!]*\s*$", text)):
        return ""
    said = actions.norm(m[1])
    for t in actions.observe(world, cid).carried:
        spec = world.module.items.get(t.id)
        if not spec or said not in map(actions.norm, (spec.name, *spec.aliases)):
            continue
        wants_it = [[c for c in s.changes if c.needs and c.needs in spec.gives] for s in world.module.stakes.values()]
        here = world.state.characters[cid].place  # where one of them is done, the deed itself says what is missing
        if len([x for x in wants_it if x]) > 1 and not any(c.at == here for x in wants_it for c in x):
            return f"Use the {spec.name} on what, or on whom?"
    return ""


SMALL = set("a an the to on on into in out of and or for until at it can with come is be let".split()) - {"out", "let"}


def _done_to_somebody(world: World, cid: str, text: str) -> list:
    """The deeds done to a person this line names, that ask "go ahead?" first, where that person is now."""
    if NOT_DOING.search(text) or text.rstrip().endswith("?"):
        return []
    said = set(actions.norm(text).split()) - SMALL
    out = []
    for k, stake in world.module.stakes.items():
        for c in stake.changes:
            names = {w for p in c.present for w in actions.norm(world.state.things[p].name).split()}
            if c.confirm and not c.spoken and names & said and c.at != world.state.characters[cid].place and c.to != actions.stake_state(world, k) and actions.holds(world, c.when) \
                    and all(world.state.things[p].at == c.at for p in c.present) \
                    and len((set(actions.norm(c.deed).split()) - SMALL - names) & said) > 1:
                out.append(c)
    return out


SHUTS = re.compile(r"(?i)^\s*(?:i )?(?:close|shut|tighten|fix|fit|put|attach)\b")


def not_yet(world: World, cid: str, text: str) -> str:
    """What is seen when they work the right thing before it can do anything, or when it is done already, or "". """
    if use_on.HARM.search(text) or text.rstrip().endswith("?"):
        return ""
    if shown := _held_up(world, cid, text):
        return shown
    if not WORKED.search(text) and not SHUTS.search(text):
        return ""
    if done := _done_already(world, cid, text):
        return done
    target = use_on._named(world, [t.id for t in actions.observe(world, cid).items], text)[0]
    here = world.state.characters[cid].place
    return next((c.not_yet for k, s in world.module.stakes.items() for c in s.changes
                 if target and c.not_yet and (c.already or WORKED.search(text)) and c.at == here and c.to != actions.stake_state(world, k)
                 and not actions.holds(world, c.when) and _said(world, target, actions.norm(c.deed))), "")


EATING = re.compile(r"(?i)^\s*(?:i )?(?:eat|drink|devour|swallow|chew|sip|gulp)s?\b")


MEAL = re.compile(r"(?i)^\s*(?:i )?(?:eat|have|finish)\s+(?:my |some |the |a )?(breakfast|lunch|dinner|supper|meal|food)[\s.!]*$")


def _sits_down_to_eat(world: World, cid: str, text: str) -> list[dict]:
    """"Eat lunch" is the meal the others are having, not whatever sealed tin is in your bag."""
    if not (m := MEAL.match(text)) or use_on._named(world, [t.id for t in actions.observe(world, cid).items], text)[0]:
        return []
    eating = [p.id for p in actions.observe(world, cid).people
              if (b := actions.current_block(world, p.id)) and re.search(r"(?i)\b(breakfast|lunch|dinner|supper)\b", b.doing)]
    return [{"action": "nothing", "why": f"You sit down and eat {m[1].lower()} with them." if eating
             else "Nobody is sitting down to a meal here just now."}]


def _eaten_not_broken(text: str, steps: list[dict]) -> list[dict]:
    """"Eat the eggs" is not a blow at them."""
    if not EATING.match(text):
        return steps
    return [{**s, "action": "use_up"} if s.get("action") in ("break", "hit") else s for s in steps]


ASKED_WHO = re.compile(r"(?i)^\s*(?:i )?tell\s+(\S+(?:\s\S+){0,2}?)\s+who(?:'s)?\b(?!\s+(?:i|we|you)\b)(.*)$")


def names_nobody(world: World, cid: str, text: str) -> str:
    """"Tell Pilar who is stealing the food" names no one, and was heard as a claim about the player. Returns what to
    say instead, or "". """
    if not (found := ASKED_WHO.match(text)):
        return ""
    rest = f" {actions.norm(found.group(2))} "
    names = [n for p in world.module.people.values() for n in (p.name, *p.name.split(), *p.aliases)]
    if any(f" {actions.norm(n)} " in rest for n in names):
        return ""
    return "You have not said who. Say their name."


MENDS = re.compile(r"(?i)^\s*(?:i )?(?:fix|repair|mend)\b|\bto (?:fix|repair|mend) (?:the )?")


def _mends(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Use the pin to fix the coupling" is the step that takes a pin: the reader's "repair" finds nothing broken."""
    if len(steps) != 1 or steps[0].get("action") in ("talk", "change", "move") or not MENDS.search(text) \
            or text.rstrip().endswith("?") or NOT_DOING.search(text):
        return steps
    target = use_on._named(world, [t.id for t in actions.observe(world, cid).items], text)[0]
    fits = [c.deed for _, c in actions._possible(world, cid)
            if c.needs and not c.confirm and target and _said(world, target, actions.norm(c.deed))]
    return [{"action": "change", "target": fits[0]}] if len(fits) == 1 else steps


# a thing named in full that is not here is not some other thing that is
def _not_that_one(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """"Take the radio valve", where there is no radio valve, is not the tape recorder's valve."""
    if len(steps) != 1 or steps[0].get("action") != "take":
        return steps
    scene = actions.observe(world, cid)
    near = {t.id for t in (*scene.items, *scene.carried)}
    said = f" {actions.norm(text)} "
    full = lambda i: [n for n in map(actions.norm, use_on._names(world, i)) if " " in n and f" {n} " in said]  # noqa: E731
    if any(full(i) for i in near):
        return steps
    missing = max((n for i in world.module.items if i not in near for n in full(i)), key=len, default="")
    return [{**steps[0], "target": missing}] if missing else steps


def apply(world: World, cid: str, text: str, steps: list[dict]) -> list[dict]:
    """The reader's steps, as the game will carry them out."""
    if meal := _sits_down_to_eat(world, cid, text):
        return meal
    steps = _tried_on_yourself(world, cid, text, _cuts_open(world, cid, text, _goes_where_it_says(world, text, steps)))
    steps = _which_way_it_goes(world, cid, text, steps)
    steps = _held_by_them(world, cid, text, _looks_under(world, cid, text, steps))
    if steps and steps[0].get("action") == "change" and _held_by_them(world, cid, text, []) == steps:
        return steps
    steps = _whole_things(world, text, _eaten_not_broken(text, steps))
    steps = _own_words_on_air(world, cid, text, _bare_time(world, text, steps))
    steps = _said_aloud(world, cid, text, _no_unasked_fire(steps, text))
    steps = _only_blows_that_were_typed(steps, text, actions.observe(world, cid).people)
    steps = _by_way_of(world, cid, text, _climbs_to_a_place(world, cid, _to_whom(world, cid, steps)))
    steps = _put_down(world, cid, text, _called_by_name(world, cid, text, _swap(world, cid, text, steps)))
    steps = _plays(world, cid, text, _two_things_of_a_deed(world, cid, text, steps))
    steps = _not_that_one(world, cid, text, _mends(world, cid, text, steps))
    steps = _lends_a_hand(world, cid, text, steps)
    steps = _works_it(world, cid, text, _does_the_job(world, cid, text, _following(world, text, steps)))
    steps = use_on.one_way(world, cid, text, _shown_not_given(text, _given_not_done(world, cid, text, steps)))
    steps = _words_with_the_call(text, _take_what_is_read(world, cid, text, steps))
    steps = _naming_them(world, cid, text, _knocking(world, cid, text, steps))
    steps = _said_down_the_line(world, cid, text, _no_tool_chosen_for_you(world, text, steps))
    return _threatened(world, cid, text, _take_first(world, cid, text, _as_typed(text, _examine_named(world, cid, text, steps))))

# Going at a thing to make it give way, which a reader may take for a gesture and so change nothing
FORCES = re.compile(r"(?i)\b(shoulder|kick|barge|batter|ram|bash|smash|force)(s|es|d|ed|ing)?\b|\bweight (against|into)\b|\b(dig|digs|digging|dug|(?<!the )(?<!a )(?<!snow )(?<!my )shovel)\b")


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


SMALL = {"the", "to", "that", "was", "off", "in", "under", "a", "of"}


def brings_up(said: str, name: str, matter: str) -> bool:
    """Selling somebody's secret cannot be taken back, so the player has to have named them or it. "I'm not going to sell you
    out" was once read as the sale of another person's."""
    return bool(({*actions.norm(name).split(), *actions.norm(matter).split()} - SMALL) & set(actions.norm(said).split()))


HINTING = re.compile(r"(?i)\b(?:you know|if|imagine|wonder\w*|shame|pity|nobody|no one|anyone|anybody|somebody|someone|everybody|everyone|else|tell|telling|told|hear|heard|"
                     r"say|saying|keep|secrets?|quiet|hush|mum|safe|worry|promise|word|between|cover|help|vote)\b")


def only_states_it(said: str) -> bool:
    """Somebody's secret put to them as a bare fact is no promise to keep it and no threat to tell it. "Your log says the drill
    dropped into a hollow" was once read as the player giving their word to keep quiet."""
    return not HINTING.search(said)
