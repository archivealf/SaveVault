# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Checks the wardrobe catalogue against the game's own item database and fills the gaps (1.52.0): every garment and
cosmetic the game defines for Lucia or Jason is either in engine/itemcatalog.py, or listed in
engine/gamewardrobeitems.py with its game name and the reason Save Garage doesn't offer it.

    python3 -I tools/gen_itemdbwardrobe.py --catalog <catalog_sp.zmt> --text <text dir> [--check]

--catalog, --text  as tools/gen_gamenames.py (the item database decoded by vicerpf, the English text tables as JSON).
--check            build and compare with engine/itemcatalog.py and engine/gamewardrobeitems.py; exit 1 when they differ.
The game files are read as data at run time and never copied: only ids, slots and names come out of them.

WHAT THE ITEM DATABASE SAYS ABOUT A WARDROBE ITEM (checked against the catalogue, item for item)
  type ca2065a9    c2286f01 a garment, b9b40a57 a cosmetic (hair, beard, makeup, tattoo, nails, grillz, piercing)
  f964bfb7 tags    207ec4af Lucia's, ba83522e Jason's (none: a cosmetic for nobody in particular, such as most tattoos)
  bb4d7354 slots   its wardrobe slots: 1b69504d, which nearly every garment has, and the slot the catalogue gives it
  Of the 4,585 catalogue garments and cosmetics in the item database, every one has its catalogue slot among these
  slots, and every garment's character tag is its catalogue 'c'.

WHAT IS ADDED (tag 'itemdb')
  A game item not in the catalogue is added when the item database gives it one character, exactly one slot besides
  1b69504d, a name in the game's text, and the catalogue already has that character's items at that slot, nearly all
  of one kind and page category (OFFER_SHARE): the new row takes that kind and category, and list 4 (wardrobe)
  for a garment, else the list those items have. These are shop items the
  game defines but no save Save Garage has seen holds, so the game may still drop one; the page tags them, and the bulk
  unlocks (items.clothing_ids) leave them out until a PS5 test.
ARMOUR (1.57.0, findings wearables.md #1)
  The item database gives the shop's Body Armor vest (garment_s01_armortorsomilitary_<body>_000_001 to _004: Black,
  Earthy Green, Brown, Brown Camo) and the motocross chest guards (armortorsomotorcross_<body>_000_001) the vest's six
  slots: the wardrobe's armour row slotid_wardrobe_armor_torso (9fd13851), where the game keeps a bought vest, the
  three locker slots and two others. Each is offered for its one character at 9fd13851, kind clothing, category other,
  list 4 (the vest's own row, items.py), tag itemdb as the rest here: one at a time, never in the bulk unlocks, and
  never given by an outfit (items.OWNER_ONLY). Lucia's Earthy Green 39fc8baa stays out (equip.HIDES); Jason's second
  set (_005 to _008, two slots, no locker) and Lucia's vest costume colours are not offered.
WHAT IS NOT OFFERED (gamewardrobeitems.NOT_OFFERED, with the reason)
  a piece a PS5 showed hiding a saved outfit (equip.HIDES) or dropping after a load (garmentdrops.DROPPED),
  no character (most tattoos, hair colours, the 'Male' and 'Female' body items), several slots (body armour), no slot
  the catalogue knows for that character, or no name in the game's text.
"""
import argparse
import collections
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import equip  # noqa: E402
import garmentdrops  # noqa: E402
import featurelib as fl  # noqa: E402
import hairdata  # noqa: E402

spec = importlib.util.spec_from_file_location('gen_gamenames', ROOT / 'tools' / 'gen_gamenames.py')
GG = importlib.util.module_from_spec(spec)
spec.loader.exec_module(GG)

CATALOG = ROOT / 'engine' / 'itemcatalog.py'
OUT = ROOT / 'engine' / 'gamewardrobeitems.py'
GARMENT, COSMETIC = 0xc2286f01, 0xb9b40a57
TAGS_F, SLOTS_F, TAG, SLOT = 0xf964bfb7, 0xbb4d7354, 0xe9806307, 0xac2f285c
LUCIA, JASON = 0x207ec4af, 0xba83522e
EVERY = '1b69504d'                        # the slot nearly every garment has besides its own
OFFER_SHARE = 0.8
VEST_SLOT = '9fd13851'                    # slotid_wardrobe_armor_torso: the vest's wardrobe row (ARMOUR)
ARMOUR = frozenset('%08x' % fl.joaat(n) for n in
                   ['garment_s01_armortorsomilitary_%s_000_%03d' % (b, v) for b in ('fr1', 'mr1') for v in (1, 2, 3, 4)]
                   + ['garment_s01_armortorsomotorcross_%s_000_001' % b for b in ('fr1', 'mr1')])
MARK = 'ITEM DATABASE ITEMS:'
TAG_TEXT = 'in the game\'s item database but never seen in a save: the game may drop it; not tested on a PS5'


def read_db(catalog, text):
    """{item id: (type, who 'L'/'J'/'LJ'/'', [slots], name, variant)} of the item database's garments and cosmetics."""
    root = GG.Pso(Path(catalog).read_bytes()).root_obj()
    words = GG.read_text(text)
    rel = {e[GG.KEY]: {r[GG.REL_KIND]: r[GG.REL_TARGETS] for r in e[GG.VALUE][GG.REL_LIST]} for e in root[GG.RELATIONS_MAP]}
    out = {}
    for e in root[GG.ITEMS_MAP][GG.ITEM_MAP_FIELD]:
        i, v = e[GG.KEY], e[GG.VALUE]
        if v[GG.TYPE] not in (GARMENT, COSMETIC):
            continue
        tags = set()
        for d in v.get(TAGS_F) or []:
            tags |= {x for k, x in d.items() if k == TAG}
        who = ('L' if LUCIA in tags else '') + ('J' if JASON in tags else '')
        slots = []
        for d in v.get(SLOTS_F) or []:
            slots += ['%08x' % x for x in d.values() if isinstance(x, int)]
        r = rel.get(i) or {}
        name = next((GG.clean(words[x]) for x in r.get(GG.NAME, []) if words.get(x)), None)
        variant = next((GG.clean(words[x]) for x in r.get(GG.VARIANT, []) if words.get(x)), None)
        out['%08x' % i] = ('garment' if v[GG.TYPE] == GARMENT else 'cosmetic', who, slots, name, variant if variant != name else None)
    return out


def plan(db, items):
    """(rows to add, {id: [name, kind, who, reason]} not offered)."""
    cat = {e['id']: e for e in items if 'itemdb' not in e['tg']}
    at = collections.defaultdict(collections.Counter)                     # (who, slot) -> (k, cat) counts
    lists = collections.defaultdict(collections.Counter)                  # (who, slot, k, cat) -> list counts
    for e in cat.values():
        for c in e['c']:
            at[(c, e['s'])][(e['k'], e['cat'])] += 1
            lists[(c, e['s'], e['k'], e['cat'])][e['l']] += 1
    rows, skip = [], {}
    for h, (kind, who, slots, name, variant) in sorted(db.items()):
        if h in cat:
            continue
        shown = (name + (' (%s)' % variant if variant else '')) if name else None
        own = [s for s in slots if s != EVERY]
        why = None
        hides = {x for v in equip.HIDES.values() for x in v}
        if int(h, 16) in hides:
            why = 'a PS5 showed it hiding a saved outfit (equip.HIDES)'
        elif int(h, 16) in garmentdrops.DROPPED:
            why = 'the owner\'s PS5 dropped it after a load (garmentdrops.DROPPED)'
        elif not shown:
            why = 'no name in the game\'s text'
        elif who not in ('L', 'J'):
            why = 'the item database gives it no character' if not who else 'the item database gives it to both characters'
        elif h in ARMOUR and VEST_SLOT in own:          # ARMOUR: at the vest's own wardrobe row
            rows.append({'id': h, 'k': 'clothing', 'l': 4, 'c': who, 's': VEST_SLOT, 'cat': 'other', 'tg': ['itemdb']})
            continue
        elif len(own) != 1:
            why = 'the item database gives it %s' % ('no slot of its own' if not own else 'several slots (%s)' % ', '.join(own))
        else:
            c = at.get((who, own[0]))
            best = c.most_common(1)[0] if c else None
            if not best or best[1] < OFFER_SHARE * sum(c.values()):
                why = 'the catalogue has no %s item at its slot %s to take the kind and category from' % (
                    'Lucia' if who == 'L' else 'Jason', own[0])
        if why:
            skip[h] = [shown, kind, who, why]
            continue
        k, pc = best[0]
        lst = 4 if kind == 'garment' else lists[(who, own[0], k, pc)].most_common(1)[0][0]   # a garment is a wardrobe item
        rows.append({'id': h, 'k': k, 'l': lst, 'c': who, 's': own[0], 'cat': pc, 'tg': ['itemdb']})
    return rows, skip


def lit(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':')).replace('"tested":true', '"tested":True')


def paragraph(lines, mark, para, before=('GAME DATA ITEMS:', 'STORY GARMENTS:')):
    out, skip = [], False
    for line in lines:
        if line.startswith(mark):
            skip = True
            continue
        if skip:
            if line.startswith('  '):
                continue
            skip = False
        out.append(line)
    end = out.index('"""', 1)
    for b in before:                                    # before the other generators' paragraphs (they put theirs last)
        at = next((i for i, x in enumerate(out[:end]) if x.startswith(b)), None)
        if at is not None:
            end = at
            break
    return out[:end] + para + out[end:]


def build_catalog(text, rows):
    lines = [x for x in text.split('\n') if not (x.startswith('    {"id":') and '"itemdb"' in x)]
    n = collections.Counter(r['c'] for r in rows)
    lines = paragraph(lines, MARK, [
        MARK + ' %d garments and cosmetics (%d for Lucia, %d for Jason) the game\'s item database defines for one' % (
            len(rows), n['L'], n['J']),
        '  character that no save had shown (tag itemdb, 1.52.0, tools/gen_itemdbwardrobe.py): slot from the item database,',
        '  kind and category from the catalogue\'s items at that slot. Not tested on a PS5; the bulk unlocks leave them out.'])
    tags = next(i for i, x in enumerate(lines) if x.startswith('TAGS = '))
    t = json.loads(lines[tags][len('TAGS = '):])
    t['itemdb'] = TAG_TEXT
    lines[tags] = 'TAGS = ' + lit(t)
    start = lines.index('ITEMS = (')
    end = lines.index(')', start)
    body = lines[start + 1:end]
    for r in rows:                                      # into the block of its kind, in id order
        same = [i for i, x in enumerate(body) if x.startswith('    {"id":"') and '"k":"%s"' % r['k'] in x]
        pos = next((i for i in same if body[i][11:19] > r['id']), same[-1] + 1)
        body.insert(pos, '    ' + lit(r) + ',')
    return '\n'.join(lines[:start + 1] + body + lines[end:])


def render(db, rows, skip):
    reasons = collections.Counter(v[3].split(' (')[0] for v in skip.values())
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The game's wardrobe items, checked against the catalogue (1.52.0). Generated by tools/gen_itemdbwardrobe.py from the
game's item database and English text (the owner's game files, read at run time); do not edit.

GAME_ITEMS: every garment and cosmetic id in the game's item database (%d): each is in itemcatalog.ITEMS (some of them
  added from the item database, tag itemdb) or in NOT_OFFERED (tests/test_wardrobe_names.py checks it).
NOT_OFFERED: id -> [the game's name or None, 'garment' or 'cosmetic', who ('L', 'J', 'LJ' or ''), why Save Garage
  doesn't offer it]. Display only. Reasons: %s.
"""
''' % (len(db), '; '.join('%s %d' % (k, v) for k, v in reasons.most_common()))
    ids = sorted(db)
    body = 'GAME_ITEMS = frozenset("""\n' + '\n'.join(' '.join(ids[i:i + 12]) for i in range(0, len(ids), 12)) + '\n""".split())\n\n'
    body += 'NOT_OFFERED = {\n' + ''.join('    %s: %s,\n' % (json.dumps(h), json.dumps(v, ensure_ascii=False).replace('null', 'None'))
                                         for h, v in sorted(skip.items())) + '}\n'
    return head + body


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--text', required=True, type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    import itemcatalog
    db = read_db(a.catalog, a.text)
    cat = {e['id']: e for e in itemcatalog.ITEMS if 'itemdb' not in e['tg']}
    bad = [h for h, v in db.items() if h in cat and cat[h]['s'] not in v[2]]
    if bad:
        raise SystemExit('catalogue slots the item database doesn\'t give: %s' % bad[:10])
    rows, skip = plan(db, itemcatalog.ITEMS)
    new_c = build_catalog(CATALOG.read_text('utf-8'), rows)
    new_m = render(db, rows, skip)
    for t in (new_c, new_m):
        if '—' in t:
            raise SystemExit('an em dash')
    inc = sum(1 for h in db if h in cat)
    print('game wardrobe items', len(db), '| in the catalogue before', inc, '| added', len(rows),
          dict(collections.Counter((r['k'], r['c']) for r in rows)), '| not offered', len(skip))
    print('  not offered:', dict(collections.Counter(v[3].split(' (')[0] for v in skip.values())))
    print('  hair kits among the not offered (named in storyhair):', sum(1 for h in skip if int(h, 16) in hairdata.STYLES | hairdata.COLOURS))
    if a.check:
        same = CATALOG.read_text('utf-8') == new_c and OUT.exists() and OUT.read_text('utf-8') == new_m
        print('up to date' if same else 'differs')
        sys.exit(0 if same else 1)
    CATALOG.write_text(new_c, 'utf-8')
    OUT.write_text(new_m, 'utf-8')
    print('wrote', CATALOG, 'and', OUT)


if __name__ == '__main__':
    main()
