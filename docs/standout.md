# Standout vehicles

The Garage's **Standout vehicles** (pull request #92 by DKSus17, in Save Garage 1.51.0): 54 of the game's standout
looks of ordinary cars. Under Garage, open **Edition & Special**, choose a garage you already own and a free spot in
it, and use the vehicle's **Add** button. Adds need the **Experimental** switch under **Garages and properties**.

Since 1.51.0:

- **No tracker.** Like every car Save Garage adds (see TRACKERS in `engine/garage.py`), a standout goes in without a
  tracker word or tracker row. The generator takes them out of every recipe and the engine refuses a recipe that
  still has one.
- **No police standout here.** The Valiant Tempesta (`VAL CIV`, preset `1f500350`) is one of the police standouts the
  Police & emergency section already offers, so the generator leaves it out of this catalogue. 54 of the 55 variants
  remain. `tests/test_garage_police_variants.py` checks that no preset is offered twice.
- **Photos** are WebP, from DKSus17's own captures.

## Recipe data

Run `python scripts/gen_standoutdata.py PATH_TO_LAB_CATALOGUE.json` to regenerate
`engine/standoutdata.py` from the lab’s local research export. Keep the export and its donor saves local.
`python scripts/gen_standoutdata.py --refresh` runs the committed module through the same filters and checks again
(`--check` compares instead of writing; the tests run it).
Each generated recipe identifies its source and contains the model, preset, spec and inventory item hashes,
the saved preset, ordered component words and checked child rows. Component and child tracker entries are
removed during generation. Save Garage’s parked-record writer supplies the record header, plate, footer and CRC.
It assigns new instance identifiers from the destination save.

The story-mode collection and the Mall Rats donor provide observed component words and child rows. For SaveRift
and XenoKing recipes, the parts are attributed to the named native configuration or numbered library entry.
Their child rows use Save Garage’s standard templates from the research build. (VAL CIV, the Valiant Tempesta, used
the civilian Tempesta spec and the trial’s component words; since 1.51.0 the Police & emergency section offers it.)
[SaveRift native catalogue](https://github.com/Joshhooger/HTOS-web/tree/d25c78ae196f188dc492196cf1eea8650818ed5e/static/gta6-cars/native) ·
[XenoKing library v1.11.0](https://www.xenoverse2saveeditor.fun/data/gta6-cars/car_library-v1.11.0.json) ·
[Neon Tide Tempesta components](https://github.com/NeonTideVI/neon-tide/pull/8)

## PS5 test record

These results cover the earlier 1.44.0 and 1.45.0 writers. The dates are when the results were documented.

| Vehicle | Tester | Reported | What was observed |
| --- | --- | --- | --- |
| Valiant Tempesta Police (`VAL CIV`) | DKSus17 | 2026-12-03 | Full police appearance, emergency lights and siren, Jason’s ownership, workshop access, and persistence after saving and reloading. |
| Dre’Quan’s Widebody Dubsta | DKSus17 | 2026-12-03 | The original Widebody appearance was seen in Ocean Beach Garage, and the vehicle worked and persisted after saving and reloading. |

| Photo rounds | Tester | Reported | What was observed |
| --- | --- | --- | --- |
| First batch (`01_FOTOS`) | DKSus17 | 2026-12-04 | The save loaded, Scooter Bros delivered a vehicle, and the batch survived saving and reloading. |
| Photo rounds (`01_FOTOS`–`05_FOTOS_PENDIENTES`), PS5 firmware 14.40 | DKSus17 | 2026-12-04 | All 55 variants loaded and worked, and all 55 stayed in place after saving and reloading. 54 appearance captures, including 12 from the final round. The Bareback Cypher's exposed bodywork matches the original appearance confirmed by the tester. |

The photo-round saves were made with the 1.45.0 writer. The final file, `05_FOTOS_PENDIENTES`, held 13 cars in
Test Lab's offline read-back. The Firebug Dominator worked and persisted with the other variants. It keeps the
vehicle icon: both captures show a grey car with a closed hood, while the reference shows a red livery and an
exposed supercharger. Its recipe matches the shared community build word for word, so it stays unchanged pending a
native record from the scene. DKSus17 also observed an orange tracker indicator for Rocket Slamvan. The Rocket
Slamvan worked and persisted with the others; its pre-transfer record has no known tracker entries and the cause is
open.

All 55 recipes were applied and read back on synthetic saves with the 1.48.0 integration. The console results
above come from the earlier 1.44.0 and 1.45.0 writers; the 1.48.0 integration has not been tested on PS5.

In 1.51.0 the 54 recipes were applied and read back on synthetic saves and on copies of real saves, without
trackers. That form has not been tested on a PS5 yet.

## Capture artwork

The picker looks for `ui/art/standouts/<model>-<preset>.webp`, with each hash written as eight lowercase hexadecimal
digits, and shows a vehicle icon until a capture is available. The 53 included 720 x 405 captures are credited in
[Image credits](../ui/art/CREDITS.md#standout-vehicle-captures).
