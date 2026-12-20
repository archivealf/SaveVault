# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/teleportdata.py, the places teleport.py offers, from decrypted game-written saves.

    python3 tools/gen_teleportdata.py <save or folder> [<save or folder> ...]

Every JSAV file found (a file starting with 'JSAV') is read once (by content). Two kinds of place come out of them:
  * save spots: ScriptInitialSpawn's LastSavePosition, where the game itself loaded a player in. A save made next to
    a sce_sys/param.sfo gives its mission title (the SUBTITLE, without '(Autosave)'), which names the spot.
  * ground points: the Position of each Robbery LocationRecords entry (section 3a4cbf5d), outside or inside a place
    the game recorded a crime at, with the kind of place ($0xfb87ee78: bank, liquor store, ...). These are at floor
    height, so 1 m is added (a ped's position is about 1 m above its feet). Points at z 0 or above 30 m, and points
    whose kind of place has no known name, are left out.
Places closer than 25 m to one already kept are dropped. Nothing else from the saves is bundled.

The area names are approximate (see AREAS in teleportdata.py); the game's map regions have no coordinates in a save.
"""
import hashlib
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import json  # noqa: E402

import gamelabels  # noqa: E402
import money  # noqa: E402
import platforms  # noqa: E402

ENGLISH = {v for d in vars(gamelabels).values() if isinstance(d, dict) for v in d.values() if isinstance(v, str)}

SPAWN, ROBBERY = 0xec2a7ce9, 0x3a4cbf5d
KINDS = {0x3a15db98: 'Bank', 0x08f49701: 'Liquor store', 0x0a1d2e2d: 'Convenience store', 0x0c04126d: 'Pawn shop',
         0x5869864a: 'Ammu-Nation', 0xfcc7049b: 'Kiosk', 0xf65c22d4: 'Restaurant', 0x99a4bb09: 'Police station',
         0x59ccb547: 'Apartments', 0x2791e101: 'Impound lot', 0x2609278b: 'Warehouse', 0xdb22b9f8: 'Houses',
         0x6d9595c2: 'Houses', 0x80409109: 'Bar', 0x095b7c6a: 'Strip club', 0xbc066b98: 'Gang hangout',
         0x049177fe: 'Electronics store', 0x58719540: 'Clothing store', 0x92449268: 'Payday loan store',
         0xf44d8521: 'Diner', 0xb57a6866: 'Lock-up', 0xad7b8c13: 'Military site'}
MERGE_M = 25.0


def jsav_files(paths):
    for p in paths:
        p = Path(p)
        files = [p] if p.is_file() else sorted(x for x in p.rglob('*') if x.is_file())
        for f in files:
            try:
                if f.stat().st_size > 100000 and f.open('rb').read(4) == b'JSAV':
                    yield f
            except OSError:
                pass


def title_of(f):
    sfo = f.parent / 'sce_sys' / 'param.sfo'
    try:
        t = platforms._sfo_subtitle(sfo.read_bytes()) or ''
    except Exception:
        return ''
    for pre in ('(Autosave) ', '(Auto) '):
        t = t[len(pre):] if t.startswith(pre) else t
    return t if t in ENGLISH else ''            # the game's English titles only: the page shows them as they are


def section(ents, secs, h):
    return json.loads(secs[money._sec(ents, h)].rstrip(b'\0'))


def main(paths):
    seen, saves, ground = set(), [], []
    for f in jsav_files(paths):
        b = f.read_bytes()
        digest = hashlib.sha256(b).digest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            ents, secs, _, _, _ = money._load(b)
            sd = section(ents, secs, SPAWN)['$0x24d043f2']['$0xec2a7ce9']['$0x45a134ec']['$0xdee94c27']['$0x2118c848']
        except Exception:
            continue
        if any(abs(sd[k]) > 0.5 for k in ('$x', '$y')):
            saves.append(((sd['$x'], sd['$y'], sd['$z']), title_of(f)))
        try:
            rob = section(ents, secs, ROBBERY)['$0x7a47cb05']['$0x3a4cbf5d']
            recs = next(v for v in rob.values() if isinstance(v, dict) and '$0xc97144d3' in v)['$0xc97144d3']
        except Exception:
            continue
        for r in recs:
            q = r['$0x0c928991']
            kind = KINDS.get(int(r['$0xfb87ee78']['$data'], 16) & 0xffffffff)
            if kind and 0.5 <= q['$z'] <= 30:
                ground.append(((q['$x'], q['$y'], round(q['$z'] + 1.0, 6)), kind))
    kept = []

    def far(p):
        return all(math.dist(p[:2], k[0][:2]) >= MERGE_M for k in kept)
    # titled save spots first, so a spot keeps its mission's name
    for p, t in sorted(saves, key=lambda x: (not x[1], x[0])):
        if far(p):
            kept.append((p, 'save', t))
    for p, kind in sorted(ground):
        if far(p):
            kept.append((p, 'ground', kind))
    import teleportdata as td                    # the area rule, so the page and this list agree
    rows = []
    for p, kind, what in kept:
        rows.append((td.area_of(p[0], p[1]), kind, what, round(p[0], 6), round(p[1], 6), round(p[2], 6)))
    rows.sort(key=lambda r: (td.AREA_ORDER.index(r[0]), r[1] != 'save', r[2], r[3], r[4]))
    count, seen_n, out = {}, {}, []
    for r in rows:
        count[r[:3]] = count.get(r[:3], 0) + 1
    for r in rows:
        seen_n[r[:3]] = seen_n.get(r[:3], 0) + 1
        sid = '%s%d_%d' % ('s' if r[1] == 'save' else 'g', round(r[3]), round(r[4]))
        out.append((sid, r[0], r[2], 0 if count[r[:3]] == 1 else seen_n[r[:3]], r[1], r[3], r[4], r[5]))
    print('%d saves read, %d save spots and %d ground points kept' % (
        len(seen), sum(1 for x in out if x[4] == 'save'), sum(1 for x in out if x[4] == 'ground')), file=sys.stderr)
    src = (ROOT / 'engine' / 'teleportdata.py').read_text('utf-8')
    head = src[:src.index('SPOTS = (')]
    body = 'SPOTS = (\n' + ''.join('    (%r, %r, %r, %d, %r, %.6f, %.6f, %.6f),\n' % x for x in out) + ')\n'
    (ROOT / 'engine' / 'teleportdata.py').write_text(head + body, 'utf-8')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
