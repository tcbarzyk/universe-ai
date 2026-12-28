# Project notes for Claude (and any agent working here)

Text-RPG engine (`src/rpg`) with data-only game modules (`packs/`), plus an agent orchestrator and Control Room. Read `ARCHITECTURE.md` first; `README.md` is the way in for people.

## Commands
- Env: `uv sync`. Run tests: `uv run pytest -q`. Python 3.12, pydantic v2.
- Orchestrator CLI: `./orch status|add|run [--dry-run]` (config in `orchestrator.toml`, tasks in `tasks.db`).
- Control Room (web UI): `./controlroom` -> http://127.0.0.1:8090. Design chat + decision proposals live in `src/controlroom/`; the shared "brain" is `design/` (VISION, OPEN_QUESTIONS, DECISIONS). **Agents may only build from accepted entries in `design/DECISIONS.md`.**
- Data files (all gitignored): `control.db` (chats, proposals), `tasks.db` (task board, shared with `./orch`), `events.db` (every model call/event).
- Models per role are set in `orchestrator.toml` (`designer`, `master`, `worker`, `judge`); swap local -> Claude by editing that file + `ANTHROPIC_API_KEY`.
- Play (terminal, no model): `./play [world-name]`. Browser: `./play-web` -> http://127.0.0.1:8095 (`src/play/`; turn loop in `rpg/turn.py`).
- Local models: Ollama at `http://127.0.0.1:11434` (`dolphin3` pulled). Open WebUI via `./start.sh`.

## Making a town
Follow "How to make one" in `design/TOWN_GUIDE.md`: ask the person first, and meet "The bar".

## Rules
- **Only `rpg/world.py:apply` changes world state.** New behaviour = validate in `rpg/actions.py`, emit an `Event`, handle it in `apply`.
- **Nothing setting-specific in `src/rpg/`.** Content goes in `packs/`.
- **Player-facing output comes from `actions.observe`.** Never expose `private` fields.
- **Where a thing is relative to another is data, never only prose.** Packs say `lies = ["on", "woodpile"]`; the game keeps it in `state.placed` and drops it when either moves; anything a model makes up says its support in `rests`/`support`. `rpg/lint.py` fails a pack that only says it in words. The same goes for any new state (on fire, open, broken): a field the engine can act on, then words written from it.
- **If it is mentioned, it is there.** Anything a description, a deed's text or a person mentions is an item, or can be
  made one when reached for, and working it does what it is for. `rpg/lint.py` (`unreal`) checks packs for it.
- **Keep the kinds of fact about a person apart.** `description` is looks only; `doing` is what they are busy with as
  the story opens; why they are somewhere is state that every move records (`world._send` requires it); `shaken` is
  feeling, not actions. Anything that can change is state, never prose.
- **Never use unseeded randomness.** Replaying events must give the same state (store roll results in the event).
- **Never call a model directly.** Use `LLMClient`; tests use `MockLLM`. No test may need a live model or network.
- "Module" means a game package; engine parts are "components".
- Stay inside your task's file ownership. Every task ends with `uv run pytest -q` passing.
- Keep it small. Don't add dependencies, abstractions or agents without a failing test or spec that needs them.

## Budget awareness
The user is on a $20 Claude subscription and may add a few dollars of API credit. Prefer local models for bulk work, cap output sizes, and never loop retries unbounded.

## Lessons learned (append here)
- Prompt fixes found in playtests tend to borrow the pack's words as examples. Keep engine prompts setting-neutral
  (`tests/test_engine_neutral.py`); per-module wording goes in the pack's `[setting]`.
- Open WebUI persists settings in its DB; env vars don't override saved config. Dolphin 3 has no tool support in Ollama, so function calling is set to `legacy`.
- When the reader gets a line wrong, give it the missing fact before writing a rule. Rules that overrule it live only in
  `rpg/overrides.py`, with tests of lines they change and leave alone.
- Whoever answers gets the conversation whole, once, in order, last in the prompt (`writer.thread`), with what they have already
  asked and been shown. When talk stops making sense, look for a missing or cut-off fact there before adding a rule.
- Paid tests are for batches, not for every change. Most changes need only `uv run pytest -q`. After a batch that changes how
  lines are read, replay the affected lines (`scripts/replay.py --only ...`). One blind game per big batch, on Haiku. Ask
  before any paid test over $0.25.

