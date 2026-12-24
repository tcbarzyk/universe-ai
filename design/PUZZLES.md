# Doing things to the world: items, properties and puzzles

**Status, 2026-12-23: a first version is built** (`rpg/craft.py`, test room `packs/tally_office`). The rest of this
note is the proposal as first discussed, not a record of decisions (those live in `DECISIONS.md`).

Built: properties `locked`, `burns`, `breaks`; high things and what holds them up; tool abilities; joining two things;
a referee for unlabelled tools and unlabelled targets; since then, loose and
sealed things, things sewn in, sharp tools, people and the player standing on things, and a y/n before destroying.
`TOWN_GUIDE.md` says how to write them. The referee picks from a fixed list (nothing, burns, lights,
breaks, opens) and its ruling is saved. It never destroys what something else depends on, and warns once before
destroying anything. Not built: ordered or multi-step actions, clue-driven mechanisms. "Use" is offered only in towns
that label their things, so Carrick and Hollin Ford behave as before.

## Retrying and improvising (D-033)
Not built yet: the pouch of common tools; a check that anything important has a route with no dice in it; undo.
Aim, not a restriction: the same idea should get the same answer however it is worded (today an invented tool is filed
under the player's words), and a clever route should be quicker or cleaner than forcing it.

## What the user asked for
- Use items on other items; combine them; find clues in the surroundings; interact with things in particular ways.
- Puzzles that are not esoteric.
- Solving them in ways nobody wrote or intended.
- Behind it: a big AI world where you can do what you want.

## Today
Only acts a town lists change anything. Improvised attempts roll and are narrated. Items matter for what they `give`,
their value and their fuel. One precedent for what follows: whether a thing can be broken is judged by a model once, on
first try, then remembered (`rpg/deeds.py`).

## Proposal

### A puzzle states the problem, not the solution
The goal is a state of the world ("the ledger is in your hands", "the door is open"). Any route there counts.

### Things have properties, items have abilities
| Property of a thing | What it means | Ability that acts on it |
|---|---|---|
| shut / locked | keeps something in or out | opens (a key), pries (a bar) |
| burns | can be destroyed or made to smoke | flame |
| breaks | can be damaged, perhaps leaving parts | strikes, cuts |
| holds up | something falls, closes or opens when it goes | whatever removes the holder |

A first set of abilities: pries, cuts, strikes, flame, ties, reaches, holds (carries water, sand and so on).

- Using an item on a thing is matched by code: ability against property. No model call.
- Combining makes a new item with both abilities (rope + hook).
- A failed try says why ("the rope is a yard short"), never just "nothing happens".

### Three routes to an unplanned solution
1. **Rules combine.** Burn the barred door; the smoke brings out whoever is behind it.
2. **A referee for odd ideas.** Asked to tie a belt to a hook, when the belt has no listed ability, a small model says
   whether it plausibly could. It may only choose from the fixed abilities, with a limit ("short", "weak"). Code decides
   what follows. The ruling is saved, so it holds from then on. "No, because..." is a normal answer.
3. **People.** Persuading, bribing, deceiving or provoking someone into doing it.

### Clues and particular ways
- Details that appear only on a closer look, or with light.
- Ordered actions (three levers, in the order a rhyme gives).
- A town may still write special set pieces on top of the rules.

### Why this suits generated towns
A generator only labels things. Because the outcomes are rules, code can search for at least one solution before anyone
plays. It cannot promise that for anything a model improvises.

## Risks
- **The referee says yes too readily.** Limits, rolls, a closed list of abilities, and testing it on silly cases.
- **Reading what the player typed.** Each new way to act is another thing to mistake (see the scorecard). Keep it to one
  shape: verb, target, and optionally the item used.
- **Effects the prose does not know about.** The writer must be told what changed, or it will contradict it.

## Open questions for the user
1. Are these four properties the right first set? What would you try first that they miss?
2. Should a wrong or destructive solution be able to lose something for good (burning the ledger with the door)?
3. A new small room to prove it, or retrofit part of Carrick?

## Test room (skip this if you want to play it blind)
**Problem:** get the ledger out of a shut-up tally office. The door is locked; a window is barred; the ledger is on a
high shelf; one person has the key and no reason to hand it over.

Routes it should allow: get the key from its holder (persuade, pay, trick); pry the window bar; burn the door (and risk
the ledger); once a gap exists, reach the ledger with rope and hook or by stacking crates.

**It passes if** at least four different approaches work, at least one of them nobody wrote down, silly ones are refused
with a reason, and a replayed save gives the same result.

## Cost
Rules and tests: free (no model). Each turn: as now. The referee: one small-model call the first time something new is
tried. Trying the room on real models should be a few cents; the scorecard is not needed for it.

## Where things are, and fire (first version, test room)
Position relative to another thing is data: `lies = ["on", "woodpile"]` in a pack, `state.placed` in a game. It goes when
either thing moves or is destroyed, and `rpg/lint.py` fails a pack that states it only in words. New states follow the
same rule: a field the engine can act on, with the words written from it (also in CLAUDE.md).

With `[rules] resolver = true`, something set alight burns over several turns (`rpg/fire.py`): just caught, fierce, dying,
gone. After two turns it spreads to flammable things touching it (on, in, under, against), never to anything needed to
finish. It can be beaten out by hand early on. Not built: wet, noise and smoke, falling, free-form details.
