# Playtests with a real model

One line per run. How to count inventions is in `town_forms/5-play.md`. No spoilers here.

| Date | Town | Models | Games | Turns | Problematic inventions | Per 100 turns | Reached an ending | Cost |
|---|---|---|---|---|---|---|---|---|
| 2026-12-27 | Station Nine, run 1 | all Haiku | 3 scripted, 2 blind | 360 | 35 | 9.7 | 0 of 5 | $0.37 |
| 2026-12-27 | Station Nine, run 3 | all Haiku | 3 scripted, 2 blind | 255 | 25 | 9.8 | 3 of 5 | $0.26 |
| 2026-12-27 | Station Nine, first play by a person | Haiku, Sonnet for some answers | 1 | 304 | 18 | 5.9 | 1 of 1 | $0.59 |
| 2026-12-27 | Station Nine reworked for suspicion, last run | all Haiku | 1 blind | 75 | 4 (model failures only, see below) | 5.3 | 0 of 1 | $0.12 |

- Run 2 was stopped part way to fix what it had already shown, so it has no count.
- Run 3, split: 7 in 101 scripted turns, 18 in 154 blind ones. Both blind games were stopped by the cost cap, not stuck.
  (First recorded as 27: that had missed some and counted some repeats.) With every repeat counted it is 31 lines.
- Run 3 by cause: 12 were the model going against what it had been told, 9 came from the game or the town (a fact missing
  or muddled, or an act passed on wrongly), 4 were small details made up where nothing was said.
- Of the 12, 6 could mislead a player. One failure happened in two games, so they are 5 kinds. Said again, they make 9
  lines. None came from the tester being stuck in a loop or from odd wording.
- Run 1 has not been sorted by cause.
- Counted by one reader from the transcripts, so a difference of a point or two between runs means nothing.
- What was changed after run 3 has been tested without a model, not played.
- Most inventions come from pressing one person for who was where and when. A reminder at the end of the speaker's brief
  cut them from about 11 to about 7 on the same 18 recorded questions, but the rate over whole games did not fall.
- The checker that reads each line back (`PLAY_CHECK`) flagged 90 of 96 recorded lines on Haiku, good ones included. Off.
- First play by a person, by cause: 12 were the model going against what it had been told, 6 came from the game or the town. Of
  the 12, 4 could mislead a player; with repeats they are 6 lines. The game also had 10 faults that were not inventions, such
  as a line it did not understand. Most of its 6 were a description that did not change when the thing did.
- None of the 12 were in the 27 answers Sonnet wrote; all were Haiku's. Sonnet only gets questions about people and the
  past, so the two were not given the same work.
- Afterwards 16 of the person's own lines were replayed on Haiku ($0.03). The false test result, the forgotten repair and the
  photograph taken from the wrong place came out right. One person still adds small details when asked what they felt.
- A second look at how the culprit was caught found three of those ten: he was caught in a lie the player never heard, he
  confessed to another person in the journal and nowhere else, and being accused of anything set off his planned attacks.
  All three are fixed. Told "you're not human" after the case is over, he still dodges on Haiku, against what he is told.
- The rework for suspicion (D-071) took eight blind games and six scripted ones on Haiku, plus the standard replay: $1.22 in
  all. Every blind game but the last was played on code that was changed because of it, so only the last is in the table.
- Its 4 are model failures only: the model had the fact, or the rule not to make one up, and went against it. 3 of the 4 could
  mislead a player. Said again, they make about 10 more lines. A fifth, a wrong colour, was a fact the town had not given
  (now it does). The tester was stuck twice, for 14 turns, and worded 2 lines oddly.
- No game since the rework has been played through to an ending with a real model. The endings are tested without one. The
  scripted games did reach the test, the votes and being locked in.
- Replay: 67 of 69 on one try each. The two that failed passed 4 of 4 when run again.
- The table of who was where (D-072): six people asked the same five questions on Haiku, with and without it ($0.11). Answers
  that went against the town or made something up about who was where: about 12 of 30 without, about 6 of 30 with. One run,
  counted by one reader. Most of the 6 are the model misreading a time it was given.
