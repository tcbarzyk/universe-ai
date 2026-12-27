# How to play

A text adventure in a small town full of people with their own wants, secrets and tempers. You type what you do and
say, and the town answers. There is no one right way through.

## Set up (once)

These steps are for a Mac or Linux computer.

1. **Get the game** onto your computer (download or clone this folder) and open a terminal in it.
2. **Install `uv`**, which sets up everything the game needs to run:

   ```
   curl -LsSf https://astral.sh/uv/install.sh | sh
   uv sync
   ```

3. **Connect it to Claude**, the AI that voices the town. This uses a Claude Console account, which is separate from
   a claude.ai subscription and needs credit on it. Playing costs money, usually a few cents for a short game and
   more for a long one.

   ```
   ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
   ```

## Start a game

```
PLAY_LANE=haiku PLAY_TELLER=sonnet ./play-web
```

Then open <http://127.0.0.1:8095> in your browser. Pick a town, type your name and press **Start a fresh game**.
"The Wedding at Otter's Weir" is a good first one, and "Sallow" is the newest. Your game saves itself; to go back to it, choose it from the list
on the start page. To stop the game, press `Ctrl+C` in the terminal.

"Night Shift" is a night in a small radio station, built around telephones, lies and who you believe. The police arrive at 06:00; `wait until 6` if you are ready for them sooner. In this town a line that names nobody is heard by the whole room, what people say about themselves is noted in the journal, and when the police ask, the answers appear as buttons. Do not open its files before you have played it.

## Playing

Type what you want to do, in ordinary words:

- `look around`
- `examine the door`
- `take the lantern`
- `say to the baker: busy morning?`
- `use the hammer on the lock`
- `wait until noon`

The panel beside the story shows where you can go, who is there, what you can see and carry, and what you have found
out. You can click most of it instead of typing.

## Tips

- **Talk to people.** Ask them about each other. They know different things, and not all of it is true.
- **Show them things**, tell them what you have heard, and watch what they do about it.
- **You can blackmail people:** say what you want and who you will tell, as in `say to Ned: pay up, or your wife hears
  about the barrel`. It works best when it is so and you can show it. You can ask for money, a thing, silence, a promise
  or an errand. Telling the secret spends it.
- **Send people on errands:** ask them to fetch or deliver a thing, bring somebody, open something or pass on a
  message, several steps at once if you like. They say no at once if they cannot; if they agree, it takes time, and you
  can follow. What someone says they will do, they do.
- **Your own things:** type `inventory`, `journal`, `map` or `stats` to open them. It takes no time in the game.
- **Ask for a hand:** someone can break or force a thing for you if they have, or you lend them, a tool made for
  it. They may refuse. They will not damage what is someone else's.
- **Ask for what you want to know.** Saying somebody's name gets you an ordinary answer. Ask what happened, when they
  last saw someone or what they were doing that night, and follow up on what they say.
- **Look closely** at things. Looking at something (or searching it) finds everything in, on or under it. Searching a
  room only turns up what is lying loose, out of sight. There is no luck in it: if there is nothing more, you are told.
- **If somebody is waiting for your answer,** you do not have to wait for the appointment. Tell them when you are sure.
  You only get to answer once.
- **Your journal holds what matters.** If something is not in there, it is just talk. Its Notes page is yours to write on.
- **Undo** takes back your last turn, and puts what you typed back in the box so you can change it.
- **Time passes.** Things happen whether or not you are there to see them.
- If something does not work, say it more plainly: `use [this] on [that]` is the surest way to use one thing on another.
- Try things. The worst that usually happens is that somebody gets cross with you.

## Telephones
In a town that has them: `ring Dora` needs a telephone where you are and their number (read a card, be told, or they are listed). Whoever answers cannot see you, so nothing can be handed across. `hang up`, or walk away from the telephone, to end it. `packs/switchboard` is a small place for trying calls.

## Ordering things
Ask someone for something ordinary that goes with who they are ("a loaf for the morning"). If they agree, it is noted in
your journal and will be there to take when the time comes. Nothing is charged yet.

## Calls coming in, catching people out, and being on air
- A telephone that rings can be answered (`pick up the phone`). Left to ring, it may leave a message: `play the messages`.
- People say things that are not so. Put it to them with whatever disproves it ("Dora says you were in the bakery").
- In a studio, `go on air`: listeners hear and remember, and may ring in if they hear their name. `play the tape` says a
  recording aloud. `go off air` ends it.
