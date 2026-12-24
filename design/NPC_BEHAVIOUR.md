# How people behave (DRAFT for discussion, 2026-12-24)

Nothing here is in `DECISIONS.md` yet. Sections say what the user has said, what exists, and what is proposed.

## What the user wants (2026-12-24)
- Conversations happen whether or not the player is there, but the player should come to notice: by seeing them, or by
  someone saying "so-and-so told me".
- Convince someone to go and talk to somebody, follow them, watch the conversation and its consequences.
- First version: mainly reactions, made robust. People can do much of what the player can.
- Warmth: someone the player helped comes to thank them. People with more to them, less absent-minded.
- Later, with stealth and combat: eavesdropping (noticed unless sneaking). Later: how far a story resolves without you.
- Do not overcomplicate.

## What exists
- Beliefs from talk, with who told them; a queue of confront, tell, shun, and a town's own "moves"; scenes that bring
  people together and send them off; `knows` entries that hold only while the story stands a certain way; what someone
  has admitted stays admitted.
- Missing: a confrontation is one event, carried out instantly. Words are spoken only if the player is already there.
  The outcome is rolled apart from the words, so the two can disagree. Nobody comes to the player except about trouble.

## Proposal
1. **Who knows what.** Each fact that matters is one item; each person believes, doubts, hides or has not heard it, and
   from whom. What they say is built from this. "X told me" comes free.
2. **Conversations take time.** A meeting is a scene of a few turns: it can be walked in on late, watched and
   interrupted. Unwatched, it runs to the same end.
3. **Code decides the end first** (admits, denies, believes, refuses), then the model writes lines to it.
4. **You can follow** (agreed 2026-12-24). "Follow Joan" takes you where Joan is going and the meeting starts, from its
   beginning, as you arrive. No roll, and no arriving halfway. Only if the player goes off to do something else and comes
   back may they walk in partway through (or after it). The player should easily see what their actions brought about.
5. **One list of acts, shared with the player:** go, tell, ask, give, take, open, free, hit. A reaction picks from it.
6. **Coming to you** is a reaction too: thanks, a warning, a grievance.
7. **Chains are limited** (a few steps), so one sentence cannot run the whole town.

## Built (2026-12-24, first step)
- Meetings (confront, tell, a town's moves) stay open 20 minutes, told in two parts and then a last word, with the
  outcome settled when they meet. "Follow" goes with them; no roll.
- Favours (`favours.py`): hand over, open (including letting someone out), come along, go somewhere; asked directly or
  through someone sent to ask. Bigger favours need higher rolls, and asking again changes nothing until something else
  does. Whoever allowed it no longer counts as watching.
- Not yet: butting in changes nothing about the outcome; calling someone back ("Joan, wait") is not built.

## Knowing what has happened (2026-12-24)
`record.py` writes, from the event log, what has happened to each person; it reaches everything said for them. A new
kind of event must say what people learn from it or why nothing, or a test fails.

## Suggested order
a. Meetings you can follow and watch (2, 3, 4). b. "So-and-so told me" (1). c. Coming to you (6). d. The wider act
list (5).

## Open
- Which facts are tracked: only ones a town writes, or also what the player asserts?
- What earns a visit of thanks, and may it interrupt?

## Keep in mind: who the player is (raised 2026-12-24, not to be built yet)
People should react to the player and sometimes remark on them: their reputation, how they look, what they are carrying
and how they are dressed. Mostly this arrives with character creation.

## For later: people negotiate (raised 2026-12-24)
Someone asked for something they will not do may answer with what they will do instead ("I'll not free him, but...")
or what it would take.

## Errands, cause and threats (built 2026-12-24, D-039)
- An errand to a person keeps what to do there (`purpose`) and a manner (`tone`). A new kind, `visit`, covers anything
  that is not confronting, telling or shunning.
- Asked on no new fact, their own cause decides: eager is yes and none or against is no, with no roll. Doubtful cases
  roll. Doubt is enough to send someone to go and ask.
- A threat rolls on Might: a weapon helps, their boldness and someone with authority nearby work against it, and they
  need no cause. Whoever stands firm and is not timid reports it.
- Not built: fights, reputation, and any consequence for threatening the person who gives the orders.

## Noticing what has been moved (built 2026-12-24)
Someone who lacks a thing, or owns it and finds it astray, takes it up on coming where it lies. Unless they watched you
put it down, they conclude that whoever's room it is had it. The bold confront that person; the timid go and tell
whoever gives orders. People remember what they see you put down and what they sell you; one who is accused, or come
to about a thing, says what they saw, and it is weighed. Lines spoken between characters in front of you are read and
weighed the same way. Not yet built: anyone going to a seller to check, or word of it reaching you when you are away.
