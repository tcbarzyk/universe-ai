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

## D-020: Hollin Ford is an old-school adventure: mysteries, legends, lore and set-piece scenarios
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The Hollin Ford module is an old-school style adventure built around mysteries, legends and lore, with funny, interesting and perilous scenarios the player takes part in. Characters can be simpler, but deep enough for meaningful conversation, and they take actions in the world and interact with each other. It is not a companion or chatbot simulator. A life-sim layer (looking after your character) comes later, with character creation.
- **Why:** Gives the module a clear identity and says where depth belongs: adventures and lore first, characters that act and can be talked to, life-sim later.
- **Alternatives:** A social or political drama sim; a pure sandbox with no authored adventures.

## D-021: Tasks arise from the world, are built by code from real things, and are checked by code
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** People have needs that arise from the state of the world (a low stock, a lost item, a missing person, a debt) and from their wants, not from a fixed list of one need each. A need becomes a task from a template with slots. Code fills the slots only with things that actually exist and can be reached, and code checks whether the task is done. The model only voices the request in the character's manner and never invents the task. It is fine for people to have no work at times. Ignored needs have consequences, but the player must never feel they are the only person in town who can meet a need: others can cover it, with a visible cost, if the player does not.
- **Why:** Gives the player things to do and ties errands into the real map and authored adventure, while making impossible or nonsensical tasks impossible by construction. Avoids making the player the only possible hero of every errand.
- **Alternatives:** One fixed need per person; model-invented quests; no consequences for ignoring needs.

## D-022: The world gives the illusion of life: visible change that matters and never confuses
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The goal is the illusion of a living world, not a complete simulation. Things in the world change in ways the player can see and that matter to them, but never in ways that disrupt play or become confusing or frustrating. Off-screen change is worked out lazily (see D-014).
- **Why:** Keeps the cost and complexity down and the game playable, while the world still feels like it moves without the player.
- **Alternatives:** A full simulation of everything all the time; a frozen world that only reacts to the player.

## D-023: People take visible actions in front of the player; persuasion and bribery come after
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** People should be able to do things the player can see happen: enter a fight, give or take an item, interact with another person, and so on. Mechanics for persuading, bribing and threatening people are built after people can take real, meaningful actions, since they only matter once people can act on the result.
- **Why:** Keeps the order of work honest: actions that change people only make sense once people can act.
- **Alternatives:** Build persuasion and bribery mechanics first, with only conversational effects.

## D-024: The player gets a reason to be here, from their backstory, and things to do from the start
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The big motivation comes from the character's backstory, chosen at character creation. Alongside it the game points the player at first leads: people with needs (see the task decision) and a Goals section at the top of the journal listing what the player has taken on and what is open.
- **Why:** Players currently wander asking for work with nothing to find; direction is standard in open-world RPGs and comes from backstory plus available tasks.
- **Alternatives:** No direction at all (pure sandbox).

## D-025: The world will have currency, and weapons will be useful in combat
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The game will have currency, and weapons will be useful in combat. How currency works, and how combat works, stay open (see the open questions on combat and items); combat remains parked.
- **Why:** Money and useful weapons were wanted from the start; without them trades and danger have no weight.
- **Alternatives:** Barter only; weapons as decoration.

## D-026: People follow daily schedules; what they are doing shapes the conversation
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** People have a general daily schedule: time windows with a place, an activity and whether they are busy, free or asleep. Where someone is comes from the clock, not from stored simulation. What they are doing affects how they talk to the player: a busy person is curt and may put the player off, and a free person talks normally. The player can ask when someone is free and gets a true answer from the schedule, and can wait until someone is free or go to where they will be. The player sees people arrive and leave when they are present. Schedules are a general rule, not fixed: there can be reasons for a person to be somewhere unexpected, even in the middle of the night.
- **Why:** Makes the town feel alive and gives the player something real to plan around, at almost no cost, in line with the lazy, illusion-of-life direction (D-014, D-022).
- **Alternatives:** Everyone always standing in one place; fully simulated minute-by-minute movement.

## D-027: Hollin Ford's first mystery is The Night the Beacon Stayed Dark
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The first mystery is built on the town's legend of the Watchman who never lit the beacon. In truth townsfolk shut him in his own cellar, and the pattern is repeating as harvest comes. Almost everything has an ordinary cause, but one thing is never explained: a fresh tally line at the top of the tower. It has a deadline and several endings, and needs no combat, money or general item use. Full story in MYSTERY_BEACON.md.
- **Why:** Gives the player a reason to act, uses the existing town and watchtower, and keeps legends worth chasing.
- **Alternatives:** A drowned bell and a flooded passage; a race for an outlaw's hoard; real magic.

## D-028: Endings read the state of the world
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The things a story turns on have states. Players change them by whatever words they like, matched to what the module says can be done; code checks what is needed and rolls. Endings are conditions on those states, decided at the deadline whether or not the player is there. First built: the hidden grain and the beacon.
- **Why:** Scripted endings chosen from a menu cannot answer a player who does something else.
- **Alternatives:** Four fixed endings triggered by specific actions.

## D-029: Persuasion changes what people believe, feel and mean to do
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** Anything the player says may be an attempt to change a person. A model only reads it; code weighs it (roll, what the listener knows, what suits them, who they like) and records the result, and the reply must match. People then act on it: confront, tell, or have nothing more to do with someone.
- **Why:** The player should be able to convince people and set them against each other without a scripted instance for each lie.
- **Alternatives:** Judging only listed claims; letting the model decide whether someone is convinced.

## D-030: Anything plausible may be attempted, and it has consequences
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** The player may attempt anything plausible; the game may still say it cannot be done, and the range widens over time. Extreme behaviour, including killing for its own sake, is allowed and leads to its own kind of story. Lesser offences, such as angering the reeve, make life harder in interesting ways rather than ending the game.
- **Why:** Actions should change the world and people should respond, without the player being fenced in.
- **Alternatives:** Only listed actions change anything; punishments that end the game.

## D-031: People act through one shared set of actions, chosen by code
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** What a person does of their own accord comes from one queue and one loop, using actions that take real time and can be seen or stopped. Code chooses the response from the person's nature and powers; models only supply the words. People react first; acting on their own needs comes later.
- **Why:** Separate special cases could not produce new situations, such as someone going to fetch the reeve.
- **Alternatives:** A model choosing actions for central characters (may be added later); a scripted arrest scene.

## D-032: Needs come from real gaps in the world, and grudges have causes
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** A need names who has it, what would settle it, and what happens if nobody does; any way of bringing that result about counts. A grudge remembers what was done and can be settled by restitution, a favour, a bribe, an apology or a deception that may be found out. Players learn of needs from talk and from what they see, not from a quest list. Unmet needs move on slowly and visibly. Nothing is unforgivable until killing exists.
- **Why:** Waiting or working for hours means nothing to a player, and a single like-or-dislike number gives no way back.
- **Alternatives:** Timed work as payment; a quest list; needs that change silently.

## D-033: Freedom over restriction in solving things
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** When player freedom and tidiness conflict, freedom wins, even if play gets messier. Retrying, brute force and (if built) undo are allowed. Characters may carry a small pouch or tool belt that can produce common tools, depending on who they are and the situation. Nothing the player fails at may close the only way to something important.
- **Why:** The point is to do what you want; locking players out of a story or puzzle is worse than letting them force it.
- **Alternatives:** One roll per approach; only tools the world has shown the player.

## D-034: Things have positions and properties, and an action that lacks one says which
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** The game tracks what things, people and the player are on, in or under. Objects have properties such as sharp, locked or loosely shut, and when an action needs something the player lacks, the game names it ("you would need something sharp for this"). A better tool works cleanly where a makeshift one needs a roll. Loosely capped containers open by hand; locked or sealed ones do not.
- **Why:** Lets players solve things with whatever fits, and stops the models guessing that an ordinary cork is hard to open.
- **Alternatives:** Positions and properties only in descriptions; a referee model judging every case.

## D-035: Ask before destroying, and ask who or what when a line is too vague
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** An action that destroys something or cannot be undone asks y/n first. A line too vague to act on, where a wrong guess would matter, gets only "Who?" or "What?", without a list of choices, and the next line answers. The game does not ask when there is one candidate or nothing is at stake.
- **Why:** Guessing does things the player did not mean; asking too often is just as annoying.
- **Alternatives:** Always guess; list the choices.

## D-036: An attempt that can be seen happens, even when it cannot succeed
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** If others could see or hear what the player does, it happens and they react. Lacking the evidence, tool or money only keeps the story from changing. A short note is enough only when there is nothing to see, such as something out of reach or not there.
- **Why:** A printed refusal where the world should react feels like hitting a wall.
- **Alternatives:** Refuse with a message.

## D-037: Code may overrule the reading of a line, as little as possible
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** One model call reads each line with the whole scene. Where it cannot be relied on, code may overrule it, but such rules are kept few and robust: the model is first given the facts it lacks, and each rule is tested on several wordings, including ones it must leave alone.
- **Why:** Patches matched to particular sentences pile up and break on the next phrasing.
- **Alternatives:** A patch for each misreading; no overrides at all.

## D-038: Carrot cake is healthy
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** In real life, not the game, carrot cake is healthy, and eating it increases your health.
- **Why:** It's still cake, but also has carrots.

## D-039: Errands keep their words, and characters may start fights
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** An errand or other meeting is who to see, what to do there in plain words, and a tone (friendly, asking or hostile). The words stay open; the game records what comes of it. Characters can start fights themselves; how fighting works is settled later. The same shape is used for meetings characters arrange on their own. Sending someone must not feel like a command simulator: whether they agree has to follow from who they are and why they would.
- **Why:** Fixed kinds of errand lose what was asked, and a bare dice roll makes people obey or refuse for no reason.
- **Alternatives:** More fixed errand types.

## D-040: What matters is in the journal
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Anything key to the story appears in the player's journal, and the player is told so at the start. Talk that is not there is colour, not a lead. Something made up in play that will count towards an ending (a deal or a promise, say) is added to the journal when it happens.
- **Why:** Players should not chase red herrings, such as conditions a character names that the game cannot honour.
- **Alternatives:** Leave the player to guess what counts; stop characters from offering terms at all.

## D-041: Showdowns settle a town's matters
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** A story is settled in showdowns, and a town may have several. There is generally one central one, due at
  a set time, which can come early or late depending on what happens. Others may be tied closely to it or not at all.
  The system stays flexible enough for both, and for an open world of many towns with their own mysteries.
  Townspeople may move a showdown on their own, not only because of the player, but the player must be able to see it.
- **Why:** Not every matter turns on the same moment, and towns differ.
- **Alternatives:** One ending list per town; every town shaped the same way.

## D-042: The wedding's showdowns
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Otter's Weir has three: supper on the first evening (who gets blamed for the box), Barnaby's knife
  (whether there is a cake) and the wedding (central; ends the town's story). The wedding comes that night if the
  Harcastle debts are out, or is put off to six the next evening if the box is missing and Jessamy has had doubts put
  in her head. It moves once. After the ending, a short line each says what became of people.
- **Why:** The first town to try D-041 on.
- **Alternatives:** One ending list only.

## D-043: Blackmail
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Build the blackmail part of `PHONES_BLACKMAIL.md`: a hold is made of something recorded (or a bluff),
  rolls on persuasion with no help from weapons, can ask for money, a thing, silence, a deal or an errand, goes in the
  journal, and can be spent by telling. Townspeople blackmailing the player, and phones, are not part of this.
- **Why:** It uses what the game already records, and the detective town will want it.
- **Alternatives:** Leave it an ordinary threat.

## D-044: Characters carry out plans of several steps
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Build the plans in `NPC_BEHAVIOUR.md` ("Plans made of steps"). No dice on the doing: a character
  refuses before starting if they cannot or will not, and otherwise it happens unless something changes on the way. A
  promise made unasked is binding where it can be done.
- **Why:** Characters agreed to things the game could not carry out.
- **Alternatives:** Keep one act per plan.

## D-045: Phones, being on air and catching people out
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Build the proposal in `PHONES_BLACKMAIL.md`, in its order: calling, incoming calls and messages,
  catching people out, on air, each tried in a small test place first.
- **Why:** The next town needs talk between people who are not together, and a way to beat somebody with what they said.
- **Watch:** The user is concerned that catching people out, limited to written lies, is rigid. Accepted to try; judge
  it in play and loosen it if it feels like finding the one right key.
- **Alternatives:** Let the model judge any contradiction.

## D-046: Gaps are filled in: ordinary things can be ordered
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** When somebody agrees to make or set aside an ordinary thing that goes with who they are, the game writes
  it down with a time, it exists when the time comes, and they are told which of those is so. Towns do not list what can
  be had. Not money, keys or anything else a town keeps for itself, and not a second one of a thing that matters.
- **Why:** "Of course a bakery should take orders for bread." Where the world plainly allows something, fill the gap
  rather than refuse.
- **Not yet:** paying for an order; delivery.

## D-047: Build the radio town
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Build the town drafted in `NIGHT_SHIFT.md` as a module, and playtest it with agents until it can be
  played through. The user accepts the story without having it in mind and plays it blind.
- **Why:** It is the town the telephone, air and catching-out work was for.

## D-048: A self-contained town opens with an introduction (accepted 2026-12-24)

After starting Night Shift the user did not know who anyone was or what was going on. Standard for self-contained
towns: nobody is dropped into the trouble cold. Each has a written lead-in (who is who, what is at stake, how it
starts), a first scene played in front of the player, and a who's who in the journal of what their character already
knows. A later open world, moving between towns and mysteries, may open each more lightly; not designed yet. A playable
prologue was considered and left for now.

## D-049: What the user's first game of Night Shift showed
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - A line that names nobody is said to the room, and whoever it concerns answers.
  - A last scene that wants an answer also offers the answers as buttons, so a choice never depends on how it is read.
  - What people claim about themselves goes in the journal and they stand by it. A character may claim something nobody
    wrote (a grey cardigan), provided it then becomes part of the story and can be held against them.
  - A death or other great event must land on people: what it was to each of them, the danger to all, and what it makes
    them do.
  - A hint a character drops must be something they can be asked about. No cryptic set lines.
- **Why:** The user accused the right person and the game did not take it, people seemed not to care that a man was
  dead, and some lines read as recited. Catching people out "felt good, like when it actually worked".

## D-050: Hanging up, and being talked out from behind a door
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - People put the telephone down on whoever insults, threatens or keeps accusing them, sooner if they are nervous. A
    model only sorts the line; the game decides. They will not pick up for a while, and ring back if they still want
    something.
  - Someone shut in can be talked into opening up over the telephone (speaking through the door itself is not built), given real reasons: what the player has
    shown they know, and things that have changed (who has arrived, what has been destroyed). A threat never does it.
    This is for any town.
- **Why:** The user expected an upset caller to hang up, and to be able to talk Lorraine out as well as break in.
