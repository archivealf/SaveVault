# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Writes the NAMES table of engine/hairdata.py: a readable name for every hair style and hair colour kit there, so
the Story hairstyles block shows Lucia's current hair by name ("Ponytail, wavy (long), style 0") and not as a hash.

    python3 -I tools/gen_hairnames.py [--check]

Run it after the STYLES and COLOURS of hairdata.py change. Idempotent: the NAMES block (from its comment line to the
end of the file) is replaced. --check  build and compare with engine/hairdata.py; exit 1 when they differ.

WHERE THE NAMES COME FROM (research files outside the repository; only the readable names go into hairdata.py)
  * the game's wardrobe text table (research_scratch/leonida/decoded/ldt_item_names.json): 'Hair Ponytail 000 Wavy L08
    000' for 161 styles, and every colour's own label ('Brown Light 000');
  * the groom_s01_hair<type>_<fr1|mr1>_<NNN>_<texture>_l<NN>[_f<NN>]_<NNN> names made from GTA VI Explorer's hair
    models (sandbox/hair-research4/barber_gen.json, each a joaat of its kit), the scheme the barber's styles follow;
  * GTA VI Explorer's outfit kits (explorer-full/tables/outfit_kits.tsv: kit hash -> hair model) and gta6-hash-database
    (data/save/items.tsv: the model in a story hair's note), for the story styles none of the above names;
  * storyhair.STYLES keep their own names there (storyhair shows those first); garmentnames' 'Hair: ...' description
    gives a story style's mission, added in brackets.
  When two sources name a style, their type, number, texture and length must agree (checked here).

HOW A STYLE NAME READS: '<type>, <texture> (<length>), style <N>' with ', fringe <F>' and ', variant <V>' (the last
three digits, when not 0) after it, e.g. 'Bob, wavy (shoulder length), style 6'. The length is the model's L01 to L09
code in words; the game doesn't say what each code means, so the words are an estimate from the hair types that use
each code (buzz cuts L01 to L03, pixies L02 to L06, bobs L03 to L09 with most at L05 and L06, lobs L06 to L09, the
long ponytails and box braids at L08 and L09). A colour keeps the game's own label ('Brown Light 000').
"""
import argparse
import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / 'engine' / 'hairdata.py'
P = pathlib.Path('/home/helm/projects/gta-6-save')
LDT = P / 'research_scratch/leonida/decoded/ldt_item_names.json'
BARBER = pathlib.Path('/home/helm/sandbox/hair-research4/barber_gen.json')
KITS = pathlib.Path('/home/helm/sandbox/explorer-full/tables/outfit_kits.tsv')
HASHDB = pathlib.Path('/home/helm/projects/gta6-hash-database/data/save/items.tsv')
MARK = '# NAMES: a readable name per hair kit'

TYPES = {'afro': 'Afro', 'afropuff': 'Afro puff', 'bob': 'Bob', 'bouffant': 'Bouffant', 'boxbraid': 'Box braids',
         'bun': 'Bun', 'buzzcut': 'Buzz cut', 'caesar': 'Caesar cut', 'cornrows': 'Cornrows', 'curtains': 'Curtains',
         'dreadlocks': 'Dreadlocks', 'dutchbraid': 'Dutch braid', 'eartuck': 'Ear tuck', 'fingerwave': 'Finger waves',
         'flattop': 'Flat top', 'flow': 'Flow', 'fohawk': 'Fohawk', 'frenchbraid': 'French braid', 'halfbun': 'Half bun',
         'headbandbraid': 'Headband braid', 'knot': 'Knot', 'lob': 'Lob', 'mohawk': 'Mohawk', 'mullet': 'Mullet',
         'pigtails': 'Pigtails', 'pixie': 'Pixie cut', 'pompadour': 'Pompadour', 'ponytail': 'Ponytail', 'quiff': 'Quiff',
         'spiky': 'Spiky', 'topknot': 'Top knot'}
TEXTURES = ('straight', 'wavy', 'curly', 'braided', 'twisted')
LENGTHS = {1: 'shaved', 2: 'very short', 3: 'short', 4: 'ear length', 5: 'chin length', 6: 'shoulder length',
           7: 'collarbone length', 8: 'long', 9: 'very long'}

R_LDT = re.compile(r'Hair ([A-Za-z ]+?) (\d{3}) ([A-Za-z]+) L(\d\d) (\d{3})')
R_GROOM = re.compile(r'groom_s01_hair([a-z]+)_(?:fr1|mr1)_(\d{3})_([a-z]+)_l(\d\d)(?:_f(\d\d))?_(\d{3})')
R_MODEL = re.compile(r'(?:^|_)hair([a-z]+)_(?:fr1|mr1)_(\d{3})_([a-z]+)_l(\d\d)')
R_COLOUR = re.compile(r'[A-Z][a-z]+( [A-Z][a-z]+)? \d{3}')


def parts_ldt(text):
    m = R_LDT.fullmatch(text)
    if not m:
        return None
    return {'type': m.group(1).replace(' ', '').lower(), 'n': int(m.group(2)), 'tex': m.group(3).lower(),
            'len': int(m.group(4)), 'var': int(m.group(5))}


def parts_groom(name):
    m = R_GROOM.fullmatch(name)
    if not m:
        return None
    return {'type': m.group(1), 'n': int(m.group(2)), 'tex': m.group(3), 'len': int(m.group(4)),
            'fringe': int(m.group(5)) if m.group(5) else None, 'var': int(m.group(6))}


def parts_model(model):
    m = R_MODEL.search(model)
    if not m:
        return None
    return {'type': m.group(1), 'n': int(m.group(2)), 'tex': m.group(3), 'len': int(m.group(4))}


def label(p):
    assert p['type'] in TYPES and p['tex'] in TEXTURES and p['len'] in LENGTHS, p
    out = '%s, %s (%s), style %d' % (TYPES[p['type']], p['tex'], LENGTHS[p['len']], p['n'])
    if p.get('fringe'):
        out += ', fringe %d' % p['fringe']
    if p.get('var'):
        out += ', variant %d' % p['var']
    return out


def build():
    sys.path.insert(0, str(ROOT / 'engine'))
    import garmentnames
    import hairdata
    import storyhair
    ldt = json.loads(LDT.read_text(encoding='utf-8'))
    groom = {h: g for h, g, *_ in json.loads(BARBER.read_text(encoding='utf-8'))}
    kits = {}
    for r in csv.DictReader(KITS.open(encoding='utf-8'), delimiter='\t'):
        if parts_model(r['model']):
            kits.setdefault(r['kit_hash'].lower(), r['model'])
    hdb = {}
    for r in csv.DictReader(HASHDB.open(encoding='utf-8'), delimiter='\t'):
        m = re.search(r'model (\S*hair[a-z]+_(?:fr1|mr1)_\d{3}_[a-z]+_l\d\d\S*)', r.get('meaning') or '')
        if m:
            hdb[r['hash'].lower()] = m.group(1).rstrip(');,')
    story = {i: n for i, n, _, _ in storyhair.STYLES}
    names, src = {}, {}
    for h in sorted(hairdata.STYLES):
        x = '%08x' % h
        cands = [(s, p) for s, p in (('ldt', parts_ldt(ldt[x]) if x in ldt else None),
                                      ('groom', parts_groom(groom[x]) if x in groom else None),
                                      ('explorer', parts_model(kits[x]) if x in kits else None),
                                      ('hashdb', parts_model(hdb[x]) if x in hdb else None)) if p]
        key = ('type', 'n', 'tex', 'len')
        for s, p in cands[1:]:
            assert [p[k] for k in key] == [cands[0][1][k] for k in key], (x, cands)
        if x in story:
            names[x], src[x] = story[x], 'storyhair'
            continue
        assert cands, ('no name for style', x)
        names[x], src[x] = label(cands[0][1]), cands[0][0]
        g = (garmentnames.LABELS.get(x) or [''])[0]
        ctx = re.fullmatch(r'Hair: .*\(([^)]+)\)', g)
        if ctx and ctx.group(1) != 'story':
            names[x] += ' (%s)' % ctx.group(1)
    for h in sorted(hairdata.COLOURS):
        x = '%08x' % h
        assert x in ldt and R_COLOUR.fullmatch(ldt[x]), ('no name for colour', x)
        names[x], src[x] = ldt[x], 'ldt'
    assert len(names) == len(hairdata.STYLES) + len(hairdata.COLOURS)
    return names, src


def render(names, src, old):
    lines = [MARK + ' (tools/gen_hairnames.py): a style as "<type>, <texture> (<length>), style <N>" from its',
             '# model or the game\'s label, the length words an estimate from the L01 to L09 code; a colour the game\'s own label.',
             '# Story styles storyhair.STYLES names keep those names. Display only: nothing here decides what is a hair kit.',
             'NAMES = {']
    lines += ['    %s: %s,' % (json.dumps(x), json.dumps(n, ensure_ascii=False)) for x, n in sorted(names.items())]
    lines += ['}', '']
    head = old.split('\n' + MARK, 1)[0].rstrip('\n') + '\n'
    return head + '\n' + '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    names, src = build()
    old = DATA.read_text(encoding='utf-8')
    new = render(names, src, old)
    if a.check:
        print('up to date' if new == old else 'differs')
        return 0 if new == old else 1
    DATA.write_text(new, encoding='utf-8')
    by = {}
    for s in src.values():
        by[s] = by.get(s, 0) + 1
    print('wrote %d names to %s (by source: %s)' % (len(names), DATA, by))
    return 0


if __name__ == '__main__':
    sys.exit(main())
