# Blackmail and phones (the plan as drafted; now built)

Status: **blackmail is built (D-043, `src/rpg/blackmail.py`). Phones, on air and catching people out are built (D-045),
tried only in `packs/switchboard`.**

Rules settled while building blackmail, open to change:
- Money, things, errands and promises can be got from a person once, unless you hold something about a clearly different
  matter. Being told something, or their silence, does not use that up.
- A vague hint ("I saw what you did") is a bluff.
- What would not cost them anything is no hold.

## Blackmail (first: it uses what exists)

Today "pay me or I tell Ulf" is an ordinary threat: it rolls on Might, a weapon helps, and the victim may report you
even when that exposes their own secret.

- **A hold is something recorded.** It needs what you know (a clue, something seen, or a bluff) and who would be told.
- **Its strength** comes from the record: true and provable beats true and unproven, which beats a bluff. So does how
  much it would cost them.
- **What you can ask:** money, a thing, silence, a deal, or an errand (including lying to someone for you).
- **Roll:** Persuasion. Weapons do not count. Threats of violence stay as they are.
- **What they do:** give way, stall, call your bluff, or, if bold, confess first and take your hold away. They do not
  report you over something that would sink them.
- **Afterwards:** the journal lists the hold and what was agreed. If they refuse, you choose whether to tell. Telling
  spends it. They think worse of you either way.
- **Later:** townspeople blackmail each other, or you.

Build: (1) the hold and the roll; (2) what can be asked and how they answer; (3) journal, telling, and a playtest.

## Phones, being on air and catching people out (D-045)

### Phones
- A number is something you get: from a person, a card, a list or someone else's phone.
- A call takes a few minutes of the night. They may not answer (asleep, busy) and may hang up.
- They cannot see your room. They know only what you tell them. People with you hear your half, people with them hear
  theirs.
- Incoming calls come from scenes and from people's own plans. Ignoring one is recorded.
- Messages are kept, can be played back and can be used against people.
- Errands work by phone, and a caller may lie about who or where they are.

### On air
- A switch in the studio. While it is on, what is said there is heard by everyone listening, who remember it and may
  ring back about it.
- A recording is a thing. Playing it says its words aloud, so playing it on air tells everyone.

### Catching people out
- The town writes the lies that matter: who tells it, when, and what breaks it (a thing, something seen or heard, or
  somebody else's account).
- When someone states one, the journal notes who claimed what and when. True claims are noted the same way, so the list
  does not point out the lies.
- You put it to them in your own words. If you name the claim and hold what breaks it, they cannot shrug it off: they
  change their story, admit something or turn on someone, as written. No dice.
- With the wrong thing, or nothing, they brush it off, think worse of you and will not take the same point again for a
  while.
- Talk the models make up is colour: it is not a claim and cannot be caught (D-040).

### Build order, each tried in a small test place before the town
1. Calling: numbers, who hears what, errands by phone.
2. Incoming calls and messages.
3. Catching people out.
4. On air.

Not in the first version: cameras, the internet, tracing and tapping, phones as things to borrow or steal (they come
with the town if it needs them), police powers on site, townspeople blackmailing the player.

The town that uses all this is in `NIGHT_SHIFT.md`, which the user does not read before playing.

## When phones are built
The writer's telling is read back against the game (`src/rpg/telling.py`). A call or message counts there only if the
game made one that turn, so whatever phones record must be added to that rule, and "he calls the police" must be either
true or cut.
