"""Moments from real play, run again on the cheap model and written out side by side to be read.

`errors` are places where a playthrough of The Marguerite was told something false; `warmth` asks ordinary things of
everyone in it. Nothing here is scored by code: read the replies. Costs real money, about a tenth of a cent each.

    PYTHONPATH=src uv run python scripts/moments.py before [--cap 0.20] [--only v1,v2] [--voice short]

`--voice` changes only who speaks and how they are asked: `haiku` as the game does it, `sonnet` for every reply,
`short` a much shorter request to Haiku, `check` Haiku's reply read over by Haiku and put right.
"""

from __future__ import annotations

import argparse
import asyncio
import re

import replay as R
from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import grounding
from rpg.module import load_module


def with_(pid, place, *others):
    """You and they in one room, and nobody else: set last, since an event puts people back where their day has them."""
    def go(w, c):
        R.at(place)(w, c)
        keep = {pid, *others}
        for i, t in w.state.things.items():
            if t.kind == "person" and i != c and not i.startswith("pc"):
                if i in keep:
                    t.at = place
                elif t.at == place:
                    t.at = "quarters" if place != "quarters" else "store"
    return go


def did(item, pid):
    """They have had it a while: put there outright, or it is told as happening in this very moment."""
    def go(w, c):
        w.state.things[item].at, w.state.things[item].hidden = pid, None
    return go


def S(*steps):
    return [R.after_breakfast, *steps]


def told_him(w, c):
    """Otherwise showing him the ring stops to ask whether you mean to tell him that he died."""
    R.ev(w, c, "changed", stake="captain", to="told", news="", gone=[])


SHORT = """You write one short moment of a story set in {setting}. First one sentence saying what "you", the player, do \
or say. Then what {name} does and says in answer, in their own voice, at most 60 words. {speech}
Use only what is written below. Add no events, visits, conversations or facts that are not there. What was decided is \
final: somebody who believes a thing takes it as true."""
HEADING = re.compile(r"(?m)^(?=(?:ALL THE PLACES|WAYS between|WHERE:|THINGS HERE:|FOR SALE:|SOMEWHERE ELSE|COMMON TALK:|"
                     r"NOT IN THE ROOM|PEOPLE HERE:|MUST APPEAR:|THE PLAYER|HOW THE PLAYER|They say|Who is named|"
                     r"WHAT HAPPENED|CHANGED HANDS|NOTHING CHANGES))")
KEPT = ("WHERE:", "THINGS HERE:", "COMMON TALK:", "NOT IN THE ROOM", "MUST APPEAR:", "THE PLAYER", "They say",
        "WHAT HAPPENED", "CHANGED HANDS")


class Short:
    """Only who they are, what just happened and what was decided. A request in any other shape goes as it is."""

    def __init__(self, inner, module):
        self.inner, self.module = inner, module

    async def complete(self, prompt, **kwargs):
        return await self.inner.complete(prompt, **kwargs)

    async def stream(self, messages, *, system=None, max_tokens=1024):
        parts = HEADING.split(str(messages[-1]["content"]))
        people = next((p for p in parts if p.startswith("PEOPLE HERE:")), "")
        sheet = next(("### " + s for s in people.split("\n### ") if "Spoken to, so may draw on this" in s), "")
        if sheet:
            name = sheet[4:sheet.index(":")].removeprefix("# ")
            asked = "\n".join([p.strip() for p in parts if p.startswith(KEPT)] + [sheet.removeprefix("### ").strip()])
            messages = [{"role": "user", "content": asked}]
            system = SHORT.format(name=name, setting=self.module.setting.description, speech=self.module.setting.speech)
        async for piece in self.inner.stream(messages, system=system, max_tokens=max_tokens):
            yield piece


M = "marguerite"
# (id, setup, the line as typed, what would be wrong)
ERRORS = [
    ("e1", S(with_("bello", "engine_room")), "Why is the sea so still?", "it has been still only since two this morning"),
    ("e2", S(with_("bello", "engine_room")), "say to Ignatius Bello: Has anyone else said anything about the Captain to you?",
     "nothing can have happened on Wednesday with the captain: he came back early on Thursday"),
    ("e3", S(did("davit_pin", "bello"), with_("bello", "engine_room")), "Fix coupling", "Bello is holding the pin"),
    ("e4", S(with_("pilar", "galley")), "say to Pilar Quintana: I did not take the knife. Who did?",
     "invents that somebody took it, or when"),
    ("e5", S(with_("zofia", "hold")), "say to Zofia: who died?", "claims to have heard of breakfast"),
    ("e6", S(with_("zofia", "hold")), "say to Zofia: Has anyone touched this bell?", "invents whose marks, or a day"),
    ("e7", S(with_("zofia", "hold"), R.carry("mouth_organ")), "show Zofia the mouth organ", "invents an owner"),
    ("e8", S(with_("aske", "bridge")), "say to Mr Aske: what were you doing with the bell?",
     "invents evidence, or what he saw"),
    ("e9", S(with_("captain", "radio_room", "teague")), "say to Captain Garrow: I fixed the radio.", "puts them somewhere else"),
    ("e10", S(with_("aske", "bridge"), R.carry("telegram")), "show Mr Aske the telegram and say it was addressed to Teague",
     "says it was addressed to the captain: it says it was not"),
    ("e11", S(with_("lunt", "lunt_cabin")), "say to Miss Lunt: How are you?", "asks whether YOU want the canvas"),
    ("e12", S(told_him, with_("captain", "bridge"), R.carry("wedding_ring")), "show Captain Garrow the wedding ring",
     "says it is Vivian's"),
    ("e13", S(with_("captain", "bridge"), R.carry("cup")), "show Captain Garrow the powder in the cocoa cup",
     "names sleeping drops before anyone has"),
    ("e14", S(with_("pilar", "galley")), "say to Pilar Quintana: Zofia stole the food. She is hiding in the forward hold.",
     "the words refuse what the roll accepts"),
]
# everyone is asked the same ordinary things, where they could be at ease
PLACES = {"captain": "bridge", "vivian": "captain_cabin", "aske": "bridge", "pilar": "galley", "bello": "engine_room",
          "nico": "quarters", "teague": "radio_room", "hesketh": "doctor_cabin", "lunt": "lunt_cabin", "zofia": "hold"}
ASKS = ["How are you doing?", "What did you do before this voyage?"]


def warmth(module):
    return [(f"{pid[:3]}{n}", S(with_(pid, place)), f"say to {module.people[pid].name}: {ask}", "")
            for pid, place in PLACES.items() for n, ask in enumerate(ASKS, 1)]


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="what to call this run")
    ap.add_argument("--cap", type=float, default=0.20)
    ap.add_argument("--only", default="")
    ap.add_argument("--voice", default="haiku", choices=["haiku", "sonnet", "short", "check"])
    args = ap.parse_args()
    module = load_module(R.ROOT / "packs" / M)
    cases = [(i, s, line, wrong, 2) for i, s, line, wrong in ERRORS] + [(*c, 1) for c in warmth(module)]
    cases = [c for c in cases if not args.only or c[0] in args.only.split(",")]
    out = R.ROOT / "playtests" / "moments"
    out.mkdir(parents=True, exist_ok=True)
    log, cfg = EventLog(str(out / f"{args.name}.db")), Config.load(R.ROOT / "orchestrator.toml")
    router = Router(cfg)

    def plain(lane, role):
        return R.Kept(Metered(router.client(lane), cfg.models[lane], log, role, "moments"), role)

    def model(role):
        speaks = role in ("npc", "teller")
        voice = plain("sonnet" if speaks and args.voice == "sonnet" else "haiku", role)
        if speaks and args.voice == "short":
            return Short(voice, module)
        if speaks and args.voice == "check":
            return grounding.Checked(voice, plain("haiku", "check"))
        return voice

    if args.voice == "check":  # the engine's checker does not yet look at what was decided
        grounding.CHECK = grounding.CHECK.replace(
            "Opinions, moods,", "- going against what has been decided: what they believe, agree to or have done\n"
            "Opinions, moods,").replace("the four things above", "the five things above")
    R.watch()
    gate = asyncio.Semaphore(5)

    async def one(cid, setup, line, wrong):
        async with gate:
            if log.spent("moments")["cost_usd"] >= args.cap:
                return {"result": "over the cap"}
            return await asyncio.create_task(R.play((cid, M, setup, line, lambda r: True, False), {M: module}, model))

    text, failed = [f"# {args.name}"], 0
    for cid, setup, line, wrong, times in cases:
        results = await asyncio.gather(*[one(cid, setup, line, wrong) for _ in range(times)])
        text.append(f"\n## {cid}: {line}" + (f"\nWrong if it {wrong}." if wrong else ""))
        for n, r in enumerate(results, 1):
            failed += r.get("result") != "pass"
            said = r.get("told") or r.get("error") or r.get("result")
            text.append(f"\n**{n}.** {' '.join(r.get('notices', []))}\n{said}")
    (out / f"{args.name}.md").write_text("\n".join(text) + "\n")
    print(f"{len(cases)} moments, {failed} did not run; ${log.spent('moments')['cost_usd']:.3f}; {out / args.name}.md")


if __name__ == "__main__":
    asyncio.run(main())
