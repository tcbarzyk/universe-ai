"""The project brain: plain markdown files in design/ that humans and agents share.

Decisions only enter DECISIONS.md through `append_decision`, which the app calls
when the user accepts a proposal.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

EDITABLE = ("VISION.md", "OPEN_QUESTIONS.md", "DECISIONS.md")
_BLOCK = re.compile(r"^## (D-\d+): (.*)$", re.MULTILINE)
_FIELD = re.compile(r"^- \*\*(\w+):\*\* (.*?)(?=^- \*\*\w+:\*\* |\Z)", re.MULTILINE | re.DOTALL)


class Brain:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def read(self, name: str) -> str:
        if name not in EDITABLE:
            raise KeyError(name)
        p = self.root / name
        return p.read_text() if p.exists() else ""

    def write(self, name: str, text: str) -> None:
        if name not in EDITABLE:
            raise KeyError(name)
        (self.root / name).write_text(text)

    # -- decisions -------------------------------------------------------------

    def decisions(self) -> list[dict]:
        text = self.read("DECISIONS.md")
        matches = list(_BLOCK.finditer(text))
        out = []
        for i, m in enumerate(matches):
            body = text[m.end(): matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            fields = {k.lower(): v.strip() for k, v in _FIELD.findall(body.lstrip("\n"))}
            out.append({"id": m.group(1), "title": m.group(2).strip(), **fields})
        return out

    def next_decision_id(self) -> str:
        nums = [int(d["id"][2:]) for d in self.decisions()]
        return f"D-{(max(nums) + 1 if nums else 1):03d}"

    def append_decision(self, title: str, decision: str, why: str,
                        alternatives: str = "", today: date | None = None) -> str:
        did = self.next_decision_id()
        block = (
            f"\n## {did}: {title.strip()}\n"
            f"- **Status:** accepted\n"
            f"- **Date:** {(today or date.today()).isoformat()}\n"
            f"- **Decision:** {decision.strip()}\n"
            f"- **Why:** {why.strip()}\n"
        )
        if alternatives.strip():
            block += f"- **Alternatives:** {alternatives.strip()}\n"
        path = self.root / "DECISIONS.md"
        existing = path.read_text() if path.exists() else ""
        path.write_text(existing.rstrip("\n") + "\n" + block)
        return did

    def snapshot(self) -> str:
        """Everything the designer needs to know, for its system prompt."""
        return (
            f"=== VISION.md ===\n{self.read('VISION.md').strip()}\n\n"
            f"=== DECISIONS.md (accepted; everything else is undecided) ===\n"
            f"{self.read('DECISIONS.md').strip()}\n\n"
            f"=== OPEN_QUESTIONS.md ===\n{self.read('OPEN_QUESTIONS.md').strip()}"
        )
