# Body stuck after a strength or weight edit (1.53.0)

Reports (Discord, 6 Dec 2026): after Save Garage changed strength or weight, Lucia and Jason can't gain or lose weight
or muscle in the game any more (vitherenegade, ChibakoShiba, Patch's "+1"). vitherenegade on 1.52.x: Weight 1 gave low
fat and low muscle, Weight 2 max muscle and low fat, and medium or max weight can't be reached.

## Evidence

- 105 distinct decrypted saves on the development machine (210 character records).
- vitherenegade's Save Garage session (6 Dec, private, not in the repo): two manual saves from before and after a gym
  session in his current playthrough, an earlier save and the Autosave of it, and his stuck end-of-story save.

Details in `docs/physique-notes.md` ("The body value and its copies") and `engine/levels.py` (THE BODY, BODY STUCK).

## The body model

- `$0x98a91935` in ScriptCharacterPhysique is the body value: 4 x strength + weight, weight 0 to 3. The game writes
  weight 3 (his Lucia at 3, 7 and 11 for strength 0, 1 and 2).
- Copies: strength and weight in the record, `currentlevel.muscle` and `currentlevel.weight` in the stats (weight ups
  minus downs = the weight), attribute slots 29 and 14, which the game works out from the body value.
- In-between progress: `$0x9e5680ec` (strength) and `$0x62d12a89` (cardio) count sessions toward the next level, 0 to
  2; a level-up sets them back to 0. The strength and weight points are always 0.
- The gym session: strength 1 to 2 moved the body value 7 to 11 (+4), and set `$0x9e5680ec` 2 to 0.
- The game never works the body value out again from the levels. The stuck save holds Lucia at strength 4 and weight
  3, both at the top, with the body value 0, through many game saves. Neither level can rise, so the body value never
  moves: low muscle, low fat, stuck.

## Root cause

Save Garage left body values that don't equal 4 x strength + weight, and the game keeps them:

- up to 1.51.0, strength wrote 4 x strength, dropping the weight;
- 1.52.0's weight edit wrote 4 x (the body value's own strength part) + weight, so on a body value already at 0 it
  wrote 0 or 1 whatever the strength (vitherenegade's "low fat and low muscle");
- 1.52.1 took the game's weight 3 for out of range and wrote 4 x strength + 1 beside 3 in the record and stats;
- a level set to the top leaves the game nothing to add.

## What 1.53.0 does

- Every strength or weight write (World tab levels, Weight 1 to 4, Repair body) writes all copies the way a game save
  holds them: strength in both copies, the weight in the record and the stats, the body value 4 x strength + weight
  from those levels, the points 0, and the sessions counter of a level that moves back to 0. Slots, calorie balance,
  lists and timestamps stay as the game wrote them.
- "Repair body after an edit" (World tab, per character, experimental) is offered where the copies disagree. The
  player picks the strength; the weight is kept. On the stuck save it writes Lucia's body value 19 (4 x 4 + 3), or
  4 x the picked strength + 3.
- The weight range is 0 to 3 (page 1 to 4).

## Still open: PS5 test

1. On the stuck save, Repair body at strength 3 (one below the top). Send back and load: Lucia should look heavier
   and more muscular than now; the stats page should show Muscle and Body Fat above Low.
2. Do a gym session to a strength level-up, save, send the save: strength 4 and the body value 4 x 4 + 3 = 19.
3. Diet for a few in-game days ("Calorie Deficit") until "Weight lost", save, send: weight 2 and the body value one
   lower.
4. Lucia at strength 4 with a weight above 0 (body values 17 to 19) and Jason at strength 3 with a weight above 0 (13
   to 15) are in no game-written save yet. If step 2's save shows 19, those are fine too.

Saves that would still help: an unedited save before and after "Weight gained" (to see the weight and body value move
by 1 together), and a stuck save from ChibakoShiba or Patch to check it has the same shape.
