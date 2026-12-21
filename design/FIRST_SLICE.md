# First playable slice (DRAFT)

**Status: draft for you to mark up. Nothing here is decided, and nothing is built from it.**
It follows the accepted decisions in DECISIONS.md (D-001 to D-011). Names and details are placeholders.

## Goal
One town and its surroundings where you can go anywhere, talk to anyone, try anything,
leave, come back a week later, and find that the place remembers and has moved on.

## The place: Hollin Ford
A market town at the only good river crossing for two days in either direction.

| Location | What's there |
|---|---|
| The bridge and toll house | All traffic passes here |
| Market square | Stalls, gossip, the town crier |
| The Kettle (inn) | Travellers, hired hands, rooms to rent |
| Smithy and craft row | Work, tools, apprentices |
| Reeve's hall | Law, fines, records |
| St. Aud's priory | Healing, grain store, old land charters |
| The mill | Upriver, owned by the lord, resented |
| Fallow field camp | Unpaid soldiers, a mile south |
| Ashwell woods | Poaching, charcoal burners, paths the toll men don't watch |
| The broken watchtower | Empty, mostly |

## People (each has a want and something private)
| Person | Wants | Keeps to themselves |
|---|---|---|
| Margery Cole, reeve | Order until harvest | The toll money is short |
| Aldous Fenn, miller | To keep the lord's favour | He has been hoarding grain |
| Prior Benet | The mill land back | One of his charters is forged |
| Sergeant Rooke, soldiers' camp | Back pay for the company | He can't hold them much longer |
| Isa Tanner, innkeeper | Her brother home safe | He's with the poachers |
| Wat, smith's apprentice | To leave town | He owes money to the wrong man |
| Old Hawise, healer | To be left alone | Some of her remedies work when they shouldn't |
| Piers, pedlar | Profit | Carries messages for whoever pays |

## Pressures (they advance whether or not you act)
| Pressure | If ignored |
|---|---|
| Unpaid soldiers | Petty theft, then raids on farms, then they hold the bridge |
| Short grain | Prices rise, then anger at the mill, then a riot |
| The mill land claim | A hearing is called; whoever has better papers or friends wins |
| Poaching in Ashwell | The lord sends a forester; someone hangs |

Low magic appears once: Hawise's remedies. Nothing explains them unless you dig.

## What you should be able to do (examples, not a list of options)
- Get a job, rent a room, live quietly while prices climb.
- Run goods through the woods to dodge the toll.
- Join the soldiers, lead them, or get them paid.
- Find out about the forged charter and expose it, sell it, or sit on it.
- Walk out of town.

## What the engine must do
| Component | Job |
|---|---|
| World state | Places, how they connect, who is where, items, time (D-009) |
| Movement and schedules | People have daily routines and can be found |
| Action resolution | Decide routine vs. uncertain; hidden rules and traits (D-011) |
| Narrator | Describe scenes and results from the state only |
| NPC voices and memory | Each person knows only what they saw or heard |
| Director | Advance pressures and raise the ones you care about (D-004) |
| Persistence | Save worlds and characters; return after a gap (D-003, D-005) |
| Interface | Free text plus a panel of exits, people and things (D-010) |

## The slice works if
1. You can leave any conversation, and that person remembers.
2. Something changes while you're away, and you find out naturally.
3. Two very different characters have recognisably different stories in the same town.
4. The AI never puts a person or item in a scene that the world state doesn't contain.
5. A turn feels responsive on a local model (target to be set after measuring).

## Left out for now
Map generation, more than one town, combat rounds, the story studio, world forking.

## For you to decide
- Does this town feel right, or too tidy, too grim, too small?
- Is anyone or anything missing that you'd want to poke at?
- How does character creation work in the slice: pick traits, or describe yourself in words?
- Should the player start as a stranger arriving, or already living here (your choice per character)?
