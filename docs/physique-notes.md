# Lucia's muscle look: what the saves and the game data show

Research notes for a Discord report (1.50.0): with strength maxed, Jason looks muscular and Lucia doesn't. Nothing here
writes a save; `engine/levels.py` ("LUCIA'S MUSCLE LOOK") has the short version. No save or test so far shows the body
itself, so what draws the look is still open. The test plan at the end is what would settle it.

How each finding is known:

- **Save:** read from a save the game wrote (67 distinct decrypted saves of the research set, 134 character records,
  some of them edited before the game saved them again).
- **Data:** read from the game's own data files (the body-shape preset table and `pedbodytypes.meta`).
- **PS5 (someasshole):** reported from a PS5 test in someasshole's TwistIt research notes (read as data only, not
  checked by Save Garage).
- **Guess:** fits what was seen, not shown.

## The values that move with strength

Each character has four places that change when strength does:

| Where | What |
|---|---|
| ScriptCharacterPhysique `46f14889`, record `$0x149f1b42` (Lucia) / `$0x6e3c5198` (Jason) | strength level `$0x2c4379f2`, and `$0x98a91935` (level = floor(value / 4)) |
| Stats `0635cbd9` | `currentlevel.muscle` for `charlucia` / `charjason` |
| PlayerCharacter `22a87829`, attributeSet `$0xdad204f6`, attributes `$0x749dbb9e` | slot 29 |

- **Save:** slot 29 follows `$0x98a91935` in 129 of the 134 records, and the level in 122. The values:

  | floor(`$0x98a91935` / 4) | 0 | 1 | 2 | 3 | 4 |
  |---|---|---|---|---|---|
  | Lucia, slot 29 | 40 | 60 | 80 | 90 | 100 |
  | Jason, slot 29 | 40 | 60 | 80 | 100 | (none) |

  Both characters reach 100 at their own top: Jason has four strength levels, Lucia five. The 12 records that break the
  level rule are all edits. Seven are the mega save and its copies (strength 4 with `$0x98a91935` at 12; Lucia's slot
  29 at 90, Jason's at 100), and they keep the `$0x98a91935` rule. The other five break both rules: Jason with
  `$0x98a91935` at 16, past his scale (Save Garage edits), where slot 29 is 100, 100, 60, 40 and 40.
- **Save:** one playthrough has three game-written steps with nothing edited: Lucia at 0, then set to 4 by the story,
  then taken down to 2 by the game. Across those steps only these values rise and then fall with her strength: the
  level (0, 4, 2), `$0x98a91935` (1, 16, 8), the stats `currentlevel.muscle` (0, 4, 2), slot 29 (40, 100, 80) and her
  health capacity (slots 0 and 30: 65, 100, 80, which the story also sets). Nothing in PlayerAppearance `9653b39d`
  does: what changes there between the steps is outfits, kits and the outfit render cache.
- **Save:** none of the body-shape preset ids below, and none of the muscle and weight control hashes, are in any of
  the 67 saves, as a little-endian u32, a hex string, or a signed or unsigned decimal.
- **PS5 (someasshole):** `$0x98a91935` is what the stats page shows as Body Shape and Muscle: 0 Lean / Low, 8 Ripped /
  High, 12 Shredded / Max. Set to 12 for Lucia and 8 for Jason, the page showed Shredded and Ripped with the levels
  left as they were. The notes don't say whether the body changed.
- **PS5 (someasshole):** attribute slots 28 and 29 written by hand (4 or 5, and 160) changed nothing on screen, and the
  game wrote both back to their old values on its next save. 160 is out of range, so the game may only have refused it.
- **Guess:** slot 29 is worked out by the game from `$0x98a91935` (or the level) rather than read as an input, so
  writing it alone would most likely be undone on the next save.

So in the edited save that matches the report (Lucia at strength 4 with `$0x98a91935` 12 and slot 29 at 90; Jason at 4
with 12 and 100), Jason holds the top of his scale and Lucia the value of her level 3. Save Garage 1.50.0 sets
`$0x98a91935` to 16 (the start of level 4) whenever it writes Lucia's strength 4 (`levels.apply`), and it doesn't
write slot 29. The World tab doesn't offer that on such a save, though: she already shows level 4 there, so there is
nothing to choose, and the level would have to go to 3 and back to 4 in two edits. Whether that is worth a fix
depends on the test below.

## The game data: body-shape presets

The body is a set of rig controls: 12 weight regions `gcweight*`, 12 muscle regions `gcmuscle*`, and a few more
(`gcmusclebiceps`, `gcmuscletriceps`, `gcbreasts` and others). Each story outfit lists body-shape preset items that set
some of them.

- **Data:** Lucia's 272 outfits use only these presets: `63c708e9` in 260 (weight belly +0.1, butt +0.3, hip +0.25,
  thigh +0.3, muscle butt +0.1), `23f6d1d6` in 4 (every weight -0.2, three of them on top of `63c708e9`),
  `95072ac5` in 1 (weight +0.12 to +0.5), and none in 10. None of them sets any back, shoulder, chest or arm muscle.
- **Data:** Jason's 232 outfits use `dbb85268` in 226: muscle back 0.9, biceps 1.0, shoulder 0.75, neck 0.7, triceps
  and forearm 0.55, and more. His base body is muscular in every outfit, whatever his strength.
- **Data:** the preset table (3,421 items) holds a family of Jason-shaped presets with the muscle stepping up, which
  no outfit of either character uses (besides `4ff4c8c7` once and `dbb85268`):

  | Preset | back | shoulder | biceps | triceps | forearm | upper arm |
  |---|---|---|---|---|---|---|
  | `1482ab9d` | 0.55 | 0.50 | 0.86 | 0.15 | 0.30 | 0.16 |
  | `9e9bf050` | 0.75 | 0.57 | 0.86 | 0.25 | 0.40 | 0.30 |
  | `4ff4c8c7` | 0.80 | 0.67 | 1.00 | 0.40 | 0.50 | 0.30 |
  | `dbb85268` (and its near copy `784af651`) | 0.90 | 0.75 | 1.00 | 0.55 | 0.55 | 0.35 |
  | `6bd43b17` | 1.00 | 0.80 | 1.00 | 0.75 | 0.70 | 0.50 |

  **Guess:** steps the game could pick for Jason at run time (by strength, or for the story). Nothing in the data or
  the saves links them to a level.
- **Data:** there is no such family for Lucia. The presets nearest her base are `89f3dd1d` (an exact copy of
  `63c708e9`) and `5193cfa5` (her shape with 0.1 back, forearm and upper-arm muscle). A pair of athletic female shapes,
  `328e127b` and `9e4709a0` (the second about twice the first: back 0.25 / 0.5, shoulder 0.25 / 0.5, upper arm
  0.2 / 0.35), is used by no outfit of hers.
- **Data:** `pedbodytypes.meta` holds the ambient peds' body types (`PED_BODYSHAPE_*` blends picked by weight) and
  height profiles. Its only player entry is `SCALE_PLAYER_STORY000_00` (Lucia's height, 1.62 m); nothing in it names
  strength. No PSO file of the extracted set (2,281 files) holds a muscle control hash, ScriptCharacterPhysique's
  hashes or the attribute set's; the preset ids appear only in the two characters' look data.

## The weight level (1.52.0)

- **Save:** the stats hold a fourth leveled attribute, `weight` (`currentlevel`, `numlevelups`, `numleveldowns` for
  `charlucia` and `charjason`), and the physique record holds it in `$0x1f03ac22` (with `$0x08afad69`, always 0, as
  strength has its points). They agree in all 184 records of the 92 distinct saves, and currentlevel = ups - downs.
  The game writes 0 and 1 (one record at 1, 35 records where the weight went up once and back down).
- **Save:** `$0x98a91935` = 4 x strength + weight: 0, 4, 8, 12 or 16 at weight 0, and the one record at weight 1 holds
  1 at strength 0. So a strength edit that wrote 4 x the level (every Save Garage before 1.52.0) set the weight part
  to 0, the "very low weight" a player reported after maxing strength.
- 1.52.0 keeps the weight when strength is set and offers a Weight control (0 to 1 in the save, 1 to 2 on the page),
  writing the record, the stats and `$0x98a91935` alike (`engine/levels.py`, WEIGHT). Not tested on a PS5: whether the
  body follows the record, the stats or `$0x98a91935` is what the test has to show (weight 1 against 0, Jason in the same
  outfit, photographed from the same spot, plus the stats page's Weight, Body Fat and Body Shape; then save in the game
  and check which values it kept).
- 1.52.1: a save holding a weight past 1 (Patch's showed "Weight level 4 of 2" on 1.52.0, so its record held 3, from
  another editor or a hand edit; 1.52.0 then kept that 3 in `$0x98a91935` at every strength edit) shows the level
  brought into range and is offered Put it back in range. Save Garage never writes a weight past 1 now, in any of the
  three places. vitherenegade and others see no change in the body at either weight: still to be tested on a PS5.

## The body value and its copies (1.53.0)

Players reported that after Save Garage changed strength or weight, the characters could no longer gain or lose
weight or muscle in the game (vitherenegade, ChibakoShiba, Patch on Discord, 6 Dec). The 1.53.0 work covered 105
distinct decrypted saves (210 character records) and vitherenegade's own session: four manual saves and the Autosave,
two of them from before and after a gym session, and the stuck save.

- **Save:** `$0x98a91935` = 4 x strength + weight in 197 of the 210 records; the other 13 are edits (12 at strength 4,
  another editor's maximum, in 10; Save Garage's old level-only edit; Jason's 16 at strength 3 twice). In
  vitherenegade's playthrough every record fits with weights above 1: Lucia 3, 7 and 11 at strength 0, 1 and 2 with
  weight 3, Jason 3 and 6 at weight 3 and 2. **The game writes weight 0 to 3** (Body Fat low to max), so the "4 of 2"
  Patch saw in 1.52.0 was a real weight, and 1.52.1 was wrong to take it for out of range.
- **Save:** attribute slot 14 (BodyWeight, the executable's name) is 40, 60, 80, 100 for weight 0 to 3. Slot 29 is
  40, 60, 80, 90, 100 for Lucia's strength 0 to 4 and 40, 60, 80, 100 for Jason's 0 to 3. Both follow the body value
  (in the stuck save, both are 40 for a body value of 0 while the levels read 4 and 3), and the game rewrites them
  itself, so they aren't written.
- **Save (the gym session):** Lucia's strength went 1 to 2. The body value went 7 to 11 (+4, the weight part kept),
  `currentlevel.muscle` and `numlevelups.muscle` +1, slot 29 60 to 80, her health capacity 80 to 90 (slots 0 and 30),
  `$0x9e5680ec` 2 to 0, her workout list `$0xbb2bc1be` cleared, and the calorie balance `$0xd8540c1f` -6 to -50.
  Jason's cardio went 0 to 1 and his `$0x62d12a89` 2 to 0. So `$0x9e5680ec` and `$0x62d12a89` count the sessions
  toward the next strength and cardio level (0 to 2), and a level-up starts them again.
- **Save (the stuck save, "The End of the Road"):** Lucia at strength 4 and weight 3, both at their top, with the body
  value 0. The game kept saving it (the lists and timestamps moved on, slots 14 and 29 follow the 0) without putting
  the body value right. So the game never works the body value out from the levels: it moves it only when a level
  moves. With both levels at the top it can't move up, so the body stays at 0: low muscle and low fat, stuck.

How Save Garage got there:

| Version | Edit | Left in the save |
|---|---|---|
| up to 1.51.0 | strength | `$0x98a91935` = 4 x strength, the weight dropped, while the record and the stats kept it |
| 1.52.0 | weight | 4 x (the body value's own strength part) + weight: on a body value already at 0, just 0 or 1 ("Weight 1 = low fat and low muscle") |
| 1.52.1 | strength on weight 3 | 4 x strength + 1 beside 3 in the record and the stats |
| up to 1.48 | Jason's strength 4 | the body value 16, past his scale (slot 29 then goes to 40) |

1.53.0 writes every strength or weight change the way a game-written save holds it: both strength copies, the weight
(0 to 3) in the record and the stats, the body value 4 x strength + weight from those levels, the points 0, and the
sessions counter of a level that moves back to 0. "Repair body after an edit" does the same for a save whose copies
disagree, at a strength level the player picks (a strength at the top can't rise any more, so a lower one leaves room
for the gym), keeping the weight. Not tested on a PS5 yet: `dev_notes/body_153.md` has the test.

## The fat and muscle slots (1.54.0)

Two PS5 players on 1.53.1 (Discord, 7 Dec) found the weight edit and the repair didn't stick: "it resets everything to
low no matter if you pick 1-4" (a manual slot, loaded after spawning in), and a heavy character's double chin and
chubby face gone after using the tool.

- **Save:** in all 112 distinct decrypted saves (224 character records) on the development machine, every game-written
  record has slot 29 = 40, 60, 80, 90, 100 (Lucia) or 40, 60, 80, 100 (Jason) by `$0x98a91935` // 4, and slot 14
  (BodyWeight) = 40, 60, 80, 100 by `$0x98a91935` % 4. The exceptions are all edits: slot 14 at 99 (the Skills edit,
  which raised 14 with the skills up to 1.53.1, or another editor) and Jason's body value 16.
- **Save:** the game rewrites them. A save uploaded with slot 14 at 99 came back in the next Autosave with 40 for both
  characters, the levels, the body value and the other skill slots (still 99) unchanged. The stuck save holds 40 and 40
  beside the body value 0 while the levels read 4 and 3: they follow the body value, not the levels.
- **Guess:** the game works them out at some point after loading, not right away, and draws the body from them until
  then. A 1.53 edit wrote the body value alone, so a save whose slots were 40 and 40 kept showing low fat and low
  muscle. Nothing in the saves shows when the game rewrites them.

1.54.0 writes slots 29 and 14 with every strength or weight write and the repair, to the values above (what the game
would work out itself), offers the repair where they differ, and the Skills edit leaves slot 14 alone. The game still
moves the weight with food and exercise (one of vitherenegade's Lucias: weight gained 13 times, lost 9).

Saves that would settle it, each with a photo of the character and the stats page (Muscle, Body Fat):

1. An edited save (Weight 4) as loaded, then the first manual save the game makes after loading it, with nothing
   eaten and no gym in between: whether the slots and the body value stay.
2. The same after one in-game day and after sleeping: whether the look changes later than the load.
3. An unedited save before and after "Weight gained": which values move, and when the body changes on screen.

## The top of the scale (1.57.0)

A player (blackcat0173 on Discord, 10 Dec) found both characters stuck at low muscle and a lean body after Save Garage
edits, however much they trained; Lucia had her fifth strength level from Save Garage before Making Gainz.

- **Save:** no record of the 93 distinct decrypted saves on the development machine (186 records) holds the top
  strength (Lucia 4, Jason 3) beside a weight above 0: the body value there is always 16 or 12. Making Gainz takes
  Lucia's weight down when it gives her strength 4 (the owner's playthrough: weight 1 to 0 counted as a level-down,
  strength 0 to 4 as one level-up, the body value 1 to 16).
- **Save:** a body value past a character's scale is drawn low: Jason's 16 (Save Garage's old strength 4) came back
  from the game with slot 29 at 40.
- **Save Garage up to 1.56** wrote the body values 17 to 19 for Lucia and 13 to 15 for Jason: "Max all" and a strength
  set to the top kept the weight, a weight was taken at any strength, and the repair kept the weight at the top.
- **Guess:** such a body is drawn low by the game, and since neither level can rise the game never moves it: the
  report's "low muscle and a lean body" whatever the training.

1.57.0 writes the weight 0 beside the top strength in every write (as the game's own saves and the story hold it),
offers no higher weight there, and Repair body names the lock (`top_weight`) and suggests the strength one level below
the top, which keeps the weight and leaves the gym room. The weight, cardio and focus counters now only grow (a lower
level adds to `numleveldowns`). Not tested on a PS5: the test is the locked save as sent back, then Repair body at the
suggested level, one gym level-up and one "Weight gained" in the game, with the next save after each.

## Still unknown

(1.53.0: slots 14 and 29 follow `$0x98a91935`, and the game rewrites them; see "The body value and its copies".)

- Whether the body follows `$0x98a91935`, slot 29, the level, or none of them (a look fixed by the outfit's preset).
- Whether the game picks presets like the Jason family above by strength, and whether Lucia has any equivalent.
- Whether the game rewrites slot 29 from `$0x98a91935` on save (the TwistIt test points that way, but with an
  out-of-range value).

## PS5 test plan

One save with Lucia at strength 4, `$0x98a91935` 12 and slot 29 at 90 (the state of the reported save). Lucia in
the same outfit for every copy, one that shows the arms and back (her outfit 0, the cropped tank top, or the gym
clothes), photographed from the same spot, plus the stats page (Body Shape, Muscle, Strength):

1. As it is (control).
2. `$0x98a91935` at 16, slot 29 left at 90: `levels.apply` with Lucia's strength 4 writes exactly that (on the World
   tab: strength 3, save the edit, then 4).
3. As copy 1 with only slot 29 set to 100 in the Save data browser (PlayerCharacter, attributeSet, Lucia's
   attributes, element 29; the browser allows it, the physique section is read-only there).
4. As copy 1 with `$0x98a91935` set to 0 (Lean / Low) and slot 29 left at 90, built with a script as the 1.45 PS5
   test saves were: the far end, so a difference is easy to see (note the level the game shows too; it may move it to
   match).

Then, in each copy, save in the game and send the new save back: slot 29 and `$0x98a91935` after the game's save show
which one it derives. For a reference, the same steps on Jason (strength 3, `$0x98a91935` 12 against 0) show whether
his body moves with strength at all or is his outfit preset. If Lucia looks the same in all four copies while Jason's
changes, her look is the art (her presets carry no upper-body muscle) and no save edit will change it.
