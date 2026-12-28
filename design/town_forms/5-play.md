# Stage 5: Play

1. `uv run pytest -q`.
2. Add lines to `scripts/replay.py`, typed as a person would, several wordings of each key action. Say the cost, run it.
3. Play it twice without your notes: once carefully, once breaking things.
4. Have it played blind by someone (an agent will do) who has read neither the pack nor the plan. They report where they
   were stuck or bored, what they solved too soon, and anything a character made up. Say what it will cost first.
5. Fix, and say what changed without giving away the answer.
6. Count the problematic inventions and add a line to `design/PLAYTESTS.md`.

Every test with a real model runs on Haiku, in every role: `PLAY_LANE=haiku PLAY_TELLER=haiku`.

## Counting inventions
A problematic invention is something the model made up that breaks the rules it was given:
- it contradicts the town, the evidence or something already shown;
- it names a person, place, thing or way that is not in the game, so that a player could go after it;
- it says that something happened, moved or changed hands when it did not.

Harmless colour (a joke, an opinion, a childhood memory) is not counted. Count each made-up thing once per game, from the
whole transcript, and give the rate per 100 turns, so that towns and versions can be compared.

Then read what the model had been told at that moment (`events.db`) and sort each one. The number that matters most is
**the model had the right facts and went against them, in a way that could mislead the player**. Give apart from it:
- facts that were missing or muddled, and acts passed on wrongly: those are the game's or the town's to fix;
- small details that mislead nobody;
- repeats of one failure, and any that came from the tester being stuck in a loop or typing something odd.

## Watch for
- Misleading the player, and misunderstanding them without saying so. These are the worst faults.
- A lead that fizzles, or a person asking again for what they have been given.
- Words not backed by the world: someone said to leave who is still there.

**Then the person plays.** Afterwards tell them everything and ask what they liked.
