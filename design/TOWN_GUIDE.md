# Making a town

For a person or an agent. Fields are in `TOWN_REFERENCE.md`; the blank forms are in `town_forms/`.

## The idea
**The world is written ahead. The telling is left open.** Every fact, place, thing, clue, lie and answer a player can
reach is in the town before play starts. In play the model only gives it a voice, and may add colour that changes
nothing: a turn of phrase, a memory, a mood, an aside about somebody's past.

## How to make one
It is done together, in five stages. Each is finished and checked before the next begins.

First ask how much the person wants to see. Unless they say otherwise they will **play it blind**: they see the setting
and the people, and nothing of what happened or how it is found out. Someone else may want to see and change all of it.

| Stage | Form | What is written | Gate |
|---|---|---|---|
| 1. Story | `town_forms/1-story.md` | setting, mood, the people, what the player does | the person approves it (no spoilers) |
| 2. Case | `town_forms/2-case.md` | what happened, the evidence, the lies, the false trail | every case can be proved and every clue found |
| 3. World | `town_forms/3-world.md` | places, things, schedules, hands-on jobs | whatever is mentioned exists |
| 4. Voices | `town_forms/4-voices.md` | what each person says, written ahead | no gaps in `scripts/gaps.py` |
| 5. Play | `town_forms/5-play.md` | nothing new: fixes | a blind player finishes it |

Stages 1 to 4 are planned in `design/towns/<id>.md`, headed SPOILERS, and built into `packs/<id>/module.toml`.
Never tell the person the answer before they have played. After they have, tell them all of it, ask what they liked,
and add what carries over to the form it belongs in.

## The bar
Meet each, or say which you did not and why.
- **Worth playing.** Planned moments of the kinds that are fun: something odd or funny to run into, a win that was hard,
  finding something, and connecting two things nobody connected for you.
- **Hard enough.** At least three links, learned in at least three places. No trail leads straight to the answer.
  Somebody lies and can be caught, and there is a second reasonable explanation.
- **Not obvious who.** Count the clues against each person that a player meets in the first hour. If one person has most of
  them, or is the only one missing from every list, it is given away. At least two others need something against them that
  is met early, on the way to other things, and takes work to clear.
- **Something to lose.** The one behind it does something about being looked for, while the player watches the clock. Things
  get worse if nothing is done, and solving it early sets something off instead of skipping what was planned.
- **Two ways through.** It can be finished by proof, and by people: what they hide, what they owe, what they want and whom they
  will name. The second is faster and can be wrong. Each has to reach an ending without the other, and a test shows it.
- **It pays.** Whatever is persuaded, traded or done for somebody gets the player something they can see at once and use later.
- **Every lead goes somewhere.**
- **No argument goes stale.** Each opening suspicion (`[reasons]`) says which clue explains it (`answered`), and there are enough others for
  people to move on to: something new against somebody after each scene.
- **Things to do** with hands, and two to four people who want something.
- **People** told apart at a glance, with no stock figure for their trade.
- **People talk like their time.** `speech` says when it is and how people talked then. The lines written for them matter more, since
  the model copies those: in a modern town they use short forms (don't, I'm, it's), and so does somebody from abroad.
- **Plain words.** Say outright what an object or a fact is and why it matters.

Size that has worked: eight to ten places, six people, two or three days.
