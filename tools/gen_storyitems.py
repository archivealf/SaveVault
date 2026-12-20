# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Tags the garments the story gives Lucia and Jason as 'story' in engine/itemcatalog.py, each with a note 'sn' saying
when the game gives it. Add everything and Unlock all clothing for both leave 'story' items out unless "Include story
items" is on (ui/app.js wdBulkOK), so a save from before the grant doesn't get them early.

    python3 -I tools/gen_storyitems.py [--check]

Run it after dev_scratch/gen_itemcatalog.py and dev_scratch/gen_itemcatalog_ps5.py (each rewrites the catalogue).
Idempotent: the 'story' tag and note of every garment this script tagged before (the ones with an 'sn') are taken off
and put back from STORY, and the STORY GARMENTS paragraph of the module docstring is replaced. The weapon kits'
'story' tags (from the catalogue's own generator) are left as they are.
--check  build and compare with engine/itemcatalog.py; exit 1 when they differ (nothing written)

WHY (Discord, adrian_tortuganinja, 1.47.0): he added every garment in Chapter 4, and the first Chapter 5 mission, Bird in
the Hand, got stuck at its first step: it sends you to the wardrobe in Giorgio's penthouse to change, and the wardrobe
didn't open. Before 1.49.0 no garment carried the 'story' tag, so the 1.48.0 switch kept nothing out.

HOW A STORY GRANT WAS FOUND (game-written saves only; the scan scripts stay outside the repository)
  When the story hands out clothes, the game writes the rows of each character's set in one go: consecutive GUIDs in the
  wardrobe list, both characters within a few hundred GUIDs of each other. A group below is a set of such runs that is
  (1) the very same item set, a run of consecutive GUIDs, in three independent playthroughs (the owner's, the "100%"
  save and a second finished save), (2) at the same distance from the group's first run in all three, and (3) missing
  from the owner's save before the window named and present in the one after. A player can't buy for both characters
  at once, and shop baskets don't repeat across players, so these are the story's. The smaller runs that recur across
  playthroughs but at different points (side content, such as the basketball reward) are not tagged.
  * bird: Lucia's tactical trousers, combat boots and T-shirt, Jason's tactical trousers and hiking boots. Bird in the
    Hand's own outfit (outfitdata 'Bird in the Hand', label 5f04e6e1 = coa_helis, the mission's id) holds exactly these
    garments; in the owner's saves they are the last grant before The End of the Road, unowned with unlock state 0 in
    Delivery Method and at 15 (what the game writes when it hands one out) after. Operation Savage Glory and Jason's
    Soldier use some of them again. Walkthroughs: the mission starts with "interact with the wardrobe to put on
    different clothes".
  * ch5start: 13 garments for Lucia and 11 for Jason, given to both 3 to 5 million GUIDs before the bird set in all
    three playthroughs, after Delivery Method: the end of Starting From Zero, when the pair move into Giorgio's
    penthouse, or the start of Bird in the Hand.
  * ch4: Lucia 3 + 21 + 6, Jason 5 + 44 (19 of the 44 are Jason's own catalogue garments; the rest are Lucia's and are
    tagged from her own runs or not at all), after Hidden Charges and before Too Much Baggage: early Chapter 4.
  * ch3: Lucia 24 + 2, Jason 24 + 2, after Slam Dunk and before Hidden Charges: Chapter 2 or 3.
  * masks (1.49.0, found another way): Credit Check (ROB_BANK, Chapter 3), the first Fleeca job for Raul, has a
    planning-room step "Choose a pair of masks" (text table C1081) with two pairs on the table, "Old People" and
    "Caricature", and the game gives the pair picked: one mask each. The owner's saves gain Jason's and Lucia's
    masksnovelty 027 between the save before Credit Check (its best time 0) and the one after, and no other mask; the
    100% save holds 053 (Jason) and 055 (Lucia) instead, and neither save has the other pair. 053 and 055 are the two
    high-detail full-head masks with hair that hide the head (GTA VI Explorer's ped-shell data): the old man and old
    woman, the game's "Old Person Mask" (Andrea: "laying people out as a granny"; police: "suspects appear to be, uh...
    senior citizens?"). 027 is then the "Caricature" pair, the pale smiling face masks ("Caricature Mask").
  * mudclub (1.50.0, found another way): Thrillbillies (mtl_mud, content 03cdad54), Billy's Mud Club race in Chapter 2.
    A player who added every garment, story items left out, found the mission wouldn't start. One set of 8 consecutive
    GUIDs for both characters (Jason's crewneck T-shirt, dress trousers, canvas shoes, suit jacket, square sunglasses and
    Henley top, Lucia's court shoes and mini dress), in 6 independent playthroughs, unowned (0) in the owner's save
    before Thrillbillies (Slam Dunk) and owned at 14 or 15 in the one after (Hidden Charges). The game data (below) gives
    Thrillbillies no garment of its own, and every save with Thrillbillies done has Dubious Provenance (Chapter 3) done
    too, so the set is more likely that mission's; tagged either way (a player past both owns it already).
  * cellerica (1.50.0, moved out of mudclub): Lucia's casual cap 8d2fbcf5 (hatcapcasual fr1_009_003, no Jason
    counterpart). In every save checked with Thrillbillies done and in none without it: unlock state 0 in the five saves
    before, 14 or 15 after, and at a different point in each playthrough, as a side mission played at any time is. The
    game data names the mission: the intro scene of Climbing the Cellerichain (csc_mlm_dlvr1, content 5f4ae7b9, Andy's
    Cellerica deliveries; its text table has "Open the essentials kit"), clip dictionary
    scripted@complex_character_strands@csc_mlm_dlvr1@ig3_intro, puts this cap on LUCIA with a HAT prop in Andy's hands.
  * freshevidence (1.51.0, a player's report): Jason Blue Surgeon Gloves 8c8642bf (.pedro22 on Discord: Fresh Evidence
    gives them). The game data has them as glovesdisposable_mr1_000, colour tag blue, in two of Jason's outfits
    (a88c7397, dea6e463: a zipped hoodie, cargo trousers and crewneck T-shirt, the second with a balaclava); no save on
    the development machine holds them, so the grant isn't seen in a save. Added by tools/gen_gamewardrobe.py (tag
    gamedata), not tested on a PS5.
GAME DATA (1.50.0; the decoded game files stay outside the repository, only the ids below are used)
  The story outfits are player_story000_00 (Lucia, 272) and player_story000_01 (Jason, 232) in packs.rpf; each has an
  id, an outfit type hash shared by both characters' versions, and its parts' wardrobe item ids. Two links to missions:
  * mission scripts (pack/story000/story000_script.rpf, script_story000_master.rpf, decoded) list the outfit types they
    use: coastguardstealhelis (Bird in the Hand, coa_helis) lists cb3500b6, Lucia's outfit 167 and Jason's 151, whose
    catalogue garments are exactly the bird set (its gloves, goggles, armour, harness, headset and Jason's T-shirt
    975df912 are not catalogue garments for them), and cd780540 (Lucia 266, Jason 230: garments the ch3/ch4 sets
    already hold, and Lucia's cargo trousers 5d8591e7 and earrings and bracelet, owned from early on). robbergetvehicle
    lists Lucia's 42, 151 and 184 and Jason's 50 (their catalogue garments are ch3 ones or edited-only). No other
    mission script names a player outfit; motelmudclub (Thrillbillies) names none and no garment.
  * animation scenes (story000.rpf, struct 1ebddb5b) change a character's garments with a wardrobe event (struct
    ad724e25: item, state). 2,032 such events, 1,547 on LUCIA or JASON: mostly cutscene props (headsets, bandanas,
    balaclavas, sunglasses) and disguises; of the tagged garments only the Cellerica cap is in one. Breakfast Run's
    (mtl_mont) store-walk scenes put Lucia in casual caps 0b33daf3, 285d9472 and 4b2cdd70 and square sunglasses
    c5f74a85, but nothing shows the game gives them (a scene can dress a character without a wardrobe row), so they are
    not tagged.
  Thrillbillies' own clothing step is "Buy a new outfit at the merch stall" (mtl_mud text 3bc96b4a): the player buys
  from the Mud Club stall's stock, so owning all of that stock stops it (issue #129, TempleKa: with every garment added,
  story items left out, everything at the stall was owned and the mission couldn't go on).
  * mudstall (1.52.0, issue #129): the stall's stock, from the game's shop catalogue (story000.rpf/data/itemdatabase/
    catalog_shop_sp.rpf/catalog_shop_sp.zmt, the same PSO form as catalog_sp, read with gen_gamenames.Pso). Its root
    member 1c51e604 holds 453 shop shelves {id e9806307, kind 3165b05d, items a8a86a60: [{item d3b360c4, price group
    c4fe8af4}]}. Exactly two shelves hold the 20 garments the item database names "Mud Club ..." or "Thrillbilly ..."
    (gen_gamenames' NAME and VARIANT labels, idb_clothing: "Mud Club Cap", "Thrillbilly Mud Club T-Shirt", "Mud Club Girls
    Tank", "Show Me Your Mudflaps Tank", "Thrillbilly Life T-Shirt" and others): shelf 1d5bd7ed (Jason, 23 items) and
    7cc11a84 (Lucia, 24 items). Their other items (shooting glasses, US flag and camo swimwear, a redneck cap, cutoffs
    and cargo shorts) are on no other shelf of the 453, so these two are the stall. All 44 of their items that the
    catalogue offers that character are tagged; three aren't in the catalogue.
  REMOVABLE (1.53.0, issue #129): the stall's garments also get "shop":"mudstall" in the catalogue, after 'sn' (the
  group's 'shop' below). Remove owned clothing (engine/removeclothes.py) takes a 'shop' story garment out like any other
  garment, and keeps every other story garment. Why it is safe for these and not for the rest, from the data above:
  - the story gives none of them: they are on the stall's two shelves and no other shelf of the 453, and in no grant run;
  - no mission dresses a character in them: the only mission scripts that name a player outfit are coastguardstealhelis
    and robbergetvehicle, and cd780540's outfits, none of which holds a stall garment; motelmudclub names no garment;
  - no scene puts one on: of the 1,547 LUCIA and JASON wardrobe events only the Cellerica cap is a tagged garment.
  Two game outfits named Thrillbillies (Lucia's look 39, Jason's look 37, outfitdata.py) and Jason's Story look 57 hold
  some of them; the mission doesn't name these outfits. So taking one out only puts it back on the stall's shelf (the
  mission needs it there), and a player past Thrillbillies loses only the ones bought. A garment the story gives is
  different: taking it out after the grant, the game doesn't give it again, and a mission that needs it (Bird in the
  Hand's wardrobe step, say) may stop; so those stay.
Only garments the catalogue offers that character (list 4, its letter in 'c') are tagged. A player past the grant owns
them already, so leaving them out of the bulk adds costs nothing; a player before it gets them from the story.

LUXURY WATCHES (1.50.0, issue #116): every garment_s01_watch* garment (Crowex and Blanc & Giroux, 14 for Lucia, 12 for
Jason) gets the tag 'watch' too, and the bulk adds leave them out unless "Include luxury watches" is on. Gang hideouts
hold them as loot (gangs.py ITEM_LABELS: Crowex, Blanc & Giroux and Novak watches), and in game-written saves the
watches a character owns come with the hideout watches taken. In the issue's save every watch had been added and the
Guardia Brothers' Casa Guardia watch (stats slot 76fb5767, "Crowex Watch" b0f0574a) was still not taken, its Task
unresolved, after the player had picked it up: owning the watch first may be why (not proven; gangs.py, WATCHES).
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG = ROOT / 'engine' / 'itemcatalog.py'
MARK = 'STORY GARMENTS:'
PARA = [MARK + ' 191 garments the story gives (tag story, with sn: when the game gives it), from consecutive',
        '  wardrobe rows the game wrote for both characters at once in three playthroughs; Bird in the Hand\'s outfit and the',
        '  sets around it (the mission\'s script names that outfit), and the Chapter 3 and 4 wardrobe sets; the four masks of',
        '  Credit Check\'s mask choice (1.49.0); the 8 garments given around Thrillbillies, the Mud Club race, and Lucia\'s',
        '  Cellerica cap from Climbing the Cellerichain (1.50.0); Jason\'s Blue Surgeon Gloves from Fresh Evidence (1.51.0, a',
        '  player\'s report); the 44 garments of the Mud Club merch stall in Thrillbillies (1.52.0, issue #129, from the',
        '  game\'s shop catalogue) (tools/gen_storyitems.py says how they were found). The stall\'s garments also carry',
        '  shop: mudstall (1.53.0): the story sells them and never gives them, so Remove owned clothing may take them out.',
        '  The 26 luxury watches (garment_s01_watch*, 14 for Lucia, 12 for Jason) are tagged watch (1.50.0, issue #116): gang',
        '  hideouts hand them out, so the bulk adds leave them out unless they are included.']

STORY = {
    'bird': {
        'note': 'Bird in the Hand (Chapter 5, first mission) gives this; owning it before the mission can stop the '
                'wardrobe step at its start from opening',
        'lucia': '5071bd4a 572496a3 86094201',
        'jason': '9e2ff786 a66d06e4'},
    'ch5start': {
        'note': 'Given at the end of Chapter 4 or the start of Chapter 5, just before Bird in the Hand',
        'lucia': '00eb36e5 063f7dd9 1b95f267 3b3c8e1c 3bd7493f 5df2cdca 85c10cd2 8a18fa6c 8ea27e46 94d10f9b c1ad6678 '
                 'd4526d76 dae69af9',
        'jason': '0e4ce3c3 18350895 239be3cc 46cefaec 5b9b6240 78e5ea26 80646787 edd918f6 f3922468 f81cf70e fec167a3'},
    'ch4': {
        'note': 'Given early in Chapter 4, after Hidden Charges and before Too Much Baggage',
        'lucia': '0e758813 1e015dba 2b2a5e7a 2beab321 3421f55b 36f36229 36f8c249 4244b86a 45e381a0 4fd5cabd 54763c5c '
                 '5dda37fc 69318308 6ab504ea 715f6fd5 78331986 84807af7 86907e3f 8da49816 8e967c99 94dc8fc6 967d4685 '
                 'a5ac3cfb b49856c4 bd1cca53 bed2fd9f d4abd12b d59310a4 e3c07ceb',
        'jason': '02c11ce8 0eb4140c 19df6e2d 2be6afc3 3266b406 3b8e026d 3ecf2f6c 588726dd 60c5bbf0 692a9f4d 6a4fcd11 '
                 '7260c7bb 735ad275 83a43efd 84cde3a0 98f34eb2 9e2f7319 bb5ae258 d39bb5c1 e801bee6 ecdc9233 f1c72ab8 '
                 'f661a732 fbb41b17'},
    'ch3': {
        'note': 'Given in Chapter 2 or 3, after Slam Dunk and before Hidden Charges',
        'lucia': '080c9f97 0c6e1c09 19c0bda9 28d00594 2c653a69 3009898d 31b30392 324745ad 5159b317 5845b63a 6acd0b77 '
                 '7bfeb245 7ed8f429 840f48ac 99834301 a0eac6b2 a1e59519 a33189a1 af27cfab ce38ac7f d88c531c da92f3d7 '
                 'e7097c92 e75209b5 f41cffd6',
        'jason': '00663c84 0a233319 0ca46b36 0e041161 0ef64932 14f5b874 2c4957b3 31747345 3616c698 3df2b50d 3e2ab6ef '
                 '446da60c 4cde554c 5cb1abb2 635f2675 6a97658e 6e7f7bae a3201269 b5eedcd7 beec3933 c2087f54 c609ab01 '
                 'ce737f21 da4980bf f622a7d4 fa7c816b'},
    'masks': {
        'note': 'Credit Check (Chapter 3) gives one pair of these masks, the pair picked in its planning room (Old People or '
                'Caricature); owning them before the mission may clash with that choice',
        'lucia': '7da2183b 295fd6ea',                   # Old Person Mask (old woman, fr1_055), Caricature Mask (fr1_027)
        'jason': 'ac5c6ab0 96ca337c'},                  # Old Person Mask (old man, mr1_053), Caricature Mask (mr1_027)
    'mudclub': {
        'note': 'Given in Chapter 2 or 3, after Slam Dunk and before Hidden Charges: around Thrillbillies, Billy\'s Mud '
                'Club race (a side mission), or Dubious Provenance; owning it before may stop the Mud Club mission starting',
        'lucia': '57091078 6970846a',                   # court shoes, mini dress
        'jason': '2ee206ee 3a8aaeef 9c4880c9 ac0c448a aec558f3 f927f34a'},   # T-shirt, dress trousers, canvas shoes, suit jacket, sunglasses, Henley
    'cellerica': {
        'note': 'Climbing the Cellerichain (Andy\'s Cellerica side mission; Chapter 2 or later in the saves checked) gives '
                'this cap in its essentials kit; owning it before may clash with that step',
        'lucia': '8d2fbcf5',                            # casual cap fr1_009_003, put on Lucia in csc_mlm_dlvr1's intro scene
        'jason': ''},
    'mudstall': {
        'note': 'Sold at the Mud Club merch stall in Thrillbillies (Chapter 2), and nowhere else; the mission asks you to buy '
                'a new outfit there, and owning the stall\'s stock first can leave nothing to buy, so the mission stops '
                '(issue #129)',
        'lucia': '03a335c5 0894970c 26f77cef 31d5a7e2 33c695c7 342b975b 37327447 434e35a0 5090d025 6413ce09 65540ede '
                 '8126e940 84054c40 9319ea69 a76cb8ab b5efd5b1 c4d5737c d4ffd87f d7af164b ea653bb7 f0ec9058 f5f852dd '
                 'fc7c62c9',
        'jason': '349c8d36 4665b0c8 5028444d 5871bdc2 62ae0a73 6ec63d37 70bbc12e 7f18c348 87421b52 87ddef72 8d88af91 '
                 '916767e5 91e0d92f 94af362c 96178be5 bdfd1079 c019b5a0 c0eac5b3 d9dae922 e055d3ce f03ef4fc',
        'shop': True},                                  # sold, never given: Remove owned clothing may take these out (1.53.0)
    'freshevidence': {
        'note': 'Fresh Evidence gives these (reported by a player; the game wears them in two of Jason\'s outfits); '
                'owning them before the mission may clash with it. Not tested on a PS5',
        'lucia': '',
        'jason': '8c8642bf'},                           # Jason Blue Surgeon Gloves, glovesdisposable_mr1_000 blue (1.51.0)
}
CODE = {'lucia': 'L', 'jason': 'J'}
WATCH_PREFIX = 'garment_s01_watch'
TAGS_LINE = 'TAGS = '
TAGS = {'game': 'seen in a game-written save', 'edited': 'only seen in edited saves: the game may drop it',
        'edition': 'edition or bonus item', 'story': 'story item: adding it before its mission may clash',
        'watch': 'luxury watch: gang hideouts hand these out; owning one first may stop a hideout watch counting as picked up',
        'gamedata': 'from the game\'s own outfits, never seen as a wardrobe item in a save: the game may drop it',   # tools/gen_gamewardrobe.py
        'itemdb': 'in the game\'s item database but never seen in a save: the game may drop it; not tested on a PS5',   # tools/gen_itemdbwardrobe.py
        'anycamo': 'a camo for any gun from the game\'s item database (1.55.0): not tested on a PS5; left out of the bulk adds, '
                   'so it is added one at a time'}   # tools/gen_weaponcamos.py


def wanted():
    """{item id: (group, note, who)}; an id is in one group only."""
    out = {}
    for g, d in STORY.items():
        for who in ('lucia', 'jason'):
            for i in d[who].split():
                if i in out:
                    sys.exit('%s is in two groups: %s and %s' % (i, out[i][0], g))
                out[i] = (g, d['note'], who)
    return out


def lit(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':'))


def build(text):
    want = wanted()
    lines = text.split('\n')
    done, out, in_doc_para, watches = set(), [], False, set()
    for line in lines:
        if line.startswith(MARK):                       # the old paragraph: dropped, put back below
            in_doc_para = True
            continue
        if in_doc_para:
            if line.startswith('  ') and not line.startswith('    '):
                continue
            in_doc_para = False
        if line.startswith(TAGS_LINE):                  # the tags the page explains, with 'watch'
            line = TAGS_LINE + lit(TAGS)
        if line.startswith('    {"id":') and line.endswith('},'):
            e = json.loads(line[4:-1])
            if 'sn' in e:                               # tagged by this script before: start again
                e.pop('sn')
                e.pop('shop', None)
                e['tg'] = [t for t in e['tg'] if t != 'story']
            e['tg'] = [t for t in e['tg'] if t != 'watch']
            if e['l'] == 4 and e.get('n', '').startswith(WATCH_PREFIX):
                e['tg'] = e['tg'] + ['watch']
                watches.add(e['id'])
            if e['id'] in want:
                g, note, who = want[e['id']]
                if e['l'] != 4 or CODE[who] not in e['c']:
                    sys.exit('%s (%s) is not a %s garment in the catalogue' % (e['id'], g, who))
                e2 = {}                                 # 'story' at the end of tg, 'sn' right after it, then 'shop'
                for k, v in e.items():
                    e2[k] = v + ['story'] if k == 'tg' else v
                    if k == 'tg':
                        e2['sn'] = note
                        if STORY[g].get('shop'):
                            e2['shop'] = g
                e = e2
                done.add(e['id'])
            line = '    ' + lit(e) + ','
        out.append(line)
    missing = sorted(set(want) - done)
    if missing:
        sys.exit('not in the catalogue: %s' % ', '.join(missing))
    # the paragraph goes at the end of the module docstring (before its closing quotes)
    end = out.index('"""', 1)
    out[end:end] = PARA
    return '\n'.join(out), len(done)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    old = CATALOG.read_text(encoding='utf-8')
    new, n = build(old)
    if a.check:
        if new != old:
            print('engine/itemcatalog.py differs from what tools/gen_storyitems.py builds')
            sys.exit(1)
        print('engine/itemcatalog.py is up to date (%d story garments)' % n)
        return
    CATALOG.write_text(new, encoding='utf-8')
    print('tagged %d story garments in %s' % (n, CATALOG))


if __name__ == '__main__':
    main()
