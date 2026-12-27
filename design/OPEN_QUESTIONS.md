# Open questions

Nothing below is decided. Work through them with Claude Code (or the Design chat).

## Foundations
- What is the core experience that leads: a world that remembers and reacts, conversation with persistent characters, rules-driven adventure, or emergent simulated stories?
- "Open world": a large map to travel, or freedom in how you approach situations?
- What does "immersive" mean concretely: depth of world, character memory, atmosphere, consequences?
- Player's relationship to the world: one character, a party, or a god-like observer?

## The "creative AI behind the scenes" (the Director)
- A story starts as a human+AI co-written seed and the AI expands it during play. What happens to those expansions: do they stay in that playthrough only, or can you "promote" good ones back into the story?
- How is a story seed made: a guided co-writing tool (e.g., a "story studio" chat that produces a structured seed), or free-form documents?
- What is in a story seed (premise, themes, characters, starting point, secrets, tone, banned clichés)?
- How does the Director stay interesting rather than generic (secrets, themes, banned clichés, specificity rules, surprise)?
- How much should the Director steer versus follow the player? What does it do when the player ignores its plans?

## Rules and freedom
- What is the "rules dial" per module, and what does each setting actually mean (freeform narrative, light stats, full deterministic combat/skills)?
- How much should be hard rules in code versus left to the language model?

## Persistence
- What happens when a story seed is started in a world where its events already happened or its characters are dead? (Likely the Director's job to adapt it.)
- How long is "long-form": dozens of sessions, hundreds of hours? This sets how much memory the engine must manage.
- Can a playthrough be exported, branched or rewound (save slots, "what if" forks)?
- What counts as canon in a playthrough (what the player saw, what the Director privately planned, what the AI invented)?

## Scope and practicalities
- First module (open world, late medieval low fantasy): what is in the starting town and its surroundings, and what pressures are at work there?
- Do NPCs move and live on their own schedules while the player is elsewhere?
- Single-player only, or something multi-user later?
- What is the smallest playable slice that proves the idea?
- How should the game's parts map onto agent teams?

## Combat (parked by the user, not decided)
- How heavy should combat lean on traditional RPG rules (rounds, stat blocks, dice) versus AI free-flow narration?
- Do fights get their own mode and panel, or are they ordinary risky actions with consequences?
- Until decided: no creatures, no combat rounds. `design/RPG_RULES.md` describes one possible shape only.

## Picking up and using items (flagged by the user for later discussion)
- What can items do beyond being carried? Tools giving bonuses to rolls, weapons, armour, food, keys, things that open or break other things?
- How free-form is use: does "use the rope on the well" work for any item and any target, with the model judging, or only for uses the module defines?
- Do improvised things (a found branch, a rock) have any use, and who decides what it does?
- Can people take, give, trade or steal items, and what do they notice?
- Since answered in part: items can be opened, broken, burned, tied and used on one another (D-030, D-034).
  `design/RPG_RULES.md` suggests weapons, armour and tools modify rolls; that is a sketch, not a decision.

## Answered 2026-12-22 (see DECISIONS.md D-021 onward)
- Ignored needs have consequences, but the player is never the only person who can meet a need. Settled.
- The world gives an illusion of life: visible, meaningful change that never disrupts play. Settled.
- Persuasion, bribery and threats come after people take visible actions. Settled.
- Currency and weapons useful in combat: yes. How either works is still open.

## Still open after that
- What is the first adventure's mystery? To be drafted as options (ideas: tie it to the old tower). The user said later.
- How do ignored needs actually play out: what is the visible cost when someone else covers them?
- Which visible actions come first (a fight, a gift or theft, two people interacting)? Not chosen.
- How does money work: coins, prices, wages? Not designed.
- How much of the world moves while the player is away? Only that it must stay visible and understandable.

## Automated playtesting (flagged by the user for later, 2026-12-22)
The user should not have to replay a module over and over to find out whether a story is coherent and playable.
- Wanted: agents that play content modules, explore particular situations and mysteries, and report problems.
- Sketch only, not decided: (a) code checks with no model (every clue reachable, endings reachable, no single point of
  failure); (b) player agents that do not see the solution and play naturally, typos and all, under a turn and cost cap;
  (c) a reviewer that reads transcripts for contradictions, dead ends and clues noted but never spoken.
- Problems found by hand so far, worth testing for: keyword matching missed natural questions; key evidence hidden behind
  a search roll with no hint; people with nothing to say gave no pointer; a clue recorded without being said.

## Character tiers and promotion (flagged by the user for later, 2026-12-22)
- Wanted: probably different types of character for central ones versus random ones.
- Wanted: flexibility for a random character to become a central one.
- Today (not a decision): one kind of person. An authored `account` switches on free conversation, the said-check, longer
  memory and the `teller` model; everyone else uses the older trigger-and-inject path. Crowd strangers have no account.
- To settle: what separates the tiers (depth of knowledge, model, whether they act on their own); what triggers a
  promotion; how a promoted stranger's account is written and kept consistent with what they have already said; whether
  model choice should be tied to having an account at all.

## Player actions and item use (next to discuss, 2026-12-22)
- The user wants to work on this after the first stakes and endings.
- Today: only deeds a module lists change anything; other attempts roll and are narrated. Items matter only through
  what they `give` (so far "fire").

## A "use" button (flagged by the user for later, 2026-12-24)
- Idea, not yet decided: a button in the play page for "use X on Y" (say, the hook on the nest holes), so that
  interactions need not be typed.
- Why: the user's view is that the model is strongest at dialogue; physical actions are where typing gets misread.
- To settle: whether it is one general "use on" or a few plain verbs; which things can be picked as targets; how it
  sits beside typing, which stays.

## A director over the story (flagged by the user for later, 2026-12-24)
An agent that watches the whole game and could invent deals, consequences and endings the town did not plan, beyond the
fixed list of D-040. More expensive and more complicated; not now.

## Physical actions that achieve nothing (flagged by the user for later, 2026-12-27)
- The problem: "I hurl the lever over" gets a reply that sounds as if it worked, though nothing changed.
- Idea, not yet decided: let the model be playful with it (there is some other lever, it gets hurled with great drama)
  while saying plainly that what matters is still as it was, and pointing the player back to what is really in the room.
  Random actions stay fun, and a confused player is redirected.
- To settle: how this sits with "if it is mentioned, it is there" (an invented lever has to exist or be allowed); who
  writes the "nothing changed" part, the game or the model; when to redirect and when to just let them play.
