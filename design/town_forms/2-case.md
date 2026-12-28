# Stage 2: Case (SPOILERS)

## What happened
Write it as `[past]` in the pack: a row for every person and for the player, from the evening before (or whenever it
starts to matter) up to the opening, cover stories beside the truth. Look at it with
`PYTHONPATH=src uv run python scripts/past.py packs/<id>`; it lists holes and stories somebody would have seen through.
Do not repeat it in `knows`. Then ask of everyone "why did they not just...?" until there are answers.

## The questions
For each mystery: the question as the journal puts it, and the answer.

| Case | Part | Shown by (proof, or a pair of pointers) | Found where | Second way |
|---|---|---|---|---|
| | how it was done | | | |
| | that it was them | | | |

## Lies
| Who lies | The lie | What breaks it (two or more) | What they give up when caught |
|---|---|---|---|

## The false trail
Who else it could be, what points there, and what would show it is wrong. Write a case for them only if a wrong
accusation should be able to stick.

## If the player does nothing
What happens, when, and the warnings on the way. Every way it can end.

## Check
- The answer takes three links from three places, and cannot be given from the first room.
- Each step is short and about people. No chain through several odd objects.
- Not obvious, and not an inside job anyone can see from the start.
- A clue says what was seen or heard, names who it is about, and draws no conclusion.
- `uv run pytest -q` passes (every case can be proved, every clue reached, every ending possible).
- Someone who did not write it reads this and says where it is too easy or makes no sense.
