# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garmentfamilies.py: every garment grouped the way the game groups it, one family per garment model and
style with its colours as variants (1.53.0). DISPLAY ONLY, like garmentnames.py: the page shows a family once with its
colours as swatches; the editors still write the one variant's own item hash, and nothing that checks or writes a save
reads this table.

    python3 -I tools/gen_garmentfamilies.py --web3d <web3d dir> --hashdb <gta6-hash-database> --catalog <catalog_sp.zmt>
        [--fingers <fingers.json>] [--thumbs <thumbs dir>] [--check]

--web3d    Save Garage's own 3D export (manifest.json): per item its character, drawable (garment model file) and the
           colour the game gives it (preset_rgb: the shop swatch of data.rpf/data/dynamic_art/shop_swatches.zmt, or the
           garment preset of pedgarmentpresets_v2) and colour_tag (the colour word of the game's outfit data)
--hashdb   a checkout of NotHGM/gta6-hash-database (MIT): the drawable names (only rows with the game-files source),
           which give a drawable's garment model (type, body, number) and its fit words
--catalog  the game's item database (catalog_sp.zmt, decoded as tools/gen_gamenames.py reads it): per item its name
           label (the game's "clothing_style_NNNN") and its variant label ("clothing_color_variant_NNNN")
--fingers  tools/garmentfingers.mjs's output: per glove model the vertices on fingertip joints (fingerless when none)
--thumbs   the export's thumbnails (thumbs/<who>/<id>.webp): the colour of an item that has no swatch or preset, taken
           from its picture (the median of the garment's pixels), marked derived
--check    build and compare with engine/garmentfamilies.py; exit 1 when they differ (nothing written)

HOW THE GAME GROUPS A GARMENT (the evidence)
  - An item's internal name is garment_s01_<type>_<body>_<model>_<colour>[_<variant>]: the model number is the mesh, the
    colour number the texture or palette on it. Its drawables (3D files) are named <type>_<body>_<model>_<fit words>,
    and every colour of a model uses that model's drawables (the export finds the same drawable for each).
  - The game's ped data says the same: a drawable lists its item variants, each with its own texture remap
    (SixNG ped-parts: parts[].variants[] {item, tex_remap}).
  - The item database gives each item two labels: the name (clothing_style_NNNN, "Mayhem Racing Gloves") and the
    variant (clothing_color_variant_NNNN, "Black Skull Print & Orange"). Items sharing a name label are one product in
    the game's shops, shown with colour swatches (the shop swatch per item); one model can carry several products (71
    printed crop tees share one mesh), and one product can use a model per character.
  So a family here is (character, garment model, name label): the variants are its items. Items of a model with no
  name label (costume pieces) join the model's one product when it has just one, else form the model's own family.

THE MODEL of an item, the first that applies:
  1. its internal name (joaat-checked: the catalogue's 'n', outfitdata.NAMES, garmentdata.FOUND, equip.EXTRA_NAMES, or the
     export's hash_db name): '<type>_<body>_<model>'
  2. its drawable's name in the hash database (game-files rows): the same three parts
  3. its drawable hash alone ('d' + 8 hex digits), when the drawable has no name
  An item the export shows on a stand-in model (stand_in: its own model isn't in the game files) without an internal
  name is a family of its own ('i' + its hash).

COLOURS (and 'looks', the nearest colour word to the colour itself, for the search): the name, the first that applies: 'game' the variant label's English text (gamenames ITEMS / COLOURWAYS);
  'tag' the game's colour word for it in its outfit data (colour_tag); 'derived' the nearest of those same words to its
  colour, worked out here. The colour itself: 'swatch' (the game's shop swatch), 'preset' (the game's garment preset),
  'thumb' (derived from its picture) or none.
WORDS (what a family's mesh is, for the page to show and search): 'fingerless' (a glove model with no vertices on the
  fingertip joints, --fingers); 'long sleeves', 'short sleeves', 'sleeveless' (the sleeve word of a top's drawable name:
  long, short or cap, non; only where every drawable of the family agrees; 'mid' is left out, as tops named both
  "Long Sleeve" and short-sleeved have it).
"""
import argparse
import collections
import colorsys
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import equip  # noqa: E402
import featurelib as fl  # noqa: E402
import gamenames as GA  # noqa: E402
import garmentdata as G  # noqa: E402
import garmentnames as GN  # noqa: E402
import gen_gamenames  # noqa: E402
import itemcatalog as IC  # noqa: E402
import outfitdata as D  # noqa: E402

OUT = ROOT / 'engine' / 'garmentfamilies.py'
NAMED = re.compile(r'^garment_(?:s01_)?([a-z]+)_([mf]r1)_([0-9]{3})(?:_[a-z]+)?(?:_([0-9]{3}))?(?:_([0-9]{3}))?$')
DRAW = re.compile(r'^([a-z]+)_([mf]r1)_([0-9]{3})_([a-z0-9_]+)$')
WHO = {'L': 'lucia', 'J': 'jason'}
BODY = {'fr1': 'lucia', 'mr1': 'jason'}
CODE = {'lucia': 'L', 'jason': 'J'}
TOPS = re.compile(r'^(tshirt|shirt|sweatshirt|hoodie|jacket|basetops|tanktop|bodice)')
SLEEVE = {'long': 'long sleeves', 'short': 'short sleeves', 'cap': 'short sleeves', 'non': 'sleeveless'}
SKIP_SLOTS = {'hair', 'beard', 'head', 'lashes', 'body hair', 'body upper', 'body lower', 'eyes', 'teeth', 'brows'}
# the game's colour words (colour_tag), as sRGB, for the derived names
PALETTE = {'black': (30, 30, 30), 'white': (235, 235, 230), 'grey': (128, 128, 128), 'silver': (192, 192, 196),
           'red': (190, 30, 35), 'orange': (230, 120, 30), 'yellow': (230, 200, 40), 'gold': (200, 160, 60),
           'green': (50, 140, 60), 'olive': (110, 110, 50), 'khaki': (176, 150, 110), 'cream': (240, 230, 200),
           'brown': (110, 70, 40), 'blue': (40, 100, 200), 'navy': (30, 40, 80), 'purple': (120, 50, 150),
           'pink': (235, 140, 180)}


def _lab(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505, 0.2126 * r + 0.7152 * g + 0.0722 * b, \
        (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


LAB = {k: _lab(v) for k, v in PALETTE.items()}


def colour_word(rgb):
    """The nearest of the game's colour words to an sRGB colour (CIE Lab distance)."""
    lab = _lab(rgb)
    return min(LAB, key=lambda k: sum((a - b) ** 2 for a, b in zip(lab, LAB[k])))


def thumb_colour(path):
    """The median colour of a thumbnail's opaque pixels (the garment, not the transparent background), or None."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        im = Image.open(path).convert('RGBA').resize((64, 64))
    except OSError:
        return None
    px = [p[:3] for p in im.getdata() if p[3] > 200]
    if len(px) < 30:
        return None
    # the garment's shading darkens it: the median of the brighter half is closer to its colour
    px.sort(key=lambda p: sum(p))
    half = px[len(px) // 2:]
    return tuple(sorted(c[i] for c in half)[len(half) // 2] for i in range(3))


def hashdb_drawables(root):
    """{drawable hash: name} from the hash database's game-files rows (garment drawables only)."""
    out = {}
    for f in sorted(Path(root, 'data', 'community').glob('hashes_*.tsv')):
        for line in f.read_text('utf-8').splitlines():
            p = line.split('\t')
            if len(p) < 3 or 'game-files' not in p[2] or not re.fullmatch(r'[0-9a-f]{8}', p[0]):
                continue
            if DRAW.match(p[1]) and fl.joaat(p[1]) == int(p[0], 16):
                out[p[0]] = p[1]
    return out


def internal_names(manifest):
    """{item: internal name} of every name Save Garage holds, each joaat-checked."""
    cand = {}
    for g in manifest.get('garments', []):
        n = (g.get('hash_db') or {}).get('name')
        if n:
            cand.setdefault(g['item_id'], n)
    for h, n in {'%08x' % h: n for h, n in equip.EXTRA_NAMES.items()}.items():
        cand.setdefault(h, n)
    for h, v in G.FOUND.items():
        cand.setdefault(h, v[0])
    for h, n in D.NAMES.items():
        cand.setdefault(h, n)
    for e in IC.ITEMS:
        if e.get('n'):
            cand[e['id']] = e['n']
    return {h: n for h, n in cand.items() if NAMED.match(n) and fl.joaat(n) == int(h, 16)}


def rgb_hex(t):
    return '#%02x%02x%02x' % tuple(t)


def build(web3d, hashdb, catalog, fingers=None, thumbs=None):
    man = json.loads(Path(web3d, 'manifest.json').read_text('utf-8'))
    garments = man['garments']
    entry = {}                                                   # item -> its manifest entry (the page's choice: the first)
    for k, idx in man.get('garments_by_item', {}).items():
        w, h = k.split(':')
        e = next((garments[i] for i in idx if garments[i].get('character') == w and garments[i].get('item_id') == h), None)
        if e and e.get('kind') != 'body' and not e.get('strand_hair') and e.get('slot') not in SKIP_SLOTS:
            entry[h] = e
    names = internal_names(man)
    draws = hashdb_drawables(hashdb)
    _, rel = gen_gamenames.read_catalog(catalog)
    tips = (json.loads(Path(fingers).read_text('utf-8')).get('models') or {}) if fingers else {}

    items = {}                                                   # item -> who
    for e in IC.ITEMS:
        if e['l'] == 4 and e['k'] in ('clothing', 'piercing') and e['c'] in WHO:
            items[e['id']] = WHO[e['c']]
    for h, e in entry.items():
        items.setdefault(h, e['character'])
    # and every other garment Save Garage knows: the pieces of the bundled and story outfits, the names found by
    # hashing and the tested ones (garments.build), each alone or with its model's others where its name gives the model
    def garment(h):                                               # not a bare kind word, not a hair kit
        lab = GN.LABELS.get(h)
        return lab is not None and lab[4] != 'kind' and not lab[0].startswith('Hair')
    for o in D.OUTFITS:
        for g, _ in o['kits']:
            if garment(g):
                items.setdefault(g, o['who'])
    import garments
    for g in garments.build()['garments']:
        if len(g.get('who') or []) == 1 and garment(g['id']):
            items.setdefault(g['id'], g['who'][0])

    rows = {}
    for h, who in sorted(items.items()):
        e = entry.get(h) or {}
        m = NAMED.match(names.get(h, ''))
        draw = e.get('drawable_hash') if re.fullmatch(r'[0-9a-f]{8}', e.get('drawable_hash') or '') else None
        dn = DRAW.match(draws.get(draw, '')) if draw and not e.get('stand_in') else None
        if m:
            model, mfrom = '%s_%s_%s' % m.group(1, 2, 3), 'name'
        elif dn:
            model, mfrom = '%s_%s_%s' % dn.group(1, 2, 3), 'drawable'
        elif draw and not e.get('stand_in'):
            model, mfrom = 'd' + draw, 'drawable'
        else:
            model, mfrom = 'i' + h, 'alone'
        r = rel.get(int(h, 16)) or {}
        style = '%08x' % r[gen_gamenames.NAME][0] if r.get(gen_gamenames.NAME) else None
        # the colour: the game's swatch or preset, else the picture's
        rgb, rfrom = None, None
        if isinstance(e.get('preset_rgb'), list) and len(e['preset_rgb']) == 3:
            rgb = tuple(e['preset_rgb'])
            rfrom = 'swatch' if e.get('colour_source') == 'shop swatch' else 'preset' if e.get('colour_source') in ('preset', None) else 'derived'
        elif thumbs:
            t = thumb_colour(Path(thumbs, who, h + '.webp'))
            if t:
                rgb, rfrom = t, 'thumb'
        gi = GA.ITEMS.get(h)
        if gi and gi[1]:
            colour, cfrom = gi[1], 'game'
        elif GA.COLOURWAYS.get(h):
            colour, cfrom = GA.COLOURWAYS[h], 'game'
        elif e.get('colour_tag') in PALETTE:
            colour, cfrom = e['colour_tag'], 'tag'
        elif rgb:
            colour, cfrom = colour_word(rgb), 'derived'
        else:
            colour, cfrom = None, None
        dname = draws.get(draw) if draw and not e.get('stand_in') else None
        rows[h] = {'who': who, 'model': model, 'mfrom': mfrom, 'style': style, 'draw': dname, 'drawh': draw if not e.get('stand_in') else None,
                   'colour': colour, 'cfrom': cfrom, 'rgb': rgb_hex(rgb) if rgb else None, 'rfrom': rfrom,
                   'looks': colour_word(rgb) if rgb else None}

    # the families: a model's products (name labels); unlabelled items join a model's one product
    styles = collections.defaultdict(set)
    for h, r in rows.items():
        if r['style']:
            styles[(r['who'], r['model'])].add(r['style'])
    for h, r in rows.items():
        st = styles.get((r['who'], r['model']), set())
        s = r['style'] or (next(iter(st)) if len(st) == 1 else None)
        r['key'] = '%s:%s%s' % (CODE[r['who']], r['model'], ':' + s if s else '')
        r['fstyle'] = s

    fams = {}
    for h, r in sorted(rows.items()):
        f = fams.setdefault(r['key'], {'who': r['who'], 'model': r['model'] if r['model'][0] not in 'di' else None,
                                       'style': r['fstyle'], 'name': None, 'items': [], 'draws': set(), 'drawh': set()})
        f['items'].append(h)
        if r['draw']:
            f['draws'].add(r['draw'])
        if r['drawh']:
            f['drawh'].add(r['drawh'])
        gi = GA.ITEMS.get(h)
        if gi and not f['name']:
            f['name'] = gi[0]
    for k, f in fams.items():
        words = []
        t = (f['model'] or '').split('_')[0] or next((DRAW.match(d).group(1) for d in f['draws']), '')
        if TOPS.match(t) and f['draws']:
            sl = {next((SLEEVE[w] for w in DRAW.match(d).group(4).split('_') if w in SLEEVE), None) for d in f['draws']}
            if len(sl) == 1 and None not in sl:
                words.append(sl.pop())
        tp = [tips[d] for d in f['drawh'] if d in tips]
        if tp and all(x['total'] and x['tips'] / x['total'] < 0.01 for x in tp):
            words.append('fingerless')
        f['words'] = words
        f['type'] = t or None
        # the variants in the game's order: the colour number of the internal name, then the hash
        def order(h):
            m = NAMED.match(names.get(h, ''))
            return (int(m.group(4)) if m and m.group(4) else 999, int(m.group(5)) if m and m.group(5) else 0, h)
        f['items'].sort(key=order)
    return fams, rows


def render(fams, rows):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garment families: every garment the page shows, grouped the way the game groups it (one garment model and style, its
colours as variants). Generated by tools/gen_garmentfamilies.py (its docstring has the evidence); do not edit.

DISPLAY ONLY: the page shows a family once with its colours as swatches. The editors still write each variant's own item
hash, and nothing that checks or writes a save reads this table (tests/test_garmentfamilies.py).

FAMILIES: key -> [who, model, type, style, name, words, items]. key: '<L|J>:<model>[:<style>]', stable across builds;
  model '<type>_<body>_<number>' (from the item's joaat-checked internal name or its drawable's name), 'd'+drawable hash
  (a drawable with no name) or 'i'+item hash (a stand-in model: the item alone); style the game's name label (8 hex
  digits) or null; name the game's English name of the style or null; words what the mesh is ('fingerless', 'long
  sleeves', 'short sleeves', 'sleeveless'); items its variants in the game's colour order.
VARIANTS: item -> [key, colour, colour from, rgb, rgb from, looks]. colour from: 'game' (the game's name of this variant),
  'tag' (the game's colour word for it in its outfit data) or 'derived' (Save Garage's nearest colour word to its
  colour). rgb '#rrggbb' or null; rgb from 'swatch' (the game's shop swatch), 'preset' (the game's garment preset),
  'thumb' or 'derived' (worked out from its picture or its name). looks: Save Garage's nearest colour word to the rgb
  (derived, for the search: "white gloves" finds a glove the game calls khaki that looks off-white), or null.
"""
'''
    body = 'FAMILIES = {\n' + ''.join('    %s: %s,\n' % (json.dumps(k), json.dumps(
        [f['who'], f['model'], f['type'], f['style'], f['name'], f['words'], f['items']], ensure_ascii=False).replace('null', 'None'))
        for k, f in sorted(fams.items())) + '}\n'
    body += '\nVARIANTS = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(
        [r['key'], r['colour'], r['cfrom'], r['rgb'], r['rfrom'], r['looks']], ensure_ascii=False).replace('null', 'None'))
        for h, r in sorted(rows.items())) + '}\n'
    tail = '''

def family(h):
    """The family of an item (int or 8 hex digits): {key, who, model, type, style, name, words, items}, or None."""
    v = VARIANTS.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff))
    if not v:
        return None
    f = FAMILIES[v[0]]
    return {'key': v[0], 'who': f[0], 'model': f[1], 'type': f[2], 'style': f[3], 'name': f[4], 'words': f[5], 'items': f[6]}


def for_page():
    """The table as the page reads it (items.catalog 'families'): {'keys': [family key], 'fams': [[who, name, words]]
    (in the order of keys), 'vars': {item: [family index, colour, colour from ('g' game, 't' tag, 'd' derived), rgb,
    rgb from, looks]}}, the items family by family in the game's colour order."""
    keys = sorted(FAMILIES)
    at = {k: i for i, k in enumerate(keys)}
    out = {}
    for k in keys:
        for h in FAMILIES[k][6]:
            v = VARIANTS[h]
            out[h] = [at[k], v[1], (v[2] or '')[:1] or None, v[3], v[4], v[5]]
    return {'keys': keys, 'fams': [[FAMILIES[k][0], FAMILIES[k][4], FAMILIES[k][5]] for k in keys], 'vars': out}
'''
    return head + body + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--web3d', required=True, type=Path)
    ap.add_argument('--hashdb', required=True, type=Path)
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--fingers', type=Path)
    ap.add_argument('--thumbs', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    fams, rows = build(a.web3d, a.hashdb, a.catalog, a.fingers, a.thumbs)
    multi = [f for f in fams.values() if len(f['items']) > 1]
    print('families', len(fams), 'with 2+ colours', len(multi), 'variants', len(rows),
          'in families of 2+', sum(len(f['items']) for f in multi))
    print('model from', dict(collections.Counter(r['mfrom'] for r in rows.values())))
    print('colour names from', dict(collections.Counter(r['cfrom'] for r in rows.values())))
    print('colours from', dict(collections.Counter(r['rfrom'] for r in rows.values())))
    print('words', dict(collections.Counter(w for f in fams.values() for w in f['words'])))
    text = render(fams, rows)
    if '—' in text:
        raise SystemExit('an em dash in the table')
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == text
        print('same' if same else 'differs')
        raise SystemExit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('wrote', OUT)


if __name__ == '__main__':
    main()
