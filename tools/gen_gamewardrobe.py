# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Adds the wardrobe pieces Save Garage takes from the game's own outfit data: ready-made saved outfits (outfitdata
OUTFITS rows, src 'game') and wardrobe items (itemcatalog ITEMS rows, tag 'gamedata', with the TAGS entry).

    python3 -I tools/gen_gamewardrobe.py <peds dir> [--missions <dir>] [--check]

<peds dir> holds what SixNG (GPL-3.0) reads from the owner's copy of the game (pack wardrobe resources of the two
player characters, player_story000_00 = Lucia, fr1, and player_story000_01 = Jason, mr1); it stays on the development
machine and only the values below come out of it:
  lucia_variations.json, jason_variations.json  `sixng ped-variations <resource>`: the game's wardrobe outfits, each
                 an id and its items, every item with the state (StateName) the game wears it in;
  player_story000_0N.look.json                    `sixng ped-look`: the same outfits as a ped look, each part with its
                 slot and the layer it is drawn on;
  player_story000_0N/parts.json                   `sixng ped-parts`: every part, its kind (clothing, accessory, hair,
                 body) and the outfits it is in.
--missions <dir>  lucia_look_missions.tsv and jason_look_missions.tsv: per game look the mission it is worn in, found
                 in the game's script and scene data (STORY OUTFITS below); without them the looks are named by chapter
                 and garments only. tools/story_missions holds the ones 1.53.0 was built from (columns outfit_id, look_index,
                 mission_title, mission_id, chapter: a number, 'side' or empty, grade: confirmed, likely or unknown),
                 from the 6 Dec 2026 research: a look is 'confirmed' where the look's outfit type hash dresses Lucia or
                 Jason in that mission's anim scenes or script layouts (the outfit ids appear nowhere in mission data),
                 'likely' where its garments overlap a named outfit by 0.5 or more; titles without the research's notes
                 in brackets, none for the default look worn across many missions
--check  build and compare with engine/outfitdata.py and engine/itemcatalog.py; exit 1 when they differ (nothing written)

Run it again after any regeneration of outfitdata.py or itemcatalog.py: it takes out its own rows (src 'game', tag
'gamedata') and puts them back from OUTFITS and ITEMS below, and rewrites its paragraph of each module's docstring.

WHAT A GAME OUTFIT GIVES (the checks)
  The outfit is looked up by its id in the character's wardrobe variations (the game's wardrobe definition, the record a
  saved outfit copies: Lucia's PS5-tested Mall Rats is variation 487d0965's kits, state for state, less a hair colour
  item). Its kits are the variation's garments in its order, each with the variation's state: an item whose part is
  clothing or an accessory (parts.json), and not hair, a hair colour, body hair, nails or a body part (BODY_SLOTS, and
  every item on the appearance layer c31870ed). Each must also be in the ped look of the same outfit. The other items
  (hair, its colour, the body) are left out, as in every bundled outfit's record but those that carry the hair.

STORY OUTFITS (1.53.0, story_rows)
  Every one of the 504 looks of the two characters' ped looks (272 Lucia, 232 Jason) is read the same way as OUTFITS:
  the kits of its wardrobe variation, garments only, each in the variation's state. A look becomes a ready-made outfit
  (src 'game', story True) when it is a whole player outfit: it has a lower-body piece (a bottom or a full-body one),
  and for Lucia a top as well (Jason's shirtless looks count). Left out: looks with no garments or only a towel, a
  watch or a dressing (cutscene partials), a look whose garments and states are another look's or a bundled outfit's
  (duplicates), and a look whose garments less the jewellery, watches, earphones and glasses are another look's of
  the same group, or of any look kept when it has no mission of its own (near-duplicates: the first in the game's
  order stays). 1.57.0: leg armour (armorleg*) counts as the lower-body piece, so Jason's American football look 229
  (938433be: a sports T-shirt over the football leg armour 942d1041) is a whole outfit; and a near-duplicate stays
  when it holds a necklace that no other look or bundled outfit has (a bracelet, ring or watch more still makes a
  near-duplicate), so Lucia's look 141 (07641f89: Evelyn's riviere necklace b1466056, with the chain bracelet 72f8d078
  and the ring 1b87bd57, all worn in no other look) is offered. A garment equip.HIDES lists for that
  character (it hid whole saved outfits on a PS5) is taken out, with a note.
  Name: the mission the look is worn in (--missions: grade confirmed or likely), else the named bundled outfit whose
  garments it shares at MATCH or more (the plan's garment match), as "<Mission> 01", "<Mission> 02" when a mission
  has several looks and the title alone when it has one; else "Chapter N look 01: <two main pieces>" ("Story look 01"
  without a chapter). Its label (WardrobeName) is the mission's text key when the game shows it (gamelabels.OWNER_LABELS
  or outfitdata.SHOWN_LABELS), else the game's generic "Outfit" (cbe62f7c). 'group' is what the page groups them by
  (the mission, else the chapter), 'chapter' the chapter where known, 'descIds' the main pieces the page names in its
  own language. None of them is tested on a PS5: 'tested' stays off and the page calls them experimental.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import featurelib as fl  # noqa: E402
import gamelabels  # noqa: E402

OUTFITDATA = ROOT / 'engine' / 'outfitdata.py'
CATALOG = ROOT / 'engine' / 'itemcatalog.py'
MODEL = {'lucia': 'player_story000_00', 'jason': 'player_story000_01'}
VARIATIONS = {'lucia': 'lucia_variations.json', 'jason': 'jason_variations.json'}
APPEARANCE_LAYER = 'c31870ed'        # hair colour and look settings: never a garment
BODY_SLOTS = re.compile(r'^(hair|brows|lashes|eyes|head|teeth|beard|body .*|.*hair.*|fingernails.*|toenails.*|legacy.*)$')
BASE = '44e21c90'
MARK_OUTFITS = 'GAME OUTFITS:'
MARK_ITEMS = 'GAME DATA ITEMS:'

# ready-made outfits from the game's own wardrobe definition: (id, who, game outfit id, its index in the ped look, label,
# variant, slot, notes, tested). The label must be one the game shows (gamelabels.OWNER_LABELS or outfitdata.SHOWN_LABELS).
# tested: confirmed on a PS5 (listed under Saved Outfits and wearable).
OUTFITS = (
    # Lucia's bunny pyjamas: her outfit 217 (fe59f3f4), the T-shirt 0db60faf and shorts eb09bc87 with the socks, the
    # chain bracelet and the hoop earrings. Labelled as the four hidden builds were (Overnight Charges, the label of the
    # game's preset outfit captured with the Leonida mod menu); docs/outfit-notes.md says what is different. Tested on
    # the owner's PS5 (5 Dec 2026, the 1.50.0 build): listed as Overnight Charges and wearable.
    ('l-bunny-pyjamas-game', 'lucia', 'fe59f3f4', 217, 'e5de4b4d', 'bunny_pyjamas', 'e251a9c6',
     ['Built from the game’s own outfit, without the hair'], True),
    # Lucia's light blue crop top from Chapter 1 (1.52.0, presidentsdaughter: "this blue top she got from Andy in
    # chapter 1", unrecognised before): her outfits 6 (93b26265, with the light jeans 0e60a265) and 127 (f9f1502a, with
    # denim shorts), both with the prison ankle monitor 843b3916 of her house arrest. The top 936336fd and the jeans have
    # no item-database entry and the owner's PS5 dropped both as wardrobe items (garmentdrops.DROPPED), so they can only
    # be worn as the game's whole outfit, as the PS5-tested Day Release wears those jeans. Labelled Coming Home, as the
    # waitress look of Lucia's clothes at the start of the story is.
    # Tested on the owner's PS5 (6 Dec 2026, the 1.52.0 build): both listed under Saved Outfits and wearable.
    ('l-ch1-blue-crop-jeans-game', 'lucia', '93b26265', 6, '97628e9f', 'blue_crop_jeans', '9c0b9d3b',
     ['Built from the game’s own outfit, without the hair', 'Includes her ankle monitor'], True),
    ('l-ch1-blue-crop-shorts-game', 'lucia', 'f9f1502a', 127, '97628e9f', 'blue_crop_shorts', '9dc7a0b3',
     ['Built from the game’s own outfit, without the hair', 'Includes her ankle monitor'], True),
)


# wardrobe items from the game's outfits (tag 'gamedata'): (item, who, the game outfit id it is worn in). Its slot is the
# one every catalogue garment on the same layer has (LAYER_SLOT, from the game's looks and the catalogue: a layer is
# taken only when all its catalogue garments share one slot, ten at least); its name is outfitdata.NAMES's where known.
ITEMS = (
    # Police uniforms (1.50.0). Jason's Police outfit in the game's data (outfit 43, e9687b60) is the bundled "Police"
    # (j-fd375f91) kit for kit and state for state (checked below); its cap and duty shirt go in the Wardrobe. Its belt
    # 03b49e0f (layer db8e40fc) has no catalogue garment to give its slot, so it stays in the outfit only.
    ('c8d69f59', 'jason', 'e9687b60'),       # uniform cap (hatuniform mr1 002), also Officer XXX's
    ('24323a74', 'jason', 'e9687b60'),       # police duty shirt
    ('ac6b0b9b', 'jason', '59735d5e'),       # police cap of the game's sheriff looks (outfits 184, 185, 214)
    # Jason Blue Surgeon Gloves (1.51.0, .pedro22 on Discord, from Fresh Evidence): the blue disposable gloves
    # glovesdisposable_mr1_000 (colour tag blue), worn in two of his game outfits (a88c7397 and dea6e463, a zipped hoodie
    # with cargo trousers; the second adds a balaclava). In no save on the development machine; not tested on a PS5.
    ('8c8642bf', 'jason', 'a88c7397'),
)
# bundled outfits that are a game outfit kit for kit (a check: the generator stops when one isn't)
SAME = (('j-fd375f91', 'jason', 'e9687b60', 43),)
MIN_LAYER = 10
# a part slot whose layer has too few catalogue garments to give a slot (layer_slots): the wardrobe slot and page category
# of the catalogue's own garments of that kind. Gloves: the catalogue's two (51a1206f, d63d6549) sit at
# joaat('slotid_wardrobe_gloves') f5da1b9e, filed under bags, as equip.NAMED_SLOT puts the chemical gloves
PART_SLOT = {'gloves': ('f5da1b9e', 'bags')}


def load_peds(peds):
    peds = Path(peds)
    out = {}
    for who in MODEL:
        var = json.loads((peds / VARIATIONS[who]).read_text(encoding='utf-8'))
        (vs,) = var.values()
        look = json.loads((peds / (MODEL[who] + '.look.json')).read_text(encoding='utf-8'))['look']['outfits']
        parts = json.loads((peds / MODEL[who] / 'parts.json').read_text(encoding='utf-8'))['parts']
        kind = {}
        for p in parts:
            for v in p['variants']:
                kind.setdefault(v['item'], (p['kind'], p['slot']))
        out[who] = {'var': {v['id']: v for v in vs}, 'look': look, 'kind': kind}
    return out


def garments(data, who, oid, index):
    """The kits [[garment, state], ...] of a game outfit (module notes), checked against its ped look."""
    d = data[who]
    v = d['var'].get(oid)
    look = d['look'][index]
    if v is None or look['id'] != oid:
        raise SystemExit('%s outfit %s is not variation %s' % (who, index, oid))
    in_look = {p['item'] for p in look['parts']}
    kits = []
    for it in v['items']:
        k = d['kind'].get(it['item'])
        if it.get('layer') == APPEARANCE_LAYER or k is None or k[0] not in ('clothing', 'accessory') or BODY_SLOTS.match(k[1]):
            continue
        if it['item'] not in in_look:
            raise SystemExit('%s: %s is not in the ped look of %s' % (who, it['item'], oid))
        kits.append([it['item'], it.get('state') or BASE])
    if not kits:
        raise SystemExit('no garments in %s' % oid)
    return kits


# ---------------------------------------------------------------- STORY OUTFITS (module docstring)
STORY_SLOT = '563e915a'               # the first listed outfit slot: where outfits.py puts one first in an empty save
GENERIC = 'cbe62f7c'                  # the game's "Outfit", the label of an outfit a player saves
MATCH = 0.75                          # share of garments a look must have in common with a named bundled outfit
GRADES = ('confirmed', 'likely')      # the --missions grades a mission name is taken from
BASE_BRA = '49400ca6'                 # Lucia's balcony bra under every look: left out of the garment match
TORSO = {'top', 'full', 'outer', 'bodicebustier', 'bodicecorset'}
LOWER = {'bottom', 'full'}
LOWER_ARMOUR = re.compile(r'^armorleg.*$')     # 1.57.0: leg armour is a look's lower-body piece (Jason's football look)
NECKLACE = 'neck'                              # 1.57.0: a near-duplicate with a necklace of its own stays (Lucia's look 141)
TYPE_WORDS = {'armorlegfootball': 'American football leg armour'}     # 1.57.0: a type no word table has (Jason's look 229)
ACCESSORY = re.compile(r'^(bracelet|piercing|neck|watch|rings.*|headphones.*|shades.*|specs.*)$')
ARMOUR = re.compile(r'^armor.*$')
NOTE_BASE = 'Built from the game’s own outfit, without the hair'
NOTE_MONITOR = {'lucia': 'Includes her ankle monitor', 'jason': 'Includes his ankle monitor'}
NOTE_HIDES = 'Without a piece that hid saved outfits on a PS5'
NOTE_STORY = 'Holds story items: adding them before their mission may clash'
NOTE_WATCH = 'Holds a luxury watch: owning it first may stop a hideout watch counting as picked up'
NOTE_ARMOUR = 'Includes mission armour'
NOTE_SHIRTLESS = 'Shirtless'


def read_missions(d):
    """{(who, game outfit id): {'mission', 'missionId', 'chapter', 'grade', 'label'}} from the --missions files (tab
    separated, a header row; columns outfit_id, label_hash, mission_title, mission_id, chapter, grade); {} without."""
    out = {}
    if not d:
        return out
    if not Path(d).is_dir():
        raise SystemExit('no missions folder %s' % d)
    for who in MODEL:
        f = Path(d) / ('%s_look_missions.tsv' % who)
        if not f.exists():
            continue
        lines = [x for x in f.read_text(encoding='utf-8').splitlines() if x.strip()]
        head = [h.strip().lower() for h in lines[0].split('\t')]
        for line in lines[1:]:
            r = dict(zip(head, (v.strip() for v in line.split('\t'))))
            oid = (r.get('outfit_id') or '').lower().replace('0x', '')
            if not re.fullmatch(r'[0-9a-f]{8}', oid):
                continue
            ch = re.search(r'\d+', r.get('chapter') or '')
            side = (r.get('chapter') or '').strip().lower() == 'side'
            lab = (r.get('label_hash') or '').lower().replace('0x', '')
            out[(who, oid)] = {'mission': r.get('mission_title') or None, 'missionId': r.get('mission_id') or None,
                               'chapter': int(ch.group()) if ch else 'side' if side else None, 'grade': (r.get('grade') or '').lower(),
                               'label': lab if re.fullmatch(r'[0-9a-f]{8}', lab) else None}
    return out


def _look_kits(data, who, look):
    """A look's kits as garments() reads them, or None when they can't be (no variation, a piece not in the look, no
    garments)."""
    d = data[who]
    v = d['var'].get(look['id'])
    if v is None:
        return None
    in_look = {p['item'] for p in look['parts']}
    kits = []
    for it in v['items']:
        k = d['kind'].get(it['item'])
        if it.get('layer') == APPEARANCE_LAYER or k is None or k[0] not in ('clothing', 'accessory') or BODY_SLOTS.match(k[1]):
            continue
        if it['item'] not in in_look:
            return None
        kits.append([it['item'], it.get('state') or BASE])
    return kits or None


def _words(g, look):
    """A garment's readable English name without the colour in brackets (garmentnames: display only), else the words
    for the type of the drawable the look draws it with (itemcatalog.TYPES, outfitdata.TYPES), else its kind."""
    import garmentnames
    import itemcatalog
    import outfitdata
    p = garmentnames.parts(int(g, 16))
    if p and p[4] not in ('kind',) and p[0]:
        return re.sub(r'\s*\([^)]*\)\s*$', '', p[0])
    dr = next((x.get('drawable') or '' for x in look['parts'] if x['item'] == g), '')
    m = re.search(r'(?:^|_)([a-z]+)_(?:fr1|mr1)_', dr)
    t = m.group(1) if m else ''
    w = itemcatalog.TYPES.get(t) or outfitdata.TYPES.get(t) or TYPE_WORDS.get(t)
    if not w and t:
        w = t.capitalize()
    return w or 'Costume piece'


def _label_ok(label, shown):
    return label and (int(label, 16) in gamelabels.OWNER_LABELS or label in shown)


def _label_name(label, shown):
    return gamelabels.OWNER_LABELS.get(int(label, 16)) or (shown.get(label) or (None,))[0]


def story_rows(data, outfits, shown, missions, skip):
    """Every whole player look of the game's that no bundled outfit or OUTFITS row is already: outfitdata rows (module
    docstring, STORY OUTFITS) and a count of what was left out and why, {who: {reason: n}}."""
    import equip
    import itemcatalog
    cat = {e['id']: e for e in itemcatalog.ITEMS}
    rows, left = [], {}
    for who in MODEL:
        d = data[who]
        named = [o for o in outfits if o['who'] == who and o['name'] and o['src'] != 'game']
        have = {frozenset(map(tuple, o['kits'])) for o in outfits if o['who'] == who}
        hides = {'%08x' % g for g in equip.HIDES.get(who, {})}
        cands, out = [], left.setdefault(who, {})
        for index, look in enumerate(d['look']):
            oid = look['id']
            if (who, oid) in skip:
                out['an OUTFITS row'] = out.get('an OUTFITS row', 0) + 1
                continue
            kits = _look_kits(data, who, look)
            if not kits:
                out['no garments'] = out.get('no garments', 0) + 1
                continue
            slots = {d['kind'][g][1] for g, _ in kits}
            if not (slots & LOWER or any(LOWER_ARMOUR.match(x) for x in slots)) or (who == 'lucia' and not slots & TORSO):
                out['not a whole outfit'] = out.get('not a whole outfit', 0) + 1
                continue
            notes = [NOTE_BASE]
            if any(g in hides for g, _ in kits):
                kits = [k for k in kits if k[0] not in hides]
                notes.append(NOTE_HIDES)
            key = frozenset(map(tuple, kits))
            if key in have:
                out['a duplicate'] = out.get('a duplicate', 0) + 1
                continue
            have.add(key)
            slot_of = {g: d['kind'][g][1] for g, _ in kits}
            if 'ankletsprison' in slot_of.values():
                notes.append(NOTE_MONITOR[who])
            if any(ARMOUR.match(x) for x in slot_of.values()):
                notes.append(NOTE_ARMOUR)
            if not slots & TORSO:
                notes.append(NOTE_SHIRTLESS)
            tags = {t for g, _ in kits for t in (cat.get(g, {}).get('tg') or ())}
            if 'story' in tags:
                notes.append(NOTE_STORY)
            if 'watch' in tags:
                notes.append(NOTE_WATCH)
            m = missions.get((who, oid)) or {}
            mission, label, grade = None, None, None
            if m.get('mission') and m.get('grade') in GRADES:
                mission, grade = m['mission'], m['grade']
                by_title = next(('%08x' % h for h, t in gamelabels.OWNER_LABELS.items() if t == mission),
                                next((h for h, (t, _) in shown.items() if t == mission), None))
                for lab in (m.get('label'), '%08x' % fl.joaat(m['missionId']) if m.get('missionId') else None, by_title):
                    if _label_ok(lab, shown):
                        label = lab
                        break
            if mission is None and not m:               # no row in the missions table: the plan's garment match with a named bundled outfit
                gs = {g for g, _ in kits} - {BASE_BRA}
                best = max(((len(gs & b) / len(gs | b), o) for o in named
                            for b in [{g for g, _ in o['kits']} - {BASE_BRA}]), key=lambda x: x[0], default=(0, None))
                if best[0] >= MATCH:
                    mission, grade, label = best[1]['name'], 'garments', best[1]['label']
            chapter = m.get('chapter')
            torso = next((g for want in ('outer', 'full', 'top', 'bodicebustier', 'bodicecorset') for g, _ in kits
                          if slot_of[g] == want), None)
            second = next((g for want in (('feet',) if slot_of.get(torso) == 'full' else ('bottom', 'armorlegfootball', 'feet'))
                           for g, _ in kits if slot_of[g] == want), None)
            desc = [g for g in (torso, second) if g]
            words = [_words(g, look) for g in desc]
            core = frozenset(g for g, _ in kits if not ACCESSORY.match(slot_of[g]))
            group = mission or ('Chapter %d' % chapter if isinstance(chapter, int) else 'Side missions' if chapter == 'side' else 'Story looks')
            cands.append({'who': who, 'oid': oid, 'index': index, 'kits': kits, 'notes': notes, 'mission': mission,
                          'grade': grade or (m.get('grade') or None), 'label': label if _label_ok(label, shown) else GENERIC,
                          'chapter': chapter, 'group': group, 'desc': desc, 'words': words, 'core': core})
        worn = {}                                        # garment -> how many looks and bundled outfits wear it
        for kits in [c['kits'] for c in cands] + [o['kits'] for o in outfits if o['who'] == who]:
            for g in {g for g, _ in kits}:
                worn[g] = worn.get(g, 0) + 1
        seen, cores = set(), set()
        for c in cands:                                  # near-duplicates: the first of a group stays, and one with no
            k = (c['group'], c['core'])                  # mission of its own goes when any look kept has its garments
            own = any(worn[g] == 1 and d['kind'][g][1] == NECKLACE for g, _ in c['kits'])        # a necklace of its own
            if (k in seen or (not c['mission'] and c['core'] in cores)) and not own:
                out['a near-duplicate'] = out.get('a near-duplicate', 0) + 1
                c['drop'] = True
                continue
            seen.add(k)
            cores.add(c['core'])
        cands = [c for c in cands if not c.get('drop')]
        count = {}
        for c in cands:
            count[c['group']] = count.get(c['group'], 0) + 1
        nth = {}
        for c in cands:
            n = nth[c['group']] = nth.get(c['group'], 0) + 1
            if c['mission']:
                title = c['mission'] + (' %02d' % n if count[c['group']] > 1 else '')
            else:
                title = '%s look %02d: %s' % (c['group'] if isinstance(c['chapter'], int) else 'Story', n, ', '.join(c['words']))
            row = {'id': '%s-look-%s' % (who[0], c['oid']), 'who': who, 'slot': STORY_SLOT, 'label': c['label'],
                   'name': _label_name(c['label'], shown) if c['label'] != GENERIC else None, 'flag': 0, 'src': 'game',
                   'story': True, 'gameOutfit': c['oid'], 'look': c['index'], 'title': title, 'number': n,
                   'group': c['group'], 'mission': c['mission'], 'chapter': c['chapter'], 'grade': c['grade'],
                   'descIds': c['desc'], 'descWords': c['words'], 'notes': c['notes'], 'kits': c['kits']}
            rows.append(row)
        out['outfits'] = len(cands)
        out['looks'] = len(d['look'])
    # in the page's order: per character, the chapters in turn (unknown last), each group in the game's look order
    first = {}
    for r in rows:
        first.setdefault((r['who'], r['group']), r['look'])
    rows.sort(key=lambda r: (list(MODEL).index(r['who']), r['chapter'] if isinstance(r['chapter'], int) else 99 if r['chapter'] else 100,
                             first[(r['who'], r['group'])], r['look']))
    return rows, left


def outfit_rows(data, shown, missions=None):
    rows = []
    for oid_, who, game_id, index, label, variant, slot, notes, tested in OUTFITS:
        name = gamelabels.OWNER_LABELS.get(int(label, 16)) or (shown.get(label) or (None,))[0]
        if not name:
            raise SystemExit('label %s is not one the game shows' % label)
        row = {'id': oid_, 'who': who, 'slot': slot, 'label': label, 'name': name, 'variant': variant, 'flag': 0, 'src': 'game',
               'gameOutfit': game_id}
        if tested:
            row['tested'] = True
        if notes:
            row['notes'] = list(notes)
        row['kits'] = garments(data, who, game_id, index)
        m = (missions or {}).get((who, game_id)) or {}
        known = m.get('mission') and m.get('grade') in GRADES   # where the page's Story outfits list it: its mission
        row['group'], row['chapter'] = (m['mission'], m.get('chapter')) if known else (name, None)
        rows.append(row)
    return rows


def layer_slots(data, catalog):
    """{layer: (slot, cat, examples)} for the layers whose catalogue garments all sit at one slot (MIN_LAYER at least)."""
    seen = {}
    for who in MODEL:
        for o in data[who]['look']:
            for p in o['parts']:
                e = catalog.get(p['item'])
                if e and e['l'] == 4 and p.get('layer'):
                    seen.setdefault(p['layer'], {}).setdefault((e['s'], e['cat']), set()).add(p['item'])
    out = {}
    for layer, by in seen.items():
        if len({s for s, _ in by}) == 1:
            (s, cat), ids = max(by.items(), key=lambda kv: len(kv[1]))
            n = sum(len(v) for v in by.values())
            if n >= MIN_LAYER:
                out[layer] = (s, cat, n)
    return out


def item_rows(data, catalog, names):
    slots = layer_slots(data, catalog)
    rows = []
    for item, who, oid in ITEMS:
        d = data[who]
        v = d['var'].get(oid)
        if v is None or item not in {i['item'] for i in v['items']}:
            raise SystemExit('%s is not in %s outfit %s' % (item, who, oid))
        layer = next(i.get('layer') for i in v['items'] if i['item'] == item)
        k = d['kind'].get(item)
        if k is None or k[0] not in ('clothing', 'accessory') or BODY_SLOTS.match(k[1]):
            raise SystemExit('%s is not a garment' % item)
        if layer in slots:
            s, cat, n = slots[layer]
        elif k[1] in PART_SLOT and any(e['s'] == PART_SLOT[k[1]][0] and e['l'] == 4 for e in catalog.values()):
            s, cat = PART_SLOT[k[1]]
        else:
            raise SystemExit('no slot known for layer %s (%s)' % (layer, item))
        if item in catalog and 'gamedata' not in catalog[item]['tg']:
            raise SystemExit('%s is in the catalogue already' % item)
        e = {'id': item, 'k': 'clothing', 'l': 4, 'c': 'L' if who == 'lucia' else 'J', 's': s, 'cat': cat, 'tg': ['gamedata']}
        if names.get(item):
            if '%08x' % fl.joaat(names[item]) != item:
                raise SystemExit('name of %s fails joaat' % item)
            e['n'] = names[item]
        rows.append(e)
    return rows


def check_same(data, outfits):
    by = {o['id']: o for o in outfits}
    for oid, who, game_id, index in SAME:
        if by[oid]['kits'] != garments(data, who, game_id, index):
            raise SystemExit('%s is not the game outfit %s' % (oid, game_id))


def build_catalog(text, rows):
    lines = text.split('\n')
    keep, story = [], {}
    for x in lines:
        if x.startswith('    {"id":') and x.endswith('},'):
            e = json.loads(x[4:-1])
            if 'gamedata' in e['tg']:
                if 'sn' in e:                           # tools/gen_storyitems.py's tag and note, kept (it runs after this)
                    story[e['id']] = e['sn']
                continue
        keep.append(x)
    lines = paragraph(keep, MARK_ITEMS, [
        MARK_ITEMS + ' %d garments worn in the game\'s own outfits (tag gamedata, 1.50.0, tools/gen_gamewardrobe.py): ' % len(rows)
        + ', '.join(r['id'] for r in rows) + '.',
        '  Their slot is the one every catalogue garment on the same layer of the game\'s looks has (gloves: the catalogue\'s',
        '  gloves slot, PART_SLOT). No game-written save holds them as wardrobe items, so the game may drop them; not tested',
        '  on a PS5.'], before='STORY GARMENTS:')
    tags = next(i for i, x in enumerate(lines) if x.startswith('TAGS = '))
    t = json.loads(lines[tags][len('TAGS = '):])
    t['gamedata'] = 'from the game\'s own outfits, never seen as a wardrobe item in a save: the game may drop it'
    lines[tags] = 'TAGS = ' + lit(t)
    start = lines.index('ITEMS = (')
    end = lines.index(')', start)
    body = lines[start + 1:end]
    for r in rows:                                      # into the clothing block, in id order
        if r['id'] in story:
            r = {**r, 'tg': r['tg'] + ['story'], 'sn': story[r['id']]}
        cl = [i for i, x in enumerate(body) if x.startswith('    {"id":"') and '"k":"clothing"' in x]
        pos = next((i for i in cl if body[i][11:19] > r['id']), cl[-1] + 1)
        body.insert(pos, '    ' + lit(r) + ',')
    return '\n'.join(lines[:start + 1] + body + lines[end:])


def lit(x):
    # JSON, but a Python literal: the one boolean a row has ('tested') written as the other rows have it
    # (and the story rows' None and True), outside the strings
    t = json.dumps(x, ensure_ascii=False, separators=(',', ':'))
    return re.sub(r'(?<=[:\[,])(true|false|null)(?=[,\]}])', lambda m: {'true': 'True', 'false': 'False', 'null': 'None'}[m.group(1)], t)


def paragraph(lines, mark, para, before=None):
    """lines with the paragraph that starts with mark replaced by para, at the end of the docstring, or before the
    paragraph that starts with `before` (another generator's, which puts its own last)."""
    out, skip = [], False
    for line in lines:
        if line.startswith(mark):
            skip = True
            continue
        if skip:
            if line.startswith('  '):
                continue
            skip = False
        out.append(line)
    end = out.index('"""', 1)
    if before:
        end = next((i for i, x in enumerate(out[:end]) if x.startswith(before)), end)
    return out[:end] + para + out[end:]


MARK_STORY = 'STORY OUTFITS:'


def build_outfitdata(text, rows, story=(), left=None):
    lines = [x for x in text.split('\n') if not (x.startswith('    {') and '"src":"game"' in x)]
    lines = paragraph(lines, MARK_STORY, [])
    lines = paragraph(lines, MARK_OUTFITS, [
        MARK_OUTFITS + ' %d outfit%s built from the game\'s own wardrobe definition by tools/gen_gamewardrobe.py (src' % (
            len(rows), '' if len(rows) == 1 else 's'),
        '  \'game\', 1.50.0): the garments of one of the character\'s outfits in the game\'s data, each in the state the game',
        '  gives it, with \'gameOutfit\' its id there; hair and body items left out. Tested on a PS5 (listed and wearable): '
        + (', '.join('%s: %s' % (r['who'], r['id']) for r in rows if r.get('tested')) or 'none') + '; not tested yet: '
        + (', '.join('%s: %s' % (r['who'], r['id']) for r in rows if not r.get('tested')) or 'none') + '.'])
    if story:
        per = {w: [r for r in story if r['who'] == w] for w in MODEL}
        why = '; '.join('%s: %d looks, %d outfits (left out: %s)' % (
            w, (left or {}).get(w, {}).get('looks', 0), len(per[w]),
            ', '.join('%d %s' % (n, k) for k, n in sorted((left or {}).get(w, {}).items()) if k not in ('looks', 'outfits')) or 'none')
            for w in MODEL)
        lines = paragraph(lines, MARK_STORY, [
            MARK_STORY + ' %d ready-made outfits built from the game\'s own looks by tools/gen_gamewardrobe.py (src \'game\',' % len(story),
            '  story True, 1.53.0): its STORY OUTFITS rules; %s. Named after a mission for %d of them (%d from the' % (
                why, sum(1 for r in story if r['mission']), sum(1 for r in story if r['grade'] in GRADES)),
            '  game\'s script and scene data, the rest by garments), the others by chapter and garments. Not tested on a PS5.'])
    start = lines.index('OUTFITS = (')
    end = lines.index(')', start)
    lines[end:end] = ['    ' + lit(r) + ',' for r in list(rows) + list(story)]
    return '\n'.join(lines)


def main(argv):
    argv = list(argv)
    mdir = None
    if '--missions' in argv:
        i = argv.index('--missions')
        mdir = argv[i + 1]
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        raise SystemExit(__doc__)
    data = load_peds(args[0])
    missions = read_missions(mdir)
    import itemcatalog
    import outfitdata
    old_o, old_c = OUTFITDATA.read_text(encoding='utf-8'), CATALOG.read_text(encoding='utf-8')
    check_same(data, outfitdata.OUTFITS)
    rows = outfit_rows(data, outfitdata.SHOWN_LABELS, missions)
    bundled = [o for o in outfitdata.OUTFITS if o['src'] != 'game'] + rows
    story, left = story_rows(data, bundled, outfitdata.SHOWN_LABELS, missions, {(r['who'], r['gameOutfit']) for r in rows})
    new_o = build_outfitdata(old_o, rows, story, left)
    items = item_rows(data, {e['id']: e for e in itemcatalog.ITEMS}, outfitdata.NAMES)
    new_c = build_catalog(old_c, items)
    if '--check' in argv:
        same = new_o == old_o and new_c == old_c
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUTFITDATA.write_text(new_o, encoding='utf-8')
    CATALOG.write_text(new_c, encoding='utf-8')
    for r in rows:
        print('%s %s: %s' % (r['who'], r['id'], ' '.join('%s/%s' % tuple(k) for k in r['kits'])))
    for e in items:
        print('item %s %s %s %s %s' % (e['id'], e['c'], e['s'], e['cat'], e.get('n', '')))
    for w, x in left.items():
        print('story %s: %s' % (w, ', '.join('%s %d' % kv for kv in sorted(x.items()))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
