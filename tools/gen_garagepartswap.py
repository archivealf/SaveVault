# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagepartswap.py: for the Mod shop's "Parts from other cars" (garage.py PARTS FROM OTHER CARS,
EXPERIMENTAL, not tested on a PS5), where each part of another model is mounted on a car, and which mount points each
model is known to have, so the page can say plainly whether a part fits, may not show, or can't be fitted.

    python3 -I tools/gen_garagepartswap.py <vehicles.json> <web3d manifest.json> [--check]

vehicles.json is what SixNG (GPL-3.0) reads from the owner's copy of the game (the `vehicles` command, as for
tools/gen_garagemods.py); manifest.json is the Save Garage 3D assets' manifest (the web3d export), whose body files
(garage/<model>/body.glb) carry each model's skeleton. Both stay on the development machine; only bone name hashes and
part words come out of them. Nothing in them is run: the GLB files are read as their JSON chunk only.
--check  build and compare with engine/garagepartswap.py; exit 1 when they differ (nothing written)

THE SLOTS (SLOTS below): the visible part slots of the mod editor (engine/garagemods.py SLOTS) that hold a model's own
parts: bumpers, splitters, skirts, spoilers, diffuser, hood, intakes, exhaust, grille, bull bars, skid plate, snorkel,
wings, mirrors, roof parts, aerials, towing, truck bed, rims and livery. Left out: the shop's shared slots (garagemods
SHARED: wheel size, plate design and frame, the finishes, headlight tint, exhaust flames, engine, transmission, boost),
which any model with the slot already takes in the normal editor, and the plate position (a position on the model's own
body, meaningless on another). The shop's shared parts of SLOTS (garagemods LOOSE: shared rims, liveries, aerials ...)
are left out too, for the same reason. A word of these slots is in one slot only, over every model (checked below),
which is what lets garage.py tell the slot of a part from another car in a record.

A PART'S MOUNT (vehicles.json "mods": each part's elements, each modelled around a bone, "bone": its joaat hash): the
game fits a part's model on the car's own bone of that name, so a part from another car shows only where the car has
that bone. MOUNTS gives the bones of each part of SLOTS that has elements (a bone 0, no bone given, is left out: the
part's mount is then unknown). Rims are fitted on the wheels whatever their element says, so a rim's mount is the
front left wheel bone (wheel_lf) every wheeled model has. A livery made only of stickers has no element: its mount is
unknown, and so are the parts the catalogue sells without a model.

A MODEL'S KNOWN MOUNTS (SKELETON): the bones of the skeletons in its body and piece files (the web3d export keeps the
joints each file uses and their parents: the wheels' in the wheel pieces) plus the bones its own parts and switches are
modelled around (vehicles.json). A bone missing
here may still be in the game's skeleton for the model: garage.py says "may not show", never "fits", for it.
"""
import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garagemods as gm  # noqa: E402
import money  # noqa: E402

J = money.joaat
OUT = ROOT / 'engine' / 'garagepartswap.py'
# 1.57.0: the slots garagemods added in 1.57.0 (NEW_157) are not offered here (yet): the Mod shop takes them; nor,
# since 1.60.0, those of NEW_160
SLOTS = tuple(s for s, _ in gm.SLOTS if s not in gm.SHARED and s not in gm.NOT_3D and s != 'plate_position'
              and s not in gm.NEW_157 and s not in gm.NEW_160)
WHEEL = J('wheel_lf')


def _h(name):
    """A part as vehicles.json gives it: a resolved name (joaat) or 8 hex digits."""
    if len(name) == 8 and all(c in '0123456789abcdef' for c in name):
        return int(name, 16)
    return J(name)


def glb_nodes(path):
    """The node names of a GLB file (its JSON chunk only)."""
    with open(path, 'rb') as fh:
        head = fh.read(20)
        if len(head) < 20 or head[:4] != b'glTF' or head[16:20] != b'JSON':
            raise SystemExit('not a GLB file: %s' % path)
        g = json.loads(fh.read(struct.unpack_from('<I', head, 12)[0]))
    return [x['name'] for x in g.get('nodes', ()) if x.get('name')]


def build(vehicles_path, manifest_path):
    V = {int(v['model_hash'], 16): v for v in json.load(open(vehicles_path, encoding='utf-8'))['vehicles'] if v.get('model')}
    man = json.load(open(manifest_path, encoding='utf-8'))
    base = Path(manifest_path).resolve().parent
    # the words of SLOTS over every model, each in one slot only; not the shop's shared parts (garagemods LOOSE: any
    # model with the slot takes those in the normal editor, so they are no part from another car)
    slot_of = {}
    for mh in gm.MODS:
        for s, d in gm.slots(mh).items():
            if s in SLOTS:
                for w in d['options']:
                    if w in gm.LOOSE_SLOT:
                        continue
                    if slot_of.setdefault(w, s) != s:
                        raise SystemExit('word %08x is in %s and %s' % (w, slot_of[w], s))
    mounts = {}
    for v in V.values():
        for md in v.get('mods') or ():
            w = _h(md['name'])
            if w not in slot_of:
                continue
            bones = {int(e.get('bone') or '0', 16) for e in md.get('elements') or ()} - {0}
            if bones:
                mounts.setdefault(w, set()).update(bones)
    for w, s in slot_of.items():
        if s == 'rims':
            mounts[w] = {WHEEL}
    skeleton = {}
    for mh in sorted(gm.MODS):
        v, x = V.get(mh), man['vehicles'].get('%08x' % mh)
        known = set()
        for f in [b['file'] for b in (x or {}).get('body') or ()] + [p['file'] for p in ((x or {}).get('pieces') or {}).values()]:
            known |= {J(n) for n in glb_nodes(base / f)}
        for md in (v or {}).get('mods') or ():
            known |= {int(e['bone'], 16) for e in md.get('elements') or () if e.get('bone')}
        for sw in (v or {}).get('switches') or ():
            for o in sw.get('options') or ():
                e = o.get('element') or {}
                if e.get('bone'):
                    known.add(int(e['bone'], 16))
        known.discard(0)
        if known:
            skeleton[mh] = known
    bones = sorted({b for bs in mounts.values() for b in bs})
    return slot_of, mounts, skeleton, bones


def render(slot_of, mounts, skeleton, bones):
    idx = {b: i for i, b in enumerate(bones)}
    groups = defaultdict(list)
    for w in sorted(mounts):
        groups[''.join('%02x' % idx[b] for b in sorted(mounts[w], key=idx.get))].append(w)
    L = []
    w = L.append
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w('# Generated by tools/gen_garagepartswap.py from the game\'s own vehicle data and the 3D assets\' skeletons; do not edit')
    w('# by hand.')
    w('"""Where parts are mounted, for the Mod shop\'s "Parts from other cars" (garage.py PARTS FROM OTHER CARS;')
    w('EXPERIMENTAL, not tested on a PS5). Data only: what each table holds and where it comes from is in')
    w('tools/gen_garagepartswap.py.')
    w('')
    w('SLOTS: the mod editor\'s slots a part from another car may be fitted in (garagemods SLOTS less the shared ones).')
    w('BONES: the mount bones (joaat hashes) the parts of SLOTS are modelled around.')
    w('MOUNTS: {bone indexes, 2 hex digits each: part words}: the bones each part is fitted on; a part not listed has no')
    w('known mount.')
    w('SKELETON: {model hash: a bit per BONES index, as hex}: the mount points each model is known to have.')
    w('%d parts in %d slots, %d with a known mount, %d bones, %d models."""' % (
        len(slot_of), len(SLOTS), len(mounts), len(bones), len(skeleton)))
    w('')
    w('SLOTS = %r' % (SLOTS,))
    x = ''.join('%08x' % b for b in bones)
    w('BONES = tuple(int(x[k:k + 8], 16) for x in (')
    for k in range(0, len(x), 112):
        w('    %r' % x[k:k + 112])
    w(',) for k in range(0, len(x), 8))')
    w('MOUNTS = {')
    for key in sorted(groups):
        x = ''.join('%08x' % v for v in groups[key])
        if len(x) <= 96:
            w('    %r: %r,' % (key, x))
        else:
            w('    %r: (' % key)
            for k in range(0, len(x), 112):
                w('        %r' % x[k:k + 112])
            w('    ),')
    w('}')
    w('SKELETON = {')
    for mh in sorted(skeleton):
        bits = sum(1 << idx[b] for b in skeleton[mh] if b in idx)
        w('    0x%08x: %r,' % (mh, '%x' % bits))
    w('}')
    w('')
    w('')
    w('def _mounts():')
    w('    out = {}')
    w('    for key, x in MOUNTS.items():')
    w('        bones = frozenset(BONES[int(key[k:k + 2], 16)] for k in range(0, len(key), 2))')
    w('        for k in range(0, len(x), 8):')
    w('            out[int(x[k:k + 8], 16)] = bones')
    w('    return out')
    w('')
    w('')
    w('MOUNT = _mounts()')
    w('')
    w('')
    w('def known(mh):')
    w('    """The mount bones model mh is known to have (a frozenset; empty for a model the 3D assets don\'t know)."""')
    w('    bits = int(SKELETON.get(mh, \'0\'), 16)')
    w('    return frozenset(b for i, b in enumerate(BONES) if bits >> i & 1)')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 2:
        raise SystemExit(__doc__)
    slot_of, mounts, skeleton, bones = build(*args)
    text = render(slot_of, mounts, skeleton, bones)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print('%d parts, %d with a mount, %d bones, %d models, %d bytes' % (len(slot_of), len(mounts), len(bones), len(skeleton), len(text)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
