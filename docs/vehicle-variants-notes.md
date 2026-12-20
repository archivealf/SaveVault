# Police cars, slicktops and other car variants: what the save holds

Notes behind the Garage's police variants (`engine/garage.py` POLICE VARIANTS, 1.50.0), written for a request on
Discord: more police cars, slicktop police cars and other variants of a car. Sources: the game-written saves on the
development machine (46 distinct saves), Save Garage's own tables, Neon Tide's police lists (`engine/garagepolice.py`)
and research data by someasshole (the TwistIt handoff, read as data only).

How each finding is known:

- **PS5:** seen in the game on a PS5 after loading an edited save (who saw it is named).
- **Save:** read from a save the game wrote.
- **Data:** read from research data, and checked against Save Garage's own tables where it says so.
- **Guess:** fits what was seen, not shown.

## What a car variant is in a save

The game's named variants are its **standouts** (the "Standout Set" collections, 281 entries, among them the Law &
Order set of police cars). A standout is not a model of its own:

- **Save:** in 56 rows of 21 different standouts, the row names the plain model's own item, has a serial of its own
  (never the preset) and holds the standout's preset in `V_PRESET` (`$0xcba9e511`), as `joaat(<preset name>)`, for
  example `thrax_char_andrewnode_preset1` for Andrew Node's Thrax. The record's spec is the recipe's variation.
- **Save and Data:** the record lists the recipe's parts. Vanessa's Growler, unchanged, holds the recipe's 140 parts in
  the recipe's order; the others differ by what the player changed. The SaveRift native build of the Police Maverick
  in `engine/garagestock.py` is the Lacewing Maverick recipe, part for part, and 21 of the 25 stock builds that match
  a recipe's preset have the same list.
- **Data:** 261 of the 265 recipes with a known model use `<model>_base_spec`. Only the four Law & Order cars on the
  ground and water use `<model>_police_spec`.
- **Data:** a paint job or livery is one part word in the record, like any other part. The patrol '19 Buffalo's list
  holds its department paint; other department paints are known only by name or from another editor, untested.

So a variant is a part list (with its livery) plus a preset number in the row. Save Garage already writes part lists:
the police look and the stock builds are exactly that.

## The police cars added in 1.50.0

The game's Law & Order set has five cars. Three are cars a garage holds; the Lacewing Maverick is a helicopter and the
Cold Case L35P a boat, which the Garage can't place (aircraft spawn inside a car garage; no dock spot is known).

| Car | Model | Preset | Parts kept | Left out | Evidence |
|---|---|---|---|---|---|
| Enforcer Coquette ("the C8") | Coquette D10 `98f65a5e` | `a5088879` | 127 of 129 | marker, advanced_tracker | **PS5:** tested on a PS5 by someasshole, built TwistIt's way (the standout record under a borrowed inventory id with a nickname) |
| Valiant Tempesta | Tempesta `1044926f` | `1f500350` | 126 of 127 | marker | Not tested on a PS5. **Save:** 122 of its parts are the patrol Tempesta's |
| Alpha Bison | Bison 1800 `17b17bf8` | `2f56bea2` | 176 of 178 | marker, integrated_tracker | Not tested on a PS5 |

- **Data, checked:** each preset is `joaat` of the preset name in the game's `PROG_VEHICLES_UNIQUE_LAW` collection; the
  model is the name's first word; the variation is `<model>_police_spec`; Save Garage's own game text gives the name.
- **Save:** a game-written save holds a patrol Tempesta on the street (`research_scratch/leonida`): spec
  `tempesta_police_spec`, the Police Tempesta's 127 parts in Neon Tide's order, and no tracker word. The Valiant
  Tempesta swaps five of those parts for four of its own, its markings.
- **How Save Garage adds them:** the police look's way, the one tested on a PS5 here: the model's normal spec, item and
  class, the variant's parts, `V_PRESET` 0, no tracker word, no tracker row. Not the police spec: Neon Tide's PS5 test
  found a car on the police spec takes no fuel and no mods. Not the preset either: the game writes it only with the
  police spec. Behind Experimental until a PS5 shows Save Garage's form.

## The game's police and emergency configurations (1.50.0)

From the game's own vehicle data (`tools/gen_policevariants.py`, third input): every configuration of a police or
emergency model whose light patterns are the siren ones, on a model Save Garage has a record of under its base spec.
The three Law & Order cars above are among them (Tempesta 3, Coquette D10 1, Bison 1800 31, part for part), so they
aren't offered twice. 21 more:

| Model | Configurations | Slicktop | Tracker word left out |
|---|---|---|---|
| Tempesta | 22 | 22 | none |
| Bison 1800 | 18, 21 | 21 | integrated (18), advanced (21) |
| Stanier G2 | 6, 16, 17, 18 | none | none |
| '19 Buffalo | 3, 7, 8 | 7 | advanced (3), integrated (7, 8) |
| Coquette D10 | 12 | none | advanced |
| Gauntlet Hellfire | 14, 15 | 14 | integrated |
| Landstalker XL | 4 | none | integrated |
| '07 Buffalo | 3 | 3 | none |
| '99 Stockade | 10 | none | none |
| Ambulance | 4 | (not a police car) | none |
| Pumper | 0 | (not a police car) | integrated |

- **Data, checked:** a named part is `joaat(<name>)`, an unnamed one its hash; the native stock builds Save Garage has
  (read from game-written saves) are one of their model's configurations less the marker, part for part, for every
  model here that has one. So a configuration's list is what a save holds for that car.
- **Left out:** the Ambulance's damaged configurations (0, 1, 3, 5: `_dmg_` body parts) and its stock one (2, the plain
  Ambulance); the Lowline, Granger, Police Riot, Blast and the second Ambulance (no record of the model under its base
  spec); boats. Work vehicles with an amber beacon on every configuration (tow trucks, forklifts, airport tugs, cranes)
  aren't police or emergency variants.
- **Not the PS5-tested police looks:** the Police Tempesta and Police '19 Buffalo (Neon Tide's lists) are part lists a
  patrol car had in a save. The Tempesta's shares 122 parts with configuration 3 and lacks its markings; the '19
  Buffalo's matches no configuration (at most 77 of its 157 parts), so the street car mixes parts the game picks.
- **Evidence:** none tested on a PS5. Each is labelled with the game's name and configuration number, for example
  "Police '19 Buffalo slicktop (config 7)".

## Slicktops

A slicktop is a police car with no light bar on the roof (its lights are in the grille, the windscreen or the bumpers).

- **Data and Save (to 1.49.0):** every police part list Save Garage had holds exactly one roof light bar part:
  `cmn_siren_roofbar1_01` (`5d95d924`) on the Enforcer Coquette and both Tempestas, `cmn_siren_roofbar1_02`
  (`b7ec0dd7`) on the patrol '19 Buffalo and `cmn_siren_roofbar1_02_tinted_rb` (`60199928`) on the Alpha Bison. No
  recipe, no preset name and no game-written save holds a police car without one.
- **Game data (1.50.0):** the game's own vehicle data (read from the owner's copy of the game with SixNG) lists each
  model's configurations (its carvariations). A police car is a configuration of the civilian model whose light
  patterns are the siren ones. Several police configurations have no roof light bar part at all: those are the game's
  slicktops. Of the ones Save Garage can build: the Tempesta 22 (it keeps a bare roof mount), the Bison 1800 21, the
  '19 Buffalo 7, the Gauntlet Hellfire 14 and the '07 Buffalo 3. The Granger 2 has none either, but Save Garage has no
  record of the Granger. The survey's first list (Lowline 2, 3 and 5, Stanier G2 6 and 16) compared only the parts the
  civilian configurations lack; in the full lists those five carry `cmn_siren_roofbar1_02`.
- **PS5 (someasshole):** the four siren words (`e98f6ca0`, `4fd248b1`, `bae6a806`, `105dbed7`) alone gave a car a siren
  with no lights.

So the slicktops are the game's own configurations, offered as police variants with Experimental on (garage.py POLICE
VARIANTS), not a police list with its bar taken out. Not tested on a PS5: whether the lights work on them is the test.

## Other variants

- The 269 standout recipes cover the rest. Pull request #92 (a Standout Vehicles picker with 55 of them, still open)
  is where those go; only the police cars are here. Both are keyed by the preset hash
  (`garagepolicevariants.BY_PRESET` here), so when #92 merges, a police car it also lists is dropped from one side, and
  a test fails if any engine table keyed by preset offers one of these again.
- A variant on a model Save Garage has no part list for is not offered.
- Aircraft and boat variants (the Booty Bang Nimbus, the Lacewing Maverick, the Cold Case L35P) wait for a hangar,
  helipad or dock spot.

## PS5 tests to make

On one save, before and after Randy's "¡Dale Mamba!":

1. Add the Enforcer Coquette, the Valiant Tempesta and the Alpha Bison (Experimental on), call each with the phone:
   does it arrive, with its markings and roof bar, and do the lights and siren work?
2. At a gas station and a mod shop: does it take fuel, and is it refused as the Police '19 Buffalo was?
3. Save, reload: does the game keep the parts (read back as the same variant)?
4. If a mod shop refuses them, one Enforcer Coquette with the preset written in `V_PRESET` (a one-line change) to see
   whether the game treats it as its own standout.
5. One slicktop (the '19 Buffalo slicktop, configuration 7) and one configuration with a bar (the Stanier G2 6),
   called out at night with the siren on: do the lights work, and does the slicktop arrive without a roof bar?
