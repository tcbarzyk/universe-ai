# What a town or scenario needs (DRAFT, grows as Hollin Ford does)

For writing new modules by hand now, and for generating them later. Generation itself is not designed yet.

## Checked automatically
`src/rpg/lint.py`, run over every pack by `tests/test_packs.py`. A generated module would have to pass the same checks.
- Something in plain view shows what the goal is about (`goal.seen_in`).
- Every clue can be reached.
- Each conclusion has at least three separate sources.
- There is an ending for a player who does nothing, and whatever a change needs can be found somewhere.

## What is at stake (D-028)
List the few things the story turns on (`[stakes]`), the states each can be in and how a player could change them, then
write `[[endings]]` as conditions on those states. Do not script solutions.

## People who act (D-029)
`[matters]`: the few facts that would move someone. `[moves]`: who does what about one once convinced or accused, after
how long, and what it changes. Without these, persuading someone never reaches an ending. `feels` sets who starts out
liking whom.

## Things that can be acted on (D-030)
`owner` on an item: whose it is, so taking or breaking it wrongs someone. `portion`: the part that can be carried off.
`breakable`: leave unset to have it judged once. `keeper` on a place: who can bar the door. `law`: who hears of wrongs.
`wants` on a person: items that would truly please them as a gift.

## What people do about things
`bold` (-2 to 2): runs for help, or settles it themselves. `powers`: `order` (can have someone seized) and `detain`
(does the seizing). `lockup`: where the seized are shut. A town with these needs no written arrest scene.

## Agreed, not checkable yet
- Old-school adventure: mysteries, legends, lore, funny or perilous set pieces (D-020 to D-025).
- People keep schedules, loosely rather than fixed (D-026).
- A mystery leaves one thing unexplained (chosen for Hollin Ford, D-027; not yet agreed as a rule for every town).

## Practice so far (not agreed as rules)
- Order of writing: the legend everyone tells, the truth behind it, how it is repeating now, a deadline, endings.
- People central to the mystery get an `account` in prose, with gated `reveal` passages; bit players get short facts.
- Secrets are gated by evidence already found.
- Nothing setting-specific goes into the engine.

## Not yet covered
Timed events (the night cart), how towns connect, how much of a town may be generated, and character
tiers (see OPEN_QUESTIONS).

## Needs (D-032)

Give a town two to four real lacks, each `[needs.<id>]`:

- `who`, and `title` (the journal line).
- What fills it, any of: `gift` (handing them that item), `stake` (that state coming about), `matters` (their believing
  one; `false` marks a comforting untruth, and `deny` names who knows better).
- `phases`: from a `day`, what is `seen` there and what they would say is `heard`. Make each step visibly worse.
- `reward` items and a `thanks` line.

Name results, not chores: a need should be fillable by fetching, buying, persuading, stealing or lying. Never ask for
hours of work or waiting.

## Ways that can be shut
- A path may name a `guard`. While that person is at one end of it and will not deal with the player, it is closed to
  them: they can go round by another way, or try to slip past (a roll). Offer another way round.
- A move may `pardons = true`: whatever is being done about the player is dropped. Leave `news` empty if it is quiet.
