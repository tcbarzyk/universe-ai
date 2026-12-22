# Decisions

Only **accepted** decisions appear here. Agents may build from these and nothing else.
New entries are appended by the Control Room when you click Accept on a proposal.

## D-001: Modules are self-contained game packages
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** Each game module is its own package with its own rules, setting, map generation, etc. Modules share nothing except the game architecture.
- **Why:** Lets each game be its own thing on a common engine.
- **Alternatives:** A shared universe or connecting meta-story across modules.

## D-002: Stories are co-created and expanded in play
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** A module contains multiple stories (different characters, starting points, plotlines). Stories can mix AI and human writing, typically co-written by the user and the AI, and the AI expands them during play.
- **Why:** Keeps an authored vision while leaving room for the AI to grow it, instead of generic endless content.

## D-003: Multiverse: many persistent worlds, many characters
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** The player can create different worlds from a module and play different characters and stories in each. Playthroughs are long-form and persistent.
- **Why:** Long-form persistence while still being able to try different stories and characters.
- **Alternatives:** A single world per module; disposable playthroughs.

## D-004: A Director layer that reacts to the player
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** A creative AI behind the scenes holds an overarching story and vision to keep the game interesting, while the player has a great degree of freedom and the story reacts to what they do.
- **Why:** Avoid generic endless open-RPG content without restricting player freedom.

## D-005: One forward timeline per world, with forking
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** Each world has one timeline that only moves forward; new characters begin after what has already happened. Returning to an earlier character, the player can choose to continue in the present, with the elapsed time treated as part of the story, or fork the world from where that character left off.
- **Why:** Keeps each world consistent while still letting the player choose.
- **Alternatives:** Characters set at any point in the same world, including the past.

## D-006: First module: a city of secrets
- **Status:** superseded by D-007
- **Date:** 2026-12-21
- **Decision:** The first module to prototype is a political mystery set in one dense city, with factions, informants and hidden agendas; mostly conversation with light rules. The setting, era and tone of the city are not yet decided.
- **Why:** It plays to local models' strengths, keeps the first build small, and tests the Director and NPC memory.
- **Alternatives:** A frontier exploration/survival module; a long voyage with a ship and crew.

## D-007: First module: a broad open world
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** The first module is a broad open world where the player chooses what kind of story to pursue. Stories still carry narrative tension. Replaces D-006. The first build can start small (one town and its surroundings) with nothing off limits inside it.
- **Why:** The point is limitless player freedom; players should be able to have whatever kind of story they want.
- **Alternatives:** A political mystery in one dense city (D-006).

## D-008: First module setting: late medieval low fantasy
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** The first module is set in a late medieval, low-magic fantasy world.
- **Why:** The user's choice; broad enough for many kinds of story without a gimmick.
- **Alternatives:** Age of sail; other eras.

## D-009: Freedom to explore and choose who to interact with
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** Players can actually explore the world and decide where to go, who to talk to and what to interact with. They are not locked into a conversation with one person.
- **Why:** Player freedom is a core emphasis.

## D-010: Player input: free text with a context panel
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** The player can always type any action. A side panel shows exits, people nearby and things of note, which can be clicked or ignored.
- **Why:** Keeps full freedom while the player never has to guess what is around.
- **Alternatives:** Pure free text; picking from choices.

## D-011: Hidden rules, with traits that let characters excel
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** In the first module, ordinary actions just happen; uncertain actions that matter are settled by hidden rules in code and told as story. Players can create characters with traits that let them generally succeed at certain things if they want to.
- **Why:** Keeps tension without number management, while letting players be reliably good at what they choose.
- **Alternatives:** Pure narration; visible stats and rolls.

## D-012: Character creation
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** Players can describe themselves and their backstory, or pick a pre-made character. The AI can help generate a backstory if the player wants.
- **Why:** Lets players choose how much effort to put into a character without limiting who they can be.

## D-013: People can be wrong or lie
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** What a person says is a claim, not automatically a fact. Townspeople may be mistaken, exaggerate or lie.
- **Why:** Allows freedom and lots of people to talk to without everything said having to be true.
- **Alternatives:** Restricting people to only true statements.

## D-014: The world changes, but is not constantly simulated
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** Things generally change over time: for example, something you talked to someone about may stand differently when you return. Changes must not require tracking everything all the time.
- **Why:** The world should feel alive without slowing the game down.
- **Alternatives:** A frozen world that only changes through direct action; continuous simulation of everything.

## D-015: The player has a simple journal of leads
- **Status:** accepted
- **Date:** 2026-12-21
- **Decision:** The player gets a journal of things of interest: what they have heard or noticed, who said it, whether it is unverified, confirmed or disproved, and where they might look next. It stays simple and does not make the UI heavy.
- **Why:** Gives the player guidance on where to investigate and explore without forcing a path.
- **Alternatives:** No journal, relying on the player remembering; a full quest log.

## D-016: Claims are checked by the game picking an outcome
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** A claim the player has heard can be confirmed, partly true or disproved when the player does something that could settle it. Where nothing is authored, the game chooses the outcome at that moment, leaning on what is already established about the people involved, and the result is then fixed. Some invention is accepted as part of the experience.
- **Why:** Gives the player real leads to investigate while keeping rumours open to being exaggerated, wrong or lies, without authoring every rumour.
- **Alternatives:** Only authored claims can be checked, leaving other rumours permanently unverifiable.

## D-017: Hollin Ford fights are gritty, but death is rare and warned
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** Serious injuries and near-deaths are common in Hollin Ford. Death only follows from ignoring clear warnings, such as pressing on while badly wounded. Each module may set its own level of lethality.
- **Why:** Keeps real risk and tension in persistent worlds without arbitrary character loss.
- **Alternatives:** Fully lethal; forgiving (never killed).

## D-018: RPG numbers and rules are fully visible for now
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** While the rules are being built, characters' stats, rolls and odds are shown to the player for debugging. This is a temporary setting; the hidden-rules direction of D-011 still stands and visibility can be reduced later per module.
- **Why:** Makes the mechanics easy to inspect and tune while they are new.
- **Alternatives:** Hidden from the start; a light set of indicators.

## D-019: First adventures: the broken watchtower, then the poachers in the woods
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The test town gets two adventures to prove out danger, combat and loot: first the broken watchtower reached from the mill, as a small self-contained ruin; then the poachers in the woods, which ties into Rafe, Isa and Hawise and mixes combat with the social story.
- **Why:** The tower tests combat, danger and loot in isolation; the poachers then test mixing them with the existing story.
- **Alternatives:** Only one of them.
