"""Letting friends play over the internet. Off unless PLAY_SHARE names a settings file (see ./play-share).

    PYTHONPATH=src uv run python -m play.share add sam      # a new invite
    PYTHONPATH=src uv run python -m play.share remove sam

Everyone gets a code. It is the only way in, it keeps their saves apart, and what they cost is counted under it.
The file is read again on every request, so inviting or removing somebody needs no restart."""

from __future__ import annotations

import re
import secrets
import sys
import time
import tomllib
from contextvars import ContextVar
from dataclasses import dataclass
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

COOKIE = "invite"
WORLDS = 20  # games one friend may keep
NEARLY = 0.8  # of a day's money: when a player is warned
WARNING = "You are close to today's limit. A few more turns, then your game waits until tomorrow."
player: ContextVar[str] = ContextVar("player", default="")  # who is asking; "" when the game is not shared

START = """# Who may play, and what it may cost. Not for committing: the codes are keys.
towns = ["station_ten", "marguerite"]   # the first is offered first
friend_a_day = 0.75                     # US dollars of model use for one friend since midnight
everyone_a_day = 3.00                   # and for all of them together

[invites]
"""


@dataclass
class Settings:
    towns: list[str]
    friend_a_day: float
    everyone_a_day: float
    invites: dict[str, str]  # name -> code


def read(file: Path) -> Settings:
    d = tomllib.loads(file.read_text())
    invites = {n: c for n, c in d.get("invites", {}).items() if re.fullmatch(r"[\w-]+", n) and len(str(c)) >= 8}
    return Settings(list(d.get("towns", [])), float(d.get("friend_a_day", 0.75)),
                    float(d.get("everyone_a_day", 3.0)), invites)


def midnight() -> float:
    now = time.localtime()
    return time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))


def spent_up(log, settings: Settings) -> str:
    """Why this player may not have another turn today, or "" if they may."""
    since = midnight()
    if log.cost_since(f"play:{player.get()}/", since) >= settings.friend_a_day:
        return "You have used up today's turns. Your game is saved: come back tomorrow."
    if log.cost_since("play:", since) >= settings.everyone_a_day:
        return "The game has used up today's turns for everyone. Your game is saved: come back tomorrow."
    return ""


def nearly(log, settings: Settings) -> tuple[bool, bool]:
    """(this friend, everyone): who is past the point of being warned."""
    since = midnight()
    return (log.cost_since(f"play:{player.get()}/", since) >= NEARLY * settings.friend_a_day,
            log.cost_since("play:", since) >= NEARLY * settings.everyone_a_day)


class Door:
    """Nothing is served without a code. `?invite=CODE` keeps it in a cookie, so the link is only needed once."""

    def __init__(self, app, file: Path):
        self.app, self.file = app, file

    def _who(self, code: str) -> str:
        return next((n for n, c in read(self.file).invites.items()
                     if code and secrets.compare_digest(code.encode(), str(c).encode())), "")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return None
        headers = dict(scope["headers"])
        code = parse_qs(scope["query_string"].decode("latin-1")).get(COOKIE, [""])[0]
        if code and self._who(code):
            keep = f"{COOKIE}={code}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax"
            return await _reply(send, 303, b"", [(b"location", b"/"), (b"set-cookie", keep.encode("latin-1"))])
        kept = SimpleCookie(headers.get(b"cookie", b"").decode("latin-1")).get(COOKIE)
        if not (name := self._who(kept.value if kept else "")):
            return await _reply(send, 401, b"You need an invite link to play.",
                                [(b"content-type", b"text/plain; charset=utf-8")])
        token = player.set(name)
        try:
            await self.app(scope, receive, send)
        finally:
            player.reset(token)


async def _reply(send, status: int, body: bytes, headers: list) -> None:
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def main(argv: list[str], file: Path) -> None:
    if len(argv) != 2 or argv[0] not in ("add", "remove") or not re.fullmatch(r"[\w-]+", argv[1]):
        sys.exit("use: python -m play.share add|remove <name>   (letters, numbers, - and _)")
    verb, name = argv
    if not file.exists():
        file.write_text(START)
        file.chmod(0o600)
    lines = [x for x in file.read_text().rstrip("\n").split("\n") if not x.startswith(f"{name} = ")]
    if verb == "add":
        code = secrets.token_urlsafe(9)
        lines.append(f'{name} = "{code}"')  # [invites] is the last table in the file
    file.write_text("\n".join(lines) + "\n")
    print(f"Invite for {name}: add /?invite={code} to the address ./play-share shows." if verb == "add"
          else f"{name} can no longer get in. Their saves are kept.")


if __name__ == "__main__":
    main(sys.argv[1:], Path(__file__).resolve().parents[2] / "share.toml")
