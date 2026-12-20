# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Story missions a save hasn't finished yet that still have to give or sell clothes or guns, so the bulk adds leave
those items out, and a way out for a mission already stuck (1.58.0; Save Garage feature module: read() feeds the
Wardrobe and gear section, the Guns tab and the Completion tab's Experiments; apply() is EXPERIMENTAL, not tested on a
PS5).

THE REPORTS (Discord, 1.57.0, PS5)
  * avnue.alt and 9ygm: after adding all clothes, Bird in the Hand (Chapter 5, the first mission) sends Lucia to the
    wardrobe in Giorgio's penthouse, and the wardrobe there showed only Exit: no way to change, no way out of the room.
    9ygm restarted from Chapter 1. Remove owned clothing keeps story garments (removeclothes.py), so it didn't help.
  * 93cu: Gear Up (Chapter 1, Jason's third mission, ft_amuco) asks him to "Purchase a longarm" (its text table:
    "Purchase a ~o~longarm~s~", "Browse Andrew's inventory") at Chuck's Tackle & Shot. After adding all guns the shop
    showed every gun as owned except the BuckMe ones, so there was nothing to buy and the mission couldn't go on.

WHAT LET THE ITEMS IN (1.57.0)
  Add everything and Unlock all clothing for both leave out the catalogue's 'story' garments unless "Include story
  items" is on (1.49.0, after adrian_tortuganinja's report of the same Bird in the Hand stop: tools/gen_storyitems.py).
  But a category's own Add all (Tops, Bottoms, Shoes, ..., ui/app.js wdAddAll with one category) added everything the
  list showed, story garments included, and so did any bulk add with the switch on. Nothing at all kept guns out: the
  Guns tab's Pick all and Everything and the Weapons category's Add all give every gun the shop sells.

THE MECHANISM (likely for Bird in the Hand, as the reports describe it for Gear Up; neither tested on a PS5)
  Bird in the Hand's wardrobe step hands out the mission's own garments (tools/gen_storyitems.py 'bird': Lucia's
  tactical trousers, combat boots and T-shirt, Jason's tactical trousers and hiking boots, the catalogue garments of the
  mission's outfit 167 / 151, outfit type cb3500b6 in coastguardstealhelis), and the 'ch5start' set comes before it
  (the end of Starting From Zero: THE SET GIVEN BEFORE). In every game-written save on the development machine (the
  owner's playthroughs A and B, the timestamped backups, 20 distinct saves) all 29 are unowned while the save has no
  completion record for Bird in the Hand (5f04e6e1, coa_helis) and owned once it has one; the same holds for every
  group below against its mission's record (none of those saves falls between a set's grant and its mission). A save
  that owns them first is a shape the game never writes there, and the reports are what it does then. Gear Up is a
  shop step: with every longarm already owned there is nothing for the step to sell, which is what 93cu saw.
  The item cap was checked too (money.py): nothing points at a hard limit in the game (5,492 Items entries is a fresh,
  unedited PS5 save), so a full inventory is not shown to be the cause; the bulk adds keep some room anyway (ROOM).

THE MISSIONS (MISSIONS; done = the save has one of the completion records, tasks.records: ScriptGameCompletion,
  the mission's content id = joaat of its mission id, dev_scratch/research/mission-control/02-gamefiles.md)
  * Gear Up (5cb7db5c, Chapter 1, Jason): the gun shop's longarms (GEARUP_GUNS, below).
  * Thrillbillies (03cdad54, Chapter 2, optional): the 44 garments of the Mud Club merch stall (sells).
  * Credit Check (75c603d9, Chapter 3): its two pairs of masks (gives one pair).
  * Hidden Charges (6bf5fc36 or 373641d7, Chapter 3): the 59 garments the story gives after Slam Dunk and before it.
  * Too Much Baggage (c9bb6db9, Chapter 4): the 53 garments the story gives after Hidden Charges and before it.
  * Fresh Evidence (71431e6f, Chapter 4): Jason's blue surgeon gloves (gives).
  * Bird in the Hand (5f04e6e1, Chapter 5): its 5 garments; the 24 the story gives before it are left out of the bulk
    adds too, but never listed or taken out (THE SET GIVEN BEFORE).
  The garments are the catalogue's 'story' garments by their notes ('sn', tools/gen_storyitems.py). Left out here:
  the Cellerica cap (its side mission is recorded under another id, tasks.py WEAK_IDS) and the story weapon kits (no
  mission record names them); the "Include story items" switch still governs those.

GEARUP_GUNS
  The gun shop's stock (story000.rpf/data/itemdatabase/catalog_shop_sp.rpf/catalog_shop_sp.zmt, root e85aa04f, the
  entry of shop kind 15812a9b, the kind of the 27 gun shop shelves of root 1c51e604) less the pistols, revolvers, SMGs,
  melee, thrown and special weapons (weapontypes.py): the shotguns, rifles, sniper rifles, machine guns and launchers.
  Which of them Chuck's sells during Gear Up isn't known, so all of them stay out of a bulk add for Jason until the save
  has the Gear Up record; buying one in the game is the step. The SMGs aren't in the list: the step asks for a longarm,
  and the game's loadout calls only the long guns that ("two sidearms and two longarms").

WHAT THE PAGE DOES WITH read() (ui/app.js)
  Add everything, Unlock all clothing for both, a category's Add all, the Guns tab's Pick all and Everything leave out
  every 'pending' item of the character (whatever the switches say) and say how many and why; a pick one by one still
  adds one. ROOM: while a mission is pending, the bulk adds also stop ITEM_RESERVE (300) Items entries below ITEM_MAX
  (the most the game itself has written for one character), so the story has room for what it gives later.

THE WAY OUT (apply, the Completion tab's Experiments: "Stuck story missions"; experimental, not tested on a PS5)
  For a mission the save hasn't finished, takes out exactly that mission's items the character owns: its garments
  (items.remove_garments: wardrobe rows, not worn; one being worn is left and said) or its guns (items.remove_guns: a
  stored gun with its kits and parts; one being carried is left and said). Nothing else changes: the story flow, the
  OwnedWeaponsHistory list, the compendium and the unlock lists stay as they are. The game then gives or sells them in
  the mission as it would have. A mission already done is never offered.
  Choice: {'missions': [mission ids]}. Refused (FeatureError, nothing written): bad_request, not_offered (unknown id),
  progress_unknown (the save's completion records can't be read), and the item removals' items_layout,
  inventory_damaged, verify_failed.

A GARMENT MARKED GIVEN (1.60.0; Discord, .stype, 12 Dec 2026: the Bird in the Hand soft lock stayed after the clothes
  were removed, and the card then found nothing to fix)
  Owning a garment is two things in a save: its wardrobe row, and, for a garment the unlock lists hold, its state there
  (weaponunlocks.py GARMENTS: Save Garage's add raises an owned garment from 0 to 15, as the game does when it hands one
  out). Up to 1.59 this module looked at the rows only, and its fix (like Remove owned clothing) took the rows out and
  left the states at 15. So after a fix, or any other way the rows went, the save still said "handed out" for every
  listed Bird in the Hand garment while nobody owned one, and read() found nothing, as nothing was owned.
  What the saves show for Bird in the Hand (the 76 distinct saves on the development machine that hold unlock lists, the
  owner's playthroughs, the timestamped backups, the console sessions and players' saves; tools: the scans in
  dev_scratch/research/birdhand-160.md): 16 of its 29 garments are in the lists (Lucia 9, Jason 7; the other 13 in
  neither; since 1.61.0 only its own 5 count here, all 5 in the lists, see THE SET GIVEN BEFORE). Without the Bird in
  the Hand record, an unowned one is at 0 every time (263 of 263); with the record, every one is owned, at 15 or 14
  (910 of 910). So for this mission the state follows the grant exactly, and an unowned
  garment marked 14 or 15 before the mission is a shape no game-written save holds, just like an owned one.
  For the other clothing missions the states don't follow the grant (garments owned at 0 after the mission, one of Too
  Much Baggage's garments unowned at 15 before it in console saves), so this is only for missions with 'marks' (Bird in
  the Hand). read() lists such a garment under 'marked' (no row of it in any inventory, state with any of bits 0 to 3
  set) and offers the fix for it; apply() takes out the rows as above, then puts each of the mission's garments nobody
  holds a row of any more back to state & ~15 (0 from 15 or 14; weaponunlocks.lower_garments), the state of the saves
  before the mission. A garment kept because it is worn keeps its state. Whether the game's wardrobe step reads the
  state rather than the row isn't known (not tested on a PS5): the fix now leaves the save as the game has it before the
  mission in both. 'unreadable' names a character whose inventory can't be read, so the page says why nothing is listed
  for them instead of saying nothing is owned.

NOT LISTED YET (1.61.0; Discord: artthebum, a Chapter 2 mission stuck after every garment was added; .baby.boy, a
  mission that wants a new top and trousers; 65q2; GitHub #358, Watch It)
  Missions whose clothes shop step sells items with no known ids can't be in MISSIONS (no ids are guessed). The game's
  text tables name these steps: Watch It (clb_promo, d39f75a7, Chapter 4) "Buy one of the outfits" at the Nola Clothing
  Store (its sets "Nola Relaxed Attire" / "Nola Refined Attire", labels be9df6b6 / 4c439203, found in no extracted
  catalogue); Afternoon Delight (mtl_cont, f7fabd00, Chapter 2) "Go to the clothes store", "Change your clothes";
  Unwanted Attention (com_kbos_colat, Chapter 1) "Buy an outfit at the gun store"; ft_lcloth "Buy an outfit for Jason".
  Which shop shelves (catalog_shop_sp root 1c51e604) those steps sell from isn't known. The page (ui/app.js
  sbNotListed) points a player stuck there to Remove owned clothing, which takes out bought garments (not the story's).
  The bulk adds' toast names the missions the items it left out come from (sbFrom).

SHOP STEPS (1.61.0; Discord, echtluca, 13 Dec 2026: stuck in Chapter 2 at 29.7% at "buy Lucia a top and a pair of
  pants at a clothing store" after unlocking all clothes; dev_scratch/ch2shop_findings.md)
  The only main Chapter 2 mission whose text table has a clothes shop step is Afternoon Delight (mtl_cont.json,
  american_final: 501db4fc "Change your clothes", f8e73950 "Go to the ~o~clothes store~s~"; German "Ziehe dich um.",
  "Begib dich zum Bekleidungsgeschaeft."). Thrillbillies' merch stall (mtl_mud) is optional and in MISSIONS already; the
  other Chapter 2 tables (mtl_wake, mtl_ambul, ft_motel_shop, mtl_drive, com_mech_intr, cti_mech_stfc, mtl_pain,
  mtl_mont, ho_par_frint, bil_motel) have no clothes step. Its completion record f7fabd00 is in every save on the
  development machine past Coffee Break (22 saves) and in none before it. Which garments the step sells, or whether a
  garment already owned counts, isn't known (no save between Coffee Break and Afternoon Delight here), so nothing is
  left out for it. SHOP_STEPS lists the missions with such a step and a known record (Watch It's Nola outfits too), and
  read()'s 'shopSteps' says which of them the save hasn't finished, so the page warns before and after a bulk clothing
  add (sbShopNote, sbShopToast) and points to Remove owned clothing; with the progress unreadable it says nothing.

XBOX (1.61.0, GitHub #381: Bird in the Hand still stuck on Xbox after the fix)
  An Xbox session edits the JSAV inside the ASAV container (platforms.py, xboxsave.decode), the same bytes a PS5 save
  holds, so read() and apply() see the same completion records, inventories and unlock lists, and nothing here or in
  app.py gates this feature by console type (only Record optional tasks is PS5-only). tests/test_storyclothes_161.py runs
  the fix inside an Xbox container. What #381's save holds is still to be seen (its Show details).

THE SET GIVEN BEFORE (1.61.0, GitHub #381: the card flagged a game-written Autosave before Bird in the Hand)
  Up to 1.60 Bird in the Hand's entry also took in the 24 'ch5start' garments (tools/gen_storyitems.py), which the game
  hands out at the end of Starting From Zero (34a82283, bil_confr, the last Chapter 4 mission), before Bird in the Hand.
  So a save the game wrote between the two held them, read() listed the mission as stuck, and the fix took out clothes
  the game had given and put their unlock states back to 0 (the game doesn't give them again). The development machine
  has no game-written save between the two missions, so the earlier scans (every save before both, or after both) could
  not tell them apart. Now a mission's 'notes' name only the garments it gives or sells itself (FIX: what read() lists
  as owned or marked, apply() takes out and _lower() lowers), and 'before' names garments the story gives earlier that
  the bulk adds still leave out until the mission is done (ITEMS, 'pending', and read()'s 'items' for the toast), as up
  to 1.60. Only Bird in the Hand has one. tests/test_storyblock_ch5start_161.py builds the shape from A4 and A5.
  Hidden Charges and Too Much Baggage ('how': 'before') are the same shape by design: their sets are given somewhere in
  a window before the mission ("after Slam Dunk and before Hidden Charges", "after Hidden Charges and before Too Much
  Baggage", and the 8 'mudclub' garments around Thrillbillies or Dubious Provenance under Hidden Charges), and which
  mission hands them out isn't known, so they stay as they are until a save from inside a window shows it.
"""
import featurelib as fl
import garmentnames
import guns
import itemcatalog
import items
import money
import tasks
import weaponunlocks
import weapontypes

FEATURE = 'storyBlock'
CHARACTERS = ('lucia', 'jason')

# the gun shop's longarms (GEARUP_GUNS above), in hash order
GEARUP_GUNS = (
    0x01b42dd9,   # assault_rifle: Kozlov Hind Assault Rifle
    0x13a8dc79,   # sniper_rifle: Laird 350 Sniper
    0x1cdd313e,   # assault_rifle: Heathen Assault Rifle
    0x1fef3cbd,   # launcher: H-AT Launcher
    0x218cbd7d,   # shotgun: Girardi Verro Shotgun
    0x298d4e30,   # assault_rifle: Duke 556 Assault Rifle
    0x2e40179c,   # shotgun: Girardi AZ1200 Shotgun
    0x2f824957,   # sniper_rifle: FF-SR Sniper
    0x3a7f4de1,   # shotgun: Shrewsbury Drifter Shotgun
    0x3db03763,   # sniper_rifle: SM-69 Sniper
    0x5694b416,   # small_game_rifle: W-22 Small Game Rifle
    0x5dd5e66d,   # assault_rifle: KZ-59 Assault Rifle
    0x62315124,   # shotgun: KVGA-12 Shotgun
    0x6ee185ac,   # shotgun: MK Longshot Shotgun
    0x7115d13a,   # launcher: GLR40 Launcher
    0x73c0e6bd,   # shotgun: Gorse 425 Shotgun
    0x77080f3e,   # tactical_rifle: W-14 Rifle
    0x8a47693c,   # shotgun: Comshot 12 Shotgun
    0x9a605b86,   # launcher: Boomer Launcher
    0xa4c51aae,   # shotgun: Girardi Super400 Shotgun
    0xacbf3e81,   # tactical_rifle: M306 Rifle
    0xb371b958,   # assault_rifle: VF-G1 Assault Rifle
    0xc4e9d4ed,   # sniper_rifle: SMS-01 Sniper
    0xcf339c0d,   # tactical_rifle: M306 TMR Rifle
    0xd1882243,   # machine_gun: M350 LMG
    0xd20c3144,   # assault_rifle: FRA Assault Rifle
    0xdd26fa33,   # shotgun: MK Shortstraw Shotgun
    0xe685e32f,   # tactical_rifle: H&L Mediator Rifle
    0xf238661c,   # shotgun: Moreland 850 Shotgun
    0xf2fb85f4,   # machine_gun: LMG 6 Machine Gun
    0xf6a49c8c,   # shotgun: Shrewsbury Hobo Shotgun
    0xf6f083a9,   # sniper_rifle: FF-50 Sniper
)

# id, the game's title, chapter, records (any one marks it done), what it does with the items ('gives', 'sells' or
# 'before': the story gives them before the mission), whose items, and the catalogue story notes ('sn' prefixes) of its
# garments or its guns. In story order.
MISSIONS = (
    {'id': 'gearup', 'title': 'Gear Up', 'chapter': 1, 'done': (0x5cb7db5c,), 'how': 'sells', 'kind': 'guns',
     'who': ('jason',), 'guns': GEARUP_GUNS},
    {'id': 'thrillbillies', 'title': 'Thrillbillies', 'chapter': 2, 'done': (0x03cdad54,), 'how': 'sells',
     'kind': 'clothing', 'notes': ('Sold at the Mud Club merch stall',)},
    {'id': 'creditcheck', 'title': 'Credit Check', 'chapter': 3, 'done': (0x75c603d9,), 'how': 'gives',
     'kind': 'clothing', 'notes': ('Credit Check (Chapter 3) gives',)},
    {'id': 'hiddencharges', 'title': 'Hidden Charges', 'chapter': 3, 'done': (0x6bf5fc36, 0x373641d7), 'how': 'before',
     'kind': 'clothing', 'notes': ('Given in Chapter 2 or 3, after Slam Dunk and before Hidden Charges',)},
    {'id': 'toomuchbaggage', 'title': 'Too Much Baggage', 'chapter': 4, 'done': (0xc9bb6db9,), 'how': 'before',
     'kind': 'clothing', 'notes': ('Given early in Chapter 4, after Hidden Charges and before Too Much Baggage',)},
    {'id': 'freshevidence', 'title': 'Fresh Evidence', 'chapter': 4, 'done': (0x71431e6f,), 'how': 'gives',
     'kind': 'clothing', 'notes': ('Fresh Evidence gives',)},
    {'id': 'bird', 'title': 'Bird in the Hand', 'chapter': 5, 'done': (0x5f04e6e1,), 'how': 'gives', 'kind': 'clothing',
     'marks': True,                             # its garments' unlock states follow the grant (A GARMENT MARKED GIVEN)
     'notes': ('Bird in the Hand (Chapter 5, first mission) gives',),
     # Starting From Zero's set (THE SET GIVEN BEFORE, #381): out of the bulk adds until the mission is done, never fixed
     'before': ('Given at the end of Chapter 4 or the start of Chapter 5, just before Bird in the Hand',)},
)
BY_ID = {m['id']: m for m in MISSIONS}
# missions with a clothes shop step whose items aren't known (SHOP STEPS): id, the game's title, chapter, records (any one
# marks it done). Nothing is left out or taken out for these; read() only says which the save hasn't finished.
SHOP_STEPS = (
    {'id': 'afternoondelight', 'title': 'Afternoon Delight', 'chapter': 2, 'done': (0xf7fabd00,)},   # mtl_cont
    {'id': 'watchit', 'title': 'Watch It', 'chapter': 4, 'done': (0xd39f75a7,)},                    # clb_promo, Nola
)
ROOM = money.ITEM_RESERVE                       # Items entries the bulk adds keep free below ITEM_MAX while one is pending


def _garments(notes):
    """{who: [item hashes]}: the catalogue's story garments whose note starts with one of notes, each to the character
    the catalogue gives it to."""
    out = {w: [] for w in CHARACTERS}
    for e in itemcatalog.ITEMS:
        if e['k'] != 'clothing' or 'story' not in e['tg'] or not any((e.get('sn') or '').startswith(n) for n in notes):
            continue
        for w in CHARACTERS:
            if items.WHO_CODE[w] in e['c']:
                out[w].append(int(e['id'], 16))
    return out


def fix_items(m):
    """{who: [item hashes]} a mission gives or sells itself (its garments, or its guns for the characters it names): what
    read() lists as owned or marked and apply() takes out or lowers."""
    if m['kind'] == 'guns':
        return {w: list(m['guns']) if w in m['who'] else [] for w in CHARACTERS}
    return _garments(m['notes'])


def mission_items(m):
    """{who: [item hashes]} the bulk adds leave out while a mission isn't done: fix_items and, for a mission with 'before'
    notes, the garments the story gives before it (THE SET GIVEN BEFORE), in that order."""
    out = fix_items(m)
    if m.get('before'):
        for w, hs in _garments(m['before']).items():
            out[w] = out[w] + hs
    return out


ITEMS = {m['id']: mission_items(m) for m in MISSIONS}      # left out of the bulk adds ('pending')
FIX = {m['id']: fix_items(m) for m in MISSIONS}            # listed, taken out and lowered by the way out


def _done(b):
    """The set of completion record ids of save b, or None when they can't be read."""
    try:
        return {h for h, _ in tasks.records(fl.Save(b))}
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def _name(h):
    """A garment's or gun's readable name for the page and the log."""
    w = weapontypes.WEAPONS.get(h)
    if w and w[2]:
        return w[2]
    e = items.ITEMS.get(h) or {}
    return e.get('t') or e.get('n') or '%08x' % h


def _label(h):
    """_name for the page: a garment's readable name from garmentnames (display only, read() alone uses it)."""
    return (garmentnames.parts(h) or [None])[0] or _name(h)


def _holdings(b):
    """{who: (set of item hashes held, set of garments worn, {weapon hash: True when carried})} or {who: None} for a
    character whose inventory can't be read."""
    out = {w: None for w in CHARACTERS}
    try:
        _, invs = guns._inventories(fl.Save(b).text(money.SEC_INV))
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return out
    for who in CHARACTERS:
        try:
            inv = invs[items.NTH[who]]
            st = items._State(inv, who)
            flags = items._column(inv[items.K_WARDROBE][items.F])
            worn = {r['item'] for r in st.view['rows'] if r['list'] == 4 and r['pos'] < len(flags) and flags[r['pos']] is True}
            locs = items._column(inv[items.K_WEAPONS][guns.LOCATIONS])
            carried = {}
            for r in st.view['rows']:
                if r['list'] == 3:
                    carried[r['item']] = carried.get(r['item'], False) or (r['pos'] < len(locs) and locs[r['pos']] != 0)
            out[who] = (st.have, worn, carried)
        except (fl.FeatureError, IndexError, KeyError, TypeError):
            out[who] = None
    return out


def _marked(b, ms, hold):
    """{garment hash: state} of the garments of the missions ms with 'marks' that nobody holds a row of yet whose unlock
    state says handed out (A GARMENT MARKED GIVEN); {} when a character's inventory or the unlock lists can't be read."""
    ids = {i for m in ms if m.get('marks') for w in CHARACTERS for i in FIX[m['id']][w]}
    if not ids or any(hold[w] is None for w in CHARACTERS):
        return {}
    try:
        return weaponunlocks.garments_marked_given(fl.Save(b), ids)
    except (fl.FeatureError, money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return {}


def read(b):
    """{'feature', 'known': False when the completion records can't be read (then nothing is pending), 'missions': [{'id',
    'title', 'chapter', 'how', 'kind', 'done', 'items': {who: [hex]} (ITEMS: what the bulk adds leave out), 'owned': {who: [{'id', 'name', 'worn' or
    'carried'}]} and 'marked': {who: [{'id', 'name', 'state'}]} (A GARMENT MARKED GIVEN; both only for a mission not
    done), 'canFix'}], 'pending': {who: [hex]} (every item of the missions not done), 'unreadable': [who] (an inventory
    that can't be read, so nothing of that character is listed), 'shopSteps': [{'id', 'title', 'chapter', 'done'}]
    (SHOP STEPS; empty when the progress can't be read), 'room': ROOM, 'roomCap': ITEM_MAX less ROOM, 'risk'}.
    Read only."""
    done = _done(b)
    out = {'feature': FEATURE, 'known': done is not None, 'missions': [], 'pending': {w: [] for w in CHARACTERS},
           'unreadable': [], 'shopSteps': [], 'room': ROOM, 'roomCap': items.ITEM_MAX - ROOM, 'risk': 'experimental'}
    if done is None:
        return out
    out['shopSteps'] = [{'id': m['id'], 'title': m['title'], 'chapter': m['chapter'], 'done': any(r in done for r in m['done'])}
                        for m in SHOP_STEPS]
    hold = _holdings(b)
    out['unreadable'] = [w for w in CHARACTERS if hold[w] is None]
    marked = _marked(b, [m for m in MISSIONS if not any(r in done for r in m['done'])], hold)
    pend = {w: set() for w in CHARACTERS}
    for m in MISSIONS:
        its = ITEMS[m['id']]
        is_done = any(r in done for r in m['done'])
        x = {'id': m['id'], 'title': m['title'], 'chapter': m['chapter'], 'how': m['how'], 'kind': m['kind'], 'done': is_done,
             'items': {w: ['%08x' % h for h in its[w]] for w in CHARACTERS}, 'owned': {w: [] for w in CHARACTERS},
             'marked': {w: [] for w in CHARACTERS}, 'canFix': False}
        if not is_done:
            for w in CHARACTERS:
                pend[w].update(its[w])
                h = hold[w]
                if h is None:
                    continue
                have, worn, carried = h
                for i in FIX[m['id']][w]:                # not the set given before it: the game gave those (#381)
                    if m['kind'] == 'guns':
                        if i in carried:
                            x['owned'][w].append({'id': '%08x' % i, 'name': _label(i), 'carried': carried[i]})
                    elif i in have:
                        x['owned'][w].append({'id': '%08x' % i, 'name': _label(i), 'worn': i in worn})
                    elif m.get('marks') and i in marked:
                        x['marked'][w].append({'id': '%08x' % i, 'name': _label(i), 'state': marked[i]})
            x['canFix'] = any(not (o.get('worn') or o.get('carried')) for w in CHARACTERS for o in x['owned'][w]) \
                or any(x['marked'][w] for w in CHARACTERS)
        out['missions'].append(x)
    out['pending'] = {w: sorted('%08x' % h for h in pend[w]) for w in CHARACTERS}
    return out


def pending(b):
    """{who: set of item hashes} the missions save b hasn't finished still have to give or sell (empty when the save's
    progress can't be read)."""
    r = read(b)
    return {w: {int(h, 16) for h in r['pending'][w]} for w in CHARACTERS}


def _choice(choice):
    if choice is None:
        return []
    if not isinstance(choice, dict) or set(choice) - {'missions'} or not isinstance(choice.get('missions', []), list):
        raise fl.FeatureError('bad_request')
    ids = choice.get('missions') or []
    if not all(isinstance(x, str) for x in ids):
        raise fl.FeatureError('bad_request')
    if any(x not in BY_ID for x in ids):
        raise fl.FeatureError('not_offered')
    return list(dict.fromkeys(ids))


def apply(b, choice):
    """Take out of the save the items each chosen mission (not done yet) still has to give or sell that its character
    owns: garments not worn, guns not carried (THE WAY OUT), and for a mission with 'marks' put its garments nobody holds
    any more back to unlock state 0 (A GARMENT MARKED GIVEN) -> (new bytes, log). A mission already done, or with
    nothing to take or lower, changes nothing."""
    ids = _choice(choice)
    if not ids:
        return b, []
    done = _done(b)
    if done is None:
        raise fl.FeatureError('progress_unknown')
    hold = _holdings(b)
    clothes = {w: set() for w in CHARACTERS}
    gunsout = {w: set() for w in CHARACTERS}
    kept = {}
    marks = []                                      # the missions not done whose garments' states are lowered after
    for mid in ids:
        m = BY_ID[mid]
        if any(r in done for r in m['done']):
            continue
        if m.get('marks'):
            marks.append(mid)
        for w in CHARACTERS:
            h = hold[w]
            if h is None:
                if FIX[mid][w]:
                    raise fl.FeatureError('items_layout')
                continue
            have, worn, carried = h
            for i in FIX[mid][w]:
                if m['kind'] == 'guns':
                    if i in carried:
                        (kept.setdefault((mid, w), []).append(i) if carried[i] else gunsout[w].add(i))
                elif i in have:
                    (kept.setdefault((mid, w), []).append(i) if i in worn else clothes[w].add(i))
    if not any(clothes.values()) and not any(gunsout.values()):
        out, log = _lower(b, marks, hold)
        return out, log + [_kept_log(mid, w, hs) for (mid, w), hs in kept.items()]
    s = fl.Save(b)
    t = s.text(money.SEC_INV)
    removed_g, removed_w = {}, {}
    if any(clothes.values()):
        t, removed_g = items.remove_garments(t, {w: v for w, v in clothes.items() if v})
    if any(gunsout.values()):
        t, res = items.remove_guns(t, {w: v for w, v in gunsout.items() if v})
        removed_w = {w: r['removed'] for w, r in res.items() if r['removed']}
        for w, r in res.items():
            for i in r['carried']:
                mid = next(x for x in ids if BY_ID[x]['kind'] == 'guns' and i in FIX[x][w])
                kept.setdefault((mid, w), []).append(i)
    s.set_text(money.SEC_INV, t)
    log = []
    for mid in ids:
        for w in CHARACTERS:
            mine = set(FIX[mid][w])
            gone = [h for h in removed_g.get(w, []) + removed_w.get(w, []) if h in mine]
            if gone:
                log.append({'what': 'completion', 'label': 'Stuck mission fix: %s (%s)' % (BY_ID[mid]['title'], items.NAME[w]),
                            'from': '', 'to': len(gone), 'character': w, 'mission': mid,
                            'items': sorted(_name(h) for h in gone)})
    out, low = _lower(s.build(), marks, hold)
    log += low + [_kept_log(mid, w, hs) for (mid, w), hs in kept.items()]
    return out, log


def _lower(b, mids, hold):
    """The garments of the missions mids nobody holds a row of, marked handed out, back to unlock state 0 (A GARMENT
    MARKED GIVEN) -> (new bytes, log). Nothing when a character's inventory can't be read (it can't be told who holds
    what) or the unlock lists aren't laid out as expected."""
    if not mids or any(hold[w] is None for w in CHARACTERS):
        return b, []
    ids = {i for mid in mids for w in CHARACTERS for i in FIX[mid][w]}
    out, lowered = weaponunlocks.lower_garments(b, ids)
    log = []
    for mid in mids:
        for w in CHARACTERS:
            mine = [h for h in FIX[mid][w] if h in lowered]
            if mine:
                log.append({'what': 'completion', 'label': 'Stuck mission fix: %s (%s), marked not given yet' % (BY_ID[mid]['title'], items.NAME[w]),
                            'from': '', 'to': len(mine), 'character': w, 'mission': mid, 'marked': True,
                            'items': sorted(_name(h) for h in mine),
                            'states': {'%08x' % h: list(lowered[h]) for h in mine}})
    return out, log


def _kept_log(mid, w, hs):
    what = 'carried' if BY_ID[mid]['kind'] == 'guns' else 'worn'
    return {'what': 'completion', 'label': 'Stuck mission fix: %s (%s), kept: %s' % (BY_ID[mid]['title'], items.NAME[w], what),
            'from': '', 'to': 0, 'character': w, 'mission': mid, 'kept': what, 'items': sorted(_name(h) for h in hs)}
