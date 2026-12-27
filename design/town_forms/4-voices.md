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

## What is left open
Wording, mood, small memories, and backstory that changes nothing. Never a new fact about the case, a place, a thing or
who did what.

## Check
- `PYTHONPATH=src uv run python scripts/gaps.py packs/<id>` lists the boxes that are still empty. It only finds names that are missing;
  it cannot tell whether what is written is any good. Read it.
- They talk as people do: short, plain, no polished sayings. They know the plain facts of their own past.
- Two people with one surname: it is said which is which.

Not in the engine yet: a written reason for refusing a request. Put it in `knows` so that they can say it.
