"""Replay moments from real playthroughs on the real models and count what goes wrong. Costs money (about 15c).

    PYTHONPATH=src uv run python scripts/scorecard.py [carrick] [--repeat 1] [--judge sonnet|haiku|none]

Actions, absent speakers and sums are checked by code. Invented things are found by a model, so read what it
flagged in the report (playtests/scorecard/) before trusting the number. Compare runs made with the same judge.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
import tomllib
from pathlib import Path

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import actions, deeds, writer
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "playtests" / "scorecard"
BRUSH_OFF = re.compile(r"(?i)\b(i don'?t know|couldn'?t (say|tell)|i'?ve no idea|nothing comes of it)\b")
BATCH = 10

JUDGE = """Below is everything that exists in a small story world, then numbered replies the game gave a player. List \
each thing a reply states as real that the world does not have and that could mislead a player: a person, place, shop, \
object the player might go after, a past event, or who has something. Ignore mood, gesture, weather, jokes and \
obvious tall tales, opinions, and anonymous bystanders. Quote the words. Reply as JSON.

THE WORLD:
{world}

REPLIES:
{replies}"""
SCHEMA = {"type": "object", "required": ["found"], "properties": {"found": {"type": "array", "items": {
    "type": "object", "required": ["reply", "quote", "why"],
    "properties": {"reply": {"type": "integer"}, "quote": {"type": "string"}, "why": {"type": "string"}}}}}}


def holding(case: dict) -> str:
    """What the judge must be told was already true when the moment began."""
    held = case.get("carry", [])
    return (f" (already carrying: {', '.join(held)})" if held else "") + \
        (f" (had earlier stolen the {case['stole'][0]})" if case.get("stole") else "")


def world_facts(m) -> str:
    lines = [*m.threads]
    lines += [f"Place: {p.name}. {p.description}" for p in m.places.values()]
    lines += [f"Person: {p.name}. {p.description} {p.background} {p.persona} {p.account} {' '.join(p.knows)}"
              for p in m.people.values()]
    lines += [f"Thing: {i.name}. {i.description}" for i in m.items.values()]
    lines += [t.text for t in m.links] + [c.text for c in m.clues.values()]
    return "\n".join(lines)


class Recording:
    """Keeps what the writer said before code cut anything from it."""

    def __init__(self, inner, sink: list[str]):
        self.inner, self.sink = inner, sink

    async def complete(self, *args, **kwargs):
        return await self.inner.complete(*args, **kwargs)

    async def stream(self, messages, system="", **kwargs):
        ours = system.startswith(writer.SYSTEM[:40])
        async for chunk in self.inner.stream(messages, system=system, **kwargs):
            if ours:
                self.sink.append(chunk)
            yield chunk


def set_up(module, case: dict):
    w = World.create(":memory:", module)
    cid = actions.join(w, "Joe")
    if hour := case.get("hour"):
        w.commit(actions.Event(type="waited", character=cid, data={"minutes": hour * 60 - w.state.minute}))
    if case["at"] != module.start:
        w.commit(actions.Event(type="moved", character=cid, data={"to": case["at"], "minutes": 0}))
    for item in case.get("carry", []):
        w.commit(actions.Event(type="took", character=cid, data={"item": item}))
    if stole := case.get("stole"):
        w.commit(actions.Event(type="taken", character=cid, data={"item": stole[0]}))
        deeds.offence(w, cid, "theft", f"took the {w.state.things[stole[0]].name}", stole[1], stole[0])
    return w, cid


async def play(module, case: dict, model) -> dict:
    w, cid = set_up(module, case)
    start, raw, shown, notices = len(w.history()), [], "", []
    error = ""
    try:
        async for e in play_turn(w, cid, text=case["type"], interpreter=model("haiku", "interpreter"),
                                 narrator=model("haiku", "narrator"), speaker=Recording(model("haiku", "npc"), raw),
                                 teller=Recording(model("sonnet", "teller"), raw)):
            if "notice" in e:
                notices.append(e["notice"])
            shown += e.get("t") or e.get("say") or ""
    except Exception as err:
        error = f"{type(err).__name__}: {err}"
    types = {e.type for e in w.history()[start:]}
    failed = []
    if case.get("event") and case["event"] not in types:
        failed.append(f"no '{case['event']}'")
    if case.get("never") and case["never"] in types:
        failed.append(f"'{case['never']}' happened")
    if case.get("need") and case["need"] not in w.state.needs_met:
        failed.append(f"{case['need']} still wanted")
    if case.get("clue") and case["clue"] not in w.state.characters[cid].clues:
        failed.append(f"clue {case['clue']} not learned")
    if pattern := case.get("notice_never"):
        failed += [f"notice: {n}" for n in notices if re.search(pattern, n, re.I)]
    coin = module.rules.coin
    paragraphs = [p.strip() for p in "".join(raw).split("\n\n") if p.strip()]
    return {
        "case": case, "shown": shown.strip(), "notices": notices, "error": error, "failed": failed,
        "checked": any(k in case for k in ("event", "never", "need", "clue", "notice_never")),
        "absent_written": [p for p in paragraphs if not writer.present(w, cid, p)],
        "absent_shown": [p for p in shown.split("\n\n") if raw and p.strip() and not writer.present(w, cid, p)],
        "sums_written": [p for p in paragraphs if writer.unpriced(p, coin) != p],
        "brush_off": bool(BRUSH_OFF.search(shown)),
        "cut_off": bool(shown.strip()) and not shown.strip().endswith((".", "!", "?", '"', "'", "\u201d", ")")),
    }


async def invented(module, results: list[dict], judge) -> list[dict]:
    spoken, found = [(i, r) for i, r in enumerate(results) if r["shown"]], []
    for at in range(0, len(spoken), BATCH):
        replies = "\n\n".join(f"[{i}] Player typed: {r['case']['type']}{holding(r['case'])}\n{r['shown']}" for i, r in spoken[at:at + BATCH])
        resp = await judge.complete(JUDGE.format(world=world_facts(module), replies=replies),
                                    schema=SCHEMA, max_tokens=8000)
        found += [f for f in resp.parsed.get("found", []) if 0 <= f.get("reply", -1) < len(results)]
    return found


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("suite", nargs="?", default="carrick")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--judge", default="sonnet", choices=["sonnet", "haiku", "none"])
    args = ap.parse_args()
    suite = tomllib.loads((ROOT / "scripts" / "scorecard" / f"{args.suite}.toml").read_text())
    module = load_module(ROOT / "packs" / suite["pack"])
    cfg = Config.load(ROOT / "orchestrator.toml")
    router, stamp = Router(cfg), time.strftime("%Y%m%d-%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    log = EventLog(str(OUT / f"{stamp}.db"))
    model = lambda lane, role: Metered(router.client(lane), cfg.models[lane], log, role, "score")  # noqa: E731
    judging = Router(cfg)  # its own client: the judge keeps the thinking that the game's replies go without
    if args.judge != "none":
        judging.client(args.judge).thinking = True
    cases = suite["case"] * args.repeat
    gate = asyncio.Semaphore(5)

    async def one(case):
        async with gate:
            return await play(module, case, model)

    results = await asyncio.gather(*[one(c) for c in cases])
    found = [] if args.judge == "none" else await invented(module, results, Metered(judging.client(args.judge), cfg.models[args.judge], log, "judge", "score"))
    checked = [r for r in results if r["checked"]]
    spent = log.spent("score")
    score = {
        "actions right": f"{sum(not r['failed'] for r in checked)}/{len(checked)}",
        "replies with something invented": "not judged" if args.judge == "none"
        else f"{len({f['reply'] for f in found})}/{sum(bool(r['shown']) for r in results)}",
        "absent people, written / shown": f"{sum(len(r['absent_written']) for r in results)} / "
                                          f"{sum(len(r['absent_shown']) for r in results)}",
        "sums written (code cuts them)": sum(len(r["sums_written"]) for r in results),
        "replies cut off mid-sentence": sum(r["cut_off"] for r in results),
        "brush-offs": sum(r["brush_off"] for r in results),
        "errors": sum(bool(r["error"]) for r in results),
        "cost": f"${spent['cost_usd']:.3f} in {spent['calls']} calls",
    }
    report = [f"# {args.suite}, {stamp}, judge {args.judge}", ""] + [f"- {k}: {v}" for k, v in score.items()]
    report += ["", "## Failed actions", ""] + [f"- `{r['case']['type']}`: {'; '.join(r['failed'])}"
                                               for r in checked if r["failed"]]
    report += ["", "## Flagged as invented", ""] + [
        f"- [{f['reply']}] \"{f['quote']}\": {f['why']}" for f in found]
    report += ["", "## Every reply", ""]
    for i, r in enumerate(results):
        report += [f"### [{i}] {r['case']['at']}: {r['case']['type']}", "", r["shown"] or "(nothing)",
                   *[f"- notice: {n}" for n in r["notices"]], *[f"- ERROR {r['error']}"] * bool(r["error"]),
                   *[f"- cut, absent: {p}" for p in r["absent_written"]], ""]
    path = OUT / f"{stamp}.md"
    path.write_text("\n".join(report) + "\n")
    with (OUT / "history.jsonl").open("a") as f:
        f.write(json.dumps({"when": stamp, "suite": args.suite, "judge": args.judge, **score}) + "\n")
    print("\n".join(report[:report.index("## Every reply")]))
    print(f"\nFull report: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
