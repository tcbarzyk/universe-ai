# An engine for text RPGs you talk your way through

An engine for text adventures where you type whatever you like, in your own words, and a place full of people answers.
They have jobs, secrets, grudges and somewhere to be at three o'clock. There is no list of right answers, and things go
on happening whether or not you are there to see them.

The engine runs the world, and each story is a separate module that plugs into it: a village, a radio station, a ship.
Eight stories come with it, and you can write your own.

![The play page: the story on the left, and on the right a map and who is in the room](docs/play.png)

*The Marguerite, one of the stories included. You helped bury the captain at sea on Tuesday. It is Thursday, and he is at
breakfast.*

## What you can do

- **Say anything to anyone.** Ask, lie, threaten, comfort, blackmail or make a promise. People remember what you said,
  and so does everyone who overheard it.
- **Change people's minds.** Show someone proof, or a good enough lie, and they act on it: they report it, hand something
  over, change sides or stop speaking to you.
- **Send people on errands.** Ask someone to fetch a thing, open a door or pass on a message. If they agree, they walk
  there and do it.
- **Use your hands.** Pry, tie, burn, cut, climb, wedge and patch. If something is mentioned, you should be able to pick it
  up, break it or use it on something else.
- **Work it out yourself.** The journal files each clue under the question it belongs to, and says who or what it
  came from. It never tells you what to think, and has a blank page for your own theories.
- **Finish it your way.** Each story has several endings, including one for doing nothing at all.

You can make your own character, or bring one from another game. If a turn goes badly, undo it.

## Why it doesn't fall apart

Most AI storytellers make the world up as they go. Doors move, dead men turn up again by accident, and anyone will agree
to anything if you insist. Here **the code runs the world, and the AI does the reading and the talking**.

```
what you type  ->  AI works out what you mean
               ->  code decides what happens, and records it
               ->  AI tells it, and speaks for the people there
```

- **The AI cannot change the world.** It can suggest what an unusual idea might do, but code checks the suggestion and
  makes the change. Where everything is, who knows what and what is locked are all recorded facts.
- **People know only what they should.** Each has their own knowledge, memories and opinion of you. Code
  decides which clues someone is ready to give you.
- **Every game is a list of events.** Replaying the list rebuilds the game exactly. That is how saving and undo work.
- **Stories are data.** Each one is a text file of places, people, things, clues and endings. The engine knows nothing
  about ships or villages, so a new story is mostly writing, and a checker catches things like a clue nobody could ever find.
  [The town guide](design/TOWN_GUIDE.md) shows how to write one.
- **It is tested without the AI.** Nearly 900 tests run in seconds and cost nothing.

[ARCHITECTURE.md](ARCHITECTURE.md) goes further into how it works.

It is still a work in progress. The AI sometimes invents a small detail or misreads a line; saying it more plainly, or
undoing the turn, usually sorts it out.

## Quick start

For a Mac or Linux computer. Install [`uv`](https://docs.astral.sh/uv/), then, in this folder:

```
uv sync
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
PLAY_LANE=haiku PLAY_TELLER=sonnet ./play-web
```

Open <http://127.0.0.1:8095>, pick a town, type a name and press **Start a fresh game**.
[PLAYING.md](PLAYING.md) explains how to play.

Playing this way uses Claude through a Claude Console account, which is billed separately from a claude.ai
subscription. A short game usually costs a few cents. The Marguerite, played to the end, cost about a dollar.

## Letting friends play

```
brew install cloudflared
PYTHONPATH=src uv run python -m play.share add sam   # one invite each
./play-share
```

`./play-share` prints a web address. Send each friend that address with `/?invite=THEIR-CODE` on the end. Your computer
has to stay on. `share.toml` holds the codes, the towns on show and the daily spending limits. Their games are in
`saves/friends/`, and what they report is in `saves/reports.jsonl`. The address changes each time you start it.

To keep one address on a domain of your own, whose DNS has to be at Cloudflare:

```
cloudflared tunnel login
cloudflared tunnel create game
cloudflared tunnel route dns game play.example.com
```

Then add `address = "play.example.com"` and `tunnel = "game"` to `share.toml`, above `[invites]`.

## Stories included

The game calls each of these a town, even the ship.

| Town | What it is |
|---|---|
| The Marguerite | October 1962. A cargo ship stopped in mid-Atlantic, and a captain who does not know he has died. The newest, and the one to start with |
| Sallow | A drought uncovers a village flooded in 1947, and something in your grandmother's cellar |
| The Wedding at Otter's Weir | The dowry box is gone the day before a wedding between two families. Smaller, and a good first town too |
| Night Shift | A death at a late-night radio station, with telephones and lies |
| The Hanging at Gallow Cross | A thief hangs at dawn for something he says he did not do |
| Carrick | A mining village where someone is moving about in workings that are shut |
| Hollin Ford | A river town before its harvest festival. The oldest |
| The Paper Heron | A short one, on the morning of a river parade |
| Switchboard, The tally office | Small places for testing telephones and puzzles |

Each town is a folder in `packs/`. **The files there give away the answers**, so play a town before reading it.

## Settings

| Setting | What it does |
|---|---|
| `PLAY_LANE=haiku` | Runs every part of the game on one model |
| `PLAY_TELLER=sonnet` | Uses a stronger model for the people with a lot to tell |
| `PLAY_SAVES=<folder>` | Keeps saved games and the cost log somewhere else |

Without `PLAY_LANE` the game runs on local models through [Ollama](https://ollama.com) (`ollama pull qwen3:14b`), which
costs nothing and plays noticeably worse. Which model does what is set in `orchestrator.toml`.

## What else is here

- **The game**: the engine is in `src/rpg/`, the play page in `src/play/` and the towns in `packs/`.
- **The Control Room** (`./controlroom`, <http://127.0.0.1:8090>): a local page for talking over the design and
  recording decisions.
- **The orchestrator** (`./orch status|add|run`): a small task board that runs models on queued work, with a spending
  cap.
- `./play [world]` is a bare terminal version with no AI: looking, walking, taking and waiting only.

## Working on it

```
uv run pytest -q      # no live model or network needed
```

Checks against real models cost a few cents each:

```
PYTHONPATH=src uv run python scripts/replay.py --cap 0.14   # are typed lines still read correctly?
PYTHONPATH=src uv run python scripts/playtest.py --pack sallow   # model players try a town
PYTHONPATH=src uv run python scripts/usage.py               # what play has cost (free)
PYTHONPATH=src uv run python scripts/between.py saves/w73.world --all   # what people did with each other (free; spoilers)
```

| Read | For |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | How a turn works and where things are |
| [design/DECISIONS.md](design/DECISIONS.md) | What has been decided. Only this is built from |
| [design/TOWN_GUIDE.md](design/TOWN_GUIDE.md) | Writing a new town |
| [design/ROADMAP.md](design/ROADMAP.md) | Where it stands and what is next |
| [CLAUDE.md](CLAUDE.md) | Rules for AI agents working here |

The other files in `design/` are discussion notes, some of which spoil towns.
