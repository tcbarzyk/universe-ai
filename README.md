# A text RPG you talk your way through

A text adventure engine where you type what you do and say, and a town full of people answers. Each town has its own
people, secrets and something that needs settling. There is no one right way through.

The engine holds the facts and an AI puts them into words. The code decides what is where, who knows what and whether
something worked. The AI reads what you typed and speaks for the people, but it cannot change the world by itself.

This is a work in progress. The writing sometimes invents details, and the journal and play page are due to be
redesigned.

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
subscription. A short game usually costs a few cents, and a long one more.

## Towns

| Town | What it is |
|---|---|
| Sallow | A drought uncovers a village flooded in 1947, and something in your grandmother's cellar |
| The Wedding at Otter's Weir | The dowry box is gone the day before a wedding between two families. A good first town |
| Night Shift | A death at a late-night radio station, with telephones and lies |
| The Hanging at Gallow Cross | A thief hangs at dawn for something he says he did not do |
| Carrick | A mining village where someone is moving about in workings that are shut |
| Hollin Ford | A river town before its harvest festival. The oldest and largest |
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

- **The engine** (`src/rpg/`) knows nothing about any particular town. [ARCHITECTURE.md](ARCHITECTURE.md) explains it.
- **The play page** (`src/play/`).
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
```

| Read | For |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | How a turn works and where things are |
| [design/DECISIONS.md](design/DECISIONS.md) | What has been decided. Only this is built from |
| [design/TOWN_GUIDE.md](design/TOWN_GUIDE.md) | Writing a new town |
| [design/ROADMAP.md](design/ROADMAP.md) | Where it stands and what is next |
| [CLAUDE.md](CLAUDE.md) | Rules for AI agents working here |

The other files in `design/` are discussion notes, some of which spoil towns.
