# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character looks (Save Garage 1.57.0, the Wardrobe's Barber & salon part, experimental): put another character's
face, hair and body (Vicki, Mandy and more) on Lucia, or a man's on Jason, in their look records, and put Lucia's or
Jason's own look back. Asked for by the owner from two community outfit files of a PS5 mod menu that dress a character
live in memory (dev_scratch/research/npcreskin/01-decode.md has the decode; the files and their author aren't named in
the product). NOT TESTED ON A PS5: the game may not show these pieces on the player, or may show them wrongly.

WHAT THE COMMUNITY FILES ARE (decoded 10 Dec 2026; every hash resolved)
  An outfit file is a model key and a list of (item, variant) pairs. The model keys are the menu's 64-bit model keys
  (MurmurHash3 of the model name: cs_vicki 63073d1ee4a0783a, cs_mandy 95460bfdb3907738; its favourites hold
  player_story000_00, Lucia's model, and a frog). Every item is a kit of the character's own ped wardrobe data (SixNG
  ped-variations of cs_vicki and cs_mandy), and every variant is that kit's StateName (44e21c90 'base'; 0ca9532a
  'no_belt' on Mandy's shorts): the same (KitName, StateName) pair a save's IncludedKits holds. 'base' c9754acf on
  Vicki's file is the outfit type of her listed outfit eff6b078. Three entries (f0f10001, f0f10200, f0f10201 with
  5c6a2490, 'true' and the float 1.0) are the menu's own settings, no game kit.
  A file is a WHOLE look: the head set (head, eyes, eye caps, teeth), the grooming set (brows, lashes, the face and skin
  overlays, the hair colour), the hands and feet, the build and body-shape controls, the hair, and the clothes. Lucia's
  base look record 3db5f65a holds exactly that kind of list for her own head set, grooming set and body (her head kit
  9b098d4e, lookrepair.HEADS, among them): the record shape is the game's own.
  The files dress the NPC's own model, not Lucia's: the menu loads a preset as "the model, then the outfit", and the
  "Mandy as Lucia" file's model is cs_mandy (a runtime patch of that menu maps Lucia's model to Mandy's; research_scratch
  /player-model/NOTES.md). So they show that the pieces work on Mandy's and Vicki's own models, not on Lucia's.

WHY IT MIGHT WORK, AND WHY IT MIGHT NOT
  For: Vicki and Mandy are on Lucia's body (fit fr1), every head of that body is the same base head with per-head vertex
  offsets (SixNG head-deltas), Lucia's own ped data already holds another fr1 head (head_fr1_cau_076_o, abc637da)
  beside hers, the hands and feet are the same drawables retextured, and the body-shape controls are the same rig
  controls her own presets use (gcweight*, gcmuscle*, gcbreasts...). Nothing is tied to another skeleton.
  Against: every face, skin and body kit of theirs is in their own ped data only (not Lucia's, not the item database),
  and kits from other characters' wardrobes have not stayed on a player when written into a save: other characters'
  waist bags didn't show and neck gaiter colours didn't stay (owner's PS5, 8 Dec 2026, tryonpieces.py), and Vicki's,
  Andy's and Valentina's pieces in a PC player's saved outfits were swapped for Lucia's own after a reload
  (dev_notes/npc_clothing.md). Those were outfit records; nothing has tested a look record (the body layer) yet. Kits of
  her own data that no shop sells did stay in her looks (storyhair.py, PS5-tested). So it is offered behind
  Experimental, with her own look kept for one-click restore.

WHAT A WORKING SAVE HOLDS (10 Dec 2026, dev_scratch/research/npcreskin/02-mandy-saves.md)
  Community "play as" story saves that players report working on PS5 and Xbox (Mandy, Vicki; Sexy Red and Valentina
  are made the same way) change Lucia's entry in PlayerAppearance and nothing else that says who she is: PlayerPed and
  ScriptInitialSpawn still say player_lucia or player_jason, no ped model is written anywhere, and the profile file
  holds no look. In Lucia's entry:
  * the look records that hold her face (3db5f65a, 2750d0b2, 13cbed55) hold the other character's head, eyes, lashes,
    brows, make-up decals, complexion, hairstyle, hands, feet, body-shape controls, build and body decals, plus the
    barber's Light Blonde colour 18661102; her own skin overlays, eye caps, teeth, upper-body skin c4a50ff5, strand
    colours 776b20b8 and 72c83830, nails, bra and tattoos stay (her head, eyes, brows, lashes, hair, hands 492eee75 and
    feet don't);
  * the outfit she wears, 9d26590d (ActiveOutfitSlot $0x6a7e136d and $0x8272bc03 both point at it), holds the other
    character's drawn pieces (head, eyes, hands, feet, lashes, hair, body decals) and her clothes and nails;
  * the entry's render cache $0xcabbe057 (23 entries in every game-written save: 12, 10 and 1) holds the game's
    resolved entry for each of those kits that isn't Lucia's own: they fill entries 12-21, what was there and the body
    decals follow entry 22 (27 entries). An entry is the same bytes for the same kit in every save (CW.LOOKS 'cache').
  The Vicki look comes from the full-body Vicki save: her face, hair (bun 49ac91c5), skin overlays, complexion, body
  shape controls and tattoo on Mandy's brows, make-up, build and one body decal (d7ecebfc). (An earlier Vicki save,
  Vicki's face on Mandy's whole body, works too.) The Sexyy Red and Valentina saves are made the same way: their
  face, hair and skin (Valentina's dress, piercing, rings, necklace, watch and shoes are her outfit) on Mandy's hands,
  feet, lashes, brows and make-up. In saves the game filled further, some of a look's entries sit in entries 0-11;
  they are written after entry 22 here (the place differs between working saves of the same look).
  The confirmed looks (CW, tools/gen_charlooksworn.py) write exactly those kits ('confirmed': True; the
  community-file picks of charlooksdata are not used for them), keep what the working saves keep, and also write the
  worn record (the drawn pieces of the parts picked; with the part 'outfit', the clothes there become the look's), the
  cache and the two pointers. Restore puts all of it back: the kept copy has the worn record and the pointers, and the
  cache is rebuilt from the worn record (a write is refused, looks_layout 'cache', unless that rebuild gives the
  cache's own bytes back). The look keeps the order of her records; the working saves' records came from another
  player's Lucia, so their own kits (a tattoo, unknown kits 4f23a9d1, dd500b66, 1da907af) and their hats and glasses in
  the cache are not copied.

THE GAME'S OTHER PEOPLE (1.58.0, npcall; tools/gen_charlooksnpc.py, engine/charlooksnpc.py)
  Every ped model of a PS5 mod menu's ped list (1,664) resolved to the game's ped data; those on Lucia's body (fr1) or
  Jason's (mr1) with a whole look are offered beside the hand-made looks above ('gen': generated, never tried on a
  console; the page says "Not tested yet"). 'cast' looks (one face: the story cast and cameos) are whole looks like
  Andrea's; 'people' looks (a model of many people: the game's ambient peds) are one face of it, face and hair only
  (nothing in the data says which of its skin sets goes with which face, so the player's own body stays). A brow or
  lash kit a character's data lacks is the player's own, so a face write never leaves them without. They are written
  like every other look (below).
  1.62.0 (gangpeds; Discord: "can you add more ptt youngins and sanfo variants (i need them for they hair)"): a 'people'
  look wears the hairstyle most of its model's outfits wear, so San4San's other hairstyles were out of reach. The San4San
  models and the PTT Youngin$ gang's four models (which the menu's list lacks; gen_charlooksnpc EXTRA) now offer every
  other hair model their outfits wear as a look of its own on the same face (charlooksnpc.HAIR: "San4San (F), Curly afro
  puffs"). Those, and the PTT looks (every face of theirs is another look's), share a head with another look
  (charlooksnpc.SHARED); now() tells them apart by the share of each look's kits the records hold, and the generator
  offers one only when neither look's kits hold all of the other's.

EVERY LOOK THE WORKING SAVES' WAY (1.58.0, playaswrite; dev_scratch/research/playaswrite-158/README.md)
  Players reported that 1.57.0's looks other than the confirmed ones (Andy, Dre'Quan, every Jason look) don't show in
  the game. Those wrote the look records only; every working community save also wears the other character's drawn
  pieces in the outfit the character has on (9d26590d, both outfit pointers on it) with a render-cache entry for
  each. So every look (the hand-made 'game' looks, the generated ones, Lucia and Jason) now writes that too:
  * the worn record: the other character's kits of WORN_ROLES (head, eyes, hands, feet, lashes, hair, and the eye caps,
    teeth, skin overlays, make-up and tattoos when they are the character's own and not the player's), for the groups
    picked, after what the record holds (her clothes stay; a look taken off takes its pieces back out);
  * the render cache: each of those kits' entry, built from the game's data by tools/gen_charlookscache.py
    (charlookscache.py; 1.59.0: every item of each tag, as the game writes them, checked on the saves' raw bytes:
    the tool's docstring has the counts; 1.58.0's "64 of 66" came from parsed JSON, which can't tell the rules apart),
    in entries 12-21 first (head, eyes, hair, hands, feet, lashes, eye caps, teeth; Jason's since 1.59.0 in the Hulk
    save's order, BROWS AND BEARDS below), the rest after entry 22;
  * both outfit pointers on 9d26590d.
  A kit with no entry stays in the look records only (none today). Restore and 'own' take all of it back out, the same
  way as for the confirmed looks. Not tested on a console: the page keeps these looks Experimental and 'Not tested
  yet'. A confirmed look also gets the cache entries its working save holds for look kits it doesn't wear (the
  full-body Vicki save: nine, Valentina's: five; CW 'looked').
  'faceOnly': a story character whose skin in the game's data is the player's own (Andrea and 8 generated looks on
  Lucia): only the head, face and hair change, as the page says.

THE PLAYER'S OWN FACIAL HAIR (1.58.0, beardfix; GitHub #312: a Jason look got stubble on top of the beard he had on)
  A look's face replaces the player's in the look records (every kit of the face group comes out, his beard among
  them), but the worn record kept whatever of his own it held: only another look's pieces came out of it. No
  game-written save on hand (55 read on 11 Dec 2026) holds Jason's beard or any of his facial hair in the worn record or
  the render cache (the barber writes the look records; the game writes no cache entry for the player's own kits), but
  Character glitches puts a kit into every record but the saved outfits, the worn record among them, and the Barber
  writes a beard into every record with a hairstyle, so a worn record can hold one, and then it stayed under the new
  face and its skin overlays. So a look that changes the face (hand-made, generated or a story disguise; not 'own')
  also takes the player's own facial hair out of the worn record (GROOMING), as the look records lose it: Jason's
  beards, moustaches and stubble (his own 'brows' kits, the barber's beards, the beard colour's item and shade kits)
  and his own skin overlays; Lucia's own brows or lashes when the look brings brows or lashes of its own (a generated
  look without them uses hers). The look's own pieces never go (1.59.0: a Jason look wears its own brows and beards
  there, BROWS AND BEARDS below), nor does anything that isn't the player's. The kept copy holds the worn record as it was, so the way back is byte for byte. The render cache has no entry
  for them to take out. Jason's beard colour kits are in the face group with his beard (1.57.0 put the shade kits and
  two of the colour items in the hair group, so a face-only look left them). The generated looks no longer get his own
  'Short stubble' 1f9f4954 put in with his brows where a character's data has none (tools/gen_charlooksnpc.py FILL:
  three looks, Cmp Chop guard, Police Dispatch WS, Tal Sk, wore it on top of a face without a beard).

THE PLAYER'S OWN SKIN STAYS (1.59.0, jasonlook; GitHub #331: on Xbox, 1.58.0, Cal changed Jason's body but not his
  face or hair; dev_scratch/research/npcswap-159/README.md)
  All three working Jason saves (the game-written Hulk & Vicki save, and the Kodak and Raymond files) keep Jason's own
  skin overlays, make-up decals and hair colours in his look records, and two keep his barber hair colour and beard
  colour kits; 1.58.0 took those out for every look but the four confirmed Lucia looks, the only ones seen working.
  So every look of another character now keeps them the way the confirmed looks do (look_group, keeps_own): the
  player's own skin overlays, make-up, body decals and tattoos (KEEP_ROLES); the eye caps and teeth unless the look
  brings its own (one of each: the Hulk save has the look's teeth in place of his); Lucia's upper-body skin and two
  strand colours (KEEP_KITS), every hair colour kit of Jason's own (OWN_KEEP), and Jason's barber hair colour and
  beard colour kits unless the look brings one (OWN_BARBER; no look does today). A kit the look itself holds goes in
  at the look's place, once. The confirmed looks are written exactly as before (their rule is the same one), and so
  are 'own' and the story disguises (the player's own pieces, with their own overlays). The restore copy holds the
  records as they were, so the way back is unchanged.

BROWS AND BEARDS (1.59.0, jasonlook)
  All three working Jason saves wear the look's brows kits (his 'brows' are beards and stubble too) in the worn record
  and have a cache entry for them; 1.58.0 never wore them. Jason's looks now wear and cache them with the other drawn
  pieces (JASON_WORN_ROLES), in the order of the one game-written Jason save: worn hair, brows, feet, hands, head,
  eyes, body decal; cached hair, brows, head, eyes, feet, hands, body decal from entry 12 (JASON_ZONE_ROLES; 1.58.0
  had the SG-style Kodak file's order, head, eyes, hair, hands, feet). Lucia's working saves wear no brows, so her
  looks don't either. A brow the character's data lacks is the player's own (gen_charlooksnpc FILL) and isn't worn.
  Farm Monster Man is written as the Hulk save holds it (SAVE_LOOKS: its two kits the generated look lacked, its own
  teeth and complexion, no strand colours of the character's), with the game's own cache entries of its worn pieces
  (charlooksworn JASON): our write on a clean Jason save then gives that save's worn record and cache, piece for piece
  and byte for byte (tests/test_jasonlook_159.py lists what still differs: the order inside the look records).

THE BARBER'S HAIRSTYLE ROW (1.59.0, jasonlook)
  The game's barber keeps one hairstyle row for Jason in the inventory (d3f59a5e, slot 68146fbf). 1.58.0 left his own
  row, which fits "his own hair" in #331. None of the three working Jason saves holds one of his barber styles there:
  the game-written Hulk save has no hairstyle row at all (it works for four players on PS5 and Xbox); the SG-style
  Kodak file holds a Lucia style (98834a42 'Beachy Waves', a copy from another save), the Kodak-dreads and Raymond
  files a new row for the look's hair kit itself (c19cac13, 44d089db: no item the barber sells; the Raymond file
  didn't work for the one player who reported on it). The only game-written evidence is no row, so a Jason look that
  writes hair of its own (cuts_style: the 'hair' part, a hair kit not his own; not 'own', a story disguise or a
  confirmed look) takes the row out, with items.py's Remove write and its checks (cut_style). The hair colour, beard,
  beard colour and chest hair rows stay (the Hulk save keeps its colour rows; 'no barber row' there is the
  hairstyle's). Lucia's rows stay: the Mandy saves keep hers and show Mandy's hair.
  The kept copy (read()'s 'own' 'barber': style_row(), every token of the row and its Items entry) puts it back byte
  for byte (put_style), and is refused (restore_mismatch) when another hairstyle row is there or the inventory's main
  list changed size. Without the copy, 'own' leaves the inventory as it is: Jason gets a row again when he buys a
  style. A save with several hairstyle rows (an edited one) or a row with rows under it keeps them; the log says so.
  1.60.0 (hairfix; a player: with Hair ticked Lucia's face shows "full of piercings" at every load and the hair doesn't
  stick; a story hairstyle such as Chapter 2 waves goes back to a ponytail with the same piercings after a save in the
  game): Lucia's looks take her row out too. Over the saves on the development machine (the distinct appearance
  sections of saves/, backups/, research/, research_scratch/ and dev-data/, 11 Dec 2026, read only), each save
  nothing edited that has a hairstyle row wears that row's style in her look records, and each one whose look records
  hold a style the barber doesn't sell (a story style: Chapter 2 waves a187dec1, the story ponytails c3705dc9,
  a1d959d6, 02b84ee7, 334ba74a) has no hairstyle row at all; one
  player's three slots show the game taking the row out itself ('Welcome to Vice City': row and hair a6beb8f3 "Wavy
  Ponytail"; 'Girls' Trip': a187dec1 and no row). The newer working look saves (Vicki full body, Sexyy Red, Valentina,
  Nicole twice) have none either. Only Save Garage's writes left a row beside other hair: the looks (an NPC's hair, or
  her own story style for the 76 generated looks that wear one) and the story styles of the Barber and Story
  hairstyles (barber.py STORY STYLES AND THE HAIRSTYLE ROW). The hair that "reverts to ponytail" is that row's style
  (a6beb8f3 in the early story), and the piercings are what came back with a hair change in 1.56.0 too (lookrepair.py
  SHOP PIERCINGS; "face full": the 28 shop piercings an old "Add everything" left). So every Lucia look with the 'hair'
  part (cuts_style; 'own' aside; no look's hairstyle is a barber item, and a row already naming the look's style
  stays) takes the row out, the confirmed looks among them (three of their four working saves hold none), kept and
  put back exactly as Jason's. Not tested on a console yet; the page says so under the parts. A save written before
  keeps its row: writing the look (or the story style) again takes it out. A copy kept before 1.60.0 has no row in
  it, so "Put back" with it leaves the row out.
  1.60.0 (piercings; the same report again, thread 1581357668646256793: piercings and a ponytail after NPC swaps and
  hairstyle changes): several rows come out together now (barber.py SEVERAL HAIRSTYLE ROWS), and "Put back" no longer
  puts the kept row back beside hair the barber doesn't sell (wears_row): a copy kept from a save that already held
  the bad shape (the base save of the confirmed looks, a Story hairstyles write of Chapter 2 waves beside its row
  1b4dbfc8) gives the records back without the row, and the log says so ('styleRow' 'left'). A copy whose hair is the
  row's style (every game-written save's) still comes back byte for byte.
  1.62.0 (baldjason; GitHub #312, Hasta187, 1.61.0: Bones on Jason with every part kept Jason's hair, and Bones's
  head tattoos didn't show): Jason's rule above needed a hair kit not his own, but the eight looks whose hair is one
  of his own styles never took the row out: the bald characters (Bones, Freddie, Big Mike, Dardan, Jermaine Dukes:
  Induction Cut cce8414e, the "own shaved buzz cut" of their LOOK_NOTES) and bar_aviator1, Cullen and Jimmy De Santa
  (8e45b3e6, ee6f675b). The row stayed and the game drew its style, as it did for Lucia before hairfix. So a Jason
  look that writes a hairstyle of his own takes the row out too (cuts_style; not 'own', a story disguise or a
  confirmed look), with the same keep (a row that already names that style stays) and the same way back.
  His barber beard row (1eeeb258) still stays for every look: Dre'Quan's players saw Jason's beard come off though no
  look touches that row (PLAYER_CONFIRMED, 1.62.0 dreswap), so nothing shows it draws a beard over a look.

THE PLAYER'S SHOP PIERCINGS (1.61.0, GitHub #400, XAgarthaX, 1.60.1 on a PS5 14.40: "If Lucia has piercings and you
  switch to Vicki in the editor, Vicki ends up with Lucia's piercings"; removed in the game, they were back after a
  restart, and writing Vicki again brought them all back)
  Vicki's look holds no piercing: none of the confirmed look's face, hair, body, worn or outfit kits is a piercing
  (the community file's pick, charlooksdata, has her nose piercing 222a479c at state 9dbbfb97 in its outfit, but the
  confirmed look replaces that pick and nothing writes it). The piercings were Lucia's own. A face piercing the shop
  sells (a main-list row, items 'l' 1, lookrepair.py SHOP PIERCINGS) is worn as a kit in her look records 3db5f65a,
  2750d0b2 and 13cbed55, and until 1.61.0 every look left those kits where they were (WHERE IT WRITES), so the game
  kept drawing them, now on Vicki's head, and each write of the look kept them again. The working saves don't: the
  Vicki, Sexyy Red and Nicole saves (saves/SARC0000 (4), (1) (1) and (5)), the Vicki save SARC0007 and the Mandy slot
  of the MANDY download own 4 (0 for the Mandy slot) of the shop's face piercings and hold none of their kits in a
  look record or the worn record (13 Dec 2026, read only). So a look that puts another character's face on (the 'face'
  part; not 'own', not a story disguise: takes_piercings) takes those kits out of every look record and the worn
  record, as the working saves hold them. The rows stay (she still owns them), the game's ear piercings (list 4, worn
  through an outfit) stay, and the kept copy puts the kits back byte for byte: kept() leaves them out of what a copy
  must match, so "Put back" works on a save written either way. Without the copy ('own'), they stay out. Not tested on
  a console yet.
  1.61.1 (hairpierce, GitHub #400 again on 1.61.0: "even ears"): an ear piercing of the wardrobe list (4) held in a look
  record goes too (look_piercing: every catalogue piercing, and the garment_s01_piercing garments, as lookrepair.py
  counts one). The game puts such an earring in a look record of hers beside the outfit she wears (saves/SARC0000 (2)
  and the megasave: hoop 02d135cb in 13cbed55, not in 3db5f65a), and 1.61.0 wrote Vicki's face into that record with
  Lucia's earring still in it. The working look saves hold no piercing of any kind in a look record. The outfit she
  wears keeps its earrings as before (it is her outfit; with the Outfit part they go with her other pieces), the
  saved outfits are never touched, and the kept copy puts them back byte for byte (kept() leaves them out too).

VICKI'S HAIR COLOUR (1.62.0, vickihair-162; Discord thread 1581871338828603516, dari.anis and "a lot of us": with the
  Vicki look on Lucia "her hair doesn't come out right either, just stays black")
  A render-cache entry carries three tints, Tint0, Tint1, Tint2 ($0xc4d75d79, $0xf4fb3dec, $0xab5d2a85; hash database).
  Vicki's bun 49ac91c5 has 0 in all three, in the game's data and in the working Vicki saves (SARC0007, "Vicky full
  body"), and the look wrote that entry byte for byte. Every other hair of a working look save has 255 there: Mandy's
  4f8b73eb and Valentina's 999e33c4 (255 in the data too) and Sexyy Red's ac692b37, which is 0 in the data and 255 in
  her three working saves, beside her colour kit 6fce18c7 (so the game does write 255 over a hair whose data says 0).
  Over the saves on the development machine (14 Dec 2026, read only) the Mandy, Valentina and Sexyy Red hair entries
  are 255 in every save; 0 is on the two Vicki saves, the earlier Vicki save's lob 1e21faa6 and a few community looks
  (Nicole's 05867ad9 among them). So the bun's 0 is most likely a fixed tint (a palette row of the hair's own, which
  players see as black), and the hair colour the look records hold (Mandy's Light Blonde 18661102, kept in the Vicki
  save, or the Barber's colour since 1.61.0) never showed. The Vicki look
  now writes the bun's entry with 255 there and nothing else changed (HAIR_TINT, tinted()). The way back is unchanged:
  entries are known by their kit, so a save written either way takes the look off the same. Writing the look again on
  a save written before puts the new entry in, and the Barber's hair colour does too (barber.py HAIR FROM A CHARACTER
  LOOK; hair_tints()). Her look keeps Light Blonde as the working save holds it: Vicki's own colour kit (2ad6cf0d
  "cs_vicki_000", in her ped data and the community file) is no colour the Barber sells, so the Barber couldn't change
  it. Not tested on a console yet; the look's row says so (LOOK_NOTES).
  1.64.0 (vickihair-164; same thread, dari.anis on a PS5, with screenshots): the 1.62.0 theory was WRONG. The bun's own
  render entry holds a TWO-tone palette (two colour layers 0x44e21c90 + 0x612d31ea, a $0x12f85293 palette): Vicki's real
  MAGENTA-over-BLACK hair. At its confirmed-save tint 0 (SARC0007's own bytes) that two-tone draws and her tattoos show;
  writing 255 made the game override it with the external Light Blonde 18661102, so she came out sunburnt and blonde
  with no tattoos. dari: "make the magenta and black the main hair for vicki and not the blonde". So HAIR_TINT is now
  EMPTY (the bun is written with its own tint 0 again, byte-identical to SARC0007 - a pure correction back to the
  confirmed save); 18661102 stays in the records as the save holds it (no render entry, never the drawn colour); the
  lever was the tint, not the kit list. Getting the full two-tone to draw on a FRESH (not game-drawn) save also wants
  the hair-colour entry 103632d5 in the first render-cache zone, which only the off-by-default first-zone redraw does
  (EXPERIMENTAL FIRST-ZONE REDRAW); the tint-0 bun restores her tattoos regardless. Not re-tested on a console after
  this change yet; the look's row says so (LOOK_NOTES).

A LOOK WRITTEN WITHOUT ITS RENDER-CACHE ENTRIES (1.59.0; GitHub #328)
  1.58.0's looksfix writes the look without its cache entries where the cache can't be changed safely (CACHE_SKIP),
  and said so only under Show details. read() now gives 'cacheMissing' for a character whose look is on while the
  cache holds none of its worn pieces' entries (cache_missing), and the change list keeps 'cacheSkipped': the page
  warns on the save's result, on the Send back step and in NPC swap that the game may not show the look. Writing the
  entries anyway would need the whole cache in the kept copy and would leave 'own' (no copy) unable to take them out
  again, so those saves still skip them.

HOLES IN THE RENDER CACHE (1.62.0, lucianpc; GitHub #442 Unlucky1300 and #427 TBradshaww, both Xbox 1.61.0)
  Every Lucia NPC look, Valentina and Mandy too, was written without its cache entries ('layout', "written without the
  game's drawing data"), on a fresh manual save as well: her skin, hair colour, body and tattoos changed (look
  records), her face and hairstyle didn't (drawn from the worn record's cache entries). Jason's looks on the same
  saves were written whole. Putting her own look back didn't help either: with no look entry left in the cache, that
  write leaves the cache alone.
  The cause: a first write (no look entry in the cache) was written only when taking the look off again gives the
  cache back byte for byte, and the way back (cache_for) closes holes: it puts the entries of the second zone (12-21)
  and past entry 22 one after the other. The game leaves holes: it empties an entry where it is when a piece goes
  (holes in entries 0-11 of 75 of Lucia's and 21 of Jason's 330 game-written caches without look entries, from 174
  saves on this machine), so one emptied entry with one of hers behind it in the second zone gave 'layout' on every
  write after. Lucia nearly always has entries of her own there (1 to 6 in her second zone in 140 of 162 caches: her
  caps 4b2cdd70 and e02e58b7, 33355c07); Jason's is empty in 135 of 168, and holes at the end close to the same
  bytes. A look's entries go to the front of that zone (cache_for), before hers, so a look entry the game then
  empties there (an NPC hair it doesn't draw on her, Debora's or Cecilia's, which #427 had written before) leaves
  exactly that, and so would a cap she takes off in the game. Reproduced on SARC0000, SARC0000 (2) and SARC0001 by
  writing a look and emptying its entries in place (tests/test_lucianpc_162.py); no save on hand has such a hole in
  its second zone (neither player's save is on hand), so that the game empties them there too is inferred from the
  first zone.
  Now a first write is also written when the way back gives the game's entries back with those holes closed
  (closed()): every entry of the cache kept in its order, entries 0-11 and 22 as they are, only the game's empty
  entries (EMPTY_ENTRY, byte for byte) moved to the end of the zone or dropped past entry 22. Taking the look off
  (Put back, 'own') then gives that cache, so the save comes back with the same entries but its holes closed, the
  way all 330 of those caches are laid out; everything else as before. Any other way back that isn't exact (an
  empty entry written otherwise, a kept-copy restore over Niko's entries) still skips the entries, as before. Not
  tested on a console yet.

LOOKS FROM COMMUNITY SAVES (1.59.1, nikonicole; COMMUNITY below)
  A community "play as" save nobody has confirmed in the game yet, written the way that save holds it, exactly as the
  confirmed looks are (CW): its look kits in the look records, its drawn pieces and clothes in the worn record ('outfit'
  is a part of these looks too), the save's own render-cache entries in its order (entries 12-21 as the save has them,
  the rest past entry 22, as for the confirmed looks) and both outfit pointers. They replace the generated look of the
  same character ('cw': written the working-save way; 'community': from a community save; never 'confirmed', never
  PROVEN: the page says "Not tested yet" and "From a community save"). The player's own skin, eye caps, teeth and hair
  colours stay as for every other look (keeps_own), and Jason's barber hairstyle row stays, as the save keeps it.
  A look's own cache entries are written for that look only: where one is for a kit another look also wears and the
  bytes differ, the other look keeps its own (COMMUNITY_CACHE holds only the entries no built one has).
  The 1.59.1 save, "Niko Bellic + Nicole" (1djj's "Niko project", PS5, shared on Discord #share-saves 11 Dec 2026,
  thread 1581064878557503538; the owner's saves/SARC0000 (5), sha256 28a3d591...):
  * Lucia as Nicole (cs_nicole): byte for byte the Nicole of 1djj's earlier "Niko project nicole save" (thread
    1580993976826335454): Nicole's head, eyes, lashes, brows (ed030e9a, one of Lucia's own brows kits), hair and its
    colour, hands, feet, skin overlays, body-shape controls and skin kits on Mandy's make-up (bdee046e, a28df068),
    complexion 14e0819e, build and shape controls, in her three look records; worn: those drawn pieces and her
    clothes (cropped pants, nose ring, rings, bracelet, necklace, watch, sneakers, tank top); 45 cache entries, every
    look entry as the every-item rule builds it from the game's data. The generated `nicole` had the same head, eyes,
    lashes, hair, hands and feet (the same six cache entries, byte for byte) but none of her skin, make-up, build or
    clothes. Her own-brows entry the save caches is left out (the player's own kits get no entry here).
  * Jason as "Niko Bellic": Kodak's (cs_tal_kb) head 443db09c, eyes 8473d44f, hair c19cac13 and brows 95ca904f kits
    (as dreamsxxss's Kodak-dreads file holds them), whose render-cache entries draw Niko (cs_hitman): each is the entry
    of Niko's own head 170f2941, eyes 8ef98587, hair 053530ba or brows 934d0ddf with the kit id changed; with Niko's
    hands 8c352341, feet 6326fdcb, brows 29cc4614, groom kit c03ab001 and clothes (cargo pants, polo, track jacket,
    sunglasses, c13e6c56), and the Kodak file's build, complexion, skin kits and overlays. So the look records name
    Kodak's face and the cache draws Niko's: if the game rebuilds the cache from the kits, Kodak's face may show. The
    generated `hitman` (Niko's own head, eyes, hair and brows kits, players reported it buggy) is replaced. The save
    also wears and caches Jason's own eye caps, teeth and a hair colour (SG-style entries): left out, as his own.
  No player has confirmed the save in the game (Discord, 11 Dec 2026 21:44-21:52Z: reposts and requests only).
  1.60.0 (testedflips): players have since seen our Nicole in the game on a PS5 (PLAYER_CONFIRMED, 12 Dec 2026), with
  scars and smudged make-up some of them noticed: the look stays "From a community save", now "Confirmed by players".
  1.60.0 (nikolook): Niko Bellic is now the confirmed recipe below; the 1.59.1 write stays known (LEGACY) so a save
  written with it still reads as Niko Bellic and every other look and 'own' still take its pieces out.

NIKO BELLIC CONFIRMED ON PS5 (1.60.0, nikolook; a community-confirmed recipe (PS5), engine/nikolookdata.py,
  tools/gen_nikolook.py)
  Seen on a PS5 after loading the edited slot by hand from Load Game (a normal start showed Jason): Niko's face,
  glasses, trousers and shoes with Jason's own T-shirt. Jason stays player_jason; the donor cs_hitman (model 7d9325cc,
  outfit 253513d2) is only where the kits come from. Written exactly as the recipe holds it (RECIPE, 'whole': the parts
  can't be picked apart, the page says so):
  * the outfit records 3db5f65a and its copy 2750d0b2 get the same 34 kits, the worn record 9d26590d 20 kits (Niko's
    head 170f2941 third, Jason's T-shirt afec22c6 last; the donor jacket 8b73b08d and undershirt e56230f8 left out: a
    test with the jacket showed the face with no top), 13cbed55 the 34 and four story extras (Niko's clothes and the
    T-shirt), each kit in state 44e21c90; the lists already replace seven of Jason's kits by slot (REPLACED). Every
    other kit of his in those records goes (his own unknown kits the lists hold stay), the other records stay;
  * both outfit pointers on 9d26590d, bCachedArmourValues true where present, and the sweat and dirt of RPGData
    ($0x86a96822: 0a320cad, 7f35453e, 00621e80) cleared;
  * the render cache $0xcabbe057 becomes the recipe's array, text for text (12 entries, then 15 empty ones; repeated
    keys and 64-bit references kept: it is spliced in, never parsed and written again; sha256 889563087a0f...);
  * the director rows (ScriptSaveBlock 20c37cf5 / 45a134ec / b77ca06f, AppearanceDirectorSlotSaveData) of Jason
    (CharacterHash 120274932) become the recipe's two rows at the place of his first one (at the start without one);
    the other owners' rows stay. A save without the section gets the rest, and the log says so;
  * his barber hairstyle row (68146fbf) goes, with cut_style (items.py's Remove: every column, Items renumbered,
    (row << 4) | 1 kept, the parent list checked). Where the recipe would also take several rows or a row with others
    under it, ours leaves them (the log says why), as for every look.
  Where 2750d0b2 or 13cbed55 is missing it is left out; 3db5f65a and the worn record must be there (looks_layout).
  The way back: read()'s 'own' keeps, for Jason, 'whole': the recipe's records that hold no head (an empty 13cbed55),
  the cache as its text, the four field values and his director rows with their places. "Put back" writes each back
  where the save still holds what the recipe wrote, so the file comes back byte for byte; without that copy ('own',
  or a copy kept before 1.60.0) the records, the worn record and the pointers go back as for every look, the recipe's
  cache entries become empty ones, and the director rows and fields stay. The same edit again changes nothing.
  Offered as "Confirmed on PS5 (community)" (PLAYER_CONFIRMED) with the note to load the edited slot.

KODAK'S CHAIN (1.60.0, kodakchain; Discord: players use the Kodak look on Jason, it works, but he keeps his own clothes
  and Kodak's chain doesn't show; threads 1581155119725289502 and earlier)
  A generated look (Kodak among them) writes the face, hair and body only: its outfit was never written into the worn
  record ('outfit' was a CW look's part), and its "Add the outfit to a free slot" is off since npcslot (every piece of
  Kodak's outfit is his own ped data). So Jason keeps the clothes the worn record holds: the game overrides nothing.
  Kodak's chain is the kit 958612ae (drawable necklacependant_mr1_069_large_ws03_full, state base, kit layer 4a2f7f1d,
  the neck layer of two of Jason's own catalogue chains): a garment, not a prop, in all four of cs_tal_kb's listed
  outfits, and drawn by no other ped. No item database catalogue holds it (catalog_sp, catalog_shop_sp, the awards and
  unlocks catalogues; not items.ITEMS), so it is NPC-only: no wardrobe item, no saved-outfit slot (slot_wearable). The
  three Kodak community saves (research/swapsaves-159: Kodak + Mandy, Kodak dreads + Andy twice) wear it in Jason's
  worn record 9d26590d with a render-cache entry, and that entry is the one tools/gen_charlookscache.py builds from the
  game's data, byte for byte (the other pieces of his outfit aren't: two carry a runtime field, four differ from the
  rule). So a look may name pieces of its own outfit (LOOK_PIECES) that its 'outfit' part wears the working saves' way:
  in the worn record after the look's drawn pieces, each with its built cache entry (past entry 22), and both outfit
  pointers. A catalogue piece of the player's on the same slot (Jason's necklaces, a94cdcc3) comes out of the worn
  record with it; his other clothes stay. Any other look, the look without 'outfit', 'own' and a restore take the
  piece back out (WORN_KITS); the kept copy puts his necklace back. Not tested on a console: the page says so.

NIKO'S RAID PIECES (1.62.0, nikoraid; Discord, beigola, thread 1581858687155306578 "trying to give niko's outfit":
  render-cache entries for the pieces of Niko's coa_raid_00 outfit, with their GarmentPreset, Palette and tints)
  coa_raid_00 is the third listed outfit of cs_hitman (the wardrobe research's outfits.json and outfit-kits.json):
  glasses c726c0cf, the chain 708d30f7 (necklacechain_mr1_015, state f9c6ddd4), the Cuban shirt bc9e8ce4
  (shirtcuban_mr1_002, state d0e9dcbf), the tank top e9b04016 (tanktopcasual_mr1_009), the watch e6303fc8
  (watchcasual_mr1_001), the cargo trousers 0e88fd75 and the boots fcba3b82. coa_raid is a script of Operation
  Savage Glory (missions.py). None is in an item catalogue (NPC-only), no save on hand wears or caches one.
  tools/gen_charlookscache.py builds the entries of three of them from their f795e8ba records and template chains,
  as for Kodak's chain: the chain (palette 2071bb12, tints 59 59 59, kit layer 4a2f7f1d: Jason's neck layer, slot
  a94cdcc3), the tank top (GarmentPreset ef9954b7, kit layer 15793985: that of 31 of Jason's catalogue tops in slot
  025dd593, the recipe's T-shirt afec22c6 among them) and the watch (palette 2071bb12, tints 41 10 28, kit layer
  eaac68c0, slot 01add2ee). The shirt is left out: its record is there (GarmentPreset 453dcb4c), but every state of
  its base template 4ef3fd7d carries 3b7601de, where the game writes its run-time memory (research/npcreskin/04
  section 3, the same reason Niko's track jacket and polo are out of the recipe), so no entry can be built for it.
  The Niko look is the recipe confirmed on a PS5 (below), written whole, so these pieces never change it unless the
  pick asks for them ('addPieces': True, RECIPE_PIECES): then the recipe's worn record goes in without the player's
  catalogue pieces on the slots they take (Jason's T-shirt) and with the pieces after it, in coa_raid_00's order, and
  the recipe's cache with their entries in its first empty places (entries 12 to 14, where cache_for puts a look's
  first entries). Everything else of the recipe is as without them. Another look, the recipe without them, 'own' and
  a restore take them back out (WORN_KITS); the kept copy puts the T-shirt back. Not tested on a console: the page
  says so.

THE SKIN OF A LOOK NOBODY HAS CONFIRMED (1.60.0, npcskin; Discord thread 1581189988060762162: Bailey, Cellerica
  Cassie and Kat on Lucia show a darker or wrong skin, the four confirmed looks don't)
  A look's skin is four kinds of kit (SKIN_ROLES): the hands and feet (the arms and legs skin, layers b4d9d470 and
  e0622b84, one drawable for every fr1 or mr1 character, retextured), the complexion (tag 0d6de047, whose value is a
  skin tone of the game's table: ped_decorations' 'skin_tones', an RGB each), the skin overlays (tag 37192355 at an
  opacity, ae947435) and a skin set kit (SAVE_ROLES). Compared on the game's data (tests/test_npcskin_160.py reads it
  when it is on the machine):
  * Kat and Cellerica Cassie write the same complexion as the confirmed Mandy look (14e0819e, tone c9575610), Kat and
    Bailey the very hands and feet of the working Mandy save (806b7d17, 2d338191) with its cache entries, Cassie the
    same textures in another kit (098bb855, cd13a1a6). Bailey's complexion is 55a08b23 (tone 93a4f0ef, Jason's own
    kit). All five heads are fr1 'cau' textures (head_skins' library), Mandy's, Valentina's and Vicki's too. So no skin
    piece of these looks is missing from the write, and none is the player's own in place of theirs.
  * What can't be written: most of a character's skin detail is a list of overlays on its grooming set itself (the
    variation's own tags: Mandy 9, Bailey 6, Kat 3, Cassie 9, each at its opacity), not a kit, so no look record can
    hold it. Every look keeps the player's own overlay kits (Lucia's 11, made for her face) and her upper-body skin
    c4a50ff5 (her own texture cb95198f8a74cb70), as the working saves do; the generated looks add their own overlay
    kits at 100% on top. The complexion goes into the look records with no cache entry, as in the working Mandy and
    Sexyy Red saves (the Vicki and Valentina saves hold one for theirs; the rule builds both byte for byte, but no
    save shows that the entry changes what the game draws).
  So the data can't give a generated look the skin the character has in the game. Such a look (skin_unsure: one of
  another character with skin kits of its own, not a confirmed or community save's, not PROVEN) says so on the page
  (SKIN_NOTE), and can keep the player's own skin ('ownSkin': True with the preset, own_skin()): the look's kits of
  SKIN_ROLES stay out of the look records and the worn record (so no cache entry), and the player's own skin kits stay
  where they are (keeps_own); where a record holds none of a role (another look took them out), the ones of the look
  the game gives the player (OWN_LOOK) go in after the group (reskin). The head, eyes, make-up, hair, build and body
  shape are the look's. Not tested on a console.
  1.60.0 (piercings; vitherenegade, Discord thread 1581357668646256793: "burnt sunburn skin on various NPC swap
  characters") checked again, nothing changed: no skin value of a look is out of range or stronger than the game's own.
  The save holds kit ids only (no opacity, no blend, no tone index); every complexion a look writes is the NPC's own,
  a row of skin_tones; every overlay kit is the NPC's at the 100 its grooming set gives it (as about 34,100 of the
  game's 34,500 overlay kits are). What differs from the NPC in the game: its set-level overlays are missing (no save
  can hold them), Lucia's 11 overlay kits stay under the look's (12 to 21 in all; the most a working save shows is 15:
  monalisa 18, yolanda 21, cecilia_richardson 16, cellerica_lauren 16 pass it), and 24 of the 45 complexions lie outside
  the working saves' range (redder: bianca_celestino 9e6f2398, andrea cd7a3a1d, camila_fuentes 31cf8880,
  party_exassist 3cfc11e5, jess b0f71b86; darker: zaria_luckett eee0e7c8, yolanda 2f315a46, 1fa4f56f). Of the ~45
  overlay ids the generated looks write, only four were ever seen in a working save. The suspects are those overlays
  and the redder tones; neither is proven. All 82 such looks are skin_unsure, so the note shows and "Keep Lucia's own
  skin" takes every one of those kits out (complexion, overlays, hands and feet). A PS5 test that would tell: Kat
  (Mandy's complexion, hands and feet, plus overlays 27bedf25 and 1d8aeb5c) with and without those two overlays.

WHERE IT WRITES (PlayerAppearance 9653b39d, the character's entry, like storyhair and lookrepair)
  Every record of the character that holds a head (a kit with the role 'head' or 'eyes' in OWN or ROLES): her base look
  3db5f65a and the other looks the game keeps with her face (2750d0b2, 13cbed55, a714bf1a in 16 of 27 game-written
  saves; an outfit she has on that holds her face, 9d26590d, in one). The 11 saved-outfit slots never.
  In each, by group (face, hair, body; the page picks which): every kit of that group (her own, from her ped data, or
  her barber and story hair, or a preset's) comes out, and the preset's kits of that group go in at the place of the
  first one. A group the record has no kit of isn't added. A hairstyle or hair colour the preset puts in replaces the
  record's own, whatever group either is in (1.58.0, reskin): a look written here never holds two hair colours, which
  made the Barber's hair colour fail the whole save in 1.57.0 ("save_barber_layout / two_colours (record 3db5f65a)";
  Character looks itself never left two; the one edit that did is Character glitches (from expcodes' fork), mmchar.py, which now
  replaces a colour too). Everything else in the record stays where it was, byte for
  byte (garments, tattoos and make-up she bought, nails, first-person hands, body hair; the shop's face piercings
  go with another character's face since 1.61.0, THE PLAYER'S SHOP PIERCINGS). The outfit part is
  not written here: the page puts the character's outfit into a free saved-outfit slot through the Outfit editor (with
  "Allow pieces the game hasn't written", as the costume looks), so all its checks apply. 1.60.0 (npcslot, GitHub
  #312): only an outfit whose every piece is slot_wearable() (a catalogue item for the character); one with a piece
  only NPCs can wear ('npcOnly' in read()) is not offered, as the game left such a slot empty on a PS5.
  RESTORE: read() gives the character's look records as they are when no preset kit is in them ('own': the records and
  the file's size); the page keeps that copy (this browser) before the first look is written, and {'restore':
  {'records': {slot: [[kit, state]]}, 'size': n}} writes it back, kit for kit, and gives the file the copy's length
  again (a look can make the file longer, and an edit never makes it shorter: money._rebuild pads it with zeros; the
  restore keeps every byte of content and only drops or adds trailing zeros, money.repad). It is refused (restore_mismatch) unless each record is still there with every kit
  outside the three groups exactly as in the copy (so it is this save, and the game hasn't changed what she wears
  since), and every kit in the copy is either such a kept kit or one of the groups'. The result is the copy, byte for
  byte (the whole file, when nothing else in the edit changed it; a render cache the game left holes in comes back
  with them closed, 1.62.0: HOLES IN THE RENDER CACHE). Without a copy, the preset 'own' puts back the look the game gives the character (OWN_LOOK).
  PUT IT BACK ANYWAY (1.61.0, lookback; Discord thread 1581567596443213937, chcow1: Lucia swapped to Mandy, the game
  rewrote her look records since, "Put Lucia's own look back" refused with restore_mismatch and she was stuck as Mandy;
  dari.anis with a Vicki body and luniipaws with body sliders alike). restore_mismatch means the records changed
  outside the three groups (clothes, tattoos or make-up she got since, a record the game dropped), not that the copy
  is bad. {'restore': {..., 'anyway': True}} writes the copy's own face, hair and body (kept_look: those groups of its
  base look record) the way 'own' writes the look the game gives: the same write, already offered without a copy, with
  the player's own kits in place of OWN_LOOK's; whatever else the records, the worn record and the pointers hold now
  stays. The kept barber hairstyle row goes back where put_style takes it, else stays out (said in the log). Refused
  (restore_invalid) when the copy holds no own head or holds another look's kits. Not byte for byte: the file keeps
  its length. restore_check() tells the page before Save edits which of the two the copy can do (POST
  /api/charlooks/check), so the card offers "Put it back anyway" (with a confirm), the look the game gives, or the
  other ways back (an earlier download, the Barber, the body sliders).

WHAT IT CHANGES ({'experimental': True, 'lucia': {'preset': id, 'parts': ['face', 'hair', 'body', 'outfit'],
                  'ownSkin': True (any look that brings another character's skin, own_skin_strips: 1.60.0 for an
                  unsure look, 1.63.0 for a confirmed look too as an opt-in), 'addPieces': True (a recipe look with
                  RECIPE_PIECES only, 1.62.0), 'redraw': True (EXPERIMENTAL FIRST-ZONE REDRAW, vickiredraw2-164: a
                  confirmed look in REDRAW_ZONE1 only; OFF by default)} |
                  {'restore': {'records': {...}, 'size': n, 'worn': {'active', 'last'}}}, 'jason': {...}})
  The kit lists of the records above and, for every look but a story disguise (and to take one off), the worn record
  9d26590d, the render cache and the two outfit pointers; nothing else. 1.60.0 (nikolook): Niko Bellic's recipe also
  sets bCachedArmourValues and RPGData's sweat and dirt, Jason's director rows and his barber hairstyle row (NIKO
  BELLIC CONFIRMED ON PS5), and "Put back" with the kept copy's 'whole' puts each back. 'outfit' is a confirmed look's part, or a
  look's with LOOK_PIECES (1.60.0: Kodak's chain); without 'parts' a confirmed look writes all four. Checked before
  writing: the section parses to the old one with exactly the planned kit lists, every other section is byte for
  byte the same, and the same edit again changes nothing. A save whose records already hold the chosen look is left
  as it is.

CUSTOM HASHES (1.62.0, anyhash-162; engine/charlookshash.py has the rules)
  {who: {'custom': [{'part', 'hash', 'slot', 'anyway'}], 'hashes': [...]}}: one kit the player types on one part of
  the look (head, hair, hair colour, brows, Jason's beard, make-up or skin overlay, skin tone, tattoo, or a piece of
  the outfit worn), written as a preset's kit of that part is: in place of the part's kit in every look record that
  holds a head (beside the others for make-up and tattoos), in the worn record with its render-cache entry and the
  two pointers when the part is a drawn one, nothing else. A hash the repo knows as another part or for the other
  body is refused, one it doesn't know needs 'anyway'. With a look or sliders in the same pick, apply() writes those
  first and the hashes in a second pass. 'hashes' (the page's list of hashes written before) goes with a look, 'own',
  "Put it back anyway" and the restore, so the way back takes them out and the exact restore checks the copy without
  them (kept()).

REFUSED (FeatureError, nothing written)
  experimental_off (the edit doesn't carry 'experimental': true), bad_request, not_offered (an unknown preset, or one
  for the other body: "that look is Jason's"), looks_layout (the character's entry or looks can't be read, or a record to
  change holds a kit not written the game's way; the record as the detail), no_look (no record of theirs holds a head),
  restore_mismatch, restore_invalid (PUT IT BACK ANYWAY), verify_failed.
  Never because of the render cache (1.58.0, looksfix): a cache that is missing, shorter than the game's 23 entries,
  holds an entry not written the game's way, or is laid out so that taking the look off couldn't give it back byte for
  byte (or, since 1.62.0, with only its holes closed: HOLES IN THE RENDER CACHE) is left as it is; the look, the worn record and the pointers are still written, and the log says why
  ('cacheSkipped', 'note': CACHE_SKIP; the job's log, Show details). 1.57.0 refused the whole edit (looks_layout
  'cache').
"""
import contextlib
import contextvars
import json
import os
import re

import barber as BB
import barberdata as BD
import charlookscache as CC
import charlooksdata as C
import charlooksnpc as NPC
import charlooksworn as CW
import forcelooksdata as FLD
import featurelib as fl
import garmentdata
import guns
import hairdata
import items
import money
import nikolookdata as NK
import outfitdata as D
import player as P
import storyhair as SH

FEATURE = 'charlooks'
LOOKS, K_OUTFITS, K_SAVED, K_KITS, K_KIT, K_STATE = P.LOOKS, P.K_OUTFITS, P.K_SAVED, P.K_KITS, P.K_KIT, P.K_KIT_STATE
BASE = '%08x' % P.KIT_BASE
WHO = ('lucia', 'jason')
GROUPS = ('face', 'hair', 'body')
OUTFIT_SLOTS = frozenset(int(x, 16) for x in D.OUTFIT_SLOTS)
GROUP = {'head': 'face', 'eyes': 'face', 'eyecaps': 'face', 'teeth': 'face', 'brows': 'face', 'lashes': 'face',
         'overlay': 'face', 'complexion': 'face', 'decal': 'face',
         'hair': 'hair', 'haircolour': 'hair',
         'hands': 'body', 'feet': 'body', 'build': 'body', 'shape': 'body', 'tattoo': 'body'}
HEAD_ROLES = ('head', 'eyes')
KIT = SH.KIT                                              # {"$0x65121749":{"$data":"0x<kit>"},"$0x3eaddcd7":{"$data":"0x<state>"}}
HEX = re.compile(r'^[0-9a-f]{8}$')


def AH():
    """charlookshash (1.62.0, anyhash-162: custom hashes), imported when first used (it imports this module)."""
    import charlookshash
    return charlookshash


# The look the game gives each character, for 'own' (no copy kept): the role kits of the base look 3db5f65a that 21 of
# the 27 game-written saves of research_scratch/player-model/saves.txt hold (Lucia: the same 17 face and 4 body kits in
# all 21; Jason: the same 17 face and 2 body kits, hairstyle cce8414e and five colour kits in 21). Lucia's hairstyle in
# those saves is one she bought (a barber item), so hers is her default story ponytail c3705dc9 in the story colour
# b9691420 (storyhair.py), with the two strand colour kits all 21 hold.
OWN_LOOK = {
    'lucia': {'face': ['adb206b7', '9b098d4e', '144e6ee3', '9a20772d', '2e50b2e8', '5305781b', '9df06b83', '446b58a5',
                       '57a44e85', '6b138f66', '568c336a', '311dcee0', '20b0fcc8', '117d2b10', '09ee558b', '3556a951',
                       'c59b1098'],
              'hair': ['c3705dc9', 'b9691420', '776b20b8', '72c83830'],
              'body': ['07d27af3', '492eee75', 'c4a50ff5', '5ba5864b']},
    'jason': {'face': ['bf43d9dd', '90355d25', '1ffa54dc', '9bb292b4', '025f155a', '1f9f4954', '0a10293e', '404369b4',
                       '4763f298', '879757f2', '97cea2b6', '9b355f82', 'af03009b', 'af85056d', '55a08b23', '32fe9e34',
                       'b543c553'],
              'hair': ['cce8414e', '1aa4451f', '38c92bd2', 'bb795106', 'bdbfef4d', 'ca00e972'],
              'body': ['b9bab173', '25789079']}}
# Outfit pieces are written by the Outfit editor, which refuses a StateName the game writes for no garment of hers
# (bad_state); a piece in such a state (Vicki's shorts 3b8f741e, her nose piercing 9dbbfb97) is left out of the outfit
# the page adds, and the page says so.
OUTFIT_STATES = frozenset({BASE, '0ca9532a', '1e2f0834', '9ed83011', 'a03cdd16', 'cf0f312f', '7374b376', 'f8a80346'})
# Looks confirmed by working saves (CW, see "WHAT A WORKING SAVE HOLDS" above): the outfit she wears, the entry's two
# outfit pointers and its render cache, and what such a look keeps of her own.
WORN = 0x9d26590d                                          # the record the working saves wear (not a saved-outfit slot)
K_ACTIVE, K_LAST, K_CACHE = '$0x6a7e136d', '$0x8272bc03', '$0xcabbe057'
PARTS = GROUPS + ('outfit',)                               # 'outfit': the look's clothes in the worn record (CW looks)
CACHE_A, CACHE_B, CACHE_N = 12, 10, 23                     # the cache: 12 entries, 10 entries, 1 entry (every game save)
EMPTY_ENTRY = (b'{"$0x65121749":{"$data":"0x00000000"},"$0x080eec39":{"$data":"0x00000000"},"$0xebacf18c":[],'
               b'"$0xb53667be":{"$data":"0x00000000"},"$0x5ecf9331":{"$data":"0x00000000"},"$0xc4d75d79":255,'
               b'"$0xf4fb3dec":255,"$0xab5d2a85":255,"$0xa41d353b":15,"$0xe13ebaf8":{"$data":"0x00000000"},'
               b'"$0x12f85293":[],"$0x9a289423":[]}')
KEEP_ROLES = frozenset({'overlay', 'eyecaps', 'teeth', 'decal', 'tattoo'})   # her own kits of these roles stay (CW)
KEEP_KITS = frozenset({'c4a50ff5', '776b20b8', '72c83830'})  # her upper-body skin and her two strand colours stay (CW)
# 1.59.0 (jasonlook, GitHub #331): what every other look keeps of the player's own, the way the working saves of each
# character do (module docstring, THE PLAYER'S OWN SKIN STAYS): Lucia what her confirmed looks keep (KEEP_KITS); Jason
# every hair colour kit of his own (his strand colours: the Hulk save keeps six, the Kodak and Raymond saves three and
# two) and the barber's hair colour and beard colour kits he wears (OWN_BARBER: kept unless the look brings its own)
OWN_KEEP = {'lucia': KEEP_KITS, 'jason': frozenset(k for k, r in C.OWN['jason'].items() if r == 'haircolour')}
OWN_BARBER = {'lucia': (), 'jason': ('colour', 'beardColour', 'shade')}
# 1.63.0 (vicki1to1; Discord thread 1581871338828603516, dari.anis and "a lot of us", GitHub #400): the confirmed Vicki
# look is the full-body Vicki save (SARC0007). That save writes Vicki's own upper-body skin 0e906361 and holds NO
# c4a50ff5 (Lucia's own upper-body skin); count on SARC0007 is 0, against 3 in the Mandy save. Vicki's upper-body
# tattoos are drawn on her own skin, so keeping Lucia's c4a50ff5 (as KEEP_KITS does for the Mandy-body looks) left two
# upper-body skin kits in her records and the game drew Lucia's, hiding Vicki's skin and its tattoos. So the Vicki look
# alone does NOT keep c4a50ff5: her own skin and its tattoos carry, as the working save holds them. Her strand colours
# (776b20b8, 72c83830) are still kept, and every other look (Mandy, Sexyy Red, Valentina, the generated looks) is
# unchanged. {(who, id): kits of the player's own this look does not keep though KEEP_KITS/KEEP_ROLES would}.
DROP_OWN_KEEP = {('lucia', 'vicki'): frozenset({'c4a50ff5'})}
# 1.63.1 (vickibody; Discord thread 1581871338828603516, dari.anis and "a lot of us", GitHub #400/#424): dari reported
# the Vicki look still loads with the wrong body shape (the previous, fuller body) and a stray arm mark. The confirmed
# full-body save (saves/SARC0007) holds three body kits in Lucia's base look record that charlooksworn lacks, because
# the game's data gives them no role, no drawable and no render-cache entry, so tools/gen_charlooksworn.py cannot tag
# them: Vicki's own body shape control 4f23a9d1 (a bodysliders layer kit the body apply was stripping, so the game kept
# drawing the previous shape) and her two further shape controls dd500b66 and 1da907af. The generated file stays as the
# generator writes it; these go in over the top so the Vicki body matches the confirmed save (4ddc4266 and the Mandy
# base decal d7ecebfc then map to Vicki's own body instead of drawing as a stray mark). {(who, id): body kits added to
# the look's body group}. EXPERIMENTAL: this changes save bytes and is not console A/B confirmed yet (LOOK_NOTES).
LOOK_BODY_EXTRA = {('lucia', 'vicki'): ('4f23a9d1', 'dd500b66', '1da907af')}
OWN_ONE = ('eyecaps', 'teeth')                             # one per look: the look's own one, when it brings one, replaces it
# 1.62.0 (vickihair-162; module docstring, VICKI'S HAIR COLOUR): a hair whose working-save entry carries the hair
# data's fixed tint (Tint0, Tint1, Tint2 = 0) was written with 255, on the theory that 0 is a fixed black and 255 lets
# the look's hair colour kit (or the Barber's) show. Vicki's bun 49ac91c5 was the only such hair.
# 1.64.0 (vickihair-164; Discord thread 1581871338828603516, dari.anis on a PS5, with screenshots): that theory was
# WRONG for Vicki. Her bun's own render-cache entry carries a TWO-tone palette (two colour layers 0x44e21c90 + 0x612d31ea
# and a $0x12f85293 palette): her real MAGENTA-over-BLACK hair. At its confirmed-save tint 0 (the exact bytes the proven
# game-drawn Vicki save SARC0007 holds - verified from the save: the bun is 0,0,0 there) that two-tone draws and her
# tattoos render. Writing 255 makes the game OVERRIDE the two-tone with the external Light Blonde colour kit 18661102 in
# her look records: she comes out SUNBURNT + BLONDE with NO tattoos - the wrong hair dari reported ("make the magenta and
# black the main hair for vicki and not the blonde"). So HAIR_TINT is now EMPTY: the bun is written with its own tint 0
# again, byte-identical to SARC0007. This is a pure correction back to the confirmed save, not a new unconfirmed output.
# 18661102 stays in the look records exactly as SARC0007 holds it - it has NO render-cache entry, so it is never the
# drawn colour; the lever was the tint, not the kit list. tinted()/hair_tints() stay as the (now inert) machinery.
HAIR_TINT = frozenset()                                    # was {'49ac91c5'}; see the 1.64.0 note above
_TINT0 = b'"$0xc4d75d79":0,"$0xf4fb3dec":0,"$0xab5d2a85":0,'
_TINT255 = b'"$0xc4d75d79":255,"$0xf4fb3dec":255,"$0xab5d2a85":255,'


def tinted(kit, e):
    """A render-cache entry (bytes) with 255 in its three tints when it is a HAIR_TINT kit's entry holding 0 there.
    HAIR_TINT is empty since 1.64.0 (vickihair-164), so this is currently a no-op for every kit."""
    return e.replace(_TINT0, _TINT255) if kit in HAIR_TINT and e.count(_TINT0) == 1 else e


CW_CACHE = {k: tinted(k, v.encode()) for d in CW.LOOKS.values() for k, v in d['cache'].items()}
CW_LOOK = {k for d in CW.LOOKS.values() for g in GROUPS for k, _ in d[g]}
CW_OUTFIT = {k for d in CW.LOOKS.values() for k, _ in d['outfit']}
CW_NOTE = 'Matches a save confirmed working on PS5 and Xbox.'
# 1.59.0 (testedbadge, GitHub #331): the looks proven on a console, the one list the page's "Not tested yet" goes by
# (read()'s 'tested', the change log's 'tested'). Only the four working saves' looks on Lucia; nobody has a working Jason
# save yet, so every Jason look is untested, and so is every other look, hand-made ('game', 'pick', 'story') or
# generated. A look joins this list only when a console has shown it; what a look writes doesn't depend on it.
PROVEN = frozenset({('lucia', 'mandy'), ('lucia', 'vicki'), ('lucia', 'tal_sr'), ('lucia', 'valentina')})


def proven(p):
    """A look proven on a console (PROVEN): the page shows every other look as "Not tested yet"."""
    return (p.get('who'), p.get('id')) in PROVEN


# 1.59.0 (npcswap): looks players have reported working in the game (Discord, GitHub) that no console of ours has shown:
# {look id: {'platform': 'PS5' | 'Xbox' | 'PS5 and Xbox', 'note': what they saw, 'source': where it was reported}}, and
# 'who' ('lucia' or 'jason') where the id is on both. read() and generated() carry an entry as 'playerConfirmed'; the
# page's NPC swap tags the look "Confirmed by players" and lists it under the filter of that name, and the change log
# says 'players'. A look on PROVEN stays "Proven on PS5/Xbox". Empty until the reports are checked; what a look writes
# doesn't depend on it.
# 1.60.0 (nikolook): 'label', when given, is the page's tag in place of "Confirmed by players".
# 1.60.0 (testedflips): the Discord scan of 5 to 12 Dec 2026 (dev_scratch/research/tested-matrix.md, NPC looks): a look
# joins only with at least two players who saw it in the game on a PS5 after the 1.59.0 Jason fix, and no report of
# that look failing since. Andrea on Lucia: sayfifty ("RAUL AND ANDREA DOES WORK", PS5, screenshot) and profentleaner
# ("my lucia is still andrea", PS5). Dre'Quan on Jason: im.fam ("dre'quan works", PS5, screenshot), profentleaner ("i
# can turn jason into de quan") and doixmegatron (thread 1581122899807313971, after a second load; platform not said).
# Nicole on Lucia (the community look): sayfifty, nametape ("nicole works on ps5", screenshot) and raylynx; raylynx and
# sixsen7 see scars and smudged make-up on her, which the note says. Left out, mixed or one player only: Kodak (face and
# wicks show for most, several "loaded as Jason"), Raul (no beard, a deep tan), Cal and Niko on 1.59.x (body only),
# Roxy and the Final Chapter guard and boss (one player each).
# 1.62.0 (dreswap): Dre'Quan on Jason left out again: two players on 1.60.x/1.61.0 (asapd4, thread 1581830294435139798;
# nuttinginher, thread 1581861546202505277) saw only his hair go on and Jason's beard come off, with Jason's own face
# ("it's just jason but bald"), so the look is mixed. What it writes is byte for byte what 1.59.x wrote when it was
# confirmed (head, eyes, brows, lashes and hair, each worn with its render-cache entry), so nothing in the write went
# wrong; the face part the game didn't draw on their first load. LOOK_NOTES says so on the look.
PLAYER_CONFIRMED = {
    'hitman': {'who': 'jason', 'platform': 'PS5', 'label': 'Confirmed on PS5 (community)',
               'note': 'Load the edited slot from Load Game to see it', 'source': 'a community-confirmed recipe (PS5)'},
    'andrea': {'who': 'lucia', 'platform': 'PS5', 'note': '',
               'source': 'Discord #general, 12 Dec 2026: sayfifty, profentleaner (PS5, 1.59.x)'},
    'nicole': {'who': 'lucia', 'platform': 'PS5', 'note': 'Some players see scars and smudged make-up on her',
               'source': 'Discord, 12 Dec 2026: sayfifty, nametape, raylynx, sixsen7 (PS5, 1.59.x)'},
}


def player_confirmed(p):
    """The players' report of a look (PLAYER_CONFIRMED) as read() gives it, or None."""
    e = PLAYER_CONFIRMED.get(p.get('id'))
    if not isinstance(e, dict) or p.get('id') == 'own' or (e.get('who') and e['who'] != p.get('who')):
        return None
    out = {k: str(e.get(k) or '') for k in ('platform', 'note', 'source')}
    return {**out, 'label': str(e['label'])} if e.get('label') else out


def _players(entry, p):
    """read()'s entry of a look, with 'playerConfirmed' when players have reported it working."""
    pc = player_confirmed(p)
    return {**entry, 'playerConfirmed': pc} if pc else entry


# 1.58.0 (npcall): the game's other people on the players' bodies, generated from the game's ped data for every ped
# model of a PS5 mod menu's ped list (tools/gen_charlooksnpc.py, engine/charlooksnpc.py; the hand-made looks of
# charlooksdata stay as they are and come first). Never tried on a console: 'gen' tells the page so. A 'people' look is
# one face of a model of many people (the game's ambient peds), face and hair only: the player's own body stays.
# 1.59.0 (jasonlook): two kits of Farm Monster Man's (cs_kyle_monster) listed outfit that the game-written Hulk save
# holds in Jason's look records and the generated look lacked (SAVE_LOOKS): a body decal (layer dca820f7, decorations
# only), worn and cached; and a skin set kit (tag 179c8d5c), held only
SAVE_ROLES = {'17438c7f': 'bodydecal', '3ad03430': 'skinset'}
GROUP.update({'bodydecal': 'body', 'skinset': 'body'})
# 1.63.1 (vickibody; Discord thread 1581871338828603516, dari.anis and "a lot of us", GitHub #400/#424): two body-shape
# control kits the confirmed full-body Vicki save (saves/SARC0007) holds in Lucia's base look record. They carry no
# render-cache entry, no drawable and no role in the game's data, so tools/gen_charlooksworn.py could not tag them and
# charlooksworn left them out of the Vicki body group (LOOK_BODY_EXTRA puts them back). Giving them the body role
# 'shape' puts them in the body group so a body apply replaces the record's copy with the look's once, with no
# duplicate on a reapply (reskin). Vicki's own shape control 4f23a9d1 is already 'shape' (a bodysliders layer kit).
VICKI_BODY_ROLES = {'dd500b66': 'shape', '1da907af': 'shape'}
ROLES = {**{k: r for r, ks in NPC.ROLES.items() for k in ks.split()}, **C.ROLES, **SAVE_ROLES, **VICKI_BODY_ROLES}
# 1.58.0 (playaswrite): every look is written the way the working saves hold one (see "EVERY LOOK THE WORKING SAVES'
# WAY" above): the drawn pieces of the other character, in this order, also go into the outfit the character wears,
# each with the render-cache entry built from the game's data for it (charlookscache.py, tools/gen_charlookscache.py).
WORN_ROLES = ('head', 'eyes', 'hands', 'feet', 'lashes', 'hair', 'eyecaps', 'teeth', 'overlay', 'decal', 'tattoo')
ZONE_ROLES = ('head', 'eyes', 'hair', 'hands', 'feet', 'lashes', 'eyecaps', 'teeth')   # cache entries 12-21 first
# 1.59.0 (jasonlook, GitHub #331): Jason's looks also wear their brows (his 'brows' kits are beards and stubble too), in
# the order of the game-written Hulk save, the one working Jason save the game wrote: worn hair, brows, feet, hands,
# head, eyes, body decal; cached hair, brows, head, eyes, feet, hands, body decal from entry 12 (module docstring,
# BROWS AND BEARDS). Lucia's working saves wear no brows, so hers stay as they are.
JASON_WORN_ROLES = ('hair', 'brows', 'feet', 'hands', 'head', 'eyes', 'bodydecal', 'lashes', 'eyecaps', 'teeth', 'overlay',
                    'decal', 'tattoo')
JASON_ZONE_ROLES = ('hair', 'brows', 'head', 'eyes', 'feet', 'hands', 'bodydecal', 'lashes', 'eyecaps', 'teeth')


def worn_roles(who):
    return JASON_WORN_ROLES if who == 'jason' else WORN_ROLES


def zone_roles(who):
    return JASON_ZONE_ROLES if who == 'jason' else ZONE_ROLES


# 1.59.0 (jasonlook): a generated look written the way a working community save holds it, kit for kit (its look records'
# kits of the other character, in the save's order within each group). Farm Monster Man from the game-written Hulk &
# Vicki Xbox save (research/swapsaves-159, the owner's saves/0000-Save Game Data): its brows, head, eyes, eye caps and
# teeth (Jason's own two, as the save has them), complexion e7a02faa, hair 44c7c716 without the character's two strand
# colours (the save keeps Jason's own colours instead), feet, hands, body decal 17438c7f and skin set 3ad03430.
# e5073914, a second skin set kit, is in two of the save's three look records only, and left out. The look stays
# generated and "Not tested yet": the save is the game's, this write isn't.
SAVE_LOOKS = {
    ('jason', 'kyle_monster'): {'face': ['f859b0c3', '01cf8d8c', '647fada3', 'bf43d9dd', '36b6a071', 'e7a02faa'],
                                'hair': ['44c7c716'], 'body': ['fb235731', '47c590ab', '17438c7f', '3ad03430']},
}
# 1.60.0 (kodakchain): pieces of a look's own outfit that its 'outfit' part wears in the worn record, with the cache
# entry built from the game's data (module docstring, KODAK'S CHAIN): {(who, id): {'kits': [(kit, state)], 'slots':
# the player's catalogue slots the pieces take the place of, 'label': the part's name on the page, 'note': the look's
# row, 'rest': why the rest of the look's outfit doesn't go on, said under the part (1.60.0, kodakoutfit)}}. Only
# pieces whose built entry matches a save that wears them; NPC-only, so never a wardrobe item or a slot.
# KODAK'S OTHER CLOTHES (1.60.0, kodakoutfit; Discord, 1.59.5 PS5: "the only thing greyed out you can't choose is the
# outfit", threads 1581342451942166562 and 1581155119725289502): cs_tal_kb's outfit is six pieces, every one in no
# item catalogue (NPC-only): the chain, the T-shirt 475ae5b8 (tshirtcrewneck_mr1_041), the cargo shorts bce094ab
# (shortscargo_mr1_003), the sneakers ab7d33b3 (shoessneakers_mr1_021, state 1e2f0834), the watch d75a6e61
# (watchcrowex_mr1_000) and the rings 460be6f4 (ringsmulti_mr1_000, state 13627dc6). The Kodak + Mandy community save
# wears all six with a render-cache entry each, but that save is SG-style (made with a tool, not written by the game;
# the sneakers' entry is 0xff1d1d1d in it and 0xFF1D1D1D in the two other Kodak saves), and the rule that builds the
# entries from the game's data gives the chain's byte for byte and none of the five others (kodakchain). So they stay
# out, the part says so ('rest'), and Wear it now (npcdress.py) dresses Jason over the look in clothes he can buy,
# with the chain kept on.
LOOK_PIECES = {
    ('jason', 'tal_kb'): {'kits': [('958612ae', BASE)], 'slots': ('a94cdcc3',),
                          'label': 'Kodak’s chain, in the outfit he wears',
                          'note': 'Kodak’s chain can go on with this look: tick it under What to change. It goes '
                                  'into the outfit Jason has on, in place of a necklace he wears there. His other '
                                  'clothes stay. Not tested on a PS5 yet.',
                          'rest': 'Only the chain: Kodak’s T-shirt, shorts, sneakers, watch and rings are pieces only '
                                  'he wears, and Save Garage can’t check the game’s drawing data for them, so Jason '
                                  'keeps his own clothes. To change those with this look, use Wear it now with this '
                                  'look in the Outfit editor.'},
}
# 1.62.0 (nikoraid; module docstring, NIKO'S RAID PIECES): pieces of a recipe look's other outfit that the recipe can
# wear too when the pick asks for them ('addPieces': True), each with the cache entry built from the game's data:
# {(who, id): {'kits': [(kit, state)], 'slots': {kit: the player's catalogue slot it takes}, 'label', 'note'}}.
# Off unless asked: the recipe confirmed on a PS5 is written as it is without them.
RECIPE_PIECES = {
    ('jason', 'hitman'): {'kits': [('708d30f7', 'f9c6ddd4'), ('e9b04016', BASE), ('e6303fc8', BASE)],
                          'slots': {'708d30f7': 'a94cdcc3', 'e9b04016': '025dd593', 'e6303fc8': '01add2ee'},
                          'label': 'Add Niko’s chain, watch and tank top from his Operation Savage Glory outfit',
                          'note': 'They go into the outfit Jason has on, the tank top in place of his T-shirt. Niko’s '
                                  'open shirt from that outfit can’t go on: the game fills in part of its drawing data '
                                  'while it runs, so Save Garage can’t build it. Experimental, not tested on a PS5 yet.'},
}
PIECE_KITS = frozenset(k for d in list(LOOK_PIECES.values()) + list(RECIPE_PIECES.values()) for k, _ in d['kits'])
# 1.66.0 (npcrender, EXPERIMENTAL, NOT console tested): NPC-only wardrobe pieces a player can wear now on the outfit they
# have on, each with its own 0xcabbe057 render-cache entry (npcwear.py). The entries are built offline by
# tools/gen_charlookscache.py from the game's wardrobe records (GEN_CACHE -> ALL_CACHE), the same rule proven byte for
# byte against the game-written working saves; a piece whose template chain carries the 3b7601de runtime field can never
# get an entry and is never listed here. The generator reads this set so the entries are present in charlookscache.py.
# Whether a worn NPC garment with its cache entry actually draws on a retail console is UNPROVEN here (one console A/B
# per piece is the remaining gate); npcwear is gated Experimental and can only ever place an entry into an empty render-
# cache slot (it never moves or overwrites a save's own entries), so it cannot corrupt a save.
# 1.66.0 (chainrender; ~80+ Discord reports: NPC chains/necklaces/bracelets do not render when put on another ped unless
# the save already carries their render-cache entry). The reported pieces whose entry gen_charlookscache.py builds from
# the game's wardrobe records AND whose body fit is a player's (necklacechain/pendant/multi/festoon/bracelet _mr1_ for
# Jason, _fr1_ for Lucia) are added here so they are in GEN_CACHE -> ALL_CACHE and npcwear can wear them: Kodak's
# bracelet f3b237ff (mr1), the necklacependant_mr1_044 9a02f875 (S4S, labelled Raymond by one user; mr1), Sexyy Red's
# feaf853e (fr1), Roxy Silver a1f5ca2e (cs_roxy_necklacefestoon_fr1_000), Boobie Ike's 9f6df893 (necklacechain_mr1_002),
# cb5ba5db (necklacependant_fr1_005), the gold necklacemulti_mr1_000 63bdda43, and the badgepoliceofficer_fr1_001 top
# 4d64dcd4 (reported as not rendering; a top, not a chain, but fr1 and buildable). Already present and not re-listed:
# the Kodak chain 958612ae (LOOK_PIECES) and Niko's chain 708d30f7 (RECIPE_PIECES) are already in GEN_CACHE, and Roxy
# Gold 10591fb9 / Bae-Luxe d59862c3 are already here. CANNOT be made to render by this method, so left out: a5431c7e
# (the other "Raymond" hash: no f795e8ba record in the game data at all), and 2262edaf ("S4S alt": its record builds,
# but the garment is necklacependant_mo1_000 on the NPC ped body mo1, not Jason's mr1 or Lucia's fr1, so its entry is
# body-specific to an NPC and would not draw on a player character).
NPC_WEAR_KITS = frozenset({'c3eec7e4', '10591fb9', 'd59862c3',
                           'f3b237ff', '9a02f875', 'feaf853e', 'a1f5ca2e', '9f6df893', 'cb5ba5db', '63bdda43',
                           '4d64dcd4'})
# 1.66.0 (eyecolour, EXPERIMENTAL, NOT console tested in Save Garage): the eye-colour kits the "change eye colour"
# feature (eyecolour.py) can swap a character's worn eye kit to. Eye colour is baked into the eye kit (its Drawable and
# Albedo asset, not a tint), so changing colour means swapping the whole eye kit in the character's look records (the
# head set, kit role 'eyes', state 44e21c90) and giving the new kit its 0xcabbe057 render-cache entry. The entries are
# built offline by tools/gen_charlookscache.py from the game's wardrobe records, the same rule proven byte for byte
# against game-written saves; every eye kit builds (none carries the 3b7601de runtime field). Eye kits are body-specific
# (the chain root is c850c527 for Lucia, e2a58b99 for Jason); eyecolour.py only offers a kit on its own character.
# PS5-CONFIRMED BY THE COMMUNITY: swapping the worn eye kit and adding its render-cache entry changes the eye colour on a
# retail PS5 (their test: Lucia's eye kit 854153b3 -> 56fa904d gave blue, green also worked). Save Garage's OWN write
# path is not console tested yet (one console A/B remains), so eyecolour is gated Experimental. It can only ever place an
# entry into an empty render-cache slot (holes only; it never moves or overwrites a save's own entries), so it cannot
# corrupt a save. The generator reads this set so the entries are present in charlookscache.py.
EYE_COLOUR_KITS = frozenset({'9b098d4e', 'cd0b9b15', '56fa904d', '7e8e71e1', '90355d25'})
# 1.61.0 (bones; Discord: "I wanna add bones tats", "Get Bones save"): a look whose tattoos are body decals of the
# character's own outfit, not tattoo kits (tools/gen_charlooksnpc.py BALD has the data: Bones' skin set is one 160
# models share, so his tattoos aren't drawn into his skin). {(who, id): {'tattoos': the decals, 'note': the look's
# row}}. The decals go into the look records with the face group like any look's decals, so the Tattoos list's rows
# never hold them; look_tattoos() counts them, so the Tattoos list says they come with the look, and putting the own
# look back takes them out with the rest of it. Not tested on a PS5.
LOOK_NOTES = {
    ('jason', 'bones'): {'tattoos': frozenset({'2d3ce30b', 'cd07ec63', '7981f253', 'e7a05f8b', 'f53f0f66'}),
                         'note': 'Bones’s tattoos come with the Face and make-up part: they are drawn on his skin as '
                                 'part of his look, not written as tattoos, so the Tattoos list doesn’t show them and '
                                 'putting Jason’s own look back takes them off. Bones is bald in the game’s data, so '
                                 'the Hair part gives Jason his own shaved buzz cut.'},
    # 1.61.0 (baldnpcs; Discord thread 1581335730398036019 asks for "Freddie Gibbs"): the other bald characters of
    # gen_charlooksnpc BALD, the same way. Their decals' decorations have no names in the game's data and other models
    # (tattoo parlour patrons among them) share them, so the note says skin decals, tattoos or marks. 'aka': a name
    # players use that the game's text doesn't give (the game calls him Freddie), for the search only.
    ('jason', 'freddie'): {'tattoos': frozenset({'8cd5268b', 'dbea0733'}), 'aka': 'Freddie Gibbs',
                           'note': 'Freddie’s skin decals (his tattoos or skin marks) come with the Face and make-up '
                                   'part: they are drawn on his skin as part of his look, not written as tattoos, so the '
                                   'Tattoos list doesn’t show them and putting Jason’s own look back takes them off. '
                                   'Freddie has no hairstyle in the game’s data, so the Hair part gives Jason his own '
                                   'shaved buzz cut.'},
    ('jason', 'big_mike'): {'tattoos': frozenset({'3e0977fa'}),
                            'note': 'Big Mike’s skin decal (a tattoo or skin mark) comes with the Face and make-up '
                                    'part: it is drawn on his skin as part of his look, not written as a tattoo, so the '
                                    'Tattoos list doesn’t show it and putting Jason’s own look back takes it off. Big '
                                    'Mike has no hairstyle in the game’s data, so the Hair part gives Jason his own '
                                    'shaved buzz cut.'},
    ('jason', 'dardan'): {'tattoos': frozenset({'8f7da0f0'}),
                          'note': 'Dardan’s skin decal (a tattoo or skin mark) comes with the Face and make-up part: it '
                                  'is drawn on his skin as part of his look, not written as a tattoo, so the Tattoos '
                                  'list doesn’t show it and putting Jason’s own look back takes it off. Dardan has no '
                                  'hairstyle in the game’s data, so the Hair part gives Jason his own shaved buzz cut.'},
    ('jason', 'jermaine_dukes'): {'tattoos': frozenset({'67c9e614', '3e73af87', 'bd20cc39'}),
                                  'note': 'Jermaine Dukes’s skin decals (his tattoos or skin marks) come with the Face '
                                          'and make-up part: they are drawn on his skin as part of his look, not written '
                                          'as tattoos, so the Tattoos list doesn’t show them and putting Jason’s own '
                                          'look back takes them off. Jermaine Dukes has no hairstyle in the game’s '
                                          'data, so the Hair part gives Jason his own shaved buzz cut.'},
}
# 1.62.0 (dreswap): Dre'Quan on Jason, mixed reports (PLAYER_CONFIRMED): the note says what some players see and the
# step that gave doixmegatron the look (a second load). No tattoos of his.
LOOK_NOTES[('jason', 'drequan')] = {
    'tattoos': frozenset(),
    'note': 'Players report mixed results: some see Dre’Quan, others see only the hair change and Jason’s beard gone, '
            'with Jason’s own face. If Jason’s face is still there, load the same save once more.'}
# 1.62.0 (vickihair-162; VICKI'S HAIR COLOUR): her hair came out black; the row said what it took and where to change
# the colour. 1.64.0 (vickihair-164; dari.anis on a PS5): the 1.62.0 Light Blonde direction was wrong - her real hair is
# her bun's own magenta/black two-tone, and forcing it blonde made her sunburnt with no tattoos. The row now says the
# look writes her own magenta/black two-tone (as her confirmed save holds it), that the two-tone is not console-tested
# yet, and drops the Barber-colour line (the bun draws its own two-tone, not an external colour).
# 1.63.0 (vickitats-162; Discord dari.anis and others, GitHub #400/#424): players report the Vicki look loads with no
# tattoos and only a mark on Lucia's right hand. That mark is Mandy's make-up (MAKEUP_DECALS bdee046e/a28df068, the
# shared Mandy base), already surfaced in the Tattoos list and removed by the own look (mandydecal, #424). Vicki's own
# tattoo kit 4ddc4266 is written (her body group), and Lucia's own tattoos stay (KEEP_ROLES); her other tattoos are in
# her body skin. 1.63.0 (vicki1to1) then stopped keeping Lucia's own upper-body skin for the Vicki look (DROP_OWN_KEEP
# c4a50ff5, dropped_keep), so the look writes Vicki's own upper-body skin and her tattoos come across the way the
# confirmed working save (SARC0007) holds them, which did change what the Vicki look writes (666_mastema: before this
# only the lower body showed). The hair sentence was rewritten in 1.64.0 (vickihair-164); the dari.anis thanks is last.
# 1.63.0 (vickidecal; GitHub #400/#424): the Mandy base also leaves a body decal (BODY_DECALS d7ecebfc), which drew on
# Lucia as a stray arm mark that could not be taken off. It is now in the Tattoos list and removed by the own look too,
# so the row names it alongside the hand mark. Still display only; the look writes the same bytes.
LOOK_NOTES[('lucia', 'vicki')] = {
    'tattoos': frozenset(),
    'note': 'Vicki now comes with her own skin, so her tattoos carry over, and her hair is written as her own magenta '
            'and black two-tone, the way her confirmed save holds it, instead of coming out blonde. This is as close to '
            'Vicki as the save data allows (the two-tone is not tested on a console yet). To take everything off again, '
            'put Lucia’s own look back. Thanks to dari.anis for testing this with us and sticking with it.'}
# 1.63.0 (mandydecal; GitHub #424, EstVsq): the two skin decals Mandy's make-up carries (bdee046e and a28df068, a mark
# on the right hand among them). The community Mandy save and the Lucia looks built on it (Mandy, Sexyy Red, Valentina,
# Vicki and Nicole) draw them in the Face and make-up part, in the look records' face group, not as tattoo kits (their
# role is 'decal'), so the Tattoos list never held them and no button took them off. They are a look's body decals of
# exactly the kind the bald NPCs' are (LOOK_NOTES), so look_tattoos counts them the same way: the Tattoos list now
# surfaces them and putting Lucia's own look back takes them off with the rest of the look. The looks still write them
# unchanged, as the working saves confirmed them; nothing else about the written look changes.
MAKEUP_DECALS = frozenset({'bdee046e', 'a28df068'})
# 1.63.0 (vickidecal; GitHub #400/#424): Mandy's base also carries a body decal, d7ecebfc, in the look records' body
# group (not the face), and the Mandy, Sexyy Red and Vicki looks built on the save write it (charlooksworn body/after;
# test_mandysave_157 'shared'). The game's data gives it no role at all (ROLES.get is None, not even 'decal'), so
# look_tattoos never listed it and no button took it off: on Lucia's body it rendered as a stray placeholder arm mark
# that could not be removed. It is the same class as the make-up decals above (a Mandy-base decal that draws wrong on
# Lucia), so fold it into LOOK_TATTOOS the same way: the Tattoos list now surfaces it and putting Lucia's own look back
# takes it off with the rest of the body group. The looks still write it unchanged, as the working saves confirmed
# them; nothing else about the written look changes. (Valentina and Nicole do not carry it.)
BODY_DECALS = frozenset({'d7ecebfc'})
LOOK_TATTOOS = frozenset(k for d in LOOK_NOTES.values() for k in d['tattoos']) | MAKEUP_DECALS | BODY_DECALS
GEN_CACHE ={k: v.encode() for k, v in CC.entries().items()}
# 1.59.0 (jasonlook): the game's own entries of a SAVE_LOOKS look's worn pieces, from its working save (charlooksworn
# JASON, tools/gen_charlooksworn.py --jason): no rule of the built ones gives the Hulk save's head, brows or body decal
SAVE_CACHE = {k: v.encode() for d in getattr(CW, 'JASON', {}).values() for k, v in d['cache'].items()}
# 1.59.1 (nikonicole): looks from community saves nobody has confirmed yet (module docstring, LOOKS FROM COMMUNITY
# SAVES; charlooksworn COMMUNITY, tools/gen_charlooksworn.py --community): {(who, id): {'name', 'about'}}. Each replaces
# the generated look of that id. 'about' credits the save's creator.
COMMUNITY = {
    ('lucia', 'nicole'): {'name': 'Nicole', 'about': 'From a community save by 1djj'},
}
_CM = {(d['who'], k.partition('/')[2]): d for k, d in getattr(CW, 'COMMUNITY', {}).items()}
# 1.60.0 (nikolook): a community save's look an earlier version wrote that a confirmed recipe replaces (1.59.1's Niko
# Bellic, Kodak's face kits drawing Niko): {(who, id): its look kits of another character}. Still known, so a save
# written with it reads as that look (now()) and every look and 'own' take its pieces out (WORN_KITS); its cache
# entries stay in COMMUNITY_CACHE for the same reason.
LEGACY = {key: {k for g in GROUPS for k, _ in d[g] if k not in C.OWN[key[0]]} for key, d in _CM.items()
          if key not in COMMUNITY}
# 1.60.0 (nikolook): looks written exactly as a recipe confirmed on a console holds them (module docstring, NIKO
# BELLIC CONFIRMED ON PS5): {(who, id): the recipe's data module}. Its look kits by group, for the rest of Save Garage
# (which look the save holds, what other looks take out, npcdress's look pieces and clothes): every kit of its lists
# that isn't Jason's own, Niko's outfit as the outfit: cargo trousers 0e88fd75, sneakers c13e6c56, glasses 38c22bfa and
# the body hair d770593c (bodyhairfull_mr1_000, an outfit piece in the game's data, as for the 29 other looks that
# wear it). Four kits the lists hold that are in Jason's own game-written records (6f26d753, 76978833, b2024167,
# c8c73da0) are in no group.
RECIPE = {('jason', 'hitman'): NK}
RECIPE_GROUPS = {('jason', 'hitman'): {
    'face': ['170f2941', '8ef98587', '934d0ddf', '8989f992', '29cc4614'],
    'hair': ['053530ba', '567b2746', 'a0230adc'],
    'body': ['8c352341', '6326fdcb', 'c03ab001', '75d96b01'],
    'outfit': ['0e88fd75', 'c13e6c56', '38c22bfa', 'd770593c']}}
RECIPE_KEEP = {('jason', 'hitman'): ('6f26d753', '76978833', 'b2024167', 'c8c73da0')}


def _recipe_check():
    for key, nk in RECIPE.items():
        own = C.OWN[key[0]]
        mine = [k for g in RECIPE_GROUPS[key].values() for k in g]
        lists = {k for ks in nk.RECORDS.values() for k in ks}
        if (len(mine) != len(set(mine)) or set(mine) | set(RECIPE_KEEP[key]) | {nk.TEE} != {k for k in lists if k not in own}
                or nk.RECORDS[nk.ACTIVE][2] != nk.HEAD or nk.RECORDS[nk.ACTIVE][-1] != nk.TEE):
            raise ValueError('recipe groups')


_recipe_check()
# their entries no built one has, for every look (a look's own entries of kits other looks wear stay its own: Niko's
# head, eyes, hair and brows entries are Kodak's kit ids drawing Niko)
COMMUNITY_CACHE = {k: v.encode() for (who, _), d in _CM.items() for k, v in d['cache'].items()
                   if k not in GEN_CACHE and k not in C.OWN[who]}
ALL_CACHE = {**GEN_CACHE, **SAVE_CACHE, **COMMUNITY_CACHE, **CW_CACHE}   # a working save's own bytes win over the built ones


def _unpack(s):
    return [[x[:8], x[9:] if len(x) > 8 else BASE] for x in s.split()]


def _npc():
    for pid, model, who, kind, name, n, face, hair, body, outfit in NPC.LOOKS:
        yield {'id': pid, 'model': model, 'who': who, 'fit': 'fr1' if who == 'lucia' else 'mr1', 'name': name, 'about': '',
               'src': 'gen', 'gen': True, 'kind': kind, 'outfits': n, 'face': _unpack(face), 'hair': _unpack(hair),
               'body': _unpack(body), 'outfit': _unpack(outfit)}


def worn_candidates(p):
    """The pieces of a look (not a working save's, not a story disguise) that go into the outfit she wears when they
    have a render-cache entry: the other character's kits of WORN_ROLES, in that order. A kit of the player's own (eye
    caps, teeth, Lucia's lashes put in for a character without) stays in the look only, as hers do in every
    game-written save. (tools/gen_charlookscache.py builds the entries of these.)"""
    if p.get('cw') or p['id'] == 'own' or p.get('src') == 'story':
        return []
    own, order = C.OWN[p['who']], worn_roles(p['who'])
    kits = [(k, s) for g in GROUPS for k, s in p.get(g) or [] if k not in own and ROLES.get(k) in order]
    return [list(x) for x in sorted(kits, key=lambda x: order.index(ROLES[x[0]]))]


def face_only(p):
    """A story character whose skin in the game's data is the player's own (no hands and feet of its own: Andrea and 8
    generated looks on Lucia): like a 'people' look, only the head, face and hair change (1.58.0; players' reports say
    a swap without a body of its own gives just the head)."""
    if p.get('kind') == 'people':
        return False
    own = C.OWN[p['who']]
    return not any(ROLES.get(k) in ('hands', 'feet') and k not in own for k, _ in p.get('body') or [])


def worn_of(p):
    """worn_candidates() that have a render-cache entry (charlookscache.SKIPPED: the rest stay in the look only)."""
    return [x for x in worn_candidates(p) if x[0] in ALL_CACHE]


# 1.65.0 (cachecover): the cache-coverage preview (CACHE-COVERAGE PREVIEW, module docstring). A spawned ped draws a
# kit from the render cache: a drawn kit (a zone drawable of this character, zone_roles, plus its hair colour) renders
# on spawn only when it has a built render-cache entry (it is in ALL_CACHE); one without falls back to the character's
# default (wrong hair colour, Lucia's body). The player's own kits are the default and always draw, so they do not
# count; the base-game shared pieces that draw without a cache entry of their own (brows and make-up decals on Lucia,
# complexion tints) are not zone drawables, so they do not count either, which is why the proven community looks
# (Mandy, Vicki) read as fully covered the way a console shows them.
def _drawn_kits(p, group):
    """The kits of one of this look's GROUPS that need a render-cache entry to draw: another character's zone
    drawables (zone_roles) and its hair colour, the player's own aside."""
    who = p['who']
    roles = frozenset(zone_roles(who)) | {'haircolour'}
    return [k for k, _ in p.get(group) or [] if k not in C.OWN[who] and ROLES.get(k) in roles]


def _bucket(kits):
    missing = [k for k in kits if k not in ALL_CACHE]
    return {'cached': len(kits) - len(missing), 'total': len(kits), 'missing': missing}


def _part(b):
    return 'full' if not b['total'] or not b['missing'] else 'none' if not b['cached'] else 'partial'


def cache_coverage(p):
    """A compact, read-only report of which parts of a look will render on a spawned ped before any transfer (1.65.0,
    cachecover): per GROUP (face, hair, body) and a 'skin' bucket (SKIN_ROLES: the character's own skin and body), each
    {'cached': n, 'total': m, 'missing': [kit]} over the drawn kits that need a render-cache entry (_drawn_kits); a
    top-level {'full': every drawn kit across face/hair/body is cached, 'parts': {group: 'full' | 'partial' | 'none'}}.
    A part 'none'/'partial' loads the character's default for that part in game. A look with none of its own drawn kits
    in a group (a 'people' look's body, say) reads 'full' for it: the player keeps their own there."""
    who = p['who']
    skinroles = SKIN_ROLES & (frozenset(zone_roles(who)) | {'haircolour'})
    groups = {g: _bucket(_drawn_kits(p, g)) for g in GROUPS}
    skin = _bucket([k for g in GROUPS for k, _ in p.get(g) or []
                    if k not in C.OWN[who] and ROLES.get(k) in skinroles])
    parts = {g: _part(b) for g, b in groups.items()}
    return {'full': all(not b['missing'] for b in groups.values()), 'parts': parts,
            **groups, 'skin': skin}


def coverage_brief(p):
    """The summary of cache_coverage(p) the per-look payload carries (1.65.0, cachecover): {'full', 'parts'} only, the
    part the NPC-swap card shows. The per-group counts and the missing kits stay in cache_coverage() (the engine and
    the tests read them there) so the presets payload, over a thousand generated looks, stays lean."""
    c = cache_coverage(p)
    return {'full': c['full'], 'parts': c['parts']}


# 1.60.0 (npcskin): a look's skin (module docstring, THE SKIN OF A LOOK NOBODY HAS CONFIRMED)
SKIN_ROLES = frozenset({'hands', 'feet', 'complexion', 'overlay', 'skinset'})
SKIN_NOTE = 'Skin may not match this character in game (not confirmed on a PS5).'
# 1.65.0 (npcskin-165, GitHub #539): a face-and-hair swap ('people' or faceOnly) changes the head and hair and keeps the
# player's own body and skin tone, so the neck and skin may not line up perfectly, and eye colour is not modelled in the
# save so it is left as it was. A look with its own LOOK_NOTES note keeps that (look_note); this is the plain default.
FACE_LOOK_NOTE = ('This is a face and hair look. The neck and skin tone may not perfectly match the body, and eye '
                  'colour is not changed.')


def _role(who, kit):
    return C.OWN[who].get(kit) or ROLES.get(kit)


def own_skin_strips(p):
    """Whether 'Keep the player's own skin' ('ownSkin', own_skin) would take another character's skin out of this
    look: a look with skin kits of its own (SKIN_ROLES), whoever has confirmed it; never 'own' or a story disguise
    (the player's own pieces). 1.63.0 (lucskintoggle, Discord thread 1582201662431297682, dari.anis): the toggle is
    offered for a confirmed look too, as an opt-in that leaves the look's default output unchanged, not only for a
    look nobody has proven (skin_unsure)."""
    if p.get('id') == 'own' or p.get('src') in ('own', 'story'):
        return False
    own = C.OWN[p['who']]
    return any(ROLES.get(k) in SKIN_ROLES and k not in own for g in GROUPS for k, _ in p.get(g) or [])


def skin_unsure(p):
    """Whether a look's skin may not match its character in the game: a look of another character with skin kits of
    its own (SKIN_ROLES), made from the game's data (not a working or community save's look, not 'own' or a story
    disguise, not PROVEN). The page says SKIN_NOTE; the own-skin box defaults on for it (every confirmed look offers
    it too since 1.63.0, own_skin_strips, but off)."""
    if p.get('cw') or p.get('src') in ('save', 'community') or proven(p):
        return False
    return own_skin_strips(p)


def own_skin(p):
    """The look with the player's own skin ('ownSkin'): its kits of SKIN_ROLES out of every group and of the worn
    pieces. The player's own skin kits stay where the records hold them (keeps_own), and reskin() puts the game's own
    ones (skin_fill) where a record holds none."""
    who = p['who']
    keep = lambda x: _role(who, x[0]) not in SKIN_ROLES                       # noqa: E731
    return {**p, **{g: [list(x) for x in p.get(g) or [] if keep(x)] for g in GROUPS},
            'worn': [list(x) for x in p.get('worn') or [] if keep(x)], 'ownSkin': True}


def skin_fill(who, group):
    """{role: [kits]} of the player's own skin in the look the game gives them (OWN_LOOK), for that group: what an
    'ownSkin' look puts back into a record that holds no kit of the player's of that role. The kits every look keeps
    anyway (KEEP_ROLES, OWN_KEEP: the overlays, Lucia's upper-body skin) aren't among them."""
    out = {}
    for k in OWN_LOOK[who].get(group, ()):
        r = C.OWN[who].get(k)
        if r in SKIN_ROLES and r not in KEEP_ROLES and k not in OWN_KEEP[who]:
            out.setdefault(r, []).append(k)
    return out


# 1.64.0 (redneck17b-164) / 1.65.0 (redneckfull-165): a HAND-BUILT, BEST-EFFORT experimental full look for a
# heavily-requested female redneck ambient ped (model 0x5d4c75e3a4f64366, her look 17 of 20; the "white hair"
# redneck). Her ped-variation data is not on this machine and the mod menu could not give a per-slot dump, so
# tools/gen_charlooksnpc.py cannot build her and this look is NOT in the generated engine/charlooksnpc.py block (the
# generator's --check is untouched). It is carried here, in the hand-maintained module, like the other hand-made looks.
# 1.64.0 wrote her face and hair only (a 'people' look); that left her with the player's own skin tone and Lucia's
# body, so she did not look like herself (the reported issue). 1.65.0 rebuilds her as a full 'cast' look from the
# authoritative dump of this exact ped (Vice Outfit 17, model 0x5d4c75e3a4f64366, classified by charlooksadd.classify),
# every kit at its own variation from the dump (all 0x44e21c90 = BASE here):
#   FACE (7): eyes 9aafe86d, teeth 9a20772d, eye caps adb206b7, head 85b3e49b, lashes da4d2c04, brows ed030e9a and her
#     complexion 69967828 (the skin tone the 1.64.0 look was missing).
#   HAIR (3): her hairstyle d0ca3df5 (in only 2 of 20, her identity) with her two hair-colour kits 2610cc2d and
#     b729b424 (her white strand colour, as near as the ped-variation kits represent it).
#   BODY (10): her hands 806b7d17, her feet 2d338191 and her eight body-shape controls (role 'shape': b98321b7
#     53f9a174 1d7862a3 f4c409ac 10ab62cb e619434a 0a287f71 e50b1137). The eight shape kits are her small, petite
#     build; they are the same eight the generated female cast looks Bailey Moore and Bianca Celestino carry. All ten
#     already have a known role (charlooksdata/charlooks.ROLES: hands, feet, 8 x shape), so no redneck-specific role
#     map is needed (unlike VICKI_BODY_ROLES, whose kits the game's data gave no role).
# Because her head AND body now both come from the redneck, her own complexion replaces the player's (keeps_own's
# complexion branch, npcskin-165) and her own hands and feet skin show: head and body are internally consistent, no
# sunburn seam. She brings NO upper-body (torso) skin of her own, so Lucia's own upper-body skin c4a50ff5 stays as
# every look keeps it (OWN_KEEP); there is no second torso-skin kit to fight it, so no DROP_OWN_KEEP entry is needed
# (that was only for Vicki, who writes her own torso skin). Dropped on purpose, exactly as classify() marks them: her
# clothing (883a2724 87f58d72 11a1bdcf, a confirmed-save part), her make-up overlay/decal 9f50f269 (an overlay breaks a
# byte no-op), and the kits our data gives no role (dca87be2 2f57e688 cf400ab1 ba216314 20150ff9 abb428e3 2dd24e78
# 768f20fb bbb50fe2 2cea4222 f9d4f535), none of which are ours to write. Her head 85b3e49b is also the Yacht Crew Mid
# (F) head, so now() tells them apart by the share of each look's kits the records hold (she writes all of hers); no
# SHARED entry is needed. Because she now writes her own skin kits (complexion, hands, feet), skin_unsure is on and the
# page offers Keep the player's own skin (own_skin_strips), like every other cast look of another character.
# EXPERIMENTAL and never console-tested: built from dump data without the game's ped files, the hair colour may be
# wrong or load as a default, and it NEEDS a PS5 A/B. 'gen' marks it never-tested like the generated looks; LOOK_NOTES
# says the rest. Safety is proven here: it applies on the synth save, round-trips byte for byte, a reapply is a no-op,
# and it writes only her own face, hair and body and no other look (tests/test_redneck17_164.py).
EXPERIMENTAL = (
    {'id': 'redneck17b', 'model': '0x5d4c75e3a4f64366', 'who': 'lucia', 'fit': 'fr1', 'name': 'Redneck Pool (F)',
     'about': '', 'src': 'gen', 'gen': True, 'kind': 'cast', 'outfits': 20,
     'face': [['9aafe86d', BASE], ['9a20772d', BASE], ['adb206b7', BASE], ['85b3e49b', BASE], ['da4d2c04', BASE],
              ['ed030e9a', BASE], ['69967828', BASE]],
     'hair': [['d0ca3df5', BASE], ['2610cc2d', BASE], ['b729b424', BASE]],
     'body': [['806b7d17', BASE], ['2d338191', BASE], ['b98321b7', BASE], ['53f9a174', BASE], ['1d7862a3', BASE],
              ['f4c409ac', BASE], ['10ab62cb', BASE], ['e619434a', BASE], ['0a287f71', BASE], ['e50b1137', BASE]],
     'outfit': []},
    # 1.65.0 (npcimport-165): two looks the community produced with the "add an NPC from a hash line" method (an older
    # community/AI upload of charlooksnpc.py). engine/charlooksnpc.py is generated and verified against its generator,
    # so it is not hand-edited; these are carried here like redneck17b. Only these two have a model no generated look
    # already offers, so only these can be hand-added without clashing with the catalogue's one-look-per-model rule;
    # the upload's other new looks are extra outfits of models the generator already offers (the Nine1Nine dancers and
    # bartenders, the hand-made Mandy) and need its ped data to add properly, so they are left out. A kit is kept only
    # where charlooksdata.ROLES knows its role (the upload grouped some garment kits, e.g. bella's afbd04f3 and
    # 3a1dc245, as face; those are dropped, never guessed). bella_npc15 came as a raw hash line
    # (npc.15=0x08DF843E0D78A193|look:11,=KIT:CAT,...); its face kits are a whole head set, its hair a style with a
    # colour. Like every model of many people, these are face and hair only: no body kit, no skin kit
    # (complexion, overlay) so the player keeps their own body and skin (skin_unsure stays off), and no outfit (an
    # outfit here would also perturb the npcpieces catalogue). EXPERIMENTAL, never tested on a console; the page says so.
    # SHARED HEAD + EYES, considered and safe (nowshare-160): bella_npc15 shares head 0729c39e AND eyes 3cd8ba84 with
    # Tourist Vacation Shopping (F) (ped_faca9bc2). now() tells them apart by absolute kit overlap, and bella always
    # writes a full face and hair (eight non-own kits) while they share only those two, so a bella save resolves to
    # bella and a tourist save to the tourist. Only a degenerate record of the two shared kits alone would be ambiguous
    # (it falls to the fraction tiebreak and picks the tourist), and no reachable write produces such a record.
    {'id': 'bella_npc15', 'model': '0x08DF843E0D78A193', 'who': 'lucia', 'fit': 'fr1', 'name': 'Bella (JOH Hostess)',
     'about': '', 'src': 'gen', 'gen': True, 'kind': 'people', 'outfits': 11,
     'face': [['3cd8ba84', BASE], ['9a20772d', BASE], ['adb206b7', BASE], ['0729c39e', BASE], ['2c95832e', BASE],
              ['32e6191c', BASE]],
     'hair': [['9b192bf8', BASE], ['d7a20425', BASE], ['076fa456', BASE], ['103632d5', BASE]],
     'body': [], 'outfit': []},
    {'id': 'pg_tattoo_artist', 'model': 's_f_x_pg_tattooparlour_casual_mixed_low_00', 'who': 'lucia', 'fit': 'fr1',
     'name': 'PG Tattoo Artist', 'about': '', 'src': 'gen', 'gen': True, 'kind': 'people', 'outfits': 1,
     'face': [['56fa904d', BASE], ['9a20772d', BASE], ['adb206b7', BASE], ['6a37d124', BASE], ['ac0ee7d7', BASE],
              ['11d5c4f0', BASE]],
     'hair': [['22db74fa', BASE], ['103632d5', BASE], ['f34625b2', BASE], ['72c83830', BASE]],
     'body': [], 'outfit': []},
)
# 1.65.0 (forcelooks-165): the owner's explicit decision to SHIP the Alien and Mangrove NPC looks even though they are
# not perfect, with a clear in-app warning. They come from community NPC-cache dumps shaped like a working save's look
# (face/hair/body/worn/outfit and the render-cache entries, forcelooksdata.LOOKS), but they carry NO head kit and NO
# model, so the generated-look apply path cannot write them (it reskins the head record and the read-back then finds no
# head: FeatureError('no_look')). They are 'rawworn' (and so 'cw' + 'community'): apply() writes the dump's worn record,
# render cache and outfit pointers directly and leaves the look (head) records as they are (plan() returns [] for a
# rawworn look); the write reuses the confirmed community-save apply path (worn_for/cache_for), it does not duplicate a
# writer. Each look's render cache is scoped to its own application (cache_for's community branch merges look['cache']
# over ALL_CACHE for that write only), so mangrove's brows kit cae6f4d1, which is in 8 Jason looks' FACE group and
# already in ALL_CACHE with different bytes, is never re-registered globally and those looks' bytes are untouched.
# Alien's shop-item hair kit 83675bce (items.ITEMS) is dropped in forcelooksdata. EXPERIMENTAL and never console-tested:
# with no head of their own the body or some parts may not render and may fall back to a default look or a wrong skin
# tone; LOOK_NOTES carries the honest warning the UI shows. Safety is proven in tests/test_forcelooks_165.py.
EXPERIMENTAL = EXPERIMENTAL + tuple(
    {'id': pid, 'model': None, 'who': d['who'], 'fit': 'fr1' if d['who'] == 'lucia' else 'mr1', 'name': d['name'],
     'about': '', 'src': 'gen', 'gen': True, 'kind': d['kind'], 'outfits': 1,
     'face': [list(x) for x in d['face']], 'hair': [list(x) for x in d['hair']], 'body': [list(x) for x in d['body']],
     'outfit': [list(x) for x in d['outfit']], 'worn': [list(x) for x in d['worn']], 'zone': list(d['zone']),
     'after': list(d['after']), 'looked': list(d['looked']), 'cache': {k: v.encode() for k, v in d['cache'].items()},
     'cw': True, 'community': True, 'rawworn': True, 'faceOnly': False}
    for pid, d in FLD.LOOKS.items())
# The hand-added experimental looks, by (who, id): they carry 'gen' so the page marks them never console-tested, but
# they are NOT in the generated charlooksnpc catalogue and are deliberate exceptions to its whole-look invariants
# (they may share a head with another 'people' look, told apart by now()'s share tiebreak, and need no outfit or
# resolvable ped-data model; a rawworn look has no head at all). test_npcall_158 excludes them from those checks.
EXPERIMENTAL_IDS = frozenset((p['who'], p['id']) for p in EXPERIMENTAL)
# 1.65.0 (forcelooks-165): the raw-worn experimental looks (no head, no model), told apart from the rest of EXPERIMENTAL
# for the few generated-catalogue invariants that assume a generated whole look with a head and a resolvable model.
RAWWORN_IDS = frozenset((p['who'], p['id']) for p in EXPERIMENTAL if p.get('rawworn'))
LOOK_NOTES[('lucia', 'redneck17b')] = {
    'tattoos': frozenset(),
    'note': 'This is a hand-built, best-effort look for a requested redneck character, made from a dump of this exact '
            'ped without the game’s ped files, so it is experimental and not tested on a console. Her face, hair and '
            'her own small build (her skin tone, hands, feet and body shape) are all written, so she comes out as '
            'herself and not as Lucia’s body. Her white hair may load in a different or default colour. If you would '
            'rather keep your own skin, tick Keep the player’s own skin. To take it off again, put Lucia’s own look '
            'back.'}
# 1.65.0 (forcelooks-165): the owner asked for a prominent, honest warning on the two shipped-anyway raw-worn looks.
_FORCE_NOTE = ('This is a best effort look built from community data, without the game’s own character files for this '
               'character. It has no head of its own, so Lucia keeps her own head and the look writes only the parts '
               'that were captured. It is experimental and has not been tested on a console, so on a real console the '
               'body or some parts may not render correctly and may fall back to a default look or a wrong skin tone. '
               'It changes the save bytes. Keep a backup. To take it off again, put Lucia’s own look back.')
for _fid in ('alien_npc15', 'mangrove_npc15'):
    LOOK_NOTES[('lucia', _fid)] = {'tattoos': frozenset(), 'note': _FORCE_NOTE}


def _presets():
    out = {}
    for p in C.PRESETS:
        w = CW.LOOKS.get(p['id']) if p['who'] == 'lucia' else None
        if w:                                              # the look of the working save, not the community file's pick
            p = {**p, 'src': 'save', 'confirmed': True, 'cw': True, 'note': CW_NOTE,
                 **{g: [list(x) for x in w[g]] for g in GROUPS + ('worn', 'outfit')}, 'looked': list(w.get('looked', []))}
            extra = LOOK_BODY_EXTRA.get((p['who'], p['id']))   # 1.63.1 (vickibody): body kits the generator cannot tag
            if extra:
                have = {k for k, _ in p['body']}
                p['body'] = p['body'] + [[k, BASE] for k in extra if k not in have]
        elif p['src'] != 'story':                          # the story disguises are her own pieces: look records only
            p = {**p, 'worn': worn_of(p), 'faceOnly': face_only(p)}
        out[(p['who'], p['id'])] = p
    gen = {(p['who'], p['id']): p for p in _npc()}
    for key, nk in RECIPE.items():                         # a confirmed recipe's look over the generated one (1.60.0)
        g, rg = gen.get(key), RECIPE_GROUPS[key]
        if not g or key in out:
            continue
        out[key] = {**g, 'name': 'Niko Bellic', 'about': '', 'src': 'community', 'gen': False, 'cw': True,
                    'community': True, 'recipe': True, 'whole': True, 'faceOnly': False,
                    **{x: [[k, nk.STATE] for k in rg[x]] for x in GROUPS + ('outfit',)},
                    'worn': [[k, nk.STATE] for k in nk.RECORDS[nk.ACTIVE] if k not in C.OWN[key[0]]],
                    'zone': [], 'after': [], 'looked': [], 'cache': {}}
    for key, w in _CM.items():                             # a community save's look over the generated one (1.59.1)
        g, c = gen.get(key), COMMUNITY.get(key)
        if not g or not c or key in out:
            continue
        out[key] = {**g, 'name': c['name'], 'about': c['about'], 'src': 'community', 'gen': False, 'cw': True,
                    'community': True, 'faceOnly': False, **{x: [list(y) for y in w[x]] for x in GROUPS + ('worn', 'outfit')},
                    'zone': list(w['zone']), 'after': list(w['after']), 'looked': list(w['looked']),
                    'cache': {k: v.encode() for k, v in w['cache'].items() if k in ALL_CACHE}}
    for p in gen.values():                                 # generated looks: never over a hand-made one
        fix = SAVE_LOOKS.get((p['who'], p['id']))
        if fix:                                            # as a working community save holds it (1.59.0)
            p.update({g: [[k, BASE] for k in fix[g]] for g in GROUPS}, save=True)
        p['worn'], p['faceOnly'] = worn_of(p), face_only(p)
        pc = LOOK_PIECES.get((p['who'], p['id']))
        if pc:                                             # pieces of its outfit its 'outfit' part wears (1.60.0)
            p['pieces'] = [list(x) for x in pc['kits']]
        out.setdefault((p['who'], p['id']), p)
    for p in EXPERIMENTAL:                              # 1.64.0 (redneck17b-164): hand-built best-effort looks, not from
        p = {**p, 'face': [list(x) for x in p['face']], 'hair': [list(x) for x in p['hair']],   # a generator
             'body': [list(x) for x in p['body']], 'outfit': [list(x) for x in p['outfit']]}
        if p.get('rawworn'):                           # 1.65.0 (forcelooks-165): the dump's own worn record and render
            p = {**p, 'worn': [list(x) for x in p.get('worn') or []], 'zone': list(p.get('zone') or []),   # cache carry
                 'after': list(p.get('after') or []), 'looked': list(p.get('looked') or []),               # it (no head)
                 'cache': {k: (v if isinstance(v, bytes) else v.encode()) for k, v in (p.get('cache') or {}).items()}}
        else:
            p['worn'], p['faceOnly'] = worn_of(p), face_only(p)
        out.setdefault((p['who'], p['id']), p)
    for who in WHO:
        out[(who, 'own')] = {'id': 'own', 'who': who, 'name': P.NAME[who], 'model': ('player_story000_00' if who == 'lucia'
                                                                                     else 'player_story000_01'),
                             'src': 'own', **{g: [[k, BASE] for k in OWN_LOOK[who][g]] for g in GROUPS}, 'outfit': []}
    return out


PRESETS = _presets()
_PRESET_KITS = {}                                          # kit -> group, for every preset's look kits
for _p in PRESETS.values():
    for _g in GROUPS:
        for _k, _s in _p[_g]:
            _PRESET_KITS.setdefault(_k, _g)
# every kit a look puts into the worn record that isn't the character's own: what a restore without the kept copy
# takes back out of it, and what tells the page the worn record isn't her own any more
WORN_KITS = CW_LOOK | {k for p in PRESETS.values() if not p.get('cw') for k, _ in p.get('worn') or []} | {
    k for p in PRESETS.values() if p.get('community') for g in GROUPS for k, _ in p[g] if k not in C.OWN[p['who']]} | (
    PIECE_KITS) | {k for ks in LEGACY.values() for k in ks}   # 1.60.0: Kodak's chain; the 1.59.1 Niko Bellic's kits
_ZRANK, _ARANK = {}, {}                                   # a CW kit's place in the cache: zone 12-21 or past 22
for _d in CW.LOOKS.values():
    for _i, _k in enumerate(_d['zone']):
        _ZRANK.setdefault(_k, _i)
    for _i, _k in enumerate(_d['after']):
        _ARANK.setdefault(_k, _i)
_HAIR = (SH.STORY_STYLE_IDS | hairdata.STYLES | hairdata.COLOURS | {SH.STORY_COLOUR}
         | {int(x, 16) for x in BD.ALL_STYLES} | {int(x, 16) for x in BD.ALL_COLOURS})
_FACE = BB.BROW_IDS | BB.LASH_IDS
_BEARD = BB.BEARD_KITS | set(BB.BC_ITEMS) | set(BB.BC_SUBS) | {int(x, 16) for x in BD.ALL_BEARD_COLOURS}

# 1.65.0 (kerosene-165): "Add a character (Kerosene)" (charlooksadd.py). A look a player pastes this editing session is
# merged into the preset lookup for the request only, never into the module-level PRESETS (which is shared by every
# session the server handles). _SESSION is a ContextVar, so a session scope set in one request's handler thread is
# invisible to any other; apply(), generated() and read() consult _preset()/_session() so a session look resolves by
# (who, id) and lists in the catalogue exactly like a generated one, without a permanent mutation.
_SESSION = contextvars.ContextVar('charlooks_session', default=None)


@contextlib.contextmanager
def session_scope(customs):
    """Make `customs` ({(who, id): preset}, or None/empty) resolvable as presets for the duration of this block, on
    this thread only. PRESETS is never mutated. Used by engine/app.py around the GET /api/charlooks/presets and the
    save-apply calls, from the session's store (STATE)."""
    token = _SESSION.set({k: v for k, v in customs.items()} if customs else None)
    try:
        yield
    finally:
        _SESSION.reset(token)


def _session():
    return _SESSION.get() or {}


def _preset(who, pid):
    """A preset by (who, id): the session's custom look first (session_scope), else the module PRESETS."""
    s = _session()
    if (who, pid) in s:
        return s[(who, pid)]
    return PRESETS.get((who, pid))


def _has_preset(who, pid):
    return (who, pid) in _session() or (who, pid) in PRESETS


def group_of(who, kit):
    """The group a kit of this character's look records is in ('face', 'hair', 'body'), or None (kept as it is)."""
    r = C.OWN[who].get(kit) or ROLES.get(kit)
    if r:
        return GROUP[r]
    if kit in _PRESET_KITS:
        return _PRESET_KITS[kit]
    h = int(kit, 16)
    if who == 'jason' and h in _BEARD:            # a beard colour's kits go with his beard (some are hair colours too)
        return 'face'
    e = items.ITEMS.get(h)
    if e and e['k'] == 'hair':
        return 'face' if who == 'jason' and int(e['s'], 16) in (BB.SLOT['beard'], BB.SLOT['beardColour']) else 'hair'
    if h in _HAIR:
        return 'hair'
    if h in _FACE or (who == 'jason' and h in _BEARD):
        return 'face'
    return None


GROOMING = {'jason': ('brows', 'overlay'), 'lucia': ('brows', 'lashes')}   # his 'brows' kits are his beards too


def grooming(who, kit):
    """The player's own facial hair or grooming kit's role ('brows', 'lashes', 'overlay'), or None (module docstring,
    THE PLAYER'S OWN FACIAL HAIR): Jason's own brows, beards, stubble and skin overlays and the barber's beards and
    beard colours; Lucia's own and the barber's brows and lashes."""
    r = C.OWN[who].get(kit)
    if r in GROOMING[who]:
        return r
    if who == 'jason':
        return 'brows' if HEX.match(kit or '') and int(kit, 16) in _BEARD else None
    k = _bkind(who, kit)
    return k if k in ('brows', 'lashes') else None


def own_grooming_out(who, kits, p):
    """The worn record's kits less the player's own facial hair a face look replaces (GROOMING): every one of Jason's,
    Lucia's brows or lashes only when the look brings its own."""
    brings = {ROLES.get(k) for k, _ in p.get('face') or [] if k not in C.OWN[who]}
    mine = {k for k, _ in p.get('worn') or []}          # the look's own brows (Jason's looks wear them, 1.59.0) stay
    return [(k, s) for k, s in kits if k in mine or not (grooming(who, k) and (who == 'jason' or grooming(who, k) in brings))]


_BRINGS = {}


def _brings(who, p):
    """(kits, roles, barber kinds) a look puts into the look records, for look_group."""
    key = (who, p.get('id'), bool(p.get('ownSkin')))
    if key not in _BRINGS:
        kits = {k for g in GROUPS for k, _ in p.get(g) or []}
        kinds = {_bkind(who, k) for k in kits} - {None}
        if 'beardColour' in kinds or 'shade' in kinds:       # a beard colour is its item kit and its four shades together
            kinds |= {'beardColour', 'shade'}
        _BRINGS[key] = (kits, {C.OWN[who].get(k) or ROLES.get(k) for k in kits}, kinds)
    return _BRINGS[key]


def dropped_keep(who, preset):
    """The player's own kits this particular look does not keep (DROP_OWN_KEEP): a kit the look writes its own version
    of, so the player's would sit beside it and the game draws the wrong one (Vicki's upper-body skin). Empty for every
    other look, so nothing else changes. Also empty when the player ticked Keep the character's own skin (ownSkin): that
    option keeps every own skin kit, so dropping one would contradict it and leave the player's skin out."""
    if preset.get('ownSkin'):
        return frozenset()
    return DROP_OWN_KEEP.get((who, preset.get('id')), frozenset())


def keeps_own(who, kit, preset):
    """Whether a look keeps this kit of the player's own in the look records (1.59.0, jasonlook; module docstring, THE
    PLAYER'S OWN SKIN STAYS): the skin overlays, make-up, body decals and tattoos (KEEP_ROLES), the eye caps and teeth
    unless the look brings its own, the colours of OWN_KEEP, and Jason's barber hair and beard colour unless the look
    brings one. A kit the look itself holds goes in at the look's place, once. With 'ownSkin' (1.60.0, npcskin) every
    skin kit of the player's own too (SKIN_ROLES: hands, feet, complexion)."""
    kits, roles, kinds = _brings(who, preset)
    if kit in kits:
        return False
    r = C.OWN[who].get(kit)
    if r in SKIN_ROLES and preset.get('ownSkin'):        # 1.60.0 (npcskin): the player's own skin stays (own_skin)
        return True
    if r == 'complexion':                                # 1.65.0 (npcskin-165, GitHub #539): the player's own complexion
        return 'complexion' not in roles                 # stays unless the look brings its own, so a face-only swap that
                                                          # carries no complexion no longer strips it and drops the body
                                                          # to a wrong default tone under the new head (sunburnt/neck seam)
    if r in OWN_ONE:
        return r not in roles
    if (r in KEEP_ROLES or kit in OWN_KEEP[who]) and kit not in dropped_keep(who, preset):
        return True
    k = _bkind(who, kit)
    return k in OWN_BARBER[who] and k not in kinds


def look_group(who, kit, preset):
    """group_of, but a look keeps the player's own skin the way the working saves do: a look confirmed by a working save
    (CW) her own skin overlays, eye caps, teeth, make-up, tattoos, upper-body skin and strand colours (1.57.0, as it
    was); since 1.59.0 every other look of another character too (keeps_own). 'own' and the story disguises (the
    player's own pieces, their own overlays among them) put back every kit of their groups, as before."""
    if preset.get('confirmed'):
        r = C.OWN[who].get(kit)
        if (kit in KEEP_KITS or r in KEEP_ROLES) and kit not in dropped_keep(who, preset):
            return None
        if preset.get('ownSkin') and r in SKIN_ROLES:    # 1.63.0 (lucskintoggle): with the opt-in box, a confirmed
            return None                                  # look keeps the player's own skin too, as keeps_own does
        return group_of(who, kit)
    g = group_of(who, kit)
    if g is None or preset.get('id') == 'own' or preset.get('src') in ('own', 'story'):
        return g
    return None if keeps_own(who, kit, preset) else g


def is_head(who, kit):
    return (C.OWN[who].get(kit) or ROLES.get(kit)) in HEAD_ROLES


def _entry(t, who):
    try:
        s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_OUTFITS)
        mine = []
        for a, _ in fl.elements(t, s):
            if t[a] != ord('{'):
                continue
            m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
            if '$key' in m and t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
                mine.append(m)
    except (fl.FeatureError, KeyError, IndexError, ValueError) as e:
        raise fl.FeatureError('looks_layout', 'entry') from e
    if len(mine) != 1:
        raise fl.FeatureError('looks_layout', 'entry_missing' if not mine else 'entry_twice')
    m = mine[0]
    if K_SAVED not in m or t[m[K_SAVED][0]] != ord('['):
        raise fl.FeatureError('looks_layout', 'records')
    return m


def records(t, who):
    """[(slot, (start, end) of its kits list, [(kit, state)] or None when a kit isn't in the game's form)] of every
    record of `who` that holds a head, saved-outfit slots left out."""
    m = _entry(t, who)
    out = []
    for ra, _ in fl.elements(t, m[K_SAVED][0]):
        if t[ra] != ord('{'):
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        key = re.fullmatch(rb'"0x([0-9a-f]{8})"', t[slice(*rm.get('$key', (0, 0)))])
        if not key or K_KITS not in rm or t[rm[K_KITS][0]] != ord('['):
            continue
        slot = int(key.group(1), 16)
        if slot in OUTFIT_SLOTS or slot == WORN:                 # the worn record: worn_for() (extras)
            continue
        kits, odd = [], False
        for ka, kz in fl.elements(t, rm[K_KITS][0]):
            k = KIT.fullmatch(t[ka:kz])
            if k:
                kits.append((k.group(1).decode(), k.group(2).decode()))
            else:
                odd = True
                hx = re.search(rb'"0x([0-9a-f]{8})"', t[ka:kz])      # a head written another way still counts
                kits.append((hx.group(1).decode() if hx else '', None))
        if any(is_head(who, k) for k, _ in kits):
            out.append((slot, rm[K_KITS], None if odd else kits))
    return out


def shop_piercing(kit):
    """(1.61.0, GitHub #400) A face piercing the shop sells: a catalogue piercing of the main list (items 'l' 1, the 28
    of Lucia's that items.py's Remove takes), worn as a kit in the look records. The game's ear piercings (list 4) are
    garments worn through an outfit and aren't among them."""
    e = items.ITEMS.get(int(kit, 16)) if HEX.match(kit or '') else None
    return bool(e and e['k'] == 'piercing' and e.get('l') == 1)


def look_piercing(kit):
    """(1.61.1, GitHub #400) A piercing held in a look record that goes with another character's face: a shop face
    piercing (shop_piercing), or any other catalogue piercing or garment_s01_piercing garment (the game's ear piercings
    of list 4), as lookrepair.is_piercing counts one."""
    if not HEX.match(kit or ''):
        return False
    e = items.ITEMS.get(int(kit, 16))
    if e and e['k'] == 'piercing':
        return True
    n = (e or {}).get('n') or (garmentdata.FOUND.get(kit) or [''])[0]
    return bool(re.match(r'garment_s01_piercing', n or ''))


def takes_piercings(preset, parts):
    """(1.61.0, GitHub #400) Whether a look takes the player's shop face piercings out of the look records and the worn
    record (module docstring, THE PLAYER'S SHOP PIERCINGS): one that puts another character's face on ('face' among the
    parts); 'own' and the story disguises (the player's own face) leave them where they are."""
    return 'face' in parts and preset.get('id') != 'own' and preset.get('src') not in ('own', 'story')


def kept(who, kits, drop=()):
    """The kits a look never changes, in their order: a kept copy must still match the save in these (restore). The shop
    face piercings aren't among them since 1.61.0: a look with a face takes them out and the copy puts them back.
    drop: the custom hashes the page wrote (1.62.0, anyhash-162; charlookshash.py THE WAY BACK), which may be kits the
    repo doesn't know (no group) and are in no copy."""
    return [(k, s) for k, s in kits if group_of(who, k) is None and not look_piercing(k) and k not in drop]


def reskin(who, kits, preset, parts):
    """The record's kits with the preset's groups in `parts` put in (module docstring). A hairstyle or hair colour the
    preset puts in replaces the record's own (1.58.0, barber.DOUBLED): every look ends with at most the one, whatever
    group a preset lists it in, so the Barber never finds two in a look written here. An 'ownSkin' look (1.60.0,
    npcskin) puts the player's own skin of the game's look (skin_fill) after its group where the record holds no skin
    kit of the player's of that role, so a look written before without it (that took hers out) gives her skin back.
    A look with another character's face takes the player's shop face piercings out (1.61.0, GitHub #400,
    takes_piercings)."""
    out, done, put = [], set(), set()
    mine = preset.get('ownSkin')
    has = {C.OWN[who].get(k) for k, _ in kits if k not in OWN_KEEP[who]} if mine else set()
    pierce = takes_piercings(preset, parts)
    for k, s in kits:
        if pierce and look_piercing(k):        # 1.61.1: an ear piercing (list 4) in a look record too
            continue
        g = look_group(who, k, preset)
        # with 'ownSkin', a skin kit of the player's that another look replaces (hands, feet, complexion) stays, and
        # still marks the place of its group, as it does for every other look
        mark = (g is None and mine and C.OWN[who].get(k) in SKIN_ROLES - KEEP_ROLES and k not in OWN_KEEP[who]
                and group_of(who, k) in parts)
        if g in parts or mark:
            gg = group_of(who, k) if mark else g
            if gg not in done:
                done.add(gg)
                put.update(range(len(out), len(out) + len(preset[gg])))
                out += [(x, y) for x, y in preset[gg]]
                if mine:
                    out += [(x, BASE) for r, xs in skin_fill(who, gg).items() if r not in has for x in xs]
            if not mark:
                continue
        out.append((k, s))
    brought = {kind for kind in BB.DOUBLED if any(_bkind(who, out[i][0]) == kind for i in put)}
    if brought:                                    # (a kit no group holds is never taken out: a restore keeps it)
        out = [x for i, x in enumerate(out) if i in put or _bkind(who, x[0]) not in brought or group_of(who, x[0]) is None]
    return out


# BODY SLIDERS (from expcodes' fork, PR #332, experimental; tested on PS5 by Hasta187, GitHub #312, and MartinXJason,
# GitHub #202, not on an Xbox yet): the game's body-shape table gives every body control (chest volume,
# weight of the butt, muscle of the biceps ...) one kit per amount, on a control layer of its own (bodysliders.json:
# 'sliders' [{id: the layer, name, opts: [[amount, kit]]}], 'layers' {kit: layer} for every body-shape kit of the kit
# catalogue). A slider pick is {layer: kit, or '' to take that control's kit out}: in every look record the kits of
# the picked layers go and the picked kits go in after the record's last body-shape kit, in layer order (1.60.0: but
# never after the hair and beard the barber wrote, GROOM_FIRST below). The rest of
# the body stays (the build, the other controls, skin, hands and feet), so the amounts add to the build's own.
# A pick can come with a look (written onto that look's body) or alone. Putting the own look back takes them out with
# the rest of the body. A pick alone may carry 'size' (the length of the file the own look's copy was kept from): taking
# the sliders out then gives that file back byte for byte, as a restore does (only the zero padding at the end moves).
# Every kit on a picked layer goes, a body-shape kit the sliders don't offer too: one kit per control.
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bodysliders.json'), encoding='utf-8') as _f:
        _BS = json.load(_f)
    SLIDERS = _BS['sliders']
    SHAPE_LAYER = dict(_BS['layers'])
except Exception:                                  # without the table there are no sliders; the looks work as before
    SLIDERS, SHAPE_LAYER = [], {}
SLIDER_KITS = {k: s['id'] for s in SLIDERS for _, k in s['opts']}
for _k in SHAPE_LAYER:                             # every body-shape kit is part of the body, whoever's it is
    ROLES.setdefault(_k, 'shape')


def _sliders(who, c):
    """A request's slider pick, checked: {layer: kit or ''}."""
    if not isinstance(c, dict) or not c or len(c) > len(SLIDERS):
        raise fl.FeatureError('bad_request', who)
    ids = {s['id'] for s in SLIDERS}
    for layer, kit in c.items():
        if layer not in ids or not isinstance(kit, str) or (kit and SLIDER_KITS.get(kit) != layer):
            raise fl.FeatureError('bad_request', who)
    return dict(c)


# 1.60.0 (slidebeard, GitHub #202, MartinXJason, PS5, 1.59.5): after a sliders edit Jason's long beard was gone in the
# game while the barber still showed it, and picking another beard and then his again brought it back. The edit kept
# every kit (the beard's too, byte for byte) but put the slider kits after the record's last body-shape kit, and in
# many game-written saves the game's own build kit (layer 1e047664) sits after the hair and beard the barber appended
# (saves/SARC0002, SARC0005 ...), so the sliders went in after the beard. The game's barber appends what it writes at
# the end, after the sliders: that is the order the workaround leaves, and the one the community saves with body kits
# have (body first, then hair). So the slider kits never go after the first of the record's barber kits
# (GROOM_FIRST: hairstyle, hair colour, beard, beard colour and its shades), and a slider kit an earlier version put
# after them moves ahead of them with the next sliders edit. Nothing else moves; taking the sliders out still gives the
# record back as it was.
GROOM_FIRST = frozenset(('style', 'colour', 'beard', 'beardColour', 'shade'))
SLIDER_LAYERS = frozenset(s['id'] for s in SLIDERS)


def body_shape(who, kits, pick):
    """A record's kits with a slider pick put in (BODY SLIDERS): after the last body-shape kit, but before the first
    hair or facial hair kit the barber writes (GROOM_FIRST)."""
    if not pick:
        return kits
    new = [(k, BASE) for _layer, k in sorted(pick.items()) if k]
    rest = [(i, x) for i, x in enumerate(kits) if SHAPE_LAYER.get(x[0]) not in pick]
    shaped = [i for i, (k, _) in enumerate(kits) if k in SHAPE_LAYER]
    if shaped:
        at = shaped[-1] + 1
    else:                                          # a body with no control of its own: after its last body kit
        body = [i for i, (k, _) in enumerate(kits) if group_of(who, k) == 'body']
        if not body:
            return kits
        at = body[-1] + 1
    groom = next((i for i, (k, _) in enumerate(kits) if _bkind(who, k) in GROOM_FIRST), None)
    if groom is not None and groom < at:           # never after the hair and beard (slidebeard, GitHub #202)
        at = groom
    late = {i for i, (k, _) in rest if i >= at and SHAPE_LAYER.get(k) in SLIDER_LAYERS}   # an earlier version's, after them
    return ([x for i, x in rest if i < at] + [x for i, x in rest if i in late] + new
            + [x for i, x in rest if i >= at and i not in late])


def shape_now(who, recs):
    """{layer: kit} of the slider kits the character's first look record holds."""
    for _slot, _span, kits in recs:
        if kits:
            return {SLIDER_KITS[k]: k for k, _ in kits if k in SLIDER_KITS}
    return {}


# BODY SLIDERS reset (resetsliders-164, Discord svelchris999/s1lentvv/v1.ant "can i make lucia from bodybuilder back to
# normal"): once the body is over-buffed players want the character's default body back. The save keeps no copy of the
# body as it was before the first slider edit (the 'size'/restore copy a single apply hands back is the page's, not
# written into the save), so there is no offline way to undo only Save Garage's slider edits back to the player's
# original shape. Reset instead takes every body-slider control back to its base: it removes every kit on a slider
# layer (SLIDER_LAYERS) from the look records, the body-shape kits the sliders don't offer (non-opt kits on a slider
# layer) too, one control per layer. The build (layer 1e047664) and the body layers the sliders don't govern stay, so
# the body is the base the character's build gives with no shape control on top. This is the same removal body_shape
# does for a pick of {layer: ''} on every slider layer, but it covers the layers shape_now (opt kits only) can't name.
def reset_shape(who, kits):
    """A look record's kits with every body-slider control kit taken out (Reset body sliders): the build and the body
    layers the sliders don't govern stay. One kit per slider layer goes, whether or not the sliders offer its amount."""
    return [x for x in kits if SHAPE_LAYER.get(x[0]) not in SLIDER_LAYERS]


def _bkind(who, kit):
    """What a kit is to the Barber ('style', 'colour', ...), or None."""
    return BB._kind(who, int(kit, 16)) if HEX.match(kit or '') else None


def now(who, recs):
    """Which look the records hold: a preset id, 'own' (no preset kit and her own head), 'mixed', or None."""
    heads = {k for _, _, kits in recs if kits for k, _ in kits if is_head(who, k)}
    if not heads:
        return None
    head = lambda k: (C.OWN[who].get(k) or ROLES.get(k)) == 'head'          # noqa: E731
    cands = {}                                             # look id -> [its look kits], one list per way it was written
    for (w, pid), p in {**PRESETS, **_session()}.items():  # 1.65.0 (kerosene-165): this session's custom looks too
        if w == who and any(k in heads for k, _ in p['face'] if head(k)):
            cands.setdefault(pid, []).append({k for g in GROUPS for k, _ in p[g] if k not in C.OWN[who]})
    for (w, pid), ks in LEGACY.items():                    # 1.60.0: as an earlier version wrote it (1.59.1's Niko)
        if w == who and any(head(k) for k in ks & heads):
            cands.setdefault(pid, []).append(ks)
    found = set(cands)
    if len(found) > 1:      # looks with the same head (1.59.1: Niko Bellic's save keeps Kodak's head kit): the one the
        have = {k for _, _, kits in recs if kits for k, _ in kits}       # records best account for (nowshare-160)
        # Prefer the look that EXPLAINS MORE of the present kits (the greatest ABSOLUTE overlap len(ks & have)), with
        # the fraction kept only as a secondary tiebreak. A fraction on its own is biased to the smaller kit set, so a
        # save holding only PART of a big look loses to a small look it merely brushes: a save of redneck17b's earlier
        # face-and-hair-only form (git 5a894a8c) shares just its head and eyes with Yacht Crew Mid (F), yet those two
        # kits were a larger fraction of Yacht's six than of redneck's ~16, so now() mis-read a redneck save as Yacht.
        # Absolute overlap reads it as redneck (it accounts for five of the save's kits, Yacht for two), while the
        # fraction tiebreak still lets a save holding ALL of a small look beat a bigger look it is a subset of.
        # Niko-over-Kodak is unchanged: a Niko save holds Niko's whole kit set and none of Kodak's own body or skin, so
        # Niko wins on absolute overlap too.
        share = {}
        for pid in found:
            share[pid] = max((len(ks & have), len(ks & have) / len(ks)) if ks else (0, 0) for ks in cands[pid])
        top = max(share.values())
        best = [pid for pid in found if share[pid] == top]
        if len(best) == 1:
            return best[0]
    if len(found) == 1:
        return found.pop()
    return 'mixed' if found else None


def _text(kits):
    return b'[' + b','.join(b'{"$0x65121749":{"$data":"0x%s"},"$0x3eaddcd7":{"$data":"0x%s"}}' % (k.encode(), s.encode())
                            for k, s in kits) + b']'


def _choice(who, c):
    if not isinstance(c, dict) or set(c) - {'preset', 'parts', 'restore', 'shape', 'size', 'ownSkin', 'addPieces', 'redraw', 'custom', 'hashes', 'resetShape'} or ('preset' in c and 'restore' in c):
        raise fl.FeatureError('bad_request', who)
    if 'resetShape' in c:                          # BODY SLIDERS reset (resetsliders-164): take every slider kit out, alone
        if c['resetShape'] is not True or set(c) - {'resetShape'}:
            raise fl.FeatureError('bad_request', who)
        return ('reset', None, None, None, None)
    # 1.62.0 (anyhash-162): custom hashes (charlookshash.py), alone here (apply() writes a look or sliders picked with
    # them first); 'hashes': the custom hashes written before, with a look, 'own' or the custom ones
    hashes = AH()._hashes(who, c['hashes']) if 'hashes' in c else {}
    if 'hashes' in c and 'restore' in c:
        raise fl.FeatureError('bad_request', who)
    if 'custom' in c:
        if set(c) - {'custom', 'hashes'}:
            raise fl.FeatureError('bad_request', who)
        return ('custom', AH().entries(who, c['custom']), None, None, None, hashes)
    if 'ownSkin' in c and (not isinstance(c['ownSkin'], bool) or 'preset' not in c):     # 1.60.0 (npcskin)
        raise fl.FeatureError('bad_request', who)
    if 'addPieces' in c and (not isinstance(c['addPieces'], bool) or 'preset' not in c):  # 1.62.0 (nikoraid)
        raise fl.FeatureError('bad_request', who)
    if 'redraw' in c and not isinstance(c['redraw'], bool):   # EXPERIMENTAL first-zone redraw (vickiredraw2-164)
        raise fl.FeatureError('bad_request', who)
    shape = _sliders(who, c['shape']) if 'shape' in c else None          # BODY SLIDERS: with a look, or alone
    if 'preset' not in c and 'restore' not in c:
        if shape is None or 'parts' in c or 'hashes' in c:
            raise fl.FeatureError('bad_request', who)
        size = c.get('size')                       # the kept copy's file length (a take-out gives that file back)
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or not 0 < size < 1 << 31):
            raise fl.FeatureError('bad_request', who)
        return ('shape', None, size, None, shape)
    if 'size' in c:
        raise fl.FeatureError('bad_request', who)
    if 'restore' in c and shape is not None:
        raise fl.FeatureError('bad_request', who)
    if 'restore' in c:
        r = c['restore']
        if not isinstance(r, dict) or set(r) - {'records', 'size', 'worn', 'barber', 'whole', 'anyway', 'hashes'} or not isinstance(r.get('records'), dict) or not r['records']:
            raise fl.FeatureError('bad_request', who)
        rh = AH()._hashes(who, r['hashes']) if 'hashes' in r else {}     # 1.62.0 (anyhash-162): custom hashes written
        if 'anyway' in r and r['anyway'] is not True:                  # 1.61.0 (lookback): PUT IT BACK ANYWAY
            raise fl.FeatureError('bad_request', who)
        whole = _whole_copy(who, r['whole']) if r.get('whole') is not None else None     # 1.60.0 (nikolook)
        row = r.get('barber')
        if row is not None and not _row_copy_ok(who, row):
            raise fl.FeatureError('bad_request', who)
        ptr = None
        if r.get('worn') is not None:
            w = r['worn']
            if not isinstance(w, dict) or set(w) - {'active', 'last'} or not all(isinstance(v, str) and HEX.match(v) for v in w.values()):
                raise fl.FeatureError('bad_request', who)
            ptr = {{'active': K_ACTIVE, 'last': K_LAST}[k]: v for k, v in w.items()}
        size = r.get('size')
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or not 0 < size < 1 << 31):
            raise fl.FeatureError('bad_request', who)
        recs = {}
        for slot, kits in r['records'].items():
            if not isinstance(slot, str) or not HEX.match(slot) or not isinstance(kits, list):
                raise fl.FeatureError('bad_request', who)
            if not all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) and HEX.match(y) for y in x) for x in kits):
                raise fl.FeatureError('bad_request', who)
            recs[int(slot, 16)] = [tuple(x) for x in kits]
        if r.get('anyway'):
            p = kept_look(who, recs, row)
            return ('preset', ({**p, 'hashes': rh} if rh else p, list(GROUPS)), None, None, None)
        return ('restore', recs, size, ptr, row, whole, rh)
    pid = c['preset']
    p = _preset(who, pid) if isinstance(pid, str) else None
    parts = c.get('parts', list(PARTS if p and p.get('cw') else GROUPS))
    if not isinstance(pid, str) or not isinstance(parts, list) or not parts or set(parts) - set(PARTS):
        raise fl.FeatureError('bad_request', who)
    if not _has_preset(who, pid):
        other = next((w for w in WHO if _has_preset(w, pid)), None)
        raise fl.FeatureError('not_offered', other)
    p = _preset(who, pid)
    if p.get('whole'):                # 1.60.0 (nikolook): a confirmed recipe goes in whole, whatever parts are ticked
        parts = list(PARTS)
    parts = [g for g in PARTS if g in parts and p.get(g) and (g != 'outfit' or p.get('cw') or p.get('pieces'))]
    if not parts:                     # a story face has no body: her own stays; the outfit part is a CW look's (or
        # a look's with LOOK_PIECES, 1.60.0) only
        raise fl.FeatureError('bad_request', who)
    if c.get('ownSkin'):              # 1.60.0 (npcskin): the player's own skin, for any look that brings another's
        if not own_skin_strips(p):    # (1.63.0 lucskintoggle: a confirmed look too, an opt-in; off it writes as before)
            raise fl.FeatureError('bad_request', who)
        p = own_skin(p)               # (the parts stay the look's: a body of hands and feet only still gives hers back)
    if c.get('addPieces'):            # 1.62.0 (nikoraid): a recipe look's other pieces too, for a look with them only
        if not recipe_of(p) or (who, pid) not in RECIPE_PIECES:
            raise fl.FeatureError('bad_request', who)
        p = {**p, 'pieces': [list(x) for x in RECIPE_PIECES[(who, pid)]['kits']]}
    if c.get('redraw'):               # EXPERIMENTAL first-zone redraw (vickiredraw2-164): a confirmed look only
        if (who, pid) not in REDRAW_ZONE1:
            raise fl.FeatureError('bad_request', who)
        p = {**p, 'redraw': True, 'id': pid}
    if hashes:                        # 1.62.0 (anyhash-162): the custom hashes written before come out with the look's parts
        if recipe_of(p):
            raise fl.FeatureError('bad_request', who)
        p = {**p, 'hashes': hashes}
    return ('preset', (p, parts), None, None, shape)


FIELD_TOKEN = re.compile(r'^(-?\d{1,64}(\.\d{1,12})?|true|false)$')


def _whole_copy(who, w):
    """A kept 'whole' (read()'s 'own', 1.60.0 nikolook) as the page sends it back, checked: {'records': {slot: [(kit,
    state)]}, 'cache': the array's text (sent as its entries, None for an empty one), 'fields': {key: token},
    'director': {'rows': [(index, row bytes)], 'n'}}. bad_request otherwise. The cache is the save's own as recipe_copy()
    kept it: an empty one, or entries the game wrote otherwise (their kit not first: CACHE_SKIP), go back as they were
    (1.60.0 fixtests2: Put back refused those, while the look writes over them)."""
    bad = fl.FeatureError('bad_request', who)
    if not any(w_ == who for w_, _ in RECIPE) or not isinstance(w, dict) or set(w) - {'records', 'cache', 'fields', 'director'}:
        raise bad
    out = {}
    recs = w.get('records', {})
    if not isinstance(recs, dict) or len(recs) > 8:
        raise bad
    out['records'] = {}
    for slot, kits in recs.items():
        if (not isinstance(slot, str) or not HEX.match(slot) or not isinstance(kits, list) or len(kits) > 512
                or not all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) and HEX.match(y) for y in x) for x in kits)):
            raise bad
        out['records'][int(slot, 16)] = [tuple(x) for x in kits]
    if 'cache' in w:
        c = w['cache']
        if (not isinstance(c, list) or not len(c) <= 4096
                or not all(x is None or (isinstance(x, str) and len(x) <= 1 << 20 and x.isascii()) for x in c)):
            raise bad
        cb = b'[' + b','.join(EMPTY_ENTRY if x is None else x.encode('ascii') for x in c) + b']'
        try:
            v = json.loads(cb)
            els = fl.elements(cb, 0)
            # one object each, as kept (the game's way or not: the save's own entries, given back as they were)
            if len(els) != len(c) or any(cb[a] != ord('{') for a, _ in els) or not all(isinstance(x, dict) for x in v):
                raise ValueError
        except (ValueError, IndexError, fl.FeatureError) as e:
            raise bad from e
        out['cache'] = cb
    if 'fields' in w:
        f = w['fields']
        keys = {NK.ARMOUR[0]} | set(NK.FIELDS)
        if not isinstance(f, dict) or set(f) - keys or not all(isinstance(v, str) and FIELD_TOKEN.match(v) for v in f.values()):
            raise bad
        out['fields'] = dict(f)
    if 'director' in w:
        d = w['director']
        if (not isinstance(d, dict) or set(d) != {'rows', 'n'} or not isinstance(d['n'], int) or isinstance(d['n'], bool)
                or not 0 <= d['n'] < 1 << 16 or not isinstance(d['rows'], list) or len(d['rows']) > 64):
            raise bad
        rows = []
        for x in d['rows']:
            if (not isinstance(x, list) or len(x) != 2 or not isinstance(x[0], int) or isinstance(x[0], bool)
                    or not 0 <= x[0] < d['n'] or not isinstance(x[1], str) or len(x[1]) > 4096):
                raise bad
            try:
                v = json.loads(x[1])
            except ValueError as e:
                raise bad from e
            # a row as the game writes it (compact, its own key order) of this character
            if (not isinstance(v, dict) or json.dumps(v, separators=(',', ':')) != x[1]
                    or v.get(K_OWNER) != P.OUTFIT_KEY[who]):
                raise bad
            rows.append((x[0], x[1].encode('ascii')))
        if len({i for i, _ in rows}) != len(rows):
            raise bad
        out['director'] = {'rows': sorted(rows), 'n': d['n']}
    return out


def _row_copy_ok(who, c):
    """A kept hairstyle row (style_row()) as the page sends it back (Jason's since 1.59.0, Lucia's since 1.60.0)."""
    ints = ('pos', 'at', 'n', 'items')
    return (who in WHO and isinstance(c, dict) and set(c) == set(ints) | {'row', 'entry', 'item', 'guid'}
            and all(isinstance(c[k], int) and not isinstance(c[k], bool) and 0 <= c[k] < 1 << 24 for k in ints)
            and isinstance(c['row'], list) and 0 < len(c['row']) < 64
            and all(isinstance(x, str) and ROW_TOKEN.match(x) for x in c['row'] + [c['entry']])
            and isinstance(c['item'], str) and HEX.match(c['item']) and isinstance(c['guid'], str)
            and re.fullmatch(r'-?\d{1,20}', c['guid']) is not None)


BASE_LOOK = 0x3db5f65a                                    # the base look record (module docstring)


def kept_look(who, recs, row=None):
    """PUT IT BACK ANYWAY (1.61.0, lookback): the kept copy ({slot: [(kit, state)]}) as a look of the player's own, for
    when the exact restore is refused (restore_mismatch: the game rewrote the look records since the copy was kept).
    Its face, hair and body kits (by group_of) of the base look record 3db5f65a (else the first record of the copy that
    holds the player's own head), in the copy's order and states, written the way 'own' writes the look the game gives
    (id 'own': every kit of those groups in each look record comes out, the copy's go in; everything else the records
    hold now stays). Refused (restore_invalid) unless the copy is a look of the player's own as read() keeps it: the
    player's own head, read as 'own' (now()), and no other character's head or eyes anywhere in it. The kept barber row goes with it
    ('keptRow', put back only where put_style takes it)."""
    def own_rec(kits):
        return any(C.OWN[who].get(k) in HEAD_ROLES for k, _ in kits)
    heads = [s for s, kits in recs.items() if s != WORN and s not in OUTFIT_SLOTS and own_rec(kits)]
    if not heads:
        raise fl.FeatureError('restore_invalid', who)
    # the copy reads as the player's own look, as read() decides it ('own'), with no other character's head or eyes
    if (now(who, [(s, None, kits) for s, kits in recs.items() if s != WORN]) != 'own'
            or any(is_head(who, k) and k not in C.OWN[who] for kits in recs.values() for k, _ in kits)):
        raise fl.FeatureError('restore_invalid', who)
    src = recs[BASE_LOOK if BASE_LOOK in heads else heads[0]]
    p = {'id': 'own', 'who': who, 'name': P.NAME[who], 'model': PRESETS[(who, 'own')]['model'], 'src': 'own',
         'kept': True, 'outfit': [], **{g: [[k, s] for k, s in src if group_of(who, k) == g] for g in GROUPS}}
    if not p['face'] or not any(is_head(who, k) for k, _ in p['face']):
        raise fl.FeatureError('restore_invalid', who)
    # each record the copy holds gets its own groups back (the game keeps fewer kits in 2750d0b2 than in 3db5f65a); a
    # record the copy doesn't hold gets the base record's
    p['bySlot'] = {s: {g: [[k, st] for k, st in recs[s] if group_of(who, k) == g] for g in GROUPS} for s in heads}
    if row is not None:
        p['keptRow'] = row
    return p


def restore_check(b, who, restore):
    """(1.61.0, lookback) Whether the kept copy can go back into this save, nothing written: {'match': the exact restore
    is taken, 'anyway': PUT IT BACK ANYWAY is (kept_look), 'problem': the exact restore's refusal or None}. The page
    asks before it offers "Put back", so a copy the game's later writes no longer match says so on the card, with the
    ways back, instead of failing at Save edits."""
    if who not in WHO or not isinstance(restore, dict):
        raise fl.FeatureError('bad_request', who)
    restore = {k: v for k, v in restore.items() if k != 'anyway'}
    out = {'match': False, 'anyway': False, 'problem': None}
    try:
        apply(b, {'experimental': True, who: {'restore': restore}})
        out['match'] = True
    except fl.FeatureError as e:
        out['problem'] = str(e)
    if out['match']:
        return out
    try:
        apply(b, {'experimental': True, who: {'restore': {**restore, 'anyway': True}}})
        out['anyway'] = True
    except fl.FeatureError:
        pass
    return out


def _kitid(e):
    m = re.match(rb'\{"\$0x65121749":\{"\$data":"0x([0-9a-f]{8})"\}', e)
    if not m:
        raise fl.FeatureError('looks_layout', 'cache')
    return m.group(1).decode()


def worn_state(t, who):
    """The worn record and the cache of the character's entry: {'kits': (span, [(kit, state)]) or None, 'cache': (span,
    [entry bytes]) or None, 'ptr': {key: (span, slot)}}."""
    m = _entry(t, who)
    out = {'kits': None, 'cache': None, 'ptr': {}}
    for ra, _ in fl.elements(t, m[K_SAVED][0]):
        if t[ra] != ord('{'):
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        if t[slice(*rm.get('$key', (0, 0)))] != b'"0x%08x"' % WORN or K_KITS not in rm or t[rm[K_KITS][0]] != ord('['):
            continue
        kits = []
        for ka, kz in fl.elements(t, rm[K_KITS][0]):
            k = KIT.fullmatch(t[ka:kz])
            if not k:
                kits = None
                break
            kits.append((k.group(1).decode(), k.group(2).decode()))
        out['kits'] = (rm[K_KITS], kits)
    if K_CACHE in m and t[m[K_CACHE][0]] == ord('['):
        out['cache'] = (m[K_CACHE], [bytes(t[x:y]) for x, y in fl.elements(t, m[K_CACHE][0])])
    for k in (K_ACTIVE, K_LAST):
        if k in m:
            v = re.fullmatch(rb'\{"\$data":"0x([0-9a-f]{8})"\}', t[slice(*m[k])])
            if v:
                out['ptr'][k] = (m[k], v.group(1).decode())
    return out


def hair_tints(t, who):
    """(1.62.0, vickihair-162; VICKI'S HAIR COLOUR) The section with every HAIR_TINT entry of the character's render
    cache still at tint 0 (a look written before 1.62.0, or the working Vicki save itself) given 255, and the kits
    changed: (t, []) when there is none, or the cache isn't laid out the game's way. Only those three numbers of those
    entries change; checked here (the section parses to the old one with them, and a second pass changes nothing)."""
    try:
        st = worn_state(t, who)
    except fl.FeatureError:
        return t, []
    if st['cache'] is None:
        return t, []
    span, entries = st['cache']
    if bytes(t[span[0]:span[1]]) != b'[' + b','.join(entries) + b']':
        return t, []
    try:
        ids = [_kitid(e) for e in entries]
    except fl.FeatureError:
        return t, []
    new = [tinted(k, e) for k, e in zip(ids, entries)]
    fixed = [k for k, e, n in zip(ids, entries, new) if e != n]
    if not fixed:
        return t, []
    t2 = t[:span[0]] + b'[' + b','.join(new) + b']' + t[span[1]:]
    try:
        exp, got = json.loads(t), json.loads(t2)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    ent = next(x for x in exp[fl.CODE][fl.key(LOOKS)][K_OUTFITS] if x.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])
    for x in ent[K_CACHE]:
        if x.get(K_KIT, {}).get('$data', '')[2:] in fixed:
            x.update({'$0xc4d75d79': 255, '$0xf4fb3dec': 255, '$0xab5d2a85': 255})
    if exp != got or hair_tints(t2, who)[1]:
        raise fl.FeatureError('verify_failed')
    return t2, fixed


# ---------------------------------------------------------------- 1.60.0 (nikolook): a confirmed recipe, written whole
NK_CACHE = NK.CACHE.encode('ascii')                        # the recipe's render cache, as its exact text
NK_SPLIT = [NK_CACHE[a:z] for a, z in fl.elements(NK_CACHE, 0)]
NK_ENTRIES = frozenset(e for e in NK_SPLIT if _kitid(e) != '00000000')    # its 12 entries (no other look has these bytes)
NK_ROWS = [r.encode('ascii') for r in NK.DIRECTOR_ROWS]
if ([_kitid(e) for e in NK_SPLIT] != NK.CACHE_KITS + ['00000000'] * NK.CACHE_EMPTY
        or any(e in ALL_CACHE.values() for e in NK_ENTRIES)):
    raise ValueError('recipe cache')
K_RPG = '$0x86a96822'                                      # RPGData: the sweat and dirt the recipe clears
DIRECTOR = 0x20c37cf5                                      # ScriptSaveBlock: AppearanceDirectorSlotSaveData rows
K_DIRECTOR = ('$0x24d043f2', fl.key(DIRECTOR), '$0x45a134ec', '$0xb77ca06f')
K_OWNER = '$0x6930c493'                                    # CharacterHash: whose row it is


def recipe_of(p):
    """The recipe data module of a look written whole (RECIPE), or None."""
    return RECIPE.get((p.get('who'), p.get('id'))) if p.get('recipe') else None


def _slots(t, who):
    """{slot: ((start, end) of its kits list, [(kit, state)] or None when a kit isn't in the game's form)} of every
    record of the character's entry (records() gives those that hold a head)."""
    m = _entry(t, who)
    out = {}
    for ra, _ in fl.elements(t, m[K_SAVED][0]):
        if t[ra] != ord('{'):
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        key = re.fullmatch(rb'"0x([0-9a-f]{8})"', t[slice(*rm.get('$key', (0, 0)))])
        if not key or K_KITS not in rm or t[rm[K_KITS][0]] != ord('['):
            continue
        kits = []
        for ka, kz in fl.elements(t, rm[K_KITS][0]):
            k = KIT.fullmatch(t[ka:kz])
            if not k:
                kits = None
                break
            kits.append((k.group(1).decode(), k.group(2).decode()))
        out[int(key.group(1), 16)] = (rm[K_KITS], kits)
    return out


def recipe_list(nk, slot):
    """The recipe's kits of a record [(kit, state)], or None for a record it doesn't write."""
    ks = nk.RECORDS.get('%08x' % slot)
    return None if ks is None else [(k, nk.STATE) for k in ks]


def recipe_pieces(p):
    """The pieces a recipe look's pick adds (RECIPE_PIECES, 1.62.0 nikoraid: 'addPieces' put them on the pick), or []."""
    return [tuple(x) for x in p.get('pieces') or []] if recipe_of(p) else []


def recipe_worn(who, p):
    """The worn record a recipe look writes: the recipe's, or with its added pieces (recipe_pieces) the recipe's less the
    player's catalogue pieces on the slots they take (Jason's T-shirt), with the pieces after it."""
    new = recipe_list(recipe_of(p), WORN)
    pieces = recipe_pieces(p)
    if not pieces:
        return new
    slots = set(RECIPE_PIECES[(who, p['id'])]['slots'].values())
    code = items.WHO_CODE[who]

    def theirs(k):
        e = items.ITEMS.get(int(k, 16)) if HEX.match(k or '') else None
        return bool(e and e.get('s') in slots and code in e.get('c', ''))
    return [x for x in new if not theirs(x[0])] + pieces


def recipe_cache(p):
    """The render cache a recipe look writes, as text: the recipe's (NK_CACHE), or with its added pieces their built
    entries in its first empty places from entry 12 (CACHE_A), every other entry and its text as the recipe holds it."""
    pieces = recipe_pieces(p)
    if not pieces:
        return NK_CACHE
    spans = list(fl.elements(NK_CACHE, 0))
    free = [i for i in range(CACHE_A, len(spans)) if _kitid(NK_SPLIT[i]) == '00000000']
    if len(free) < len(pieces) or any(k not in ALL_CACHE for k, _ in pieces):
        raise ValueError('recipe pieces')
    put = dict(zip(free, (ALL_CACHE[k] for k, _ in pieces)))
    out = NK_CACHE
    for i in sorted(put, reverse=True):
        a, z = spans[i]
        out = out[:a] + put[i] + out[z:]
    return out


def recipe_holds(who, slot, kits):
    """Whether a record holds what a recipe of this character wrote there (body sliders aside)."""
    if kits is None:
        return False
    plain = lambda ks: [x for x in ks if x[0] not in SLIDER_KITS]      # noqa: E731
    return any(w == who and recipe_list(nk, slot) is not None and plain(kits) == plain(recipe_list(nk, slot))
               for (w, _), nk in RECIPE.items())


def recipe_plan(t, who, p, pick=None):
    """[(slot, span, old kits, new kits)] of the recipe's look records (BASE, COPY, STORY; the worn record is extras()):
    BASE must be there, a missing COPY or STORY is left out (module docstring, NIKO BELLIC CONFIRMED ON PS5)."""
    nk = recipe_of(p)
    allr = _slots(t, who)
    if int(nk.BASE, 16) not in allr:
        raise fl.FeatureError('looks_layout', nk.BASE)
    out = []
    for name in (nk.BASE, nk.COPY, nk.STORY):
        slot = int(name, 16)
        if slot not in allr:
            continue
        span, kits = allr[slot]
        if kits is None:
            raise fl.FeatureError('looks_layout', name)
        new = body_shape(who, recipe_list(nk, slot), pick)
        if new != kits:
            out.append((slot, span, kits, new))
    return out


def field_spans(t, who):
    """{key: ((start, end), token)} of the values the recipe sets: bCachedArmourValues on the entry, and RPGData's sweat
    and dirt (NK.FIELDS); a key the entry doesn't hold isn't there."""
    m = _entry(t, who)
    out = {}
    if NK.ARMOUR[0] in m:
        out[NK.ARMOUR[0]] = (m[NK.ARMOUR[0]], bytes(t[slice(*m[NK.ARMOUR[0]])]))
    if K_RPG in m and t[m[K_RPG][0]] == ord('{'):
        for k, vs, ve in fl.members(t, m[K_RPG][0]):
            if k in NK.FIELDS:
                out[k] = ((vs, ve), bytes(t[vs:ve]))
    for k, (_, tok) in out.items():
        if not FIELD_TOKEN.match(tok.decode('ascii', 'replace')):
            raise fl.FeatureError('looks_layout', k)
    return out


RECIPE_FIELDS = {NK.ARMOUR[0]: NK.ARMOUR[1], **NK.FIELDS}


def director_rows(t):
    """((start, end) of the director rows array, [(row bytes, CharacterHash or None)]); looks_layout 'director' when it
    can't be read or isn't written compact, as the game writes it (the way back must give it back byte for byte)."""
    try:
        s, e = fl.walk(t, *K_DIRECTOR)
        if t[s] != ord('['):
            raise ValueError
        rows = []
        for a, z in fl.elements(t, s):
            if t[a] != ord('{'):
                raise ValueError
            m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
            rows.append((bytes(t[a:z]), int(t[slice(*m[K_OWNER])]) if K_OWNER in m else None))
    except (fl.FeatureError, KeyError, IndexError, ValueError) as ex:
        raise fl.FeatureError('looks_layout', 'director') from ex
    if t[s:e] != b'[' + b','.join(r for r, _ in rows) + b']':
        raise fl.FeatureError('looks_layout', 'director')
    return (s, e), rows


def _director_text(t, span, rows):
    return t[:span[0]] + b'[' + b','.join(rows) + b']' + t[span[1]:]


def director_put(t, owner, new_rows):
    """The section with every row of owner replaced by new_rows at the place of the first one (at the start without
    one); the other owners' rows stay, in their order, byte for byte."""
    span, rows = director_rows(t)
    keep, at = [], None
    for r, o in rows:
        if o == owner:
            at = len(keep) if at is None else at
        else:
            keep.append(r)
    at = 0 if at is None else at
    return _director_text(t, span, keep[:at] + list(new_rows) + keep[at:])


def director_back(t, owner, copy, nk):
    """(the section with the kept rows of owner back in their places, None) where the save holds the recipe's rows,
    or (t, why): 'same' (the kept rows are there), 'changed' (the rows aren't the recipe's, or the other owners' rows
    changed in number since the copy was kept)."""
    span, rows = director_rows(t)
    mine = [r for r, o in rows if o == owner]
    if mine == [r for _, r in copy['rows']]:
        return t, 'same'
    others = [r for r, o in rows if o != owner]
    if mine != [r.encode('ascii') for r in nk.DIRECTOR_ROWS] or len(others) + len(copy['rows']) != copy['n']:
        return t, 'changed'
    new = list(others)
    for i, r in copy['rows']:
        new.insert(i, r)
    return _director_text(t, span, new), None


def director_check(t0, t1, owner, rows):
    """The section parses to the old one with exactly these rows of owner, the other owners' as they were."""
    try:
        a, z = json.loads(t0), json.loads(t1)
    except ValueError:
        return False
    node, got = a, z
    for k in K_DIRECTOR[:-1]:
        node, got = node[k], got[k]
    old = node[K_DIRECTOR[-1]]
    new = got[K_DIRECTOR[-1]]
    if [r for r in old if r.get(K_OWNER) != owner] != [r for r in new if r.get(K_OWNER) != owner]:
        return False
    if [r for r in new if r.get(K_OWNER) == owner] != [json.loads(r) for r in rows]:
        return False
    node[K_DIRECTOR[-1]] = new
    return a == z


def recipe_copy(t, who, b, recs):
    """read()'s 'own' 'whole' for a character with a recipe look (1.60.0, nikolook): what the recipe changes that the
    rest of the copy doesn't hold, as the save has it ({} when nothing can be read)."""
    nk = next((nk for (w, _), nk in RECIPE.items() if w == who), None)
    if nk is None:
        return None
    out = {}
    allr = _slots(t, who)
    have = {s for s, _, _ in recs}
    out['records'] = {'%08x' % s: [list(x) for x in allr[s][1]] for s in (int(x, 16) for x in nk.RECORDS)
                      if s in allr and s not in have and s != WORN and allr[s][1] is not None}
    st = worn_state(t, who)
    if st['cache'] is not None:                # its entries, an empty one as None (most of a game cache: 308 bytes each)
        raw, entries = bytes(t[slice(*st['cache'][0])]), st['cache'][1]
        if raw.isascii() and raw == b'[' + b','.join(entries) + b']':
            out['cache'] = [None if e == EMPTY_ENTRY else e.decode('ascii') for e in entries]
    try:
        out['fields'] = {k: tok.decode('ascii') for k, (_, tok) in field_spans(t, who).items()}
    except fl.FeatureError:
        pass
    try:
        _, rows = director_rows(fl.Save(b).text(DIRECTOR))
        owner = P.OUTFIT_KEY[who]
        out['director'] = {'rows': [[i, r.decode('ascii')] for i, (r, o) in enumerate(rows) if o == owner], 'n': len(rows)}
    except (fl.FeatureError, money.SaveError, KeyError, ValueError, IndexError, UnicodeDecodeError):
        pass
    return out


def cache_for(entries, worn, who='lucia', look=None, gone=()):
    """The cache with the entries of the worn record's look kits in it (CW: a working save's bytes; the rest built
    from the game's data, charlookscache.py), as the working saves hold them: the second zone (entries 12-21) takes them
    first (a CW look's in its working save's order; any other look's head, eyes, hair, hands, feet, lashes, eye caps
    and teeth), then the entries that were in that zone before; what doesn't fit follows entry 22, with the body
    decals, skin overlays, make-up and tattoos last. A worn record without such kits gives the cache the game wrote.
    look: a community save's look (1.59.1): its own entries, in its save's order (zone, then after and looked).
    gone: kits whose entries come out even when no look holds them (1.61.0, GitHub #427: a hairstyle the write took out
    of the worn record, the game's own entry for an NPC style among them)."""
    if len(entries) < CACHE_N:
        raise fl.FeatureError('looks_layout', 'cache')
    ours = [k for k in dict.fromkeys(k for k, _ in worn) if k in ALL_CACHE]
    src = ALL_CACHE
    if look and look.get('community'):
        src = {**ALL_CACHE, **look['cache']}
        zr = {k: i for i, k in enumerate(look['zone'])}
        ar = {k: i for i, k in enumerate(look['after'] + look['looked'])}
        zone = sorted((k for k in ours if k in zr), key=zr.get)
        after = sorted((k for k in ours if k not in zr), key=lambda k: ar.get(k, len(ar)))
        return _cache_seq(entries, zone, after, src, gone)
    # the places of the working save these kits come from (looks share kits: Valentina wears Mandy's hands and lashes)
    d = max(CW.LOOKS.values(), key=lambda d: len(set(d['zone'] + d['after']) & set(ours)), default=None)
    if d and set(ours) <= set(CW_CACHE):                  # a working save's look: as before (1.57.0)
        zr = {k: i for i, k in enumerate(d['zone'])}
        ar = {k: i for i, k in enumerate(d['after'])}
        inzone = lambda k: k in zr if k in zr or k in ar else k in _ZRANK  # noqa: E731
        zone = sorted((k for k in ours if inzone(k)), key=lambda k: (zr.get(k, 99), _ZRANK.get(k, 99)))
        after = sorted((k for k in ours if not inzone(k)), key=lambda k: (ar.get(k, 99), _ARANK.get(k, 99)))
    else:                                                  # any other look: by the role of each piece (1.59.0: Jason's
        wr, zr = worn_roles(who), zone_roles(who)          # in the Hulk save's order)
        rank = lambda k: wr.index(ROLES[k]) if ROLES.get(k) in wr else 99  # noqa: E731
        zone = sorted((k for k in ours if ROLES.get(k) in zr), key=lambda k: zr.index(ROLES[k]))
        after = sorted((k for k in ours if ROLES.get(k) not in zr), key=rank)
    return _cache_seq(entries, zone, after, src, gone)


def closed(entries):
    """(1.62.0, lucianpc; HOLES IN THE RENDER CACHE) The game's cache as the way back from a look gives it: the empty
    entries of the second zone and past entry 22 dropped, the rest in their order from entry 12 (zone padded with empty
    entries, entries 0-11 and 22 as they are). None when one of those empty entries isn't the one the game writes
    (EMPTY_ENTRY), so nothing but the game's empty entries can be lost; the entries as they are when there is no hole."""
    rest = entries[CACHE_A:CACHE_A + CACHE_B] + entries[CACHE_A + CACHE_B + 1:]
    if len(entries) < CACHE_N or any(_kitid(e) == '00000000' and e != EMPTY_ENTRY for e in rest):
        return None
    if any(_kitid(e) in ALL_CACHE for e in rest):              # a look's entries: not the game's own cache
        return None
    return _cache_seq(entries, [], [], ALL_CACHE)


def _cache_seq(entries, zone, after, src, gone=()):
    """The cache with these look entries (src: kit -> entry) in the second zone first, then the entries that were there
    that no look holds (but those of gone), then the rest past entry 22."""
    rest = entries[CACHE_A:CACHE_A + CACHE_B] + entries[CACHE_A + CACHE_B + 1:]
    user = [e for e in rest if _kitid(e) != '00000000' and _kitid(e) not in ALL_CACHE and _kitid(e) not in gone]
    seq = [src[k] for k in zone] + user + [src[k] for k in after]
    zb = seq[:CACHE_B] + [EMPTY_ENTRY] * max(0, CACHE_B - len(seq))
    return entries[:CACHE_A] + zb + [entries[CACHE_A + CACHE_B]] + seq[CACHE_B:]


# ---------------------------------------------------------------- EXPERIMENTAL first-zone redraw (vickiredraw2-164)
# THE FIRST-ZONE REDRAW (OFF BY DEFAULT; module docstring, EXPERIMENTAL FIRST-ZONE REDRAW)
# The game reads a look's hair colour and body shape from the FIRST render-cache zone (entries 0..11). Save Garage's
# normal write never touches that zone: entries 0..11 are save-specific and partly game-owned (the leading entries a
# genuinely game-drawn save holds, e.g. the confirmed Vicki save SARC0007's 7e57da41 / bc3515b9, are game-state the
# game produced and cannot be reconstructed offline), so a fresh apply leaves the hair-colour entry 103632d5 past the
# first zone and the game can draw black hair (todo_164/vickifix.md, vicki-dari.md). This flag is a SAFE, holes-only
# experiment: for a confirmed look it may copy the look's own hair-colour and body/shape render-cache entries - the
# EXACT bytes the confirmed game-drawn save holds in its first zone and Save Garage already produces for the look
# (every entry below is in ALL_CACHE byte-for-byte equal to SARC0007's first-zone entry, verified in
# tests/test_vickiredraw2_164.py) - into the EMPTY (hole) slots of the FIRST zone ONLY. HARD INVARIANTS (all proved by
# that test): it NEVER overwrites a non-empty first-zone slot (it writes only where the slot is EMPTY_ENTRY, and
# asserts so before writing); if there are not enough holes it writes nothing more; with the flag off the cache is
# byte-identical to a normal apply (the place step never runs, and the reverse step is a no-op on any save we did not
# redraw); and it is reversible - taking the look off (Put own look back, 'own', another look) removes exactly the
# entries it placed. The reverse is proved safe, not guessed: a first-zone slot holding one of a look's REDRAW_ZONE1
# entries is cleared back to EMPTY_ENTRY only when re-running the place step over the cleared zone reproduces the
# current zone byte-for-byte (_redraw_zone1), which the hair-colour-first order below makes true only for a zone this
# redraw itself produced - never for a genuinely game-drawn zone (SARC0007 holds the hair-colour entry LAST, so the
# round-trip fails there and its first zone is left untouched). EXPERIMENTAL: it writes into spare render-cache slots
# the game may or may not read, so it may change nothing in game; keep a backup.
# {(who, look id): the entries to place, as ordered kit ids - the hair colour FIRST (so it lands whenever any hole is
#  free, and so the round-trip reverse recognises only our own layout), then the body/shape entries}.
REDRAW_ZONE1 = {
    ('lucia', 'vicki'): ('103632d5',                 # Vicki's own hair-colour entry (magenta/black; read from zone 1)
                         '9187134f', '9c73231c', '0a4780c5', 'c16b785b', '535c3858',   # Vicki's body/shape entries,
                         '01f83d44', '4a8df156', '55bc168d', '3845e72b'),              # SARC0007's first-zone look set
}
if any(k not in ALL_CACHE for ks in REDRAW_ZONE1.values() for k in ks):  # every redraw entry must have its game bytes
    raise ValueError('redraw zone1 kit without a cache entry')


def _fz_place(fz, kits):
    """The first zone (list of 12 entry bytes) with each of `kits` (ordered kit ids) not already in it copied into the
    next EMPTY_ENTRY hole, in order, until the holes run out. Only EMPTY_ENTRY slots are ever written (asserted); a
    non-empty (game-owned) slot is never touched. Deterministic (the reverse relies on it)."""
    fz = list(fz)
    present = {_kitid(e) for e in fz}
    for k in kits:
        if k in present:
            continue
        hole = next((i for i, e in enumerate(fz) if e == EMPTY_ENTRY), None)
        if hole is None:
            break
        assert fz[hole] == EMPTY_ENTRY                       # holes only: never overwrite a non-empty first-zone slot
        fz[hole] = ALL_CACHE[k]
        present.add(k)
    return fz


def _fz_clear(fz, kits):
    """The first zone with every slot holding one of `kits` set back to EMPTY_ENTRY."""
    kset = set(kits)
    return [EMPTY_ENTRY if _kitid(e) in kset else e for e in fz]


def _redraw_zone1(got, who, look):
    """Apply the first-zone redraw to a built cache `got` and return it (the first zone only is ever changed).
    PLACE: when `look` is a confirmed look picked with the redraw flag on (look['redraw'] and (who, id) in
    REDRAW_ZONE1), copy its REDRAW_ZONE1 entries into the first zone's holes. REVERSE (any other write, including a
    restore where look is None, 'own', or a look picked without the flag): clear a first zone this redraw produced back
    to its holes - only when re-placing over the cleared zone reproduces the current zone exactly, so a genuinely
    game-drawn first zone (which orders the entries differently) is never touched."""
    if len(got) < CACHE_N:
        return got
    fz = got[:CACHE_A]
    if look and look.get('redraw') and (who, look.get('id')) in REDRAW_ZONE1:
        new_fz = _fz_place(fz, REDRAW_ZONE1[(who, look['id'])])
    else:
        new_fz = fz
        for (w, _), kits in REDRAW_ZONE1.items():
            if w != who:
                continue
            cleared = _fz_clear(fz, kits)
            if cleared != fz and _fz_place(cleared, kits) == fz:   # proved this zone is one our own redraw produced
                new_fz = cleared
                break
    return new_fz + got[CACHE_A:] if new_fz != fz else got


def look_pieces(p, parts):
    """The pieces of a look's own outfit (LOOK_PIECES, 1.60.0 kodakchain) this write wears: with its 'outfit' part."""
    return [tuple(x) for x in p.get('pieces') or []] if 'outfit' in parts else []


def pieces_out(who, kits, p, on):
    """The worn record's kits less every look's pieces (PIECE_KITS: a look puts its own back in at the end) and, when
    this look wears its pieces (on), the player's own catalogue pieces on the slots they take (Jason's necklaces)."""
    slots = set(LOOK_PIECES.get((who, p.get('id')), {}).get('slots', ())) if on else set()
    code = items.WHO_CODE[who]

    def theirs(k):
        e = items.ITEMS.get(int(k, 16)) if slots and HEX.match(k or '') else None
        return bool(e and e.get('s') in slots and code in e.get('c', ''))
    return [(k, s) for k, s in kits if k not in PIECE_KITS and not theirs(k)]


def is_style_kit(who, kit):
    """(1.61.0, GitHub #427) A hairstyle kit, as look_styles and the Barber count one (barber._kind 'style': the barber's,
    the story's, the NPC styles, the game's and a Character looks hair kit). Never a grooming kit (a Jason look's barber
    beard worn as his brows, her brows and lashes), never a hair colour."""
    if not HEX.match(kit or '') or grooming(who, kit):
        return False
    return (_bkind(who, kit) == 'style' or (ROLES.get(kit) or C.OWN[who].get(kit)) == 'hair'
            or SH.is_style(int(kit, 16)))


def swaps_style(who, p, groups):
    """(1.61.0, GitHub #427) Whether a write of this look takes every other hairstyle out of the worn record: one with
    'hair' among the parts that brings a hairstyle of its own (look_styles).
    1.62.0 (ownhair): 'own' too (Put back the look the game gives her, with Hair): its look records get her own
    hairstyle (c3705dc9; Jason's cce8414e), and a hairstyle another feature left in the outfit she wears (Story
    hairstyles' NPC style 1e21faa6, a Character glitches hairstyle 4582082d, a community save's) comes out of it, so
    she wears her own in the game instead of keeping that one. Her own hairstyle stays where it was; grooming kits
    (Jason's beard worn as brows, her brows and lashes) are never hairstyles (is_style_kit). The style's render-cache
    entry goes as for every other look (extras 'gone'): on a first write over a cache that holds no look's entry it
    stays, because the game's entry for an NPC style can't be rebuilt and the own look's copy kept just before must
    give the file back byte for byte (_cache_extras)."""
    return 'hair' in groups and bool(look_styles(who, p))


def worn_styles_out(who, kits, p):
    """(1.61.0, GitHub #427, TBradshaww, Xbox) The worn record's kits less every hairstyle that isn't the look's own. A
    hairstyle already there (Story hairstyles' NPC style 1e21faa6 "like Vicki's", a Character glitches hairstyle, a
    community save's) stayed beside the look's when only Hair was ticked: the look records got the new style and the
    colour, the outfit she wears kept the old style, and in the game the colour changed but the style didn't. The
    look records already end with one hairstyle (reskin, barber.DOUBLED); the outfit she wears now does too. Its
    render-cache entry comes out with it (extras, _cache_extras 'gone')."""
    mine = look_styles(who, p)
    return [(k, s) for k, s in kits if k in mine or not is_style_kit(who, k)]


def worn_for(who, kits, choice):
    """The worn record's new kits for a choice (module docstring), or None when it doesn't change."""
    kind, arg, _size = choice[:3]
    if kind == 'restore':
        if WORN in arg:
            return list(arg[WORN])
        drop = choice[6] if len(choice) > 6 else ()      # 1.62.0 (anyhash-162): the custom hashes written
        return [(k, s) for k, s in kits if k not in WORN_KITS and k not in drop]
    if kind == 'custom':                               # 1.62.0 (anyhash-162)
        return AH().worn(who, kits, arg, choice[5])
    p, parts = arg
    if p.get('hashes'):                                # 1.62.0 (anyhash-162): the custom hashes written before
        hp = {k: v for k, v in p.items() if k != 'hashes'}
        return hashes_out(who, worn_for(who, kits, (kind, (hp, parts), _size) + tuple(choice[3:])), p,
                          [g for g in parts if g in GROUPS], worn=True)
    groups = [g for g in parts if g in GROUPS]
    if not p.get('cw'):
        mine = {k: g for g in GROUPS for k, _ in p[g]}
        worn = [tuple(x) for x in p.get('worn') or [] if mine.get(x[0]) in groups]
        pieces = look_pieces(p, parts)                  # 1.60.0 (kodakchain): after the drawn pieces, as they are
        if any(is_head(who, k) and k not in WORN_KITS for k, _ in kits):
            # her own face worn there (6 of the 137 game-written saves on hand): as a look record, with the drawn pieces
            # moved to the end in the worn order, so that the same edit again (the path below) changes nothing
            # (1.58.0, looksfix: playaswrite left them in place and the read-back refused it, verify_failed)
            ks = {k for k, _ in worn}
            rest = pieces_out(who, reskin(who, kits, p, groups), p, bool(pieces))
            return [x for x in rest if x[0] not in ks] + worn + pieces
        # another look's pieces of these groups come out (its drawn pieces, and what a look record held of it there);
        # this look's own pieces held that way stay where they are, its drawn pieces go to the end in the worn order
        ks = {k for k, _ in worn}
        new = [(k, s) for k, s in kits if not ((k in WORN_KITS or (k in _PRESET_KITS and k not in C.OWN[who]))
                                              and _PRESET_KITS.get(k) in groups and (k in ks or k not in mine))]
        if 'face' in groups and p['id'] != 'own':   # the player's own facial hair goes with the face (GitHub #312)
            new = own_grooming_out(who, new, p)
        if takes_piercings(p, groups):              # 1.61.0 (GitHub #400): her shop face piercings go with the face
            new = [(k, s) for k, s in new if not shop_piercing(k)]
        if swaps_style(who, p, groups):             # 1.61.0 (GitHub #427): one hairstyle, the look's (worn_styles_out)
            new = worn_styles_out(who, new, p)
        have = {k for k, _ in new}
        return pieces_out(who, new, p, bool(pieces)) + [x for x in worn if x[0] not in have] + pieces
    drop = {k for k, _ in kits if look_group(who, k, p) in groups} | (PIECE_KITS & {k for k, _ in kits})
    if takes_piercings(p, groups):                  # 1.61.0 (GitHub #400): her shop face piercings go with the face
        drop |= {k for k, _ in kits if shop_piercing(k)}
    if 'outfit' in parts:
        drop |= {k for k, _ in kits if look_group(who, k, p) is None}    # her clothes there: the look's outfit instead
    new = [(k, s) for k, s in kits if k not in drop]
    have = {k for k, _ in new}
    out = set(k for k, _ in p['outfit'])
    grp = ({k: g for g in GROUPS for k, _ in p[g]}.get if p.get('community') else _PRESET_KITS.get)   # a community look: its own
    new += [tuple(x) for x in p['worn'] if x[0] not in have
            and (('outfit' in parts) if x[0] in out else grp(x[0]) in groups)]
    return new


# 1.59.0 (jasonlook, GitHub #331): Jason's barber hairstyle row (module docstring, THE BARBER'S HAIRSTYLE ROW). A look
# with hair of its own takes the row out, as the game-written Hulk save has none; the kept copy puts it back exactly.
STYLE_SLOT = BB.SLOT['style']
ROW_TOKEN = BB.ROW_TOKEN


def look_styles(who, p):
    """The hairstyle kits a look writes into the look records (its 'hair' group's styles)."""
    return {k for k, _ in p.get('hair') or []
            if (ROLES.get(k) or C.OWN[who].get(k)) == 'hair' or SH.is_style(int(k, 16))}


def cuts_style(who, p, parts):
    """Whether this look takes the character's hairstyle row out (module docstring, THE BARBER'S HAIRSTYLE ROW): Jason, a
    look of another character that writes hair of its own (1.59.0), or a hairstyle of his own (1.62.0, baldjason);
    Lucia, every look with the 'hair' part but 'own' (1.60.0, hairfix: no look's hairstyle is one the barber sells,
    and the game keeps no row beside such hair)."""
    if 'hair' not in parts or p.get('id') == 'own':
        return False
    if recipe_of(p):                  # 1.60.0 (nikolook): the confirmed recipe takes the hairstyle row out
        return True
    if who == 'lucia':
        return bool(look_styles(who, p))
    if who != 'jason' or p.get('cw') or p.get('src') in ('own', 'story'):
        return False
    if any(ROLES.get(k) == 'hair' and k not in C.OWN[who] for k, _ in p.get('hair') or []):
        return True
    # 1.62.0 (baldjason, GitHub #312: Bones on Jason, every part, kept Jason's hair and hid Bones's head tattoos): a
    # bald character's look (Bones, Freddie, Big Mike and five more) writes one of Jason's own hairstyles (Induction
    # Cut cce8414e for the bald ones), so the row stayed and the game drew its style over the look's. Such a look
    # takes the row out too; a row that already names the look's style stays (cut_style's keep).
    return bool(look_styles(who, p))


def wears_row(who, recs, item):
    """(1.60.0, piercings) Whether the kept copy's records ({slot: [(kit, state)]}) can have the kept hairstyle row back
    beside them: they wear its style, or no hairstyle at all. A copy kept from a save that already held the row beside
    hair the barber doesn't sell (a story style or another character's hair, written before 1.60.0) gets its records
    back without the row (module docstring, THE BARBER'S HAIRSTYLE ROW)."""
    styles = {k for kits in recs.values() for k, _ in kits
              if (ROLES.get(k) or C.OWN[who].get(k)) == 'hair' or SH.is_style(int(k, 16))}
    return not styles or item in styles


ROW_LEFT = ('%s: the barber hairstyle row (%s) was left out, because the hair in the kept copy of %s\'s look is one the '
            'barber doesn\'t sell, and the game keeps no row beside it (players saw a ponytail and piercings come back '
            'with one there).')


# the row functions live in barber.py since 1.60.0 (hairfix: the Barber's and Story hairstyles' story styles take the
# row out too); the names stay here for the callers and tests that use them
_inv_spans, style_row, cut_style, put_style, _same_outside = (BB._inv_spans, BB.style_row, BB.cut_style, BB.put_style,
                                                              BB._same_outside)


# Why a look's render-cache entries were left out (extras 'cacheSkipped'), as the job's log says it (1.58.0, looksfix)
CACHE_SKIP = {
    'missing': "the character's entry has no render cache",
    'short': "the render cache has fewer entries than the 23 every game-written save on hand has",
    'entry': 'an entry of the render cache is written in a way the game writes none on hand',
    'layout': "the render cache is laid out differently from every game-written save on hand, so taking the look off "
              "again couldn't give it back byte for byte"}


def extras(t, who, choice):
    """[(start, end, new bytes)] for the worn record, the cache and the two outfit pointers, and what they become."""
    kind, arg, _size = choice[:3]
    if kind in ('shape', 'reset'):                 # BODY SLIDERS alone / reset: the look records only (no drawn piece changes)
        return [], {}
    st = worn_state(t, who)
    if kind == 'custom':                           # 1.62.0 (anyhash-162): custom hashes (charlookshash.py)
        return custom_extras(t, who, choice, st)
    if kind == 'preset' and recipe_of(arg[0]):     # 1.60.0 (nikolook): a confirmed recipe, written whole
        return recipe_extras(t, who, arg[0], st)
    whole = choice[5] if kind == 'restore' and len(choice) > 5 else None
    out, info = [], {}
    if st['kits'] is None:
        if kind == 'preset' and (arg[0].get('cw') or arg[0].get('worn')):     # the worn record is part of it
            raise fl.FeatureError('looks_layout', '%08x' % WORN)
        return out, info
    span, kits = st['kits']
    if kits is None:
        raise fl.FeatureError('looks_layout', '%08x' % WORN)
    new = worn_for(who, kits, choice)
    if new != kits:
        out.append((span[0], span[1], _text(new)))
        info['worn'] = new
    # the worn record's pieces that take a cache entry: the look's, never the player's own facial hair (1.59.0: a
    # look's brows can be a barber beard's kit, a2793f3a among them, and the game writes no entry for his own)
    look_worn = {k for k, _ in arg[0].get('worn') or []} if kind == 'preset' else set()
    drawn = [x for x in new if x[0] in look_worn or not grooming(who, x[0])]
    looked = []                         # a working save's look kits it has a cache entry for but doesn't wear (1.58.0)
    if kind == 'preset' and arg[0].get('cw'):
        mine = {k: g for g in GROUPS for k, _ in arg[0][g]}
        looked = [(k, BASE) for k in arg[0].get('looked') or [] if mine.get(k) in arg[1]]
    # 1.58.0 (looksfix): a render cache this can't change safely never fails the save (1.57.0 refused the whole edit,
    # looks_layout 'cache': scooter50kubov, PS5, Mandy and Valentina, on a fresh download too). The look, the worn
    # record and the pointers are written, the cache is left exactly as the game wrote it, and why goes into the log
    # ('cacheSkipped', the job's Show details): CACHE_SKIP.
    # 1.60.0 (nikolook): a recipe's cache taken off with the kept copy goes back as the copy holds it, text for text;
    # any other write over it (another look, 'own', a restore without that copy) makes its entries empty ones first
    # 1.61.0 (GitHub #427): a hairstyle a look with hair took out of the worn record takes its entry with it, the game's
    # own entry for an NPC style (1e21faa6 on the Hulk & Vicki Xbox save) too, which no look holds
    gone = set()
    if kind == 'preset' and 'hair' in arg[1]:
        gone = {k for k, _ in kits if is_style_kit(who, k)} - {k for k, _ in new}
    _cache_extras(t, who, st, new, drawn, looked, arg[0] if kind == 'preset' else None, whole, out, info, gone)
    want = None
    if kind == 'preset' and (arg[0].get('cw') or any(k in ALL_CACHE for k, _ in drawn)):
        want = {K_ACTIVE: '%08x' % WORN, K_LAST: '%08x' % WORN}      # she wears the record the look's pieces are in
    elif kind == 'restore' and len(choice) > 3 and choice[3]:
        want = choice[3]
    _ptr_extras(st, want, out, info)
    if whole and whole.get('fields'):              # 1.60.0 (nikolook): the values the recipe set, where it still holds them
        for k, (sp, tok) in field_spans(t, who).items():
            v = whole['fields'].get(k)
            if v is not None and tok == RECIPE_FIELDS[k].encode() and tok != v.encode():
                out.append((sp[0], sp[1], v.encode()))
                info.setdefault('fields', {})[k] = v
    return out, info


def _cache_extras(t, who, st, new, drawn, looked, look, whole, out, info, gone=()):
    """The render cache's part of extras() (and of worn_hair()): its new text into out and info, or why it is left as
    the game wrote it (info 'cacheSkipped'). new: the worn record's kits after the write; drawn: those of them that take
    an entry; looked: a working save's look kits it has an entry for but doesn't wear; look: the preset (a community
    look's own order); whole: a kept copy's; gone: hairstyles the write took out of the worn record (cache_for)."""
    nk_on = st['cache'] is not None and any(e in NK_ENTRIES for e in st['cache'][1])
    if nk_on and whole and whole.get('cache') is not None:
        cspan, _ = st['cache']
        if bytes(t[cspan[0]:cspan[1]]) != whole['cache']:
            out.append((cspan[0], cspan[1], whole['cache']))
            info['cache'] = [whole['cache'][a:z] for a, z in fl.elements(whole['cache'], 0)]
    elif st['cache'] is not None:
        cspan, entries = st['cache']
        blank = [EMPTY_ENTRY if e in NK_ENTRIES else e for e in entries]
        try:
            ours = [_kitid(e) for e in entries]
        except fl.FeatureError:
            ours = None
        if ours is None:
            if any(k in ALL_CACHE for k, _ in drawn):
                info['cacheSkipped'] = 'entry'
        elif any(k in ALL_CACHE for k, _ in drawn) or any(k in ALL_CACHE for k in ours) or blank != entries:
            why = None
            if len(entries) < CACHE_N:
                why = 'short'
            else:
                got = cache_for(blank, drawn + looked, who, look, gone)
                if not any(k in ALL_CACHE for k in ours):                # first write: the way back must be exact
                    back = [x for x in new if x[0] not in ALL_CACHE]
                    # 1.62.0 (lucianpc, GitHub #442 and #427): or give the game's entries back with its holes closed
                    # (HOLES IN THE RENDER CACHE in the module docstring)
                    ok = [entries] + [c for c in [closed(entries)] if c is not None]
                    # a gone entry can't come back with the way back: on a first write it stays, as before 1.61.0
                    if gone and cache_for(got, back, who) not in ok:
                        got = cache_for(blank, drawn + looked, who, look)
                    if cache_for(got, back, who) not in ok:
                        why = 'layout'
            if why:
                if any(k in ALL_CACHE for k, _ in drawn):
                    info['cacheSkipped'] = why
            else:
                # EXPERIMENTAL first-zone redraw (vickiredraw2-164): place a confirmed look's hair-colour and body/shape
                # entries into the first zone's holes (flag on), or take back the ones a redraw placed (any other write).
                # Only the first zone changes, and only its EMPTY_ENTRY holes; the way back above (checked on the normal
                # layout) is unaffected. Off / nothing to reverse: a no-op, so the cache stays byte-identical.
                got = _redraw_zone1(got, who, look)
                if got != entries:
                    out.append((cspan[0], cspan[1], b'[' + b','.join(got) + b']'))
                    info['cache'] = got
    elif any(k in ALL_CACHE for k, _ in drawn):
        info['cacheSkipped'] = 'missing'


def _ptr_extras(st, want, out, info):
    """The outfit pointers' part of extras() (and of worn_hair()): each pointer of want {key: slot} the entry holds
    that says another slot, into out and info."""
    for k, v in (want or {}).items():
        if k in st['ptr'] and st['ptr'][k][1] != v:
            sp = st['ptr'][k][0]
            out.append((sp[0], sp[1], b'{"$data":"0x%s"}' % v.encode()))
            info.setdefault('ptr', {})[k] = v


def worn_hair(t, who, hair):
    """(1.61.0, glitchhair; GitHub #408) The outfit the character wears, after Character glitches (mmchar.py) changed
    the hairstyle in the look records and the worn record: [(start, end, new bytes)] and info as extras() gives them
    for a look. The render cache as a look's write leaves it for the worn record's kits (cache_for: the entries of its
    drawn pieces, the player's own facial hair left out; an entry of hair no longer worn comes out), and both outfit
    pointers on the worn record when a hairstyle of `hair` (kit ids) is worn there with an entry, as a look with hair
    of its own writes them. A save whose entry has no worn record (or one written in a way the game writes none)
    gives nothing to write."""
    st = worn_state(t, who)
    out, info = [], {}
    if st['kits'] is None or st['kits'][1] is None:
        return out, info
    new = st['kits'][1]
    # a look's own brows or beard (extras' look_worn) keep the entry the look wrote: the game writes none for the
    # player's own, so an entry there is a look's
    try:
        had = {_kitid(e) for e in st['cache'][1]} if st['cache'] is not None else set()
    except fl.FeatureError:
        had = set()
    drawn = [x for x in new if x[0] in had or not grooming(who, x[0])]
    _cache_extras(t, who, st, new, drawn, [], None, None, out, info)
    if any(k in hair and k in ALL_CACHE for k, _ in drawn):
        _ptr_extras(st, {K_ACTIVE: '%08x' % WORN, K_LAST: '%08x' % WORN}, out, info)
    return out, info


def custom_extras(t, who, choice, st):
    """extras() of custom hashes (1.62.0, anyhash-162; charlookshash.py): the worn record with the parts drawn from it,
    the render cache as for a look (each worn hash's entry where the repo has one, an entry of hair no longer worn out),
    and both outfit pointers on the worn record when a piece there has an entry, as a look's drawn pieces. A save with
    no worn record gets the look records only; a worn piece needs one (looks_layout)."""
    ents = choice[1]
    out, info = [], {}
    if st['kits'] is None:
        if any(e['part'] == 'piece' for e in ents):
            raise fl.FeatureError('looks_layout', '%08x' % WORN)
        return out, info
    span, kits = st['kits']
    if kits is None:
        if any(e['part'] in AH().worn_parts(who) for e in ents):
            raise fl.FeatureError('looks_layout', '%08x' % WORN)
        return out, info
    new = worn_for(who, kits, choice)
    if new != kits:
        out.append((span[0], span[1], _text(new)))
        info['worn'] = new
    mine = {e['kit'] for e in ents}
    drawn = [x for x in new if x[0] in mine or not grooming(who, x[0])]
    gone = set()
    if any(e['part'] == 'hair' for e in ents):
        gone = {k for k, _ in kits if is_style_kit(who, k)} - {k for k, _ in new}
    _cache_extras(t, who, st, new, drawn, [], None, None, out, info, gone)
    if any(k in ALL_CACHE for k, _ in drawn):
        _ptr_extras(st, {K_ACTIVE: '%08x' % WORN, K_LAST: '%08x' % WORN}, out, info)
    return out, info


def recipe_extras(t, who, p, st):
    """extras() of a recipe look (module docstring, NIKO BELLIC CONFIRMED ON PS5): the worn record exactly the recipe's,
    the cache its text (left as it is, 'cacheSkipped' 'missing', when the entry has none), both outfit pointers, and the
    fields it sets where the entry holds them. 1.62.0 (nikoraid): with the pieces a pick adds, recipe_worn() and
    recipe_cache()."""
    out, info = [], {}
    if st['kits'] is None or st['kits'][1] is None:
        raise fl.FeatureError('looks_layout', '%08x' % WORN)
    span, kits = st['kits']
    new = recipe_worn(who, p)                      # 1.62.0 (nikoraid): with the pieces the pick adds, if any
    if new != kits:
        out.append((span[0], span[1], _text(new)))
        info['worn'] = new
    want = recipe_cache(p)
    if st['cache'] is None:
        info['cacheSkipped'] = 'missing'
    elif bytes(t[st['cache'][0][0]:st['cache'][0][1]]) != want:
        out.append((st['cache'][0][0], st['cache'][0][1], want))
        info['cache'] = [want[a:z] for a, z in fl.elements(want, 0)]
    if K_ACTIVE not in st['ptr']:
        raise fl.FeatureError('looks_layout', K_ACTIVE)
    for k in (K_ACTIVE, K_LAST):
        if k in st['ptr'] and st['ptr'][k][1] != '%08x' % WORN:
            sp = st['ptr'][k][0]
            out.append((sp[0], sp[1], b'{"$data":"0x%08x"}' % WORN))
            info.setdefault('ptr', {})[k] = '%08x' % WORN
    for k, (sp, tok) in field_spans(t, who).items():
        if tok != RECIPE_FIELDS[k].encode():
            out.append((sp[0], sp[1], RECIPE_FIELDS[k].encode()))
            info.setdefault('fields', {})[k] = RECIPE_FIELDS[k]
    return out, info


def plan(t, who, choice):
    """[(slot, (start, end), old kits, new kits)] of the records that change."""
    kind, arg, _size = choice[:3]
    recs = records(t, who)
    if kind == 'reset':                            # BODY SLIDERS reset (resetsliders-164): every slider kit out of every record
        out = []
        for slot, span, kits in recs:
            if kits is None:
                raise fl.FeatureError('looks_layout', '%08x' % slot)
            new = reset_shape(who, kits)
            if new != kits:
                out.append((slot, span, kits, new))
        return out
    if kind == 'restore':
        by = {s: (span, kits) for s, span, kits in recs}
        out = []
        for slot, back in arg.items():
            if slot == WORN and slot not in by:
                continue                                         # the worn record: extras() puts it back
            if slot not in by:
                raise fl.FeatureError('restore_mismatch', '%08x' % slot)
            span, kits = by[slot]
            if kits is None:
                raise fl.FeatureError('looks_layout', '%08x' % slot)
            # 1.60.0 (nikolook): a record a recipe wrote whole holds none of her own kits outside the groups; it is
            # still this save when it holds exactly the recipe's list
            drop = choice[6] if len(choice) > 6 else ()      # 1.62.0 (anyhash-162): the custom hashes written
            if kept(who, kits, drop) != kept(who, back, drop) and not recipe_holds(who, slot, kits):
                raise fl.FeatureError('restore_mismatch', '%08x' % slot)
            if not any(is_head(who, k) for k, _ in back):
                raise fl.FeatureError('restore_mismatch', '%08x' % slot)
            if back != kits:
                out.append((slot, span, kits, list(back)))
        whole = choice[5] if len(choice) > 5 else None
        if whole and whole.get('records'):                     # 1.60.0: the recipe's records that held no head
            allr = _slots(t, who)
            for slot, back in whole['records'].items():
                if slot in arg or slot == WORN or slot not in allr:
                    continue
                span, kits = allr[slot]
                if recipe_holds(who, slot, kits) and back != kits:
                    out.append((slot, span, kits, list(back)))
        return out
    pick = choice[4] if len(choice) > 4 else None  # BODY SLIDERS
    if kind == 'preset' and recipe_of(arg[0]):     # 1.60.0 (nikolook): the recipe's lists, whole
        return recipe_plan(t, who, arg[0], pick)
    if kind == 'preset' and arg[0].get('rawworn'):  # 1.65.0 (forcelooks-165): no head kit of its own; the worn record
        return []                                   # and render cache carry it (extras), the look records are left as is
    if not recs:
        raise fl.FeatureError('no_look')
    if kind == 'custom':                           # 1.62.0 (anyhash-162): custom hashes (charlookshash.py)
        out = []
        for slot, span, kits in recs:
            if kits is None:
                raise fl.FeatureError('looks_layout', '%08x' % slot)
            new = AH().record(who, kits, arg, choice[5])
            if new != kits:
                if not AH().face_ok(who, new, arg):
                    raise fl.FeatureError('hash_no_face', '%08x' % slot)
                out.append((slot, span, kits, new))
        return out
    if kind == 'preset':
        preset, parts = arg
        parts = [g for g in parts if g in GROUPS]
    out = []
    by = (preset.get('bySlot') or {}) if kind == 'preset' else {}
    for slot, span, kits in recs:
        if kits is None:
            raise fl.FeatureError('looks_layout', '%08x' % slot)
        if kind == 'preset' and preset.get('kept'):    # PUT IT BACK ANYWAY: the copy's groups of this record, or its base
            pp = {**preset, **by[slot]} if slot in by else preset
            new = body_shape(who, reskin(who, kits, pp, parts if slot in by else [g for g in parts if preset[g]]), pick)
        else:
            new = body_shape(who, reskin(who, kits, preset, parts) if kind == 'preset' else kits, pick)
        if kind == 'preset' and preset.get('hashes'):  # 1.62.0 (anyhash-162): the custom hashes of these parts come out
            new = hashes_out(who, new, preset, parts)
        if new != kits:
            out.append((slot, span, kits, new))
    return out


def hashes_out(who, kits, p, groups, worn=False):
    """(1.62.0, anyhash-162) A record's kits less the custom hashes written before (the page's 'hashes': {kit: (part,
    slot)}) of the groups this look writes, the look's own kits aside: a look, 'own' and "Put it back anyway" take them
    out with the parts they replace, the ones the repo doesn't know (no group) too. A worn piece comes out of the worn
    record with the own look ('own', "Put it back anyway") only."""
    mine = {k for g in GROUPS for k, _ in p.get(g) or []}
    own = p.get('id') == 'own'
    out = set()
    for k, (part, _slot) in p['hashes'].items():
        if k in mine:
            continue
        if part == 'piece':
            if worn and own:
                out.add(k)
        elif AH().PART_GROUP.get(part) in groups:
            out.add(k)
    return [x for x in kits if x[0] not in out]


def slot_wearable(who, kit):
    """Whether a piece of a look's outfit is one a saved-outfit slot of the player keeps (1.60.0, npcslot, GitHub #312):
    a catalogue wardrobe item for this character (items.ITEMS layer 4 with its code: the clothes the player buys and
    owns), one Save Garage can give (not items.OWNER_ONLY). Any other piece is the other character's own (its ped data
    only: research/npcreskin/01-decode.md "none (NPC-only)"); in a saved outfit such pieces haven't stayed on a player,
    and a PS5 player found the slot empty in the game (1.59.3, Jason's Finalchapter boss and guard outfits). The look
    itself (the swap, and a confirmed look's clothes in the outfit she wears) is a different write and does work."""
    try:
        g = int(kit, 16)
    except (TypeError, ValueError):
        return False
    e = items.ITEMS.get(g)
    return bool(e and e.get('l') == 4 and items.WHO_CODE[who] in e.get('c', '') and g not in items.OWNER_ONLY)


def npc_only(who, kits):
    """The pieces of an outfit ([[kit, state]]) that aren't slot_wearable(): the page doesn't offer such an outfit for a
    free saved-outfit slot and says why (1.60.0, npcslot)."""
    return [list(k) for k in kits if not slot_wearable(who, k[0])]


def _short(p):
    """read()'s entry for a generated look (1.58.0), short (a thousand of them): its outfit's kits as one string ('item'
    or 'item.state', space-separated: the page expands it), the outfit pieces left out as a count, and (1.60.0,
    npcslot) how many of its pieces only NPCs can wear (npc_only) as 'npcOnly', and (1.61.0) 'lookNote' and 'aka'
    (look_note)."""
    kits = [k for k in p['outfit'] if k[1] in OUTFIT_STATES]
    return {'id': p['id'], 'name': p['name'], 'model': p['model'], 'src': 'gen', 'gen': True, 'kind': p['kind'],
            'faceOnly': bool(p.get('faceOnly')), 'tested': proven(p), **({'skinUnsure': True} if skin_unsure(p) else {}),
            **({'ownSkin': True} if own_skin_strips(p) else {}),       # 1.63.0 (lucskintoggle): the box is offered
            'kits': {g: len(p[g]) for g in GROUPS}, 'parts': [g for g in GROUPS if p.get(g)],
            'outfit': {'kits': ' '.join(k if s == BASE else '%s.%s' % (k, s) for k, s in kits), 'label': 'cbe62f7c',
                       'flag': 0, 'allowUnwritten': True} if kits else None,
            'left': sum(1 for k in p['outfit'] if k[1] not in OUTFIT_STATES),
            'npcOnly': len(npc_only(p['who'], kits)), 'coverage': coverage_brief(p),
            **pieces_entry(p), **look_note(p)}


def look_note(p):
    """read()'s 'lookNote' of a look with LOOK_NOTES (1.61.0, bones: how its tattoos come) and its 'aka' (baldnpcs: a
    name players search for, absent when it has none). 1.65.0 (npcskin-165, GitHub #539): a face-and-hair swap with no
    note of its own gets FACE_LOOK_NOTE, the plain caveat that the body and skin tone stay the player's own and eye
    colour does not change. {} for every other look."""
    d = LOOK_NOTES.get((p['who'], p['id']))
    if d:
        return {'lookNote': d['note'], **({'aka': d['aka']} if d.get('aka') else {})}
    if p.get('kind') == 'people' or p.get('faceOnly'):
        return {'lookNote': FACE_LOOK_NOTE}
    return {}


def pieces_entry(p):
    """read()'s 'pieces' of a look with LOOK_PIECES (1.60.0, kodakchain): {'kits': 'item item.state', 'label', 'note',
    'rest' (kodakoutfit: why the rest of its outfit stays out)},
    and 'outfit' among its 'parts'; {} for every other look."""
    d = LOOK_PIECES.get((p['who'], p['id'])) if p.get('pieces') else None
    if not d:
        return {}
    return {'parts': [g for g in PARTS if p.get(g)],
            'pieces': {'kits': ' '.join(k if st == BASE else '%s.%s' % (k, st) for k, st in d['kits']),
                       'label': d['label'], 'note': d['note'], **({'rest': d['rest']} if d.get('rest') else {})}}


def add_pieces_entry(p):
    """read()'s 'addPieces' of a recipe look with RECIPE_PIECES (1.62.0, nikoraid): {'kits': 'item item.state', 'label',
    'note'}, the box the page offers beside the recipe's fixed parts; {} for every other look."""
    d = RECIPE_PIECES.get((p.get('who'), p.get('id'))) if p.get('recipe') else None
    if not d:
        return {}
    return {'addPieces': {'kits': ' '.join(k if st == BASE else '%s.%s' % (k, st) for k, st in d['kits']),
                          'label': d['label'], 'note': d['note']}}


_GEN = None


def generated():
    """{who: [read()'s entry of each generated look]}: the same for every save, plus this session's custom looks
    ("Add a character (Kerosene)", charlooksadd.py, 1.65.0) when a session_scope is active (GET /api/charlooks/presets).
    The session looks are appended fresh each call (never cached in _GEN, which is shared by every save)."""
    global _GEN
    if _GEN is None:
        _GEN = {w: [_short(p) for (x, _), p in PRESETS.items() if x == w and p.get('gen')] for w in WHO}
    base = _GEN if not PLAYER_CONFIRMED else {w: [_players(e, PRESETS[(w, e['id'])]) for e in g] for w, g in _GEN.items()}
    s = _session()
    if not s:
        return base
    out = {w: list(base[w]) for w in WHO}
    for (who, _pid), p in s.items():                       # the session's custom looks, shaped like a generated one
        out[who].append({**_short(p), 'custom': True})
    return out


def cache_missing(t, who):
    """Whether the look the character has on was written without its render-cache entries (1.59.0; extras
    'cacheSkipped'): the worn record holds another character's pieces that have an entry, and the cache holds none of
    them. The page warns that the game may not show the look (GitHub #328)."""
    try:
        st = worn_state(t, who)
    except fl.FeatureError:
        return False
    worn = {k for k, _ in (st['kits'] or (None, []))[1] or [] if k in ALL_CACHE and k not in C.OWN[who]}
    if not worn:
        return False
    try:
        have = {_kitid(e) for e in st['cache'][1]} if st['cache'] else set()
    except fl.FeatureError:
        have = set()
    return not (worn & have)


def read(b, lazy=False):
    """{'presets': {who: [{'id', 'name', 'about', 'model', 'src', 'outfits', 'kits': {group: n}, 'outfit': {'kits',
    'label', 'flag', 'allowUnwritten'} | None, 'left': [[kit, state]] (outfit pieces left out), 'npcOnly': [[kit, state]]
    (the outfit's pieces only NPCs can wear, npc_only(): 1.60.0, npcslot), 'gen': generated (1.58.0),
    'kind': 'cast' | 'people', 'tested': proven on a console (PROVEN, 1.59.0), 'skinUnsure': True when the look's skin
    may not match its character and 'ownSkin' is offered (skin_unsure, 1.60.0; absent otherwise), 'playerConfirmed': {'platform', 'note',
    'source'} when players reported it working (PLAYER_CONFIRMED, 1.59.0; absent otherwise), 'fromSave': True for a
    community save's look (COMMUNITY, 1.59.1; absent otherwise), 'lookNote': how the look's tattoos come (LOOK_NOTES,
    1.61.0; absent otherwise), 'aka': another name the search finds it by (LOOK_NOTES; absent otherwise)}]}, 'characters': {who:
    {'problem', 'detail', 'records': [slot], 'now': preset id | 'own' | 'mixed' | None, 'own': {slot: [[kit, state]]}
    (the records as they are, when 'own': the copy the page keeps for a restore), 'lookTattoos': [kit] (look_tattoos),
    'lookPiercings': how many piercing kits lookrepair.take_piercings would take out (1.62.0; absent for none)}}}
    A generated look ('gen') is shorter (_short()). lazy (GET /api/items): the generated looks are left out and 'more':
    {who: how many} says to ask generated() for them (they are the same for every save)."""
    out = {'presets': {w: [] for w in WHO}, 'characters': {}, 'sliders': SLIDERS}
    if lazy:                              # the generated looks come from generated() (GET /api/charlooks/presets), once
        out['more'] = {w: len(g) for w, g in generated().items()}
    for (who, pid), p in PRESETS.items():
        if p.get('gen'):
            if not lazy:
                out['presets'][who].append(_players(_short(p), p))
            continue
        kits = [k for k in p['outfit'] if k[1] in OUTFIT_STATES]
        out['presets'][who].append(_players({'id': pid, 'name': p['name'], 'about': p.get('about', ''), 'model': p['model'],
                                    'src': p['src'], 'outfits': p.get('outfits', 0),
                                    'kits': {g: len(p[g]) for g in GROUPS},
                                    'outfit': {'kits': kits, 'label': 'cbe62f7c', 'flag': 0, 'allowUnwritten': True} if kits else None,
                                    'left': [k for k in p['outfit'] if k[1] not in OUTFIT_STATES],
                                    'npcOnly': npc_only(who, kits),
                                    'confirmed': bool(p.get('confirmed')), 'tested': proven(p), 'note': p.get('note'),
                                    'parts': [g for g in PARTS if p.get(g)],
                                    'gen': bool(p.get('gen')), 'kind': p.get('kind') or 'cast',
                                    'faceOnly': bool(p.get('faceOnly')), 'coverage': coverage_brief(p),
                                    **({'skinUnsure': True} if skin_unsure(p) else {}),
                                    **({'ownSkin': True} if own_skin_strips(p) else {}),    # 1.63.0 (lucskintoggle)
                                    **({'redraw': True} if (who, pid) in REDRAW_ZONE1 else {}),   # vickiredraw2-164
                                    **({'fromSave': True} if p.get('community') else {}), **pieces_entry(p),
                                    **add_pieces_entry(p), **look_note(p)}, p))
    try:
        t = fl.Save(b).text(LOOKS)
    except Exception:
        t = None
    for who in WHO:
        c = {'problem': None, 'detail': None, 'records': [], 'now': None, 'own': None, 'shape': {}}
        try:
            if t is None:
                raise fl.FeatureError('looks_layout', 'section')
            recs = records(t, who)
            c['records'] = ['%08x' % s for s, _, _ in recs]
            odd = next(('%08x' % s for s, _, k in recs if k is None), None)
            if odd:
                c['problem'], c['detail'] = 'looks_layout', odd
            elif not recs:
                c['problem'] = 'no_look'
            else:
                c['shape'] = shape_now(who, recs)
                # resetsliders-164: any body-slider control kit present (the opt kits shape_now names and the body-shape
                # kits a slider layer holds that the sliders don't offer), so the page can offer Reset to default
                c['shapeAny'] = any(SHAPE_LAYER.get(k) in SLIDER_LAYERS for _, _, kits in recs if kits for k, _ in kits)
                c['lookTattoos'] = look_tattoos(who, recs)
                c['now'] = now(who, recs) or ('own' if not any(_PRESET_KITS.get(k) and k not in C.OWN[who]
                                                               for _, _, kits in recs for k, _ in kits) else 'mixed')
                if c['now'] not in (None, 'own'):
                    c['cacheMissing'] = cache_missing(t, who)
                if c['now'] == 'own':
                    c['own'] = {'records': {'%08x' % s: [list(x) for x in kits] for s, _, kits in recs}, 'size': len(b)}
                    st = worn_state(t, who)                  # the worn record and the outfit pointers (CW looks change them)
                    # (1.59.0: a look's brows can be one of the barber's beards, a2793f3a among them; the player's own
                    # facial hair there is his, not a look's)
                    if st['kits'] and st['kits'][1] is not None and not any(k in WORN_KITS and not grooming(who, k)
                                                                            for k, _ in st['kits'][1]):
                        c['own']['records']['%08x' % WORN] = [list(x) for x in st['kits'][1]]
                    if len(st['ptr']) == 2:
                        c['own']['worn'] = {'active': st['ptr'][K_ACTIVE][1], 'last': st['ptr'][K_LAST][1]}
                    # the barber hairstyle row (a look with hair takes it out: Jason's since 1.59.0, Lucia's 1.60.0)
                    try:
                        row, _ = style_row(fl.Save(b).text(money.SEC_INV), who)
                    except (fl.FeatureError, money.SaveError, KeyError, ValueError, IndexError, TypeError):
                        row = None
                    if row:
                        c['own']['barber'] = row
                    # 1.60.0 (nikolook): what a recipe look changes that the rest of the copy doesn't hold
                    whole = recipe_copy(t, who, b, recs)
                    if whole:
                        c['own']['whole'] = whole
        except fl.FeatureError as e:
            c['problem'], c['detail'] = str(e), getattr(e, 'detail', None)
        n = shop_piercings(b, who)                    # 1.60.0 (piercings): the page warns past PIERCINGS_MAX
        if n:
            c['piercingRows'] = n
        try:                                          # 1.62.0 (piercebuy, GitHub #400): what "Take the piercings out of
            import lookrepair                         # every look record" would take (lookrepair.py PIERCINGS THAT
            k = sum(len(g) for _, _, _, g, _ in lookrepair.pierce_plan(t, who)) if t is not None else 0   # COME BACK)
        except (fl.FeatureError, KeyError, ValueError, IndexError, TypeError):
            k = 0
        if k:
            c['lookPiercings'] = k
        out['characters'][who] = c
    return out


def look_tattoos(who, recs):
    """The tattoos a look of another character put on the player (1.60.x, tattooclear; mzoe8466 on Discord, 12 Dec 2026:
    after an NPC swap Lucia had the look's tattoo and nothing in Save Garage took it off): the kits of the 'tattoo' role
    (ROLES: the looks' own tattoos, none of them a parlour or catalogue tattoo) in the character's look records that
    aren't the character's own (C.OWN), sorted. The Tattoos list and the Remove button never see them (tattoos.read
    lists the parlours' and the catalogue's tattoos and the rows at the tattoo slot); putting the own look back takes
    them out with the rest of the look (the group 'body'), so the page points there. 1.61.0 (bones): and a look's
    tattoos that are body decals of its outfit (LOOK_TATTOOS: Bones', and Freddie's, Big Mike's, Dardan's and
    Jermaine Dukes's skin decals; 1.63.0 mandydecal, GitHub #424: Mandy's make-up decals MAKEUP_DECALS; 1.63.0
    vickidecal, GitHub #400/#424: Mandy's base body decal BODY_DECALS). Read only."""
    return sorted({k for _, _, kits in recs for k, _ in kits or ()
                   if (ROLES.get(k) == 'tattoo' or k in LOOK_TATTOOS) and k not in C.OWN[who]})


# 1.60.0 (piercings): the shop's face piercings the character owns (barber.py PIERCINGS_MAX has why the page counts them)
PIERCINGS_MAX = BB.PIERCINGS_MAX


def shop_piercings(b, who):
    """How many of the catalogue's face piercings (main-list rows, items.py's Remove takes them) the character owns; 0
    where the inventory can't be read."""
    try:
        _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
        return BB.piercing_rows(BB._state(invs, who))
    except (fl.FeatureError, money.SaveError, KeyError, ValueError, IndexError, TypeError):
        return 0


def apply(b, choice):
    """-> (bytes, log). See the module docstring."""
    if not isinstance(choice, dict) or set(choice) - {'experimental', 'lucia', 'jason'}:
        raise fl.FeatureError('bad_request')
    if choice.get('experimental') is not True:
        raise fl.FeatureError('experimental_off')
    # 1.62.0 (anyhash-162): custom hashes picked with a look, a put-back or body sliders are written after them, as a
    # second pass (each pass read back on its own)
    if any(isinstance(choice.get(w), dict) and 'custom' in choice[w] and set(choice[w]) - {'custom', 'hashes'} for w in WHO):
        first, second = {'experimental': True}, {'experimental': True}
        for w in WHO:
            c = choice.get(w)
            if w not in choice:
                continue
            if not isinstance(c, dict) or 'custom' not in c:
                first[w] = c
                continue
            if 'restore' in c:
                raise fl.FeatureError('bad_request', w)
            second[w] = {k: v for k, v in c.items() if k in ('custom', 'hashes')}
            rest = {k: v for k, v in c.items() if k != 'custom' and (k != 'hashes' or 'preset' in c)}
            if rest:
                first[w] = rest
        b1, log1 = apply(b, first) if any(w in first for w in WHO) else (b, [])
        b2, log2 = apply(b1, second)
        return b2, log1 + log2
    s = fl.Save(b)
    try:
        t = s.text(LOOKS)
    except Exception as e:
        raise fl.FeatureError('looks_layout', 'section') from e
    t2, log, size = t, [], None
    inv0 = inv2 = None                               # the inventory, when Jason's hairstyle row goes out or back (1.59.0)
    dir0 = dir2 = None                               # the director rows, when a recipe look goes in or back (1.60.0)
    for who in WHO:
        if who not in choice:
            continue
        ch = _choice(who, choice[who])
        found = plan(t2, who, ch)
        more, info = extras(t2, who, ch)
        row_kept = row_why = row_done = None
        # PUT IT BACK ANYWAY (1.61.0, lookback): the kept barber row goes back where put_style takes it, else stays out
        krow = ch[1][0].get('keptRow') if ch[0] == 'preset' else None
        if krow:
            try:
                if inv0 is None:
                    inv0 = inv2 = s.text(money.SEC_INV)
            except Exception:
                row_why = 'layout'
            if row_why is None and not wears_row(who, {0: [tuple(x) for x in ch[1][0]['hair']]}, krow['item']):
                row_why = 'mismatch'
            elif row_why is None:
                try:
                    new_inv = put_style(inv2, who, krow)
                except fl.FeatureError:
                    new_inv, row_why = inv2, 'changed'
                if new_inv != inv2:
                    if put_style(new_inv, who, krow) != new_inv:
                        raise fl.FeatureError('verify_failed')
                    row_done, inv2 = 'back', new_inv
        elif (ch[0] == 'preset' and cuts_style(who, *ch[1])) or (ch[0] == 'restore' and len(ch) > 4 and ch[4]):
            if inv0 is None:
                try:
                    inv0 = inv2 = s.text(money.SEC_INV)
                except Exception:                        # (1.60.0) no inventory to read: a look is still written
                    if ch[0] != 'preset':
                        raise
            if inv0 is None:
                row_why = 'layout'
            elif ch[0] == 'preset':
                keep = look_styles(who, ch[1][0])
                new_inv, row_kept, row_why = cut_style(inv2, who, keep)
                if row_kept is not None:
                    row_done = 'out'
                    if cut_style(new_inv, who, keep)[1] is not None:      # the same edit again changes nothing
                        raise fl.FeatureError('verify_failed')
            elif not wears_row(who, ch[1], ch[4]['item']):
                new_inv, row_why = inv2, 'mismatch'     # 1.60.0 (piercings): not beside hair the barber doesn't sell
            else:
                new_inv = put_style(inv2, who, ch[4])
                if new_inv != inv2:
                    row_done = 'back'
                    if put_style(new_inv, who, ch[4]) != new_inv:
                        raise fl.FeatureError('verify_failed')
            if inv0 is not None:
                inv2 = new_inv
        # 1.60.0 (nikolook): the director rows of a recipe look, in (its rows) or back (the kept copy's)
        dir_done = dir_why = None
        whole = ch[5] if ch[0] == 'restore' and len(ch) > 5 else None
        nk = recipe_of(ch[1][0]) if ch[0] == 'preset' else None
        if nk or (whole and whole.get('director')):
            if dir0 is None:
                try:
                    dir0 = dir2 = s.text(DIRECTOR)
                except Exception:                        # no director section: the rest of the look is still written
                    dir_why = 'missing'
            if dir0 is not None:
                owner = P.OUTFIT_KEY[who]
                try:
                    if nk:
                        new_dir, rows = director_put(dir2, owner, NK_ROWS), NK_ROWS
                    else:
                        rk = next(r for (w, _), r in RECIPE.items() if w == who)
                        new_dir, dir_why = director_back(dir2, owner, whole['director'], rk)
                        rows = [r for _, r in whole['director']['rows']]
                except fl.FeatureError:
                    new_dir, dir_why = dir2, 'layout'
                if new_dir != dir2:
                    if not director_check(dir2, new_dir, owner, rows) or (nk and director_put(new_dir, owner, NK_ROWS) != new_dir):
                        raise fl.FeatureError('verify_failed')
                    dir_done, dir2 = ('written' if nk else 'back'), new_dir
        if not found and not more and not row_done and not dir_done:
            continue
        cuts = [(x, y, _text(new)) for _slot, (x, y), _old, new in found] + more
        for x, y, new in sorted(cuts, key=lambda c: -c[0]):
            t2 = t2[:x] + new + t2[y:]
        # the read-back: the section parses to the old one with exactly these kit lists (and the worn record, the cache
        # and the outfit pointers as planned), and the same edit again changes nothing
        try:
            exp, got = json.loads(t), json.loads(t2)          # t: the section before this character's change
        except ValueError as e:
            raise fl.FeatureError('verify_failed') from e
        want = {sl: new for sl, _, _, new in found}
        if 'worn' in info:
            want[WORN] = info['worn']
        e = next(x for x in exp[fl.CODE][fl.key(LOOKS)][K_OUTFITS] if x.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])
        for r in e[K_SAVED]:
            if isinstance(r, dict) and r.get('$key') and int(r['$key'], 16) in want:
                r[K_KITS] = [{K_KIT: {'$data': '0x' + k}, K_STATE: {'$data': '0x' + st}} for k, st in want[int(r['$key'], 16)]]
        if 'cache' in info:
            e[K_CACHE] = [json.loads(x) for x in info['cache']]
        for k, v in info.get('ptr', {}).items():
            e[k] = {'$data': '0x' + v}
        for k, v in info.get('fields', {}).items():      # 1.60.0 (nikolook): bCachedArmourValues, RPGData's sweat and dirt
            (e if k == NK.ARMOUR[0] else e[K_RPG])[k] = json.loads(v)
        if exp != got or plan(t2, who, ch) or extras(t2, who, ch)[0]:
            raise fl.FeatureError('verify_failed')
        if nk and 'cache' in info and bytes(t2[slice(*worn_state(t2, who)['cache'][0])]) != recipe_cache(ch[1][0]):
            raise fl.FeatureError('verify_failed')      # the recipe's cache text, byte for byte (repeated keys and all)
        t = t2
        kind, arg, sz = ch[:3]
        size = sz or size
        pick = ch[4] if kind in ('preset', 'shape') else None      # a restore's ch[4] is the kept barber row
        anyway = kind == 'preset' and bool(arg[0].get('kept'))
        if kind == 'restore':
            label, what = 'Own look put back (%s)' % P.NAME[who], 'restore'
        elif kind == 'custom':                         # 1.62.0 (anyhash-162)
            label, what = 'Custom hash (%s)' % P.NAME[who], 'custom'
        elif anyway:                                   # 1.61.0 (lookback): PUT IT BACK ANYWAY
            label, what = 'Own look put back anyway (%s)' % P.NAME[who], 'restore'
        elif kind == 'shape':
            label, what = 'Body sliders (%s)' % P.NAME[who], 'sliders'
        elif kind == 'reset':                          # BODY SLIDERS reset (resetsliders-164)
            label, what = 'Body sliders reset (%s)' % P.NAME[who], 'sliders'
        else:
            label, what = '%s look (%s)' % (arg[0]['name'], P.NAME[who]), arg[0]['id']
        log.append({'what': FEATURE, 'feature': FEATURE, 'character': who, 'label': label, 'look': what,
                    'parts': arg[1] if kind == 'preset' and not anyway else [], 'sliders': len(pick or {}), 'records': sorted('%08x' % sl for sl, _, _, _ in found),
                    'from': sum(len(o) for _, _, o, _ in found), 'to': sum(len(n) for _, _, _, n in found),
                    'worn': 'worn' in info, 'cache': 'cache' in info, 'pointers': sorted(info.get('ptr', {})),
                    'confirmed': bool(kind == 'preset' and arg[0].get('confirmed')),
                    'tested': bool(kind == 'preset' and proven(arg[0])),
                    'players': bool(kind == 'preset' and player_confirmed(arg[0])), 'experimental': True})
        if anyway:
            log[-1]['anyway'] = True
        if kind == 'reset':                            # BODY SLIDERS reset (resetsliders-164): a slider change, marked a reset
            log[-1]['reset'] = True
        if kind == 'custom':                           # 1.62.0 (anyhash-162): each hash, its name, and its drawing data
            st2 = worn_state(t2, who)
            worn_now = {k for k, _ in st2['kits'][1] or []} if st2['kits'] else set()
            try:
                cached = {_kitid(e) for e in st2['cache'][1]} if st2['cache'] else set()
            except fl.FeatureError:
                cached = set()
            log[-1]['parts'] = sorted({e['part'] for e in arg})
            log[-1]['custom'] = [{'hash': e['kit'], 'part': e['part'], 'slot': e['slot'], 'name': AH().name_of(who, e['kit']),
                                  'anyway': e['anyway'], 'worn': e['kit'] in worn_now, 'cache': e['kit'] in cached}
                                 for e in arg]
            bare = [e['kit'] for e in arg if e['kit'] in worn_now and e['kit'] not in cached and e['kit'] not in ALL_CACHE]
            if bare:
                log[-1]['noDrawing'] = bare
                log[-1]['note'] = ('%s: %s went into the outfit %s wears without the game\'s drawing data for %s, because '
                                   'Save Garage has none for %s. The game may not show %s.' % (
                                       label, ', '.join('0x%s' % k for k in bare), P.NAME[who],
                                       'it' if len(bare) == 1 else 'them', 'that hash' if len(bare) == 1 else 'those hashes',
                                       'it' if len(bare) == 1 else 'them'))
        if kind == 'preset' and arg[0].get('ownSkin'):     # 1.60.0 (npcskin): the player's own skin kept
            log[-1]['ownSkin'] = True
        if kind == 'preset' and look_pieces(arg[0], arg[1]):   # 1.60.0 (kodakchain): a look's own pieces worn too
            log[-1]['pieces'] = [k for k, _ in look_pieces(arg[0], arg[1])]
        if row_done:                                  # the barber hairstyle row (Jason 1.59.0, Lucia 1.60.0)
            log[-1]['styleRow'] = row_done
            log[-1]['styleItem'] = (row_kept or krow or ch[4])['item']
            if row_kept and row_kept.get('several'):  # 1.60.0 (piercings): several rows, all of them out
                log[-1]['styleItems'] = row_kept['items']
                log[-1]['note'] = BB.several_note(label, who, row_kept)
        elif row_why == 'mismatch':                    # 1.60.0 (piercings): Put back leaves the row out
            it = (krow or ch[4])['item']
            log[-1]['styleRow'], log[-1]['styleItem'] = 'left', it
            log[-1]['note'] = ROW_LEFT % (label, BB.name(it) or it, P.NAME[who])
        elif row_why == 'changed':                     # 1.61.0 (lookback): the inventory changed since the copy
            log[-1]['styleRow'], log[-1]['styleItem'] = 'left', krow['item']
            log[-1]['note'] = ('%s: the barber hairstyle row (%s) was left as it is, because the inventory changed since '
                               'the copy was kept. Pick the hairstyle again at the Barber if it is missing.'
                               % (label, BB.name(krow['item']) or krow['item']))
        elif row_why in ('several', 'kids', 'layout'):
            log[-1]['styleRow'] = 'kept'
            log[-1]['note'] = ('%s: the barber hairstyle row was left as it is, because %s.' % (label, {
                'several': '%s has more than one (Tools & hair\'s Remove button clears them)' % P.NAME[who],
                'kids': 'it has rows under it', 'layout': 'it is laid out differently from the game\'s rows, or the inventory can\'t be read'}[row_why]))
        if info.get('cacheSkipped'):                  # the cache left as the game wrote it: the reason, for Show details
            log[-1]['cacheSkipped'] = info['cacheSkipped']
            note = ('%s: the look was written without its render-cache entries, because %s. The game may not '
                    'draw it until it adds them itself.' % (label, CACHE_SKIP[info['cacheSkipped']]))
            log[-1]['note'] = (log[-1]['note'] + ' ' + note) if log[-1].get('note') else note   # (a custom hash's own too)
        if 'fields' in info:                          # 1.60.0 (nikolook)
            log[-1]['fields'] = sorted(info['fields'])
        if dir_done:
            log[-1]['director'] = dir_done
        elif dir_why in ('missing', 'layout', 'changed'):
            log[-1]['director'] = 'kept'
            note = '%s: the director rows were left as they are, because %s.' % (label, {
                'missing': 'this save has none', 'layout': 'they are laid out differently from the game\'s rows',
                'changed': 'they changed since the look was written'}[dir_why])
            log[-1]['note'] = (log[-1]['note'] + ' ' + note) if log[-1].get('note') else note
    if not log:
        return b, []
    s.set_text(LOOKS, t2)
    if inv2 is not None and inv2 != inv0:
        s.set_text(money.SEC_INV, inv2)
    if dir2 is not None and dir2 != dir0:
        s.set_text(DIRECTOR, dir2)
    out = s.build()
    if size:                                       # a restore: the file as long as the one the copy was kept from (the
        bare = money.repad(out)                    # build never makes it shorter than this one; only zero padding moves)
        if len(bare) <= size:
            out = bare + b'\0' * (size - len(bare))
        else:                                      # a file with less padding than the game's usual (one save on hand
            ents, _, _, _, tail = money._load(out)  # has a single zero): the copy's length, if the content fits in it
            end = ents[-1][3] + ents[-1][4] + len(tail)
            if end < size and not out[end:].strip(b'\0'):
                out = out[:end] + b'\0' * (size - end)
    s2, s0 = fl.Save(out), fl.Save(b)
    edited = {s0.index(LOOKS)} | ({s0.index(money.SEC_INV)} if inv2 is not None and inv2 != inv0 else set()) | (
        {s0.index(DIRECTOR)} if dir2 is not None and dir2 != dir0 else set())
    if len(s0.secs) != len(s2.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i not in edited):
        raise fl.FeatureError('verify_failed')
    if (s2.text(LOOKS) != t2 or (inv2 is not None and s2.text(money.SEC_INV) != inv2)
            or (dir2 is not None and s2.text(DIRECTOR) != dir2)):
        raise fl.FeatureError('verify_failed')
    return out, log
