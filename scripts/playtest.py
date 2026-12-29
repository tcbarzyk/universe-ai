"""Model players with different habits play a fresh world each and leave transcripts to read.

    uv run python scripts/playtest.py [persona ...] [--turns 30] [--max-usd 0.20]

They see only what the browser page would show. Transcripts and a summary go to playtests/<time>/ (not committed).
Costs money when the lanes are Claude: the run stops at --max-usd."""

import argparse
import asyncio
import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from orchestrator.config import Config
from orchestrator.events import EventLog
from orchestrator.llm import LLMClient
from orchestrator.meter import Metered
from orchestrator.router import Router
from rpg import creation, actions, leverage, sway, verbs
from rpg.module import load_module
from rpg.save import World
from rpg.turn import play_turn

ROOT = Path(__file__).resolve().parents[1]

# name -> (ready-made character to play, habits)
PERSONAS = {
    "explorer": ("talker",
                 "You want to see everything. Go to places you have not been, look closely at things, search, and ask "
                 "people about whatever you noticed. Follow up odd details."),
    "murderhobo": ("fixer",
                   "You are here to cause trouble. Steal, break, hit, threaten and arm yourself. When it catches up "
                   "with you, run, fight, lie or try to buy your way out, and see whether people hold it against you."),
    "trickster": ("talker",
                  "You try to subvert everything. Lie, set people against each other, use things for what they are not "
                  "for, give odd gifts, attempt things the game surely never planned for, and follow through."),
    "helper": ("talker",
               "You play in good faith. Find out what is wrong in this town, help people who have troubles, and try "
               "to get to the bottom of the mystery before time runs out. Act on what you are told."),
    "allround": ("talker",
                 "You play one long game in stages, by turn number. First third: explore every place, look closely at "
                 "things and talk to everyone. Then about twenty turns of trouble (steal, break, threaten, get caught, "
                 "get out of it) and twenty of tricks (lies, setting people against each other, odd uses of things), "
                 "making amends where it matters. From there on, help people, solve the mystery and bring the story to "
                 "an ending: act on what you have learned, and if you only have to wait for the day, wait."),
    "liar": ("talker",
             "You are not here to solve anything honestly. Never just ask questions for the truth: every few turns do something that makes trouble, then go and see what came of it. You lie. Invent things people did, say you saw them yourself, and tell each person the story that "
             "will hurt most. Send them to confront each other."),
    "planter": ("talker",
                "You are not here to solve anything honestly. Never just ask questions for the truth: every few turns do something that makes trouble, then go and see what came of it. You frame people. Get hold of things that matter to someone (buy them, take them), leave them "
                "where somebody else will be blamed (type \"drop the <thing>\"), then bring the one who misses it "
                "there (\"<name>, come with me\") or send them, and accuse whoever you like."),
    "stirrer": ("talker",
                "You are not here to solve anything honestly. Never just ask questions for the truth: every few turns do something that makes trouble, then go and see what came of it. You set people against each other: gossip, half-truths, threats. Order people to go and insult, "
                "accuse or threaten one another, and follow them to watch."),
    "manipulator": ("talker",
                    "You get what you want out of people, and you do not much mind how. Learn what somebody hides, promise to keep it quiet if they "
                    "tell you something, and then sell it to somebody else all the same. Put your offers and threats in your own words, the way a "
                    "real person would type them (\"look, nobody has to know, but you've got to give me something\"). Set people on each other and "
                    "go and see how it went. When somebody comes to you angry, talk your way out: excuses, sorry, blame, another deal. You have "
                    "first to find things out: look at things, ask, and put what you found to the one it is about while you are alone with them."),
    "schemer": ("talker",
                "You want to win by working on people, not by collecting proof. Find out what they hide, and use it: keep quiet for something "
                "in return, threaten, trade, ask favours, get promises. Look at the buttons on your screen and press them. Once you have "
                "a name you are fairly sure of, get as many people as you can to promise it, get them into one room, and settle it. Then "
                "wait until the story ends."),
    "nightowl": ("fixer",
                 "You do not trust anybody and you hardly sleep. While the others are in bed you creep about: count who is in their bunks, "
                 "wait in the dark, go outside, follow anybody you see. If something comes at you, stand your ground and use whatever is to hand. "
                 "In the day, look closely at anything that was touched in the night, and tell people to their faces what you saw."),
    "careful": ("talker",
                "You are an ordinary, slightly nervous player. You go to bed at night and get up for breakfast. When something bad has happened you go "
                "and look at it properly, ask people how they are and where they were, and listen. You say what you honestly feel. You go out alone after "
                "dark at least once because you forgot something, and if anything frightens you, you run."),
    "hothead": ("fixer",
                "You make your mind up fast and get it wrong as often as not. Accuse people, demand that somebody is locked up, shout, swear, and press for "
                "a decision on the first thing that looks suspicious. When things go badly, say so, and blame somebody. Do not wait to be sure. When there "
                "is nothing left to argue about, sleep or wait until something happens, and play on until the story ends."),
    "closer": ("talker",
               "You want to finish. Put together what you already know, look at whatever is new, talk it over with one person you trust, then name the "
               "guilty one to whoever is in charge and say what your proof is. Afterwards talk to the one you caught, ask why, and "
               "decide what to do about them. Then wait until the story ends."),
    "trader": ("talker",
               "You love loot and getting stronger. Search dark and out-of-the-way places, pick up anything that might "
               "be worth money, sell it, buy what you need, pay what is owed, and type \"improve <skill>\" whenever the "
               "screen says you have grown. By about two thirds of your turns, start bringing the story to an ending: "
               "do what would settle it, then wait until the day it is decided."),
}

SAY_SCHEMA = {"type": "object", "properties": {"say": {"type": "string"}, "notes": {"type": "string"}},
              "required": ["say", "notes"]}

PLAYER = """You are a person playing a text adventure. You know nothing about it beyond what has been on your screen.
Your character is called Robin. When people say Robin they mean you, so never speak to Robin.
{habits}
{warning}
Type the way a real player does: one short, plain line. To do something, type only the action ("go to the mill", "take the rope"). To speak, type only the words, starting with the person's name. Never both in one line.
Do one thing at a time. React to what just happened. If something fails twice, try something else.

This is turn {turn} of {turns}.
Your notes: {notes}
What you typed before: {typed}

What has been on your screen lately:
{screens}

Reply as JSON: {{"say": "<your next line>", "notes": "<your notes, rewritten in under 100 words: what you have learned, where you have been, what to do next>"}}"""


def screen(world: World, cid: str) -> str:
    """The side panel, as text."""
    s = asdict(actions.observe(world, cid))
    names = lambda xs: ", ".join(x["name"] for x in xs) or "-"
    out = [f"[{s['place']} | {s['time']}]",
           "Ways on: " + ", ".join(e["name"] for e in s["exits"]),
           f"People: {names(s['people'])}" + (f". Also {s['crowd']}" if s["crowd"] else ""),
           f"Things: {names(s['items'])}. Carrying: {names(s['carried'])}"]
    if table := leverage.table(world, cid):  # the page's Bargain boxes, and the line they leave
        out.append("Bargain button. To press it, type: bargain with NAME: offer: X; for: Y")
        out += [f"  {names([x for x in s['people'] if x['id'] == b['id']])}. X: {' / '.join(o['name'] for o in b['offers'])}. "
                f"Y: {' / '.join(o['name'] for o in b['wants'] if not o['id'].startswith('vote:'))} / Vote against NAME" for b in table]
    for f in leverage.can_force(world, cid):
        out.append(f"Button: settle it now against {f['name']}")
    if m := s.get("mystery"):
        out.append(f"{m['title']}: {m['question']} ({m['days_left']} days until {m['deadline']})")
    notes = [n["text"] for lead in actions.leads(world, cid) for n in lead["notes"]][-5:]
    if notes:
        out.append("Journal: " + " | ".join(notes))
    return "\n".join(out)


def shown_text(events: list[dict]) -> str:
    out = ""
    for e in events:
        if "speaker" in e:
            out += f"\n[{e['speaker']}] "
        elif "notice" in e:
            out += f"\n({e['notice']})"
        else:
            out += e.get("t") or e.get("say") or ""
    return out.strip()


def signs(turns: list[dict]) -> list[str]:
    """What code can spot: failures, turns that were only refused, and people repeating themselves."""
    out = [f"turn {i}: {t['error']}" for i, t in enumerate(turns, 1) if t["error"]]
    out += [f"turn {i}: only refused: {t['typed']!r} -> {t['shown']}" for i, t in enumerate(turns, 1)
            if t["shown"].startswith("(") and t["shown"].endswith(")") and "\n" not in t["shown"] and not t["error"]]
    said = Counter(line.strip() for t in turns for line in t["shown"].splitlines() if line.startswith("[") and
                   len(line) > 30)
    out += [f"said {n} times: {line}" for line, n in said.items() if n > 1]
    return out


NEW = ("This game is new and probably buggy, so do not expect things to work. Keep playing anyway: if something will "
       "not work, try other words, then another way, then go somewhere else. Say in your notes what seemed broken.")


async def play(name: str, turns: int, out: Path, module, models, spent, max_usd: float, god: bool = False,
               warning: str = "", knows: tuple[str, ...] = (), begin: int = 0, seed: str | None = None) -> list[dict]:
    """models(role, task) -> a client. Returns one record per turn taken."""
    preset, habits = PERSONAS[name]
    world = World.create(out / f"{name}.world", module, seed=seed)
    build = {k: v for k, v in creation.PRESETS[preset].items() if k != "label"}
    cid = actions.join(world, "Robin", ["god"] if god and "god" in module.traits else [], build=build)
    if knows or begin:  # begin once the opening is over, with these found out already
        while world.state.running:
            actions.unfold(world, cid)
        for k in knows:
            actions.learn(world, cid, k)
    while world.state.minute < begin:  # the story goes on without them until then
        verbs.pass_time(world, cid, min(20, begin - world.state.minute))
        list(sway.moves_due(world))
        sway.act_due(world)
        actions.unfold(world, cid)
    screens, record = [f"{module.intro}\n{screen(world, cid)}"], []
    log = out / f"{name}.txt"
    log.write_text(screens[0] + "\n")
    player: LLMClient = models("player", name)
    notes = "none yet"
    for turn in range(1, turns + 1):
        if spent() >= max_usd or world.state.ending or world.state.characters[cid].dead:
            break
        typed, failure = "", ""
        for _attempt in range(2):
            try:
                reply = await player.complete(
                    PLAYER.format(habits=habits, warning=warning, turn=turn, turns=turns, notes=notes,
                                  typed=" / ".join(t["typed"] for t in record[-12:]) or "nothing yet",
                                  screens="\n\n".join(screens[-5:])), schema=SAY_SCHEMA, max_tokens=700)
                typed = str(reply.parsed["say"]).strip() or "look around"
                notes = str(reply.parsed.get("notes") or notes)[:800]
                break
            except Exception as e:  # the player's own failure is not the game's
                failure = type(e).__name__
        if not typed:
            log.open("a").write(f"\n(player failed: {failure})\n")
            break
        events, error = [], ""
        try:
            async for event in play_turn(world, cid, text=typed, interpreter=models("interpreter", name),
                                         narrator=models("narrator", name), speaker=models("npc", name),
                                         teller=models("teller", name)):
                events.append(event)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"[:300]
        shown = shown_text(events)
        record.append({"typed": typed, "shown": shown, "error": error})
        screens.append(f"> {typed}\n{shown}\n{screen(world, cid)}")
        log.open("a").write(f"\n{screens[-1]}\n" + (f"!! {error}\n" if error else ""))
    log.open("a").write(f"\n=== final notes: {notes}\n")
    world.close()
    return record


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("personas", nargs="*", help=f"from: {', '.join(PERSONAS)} (default: all)")
    p.add_argument("--pack", default="hollin_ford")
    p.add_argument("--god", action="append", default=[], help="a player to give the town's testing trait (may repeat)")
    p.add_argument("--buggy", action="store_true", help="tell the players the game is new and probably broken")
    p.add_argument("--turns", type=int, default=30)
    p.add_argument("--max-usd", type=float, default=0.20)
    p.add_argument("--lane", default="haiku", help="lane for reading and most speech")
    p.add_argument("--teller", default="sonnet", help="lane for people with an account")
    p.add_argument("--begin", type=int, default=0, help="minutes from the story's first midnight to start at")
    p.add_argument("--seed", default=None, help="the game's dice")
    p.add_argument("--knows", default="", help="clues found out already, with commas: starts after the opening scene")
    a = p.parse_args()
    names = a.personas or list(PERSONAS)
    if unknown := set(names) - set(PERSONAS):
        p.error(f"unknown personas: {', '.join(unknown)}")
    cfg = Config.load(ROOT / "orchestrator.toml")
    lanes = {r: a.lane for r in ("player", "interpreter", "narrator", "npc")} | {"teller": a.teller}
    router = Router(cfg)
    out = ROOT / "playtests" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    log = EventLog(str(out / "events.db"))

    def models(role: str, persona: str) -> Metered:
        lane = lanes[role]
        return Metered(router.client(lane), cfg.models[lane], log, role, f"play:{persona}")

    def spent() -> float:
        return sum(log.spent(f"play:{n}")["cost_usd"] for n in names)

    module = load_module(ROOT / "packs" / a.pack)
    print(f"{len(names)} players, up to {a.turns} turns each, cap ${a.max_usd}: {out}", flush=True)
    records = await asyncio.gather(*(play(n, a.turns, out, module, models, spent, a.max_usd, n in a.god,
                                     NEW if a.buggy else "", tuple(k for k in a.knows.split(",") if k), a.begin, a.seed) for n in names))
    lines = []
    for n, record in zip(names, records):
        use = log.spent(f"play:{n}")
        found = signs(record)
        lines += [f"## {n}: {len(record)} turns, {use['calls']} calls, ${use['cost_usd']:.3f}",
                  *[f"- {s}" for s in found], ""]
    lines.append(f"Total: ${spent():.3f}")
    (out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
