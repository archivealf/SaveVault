# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garmentnames.py: a readable name for every wardrobe item and every bundled outfit piece, for the page
only (DISPLAY ONLY: nothing that checks or writes a save may read the table; engine/garments.py says so).

    python3 tools/gen_garmentnames.py --research <names research dir> [--parts <outfit parts tsv>] [--check]

--research  the directory of the name research (2026-12-04), laid out as:
              a2/names.json  hash -> {name, source 'joaat', confidence}: internal names, each checked here again
                             (joaat(name) == hash), among them the right name of the nail polish f3452faa
              a3/names.json  hash -> {name, confidence, ...}: readable names, or fallback labels such as
                             "Soldier costume piece", for the costume pieces of the bundled outfits
              a1/names.json, a4/names.json  hash -> {name, confidence, ...}: shop names (the game's text dump, a
                             public shop list); only entries of 'medium' confidence or more are used, and a4's colour
                             words are dropped (its colour order is a guess): the colour number is the internal name's
              a5/tokens.json garment type token -> English words ("tshirtcrewneck" -> "Crewneck T-shirt")
--parts     (1.52.0) the story outfit parts table derived from the game's own files (gamefiles/derived/
              clothing_story_outfit_parts.tsv: item_id and the drawable, the garment model it wears), for the 'model'
              names below; without it only the internal names give an item's model
--check     build and compare with engine/garmentnames.py; exit 1 when they differ (nothing written)

THE ORDER (the first source with a name wins)
  1. game     the item catalogue's game text (itemcatalog 't'), as the game shows it; then the game's own name from its
              item database (engine/gamenames.py, tools/gen_gamenames.py: "Pajama T-Shirt (Cream Bunny Print)"), with
              the internal name's numbers; then Save Garage's table of the game's item names (itemnames.ITEM_LABELS,
              "Bathrobe"). A tested label (2) that starts with the game's name adds its note to the game's colour
              (1.52.0: "Old Person Mask (Weathered Red, old man)"), since the game gives two masks one text
  1b. model   (1.52.0) an item the game's item database doesn't hold (a costume piece) whose garment model (the type,
              body and model number of its internal name, or of its drawable in --parts) is the model of shop items
              that all share one game name: that name ("Tactical Cargos"), with the internal name's numbers. Only
              where every named item of the model has the same name, so a graphic T-shirt's model, shared by dozens of
              prints, names nothing (nor does a model whose only name is a print's, "... Graphic Top")
  2. tested   a garments.EVIDENCE label, unless it is a 'candidate' (seen on a PS5, or proven twice)
  3. shop     a shop name of medium confidence or more, with the internal name's colour number
  4. name     the internal name the app already holds, made readable: the catalogue's 'n', outfitdata.NAMES,
              equip.EXTRA_NAMES, garmentdata.FOUND ("Crewneck T-shirt", style 35, colour 24). A costume piece
              whose internal name comes from outfitdata.NAMES alone keeps a3's costume label as its words when they
              differ, the internal name's numbers after it ("Racer jacket (Blacked-out biker costume)", style 0,
              colour 2, variant 1; src costume): the internal name stays secondary (garments.py keeps it for search)
  5. costume  the costume-piece label of a3
  6. search   a2's joaat-checked internal name, made readable the same way
  7. described (1.52.0) Save Garage's own description of an item the game names nowhere (DESCRIBED)
  7b. drawn   (1.52.0) a garment of Lucia's or Jason's own outfits in the game's data (--parts) with no name above: the
              words for its garment model's type and the model's number ("Jeans", style 34), where those words are
              translated in every page language already (the others stay unnamed until they are)
  8. kind     the word for the item's kind ("Makeup", "Tattoo", "Costume piece")
A name is checked against its hash (joaat) before it is used; one that fails is skipped and printed.
COLOURWAYS (1.52.0): an item whose name label has no text in the game but whose colour label has (gamenames.COLOURWAYS,
  "Black Satin") gets that colour in brackets after the words from 2 to 7 ("Dress trousers (Black Satin)"), src 'colour'.
"""
import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import equip  # noqa: E402
import featurelib as fl  # noqa: E402
import gamenames as GA  # noqa: E402
import garmentdata as G  # noqa: E402
import garments  # noqa: E402
import itemcatalog as IC  # noqa: E402
import itemnames  # noqa: E402
import outfitdata as D  # noqa: E402

OUT = ROOT / 'engine' / 'garmentnames.py'
GEAR = ('weapon', 'weapon_kit', 'attachment', 'camo', 'finish')
KEEP = ('medium', 'high', 'confirmed')                 # shop names: the confidence words kept
# garment_s01_<type>_<body>_<model>[_<fit>]_<colour>[_<variant>]; the s01 is missing on some costume pieces
GARMENT = re.compile(r'^garment_(?:s01_)?([a-z]+)_([mf]r1)_([0-9]{3})(?:_([a-z]+))?(?:_([0-9]{3}))?(?:_([0-9]{3}))?$')
GROOM = re.compile(r'^groom_s01_([a-z]+)_([mf]r1)_([0-9]{3})(?:_([a-z]+))?(?:_l[0-9]{2})?_([0-9]{3})$')
TATTOO = re.compile(r'^cosmetic_s01_(?:tattoo_)?([a-z0-9_]+?)_([0-9]{3})_([0-9]{3})(?:_[0-9]{2})?$')
PHONE = re.compile(r'^phone_mod_(case|tint|ringtone|wallpaper)_([a-z0-9_]+)$')

# words for the type tokens a5/tokens.json doesn't have (nails, grillz, the costume-only types, hair)
EXTRA_WORDS = {
    'fingernailsnatural': 'Fingernails', 'toenailsnatural': 'Toenails', 'teethaccsgrills': 'Grillz',
    'lingeriebodysuit': 'Lingerie bodysuit', 'ankletschain': 'Chain anklet', 'apronwaist': 'Waist apron',
    'beltattachmentpolice': 'Police duty belt', 'beltattachmentmilitary': 'Military belt', 'jacketracer': 'Racer jacket',
    'fullbodysport': 'Sports bodysuit', 'tagname': 'Name tag', 'costumeanimal': 'Animal costume',
    'haircaesar': 'Caesar cut', 'hairbuzzcut': 'Buzz cut', 'hairbob': 'Bob', 'hairflow': 'Flow', 'hairlob': 'Lob',
    'hairdutchbraid': 'Dutch braids', 'chesthairfull': 'Full chest hair',
    # 1.53.0: the story outfits' pieces (the game's own looks) whose type a5 has no words for
    'medicaldressing': 'Medical dressing', 'gilethivis': 'Hi-vis vest', 'undiestanga': 'Tanga briefs', 'gloveswork': 'Work gloves',
    'tshirtoffshoulder': 'Off-shoulder T-shirt', 'camerahelmet': 'Helmet camera', 'armorlegswat': 'SWAT leg pads',
    'pantsscrubs': 'Scrub trousers', 'bootschelsea': 'Chelsea boots', 'necklacemulti': 'Layered necklace',
    'tshirtscoop': 'Scoop-neck T-shirt', 'helmetsafety': 'Safety helmet', 'basetopscrew': 'Crew-neck base layer top',
    'brafullcup': 'Full-cup bra', 'tshirtvneck': 'V-neck T-shirt', 'dresshospital': 'Hospital gown', 'undiesbriefs': 'Briefs',
    'piercingsdangle': 'Dangle earrings', 'shortsports': 'Sports shorts', 'shoesneakers': 'Sneakers',
    'basetoptights': 'Tights top', 'necklacebeaded': 'Beaded necklace', 'basebottomsports': 'Sports base layer bottoms',
    'brabustier': 'Bustier bra', 'watchsports': 'Sports watch',
    # the costume pieces named in 1.49.0 (outfitdata.NAMES), in the words of their costume labels
    'shoesnovelty': 'Novelty shoes', 'armortorsoswat': 'SWAT vest', 'armorarmswat': 'SWAT arm pads', 'watchsmart': 'Smartwatch',
    'glovestactical': 'Tactical gloves', 'beltattachmentharness': 'Harness', 'hatuniform': 'Uniform cap',
}
FIT = {'short': 'short', 'medium': 'medium', 'long': 'long', 'straight': 'straight', 'wavy': 'wavy', 'braided': 'braided'}
SIDE = {'lt': 'left', 'rt': 'right', 'lwr': 'lower', 'upr': 'upper', 'ctr': 'centre', 'bck': 'back', 'se': 'special edition'}
PHONE_WORDS = {'case': 'Phone case', 'tint': 'Phone colour', 'ringtone': 'Ringtone', 'wallpaper': 'Wallpaper'}
# 1.52.0: items the game has no name for at all (in the item database with no link to a text label, no internal name, no
# award text): Save Garage's own plain description, numbered where several would read alike (src 'described')
DESCRIBED = {
    '1b3fcbdd': 'Makeup look 1 (no name in the game)', '5549e0bc': 'Makeup look 2 (no name in the game)',
    '8d8ecee5': 'Makeup look 3 (no name in the game)', '9f50f269': 'Makeup look 4 (no name in the game)',
    '176b1b7d': 'Award phone wallpaper (no name in the game)', 'ac16f4d6': 'Award phone wallpaper (no name in the game)',
    'e78d82f5': 'Underwear piece (no name in the game)',
    # 1.52.0: Lucia's Chapter 1 look (her outfits 6 and 127 in the game's data, the bundled l-ch1-blue-crop-*-game)
    '936336fd': 'Light blue crop top (Chapter 1 look)', '843b3916': 'Ankle monitor (Chapter 1 look)',
    'f92ec956': 'Denim shorts (Chapter 1 look)', 'c616dc84': 'Gray flip-flops (Chapter 1 look)',
}
KINDS = {'clothing': 'Garment', 'piercing': 'Piercing', 'hair': 'Hairstyle', 'makeup': 'Makeup', 'tattoo': 'Tattoo',
         'nail_polish': 'Nail polish', 'toenail_polish': 'Toenail polish', 'grillz': 'Grillz', 'phone_case': 'Phone case',
         'phone_ringtone': 'Ringtone', 'phone_tint': 'Phone colour', 'phone_wallpaper': 'Wallpaper', 'costume': 'Costume piece'}


def load(path, keep=None):
    """{hash: entry} of a names.json, hashes as 8 lower-case hex digits; with keep, only those confidence words."""
    if not path.exists():
        return {}
    out = {}
    for h, v in json.loads(path.read_text('utf-8')).items():
        v = {'name': v} if isinstance(v, str) else v
        conf = str(v.get('confidence', '')).split(':')[0].strip().lower()
        if v.get('name') and (keep is None or conf in keep):
            out[h.lower().replace('0x', '').zfill(8)] = v
    return out


def words_for(token, words):
    """The English words for a type token, else the catalogue's own type words, else the token."""
    if token in words:
        return words[token]
    for t in (IC.TYPES, D.TYPES, G.TYPES):
        if token in t:
            return t[token]
    return token.capitalize()


def pretty(name, words):
    """An internal name made readable: [words, style, colour, variant] (numbers as int or None), or None."""
    m = GARMENT.match(name or '')
    if m:
        t, _, model, fit, colour, variant = m.groups()
        w = words_for(t, words)
        if fit in FIT:
            w += ', ' + FIT[fit]
        elif fit:
            return None
        return [w, int(model), int(colour) if colour else None, int(variant) if variant else None]
    m = GROOM.match(name or '')
    if m:
        t, _, model, fit, _ = m.groups()
        w = words_for(t, words) + (', ' + FIT[fit] if fit in FIT else '')
        return [w, int(model), None, None]
    m = TATTOO.match(name or '')
    if m:
        body = [SIDE.get(x, x) for x in m.group(1).split('_') if x not in ('mr1', 'fr1')]
        return ['Tattoo: ' + ' '.join(body), int(m.group(2)), None, None]
    m = PHONE.match(name or '')
    if m:
        what, rest = m.groups()
        if rest in ('f_default', 'm_default'):
            return ['Default ' + PHONE_WORDS[what].lower() + (' (Lucia)' if rest[0] == 'f' else ' (Jason)'), None, None, None]
        if rest.isdigit():
            return [PHONE_WORDS[what] + ' ' + str(int(rest)), None, None, None]
    return None


DRAWABLE = re.compile(r'^(?:player_story000_0[0-9]_)?([a-z]+)_([mf]r1)_([0-9]{3})_')


def model_of(name):
    """(type, body, model number) of an internal name (garment_s01_...) or a drawable, or None."""
    m = GARMENT.match(name or '')
    if m:
        return m.group(1), m.group(2), m.group(3)
    m = DRAWABLE.match(name or '')
    return m.groups() if m else None


def read_parts(path, kinds=None):
    """{item hash: {(type, body, model)}} of the story outfit parts table, or {} without one; with kinds, only parts of
    those kinds (clothing, accessory)."""
    out = collections.defaultdict(set)
    if path:
        with open(path, encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f, delimiter='\t'):
                k = model_of(r['drawable (garment model)'])
                if k and re.fullmatch(r'[0-9a-f]{8}', r['item_id']) and (kinds is None or r['kind'] in kinds):
                    out[r['item_id']].add(k)
    return out


def translated_everywhere(words):
    """Words Save Garage's descriptive names already have in every page language (garmentnames_i18n.DESC), so a
    'drawn' name never shows untranslated."""
    import garmentnames_i18n
    return all(words in d for d in garmentnames_i18n.DESC.values())


def verified(h, name):
    return name and '%08x' % fl.joaat(name) == h


def build(research, parts_path=None):
    """{hash: [words, style, colour, variant, src]} and the skipped names."""
    tok = json.loads((research / 'a5' / 'tokens.json').read_text('utf-8'))
    words = {t: v['words'] for t, v in tok['tokens'].items()}
    words.update({k: v for k, v in EXTRA_WORDS.items() if k not in words})
    a2 = load(research / 'a2' / 'names.json', ('high',))
    a3 = load(research / 'a3' / 'names.json')
    shops = {**load(research / 'a4' / 'names.json', KEEP), **load(research / 'a1' / 'names.json', KEEP)}   # a1 (game text) wins
    cat = {e['id']: e for e in IC.ITEMS if e['k'] not in GEAR}
    pieces = {g for o in D.OUTFITS for g, _ in o['kits']}
    extra = {'%08x' % h: n for h, n in equip.EXTRA_NAMES.items()}
    drawn = read_parts(parts_path)
    worn = read_parts(parts_path, ('clothing', 'accessory'))
    # 1.52.0: every garment of Lucia's and Jason's own outfits in the game's data (--parts), so a story piece a save's
    # records hold is named even when no catalogue item or bundled outfit has it (presidentsdaughter: "her real clothes
    # ... unrecognized by Save Garage")
    ids = set(cat) | pieces | set(G.FOUND) | set(garments.EVIDENCE) | set(a3) | {
        h for h, ks in worn.items() if translated_everywhere(words_for(sorted(ks)[0][0], words))}
    skipped, out = [], {}
    # 1.52.0: the game's names of each garment model, from the items with a joaat-checked internal name and a game name
    internal_of = {}
    for h in set(cat) | pieces | set(a2) | set(D.NAMES) | set(extra) | set(G.FOUND):
        for n in ((cat.get(h) or {}).get('n'), D.NAMES.get(h), extra.get(h), (G.FOUND.get(h) or [None])[0], (a2.get(h) or {}).get('name')):
            if n and verified(h, n):
                internal_of[h] = n
                break
    by_model = collections.defaultdict(set)
    for h, n in internal_of.items():
        if h in GA.ITEMS and GARMENT.match(n):
            by_model[model_of(n)].add(GA.ITEMS[h][0])
    for k, names in by_model.items():
        if any('Graphic' in x for x in names):                 # a print's name: another print of the model isn't it
            by_model[k] = set()
    for h in sorted(ids):
        e = cat.get(h, {})
        known = [n for n in (e.get('n'), D.NAMES.get(h), extra.get(h), (G.FOUND.get(h) or [None])[0]) if n]
        for n in known:
            if not verified(h, n):
                skipped.append((h, n))
        known = [n for n in known if verified(h, n)]
        internal = next((p for p in (pretty(n, words) for n in known) if p), None)
        found = (a2.get(h) or {}).get('name')
        if found and not verified(h, found):
            skipped.append((h, found))
            found = None
        ev = garments.EVIDENCE.get(h, {})
        shop = shops.get(h)
        tested = ev.get('label') if ev.get('grade') != 'candidate' else None
        game = GA.ITEMS.get(h)
        listed = itemnames.ITEM_LABELS.get(int(h, 16))
        models = ({model_of(internal_of[h])} if h in internal_of and model_of(internal_of[h]) else set()) | drawn.get(h, set())
        model_names = set().union(*(by_model.get(k, set()) for k in models)) if models else set()
        num = internal or pretty(found, words) or [None, None, None, None]
        if e.get('t'):
            r = [e['t'], None, None, None, 'game']
        elif game and tested and tested.startswith(game[0]) and tested != game[0]:
            note = tested[len(game[0]):].strip().strip('()').strip()            # "(old man)" -> "old man"
            inner = ', '.join(x for x in (game[1], note) if x)
            r = [game[0] + (' (%s)' % inner if inner else '')] + num[1:] + ['game']
        elif game:
            r = [GA.text(h)] + num[1:] + ['game']
        elif listed:
            r = [listed] + num[1:] + ['game']
        elif not game and not GA.colourway(h) and len(model_names) == 1:
            r = [next(iter(model_names))] + num[1:] + ['model']
        elif tested:
            r = [tested, None, None, None, 'tested']
        elif shop:
            base = re.sub(r'\s*\([^)]*\)$', '', shop['name']).strip()        # a4's colour words are a guess: dropped
            num = internal or pretty(found, words) or pretty(shop.get('internal'), words) or [None, None, None, None]
            r = [base, None, num[2], num[3], 'shop']
        elif internal and h in a3 and a3[h]['name'] != internal[0] and not e.get('n') and internal == pretty(D.NAMES.get(h), words):
            r = [a3[h]['name']] + internal[1:] + ['costume']                 # the costume label leads, the numbers follow
        elif internal:
            r = internal + ['name']
        elif h in a3:
            r = [a3[h]['name'], None, None, None, 'costume']
        elif found and pretty(found, words):
            r = pretty(found, words) + ['search']
        elif h in DESCRIBED:
            r = [DESCRIBED[h], None, None, None, 'described']
        elif worn.get(h):
            t, _, model = sorted(worn[h])[0]                       # the garment model the game's outfit draws it with
            r = [words_for(t, words), int(model), None, None, 'drawn']
        else:
            r = [KINDS.get(e.get('k'), 'Garment') if e else KINDS['costume'], None, None, None, 'kind']
        if GA.colourway(h) and r[4] not in ('game', 'model'):
            base = re.sub(r'\s*\([^)]*\)$', '', r[0]).strip()          # the game's colour in place of any note
            r = [base + ' (%s)' % GA.colourway(h)] + r[1:4] + ['colour']
        out[h] = r
    return out, skipped


def render(table):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Readable names of wardrobe items and outfit pieces. Generated by tools/gen_garmentnames.py; do not edit.

DISPLAY ONLY. These names are for people to read on the page (items.catalog, outfiteditor's garments, equip.resolve,
garments.build). Nothing that checks or writes a save may read them: what may be written is decided by itemcatalog,
outfitdata, equip and the save itself, never by a name here (tests/test_garmentnames.py checks both).

LABELS: item hash -> [words, style, colour, variant, src]. words: the name; style, colour and variant: the numbers of
  the internal name (int, or null where there are none). src, the first of these that has a name:
    game     the game's text: itemcatalog 't', or the game's item database (gamenames.py), the variant in brackets
    model    the game's name of the item's garment model, shared by every shop item of that model (1.52.0)
    colour   Save Garage's words for the garment and the game's name of its colour in brackets (1.52.0)
    described Save Garage's description of an item the game names nowhere (1.52.0)
    drawn    a piece of Lucia's or Jason's own story outfits in the game's data that nothing else names: the words for
             its garment model's type and the model's number (1.52.0)
    tested   a garments.EVIDENCE label (seen on a PS5, or proven twice)
    shop     a shop name of medium confidence or more (the game's text dump, a public shop list), without the shop's
             colour words, which are a guess; the colour number is the internal name's
    name     the internal name the app already holds (itemcatalog 'n', outfitdata.NAMES, equip.EXTRA_NAMES,
             garmentdata.FOUND), its type token in words
    costume  a costume piece's description, from the bundled outfits it is in ("Soldier costume piece"); with the
             numbers of its internal name when outfitdata.NAMES holds one
    search   an internal name found by hashing (joaat checked), in words the same way
    kind     only the kind of item is known ("Makeup", "Costume piece")
label(h) joins them: "Crewneck T-shirt, style 35, colour 24".
"""
'''
    body = 'LABELS = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(v, ensure_ascii=False).replace('null', 'None'))
                                    for h, v in sorted(table.items())) + '}\n'
    tail = '''

def parts(h):
    """[words, style, colour, variant, src] of a hash (int or 8 hex digits), or None."""
    return LABELS.get(h if isinstance(h, str) else '%08x' % h)


def label(h):
    """The readable name of a hash, or None: "Crewneck T-shirt, style 35, colour 24"."""
    p = parts(h)
    if not p:
        return None
    w, style, colour, variant, _ = p
    out = [w]
    if style is not None:
        out.append('style %d' % style)
    if colour is not None:
        out.append('colour %d' % colour)
    if variant is not None:
        out.append('variant %d' % variant)
    return ', '.join(out)
'''
    return head + body + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--research', required=True, type=Path)
    ap.add_argument('--parts', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    table, skipped = build(a.research, a.parts)
    text = render(table)
    for h, n in skipped:
        print('skipped (joaat does not match):', h, n)
    cat = {e['id'] for e in IC.ITEMS if e['k'] not in GEAR}
    pieces = {g for o in D.OUTFITS for g, _ in o['kits']}
    print('wardrobe items', len(cat), dict(collections.Counter(table[h][4] for h in cat)))
    print('outfit pieces ', len(pieces), dict(collections.Counter(table[h][4] for h in pieces)))
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == text
        print('up to date' if same else 'engine/garmentnames.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('wrote', OUT, len(text), 'bytes,', len(table), 'names')


if __name__ == '__main__':
    main()
