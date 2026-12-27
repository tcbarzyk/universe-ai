# Roadmap and architecture

A record of the discussion so far. "Where it stands" is as of 2026-12-26; the rest dates from 2026-12-23. `DECISIONS.md` is what agents may build from. Nothing here adds to
it: items marked **proposed** or **flagged** are not decided.

## What we are building

A text RPG engine with data-only town modules. The first, Hollin Ford, is an old-school adventure with mysteries, lore,
funny and perilous set pieces, and simple characters who act on their own account. It should feel open: anything
plausible may be attempted, and it has consequences (D-030).

Two concerns have shaped most choices:

1. **Scale.** Quality and cost must hold up as towns, people and actions are added, mostly on cheap models.
2. **Interest.** The player needs things to want and do, and a world that visibly answers.

The engine should also become the framework for generating other towns and scenarios (`TOWN_GUIDE.md`).

## Architecture

### The rules that hold it together
- Code owns the truth; models interpret what was typed and put results into words.
- Only `world.apply` changes state, and state is replayed from events.
- Nothing setting-specific in `src/rpg/`. Towns are data in `packs/`.
- Player-facing output comes from what the character can perceive.
- Randomness is seeded, and tests use a mock model.

### A turn

```
typed words -> turn.py (model reads them as actions)
            -> verbs.py (one handler per action; resolve.py works out names)
                 no handler -> improv.py (model proposes effects, code checks and applies them)
            -> others react: deeds.py, sway.py, agency.py, needs.py
            -> narrator and characters put the results into words
```

| Part | Job |
|---|---|
| `deeds.py` | Taking, breaking, giving, hitting; who saw, and what it does to your name |
| `sway.py` | Persuasion: what people believe, feel and mean to do (D-029) |
| `agency.py` | What people do about it: report, fetch, arrest, lock up (D-031) |
| `needs.py` | What people lack, what they hold against you, lies found out (D-032) |
| `npc.py` | What each person is told before they speak |

### Choices worth remembering
- **One shared set of actions, chosen by code** (D-031). People react first; acting on their own needs comes later.
- **Free-form actions must change something real, or say they cannot.** The story may not claim more than happened.
- **Needs name results, not chores** (D-032). Fetching, buying, persuading, stealing and lying should all count. No
  "work for eight hours".
- **The world gives an illusion of life** (D-022). Change should be noticeable; we do not simulate everything.
- **Fix causes.** When a playtest finds a fault, look for what lets that kind of fault happen.

## Where it stands

**Working:** eight story towns and two test towns; free-text play with a map and journal; persuasion, blackmail, catching
people out, telephones, errands and wants; character creation and levels; doing things to things; looking and searching
with no dice (D-058); clues that have to be asked for (D-059);
a journal that files clues under the question they answer, with a page for the player's own notes (D-064). The Marguerite
has been played to its best ending.

**Known weak spots**
- The journal has just been rebuilt (D-064) and has not been tried by new players.
- People make up small details that the town does not hold, and sometimes speak as if something happened that did not.
- A question is sometimes read as an attempt to persuade.
- The older towns are retired: new rules are not carried back to them.
- Some clues draw conclusions where they should only say what was seen.

## Roadmap

### Next (proposed, not decided)
1. Have other people play The Marguerite, on one laptop to begin with, and fix what they trip over.
2. A new town with more dealing between people.
3. Later: hosting it, with a spending cap, separate games for each player and a way to send feedback.

### Flagged for later
- Character tiers, and promoting a crowd stranger to a central character.
- Memory summaries, so long play stays affordable.
- Combat (parked) and currency (D-025; how it works is open).
- Automated playtesting with agents that do not know the solution.
- Generating towns from a framework.
- Life-sim elements.

## From the side discussion (ideas and suggestions, not decisions)

### The architecture in brief
- Code owns the truth; models interpret and talk. A save is the starting town plus a list of events.
- A world is places joined by paths, holding people and objects, with a clock and facts about what happened.
- Space is coarse (no positions or rooms), objects are thin, and character is mostly prose.

**Weak spots**
- NPCs act in several separate ways.
- Knowledge is split across several fields.
- There are two kinds of conversation.
- Authored deeds sit alongside free-form effects.
- Some files are large.
- News is global.

**Possible cleanup:** one "an actor does an action" path, and things with properties and relationships.

### Scale
- Model cost per turn should hold up. Code and content would not yet.
- **20 towns** would need a layer above towns, local law, news and reputation, travel, summaries of distant towns,
  snapshots for loading, and a town generator with checks.
- **A big city** would need districts, tiers of people (written, lightly sketched, crowd), detail only nearby, factions
  as actors and news that spreads. Try one dense district first.
- **Cheap to do early:** give news and reputation a location.

### Where the user wants it to go
- More of the traditional RPG in the original idea: combat, quests, treasure and grand adventures.
- Factions to join, deeper relationships, longer questlines and lots of interconnection.
- An undo button for any action.

### Suggestions for getting there
- **The loop:** a need, a dangerous place, fight, sneak or talk, a reward, and a change back home.
- **Town and wilds:** the town is for talk and intrigue, the wilds for danger and treasure.
- **Combat:** short and dangerous, one exchange per turn, with wounds, and people who flee or yield. The town must
  survive anyone dying.
- **First test:** a few rooms under the watchtower with one enemy, one trap, one treasure and one person who wants
  something from down there.
- **Factions, relationships and questlines** as shared state tracked by code. Start with two rival factions.
- **Undo:** rewind a turn's events. Unlimited at first, for debugging.

### Other gaps
Direction for the player, NPCs' own lives, money and progression, pacing, long-term memory and testing for fun.

### Open questions
- Should fights be rare and frightening, or frequent?
- Should undo stay unlimited?
- Do we want the split between town and wilds?

### Points to settle if these are taken up
- **Quests:** D-032 has players learn of needs from talk and sight, not from a quest list. Longer questlines could work
  that way, but a quest log would be a change.
- **Undo:** D-005 gives each world one forward timeline, with forking. Undo could be built as a fork from just before
  the action, or D-005 would need revisiting.
- **Combat** is still parked, and how it would work is open. D-017 leaves lethality to each module.
- **Killing:** D-032 says nothing is unforgivable until killing exists, so combat would reopen that.

## Models and cost
- Live play uses Claude Haiku for reading and most speech, with Sonnet for the people with a lot to tell. The terminal and browser
  take other model settings, including local ones.
- A playtest of about 75 turns has cost roughly 3 to 5 cents. The Marguerite, played to the end, cost about $1.05.
- Before paid runs: say how many calls and the expected cost, then report real usage.
