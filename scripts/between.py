"""What the people of a town did with each other in a game: seen or not, and what came of it. SPOILERS. No model, changes nothing.
Scenes that the town stages for everybody are not counted, nor are answers people give the player with others by.

    PYTHONPATH=src uv run python scripts/between.py saves/w73.world [--all]

Each dealing is put in one of three heaps, by what the save shows and not by how it reads:
  real    it changed what somebody does: whom they suspect most, what they own up to, a vote, how the story stands, or it was acted on
  slight  somebody learned something they did not know, and nothing has come of it
  empty   nobody learned anything: at most, two people like each other less
"""

import json
import sqlite3
import sys
from collections import Counter

from rpg import actions, suspicion
from rpg.module import ModuleDef
from rpg.world import Event, WorldState, apply


ENDS = {"truce": "they agreed to leave each other alone", "turned": "it turned them against somebody else", "believed": "they were believed"}  # a feud is slight


class Replay:
    """Enough of a world to ask questions of, without opening the save for writing."""

    def __init__(self, path: str):
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        meta = dict(db.execute("SELECT key, value FROM meta"))
        self.module = ModuleDef.model_validate_json(meta["module"])
        self.state = WorldState.initial(self.module)
        self.state.seed = meta.get("seed", "")
        self.events = [Event(type=t, character=c, data=json.loads(d)) for t, c, d in db.execute("SELECT type, character, data FROM events ORDER BY id")]


def dealings(path: str) -> tuple[Replay, list[dict]]:
    w = Replay(path)
    s, m, out, open_meets = w.state, w.module, [], {}
    asked = set()  # confrontations the player set going
    fallout: dict[tuple, list] = {}  # (who, to) -> what others took from an argument before it was carried out
    argued, sought = None, ""
    for i, e in enumerate(w.events):
        d, new = e.data, None
        cid = next(iter(s.characters), "")
        here = s.characters[cid].place if cid else ""
        at = lambda p: s.things[p].at  # noqa: E731
        if e.type == "intends" and not d.get("own"):
            asked.add((d["person"], d["target"], d["text"]))
        if e.type == "intends":
            argued = (d["person"], d["target"])
            fallout[argued] = []
        elif e.type not in ("suspects", "felt", "remembered"):
            argued = None
        if e.type == "sought":
            sought = d["who"]
        first = (suspicion.top(w, d["person"]) or ("",))[0] if e.type == "suspects" else ""
        if e.type == "whispered":
            got = next((x.data for x in w.events[i + 1:i + 3] if x.type == "suspects" and x.data["person"] == d["to"]), None)
            new = {"kind": "gossip", "who": d["person"], "to": d["to"], "at": at(d["person"]), "seen": at(d["person"]) == here,
                   "text": got["say"] if got else "", "key": got["key"] if got else "", "of": got["of"] if got else "",
                   "before": (suspicion.top(w, d["to"]) or ("",))[0], "learned": bool(got)}
        elif e.type == "passed":
            word = next((x for x in s.words if x.id == d["id"]), None)
            new = {"kind": "news of the player", "who": d["from"], "to": d["to"], "at": at(d["from"]), "seen": at(d["from"]) == here,
                   "text": word.text if word else "", "word": d["id"], "learned": True}
        elif e.type == "acted" and d.get("target") in m.people:
            told = next((x.data for x in reversed(w.events[max(0, i - 8):i]) if x.type == "admitted" and x.data["person"] == d["target"]
                         and x.data["to"] == d["person"]), None)
            how = d.get("settled", {}).get("how", "")
            new = {"kind": {"confront": "argument", "tell": "telling", "visit": "visit", "shun": "falling out"}[d["act"]], "who": d["person"],
                   "to": d["target"], "at": d["at"], "seen": False, "text": d.get("text", ""), "sent": (d["person"], d["target"], d.get("text", "")) in asked,
                   "learned": bool(told) or bool(how) or d["act"] in ("tell", "visit"), "fallout": fallout.pop((d["person"], d["target"]), []), "real": f"{d['target']} owned up" if told else
                   ENDS.get(how, "") or (f"{d['target']} agreed" if d.get("gives") else "")}
        elif e.type == "resolved" and d["done"] and (mv := m.moves[d["move"]]).who and mv.meets:
            new = {"kind": "written scene", "who": mv.who, "to": mv.meets, "at": mv.at, "seen": mv.at == here, "text": mv.news or mv.seen,
                   "learned": True, "real": "it was written to matter" if mv.sets else ""}
        elif e.type == "beat" and (x := open_meets.get(d["meeting"])):
            if d.get("deed"):
                x["real"] = f"it got done: {d['deed']}"
            x["seen"] = x["seen"] or here == x["at"] and s.minute < x["until"]
        if e.type == "raised" or e.type == "pressed" or e.type == "whispered":  # what they were told has been used
            for x in out:
                # "raised" is also set by any reply with both names in it: only somebody who came looking for the player counts
                if e.type == "raised" and x.get("word") == d["id"] and x["to"] == d["who"] == sought:
                    x["real"] = x.get("real") or "had it out with the player over it"
                if e.type == "pressed" and x.get("key") == d["key"] and x["to"] == d["person"]:
                    x["real"] = x.get("real") or f"went and confronted {d['of']} with it"
                if e.type == "whispered" and new and x.get("key") and x.get("key") == new.get("key") and x["to"] == d["person"]:
                    x["real"] = x.get("real") or "told somebody else"
        apply(s, m, e)
        if e.type == "suspects" and argued and (d["from"] == argued[0] or d["key"] == f"accused:{argued[0]}"):
            top = (suspicion.top(w, d["person"]) or ("",))[0]
            fallout[argued].append((d["person"], top if top != first else "", d["person"] != argued[1]))
        if e.type == "suspects":
            for x in out[-1:]:
                if x["kind"] == "gossip" and x["to"] == d["person"] and x["key"] == d["key"] and (t := suspicion.top(w, x["to"])) and t[0] != x["before"]:
                    x["real"] = f"now suspects {t[0]} most"
        if new:
            new |= {"minute": s.minute, "same": any({x["who"], x["to"]} == {new["who"], new["to"]} and x["text"] == new["text"] for x in out)}
            out.append(new)
            if e.type == "acted" and s.meetings:
                open_meets[s.meetings[-1]["id"]] = new
                new["until"] = d["until"]
    for x in out:
        for p, turned, bystander in x.get("fallout", []):
            x["learned"] = x["learned"] or bystander
            if turned:
                x["real"] = x.get("real") or f"{p} now suspects {turned} most"
        x["heap"] = "empty" if x["same"] and not x.get("real") or not x["learned"] and not x.get("real") else "real" if x.get("real") else "slight"
    return w, out


def report(path: str, every: bool) -> str:
    w, all_ = dealings(path)
    hours = (w.state.minute - w.module.start_minute) / 60
    lines = [f"{path}: {len(all_)} dealings between people in {hours:.0f} hours of the story, {sum(x['seen'] for x in all_)} of them in front of the player.", ""]
    lines += [f"{'':22}{'all':>5}{'seen':>6}{'real':>6}{'slight':>8}{'empty':>7}"]
    for kind in [*dict.fromkeys(x["kind"] for x in all_), "ALL"]:
        xs = [x for x in all_ if kind in (x["kind"], "ALL")]
        heap = Counter(x["heap"] for x in xs)
        lines.append(f"{kind:22}{len(xs):>5}{sum(x['seen'] for x in xs):>6}{heap['real']:>6}{heap['slight']:>8}{heap['empty']:>7}")
    people = [p for p in w.module.people]
    pairs = Counter(tuple(sorted((x["who"], x["to"]))) for x in all_)
    never = [f"{a}+{b}" for i, a in enumerate(people) for b in people[i + 1:] if not pairs[tuple(sorted((a, b)))]]
    lines += ["", "Pairs: " + ", ".join(f"{a}+{b} {n}" for (a, b), n in pairs.most_common()), "Never: " + (", ".join(never) or "nobody")]
    if every:
        for x in all_:
            lines += ["", f"{actions.clock_text(w.module, x['minute'])}, {x['at']}. {x['who']} -> {x['to']}, {x['kind']}"
                      f"{', in front of the player' if x['seen'] else ''}{', sent by the player' if x.get('sent') else ''}. {x['heap'].upper()}"
                      + (f": {x['real']}" if x.get("real") else ": the same again" if x["same"] else ""), f"   {x['text']}"]
    return "\n".join(lines)


if __name__ == "__main__":
    try:
        print(report(sys.argv[1], "--all" in sys.argv))
    except KeyError as e:
        sys.exit(f"This game was saved by an older version, and cannot be replayed any more ({e}).")
