# World model (DRAFT; step 1 built)

**Built so far (step 1):** `WorldState.things` (every person and object, authored or improvised) and
`WorldState.statements` (beliefs, memories, close-up details; each has holder, subject, status, source).
Behaviour is unchanged and old saves replay into it. Personality built: each person has temperament, voice and sample lines (authored, or generated for strangers),
plus a per-character `regard` (-3..3) that only events change. Links built: authored `[[links]]` between things (statements of kind `link`), and people may be off-stage (`place = ""`),
real but not yet reachable (Rafe). Claims built: after each conversation a cheap pass extracts what the player was told
into `claim` statements held by their character; shown in the play page's Journal as unverified. Catch-up built (first slice): what the player tells someone becomes a loose end (`LooseEnd`, due 2-12 hours later,
at most 12 open); at the start of each turn `actions.catch_up` resolves any that fell due with a seeded roll
(60% pass it on, to someone tied to the holder) and stores the outcome as an event. Only gossip so far; no schedules,
no people moving, no big-trouble stages. Claim checking built (D-016): after a turn, unsettled claims heard before that turn which share a content word with
what is happening go to a judge model with the established facts and the secrets of the people concerned; it may
settle them as true / partly / disproved with one sentence of evidence, stored as a `verified` event plus a `fact`
statement. Hearing a claim repeated never settles it. Not built: effects of a settled claim on people (a liar caught),
where-to-look hints. Not built: statuses
changing, where-to-look hints, merging near-duplicate claims, thin things created on mention. Still not built: links between things, thin things made on
mention, lazy catch-up, journal, extraction of statements from conversation.

How the world represents people, objects, places, knowledge and change as play adds more. The proposal below was written before anything was built; see above for what is.
Grounded in D-002 (stories grow in play), D-011 (hidden rules), D-013 (people can be wrong or lie), D-014 (the world changes, lazily).

## Why
Today each kind of thing has its own box: authored people, strangers, found objects, close-up details, memories.
They don't connect, so "Isa's brother" is a phrase in a secret, and what you tell one person is lost.

## Three building blocks

**1. Things.** Anything that can be referred to: person, place, object, group, trouble (an ongoing situation).
Each has an id, a name, a short description and a kind. People also carry personality (voice, wants).
Things are cheap to create thin ("Isa's brother" gets a name and nothing else) and fleshed out only when looked at.

**2. Statements.** A link between things plus who holds it. Everything we call knowledge, relationship, rumour,
secret or opinion is a statement.
- `subject`, `link`, `object` or free text (a small fixed set of links, e.g. `kin of`, `member of`, `owns`, `fears`, `knows that`)
- `status`: `true` (the world's truth), `claim` (somebody says so), `disproved`
- `held by`: who knows or believes it, and where they got it
- `since`: when

**3. History.** The append-only events we already have. Statements and things are derived from it, so
replaying events still gives the same world.

## Rules that keep it from exploding
- The model never sees the whole world. A prompt gets: what is here, what *this* person holds about those things,
  and the few big troubles.
- Before creating a thing, check for an existing one by name and alias ("board" is the notice).
- Authored truth cannot be overwritten by something a model said. A model's output is at most a `claim`.
- Statements about the past between two people are checked against their memories, and rejected if unsupported.
- A background pass (cheap model) merges duplicates and condenses old memories to a few lines. Not on the player's path.

## Change: catching up lazily (D-014)
No simulation runs while you're away.
- When you tell someone something, or do something they see, that can leave a **loose end**:
  a thing of kind `trouble` with who is involved and a `due` time.
- When you return, meet its effects, or the due time passes while you're in range, **catch up once**:
  the game works out, from elapsed time, what the people involved want, and what they know, what happened.
  Code picks a seeded outcome range; a model words it; the result is stored as events and is true from then on.
- The four big troubles also advance in stages by day, by code, cheaply.
- Cap open loose ends (say 12); drop trivial ones.
- Limit: consequences only show where you look, unless a loose end is tied to someone who would come to you.

## Worked example
1. Ada tells Isa she saw lantern light at the mill. Created: thing "lantern light at the mill" (trouble); statement
   `Isa knows that lantern light was seen at the mill` (claim, held by Isa, source Ada); loose end due in ~1 day.
2. Two days later Ada returns to the inn. Catch-up: Isa wants her brother safe and distrusts the miller. Outcome stored:
   `Isa told Hawise`. Statement `Hawise knows ...` (claim, source Isa). Isa greets Ada differently.
3. Ada asks Hawise. She now has something real to say. Whether it's *true* is decided only when Ada checks at the mill.

## The player's journal (D-015)
Deliberately simple: one list, no quest tree.
- An entry is a statement this character has heard or seen: the text, who said it (or "you saw it"), and a status
  of **unverified**, **confirmed** or **disproved**.
- Each entry names where to look next when there is an obvious place or person ("ask at the mill").
- Entries are added when a conversation or close look produces something notable. A background pass picks them out;
  a few per conversation at most, and the oldest trivial ones fall away.
- Shown as one extra panel in the play page. The player can read it, not edit it (notes can come later).
- It shows only what the character was told, never the truth. A confirmed or disproved status appears only
  when the player has found out.

## Cost of the change
Replaces `people`, `extras`, `found`, `details` and `memories` with things and statements. Existing test worlds
would not carry over. The packs would gain `links` between their people. Roughly a rebuild of `world.py`, `npc.py` and part of `actions.py`.

## Weak points
- Turning free talk into statements will be imperfect with small local models. A missed rumour is forgotten;
  a wrong one is harmless by D-013.
- Needs a prompt budget: how many statements per person go into a reply.
- Personality is still thin until we decide how to author it.

## Open questions for the user
- Is this the right shape?
- ~~Journal~~: yes, simple (D-015).
- How many open loose ends is "too much to keep track of"?
