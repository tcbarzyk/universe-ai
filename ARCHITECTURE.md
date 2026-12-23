# Architecture

> **Status (2026-12-21):** Engine milestone 1 (world core, no AI) is built. Design decisions live in
> `design/DECISIONS.md`; the milestone plan is `design/ENGINE_PLAN.md`.

Two systems live in this repo:

1. **`src/rpg/`**: the game engine (the product). Setting-agnostic.
2. **`src/orchestrator/`** + **`src/controlroom/`**: tooling to run agents and manage the design (the experiment).

Terminology: a **module** is a game package (`packs/<name>/`); the engine's own parts are **components**.

## Principles
1. **Code owns the truth, the AI interprets and narrates.** Models never change world state directly.
2. **Modules are data.** Nothing setting-specific goes in `src/rpg/`.
3. **State is derived from events.** Module snapshot + append-only events = the world. Enables saving and forking.
4. **One clock per world** (D-005); many characters per world (D-003).
5. **Testable without a live model.**

## Engine (`src/rpg/`)

```
player command ─▶ actions.py (validate) ─▶ Event ─▶ save.World.commit ─▶ world.apply ─▶ WorldState
                                                                                      │
                        terminal now; narrator + context panel next ◀── actions.observe (Scene)
```

| File | Job |
|---|---|
| `module.py` | Load and validate a module's `module.toml` |
| `world.py` | `WorldState`, `Event`, `apply` (the only code that changes state) |
| `save.py` | One SQLite file per world |
| `actions.py` | Validated actions and `observe` (what a character can perceive; no secrets) |
| `cli.py` | Terminal play: `./play [world-name]` |

`turn.py` (milestone 2): the interpreter model turns free text into validated `actions` calls; the narrator model is given only the resulting facts and `Scene`. The narrator is instructed, not guaranteed, to add nothing: the side panel is the source of truth. `src/play/` serves the browser page.

A turn: `turn.py` reads the words and runs the flow; `verbs.py` has one handler per action; `resolve.py` works out who or what a name means; `improv.py` turns anything without a handler into checked effects; `deeds.py` covers taking, breaking, giving and hitting; `sway.py` persuasion; `agency.py` what people then do about it; `needs.py` what people lack, what they hold against you, and lies found out.

World state is two stores (see `design/WORLD_MODEL.md`): `things` (people and objects) and `statements` (beliefs, memories, details). Events are unchanged; `apply` builds both.

`npc.py` (milestone 3): each person's prompt holds only their own persona, secret, memories (last 14) and what they can see. Talking and witnessed deeds are stored as events. Not yet built: memory summaries, gossip between people, people moving.

## Orchestrator (`src/orchestrator/`)

**Phase 1 is built and tested** (`uv run pytest -q`, 30 tests, no live models needed):

- `board.py`: SQLite task DAG (pending → running → done/failed), dependency-gated, atomic claim, per-task prompt/schema/cost.
- `llm.py`: `LLMClient` interface, `MockLLM`, `OllamaClient` (schema-constrained JSON).
- `config.py` + `orchestrator.toml`: model lanes with prices, roles → ordered lanes, budget cap, concurrency, max attempts.
- `router.py`: role → lane; attempt N uses lane N, so **retries escalate** to a stronger model.
- `ledger.py`: spend ledger with a **hard cap**; worst-case reservations are taken before each call so concurrent workers can't overshoot.
- `runner.py`: async worker pool (semaphore concurrency), validate → done/retry/fail; budget hit stops cleanly and leaves tasks pending.
- CLI: `./orch add|status|run [--dry-run]` (`--dry-run` prints the plan and worst-case cost, makes no calls).

Not built yet: `anthropic` / `gemini` providers (waiting on API credits), Batch API path, worktree-per-builder integration, Claude Code agent charters, cost dashboard.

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
specs/              specs that agents implement
tests/
```
