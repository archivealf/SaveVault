# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Other characters' outfit pieces by their item code (1.60.0, npccodes, GitHub #312), for Add by item code and the
Outfit editor. Writes engine/npcpiecedata.py; engine/npcpieces.py reads it and has the research.

    python3 -I tools/gen_npcpieces.py [--kits <outfit-kits.json>] [--vars <dir> ...] [--check]

WHICH CODES
  Every garment of an outfit of a look Save Garage offers for another character (charlooks.PRESETS: the 37 hand-made
  looks of charlooksdata.py and the 1,271 of charlooksnpc.py, the 'outfit' of each; Lucia's and Jason's own story looks
  left out), and every garment of the story cast's outfits in the wardrobe research's outfit-kits.json (models cs_*,
  appearance False: clothes, not faces or hair). A look's face, hair and body kits are never pieces here.
--kits   GTA6-Wardrobe-Research-Developer-Handoff/data/derived/outfit-kits.json (optional): per outfit kit of 181 cast
         models its drawable, its wardrobe category ('slot': Tops & Jackets, Shoes, ...) and its body (rig).
--vars   folders of SixNG `ped-variations` outputs (*.json, {"packs.rpf@<resource>": [variations]}), as
         tools/gen_charlooksnpc.py reads (optional, repeatable): each variation's items name their drawable, for the
         look kits outfit-kits.json doesn't have.
--check  build and compare with engine/npcpiecedata.py; exit 1 when they differ.
Only item ids, garment model names (giletbiker_mr1_001) and the looks' display names come out; nothing of the game's
files is copied. A code with no drawable in either input keeps its wearers and no model.

WHAT EACH CODE GETS
  model  the garment model of its drawable ('<type>_<fit>_<NNN>', the last such part: cs_iris_tanktopcropped_fr1_000_...
         -> tanktopcropped_fr1_000); the fit is the body it is made for (fr1 Lucia's, mr1 Jason's, others other bodies)
  group  where the page files it: tops, bottoms, full, feet, acc, under or other, from the wardrobe category outfit-kits.json
         gives the code, else the category most of that type's kits there have, else the item catalogue's category of
         that type's catalogue garments, else other
  by     the looks (and cast models) whose outfit holds it
"""
import argparse
import collections
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'engine' / 'npcpiecedata.py'
sys.path.insert(0, str(ROOT / 'engine'))
import charlooks as L  # noqa: E402
import items  # noqa: E402

MODEL = re.compile(r'([a-z]+)_([a-z]{2}\d)_(\d{3})')
# outfit-kits.json's wardrobe categories -> the page's picker groups (ui/app.js w3eCatOf1: tops, bottoms, full, feet,
# acc, under, other; a belt, holster or armour type word makes it 'equip' there)
GROUP = {'Tops & Jackets': 'tops', 'T-shirts & Undershirts': 'tops', 'Pants, Shorts & Skirts': 'bottoms',
         'Dresses & Full Body': 'full', 'Shoes': 'feet', 'Hats & Helmets': 'acc', 'Masks': 'acc', 'Glasses': 'acc',
         'Watches & Jewellery': 'acc', 'Chains & Ties': 'acc', 'Piercings': 'acc', 'Gloves & Nails': 'acc',
         'Bags & Holsters': 'acc', 'Badges & Belts': 'acc', 'Body Armor': 'acc', 'Underwear': 'under',
         'Body Parts & Other': 'other', 'Hair & Face': 'other', 'Head & Body': 'other'}
# the item catalogue's categories -> the same groups
CAT_GROUP = {'tops': 'tops', 'bottoms': 'bottoms', 'shoes': 'feet', 'hats': 'acc', 'glasses': 'acc', 'jewellery': 'acc',
             'piercings': 'acc', 'underwear': 'under', 'bags': 'acc', 'other': 'other'}
FIT = {'fr1': 'lucia', 'mr1': 'jason'}
GROUPS = ('tops', 'bottoms', 'full', 'feet', 'acc', 'under', 'other')


def model_of(drawable):
    """giletbiker_mr1_001_regular_o_full -> giletbiker_mr1_001 (the last '<type>_<fit>_<NNN>'), else None."""
    ms = MODEL.findall(drawable or '')
    return '_'.join(ms[-1]) if ms else None


def pretty(model):
    """A cast model no look names: its name without the prefix (cs_delights_bouncer -> Delights Bouncer)."""
    n = re.sub(r'^(?:hc_)?(?:cs|u|sc|hc)_', '', model)
    return ' '.join(w.capitalize() for w in n.split('_') if w)


def _looks():
    """{kit: {look name}} for the outfits of every other character's look, {kit} of the looks' own face, hair, body,
    {cast model: look name} and {look name: {the player whose body the look is for}}."""
    by, own, names, body = collections.defaultdict(set), set(), {}, {}
    for p in L.PRESETS.values():
        m = p.get('model') or ''
        # 1.65.0 (forcelooks-165): the raw-worn experimental looks (Alien, Mangrove) come from a community NPC-cache
        # dump, not from the ped data this catalogue is built from, and carry no model; their dump outfit pieces are
        # deliberately left out of the catalogue (the EXPERIMENTAL note: an outfit here would perturb npcpieces).
        if m.startswith('player_') or p.get('id') == 'own' or (p['who'], p['id']) in getattr(L, 'RAWWORN_IDS', ()):
            continue
        names.setdefault(m, p['name'])
        body.setdefault(p['name'], set()).add(p['who'])
        for g in ('face', 'hair', 'body'):
            own.update(k for k, _ in p.get(g) or [])
        for k, _ in p.get('outfit') or []:
            by[k].add(p['name'])
    return by, own, names, body


def _type_groups(rows):
    """type word -> group: outfit-kits.json's categories first (the most kits of that type), then the catalogue's."""
    c = collections.defaultdict(collections.Counter)
    for r in rows:
        mo = model_of(r.get('drawable'))
        if mo and r.get('slot') in GROUP:
            c[mo.split('_')[0]][GROUP[r['slot']]] += 1
    out = {t: n.most_common(1)[0][0] for t, n in c.items()}
    cat = collections.defaultdict(collections.Counter)
    for e in items.ITEMS.values():
        m = re.match(r'garment_s01_([a-z]+)_', e.get('n') or '')
        if m and e.get('cat') in CAT_GROUP:
            cat[m.group(1)][CAT_GROUP[e['cat']]] += 1
    for t, n in cat.items():
        out.setdefault(t, n.most_common(1)[0][0])
    return out


def build(kits_path=None, var_dirs=()):
    by, own, names, body = _looks()
    rows = json.load(open(kits_path, encoding='utf-8')) if kits_path else []
    drawable, group = {}, {}
    for r in rows:
        if r.get('appearance') or not str(r.get('model', '')).startswith('cs_'):
            continue
        k, n = r['id'], names.get(r['model']) or pretty(r['model'])
        by[k].add(n)
        if r.get('rig') in FIT:
            body.setdefault(n, set()).add(FIT[r['rig']])
        drawable.setdefault(k, r.get('drawable'))
        if r.get('slot') in GROUP:
            group.setdefault(k, GROUP[r['slot']])
    for d in var_dirs:
        for f in sorted(glob.glob(os.path.join(d, '*.json'))):
            try:
                data = json.load(open(f, encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            for vs in data.values():
                for v in vs if isinstance(vs, list) else []:
                    for it in v.get('items') or [] if isinstance(v, dict) else []:
                        if it.get('item') in by and it.get('drawable') and model_of(it['drawable']):
                            drawable.setdefault(it['item'], it['drawable'])
    types = _type_groups(rows)
    people = sorted({n for v in by.values() for n in v})
    idx = {n: i for i, n in enumerate(people)}
    pieces = {}
    for k in sorted(by):
        if k in own or not re.fullmatch(r'[0-9a-f]{8}', k):
            continue
        mo = model_of(drawable.get(k))
        g = group.get(k) or (types.get(mo.split('_')[0]) if mo else None) or 'other'
        pieces[k] = (mo or '', g, tuple(sorted(idx[n] for n in by[k])))
    people = [(n, '/'.join(sorted(body.get(n, ())))) for n in people]
    return people, pieces


def render(people, pieces):
    fits = collections.Counter(p[0].split('_')[1] if p[0] else '' for p in pieces.values())
    head = ('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.\n'
            '"""Other characters\' outfit pieces by item code (1.60.0, npccodes). Generated by tools/gen_npcpieces.py; do not\n'
            'edit. engine/npcpieces.py reads it and has the research.\n\n'
            'PEOPLE: (name, body) of the looks and cast models that wear them, by index; body: the player whose body the\n'
            '  look is for (lucia, jason, both as lucia/jason), \'\' when nothing says.\n'
            'PIECES: item id -> (garment model or \'\', group, indexes into PEOPLE). Group: tools/gen_npcpieces.py GROUP.\n'
            'COUNTS: %d pieces; by body fit %s.\n"""\n' % (
                len(pieces), ', '.join('%s %d' % (f or 'no model', n) for f, n in sorted(fits.items()))))
    return (head + 'PEOPLE = (\n' + ''.join('    (%s, "%s"),\n' % (json.dumps(n, ensure_ascii=False), b) for n, b in people) + ')\n'
            + 'PIECES = {\n' + ''.join('    "%s": ("%s", "%s", (%s)),\n' % (k, m, g, ''.join('%d, ' % i for i in w).rstrip(' '))
                                       for k, (m, g, w) in sorted(pieces.items())) + '}\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kits')
    ap.add_argument('--vars', action='append', default=[])
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    text = render(*build(a.kits, a.vars))
    if a.check:
        sys.exit(0 if OUT.read_text(encoding='utf-8') == text else 1)
    OUT.write_text(text, encoding='utf-8')
    print('wrote', OUT)


if __name__ == '__main__':
    main()
