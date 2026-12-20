# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Which catalogue garments other characters wear (1.52.0, "Worn by other characters"), from the game's ped data.
Writes engine/npcgarments.py. dev_notes/npc_clothing.md has the research behind it.

    python3 -I tools/gen_npcgarments.py --parts <dir> [--check]

--parts  a folder of SixNG `ped-parts <model> -o <dir>` outputs (<dir>/<model>/parts.json), one per character of the
         game's story cast (cs_*, hc_*, u_*, sc_*), plus player_story000_00 and _01 (Lucia and Jason) for comparison.
--check  build and compare with engine/npcgarments.py; exit 1 when they differ.
The game files are read as data at run time and never copied: only item ids, model names and the characters' display
names come out of them.

WHAT COUNTS
  A character's set has a body fit ('fit': fr1 is the female body Lucia uses, mr1 the male body Jason uses; other fits
  such as fb1, fo1 and fc1 are other bodies). For each clothing or accessory variant (a wardrobe item id) of a character
  whose fit is fr1 or mr1:
    exact   the item id is a catalogue wardrobe item (list 4) for Lucia (fr1) or Jason (mr1): the same item, owned and
            written like any catalogue garment (items.apply), so it is offered as it is, with who wears it;
    model   the item id isn't in the catalogue, but the same garment model (the drawable name's '<type>_<fit>_<NNN>',
            e.g. shoesflipflops_fr1_002) has catalogue items for that character, at most MAX_MODEL of them: the same
            mesh in the colours the game sells her, offered with "same garment as <name>" (a model sold in more
            colours, such as a T-shirt with dozens of prints, counts as none here);
    none    neither: the item has no entry in the game's item database, so the game can't keep it as owned and drops a
            worn piece it hasn't given (a PC mod test: Vicki's and Andy's clothes fitted Lucia and were gone after a
            save and reload). Not offered.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garmentdata  # noqa: E402
import itemcatalog  # noqa: E402

OUT = ROOT / 'engine' / 'npcgarments.py'
FITS = {'fr1': 'L', 'mr1': 'J'}
PLAYERS = ('player_story000_00', 'player_story000_01')
MAX_MODEL = 12      # a model the shops sell in more colours (a T-shirt with dozens of prints) says little: not listed
MODEL = re.compile(r'(?:^|_)([a-z]+_(?:fr1|mr1)_\d{3})(?:_|$)')


def _model_of_name(n):
    """garment_s01_shoesflipflops_fr1_002_003 -> shoesflipflops_fr1_002."""
    m = re.match(r'garment_s01_([a-z]+_(?:fr1|mr1)_\d{3})_\d+$', n or '')
    return m.group(1) if m else None


def _model_of_drawable(d):
    """player_story000_00_jacketbiker_fr1_000_regular_... -> jacketbiker_fr1_000; cs_iris_tanktopcropped_fr1_000_... too."""
    ms = MODEL.findall(d)
    return ms[-1] if ms else None


def _pretty(model):
    """A character the set gives no display name: its model name without the cast prefix (cs_iris -> Iris,
    hc_cs_big_mike -> Big Mike), which is how the game's files name who it is."""
    if model.startswith('ie_'):                 # a random event's character kit (ie_stawc_f_00): its text names no one
        return 'Random event character'
    n = re.sub(r'^(?:hc_)?(?:cs|u|sc|hc)_', '', model)
    return ' '.join(w.capitalize() for w in n.split('_') if w) or None


# PC saves (presidentsdaughter, 6 Dec 2026, written before any reload) with saved outfits made of NPC clothes, which
# the game swaps for Lucia's default pieces on the next load. Only item ids from it, no personal data. (look,
# the NPC set it comes from, its pieces in the record's order). dev_notes/npc_clothing.md has the decoding.
SWAPPED_LOOKS = (
    ("Andy's look", 'cs_andy', ('41c0cd39', 'cc8f05f5', 'b341856d', '13371736', 'd2d63048')),
    ("Valentina's look", 'cs_valentina', ('750d87d6', '335d8185', '6ae9492b', '66cb1d28', 'da26a2e7', 'a2db0e89')),
    ("Vicki's look", 'cs_vicki', ('25f7f467', '2bef8f94', 'f92ec956', 'f851c44b', '222a479c', '95291f3d', 'a617fc3f')),
    ("Vicki's beach look", 'cs_vicki', ('5981b546', '222a479c', '54451fcd', 'b9871841', 'aa0bc8d2', '11a1bdcf', '18b3299a')),
    # a second save of hers (6 Dec 2026): the random event character kit ie_stawc_f_00 (joaat 7959c120, in
    # character_kits_streamed.rpf), its outfit 3 (a320849d, "undies gstring, bra bikini"), piece for piece
    ('Beach look (ambient)', 'ie_stawc_f_00', ('610aef6a', '67af8a89', 'cb5ba5db', '5358c372', '8b902ec1', 'd9ba856c')),
)


def looks(parts_dir, by_model, cat):
    """SWAPPED_LOOKS with, per piece, whether it is a catalogue item and the catalogue items of its garment model for
    Lucia (the shops' colours of the same piece, uncapped): [(name, npc, [(piece, model, in catalogue, [items])])]."""
    drawable = {}
    for f in Path(parts_dir).glob('*/parts.json'):
        d = json.loads(f.read_text())
        for p in d.get('parts', []):
            for v in p.get('variants', []):
                drawable.setdefault(v['item'], p.get('drawable', ''))
    out = []
    for name, npc, pieces in SWAPPED_LOOKS:
        rows = []
        for g in pieces:
            mo = _model_of_drawable(drawable.get(g, ''))
            rows.append((g, mo, g in cat and 'L' in cat[g]['c'], sorted(by_model.get((mo, 'L'), ())) if mo else []))
        out.append((name, npc, rows))
    return out


def build(parts_dir):
    cat = {}                                    # item id -> catalogue entry (wardrobe list only)
    by_model = {}                               # (model, who code) -> [item ids]
    names = {e['id']: e.get('n') for e in itemcatalog.ITEMS}
    for h, v in garmentdata.FOUND.items():
        names.setdefault(h, v[0])
    for e in itemcatalog.ITEMS:
        if e['l'] != 4:
            continue
        cat[e['id']] = e
        m = _model_of_name(names.get(e['id']))
        if m:
            for c in e['c']:
                by_model.setdefault((m, c), []).append(e['id'])
    exact, model, counts, people, fits = {}, {}, {'exact': 0, 'model': 0, 'none': 0}, {}, {}
    for f in sorted(Path(parts_dir).glob('*/parts.json')):
        d = json.loads(f.read_text())
        mname = d.get('model') or f.parent.name
        fits[mname] = d.get('fit')
        if mname in PLAYERS or d.get('fit') not in FITS:
            continue
        code = FITS[d['fit']]
        who = d.get('display') or _pretty(mname)
        for p in d.get('parts', []):
            if p.get('kind') not in ('clothing', 'accessory'):
                continue
            mo = _model_of_drawable(p.get('drawable', ''))
            for v in p.get('variants', []):
                it = v['item']
                e = cat.get(it)
                if e and code in e['c']:
                    exact.setdefault(it, set()).add(who or '')
                    counts['exact'] += 1
                elif mo and 0 < len(by_model.get((mo, code), ())) <= MAX_MODEL:
                    for i in by_model[(mo, code)]:
                        model.setdefault(i, set()).add(who or '')
                    counts['model'] += 1
                else:
                    counts['none'] += 1
                if who:
                    people.setdefault(who, code)
    for i in exact:                              # an exact match says more than a same-model one
        model.pop(i, None)
    return exact, model, counts, people, fits, looks(parts_dir, by_model, cat)


def render(exact, model, counts, people, fits, swapped):
    from collections import Counter
    fc = Counter(v for k, v in fits.items() if k not in PLAYERS)
    def table(d):
        return '{\n' + ''.join('    %s: %s,\n' % (json.dumps(k), json.dumps(sorted(v))) for k, v in sorted(d.items())) + '}'
    return ('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.\n'
            '"""Catalogue garments other characters wear (1.52.0, the Wardrobe\'s "Worn by other characters"). Generated by\n'
            'tools/gen_npcgarments.py from the game\'s ped data; do not edit. dev_notes/npc_clothing.md has the research.\n\n'
            'DISPLAY ONLY: who wears an item. What may be written is decided by itemcatalog and items.apply as for any garment.\n'
            'WORN_BY: catalogue wardrobe item -> the characters whose own outfits use exactly that item (the set\'s display name, or\n'
            '  its model name without the cast prefix where it has none). The item is the same one the game sells Lucia (fr1) or Jason (mr1).\n'
            'SAME_MODEL: catalogue wardrobe item -> the characters who wear the same garment model in a colour the catalogue\n'
            '  doesn\'t have (that colour has no item-database entry, so it can\'t be owned).\n'
            'COUNTS: the clothing and accessory variants of the %d characters on the fr1 or mr1 body: %d exact, %d same model,\n'
            '  %d with no ownable item (not offered). Characters by body fit: %s.\n"""\n'
            % (sum(fc[f] for f in FITS), counts['exact'], counts['model'], counts['none'],
               ', '.join('%s %d' % (k or 'none', v) for k, v in sorted(fc.items(), key=lambda x: -x[1])))
            + 'WORN_BY = ' + table(exact) + '\n'
            + 'SAME_MODEL = ' + table(model) + '\n'
            + 'COUNTS = %s\n' % json.dumps(counts, sort_keys=True)
            + 'PEOPLE = %s\n' % json.dumps(dict(sorted(people.items())), ensure_ascii=False)
            + '# SWAPPED_LOOKS: NPC looks two PC saves held as Lucia\'s saved outfits, which the game swaps for her default\n'
            + '# pieces on load (dev_notes/npc_clothing.md): per piece [item, garment model, a catalogue item for Lucia,\n'
            + '# the catalogue items of its model for Lucia]. None of the pieces can be owned, so none is offered.\n'
            + 'SWAPPED_LOOKS = [\n' + ''.join('    [%s, %s, [\n%s    ]],\n' % (json.dumps(n), json.dumps(npc), ''.join(
                '        [%s, %s, %s, %s],\n' % (json.dumps(r[0]), json.dumps(r[1]), r[2], json.dumps(r[3])) for r in rows)) for n, npc, rows in swapped) + ']\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--parts', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    text = render(*build(a.parts))
    if a.check:
        sys.exit(0 if OUT.read_text() == text else 1)
    OUT.write_text(text)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
