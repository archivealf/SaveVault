#!/usr/bin/env python3
# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's per-character wardrobe manifests (ui/wardrobe/CONTRACT.md, lane C): the Save Garage assets'
manifest.json (the web3d export, format save-garage-web3d/1, 24 MB with the cars) split into one small file per
character, format save-garage-wardrobe/1, with what the Wardrobe's catalogue needs and nothing of the Garage:

  python3 tools/split_wardrobe_manifest.py <manifest.json> <out folder> --thumbs <assets thumbs folder>
          [--thumbs <another, read first>] [--check]

Writes <out>/wardrobe/<who>.json and the thumbnail sprite sheets <out>/thumbs/sheets/<who>/<cat>-<nn>.<hash>.webp,
and prints a summary as JSON. Upload <out> into the assets folder beside manifest.json (the files are new names, never
a change to a file the host has; tools' PROMOTE.md says how). ui/wardrobe/data.js reads <assets>/wardrobe/<who>.json and
falls back to the page's full manifest when it isn't there. Nothing here changes manifest.json, and no Save Garage
before 1.57 reads these files.

Every file path in the split is relative to the assets folder (as in manifest.json), so the page resolves it against
the assets address, the same way for savegarage.dev, the web demo's same-site /assets3d/ and a test copy.

What a character's file holds (short keys: it is downloaded on every first open of the Wardrobe; CONTRACT.md budgets
400 KB gzipped):
- format, who, generated, source {manifest: its "generated", sha: a digest of what this file was made from};
- character: the character's base, hair, skeleton shape poses (manifest characters.<who>, as is), and the wardrobe
  backdrop, so a page can draw the character from this file alone;
- cats [[key, count]] and subs {cat: [[key, English label, count]]}: the Browse categories (data.js CATEGORIES) and
  their subcategories (SUBS below: the game's garment types gathered into words a player uses);
- models [[key, [item ids]]]: one entry per garment model, its colourways in the game's colour order, models in the
  catalogue's own order (category, then own wardrobe, try-on kits, story pieces, others, then name);
- items {id: {...}}: n name (English; null when the game has none), c category, s subcategory, sl the game's wardrobe
  slot (8 hex) or null, p the 3D slot word, m the model's index, cn colour name, rgb '#rrggbb', f colour family
  (data.js FACETS colour), fs every family the colour is in when more than one, fit (own, kit, npc, story), w / h / hp
  the web, hd and HD+ model [file, bytes], tint (a shared model drawn in this colour), ly layer, hi hides, hair (strand
  hair), sim (a similar model stands in), new (added in the newest assets pass), r that pass (153, 154, 157...), t the
  thumbnail [sheet, x, y] in its sheet (or 1: only the single picture thumbs/<who>/<id>.webp), k search words, lb the
  catalogue's full English label;
- sheets [{file, w, h, cell}]: the thumbnail sprite sheets (WebP, cell x cell px pictures in a grid), made from the
  pictures tools/thumbs3d renders with the app's own viewer; per category, the models' first colours first;
- looks [{id, name, group, chapter, label, flag, kits [[id, state]], outfit, hd [file, bytes, hair file, hair bytes]}]:
  the game's story looks (engine/outfitdata.py, by the game's outfit id, with the whole HD look when the export has it),
  the game's bundled outfits (garments.build), and whole looks the export has that neither names (name '');
- totals.

The catalogue words come from Save Garage's own engine tables (items.catalog, garments.build, garmentfamilies,
outfitdata), read from this repository, so the file matches the app version it was made with: make it again with each
release that changes them, and after any promote that changes manifest.json's garments (the digest says so: --check).
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

FORMAT = 'save-garage-wardrobe/1'
WHO = ('lucia', 'jason')
CATS = ('tops', 'bottoms', 'full', 'shoes', 'hats', 'glasses', 'jewellery', 'under', 'hair', 'other')   # data.js CATEGORIES
FAMILIES = ('black', 'white', 'grey', 'red', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'brown', 'beige',
            'metal', 'multi')                                                                         # data.js FACETS colour
FITS = ('own', 'kit', 'story', 'npc')
CELL, COLS, ROWS, QUALITY = 160, 8, 8, 80                      # a sheet: 8 x 8 pictures of 160 px (1280 px square), WebP q80
HEX8 = re.compile(r'^[0-9a-f]{8}$')
FILE = re.compile(r'^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}\.glb$')     # app.js M3D_FILE
TYPE = re.compile(r'(?:garment|groom)_(?:s\d\d_)?([a-z]+)_')

# The Browse subcategories: [category, key, English label, type prefixes]. A garment's type (the game's model name,
# such as tshirtcrewneck or bootscombat) belongs to the row with its longest matching prefix. The same table is SUBS
# in ui/wardrobe/data.js (tests/test_wardrobe3d_data.py checks they agree); the labels are translated in ui/i18n.
SUBS = (
    ('tops', 'tshirt', 'T-shirts', ('tshirt', 'basetops')),
    ('tops', 'tank', 'Tank tops', ('tanktop',)),
    ('tops', 'shirt', 'Shirts', ('shirt',)),
    ('tops', 'sweat', 'Sweatshirts', ('sweatshirt',)),
    ('tops', 'hoodie', 'Hoodies', ('hoodie',)),
    ('tops', 'jacket', 'Jackets', ('jacket', 'coat')),
    ('tops', 'gilet', 'Gilets', ('gilet',)),
    ('tops', 'corset', 'Corsets & bustiers', ('bodice',)),
    ('tops', 'armour', 'Armour', ('armor',)),
    ('bottoms', 'trousers', 'Trousers', ('pants',)),
    ('bottoms', 'shorts', 'Shorts', ('shorts',)),
    ('bottoms', 'skirt', 'Skirts', ('skirt',)),
    ('bottoms', 'leggings', 'Leggings', ('basebottoms',)),
    ('full', 'dress', 'Dresses', ('dress', 'shirtdress')),
    ('full', 'jumpsuit', 'Jumpsuits & bodysuits', ('fullbody',)),
    ('full', 'costume', 'Costumes', ('costume', 'sc')),
    ('shoes', 'shoes', 'Shoes', ('shoes',)),
    ('shoes', 'boots', 'Boots', ('boots',)),
    ('shoes', 'socks', 'Socks', ('socks',)),
    ('hats', 'hat', 'Hats', ('hat',)),
    ('hats', 'helmet', 'Helmets', ('helmet', 'camerahelmet')),
    ('hats', 'mask', 'Masks', ('masks',)),
    ('hats', 'wrap', 'Balaclavas & bandanas', ('wrap', 'bandana')),
    ('hats', 'headphones', 'Headphones', ('headphones',)),
    ('glasses', 'sunglasses', 'Sunglasses', ('shades',)),
    ('glasses', 'specs', 'Glasses', ('specs',)),
    ('glasses', 'goggles', 'Goggles', ('goggles',)),
    ('jewellery', 'watch', 'Watches', ('watch',)),
    ('jewellery', 'necklace', 'Necklaces', ('necklace',)),
    ('jewellery', 'bracelet', 'Bracelets', ('bracelet', 'anklets')),
    ('jewellery', 'ring', 'Rings', ('rings',)),
    ('jewellery', 'piercing', 'Piercings', ('piercing',)),
    ('under', 'bra', 'Bras', ('bra', 'tapepasties')),
    ('under', 'undies', 'Underwear', ('undies', 'lingerie')),
    ('under', 'swim', 'Swimsuits', ('swimsuit',)),
    ('hair', 'hair', 'Hairstyles', ('hair',)),
    ('hair', 'beard', 'Beards', ('beard',)),
    ('hair', 'brows', 'Brows', ('brows',)),
    ('hair', 'lashes', 'Lashes', ('lashes',)),
    ('hair', 'bodyhair', 'Body hair', ('chesthair', 'bodyhair')),
    ('other', 'gloves', 'Gloves', ('gloves',)),
    ('other', 'belt', 'Belts', ('beltattachment',)),
    ('other', 'bag', 'Bags', ('backpack',)),
    ('other', 'neckwear', 'Ties & neckwear', ('neckwear',)),
    ('other', 'nails', 'Nails', ('fingernails', 'toenails')),
    ('other', 'misc', 'Other', ()),
)
# a 3D slot word (manifest garments[].slot) to its category and subcategory, for a garment whose type is unknown
PART = {'top': ('tops', 'misc'), 'outer': ('tops', 'jacket'), 'bottom': ('bottoms', 'misc'), 'full': ('full', 'jumpsuit'),
        'feet': ('shoes', 'shoes'), 'hat': ('hats', 'hat'), 'mask': ('hats', 'mask'), 'head': ('hats', 'misc'),
        'neck': ('jewellery', 'necklace'), 'bracelet': ('jewellery', 'bracelet'), 'watch': ('jewellery', 'watch'),
        'gloves': ('other', 'gloves'), 'hair': ('hair', 'hair'), 'beard': ('hair', 'beard'), 'brows': ('hair', 'brows'),
        'lashes': ('hair', 'lashes'), 'body hair': ('hair', 'bodyhair')}
# the engine's catalogue categories (garments.build cat) to Browse's, for a garment whose type is unknown
ENGINE_CAT = {'tops': 'tops', 'bottoms': 'bottoms', 'shoes': 'shoes', 'hats': 'hats', 'glasses': 'glasses',
              'jewellery': 'jewellery', 'piercings': 'jewellery', 'underwear': 'under', 'bags': 'other', 'other': 'other',
              'full': 'full', 'hair': 'hair'}


SUB_ORDER = {key: i for i, (_c, key, _l, _p) in enumerate(SUBS)}


def sub_of(t):
    """(category, subcategory) of a garment type, or None."""
    best = None
    for cat, key, _label, prefixes in SUBS:
        for p in prefixes:
            if t.startswith(p) and (best is None or len(p) > best[0]):
                best = (len(p), cat, key)
    return best[1:] if best else None


# colour words (the game's colour names and Save Garage's nearest-colour words) to the colour families
WORDS = {
    'black': 'black', 'jet': 'black', 'onyx': 'black', 'ebony': 'black',
    'white': 'white', 'ivory': 'white', 'cream': 'white', 'snow': 'white', 'pearl': 'white', 'off': None,
    'grey': 'grey', 'gray': 'grey', 'charcoal': 'grey', 'slate': 'grey', 'ash': 'grey', 'smoke': 'grey', 'graphite': 'grey',
    'red': 'red', 'burgundy': 'red', 'maroon': 'red', 'crimson': 'red', 'scarlet': 'red', 'wine': 'red', 'cherry': 'red',
    'ruby': 'red', 'oxblood': 'red', 'brick': 'red', 'rust': 'orange',
    'orange': 'orange', 'coral': 'orange', 'peach': 'orange', 'tangerine': 'orange', 'amber': 'orange', 'copper': 'orange',
    'yellow': 'yellow', 'mustard': 'yellow', 'lemon': 'yellow', 'canary': 'yellow', 'butter': 'yellow',
    'green': 'green', 'olive': 'green', 'lime': 'green', 'mint': 'green', 'emerald': 'green', 'khaki': 'beige',
    'sage': 'green', 'forest': 'green', 'teal': 'green', 'jade': 'green', 'army': 'green', 'moss': 'green',
    'blue': 'blue', 'navy': 'blue', 'indigo': 'blue', 'denim': 'blue', 'cobalt': 'blue', 'turquoise': 'blue', 'aqua': 'blue',
    'cyan': 'blue', 'azure': 'blue', 'sky': 'blue', 'aquamarine': 'blue', 'cerulean': 'blue', 'royal': None, 'midnight': None,
    'purple': 'purple', 'violet': 'purple', 'lilac': 'purple', 'lavender': 'purple', 'plum': 'purple', 'mauve': 'purple',
    'grape': 'purple', 'aubergine': 'purple',
    'pink': 'pink', 'magenta': 'pink', 'fuchsia': 'pink', 'rose': 'pink', 'blush': 'pink', 'salmon': 'pink',
    'brown': 'brown', 'tan': 'brown', 'chocolate': 'brown', 'camel': 'brown', 'coffee': 'brown', 'mocha': 'brown',
    'cognac': 'brown', 'chestnut': 'brown', 'walnut': 'brown', 'tobacco': 'brown', 'caramel': 'brown', 'mahogany': 'brown',
    'beige': 'beige', 'sand': 'beige', 'stone': 'beige', 'taupe': 'beige', 'nude': 'beige', 'oatmeal': 'beige',
    'ecru': 'beige', 'bone': 'beige', 'natural': 'beige', 'biscuit': 'beige',
    'gold': 'metal', 'silver': 'metal', 'chrome': 'metal', 'steel': 'metal', 'bronze': 'metal', 'gunmetal': 'metal',
    'platinum': 'metal', 'brass': 'metal', 'metallic': 'metal', 'rose gold': 'metal',
}
PATTERN = re.compile(r'\b(camo|camouflage|print|leopard|zebra|tiger|snake|floral|flower|plaid|tartan|check|checked|stripe|'
                     r'striped|stripes|multi|multicolou?r|rainbow|tie dye|tie-dye|paisley|graphic|pattern|patterned|polka|'
                     r'houndstooth|argyle|patchwork|geometric|abstract|flames?)\b')
METAL_CATS = {'jewellery', 'glasses'}


def rgb_family(rgb):
    """The colour family nearest a '#rrggbb' colour (also in data.js, for the full manifest's garments)."""
    r, g, b = (int(rgb[i:i + 2], 16) / 255 for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    light, chroma = (mx + mn) / 2, mx - mn
    if chroma < 0.08 or (chroma < 0.14 and (light < 0.2 or light > 0.85)):
        return 'black' if light < 0.16 else 'white' if light > 0.85 else 'grey'
    if mx == r:
        hue = ((g - b) / chroma) % 6
    elif mx == g:
        hue = (b - r) / chroma + 2
    else:
        hue = (r - g) / chroma + 4
    hue *= 60
    if light < 0.08:
        return 'black'
    if 15 <= hue < 50 and (light < 0.45 or chroma < 0.35):
        return 'beige' if light > 0.55 else 'brown'
    if hue < 12 or hue >= 340:
        return 'pink' if light > 0.7 else 'red'
    if hue < 40:
        return 'orange'
    if hue < 68:
        return 'yellow'
    if hue < 165:
        return 'green'
    if hue < 255:
        return 'blue'
    if hue < 295:
        return 'purple'
    return 'pink'


def families_of(name, looks, rgb, cat):
    """(primary family, [every family]) of a colourway: its colour name's words first (the game's own name), then Save
    Garage's nearest colour word (looks), then the colour itself. A pattern or two named colours is also 'multi'; gold
    and silver are 'metal' on jewellery and glasses, and yellow or grey elsewhere."""
    out = []
    text = (name or '').lower().replace('-', ' ')
    for w in re.findall(r'[a-z]+(?: gold)?', text):
        f = WORDS.get(w) or WORDS.get(w.split()[-1])
        if f == 'metal' and cat not in METAL_CATS:
            f = 'yellow' if w.endswith(('gold', 'brass', 'bronze')) else 'grey'
        if f and f not in out:
            out.append(f)
    if not out and looks:
        f = WORDS.get(looks.split()[-1])
        if f == 'metal' and cat not in METAL_CATS:
            f = 'yellow' if looks.endswith('gold') else 'grey'
        if f:
            out.append(f)
    if not out and rgb:
        out.append(rgb_family(rgb))
    if out and (PATTERN.search(text) or len(out) > 1 or ' & ' in text) and 'multi' not in out:
        out.append('multi')
    return (out[0] if out else None), out


def hexrgb(v):
    if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v):
        return v.lower()
    if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(n, int) and 0 <= n < 256 for n in v):
        return '#%02x%02x%02x' % tuple(v)
    return None


def src(x):
    """[file, bytes] of a manifest file entry, as app.js m3dManifest src() reads it, or None."""
    if not isinstance(x, dict) or not isinstance(x.get('file'), str) or not FILE.match(x['file']):
        return None
    n = x.get('size', x.get('bytes'))
    return [x['file'], n if isinstance(n, int) and n > 0 else 0]


def tiers(x):
    """(web, hd) of a garment entry, as app.js m3dManifest tiers() reads them."""
    if not isinstance(x, dict):
        return None, None
    t = x.get('tiers') if isinstance(x.get('tiers'), dict) else {}
    web = src(t.get('web')) or src(x)
    hd = src(t.get('hd')) or src(x.get('hd')) or (src({'file': x['file_hd'], 'bytes': x.get('bytes_hd')}) if x.get('file_hd') else None)
    if not web and not hd:
        return None, None
    return web or hd, hd


def pick(M, who, iid, idx):
    """The manifest entry app.js uses for a character's item: the first that resolves (a hair kit the export has twice:
    the biggest file)."""
    G = M['garments']
    es = [G[i] for i in idx if isinstance(i, int) and 0 <= i < len(G)]
    es = [g for g in es if g and g.get('character') == who and g.get('item_id') == iid and tiers(g)[0]]
    if not es:
        return None
    if all(g.get('slot') == 'hair' for g in es):
        es.sort(key=lambda g: -(g.get('bytes') or 0))
    return es[0]


def engine_tables():
    """The engine's catalogue tables this file reads, made once."""
    import items
    import garments
    import garmentfamilies
    import outfitdata
    cat = items.catalog()
    gb = garments.build()
    return {
        'items': {x['id']: x for x in cat['items']},
        'labels': cat['labels'],
        'tryOn': cat['tryOn'],
        'onlyIn': cat.get('onlyIn') or {},
        'garments': {x['id']: x for x in gb['garments']},
        'bundled': gb['outfits'],
        'types': garments._types(),
        'fam': garmentfamilies,
        'outfits': outfitdata.OUTFITS,
    }


PAREN = re.compile(r'^(.*?)\s*\(([^()]*)\)\s*$')


def build(M, E, thumbs, stamp):
    """{who: the character's wardrobe document without sheets}, and the pictures it wants: {who: {id: path}}."""
    hdp_ok = (M.get('hdplus') or {}).get('format') == 'save-garage-hdplus/1'
    origins = [int(m.group(1)) for g in M['garments'] for m in [re.search(r'(\d{3})$', str(g.get('origin') or ''))] if m]
    newest = max(origins) if origins else 0
    F = E['fam']
    story_ids = {w: set() for w in WHO}
    for o in E['outfits']:
        for k in o.get('kits', []):
            story_ids.setdefault(o['who'], set()).add(k[0])
    for o in E['bundled']:
        for k in o.get('kits', []):
            story_ids.setdefault(o['who'], set()).add(k[0])
    for w in WHO:
        for x in (M.get('looks') or {}).get(w) or []:
            story_ids[w].update(i for i in x.get('items') or [] if isinstance(i, str))
    docs, pics = {}, {}
    for who in WHO:
        letter = who[0].upper()
        items, groups, pic, hides, hides_at = {}, {}, {}, [], {}
        used = []
        for key, idx in M.get('garments_by_item', {}).items():
            w, iid = key.split(':') if ':' in key else ('', '')
            if w != who or not HEX8.match(iid) or not isinstance(idx, list):
                continue
            e = pick(M, who, iid, idx)
            if not e or e.get('kind') == 'body':
                continue
            used.append(e)
            web, hd = tiers(e)
            v = F.VARIANTS.get(iid)
            fam = F.FAMILIES.get(v[0]) if v else None
            ce = E['items'].get(iid)
            ge = E['garments'].get(iid) or {}
            to = E['tryOn'].get(iid)
            part = str(e.get('slot') or '')[:40]
            hname = (e.get('hash_db') or {}).get('name') or ''
            m = TYPE.search(hname) or TYPE.search(str(e.get('source') or '')) or TYPE.search(ge.get('name') or '')
            t = (fam[2] if fam else None) or ge.get('type') or (m.group(1) if m else None)
            # category and subcategory: the type's row, else the 3D slot word, else the engine's category
            cs = None
            if e.get('kind') == 'hair' or part in ('hair', 'beard', 'brows', 'lashes', 'body hair'):
                cs = PART.get(part, ('hair', 'hair'))
            if not cs and t:
                cs = sub_of(t)
            if not cs and part in PART and part not in ('top', 'bottom', 'head'):
                cs = PART[part]
            if not cs:
                c0 = ENGINE_CAT.get((to or {}).get('cat') or ge.get('cat') or (ce or {}).get('cat') or '')
                cs = (c0, 'misc') if c0 else PART.get(part, ('other', 'misc'))
            cat, sub = cs
            # the name: the style's name, else the catalogue's label without its colour, else the garment's own words
            lab = E['labels'].get(iid)
            label = lab[0] if lab else None
            colour = v[1] if v else None
            name = fam[4] if fam and fam[4] else None
            if not name and label:
                mm = PAREN.match(label)
                name = mm.group(1) if mm and mm.group(1) else label
                colour = colour or (mm.group(2) if mm else None)
            if not name and ce and ce.get('t'):
                name = ce['t']
            if not name and ge.get('label') and ge['label'] not in ('Unnamed garment', 'Unnamed piercing', 'Costume piece'):
                name = ge['label']
            if not name and isinstance(e.get('label'), str):
                name = e['label'][:80]
            if name and not colour:                                      # "Small waist bag (white)"
                mm = PAREN.match(name)
                if mm and mm.group(1) and len(mm.group(2)) < 40:
                    name, colour = mm.group(1), mm.group(2)
            colour = colour or (e.get('colour_tag') if isinstance(e.get('colour_tag'), str) else None)
            rgb = (v[3] if v and v[3] else None) or hexrgb(e.get('preset_rgb'))
            f, fs = families_of(colour, v[5] if v else None, rgb, cat)
            # fits: a wardrobe item of the catalogue for this character, a try-on kit (Experimental), a piece of the
            # game's outfits, or worn only by others
            if to and to.get('who', who) == who:
                fit = 'kit'
            elif ce and letter in ce.get('c', ''):
                fit = 'own'
            elif iid in story_ids.get(who, ()) or (E['onlyIn'].get(iid) or {}).get('in'):
                fit = 'story'
            else:
                fit = 'npc'
            it = {'n': name, 'c': cat, 's': sub, 'sl': (ce or {}).get('s') or ge.get('slot') or None, 'p': part}
            if colour:
                it['cn'] = colour[:60]
            if rgb:
                it['rgb'] = rgb
            if f:
                it['f'] = f
            if len(fs) > 1:
                it['fs'] = fs
            it['fit'] = fit
            it['w'] = web
            if hd:
                it['h'] = hd[1] if hd[0] == 'hd/' + web[0] else hd       # bytes alone: the file is hd/ + the web one's
            if hdp_ok and src(e.get('hdp')):
                it['hp'] = src(e['hdp'])
            if e.get('colours_baked') is False and hexrgb(e.get('preset_rgb')):
                it['tint'] = hexrgb(e['preset_rgb'])
            if isinstance(e.get('layer'), str) and HEX8.match(e['layer']):
                it['ly'] = e['layer']
            hi = [[x[0], x[1]] for x in (e.get('hides') or []) if isinstance(x, list) and len(x) == 2
                  and isinstance(x[0], str) and HEX8.match(x[0]) and isinstance(x[1], str) and re.fullmatch(r'[0-9a-f]{1,64}', x[1])][:64]
            if hi:
                key = json.dumps(hi, separators=(',', ':'))
                if key not in hides_at:
                    hides_at[key] = len(hides)
                    hides.append(hi)
                it['hi'] = hides_at[key]                                 # an index into the file's hides table
            if e.get('strand_hair') is True:
                it['hair'] = 1
            if e.get('stand_in') is True:
                it['sim'] = 1
            mo = re.search(r'(\d{3})$', str(e.get('origin') or ''))
            r = int(mo.group(1)) if mo else 150
            it['r'] = r
            if newest and r == newest:
                it['new'] = 1
            words = []
            if fam:
                words += fam[5] or []
            if to:
                words += to.get('words') or []
            if v and v[5] and v[5] not in words:
                words.append(v[5])
            if t:
                words.append(E['types'].get(t) or t)
            if words:
                it['k'] = ' '.join(dict.fromkeys(w for w in words if isinstance(w, str)))[:200]
            if label and label != name and label != f'{name} ({colour})':
                it['lb'] = label[:120]
            items[iid] = it
            # the model: the garment family (the game's model and style, colours as variants), else the 3D file
            gk = v[0] if v else (f'{letter}:f:' + Path(web[0]).stem if not e.get('stand_in') else f'{letter}:i:' + iid)
            groups.setdefault(gk, []).append(iid)
            # its picture: the hairstyle's (on the head) for hair, else the garment's
            for base in thumbs:
                p = base / ('hair' if cat == 'hair' else '') / who / (iid + '.webp')
                if p.is_file():
                    pic[iid] = p
                    break
        # colourways in the game's colour order (the family's), models in the catalogue's order
        models = []
        for gk, ids in groups.items():
            order = F.FAMILIES[gk][6] if gk in F.FAMILIES else []
            at = {h: i for i, h in enumerate(order)}
            ids.sort(key=lambda h: (at.get(h, 1 << 20), h))
            models.append([gk, ids])
        rank = lambda x: (CATS.index(items[x[1][0]]['c']), FITS.index(items[x[1][0]]['fit']), x[1][0] not in pic,
                          items[x[1][0]]['n'] is None, (items[x[1][0]]['n'] or '').lower(), x[0])
        models.sort(key=rank)
        for i, (gk, ids) in enumerate(models):
            for h in ids:
                items[h]['m'] = i
        # categories and subcategories with their counts (models, as Browse shows one tile per model)
        cats = {c: 0 for c in CATS}
        subs = {c: {} for c in CATS}
        for gk, ids in models:
            it = items[ids[0]]
            cats[it['c']] += 1
            subs[it['c']][it['s']] = subs[it['c']].get(it['s'], 0) + 1
        labels = {(c, k): lab for c, k, lab, _ in SUBS}
        ch = (M.get('characters') or {}).get(who) or {}
        bd = (M.get('backdrops') or {}).get('wardrobe')
        sha = hashlib.sha256(json.dumps([used, ch, (M.get('looks') or {}).get(who)], sort_keys=True).encode()).hexdigest()[:16]
        docs[who] = {
            'format': FORMAT, 'who': who, 'generated': stamp,
            'source': {'manifest': M.get('generated'), 'sha': sha, 'hdplus': hdp_ok},
            'character': {k: ch[k] for k in ('model', 'base', 'hair', 'poses') if k in ch},
            'backdrop': bd if isinstance(bd, dict) else None,
            'cats': [[c, cats[c]] for c in CATS],
            'subs': {c: [[k, labels.get((c, k), 'Other'), n] for k, n in sorted(subs[c].items(), key=lambda kv: SUB_ORDER.get(kv[0], 99))] for c in CATS},
            'models': models,
            'items': items,
            'hides': hides,
            'looks': looks_of(M, E, who),
        }
        pics[who] = pic
    return docs, pics


def looks_of(M, E, who):
    """The story looks of a character: the game's own outfits Save Garage knows by name (outfitdata, with the whole HD
    look when the export has it), the game's bundled outfits, and the export's other whole looks (name '')."""
    hd = {}
    for x in (M.get('looks') or {}).get(who) or []:
        if isinstance(x, dict) and isinstance(x.get('outfit_id'), str) and HEX8.match(x['outfit_id']):
            f = src(x.get('hd'))
            hh = src((x.get('hd') or {}).get('hair')) or src(x.get('hair'))
            if f and x['outfit_id'] not in hd:
                hd[x['outfit_id']] = (f + (hh or [None, 0]), x)
    out, seen = [], set()
    for o in E['outfits']:
        if o.get('who') != who or not o.get('story'):
            continue
        go = o.get('gameOutfit')
        h = hd.get(go)
        out.append({'id': o['id'], 'name': o.get('title') or o.get('name') or '', 'group': o.get('group') or '',
                    'chapter': o.get('chapter'), 'label': o.get('label'), 'flag': o.get('flag', 0),
                    'kits': [list(k[:2]) for k in o.get('kits', [])], 'outfit': go, 'hd': h[0] if h else None})
        seen.add(go)
    for o in E['bundled']:
        if o.get('who') == who:
            out.append({'id': o['id'], 'name': o.get('name') or '', 'group': '', 'chapter': None, 'label': None, 'flag': 0,
                        'kits': [list(k[:2]) for k in o.get('kits', [])], 'outfit': None, 'hd': None, 'bundled': 1})
    G = M['garments_by_item']
    for go, (h, x) in hd.items():
        if go in seen:
            continue
        kits = []
        for i in x.get('items') or []:
            idx = G.get(f'{who}:{i}') or []
            e = pick(M, who, i, idx) if isinstance(i, str) else None
            if e and e.get('kind') not in ('body', 'hair') and e.get('slot') not in ('hair', 'beard', 'brows', 'lashes', 'body hair'):
                kits.append([i, '44e21c90'])
        out.append({'id': f'look-{go}', 'name': '', 'group': '', 'chapter': None, 'label': None, 'flag': 0, 'kits': kits,
                    'outfit': go, 'hd': h})
    return out


def sheets(docs, pics, out):
    """Draws the sprite sheets and puts each item's cell in its 't'. Per character and category: the models' first
    colours (what Browse shows first), then their other colours; 64 pictures a sheet. File names carry a digest of the
    picture (the host serves them as never changing)."""
    from PIL import Image
    made = {}
    cp = out / '.sheets-cache.json'
    cache = json.loads(cp.read_text()) if cp.is_file() else {}
    for who, doc in docs.items():
        pic, items = pics[who], doc['items']
        doc['sheets'] = []
        for cat in CATS:
            leads = [ids[0] for _, ids in doc['models'] if items[ids[0]]['c'] == cat]
            rest = [h for _, ids in doc['models'] if items[ids[0]]['c'] == cat for h in ids[1:]]
            order = [h for h in leads + rest if h in pic]
            for n in range(0, len(order), COLS * ROWS):
                chunk = order[n:n + COLS * ROWS]
                rows = (len(chunk) + COLS - 1) // COLS
                w, hgt = CELL * min(COLS, len(chunk)), CELL * rows
                # the same pictures in the same places as a sheet made before: that sheet (out/.sheets-cache.json)
                key = hashlib.sha256(json.dumps([CELL, COLS, QUALITY, who, cat, n, [[h, str(pic[h]), pic[h].stat().st_size, pic[h].stat().st_mtime_ns] for h in chunk]]).encode()).hexdigest()
                name = cache.get(key)
                if not name or not (out / name).is_file():
                    im = Image.new('RGBA', (w, hgt), (0, 0, 0, 0))
                    for k, h in enumerate(chunk):
                        with Image.open(pic[h]) as p:
                            p = p.convert('RGBA')
                            if p.size != (CELL, CELL):
                                p = p.resize((CELL, CELL), Image.LANCZOS)
                            im.paste(p, ((k % COLS) * CELL, (k // COLS) * CELL))
                    buf = io.BytesIO()
                    im.save(buf, 'WEBP', quality=QUALITY, method=4)
                    data = buf.getvalue()
                    name = f'thumbs/sheets/{who}/{cat}-{n // (COLS * ROWS):02d}.{hashlib.sha256(data).hexdigest()[:12]}.webp'
                    (out / name).parent.mkdir(parents=True, exist_ok=True)
                    (out / name).write_bytes(data)
                    cache[key] = name
                made[name] = (out / name).stat().st_size
                si = len(doc['sheets'])
                doc['sheets'].append({'file': name, 'w': w, 'h': hgt, 'cell': CELL})
                for k, h in enumerate(chunk):
                    items[h]['t'] = [si, (k % COLS) * CELL, (k // COLS) * CELL]
        # an item with no cell but its own picture on the host: 1 (thumbs/<who>/<id>.webp)
        for h, it in items.items():
            if 't' not in it and h in pic:
                it['t'] = 1
    out.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(cache))
    return made


def write(docs, out):
    sizes = {}
    import gzip
    for who, doc in docs.items():
        p = out / 'wardrobe' / f'{who}.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        p.write_bytes(data)
        sizes[who] = {'bytes': len(data), 'gzip': len(gzip.compress(data, 9))}
    return sizes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('manifest')
    ap.add_argument('out')
    ap.add_argument('--thumbs', action='append', default=[], help='a thumbs folder (<who>/<id>.webp, hair/<who>/<id>.webp); the first that has a picture wins')
    ap.add_argument('--stamp', default=None, help='the "generated" time (default now)')
    a = ap.parse_args(argv)
    M = json.loads(Path(a.manifest).read_text('utf-8'))
    if M.get('format') != 'save-garage-web3d/1':
        sys.exit('not a save-garage-web3d/1 manifest')
    stamp = a.stamp or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    out = Path(a.out)
    docs, pics = build(M, engine_tables(), [Path(t) for t in a.thumbs], stamp)
    made = sheets(docs, pics, out)
    for who, doc in docs.items():
        it = doc['items']
        doc['totals'] = {'items': len(it), 'models': len(doc['models']), 'looks': len(doc['looks']),
                         'hd': sum(1 for x in it.values() if 'h' in x), 'hdp': sum(1 for x in it.values() if 'hp' in x),
                         'thumbs': sum(1 for x in it.values() if 't' in x), 'cells': sum(1 for x in it.values() if isinstance(x.get('t'), list)),
                         'new': sum(1 for x in it.values() if x.get('new')),
                         'fits': {f: sum(1 for x in it.values() if x['fit'] == f) for f in FITS},
                         'sheet_bytes': sum(made[s['file']] for s in doc['sheets'])}
    sizes = write(docs, out)
    print(json.dumps({'generated': stamp, 'source': M.get('generated'), 'sizes': sizes, 'sheets': len(made),
                      'totals': {w: d['totals'] for w, d in docs.items()}}, indent=1))
    return docs


if __name__ == '__main__':
    main()
