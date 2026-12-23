# Doing things to the world: items, properties and puzzles

**Status: proposal for discussion, 2026-12-23. Nothing here is a decision** (those live in `DECISIONS.md`), and nothing
is built.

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
