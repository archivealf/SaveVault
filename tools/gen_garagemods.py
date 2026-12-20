# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagemods.py: per car model, the visible mod slots the Garage's mod editor offers (garage.py MODS,
EXPERIMENTAL), each slot's options (part words) with the mod-shop item that goes with each, and the words the model's
own configurations use in that slot (its stock).

    python3 -I tools/gen_garagemods.py <vehicles.json> <liveries.json> <catalog_sp.json> <text dir> [--check]
        [--library=<paint library .json>]

vehicles.json and liveries.json are what SixNG (GPL-3.0) reads from the owner's copy of the game (the `vehicles`
command, data.rpf and packs.rpf); catalog_sp.json is the game's own item catalogue (catalog_sp.zmt in the game's data,
converted to JSON on the development machine); <text dir> is the folder of the game's English text tables as JSON
(data.rpf/data/lang/american_final.rpf as `vicerpf convert` writes it; the idb_*.json tables are read). They stay on
the development machine; only the hashes below (and, since 1.55.0, the game's names of the options) come out of them,
as for tools/gen_policevariants.py. Nothing in them is run.
--check  build and compare with engine/garagemods.py; exit 1 when they differ (nothing written)
--library=<.json>  (1.60.0) also check the tail light tint words against the game's vehicle paint library
         (data.rpf@1c396010 as SixNG's `meta` dump writes it, as tools/gen_garagepaint.py reads it): see check_rear_tint

WHAT A MOD SLOT IS (vehicles.json "mods"): each part with a model names its slot, joaat(<slot suffix>) (joaat('bumper_f')
= e7a4b1f5, 'livery' 805d8f10, ...). The same suffix names the slot the game keeps a bought mod in under the car:
slotid_vmod_<model>_base_<suffix>. Only the slots in SLOTS below (bumpers, spoilers, skirts, bonnet, exhaust, splitter,
diffuser, roof parts, aerials, rims, livery, intakes, grille, bull bars, towing, truck bed, roof lights, skid plate,
snorkel, mirrors, wings) are offered: the body shell, chassis, engine, brakes, interior, tyres, paint and the tracker
are not.

THE OPTIONS OF A SLOT, per model: the parts vehicles.json lists in that slot for the model; for the livery slot also the
parts liveries.json says carry the model's livery stickers (slot 805d8f10: a livery is a part, e.g. the '19 Buffalo's
888559ca, the police livery of its configuration 3); and the items the catalogue sells for exactly that slot of that
model. Left out everywhere: the tracker words (advanced_tracker bcd8a25f, integrated_tracker 3a402c7e), their
vehiclemod items, the non-spawnable marker 41c9fac3 and joaat('null') (3adb3357, the "no part" choice of a part group),
and a word that would fall in two slots of the same model.

THE ITEM OF AN OPTION (the row the game writes under a car for a bought mod): the catalogue's vehicle mod entries
(table 0622eda3) each give an item (e9806307), the part word it fits (6c42f444), its category (7a5c560d, one per slot)
and the inventory slots it may be held in (bb4d7354: slotid_vmod_<model>_base_<suffix>, or d7e2d44a, the slot every
shared part lists: rims, generic liveries, aerials). An option's item is the one entry with its word whose slots hold
that model's slot, else the one entry with its word that lists d7e2d44a; none (0) when there is no such entry or more
than one. The item is joaat('vehiclemod_' + <part name>) wherever the part's name is known (checked below).

STOCK: the option words each of the model's configurations uses in the slot; NULLABLE when at least one configuration
has no word in the slot (the car then shows the body's own part: the stock state a game-written save shows before a
mod is bought, garage.py MODS).

LOOSE: per slot, the words of shared shop items (listed only in d7e2d44a) whose category is that slot's: words a car's
record may hold in that slot without the model's own data naming them (a rim or livery bought from the shared list).
garage.py uses them only to tell which slot a record's word is in (and ITEMS gives their items, to recognise the row).

1.60.0 ADDITIONS (EXPERIMENTAL, not tested on a PS5; dev_scratch/research/modfinds-160/README.md):
  TAIL LIGHT TINT (light_tint_rear): the rear lamps' tint, the headlight tint's twin. Its 14 words (REAR_TINT, the names
    found by the community: light_tint_rear_none, _black_10/30/50/70/90, _blue/_cyan/_green/_orange/_pink/_red/_yellow/
    _purple_01; each word is joaat(name)) are the parts of the slot joaat('light_tint_rear') = 95786aeb in the game's
    data (the vehicle paint library, checked with --library: each a part of that slot, none with a shop item; the
    vehicles.json part groups of two models, the '19 Buffalo and the PMP 700; the configurations of 32 more). The
    catalogue has no item for any of them, so the shop sells no rear tint row: a game-written record holds the word
    alone (read 11 Dec 2026 from 85 distinct
    decrypted saves: 111 records hold a rear tint word, on 21 models; the 103 parked cars among them hold one each,
    never two, and none has a row at slotid_vmod_<model>_base_light_tint_rear). So the slot is written as a configuration's part is, the word alone, as
    MODS already writes a plate design the shop doesn't sell. Offered: all 14 words, on the models whose own data holds
    one (a configuration's part or a part group's choice) or a game-written save showed one (SEEN_REAR). Every word is
    in LOOSE, so a record's word is read on any model. NAMES gives each a plain name (the game's text names none).
  PER MODEL, as a bumper is (vehicles.json mod slots with 3D parts, the shop's items at slotid_vmod_<model>_base_<suffix>;
    every row of them in the saves read names the word its record holds): lights_front (16/16 rows), the bikes'
    bike_windshield (16/16), bike_fairing_front (7/7), bike_fairing_rear (7/7), bike_mudguard_f (26/26),
    bike_mudguard_r (22/22), bike_handlebars (14/14), bike_handguards (26/26), bike_forks (29/29), fuel_tank (the tank
    cap, 26/26) and sprocket (35/35). Left out: truckbed (its options include "Truck Bed with Storage Enabled", which may
    change the trunk the Garage's trunk edit knows), the window stickers and sunstrip (the window tint's option lists
    hold sunstrip words), underglow, headlight bulbs and suspension kits (their slot names are not known, so the row's
    slot can't be worked out; the findings file).
1.57.0 ADDITIONS (EXPERIMENTAL, not tested on a PS5; the interior and body slots garage.py INSTALLED_PART_SLOTS showed
read-only, dev_scratch/findings/vehicles-weapons.md items 1, 2, 4 and 7). Each is written exactly as the slots above:
the part's word in the car's record and the shop's item in a row at slotid_vmod_<model>_base_<suffix>, because that is
what the game-written saves hold for each (read 9 Dec 2026 from 30 distinct decrypted saves, 164 cars with a record:
every row of these slots names a word the record holds; steering 15/15, plaques 15/15, interior_shifter_head 15/15,
bonnet_catches 25/25, bumper_f_canards 8/8, roof_scoops 6/6, sidesteps 2/2, the roll cage 4/4, induction 25/25 (the
turbo), the bikes' seats 4/4, tyres_sidewall_sticker 31/31):
  PER MODEL, as a bumper is: bumper_f_canards (canards), roof_scoops, sidesteps, induction (blowers, superchargers and
    filters: the slot UPGRADES' turbo is held in, so the turbo is offered beside them, TURBO), interior_rollcage (its
    vehicles.json slot is joaat('interior_rollcage') = 75705483) and seats (only the bikes' and the Airgator's data has
    the slot: a car's seat row, Modern High-end Seats on five game-written cars, is held with no word in the record, so
    car seats are left out).
  SHOP, as the 1.55.0 shop slots are (the category's items are listed only in d7e2d44a, every one named): bonnet_catches,
    steering, interior_shifter_head, plaques and tyres_sidewall_sticker (tyre lettering, category b467df79), on the
    models whose own data has the slot or a game-written save showed it (SEEN).
  Left out: tyre_presets (tyres: 16 of 16 rows have no word in the record, so what the record holds for a tyre is not
    known), car seats (above), window tint and paint (as before), the body kit (its row is without its word) and the
    brake discs (none of their 13 items has a name in the game's text: the shop doesn't sell them as a part).

1.55.0 ADDITIONS (EXPERIMENTAL, not tested on a PS5; every one is the shape game-written saves hold: the part's word in
the car's record and the shop's item in a row at slotid_vmod_<model>_base_<suffix>, read again from the owner's
game-written saves on 7 Dec 2026, dev_scratch/findings/vehicles-weapons.md items 3, 6, 8 and 9):
  SHOP: slots whose options are the shared shop items of one catalogue category (listed only in d7e2d44a): rim size,
    plate design and frame, headlight tint, exhaust flames and the per-part finishes (respray_*). A model has the slot
    when its own data (its configurations or its vehicles.json parts) holds a word of the category, or a game-written
    save showed it on that model (SEEN). Offered: the items the game names (the shop's; an unnamed item is a colour or
    a size the shop never lists by name), and the model's own words of the category. Every word of the category is in
    LOOSE, so a record's word is recognised whatever it is. Left out: factory paint, paint finish, Pay'n'Spray paint
    and window tint (the game writes their row with no word in the record, and a respray changes about ten colour
    words of the record that no data here maps: the '19 Baller ST-D, A4 -> A5), the chassis respray (its row is mostly
    without its word) and the roof colour (no item named).
  RIMS: the model's own rims plus the shop's shared rims of its wheel family (RIM_TYPES: car rims for a car, bike rims
    for a bike), by the rim's name rim_<type>_<NNN> (joaat checked against the catalogue). GROUP gives each rim its
    wheel type for the page.
  ENGINE: the four stage items of the model's engine family (<family>_statmod_engine<N>, hiend, sport, street, muscle,
    retro, offroad, donk, lowrider, and the bikes' four, named by no data here but used together by the bikes'
    configurations), only where the family is known: the one family the model's configurations use, or SEEN_ENGINE
    (a game-written save showed a stage of it on that model). cmn_statmod_engine<N> (no shop name) and the motor
    stages (no model) are recognised only.
  TRANSMISSION, BOOST: cmn_statmod_transmission1 to 3 (Level 3 is UPGRADES' PS5-tested one) and nitrous or KERS, on
    every road model with slots (not aircraft, boats, trains, trailers or bicycles).
  NAMES: the game's own name of each option (its English text in the item database: relations 50b297c8, kind
    1e32a1bb, from the text tables of --text), for the page; display only.
1.57.0 PLATES (EXPERIMENTAL as every MODS slot): the plate design slot offers every plate design the game has
(engine/garageplatedesigns.py, tools/gen_garageplates.py: 94 designs, each a car word and a bike word), not only the 38
the shop sells: a model gets the words of its own plate kind (the kind its configurations' plate words are; every
plate word the owner's saves hold is a car word on a car and a bike word on a bike), plus its configurations' own plate
words. Every design word is in LOOSE, so a record holding one is read whatever it is. A design the shop sells is written
with its shop item, as before; one it doesn't (dealer, government, military, other states) has no item in the
catalogue and is written as its word alone, the way the game's own configurations hold their plate (garage.py MODS).
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garage  # noqa: E402
import garageplatedesigns as gpd  # noqa: E402
import money  # noqa: E402

J = money.joaat
M32 = 0xffffffff
OUT = ROOT / 'engine' / 'garagemods.py'
MARKER = 0x41c9fac3
NULL_PART = J('null')                                   # 3adb3357: a part group's "no part" choice
SHARED_SLOT = 0xd7e2d44a                                 # the inventory slot every shared shop item lists
LIVERY_SLOT = J('livery')
DROP_WORDS = {MARKER, NULL_PART, 0} | set(garage.TRACKER_WORDS)
DROP_ITEMS = set(garage.TRACKER_ITEMS)
# the slots offered, in the editor's order, with the label the page shows
SLOTS = (
    ('bumper_f', 'Front bumper'),
    ('bumper_r', 'Rear bumper'),
    ('splitter', 'Splitter'),
    ('skirts', 'Side skirts'),
    ('skirt_splitter', 'Skirt splitter'),
    ('spoiler', 'Spoiler'),
    ('roof_spoiler', 'Roof spoiler'),
    ('diffuser', 'Diffuser'),
    ('bonnet', 'Hood'),
    ('intakes', 'Intakes'),
    ('exhaust', 'Exhaust'),
    ('grill', 'Grille'),
    ('bullbars', 'Bull bar'),
    ('skidplate', 'Skid plate'),
    ('snorkel', 'Snorkel'),
    ('wings', 'Wings'),
    ('wing_mirrors', 'Mirrors'),
    ('roof', 'Roof'),
    ('roof_attachments', 'Roof rack'),
    ('roof_accessories', 'Roof accessories'),
    ('lights_roof', 'Roof lights'),
    ('aerials', 'Aerial'),
    ('aerial_mounts', 'Aerial mount'),
    ('towing', 'Towing'),
    ('truckbed_accessories', 'Truck bed'),
    ('rims', 'Rims'),
    ('wheel_rim_size', 'Wheel size'),
    ('livery', 'Livery'),
    ('plate_front_rear', 'Plate design'),
    ('plate_base', 'Plate frame'),
    ('plate_position', 'Plate position'),
    ('respray_ext_bumper_f', 'Front bumper finish'),
    ('respray_ext_bumper_r', 'Rear bumper finish'),
    ('respray_ext_bonnet', 'Hood finish'),
    ('respray_ext_mirrors', 'Mirror finish'),
    ('respray_ext_trim1', 'Trim finish'),
    ('respray_ext_roof', 'Roof finish'),
    ('respray_ext_spoiler_body', 'Spoiler finish'),
    ('respray_ext_bedliner', 'Truck bed liner'),
    ('respray_eng_exh_tips', 'Exhaust tip finish'),
    ('respray_int_stitching', 'Interior stitching'),
    ('respray_wheel_brake_caliper', 'Brake calipers'),
    ('light_tint_front', 'Headlight tint'),
    ('light_tint_rear', 'Tail light tint'),             # 1.60.0 (module notes, 1.60.0 ADDITIONS)
    ('exhaust_vfx', 'Exhaust flames'),
    ('engine', 'Engine'),
    ('transmission', 'Transmission'),
    ('boost', 'Boost'),
    # 1.57.0 (module notes, 1.57.0 ADDITIONS)
    ('bumper_f_canards', 'Canards'),
    ('roof_scoops', 'Roof scoop'),
    ('sidesteps', 'Side steps'),
    ('induction', 'Induction'),
    ('bonnet_catches', 'Hood catches'),
    ('interior_rollcage', 'Roll cage'),
    ('steering', 'Steering wheel'),
    ('seats', 'Seats'),
    ('interior_shifter_head', 'Shifter'),
    ('plaques', 'Interior plaque'),
    ('tyres_sidewall_sticker', 'Tyre lettering'),
    # 1.60.0 (module notes, 1.60.0 ADDITIONS): per model, as a bumper is
    ('lights_front', 'Front lights'),
    ('bike_windshield', 'Windshield'),
    ('bike_fairing_front', 'Front fairing'),
    ('bike_fairing_rear', 'Rear fairing'),
    ('bike_mudguard_f', 'Front mudguard'),
    ('bike_mudguard_r', 'Rear mudguard'),
    ('bike_handlebars', 'Handlebars'),
    ('bike_handguards', 'Handguards'),
    ('bike_forks', 'Forks'),
    ('fuel_tank', 'Tank cap'),
    ('sprocket', 'Sprocket'),
)
NEW_155 = ('wheel_rim_size', 'plate_front_rear', 'plate_base', 'plate_position', 'respray_ext_bumper_f', 'respray_ext_bumper_r',
           'respray_ext_bonnet', 'respray_ext_mirrors', 'respray_ext_trim1', 'respray_ext_roof', 'respray_ext_spoiler_body',
           'respray_ext_bedliner', 'respray_eng_exh_tips', 'respray_int_stitching', 'respray_wheel_brake_caliper',
           'light_tint_front', 'exhaust_vfx', 'engine', 'transmission', 'boost')      # 1.55.0 (module notes)
NEW_157 = ('bumper_f_canards', 'roof_scoops', 'sidesteps', 'induction', 'bonnet_catches', 'interior_rollcage', 'steering',
           'seats', 'interior_shifter_head', 'plaques', 'tyres_sidewall_sticker')     # 1.57.0 (module notes)
NEW_160 = ('light_tint_rear', 'lights_front', 'bike_windshield', 'bike_fairing_front', 'bike_fairing_rear',
           'bike_mudguard_f', 'bike_mudguard_r', 'bike_handlebars', 'bike_handguards', 'bike_forks', 'fuel_tank',
           'sprocket')                                                                 # 1.60.0 (module notes)
NEW_SLOTS = NEW_155 + NEW_157 + NEW_160
# the slots with no 3D part of their own: a finish, a size, a tint, flames, a stage, a level, a boost, tyre lettering
NOT_3D = tuple(s for s in NEW_155 if s not in ('plate_front_rear', 'plate_base', 'plate_position')) + \
    ('tyres_sidewall_sticker', 'light_tint_rear')
# 1.60.0 TAIL LIGHT TINT (module notes): the 14 words of the game's rear light tint (vehicles.json part_groups slot
# joaat('light_tint_rear') = 95786aeb; the names found by the community, each word joaat(name)), with the page's plain
# name of each (the game names none: the shop has no item for them)
REAR_TINT = (('light_tint_rear_none', 'None'), ('light_tint_rear_black_10', 'Black 10%'),
             ('light_tint_rear_black_30', 'Black 30%'), ('light_tint_rear_black_50', 'Black 50%'),
             ('light_tint_rear_black_70', 'Black 70%'), ('light_tint_rear_black_90', 'Black 90%'),
             ('light_tint_rear_blue_01', 'Blue'), ('light_tint_rear_cyan_01', 'Cyan'), ('light_tint_rear_green_01', 'Green'),
             ('light_tint_rear_orange_01', 'Orange'), ('light_tint_rear_pink_01', 'Pink'), ('light_tint_rear_red_01', 'Red'),
             ('light_tint_rear_yellow_01', 'Yellow'), ('light_tint_rear_purple_01', 'Purple'))
REAR_SLOT = J('light_tint_rear')
# SEEN_REAR: models a game-written save showed with a rear tint word in its record that the model's own data doesn't
# hold (read 11 Dec 2026 from 85 distinct decrypted saves, 111 records with a rear tint word, never a row for it)
SEEN_REAR = ('cavalcade3', 'comet7', 'dominator7', 'gauntlet4', 'italirsx', 'paragon', 'reblagts', 'tempesta',
             'toros', 'vstr', 'zorrusso')
# 1.55.0 SHOP: the catalogue category whose shared items a slot offers (the category of every row the game-written saves
# hold at slotid_vmod_<model>_base_<suffix>, each with its word in the record)
SHOP = {
    'wheel_rim_size': 0x5cd712e0, 'plate_front_rear': 0x331035ce, 'plate_base': 0xf1ffd78b,
    'respray_ext_bumper_f': 0x260c2f62, 'respray_ext_bumper_r': 0x104083b3, 'respray_ext_bonnet': 0x7ed11acc,
    'respray_ext_mirrors': 0xd69ef375, 'respray_ext_trim1': 0x13c82f9e, 'respray_ext_roof': 0x6f29bb9c,
    'respray_ext_spoiler_body': 0x43fc2904, 'respray_ext_bedliner': 0xa249160f, 'respray_eng_exh_tips': 0x6319d10e,
    'respray_int_stitching': 0xb8556cdd, 'respray_wheel_brake_caliper': 0x31b7bfe7, 'light_tint_front': 0x651762bb,
    'exhaust_vfx': 0xded0e412, 'transmission': 0x0f3a0d64, 'boost': 0x75de45b1,
    # 1.57.0 SHOP: hood catches, steering wheels, shifter heads, interior plaques and tyre lettering
    'bonnet_catches': 0x09bc18f8, 'steering': 0xe0ae768d, 'interior_shifter_head': 0x0d0e839e, 'plaques': 0xcbd37e6c,
    'tyres_sidewall_sticker': 0xb467df79,
}
ENGINE_CAT, RIM_CAT = 0x5dfaf8f2, 0x2f8805ac
PERF = ('transmission', 'boost')                         # every road model with slots (module notes)
PERF_NOT_CLASSES = frozenset(garage.NO_REG_CLASSES)
PERF_NOT_GAME_CLASSES = frozenset({'VC_CYCLE', 'VC_BOAT', 'VC_PLANE', 'VC_HELICOPTER', 'VC_RAIL'})
# SEEN: a shop slot a game-written save showed on a model whose own data doesn't (the owner's saves, 7 Dec 2026: the
# word in the record and the shop's row under the car)
SEEN = {
    'light_tint_front': ('schafter3', 'yosemite1500'), 'exhaust_vfx': ('sentinelclassic2',),
    'respray_ext_spoiler_body': ('cometretro', 'ganado', 'greta', 'sentinelclassic2'), 'respray_eng_exh_tips': ('impaler6',),
    'respray_wheel_brake_caliper': ('allander',),
    # 1.57.0: the owner's game-written saves and the 100% save, 9 Dec 2026 (the word in the record, the shop's row)
    'bonnet_catches': ('cavalcade3', 'italirsx', 'thrax', 'zorrusso'), 'tyres_sidewall_sticker': ('cavalcade3',),
}
# 1.57.0 induction: the turbo (UPGRADES' item, its word and row the same on every vehicle class, confirmed on a PS5) is
# offered beside a model's own blowers and filters: the game holds one of them in the slot
TURBO = garage.UPGRADES['turbo']['word']
# ENGINE: the families of the shop's engine stages (<family>_statmod_engine<N>, N = 1 to 4) and the bikes' four (their
# names aren't known; the bikes' configurations use them together, one family by the stages' links); SEEN_ENGINE: a
# family a game-written save showed on a model whose configurations name none (only cmn_ words): the '70 Ganado's
# stage 1 and the '85 Sentinel's stage 2 (retro), the Schafter V12's stage 4 (sport), the Yosemite 1500's (offroad)
ENGINE_FAMILIES = ('hiend', 'sport', 'street', 'muscle', 'retro', 'offroad', 'donk', 'lowrider')
BIKE_ENGINE = (0xd11fcc53, 0xdf3a6888, 0x78871b1f, 0x86e837e1)
SEEN_ENGINE = {'ganado': 'retro', 'sentinelclassic2': 'retro', 'schafter3': 'sport', 'yosemite1500': 'offroad'}
# RIMS: a rim's type by its name rim_<type>_<NNN>; the wheel family each type belongs to (None: never offered to
# another model: police, industrial, quad and odd rims); the page's name for a type is in ui/app.js
RIM_TYPES = (('donk', 'car'), ('highend', 'car'), ('hotrod', 'car'), ('lowrider', 'car'), ('muscle', 'car'),
             ('offroad', 'car'), ('race', 'car'), ('retro', 'car'), ('street', 'car'), ('uni_00_classic', 'car'),
             ('uni_00_sports', 'car'), ('uni_10_alloy', 'car'), ('uni_10_sports', 'car'), ('uni_10_suv', 'car'),
             ('uni_70_classic', 'car'), ('uni_70_sports', 'car'), ('uni_80_classic', 'car'), ('uni_80_sports', 'car'),
             ('uni_80_wire', 'car'), ('uni_90_classic', 'car'), ('uni_90_sports', 'car'), ('uni_steel', 'car'),
             ('motorbike_classic', 'bike'), ('motorbike_custom', 'bike'), ('motorbike_offroad', 'bike'),
             ('motorbike_scooter', 'bike'), ('motorbike_sports', 'bike'), ('motorbike_street', 'bike'),
             ('serv911', None), ('industrial', None), ('quad', None), ('misc', None))
NAME_REL = 0x1e32a1bb                                    # relations: the item's name
SLOT_OF_HASH = {J(s): s for s, _ in SLOTS if s not in ('engine',) + PERF}
# names checked: the item is joaat('vehiclemod_' + part name) (game-written saves hold these items under cars)
NAME_CHECKS = (('rim_uni_10_suv_013', 0xede91087), ('impaler6_bumf_01', 0x64b218ac), ('ganado_spoiler_mu_20', 0xbc77d50a),
               ('ganado_bumf_01', 0xfbcf55c8), ('ganado_splitter_01', 0xe6334935), ('brakedisc_std_001', 0x2ab90bcf))


def _h(name):
    """A part as vehicles.json gives it: a resolved name (joaat) or 8 hex digits."""
    if len(name) == 8 and all(c in '0123456789abcdef' for c in name):
        return int(name, 16)
    return J(name)


def load_catalogue(path, text_dir=None):
    """{item: {word, cat, slots, name}}: the catalogue's vehicle mod entries, each with the game's own name of the item
    (relations 50b297c8, kind NAME_REL, its text in the idb_*.json tables of text_dir) or None."""
    d = json.load(open(path, encoding='utf-8'))
    ents = {}
    for e in d['0622eda3']['c53812ff']:
        x = e['063fa3f2']
        ents[x['e9806307'] & M32] = {'word': x.get('6c42f444', 0) & M32, 'cat': x.get('7a5c560d', 0) & M32,
                                     'slots': [s['ac2f285c'] & M32 for s in x.get('bb4d7354', [])], 'name': None}
    if text_dir:
        text = {}
        for f in sorted(Path(text_dir).glob('idb_*.json')):
            for k, v in json.load(open(f, encoding='utf-8')).items():
                try:
                    text[int(k, 16)] = v
                except ValueError:
                    pass
        for e in d.get('50b297c8') or ():
            x = e['063fa3f2']
            it = x['e9806307'] & M32
            if it not in ents:
                continue
            for rel in x.get('c9b8217d') or ():
                if rel['3165b05d'] & M32 == NAME_REL:
                    names = [text.get(t & M32) for t in rel['33429e55'] if text.get(t & M32)]
                    if names:
                        ents[it]['name'] = _clean(names[0])
    return ents


def _clean(t):
    """A game text as plain words: its case markup applied ("00~case_lower~S~case_end~" -> "00s"), other markup out."""
    t = re.sub(r'~case_lower~(.*?)~case_end~', lambda m: m.group(1).lower(), t)
    t = re.sub(r'~case_upper~(.*?)~case_end~', lambda m: m.group(1).upper(), t)
    t = re.sub(r'~[^~]*~', '', t)
    return re.sub(r'\s+', ' ', t).strip()


def rim_types():
    """{rim word: type} for the rims named rim_<type>_<NNN> (or _<NN>)."""
    out = {}
    for t, _ in RIM_TYPES:
        for k in range(1, 200):
            for fmt in ('rim_%s_%03d', 'rim_%s_%02d'):
                out[J(fmt % (t, k))] = t
    return out


def build(vehicles_path, liveries_path, catalogue_path, text_dir):
    ents = load_catalogue(catalogue_path, text_dir)
    for name, item in NAME_CHECKS:
        if J('vehiclemod_' + name) != item or ents.get(item, {}).get('word') != J(name):
            raise SystemExit('the catalogue does not give %s for vehiclemod_%s' % (hex(item), name))
    by_word = defaultdict(list)
    by_slot = defaultdict(list)
    for i, e in ents.items():
        if i in DROP_ITEMS or e['word'] in DROP_WORDS:
            continue
        by_word[e['word']].append(i)
        for s in e['slots']:
            by_slot[s].append(i)
    V = {v['model']: v for v in json.load(open(vehicles_path, encoding='utf-8'))['vehicles'] if v.get('model')}
    L = json.load(open(liveries_path, encoding='utf-8'))['vehicles']
    models = sorted((m for m in garage.MODELS.values() if m['name'] and m['name'] in V), key=lambda m: m['name'])
    generic = [s for s, _ in SLOTS if s not in ('engine',) + PERF]
    # each category's slot, from the items held in a model's own slot
    inv_suffix = {}
    for m in models:
        for s in generic:
            inv_suffix[J('slotid_vmod_%s_base_%s' % (m['name'], s))] = s
    cat_votes = defaultdict(Counter)
    for i, e in ents.items():
        for s in e['slots']:
            if s in inv_suffix:
                cat_votes[e['cat']][inv_suffix[s]] += 1
    # shared-only categories: by the slot vehicles.json gives their words
    word_slot = defaultdict(Counter)
    for v in V.values():
        for md in v.get('mods') or []:
            sl = SLOT_OF_HASH.get(int(md['slot'], 16))
            if sl:
                word_slot[_h(md['name'])][sl] += 1
    for i, e in ents.items():
        if e['slots'] and all(s == SHARED_SLOT for s in e['slots']) and e['word'] in word_slot:
            cat_votes[e['cat']][word_slot[e['word']].most_common(1)[0][0]] += 1
    cat_slot = {c: v.most_common(1)[0][0] for c, v in cat_votes.items() if v and v.most_common(1)[0][1] * 10 >= 9 * sum(v.values())}
    for s, c in SHOP.items():                           # 1.55.0: the shop slots' categories, as the saves' rows give them
        if cat_slot.get(c, s) != s:
            raise SystemExit('category %08x votes for %s, not %s' % (c, cat_slot[c], s))
        cat_slot[c] = s
    cat_slot[ENGINE_CAT] = 'engine'
    loose = defaultdict(set)
    for i, e in ents.items():
        if i in DROP_ITEMS or e['word'] in DROP_WORDS or e['cat'] not in cat_slot:
            continue
        if e['slots'] and all(s == SHARED_SLOT for s in e['slots']) or e['cat'] in SHOP.values() or e['cat'] == ENGINE_CAT:
            loose[cat_slot[e['cat']]].add(e['word'])

    def item_for(word, inv):
        own = [i for i in by_word.get(word, ()) if inv in ents[i]['slots']]
        if len(own) == 1:
            return own[0]
        if own:
            return 0
        shared = [i for i in by_word.get(word, ()) if SHARED_SLOT in ents[i]['slots']]
        return shared[0] if len(shared) == 1 else 0

    def named_shared(cat):
        """The words of a category's shared shop items the game names (the shop's list)."""
        return {e['word'] for i, e in ents.items() if e['cat'] == cat and e['name'] and SHARED_SLOT in e['slots']
                and i not in DROP_ITEMS and e['word'] not in DROP_WORDS}

    shop_words = {s: named_shared(c) for s, c in SHOP.items()}
    cat_words = defaultdict(set)
    for i, e in ents.items():
        cat_words[e['cat']].add(e['word'])
    # rims: each named rim's type and wheel family; the shop's shared rims of each family
    rtype = rim_types()
    fam_of = dict(RIM_TYPES)
    rim_group = {w: rtype[w] for w in cat_words[RIM_CAT] if w in rtype}
    shared_rims = defaultdict(set)
    for w in named_shared(RIM_CAT):
        f = fam_of.get(rim_group.get(w))
        if f:
            shared_rims[f].add(w)
    # engine: each family's four stage words, checked against the names the game gives the items
    stage_name = {e['word']: e['name'] for i, e in ents.items() if e['cat'] == ENGINE_CAT}
    families = {f: tuple(J('%s_statmod_engine%d' % (f, k)) for k in range(1, 5)) for f in ENGINE_FAMILIES}
    families['bike'] = BIKE_ENGINE
    for f, ws in families.items():
        for k, w in enumerate(ws, 1):
            if stage_name.get(w) != 'Engine Upgrade Stage %d' % k:
                raise SystemExit('engine family %s stage %d: %08x is %r' % (f, k, w, stage_name.get(w)))
    family_of_word = {w: f for f, ws in families.items() for w in ws}

    out, items, stats, names = {}, {}, Counter(), {}
    for s in loose:
        for w in loose[s]:
            for s2 in loose:
                if s2 != s and w in loose[s2]:
                    raise SystemExit('word %08x is loose in %s and %s' % (w, s, s2))
    loose['plate_front_rear'] |= set(gpd.WORD)           # 1.57.0 PLATES: every design's words, so a record's is read
    rear_words = {J(n): lab for n, lab in REAR_TINT}       # 1.60.0 TAIL LIGHT TINT: every rear word, so a record's is read
    if set(rear_words) & set().union(*loose.values()) or set(rear_words) & set(by_word):
        raise SystemExit('a rear tint word is already a shop item or another slot\'s word')
    loose['light_tint_rear'] = set(rear_words)
    loose_all = {w: s for s, ws in loose.items() for w in ws}
    for m in models:
        name, v = m['name'], V[m['name']]
        opts = defaultdict(set)
        for md in v.get('mods') or []:
            sl = SLOT_OF_HASH.get(int(md['slot'], 16))
            if sl:
                opts[sl].add(_h(md['name']))
        for b in L.get(name, ()):
            for st in b.get('stickers') or ():
                if st.get('slot') == '%08x' % LIVERY_SLOT and st.get('part'):
                    opts['livery'].add(_h(st['part']))
        for s in generic:
            for i in by_slot.get(J('slotid_vmod_%s_base_%s' % (name, s)), ()):
                opts[s].add(ents[i]['word'])
        configs = [[_h(p) for p in c.get('parts') or ()] for c in v.get('configurations') or ()]
        own_words = {w for c in configs for w in c} | {_h(md['name']) for md in v.get('mods') or []}
        # 1.55.0 SHOP slots: the shop's named items and the model's own words of the category, where the model has the
        # slot (its own data, or SEEN)
        for s, c in SHOP.items():
            if s in PERF:
                continue
            mine = {w for w in own_words if w in cat_words[c]}
            if opts.get(s) or mine or name in SEEN.get(s, ()):
                opts[s] |= shop_words[s] | mine
        # 1.60.0 TAIL LIGHT TINT: the 14 rear tint words where the model's own data holds one (a configuration's part or
        # a part group's choice in the slot) or a game-written save showed one (SEEN_REAR)
        pg_rear = {_h(ch['part']) for grp in v.get('part_groups') or () for pg in grp
                   if int(pg['slot'], 16) == REAR_SLOT for ch in pg.get('choices') or ()}
        if (own_words | pg_rear) & set(rear_words) or name in SEEN_REAR:
            opts['light_tint_rear'] |= set(rear_words)
            stats['rear_tint_' + ('seen' if name in SEEN_REAR else 'own')] += 1
        # 1.57.0 PLATES: every plate design the game has (garageplatedesigns), in the model's own plate kind (a car's
        # plate words for a car, a bike's for a bike), and the model's own configurations' plate words whatever they are
        if opts.get('plate_front_rear'):
            cfg_words = {w for c in configs for w in c}
            kind = gpd.kind_of(cfg_words) or gpd.kind_of(opts['plate_front_rear'] & own_words)
            if kind:
                opts['plate_front_rear'] = {w for w in opts['plate_front_rear'] if gpd.WORD.get(w, (0, kind))[1] == kind
                                            or w in cfg_words} | set(gpd.words(kind))
                stats['plates_' + kind] += 1
            else:
                stats['plates_no_kind'] += 1
        # 1.55.0 rims: the shop's shared rims of the model's wheel family (a model whose rims only its configurations name,
        # as the bikes', gets the slot with them)
        own_rims = {w for w in own_words if w in cat_words[RIM_CAT]}
        if opts.get('rims') or own_rims:
            opts['rims'] |= own_rims
            fams = Counter(fam_of.get(rim_group.get(w)) for w in opts['rims'] | {w for w in own_words if w in rim_group})
            fams.pop(None, None)
            if fams:
                fam = fams.most_common(1)[0][0]
                if len(fams) == 1 or fams[fam] * 2 > sum(fams.values()):
                    opts['rims'] |= shared_rims[fam]
                    stats['rims_' + fam] += 1
        # 1.57.0 induction: the turbo beside the model's own blowers and filters
        if opts.get('induction'):
            opts['induction'].add(TURBO)
        # 1.57.0 seats: only where the model's own parts name the slot (the bikes' and the Airgator's): a car's seats are
        # held as a row with no word in the record (the module notes), so a catalogue item alone doesn't give the slot
        if not any(SLOT_OF_HASH.get(int(md['slot'], 16)) == 'seats' for md in v.get('mods') or []):
            opts.pop('seats', None)
        # 1.55.0 engine: the family the model's configurations use (one family only), else SEEN_ENGINE
        fs = {family_of_word[w] for c in configs for w in c if w in family_of_word}
        fam = next(iter(fs)) if len(fs) == 1 else SEEN_ENGINE.get(name) if not fs else None
        if fam:
            opts['engine'] |= set(families[fam])
            stats['engine_' + fam] += 1
        for s in opts:
            opts[s] -= DROP_WORDS
        if any(opts.values()) and m['class'] not in PERF_NOT_CLASSES and m['gameClass'] not in PERF_NOT_GAME_CLASSES:
            for s in PERF:
                opts[s] |= shop_words[s]
        seen = Counter(w for ws in opts.values() for w in ws)
        twice = {w for w, n in seen.items() if n > 1}
        stats['twice'] += len(twice)
        slot_of = {}
        for s, ws in opts.items():
            ws -= twice
            for w in ws:
                slot_of[w] = s
        entry = {}
        for s, _ in SLOTS:
            ws = opts.get(s)
            if not ws:
                continue
            inv = J('slotid_vmod_%s_base_%s' % (name, s))
            listed = []
            for w in sorted(ws):
                it = item_for(w, inv)
                listed.append((w, it))
                stats['with_item' if it else 'word_only'] += 1
                if it:
                    if items.get(w, it) != it:
                        raise SystemExit('word %08x has two items' % w)
                    items[w] = it
                    if ents[it]['name']:
                        names[w] = ents[it]['name']
            in_slot = [[p for p in c if slot_of.get(p, loose_all.get(p)) == s and p not in DROP_WORDS] for c in configs]
            stock = sorted({p for c in in_slot for p in c if p in ws})
            nullable = bool(configs) and any(not c for c in in_slot)
            entry[s] = ([w for w, _ in listed], stock, nullable)
            if s in NEW_SLOTS:
                stats['new_slots'] += 1
        if entry:
            out[m['hash']] = entry
            stats['models'] += 1
            stats['slots'] += len(entry)
            stats['options'] += sum(len(x[0]) for x in entry.values())
    for s, ws in loose.items():                         # a shared part's item too, so a bought one is recognised
        for w in ws:
            it = item_for(w, SHARED_SLOT)
            if it and items.setdefault(w, it) != it:
                raise SystemExit('word %08x has two items' % w)
    offered = {w for e in out.values() for x in e.values() for w in x[0]}
    groups = defaultdict(set)
    for w in offered:
        if w in rim_group:
            groups[rim_group[w]].add(w)
    lists = {s: shop_words[s] for s in SHOP if s != 'plate_front_rear'}
    lists.update({'plate_front_rear:' + k: set(gpd.words(k)) for k in ('car', 'bike')})   # 1.57.0 PLATES
    lists['light_tint_rear'] = set(rear_words)            # 1.60.0 TAIL LIGHT TINT
    names.update({w: lab for w, lab in rear_words.items() if w in offered})
    lists.update({'rims:' + f: ws for f, ws in shared_rims.items()})
    lists.update({'engine:' + f: set(ws) for f, ws in families.items()})
    return out, items, {s: sorted(ws) for s, ws in loose.items()}, stats, \
        {w: n for w, n in names.items() if w in offered}, {g: sorted(ws) for g, ws in groups.items()}, \
        {k: sorted(ws - DROP_WORDS) for k, ws in lists.items()}


def _packed(slot, opts, lists):
    """A slot's options as MODS holds them: the words of no shared list, then |<list> for each of the slot's shared
    lists (LISTS) the options hold whole."""
    rest, refs = set(opts), []
    for k in sorted(lists):
        if (k == slot or k.startswith(slot + ':')) and lists[k] and set(lists[k]) <= rest:
            refs.append(k)
    for k in refs:
        rest -= set(lists[k])
    return _hexs(sorted(rest)) + ''.join('|' + k for k in refs)


def _hexs(ws):
    return ''.join('%08x' % w for w in ws)


def render(mods, items, loose, stats, names, groups, lists):
    L = []
    w = L.append
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w('# Generated by tools/gen_garagemods.py from the game\'s own vehicle data and item catalogue; do not edit by hand.')
    w('"""The mod slots of the Garage\'s mod editor (garage.py MODS; EXPERIMENTAL, not tested on a PS5). Data only: what')
    w('each table holds and where it comes from is in tools/gen_garagemods.py.')
    w('')
    w('SLOTS: (suffix, label), the editor\'s order; a slot is joaat(<suffix>) in the game\'s vehicle data and a bought mod')
    w('of it is held under the car at slotid_vmod_<model>_base_<suffix>.')
    w('MODS: {model hash: {suffix: (options, stock, nullable)}}: options and stock are strings of 8-hex part words (the')
    w('words a car\'s record holds; options may end in |<list>, a list of LISTS, the shop\'s shared lists: words() reads')
    w('both),')
    w('nullable whether a configuration of the model has no word there (the stock state).')
    w('ITEMS: 16-hex pairs (part word, item): the mod-shop item of a part, the row the game writes for it under the car.')
    w('A word without one is written without a row (as a configuration\'s part is).')
    w('LOOSE: {suffix: words}: shared shop parts of that slot (rims, liveries, aerials, the 1.55.0 shop slots) a record')
    w('may hold.')
    w('NEW: the slots 1.55.0 and 1.57.0 added (EXPERIMENTAL, not tested on a PS5): wheel size, plate design, frame and')
    w('position, the per-part finishes, headlight tint, exhaust flames, engine stages, transmission levels and boost (nitrous')
    w('or KERS); since 1.57.0 (NEW_157) canards, roof scoop, side steps, induction, hood catches, roll cage, steering wheel,')
    w('seats, shifter, interior plaque and tyre lettering; since 1.60.0 (NEW_160) tail light tint (its words written')
    w('without a row: the game has no shop item for them), front lights and the bikes\' windshield,')
    w('fairings, mudguards, handlebars, handguards, forks, tank cap and sprocket.')
    w('SHARED: the slots whose options are the shop\'s shared items (any model with the slot may hold any of them).')
    w('NOT_3D: the slots with no 3D part of their own (the page shows no model for them).')
    w('NAMES: {name: words}: the game\'s own name of an option (its item\'s English text; for the tail light tints, which')
    w('the game names nowhere, a plain name), for the page only.')
    w('GROUPS: {wheel type: words}: each offered rim\'s type (rim_<type>_<NNN>), for the page only.')
    w('%d models, %d slots (%d new), %d options (%d with an item, %d without)."""' % (
        stats['models'], stats['slots'], stats['new_slots'], stats['options'], stats['with_item'], stats['word_only']))
    w('import functools')
    w('')
    w('SLOTS = (')
    for s, lab in SLOTS:
        w('    (%r, %r),' % (s, lab))
    w(')')
    w('MODS = {')
    for mh in sorted(mods):
        w('    0x%08x: {' % mh)
        for s, (opts, stock, nullable) in mods[mh].items():
            w('        %r: (%r, %r, %s),' % (s, _packed(s, opts, lists), _hexs(stock), nullable))
        w('    },')
    w('}')
    w('LISTS = {')
    for k in sorted(lists):
        x = _hexs(lists[k])
        w('    %r: (' % k)
        for i in range(0, len(x), 112):
            w('        %r' % x[i:i + 112])
        w('    ),')
    w('}')
    pairs = ''.join('%08x%08x' % kv for kv in sorted(items.items()))
    w('ITEMS = (')
    for k in range(0, len(pairs), 112):
        w('    %r' % pairs[k:k + 112])
    w(')')
    w('LOOSE = {')
    for s in sorted(loose):
        x = _hexs(loose[s])
        w('    %r: (' % s)
        for k in range(0, len(x), 112):
            w('        %r' % x[k:k + 112])
        w('    ),')
    w('}')
    w('NEW = %r' % (NEW_SLOTS,))
    w('SHARED = %r' % (tuple(SHOP) + ('engine', 'light_tint_rear'),))
    w('NEW_157 = %r' % (NEW_157,))
    w('NEW_160 = %r' % (NEW_160,))
    w('NOT_3D = %r' % (NOT_3D,))
    by_name = defaultdict(list)
    for wd, n in names.items():
        by_name[n].append(wd)
    w('NAMES = {')
    for n in sorted(by_name):
        x = _hexs(sorted(by_name[n]))
        if len(x) <= 96:
            w('    %r: %r,' % (n, x))
        else:
            w('    %r: (' % n)
            for k in range(0, len(x), 112):
                w('        %r' % x[k:k + 112])
            w('    ),')
    w('}')
    w('GROUPS = {')
    for g in sorted(groups):
        x = _hexs(groups[g])
        w('    %r: (' % g)
        for k in range(0, len(x), 112):
            w('        %r' % x[k:k + 112])
        w('    ),')
    w('}')
    w('')
    w('')
    w('@functools.lru_cache(maxsize=4096)')
    w('def words(x):')
    w('    """The words of a hex string of MODS or LOOSE; a MODS options string may end in |<list> references to LISTS (the')
    w('    shop\'s shared lists, written once), and then gives the union, sorted."""')
    w('    if \'|\' not in x:')
    w('        return tuple(int(x[k:k + 8], 16) for k in range(0, len(x), 8))')
    w('    own, *refs = x.split(\'|\')')
    w('    return tuple(sorted(set(words(own)).union(*(words(LISTS[r]) for r in refs))))')
    w('')
    w('')
    w('ITEM = {int(ITEMS[k:k + 8], 16): int(ITEMS[k + 8:k + 16], 16) for k in range(0, len(ITEMS), 16)}')
    w('LOOSE_SLOT = {wd: s for s, x in LOOSE.items() for wd in words(x)}')
    w('LABELS = dict(SLOTS)')
    w('NAME = {wd: n for n, x in NAMES.items() for wd in words(x)}')
    w('GROUP = {wd: g for g, x in GROUPS.items() for wd in words(x)}')
    w('')
    w('')
    w('def slots(mh):')
    w('    """{suffix: {"options": (word, ...), "stock": (word, ...), "nullable": bool}} of a model, in SLOTS order; {} for')
    w('    a model without mod slots."""')
    w('    m = MODS.get(mh) or {}')
    w('    return {s: {"options": words(m[s][0]), "stock": words(m[s][1]), "nullable": m[s][2]} for s, _ in SLOTS if s in m}')
    return '\n'.join(L) + '\n'


def check_rear_tint(library_path):
    """1.60.0 TAIL LIGHT TINT: the game's vehicle paint library (data.rpf@1c396010, SixNG's `meta` dump) must hold each
    REAR_TINT word as a part in the slot joaat('light_tint_rear') with no shop item (itemId 0), and no other word there."""
    inst = json.load(open(library_path, encoding='utf-8'))['instances']
    parts = {o['name'] & M32: o for o in inst.get('0caef606', ()) if isinstance(o.get('name'), int)}
    in_slot = {w for w, o in parts.items() if isinstance(o.get('slot'), int) and o['slot'] & M32 == REAR_SLOT}
    want = {J(n) for n, _ in REAR_TINT}
    if in_slot != want or any(parts[w].get('itemId', 0) for w in want):
        raise SystemExit('the library\'s rear light tint words are not REAR_TINT: %s' % sorted('%08x' % w for w in in_slot ^ want))
    return len(want)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 4:
        raise SystemExit(__doc__)
    for a in argv:
        if a.startswith('--library='):
            print('rear light tint words checked against the library:', check_rear_tint(a.split('=', 1)[1]))
    mods, items, loose, stats, names, groups, lists = build(*args)
    text = render(mods, items, loose, stats, names, groups, lists)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print(dict(stats), 'loose', {s: len(x) for s, x in loose.items()}, 'names', len(names), '%d bytes' % len(text))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
