# Other characters' clothes on Lucia and Jason (1.52.0)

Asked for by presidentsdaughter on Discord: Vicki's, Andy's and Valentina's clothes, the wedges ambient women wear, and
Lucia's own story clothes ("this blue top she got from Andy in chapter 1"), which Save Garage didn't recognise.

## What the game's files say

Read with SixNG `ped-parts <model>` from the owner's game files (read only, through the sandbox jail; nothing copied
into the repository). Lucia is `player_story000_00` and Jason `player_story000_01`.

- **Story characters are their own ped models** (`cs_vicki`, `cs_andy`, `cs_valentina`, 318 character sets in all,
  `cs_*`, `hc_*`, `u_*`, `sc_*`), each with its own head, hair and outfits.
- **But most of them use the same body fit as the player.** A set names its fit: Vicki, Andy and Valentina are `fr1`,
  the female body Lucia uses, and the men of the cast are mostly `mr1`, Jason's. Their garments are drawn from the same
  garment models (`tanktopcasual_fr1_001`, `shoesflipflops_fr1_002`, ...); some even use Lucia's own models
  (`player_story000_00_jacketbiker_fr1_000` on Andy, `player_story000_00_shirtcrop_fr1_002` on Valentina).
- **Item ids are global.** A garment variant's item id is the same whoever wears it (Valentina's lingerie teddy
  `3efa68a5` is the bundled Lingerie outfit's piece Lucia wears on a PS5; Andy and Valentina share fingernails
  `96188b26`). So an NPC's piece is either an item the game already sells Lucia or Jason, or an item no shop has.
- **Other bodies can't go on Lucia or Jason.** Fits other than fr1 and mr1 (fb1, fo1, fc1, mk1 and others: larger
  builds, children) are different meshes for a different skeleton shape. No save edit can put them on the player.
- **Ambient women's wedges** are the fr1 sandal models `shoesflipflops_fr1_002` and `_003`, which the shops already
  sell Lucia as "Wedge Buckle Strap Sandals" and "Wedge Buckle Thong Sandals" (catalogue items, game-written).

## What the game keeps

- presidentsdaughter, PC with mods: Vicki's and Andy's clothes fitted Lucia, but after a save and reload the game
  replaced **every NPC piece with Lucia's default piece in the same slot** (a swap to defaults, not just a removal).
- The owner's PS5 (2 Dec 2026, `garmentdrops.DROPPED`): 934 garments added as wardrobe rows were gone after a load and
  save. Lucia's Chapter 1 crop top `936336fd` and its jeans `0e60a265` are among them.
- So the game checks what is worn and owned against what it can give: an item with no entry in its item database
  (`catalog_sp`, `gamewardrobeitems.GAME_ITEMS`) is not a thing Lucia can own, and the game puts her default back.
  The exception is the game's own outfits, which it writes and wears whole (the bundled outfits, PS5-tested, hold
  such pieces).
- Still to see: a PC save written while Lucia wears an NPC set, before any reload (presidentsdaughter will send one,
  with which NPC each piece is from). It will show the record shape the game rejects and whether anything but
  ownership is checked.

## The PC save (presidentsdaughter, 6 Dec 2026)

A PC (VIctory, ASAV) save written while Lucia had four saved outfits made of NPC clothes, before any reload; on the
next load the game swapped every piece for Lucia's default piece in that slot. Decoded with Save Garage's own ASAV
reader (read only; the save is not kept in the repository, only item ids). The pieces are in
`npcgarments.SWAPPED_LOOKS`.

| Saved outfit slot | Look | Pieces | Flag |
|---|---|---|---|
| e251a9c6 | Andy's (cs_andy) | 5: necklace, mint tie-front shirt `cc8f05f5` (shirtcasual_fr1_007), denim shorts, square shades, sandals | 0 |
| fd375f91 | Valentina's (cs_valentina) | 6: black heels, rings, festoon necklace, G-string, dangle earrings, gold mini dress `a2db0e89` | 1 |
| fefd631d | Vicki's (cs_vicki) | 7: beaded bracelet, white slides, denim shorts, pink tank, piercings, paisley headband, pendant | 2 |
| 9c0b9d3b | Vicki's beach look (cs_vicki) | 7: choker, piercings, swim bottoms, combat boots, black bikini top, fishnet sleeves and tights | 3 |

All four records carry the generic "Outfit" label. A fifth saved outfit in the save (a1205245) holds six catalogue
items she owns, the shape every outfit the game keeps has.

**Every one of the 24 distinct pieces is an NPC set's own item with no entry in the game's item database**: none is a
catalogue item, none is in her wardrobe (no inventory row), and none of them is one of the 39 exact items Save Garage
offers. Their states are the ones the NPC sets and the game's outfits wear them in: 22 of 25 kits BASE; the piercings
`222a479c` at 9dbbfb97 (a state no Lucia item has) and the headband `95291f3d` at 11b9f9ab (a state her own wardrobe
uses). Two of the pieces, the choker `5981b546` and fishnet sleeves `11a1bdcf`, are in Lucia's game-written Stripper
outfit, which the PS5 keeps (bundled, tested), in the same BASE state, and the shorts `f92ec956` are in her own
Chapter 1 outfit. So the state is not what the game rejects, and neither is the item id as such: the same pieces
stay inside the game's own outfit. What the four records lack is ownership: a saved outfit of the player's own may
only hold pieces she owns (wardrobe rows of items the item database gives her), and the game puts her default in each
slot that fails. This is the Outfit editor's UNOWNED rule (outfiteditor.py), now seen on a real save. The nonzero
flags (1 to 3) are the mod menu's; game-written saves hold 0.

**So nothing of the four looks can be offered as it is, and none is added as a ready-made outfit** (each needs every
piece ownable). What can be offered is the same garment model in the shops' colours, which "Worn by other
characters" lists (`SWAPPED_LOOKS` names them per piece): Andy's tie-front shirt (4 colours), square shades (3),
sandals (6); Valentina's heels (8); Vicki's white slides (the Wedge Buckle Strap Sandals, 7), denim shorts (13) and
black bikini top (9). The rest (the gold mini dress, Vicki's tanks, headband, jewellery, fishnets, the boots) has no
shop version for Lucia.

### The ambient beach look (her second save)

Her second PC save holds one NPC look in slot e251a9c6, six pieces, all BASE, none owned: the random event character
kit `ie_stawc_f_00` (packs `character_kits_streamed.rpf`, joaat 7959c120; the random event's text, `ie_stawc`, is the
influencers SweetpieCosmo and WizzyJ!z, and names neither kit), its outfit 3 (`a320849d`, "undies gstring, bra
bikini") piece for piece: pink bikini top `d9ba856c` (brabikini_fr1_022), pink G-string `610aef6a`
(undiesgstring_fr1_005), the pink platform wedges `67af8a89`, gold pendant `cb5ba5db`, ice rings `5358c372` and the
gold cuff `8b902ec1`. The 64-bit id she gave (0xAD6A3720C20EB28A) is in neither the archive tables nor the kit's
data: probably her mod menu's own id. The kit is fr1, Lucia's body.

- **The pink wedges are not the Wedge Buckle sandals** Lucia can buy (those are shoesflipflops_fr1_002 and _003): they
  are shoessandals_fr1_001 (high heel), a model no shop sells her in any colour and with no item-database entry.
- Only the gold cuff has a shop version: Chunky Cuff Bangle (Gold) `8190efb9` (and Silver), the same model
  braceletbangle_fr1_008. Lucia's own story looks wear the gold pendant `cb5ba5db` (her jumpsuit outfits), but only
  inside the game's own outfits.
- So it isn't added as a ready-made outfit either. It is in `npcgarments.SWAPPED_LOOKS` as "Beach look (ambient)".

## What Save Garage offers (1.52.0)

Only what can be a real owned wardrobe item, written by the same writer as every garment (`items.apply`):

- **Worn by other characters** (Wardrobe, Clothing): catalogue garments other characters wear, generated by
  `tools/gen_npcgarments.py` into `engine/npcgarments.py` (display only):
  - *exact*: the NPC's item is the catalogue item (for example Andy's Biker Jacket, Valentina's Knit Mini Dress
    (Gold Glitter) and Single Breasted Blazer (Lilac));
  - *same garment*: the NPC wears the model in a colour no shop sells; the page offers the model's shop colours,
    labelled "Same garment as <name>".
  - Everything else the NPCs wear (no item-database entry) is not offered: the game would swap it for her default.
    The Outfit editor's existing "Allow garments the game hasn't written for this character" stays the only way to
    try one, and its warning already says the game may drop it.
  - Coverage (6 Dec 2026): 81 of the 318 story character sets extracted (Vicki, Andy and Valentina among them; the
    extraction is slow on the share, about one set a minute), plus the random event kit ie_stawc_f_00. Of those, 77
    are on the fr1 or mr1 body (31 fr1, 46 mr1) and 5 on other bodies (mk1, mb1, one with none). Their 2,210 clothing
    and accessory variants: 48 are exactly a catalogue item (39 items), 525 are another colour of a model the shops
    sell in at most 12 colours (930 catalogue items offered as "same garment"), and 1,637 have no ownable item and
    aren't offered. Vicki: 57 same-garment items,
    no exact one; Andy: 3 exact (Andy's Biker Jacket, Denim Cutoffs (Dark Teal), Eris Basics Hoodie (Gray & White))
    and 59 same-garment; Valentina: 5 exact and 29 same-garment. Run `sixng ped-parts <model> -o <dir>` for the other
    sets and `tools/gen_npcgarments.py --parts <dir>` again to cover the whole cast.
- **Lucia's Chapter 1 light blue crop top** is her outfit 6 in the game's data (`93b26265`: crop top `936336fd`, light
  jeans `0e60a265`, flip-flops, the gold chain bracelet and boxing glove pendant, and the prison ankle monitor of her
  house arrest) and outfit 127 (`f9f1502a`, the same top with denim shorts). The top has no item-database entry and
  the PS5 dropped it as a wardrobe row, so it can't be a wardrobe item. Both outfits are now bundled saved outfits
  built from the game's own outfit (`tools/gen_gamewardrobe.py`, src `game`, like the PS5-tested bunny pyjamas),
  labelled Coming Home, not tested on a PS5 yet. Its pieces are named ("Light blue crop top (Chapter 1 look)").
- **Lucia's other story garments**: 91 more pieces of Lucia's and Jason's own story outfits are named now (garment
  type and model number, where the words are translated in every page language). 127 of Lucia's outfit pieces are
  catalogue items already; about 150 have no item-database entry (story-only, not ownable) and stay wearable only
  inside the game's outfits.
- **NOT_OFFERED** (`gamewardrobeitems.py`) holds no Lucia garment that is safe to offer: body armour and the
  motocross guard (several slots), the Classic Foam Slides (Slate Blue) (two slots), and the work boots and armour a
  PS5 showed hiding an outfit.

## Needs a PS5 test

- One "Worn by other characters" item of each kind (exact, same garment) stays after a save and reload.
- The two Chapter 1 outfits are listed under Saved outfits, wearable, and stay after a save and reload.
