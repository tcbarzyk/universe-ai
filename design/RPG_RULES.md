# RPG rules (DRAFT, not a decision)

Covers D-011 (hidden rules; traits), D-012 (character creation), D-017 (gritty, rare warned death), D-018 (numbers
visible for now), D-019 (tower, then poachers). Each module may change any of the numbers below.

## Character
- **Abilities** (1 to 5): Might, Nimble, Wits, Presence, Grit.
- **Skills** (0 to 3), trained: Fighting, Sneaking, Lore, Persuasion, Healing, Survival, Craft.
- **Traits**: named perks chosen at creation (e.g. "old soldier": +1 Fighting, "silver tongue": +1 Persuasion).
  A trait is data (which skill, how much, under what condition); the engine applies it. This is how a character excels (D-011).
- Character creation (D-012): pick a pre-made character, or describe yourself and the model proposes abilities, skills and
  traits within a point budget that code checks. The player may accept or edit.

## Resolution (anything risky or uncertain)
- Roll 2d6 + ability + skill + gear/circumstance modifiers against a difficulty: Easy 6, Routine 8, Hard 10, Extreme 12.
- Result tiers: beat it by 4+ = full success; meet or beat = success; miss by 1-3 = failure with a cost; miss by 4+ = bad failure.
- The interpreter proposes `ability`, `skill` and `difficulty` from fixed lists. Code validates, rolls with a seeded
  generator, stores the roll in the event. The narrator only describes the outcome.
- No roll for things that cannot fail (walking, looking, talking) or cannot succeed.

## Harm
- Wound levels: Fine, Scratched, Wounded, Badly wounded, Dying. Injuries (broken arm, fever) are conditions that modify rolls.
- The step to Badly wounded always comes with an explicit warning ("one more blow could kill you").
- Dying is incapacitation, not instant death. Death follows only from being Dying and hit again, or left untreated for hours.
- Healing: rest (slow), Healing skill, and some items.

## Combat (rounds) -- FLAGGED: parked by the user, shape undecided; see OPEN_QUESTIONS
1. The player says what they do (attack, defend, flee, use something, talk, anything else). The interpreter picks the approach.
2. Code resolves the exchange: opposed rolls (attack vs defence), weapon and armour modifiers, wound results.
3. Enemies act by code from their stat block and behaviour. They may flee at half strength or surrender.
4. The narrator describes the round. The panel shows each side's state and the rolls (visible for now).
- **Creatures** are authored in the module: abilities, skills, weapon, armour, toughness, behaviour, loot.

## Items
- FLAGGED, undecided (see OPEN_QUESTIONS): what items do. Sketch: weapons add to Fighting rolls and set damage; armour absorbs one wound step against some hits; tools give circumstance bonuses.
- Loot is authored or rolled from a module table with a seeded generator.

## Progression
- Skills improve by use: marks on hard or extreme successes, spend marks to raise a skill (visible). Gear and allies matter as much.

## Build order
1. Character sheet, traits, visible stats panel, resolution for risky actions. (step 1 built)
2. Harm and wounds from failed risky actions. (built: the interpreter judges danger none/low/high; failing a dangerous attempt
   costs wound levels; a single mishap never jumps past Badly wounded; death needs harm while Dying; rest heals one level per
   8 hours except from Dying; `treat` is a Healing roll, once per 8 hours; wound levels and penalties are module data)
3. COMBAT: parked, undecided.
4. The watchtower (dangers, finds, loot). Then the poachers. (tower built: three places, a `hazard` on paths rolls once per
   character and can wound; `hidden` items need a `search` roll at least their number; prose drafted by the `writer` swarm
   role and hand-corrected. Poachers not started; no creatures because combat is parked.)
5. Character creation flow. Progression.

## Exchanges and leads (added after the first real playtest)
- A person can hold items and `offers` them (`[[people.x.offers]]`: item, `wants` = "work" or an item id, minutes). The
  `trade` action checks and carries out the deal; the voice prompt lists only real offers, so talk cannot promise
  what the game will not do. Voices also get a directory of the real places and people, and are told not to invent more.
- The journal shows **leads**: only claims that mention a real place, person or thing, grouped under it, with a "go there"
  button. Chatter about nothing real is not shown.
- Open (not decided): what a weapon does. Nothing uses one yet. Money is not built.
- `scripts/compare.py <lane>` replays one scripted playthrough on a model lane; `PLAY_LANE=haiku` runs the play page on Claude.
