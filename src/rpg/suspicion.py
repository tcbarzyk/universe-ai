"""Who suspects whom, why, and what they do about it without being asked (D-071).

A town writes reasons: something somebody saw or knows that tells against somebody, in the words they would say it in.
Each person weighs the reasons they have. They tell each other, take in what they are shown, go and have it out with
whoever they suspect most, and vote when they are all asked for a name. Code decides all of it, so a model never makes
up evidence: it only gives a voice to somebody's own reasons.
"""

from __future__ import annotations

import random
import re

from . import accuse, actions, agency
from .save import World
from .world import Event

SUSPECTS = 2  # how much it takes to have somebody in mind
CLOSE = 5  # and for whoever they suspect to feel it
ACTS = 4  # and to do something about it, or to refuse to be alone with them
LAG = 30  # minutes between one person's telling somebody and their telling another
APART = 45  # minutes between one person's going for another and the next
CLEARED = -3
OWNED = 5  # what it counts for, at least, when somebody owns up to something grave (a clue that `admits`)
PLAYER = "player"

ASKS = re.compile(
    r"(?i)\b(suspect\w*|theor(?:y|ies)|who (?:do|would|did) you (?:think|trust|reckon|blame|believe)|do you trust|don'?t you trust|"
    r"any (?:ideas?|thoughts?|guesses)|(?:what|who)(?:'s| is| are)? (?:do )?you(?:r)? (?:think(?:ing)?|reckon|make of|opinion|guess|take)|"
    r"what do you (?:think|make|reckon)|who (?:is|was|could|might)(?: it)?(?: be)?\s*\??$|anyone (?:acting|seem\w*|been) \w+|"
    r"who(?:'?s| is| has)(?: been)? acting|(?:what'?s|what is) (?:going on|up|the matter|wrong) with (?!(?:the|this|that|these|those|your|his|her|their|my|our|it)\b|\w+'s\b|\w+ \w+'s\b)|"
    r"notice(?:d)? (?:any\w*|something)|(?:seen|heard) any(?:thing|one|body) (?:odd|strange|weird|suspicious|funny|off))")
# "what do you make of the plane?" is about the plane: whom they suspect is no answer to it
OF_A_THING = re.compile(r"(?i)\byou (?:think|thinking|reckon|make) (?:of|about) (?:the|your|his|her|their|my|our|its|those|these) "
                        r"(?!(?:others?|rest|people|crew|lot|team)\b)")
SAW = re.compile(r"(?i)\b(?:about|saw|see|seen|think|trust|reckon|suspect\w*|against|make of|know|notice\w*|heard?|doing|going on with|wrong with|up with|up to)\b")
FILLER = set("i id i'd ill we we'd think thinking reckon say said suspect guess choose pick it its it's is was must be has to got gotta definitely probably "
             "maybe tell to lets just well um er ok okay fine sorry but my answer name the one".split())
NOBODY = re.compile(r"\b(nobody|no one|noone|none|neither)\b")
VOTE = re.compile(r"(?i)^\W*(?:say(?: to [^:]{1,40})?:\s*)?(?:i(?:'?ll| will)?\s+)?(?:vote|my vote(?:'s| is)?|lock up|i say|i pick|i choose)\b(?:\s+(?:for|to lock up|goes to|on|is))?\s*:?\s*(?P<who>.*)$")


def _own(world: World, cid: str) -> str:
    return PLAYER if cid in world.state.characters else cid


def name(world: World, who: str) -> str:
    if who == PLAYER:
        return next(iter(world.state.characters.values())).name if world.state.characters else "the player"
    return world.state.things[who].name


def words(world: World, text: str) -> str:
    return text.replace("{player}", name(world, PLAYER))


def _out(world: World, who: str) -> bool:
    """No longer among them: gone, or shut in for good."""
    return who != PLAYER and (who in world.state.gone or world.state.errands.get(who, ["", 0])[1] >= actions.KEPT_IN)


def held(world: World, pid: str) -> list[dict]:
    """The reasons this person has that still count, latest last."""
    m = world.module
    return [h for h in world.state.suspects.get(pid, []) if not _out(world, h["of"]) and h["of"] != pid
            and (h["key"] not in m.reasons or actions.holds(world, m.reasons[h["key"]].when))]


def explained(world: World, pid: str, h: dict) -> bool:
    """Has this person heard what was really behind it? It still weighs with them, but it is no longer what they say."""
    spec = world.module.reasons.get(h["key"])
    if not spec or not spec.answered:
        return False
    return any(o["key"] == f"owned:{spec.answered}" or (r := world.module.reasons.get(o["key"])) and spec.answered in r.seen
               for o in world.state.suspects.get(pid, []))


def old_news(world: World, cid: str, h: dict) -> bool:
    """Has the player heard this already, from anybody?"""
    spec = world.module.reasons.get(h["key"])
    return h["key"] in world.state.heard_against.get(cid, []) or bool(spec and spec.tells and spec.tells in world.state.characters[cid].clues)


def score(world: World, pid: str, of: str) -> int:
    return sum(h["by"] for h in held(world, pid) if h["of"] == of)


def about(world: World, text: str) -> bool:
    """Do these words name anybody?"""
    said = f" {actions.norm(text)} "
    return any(f" {actions.norm(world.state.things[p].name.split()[0])} " in said for p in world.module.people)


def top(world: World, pid: str) -> tuple[str, int, dict] | None:
    """(whom they suspect most, how much, their best reason), or None. Being fond of somebody weighs against it."""
    if pid not in world.module.people:
        return None
    out = []
    mine = held(world, pid)
    fond = world.module.people[pid].feels
    for of in dict.fromkeys(h["of"] for h in mine):
        theirs = [h for h in mine if h["of"] == of]
        total = sum(h["by"] for h in theirs) - max(0, fond.get(of, 0) - 1)
        if total >= SUSPECTS:
            # nobody weighs things quite the same from one game to the next
            total += random.Random(f"{world.state.seed}:{pid}:{of}").choice((0, 0, 1, 2))
            out.append((total, len(out), of, max(reversed(theirs), key=lambda h: (h["by"] > 0, not explained(world, pid, h), h["by"]))))
    if not out:
        return None
    total, _, of, best = max(out, key=lambda x: x[:2])
    return of, total, best


def pressed(world: World, who: str) -> bool:
    """Is anybody getting close to them? Somebody has them down as the likeliest, and is sure of it, or the player has accused them to their face."""
    if any(b.get("harms") and b.get("about") == who for b in world.state.beliefs.get(who, [])):
        return True
    return any((mine := top(world, p)) and mine[0] == who and mine[1] >= CLOSE for p in world.module.people if p not in world.state.gone and p != who)


def was_onto(world: World) -> None:
    """Once it is known that somebody was killed, the others think of whom that one had suspected."""
    for move in world.module.moves.values():
        if not move.kills or not move.onto:
            continue
        for dead in (p for p, known in actions.the_dead(world).items() if known and p in move.draws):
            sure = {h["of"]: score(world, dead, h["of"]) for h in held(world, dead)}
            for of in sorted((o for o, n in sure.items() if n > 0), key=lambda o: (-sure[o], o))[:2]:
                say = move.onto.replace("{dead}", _first(world, dead)).replace("{who}", _first(world, of))
                for p in world.module.people:
                    if p not in world.state.gone and _awake(world, p):
                        take_up(world, p, f"onto:{dead}:{of}", of, 2, say)


def _first(world: World, who: str) -> str:
    return name(world, who).split()[0]


RESENTS = ["{} came and accused me to my face. I'd like to know why they are in such a hurry.",
           "I've had {} in front of me, telling me it was me. People who are sure that fast worry me.",
           "{} has already made up their mind that it's me. Who does that help, if they're wrong?",
           "{} pointed at me before anybody had pointed at them. I noticed that."]


def resents(world: World, of: str) -> str:
    """What somebody says of whoever accused them: not in words that another person here is using already."""
    used = [h["say"] for held in world.state.suspects.values() for h in held if h["key"].startswith("accused:")]
    counts = [sum(re.fullmatch(re.escape(r).replace(r"\{\}", ".+"), u) is not None for u in used) for r in RESENTS]
    return RESENTS[counts.index(min(counts))].format(name(world, of))


def take_up(world: World, pid: str, key: str, of: str, by: int, say: str, source: str = "") -> bool:
    """Somebody has this against somebody from now on. False if they had it already, or it is about them."""
    if pid == of or pid not in world.module.people or any(h["key"] == key for h in world.state.suspects.get(pid, [])):
        return False
    world.commit(Event(type="suspects", data={"person": pid, "key": key, "of": of, "by": by, "say": say, "from": source}))
    return True


def pass_on(world: World, pid: str, reason: dict, source: str) -> bool:
    """Somebody hears it from somebody else, and will put it as a thing they were told."""
    key, by = reason["key"], reason["by"]
    if key.startswith("accused:") or by < 0 and key.startswith("said:"):  # that is between the two of them
        return False
    spec = world.module.reasons.get(key)
    say = words(world, spec.told or spec.say) if spec else reason["say"]
    return take_up(world, pid, key, reason["of"], max(1, by - 1) if by > 0 else by, say, source)


def _awake(world: World, pid: str) -> bool:
    s = world.state
    return bool(s.things[pid].at) and pid not in s.gone and not actions.confined(world, pid) \
        and agency.free_at(world, pid, s.minute) == s.minute


def _around(world: World, place: str) -> list[str]:
    return [p for p in world.module.people if world.state.things[p].at == place and _awake(world, p)]


def come_up(world: World) -> None:
    """What people have noticed for themselves by now."""
    was_onto(world)
    for key, r in world.module.reasons.items():
        if world.state.minute - world.module.start_minute < r.after or not actions.holds(world, r.when):
            continue
        if r.loose and world.state.kept_last.get(r.of, -1) >= world.module.start_minute + r.after - 12 * 60:
            continue  # they were locked in when they are supposed to have been about
        for pid in r.who:
            if pid not in world.state.gone and not _out(world, pid):
                take_up(world, pid, key, r.of, r.by, words(world, r.say))


def shown(world: World, cid: str, keys: list[str], hearers: list[str]) -> list[str]:
    """Evidence put in front of people is taken in by everybody who sees it."""
    out = []
    for pid in hearers:
        before = top(world, pid)
        for key, r in world.module.reasons.items():
            if set(keys) & set(r.seen) and actions.holds(world, r.when):
                take_up(world, pid, key, r.of, r.by, words(world, r.told or r.say), PLAYER)
        out += _changed(world, pid, before)
    return out


def _changed(world: World, pid: str, before) -> list[str]:
    after = top(world, pid)
    if after and (not before or before[0] != after[0]):
        return [f"{name(world, pid)} now suspects {'you' if after[0] == PLAYER else name(world, after[0])} most."]
    return []


def told(world: World, cid: str, pid: str, about: str, claim: str, backing: int, harms: bool, keys: list[str]) -> list[str]:
    """The player has talked somebody round. What they say of a person counts with that person's judge."""
    before = top(world, pid)
    about = PLAYER if about == cid else about
    if about and about != pid:
        named = any(claim.startswith(w) for p in world.module.people for w in name(world, p).split())
        said = f"{world.state.characters[cid].name} says that {claim if named else claim[:1].lower() + claim[1:]}".rstrip(". ") + "."
        take_up(world, pid, f"said:{claim}", about, 2 + min(backing, 2) if harms else CLEARED, said, PLAYER)
    return shown(world, cid, keys, [pid]) or _changed(world, pid, before)


def _aloud(text: str) -> str:
    """A clue as somebody would say it at the table, and not as it is written in the journal."""
    return text.rstrip(".").replace(" admits that ", " has admitted that ", 1)


def caught(world: World, cid: str, pid: str, lie: str, hearers: list[str], truth: str = "") -> list[str]:
    """Everybody there when somebody is caught in a lie holds it against them. `truth` is what they owned up to, if they
    did. If it is grave, it outweighs whatever was only guessed at before, except with those who are fond of them."""
    out, clues = [], world.module.clues
    for p in hearers:
        before = top(world, p)
        if truth:
            by = 2
            if clues[truth].admits:
                by = OWNED
                if before and before[0] != pid and world.module.people[p].feels.get(pid, 0) < 2:
                    by = max(by, before[1] + 1 - score(world, p, pid))
            take_up(world, p, f"owned:{truth}", pid, by, f"{_aloud(clues[truth].text)}. That is not what {name(world, pid)} told us at first.")
        else:
            take_up(world, p, f"lied:{lie}", pid, 2, f"{name(world, pid)} lied to us. {clues[lie].text.rstrip('.')}, and it is not so.")
        out += _changed(world, p, before)
    return out


def air(world: World, cid: str, pid: str, reason: dict) -> list[str]:
    """The player has heard it from them: it goes in the journal, with whatever it tells."""
    world.commit(Event(type="aired", character=cid, data={"person": pid, "key": reason["key"], "of": reason["of"],
                                                         "say": reason["say"]}))
    spec = world.module.reasons.get(reason["key"])
    if spec and spec.tells and pid in spec.who and spec.tells not in world.state.characters[cid].clues:
        return [actions.learn(world, cid, spec.tells)]
    return []


def spread(world: World, cid: str) -> list[dict]:
    """People standing together tell each other what they think. What is said in front of the player is heard."""
    s, here, out, busy = world.state, world.state.characters[cid].place, [], set(actions.seated(world))
    if accuse.decided(world):  # nobody is still guessing
        return out
    for pid in world.module.people:
        if pid in busy or not _awake(world, pid) or s.minute - s.whispered.get(pid, -LAG) < LAG or not (mine := top(world, pid)):
            continue
        of, _, best = mine
        near = [p for p in _around(world, s.things[pid].at) if p not in busy | {pid, of}
                and not any(h["key"] == best["key"] for h in s.suspects.get(p, []))]
        if not near or of != PLAYER and s.things[of].at == s.things[pid].at or of == PLAYER and s.things[pid].at == here:
            continue  # not to their face
        other = random.Random(f"{s.seed}:{pid}:{s.minute}").choice(near)
        busy |= {pid, other}
        world.commit(Event(type="whispered", data={"person": pid, "to": other}))
        pass_on(world, other, best, pid)
        actions.remember(world, cid, other, f'{name(world, pid)} said this to you about {name(world, of)}: "{best["say"]}"')
        if s.things[pid].at == here and not old_news(world, cid, best):  # once is enough to hear it, whoever says it
            out.append({"t": f'\n\n{name(world, pid)} says to {name(world, other)}, not quite quietly enough: "{best["say"]}"'})
            out += [{"notice": n} for n in air(world, cid, pid, best)]
    return out


def act(world: World, cid: str) -> tuple[str, dict] | None:
    """Whoever is sure enough goes and has it out with the one they suspect. Returns (who, reason) if that is the player."""
    s = world.state
    if s.running or s.ending is not None or accuse.decided(world) or s.minute - s.last_pressed < APART:
        return None
    sure = sorted(((t[1], pid, t) for pid in world.module.people if _awake(world, pid) and (t := top(world, pid)) and t[1] >= ACTS), reverse=True)
    for _, pid, (of, _, best) in sure:
        if best["key"].startswith(("feud:", "accused:")) and of != PLAYER:
            continue  # they have had it out already: it is why they are not speaking
        had_out = {x.split("|", 1)[1] for x in s.pressed}  # one of them having it out with somebody over a thing is enough
        fresh = [h for h in held(world, pid) if h["of"] == of and h["by"] > 0 and f"{of}|{h['key']}" not in had_out and not explained(world, pid, h)
                 and not h["key"].startswith(("feud:", "accused:"))]
        if f"{of}|{best['key']}" in had_out and fresh:
            best = max(reversed(fresh), key=lambda h: h["by"])
        if f"{of}|{best['key']}" in had_out or any(p["who"] == pid for p in s.plans):
            continue
        if of == PLAYER:
            here = s.characters[cid].place
            if world.module.places[here].wild or world.module.places[here].dark or cid in s.held_until or not agency.reachable(world, s.things[pid].at, here):
                continue
        elif not _awake(world, of) or of in actions.seated(world) or not agency.reachable(world, s.things[pid].at, s.things[of].at):
            continue
        world.commit(Event(type="pressed", data={"person": pid, "of": of, "key": best["key"]}))
        if of == PLAYER:
            world.commit(Event(type="sought", character=cid, data={"who": pid, "at": s.characters[cid].place, "until": s.minute + 20}))
            return pid, best
        there = s.things[of].at == s.things[pid].at
        world.commit(Event(type="intends", data={
            "person": pid, "act": "confront", "target": of, "text": best["say"], "from": name(world, pid), "now": not there, "matter": "",
            "force": 0, "about": of, "hearsay": True, "own": True, "key": best["key"], "due": s.minute + (0 if there else agency.hurry(world, pid, s.things[of].at))}))
        take_up(world, of, f"accused:{pid}", pid, 1, resents(world, pid))
        for p in _around(world, s.things[of].at):
            pass_on(world, p, best, pid)
        return None
    return None


def settle(world: World, pid: str, of: str, key: str) -> dict:
    """How it ends when somebody has it out with another over something they have against them. It always ends in something
    (D-086): they own up, are believed, point at somebody else, agree to leave each other be, or fall out."""
    s, m, clues = world.state, world.module, world.module.clues
    dice, spec = random.Random(f"{s.seed}:{pid}:{of}:{key}:how"), m.reasons.get(key)
    roll, nerve = dice.randint(1, 6) + dice.randint(1, 6), m.people[of].bold
    keys = [k for k in (spec.tells, *(spec.seen if len(spec.seen) == 1 else [])) if k] if spec else []
    got = {"own": True, "evidence": keys[0] if keys else "", "truth": "", "say": ""}
    done = {a["truth"] for a in s.admitted.get(of, [])}
    truth = next((k for k, c in clues.items() if c.source == of and c.catches and not c.admits and k not in done
                  and actions.holds(world, c.when) and c.enough(keys)), "")  # what settles the story is left for the player to get
    if truth and roll - nerve >= 8:
        world.commit(Event(type="admitted", data={"person": of, "truth": truth, "to": pid}))
        take_up(world, pid, f"owned:{truth}", of, 2, f"{_aloud(clues[truth].text)}. That is not what {name(world, of)} told us at first.")
        return got | {"how": "owned", "truth": truth, "say": clues[truth].say or clues[truth].text}
    answer = next((a for a in m.answers if a.who == of and set(keys) & set(a.to) and actions.holds(world, a.when)), None)
    back = [h for h in held(world, of) if h["of"] == pid and h["by"] > 0 and not h["key"].startswith("accused:")]
    other = top(world, of)
    other = other if other and other[0] != pid and not any(h["key"] == other[2]["key"] for h in s.suspects.get(pid, [])) else None
    proof = max((h["by"] for h in held(world, pid) if h["key"] == key), default=0) > ACTS  # nobody is talked out of what they saw proved
    if back and roll <= 5 and not proof:
        for a, b in ((pid, of), (of, pid)):
            take_up(world, a, f"truce:{b}:{key}", b, -2, f"{name(world, b)} and I have had it out, and have agreed to leave each other alone.")
        return got | {"how": "truce", "with": back[-1]["say"]}
    if other and roll <= 8 and not proof:
        pass_on(world, pid, other[2], of)
        take_up(world, pid, f"eased:{key}", of, -2, f"I had that out with {name(world, of)}, and it's somebody else I should be looking at.")
        return got | {"how": "turned", "to": other[0], "with": other[2]["say"], "key": other[2]["key"]}
    if answer and roll <= 9 and not proof:
        take_up(world, pid, f"eased:{key}", of, -2, f"I had that out with {name(world, of)}, and I believe what they told me.")
        return got | {"how": "believed", "say": answer.say}
    for a, b, say in ((pid, of, f"I asked {name(world, of)} straight out, and got nothing but shouting."),
                      (of, pid, f"{name(world, pid)} as good as called me a liar to my face, and I'm not forgetting it.")):
        take_up(world, a, f"feud:{b}:{key}", b, 2, say)
        world.commit(Event(type="felt", data={"person": a, "toward": b, "delta": -2}))
    return got | {"how": "feud", "say": ""}


def came_of(world: World, pid: str, of: str, got: dict) -> str:
    """The same, for the player: what anybody could tell from how the two of them are with each other afterwards."""
    a, b = name(world, pid), name(world, of)
    return {"owned": f"{b} has owned up to something. Ask either of them about it.",
            "truce": "They have agreed to leave each other alone, and neither will say why.",
            "turned": f"{a} has come away with an eye on {name(world, got['to']) if got.get('to') else 'somebody else'} instead.",
            "believed": f"{a} believes {b} now.",
            "feud": "It ended in shouting, and they are not speaking to each other."}[got["how"]]


# ---- when everybody is asked for a name ----

def _stage(world: World):
    run = world.state.running
    return world.module.happenings[run["id"]].stages[run["stage"]] if run and not actions.overtaken(world, run["id"]) else None


def asking(world: World, cid: str) -> bool:
    """Is the player being asked for a name, here and now?"""
    run, stage = actions.attending(world, cid), _stage(world)
    return bool(run and stage and stage.votes == "ask")


def awaited(world: World, cid: str) -> bool:
    """Is the count waiting for the player's name?"""
    return asking(world, cid) and world.state.votes.get(cid, {}).get("key") != world.state.running["key"]


def choices(world: World, cid: str) -> list[str]:
    run = world.state.running
    there = [p for p in actions.seated_in(world, run) if world.state.things[p].at == world.state.characters[cid].place]
    return [*(f"vote for {name(world, p)}" for p in there), "vote for nobody"]


def _bare(world: World, text: str) -> str | None:
    if "?" in text:
        return None
    words_ = actions.norm(re.sub(r"[’']", "", text)).split()
    names = {w for p in actions.seated_in(world, world.state.running) for n in (name(world, p), *world.module.people[p].aliases)
             for w in actions.norm(n).split()}
    asker = set(actions.norm(name(world, _stage(world).asks)).split()) if _stage(world).asks else set()
    filler = {w.replace("'", "") for w in FILLER}
    left = [w for w in words_ if w not in filler]
    if len(left) > 1 and left[0] in asker:  # said to whoever is asking
        left = left[1:]
    rest = " ".join(left)
    if left and all(w in names for w in left) or re.fullmatch(r"(?:nobody|no one|noone|none(?: of (?:them|us|you))?)", rest):
        return rest
    return None


def ballot(world: World, cid: str, text: str) -> bool | None:
    """A vote, if the words are one: True once it is cast, False if they name nobody who can be voted for, None if it is no vote."""
    if found := VOTE.match(text):
        said = f" {actions.norm(found['who'])} "
    else:  # just a name, or "I think it's" and a name, is an answer to what was asked. More than that is talk
        bare = _bare(world, text)
        if bare is None:
            return None
        said = f" {bare} "
    picked = [p for p in actions.seated_in(world, world.state.running)
              if any(f" {actions.norm(n)} " in said for n in (name(world, p), *world.module.people[p].aliases, *name(world, p).split()))]
    if len(set(picked)) != 1 and not NOBODY.search(said):
        return False
    world.commit(Event(type="voted", character=cid, data={"for": picked[0] if picked else "", "key": world.state.running["key"]}))
    return True


GRUDGES = ("accused:", "feud:")  # between two of them, and nothing to do with who did it
STANDS = ["It's still {} for me. You've all heard why.", "I've said who I think it is, and I haven't changed my mind. {}.",
          "{}. I'm not going through it all again.", "Nothing I've heard since makes me think it's anybody but {}."]

ALL_THE_SAME = ["But it's still {} for me.", "But if you want a name from me, {}."]


# in the middle of an uproar nobody gives a reason that has nothing to do with whom they are shouting at
SHOUTS = ["It's {0}! It's got to be {0}!", "Ask {0}! Why is nobody asking {0}?", "{0}! I'm telling you, it's {0}!", "Get {0} away from me!"]


def _your(world: World, of: str) -> str:
    return name(world, of).split()[0]


def round_of(world: World, cid: str, here: bool, limit: int = 4) -> list[dict]:
    """Everybody at the table says what they think. Those who hear it take it in."""
    out, said, used, stood, sore, turned = [], set(), [], 0, False, 0
    loud = bool(world.module.happenings[world.state.running["id"]].minds)
    there = [p for p in actions.seated_in(world, world.state.running) if world.state.things[p].at == world.module.happenings[world.state.running["id"]].at]
    for _, pid in sorted(((-t[1], p) for p in there if (t := top(world, p))), key=lambda x: x[0])[:limit]:
        of, _, _ = top(world, pid)
        mine = [h for h in held(world, pid) if h["by"] > 0 and h["key"] not in said and not (here and h["key"].startswith("said:")) and not explained(world, pid, h)
                and f"{pid}|{h['key']}" not in world.state.argued and not (here and old_news(world, cid, h))
                and not (sore and h["key"].startswith(GRUDGES))]  # one of them saying they were accused is enough
        if loud:
            mine = [h for h in mine if h["of"] == of and not h["key"].startswith(GRUDGES)]
        if not mine:  # nothing that has not been gone over already: they say where they stand, and leave it at that
            if here and stood < (4 if loud else 2):
                line = random.Random(f"{world.state.seed}:{pid}:{world.state.minute}").choice([x for x in (SHOUTS if loud else STANDS) if x not in used])
                used.append(line)
                line = line.format(_your(world, of))
                stood += 1
                actions.record(world, f'{name(world, pid)} said: "{line}"')
                out.append({"t": f'\n\n{name(world, pid)}: "{line}"'})
            continue
        # whom they suspect most, and what they saw themselves, come first
        best = max(reversed(mine), key=lambda h: (not h["key"].startswith(GRUDGES), h["of"] == of, h["from"] == "", h["by"]))
        sore = sore or best["key"].startswith(GRUDGES)
        said.add(best["key"])
        world.commit(Event(type="argued", data={"person": pid, "key": best["key"]}))
        for p in there:
            pass_on(world, p, best, pid)
        line = best["say"]
        if here and best["of"] != of and not best["key"].startswith(GRUDGES):  # or they would seem to be naming this one, and then name another
            line += " " + ALL_THE_SAME[turned % len(ALL_THE_SAME)].format(_your(world, of))
            turned += 1
        actions.record(world, f'{name(world, pid)} said: "{line}"')
        if here:
            out.append({"t": f'\n\n{name(world, pid)}: "{line}"'})
            out += [{"notice": n} for n in air(world, cid, pid, best)]
    return out


def tally(world: World, cid: str, key: str, there: list[str], here: bool) -> tuple[dict[str, str], str]:
    """(who names whom, who is to be locked in). More than anybody else, and at least three hands."""
    votes = {}
    for pid in there:
        t = top(world, pid)
        votes[pid] = t[0] if t else ""
        if (word := world.state.pledges.get(pid)) and not _out(world, word["of"]):  # they gave the player their word (D-083)
            votes[pid] = word["of"]
    if here and (mine := world.state.votes.get(cid)) and mine["key"] == key:
        votes[PLAYER] = mine["for"]
    counts = {of: sum(v == of for v in votes.values()) for of in set(votes.values()) - {""}}
    for pid in there:  # whoever has something to hide goes with the crowd, so long as it is not coming for them
        when = world.module.cunning.get(pid)
        others = {of: n for of, n in counts.items() if of not in (pid, votes[pid])}
        if when is not None and pid not in world.state.pledges and actions.holds(world, when) and others and max(others.values()) >= max(2, counts.get(votes[pid], 0)):
            counts[votes[pid]] = counts.get(votes[pid], 0) - 1
            votes[pid] = max(sorted(others), key=others.get)
            counts[votes[pid]] += 1
    counts = {of: n for of, n in counts.items() if n > 0}
    most = max(counts.values(), default=0)
    leaders = [of for of, n in counts.items() if n == most]
    return votes, leaders[0] if most >= 3 and len(leaders) == 1 else ""


def count(world: World, cid: str, key: str, there: list[str], here: bool) -> list[dict]:
    """The names are counted, and whoever has most of them is locked in until morning."""
    votes, chosen = tally(world, cid, key, there, here)
    world.commit(Event(type="counted", data={"key": key, "votes": votes, "chosen": chosen}))
    out = []
    if here:
        lines = [f"{'You' if p == PLAYER else name(world, p)}: {('you' if of == PLAYER else name(world, of)) if of else 'nobody'}" for p, of in votes.items()]
        out.append({"notice": "The names given. " + ". ".join(lines) + "."})
        if not votes.get(PLAYER, "-") and world.module.law in there:
            out.append({"t": f"{_first(world, world.module.law)} waits, in case you have more to say. You do not, and \"nobody\" goes down beside your name.\n\n"})
    if not chosen or chosen == PLAYER and not here:
        return out + [{"notice": "Nobody has enough names against them. Nobody is locked in tonight." if here else
                       "Word reaches you: they asked everybody for a name, and could not agree on one."}]
    room = world.module.places[world.module.lockup].name
    small_hours = world.state.minute % 1440 < agency.SERVED - 120  # before dawn, "until morning" is this one
    morning = (world.state.minute // 1440 + (not small_hours)) * 1440 + agency.SERVED - 60
    by = world.module.law
    if chosen == PLAYER:
        world.commit(Event(type="detained", character=cid, data={"at": world.module.lockup, "until": morning, "by": by}))
        return [*out, {"notice": f"They have chosen you. You are locked in {_the(room)} until morning. You can wait it out, or try to break out."}]
    world.commit(Event(type="locked_up", data={"who": chosen, "at": world.module.lockup, "until": morning}))
    text = f"{name(world, chosen)} is locked in {_the(room)} until morning."
    if here and (seen := world.module.people[chosen].taken):
        out.append({"t": seen})
    return [*out, {"notice": text if here else f"Word reaches you: they asked everybody for a name. {text}"}]


def _the(place: str) -> str:
    return place[0].lower() + place[1:] if place.startswith("The ") else place


def missed(world: World, cid: str) -> list[dict]:
    """They ask for names whether or not the player was there to give one."""
    out = []
    for key in world.state.over:
        h = world.module.happenings[key.split("@")[0]]
        if key in world.state.counted or not any(st.votes == "count" for st in h.stages):
            continue
        there = [p for p in dict.fromkeys(p for st in h.stages for p in st.present) if p in world.module.people
                 and p not in world.state.gone and not actions.confined(world, p)]
        out += count(world, cid, key, there, False)
    return out


# ---- what those who speak for them are told ----

def lines(world: World, pid: str) -> list[str]:
    """For somebody's sheet: whom they suspect and why, so that they always have something to say when asked."""
    if pid not in world.module.people or not world.module.reasons or world.state.ending is not None or accuse.decided(world):
        return []  # once it is settled nobody is still guessing
    out = []
    if mine := top(world, pid):
        of, total, best = mine
        player = next(iter(world.state.characters), "")
        gone_over = lambda h: bool(player) and old_news(world, player, h) or explained(world, pid, h)
        rest = [h["say"] for h in held(world, pid) if h["of"] == of and h is not best and h["by"] > 0 and not gone_over(h)][-2:]
        out.append(f"The one you suspect {'most' if total >= ACTS else 'a little, more than anybody else'} is {name(world, of)}. "
                   f"Your reason, as you would put it: \"{best['say']}\"" + "".join(f' And: "{r}"' for r in rest)
                   + (f" {name(world, PLAYER)} has heard that one already. You do not tell it again: a word or two is enough to remind them, and you go on to "
                      "how sure you are, what else could explain it, or what would settle it. You make up no evidence." if gone_over(best) else
                      " Asked what you think, you say so outright and argue for it, and you make up no evidence."))
        if of == PLAYER:
            out.append("So you are guarded with them, watch their hands, and do not want to be alone with them.")
        others = [h for h in held(world, pid) if h["of"] != of and h["by"] > 0 and not gone_over(h)][-2:]
        out += [f"You also have this against {name(world, h['of'])}: \"{h['say']}\"" for h in others]
    else:
        out.append("You have nobody in particular in mind yet. Asked what you think, you say so, and say which of the things known here bothers you most and what you would look into.")
    doubters = [p for p in world.module.people if p != pid and (t := top(world, p)) and t[0] == pid and f"{p}|{pid}" in {x.rsplit("|", 1)[0] for x in world.state.pressed}]
    out += [f"{name(world, p)} has accused you to your face, and it rankles." for p in doubters]
    return out


def asked(world: World, cid: str, pid: str, text: str) -> tuple[dict | None, str]:
    """Asked what they think: (the reason they give, what their answer must have in it). Nothing is on record until they
    have said it (`air`): on their sheet as already told, it would be left out of the very answer that tells it."""
    if pid not in world.module.people or not world.module.reasons or accuse.decided(world):
        return None, ""
    said = f" {actions.norm(text)} "
    about = [h for h in held(world, pid) if h["by"] > 0 and not explained(world, pid, h) and h["of"] != PLAYER and SAW.search(text)
             and any(f" {actions.norm(n)} " in said for n in name(world, h["of"]).split())]
    if about:  # asked about somebody by name, they say what they have against that one
        best = max(reversed(about), key=lambda h: (not old_news(world, cid, h), h["from"] == "", h["by"]))
        of = best["of"]
    elif ASKS.search(OF_A_THING.sub(" ", text)) and (mine := top(world, pid)):
        of, _, best = mine
    else:
        return None, ""
    if old_news(world, cid, best):  # something against the same one that the player has not heard is better than the same thing again
        fresh = [h for h in held(world, pid) if h["of"] == of and h["by"] > 0 and not old_news(world, cid, h) and not explained(world, pid, h)
                 and not h["key"].startswith(GRUDGES)]
        best = max(reversed(fresh), key=lambda h: h["by"]) if fresh else best
    who = "the person they are speaking to" if of == PLAYER else name(world, of)
    if heard(world, cid, pid, best):
        must = (f"suspects {who}, and says so. The player has heard the reason already. They do not recite it again, and at most "
                "name it in three or four words: they answer what is asked about it now, such as how sure they are, what else could explain it, or what bothers them most")
    else:
        must = f"says outright that they suspect {who}, and gives this reason in full, in their own words: {best['say']}"
    latest = held(world, pid)[-1]
    if latest["key"].startswith("owned:") and latest["of"] != of:  # they cannot be asked right after it and not mention it
        must += f" They also say what they make of what they have just heard, and why it has not changed their mind: {latest['say']}"
    return best, must


def heard(world: World, cid: str, pid: str, reason: dict) -> bool:
    """Has the player had this from them just now, or from anybody else before?"""
    return old_news(world, cid, reason) or world.state.aired.get(cid, {}).get(pid, {}).get("say") == reason["say"]


def journal(world: World, cid: str, pid: str) -> list[str]:
    """What the player has heard this person say against anybody."""
    seen = world.state.aired.get(cid, {}).get(pid)
    if not seen:
        return []
    return [f"Suspects {'you' if seen['of'] == PLAYER else name(world, seen['of'])}: \u201c{seen['say']}\u201d"]


SHOWS = {-3: "hostile to you", -2: "angry with you", -1: "wary of you", 1: "warming to you", 2: "likes you", 3: "trusts you"}


def shows(world: World, pid: str, cid: str) -> str:
    """What the player can see of how somebody takes them, in a word or two; "" for nothing in particular, or asleep. It is
    what a try at persuading them is weighed with."""
    block = actions.current_block(world, pid)
    if pid not in world.module.people or block and block.state == "asleep":
        return ""
    return "suspects you" if wary(world, pid, cid) else SHOWS.get(world.state.regard_of(pid, cid), "")


def wary(world: World, pid: str, cid: str) -> int:
    """How much less somebody will do for a player they suspect."""
    mine = top(world, pid)
    return -min(4, mine[1]) if mine and mine[0] == PLAYER else 0
