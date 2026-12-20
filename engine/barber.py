# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Barber (Save Garage 1.55.0, Wardrobe and gear): Lucia's and Jason's hairstyle and hair colour, Jason's beard and
beard colour, and Lucia's brows and lashes, from what the game's barbers sell them and from their own story looks.
Experimental: not tested on a PS5.

WHAT THE GAME WRITES WHEN A CHARACTER BUYS A STYLE OR A COLOUR (39 distinct game-written saves on the development
machine, 7 Dec 2026; the one before-and-after pair is the owner's backups 20261124-052755, SARC0001 then SARC0003: Lucia
went from 'Straight Classic' e5b081a3 to 'Cecilia Chop' ae3555cf, and SARC0000 then SARC0001, where she changed style
and colour and Jason his style)
  1. the inventory (d3f59a5e): the character keeps exactly ONE main-list row at each barber slot, under the `wardrobe`
     container (hair style 68146fbf, hair colour c428c925; Jason also beard 1eeeb258, beard colour 104ddb0a and chest
     hair da736954). Buying another one takes the old row out and puts a row for the new item in, with a new GUID from
     the console's counter (the colour row Lucia kept stayed as it was, GUID and all). Quantities 1, EquippedFlags false.
  2. PlayerAppearance (9653b39d): the worn kit, {KitName, StateName BASE 44e21c90}, in her look records. The hair style
     and hair colour kits are the item ids themselves. The game changes the base look 3db5f65a at once (the old style
     kit out, the new one in after her colour kit) and her other look records (2750d0b2, 13cbed55, a714bf1a) the next
     time it writes them: SARC0004 and SARC0005 hold the new style in every record.
  Jason's beard and beard colour aren't worn as their item ids:
   * a beard row (e.g. 'Patchy Chevron & Goatee' b5a160bd) is worn as another kit (a2793f3a, beardgoatee_mr1_018 in GTA
     VI Explorer's ped outfit data, six.mics.dev). Known from game saves for six of the 42 beards the barber sells
     (BEARD_WORN); the other 36 aren't offered (their worn kit isn't known).
   * the barber sells 5 beard colours (the item ids in its pool, BEARD_COLOURS); a bought one is written as another item
     (the row and one kit, e.g. 'Intense Light Blonde' 30808f68 -> 458f434e) plus four colour kits of the same shade
     (BEARD_COLOUR_WORN, all five known from game saves). Some saves hold only the four.
  The default rows Jason starts with ('Shaped Stubble', 'Dark Chestnut Brown' 0f893530, 'Hairy Chest') have no kit:
  the story beard he wears is a story kit (1f9f4954 or 8580b9d6).

WHAT IT CHANGES ({'lucia': {'style', 'colour', 'brows', 'lashes'}, 'jason': {'style', 'colour', 'beard', 'beardColour'}},
each an 8-hex id, any of them left out)
  A barber item (the character's own pool, barberdata.py): the inventory row of its slot becomes the new item, with a
  new GUID in the console's pattern (items._console), in the old row's place (no row: one is added under the wardrobe,
  as items.py adds one); and in each of the character's look records that holds hair (the saved-outfit slots never),
  the kit of that kind gets the new KitName in place, its StateName kept (storyhair's PS5-tested swap). A record with a
  hairstyle and no kit of the kind gets one after its hair kits (a colour after the style, a beard and a beard colour's
  kits after the hair colour). A beard colour swaps its item kit and its four shade kits (or only the four, where the
  save holds only those).
  A story kit (storyhair.STYLES, JASON_STYLES, BEARDS, BROWS, LASHES, and Lucia's story colour b9691420): the kits
  only, as storyhair writes a story style: no row is added (no barber sells them, so no row is the game's way), and
  (1.60.0) a hairstyle of Lucia's takes her hairstyle row out (STORY STYLES AND THE HAIRSTYLE ROW below).
  Differences from the game, all three in the order of things: the new row keeps the old row's place among the
  wardrobe's rows (the game puts it last), a kit keeps its place in a record (the game moves it after the other hair
  kit), and every look record changes at once (the game changes the base look first). So this isn't byte for byte what
  the game writes, and every option is labelled not tested on a PS5.
  Checked before writing: every changed record parses to the old one with exactly the planned kits, the inventory to the
  old one with exactly the planned rows, every other section byte for byte, and reading the result back shows the new
  hair. The same edit again changes nothing.

REFUSED (FeatureError, nothing written)
  bad_request; not_offered (an id this version doesn't offer, or another character's: "That hairstyle is Jason's");
  barber_layout (the character's look entry can't be read, or every look with hair had to be skipped; detail as
  storyhair's REASONS); barber_no_hair (no look record of theirs holds hair, so there is nothing to put it on);
  barber_look_hair, barber_look_face (1.61.0: the hair is another character's look's, HAIR FROM A CHARACTER LOOK);
  several_rows (more than one inventory row at that slot, which
  only an edited save has: Tools & hair's Remove button clears them); items_layout, item_limit, guid_overflow;
  verify_failed. A single look that can't be read safely (an odd kit, two brows or lashes, a beard colour this version
  doesn't know) is skipped and listed, the others are changed.

TWO HAIR COLOURS OR TWO HAIRSTYLES IN ONE LOOK (1.58.0, Discord #support, 1.57.0 Windows: "save_barber_layout /
two_colours (record 3db5f65a)")
  No save on the development machine holds them (114 read on 11 Dec 2026, the community play-as saves among them),
  and Character looks doesn't put them there (the record's own hair kits come out before the character's go in;
  charlooks.reskin). Character glitches (from expcodes' fork) did (mmchar.py, which now replaces a colour): its 'add' put a kit
  into every look beside what was there, so a hair colour added that way gave every look two. Until 1.58.0 a hair colour picked here skipped each such look
  ("two_colours"), and with every look skipped the whole save failed (barber_layout). Now a hairstyle or hair colour
  picked for such a look leaves one: the first of them takes the new kit and the others come out (DOUBLED; the log's
  'merged' and read()'s 'doubled' name the looks and the kits, for Show details). A pick of another kind leaves them
  as they are.

A BEARD JASON CAN'T CHANGE IN THE GAME (1.58.0, olireed on Discord, PS5, 1.57.0: after adding a beard to Jason, the beard
  couldn't be changed in the game any more)
  What this module writes for a beard is the game's shape: one row at the facial hair slot (a barber beard: the row
  replaced in place) and one beard kit per look (a story beard: the kit only, the row as it was; the game's own saves
  have a barber row next to a story kit too, the default 'Shaped Stubble' row with the story stubble 1f9f4954 or
  8580b9d6). All of the beard kits offered are Hair & Face kits like the ones the game's barber writes (the wardrobe
  research package's kit table), and nothing found in the game data on this machine marks a story beard as one the barber can't replace, so
  a story beard isn't known to be a game rule that locks it. Two other ways to add a beard left a shape the game never
  writes, the likely cause (neither tested on a PS5):
   * a second row: a beard or beard colour added in Wardrobe and gear's Hair category or by item code went in beside his
     own row (two rows at a barber slot: the state players found sticks the barber, PS5-tested fix the Remove button).
     items.py now leaves such an add out (ONE BEARD ROW);
   * a second beard kit: Character glitches' 'add' put the beard beside the one each look holds, so the barber changes
     one and the other stays on. mmchar.py now replaces it (ONE BEARD), and a beard picked here leaves one in each look
     (DOUBLED has 'beard'; read()'s 'doubled' lists such looks; until 1.58.0 they were skipped, two_beard).
  read() names what is left of either in a save ('beardStuck': {'rows': {kind: rows}, 'looks': [records]}), and
  BEARD RESET puts it right.

BEARD RESET ({'jason': {'beardReset': true}}, with or without picks; experimental, not tested on a PS5)
  Each of Jason's looks that holds two or more beard kits keeps the first (the one it had before the other went in
  beside it) and the others come out, as DOUBLED takes them out; the facial hair, facial hair colour and chest hair
  slots keep one row each: the one his base look wears (a bought beard's worn kit, a beard colour's item kit), else the
  first in the inventory (the game's own: added rows are appended), and the others come out through items.remove (the
  Remove button's write, tested on a PS5 by players). Then a beard picked in the same edit goes on as above. Nothing
  else changes; a save with neither problem is left as it is.

STORY STYLES AND THE HAIRSTYLE ROW (1.60.0, hairfix; charlooks.py THE BARBER'S HAIRSTYLE ROW has the evidence)
  A player: Chapter 2 waves picked in Save Garage, then a save in the game, and Lucia's hair is back to a ponytail with
  her face full of piercings. Until 1.60.0 a story style left her hairstyle row as it was, so the save held a bought
  style in the inventory and another in her looks. No game-written save on hand has that: every one with a row wears
  its style, and every one with a story style (or another character's hair) has no row; one player's slots show the
  game taking the row out when the story gave her Chapter 2 waves. So a story or other characters' hairstyle picked
  for Lucia (here or in Story hairstyles, storyhair.py) also takes her one hairstyle row out (cut_style: items.py's
  Remove write and its checks), once every look with hair holds the style; the log says 'styleRow' 'out' and which
  item. The colour row stays (the working saves keep theirs). A row with rows under it is left; the log says so (and
  several rows, until 1.60.0: SEVERAL HAIRSTYLE ROWS below). Picking a barber style afterwards puts a row back, as
  buying one does. Not tested on a console yet. Jason's story styles keep his row (no save on hand shows what the game
  does there).

SEVERAL HAIRSTYLE ROWS (1.60.0, piercings; vitherenegade, Discord thread 1581357668646256793, about 1.59.x on a PS5:
  "full face piercings during NPC swaps as well as a ponytail", and the same "during hairstyle changes to Lucia in Save
  Garage"; the same player's earlier report was the piercings an older "Add everything" leaves, lookrepair.py SHOP
  PIERCINGS; no save of theirs is on hand)
  Until 1.60.0 a look with Hair and a story style left the hairstyle rows as they were when there was more than one
  (the log said so and pointed at the Remove button), so a save with an older "Add everything" (6 hairstyle rows in
  saves/SARC0000 (2)), or a second row the Wardrobe's Hair category added (items.py ONE HAIR ROW), kept rows naming
  hair she doesn't wear beside the look's hair: the shape the fix above takes out, left in exactly the saves most
  likely to show it. Every game-written save holds one row at most (items.py's 69-save count), so cut_style now takes
  them all out together (items.py's Remove write, one edit for every row, checked the same way), but the first row
  naming a hairstyle the look writes. The log names them ('styleItems' and a note). They have no copy to put back:
  Put back leaves them out, and the barber sells them again. A barber style picked with several rows is still refused
  (several_rows): which of them the game would keep isn't known. Over the 77 distinct saves on the development machine
  (12 Dec 2026, read only), a look with Hair, a Story hairstyle and a Barber story style now leave no row beside hair
  the barber doesn't sell in any of them; before, the one save with several rows kept all six each time.

OTHER CHARACTERS' HAIR (1.57.0, Discord: "is there a hash code for the long straight NPC hair to use on Lucia?")
  Lucia's hairstyles also list storyhair.NPC_STYLES, long straight hair other characters on her body wear (source
  'npc'), written as a story style is: the kit only, in each look with hair, her inventory left as it is. No player's
  save has held one, so like everything here they need the Experimental options switch; the page says so.

HAIR FROM A CHARACTER LOOK (1.61.0, GitHub #400: with Vicki's look on Lucia the hair colour was refused with "Play past
  the prologue, save, and try again")
  Character looks (charlooks.py) puts another character's hair kit in her looks (Vicki's bun 49ac91c5), and until
  1.61.0 the Barber knew no such kit as hair: every look read as holding none, so the whole Barber refused with
  barber_no_hair, whose words are about a save from before the prologue. Now a kit with the role 'hair' in the look
  data (charlooksdata.ROLES, charlooksnpc.ROLES: LOOK_HAIR) is a hairstyle here too:
   * a hair colour goes on as on any look when the look holds a hair colour kit the Barber writes: the working Vicki,
     Mandy, Sexyy Red and Valentina saves (charlooks.py WHAT A WORKING SAVE HOLDS, PS5 and Xbox) hold the look's hair
     with the barber's Light Blonde 18661102, and the pick swaps that kit for the new one in place, the shape those
     saves already have, with the colour row as for any colour;
   * a look whose hair holds no such kit (most looks made from the game's data: their hair colour is the character's
     own colour kits, which no barber sells) is skipped for a colour, because which colour the game would wear with a
     barber colour beside them isn't known (the outfit she wears, 9d26590d, holds the look's hair and no colour in
     the working saves: it is skipped too and keeps that shape); with every look skipped the pick is refused as
     barber_look_hair, whose
     words say why (put the character's own look back, or pick a Barber hairstyle first). read()'s 'lookHair' says
     so ahead ({'recolour': false}), and the page says it in the colour section;
   * a hairstyle replaces the look's hair kit in place, as it replaces any style; a colour picked with it then goes on
     as on a barber style;
   * a character whose looks hold another character's face and no hair the Barber knows is barber_look_face, not
     barber_no_hair (whose words are about a save from before the prologue).
  Not tested on a PS5, like the rest here.
  1.62.0 (vickihair-162; charlooks.py VICKI'S HAIR COLOUR: "her hair ... just stays black"): the render-cache entry of
  Vicki's bun held the hair data's fixed tint (0), so the colour this swapped in never showed. Character looks now
  writes that entry with 255; a hair colour picked here for a character whose cache still holds the old entry (a look
  written before 1.62.0, the working Vicki save itself) gives it 255 too (charlooks.hair_tints: those three numbers of
  that entry, nothing else in the cache), and the log lists it ('hairTint'). Not tested on a console yet.
"""
import copy
import json
import re

import barberdata as BD
import charlooksdata as CLD
import charlooksnpc as CLN
import featurelib as fl
import guns
import hairdata
import items
import money
import outfitdata as D
import player as P
import storyhair as SH

FEATURE = 'barber'
LOOKS, K_OUTFITS, K_SAVED, K_KITS, K_KIT, K_STATE = P.LOOKS, P.K_OUTFITS, P.K_SAVED, P.K_KITS, P.K_KIT, P.K_KIT_STATE
BASE = P.KIT_BASE
BASE_RECORD = 0x3db5f65a
OUTFIT_SLOTS = frozenset(int(x, 16) for x in D.OUTFIT_SLOTS)
WHO = ('lucia', 'jason')
KINDS = {'lucia': ('style', 'colour', 'brows', 'lashes'), 'jason': ('style', 'colour', 'beard', 'beardColour')}
SLOT = {'style': 0x68146fbf, 'colour': 0xc428c925, 'beard': 0x1eeeb258, 'beardColour': 0x104ddb0a}
LABEL = {'style': 'Hairstyle', 'colour': 'Hair colour', 'beard': 'Beard', 'beardColour': 'Beard colour',
         'brows': 'Brows', 'lashes': 'Lashes'}
PLURAL = {'style': 'hairstyles', 'colour': 'hair colours', 'beard': 'beards'}
CHEST_SLOT = 0xda736954                                         # Jason's chest hair row (no look kit, never changed here)
RESET_SLOTS = (('beard', SLOT['beard']), ('beardColour', SLOT['beardColour']), ('chest', CHEST_SLOT))
STORY_COLOUR = SH.STORY_COLOUR

# A bought beard -> the kit the game wears for it (game-written saves: b5a160bd in saves/SARC0000 and robinguy-fixed;
# df1c327e in DECRYPTED.zip and saves/SARC0001; 8b570c29 in the PPSA29660 zip SARC0014 and 20261206-175125 SARC0001;
# d1259691 in 20261206-175125 SARC0000/2/3; 96d6a1f0 in the two dec saves of the 1.48.0 hair test; 43987b75 in
# "test vicos"). The worn kits are beard models in GTA VI Explorer's ped outfit data (six.mics.dev).
BEARD_WORN = {'b5a160bd': 'a2793f3a', 'df1c327e': '7b5b5658', '8b570c29': 'd4d4a60c', 'd1259691': 'bd527351',
              '96d6a1f0': '6527af78', '43987b75': '6ce0ddaa'}
# A bought beard colour (the barber pool's id) -> (the item the game writes as the row and the kit, its four shade kits
# in the order the game writes them). Each set is the one game-written saves hold with that row.
BEARD_COLOUR_WORN = {
    '0a583c2e': ('7e926c2d', ('30979494', 'fe27ba29', '5ac72b90', 'cc90b7fd')),     # Light Brown (PPSA29660 zip)
    '0f893530': ('83aa2aea', ('1ca0b427', '95d358b0', 'd78b3d56', 'aa2d3930')),     # Dark Chestnut Brown (saves/SARC0000)
    '30808f68': ('458f434e', ('7f232e65', '5c4b22e5', '89976e69', '8d129233')),     # Intense Light Blonde (robinguy-fixed)
    '4c110104': ('922b201d', ('4f935c6b', 'ef637836', '515bc092', '3821c17d')),     # Intense Jet Black (dec.zip)
    'ff32a24a': ('60f85e8e', ('55df024b', '10a378ae', '17ac4f72', '11ab0a19'))}     # Blonde Ash (dec-edited (1) zip)
# Every beard kit Jason may wear: the story ones, the worn ones above, and GTA VI Explorer's mr1 beard kits (six.mics.dev)
EXPLORER_BEARDS = frozenset(int(x, 16) for x in """
    006072ef 03f525d9 04575e64 04837a05 06633054 0721e081 0ac765dd 0ca83c85 0d89aa50 0e44a60a 1071ee71 119d2204
    121e4c56 1283fab9 1adac792 1f3d58e4 1f9f4954 282cf3df 29cc4614 350d3a44 36e0cee5 3abdf0e7 3b5f82c5 3da96383
    42597cf3 505e2cdc 5397e557 545616ca 54c2f03c 5feee44b 61eede34 63c9746f 6527af78 6ce0ddaa 71fbad18 77eba192
    7c1cedde 8196da4d 860f28c2 890c09a6 89c1f325 8b391746 8c39328b 9690ea0f 97901d39 98b6310a 9aa1c6e6 9ce0fb76
    9d63a2c2 a2793f3a a48ea7d8 a5d7a767 a82b6467 a9fd96f8 aa650a4e ad47cbfb aea95cf0 bb2786a7 bd527351 bfa22839
    c768ba2d c845a4df ca49803a ce2f0e77 d151e3d2 d4d4a60c d504f07a dd236196 e2732b43 e7500cbd ec5416fc ec60a18c
    f201ec08 f3b1c4c8 f3f5a5a6 f5c74a48 f62e4ddb f6da3b55 f79c3c72 f7ca2b30 f9130397 f96ef537 ff9e767f""".split())


def _i(x):
    return int(x, 16)


BEARD_KITS = (EXPLORER_BEARDS | {_i(i) for i, _, _, _ in SH.BEARDS} | {_i(k) for k in BEARD_WORN.values()}
              | {_i(i) for i in BD.ALL_BEARDS})
BC_ITEMS = {_i(w): tuple(_i(x) for x in subs) for w, subs in BEARD_COLOUR_WORN.values()}
BC_SUBS = {_i(s): _i(w) for w, subs in BEARD_COLOUR_WORN.values() for s in subs}
BROW_IDS = {_i(i) for i, _, _, _ in SH.BROWS}
LASH_IDS = {_i(i) for i, _, _, _ in SH.LASHES}
ALL_STYLES = {_i(i) for i in BD.ALL_STYLES}
ALL_COLOURS = {_i(i) for i in BD.ALL_COLOURS}
# 1.61.0 (GitHub #400, HAIR FROM A CHARACTER LOOK): the hair kits Character looks puts on (Vicki's bun 49ac91c5 among
# them), never a kit storyhair rules out as hair
LOOK_HAIR = frozenset(h for h in ({_i(k) for k, r in CLD.ROLES.items() if r == 'hair'}
                                  | {_i(k) for k in CLN.ROLES.get('hair', '').split()})
                      if not SH._never_hair(h, SH.STYLE_SLOT))
# another character's face (Character looks): a look with one and no hair known here is barber_look_face, not no_hair
_HEADS = {k for k, r in CLD.ROLES.items() if r == 'head'} | set(CLN.ROLES.get('head', '').split())
LOOK_HEADS = {w: frozenset(_i(k) for k in _HEADS if k not in CLD.OWN[w]) for w in ('lucia', 'jason')}


def _look_hair(h):
    """Whether a style kit is a Character looks hair kit the Barber doesn't otherwise know (no barber, story or game
    hairstyle)."""
    return h in LOOK_HAIR and not (SH.is_style(h) or h in ALL_STYLES)
NAMES = {**BD.NAMES, **{i: n for i, n, _, _ in SH.STYLES + SH.JASON_STYLES + SH.BEARDS + SH.BROWS + SH.LASHES + SH.NPC_STYLES},
         '%08x' % STORY_COLOUR: 'Story dark'}
for _shop, (_worn, _) in BEARD_COLOUR_WORN.items():                # the worn beard colour reads as the barber's name
    NAMES[_worn] = BD.NAMES.get(_shop, NAMES.get(_worn))
for _shop, _worn in BEARD_WORN.items():
    NAMES[_worn] = BD.NAMES.get(_shop, NAMES.get(_worn))


def name(h):
    """A kit or item's readable name: the game's (barberdata), a story kit's own, else hairdata's, else None."""
    x = h if isinstance(h, str) else '%08x' % h
    return NAMES.get(x) or hairdata.NAMES.get(x)


# ---------------------------------------------------------------- what is on offer
def _offer():
    """{who: {kind: [{'id', 'name', 'source': 'barber'|'story'|'npc', 'row', 'model', 'wears'}]}}: a barber item first in
    the catalogue's order, then the story kits, then (Lucia's styles, 1.57.0) other characters' hair with 'worn', who wears
    it in the game. 'wears' is the kit written into the looks, 'model' the id of its 3D model."""
    out = {}
    for who in WHO:
        o = {k: [] for k in KINDS[who]}
        for i, n in BD.STYLES[who]:
            o['style'].append({'id': i, 'name': n, 'source': 'barber', 'row': True, 'model': i, 'wears': i})
        story = SH.STYLES if who == 'lucia' else SH.JASON_STYLES
        have = {x['id'] for x in o['style']}
        for i, n, _, tested in story:
            if i not in have:
                o['style'].append({'id': i, 'name': n, 'source': 'story', 'row': False, 'model': i, 'wears': i, 'tested': tested})
        if who == 'lucia':                                # 1.57.0: other characters' long straight hair (OTHER CHARACTERS' HAIR)
            for i, n, m, worn in SH.NPC_STYLES:
                if i not in have:
                    o['style'].append({'id': i, 'name': n, 'source': 'npc', 'row': False, 'model': i, 'wears': i,
                                       'tested': False, 'worn': list(worn), 'drawable': m})
        for i, n in BD.COLOURS[who]:
            o['colour'].append({'id': i, 'name': n, 'source': 'barber', 'row': True, 'model': None, 'wears': i})
        if who == 'lucia':
            o['colour'].append({'id': '%08x' % STORY_COLOUR, 'name': 'Story dark', 'source': 'story', 'row': False, 'model': None,
                                'wears': '%08x' % STORY_COLOUR, 'tested': True})
            for kind, rows in (('brows', SH.BROWS), ('lashes', SH.LASHES)):
                o[kind] = [{'id': i, 'name': n, 'source': 'story', 'row': False, 'model': i, 'wears': i} for i, n, _, _ in rows]
        else:
            for i, n in BD.BEARDS:
                if i in BEARD_WORN:
                    o['beard'].append({'id': i, 'name': n, 'source': 'barber', 'row': True, 'model': i, 'wears': BEARD_WORN[i]})
            for i, n, _, _ in SH.BEARDS:
                o['beard'].append({'id': i, 'name': n, 'source': 'story', 'row': False, 'model': i, 'wears': i})
            for i, n in BD.BEARD_COLOURS:
                w, subs = BEARD_COLOUR_WORN[i]
                o['beardColour'].append({'id': i, 'name': n, 'source': 'barber', 'row': True, 'model': None, 'wears': w,
                                         'rowItem': w, 'shades': list(subs)})
        out[who] = o
    return out


OFFER = _offer()
BY_ID = {who: {k: {x['id']: x for x in v} for k, v in o.items()} for who, o in OFFER.items()}


# ---------------------------------------------------------------- swatches (display only)
# The game's colours carry no RGB the files say plainly (the hair shader's tint isn't linked to the colour item), so the
# swatch is an approximate colour from the shade's family in the game's wardrobe text table (hairdata.NAMES: 'Brown Dark
# 000', 'Blonde Balayage 001'); a colour with highlights, a balayage, an ombre or two named colours gets a second tone.
TONES = {'Black Jet': ('1c1714', None), 'Black Ombre': ('1a1512', 'd8bf8c'), 'Blonde Ash': ('b7a687', None),
         'Blonde Balayage': ('6b4f36', 'dcc293'), 'Blonde Bleach': ('e6d8b8', None), 'Blonde Copper': ('c88a54', None),
         'Blonde Dark': ('8d6b44', None), 'Blonde Light': ('d6bd8a', None), 'Blonde Ombre': ('d6bd8a', 'e2a2b6'),
         'Blonde Peach': ('e7b79c', None), 'Blue': ('6f9bd6', None), 'Brown Ash': ('5a4a3e', None),
         'Brown Balayage': ('3b2a1e', '9a7650'), 'Brown Copper': ('7d3f22', None), 'Brown Dark': ('3a2a20', None),
         'Brown Highlights': ('3e2b20', '8c6642'), 'Brown Light': ('6b4a33', None), 'Green': ('5fae6a', None),
         'Lilac': ('b49bd6', None), 'Magenta': ('171214', 'c2307a'), 'Orange': ('c8703f', None),
         'Pastel Blue': ('c9d3dc', '9fb9d8'), 'Pink': ('e06a9c', None), 'Platinum': ('e8e3d8', None),
         'Platinum Rose': ('e5c8c4', None), 'Platinum Warm': ('e7dbc2', None), 'Red': ('a42c22', None),
         'Rose': ('d8a08a', None), 'Yellow': ('d6b25a', None)}
NAME_TONES = {'Black-Blonde': ('1a1512', 'd8bf8c'), 'Blonde-Brown': ('d6bd8a', '6b4a33'), 'Brown-Blonde': ('6b4a33', 'd6bd8a'),
              'Platinum-Brown': ('e8e3d8', '4a3426'), 'Pink-Blonde': ('e2a2b6', 'd6bd8a'), 'Dark Blonde-Brown': ('8d6b44', '3a2a20'),
              'Dusty Pink & Brown': ('c88f99', '5a3e30'), 'Magenta & Black': ('c2307a', '171214'),
              'Brown with Blonde Highlights': ('5a3e2a', 'd6bd8a'), 'Dark Blonde Ombré': ('8d6b44', 'd6bd8a')}


def swatch(h):
    """('#rrggbb', '#rrggbb' or None) for a hair or beard colour, approximate; None when nothing says its shade."""
    x = h if isinstance(h, str) else '%08x' % h
    shop = next((s for s, (w, _) in BEARD_COLOUR_WORN.items() if w == x), None)
    gname = BD.NAMES.get(x) or ''
    label = hairdata.NAMES.get(x) or (hairdata.NAMES.get(BEARD_COLOUR_WORN[x][0]) if x in BEARD_COLOUR_WORN else None) \
        or (hairdata.NAMES.get(BEARD_COLOUR_WORN[shop][0]) if shop else None)
    if x == '%08x' % STORY_COLOUR:
        return '#2a1d16', None
    for k, (a, b) in NAME_TONES.items():
        if gname.startswith(k) or gname == k:
            return '#' + a, '#' + b
    if label:
        fam = re.sub(r' \d{3}$', '', label)
        if fam in TONES:
            a, b = TONES[fam]
            return '#' + a, ('#' + b) if b else None
    return None


# ---------------------------------------------------------------- the looks
KIT = SH.KIT
TOKEN_AT = SH.TOKEN_AT
# 1.58.0 (Discord #support, 1.57.0 Windows: "save_barber_layout / two_colours (record 3db5f65a)"): the kinds a look may
# hold twice after another edit (Character glitches (from expcodes' fork) adds a kit to every look beside the one there; a play-as
# save made by hand may too). The game wears one, and which one isn't known; a pick of that kind leaves one, the new one.
DOUBLED = ('style', 'colour', 'beard')            # 1.58.0: a beard too (ONE BEARD AGAIN in the docstring)


def _bad(reason):
    return fl.FeatureError('barber_layout', reason)


def _entry(t, who):
    """The character's PlayerSavedOutfits entry: (members, its records' element spans), or hair_layout."""
    try:
        s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_OUTFITS)
        entries = fl.elements(t, s)
    except (fl.FeatureError, ValueError, IndexError, KeyError, TypeError) as e:
        raise _bad('entry_missing') from e
    mine = []
    for a, _ in entries:
        if t[a] != ord('{'):
            continue
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        if '$key' in m and t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
            mine.append(m)
    if not mine:
        raise _bad('entry_missing')
    if len(mine) > 1:
        raise _bad('entry_twice')
    if K_SAVED not in mine[0] or t[mine[0][K_SAVED][0]] != ord('['):
        raise _bad('records_layout')
    return mine[0], fl.elements(t, mine[0][K_SAVED][0])


def _kind(who, h):
    """What a look kit of this character is to the Barber: 'style', 'colour', 'beard', 'beardColour' (an item kit),
    'shade' (one of a beard colour's four), 'brows', 'lashes', 'otherColour' (a hair-colour-like kit of Jason's that is
    no known beard colour: a look holding one is skipped for a beard colour), or None."""
    if who == 'jason':
        if h in BC_ITEMS:
            return 'beardColour'
        if h in BC_SUBS:
            return 'shade'
        if h in BEARD_KITS:
            return 'beard'
    else:
        if h in BROW_IDS:
            return 'brows'
        if h in LASH_IDS:
            return 'lashes'
    if SH.is_style(h) or h in ALL_STYLES or h in LOOK_HAIR:      # 1.61.0: a Character looks hair kit too
        return 'style'
    if h in ALL_COLOURS or h == STORY_COLOUR or (who == 'lucia' and SH.is_colour(h)):
        return 'colour'
    if who == 'jason' and (h in hairdata.COLOURS or '%08x' % h in BD.ALL_BEARD_COLOURS):
        return 'otherColour'
    return None


def _records(t, who):
    """[{'slot', 'at': (start, end) of IncludedKits, 'kits': [(kit, state, (start, end), digits) or None], 'by': {kind:
    [index]}, 'odd': reason or None}] of the character's look records (saved outfits left out), in the save's order."""
    _, recs = _entry(t, who)
    out = []
    for ra, _ in recs:
        if t[ra] != ord('{'):
            out.append({'slot': None, 'odd': 'record_layout', 'kits': [], 'by': {}, 'at': None})
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        key = re.fullmatch(rb'"0x([0-9a-f]{8})"', t[slice(*rm.get('$key', (0, 0)))])
        if not key:
            out.append({'slot': None, 'odd': 'record_layout', 'kits': [], 'by': {}, 'at': None})
            continue
        slot = int(key.group(1), 16)
        if slot in OUTFIT_SLOTS:
            continue
        if K_KITS not in rm or t[rm[K_KITS][0]] != ord('['):
            out.append({'slot': slot, 'odd': 'record_layout', 'kits': [], 'by': {}, 'at': None})
            continue
        kits, by, odd = [], {}, None
        for n, (ka, kz) in enumerate(fl.elements(t, rm[K_KITS][0])):
            k = KIT.fullmatch(t[ka:kz])
            if not k:
                kits.append(None)
                odd = odd or 'kit_layout'
                continue
            h, st = int(k.group(1), 16), int(k.group(2), 16)
            kits.append((h, st, (ka, kz), ka + TOKEN_AT))
            kd = _kind(who, h)
            if kd:
                by.setdefault(kd, []).append(n)
            elif h in LOOK_HEADS[who]:                      # 1.61.0: another character's face (Character looks)
                by.setdefault('lookHead', []).append(n)
        out.append({'slot': slot, 'odd': odd, 'kits': kits, 'by': by, 'at': rm[K_KITS]})
    return out


def _has_hair(r):
    return bool(r['by'].get('style'))


def _look_hair_only(r):
    """1.61.0 (HAIR FROM A CHARACTER LOOK): whether a look's hair is a Character looks hair kit with no hair colour kit
    the Barber writes, so a hair colour can't go on safely."""
    st = [r['kits'][i][0] for i in r['by'].get('style') or [] if r['kits'][i]]
    return bool(st) and all(_look_hair(h) for h in st) and not r['by'].get('colour')


def _look_hair_error(who, recs, code='barber_look_hair'):
    sl = next((r['slot'] for r in recs if r['slot'] is not None and (_has_hair(r) or r['by'].get('lookHead'))), None)
    return fl.FeatureError(code, "%s's hair comes with another character's look (record %s)"
                           % (P.NAME[who], '%08x' % sl if sl is not None else '?'))


def _current(recs, kind):
    """The kit of a kind the base look holds, else the first record's that holds one, else None."""
    for r in sorted(recs, key=lambda r: r['slot'] != BASE_RECORD):
        ix = r['by'].get(kind) or []
        if ix and r['kits'][ix[0]]:
            return r['kits'][ix[0]][0]
    return None


# ---------------------------------------------------------------- the inventory
def _rows(st, slot):
    """The character's main-list rows at a barber slot under the wardrobe."""
    return [r for r in st.view['rows'] if r['slot'] == slot and r['list'] == 1 and r['parent_guid'] == st.wardrobe]


def _state(invs, who):
    try:
        st = items._State(invs[guns.NTH[who]], who)
    except (fl.FeatureError, IndexError, KeyError, TypeError) as e:
        raise fl.FeatureError('items_layout', "%s's inventory can't be read (%s)" % (P.NAME[who], e)) from e
    if st.wardrobe is None:
        raise fl.FeatureError('items_layout', "%s's wardrobe container isn't in the inventory" % P.NAME[who])
    return st


# ---------------------------------------------------------------- read
def read(b):
    """{'characters': [{'key', 'name', 'current': {kind: {'id', 'name'}}, 'rows': {kind: [ids]}, 'records', 'skipped',
    'problem', 'detail'}], 'offer': {who: {kind: [...]}}, 'risk'}. Read only."""
    s = fl.Save(b)
    out = {'feature': FEATURE, 'characters': [], 'offer': OFFER, 'risk': 'experimental',
           'swatches': {x['id']: swatch(x['id']) for o in OFFER.values() for k in ('colour', 'beardColour') for x in o.get(k, [])},
           'beardsSold': len(BD.BEARDS), 'beardsOffered': sum(1 for i, _ in BD.BEARDS if i in BEARD_WORN)}
    try:
        lt = s.text(LOOKS)
    except (KeyError, ValueError, money.SaveError) as e:
        lt = None
        err = e
    try:
        _, invs = guns._inventories(s.text(money.SEC_INV))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        invs = None
    for who in WHO:
        c = {'key': who, 'name': P.NAME[who], 'current': {}, 'rows': {}, 'records': 0, 'skipped': [], 'doubled': [],
             'problem': None, 'detail': None}
        out['characters'].append(c)
        if lt is None:
            c['problem'], c['detail'] = 'barber_layout', repr(err)[:120]
            continue
        try:
            recs = _records(lt, who)
        except fl.FeatureError as e:
            c['problem'], c['detail'] = str(e), getattr(e, 'detail', None)
            continue
        hair = [r for r in recs if _has_hair(r) and not r['odd']]
        c['records'] = len(hair)
        c['skipped'] = [{'record': '%08x' % r['slot'] if r['slot'] is not None else None, 'reason': r['odd']} for r in recs if r['odd']]
        # 1.58.0: looks holding two hairstyles or two hair colours (DOUBLED): a pick of that kind leaves one
        c['doubled'] = [{'record': '%08x' % r['slot'], 'kind': k, 'kits': ['%08x' % r['kits'][i][0] for i in r['by'][k]]}
                        for r in hair for k in DOUBLED if len(r['by'].get(k) or []) > 1]
        for kind in KINDS[who]:
            h = _current(hair, 'beardColour' if kind == 'beardColour' else kind)
            if kind == 'beardColour' and h is None:
                sub = _current(hair, 'shade')
                h = BC_SUBS.get(sub) if sub is not None else None
            if h is not None:
                c['current'][kind] = {'id': '%08x' % h, 'name': name(h)}
        # 1.61.0 (HAIR FROM A CHARACTER LOOK): another character's hair, and whether a hair colour can go on it
        look = [r for r in hair if any(_look_hair(r['kits'][i][0]) for i in r['by'].get('style') or [] if r['kits'][i])]
        if look:
            # the outfit she wears holds the look's hair without a colour in the working saves: it is skipped, the
            # looks that hold the colour change
            c['lookHair'] = {'recolour': any(not _look_hair_only(r) for r in hair)}
            if 'style' in c['current'] and _look_hair(_i(c['current']['style']['id'])):
                c['current']['style']['look'] = True
        if not hair:
            c['problem'] = ('barber_look_face' if any(r['by'].get('lookHead') for r in recs if not r['odd'])
                            else 'barber_no_hair')
        if invs is not None:
            try:
                st = _state(invs, who)
                for kind in KINDS[who]:
                    if kind in SLOT:
                        c['rows'][kind] = ['%08x' % r['item'] for r in _rows(st, SLOT[kind])]
                if who == 'jason':
                    c['rows']['chest'] = ['%08x' % r['item'] for r in _rows(st, CHEST_SLOT)]
                n = piercing_rows(st)                  # 1.60.0 (piercings): the page warns past PIERCINGS_MAX
                if n:
                    c['piercingRows'] = n
            except fl.FeatureError as e:
                c['rowsProblem'] = str(e)
        if who == 'jason':                             # 1.58.0: what keeps the game's barber from changing his beard
            rows = {k: len(c['rows'].get(k) or []) for k, _ in RESET_SLOTS if len(c['rows'].get(k) or []) > 1}
            looks = [x['record'] for x in c['doubled'] if x['kind'] == 'beard']
            c['beardStuck'] = {'rows': rows, 'looks': looks} if rows or looks else None
    return out


# 1.60.0 (piercings; vitherenegade, Discord thread 1581357668646256793: full face piercings on Lucia after NPC swaps and
# hairstyle changes): the face piercings the shop sells are main-list rows of hers (lookrepair.py SHOP PIERCINGS). The
# game-written saves on hand hold 0 to 5; an older "Add everything", or the Piercings category's Add all, put all 28 in,
# and every save with stray face piercings in her looks holds all 28. Players see them come on with a hair change, so
# the Barber and the look parts (while Hair is ticked) say how many she owns past this many and point to the Remove
# button.
PIERCINGS_MAX = 5


def piercing_rows(st):
    """How many of the catalogue's face piercings (main-list rows under the wardrobe, items.py's Remove takes them) an
    inventory state (_state) holds."""
    return sum(1 for r in st.view['rows'] if r['list'] == 1 and r['parent_guid'] == st.wardrobe
               and (items.ITEMS.get(r['item']) or {}).get('k') == 'piercing')


# ---------------------------------------------------------------- the request
def _norm(edit):
    """[(who, kind, offer entry)] from {who: {kind: id}}; bad_request or not_offered."""
    if not isinstance(edit, dict):
        raise fl.FeatureError('bad_request')
    out = []
    for who, v in edit.items():
        if who not in WHO or not isinstance(v, dict):
            raise fl.FeatureError('bad_request')
        for kind, x in v.items():
            if kind not in KINDS[who]:
                if kind in LABEL:
                    raise fl.FeatureError('not_offered', "%s isn't something the Barber changes for %s" % (LABEL[kind], P.NAME[who]))
                raise fl.FeatureError('bad_request')
            if x is None:
                continue
            g = re.fullmatch(r'(?:0x)?([0-9a-fA-F]{8})', x) if isinstance(x, str) else None
            if not g:
                raise fl.FeatureError('bad_request')
            h = g.group(1).lower()
            o = BY_ID[who][kind].get(h)
            if o is None:
                other = next((w for w in WHO if w != who and h in BY_ID[w].get(kind, {})), None)
                if other:
                    raise fl.FeatureError('not_offered', "That %s is %s's: the barber sells it to %s, not %s"
                                          % (LABEL[kind].lower(), P.NAME[other], P.NAME[other], P.NAME[who]))
                if kind == 'beard' and h in dict(BD.BEARDS):
                    raise fl.FeatureError('not_offered', "The look piece the game wears for this beard isn't known yet, so it isn't offered")
                raise fl.FeatureError('not_offered', "%s %s isn't one this version offers for %s" % (LABEL[kind], h, P.NAME[who]))
            out.append((who, kind, o))
    return out


# ---------------------------------------------------------------- planning the looks
def _kit_token(h, state=BASE):
    return b'{"%s":{"$data":"0x%08x"},"%s":{"$data":"0x%08x"}}' % (K_KIT.encode(), h, K_STATE.encode(), state)


def _plan_record(who, r, picks):
    """(swaps [(digits offset, old, new)], inserts [(after kit index, [kits])], drops [kit index], expected kit list
    [(kit, state)]) for one record, or raises a reason string (the record is skipped) via ValueError. A hairstyle or hair
    colour picked for a record that holds two of that kind (DOUBLED) becomes one: the first of them takes the new kit,
    the others come out."""
    kits = [(k[0], k[1]) for k in r['kits']]
    swaps, inserts, drops = [], [], []
    by = r['by']
    exp = list(kits)
    after_hair = max((by.get(k) or [-1])[-1] for k in ('style', 'colour'))
    for kind, o in picks:
        new = _i(o['wears'])
        if kind == 'beardColour':
            if by.get('otherColour'):
                raise ValueError('beard_colour_unknown')
            item_ix, shade_ix = by.get('beardColour') or [], by.get('shade') or []
            if len(item_ix) > 1:
                raise ValueError('two_beardColours')
            shades = tuple(_i(x) for x in o['shades'])
            if shade_ix:
                olds = [kits[i][0] for i in shade_ix]
                if len(shade_ix) != 4 or len({BC_SUBS[h] for h in olds}) != 1 or tuple(olds) != BC_ITEMS[BC_SUBS[olds[0]]]:
                    raise ValueError('beard_colour_unknown')
                for i, h in zip(shade_ix, shades):
                    if kits[i][0] != h:
                        swaps.append((r['kits'][i][3], kits[i][0], h))
                        exp[i] = (h, kits[i][1])
            if item_ix:
                i = item_ix[0]
                if kits[i][0] != new:
                    swaps.append((r['kits'][i][3], kits[i][0], new))
                    exp[i] = (new, kits[i][1])
            if not item_ix and not shade_ix:
                anchor = max(after_hair, (by.get('beard') or [-1])[-1])
                inserts.append((anchor, [new] + list(shades)))
            continue
        ix = by.get(kind) or []
        if len(ix) > 1 and kind not in DOUBLED:
            raise ValueError('two_' + kind)
        if ix:
            i = ix[0]
            if kits[i][0] != new:
                swaps.append((r['kits'][i][3], kits[i][0], new))
                exp[i] = (new, kits[i][1])
            drops += ix[1:]                                # 1.58.0: two colours (or styles) in one look: one is left
        elif kind == 'colour' and _look_hair_only(r) and not any(k == 'style' for k, _ in picks):
            raise ValueError('look_hair')                  # 1.61.0: a look's own hair colour; HAIR FROM A CHARACTER LOOK
        elif kind in ('colour', 'beard'):
            anchor = (by.get('style') or [-1])[-1] if kind == 'colour' else after_hair
            inserts.append((anchor, [new]))
        # a record without brows or lashes, or (for a style) without hair, is left as it is
    # the expected list: each kit, the kits inserted after it, less the kits dropped
    after = {}
    for anchor, new in inserts:
        after.setdefault(anchor, []).extend((h, BASE) for h in new)
    out = list(after.get(-1, []))
    for i, k in enumerate(exp):
        if i not in drops:
            out.append(k)
        out += after.get(i, [])
    return swaps, inserts, sorted(drops), out


def _plan_looks(t, who, picks):
    """{'swaps', 'inserts', 'expected': {slot: kits}, 'skipped', 'changed'} for one character, or no_hair."""
    recs = _records(t, who)
    hair = [r for r in recs if _has_hair(r)]
    if not hair:
        if any(r['by'].get('lookHead') for r in recs if not r['odd']):
            raise _look_hair_error(who, recs, 'barber_look_face')   # 1.61.0: another character's look, not a save before the prologue
        odd = next((r for r in recs if r['odd']), None)
        raise fl.FeatureError('barber_no_hair', '%s (record %s)' % (odd['odd'], '%08x' % odd['slot'] if odd['slot'] is not None else '?') if odd else None)
    plan = {'swaps': [], 'inserts': [], 'drops': [], 'expected': {}, 'skipped': [], 'changed': [], 'merged': [],
            'records': len(hair)}
    for r in recs:
        if r['odd']:
            if _has_hair(r):
                plan['skipped'].append((r['slot'], r['odd']))
            continue
        if not _has_hair(r):
            continue
        mine = [(k, o) for k, o in picks if k in ('style', 'colour', 'beard', 'beardColour') or r['by'].get(k)]
        try:
            for kind in ('style', 'colour', 'beard', 'brows', 'lashes'):
                if len(r['by'].get(kind) or []) > 1 and any(k == kind for k, _ in mine) and kind not in DOUBLED:
                    raise ValueError('two_' + kind + ('s' if not kind.endswith('s') else ''))
            swaps, inserts, drops, exp = _plan_record(who, r, mine)
        except ValueError as e:
            plan['skipped'].append((r['slot'], str(e)))
            continue
        if swaps or inserts or drops:
            if any(a < 0 for a, _ in inserts):              # a hair look always has a kit to go after; never expected
                plan['skipped'].append((r['slot'], 'record_layout'))
                continue
            plan['swaps'] += swaps
            plan['inserts'] += [(r['kits'][a][2][1], new) for a, new in inserts]
            # a kit taken out goes with the comma before it (never the first kit: the first of a kind stays)
            plan['drops'] += [(r['kits'][i - 1][2][1], r['kits'][i][2][1]) for i in drops]
            for kind in DOUBLED:
                ix = r['by'].get(kind) or []
                if len(ix) > 1 and any(i in drops for i in ix):
                    plan['merged'].append((r['slot'], kind, [r['kits'][i][0] for i in ix]))
            plan['expected'][r['slot']] = exp
            plan['changed'].append(r['slot'])
    if not plan['changed'] and plan['skipped'] and len(plan['skipped']) == len(hair):
        sl, why = plan['skipped'][0]                   # every look with hair skipped: nothing can be changed safely
        if any(w == 'look_hair' for _, w in plan['skipped']):
            raise _look_hair_error(who, [r for r in hair if r['slot'] == sl] or hair)
        raise fl.FeatureError('barber_layout', '%s (record %s)' % (why, '%08x' % sl if sl is not None else '?'))
    return plan


def _write_looks(t, plans):
    """Apply every character's swaps (8-digit tokens) and inserts (',{kit}' after a kit), from the end of the section
    back so every offset found stays put."""
    ops = []
    for p in plans.values():
        for at, old, new in p['swaps']:
            ops.append((at, 'swap', old, new))
        for at, new in p['inserts']:
            ops.append((at, 'insert', new, None))
        for at, end in p.get('drops', []):
            ops.append((at, 'drop', end, None))
    t = bytearray(t)
    # from the end back; at the same offset a drop (which starts there) goes before an insert (which goes there)
    for at, op, a, z in sorted(ops, key=lambda x: (-x[0], x[1] != 'drop')):
        if op == 'drop':
            del t[at:a]
        elif op == 'swap':
            if bytes(t[at:at + 8]) != b'%08x' % a:
                raise fl.FeatureError('verify_failed')
            t[at:at + 8] = b'%08x' % z
        else:
            t[at:at] = b''.join(b',' + _kit_token(h) for h in a)
    return bytes(t)


def _verify_looks(t0, t, plans):
    """The new section parses to the old one with each changed record's kits exactly as planned, nothing else."""
    try:
        old, new = json.loads(t0), json.loads(t)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    exp = copy.deepcopy(old)
    for who, p in plans.items():
        e = next(x for x in exp[fl.CODE][fl.key(LOOKS)][K_OUTFITS] if x.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])
        for r in e[K_SAVED]:
            k = r.get('$key')
            slot = int(k, 16) if isinstance(k, str) else None
            if slot in p['expected']:
                r[K_KITS] = [{K_KIT: {'$data': '0x%08x' % h}, K_STATE: {'$data': '0x%08x' % st}} for h, st in p['expected'][slot]]
    if exp != new:
        raise fl.FeatureError('verify_failed')


# ---------------------------------------------------------------- planning the inventory
def _write_rows(it, invs, row_picks):
    """row_picks: {who: [(slot, new item)]}. Each slot's one row becomes the new item with a new GUID; a slot with no row
    gets one added (items.py's writer). -> (new text, log notes). several_rows when a slot has more than one row."""
    swaps, adds = {}, {}
    for who, picks in row_picks.items():
        st = _state(invs, who)
        for slot, h in picks:
            rows = _rows(st, slot)
            if len(rows) > 1:
                raise fl.FeatureError('several_rows', "%s has %d rows for the %s, where the game keeps one. Remove them with "
                                      "Tools & hair's Remove button first." % (P.NAME[who], len(rows), items.SLOT_NAMES.get(slot, 'slot')))
            if rows and rows[0]['item'] == h:
                continue
            if rows:
                if st.kids.get(rows[0]['guid']):
                    raise fl.FeatureError('items_layout', 'a %s row has rows under it' % items.SLOT_NAMES.get(slot, 'hair'))
                swaps.setdefault(who, []).append((rows[0]['pos'], rows[0]['guid'], h))
            else:
                adds.setdefault(who, []).append((slot, h))
    if not swaps and not adds:
        return it, []
    high, used, low = items._console(invs)

    def next_guid():
        nonlocal low
        while True:
            low += 1
            if low > fl.M32:
                raise fl.FeatureError('guid_overflow')
            u = (high << 32) | low
            if u not in used:
                used.add(u)
                return items._signed(u)
    t = it
    parents = {who: set(items._column(invs[guns.NTH[who]][money.K_PARENTS])) for who in swaps}
    new_vals = {}
    for who in sorted(swaps, key=lambda w: -guns.NTH[w]):       # the later inventory first: spans stay put
        nth = guns.NTH[who]
        s, _ = fl.walk(t, fl.CODE, fl.key(items.SEC), items.K_INVS)
        a, _ = fl.elements(t, s)[nth]
        mem = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        main = mem[guns.LISTS[0]]
        cols = fl.members(t, main[0])
        vals = []
        for pos, old_guid, h in swaps[who]:
            if old_guid in parents[who]:
                raise fl.FeatureError('items_layout')
            vals.append((pos, next_guid(), h))
        new_vals[who] = vals
        for ck, cvs, _ in reversed(cols):
            if ck not in (items.G, items.I):
                continue
            toks = items._array_tokens(t, cvs)
            for pos, g, h in vals:
                toks[pos] = b'%d' % (g if ck == items.G else h)
            t = items._rewrite_array(t, cvs, toks)
    # check: each swapped inventory is the old one with exactly those two values changed at each row
    top0, _ = guns._inventories(it)
    top1, invs1 = guns._inventories(t)
    if {k: v for k, v in top0.items() if k != guns.K_INVS} != {k: v for k, v in top1.items() if k != guns.K_INVS} or len(invs1) != len(invs):
        raise fl.FeatureError('verify_failed')
    for i, (o, n) in enumerate(zip(invs, invs1)):
        who = next((w for w, k in guns.NTH.items() if k == i), None)
        exp = copy.deepcopy(o)
        for pos, g, h in new_vals.get(who, []):
            L = exp[guns.LISTS[0]]
            gc, ic = items._column(L[items.G]), items._column(L[items.I])
            gc[pos] = g
            ic[pos] = h
        if exp != n:
            raise fl.FeatureError('verify_failed')
        if who in new_vals:
            try:
                guns._view(n, who)
            except fl.FeatureError as e:
                raise fl.FeatureError('verify_failed') from e
    notes = [(who, 'replaced', h) for who, v in new_vals.items() for _, _, h in v]
    # the slots with no row: added as items.py adds a main-list row under the wardrobe
    if adds:
        top, invs2 = guns._inventories(t)
        plans, laid = {}, {}
        for who, picks in adds.items():
            st = _state(invs2, who)
            p = items._Plan(who, st)
            for slot, h in picks:
                p.add(1, h, slot, ('old', st.wardrobe))
            plans[who] = p
        high, used, low = items._console(invs2)
        for who in sorted(plans, key=lambda w: guns.NTH[w]):
            nth = guns.NTH[who]
            n_items = len(items._column(invs2[nth][money.K_ITEMS]))
            if items.item_over(n_items, len(plans[who].rows), who):
                raise items.item_limit(who, n_items, len(plans[who].rows))
            laid[who] = items._layout(plans[who], invs2[nth], next_guid)
        t2 = t
        for who in sorted(plans, key=lambda w: -guns.NTH[w]):
            values, new_parents, new_items, _ = laid[who]
            t2 = items._edit(t2, guns.NTH[who], invs2[guns.NTH[who]], values, new_parents, new_items, [])
        top3, invs3 = guns._inventories(t2)
        if {k: v for k, v in top3.items() if k != guns.K_INVS} != {k: v for k, v in top.items() if k != guns.K_INVS}:
            raise fl.FeatureError('verify_failed')
        for i, (a, z) in enumerate(zip(invs2, invs3)):
            who = next((w for w, n in guns.NTH.items() if n == i), None)
            if who not in plans:
                if a != z:
                    raise fl.FeatureError('verify_failed')
                continue
            values, new_parents, new_items, _ = laid[who]
            items._verify(a, z, who, values, new_parents, new_items, [], plans[who])
        t = t2
        notes += [(who, 'added', h) for who, v in adds.items() for _, h in v]
    return t, notes


# ---------------------------------------------------------------- apply
def _shades_worn(t, who, item):
    """Whether a look of the character holds the four shade kits of this worn beard colour (a save that holds only
    those, without the item kit)."""
    subs = BC_ITEMS.get(item, ())
    return any(tuple(r['kits'][i][0] for i in r['by'].get('shade', [])) == subs for r in _records(t, who))


def preview(b, edit):
    """What apply would change, nothing written: {who: {kind: {'from', 'to', 'row'}}}."""
    r = read(b)
    out = {}
    for who, kind, o in _norm(_reset_of(edit)[1]):
        c = next(x for x in r['characters'] if x['key'] == who)
        out.setdefault(who, {})[kind] = {'from': (c['current'].get(kind) or {}).get('name'), 'to': o['name'], 'row': o['row']}
    return out


def _reset_of(edit):
    """(whether Jason's beard is reset, the edit without 'beardReset'); bad_request for anything but true or false, or
    for Lucia."""
    if not isinstance(edit, dict):
        raise fl.FeatureError('bad_request')
    out, reset = {}, False
    for who, v in edit.items():
        if isinstance(v, dict) and 'beardReset' in v:
            if who != 'jason' or v['beardReset'] not in (True, False, None):
                raise fl.FeatureError('bad_request')
            reset = reset or v['beardReset'] is True
            v = {k: x for k, x in v.items() if k != 'beardReset'}
        out[who] = v
    return reset, out


def _reset(b):
    """BEARD RESET: Jason's looks keep their first beard kit only, and his facial hair, its colour and his chest hair one
    row each (the one his looks wear, else the first). -> (bytes, log); b itself when there is nothing to do."""
    who = 'jason'
    s = fl.Save(b)
    lt0 = s.text(LOOKS)
    recs = _records(lt0, who)
    plan = {'swaps': [], 'inserts': [], 'drops': [], 'expected': {}, 'changed': [], 'skipped': []}
    for r in recs:
        ix = r['by'].get('beard') or []
        if r['odd'] or len(ix) < 2:
            continue
        plan['drops'] += [(r['kits'][i - 1][2][1], r['kits'][i][2][1]) for i in ix[1:]]
        plan['expected'][r['slot']] = [(k[0], k[1]) for j, k in enumerate(r['kits']) if j not in ix[1:]]
        plan['changed'].append(r['slot'])
    lt = lt0
    if plan['changed']:
        lt = _write_looks(lt0, {who: plan})
        _verify_looks(lt0, lt, {who: plan})
        s.set_text(LOOKS, lt)
        b1 = s.build()
    else:
        b1 = b
    # the rows: one per slot, the one the base look wears where a row says it (a bought beard, a beard colour)
    hair = [r for r in _records(lt, who) if _has_hair(r) and not r['odd']]
    worn_beard = _current(hair, 'beard')
    wears = {'beard': {_i(i) for i, k in BEARD_WORN.items() if worn_beard is not None and _i(k) == worn_beard},
             'beardColour': {h for h in (_current(hair, 'beardColour'),) if h is not None}, 'chest': set()}
    _, invs = guns._inventories(fl.Save(b1).text(money.SEC_INV))
    st = _state(invs, who)
    drop, kept = set(), {}
    for kind, slot in RESET_SLOTS:
        rows = _rows(st, slot)
        if len(rows) < 2:
            continue
        keep = next((r for r in rows if r['item'] in wears[kind]), rows[0])
        if any(r is not keep and r['item'] == keep['item'] for r in rows):
            raise fl.FeatureError('items_layout', 'two rows of one %s item' % items.SLOT_NAMES.get(slot, 'hair'))
        drop |= {r['item'] for r in rows if r is not keep}
        kept[kind] = '%08x' % keep['item']
    out, rlog = b1, []
    if drop:
        out, rlog = items.remove(b1, {'remove': [{'owner': who, 'item': '%08x' % h} for h in sorted(drop)]})
        for x in rlog:
            x.pop('bytes', None)
        after = _state(guns._inventories(fl.Save(out).text(money.SEC_INV))[1], who)
        if any(len(_rows(after, slot)) > 1 for _, slot in RESET_SLOTS):
            raise fl.FeatureError('verify_failed')
    if out == b:
        return b, []
    log = [{'what': FEATURE, 'feature': FEATURE, 'character': who, 'kind': 'beardReset', 'label': 'Beard reset (Jason)',
            'from': '', 'to': len(plan['changed']) + len(drop), 'looks': ['%08x' % sl for sl in plan['changed']],
            'rowsRemoved': sorted('%08x' % h for h in drop), 'kept': kept, 'experimental': True}] + rlog
    log[0]['bytes'] = len(out) - len(b)
    return out, log


def apply(b, edit):
    """{'lucia': {'style': hex, ...}, 'jason': {..., 'beardReset': true}} -> (bytes, log). See the docstring."""
    reset, edit = _reset_of(edit)
    picks = _norm(edit)
    if not picks and not reset:
        return b, []
    b0, rlog = b, []
    if reset:                                         # first: a beard picked in the same edit then finds one row
        b, rlog = _reset(b)
    if not picks:
        return b, rlog
    out, log = _apply_picks(b, picks)
    log = rlog + log
    if log:
        for x in log:
            x.pop('bytes', None)
        log[0]['bytes'] = len(out) - len(b0)
    return out, log


def _apply_picks(b, picks):
    """apply() for the picks (_norm), on the save after a beard reset."""
    s = fl.Save(b)
    lt0 = s.text(LOOKS)
    it0 = s.text(money.SEC_INV)
    by_who = {}
    for who, kind, o in picks:
        by_who.setdefault(who, []).append((kind, o))
    # 1. the looks
    plans = {}
    for who, ps in by_who.items():
        plans[who] = _plan_looks(lt0, who, ps)
    lt = _write_looks(lt0, plans)
    _verify_looks(lt0, lt, plans)
    # 1.62.0 (vickihair-162, HAIR FROM A CHARACTER LOOK): a hair colour also gave a look's hair entry still at the
    # fixed tint 255, so the colour showed. 1.64.0 (vickihair-164): charlooks.HAIR_TINT is now empty (Vicki's bun draws
    # its own magenta/black two-tone at tint 0; forcing 255 showed the wrong Light Blonde), so hair_tints returns no
    # change and this step is inert - kept as generic machinery should another hair ever need it.
    import charlooks as CL                            # here: charlooks imports this module
    tint = {}
    for who, ps in by_who.items():
        if any(kind == 'colour' for kind, _ in ps):
            lt, fixed = CL.hair_tints(lt, who)
            if fixed:
                tint[who] = fixed
    # 2. the inventory rows of the barber items
    rows = {}
    for who, ps in by_who.items():
        for kind, o in ps:
            if o['row']:
                rows.setdefault(who, []).append((SLOT[kind], _i(o.get('rowItem') or o['id'])))
    it = it0
    notes = []
    if rows:
        _, invs = guns._inventories(it0)
        it, notes = _write_rows(it0, invs, rows)
    # 3. (1.60.0, hairfix) a story or other characters' hairstyle for Lucia takes her barber hairstyle row out: the game
    # keeps none beside hair the barber doesn't sell (STORY STYLES AND THE HAIRSTYLE ROW)
    cut, several = {}, {}
    for who, kind, o in picks:
        if who in STORY_CUT and kind == 'style' and not o['row']:
            it2, kept, why = cut_style(it, who, {o['wears']})
            if kept is not None:
                if cut_style(it2, who)[1] is not None:            # the same edit again changes nothing
                    raise fl.FeatureError('verify_failed')
                it, cut[who] = it2, kept['item']
                if kept.get('several'):                           # 1.60.0 (piercings): all of them came out
                    several[who] = kept
            elif why in ('several', 'kids', 'layout'):
                cut[who] = why
    if lt == lt0 and it == it0:
        return b, []
    if lt != lt0:
        s.set_text(LOOKS, lt)
    if it != it0:
        s.set_text(money.SEC_INV, it)
    out = s.build()
    s2, s0 = fl.Save(out), fl.Save(b)                 # every other section byte for byte
    keep = {s0.index(LOOKS), s0.index(money.SEC_INV)}
    if len(s2.secs) != len(s0.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i not in keep):
        raise fl.FeatureError('verify_failed')
    after = read(out)                                  # read back: the rows, and the new kit in the looks planned
    lt2 = fl.Save(out).text(LOOKS)
    for who, kind, o in picks:
        c = next(x for x in after['characters'] if x['key'] == who)
        want = _i(o['wears'])
        worn = {r['kits'][i][0] for r in _records(lt2, who) if r['slot'] in plans[who]['changed'] or not plans[who]['changed']
                for i in r['by'].get(kind, []) if r['kits'][i]}
        if plans[who]['changed'] and want not in worn and not (kind == 'beardColour' and _shades_worn(lt2, who, want)):
            raise fl.FeatureError('verify_failed')
        if o['row'] and c['rows'].get(kind) != [o.get('rowItem') or o['id']]:
            raise fl.FeatureError('verify_failed')
        if kind == 'style' and HEX8.match(cut.get(who, '')) and c['rows'].get('style'):
            raise fl.FeatureError('verify_failed')
    log = []
    for who, ps in by_who.items():
        before = next(x for x in read(b)['characters'] if x['key'] == who)['current']
        p = plans[who]
        for kind, o in ps:
            frm = (before.get(kind) or {}).get('name') or (before.get(kind) or {}).get('id') or ''
            log.append({'what': FEATURE, 'feature': FEATURE, 'character': who, 'kind': kind,
                        'label': '%s (%s)' % (LABEL[kind], P.NAME[who]), 'from': frm, 'to': o['name'], 'item': o['id'],
                        'source': o['source'], 'row': o['row'], 'records': len(p['changed']),
                        'skipped': ['%s %s' % ('%08x' % sl if sl is not None else '?', why) for sl, why in p['skipped']],
                        'merged': ['%08x: two %s (%s), now one' % (sl, PLURAL[k],
                                                                  ', '.join(name(h) or '%08x' % h for h in hs))
                                   for sl, k, hs in p.get('merged', []) if k == kind],
                        'experimental': True})
            if kind == 'colour' and who in tint:            # 1.62.0 (vickihair-162): the look's hair entry given 255
                log[-1]['hairTint'] = tint[who]
            if kind == 'style' and who in cut:              # her barber hairstyle row (1.60.0)
                if HEX8.match(cut[who]):
                    log[-1]['styleRow'], log[-1]['styleItem'] = 'out', cut[who]
                    if who in several:
                        log[-1]['styleItems'] = several[who]['items']
                        log[-1]['note'] = several_note(log[-1]['label'], who, several[who])
                else:
                    log[-1]['styleRow'] = 'kept'
                    log[-1]['note'] = ROW_KEPT % (log[-1]['label'], P.NAME[who], ROW_WHY[cut[who]])
    if log:
        log[0]['bytes'] = len(out) - len(b)
    return out, log


# ---------------------------------------------------------------- the hairstyle row out and back
# (charlooks.py THE BARBER'S HAIRSTYLE ROW; 1.59.0 for Jason's looks, 1.60.0 for Lucia's looks and her story styles here
# and in storyhair.py: the game keeps no hairstyle row beside hair the barber doesn't sell, module docstring STORY STYLES
# AND THE HAIRSTYLE ROW)
STYLE_SLOT = SLOT['style']
ROW_TOKEN = re.compile(r'^(-?\d+|true|false)$')
HEX8 = re.compile(r'^[0-9a-f]{8}$')
STORY_CUT = ('lucia',)            # whose story styles take the hairstyle row out (Lucia's saves are the evidence)
ROW_KEPT = '%s: the barber hairstyle row was left as it is, because %s %s.'
# 1.60.0 (piercings): several rows come out together (cut_style), so 'several' is no longer a reason to keep them
ROW_SEVERAL = ('%s: %d barber hairstyle rows came out of %s inventory (%s). The game keeps one at most, and none beside '
               'hair the barber doesn\'t sell. Putting %s own look back doesn\'t return them; the barber sells them again.')


def several_note(label, who, kept):
    """The log note for several hairstyle rows taken out together (cut_style's copy with 'several')."""
    her = 'her' if who == 'lucia' else 'his'
    return ROW_SEVERAL % (label, len(kept['items']), her, ', '.join(name(x) or x for x in kept['items']), her)
ROW_WHY = {'several': "has more than one (Tools & hair's Remove button clears them)", 'kids': 'has rows under it',
           'layout': "has one laid out differently from the game's rows, or an inventory Save Garage can't read"}


def _inv_spans(t, who):
    """(member spans of the character's inventory, of its main list's columns)."""
    s, _ = fl.walk(t, fl.CODE, fl.key(items.SEC), items.K_INVS)
    a, _ = fl.elements(t, s)[guns.NTH[who]]
    mem = fl.members(t, a)
    main = next(x for x in mem if x[0] == guns.LISTS[0])
    return mem, fl.members(t, main[1])


def style_row(t, who):
    """The character's one hairstyle row and the copy that puts it back byte for byte ({'pos', 'row': [token of each
    main-list column], 'at', 'entry': its Items index and token, 'n', 'items': the main list's and Items' lengths,
    'item', 'guid'}), or (None, why) when there is no row ('none'), several ('several') or one with rows under it
    ('kids'), or (1.60.0) the inventory can't be read ('layout': a look or a story style is still written, the row left)."""
    try:
        top, invs = guns._inventories(t)
        st = _state(invs, who)
    except (fl.FeatureError, KeyError, ValueError, IndexError, TypeError):
        return None, 'layout'
    rows = _rows(st, STYLE_SLOT)
    if len(rows) != 1:
        return None, 'none' if not rows else 'several'
    r = rows[0]
    if st.kids.get(r['guid']):
        return None, 'kids'
    mem, cols = _inv_spans(t, who)
    toks = [items._array_tokens(t, cvs) for _, cvs, _ in cols]
    n = len(toks[0])
    if any(len(x) != n for x in toks) or not 0 <= r['pos'] < n:
        return None, 'layout'
    its = items._array_tokens(t, next(vs for k, vs, _ in mem if k == money.K_ITEMS))
    want = (r['pos'] << 4) | 1
    at = [i for i, x in enumerate(its) if int(x) == want]
    if len(at) != 1:
        return None, 'layout'
    row = [x[r['pos']].decode() for x in toks]
    if not all(ROW_TOKEN.match(x) for x in row + [its[at[0]].decode()]):
        return None, 'layout'
    return {'pos': r['pos'], 'row': row, 'at': at[0], 'entry': its[at[0]].decode(), 'n': n, 'items': len(its),
            'item': '%08x' % r['item'], 'guid': str(r['guid'])}, None


def _same_outside(t0, t1, who):
    """Every inventory but the character's, and the section's other members, as they were."""
    top0, invs0 = guns._inventories(t0)
    top1, invs1 = guns._inventories(t1)
    if {k: v for k, v in top0.items() if k != guns.K_INVS} != {k: v for k, v in top1.items() if k != guns.K_INVS}:
        return False
    return len(invs0) == len(invs1) and all(a == z for i, (a, z) in enumerate(zip(invs0, invs1)) if i != guns.NTH[who])


def _several(t, who, keep):
    """(1.60.0, piercings) The main-list positions and items of the character's hairstyle rows to take out when there are
    several: every one, but the first naming a kept hairstyle. (None, why) when one has rows under it ('kids') or the
    inventory can't be read ('layout')."""
    try:
        top, invs = guns._inventories(t)
        st = _state(invs, who)
    except (fl.FeatureError, KeyError, ValueError, IndexError, TypeError):
        return None, 'layout'
    rows = _rows(st, STYLE_SLOT)
    if any(st.kids.get(r['guid']) for r in rows):
        return None, 'kids'
    stay = next((r['guid'] for r in rows if '%08x' % r['item'] in keep), None)
    out = [(r['pos'], '%08x' % r['item']) for r in rows if r['guid'] != stay]
    return (out, None) if out else (None, 'same')


def cut_style(t, who, keep=()):
    """(the inventory text without the character's hairstyle row, the copy of it) or (t, None, why): items.py's Remove
    write, checked the same way. keep: hairstyles whose row stays (the row already names the hair the look writes).
    1.60.0 (piercings, module docstring SEVERAL HAIRSTYLE ROWS): several rows all come out (the first naming a kept
    hairstyle stays); the copy is then {'several': True, 'item': the first taken out, 'items': all of them}, which
    can't put them back (Put back leaves them out)."""
    copy, why = style_row(t, who)
    if copy is None and why == 'several':
        cut, why = _several(t, who, keep)
        if cut is None:
            return t, None, why
        pos = [p for p, _ in cut]
        copy = {'several': True, 'item': cut[0][1], 'items': [x for _, x in cut]}
    elif copy is None:
        return t, None, why
    elif copy['item'] in keep:
        return t, None, 'same'
    else:
        pos = [copy['pos']]
    top, invs = guns._inventories(t)
    inv = invs[guns.NTH[who]]
    t2 = items._remove_edit(t, guns.NTH[who], inv, pos)
    if not _same_outside(t, t2, who):
        raise fl.FeatureError('verify_failed')
    items._remove_verify(inv, guns._inventories(t2)[1][guns.NTH[who]], who, pos)
    return t2, copy, None


def put_style(t, who, copy):
    """The inventory text with the kept hairstyle row back in its place, every token as it was (the way back of
    cut_style), or t when the row is there. restore_mismatch when another row is there or the inventory changed."""
    top, invs = guns._inventories(t)
    inv = invs[guns.NTH[who]]
    st = _state(invs, who)
    rows = _rows(st, STYLE_SLOT)
    if rows:
        if len(rows) == 1 and str(rows[0]['guid']) == copy['guid'] and '%08x' % rows[0]['item'] == copy['item']:
            return t
        raise fl.FeatureError('restore_mismatch', 'hairstyle row')
    mem, cols = _inv_spans(t, who)
    toks = [items._array_tokens(t, cvs) for _, cvs, _ in cols]
    ivs = next(vs for k, vs, _ in mem if k == money.K_ITEMS)
    its = items._array_tokens(t, ivs)
    pos = copy['pos']
    if (len(cols) != len(copy['row']) or any(len(x) != copy['n'] - 1 for x in toks) or len(its) != copy['items'] - 1
            or not 0 <= pos < copy['n'] or not 0 <= copy['at'] < copy['items']):
        raise fl.FeatureError('restore_mismatch', 'hairstyle row')
    new_its = []
    for x in its:
        e = int(x)
        new_its.append(b'%d' % (((e >> 4) + 1) << 4 | 1) if e & 0xf == 1 and e >> 4 >= pos else x)
    new_its.insert(copy['at'], copy['entry'].encode())
    t2 = t
    for (ck, cvs, _), old, tok in reversed(list(zip(cols, toks, copy['row']))):
        t2 = items._rewrite_array(t2, cvs, old[:pos] + [tok.encode()] + old[pos:])
    t2 = items._rewrite_array(t2, ivs, new_its) if ivs < cols[0][1] else t2
    if ivs > cols[0][1]:                     # Items after the main list: its span moved with the columns' new tokens
        mem2, _ = _inv_spans(t2, who)
        t2 = items._rewrite_array(t2, next(vs for k, vs, _ in mem2 if k == money.K_ITEMS), new_its)
    # the check: the parsed inventory is the old one with exactly this row and Items entry back, and the game's rules hold
    import copy as cp
    exp = cp.deepcopy(inv)
    for (ck, _, _), tok in zip(cols, copy['row']):
        v = exp[guns.LISTS[0]][ck]
        (v if isinstance(v, list) else v['$data']).insert(pos, json.loads(tok))
    iv = exp[money.K_ITEMS]
    (iv if isinstance(iv, list) else iv['$data'])[:] = [int(x) for x in new_its]
    got = guns._inventories(t2)[1][guns.NTH[who]]
    if got != exp or not _same_outside(t, t2, who):
        raise fl.FeatureError('verify_failed')
    back, _ = style_row(t2, who)
    if back is None or back['guid'] != copy['guid'] or back['item'] != copy['item']:
        raise fl.FeatureError('verify_failed')
    return t2
