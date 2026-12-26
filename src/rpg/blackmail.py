"""Blackmail: "do this, or I tell".

A threat of exposure is weighed by what stands behind it, not by what the player is carrying: whether it is so, what
they can show for it, who would hear and how much nerve the person has. Telling it to somebody spends it.
"""

from __future__ import annotations

from . import rules, actions, agency, favours, sway, phones
from .save import World
from .world import Event

SO = {"supports": 2, "unknown": -2, "contradicts": -4}  # is it so, going by what they themselves know
COST = {"task": 2, "silence": 0, "answer": 1, "errand": 1, "go": 1, "come": 1, "money": 2, "give": 2, "open": 3}
NEAR = 3  # how far short they may fall and still only be stalling
EVERYONE = "everyone"


def is_one(got: dict) -> bool:
    return bool(got.get("threat") and str(got.get("tell") or "").strip())


def _ask(world: World, pid: str, got: dict) -> tuple[str, str]:
    """(what kind of thing is wanted, the deal or favour it is)."""
    if (deal := str(got.get("deal") or "")) in sway._open_deals(world, pid):
        return "deal", deal
    if got.get("price") == "money":
        return "money", ""
    act = got.get("act")
    if act in favours.ACTS:
        return act, act
    if act in sway.ACTS and act != "shun" and sway._find(world, str(got.get("target") or "")) not in ("", pid):
        return "errand", act
    if got.get("price") in ("answer", "silence"):
        return got["price"], ""
    return ("answer", "") if act in sway.ACTS and act != "shun" else ("", "")


def weigh(world: World, cid: str, pid: str, got: dict) -> tuple[list[str], str]:
    s, name = world.state, world.state.things[pid].name
    had = s.holds.get(pid, {})
    secret = " ".join(str(got.get("claim") or had.get("secret") or "").split())[:200]  # "or I tell, again"
    if not secret:
        return [], "They threaten to tell something but have not said what. You do not know what they mean, and say so."
    if got.get("theirs") is False:
        return [f"{name} does not care who hears that."], "What they would tell is nothing to you. Say so."
    told = str(got.get("tell") or "").strip()
    listener = sway._find(world, told)
    to = "" if listener == pid else listener
    ask, what = _ask(world, pid, got)
    if not ask:
        return [], ("They hold this over you but have not said what they want for keeping quiet. Ask them, as your "
                    "temper has you.")
    if had.get("outcome") == "gave" and had.get("ask") not in ("answer", "silence"):  # words cost them little
        if had.get("spent"):
            return [f"{name} has nothing left to lose by that."], "It is out already. You give them nothing for it."
        if not got.get("matter") or got["matter"] == had.get("matter"):  # only a clearly different matter buys more
            return ([f"You have had your price from {name} for that."],
                    "You have already paid for their silence on this once. You will not pay again.")
    so = got.get("fits") if got.get("fits") in SO else "unknown"
    backing = len({n for n in got.get("proof") or [] if isinstance(n, int) and 0 < n <= len(sway._found(world, cid))})
    if backing and so == "unknown":  # what they can show settles it
        so = "supports"
    person = world.module.people[pid]
    hurts_more = bool(to) and (to == agency.with_power(world, "order") or sway.feeling(world, pid, to) > 0)
    mods = {"whether it is so": SO[so], "what you can back it with": 2 * min(backing, 2),
            "their nerve": -sway.NERVE * person.bold, "who would hear it": 2 if hurts_more else 0,
            "what they think of you": s.regard_of(pid, cid)}
    deal = world.module.deals[what] if ask == "deal" else None
    need = sway.BELIEVES + (deal.hard if deal else COST[ask])
    sheet = actions.sheet(world, cid)
    mine = sheet["skills"].get("Persuasion", 0) + sheet["abilities"].get(rules.ability_for(world.module, "Charisma"), 0)
    dice = sway._dice(f"{cid}:{pid}:hold:{secret}:{ask}")  # saying it again with nothing new gets the same answer
    total = dice + mine + sum(mods.values())
    if total >= need:
        outcome = "gave"
    elif so != "supports":
        outcome = "called"
    elif total >= need - NEAR:
        outcome = "stalled"
    else:
        outcome = "confessed" if person.bold > 0 else "refused"
    plan = doing = None
    coins = 0
    if outcome == "gave" and ask == "money":
        asked = max(_sums(str(got.get("said") or "")), default=person.purse)
        coins = min(asked, max(0, person.purse - s.extorted.get(pid, 0)))
        if not coins:
            outcome = "broke"
    by_hand = ask == "money" or ask in phones.BY_HAND
    if outcome == "gave" and by_hand and phones.apart(world, cid, pid):
        outcome = "stalled"  # nothing goes down a telephone line
    if outcome == "gave" and ask in favours.ACTS:
        thing = got["steps"] if ask == "task" else str(got.get("target") or "")
        plan, doing = favours.can(world, cid, pid, ask, thing)
        if not plan:
            return [f"{name} cannot do that."], f"You would, but you cannot: you {doing}. Say so."

    hearer = s.things[to].name if to else EVERYONE
    against = ", ".join(f"{k} {v:+d}" for k, v in mods.items() if v)
    words = {"broke": "has nothing to give you", "gave": "gives way", "called": "calls your bluff", "stalled": "will not say yes or no",
             "confessed": "would sooner tell it themselves", "refused": "will not be moved"}[outcome]
    notices = [f"Roll: {dice} + {mine}{'; ' + against if against else ''} = {total} (needs {need}): {name} {words}."]
    if not had:
        world.commit(Event(type="felt", data={"person": pid, "toward": cid, "delta": -2}))
    took = ""
    if outcome == "gave":
        took = {"money": f"{coins} {world.module.rules.coin}", "silence": "their silence", "answer": "an answer",
                "deal": "their word"}.get(ask) or (doing or "their promise to do it")
    world.commit(Event(type="held", character=cid, data={
        "person": pid, "secret": secret, "matter": str(got.get("matter") or ""), "to": hearer, "outcome": outcome,
        "ask": ask, "so": so == "supports", "got": took}))

    if outcome == "broke":
        return notices, "You would pay, but you have no money at all, and have to admit it."
    if outcome == "stalled":
        return notices, ("You neither give way nor refuse. Play for time, frightened and careful, and promise nothing. "
                         "Only something more to show would move you.")
    if outcome == "called":
        notices += sway._report(world, cid, pid)
        return notices, ("They cannot make this stick and you know it. Say so to their face, and give them nothing.")
    if outcome == "refused":
        return notices, "You will not be bought. Refuse, and let them do as they like."
    if outcome == "confessed":
        near = to or agency.with_power(world, "order")
        if near and near != pid and s.things[near].at:
            world.commit(Event(type="intends", data={
                "person": pid, "act": "tell", "target": near, "text": secret, "from": s.characters[cid].name,
                "due": s.minute + sway.DELAY, "matter": str(got.get("matter") or ""), "force": sway.OWN, "about": pid}))
        world.commit(Event(type="exposed_hold", character=cid, data={"person": pid}))
        notices.append(f"{name} means to tell it before you can.")
        return notices, ("You refuse to have this held over you: you will tell it yourself. Say that, proudly or "
                         "wretchedly, as you are.")

    under = f"You give way because of what they could tell {hearer}, not because you want to, and it shows."
    if ask == "money":
        world.commit(Event(type="extorted", character=cid, data={"person": pid, "coins": coins}))
        notices.append(f"{name} hands you {coins} {world.module.rules.coin}.")
        return notices, (f"{under} You have just handed over {coins} {world.module.rules.coin}: they are in "
                         f"{s.characters[cid].name}'s hand now.")
    if ask == "answer":
        return notices, f"{under} You answer what they are asking, truthfully and now."
    if ask == "silence":
        notices.append(f"{name} will say nothing against you.")
        return notices, f"{under} You swear to keep quiet about them, and to report nothing."
    if deal:
        return notices + sway.agree(world, cid, what), f"{under} You agree to {deal.asks}, and give your word."
    if plan:
        favours.do(world, cid, pid, plan)
        notices.append(favours.told(world, cid, pid, plan))
        return notices, f"{under} It happens now: you {doing}. ({favours.done(world, cid, pid, plan)})"
    target = sway._find(world, str(got.get("target") or ""))
    message = " ".join(str(got.get("purpose") or "").split())[:200] or secret
    notices, decided = sway._decide(world, cid, pid, what, target, message, notices, purpose=message,
                                    tone=str(got.get("tone") or ""), words=str(got.get("said") or ""))
    return notices, f"{under} {decided}"


def _sums(line: str) -> set[int]:
    from . import verbs
    return verbs._sums(line)


def spend(world: World, cid: str, listener: str, about: str) -> list[str]:
    """Something against them has just been said to somebody else: whatever was bought with silence is gone."""
    hold = world.state.holds.get(about)
    if not hold or listener == about or hold.get("spent"):
        return []
    world.commit(Event(type="exposed_hold", character=cid, data={"person": about}))
    world.commit(Event(type="felt", data={"person": about, "toward": cid, "delta": -3 if hold["outcome"] == "gave" else -1}))
    name = world.state.things[about].name
    return [f"What you held over {name} is out now."]


def journal_line(world: World, hold: dict) -> str:
    end = {"gave": f"They gave way: you got {hold.get('got') or 'what you asked'}.", "broke": "They had nothing to give.", "stalled": "They have not answered.", "called": "They called your bluff.",
           "refused": "They would not be moved.", "confessed": "They would sooner tell it themselves."}[hold["outcome"]]
    spent = " It is out now." if hold.get("spent") and hold["outcome"] != "confessed" else ""
    return f"You threatened to tell {hold['to']}: {hold['secret']} {end}{spent}"
