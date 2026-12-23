# Adventure direction (Hollin Ford and beyond)

Status: **accepted** parts point to decisions in `DECISIONS.md`. **Proposed** parts are suggestions the user has not yet
confirmed; do not build from them until they are accepted.

## Where the game stands (2026-12-22)
The engine is solid but the game is thin: you can talk, walk, search, trade and take risks, but nothing is at stake, nothing
happens unless you push, and there is no reason to be here. The content (a toll, grain, gossip) is deliberately mundane.
The next work is about making it an adventure, not about making the engine more reliable.

## Accepted
- Focus: old-school adventure with mysteries, legends, lore and funny/perilous set pieces (D-020).
- Characters are simple but can be talked with meaningfully, take actions and interact with each other (D-020).
- Needs arise from world state; tasks are built by code from real things and checked by code; the model only voices
  them; ignoring a need has consequences but never makes the player the only one who can meet it (D-021).
- Illusion of a living world, not a full simulation (D-022). Change is visible, matters and never confuses.
- People act in front of the player (a fight, giving or taking an item, two people interacting). Persuasion and bribery
  mechanics come after that (D-023).
- Reason to be here from the character's backstory; a Goals section in the journal (D-024).
- Currency will exist; weapons will be useful in combat. How is open; combat stays parked (D-025).

## Proposed (not yet accepted)
**Three layers of content.** (1) Handcrafted set pieces: mysteries, ruins, legends; finite and solvable; written with
Claude's help because humour and peril come from the premise. (2) Adventures generated from authored shapes (a legend, a
place, a guardian, a lie people believe, a reward), generated ahead of time and saved, only once there are real examples to
copy. (3) A living layer: people with wants acting, rumours moving, incidents arriving.

**Moving on is the main loop.** Solving a place reveals leads outward (a legend points to a ruin days away). Lore is what
connects places. We do not try to make one town endless.

**People acting.** When time passes, a person with a want may do one thing from a small menu the engine validates (move,
tell someone, give or take an item, leave), chosen with seeded dice, with the model only adding flavour. Shown to the
player when it happens in their presence (D-023).

**Lore as a structure.** Legends that are true, partly true or false, linked to places, found through people,
inscriptions and objects. This also gives the journal real leads.

**Task engine.** Templates with slots, each with a completion check in code. First types: fetch, deliver, scout a place,
check out a rumour. Needs come from state (a low charcoal stock sends the player through the woods; a lost item may be in
the tower cellar). Clocks on ignored needs; another person covers it after a while, at a visible cost.

**Build order.** Lore structure; then one real Hollin Ford adventure around the old tower; then people acting in view; then
tasks and incidents; then generation. Character creation (backgrounds, life-sim needs) comes with the later pass.

## Built so far
- Daily schedules (D-026): `schedule` blocks per person in the module; position comes from the clock; busy and asleep
  change how they talk and cost a little regard if pressed; `wait` can target a person; arrivals and departures are
  shown. Not built: one-off exceptions to a schedule (only authored night blocks, like the miller's).

## Open
See `OPEN_QUESTIONS.md`, "Still open after that".
