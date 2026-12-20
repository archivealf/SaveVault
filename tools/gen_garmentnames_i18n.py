# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garmentnames_i18n.py: the wardrobe's garment names in the page's other languages. DISPLAY ONLY, like
garmentnames.py.

    python3 -I tools/gen_garmentnames_i18n.py --catalog <catalog_sp.zmt> --lang <lang dir> [--desc <dir>] [--check]

--catalog   the game's single-player item database as vicerpf writes it decoded (see tools/gen_gamenames.py)
--lang      the folder holding the game's text tables per language as JSON, as `vicerpf convert` writes
            data.rpf/data/lang/<language>_final.rpf (american_final.rpf, german_final.rpf, ...); only the idb_clothing,
            idb_cosmetic and idb_phone_mod tables are read
--desc      a folder of desc_<code>.json files ({"English": "translation"}): Save Garage's own descriptive names
            (garmentnames.LABELS words that aren't the game's text, and itemcatalog.TYPES), translated with the page's
            translation tooling. Without it the module's present DESC is kept.
--check     build and compare with engine/garmentnames_i18n.py; exit 1 when they differ (nothing written)
The game files are read as data at run time and never copied: only the names below come out of them.

THE NAMES
  The item database links an item id to two text labels (tools/gen_gamenames.py, THE LINK): its name and its variant
  (a garment's colour or print). The labels are the same in every language; each language's text tables give their
  text. A name is "Name (Variant)", the variant left out where it is the name, exactly as the English names of
  garmentnames.py and gamenames.py are made (the English tables reproduce every one of them; checked here).
  ITEMS holds every item of the item database whose name label is a clothing, cosmetic or phone text (the wardrobe's
  items), TEXT the labels' text per language. The game ships no Dutch, Arabic, Turkish or Vietnamese text: the page
  shows the game's English names there, as the game itself does for those players, and translates only Save Garage's
  own descriptive names (DESC).
  A name the game ships under an item's model ("Senator Mask") or as a colour in brackets ("Dress trousers (Black
  Satin)") is Save Garage's choice of item but the game's text: a garmentnames.LABELS entry that isn't 'game' and whose
  English is the text of a label of the English tables resolves through that label (OWN), and so does the colour in
  brackets of a 'colour' entry (the item's own variant label). Words outside the brackets that are no label's text come
  from DESC.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import gen_gamenames as GG  # noqa: E402
import garmentnames  # noqa: E402
import itemcatalog as IC  # noqa: E402

OUT = ROOT / 'engine' / 'garmentnames_i18n.py'
TABLES = ('idb_clothing', 'idb_cosmetic', 'idb_phone_mod')
# the page's languages (ui/i18n.js) -> the game's text tables; None: the game has no text in that language
LANGS = {'de': 'german', 'nl': None, 'fr': 'french', 'es': 'spanish', 'pt-BR': 'brazilian', 'it': 'italian',
         'pl': 'polish', 'ru': 'russian', 'ar': None, 'ja': 'japanese', 'ko': 'korean', 'zh-CN': 'chinesesimp',
         'zh-TW': 'chinesetrad', 'tr': None, 'vi': None}


def read_tables(folder):
    """{label hash: text} of the clothing and cosmetic tables of one language."""
    out = {}
    for t in TABLES:
        f = Path(folder) / (t + '.json')
        for k, v in json.loads(f.read_text('utf-8')).items():
            try:
                out[int(k, 16)] = GG.clean(v)
            except ValueError:
                continue
    return out


def split_colour(words):
    """("Dress trousers", "Black Satin") of "Dress trousers (Black Satin)"; (words, None) without brackets."""
    m = re.fullmatch(r'(.*\S) \(([^()]+)\)', words)
    return (m.group(1), m.group(2)) if m else (words, None)


def descriptive():
    """Save Garage's own English names to translate: the non-game words of garmentnames.LABELS (a 'colour' entry's words
    outside the brackets) and the type words. The NPC-only display names kept in English (garmentnames.NPC_ENGLISH_ONLY:
    the hairstyles and character chains other characters wear) are left out, as the try-on pieces are."""
    keep_english = getattr(garmentnames, 'NPC_ENGLISH_ONLY', frozenset())
    return sorted({split_colour(v[0])[0] if v[4] == 'colour' else v[0]
                   for h, v in garmentnames.LABELS.items() if v[4] != 'game' and h not in keep_english}
                  | set(IC.TYPES.values()))


def own_labels(rel, en):
    """OWN: {item hash: [name label or None, colour label or None]} for garmentnames.LABELS entries that aren't 'game'
    but are the game's text: the words are a label's English text, or a 'colour' entry's colour in brackets is."""
    by_text = {}
    for x, t in sorted(en.items()):
        by_text.setdefault(t, x)                                   # the lowest label of a text (they are one a text)
    out = {}
    for h, p in sorted(garmentnames.LABELS.items()):
        if p[4] == 'game':
            continue
        if p[0] in by_text:
            out[h] = [by_text[p[0]], None]
            continue
        if p[4] != 'colour':
            continue
        words, colour = split_colour(p[0])
        if colour is None:
            continue
        mine = [x for x in rel.get(int(h, 16), {}).get(GG.VARIANT, []) if en.get(x) == colour]
        c = mine[0] if mine else by_text.get(colour)
        if c is None:
            raise SystemExit('%s: no label has the colour %r' % (h, colour))
        out[h] = [by_text.get(words), c]
    return out


def build(catalog, lang_dir, desc_dir):
    _, rel = GG.read_catalog(catalog)
    lang_dir = Path(lang_dir)
    en = read_tables(lang_dir / 'american_final.rpf')
    items = {}
    for h, r in rel.items():
        name = next((x for x in r.get(GG.NAME, []) if x in en), None)
        variant = next((x for x in r.get(GG.VARIANT, []) if x in en), None)
        if name is None and r.get(GG.NAME):
            continue                                           # its name's label has no text here: not a wardrobe item
        name = name if name is not None else variant
        if name is None:
            continue
        if variant is not None and en[variant] == en[name]:
            variant = None
        items['%08x' % h] = [name, variant]
    # the check: the English made this way is garmentnames' game text, for every one of them
    # (1.52.0: garmentnames may add a note in the brackets, "Old Person Mask (Weathered Red, old woman)")
    for h, p in garmentnames.LABELS.items():
        if p[4] == 'game' and h in items:
            n, v = items[h]
            t = en[n] + (' (%s)' % en[v] if v is not None else '')
            note = t[:-1] + ', ' if v is not None else t + ' ('
            if t != p[0] and not (p[0].startswith(note) and p[0].endswith(')')):
                raise SystemExit('%s: %r is not garmentnames %r' % (h, t, p[0]))
    own = own_labels(rel, en)
    used = sorted({x for p in list(items.values()) + list(own.values()) for x in p if x is not None})
    text = {}
    for code, game in LANGS.items():
        if not game:
            continue
        t = read_tables(lang_dir / ('%s_final.rpf' % game))
        text[code] = {'%08x' % x: t[x] for x in used if t.get(x)}
    if desc_dir:
        want, desc = descriptive(), {}
        for code in LANGS:
            d = json.loads((Path(desc_dir) / ('desc_%s.json' % code)).read_text('utf-8'))
            desc[code] = {k: d[k].strip() for k in want if d.get(k, '').strip()}
    else:
        try:
            import garmentnames_i18n as cur
            desc = cur.DESC
        except ImportError:
            desc = {}
    hx = lambda p: ['%08x' % x if x is not None else None for x in p]
    return {h: hx(p) for h, p in items.items()}, {h: hx(p) for h, p in own.items()}, text, desc


def render(items, own, text, desc):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The wardrobe's garment names in the page's other languages. Generated by tools/gen_garmentnames_i18n.py from the
game's item database and its text in each language it ships (the owner's game files, read at run time); do not edit.

DISPLAY ONLY, like garmentnames.py: names for people to read and search. Nothing that checks or writes a save reads
them.

LANGS: the page's language -> the game's text tables it comes from; None: the game ships no text in it (Dutch, Arabic,
  Turkish, Vietnamese), so the game's English names stay, as the game shows them to those players.
ITEMS: item hash -> [name label, variant label or None], the same labels in every language.
OWN: item hash -> [name label or None, colour label or None] for Save Garage's own names (garmentnames.LABELS entries
  that aren't 'game') that are the game's text all the same: a garment model's name ("Senator Mask"), or a colour in
  brackets ("Dress trousers (Black Satin)", the words outside them from DESC). Where the game ships no text (Dutch,
  Arabic, Turkish, Vietnamese) the game's English stays, as for the game's names.
TEXT: language -> {label: text}.
DESC: language -> {English: translation} for Save Garage's own descriptive names (garmentnames.LABELS words that aren't
  the game's text, and itemcatalog.TYPES), translated with the page's translation tooling.
names(lang) gives {item hash: name} for the page; coverage() what share of the wardrobe's names each language has.
"""
'''
    j = lambda v: json.dumps(v, ensure_ascii=False)
    body = 'LANGS = %s\n\n' % json.dumps(LANGS).replace('null', 'None')
    table = lambda t: ''.join('        %s: %s,\n' % (j(k), j(v)) for k, v in sorted(t.items()))
    body += 'ITEMS = {\n' + ''.join('    %s: %s,\n' % (j(h), j(v).replace('null', 'None'))
                                   for h, v in sorted(items.items())) + '}\n\n'
    body += 'OWN = {\n' + ''.join('    %s: %s,\n' % (j(h), j(v).replace('null', 'None'))
                                 for h, v in sorted(own.items())) + '}\n\n'
    body += 'TEXT = {\n' + ''.join('    %s: {\n%s    },\n' % (j(c), table(t)) for c, t in text.items()) + '}\n\n'
    body += 'DESC = {\n' + ''.join('    %s: {\n%s    },\n' % (j(c), table(t)) for c, t in desc.items()) + '}\n'
    tail = '''

def name(lang, h):
    """The game's name of a wardrobe item (int or 8 hex digits) in a language, its variant in brackets, or None."""
    p, t = ITEMS.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff)), TEXT.get(lang)
    if not p or not t or p[0] not in t or (p[1] and p[1] not in t):
        return None
    return t[p[0]] + (' (%s)' % t[p[1]] if p[1] else '')


def own(lang, h, words):
    """Save Garage's own name of an item (garmentnames.LABELS words that aren't 'game') in a language, or None: through
    the game's labels where they are its text (OWN), else DESC."""
    d, t, o = DESC.get(lang, {}), TEXT.get(lang), OWN.get(h)
    if not o:
        return d.get(words)
    base, colour = words, None
    if o[1]:
        base, colour = words[:words.rindex(' (')], words[words.rindex(' (') + 2:-1]
    n = (t.get(o[0]) if t is not None and o[0] else None) or d.get(base) or (base if t is None and o[0] else None)
    if o[1]:
        c = t.get(o[1]) if t is not None else colour
        return n + ' (%s)' % c if n and c else None
    return n


def names(lang):
    """{item hash: name in this language} for the page: the game's text where it has the item, else Save Garage's own
    descriptive name translated (garmentnames.LABELS); {} for English or a language Save Garage doesn't know."""
    import garmentnames
    if lang not in LANGS:
        return {}
    out = {}
    for h, p in garmentnames.LABELS.items():
        n = name(lang, h) if p[4] == 'game' else own(lang, h, p[0])
        if n:
            out[h] = n
    for h in ITEMS:
        if h not in out:
            n = name(lang, h)
            if n:
                out[h] = n
    return out


def types(lang):
    """{type token: type word in this language} for itemcatalog.TYPES (the names of pieces with no other name)."""
    import itemcatalog
    d = DESC.get(lang, {})
    return {k: d[v] for k, v in itemcatalog.TYPES.items() if v in d}


def coverage():
    """{lang: {"game": [translated, of], "own": [translated, of], "all": [translated, of]}} over garmentnames.LABELS:
    the game's names, Save Garage's own descriptive ones, and both."""
    import garmentnames
    out = {}
    for lang in LANGS:
        n, g, o = names(lang), [0, 0], [0, 0]
        for h, p in garmentnames.LABELS.items():
            c = g if p[4] == 'game' else o
            c[1] += 1
            c[0] += h in n
        out[lang] = {'game': g, 'own': o, 'all': [g[0] + o[0], g[1] + o[1]]}
    return out
'''
    return head + body + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--lang', required=True, type=Path)
    ap.add_argument('--desc', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    items, own, text, desc = build(a.catalog, a.lang, a.desc)
    out = render(items, own, text, desc)
    if '\u2014' in out:
        raise SystemExit('an em dash in the names')
    print('items', len(items), 'own', len(own), 'labels', {c: len(t) for c, t in text.items()},
          'descriptive', {c: len(t) for c, t in desc.items()})
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == out
        print('up to date' if same else 'engine/garmentnames_i18n.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(out, 'utf-8')
    print('wrote', OUT, len(out), 'bytes')


if __name__ == '__main__':
    main()
