# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/gamenames.py: the game's own names (its English text) for the items and vehicles Save Garage holds
without one, read from the game's item database. DISPLAY ONLY, like garmentnames.py.

    python3 -I tools/gen_gamenames.py --catalog <catalog_sp.zmt> --text <text dir> --vehicles <vehicles.json> [--check]

--catalog   the game's single-player item database, story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt, as
            vicerpf (MIT) writes it decoded (a PSO file, "PSIN"):
              vicerpf cat pack/story000/story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt > catalog_sp.zmt
--text      the folder of the game's English text tables as JSON (label hash -> text), as `vicerpf convert` writes
            data.rpf/data/lang/american_final.rpf; the idb_*.json tables (the item database's text) are read
--vehicles  vehicles.json as SixNG (GPL-3.0) `sixng vehicles` writes it: per model hash its display_name, the game's
            text for the model's name
--check     build and compare with engine/gamenames.py; exit 1 when they differ (nothing written)
The game files are read as data at run time and never copied: only the names below come out of them.

THE LINK (item id -> its text)
  The item database's root holds two maps keyed by item id: the items (0622eda3, each with its type ca2065a9) and the
  item's relations (50b297c8): a list of {relation kind 3165b05d, targets 33429e55}. Two kinds point at text labels:
    1e32a1bb  the item's name                ("Pajama T-Shirt", "Kozlov Hind", "Nose Ring")
    73186832  the name of this very variant  ("Cream Bunny Print", "Kozlov Hind", "Silver")
  For gear the two are the same text; for garments the second is the colour or print. A name here is the first, and
  the variant in brackets when it differs: "Pajama T-Shirt (Cream Bunny Print)".
  The check: every one of the 393 game texts the catalogue already has (itemcatalog 't': weapons, kits, attachments,
  camos, finishes, hair colours) is its item's 73186832 text, and the hash database names the clothing labels
  clothing_style_NNNN and clothing_color_variant_NNNN, the tables' own keys.

WHAT IS NAMED
  ITEMS: the items Save Garage knows (the catalogue, the bundled outfits' pieces, garmentdata.FOUND, garments.EVIDENCE,
    itemnames.ITEM_NAMES, the compendium's seen weapons and, 1.52.0, hairdata's hair styles and colours) that have a name in the game's item database, except those
    whose name itemnames.ITEM_LABELS (Save Garage's table of the game's item names) already holds. Lucia's and Jason's
    garments and cosmetics, weapons, weapon kits and parts, vehicle parts; the game's item database only holds items the
    player can own. The catalogue's own game text ('t') still comes first where it has one (it is the same text: see
    THE LINK).
  COLOURWAYS: the same items whose name label has no text but whose variant label has ("Black Satin").
  VEHICLES: models of garagedata.MODELS and the compendium whose Save Garage label is missing or is the model name,
    named by vehicles.json's display_name.
"""
import argparse
import collections
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import compendium  # noqa: E402
import featurelib as fl  # noqa: E402
import garagedata  # noqa: E402
import garmentdata as G  # noqa: E402
import garments  # noqa: E402
import gamelabels  # noqa: E402
import hairdata  # noqa: E402
import itemcatalog as IC  # noqa: E402
import itemnames  # noqa: E402
import outfitdata as D  # noqa: E402
import statnames  # noqa: E402

OUT = ROOT / 'engine' / 'gamenames.py'
ITEMS_MAP, RELATIONS_MAP = 0x0622eda3, 0x50b297c8        # root members: the items, the items' relations
KEY, VALUE, ID, TYPE = 0x6098a50e, 0x063fa3f2, 0xe9806307, 0xca2065a9
REL_LIST, REL_KIND, REL_TARGETS = 0xc9b8217d, 0x3165b05d, 0x33429e55
NAME, VARIANT = 0x1e32a1bb, 0x73186832                    # relation kinds: the item's name, its variant's name
ITEM_MAP_FIELD = 0xc53812ff                               # the map inside the items member


# ---------------------------------------------------------------- the PSO file (little-endian "LSCH" form)
def _u(fmt, d, o):
    return struct.unpack_from(fmt, d, o)[0]


class Pso:
    """Just enough of a PSO reader for the item database: sections, schema, blocks, pool references."""
    SIZES = {0x01: 1, 0x10: 1, 0x11: 1, 0x12: 2, 0x13: 2, 0x14: 4, 0x15: 4, 0x4d: 4, 0x21: 4, 0x65: 4,
             0x16: 8, 0x17: 8, 0x4f: 8, 0x08: 8, 0x07: 8, 0x0c: 8, 0x52: 16, 0x5c: 16, 0x71: 24}

    def __init__(self, d):
        if d[:4] != b'PSIN':
            raise SystemExit('--catalog is not a decoded PSO file (no PSIN magic)')
        sec, o = {}, 0
        while o + 8 <= len(d):
            size = _u('>I', d, o + 4)
            if size < 8 or o + size > len(d):
                break
            sec[d[o:o + 4]] = (o + 8, size - 8)
            o += size
        pi, pl = sec[b'PSIN']
        si, sl = sec[b'LSCH']
        self.d = d[pi - 8:pi + pl]
        s = d[si:si + sl]
        heads, k = [], 0
        while k + 32 <= len(s) and s[k + 16:k + 24] == b'\xaa' * 8:
            heads.append((_u('<Q', s, k) & 0xffffffff, _u('<I', s, k + 24), _u('<H', s, k + 30)))
            k += 32
        self.structs = {}
        for h, size, count in heads:
            members = [dict(hash=_u('<I', s, k + 16 * i), off=_u('<I', s, k + 16 * i + 4), ty=s[k + 16 * i + 8],
                            ref=_u('<H', s, k + 16 * i + 10), extra=_u('<I', s, k + 16 * i + 12)) for i in range(count)]
            k += 16 * count
            self.structs[h] = (size, members)
        table, o = [], 8
        while o + 16 <= len(self.d) and self.d[o + 8:o + 16] == b'\xaa' * 8:
            table.append((_u('<I', self.d, o), _u('<I', self.d, o + 4)))
            o += 16
        self.blocks = []
        for h, n in table:
            o = (o + 15) & ~15
            self.blocks.append((h, n, o))
            o += n
        ri, _ = sec[b'LRSC']
        self.root = _u('<I', d, ri + 0x10)

    def ptr(self, v):
        """A pool reference -> (struct hash of its block, offset), or None."""
        b, off = v & 0xfff, v >> 20
        if not 1 <= b <= len(self.blocks):
            return None
        h, n, o = self.blocks[b - 1]
        return (h, o + off) if off < n else None

    def size(self, m):
        return self.structs.get(m['extra'], (0,))[0] if m['ty'] == 0x05 else self.SIZES.get(m['ty'], 0)

    def value(self, members, m, p):
        t, d = m['ty'], self.d
        if t in (0x4d, 0x15, 0x65):
            return _u('<I', d, p)
        if t == 0x05:
            return self.obj(m['extra'], p)
        if t in (0x52, 0x5c):                                  # arrays: (pointer, count) or (count, pointer)
            n, r = (_u('<H', d, p + 8), self.ptr(_u('<Q', d, p))) if t == 0x52 else (_u('<I', d, p), self.ptr(_u('<Q', d, p + 8)))
            el = members[m['ref']]
            es = self.size(el)
            return [self.value(members, el, r[1] + i * es) for i in range(n)] if r and es else []
        if t == 0x71:                                          # map: entries {key, value} in one block
            n, r = _u('<H', d, p + 16), self.ptr(_u('<Q', d, p + 8))
            if not r:
                return []
            es = self.structs[r[0]][0]
            return [self.obj(r[0], r[1] + i * es) for i in range(n)]
        return None                                            # other types: not needed here

    def obj(self, h, p):
        if h not in self.structs:
            return None
        _, members = self.structs[h]
        return {m['hash']: self.value(members, m, p + m['off']) for m in members if m['hash'] != 0x100}

    def root_obj(self):
        h, _, o = self.blocks[self.root - 1]
        return self.obj(h, o)


def read_catalog(path):
    """({item id: type}, {item id: {relation kind: [label hashes]}}) of the item database."""
    root = Pso(Path(path).read_bytes()).root_obj()
    types = {e[KEY]: e[VALUE][TYPE] for e in root[ITEMS_MAP][ITEM_MAP_FIELD]}
    rel = {}
    for e in root[RELATIONS_MAP]:
        rel[e[KEY]] = {r[REL_KIND]: r[REL_TARGETS] for r in e[VALUE][REL_LIST]}
    return types, rel


CASE = re.compile(r'~case_lower~(.*?)~case_end~')


def clean(t):
    """The text as shown: the game's case markup applied ("10~case_lower~s~case_end~ Rims" -> "10s Rims")."""
    t = CASE.sub(lambda m: m.group(1).lower(), t)
    if '~' in t:
        raise SystemExit('text markup not handled: %r' % t)
    return t.strip()


def read_text(folder):
    """{label hash: text} of the idb_*.json tables (the item database's text); a label with two texts stops the run."""
    out = {}
    for f in sorted(Path(folder).glob('idb_*.json')):
        for k, v in json.loads(f.read_text('utf-8')).items():
            try:
                h = int(k, 16)
            except ValueError:
                continue                                       # a key stored as text (idb_shop_menu 'windows')
            if out.get(h, v) != v:
                raise SystemExit('label %08x has two texts: %r, %r' % (h, out[h], v))
            out[h] = v
    return out


def known_items():
    """The item ids Save Garage knows."""
    have = {int(e['id'], 16) for e in IC.ITEMS}
    have |= {int(h, 16) for h in [g for o in D.OUTFITS for g, _ in o['kits']] + list(G.FOUND) + list(garments.EVIDENCE)}
    have |= set(hairdata.STYLES) | set(hairdata.COLOURS)       # 1.52.0: the hair kits storyhair can find
    have |= {fl.joaat(n) for n in list(itemnames.ITEM_NAMES) + [n for n in statnames.QUALIFIER_NAMES
                                                               if n.startswith(('weaponspec_', 'weaponkit_'))]}
    return have | set(compendium.SEEN[compendium.T_WEAPONS])


def build(catalog, text, vehicles):
    _, rel = read_catalog(catalog)
    words = read_text(text)
    items, colourways, kept = {}, {}, 0
    for h in sorted(known_items()):
        r = rel.get(h) or {}
        name = next((clean(words[x]) for x in r.get(NAME, []) if words.get(x)), None)
        variant = next((clean(words[x]) for x in r.get(VARIANT, []) if words.get(x)), None)
        if not name and r.get(NAME):
            if variant:
                colourways['%08x' % h] = variant               # 1.52.0: its name's label has no text, its colour has
            continue                                           # a colour alone is no name
        name = name or variant                                 # gear with only a variant label ("Riser Wood")
        if not name:
            continue
        variant = variant if variant != name else None
        shown = name + (' (%s)' % variant if variant else '')
        if itemnames.ITEM_LABELS.get(h) in (shown, name):
            kept += 1                                          # Save Garage's table of game names has this text
            continue
        items['%08x' % h] = [name, variant]
    vj = {int(v['model_hash'], 16): v.get('display_name') for v in json.loads(Path(vehicles).read_text('utf-8'))['vehicles']}
    cars = {}
    models = {m[1]: (m[0], m[3]) for m in garagedata.MODELS}        # the Garage's models, then the compendium's
    for n in statnames.QUALIFIER_NAMES:                                # (read from the sources, not from the
        if n.endswith('_base_spec'):                                   # compendium's labels, which use gamenames)
            models.setdefault(fl.joaat(n[:-len('_base_spec')]), (n[:-len('_base_spec')], gamelabels.QUALIFIER_LABELS.get(fl.joaat(n))))
    for h, (label, _) in compendium.UNNAMED.items():
        models.setdefault(h, (None, label))
    for mh, (model, label) in sorted(models.items()):
        if label and label != model:
            continue
        if vj.get(mh):
            cars['%08x' % mh] = clean(vj[mh])
    return items, cars, kept, colourways


def render(items, cars, colourways=None):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The game's own names for items and vehicles Save Garage had no game text for. Generated by tools/gen_gamenames.py
from the game's item database and English text (the owner's game files, read at run time); do not edit.

DISPLAY ONLY: names for people to read (garmentnames, items.catalog, compendium, hashnames, garage). Nothing that checks
or writes a save reads them (guns.py, which offers to copy only named guns, doesn't; tests/test_gamenames.py).

ITEMS: item hash -> [name, variant]: the item's name in the game's text and the name of this very variant (a garment's
  colour or print), null where it is the same; text(h) gives "Pajama T-Shirt (Cream Bunny Print)".
VEHICLES: model hash -> the game's name for a model whose Save Garage label was missing or its model name.
COLOURWAYS (1.52.0): item hash -> the game's name of the item's colour or print ("Black Satin") for the items whose name
  label has no text in the game (the item database links one, but no text table holds it): garmentnames puts it in
  brackets after Save Garage's own words for the garment ("Dress trousers (Black Satin)").
"""
'''
    body = 'ITEMS = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(v, ensure_ascii=False).replace('null', 'None'))
                                   for h, v in sorted(items.items())) + '}\n'
    body += '\nVEHICLES = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(v, ensure_ascii=False))
                                         for h, v in sorted(cars.items())) + '}\n'
    body += '\nCOLOURWAYS = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(v, ensure_ascii=False))
                                           for h, v in sorted((colourways or {}).items())) + '}\n'
    tail = '''

def text(h):
    """The game's name of an item (int or 8 hex digits), its variant in brackets, or None."""
    p = ITEMS.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff))
    return (p[0] + (' (%s)' % p[1] if p[1] else '')) if p else None


def colourway(h):
    """The game's name of an item's colour or print where the item's own name has no text (COLOURWAYS), or None."""
    return COLOURWAYS.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff))


def vehicle(h):
    """The game's name of a vehicle model (int or 8 hex digits), or None."""
    return VEHICLES.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff))
'''
    return head + body + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--text', required=True, type=Path)
    ap.add_argument('--vehicles', required=True, type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    items, cars, kept, colourways = build(a.catalog, a.text, a.vehicles)
    kinds = {int(e['id'], 16): e['k'] for e in IC.ITEMS}
    print('items named', len(items), dict(collections.Counter(kinds.get(int(h, 16), 'other') for h in items)),
          '(%d more already in itemnames.ITEM_LABELS)' % kept)
    print('vehicles named', len(cars), cars)
    print('colourways', len(colourways), '(items whose name label has no text)')
    for ch in ('L', 'J', 'LJ'):
        print('  garments for', ch, sum(1 for e in IC.ITEMS if e['c'] == ch and e['k'] == 'clothing' and e['id'] in items))
    text = render(items, cars, colourways)
    if '\u2014' in text:
        raise SystemExit('an em dash in the names')
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == text
        print('up to date' if same else 'engine/gamenames.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('wrote', OUT, len(text), 'bytes')


if __name__ == '__main__':
    main()
