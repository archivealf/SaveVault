# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garmentdata.py, the clothing catalogue's bundled metadata (engine/garments.py reads it).

    python3 tools/gen_garmentdata.py --hashdb <gta6-hash-database checkout> [--extra <hashes.txt>]

--hashdb      a checkout of https://github.com/NotHGM/gta6-hash-database (MIT): its data/community/hashes_*.tsv hold the
              game's drawable (3D model file) names, which give every real garment model (type, body, model number).
--extra       more garment hashes to name, one per line (for example every KitName in a set of saves).

The names: for each garment hash nothing names yet, joaat('garment_s01_<type>_<body>_<model>_<colour>') is tried for
every model that exists as a drawable (4,000-odd) and colours 000-255. A decoy run (random hashes, same search) measures
the chance of a false hit; the generator prints it. A name is 'family' when another colour of the same model is named
too, else 'single'.
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import itemcatalog as IC  # noqa: E402
import outfitdata as OD  # noqa: E402

GARMENT = re.compile(r'^garment_s01_([a-z]+)_((?:m|f)[a-z]?[0-9])_([0-9]{3})_([0-9]{3})$')
DRAW = re.compile(r'^(?:char_bipedbounds_(?:male|female)_|clothcollision_|clothsim_|collision_)?'
                  r'(?:s01_|sc_|cs_|player_story000_0[01]_)?([a-z]+)_((?:m|f)[a-z]?[0-9])_([0-9]{3})_')
# words for the garment types the bundled lists don't spell out yet (greedy longest match, then checked by hand)
VOCAB = set('''aviators backpack bangle base bikini blanc blazer board bodice body boiler bomber boots bottoms bra bracelet
brogues bucket bustier canvas cap cardigan cargo casual chain chemical chinos chore cocktail combat corset courts crew crop
cropped crowex denim diving dress drop duty flip flippers flops full gilet giroux gloves halter hat henley high hiking hoodie
jacket jeans jumpsuit knee leggings lights loafers logger masks mini neck necklace novelty oxford pants pencil piercings polo
pullover rectangle respirator romper round sandals scuba shades shirt shoes shorts skirt sneakers socks specs sport sports
square strapless string suit sun sweatshirt swim swimming swimsuit tactical tank thong top tops track tube undies watch work
wrap zip bandana headband pirate ankle cowboy motorcross balcony beaded disposable woven multi signet assort novak shower towel
surgical helmet motor cycle visor army fedora beanie raglan plunge safety racer cuban cat eye pendant bead inner over headphones
bowtie neckwear gaiter balaclava clogs moccasin harrington field biker blouson shacket hot slippers monk butterfly goggles tech
costume animal armor torso military robe boxers piercing earlobes rings fur bodysuit tunic baseball tights stockings v long
sleeve wrap dress hospital medical dressing camera lingerie fannypack belt attachment police loadout swat vest puffer parka
trench coat windbreaker overalls dungarees kimono poncho sarong scarf tie bow cuff cufflinks earrings hoop stud nose lip brow
tongue navel ring rings smart digital sport fitness tote sling duffel messenger waist hip holster apron gown tuxedo leather
suede rain bucket beret visor trucker snapback flat newsboy panama straw sombrero bonnet hijab turban durag crocs heels pumps
mules wedges platforms espadrilles slides moto chelsea desert rigger chukka loafer derby sock knit cable puffer quilted fleece
varsity coach bolero kaftan corsage garter bodystocking catsuit leotard unitard onesie pajamas pyjamas nightie slip camisole
corset bralette briefs trunks jockstrap thong boyshorts inv up ear lt rt nosering septum tshirt bar raglan vneck'''.split())
SAY = {'lt': 'left', 'rt': 'right', 'tshirt': 'T-shirt', 'vneck': 'V-neck', 'v': 'V'}


def joaat_state(s, h=0):
    for c in s.encode():
        h = (h + c) & 0xffffffff
        h = (h + (h << 10)) & 0xffffffff
        h ^= h >> 6
    return h


def joaat_final(h):
    h = (h + (h << 3)) & 0xffffffff
    h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


def joaat(s):
    return joaat_final(joaat_state(s))


def words(t):
    """'basebottomstights' -> 'Base bottoms tights' (longest dictionary words first), or None when it doesn't split."""
    out, i = [], 0
    while i < len(t):
        for j in range(len(t), i, -1):
            if t[i:j] in VOCAB:
                out.append(t[i:j])
                i = j
                break
        else:
            return None
    s = ' '.join(SAY.get(w, w) for w in out).replace('V neck', 'V-neck').replace('hot pants', 'hotpants')
    return s[0].upper() + s[1:]


def drawables(hashdb):
    """{(type, body, model): [drawable names]} from the hash database's community lists."""
    out = {}
    for f in sorted(os.listdir(os.path.join(hashdb, 'data', 'community'))):
        with open(os.path.join(hashdb, 'data', 'community', f), encoding='utf-8') as fh:
            next(fh)
            for line in fh:
                parts = line.rstrip('\n').split('\t')
                if len(parts) < 2:
                    continue
                for nm in re.split(r'\s*[|,]\s*', parts[1]):
                    nm = nm.strip().lower()
                    if nm.endswith(('.#dr', '.#ft', '.#sm', '.#dd')):
                        nm = nm[:-4]
                    if '+' in nm:
                        continue
                    m = DRAW.match(nm)
                    if m:
                        out.setdefault(m.groups(), set()).add(nm)
    return out


def search(models, targets, colours=256):
    hits = {}
    sfx = ['%03d' % c for c in range(colours)]
    for (t, b, n) in models:
        base = 'garment_s01_%s_%s_%s_' % (t, b, n)
        st = joaat_state(base)
        for s in sfx:
            h = joaat_final(joaat_state(s, st))
            if h in targets:
                hits.setdefault(h, []).append(base + s)
    return hits


def hashdb_commit(path):
    """The hash database checkout's commit, for the generated file's notice ('unknown' when it isn't a git checkout)."""
    try:
        return subprocess.run(['git', '-C', str(path), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=10).stdout.strip() or 'unknown'
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hashdb', required=True)
    ap.add_argument('--extra')
    ap.add_argument('--out', default=str(ROOT / 'engine' / 'garmentdata.py'))
    a = ap.parse_args()

    known = {}                                         # hash -> name the repo already has
    for e in IC.ITEMS:
        if e.get('n', '').startswith('garment_s01_'):
            known[int(e['id'], 16)] = e['n']
    for h, n in OD.NAMES.items():
        known[int(h, 16)] = n
    for n in ('garment_s01_glovessports_fr1_001_001', 'garment_s01_glovessports_mr1_001_002'):   # equip.EXTRA_NAMES
        known[joaat(n)] = n

    draws = drawables(a.hashdb)
    models = set(draws)
    for n in known.values():
        m = GARMENT.match(n)
        if m:
            models.add(m.groups()[:3])
    targets = set()
    for e in IC.ITEMS:
        if e['k'] in ('clothing', 'piercing') and not e.get('n'):
            targets.add(int(e['id'], 16))
    for o in OD.OUTFITS:
        for g, _ in o['kits']:
            targets.add(int(g, 16))
    if a.extra:
        targets |= {int(x.strip(), 16) for x in open(a.extra) if x.strip()}
    targets -= set(known)
    hits = search(models, targets)
    rnd = random.Random(1)
    decoys = {rnd.getrandbits(32) for _ in range(20 * len(targets))} - targets
    chance = sum(len(v) for v in search(models, decoys).values()) / len(decoys)
    found = {h: v[0] for h, v in hits.items() if len(v) == 1}
    dropped = len(hits) - len(found)
    # pass 2: models the drawable list lacks (every type word with model numbers 000-059 and colours 000-039), kept only
    # where two or more colours of one model are found, as a lone hit in this wider search is too likely to be chance
    left = targets - set(hits)
    tws = {t for t, _, _ in models}
    wide = {(t, b, '%03d' % n) for t in tws for b in ('mr1', 'fr1') for n in range(60)} - models
    hits2 = search(wide, left, 40)
    by_model = {}
    for h, v in hits2.items():
        if len(v) == 1:
            by_model.setdefault(GARMENT.match(v[0]).groups()[:3], []).append(h)
    wide_found = {h: hits2[h][0] for hs in by_model.values() if len(hs) > 1 for h in hs}
    print('pass 2: %d models, %d hits, %d kept in families' % (len(wide), sum(len(v) for v in hits2.values()), len(wide_found)), file=sys.stderr)
    found.update(wide_found)
    print('models %d, targets %d, named %d (%d with two names dropped); decoy chance %.5f a target, so about %.2f false '
          'names expected' % (len(models), len(targets), len(found), dropped, chance, chance * len(targets)),
          file=sys.stderr)

    # checks against the catalogue: body code against who may have it
    cat_of = {int(e['id'], 16): e for e in IC.ITEMS}
    for h, n in sorted(found.items()):
        e = cat_of.get(h)
        body = GARMENT.match(n).group(2)
        if e and ((body == 'mr1' and e['c'] != 'J') or (body == 'fr1' and e['c'] != 'L')):
            print('body mismatch: %08x %s %s' % (h, n, e['c']), file=sys.stderr)

    allnames = dict(known)
    allnames.update(found)
    fam = {}
    for n in allnames.values():
        m = GARMENT.match(n)
        if m:
            fam[m.groups()[:3]] = fam.get(m.groups()[:3], 0) + 1
    grade = {h: 'family' if fam[GARMENT.match(n).groups()[:3]] > 1 else 'single' for h, n in found.items()}

    types = {}
    have = set(IC.TYPES) | set(OD.TYPES)
    for n in allnames.values():
        m = GARMENT.match(n)
        if m and m.group(1) not in have:
            types[m.group(1)] = words(m.group(1)) or m.group(1)

    src = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
           '#',
           '# The models the names in FOUND were searched over come from',
           '# gta6-hash-database by NotHGM (https://github.com/NotHGM/gta6-hash-database, data/community/hashes_*.tsv at commit',
           '# %s), under the MIT License, whose notice follows. See CREDITS.md.' % hashdb_commit(a.hashdb),
           '#',
           '#   Copyright (c) 2026 NotHGM',
           '#',
           '#   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated',
           '#   documentation files (the "Software"), to deal in the Software without restriction, including without limitation',
           '#   the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and',
           '#   to permit persons to whom the Software is furnished to do so, subject to the following conditions:',
           '#',
           '#   The above copyright notice and this permission notice shall be included in all copies or substantial portions of',
           '#   the Software.',
           '#',
           '#   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO',
           '#   THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE',
           '#   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF',
           '#   CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS',
           '#   IN THE SOFTWARE.',
           '"""The clothing catalogue\'s bundled metadata (engine/garments.py). Generated by tools/gen_garmentdata.py; do not edit.',
           '',
           'FOUND: garment hash -> [name, grade] for garments nothing else names: joaat(name) == hash, found by hashing',
           '  garment_s01_<type>_<body>_<model>_<colour> for every model that exists as a drawable in the game\'s file names',
           '  (NotHGM/gta6-hash-database, MIT) and colours 000-255. Decoy run: %.5f false hits a hash, about %.2f in all.' % (chance, chance * len(targets)),
           '  A second pass tries every type word with model numbers 000-059 and colours 000-039 for models the file names',
           '  lack, and keeps a hit only where two or more colours of one model are found.',
           '  grade: family (another colour of the same model is named too) or single.',
           'TYPES: garment type -> words, for types the item catalogue and outfitdata don\'t spell out.',
           '"""']
    src.append('FOUND = {%s}' % ', '.join('"%08x":["%s","%s"]' % (h, found[h], grade[h]) for h in sorted(found)))
    src.append('TYPES = {%s}' % ', '.join('"%s":"%s"' % (t, types[t]) for t in sorted(types)))
    Path(a.out).write_text('\n'.join(src) + '\n', encoding='utf-8')
    print('wrote %s: %d names, %d types' % (a.out, len(found), len(types)),
          file=sys.stderr)


if __name__ == '__main__':
    main()
