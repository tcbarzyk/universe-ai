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
- **Decision:** Ordinary actions just happen; uncertain actions that matter are settled by hidden rules in code and told as story. Players can create characters with traits that let them generally succeed at certain things if they want to.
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

## D-017: Each module sets its own lethality
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** How often people are hurt, and how easily a character can die, is set by each module.
- **Why:** Towns want different amounts of danger.

## D-018: RPG numbers and rules are fully visible for now
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** While the rules are being built, characters' stats, rolls and odds are shown to the player for debugging. This is a temporary setting; the hidden-rules direction of D-011 still stands and visibility can be reduced later per module.
- **Why:** Makes the mechanics easy to inspect and tune while they are new.
- **Alternatives:** Hidden from the start; a light set of indicators.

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

## D-028: Endings read the state of the world
- **Status:** accepted
- **Date:** 2026-12-22
- **Decision:** The things a story turns on have states. Players change them by whatever words they like, matched to what the module says can be done; code checks what is needed and rolls. Endings are conditions on those states, decided at the deadline whether or not the player is there.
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
- **Decision:** The player may attempt anything plausible; the game may still say it cannot be done, and the range widens over time. Extreme behaviour, including killing for its own sake, is allowed and leads to its own kind of story. Lesser offences, such as angering someone in authority, make life harder in interesting ways rather than ending the game.
- **Why:** Actions should change the world and people should respond, without the player being fenced in.
- **Alternatives:** Only listed actions change anything; punishments that end the game.

## D-031: People act through one shared set of actions, chosen by code
- **Status:** accepted
- **Date:** 2026-12-23
- **Decision:** What a person does of their own accord comes from one queue and one loop, using actions that take real time and can be seen or stopped. Code chooses the response from the person's nature and powers; models only supply the words. People react first; acting on their own needs comes later.
- **Why:** Separate special cases could not produce new situations, such as someone going to fetch help.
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

## D-043: Blackmail
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Build the blackmail part of `PHONES_BLACKMAIL.md`: a hold is made of something recorded (or a bluff),
  rolls on persuasion with no help from weapons, can ask for money, a thing, silence, a deal or an errand, goes in the
  journal, and can be spent by telling. Townspeople blackmailing the player, and phones, are not part of this.
- **Why:** It uses what the game already records,.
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
- **Why:** Stories need talk between people who are not together, and a way to beat somebody with what they said.
- **Watch:** The user is concerned that catching people out, limited to written lies, is rigid. Accepted to try; judge
  it in play and loosen it if it feels like finding the one right key.
- **Alternatives:** Let the model judge any contradiction.

## D-046: Gaps are filled in: ordinary things can be ordered
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** When somebody agrees to make or set aside an ordinary thing that goes with who they are, the game writes
  it down with a time, it exists when the time comes, and they are told which of those is so. Towns do not list what can
  be had. Not money, keys or anything else a town keeps for itself, and not a second one of a thing that matters.
- **Why:** Where the world plainly allows something, fill the gap rather than refuse.
- **Not yet:** paying for an order; delivery.

## D-048: A self-contained town opens with an introduction
- **Status:** accepted
- **Date:** 2026-12-24
- **Decision:** Nobody is dropped into the trouble cold. Each self-contained town has a written lead-in (who is who, what is
  at stake, how it starts), a first scene played in front of the player, and a who's who in the journal of what their
  character already knows. A later open world, moving between towns and mysteries, may open each more lightly; not
  designed yet.
- **Why:** A player who does not know who anyone is or what is going on has nothing to steer by.

## D-049: Being heard, claims that stick, and events that land
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - A line that names nobody is said to the room, and whoever it concerns answers.
  - A last scene that wants an answer also offers the answers as buttons, so a choice never depends on how it is read.
  - What people claim about themselves goes in the journal and they stand by it. A character may claim something nobody
    wrote, provided it then becomes part of the story and can be held against them.
  - A death or other great event must land on people: what it was to each of them, the danger to all, and what it makes
    them do.
  - A hint a character drops must be something they can be asked about. No cryptic set lines.
- **Why:** A choice must not be lost to how a sentence was read, people must seem to care what has happened, and
  catching somebody out is only satisfying when it works.

## D-050: Hanging up, and being talked out from behind a door
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - People put the telephone down on whoever insults, threatens or keeps accusing them, sooner if they are nervous. A
    model only sorts the line; the game decides. They will not pick up for a while, and ring back if they still want
    something.
  - Someone shut in can be talked into opening up over the telephone (or through the door, by naming them), given real reasons: what the player has
    shown they know, and things that have changed (who has arrived, what has been destroyed). A threat never does it.
    This is for any town.
- **Why:** An upset caller should be able to end the call, and talking someone round should work as well as breaking in.

## D-051: Word gets about, and people say who they had it from
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - What the player is seen doing, and what the player says about somebody, is worth repeating. Whoever was there has it
    first hand; standing with someone who was not, they pass it on, no more than twice over.
  - Whoever has it second hand brings it up when the player next speaks to them, and says who told them.
  - Whoever is being talked about comes looking for the player.
  - Code decides who hears what from whom. Models only supply the words.
  - This is the last new kind of behaviour for characters for now.
- **Why:** The player should notice that people talk to each other, without the rules becoming tangled.

## D-052: Looks, activity and reasons are kept apart
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - A description is looks only: what a stranger would see at any hour. No activity, mood or place.
  - What someone is busy with as the story opens is its own field. It stops when they are moved, when something
    happens to them, or after a while.
  - Everyone is somewhere for a reason. Whatever moves a person records why, and their own place is a reason by itself.
  - A note on how events have taken someone says how they feel, not what their body is doing.
  - Personality, past, knowledge and secrets are not re-sorted: the test did not show enough to justify it.
- **Why:** An activity written into a description was repeated wherever the person was and whatever had happened.

## D-053: What people want, and acting on it
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - A town writes one entry per thing somebody is after: what would settle it, how it shows, and what they may do
    about it themselves.
  - They are stirred only by a short list of things that have happened: believing something put to them, a thing moved,
    someone arriving, how the story stands, or time passing.
  - They may wait for a good moment (watched or unwatched), but not for ever.
  - Which way they go and how long they take differ between games. A saved game replays the same.
  - They may see to a need themselves, and then the player gets nothing for it.
  - No model invents an aim or an act. The player can get there first.
- **Why:** People should not only run to a clock or wait on the player.

## D-054: Looking
- **Status:** replaced by D-058
- **Date:** 2026-12-25
- **Decision:**
  - There is what you see without trying: walking in, or asking where you are.
  - Any deliberate look round a room, or for something not in plain view, is a real search: ten minutes and a roll.
  - A look at a thing in plain view searches it if something is in it, and otherwise costs nothing.
  - A town may tuck something away so that only looking in or at what holds it will find it.
  - No description may say there is nothing left to find. Only a search knows that.
- **Why:** A player who looks is nearly always searching, and a plain description then misleads them.

## D-055: Everything is somewhere
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - Every hidden thing is recorded as in, on, under or behind something real. A town that leaves one nowhere fails its check.
  - Whoever knows where a thing was put is told so from that record. It may since have moved.
- **Why:** Where things are matters, and anything left unsaid gets made up.

## D-056: What a character is
- **Status:** accepted
- **Date:** 2026-12-25
- **Decision:**
  - Every town uses the same six stats (Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma) and one list
    of skills. A skill settles which stat is rolled; the reader only says what is being done.
  - A character is made, not picked from traits: stats, two skills, a talent, physical appearance, what they wear,
    past and aim. They can be ready-made, described in words, or brought from another game.
  - There are no flaws. A penalty to rolls is not interesting; complications that add things to do (a debt, a record)
    wait until backstories are designed. Personality is whatever the player does.
  - Appearance is only what can be seen: age, height, build, skin, hair, eyes, face, marks.
  - Clothes and held things are real and go in slots, one to each: head, face, necklace, body, over, hands, legs, feet,
    two rings, two held. Other characters use the same slots, so their descriptions never name their clothes.
  - A town may offer backgrounds: who already knows you and how, and what you already know.
  - Characters have a level. Each level buys a talent or a skill. Talents are fixed rules the game carries out.
- **Why:** A character should be something the world can act on, and mean the same thing wherever it goes.

## D-057 — Two questions, denials only when pushed, and going when told (2026-12-25)
Accepted.
- A town may have more than one question. Each has its own place in the journal and its own clues.
- People deny things only when asked about that very thing or accused of it.
- Someone looking for a person or a thing goes when told where it is. No roll is needed to tell them.
- Dice are thrown only when something can come of it.

## D-058 — Looking and searching, with no dice (2026-12-26)
Accepted. Replaces D-054.
- There are two things to do: look at one thing, or search the room. "Search", "look in" and "check" a thing are the same
  as looking at it, and so is the Look button.
- A look at a thing gives everything in, on or under it at once. Searching a room finds only what lies loose out of
  sight. It never goes into or under anything.
- What has to be got open, cut out or climbed to says so or stays unseen. A closed thing with something in it says it
  is closed. "There is nothing more to find" is said only when that is true.
- Both print the town's own writing and what was found. No roll, no model text, and nobody remarks on it.
- Finding a thing does not take it.
- **Why:** Rolls that found nothing looked like failure, "worth another look" was often false, and models padded looks
  or said things were taken when they were not.

## D-059 — A clue has to be asked for (2026-12-26)
Accepted.
- A word on its own draws nothing out. The judge decides whether the line asks what would earn the clue; word matching
  is used only if no model can be asked.
- A broad question gets an ordinary answer. Following up on a told clue gets more about it.
- What someone has already told is not put in front of the model in full again, so that it is not said again unasked.
  A cover story they are still keeping up is, so that it does not drift.
- **Why:** One name in a question handed over the biggest secret, and then it came up in every reply.

## D-060 — Something new is always heard (2026-12-26)
Accepted.
- Telling somebody news, or a theory, does not challenge what they have claimed unless both cannot be so.
- After a challenge is brushed off, only the same point pressed with nothing more is refused. A line that brings a
  thing or clue not yet put to them is answered like anything else.
- **Why:** A player laying out what they had worked out was refused twice while showing new things.

## D-061 — An answer can be given early (2026-12-26)
Accepted.
- Where someone is waiting at an appointment for an answer, they can be told it before then, wherever they are.
- It is still one answer, right or wrong. Before it counts, the game says which answer it heard and asks y/n.
- Without enough to back it up, the answer is not used.
- The appointment is then the deadline.
- **Why:** Someone who has waited fifty years would not say "come back on Friday".

## D-062 — People can do physical work for you, and say no honestly (2026-12-26)
Accepted.
- A person can be asked to break or force something. It goes by the same rules as the player doing it: the thing
  must be one that gives way, they need a tool made for it (theirs, one lying by, or one lent and then handed back),
  they will not damage what is someone else's, and nobody forces a lock its owner is watching.
- Whether they will is persuasion, as with any favour. Once they agree there is no second roll.
- Asked for something that cannot be done, they say no and add nothing new about the thing or what it would take.
- A no is not a promise: nothing in that reply binds them to doing it.
- Nobody is sent through a shut way. Told where something is behind one, they go as far as their own side.
- Deciding the final answer stays the player's alone.
- **Not yet:** combining, burning, reaching and putting are still the player's only. Widen one at a time.
- **Why:** People answered requests they could not carry out with made-up facts about the obstacle.

## D-063 — The player's page (2026-12-26)
Accepted.
- Two panels: the story and the typing line on the left; one right panel that switches between Map, Journal, Bag, You.
- Typing is the main way to play. Clicking a name or a place is a shortcut and shows in the story as a typed line.
- Dark and monospace by default. A module may set its own colours, type and map background (`theme`), nothing else.
- Every module has a dark and a light look, switched from the page. Dark unless the player chooses light.
- Words on screen are plain and needed to play: no themed headings, taglines or ornaments.
- The journal has Clues (filed by who or what each concerns), People, and To do. A clue is filed only under what its
  own text names, never under a conclusion. (Replaced by D-064.)
- Asking to see your inventory, journal, map or stats opens it, with no model and no game time.
- **Why:** The old page was one long side column, and asking for your inventory searched the room and invented things.

## D-064 — The journal, second go (2026-12-26)
Accepted. Replaces the journal part of D-063.
- Three pages: Questions, People, Notes.
- Questions: what is coming, then each open question with its clues under it, newest first. Then jobs people need done,
  crossed off when finished, and how things stand. Answered questions are shut, at the bottom.
- People: one entry each, shut until clicked: who they are, what they want, what they have told you.
- A job is listed once somebody has told the player of it. A hint of it, seen in passing, is not enough.
- Notes: a blank page for the player to write on. The game never reads it, and undo leaves it alone.
- A clue is marked new until the journal has been looked at and left. The journal draws no conclusions.
- Where people say they were, and what they say is theirs, is no longer noted in the Marguerite: it filled the journal.
- **Why:** Forty clues lay under eighteen headings, away from the questions they answer.

## D-065 — The game writes what matters, the model writes the manner (2026-12-27)
- **Status:** accepted, to be tried and measured
- **Decision:**
  - The detective loop is what is being built. A town that is a mystery holds its facts and evidence strictly.
  - When a line settles something or gives a fact, the words come from the game or the town. Greetings, mood, jokes,
    everyday talk and how a person reacts stay the model's.
  - Nothing a model invents counts as evidence or goes in the journal.
  - People have a life outside the plot, written in the town. A worry is said once and colours how they speak; it is
    not the answer to every question.
  - Everything should run on a cheap model. The aim is one consequential false statement in fifty replies or fewer.
  - Open-world play with fuller freedom and combat may come later as switches a town sets. A detective town may limit
    violence.
- **Why:** In a human playthrough about one model-written reply in seven could mislead, and characters kept returning to
  one subject.
- **Still to design:** confronting and accusing, and what the journal marks as Seen and Said.
- **Also (2026-12-27):** Naming a piece of evidence you hold or have found ("this telegram proves...") counts the same
  as showing it.

## D-066 — Confronting somebody with what you know (2026-12-27)
- **Status:** accepted
- **Decision:**
  - To confront is to put one thing you have seen or been told to one person, by typing it or by picking the person and
    the clue from the journal. The game says what it understood.
  - It ends one of three ways: it breaks their story (the game prints what they now admit, in the town's words), they
    explain it (their explanation, in the town's words), or it means nothing to them (the game says it got you nowhere).
    The model adds how they take it, with no demands and no new facts.
  - No dice. Dice stay for talking somebody into doing something.
  - A miss that accuses them costs a little of their goodwill.
  - You only have to put it to them, not say what you think it proves.
  - Towns write only the pairs that matter. Ordinary talk stays free.
- **Still to design:** accusing.

## D-067 — What you are doing with your words is chosen, not guessed (2026-12-27)
- **Status:** accepted. Narrows D-049 and D-066 for towns that hold their evidence strictly.
- **Decision:**
  - **Say** (the default) is talk and questions. Nothing in it is settled: no dice, nobody caught, nobody won over.
    It may suggest one of the others.
  - **Confront**: a person and one piece of evidence, settled as in D-066.
  - **Persuade**: a person, what you want of them in your own words, and evidence if you like. Dice apply.
  - Words typed with either are reacted to; the choice decides what happens, not the wording.
  - Physical actions stay freeform.
  - Somebody won over takes your evidence with them. Having it out with another person is settled as if you had put it
    to them: no dice, and an admission is fixed. If you are not there you hear only that they had words, and learn what
    was said by asking either of them.
- **Why:** Players drift to the phrasing that works. Guessing what a line was for is what went wrong.
- **Amended 2026-12-27, after a review:** proof against a story not yet told gets the story told and broken in one
  moment (this replaces D-066's two steps). Choosing works on somebody through a shut door. In Say, nobody is committed
  to a job, and what people say to each other in front of you is not weighed as evidence.

## D-068 — Persuading is asking for something picked from a list (2026-12-27)
- **Status:** accepted. Narrows D-067 for towns that hold their evidence strictly.
- **Decision:**
  - What is wanted is picked: believe this, come with me, go to, go and see, have it out with, give me, open, or help
    with a job. The words typed are how it is put.
  - The words are still read for what is claimed, threatened or offered, and how willing anyone would be. They do not
    change what is asked.
  - Something not on the list cannot be asked for.
  - The game always prints how it went.
  - The reply is how they take it (one or two sentences, no speech), what they say, and at most one short line from a
    bystander. The model writes no other action.
- **Why:** The same free-worded request was read as different requests from one try to the next, and a reply that
  writes the whole moment could act out something the game had refused.

## D-069 — Only a formal accusation decides a case (2026-12-27)
- **Status:** accepted. Applies to towns that hold their evidence strictly; replaces naming a culprit in talk there.
- **Decision:**
  - A fourth choice, Accuse: who you tell, who did it, what they did, and up to four pieces of evidence. Anyone can be
    accused at any time, of anything on the list (the town's charges, or stealing, lying, breaking something).
  - A town's case is in parts (how it was done, that it was them). Each part needs one proof, or a pair of pointers the
    town says add up. Nothing is scored, and motive alone never convicts. The player is not shown which is which.
  - A case that falls short is answered with the part that is missing. One that holds is asked about first, then final.
  - A wrong accusation can hold only where the town has a false trail for it.
  - A charge with nothing behind it, or no case in the town, is heard, costs goodwill once, and settles nothing.
  - No dice. Persuading somebody never finishes a case for you.
  - Saying it in talk is casual: nothing is decided and it costs nothing; the game points to Accuse.
  - The town check fails a town with a case that cannot be proved.
- **Why:** One clue from a list was enough to name a killer in ordinary talk, and the player could not tell a weak case
  from not being understood.

## D-070 — A town's world is written ahead, in five checked stages (2026-12-27)
- **Status:** accepted
- **Decision:** A town is made in five stages (story, case, world, voices, play), each finished and checked before the
  next. Everything concrete a player can reach is written before play; the model gives it a voice and may add colour that
  changes nothing. How much the person sees is asked at the start; by default they play blind, knowing only the setting
  and the people.
- **Why:** The less is improvised in play, the more the framework for making a town has to hold.

## D-071 — People suspect each other, for reasons the game holds (2026-12-27)
- **Status:** accepted
- **Decision:**
  - A town may write reasons: something one person has against another (or against the player), in the words they would
    say it in. The game decides who holds which, who suspects whom most, and what they do about it. The model only gives
    it a voice, so it never makes up evidence.
  - Asked what they think, people give a name and their reason. "I don't know" is for somebody who has nothing yet.
  - They act without being asked: they tell each other, go and accuse the one they suspect, or come for the player.
    What was only heard is passed on as heard, never as seen.
  - Evidence put to somebody turns everybody who sees it. Talking somebody round about a person counts with them.
    Somebody who suspects the player does less for them.
  - At set scenes everybody says whom they suspect, the player is asked for a name, and the names are counted. Whoever
    has the most, and at least three, is locked in until morning: anybody, the player too.
  - None of this decides the case. That is still for Accuse (D-069).
  - Asking somebody to come with you counts however it is worded, in plain talk too (an exception to D-067). It is weighed as
    if it had been picked. Once they agree they stay with you, and anything else they meant to do waits.
  - Waiting does not skip a vote the player is sitting at.
- **Why:** In Station Nine the player was the only one interested in what was going on. Nobody else had a theory, or did
  anything about it, so it played as a hunt for clues.

## D-072 — Who was where before the story is one table (2026-12-27)
- **Status:** accepted
- **Decision:**
  - A town may write `[past]`: a row for every person, and for the player, saying where they were and what they were doing
    from some hours before the opening up to it. A cover story goes in the same row, beside what is true, with the clue
    that ends it.
  - Code works out who was with whom, who was alone and who was asleep, and gives it to whoever is asked, by the
    question. From the opening on, the game keeps the table itself.
  - The town check fails a town whose table has a hole, or a cover story that somebody awake would have seen through and
    has no clue about.
- **Why:** Written person by person, a gap was only found when a player asked, and the model filled it by making something
  up. A second model that checks each answer was tried before and flagged nearly everything.
- **Limits:** It covers whereabouts and company. It does not stop a model going against what it was given.

## D-073 — How somebody feels about you shows on their icon (2026-12-27)
- **Status:** accepted
- **Decision:** Small ticks on the corner of a person's icon: two green for trust, one green for liking, light green for warming,
  none for neutral, orange for wary, one red for angry, two red for hostile, purple for suspicion of you. The word shows on hover.
- **Why:** The player could not see whether anything they did had changed how anybody felt.

## D-074 — Station Ten, and an answer that changes from game to game (2026-12-27)
- **Status:** accepted
- **Decision:**
  - Station Ten keeps Station Nine's map and idea, with a new story, people, clues and endings.
  - The dice choose who the answer is at the start of each game. Clues, lies and cases follow from that.
  - An accusation can be right or wrong by how the story stands. Both can stick.
  - Being there when somebody does something gives the player that as evidence.
  - People do their own jobs. They ask the player only for what takes two, or for a decision, and most manage alone in the end.
  - Things happen on every day of it, whether or not the player has worked anything out.
- **Why:** Station Nine's answer was obvious early, little happened before the end, and people shrugged at what was theirs to mend.

## D-075 — Two pieces put to somebody at once (2026-12-28)
- **Status:** accepted
- **Decision:** (changes D-066, which allowed one)
  - Confront takes one piece of evidence or two.
  - A town can write a lie that only two pieces side by side disprove (`together`). Either alone is explained away in the town's
    words, and the game says that on its own it settles nothing. That costs nothing: it shows what is still to be ruled out.
  - Half right gets half the result. The piece that tells is answered. One that has nothing to do with it gets nowhere, and costs
    the regard it would have cost alone.
  - No more than two: with three or four, bringing everything would be the best way to play.
  - Somebody sent to have it out with another uses both, if they were given both.
- **Why:** A confrontation either worked or got nowhere, and an argument with two halves could not be made.

## D-076 — A visit does what it was for (2026-12-28)
- **Status:** accepted
- **Decision:** Somebody sent to another person to have something done that the town has written has it done when they meet, whether
  or not the player is there. Asking for it in talk, with both of them present, does it too. Outside a gathering, people who meet
  are told only what was said since the player came into that room, and nothing the player looked at.
- **Why:** The user sent Haruto to have his hands dressed. He went, was handed a list of all the player had looked at that day,
  and questioned the doctor about the fire instead.

## D-077 — Asking the whole room (2026-12-28)
- **Status:** accepted
- **Decision:** Persuade can be aimed at everybody in the room, to come along or to go somewhere. Each person has the roll they would
  have had alone, so some come and some do not. It takes the time of one exchange, and two of them answer aloud: one who will
  and one who will not. Asked again, those already along stay on. Anything else asked of people is still for one at a time.
- **Why:** The user wanted to take everybody out for a test, and asking six people the same thing in turn is only six times the typing.

## D-078 — A sky that matters can be seen (2026-12-28)
- **Status:** accepted
- **Decision:** A town can say how the sky looks while the story stands a certain way (`skies`). It is part of the description of every
  place it can be seen from (`sky = true`), it is what looking up shows, and a short label stands beside the time.
- **Why:** The compass in Station Ten is no use until the lights stop, and looking at the sky said that it was black.

## D-079 — People keep what they have been shown (2026-12-28)
- **Status:** accepted. Extends D-069.
- **Decision:** Whoever hears an accusation remembers the evidence, so what was missing can be brought to them later on its own.
  They are told how far the case goes before they answer. Everybody who watches a test sees what it showed, and suspects accordingly.
- **Why:** The user proved one half of a case, then the other half, and was told no each time. Four people had watched the test,
  and knew only that it had "worked".

## D-080 — A settled accusation stays settled (2026-12-28)
- **Status:** accepted. Extends D-069 and D-079.
- **Decision:** Once somebody has been named and it is settled, everybody answers from that, and what was argued before it drops out of
  the talk. If it opens something for the player to decide, the page says what and where, and there each way it can go is a button.
  Speaking of it elsewhere points to that place, not back to Accuse.
- **Why:** The user proved their case, and was then told by the one who had confessed that it had been cleared, and by the one who
  locked it up that nothing had been shown. Nothing on the page said that there was a choice to make, or where.

## D-081 — A scene waits for you, and is told once (2026-12-28)
- **Status:** accepted
- **Decision:**
  - When everybody is asked for a name, the count waits until the player has given one, chosen to wait, or left, or the scene's time is up.
  - Nobody speaks or is described in a scene they are not at. `rpg/lint.py` checks a town for it.
  - A thing tried on a person that the town has written for that person is that deed, however it was worded.
  - Whoever watches a test is told what it showed, not that it "worked".
  - People only put to each other what bears on the one they are talking to. With nothing that does, they do not go.
  - What the town has written for a moment is said once. After that it is answered in new words.
  - An answer gives a fact, an opinion, a decision, or a refusal with its reason.
- **Why:** In the first full game of Station Ten the vote was counted while the player was still asking questions, the test was
  refused on one person and worked on another, and somebody locked in a storeroom spoke in the yard.

## D-082 — What people know can be traded for (2026-12-28)
- **Status:** accepted. Extends D-043.
- **Decision:**
  - A town can give anybody something they know and a price for it. The price is a favour, a thing, something the player knows, or
    silence about a secret of theirs. It can be agreed to, refused, talked down, or agreed to and not kept.
  - A need that is met pays: they tell the player something, or owe them.
  - A secret found out about somebody can be spent once: said in front of everybody, kept quiet as a favour, held over them, or
    sold to somebody else. A confrontation in private stays between the two of them until the player tells it.
  - The page offers blackmail, as it does confronting and persuading, and says who else will hear.
  - What was gained is shown at once, and the journal keeps what was promised by whom.
- **Why:** The user met everybody's needs in Station Ten and could not tell that they had got anything. They want favours, trades
  and blackmail to be a real way to get at what people know.

## D-083 — Votes can be won, and enough of them decide it (2026-12-28)
- **Status:** accepted
- **Decision:** Somebody can be persuaded, paid or forced to vote for or against a person, and the page shows who has promised what.
  With enough of the people in the room promised against one person, the player can have it decided there and then, without proof.
  The crowd can be wrong: it is then settled wrongly, as a wrong accusation would be.
- **Why:** There should be two ways to the end. Evidence is slower and safe. Working on people is faster and a gamble.

## D-084 — People know the world they come from (2026-12-28)
- **Status:** accepted. Narrows the rule that nobody goes along with a name the town does not have.
- **Decision:** A town set in the real world says its year, and its people know of the wide world what anybody would then. The rule that
  they know only what is written is about what happened in the town. A joke or idle talk is answered as that, not as evidence.
- **Why:** Asked about the United States, somebody who had worked in three countries said that she knew of no such place, because
  the game had told her to. Jokes were taken for signs of guilt or illness.

## D-085 — A bargain is worth what it is worth to them, and can be said (2026-12-28)
- **Status:** accepted. Extends D-082.
- **Decision:**
  - Gossip is not a secret: the player has to have found it out, or been told it by the person themselves.
  - An offer counts for what it is worth to the one it is made to. What they have heard already is worth nothing. What falls short can
    still be talked over, by a throw in which how it was put counts.
  - A secret that is sold is spent. It goes round, and the one it was about knows who told.
  - Not enough, they say what they would want. Doing that is paid without asking again.
  - It can all be said in the player's own words, in ordinary talk or under Bargain. A model reads only which of the things on the
    list is offered and wanted, and how well it is put. The game settles it.
  - What people know does not all point at one person: some can only say who it is not.
- **Why:** The user sold one piece of gossip, which had been said aloud in front of the buyer, to the first person they met, and
  could have sold it to everybody. They want to put a bargain in their own way and not press a fixed button.

## D-086 — An argument ends in something, and what you did gets back to people (2026-12-28)
- **Status:** accepted. Extends D-071 and D-051.
- **Decision:**
  - When somebody has it out with another over something of their own, it always ends in one of five ways: they own up, are believed,
    turn the other one against somebody else, agree to leave each other alone, or fall out. Seeded dice, their nerve and what the town
    wrote decide which. The player is told what came of it, seen or not.
  - What settles the story is never owned up to this way, and nobody is talked out of what they saw proved.
  - A secret sold, a promise broken and a blackmail refused have to be carried to the one they concern, by whoever was told. Then that
    person comes to the player, says who told them, and asks what they have to say. A lie that is found out does the same.
  - Two names in one telling no longer count as somebody having brought a thing up.
  - The one it concerns can be told by anybody they have shared a scene or an argument with since, seen or not (playtest, 28 December).
- **Why:** In a finished game 13 of 15 arguments changed nothing, and of 22 times that word of the player was passed on, nobody came to
  them once. The user wants people to confront them with what they heard from others, without it being forced.

## D-087 — Friends can playtest over a tunnel, by invite (2026-12-28)
- **Status:** accepted
- **Decision:** `./play-share` serves the game from the owner's computer through a tunnel, apart from `./play-web`.
  Each friend needs an invite code, keeps their own saves, sees only the towns picked, has a daily spending limit
  inside one for everyone, and can report a turn that went wrong. What they type is kept; the page does not say so,
  as the owner tells them it is a playtest.
- **Why:** To have people other than the owner play, without giving them the owner's saves or an open bill.

## D-088 — People think the trouble over with you, and there are times when nobody does (2026-12-28)
- **Status:** accepted. Extends D-071.
- **Decision:**
  - Asked what they make of it, or brought a find, anybody who is not against the player turns it over with them. They get what both
    know, what the player is telling them now, what they have against people, and guesses at what might explain it that the town wrote
    (`maybe` on a clue or a reason). A guess is said as a guess, and never gives the answer away.
  - They know only what the player has told or shown them, or had from them. A lie the player has seen through is the player's to tell.
  - Spoken to of something that tells against themselves, they do not muse on it: they keep to their story, put out by it, and own up
    to nothing. Confront is what catches them out. A fact stated is neither a promise to keep quiet nor a threat.
  - What the player found out and tells in plain talk counts with whoever hears it, for one less than being shown it.
  - Talk of something else leaves whom they suspect off their sheet.
  - A scene can be `quiet`: each person has something of their own on their mind, and the case, their chores and what they meant to
    bring up are left out. Waiting plays the rest of it. Raising the case, confronting and accusing still work there, and they may say
    that it is not the time.
  - Somebody walked in on is asked about that first, and what was seen stays so.
- **Why:** In a finished game people answered every theory by asking for proof, and talked of the fire under the northern lights. Their
  instructions held almost nothing but the case. The cure is what they are given to think with, not more rules.

## D-089 — Once somebody is found out, they stop being who they passed as (2026-12-28)
- **Status:** accepted
- **Decision:**
  - A town can say who somebody proves to be (`turned`): their manner, what they want and what is on their mind. It takes the place of
    everything written for the person they passed as, clues and needs too. Somebody wrongly named stays themselves.
  - While it is still to be decided what becomes of them, whoever is asked knows what the choices are and has a view of their own.
- **Why:** Found out and asked what should happen to it, the one in the garage talked of ice boxes and a compass. Its sheet had one
  paragraph on what it was and about thirty lines on the person it had never been, and nobody had been given a view.
  - What follows from a naming is so in the same breath (`delay = 0`), so that whoever is spoken to next has seen it.
  - Naming somebody stops whatever was still about who it could be: the rest of a scene that needs nobody named, and people going to
    each other with their suspicions. Those at the table stay there and can be talked to.

## D-090 — A killing in the night, by somebody nobody can make out (2026-12-29)
- **Status:** accepted
- **Decision:**
  - A move can be `masked`: whoever does it is covered up. They are never shown or named, and nobody is told who it was, but they are
    missing from where they should be until they are back.
  - A move can kill (`kills`). The dice choose the victim. Nobody locked in, and nobody awake at the player's side, is chosen. The body
    is a thing that lies there and can be looked at, and what it was done with can be left beside it (`leaves`).
  - The dead do nothing more. What only they could have helped with is no longer asked for, and nothing is told of their later lives.
    A town with a killing must be solvable whoever dies, with a test for each pair of culprit and victim.
  - `[attacks]`: somebody comes at the player, if they are alone in certain places at certain hours. What the player does next settles
    it: fight, run, shout, or anything else. There is one roll at most, the town has written every way it can end, and nobody dies of it.
    A good fight gets the player something to go on.
  - Whoever comes along within five minutes of a masked move still sees them there. Going after them, or after somebody who attacked
    you, is always a real thing to try: they are never caught, but the town can say where it leads and what is found there (`chased`,
    `leads`, `trail`).
  - The body is told of as the player comes to it, in full the first time and in a few words after that, and not only listed.
- **Why:** The user wanted somebody to be killed in the night in place of a scene playing out, and wanted it done by hand, in a full
  suit and mask, so that it can be met face to face and still not be known.

## D-091 — The same argument is not gone over again and again (2026-12-29)
- **Status:** accepted
- **Decision:**
  - What the player has heard against somebody, from anybody, is old. Asked about it, people name it in a few words and go on to
    something else. At the table they give a reason the player has not heard, or say in a line where they stand, or say nothing.
  - One person having it out with somebody over a thing is enough. Nobody else goes to them over the same thing.
  - A reason can be `answered` by the clue that explains it. Whoever has heard the explanation argues from what came out, not from
    the first suspicion.
  - It all still counts as before with whoever holds it. Only what is said changes.
- **Why:** The user liked the gossip, and had heard about Winifred's laundry far too many times by the middle of a game. In their
  games the same few arguments came round three to seven times each, passed from one mouth to the next.

## D-092 — A scene that drives out everything else (2026-12-29)
- **Status:** accepted
- **Decision:**
  - A scene can say what is going through each person (`minds`, each line with a `when`). While it goes on, whoever writes the answers is
    given that, what has just happened and the talk so far, and nothing else: no clues, jobs, common talk or old business.
  - Nobody chairs it. Whoever is named answers, or else each in turn, and one or two others break in.
  - Alibis, sightings and blood that nobody was given are cut out by the game (`writer.unvouched`), since the player would take them for clues.
  - When everybody shouts names in it, they shout them, with a reason only if it is a new one against that person.
- **Why:** After the body was found, the written scene was a panic and every answer was a calm hearing held by the leader. The scene's mood never
  reached the prompt, which was 34,000 characters of the day's affairs with one line saying who was dead.

## D-095 — It kills when somebody is getting close, and whoever is closest (2026-12-29)
- **Status:** accepted
- **Decision:**
  - A move can need its doer to feel suspected (`Move.pressed`): somebody has them down as the likeliest and is sure of it, or the player has
    accused them to their face. It can run out if it is not done in time (`before`).
  - A killer can choose (`hunts`): whoever is closest to suspecting them, or one time in three the next closest. Nobody locked in, nobody awake at
    the player's side, and in Station Ten nobody whom it is framing on the second night (`spares`).
  - Once a death is known, the others say whom the dead one had suspected (`onto`), up to two names. It is an opinion, and proves nothing.
  - In Station Ten the first night has a killing only under pressure. Otherwise there is one on the second night, unless the killer is locked in or
    somebody has been named by then. It has its own morning on Thursday, and the masks are cut up on Thursday evening instead of Wednesday.
- **Why:** The user asked whether it should always kill on the first night. It did, at random, so there was nothing to be read in who died. If it
  only ever killed when suspected, a quiet player would never see a killing.

## D-094 — In a scene that was the player's idea, the player runs it (2026-12-29)
- **Status:** accepted
- **Decision:**
  - A stage can wait while each person there does something in turn (`Stage.rounds`, `rpg/rounds.py`). The player picks who is next, by name and in
    their own words. What each turn shows is written by the town. Leaving it to the others, or waiting, still gets it done.
  - One innocent person, drawn by the dice, refuses, with a reason that a sensible person might have. They can be talked round (a roll), made to
    (they hold it against the player), or let off (everybody suspects them).
  - Whoever has something to hide is caught out if they are picked early. If they are the only one left, they go for the player instead.
  - Scenes that happen to the player, such as a body being found, stay as written.
- **Why:** The user said that the masks ran smoothly but felt railroaded, and that a refusal needs a better reason than not liking masks, which
  everybody there wears as a matter of course.

## D-093 — What a killing leaves behind is worth having (2026-12-29)
- **Status:** accepted
- **Decision:**
  - Going after a masked killer gives the player two names, one of them right (`Move.besides`, drawn by the dice). It counts as evidence with
    something else beside it, and never alone. Whoever was chased is back in their place before anybody can be counted.
  - What was found can be turned into a test that everybody has to take: a deed put to people in the player's own words (`Change.words`), which
    starts there and then in place of whatever was going on (`Change.starts`), lets out whoever the others had locked in (`everybody`), and a scene that gives a clue to whoever is there (`Stage.shows`).
  - A test that settles who it is can be lost. In Station Ten the killer cuts up the masks if they are left until Wednesday night.
  - How somebody was killed moves whom people suspect, as their opinion, for and against. It proves nothing.
  - When such a test has shown who it is, the accusation is made for the player (`Stage.puts`): "yes", "it's him" or "lock him up" is enough, and the
    game says so. Telling people to get on with it gets them on with it.
- **Why:** The user caught the killer in the act and got nothing for it. The clues from the killing were in the journal and led nowhere.
