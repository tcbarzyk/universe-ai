# What characters know (step 1 built)

Step 1 is in `rpg/record.py`: events write facts, and finished plans and settled news end them. Prompts still have their
old sections; only the "what has happened to you" lines read the list. The rest is proposed. Examples come from the game in `saves/w44.world`, after Odo confessed.

## What goes wrong today

Odo's prompt is 8,800 characters, Tib's 7,400 (roughly 2,200 and 1,900 tokens, estimated).

Odo is told both of these:

| One part says | Another part says |
|---|---|
| "Guard your secret. Never volunteer it." | "It is out, and you no longer hide it." |
| "I did not take the silver... I cannot say more than that" (memory) | "You have told the reeve that you sold the silver" |
| "you will go to The reeve's hall about it" | "You went to The reeve's hall and did this" |
| What he wants: nobody to hang, and he cannot see how | "Nye Fletcher is cleared" |

The confession is also told about four times over. Tib still "believes Odo stole the silver" and remembers that Nye hangs
at dawn, beside news that nothing was stolen and Nye is cleared.

## The proposal: one list of facts per character

Each fact has:

| Field | Example |
|---|---|
| What | You sold the silver to buy barley. |
| How they know | did it / saw it / told by Joe / everyone knows |
| When | day 1, 11:40 |
| Weight (set by code) | 3 changes a life, 2 matters, 1 passing |
| About | Odo, the silver, Nye |
| Matter (optional) | `silver`: what happened to the plate |
| Ended | empty, or when and by what |

Rules:

1. A newer fact on the same matter ends the older one. The old one is kept and can be shown as past ("you thought...").
2. A character's facts change only when they learn something. Others can go on being wrong.
3. Each fact is written into the prompt once.
4. Shown: what is true now, then weight 3 always, then the latest few, then anything about whoever or whatever is being
   talked about.
5. Conversations, narrated scenes and persuasion all read this one list.

## Odo, after

Fixed parts (who they are, manner, samples, places, talking rules) stay. The changing part becomes:

```
What is true for you now:
- You have told the reeve you sold the silver for barley. It is no longer a secret, and everyone knows.
- Nye is cleared. You wanted nobody to hang, and nobody will.
- You are angry with Joe and wary of Tib.
- You believe Aveline planted the candlestick in Nye's loft (Joe told you).

What happened, oldest first:
- Before you confessed, Tib called you a thief in your church, and you denied it.
- Joe told you the plate that "vanished" was pewter.
- You raised your doubts with Joan, who asked for more than a feeling.
- You gave Joan's table the merchants' receipts: "Nothing was stolen. I sold it. We ate it."
```

Gone: the secret and the order to guard it, the plate "vanishing", the plan to go, and three repeats.

## Tib, after

```
What is true for you now:
- Nobody stole the silver. Father Odo sold it for barley (everyone knows).
- Nye is cleared and will not hang.
- You want Alderman's bell back. You saw one like it in Pardew's shop.

What happened, oldest first:
- You thought Father Odo had stolen it, because Joe said so, and you told Odo that to their face.
```

## What this needs, and where it is weak

- The pack must name the matters (the silver, who hangs) so code can tell that two facts clash. A town already has
  clues and news to hang these on.
- A claim the player invents has no matter unless the reader matches it to one. It stays as "Joe told you".
- Things said in conversation are free text, so code cannot tell whether a line is now out of date. Keep the last
  conversation word for word, and label older lines "before you confessed".
- A character who is mistaken must stay mistaken until something reaches them. News marked "everyone knows" reaches
  everyone at once, which is crude.
- Picking by name misses indirect talk ("that business at the church").

## Build order, if agreed

1. The fact list and ending old facts, written from events the game already has. No model calls.
2. Conversations read it; old sections removed. Test that no prompt holds an ended fact as current.
3. Scenes and persuasion read it.
4. A size budget with a test.
5. Run `scripts/replay.py` (real model, a few cents).

## Prompt size

- The window is not the limit: 1M tokens on both models in use.
- Published studies show quality falling as input grows, worst with text that is on topic but wrong
  ([Chroma, 2025](https://trychroma.com/research/context-rot)), and as instructions pile up
  ([IFScale, 2025](https://arxiv.org/abs/2507.11538)). Neither measured the models we use at our sizes.
- Measured on 28 December 2026, on Haiku: one real reply prompt (Bea, Station Ten), ten questions, three answers each, read by hand.
  Six questions had the answer in the prompt; four asked for something Bea could not know.

  | Characters | Wrong or made up |
  |---|---|
  | 22,500 (own memories and most of the talk cut) | 3 of 30 |
  | 31,400 (as the game writes it) | 0 of 30 |
  | 60,000 (padded with earlier talk from the same game) | 3 of 30 |
  | 79,900 (the same) | 2 of 27 |
  | 28,500 (as the game writes it, every other rule cut) | 0 of 30 |

  No cliff up to 80,000. Too few answers to tell 0 from 3. Most of what was made up was a sighting of somebody, in answer to a question that took
  it for granted. With half the rules cut nearly every answer began by reading the question back, which the rules forbid. Only single questions
  were tried, not a long game or a full room. A false thing Bea had said earlier in the game was repeated as fact.
- Not measured here: Sonnet, and which rules matter.

## Which reader rules are needed (2026-12-28)

Each of the 40 rules in `overrides.apply` and `use_on` switched off in turn over 265 of Haiku's raw answers to the replay lines. 11 changed a
reading and 10 of those broke a line when off; 29 never fired. The eleventh, `_cuts_open`, was taken out and put back: Station Nine's
tests need it. **So a rule that never fires on the replay lines is not shown to be useless: the lines do not cover it.** To remove one, first add a real
line that it was written for. The readings kept in `playtests/replay/*.json` are saved after the rules have changed them; use the raw
answers in the `.db` beside them.

## Trial of the new prompt layout (2026-12-24): worse, do not build step 2 as written

Odo and Tib from `saves/w44.world`, five questions each, five answers each, on Haiku. Graded before matching each answer
to its prompt. The new layout was built by a throwaway script, not by the game.

| Round 2, of 50 answers | Old | New |
|---|---|---|
| Wrong about what had happened or how things stood | 4 | 16 |
| Made up a detail | 2 | 9 |

Round 1 also came out worse (wrong 3 against 6, made up 3 against 14). Both rounds were unfair to the new layout in part:
the script dropped information the old prompt had (round 1: what Odo had done, some quotes, times; round 2: the line "Nye
Fletcher is cleared and will not hang"). One thing that looks like the layout's own fault, not isolated: with old quotes
labelled "Before the truth came out", Tib claimed Odo had told them he sold the silver (5 of 5, against 0 of 5).

Next, if anything: change the old layout one piece at a time and measure each.

## One change at a time (2026-12-24)

Same questions, same save, on Haiku, each change alone against the current prompt. **Both kept in the code.**

| Wrong answers | Current | No guard order after confessing | No beliefs that are settled |
|---|---|---|---|
| Odo | 0 of 25 | 0 of 25 | 0 of 25 |
| Tib | 4 of 25 | (not affected) | 5 of 25 |

Made-up details did not differ either. On the two questions about the silver Odo brushed the player off in 3 of 10
answers, 0 with the guard order gone, 7 with settled beliefs gone (counted after unmatching, so weaker evidence).

**All trials in this file used the one-to-one conversation prompt (`npc.persona`). Gallow Cross sets `scene_writer`, so
what a player says is nearly always answered by `rpg/writer.py`, which these trials did not measure.** The writer is not
given the secret, so the first change does nothing there. The second does apply.

## One sheet for both prompts (built 2026-12-24)

`npc.sheet` gathers what is so about a person. The conversation prompt and the scene writer are both filled from it;
`tests/test_sheet.py` fails if either misses something on it. The one deliberate difference: the writer is never given
an unrevealed secret. Onlookers in a scene still get only how things stand with them, not what they know. Not yet tried
with a real model.
