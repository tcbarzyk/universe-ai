# SPOILERS. Station Nine: the plan

Do not read this if you mean to play it. The page that is safe to read is `station_nine_story.md`.

# Stage 2: Case

## What happened

The visitor is **Tully Brandt**, the cook. There was never a cook on the plane. The real crew was six people: Lorna, Halvard,
Desmond, Yusuf, Priya and the player. They took turns at cooking, by a rota.

The frozen stranger is **Owen Pell**, a surveyor from the next station, Station Eight, who came over alone by motor sledge.

1. **February.** Six people land. Six bunks, six mugs, six of everything. The cooking rota is pinned up in the kitchen.
2. **Sunday 10 June, night.** Something that had been under the ice comes to the warm. It does not copy anybody. It makes a
   person nobody has met and makes everyone near it remember that person. It can only do this to people who are close by and
   asleep. By Monday breakfast the station has always had a cook.
3. **Its limits.** It changes memories, not things. Paper, tape, photographs and counts stay as they were. People further
   off are not touched, so Station Eight has never heard of a cook. It gives off no warmth: it is exactly as warm as the
   room it is in. That is why it lives beside a stove.
4. **Tuesday 12 June.** Tully tidies up. The rota comes down and goes behind the stove boards. The February group photograph
   goes missing from the mess wall. Tully cannot burn things without being asked about the smell, and is never alone long.
5. **Saturday 16 June.** Yusuf, chatting to Station Eight on the radio, says that Tully is planning a midwinter dinner.
   Eight asks who Tully is. Yusuf takes it for a joke. Owen Pell does not, because he packed Station Nine's stores himself in
   January, for six. He sets out on Monday to see for himself and to bring midwinter post.
6. **Monday 18 June, about 11 at night.** Pell's sledge breaks down at the marker flags. He walks in, very cold, to the
   first light he sees: the kitchen door. Tully opens it. Pell says, "Who are you?" Tully shuts the door and holds it shut.
   Pell gets as far as the snow bank behind the garage. He had been lent a red jacket from Nine's stores in January.
7. **Tuesday 19 June.** At six Halvard finds him. Yusuf calls Eight, who say only that a tractor will come on Friday; the
   line is bad and they say something about Owen that he cannot make out. At half past seven Tully pulls the radio's fuse
   and drops the aerial, before Eight can call again.

## What it wants
To leave on the tractor on Friday, because there are more people where the tractor goes. It likes these six. It has enjoyed
being liked. That is true, and it does not make it safe: it shut a man out in the cold and gave everyone seconds.

## Why did they not just...?
- **...ask Eight who is on the list?** The radio went before anybody thought of it. Mending it is how the player can.
- **...recognise Pell?** He dealt with Nine by radio and only ever met the player's predecessor. They know a voice, not a face.
  Yusuf knows the voice well, and is upset when he learns whose it was.
- **...notice six bunks?** Somebody is always up on night watch.
- **...notice the food?** Lorna thinks the player miscounted. The player thinks so too, until they add it up.
- **Why does it not kill them?** It needs people who will say that it belongs. It is also fond of them.
- **Why does it not change their minds again?** It can only make people remember it. It cannot make them forget anything.

## The questions

| Question | Answer |
|---|---|
| Which of us was never here? (main) | Tully |
| Who is the frozen stranger? | Owen Pell, surveyor at Station Eight |
| Who broke the radio? | Tully, at half past seven on Tuesday morning |

## The case: "is not one of us"

| Part | Proof (one is enough) | Pointers (a pair) |
|---|---|---|
| that somebody was added | `rota` (six names take turns to cook), `tape_six` (February tape: six people say their names) | `manifest` (stores packed for six) + `bunks`; `photo_six` + `bunks` |
| that it was {who} | `test_tully` (the test), `rota_cook` (no Tully on the rota), `eight_cook` (Eight: "you have no cook") | `tape_names` + `tully_plane_caught`; `glass_tully` + `tully_plane_caught` |

`rota` shows both halves but is behind the stove boards, in the kitchen, where Tully nearly always is. The tape is in the
buried hut. Eight needs the radio mended. The test needs making. So: four roads, four places.

## Where each piece is

| Clue | Where | What is in the way |
|---|---|---|
| `bunks` six bunks, six hooks, six numbered mugs | bunkroom, mess | nothing: this is the opening |
| `manifest` packing list signed O. Pell, "for 6 persons, 12 months" | storeroom | under the tins, found by looking at the shelves |
| `sledge` motor sledge marked STATION 8, a mail bag, a thermos | marker flags, outside | cold and dark; follow the flags |
| `mail` midwinter cards from Eight, one for each of six people by name | in the mail bag | the bag is frozen shut |
| `pell_card` Pell's own identity card | inside the stranger's jacket lining | needs cutting; Desmond can do it |
| `photo_mark` pale patch on the mess wall where a picture hung | mess | nothing |
| `photo_six` the February photograph, six people | under the coal in the garage bin | looking in the bin |
| `rota` | behind the stove boards, kitchen | a tool, and Tully out of the way |
| `tape_six`, `tape_names` Priya's first-night tape | the old hut, buried since March | digging, light, and something to play it on |
| `fuse_pulled` the fuse is whole, and was pulled | flour bin, kitchen | looking in the bin |
| `door_marks` frost and glove marks on the outside of the kitchen door | yard | looking at the kitchen door |
| `halvard_light` Halvard saw the kitchen light go off at about eleven on Monday | Halvard | asking about Monday night |
| `eight_cook` | radio, once mended | fuse and aerial |

## Memories that can be checked
Everyone remembers Tully on the plane, and each remembers it differently, because each filled it in alone.
- Lorna: Tully sat by the door, next to her. Halvard: Tully sat at the back, next to him. Yusuf: Tully was sick into a hat.
  Priya: Tully slept the whole way. Desmond: Tully did card tricks.
- About everybody else they agree: seats, weather, who was sick (Desmond).
- The player finds this by asking about the plane. It is suspicious, not proof: people do misremember, and Priya says so.

## Lies

| Who | The lie | Broken by | What they give up |
|---|---|---|---|
| Tully | "I was asleep by ten on Monday. Heard nothing." | `halvard_light`, `door_marks`, `sledge` | "Someone knocked. I was frightened, and I held the door. I have been sick about it since." (true, and it leaves out why) |
| Tully | "February, same as you. I was by the window, next to Lorna." | `mail`, `manifest`, `photo_six`, `tape_six` | "Then somebody has left me off. It happens to cooks." It is the only one whose own memory of the plane has nothing in it: no noise, no cold, no smell. |
| Desmond | "The body? Nothing in the pockets." | `pell_card`, `lining` | He felt a card in the lining and was afraid of what it would say. He tells the player where to cut. |
| Priya | "I never leave the weather room on watch." | `door_marks`, `halvard_light` | She was asleep at her desk on Monday from ten until two, and wrote the readings in afterwards. |
| Halvard | "The tractor is fine." | `tractor_seen` | He drained its battery trying to start it on Sunday, homesick, to see if he could go. |

## The false trail: Priya
She is up alone every night, her Monday readings are invented, there is a gap between ten and two, and she is the one who
says that memory cannot be trusted. Pointers: `priya_gap` + `readings_false`. What clears her: her name is on every one of
the six-name lists, the tape is hers and has her voice on it, and she passes the test.
A case is written for her, so that a wrong accusation can stick: she is locked in the storeroom, and Tully brings her meals.

A second, weaker one is Halvard: he found the body, and he lied about the tractor.

## The test
Worked out, never suggested outright. Two facts have to be put together:
- Desmond's thermometer reads Tully as 19 degrees on Tuesday morning; he thinks the thermometer is broken (`desmond_therm`).
- Priya's spare strip, a card that changes colour with warmth, is for finding heat leaks round windows (`priya_card`).
So: hold the colour card in a closed hand. A person turns it red. Tully's stays the colour of the room.
To make it fair: do it in the cold garage, not beside the stove. In the warm kitchen it turns for anybody.
Everybody has to agree to sit it. Lorna will call it if she is persuaded. Tully will sit it, and will offer to go last.

## Tightening (read back; these overrule the tables above)
- Any list of six *names* gives the whole answer at once, so only two exist: the rota and the tape. Each is hard to get.
- The midwinter cards have no names: six identical cards, "to each of our friends at Nine". They show six, not which six.
- The photograph shows six people in hoods and goggles. Six, not which six. The writing on the back is the date only.
- Priya is cleared by the tape, by the test, or by Eight. Not by the cards or the photograph.
- `test_tully` counts only in the garage. Tried in the kitchen the card turns red for everyone, and the game says how warm
  it is in there.
- The fuse in the flour bin points at the kitchen, not at Tully: Tully says that anybody can walk in, which is so.

## Links a player makes
1. Six of everything, and stores for six: somebody was added. (mess, storeroom)
2. The dead stranger came from Eight, and knew how many of you there should be. (flags, garage)
3. He reached the station alive, and somebody shut the kitchen door on him. (yard, Halvard)
4. Everyone's memory of Tully on the plane is different. (talking)
5. The proof: rota, tape, Eight, or the test.

## If the player does nothing
- Tuesday, evening: the generator falters. Halvard keeps it going badly.
- Wednesday, about noon: the storeroom is found turned over. (Tully, looking for the packing list.) People blame Priya.
- Wednesday night: Halvard is hit on the head in the garage and wakes up in the surgery. He did not see who it was.
  (He had told people at supper about the light.) Hurt, not killed.
- Thursday, seven in the evening: midwinter dinner. Tully's best hour. Everybody is there, so every room is empty.
- Friday, six in the morning: the tractor. If nobody has been named, Tully leaves on it, with a packed lunch for everyone.

## Stakes
`impostor`: unknown, tully, priya. `fate`: open, gone, shut_in, kept. `generator`: failing, steady. `aerial`: down, up.
`radio`: dead, working. `hut`: buried, open. `test`: undone, done. `halvard`: well, hurt. `warned`: no, yes (Eight told).

## Once Tully is named
Lorna will not decide alone; she asks the player. Tully does not turn into anything. It takes off the apron and folds it.
"I would have stayed," it says. "I like it here. It was the tractor or being found out." The choice, on or before Friday:
- **Send it out on the ice** (`gone`). It walks off past the flags. It does not feel the cold.
- **Shut it in the old hut** (`shut_in`). Eight's people will come and look at it.
- **Let it stay** (`kept`). The tractor goes back empty. Seven at the table, and now all of you know.

## Endings
| Title | When |
|---|---|
| Six | impostor = tully, fate = gone |
| The old hut | impostor = tully, fate = shut_in |
| Seven | impostor = tully, fate = kept |
| Undecided | impostor = tully, fate = open: it goes to the tractor by itself, and the driver, who has been warned or not, decides |
| The wrong one | impostor = priya: Tully leaves on the tractor. A month later Eight says how much they like their new cook |
| Midwinter post | nothing named: Tully leaves on the tractor. In July you count the mugs, and there are six, and it seems right |

Left unexplained: what it is, how long it was under the ice, and whether there are others.

## Check against the form
- Three links from three places: yes (mess, storeroom, flags, yard). The first room gives only that there are six bunks.
- Short steps about people: yes. The longest is flags, mail bag, thaw it, read it.
- Not obvious: the likeliest first guess is Priya (alone at night, invented readings) or Halvard (found the body).
- Risk: "the cook has no place on a six-person station". Tully's place on the page is no odder than the others', and
  the player is told nothing about a rota until it is found. If a blind player says it is too easy, look here first.
- Still to do before stage 3: somebody who did not write this reads it for holes.

# As built
The pack is `packs/station_nine/module.toml`; where this plan and the pack differ, the pack is right. The test needs only Tully
and the player in the garage (it is there at half past two each day). Nobody warns the driver: there is no `warned` stake.
Not done yet: stage 5 with real models, and a read by somebody who did not write it.

# Reworked for suspicion (D-071, 2026-12-27). This overrules what is above
- Tully is still the extra, but naming him no longer ends it. At 23:25 on Tuesday something takes the place of Halvard,
  Desmond, Yusuf or Priya (`moves.taken`, drawn by the game's dice, never somebody locked in). The real one is laced
  into a sleeping bag under the cover of the sledge at the last flag, breathing about once a minute, face under ice.
- **Day 1:** everybody suspects somebody, for a fair reason. Halvard: Desmond (hand in the jacket). Desmond: Priya, then
  Halvard. Yusuf: Halvard (the tractor). Priya: Yusuf (the radio), then Tully (the plane). Tully: Priya, and the player.
  Lunch is where they say so. At supper everybody names one person to be locked in for the night.
- **In the night** each of the four does something odd, and somebody sees it. It looks the same whether or not they have
  been taken. Each has an account of it, and the account can be checked:

| Who | Seen by | Says | True (themselves) | False (taken) |
|---|---|---|---|---|
| Halvard | Yusuf | closed the dead man's eyes, folded his hands | eyes closed, hands folded | as he was on Tuesday |
| Desmond | Priya | washed the instruments | washed, laid out by size | dust on the cloth over them |
| Yusuf | Halvard | writing to his mother aloud | the letter is in the log | his name signed forty times |
| Priya | Desmond | counting seconds | the counts, with mistakes ringed | readings filled in for Sunday |

- Whoever was taken knows only what has been said aloud. Put their own old secret to them (the battery, the card in the
  lining, the hand held on the plane, the night she slept) and they do not know it.
- The card works, but from Wednesday nobody holds it for the player alone: Lorna has to be there, in the garage.
- **The case** ("is not the person who came here with us"): the sleeper, and either the cold card, or a false account
  with the one who gave it or with the secret they did not know.
- The story ends when both are decided, or when the tractor goes. Unnamed, the one who was taken leaves on it.
- Nobody dies. The sleeper wakes in every ending.
