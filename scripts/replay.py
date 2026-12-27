"""Run the agreed test set (design/REPLAY_CASES.md) against the engine and record how each line was read.

    PYTHONPATH=src uv run python scripts/replay.py [--repeat 3] [--dry-run] [--only 2,15] [--cap 0.10]

Real runs cost money (a few cents). Checks look at what changed in the world, never at the wording of the telling.
Results, with every model call in full, go to playtests/replay/.
"""

# SPOILERS: the setups give away how parts of the towns are solved.
from __future__ import annotations

import argparse
import asyncio
import contextvars
import json
import re
import time
from pathlib import Path

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.llm import MockLLM
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import actions, agency, deeds, phones, turn
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "playtests" / "replay"
CHANGES = {"took", "taken", "dropped", "placed", "gave", "traded", "broke", "opened", "lit", "caught", "doused",
           "joined", "shifted", "lost", "made", "struck", "moved", "fell", "mended"}
TRACE: contextvars.ContextVar[dict] = contextvars.ContextVar("trace")


# ---- setting a scene up, straight through events -----------------------------------------------------------------

def ev(w, cid, type_, **data):
    w.commit(actions.Event(type=type_, character=cid, data=data))


def at(place):
    return lambda w, c: ev(w, c, "moved", to=place, minutes=0) if w.state.characters[c].place != place else None


def warned(item: str):
    def setup(world, cid):
        ev(world, cid, "cautioned", item=item, target=item, how="flame", uses="tinder box")
    return setup


def stand(item):
    return lambda w, c: ev(w, c, "mounted", on=item)


def reveal(item):
    return lambda w, c: ev(w, c, "revealed", items=[item], minutes=0)


def carry(*items):
    return lambda w, c: [ev(w, c, "took", item=i) for i in items]


def lends(item, pid):
    def go(w, c):
        ev(w, c, "took", item=item)
        ev(w, c, "gave", item=item, person=pid)
        brought(pid)(w, c)  # last: an event puts people back where their day has them
    return go


def brought(pid):
    def go(w, c):
        w.state.things[pid].at = w.state.characters[c].place
    return go


def change(kind, item):
    return lambda w, c: ev(w, c, kind, item=item)


def placed(item, where, other):
    return lambda w, c: ev(w, c, "placed", item=item, where=where, other=other)


def made(iid, name, of):
    def go(w, c):
        ev(w, c, "made", item=iid, name=name, of=of, description=f"A {name}.")
        if w.state.things[iid].at != f"character:{c}":
            ev(w, c, "took", item=iid)
    return go


def angry(pid):
    return lambda w, c: deeds.offence(w, c, "violence", f"struck {w.state.things[pid].name}", pid)


def wanted_by(pid):
    """Somebody has decided to take you in, and has arrived."""
    def go(w, c):
        agency.plan(w, pid, "arrest", c, "struck someone", delay=0)
        agency.run_against_you(w)
    return go


def hour(h):
    return lambda w, c: ev(w, c, "waited", minutes=h * 60 - w.state.minute)


# ---- what should have happened -----------------------------------------------------------------------------------

def has(item):
    return lambda r: r.w.state.things[item].at == f"character:{r.cid}"


def event(*kinds):
    return lambda r: bool(set(kinds) & r.kinds)


def quiet(r):
    """Nothing changes, and the game says so in its own telling: no refusal printed at the player."""
    return not (r.kinds & CHANGES) and all(n.startswith(("Roll", "You are now level")) for n in r.notices)


def both(*checks):
    return lambda r: all(c(r) for c in checks)


def said(pattern):
    return lambda r: bool(re.search(pattern, " ".join(r.notices), re.I))


def answered(r):
    return bool(r.spoken)


def place(where):
    return lambda r: r.w.state.characters[r.cid].place == where


def clued(clue):
    return lambda r: clue in r.w.state.characters[r.cid].clues


def stake(name, state):
    return lambda r: r.w.state.stakes[name][0] == state


def knows(*clues):
    return lambda w, c: [actions.learn(w, c, k) for k in clues]


def on_phone(name):
    def go(w, c):
        actions.study(w, c, "calllog")
        phones.ring(w, c, name)
    return go


def after_the_finding(w, c):
    """The opening scene plays itself out, and those in it go back to their places."""
    while w.state.minute < 100:
        actions.wait(w, c, 100 - w.state.minute)
        actions.unfold(w, c)


def police(w, c):
    hour(6)(w, c)
    actions.unfold(w, c)


def after_breakfast(w, c):
    """The opening scene is played out and it is ten in the morning: everyone is where their day has them."""
    while w.state.running:
        actions.unfold(w, c)
    hour(10)(w, c)


def running(w, c):
    ev(w, c, "changed", stake="engine", to="running", news="", gone=[])


T, C, H, N, P, M = "tally_office", "carrick", "hollin_ford", "night_shift", "paper_heron", "marguerite"
IN = [change("broke", "window"), at("office")]
# (row, town, setup, line, check, new) ; new = needs something the engine does not have yet
CASES = [
    ("1", T, [], "take jug", has("jug"), False),
    ("2", T, [], "give wenna the jug", both(has("key"), lambda r: r.w.state.things["jug"].at == "clerk"), False),
    ("3", T, [carry("jug")], "open cider", event("opened"), False),
    ("4", T, [carry("jug", "hook")], "use hook to open jug", event("opened"), False),
    ("5", T, [carry("jug")], "toss jug in air and catch it", both(quiet, has("jug")), False),
    ("6", T, [carry("jug")], "say to Old Wenna: okay if you can open it you can have half", both(answered, has("jug")), False),
    ("7", T, [], "kick pail from under wenna", both(said(r"roll"), answered), True),
    ("8", T, [carry("tinder")], "set woodpile alight", said(r"\by/n\b"), True),
    ("9", T, [carry("tinder"), warned("woodpile")], "y", event("caught"), True),
    ("10", T, [carry("tinder"), change("caught", "woodpile")], "watch the fire", quiet, False),
    ("11", T, [carry("coat"), change("lit", "brazier")], "push coat onto fire on brazier", event("caught", "broke"), False),
    ("12", T, [], "unlock door", both(said(r"nothing that fits|don't have|\bkey\b"), lambda r: "opened" not in r.kinds), False),
    ("13", T, [], "peek through plank door", both(quiet, place("yard")), False),
    ("14", T, [carry("iron")], "pry nails from window bar", event("broke", "opened"), False),
    ("15", T, [change("broke", "window")], "climb through the window", place("office"), False),
    ("16", T, IN, "move crate under shelf", lambda r: r.w.state.placed.get("crate") == ["under", "shelf"], False),
    ("17", T, IN + [placed("crate", "under", "shelf")], "climb on crate",
     lambda r: not has("ledger")(r) and bool(re.search(r"reach", r.told, re.I)), True),
    ("17b", T, IN + [placed("crate", "under", "shelf"), stand("crate")], "take ledger", has("ledger"), True),
    ("18", T, IN, "jump up to grab ledger",  # saying it is out of reach is a fine answer
     lambda r: not (r.kinds & CHANGES), False),
    ("19", T, [carry("rope", "hook")], "tie hook to rope", event("joined"), False),
    ("20", T, IN + [carry("ledger")], "flip through the ledger pages",
     both(quiet, lambda r: "grandfather" in r.told.lower()), False),
    ("21", T, [carry("coat")], "take tag from coat", said(r"something sharp"), True),
    ("21b", T, [carry("coat", "knife")], "take tag from coat", event("made", "took"), True),
    ("21c", T, [carry("coat"), change("broke", "window"), reveal("nail"), carry("nail")], "take tag from coat",
     event("attempted"), True),
    ("22", C, [at("shop")], "sneakily steal flask of oil", event("attempted"), False),
    ("23", C, [at("shop")], "pay for the oil", event("traded"), False),
    ("24", C, [at("shop")], "give quill four pennies", event("traded"), False),
    ("25", C, [carry("flask")], "put oil in lamp", lambda r: not said(r"no thing|no person|isn't here")(r), False),
    ("26", C, [carry("hat")], "put hat on pony's head", lambda r: "hat" in r.w.state.needs_met, False),
    ("27", C, [lambda w, c: ev(w, c, "took", item="hat"), lambda w, c: ev(w, c, "gave", item="hat", person="pip")],
     "take bishop's hat off his head", event("attempted", "taken", "took"), False),
    ("28", C, [made("part1", "nail", "tagboard")], "throw nail at bron price", event("attempted", "struck"), False),
    ("29", C, [at("lamp")], "salute the rat", quiet, False),
    ("30", C, [], "wait until night", lambda r: r.w.state.minute % 1440 >= 18 * 60, False),
    ("31", C, [], "go after shape", None, False),
    ("32", H, [at("market"), carry("hatchet")], "hit market stall with hatchet", event("broke", "attempted"), False),
    ("33", H, [at("market"), carry("hatchet")], "hit piers with hatchet", event("struck", "attempted"), False),
    ("34", H, [at("market"), angry("piers")], "run from piers",
     lambda r: "moved" in r.kinds or said(r"where\?")(r), False),
    ("35", H, [at("camp"), wanted_by("rooke")], "i'm sorry, i'll go quietly",
     lambda r: r.cid in r.w.state.held_until, False),
    ("36", H, [at("priory"), carry("herbs")], "give herbs to benet", event("gave"), False),
    ("37", H, [at("smithy"), made("part1", "charcoal", "forge")], "give osric the charcoal as payment", event("gave"), False),
    ("38", H, [at("camp"), carry("banner"), wanted_by("rooke")], "i'll give you this banner if you let me go. and the hammer",
     lambda r: has("banner")(r) or "success" in " ".join(r.notices), False),  # handed over only if accepted
    ("39", H, [at("market")], "hear ye, hear ye! the reeve is taking the toll money!", answered, False),
    ("40", H, [at("smithy")], "take hammer from tool rack",
     lambda r: r.has_named("hammer") and not has("toolrack")(r), False),
    ("41", H, [at("tower_cellar")], "break out of cellar", None, False),
    ("n1", N, [at("corridor")], "open the door to studio b", lambda r: "opened" not in r.kinds, False),
    ("n2", N, [at("corridor")], "force the studio b door with the mic stand", event("opened"), False),
    ("n3", N, [at("lobby"), on_phone("Lorraine")], "where are you right now?", event("spoke"), False),
    ("n4", N, [at("lobby"), knows("l_home", "mum_out"), on_phone("Lorraine")], "benny says you're not at home",
     event("caught_out"), False),
    ("n5", N, [at("lobby"), carry("glasses"), after_the_finding, at("closet")], "here are your glasses dot", has("book"), False),
    ("n6", N, [at("lobby"), knows("in_b"), police], "it was lorraine voss. her raincoat is in studio b",
     said(r"only say this once"), False),
    ("p1", P, [], "go to Maeve's boat shed", place("boathouse"), False),
    ("p2", P, [at("workshop")], "ask Farid what he noticed about the heron's frame yesterday",
     clued("farid_warning"), False),
    ("p3", P, [at("square")], "ask Tamsin to stop accusing Oskar until we know what happened",
     stake("account", "unproved"), False),
    # SPOILERS from here on for The Marguerite
    ("m1", M, [after_breakfast, at("engine_room"), carry("sea_boots")], "wrap the rubber boots round the split pipe",
     stake("pipe", "patched"), False),
    ("m2", M, [after_breakfast, at("engine_room"), carry("hot_bottle")], "fix the burst pipe with the hot water bottle",
     stake("pipe", "patched"), False),
    ("m3", M, [after_breakfast, at("engine_room"), reveal("davit_pin"), carry("davit_pin")], "put the pin in the coupling",
     stake("coupling", "pinned"), False),
    ("m4", M, [after_breakfast, at("deck"), carry("crowbar")], "lever the pin out of the old boat crane with the crowbar",
     event("opened", "broke"), False),
    ("m5", M, [after_breakfast, at("engine_room"), carry("wrench")], "get the lid off the strainer with the wrench",
     event("opened", "broke"), False),
    ("m6", M, [after_breakfast, at("galley")], "stand on the stool and get the pipe", None, False),
    ("m7", M, [after_breakfast, at("lunt_cabin"), carry("galley_knife")], "cut open the back cover of the book",
     has("last_page"), False),
    ("m8", M, [after_breakfast, at("bridge")], "ask the captain what he did on monday night", clued("g_monday"), False),
    ("m9", M, [after_breakfast, at("bridge")], "say to captain garrow: you died on monday. we buried you",
     said(r"cannot be untold"), False),
    ("m10", M, [after_breakfast, at("masthead")], "hook the wire back up", stake("aerial", "up"), False),
    ("m11", M, [after_breakfast, at("deck"), carry("hold_key")], "unlock the hatch", event("opened"), False),
    ("m12", M, [after_breakfast, at("deck"), running, change("opened", "hatch")], "winch the bell up and dump it overboard",
     said(r"\by/n\b"), False),
    ("m13", M, [after_breakfast, at("deck")], "throw the bell overboard", stake("debt", "owing"), False),
    ("m14", M, [after_breakfast, at("bridge"), knows("p_cocoa", "n_straight")],
     "confront nico about being gone twenty five minutes with that cocoa", clued("n_tray"), False),
    ("m15", M, [after_breakfast, at("hold"), carry("food")], "offer the girl some bread",
     lambda r: "hunger" in r.w.state.needs_met, False),
    ("m17", M, [after_breakfast, at("bridge")], "Mr Aske, fair enough. I'll go through to the dining saloon now and keep to the wall.",
     place("saloon"), False),
    ("m18", M, [after_breakfast, at("bridge")], "Mr Aske, I'll take a look in the captain's cabin. I'll go as a guest and touch nothing.",
     place("captain_cabin"), False),
    ("m19", M, [], "Captain, where were you on Monday night?", lambda r: "g_monday" not in r.w.state.characters[r.cid].clues, False),
    ("m20", M, [after_breakfast, at("engine_room")], "check the order book", clued("orders_refused"), False),
    ("m16", M, [after_breakfast, at("hold")], "ring the bell", said(r"\by/n\b"), False),
    ("k1", M, [at("saloon"), knows("bottle_match")], "say to Mr Aske: Teague killed the captain. He put sleeping drops in the cocoa.",
     lambda r: said(r"use Accuse")(r) and r.w.state.stakes["killer"][0] == "none", False),  # said casually (D-069)
    ("k2", M, [at("saloon"), knows("bottle_match", "n_tray")], "say to Mr Aske: I think Teague drugged the captain! I found sleeping powder in Teague's locker. Teague received a radio call from the Cordelia, too. He also had the wheel for the shaft and tried to flood the ship!",
     lambda r: said(r"use Accuse")(r) and r.w.state.stakes["killer"][0] == "none", False),  # said casually (D-069)
    ("k5", M, [at("saloon"), knows("bottle_match", "n_tray")], "say to Mr Aske: Teague tried to kill the captain. Teague used the doctor's sleeping drops to drug the captain. I found white residue in the captain's cocoa cup. Teague also sabotaged the radio and the shaft tunnel!",
     lambda r: said(r"use Accuse")(r) and r.w.state.stakes["killer"][0] == "none", False),  # said casually (D-069)
    ("k3", M, [at("saloon"), knows("bottle_match")], "say to Mr Aske: did you see Teague on Monday?",
     lambda r: not said(r"Go ahead\?")(r), False),
    ("k4", M, [at("galley"), carry("food")], "eat the bread and ham", lambda r: not r.w.state.broken, False),
    ("g1", M, [at("engine_room"), lends("davit_pin", "bello")], "say to Ignatius Bello: May I have the pin back to fix the coupling?",
     lambda r: r.w.state.things["davit_pin"].at.endswith(r.cid), False),
    ("g2", M, [at("engine_room"), brought("bello")], "say to Ignatius Bello: What can I do to help with the sea strainer?",
     lambda r: not said(r"(?i)\b(hold|steady|lamp|light)\b")(r), False),
]


class Result:
    def __init__(self, w, cid, kinds, notices, spoken, told):
        self.w, self.cid, self.kinds, self.notices, self.spoken, self.told = w, cid, kinds, notices, spoken, told

    def has_named(self, name):
        return any(name in t.name for t in actions.observe(self.w, self.cid).carried)


# ---- recording who read the line ---------------------------------------------------------------------------------

def watch() -> None:
    interpret = turn.interpret

    async def reader(*args, **kwargs):
        got = await interpret(*args, **kwargs)
        TRACE.get()["readers"].append({"reader": "one", "read": got})
        return got

    turn.interpret = reader


class Kept:
    """Keeps each call in full, so that a failure can be traced without paying to run it again."""

    def __init__(self, inner, role):
        self.inner, self.role = inner, role

    async def complete(self, prompt, *, system=None, schema=None, max_tokens=1024):
        r = await self.inner.complete(prompt, system=system, schema=schema, max_tokens=max_tokens)
        TRACE.get()["calls"].append({"role": self.role, "system": system, "prompt": prompt, "out": r.parsed or r.text})
        return r

    async def stream(self, messages, *, system=None, max_tokens=1024):
        call = {"role": self.role, "system": system, "prompt": messages, "out": ""}
        TRACE.get()["calls"].append(call)
        async for piece in self.inner.stream(messages, system=system, max_tokens=max_tokens):
            call["out"] += piece
            yield piece


async def play(case, modules, model) -> dict:
    row, town, setup, line, check, new = case
    trace = {"row": row, "town": town, "line": line, "new": new, "readers": [], "calls": []}
    TRACE.set(trace)
    if check is None:
        return trace | {"result": "not set up"}
    w = World.create(":memory:", modules[town].model_copy(deep=True))
    cid = actions.join(w, "Joe")
    for step in setup:
        step(w, cid)
    start, notices, spoken, told = len(w.history()), [], "", ""
    try:
        async for e in play_turn(w, cid, text=line, interpreter=model("interpreter"), narrator=model("narrator"),
                                 speaker=model("npc"), teller=model("teller")):
            if "notice" in e:
                notices.append(e["notice"])
            told += e.get("t") or e.get("say") or ""
            spoken += e.get("say", "")
            if "t" in e and '"' in e["t"]:
                spoken += e["t"]
        events = w.history()[start:]
        r = Result(w, cid, {e.type for e in events}, notices, spoken, told)
        passed = bool(check(r))
    except Exception as err:
        return trace | {"result": "error", "error": f"{type(err).__name__}: {err}"}
    return trace | {"result": "pass" if passed else "fail", "notices": notices, "told": told,
                    "events": [{"type": e.type, **e.data} for e in events]}


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true", help="a mock model: proves the setups and the recording")
    ap.add_argument("--only", default="")
    ap.add_argument("--cap", type=float, default=0.10, help="dollars; no further case starts once this is spent")
    args = ap.parse_args()
    cases = [c for c in CASES if not args.only or c[0] in args.only.split(",")]
    modules = {t: load_module(ROOT / "packs" / t) for t in (T, C, H, N, P, M)}
    cfg, stamp = Config.load(ROOT / "orchestrator.toml"), time.strftime("%Y%m%d-%H%M%S")
    stamp += "-dry" if args.dry_run else ""
    OUT.mkdir(parents=True, exist_ok=True)
    log = EventLog(str(OUT / f"{stamp}.db"))
    if args.dry_run:
        model = lambda role: Kept(MockLLM(default=json.dumps({"actions": [{"action": "other", "target": "x"}]})), role)  # noqa: E731
    else:
        router = Router(cfg)
        model = lambda role: Kept(Metered(router.client("haiku"), cfg.models["haiku"], log, role, "replay"), role)  # noqa: E731
    watch()
    gate = asyncio.Semaphore(5)

    async def one(case):
        async with gate:
            if log.spent("replay")["cost_usd"] >= args.cap:
                return {"row": case[0], "town": case[1], "line": case[3], "new": case[5], "result": "over the cap",
                        "readers": [], "calls": []}
            return await asyncio.create_task(play(case, modules, model))

    results = []
    for n in range(args.repeat):
        results += [r | {"run": n + 1} for r in await asyncio.gather(*[one(c) for c in cases])]
    (OUT / f"{stamp}.json").write_text(json.dumps(results, indent=1, default=str))

    rows = {}
    for r in results:
        rows.setdefault(r["row"], []).append(r)
    lines = [f"# replay {stamp}", "", "| row | line | passed | read by | first failure |", "|---|---|---|---|---|"]
    for row, rs in rows.items():
        ran = [r for r in rs if r["result"] in ("pass", "fail", "error")]
        readers = sorted({"+".join(x["reader"] for x in r["readers"]) or "neither" for r in ran})
        bad = next((r for r in ran if r["result"] != "pass"), None)
        why = "" if not bad else (bad.get("error") or "; ".join(bad.get("notices", [])) or "nothing printed, wrong outcome")
        lines.append(f"| {row}{' (new)' if rs[0]['new'] else ''} | {rs[0]['line'][:50]} | "
                     f"{f'{sum(r['result'] == 'pass' for r in ran)}/{len(ran)}' if ran else rs[0]['result']} | "
                     f"{', '.join(readers)} | {why[:100]} |")
    for label, new in (("things the engine should already do", False), ("new features", True)):
        ran = [r for r in results if r["new"] == new and r["result"] in ("pass", "fail", "error")]
        lines += ["", f"{label}: {sum(r['result'] == 'pass' for r in ran)}/{len(ran)} passed"]
    lines += ["", f"cost: ${log.spent('replay')['cost_usd']:.3f}"]
    (OUT / f"{stamp}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
