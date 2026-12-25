# Draft plan: blackmail and phones

Status: **blackmail is built (D-043, `src/rpg/blackmail.py`). Phones are a draft, not accepted:** do not build them
until they are in `DECISIONS.md`.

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

## Phones

A phone is talking to somebody who is not there. Today every conversation needs you both in one place.

- **A number is something you get:** from a person, a card, a list, or someone else's phone.
- **A call** takes minutes. They may not answer (asleep or busy, from their day), and may hang up.
- **They cannot see your room.** They know what you tell them or send them.
- **Who hears:** people with you hear your half only; people with them hear theirs only.
- **Incoming calls** come from scenes and from people's own plans. Ignoring one is recorded.
- **Messages** are kept, can be shown as evidence, and can be read on a phone left lying about.
- **Errands by phone:** "ring Ana and tell her" needs no walking.
- **A voice may not be who it says.** A caller can lie about their name.

Build: (1) numbers and calling; (2) incoming calls and messages; (3) phones as things, borrowed or stolen.
Try step 1 in a two-room test before writing a town. Calls cost model time like any conversation.

Not in the first version: cameras, the internet, tracing and tapping.

## The town to prove it

One sealed building for one night, with phones as the only other new thing. Suggested: a late-night radio station, the
host found dead between songs, listeners still calling in.

## Open questions
1. Is that the setting?
2. Police with powers, or nobody who has to talk their way in?
3. Should townspeople be able to blackmail you in the first version?

## When phones are built
The writer's telling is read back against the game (`src/rpg/telling.py`). A call or message counts there only if the
game made one that turn, so whatever phones record must be added to that rule, and "he calls the police" must be either
true or cut.
