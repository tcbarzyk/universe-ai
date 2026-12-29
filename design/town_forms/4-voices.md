# Stage 4: Voices
Fill every box for every person. An empty box is where the model will make something up.

## For each person
- **How they talk:** and two or three sample lines. Show the person these if they want a feel for the characters.
- **Past, as plain fact:** family, names, dates, how they came here. The same facts others will mention.
- **Feels about each other person:** one line each
- **What they say about each other person**
- **What they say about each mystery**, and about the things everyone asks after
- **What they say when shown each piece of evidence that touches them** (`[[answers]]`), including "that isn't mine"
- **What they will do when asked, what they will not, and why**
- **What they ask the player for**

## Thinking aloud, and quiet scenes (D-088)
- `maybe` on a clue or a reason: one to three guesses at what it could mean, at least one of them harmless. Whoever talks it over with
  the player picks from these. Never the answer, and nothing the player could take for a new fact.
- One scene in the town with `quiet`: for each person, what is on their mind that has nothing to do with the case (home, what they will
  miss, what they have never told anybody). Three or four stages, with two people speaking in each at most.
- A move in which somebody is seen half dressed says so in `without`, or their sheet still has the coat on.

## Once it is over (D-089)
- `[[turned]]` for anybody who was passing as somebody else: who they are now, what they want, and why they did it, in plain facts.
- For everybody else, one line in `knows`, for while it is still to be decided: what they think should happen, and the real reason. Make
  them disagree.

## What is left open
Wording, mood, small memories, and backstory that changes nothing. Never a new fact about the case, a place, a thing or
who did what.

## Check
- `PYTHONPATH=src uv run python scripts/gaps.py packs/<id>` lists the boxes that are still empty. It only finds names that are missing;
  it cannot tell whether what is written is any good. Read it.
- They talk as people do: short, plain, no polished sayings. They know the plain facts of their own past.
- Two people with one surname: it is said which is which.

Not in the engine yet: a written reason for refusing a request. Put it in `knows` so that they can say it.

## If somebody is killed (D-090)

- What happens when the player wakes everybody: a real scene, with people to talk to (`hushed` keeps their small troubles out of it), for the bell and
  for shouting beside the body (`called` on the deed). Breakfast afterwards must not tell them the news again.
- Where it leads to go after whoever did it (`chased`, `leads`, `trail`): they get away, but the player gets something for trying.
- Common talk that says "<full name> is dead" as soon as it is known. The engine goes by those words to tell people so.
- What each of the others makes of it, and a line for each person as the one who died: common knowledge, the next scene, their afterwards.
- Every line after it that names somebody who may be dead goes in `{name: ...}`, or is said by nobody in particular.
- Every ending counts who is left.
