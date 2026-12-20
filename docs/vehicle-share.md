# Vehicle share codes and vehicle files

**Experimental: two shared cars have loaded on one PS5 (see [PS5 test](#ps5-test)).** Save Garage shares one parked car
as a **code** to paste in a chat, or one or more cars as a small **file**. The Garage has a Share button on each car that can be shared (Copy code, Download file)
and an Import a shared car panel. Everything is self-contained: no server, no network.

The engine reads and writes codes and files with `engine/vehicleshare.py` (`POST /api/garage/share`,
`POST /api/garage/import`, and the Garage edit `"shared"`, [API.md](API.md)); `tests/test_vehicle_share.py` checks it.
It is modelled on the [outfit share codes](outfit-share.md).

Since 1.57.0 Save Garage writes **SGV2** codes ([below](#the-code-sgv2-1570)): the same car in about 12% fewer
characters, and only letters and digits. SGV1 codes still import exactly as before.

## What a shared car is

A car parked in a garage is a row in the inventory's vehicle list, the rows under it, and a vehicle record. A shared
car is the part of those that makes it *that* car:

| Field  | Meaning |
|--------|---------|
| model  | The record's model, 8 hex digits (`16186345` is the Chavos XS). The spec is `joaat(<model>_base_spec)`, unless `spec` says otherwise. |
| spec   | Optional (1.58.0): `"police"` when the record is on the model's police spec (`<model>_police_spec`, one of the 24 models Save Garage has one for). Left out for the base spec, so every older code and file is a base-spec car. |
| preset | `OriginalPresets`, the configuration preset the car was built from; `00000000` for none. |
| name   | The phone app's name (Scooter Bros, Rename): `NameOptions1` and `NameOptions2`, a word each from the game's 56 + 63 words (`VEH_NAME_n`, `VEH_LAST_NAME_n`; [vehiclenames.py](../engine/vehiclenames.py)), as the word's label hash, `00000000` for none. Either column can hold a word of either list ("Dragway Turbo" is two first words). |
| plate  | The record's plate, 8 characters as they are laid out (`A-Z`, `0-9`, spaces; `"GT3  RSS"`), or the game's placeholder `"BOB  RU "` / `"BOB  RU\u0000"`: the record holds no plate and the game picks one. |
| words  | The record's part words (tag 1) in their order: paint, rims, body kit, roof, neon, lights, the upgrades... |
| rows   | The rows directly under the vehicle row, in their order, as `[item, slot, equipped, quantity]`: mod-shop items, upgrades (turbo, transmission...), wear, the trunk, a registration. |

Never shared: the row's GUIDs, `SerialNumbers`, `SaveKeys`, `VehicleBitSets`, owner, property, spot, impound, repair
cost and radio station, and the record's number and footer. The save the car goes into gives it its own, the way an
ordinary add does.

Left out when a car is shared: tracker words and tracker rows (Save Garage never writes a tracker), the non-spawnable
marker, the trunk's **contents** (bags and what is in them hang under the trunk row: cargo, not the car, and copying it
would copy items), and the record's `plate_text` word when the record holds its own plate (the plate is in the code; a
`plate_text` word would override it, see PLATE WORD in `engine/garage.py`). A car whose record holds the placeholder
keeps its `plate_text` word, because that word is its plate.

## The code (SGV2, 1.57.0)

```
SGV2-<base62>
```

`<base62>` is the bit string below, with a 1 bit put in front, as a number in base 62 (`0-9 A-Z a-z`): letters and
digits only, nothing a chat's markdown changes, and its length exact (no padding). The bits, most significant first:

| Bits | Field |
|------|-------|
| 24 | the checksum: the low 24 bits of the CRC-32 (zlib) of the ASCII text `SGV2`, the bits after the checksum packed into bytes (zero-padded) and their number of bits as a big-endian u16 |
| γ | the table set, less 1 (`1` for set 1) |
| ref | the model, against `MODELS` |
| 1 (+ref) | 1 and the preset (against `PRESETS`), or 0 for none |
| 1 (+7+7), 2 (+48) | the name and the plate, as SGV1 |
| 2 and the words | as SGV1, with the build's key of kind 3 as a ref against `PRESETS`; a word against SGV1's `WORDS` followed by the set's `WORDS` (the part words added to Save Garage's data since), in SGV1's tiers |
| γ | the number of rows, then each row: |
| 1+7, 2, 3 or 3+32 | slot: as SGV1, the suffix against SGV1's `SUFFIXES` followed by the set's |
| | item: where the car has part words whose mod-shop item goes at this slot (`ROWITEMS`, the Mod shop's item of a part word in a slot), `0` and its place among them (one bit when there is one); else where it is the item of any of the car's part words, `10` (or `0` when the first choice had nothing) and its place among those; else `11` and a ref against SGV1's `ITEMS` followed by the set's. A choice with nothing in it isn't written |
| 1 | equipped |
| 1 (+γ) | 0 for a quantity of 1, or 1 and γ(quantity − 2) |
| (1) | since 1.58.0, only for a car on its police spec: one `1` bit after the rows. A code without it (every code before 1.58.0) is a base-spec car; nothing else may follow. Save Garage 1.57.0 refuses a code with it (`share_bad_code`, bits left over) |

A **ref** is the value's place in the table, as far as the code's table set goes (`n` entries), in as many bits as `n`
has; the place `n` itself is the escape, followed by the value's 32 bits. The tables are in
[sharecode2_data.py](../engine/sharecode2_data.py), built by `tools/gen_sharecode2_data.py` from Save Garage's own data,
and are **append-only**: a later Save Garage adds entries at the end with a new table set, so a code reads the same in
every later version, and one that needs a newer set is `share_version`, never read as another car. The writer uses the
set that gives the shortest code (the oldest of equals). The builds the words are written against are not frozen, as in
SGV1: their fingerprint guards them (`share_base_changed`).

The same car as the SGV1 example below:

```
SGV2-2ZAbMvKe0grHj068jSPNDSQ4YBNuPns
```

What made SGV2 shorter, on 105 parked cars of players' saves: a mod-shop row's item named by the car's own part word
(1,388 of 2,900 rows: one bit instead of 14), the model in 9 bits instead of 32, the preset as a place in a table, the
24-bit checksum. The part words are most of a code and cost what they cost in SGV1: they are random-looking hashes in
no order a table can predict, and the game's order is kept.

| characters | shortest | median | mean | longest |
|---|---|---|---|---|
| SGV1 | 23 | 484 | 439 | 959 |
| SGV2 | 17 | 426 | 390 | 859 |

## The old code (SGV1, 1.52.0 to 1.56.0)

```
SGV1-<base64url>
```

`SGV1` is the version. The rest is base64url (RFC 4648 section 5, `A-Z a-z 0-9 - _`, no `=` padding) of a bit string,
zero-padded to a whole byte, followed by 4 bytes: the CRC-32 (the zlib / PNG polynomial) of the ASCII text `SGV1` and
every byte before it. Bits are written most significant first.

| Bits | Field |
|------|-------|
| 32 | model |
| 1 (+32) | 1 and the preset, or 0 for none |
| 1 (+7+7) | 1 and the two name words as their 1-based place in `vehiclenames.NAMES` (0 for no word; not both 0), or 0 for no name |
| 2 (+48) | plate: 0 `"BOB  RU\u0000"`, 1 `"BOB  RU "`, 2 and 8 characters of 6 bits each, the place in `" 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"`; 3 never |
| 2 | how the words are written: 0 as a list; 1 against the model's stock build (`garagestock.STOCK`), 2 its donor record (`garagedata.DONORS`), 3 a standout recipe or game look (`standoutdata.RECIPES`, `garagelooks.LOOKS`) |
| | 0: γ(count − 1), then each word |
| | 1-3: (3 only: the build's 32-bit key), the build's 16-bit fingerprint, then `γ(copy) γ(skip) γ(n)` and n words, repeated until copy + skip has used up the whole build |
| γ | the number of rows, then each row: |
| 1+13 or 1+32 | item: 0 and its place in `ITEMS`, or 1 and the item |
| 1+7, 2, 3 or 3+32 | slot: 0 and the place of `<suffix>` in `SUFFIXES` (the slot is `joaat(slotid_vmod_<model name>_base_<suffix>)`), `10` the trunk slot, `110` the registration slot, `111` and the slot |
| 1 | equipped |
| 1 (+γ) | 0 for a quantity of 1, or 1 and γ(quantity − 2) |

A **word** is `0` and 8 bits (its place in `WORDS`, 0-255), `10` and 12 bits (256 + n), `110` and 15 bits
(4,352 + n), or `111` and the 32-bit word. **γ(n)** is the Elias gamma code of n + 1: as many 0 bits as n + 1 has bits
less one, then n + 1 in binary (`1` is 0, `010` is 1, `011` is 2, `00100` is 3).

`WORDS`, `ITEMS` and `SUFFIXES` are the tables in [vehicleshare_data.py](../engine/vehicleshare_data.py): every part
word, child-row item and slot suffix of Save Garage's own build and mod data, the most common first. They are
**frozen** for SGV1 (their CRC-32s are pinned in the tests): a part a later game update adds is written whole, so
every car has a code; a known part only makes it shorter. The **fingerprint** of a build is the low 16 bits of the
CRC-32 of its words as little-endian u32s. A code written against a build a later Save Garage has differently is
refused (`share_base_changed`), never read as another car.

Example (a Chavos XS that is its donor build plus a turbo, its trunk and turbo rows, named "Dream Car", plate GT3 RSS):

```
SGV1-FhhjRWW-kXhAAHHXYkngEbT_ZKfAAT5qFTVw6jm2oQ
```

```json
{"model": "16186345", "preset": "00000000", "name": ["18da80ad", "f476ce8c"], "plate": "GT3  RSS",
 "words": ["1135de7f", "240dea09", "6e9df9e4", "... 141 words"],
 "rows": [["53511513", "23c538be", false, 1], ["d543d54b", "9a854d5c", false, 1]]}
```

### How long a code is

Part words are hashes and look random, so zlib gains nothing. What makes codes short: indices into the frozen tables
(about 94% of a real car's words are in them), the plate in 6-bit characters, the name as two 7-bit places, the slot
as its suffix, γ codes for counts, and writing the words as the changes from the closest build when that is shorter.
Measured on 26 parked cars of two of the owner's saves (13 different builds, 0 to 57 rows):

| | shortest | median | longest |
|---|---|---|---|
| plain bytes (every hash whole) | 269 | 1,382 | 1,693 |
| with the tables | 133 | 610 | 804 |
| with the tables and the closest build (the codes Save Garage writes) | 23 | 547 | 744 |

A car that is a build Save Garage has, unchanged, is a few dozen characters (the Rhino Tank: 23). A heavily modded car
is 500 to 750: the child rows are most of that (a paint or respray item no table has costs 32 bits). Discord's limit
is 2,000 characters.

Reading a code (SGV2 and SGV1):

- Spaces and line breaks are taken out, and backticks or quotes a chat adds around it. More than 8,000 characters is
  `share_too_long`.
- An outfit code (`SG2-L-...`, `SG1-L-...`) is `share_outfit_code`; anything else that isn't `SGV<number>-...` is
  `share_not_code`; another version than 1 or 2, or an SGV2 code of a newer table set, is `share_version`.
- SGV2: a character outside base62, a leading 0 or a checksum that doesn't match is `share_checksum`. SGV1: a character
  outside base64url, a length base64 can't have, a way of writing the bytes that isn't the one base64url gives, or a
  CRC that doesn't match. The checksum covers the version too, so a typo anywhere is caught.
- Once the checksum matches, anything that isn't exactly the layout above (bits missing or left over, padding that isn't
  0, plate kind 3, a name place past 119, a table place past the table, more than 1,024 words or 256 rows, a 0 or
  `ffffffff` word, a word twice, a row at a property, garage or parking-spot slot, two rows at one slot, a quantity
  of 0) is `share_bad_code`. A model Save Garage doesn't know is `share_unknown_model`; words written against a build
  it has differently, `share_base_changed`.

## The file

A UTF-8 JSON file, named `<something>.sgvehicle.json`, of at most 1 MB:

```json
{
 "format": "save-garage-vehicles",
 "version": 1,
 "vehicles": [
  {"model": "16186345", "preset": "00000000", "name": ["18da80ad", "f476ce8c"], "plate": "GT3  RSS",
   "words": ["1135de7f", "..."], "rows": [["53511513", "23c538be", false, 1]],
   "label": "Chavos XS", "note": "my daily"}
 ]
}
```

- `vehicles`: 1 to 40 cars (a whole garage). Each has every field of the table above (`spec` only when it is
  `"police"`), read as strictly as a code.
- `label` (the model as the sender saw it) and `note` are optional, only for people reading the file: plain text, at
  most 100 characters, no control characters or angle brackets.
- Any other field is `share_bad_file`; another `version` is `share_version`; more than 40 cars or 1 MB is
  `share_too_big`. Hashes are exactly 8 hex digits (no `0x`).

## Sharing a car

Only a car **parked in a garage spot** with a record of its own can be shared. Refused, with the reason on the car in
the Garage list (`shareWhy` in `GET /api/garage`):

| Code | Why |
|------|-----|
| `share_not_parked` | Out in the world, a personal or phone-list car, impounded, or an edition car in its edition garage. Park it in a garage first. |
| `read_only` | A story car in a safehouse's parking, or a record of another model than the row's. |
| `vehicle_active` | The car the game tracks as being driven. |
| `share_no_record` | No record of its own (the game builds one when the car is first parked). |
| `model_held_back` | A model Save Garage doesn't add at all (the CR5013 crashed a PS5). |

## Importing

A code or a file comes from someone else, so it never goes into a save directly:

1. It is read as above, by the engine (`POST /api/garage/import`).
2. The page shows the car: model and configuration, plate, app name, the mod slots its parts fill, upgrades and
   trunk, and what Save Garage's checks say against this save.
3. Refused, with a plain message:
   - `share_unknown_model`, `model_held_back`;
   - `share_edition_car`: an edition car itself (the Garage's Edition cars section adds those);
   - `share_edition_missing`: a car of an edition (the Ultimate Edition's '72 Deviant...) on a save without that
     edition (no car and no garage of it);
   - `share_tracker`: a tracker word, the non-spawnable marker, or a tracker row;
   - `share_wrong_part`: a row at another model's part slot. A body part Save Garage knows only for other models
     (Parts from other cars, the Studio's Merge) was refused here before truckcode-160; now it goes in where
     the model has that slot and is left out where it doesn't, and the import card says how many and which slots;
   - `share_foreign_row`: a row under the car that is no car's own row: a quantity other than 1, an item or slot of
     the Wardrobe and gear catalogue (a gun, a garment, a gun part), another vehicle's item, or a trunk or registration
     row that isn't one (a trunk is a `vehicle_trunk_storage_<n>` item, not equipped; a registration is the game's
     registration item, equipped). Every row under the 85 game-written cars Save Garage was checked against (6 Dec
     2026, 2,076 rows) keeps these rules;
   - everything the Garage's add refuses: `no_free_spot`, `spot_taken`, `vehicle_limit`, `item_limit`, ...
4. The player picks a free spot or a car to replace (optionally a new plate and app name), and the car goes into the
   pending changes as a Garage edit, `"shared"`, written with the next save like every other edit: **experimental**
   (`"experimental": true` is required), dated and encrypted as usual. The page picks the first free **garage** spot,
   in the order Add a car fills garages, never a parking spot: on a PS5 (6 Dec 2026) no car added to a parking
   (`:ambient:`) spot showed in the phone's vehicle app (a Rhino Tank, Brigade, '92 Patriot and police Tempesta, each
   in a story safehouse's, an edition garage's and a garage's parking). Parking spots are still offered, last and with
   a warning; with every garage full nothing is picked and the player chooses. Only garages the save already owns are
   offered: the page's trial holds the car against the save as it is, so a garage given in the same edit would be
   refused (`not_owned`). When the pending changes move (a garage spot frees up, another pick takes the chosen spot),
   the pick follows: a target no longer on offer falls back to the default, and an empty one takes a garage spot that
   frees up, unless the player left it empty on purpose.
5. It is written the way the add path writes a car: fresh GUIDs, serial and SaveKey, `VehicleBitSets` 32 (parked),
   no owner, the record in the garage form with its own number and the save's footer, the model owned and in the
   compendium. Then it is read back: one row of the model at the spot, the preset and name of the share, exactly the
   share's rows in their order with nothing under them, one record with exactly the share's words and plate; and the
   rest of the inventory and of the records exactly as they were (the Garage's own checks). Anything else is
   `verify_failed` and nothing is written.

Applying the same import again with the spot it took changes nothing (the spot holds that car already).

## Liveries and the police spec (1.58.0)

Discord, 1.57.0 ("Police sultan"): a shared Police Sultan with a police livery imported, but the car didn't keep the
livery. What Save Garage carries and writes, checked on every shareable car of three players' and the owner's saves
(44 cars shared and read back, 19 imported into another save and shared again, identical):

- A livery is one part word of the record (the Livery slot), and a code carries every part word in its order; the
  import writes exactly those words, the rows under the car (a bought livery's row too) and the preset. A Sultan's
  record goes in byte for byte as it was shared, but for its plate, number and footer.
- The Sultan has no police spec and none of the game's police liveries: its own are six rally and paint-job liveries.
  A police department's livery on a Sultan (the Vice City Police livery of the '19 Buffalo, say) can only be another
  model's part, put there with Parts from other cars or the Mod shop's Force (both experimental, untested on a PS5),
  and whether the game draws another model's livery is not known. The import card says so now (`notes`,
  `livery_other`: the livery's name and the models it belongs to) instead of saying nothing: it goes in as shared, and
  if it doesn't show, one of the car's own liveries can be picked in the Mod shop. Nothing is dropped or changed.
- What a code did NOT carry up to 1.57.0 is the record's **spec**: a car on its model's police spec (the game's police
  build, POLICE SPEC in `engine/garage.py`, which gives a police car its siren) went in on the base spec. Since 1.58.0
  it carries `"spec": "police"` and goes in on the police spec, checked when it is read back; the card says so
  (`police_spec`, with the crash warning for the two models a PS5 reported crashing on it). A code made by 1.57.0 or
  earlier has no spec, so such a car still goes in on the base spec; share it again from 1.58.0. A record on a spec
  that is neither (`dropped.spec`) goes in on the base spec, as before.

## PS5 test

6 December 2026, one PS5 Pro on system software 14.40.00.05:

- Two cars parked in garages of one save were shared as SGV1 codes (SGV2 reads into the same car dict and the same
  Garage edit) with `vehicleshare.export`: a Toros named "SUV Car"
  with no plate saved (the game's placeholder) and a Growler named "Mami Highway" with the plate `A55 GRL`. From a copy
  of that save, the codes are 521 and 627 characters (168 and 167 part words, 35 and 47 rows under the car).
- Both codes went into another save with the Garage edit `"shared"`, each **replacing** a parked car, run with the
  engine on the computer. That save went back to the PS5 with Save Garage 1.52.0's own send-back, not through this page.
- In the game both cars were in their garages and could be called with the phone's vehicle app. The app showed their
  names (in German: "SUV Auto", "Mami Flitzer"), the Growler its plate and the Toros the game's placeholder plate
  `BOB RU`, as it had in the save it came from.
- The game's next save still had both, with the same `NameOptions1/2` and plates. The Growler, which had been called
  and driven, was by then the game's tracked personal vehicle; the Toros was still parked in its spot.

## Not known yet

- Anything beyond those two cars, that console and that pair of saves: other models, cars with more rows, saves of
  other players, other platforms (the code holds no platform data, but no Xbox, VIctory or Whiplash save has taken one).
- A shared car into a **free** spot (both test cars replaced a car), a plate or app name changed on import, and a car
  imported through the page's Import panel rather than the engine directly (the same Garage edit, untested end to end).
- A code read by a later Save Garage after a game update adds parts: the tables are frozen so it should read the same,
  but that has only been checked in the tests.
