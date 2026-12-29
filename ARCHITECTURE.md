# Architecture

> **Status (2026-12-26):** playable in the browser with eight story towns and two test towns. Design decisions live in
> `design/DECISIONS.md`; the lines the engine is checked against are in `design/REPLAY_CASES.md`.

Two systems live in this repo:

1. **`src/rpg/`**: the game engine (the product). Setting-agnostic.
2. **`src/orchestrator/`** + **`src/controlroom/`**: tooling to run agents and manage the design (the experiment).

Terminology: a **module** is a game package (`packs/<name>/`); the engine's own parts are **components**.

`rpg/wants.py` stirs people into acting on what they want (D-053). A pack's `[wants.x]` is split into a need and a move
when it loads, so the rest of the engine sees only those two.

## Principles
1. **Code owns the truth, the AI interprets and narrates.** Models never change world state directly.
2. **Modules are data.** Nothing setting-specific goes in `src/rpg/`.
3. **State is derived from events.** Module snapshot + append-only events = the world. Enables saving and forking.
4. **One clock per world** (D-005); many characters per world (D-003).
5. **Testable without a live model.**

## Engine (`src/rpg/`)

### A turn

```
typed line
  -> reader (turn.interpret): one model call that sees the whole scene and names the steps
  -> overrides.apply: the few places code overrules it
  -> verbs.perform: one handler per step; code allows or refuses, and commits Events
  -> writer / narrator / npc: told what happened and where everything now is
```

Models propose and describe. Only `world.apply` changes state.

**The reader** is given the place, every thing with its description and facts, what is out of reach or sewn into
something, who is here and what they sit on or visibly hold, which openings lead where, what somebody here wants that
you carry, and what you carry. When it reads a line wrongly, look first for a fact it was not given.

It may answer `nothing` (the line would change nothing) and may leave a target blank. Code then asks "Who?" or "What?"
if there is more than one choice, and the next line answers. Destroying something asks y/n.

### Where a step is carried out

| Route | For | Decides by |
|---|---|---|
| `resolver.py` then `craft.py` | acting on things in a town that sets `resolver = true` (all but `carrick` and `hollin_ford`) | rules: reach, locks, loose and sealed, fire, sharp, sewn in; a referee model only for uses nobody labelled |
| `deeds.py` | taking, breaking, giving, hitting elsewhere | ownership, witnesses, dice |
| `improv.py` | anything without a handler | a judge model proposes effects from a short list; code checks each |
| `past.py` | who was where before the opening | one table per town; code works out who was with whom and checks cover stories |

The first and the other two overlap (two ways to take, break and burn). Merging them means moving the older towns to
the first set of rules, which changes how they play, so it has not been done.

### Overrides (`overrides.py`)

All in one file, each with tests of lines it changes and lines it leaves alone:

- no fire is started or put out unless the words ask for it
- a tool is used only if the player named it
- a line that opens with somebody's name is speech to them
- no violent word, no blow
- going through a named opening is moving
- giving what somebody wants, to nobody in particular, gives it to them
- handing over the thing somebody trades for makes the trade; a question or an "if" hands over nothing

### Looking and searching (D-058)

No dice and no model. Looking at a thing gives everything in, on or under it; searching a room gives only what lies
loose out of sight. The text printed is the town's own.

### Getting a clue out of someone (D-059)

Code limits which clues a person can give now (`actions.clues_on_offer`). A judge model reads whether the line asks for
one, going by the clue's `asks`; word matching is used only if no model answers. The speaker is told to get it across,
and the journal notes it in the town's exact words. Once told, a clue is only named to the speaker, so it is not
repeated unasked. Cover stories are the exception: they are held word for word so they do not drift.

### Troubles and the journal (D-064)

What is wrong with someone comes in two steps. A hint that shows (`seen`) is told when you are with them, two a turn at
most, and recorded in `state.noted`. The trouble itself goes in the journal only once it has been said: a judge model reads
the reply (`npc.voiced`), or a scene stage lists it in `tells`. That is recorded in `state.voiced`.

`actions.mystery` gives the journal its questions and clues, and `actions.leads` the jobs, people and what is coming. The
player's own notes are kept in the save's `meta` table, outside the events: no model sees them and undo leaves them alone.
Which clues are new is remembered by the browser.

### Positions and properties are data

`state.placed` records what a thing, a person or the player is on, in, under, against or beside. Items may be
`high`, `shut` (loose or sealed), `crude`, `within` another item, or able to `cuts`, `pries`, `raises` and so on.
A thing a person holds in plain sight is an item whose `place` is that person, with `in_hand`: it can be looked at, not read.
Words are written from these records; `lint.py` fails a module that says them only in prose.

### Files

| File | Job |
|---|---|
| `module.py`, `lint.py` | Load and check a module's `module.toml` |
| `world.py`, `save.py` | `WorldState`, `Event`, `apply`; one SQLite file per world |
| `actions.py` | Validated actions and `observe` (what a character can perceive; no secrets) |
| `turn.py` | The reader's prompt and the flow of a turn |
| `overrides.py` | See above |
| `verbs.py` | One handler per action |
| `resolver.py`, `craft.py`, `fire.py` | Acting on things |
| `deeds.py`, `improv.py`, `resolve.py` | Older routes, and working out what a name means |
| `talk.py` | What a line settles before it is answered, and what the answer binds. Every way of talking goes through it |
| `writer.py`, `npc.py`, `check.py`, `grounding.py` | What is told and said, and checking it against what is known |
| `suspicion.py` | Who suspects whom and why, telling each other, accusing, and votes (D-071) |
| `theory.py` | Thinking the trouble over with somebody, quiet scenes, in which nobody does (D-088), and an uproar, in which nobody can think of anything else (D-092) |
| `ambush.py` | Somebody who cannot be made out comes at the player alone in the dark, settled in one turn (`[attacks]`, D-090) |
| `rounds.py` | A stage where each person does something in turn, in the order the player picks (D-094) |
| `sway.py`, `agency.py`, `needs.py`, `favours.py`, `wants.py` | Persuasion, what people then do, what they lack, want and hold against you |
| `tasks.py`, `orders.py` | Errands of several steps; ordinary things made to order |
| `phones.py`, `onair.py`, `catching.py`, `blackmail.py` | Telephones, broadcasting, catching someone out, "do this or I tell" |
| `record.py`, `word.py`, `telling.py` | What each person has been through, how news travels, trimming what did not happen |
| `use_on.py`, `creation.py` | Using one thing on another; who your character is |
| `rules.py`, `cli.py` | Dice; terminal play |

World state is two stores (see `design/WORLD_MODEL.md`): `things` and `statements`. `src/play/` serves the browser page.

### Checking changes

`uv run pytest -q` uses no live model. `PYTHONPATH=src uv run python scripts/replay.py --repeat 3` runs typed lines
from real play against the real model (a few cents; results in `playtests/replay/`). A passing row shows the line was
handled once it was known about, not that new phrasings will be.

## Orchestrator (`src/orchestrator/`)

**Phase 1 is built and tested** (no live models needed):

- `board.py`: SQLite task DAG (pending → running → done/failed), dependency-gated, atomic claim, per-task prompt/schema/cost.
- `llm.py`: `LLMClient` interface, `MockLLM`, `OllamaClient` (schema-constrained JSON).
- `config.py` + `orchestrator.toml`: model lanes with prices, roles → ordered lanes, budget cap, concurrency, max attempts.
- `router.py`: role → lane; attempt N uses lane N, so **retries escalate** to a stronger model.
- `ledger.py`: spend ledger with a **hard cap**; worst-case reservations are taken before each call so concurrent workers can't overshoot.
- `runner.py`: async worker pool (semaphore concurrency), validate → done/retry/fail; budget hit stops cleanly and leaves tasks pending.
- CLI: `./orch add|status|run [--dry-run]` (`--dry-run` prints the plan and worst-case cost, makes no calls).

Ollama and Anthropic providers are built. Not built yet: a `gemini` provider, a Batch API path, worktree-per-builder integration, Claude Code agent charters, cost dashboard.

### Model lanes

| Lane | Models | Used for |
|---|---|---|
| architect | Opus (Claude Code) | contracts, design, integration, final review |
| builder | Sonnet (Claude Code, git worktree each) | one component per task, with tests |
| worker | local Ollama → Haiku | wide mechanical fan-out: test cases, content, sweeps, triage |
| judge | Haiku / local | grading transcripts, classification |

## Control Room (`src/controlroom/`)

Local web app (FastAPI + one HTML page) at http://127.0.0.1:8090.

- **Design chat (built):** talk to a Designer model grounded in the `design/` brain. It never decides; "Propose decision" extracts a structured proposal from the chat, and only an explicit Accept appends it to `design/DECISIONS.md`. Everything not in DECISIONS.md is treated as undecided.
- **Dashboard (built):** run state, spend vs cap, task table (click a row for its result, Retry on failed/done), add-task form, Start/Stop run, and a live activity feed from the persistent event log (`events.db`; click an event for its full prompt/output). Polls every 2s.
- **Master chat (built):** a model (role `master`) turns requests into *proposed actions* (add_task, run, stop, retry, set_budget). Nothing executes until you click Apply; every action is re-validated server-side (known role, unique id, existing dependencies, prompt size, budget bounds). It only queues work you ask for or that follows from accepted decisions.
- A task automatically receives the output of the tasks in its `depends_on` (up to 4000 chars each).
- Providers: Ollama and Anthropic both implemented behind `LLMClient`; a role is pointed at either in `orchestrator.toml`.

## Known issues / future work (flagged, deliberately not fixed yet)

**Design chat: long conversations and context**
- Only the last 30 *messages* (not tokens) are sent each turn, plus the whole `design/` brain. Older chat is invisible to the model; decisions in `DECISIONS.md` are the durable memory.
- No token-budget guard. `qwen3:14b` runs with a 32,768-token context; a very long window could overflow and Ollama may truncate silently (behavior not verified).
- No rolling summary of older chat, and no "new session / archive" button.
- The brain snapshot grows with every accepted decision and is sent in full every turn.
- Local prefill time grows with prompt length, so long chats get slower.
- Chat is a single linear thread: no branching/forking, no editing or regenerating earlier messages.
- Streamed chat calls report no real token usage (events are logged with estimates); fix when Claude lanes are used.
- "Propose decision" treats the click as endorsement of the latest concrete proposal; the model can still paraphrase badly, so review the card before Accept.

**Orchestrator**
- Master chat actions that spend money are only applied when you click Apply, but there is no per-day budget, only a per-run cap.
- `set_budget` from the master chat is in-memory only (resets when the server restarts).

## Repo layout

```
src/rpg/            game engine
packs/              game modules (data)
saves/              world save files (gitignored)
src/orchestrator/   board, llm clients, config, router, ledger, runner, CLI
src/controlroom/    web app: design chat, dashboard, master chat
design/             vision, decisions, open questions, drafts
docs/               the README's picture
specs/              specs that agents implement
scripts/            replay and playtest runners
tests/
```
