# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds the tables of the short share codes (1.57.0: outfit codes SG2-L-/SG2-J-, vehicle codes SGV2-, Studio preset
codes SGP3-; engine/sharecode2.py, docs/outfit-share.md, docs/vehicle-share.md):

    engine/sharecode2_data.py   every table, for the engine
    ui/sharecode2-data.js       the tables the page needs (outfits and presets), the same values

    python3 -I tools/gen_sharecode2_data.py [--check]

--check  build and compare with the two files; exit 1 when they differ (nothing written)

A code names a garment, a StateName, an outfit name, a model, a configuration preset, a part word, a row item, a slot
suffix or a Mod shop list by its index in one of these tables, which is what makes it short (a garment costs 14 bits
instead of 32). A code has to read the same in every later Save Garage, so the tables are APPEND-ONLY: this tool reads
the tables already written, keeps every entry where it is, and appends what Save Garage's data has gained since, at the
end. When anything was appended it adds a table set to VERSIONS, the length of every table at that point. A code names
its table set (its first field), so a later Save Garage reads an old code with the tables as they were, and an older
Save Garage refuses a code that needs a newer set (share_version) instead of reading it wrongly. A value no table has
goes in whole (32 bits), so nothing is ever lost: a table only makes codes shorter. Never reorder, never remove, never
edit an entry; tests/test_sharecode2.py pins the CRC-32 of every table of set 1.

WHAT GOES IN (only Save Garage's own data modules, never a save)
  GARMENTS  every garment and outfit piece the catalogue, the game's item database, the wear states, the bundled and
            story outfits and the try-on pieces know (itemcatalog, garmentnames, gamewardrobeitems, wearstates,
            outfitdata, outfiteditor.STORY, tryonpieces, npcgarments, garmentdata.FOUND); the most used first
  STATES    every StateName of those outfits and wear states, and every one with a known word (equip.STATES)
  LABELS    every outfit name (WardrobeName) the bundled and story outfits use, and the game's "Outfit"
  MODELS    every vehicle model of garage.MODELS, by hash
  PRESETS   every configuration preset and look key of the standouts, recipes and looks
  WORDS     the part words of the build and mod data that vehicleshare_data.WORDS (SGV1, frozen) doesn't have
            (vehicle codes use vehicleshare_data.WORDS and then these)
  ITEMS     the same for child-row items (vehicleshare_data.ITEMS, then these)
  SUFFIXES  the Mod shop slot suffixes vehicleshare_data.SUFFIXES doesn't have (vehicle codes: SUFFIXES, then these)
  ROWITEMS  (part word, mod-shop item, slot suffix): the item the Mod shop puts under a car for a part word in a slot
            (garagemods.ITEM, garagemods.MODS); a vehicle code names such a row's item by the car's own word
  PSLOTS    the Mod shop lists a Studio preset names (joaat of garagemods' slot names and the loose lists)
  PARTS     every option and stock word of every Mod shop list (garagemods.MODS, LOOSE), the most offered first
"""
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_PY = ROOT / 'engine' / 'sharecode2_data.py'
OUT_JS = ROOT / 'ui' / 'sharecode2-data.js'
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))

M32 = 0xffffffff
# the tables, in the order the files list them; 'js' marks the ones the page needs
TABLES = ('garments', 'states', 'labels', 'models', 'presets', 'words', 'items', 'suffixes', 'rowitems', 'pslots', 'parts')
JS_TABLES = ('garments', 'states', 'labels', 'models', 'pslots', 'parts')


def _h(x):
    return x if isinstance(x, int) else int(x, 16)


def ranked(counter):
    return [x for x, _ in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))]


def fresh():
    """{table: [values]} from Save Garage's data as it is now, each in its order (before append-only merging)."""
    import equip
    import garage as g
    import garagelooks as gl
    import garagemods as gm
    import garmentdata as gmd
    import garmentnames as gn
    import gamewardrobeitems as gw
    import itemcatalog as ic
    import money
    import npcgarments as ng
    import outfitdata as od
    import outfiteditor as oe
    import outfits
    import standout
    import standoutdata as sd
    import tryonpieces as tp
    import vehicleshare_data as vd
    import wearstates as ws
    import gen_vehicleshare_data as gv

    garments, states, labels = Counter(), Counter(), Counter()
    import barberdata as bd
    import charlooksdata as cld
    import hairdata as hd
    import moddedlooks as ml
    import storyhair as sh
    outfit_lists = list(od.OUTFITS) + [o for who in ('lucia', 'jason') for o in oe.STORY.get(who, ())] + list(ml.LOOKS)
    for p in cld.PRESETS:                                  # character looks (1.57.0): a whole look, kits in an outfit slot
        outfit_lists.append({'kits': [k for part in ('face', 'hair', 'body', 'outfit') for k in p.get(part) or ()]})
    for o in outfit_lists:
        for gmt, st in o.get('kits') or ():
            garments[_h(gmt)] += 4
            states[_h(st)] += 4
        if o.get('label'):
            labels[_h(o['label'])] += 4
    for who in ws.GAME:
        for item, (kind, sts) in ws.GAME[who].items():
            garments[item] += 2 if kind == 'item' else 1
            for s in sts:
                states[s] += 1
    for src in ([i['id'] for i in ic.ITEMS if i['k'] in ('clothing', 'piercing', 'attachment', 'hair', 'nail_polish')],
                list(gn.LABELS), list(gw.GAME_ITEMS), list(tp.BY_ID), list(ng.WORN_BY), list(ng.SAME_MODEL), list(gmd.FOUND),
                [k for who in cld.OWN for k in cld.OWN[who]], list(cld.ROLES),
                [x[0] for x in sh.STYLES + sh.JASON_STYLES + sh.BEARDS + sh.BROWS + sh.LASHES + sh.NPC_STYLES],
                list(bd.ALL_STYLES) + list(bd.ALL_COLOURS) + list(bd.ALL_BEARDS) + list(bd.ALL_BEARD_COLOURS),
                list(hd.STYLES) + list(hd.COLOURS)):
        for x in src:
            garments[_h(x)] += 1
    for s in equip.STATES:
        states[s] += 1
    for x in list(oe.BUNDLED_LABELS) + [_h(x) for x in od.SHOWN_LABELS] + list(outfits.LABEL_NAMES) + [_h(oe.GENERIC)]:
        labels[_h(x)] += 1
    labels[_h(oe.GENERIC)] += 1000                         # the game's "Outfit", on most shared outfits
    for c in (garments, states, labels):
        c.pop(0, None)

    models = sorted(h & M32 for h in g.MODELS)
    presets = Counter()
    for (mh, key), r in list(sd.RECIPES.items()) + list(gl.LOOKS.items()):
        presets[r['saved_preset'] & M32] += 2
        presets[key & M32] += 1
    for p in standout.BY_PRESET:
        presets[p & M32] += 1
    presets.pop(0, None)

    w_now, i_now, _ = gv.tables()
    old_w, old_i = set(vd.WORDS), set(vd.ITEMS)
    words = [w for w in w_now if w not in old_w]
    items = [i for i in i_now if i not in old_i]
    sfx = []
    for mh, slots in sorted(gm.MODS.items()):
        for s in slots:
            if s not in vd.SUFFIXES and s not in sfx:
                sfx.append(s)
    rowitems = []
    seen = set()
    for mh, slots in sorted(gm.MODS.items()):
        for s, (opts, stock, _) in slots.items():
            for w in gm.words(stock) + gm.words(opts):
                it = gm.ITEM.get(w)
                if it is not None and (w, it & M32, s) not in seen:
                    seen.add((w, it & M32, s))
                    rowitems.append((w, it & M32, s))
    rowitems.sort(key=lambda x: (x[2], x[0], x[1]))

    pslots = Counter()
    for name, _ in gm.SLOTS:
        pslots[money.joaat(name) & M32] += 2
    for name in gm.LOOSE:
        pslots[money.joaat(name) & M32] += 1
    for slots in gm.MODS.values():
        for s in slots:
            pslots[money.joaat(s) & M32] += 1
    parts = Counter()
    for slots in gm.MODS.values():
        for opts, stock, _ in slots.values():
            for w in set(gm.words(opts) + gm.words(stock)):
                parts[w] += 1
    for x in gm.LOOSE.values():
        for w in gm.words(x):
            parts[w] += 1
    parts.pop(0, None)
    return {'garments': ranked(garments), 'states': ranked(states), 'labels': ranked(labels), 'models': models,
            'presets': ranked(presets), 'words': words, 'items': items, 'suffixes': sfx, 'rowitems': rowitems,
            'pslots': ranked(pslots), 'parts': ranked(parts)}


def current():
    """The tables and VERSIONS as engine/sharecode2_data.py has them now ({} and [] when it doesn't exist yet)."""
    if not OUT_PY.exists():
        return {t: [] for t in TABLES}, []
    ns = {}
    exec(compile(OUT_PY.read_text('utf-8'), str(OUT_PY), 'exec'), ns)
    return {t: list(ns['TABLES'][t]) for t in TABLES}, [dict(v) for v in ns['VERSIONS']]


def merged():
    have, versions = current()
    now = fresh()
    grew = False
    out = {}
    for t in TABLES:
        old = have[t]
        known = set(old)
        add = [x for x in now[t] if x not in known]
        out[t] = old + add
        grew = grew or bool(add)
    if grew or not versions:
        versions.append({t: len(out[t]) for t in TABLES})
    return out, versions


def crc(values):
    b = b''.join(struct.pack('<I', v) if isinstance(v, int) else ('%08x%08x%s' % v).encode() for v in values)
    return zlib.crc32(b) & M32


def blob(values, indent='    '):
    h = ''.join('%08x' % v for v in values)
    return '\n'.join("%s'%s'" % (indent, h[k:k + 112]) for k in range(0, len(h), 112)) or "%s''" % indent


def render_py(tables, versions):
    import vehicleshare_data as vd
    names = list(vd.SUFFIXES) + list(tables['suffixes'])
    assert len(names) < 256
    rh = ''.join('%08x%08x%02x' % (w, i, names.index(s)) for w, i, s in tables['rowitems'])
    rows = '\n'.join("    '%s'" % rh[k:k + 108] for k in range(0, len(rh), 108)) or "    ''"
    sfx = '\n'.join('    %r,' % s for s in tables['suffixes'])
    hexes = '\n'.join('%s_HEX = (\n%s\n)' % (t.upper(), blob(tables[t])) for t in TABLES if t not in ('rowitems', 'suffixes'))
    vers = '\n'.join('    %r,' % ({t: v[t] for t in TABLES},) for v in versions)
    crcs = '\n'.join("    '%s': 0x%08x," % (t, crc(tables[t][:versions[0][t]]) if t != 'suffixes' else zlib.crc32('\n'.join(tables[t][:versions[0][t]]).encode()) & M32) for t in TABLES)
    return '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
# Generated by tools/gen_sharecode2_data.py from Save Garage's own data; APPEND-ONLY, never edit or reorder.
"""The tables of the short share codes (SG2 outfit codes, SGV2 vehicle codes, SGP3 Studio preset codes;
engine/sharecode2.py). Data only. ui/sharecode2-data.js holds the same values of the tables the page needs.

A code names a value by its index in one of these tables. VERSIONS lists the table sets: set n (1-based) is the first
VERSIONS[n - 1][table] entries of each table. A code says which set it was written with, so entries are only ever
appended (with a new set), never moved or changed: tests/test_sharecode2.py pins SET1_CRC.

%s"""

VERSIONS = (
%s
)
SET1_CRC = {
%s
}
%s
SUFFIXES = (
%s
)
ROWITEMS_HEX = (
%s
)


def _u32(x):
    x = ''.join(x)
    return tuple(int(x[k:k + 8], 16) for k in range(0, len(x), 8))


TABLES = {t: _u32(globals()[t.upper() + '_HEX']) for t in ('garments', 'states', 'labels', 'models', 'presets', 'words', 'items',
                                                           'pslots', 'parts')}
TABLES['suffixes'] = SUFFIXES
_ALL_SUFFIXES = __import__('vehicleshare_data').SUFFIXES + SUFFIXES   # a row item's suffix: its index in these
_R = ''.join(ROWITEMS_HEX)
TABLES['rowitems'] = tuple((int(_R[k:k + 8], 16), int(_R[k + 8:k + 16], 16), _ALL_SUFFIXES[int(_R[k + 16:k + 18], 16)])
                           for k in range(0, len(_R), 18))
''' % ('\n'.join('%s: %d' % (t, len(tables[t])) for t in TABLES), vers, crcs, hexes, sfx, rows)


def render_js(tables, versions):
    parts = ',\n'.join("    %s: '%s'" % (t, ''.join('%08x' % v for v in tables[t])) for t in JS_TABLES)
    vers = json.dumps([{t: v[t] for t in JS_TABLES} for v in versions])
    return '''// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Generated by tools/gen_sharecode2_data.py from Save Garage's own data; APPEND-ONLY, never edit or reorder.
// The tables of the short share codes the page writes and reads (SG2 outfit codes, SGP3 Studio preset codes;
// ui/sharecode2.js), each a string of 8-hex-digit values: the same values as engine/sharecode2_data.py. A code names a
// value by its index; VERSIONS[n - 1] is how long each table is in table set n.
(() => {
  const D = {
    versions: %s,
%s
  };
  if (typeof window !== 'undefined') window.SGShareData = D;
  if (typeof module !== 'undefined' && module.exports) module.exports = D;
})();
''' % (vers, parts)


def main(argv):
    tables, versions = merged()
    py, js = render_py(tables, versions), render_js(tables, versions)
    if '--check' in argv:
        same = OUT_PY.exists() and OUT_PY.read_text('utf-8') == py and OUT_JS.exists() and OUT_JS.read_text('utf-8') == js
        print('same' if same else 'differs (a new table set would be appended)')
        return 0 if same else 1
    OUT_PY.write_text(py, encoding='utf-8')
    OUT_JS.write_text(js, encoding='utf-8')
    print('wrote', OUT_PY, OUT_JS, 'sets', len(versions), {t: len(tables[t]) for t in TABLES})
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
