# Town reference

What can be written in a town, field by field. Look things up here; how to make a town is in `TOWN_GUIDE.md`.

## Confront, Persuade, Accuse (D-066 to D-069)

Switched on by `[rules] confront = true`. New towns use it.

| To get | Write |
|---|---|
| a lie that can be broken | the lie as a clue the person states; the truth as a clue with `catches` (the lie) and `breaks` (what disproves it) |
| people who know the real world beyond the town | `outside = "1986"` in `[setting]`: the year. Without it, nobody has heard of anywhere the town does not list |
| light or dark that the hour would not lead anybody to expect | `sun` in `[setting]`, one or two sentences. Told to everybody who speaks, beside the time, and to the player when their lamp runs down |
| a sky that changes, or that something waits on | `skies` in `[setting]`: `text`, `when`, and a `label` to stand beside the time. `sky = true` on each place it is seen from, whose own description then says nothing of the sky |
| a thing to be tried on people | one stake a person, for everybody who could be brought there, with `not_yet` for too soon; one with `on yourself` in its `deed`; and one that says "somebody" wherever it can never work |
| a lie that takes two pieces at once | `together = [[...], [...]]` on the truth: one from each list, side by side. Things in neither `breaks` nor both lists. An `[[answers]]` from the liar for every one of them, explaining it away; the town check fails without. Two or three to a town, and leave each some single thing that breaks it |
| what somebody says when shown something that breaks nothing | `[[answers]]`: `who`, `to` (clues or things), `say` (their words, printed as written), `tells` (a clue they give away) |
| a journal question answered by knowing one thing | `known = "<clue>"` on the question |
| something that can be accused of | `[charges]`: id = "killed X". Stealing, lying and breaking need no entry |
| a case | `[[cases]]`: `charge`, `who`, `stake`, `to`, and `[cases.parts.<id>]` with `label`, `proof`, `pointers` |

- `proof`: any one clue shows that part. `pointers`: pairs that show it together. At most four pieces can be brought.
- The stake change a case leads to says who must be told (`present`) and what is asked first (`confirm`).
- A wrong accusation can stick only where you write a case for the wrong person: that is the false trail.
- Persuade needs nothing written. What people will do when asked is decided by their `regard`, `feels` and the dice.

## Who suspects whom (D-071)
- `[reasons.x]`: `of` (a person or `"player"`), `who` (those who have it for themselves), `say` (their words, said as
  written; `{player}` is filled in), `told` (how others pass it on; required when `say` speaks of "I"), `by` (weight).
- It comes up `after` so many minutes, and counts only `when` the story stands so. `seen` lists clues: whoever is shown
  one takes the reason up. `tells` is a clue the player gets from hearing it from somebody who has it first hand.
  `loose = true` means it happened in the night, so it is dropped if that person was locked in.
- 2 is enough to suspect somebody; at 4 they act on it. A negative `by` clears somebody. `feels` above 1 weighs against.
- Give everybody at least one reason against somebody by the first hour, most of them wrong and all of them fair. No
  reason may be false as a fact: what somebody saw happened, and the conclusion is theirs.
- `[moves.x] stirs = ["suspects:<person>"]`: they do it once they are sure enough of that person. A move may have no
  `who`: it happens, and nobody is seen to do it. `draws` picks one person by the game's dice, never one locked in.
- A scene's stage may have `votes = "round"` (everybody says whom they suspect), `"ask"` (the player is asked) or
  `"count"` (names are counted). `[cunning]` lists who votes with the crowd, and while what is so.
- `[people.x] taken`: what is seen when the others vote to lock them in. A stake's change may have `goes` (the place it leaves
  the player in) and `tells` (clues it gives).
- A happening with `closes` may also have `waits`: other stakes that must be decided before the story ends.

## Secrets, trades and promised votes (D-082, D-083); `packs/station_ten` shows it
The page offers Bargain wherever a town has `[secrets]` or `[trades]`. It can also be typed, there or in ordinary talk (D-085).
- A clue in `knows` counts only if it comes from a thing or from the person themselves. What somebody else says of them is gossip.
- A secret can be sold once, and is worth most to the one it `hurts` and to anybody who suspects its owner already.
- If an offer is not enough, they ask for their open need (`[wants]`) to be met, and pay when it is: give everybody with a trade a need.
- Do not have every trade point at the culprit. Let some say who it is not, with a reason whose `by` is below zero.

| To get | Write |
|---|---|
| something somebody would not have known | `[secrets.<person>]`: `knows` (clues, any one of which is knowing it), `matter` (what it is, to follow "about"), `hurts` (who they would least like to hear it) |
| something somebody has noticed and will not say for nothing | `[trades.x]`: `who`, `tells` (a clue of theirs, whose `say` is printed), `hint` (what shows, alone with them, that they are keeping it back), `when` |
| an end reached by promised votes alone | `decides = 3` at the top: how many people in the room must have promised the same name. It leads to the outcome written for that case, true or not |

- A clue named by a trade needs no `topics`: it never comes out in ordinary talk.
- A need of somebody with a secret or a trade pays by itself: they owe the player a favour once the player has met it.
- A secret said with anybody else in the room is used up. Nobody bargains over one with somebody else listening.
- What people sell should be worth having, and not always right: whoever is guilty points at somebody else.
- Test that the story can be finished by evidence alone and by people alone (`tests/test_leverage.py`).

## Who is there to be told of (D-081)
- In a scene's words, `{bea: 'Forty,' says Bea.}` is told only with Bea there, and `{!bea: ...}` only without. `{bea,emil: ...}`
  needs both. A scene held after a vote on the same day must do this for everybody it names, since one of them may be locked in.

## An answer the dice choose (D-074); `packs/station_ten` shows it
- A move with `stirs = ["after:0"]` and `[moves.x.draws]` (person = the stakes it sets) picks one person at the start. Everything
  that differs by who it is waits on that stake with `when`: what they know, their clues, their cases.
- Two changes on one stake may have the same `to` and different `when`: a right and a wrong version of the same accusation.
- `tells` on a move: clues the player gets by being there when it is done. Give the clue the person as `source`, with no topics.
- No thing made before the story opens may prove who it is, or contradict it, whoever the dice choose: read every writing once for each.
- No ending or journal line may turn on the stake itself: use a second one that says only whether the right person was named.
- Count what the first day holds against each of them. It should be the same for all.

## Checked automatically
`src/rpg/lint.py`, run over every pack by `tests/test_packs.py`. A generated module would have to pass the same checks.
- Something in plain view shows what the goal is about (`goal.seen_in`).
- Every clue can be reached.
- Each conclusion has at least three separate sources.
- There is an ending for a player who does nothing, and whatever a change needs can be found somewhere.

## What is at stake (D-028)
List the few things the story turns on (`[stakes]`), the states each can be in and how a player could change them, then
write `[[endings]]` as conditions on those states. Do not script solutions.

## People who act (D-029)
`[matters]`: the few facts that would move someone. `[moves]`: who does what about one once convinced or accused, after
how long, and what it changes. Without these, persuading someone never reaches an ending. `feels` sets who starts out
liking whom.
`settles` on a move, a change or an ending: the matters its `news` closes, so nobody goes on believing what they were
told about them. Give a matter to anything a player is likely to claim and later be proved right or wrong about, even
if nobody acts on it.

## Things that can be acted on (D-030)
`owner` on an item: whose it is, so taking or breaking it wrongs someone. `portion`: the part that can be carried off.
`breakable`: leave unset to have it judged once. `keeper` on a place: who can bar the door. `law`: who hears of wrongs.
`wants` on a person: items that would truly please them as a gift.

## What people do about things
`bold` (-2 to 2): runs for help, or settles it themselves. `powers`: `order` (can have someone seized) and `detain`
(does the seizing). `lockup`: where the seized are shut. A town with these needs no written arrest scene.

## Agreed, not checkable yet
- Old-school adventure: mysteries, legends, lore, funny or perilous set pieces (D-021 to D-025).
- People keep schedules, loosely rather than fixed (D-026).
- A mystery leaves one thing unexplained (chosen for Hollin Ford; not yet agreed as a rule for every town).

## Practice so far (not agreed as rules)
- Order of writing: the legend everyone tells, the truth behind it, how it is repeating now, a deadline, endings.
- People central to the mystery get an `account` in prose, with gated `reveal` passages; bit players get short facts.
- Secrets are gated by evidence already found.
- Nothing setting-specific goes into the engine.

## Needs (D-032)

Give a town two to four real lacks, each `[needs.<id>]`:

- `who`, and `title` (the journal line). It goes in the journal once they, or a scene stage with `tells`, have said it;
  what is merely `seen` stays a hint. Anything somebody is `seen` with, or `doing` something with, that a player would ask
  about is an item with `place` their id and `in_hand = true`, and a `knows` line says what it is.
- What fills it, any of: `gift` (handing them that item), `stake` (that state coming about), `matters` (their believing
  one; `false` marks a comforting untruth, and `deny` names who knows better).
- `phases`: from a `day`, what is `seen` there and what they would say is `heard`. Make each step visibly worse.
- `reward` items and a `thanks` line.

Name results, not chores: a need should be fillable by fetching, buying, persuading, stealing or lying. Never ask for
hours of work or waiting.

## Ways that can be shut
- A path may name a `guard`. While that person is at one end of it and will not deal with the player, it is closed to
  them: they can go round by another way, or try to slip past (a roll). Offer another way round.
- A move may `pardons = true`: whatever is being done about the player is dropped. Leave `news` empty if it is quiet.

## Money, light and growth (all optional)
- Money: `rules.purse` and `rules.coin`. `value` on an item is what a buyer pays; `buys` on a person makes them one.
  An offer with `wants = "coin"` has a `price`. A change with `cost` is paid for, with no roll.
- Light: `dark` places drain `rules.light` minutes. `fuel` on an item refills it; a seller never runs out.
  `rules.grope` is rolled when moving about with no light. Start players short enough that they must get more.
- Stats and skills are the same everywhere (D-056): do not list them. A hazard names one of the six stats.
- `about_player` (top level, `{name}` filled in): what people here know of the player, such as when they arrived and
  where they were when it began. Required. `strangers = false` if people already know them.
- Every happening that `leaves` people somewhere needs a `parting` line: why they break up.
- `seeks = "<person or thing>"` on someone looking for it: told where it is, they go, and take up a thing.
- `shaken` names whoever it is about; "him" gets read as the player.
- Outfits: `wears = { over = "camel coat", ... }` on a person, by slot. The description never names their clothes.
- Backgrounds: `[backgrounds.x]` with `name`, `description`, `past`, `aim`, `knows`, `items`, `purse` and
  `[backgrounds.x.people.<id>]` (`relation`, told to that person, and `regard`). Never give away the answer.
- Levels: on unless `rules.advances = false`. Filling a need, changing a stake, and first reaching a `milestone` place or thing each
  take the player up a level: one talent or one skill (+2 at most per skill).

## Writing a town that plays (learned from playtests)
- A clue from someone with an `account` needs `reveal` (or the account must already say it), or it can never come out.
- Anything a description draws the eye to should be an item: a wall, a rockfall, a mark.
- One answer should have to be worked out: a `change` nobody suggests, backed by clues from unrelated places.
- Give a second, social way (`moves`) to what the clever act does.
- Few hazards in a row. Three "hard" crossings left a player dying.
- Write the funny and odd things into people and items; the models will not invent good ones.


## Doing things to things

A new town turns this on. It is on when any item has `props`, `abilities` or `high`; also set
`[rules] resolver = true` and `scene_writer = true`. Most towns use it now; `packs/tally_office` is the small test room.

| To get | Write |
|---|---|
| something locked | `props = ["locked"]`, `key = "<item>"`; add `"burns"` or `"breaks"` for other ways through |
| a cork, lid or flap | `shut = "loose"` (opens by hand) or `"sealed"` (takes a tool) |
| something out of reach | `high = true`, with something that `raises` or `reaches`, or a holder that `drops` it |
| something sewn or fixed in | on the hidden thing: `hidden = 99`, `within = "<item>"`, `shows = "what gives it away"` |
| a tool | `abilities`: opens, pries, strikes, flame, reaches, raises, ties, hooks, cuts |
| a makeshift tool | add `crude = true`: it works on a roll |
| fire | `flammable = true`, `lies` to say what touches what, `lose` for what goes with a thing |
| somebody on something | on the person: `lies = ["on", "<item>"]`, `found = "Sitting on a barrel."` |
| a way through a window or hole | a path with `barred = [...]` and `aliases` naming the opening |
| what a close look shows | `facts`: printed after the description, and read by the models |

- Every tool a puzzle needs should have a second, worse substitute somewhere (a nail for a knife).
- Nothing the player fails at may close the only way to something important (D-033).
- Where something is goes in `lies`, never only in words: "wedged high in a crack" without `high = true` can just be
  picked up.
- Give the pet, the pony or the mascot a name in the description of whoever minds it, or no model knows what is meant.

## Scenes, leads and things that cannot be undone

- On a scene: `leaves = { person = "place" }` sends them off when it ends, so the words and the map agree.
  `masks = { person = { name, description, aliases, clue } }` lists them as a stranger until the player goes up to
  them; give a masked person no lines. A person a scene brings somewhere must not already be there by their schedule.
- On a clue: `points = [...]` names where to go next, and `text` must name each one. If any clue has it, all must.
- On a deed: `after = [items]` (opened or broken first), `unwatched = [people]` (not while awake and present),
  `gone = [people]`, `confirm = "..."` (asks y/n; use it for anything that cannot be undone).
  `shut_in = { person = "place" }` keeps somebody there for good instead: they can be visited, but go nowhere.
- On a clue: `when = { stake = "state" }` stops it being told once the story has moved on, such as a cover story
  everybody has seen through.
- Say in `threads` anything a passer-by would surely know, or they will make up the opposite.
- Do not have a thank-you promise something the rules will not then honour.

## Nothing may go out of date

- Anything a person knows that the story can overturn (jobs that get done above all) is `{ text = "...", when = { stake = "state" } }`, in `knows`
  and in `threads`. Write what they hold after, not only before.
- The same with `after = ["item"]` or `before = ["item"]`: only once it has been opened or broken, or only until then.
- Give a deed `when` so it goes away once it makes no sense (no jailbreak for a cleared man).
- A thing with words on it has `writing`; do not leave the words in `facts`.
- A need that can be met by putting something somewhere has `put = ["item", "on what"]`.
- Anything a description says is in or on a thing is its own item.

## What a player may try that fails

A scripted change that needs knowledge, a tool or money is still attempted where people can see, and they answer it.
Write `facts` and personas so that they have something to say when a claim cannot be backed.

## Before handing a town over

1. `uv run pytest -q` (runs the checks above over every town).
2. Add lines for the town to `scripts/replay.py`, typed as a person would, including several wordings of each key
   action, then run it (real model, a few cents).
3. Play it through without reading your own notes: once carefully, once breaking things.

## Characters who react (`scene_writer`)

`[rules] scene_writer = true` has one small model tell each moment: what the player did and how everyone there takes
it, together. It replaces the separate narrator and speaker for actions and talk. Scenes, arrests, close looks and first
arrivals are written as before.

- Give each person a `persona`: what they love, who they feud with, a habit, their pronoun, and any fixed fact others
  will mention (the name of the alehouse mascot). No secrets and no clues: everyone present brings it to the table.
- Whatever the model is shown every turn, it uses every turn. So sort each detail by how often it should show:
  - always true of them (temper, loyalties, fears): `persona`;
  - colour (a prop, a tic, a catchphrase): `habit`, which the game hands over one reply in four. Never `persona`,
    `description` or `voice`;
  - behaviour that only fits one subject: say when, in `persona` ("only when the silver comes up does he dodge").
- Only the person spoken to gets `background`, `knows` and `account`. Nobody gets `private`.
- Nobody says prices aloud; the game shows them. Keep sums out of `persona`, `voice` and `lines`.
- What the writer invents is not recorded as a claim or a clue. Those still come only from authored clues.
- Write the pack in plain words. An unexplained trade word reaches the player unexplained.
- Known fault: asked for something that does not exist, people often make up who has it.

## Getting a clue out of someone (D-059)

- `asks`: what has to be asked, in plain words ("when they last saw him, or how he left"). `topics` is only the backup.
- Put the ordinary answers in `knows`: what each person would say about the people everyone asks after. Where there is
  nothing to say, they make something up, and it may contradict a clue.
- A clue's `text` says what was seen or heard and names who it is about. It draws no conclusion.
- `concerns`: the heading the journal files it under (D-063). Only what the text names, never a conclusion.
- `first_day = "Thursday"` at the top of a module makes the clock show weekdays instead of "Day 1". Set it whenever anyone
  or anything in the pack names a day of the week.
- `theme = { paper, ink, soft, line, font, map }` at the top of a module sets its look. Leave it out for the default.

## Saying what things are

Name a thing in full the first time anyone mentions it, to someone who has not seen it: "my page in Rex's black book",
not "my page". A clue found on an object says what the object is, then what it shows.

## Looking (D-058)

There are no dice for finding things. Searching a room finds what lies loose out of sight: `hidden` with `lies` saying
`behind`, `beside` or `against`. Anything `in`, `on` or `under` a thing is found only by looking at that thing. What is
`within`, `inside` or `high` has to be cut out, got open or climbed to. The number given to `hidden` no longer matters.

- What hides something must be listed in plain sight (or be found itself the same way), with some reason to look at it.
- A look prints `description`, then `facts`, then `writing`, exactly as written. No model adds to it, so put anything
  the player should notice in one of those, and write `facts` as something the player may read.

Every hidden thing needs `lies` (or `within`, or a place in another thing's `inside`). If somebody knows where it was put,
list them in `spot_known_to`; never write the spot into what they know as prose.

## Wants (D-053)

One `[wants.<id>]` for each thing somebody is after, with `who`. It may have either part or both.

- What would settle it, as a need: `title`, `phases`, and one of `gift`, `stake`, `put` or `matters`.
- `[wants.<id>.does]`: what they may do about it (`at`, `seen`, `news`). Use `[[wants.<id>.does]]` with an `id` on each
  for more than one way; of those stirred at once, one is taken.
- What stirs them: `matter` (put to them), or `stirs = ["missing:<item>", "arrives:<person or player>",
  "after:<minutes>", "state"]`.
- When: `delay`, `spread` (extra minutes, different each game), `moment = "unwatched"` or `"watched"`, `patience`.
- `fills = true`: doing it settles their own need without the player.

## Looks, activity and place (D-052)

- `description`: looks only. `rpg/lint.py` fails one that says what the person is doing.
- `doing`: what they are busy with as the story opens, completing "you are": "making a list".
- `post`: why they are at their own place, completing "you are": "at your desk, where you run the programme".
- `shaken`: what they feel. Actions written here ("put yourself in the doorway") get performed in every reply.

## Descriptions
`rpg/lint.py` checks every town for the usual ways of breaking the first three, and the tests fail if one does. It only
notices names of real items and common words of position, so read what you write as well.
- A place's description holds only what never moves or changes: no loose objects, no "locked door".
- A thing's `description` is the thing itself. Where it lies goes in `found`, which stops being told once it is picked up
  or brought down. What it is like after being opened or broken goes in `then`.
- A person's description never names something they can hand over or lose. Give that item `found` instead: it is
  told only while they still have it.
- Anything a description mentions that a player might poke at should be a thing they can poke at.

## If it is mentioned, it is there
The person's rule (2026-12-26): anything mentioned in any description, and anything the model is very likely to come up
with, is in the game, or the game is content to make it. In the Marguerite the engineer told them to use the starting
lever. It was only a word in the text of a deed, so the game made up a lever that started nothing.
- It covers place descriptions, what is told when a deed works (`done`), what people know or say, clues, and scenes.
- Whatever a deed is done with or to is an item where the deed is done: the lever as well as the engines. Name it in the
  `deed`, so that "use the lever" is that deed.
- For each place, ask what anybody would expect to find there (a wheel on a bridge, crates in a hold). Make those items.
- The game makes up the rest when a player reaches for it, and asks whether it is what a deed here is done with. That is
  for small things: do not lean on it for anything the story needs.
- A deed with a `when` has a `not_yet`: what is seen when somebody works the right thing too soon.
- `rpg/lint.py` (`unreal`) fails a deed that names nothing there, and a thing worked in words that does not exist. It
  knows only common wordings, so read for the rest.
- Test each main deed with three or four lines a player would type, through `overrides.apply` or the page. Setting the
  deed off by its own exact words proves nothing.

## Planting and handing over
- `owner` on a thing: they notice it lying in somebody else's room and blame whoever lives there (the person whose
  `place` it is, so give each person their own room).
- `astray = { person = "matter" }` on a thing: finding it in that person's room convinces the finder of the matter.
- `sets = { stake = "state" }` on a need: handing the thing over changes where the story stands.
- Only a move with `confesses = true` can be forced out of somebody who is cornered.
- A locked thing with an `owner` cannot be opened while they are there and awake: give a way to draw them off.

## Checks found by play (2026-12-24)
- A place somebody lives or works in names them as `keeper`, so that they can shut the door on a wrongdoer.
- Wherever a person says a thing is ("in the long grass"), that is a thing in the pack, and the hidden one `lies` in it.
- A clue that stops being so when something is moved names it in `over`.
- Every ending has `news`.

## The journal and deals (D-040)
- A second mystery is a `[questions.<id>]` (`title`, `question`, `shown`, `settled`, `answered`); mark its clues
  `about = "<id>"`. Its answer is told by `[[aftermath]]` lines, so endings need not cover every combination.
- Everything an ending turns on must be able to show in the journal: give each such stake state a `threads` line with
  that `when`. `rpg/lint.py` fails a town that does not.
- A promise counts only if the town lists it under `[deals]`: who must agree, to what, what is needed to press them,
  and what it changes. Keep them few. Anything else a character offers is talk.
- Where two people could rightly receive a thing someone lacks, list the second under the need's `also`.

## Scenes (happenings)
- A scene runs by the clock whether or not the player is there, over its `window`. They can leave and come back.
- Every stage needs a `now` line: what someone walking in is told is going on. `rpg/lint.py` fails a town without it.
- Set `stays = true` for a gathering that lasts its whole time (a meal). Without it, a scene watched to its last stage
  is over (a visitor leaves, a cart drives off).
- People with their own errand stay away from a scene, except from the last one.
- Give `leaves` to anyone without a daily routine, or they are left standing where the scene put them.

## Showdowns (D-041)
A showdown is a scene that settles something. On a happening:
- `warn`: the journal's notice, with `{when}` for its time.
- `shifts`: reasons its time moves (`when` stake states, `doubts` a person, `after`), each with a new `day`, `minute`
  and the `news` that says why. It moves once, before it begins. Write nothing of the scene that names an hour.
- `outcomes`: what it settles as it ends; the first that fits (`when`, `met`) applies its `sets` and `news`.
- `blames = true`: whoever the company has been persuaded against carries the blame. `culprit` names who the word
  "culprit" means in a later scene if nobody was blamed; write `{culprit}` in its text.
- `unless_met`: it never happens once that need is filled.
Module-level `[[aftermath]]` lines say what became of each person, by `when`, `blamed` and `met`.

## Telephones, lies and being on air (D-045); `packs/switchboard` shows each
- `phone = true` on a place, `listed` or a `numbers` list to make somebody ringable. `[calls.x]` rings the player.
- A lie is a clue the person states when asked. The truth behind it is a clue with `catches` (the lie) and `breaks`
  (clues or things, any one of which disproves it). Give the liar the truth in `private`, never in `knows`.
- Write more than one thing that breaks each lie that matters: the user is wary of there being one right key.
- `studio = true` on a place, `listens` on people, `recording` on a thing.
- Orders and errands need nothing written (D-046).

## People on the telephone

- Someone who lies about where they are has `poses` (where they claim to be) and `poses_until` (the clue that ends it).
- A claim that only makes sense unseen ("I'm at home") is a clue marked `afar`.
- A timed call says what it puts on record (`tells`, `message_tells`), so the claim can be challenged, and names the
  clue that means the talk has been had already (`unless`), so nobody rings about it twice.
- A place that is only ever rung has a telephone and no paths.
- Handing over that amounts to owning up says so: the need's `tells` records the admission.
- Every object a description mentions is an item or an alias of one, down to the sack on a cart.
- A last scene that waits for an answer names its stake in `closes`, so the ending follows the answer at once.
- If a person is the one waiting, name them in `early`: they can then be told before the scene, anywhere (D-061). Write
  those deeds, their `done` text and the endings so that they make sense away from the scene's place and weather.

## The opening

- `intro` is a lead-in of a few short paragraphs: the player's job, each person they would already know and one thing
  about them, a tension they have seen for themselves, and the moment it goes wrong. No answers in it.
- `opening` names a happening at the start minute: the people concerned come to the player, show who they are to each
  other, and end by giving the player something to do first.
- `known_as` on a person is their line in the journal's who's who.
- The people who would know the player are told so in `knows`, or they ask who you are.

## When something terrible has happened (D-049)

- Say what it was to each person (`shaken`): grief, guilt, relief they must hide, or being out of their depth, and what
  it makes them do with their hands and where they stand. A dry person stays dry, but it shows as how they are coping.
- Say what is on everyone (`[[weighs]]`): the danger, the being shut in, the late hour. These can start at a time.
- Write the first reactions in the opening as shock. Whatever tone they set carries on all night.

## Hints and claims (D-049)

- A line a character says as a hint is one they can be asked about: put what they mean by it in what they know.
- `records_claims` notes what people say of themselves; they are then held to it. Leave it off unless alibis are the
  point of the town: it fills the journal. `ends` stops play once the ending
  has been told, for a town that is one story.

## Hanging up and coming out (D-050)

- `hang_ups` switches it on. Give callers who want something a `rings_back` line.
- A deal with `opens` (the barred way) and `to` lets someone be talked out. `knows` is the evidence that gets a
  hearing; `eases` are things that have happened which make it likelier, each with a few words shown beside the roll.

## More fields and habits

- Every lead goes somewhere: whoever a found thing points to has a true answer about it in `knows`, or a clue, and so
  do the people who would know them (who smokes what). With no answer written, they deny it and the lead dies.
- A person's own plain past (first name, brother, dates) goes in their `knows`, not only in `private`, when papers or
  other people mention it. Two people with one surname each need it said which is which.
- A stake with `kept_from = "<person>"`: while it stands as it began, nobody passes on to them what is said about them.
- `hiding = { stake = "state" }` on a person: only the player finds them. Company waits outside, and no news reaches them.
- A deed with `already`: what is seen when it is tried again after it is done. `not_yet` is for too soon.
- A thing with a tape in it has a `recording`; a clue learned by hearing it has `played = true`.
- An `[[aftermath]]` line that rests on what a person did themselves has `did = "<move>"`, so the player's doing the
  same thing does not set it off.
- A deed that fits or uses up what it `needs` has `spends = true`, or the player still has the pin they hammered in.
- A part that a description shows inside a portable thing (the valve in a recorder) is its own item: `inside` the thing,
  `lies = ["in", ...]`, and the thing `shut = "loose"` if a hand opens it. It can then be taken by name.
- What a person has lost or taken goes in `knows` with a `when`, and the need that settles it `sets` that stake.
- A need's `seen` line may be shown wherever that person is, after the place is described: it names no one else, no
  furniture, and is never their entrance.
- Name two things a deed uses ("attach bell to winch") and it is that deed, if it has a `confirm`.

## Who was where before the opening: `[past]`
```toml
[past]
ned = [
  { at = "Monday 19:00", place = "inn", doing = "having supper" },
  { at = "Monday 22:00", place = "yard", doing = "burying the box", claims = { place = "loft", doing = "asleep", state = "asleep", until = "ned_owns" } },
]
```
Every person needs a row, and so does `player`. All rows start at the same time; the last entry runs up to the opening.
`doing` follows "you were in the inn,". `state = "asleep"` sees nobody. `notices = false` is for somebody too busy to say
who came and went. `claims` is the cover story: told until the clue in `until` is known, and only while `when` holds.
