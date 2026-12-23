# Engine build plan

The focus is the engine. Hollin Ford (FIRST_SLICE.md) is throwaway proof-of-concept content.

## Ground rules
- The engine holds nothing setting-specific. A module is a folder of data: places, people, pressures, rules, tone.
- Code owns the truth (who is where, what happened). The AI interprets and narrates; it never changes state directly.
- Models are swappable per role (local now, Claude later).

## Milestones (each one is something you can try)
| # | Milestone | You can |
|---|---|---|
| 1 (**done**) | World core, no AI | Walk around, look, wait, save and load, in a terminal |
| 2 (**done**) | Free text + narrator + basic play page with context panel | Type anything and get it narrated |
| 3 (**done**) | People and memory | Talk, walk off, come back and be remembered |
| 4 | Actions, traits, character creation | Attempt risky things; make or pick a character |
| 5 | Pressures, schedules, Director | Leave and find the town has moved on |
| 6 | Many characters, forking | Play a second character in the same world, or fork it |

## Proposed technical choices (say if you disagree)
- Python. One SQLite save file per world, with an event history so forking is possible later.
- The placeholder code in src/rpg is replaced, not extended.
- The play page is separate from the Control Room (players vs. builders).


## Direction update (2026-12-22)
The next milestones follow `design/ADVENTURE_DIRECTION.md`: lore, one real adventure around the old tower, people acting in view, then tasks, incidents and generation.
