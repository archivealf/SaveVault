# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character looks (1.57.0, experimental): other characters' faces, hair and bodies for Lucia and Jason, from the game's
ped data. Writes engine/charlooksdata.py; engine/charlooks.py has the research and the write.

    python3 -I tools/gen_charlooks.py --vars <dir> [--vars <dir> ...] --parts <dir> [--parts <dir> ...] --lucia <file>
                                      --jason <file> [--pick <model>=<file> ...] [--labels <file> --text <dir>] [--check]

--vars    folders of SixNG `ped-variations <resource>` outputs, <dir>/<model>.json, one per character (cs_*, fr1 or mr1;
          the resource is the model's entry in SixNG's ped_models index); a model in several folders: the first one's
--parts   folders of SixNG `ped-parts <model> -o <dir>` outputs (<dir>/<model>/parts.json): each character's body fit,
          display name, resource and drawable names
--lucia, --jason   the players' own `ped-variations` outputs (player_story000_00 and _01), whose kits are the ones a
          look replaces
--lucia-look, --jason-look   the players' `ped-look` outputs (player_story000_00.look.json, _01): the items they name
          as not drawn in the third person (first-person hands, an anatomical layer) are never replaced
--pick    a whole look as a list of (item, state) pairs for one character, in the community file form
          (<Item hash="0x..." variant="0x..."/>; only item ids and states are read): its kits are used for that
          character instead of the default pick below, each checked against the character's own ped data
--labels  tools/charlooks_labels.tsv: per character whose set has no display name, the game text label that names it
          (text table and label hash); --text the folder of the game's American text tables (SixNG `text`). The name
          is the game's string (labels()). A labelled character needs no ped-parts output: its fit comes from its head
          drawables (fit_of()) and its look from its variations alone (1.57.0, the characters players asked for)
--check   build and compare with engine/charlooksdata.py; exit 1 when they differ
The game files are read as data at run time and never copied: only item ids, states, roles, model names and display
names come out of them.

ROLES (role(): from the variation item's tags, layer and drawable, the way the game's own sets are built)
  face  head (the head mesh: tag 1c114e61, or 4bfd27dd alone on a generic head), eyes, eye caps, teeth, brows, lashes, the face and skin overlays (tag
        37192355 with an opacity in ae947435), the complexion (tag 0d6de047) and face decals (decorations on the overlay
        layer c31870ed: make-up)
  hair  the hairstyle (tag 002f77d9 has_hair) and the hair colour (items with a strand colour, or an untagged kit on the
        overlay layer, the shape of the barber's colours)
  body  hands and feet (the upper and lower body skin, layers b4d9d470 and e0622b84: the same drawables for every fr1 or
        mr1 character, retextured, or a creature's own body, cs_farmm_bodyuppercau_mr1_000; a skin set with no
        drawable names is known by its two layers, SKIN), the build preset (tag
        36313cc7, a body-shape preset), body-shape controls (tag 6b3fb5a6) and body decals (decorations with no
        drawable on another layer: tattoos)
  outfit  the rest of the character's first listed outfit: garments, jewellery, nails, piercings
  Kept (no role): first-person hands (drawable _fp), body hair (scextrahiddenpoly, bodyhair, leghair), underwear.

A CHARACTER IS OFFERED when its body fit is the player's (fr1 Lucia, mr1 Jason) and its data has a whole look: one head
set (head, eyes, eye caps, teeth; a set with several heads is a group of people, 'one_head', unless every head is the
character's own, cs_raul_head_mr1_lat_000 and _002: the first is kept), brows, lashes (Lucia's side), a hairstyle with a colour, hands and feet, and a listed
outfit, and the game's data names it (the set's display name: the story cast the game titles; else a --labels row;
'unnamed' otherwise; a labelled character on another body is left out as 'body <fit>'), except NAMED: cs_jason_old, an older head of Jason's, cs_jason_old_head_mr1_cau_000_o). Its look: the head set and the grooming set (the unlisted variations), the hairstyle most of its listed outfits
wear with the colour that outfit gives it, the body and build sets, and the first listed outfit (the game viewer's
default look) as the outfit. A --pick replaces that with the given kits (Vicki and Mandy: the community files the owner
supplied; their meta entries f0f1xxxx are no game kits and are left out).
STORY FACES: the players' own listed outfits that give them another face (Lucia's story look 36, d5a7889f, an older
woman's head head_fr1_cau_076_o with a straight bob; Jason's story look 35, 76ecf0d2, head_mr1_cau_006_o): the game's
own disguises, made only of kits in the player's own ped data (story_faces()), offered as face and hair presets.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'engine' / 'charlooksdata.py'
BASE = '44e21c90'
OVERLAY = 'c31870ed'                       # the layer of the head set, the overlays and the colour kits
NAILS = 'edf746ae'
FITS = {'fr1': 'lucia', 'mr1': 'jason'}
GROUP = {'head': 'face', 'eyes': 'face', 'eyecaps': 'face', 'teeth': 'face', 'brows': 'face', 'lashes': 'face',
         'overlay': 'face', 'complexion': 'face', 'decal': 'face',
         'hair': 'hair', 'haircolour': 'hair',
         'hands': 'body', 'feet': 'body', 'build': 'body', 'shape': 'body', 'tattoo': 'body'}
KEPT = re.compile(r'(_fp$|_fp_|^scextrahiddenpoly|^bodyhair|^leghair|^chesthair)')
# Who the offered characters are in the story (the game's display name is kept; these are Save Garage's words)
# Characters offered though their set has no display name (and the name the page gives them)
NAMED = {'cs_jason_old': 'Older Jason'}
ABOUT = {
    'cs_vicki': 'Lucia’s friend from the strip club',
    'cs_mandy': 'the neighbour in the Keys',
}


def role(it, drawable):
    """The role of one variation item (module docstring), or None (kept as it is / not part of a look)."""
    d, t, lay = drawable or it.get('drawable') or '', it.get('tags') or {}, it.get('layer')
    if KEPT.search(d):                             # the ped-parts name first: ped-variations names some by a texture
        return None
    if '1c114e61' in t or '4bfd27dd' in t:
        return 'head'
    if t.get('a9473ab4') == ['eyes'] or re.search(r'_eyes(_full)?$', d):
        return 'eyes'
    if d.startswith('eyecaps'):
        return 'eyecaps'
    if re.match(r'(.+_)?teeth[a-z]*_[a-z]{2}\d_', d):        # teethmodular_mr1_000, or a character's own (..._teethgaps_mr1_000)
        return 'teeth'
    if '2cd31b46' in t or d.startswith('lashes'):
        return 'lashes'
    if '002f77d9' in t:
        return 'hair'
    if t.get('fb1d65c5') == ['head'] or d.startswith('brows'):
        return 'brows'
    if 'strand_colour' in it:
        return 'haircolour'
    if d.startswith('hand_') or re.search(r'_bodyupper[a-z]*_[a-z]{2}\d_', d):   # the upper body skin (a creature's own body)
        return 'hands'
    if d.startswith('feet_') or re.search(r'_bodylower[a-z]*_[a-z]{2}\d_', d):
        return 'feet'
    if '36313cc7' in t:
        return 'build'
    if '6b3fb5a6' in t:
        return 'shape'
    if '37192355' in t:
        return 'overlay'
    if '0d6de047' in t:
        return 'complexion'
    if it.get('decorations') and not it.get('drawable'):
        return 'decal' if lay == OVERLAY else 'tattoo'
    if lay == OVERLAY and not t and not it.get('drawable'):
        return 'haircolour'
    return None


def load_vars(path):
    return list(json.loads(Path(path).read_text()).values())[0]


def load_parts(dirs):
    """model -> parts.json, from every --parts folder."""
    out = {}
    for d in dirs:
        for f in sorted(Path(d).glob('*/parts.json')):
            j = json.loads(f.read_text())
            out[j['model']] = j
    return out


def drawables(parts):
    """item -> drawable name from a parts.json (the names ped-parts resolves; ped-variations names some by texture)."""
    return {v['item']: p['drawable'] for p in (parts or {}).get('parts', []) for v in p['variants'] if v['item']}


SKIN = {'b4d9d470': 'hands', 'e0622b84': 'feet'}    # the layers of a character's skin set (its hands and feet)


def classify(vs, names):
    """item -> (role, state) for every item of a character's variations that has a role. A skin set (an unlisted
    variation of two items, one on each SKIN layer) is the hands and feet even when no drawable name says so (characters
    with no ped-parts output): in all 99 such sets of the characters that have names, the names agree."""
    out = {}
    for v in vs:
        skin = not v.get('listed') and sorted(it.get('layer') or '' for it in v['items']) == sorted(SKIN)
        for it in v['items']:
            r = role(it, names.get(it['item'])) or (SKIN[it['layer']] if skin and not (names.get(it['item']) or it.get('drawable')) else None)
            if r and it['item'] not in out:
                out[it['item']] = (r, it.get('state') or BASE)
    return out


def own(vs, names, look):
    """The player's own look kits: item -> role. Items their look data says aren't drawn in the third person (the
    first-person hands, an anatomical layer: 'not_shown') are left out, so a look never takes them away."""
    hidden = {re.match(r'[0-9a-f]{8}', x).group(0) for o in json.loads(Path(look).read_text())['look']['outfits']
              for x in o.get('not_shown', [])}
    return {i: r for i, (r, _) in classify(vs, names).items() if i not in hidden}


def story_faces(who, vs, names, number):
    """The player's own listed outfits that give them another face (a head that isn't their player_story000 head: a
    story disguise), as presets of the face and hair groups. Their eye caps and teeth come from the player's own head
    set (the disguise outfit doesn't list them, and the face group replaces them). Body decals are left out: a preset's
    body group always has hands and feet."""
    kinds = classify(vs, names)
    own_head = [it for v in vs if not v.get('listed') for it in v['items'] if kinds.get(it['item'], ('',))[0] in ('eyecaps', 'teeth')]
    out = []
    for v in vs:
        if not v.get('listed'):
            continue
        heads = [it for it in v['items'] if kinds.get(it['item'], ('',))[0] == 'head'
                 and not (names.get(it['item']) or it.get('drawable') or '').startswith('player_story')]
        if len(heads) != 1:
            continue
        face = [[it['item'], it.get('state') or BASE] for it in own_head]
        hair = []
        for it in v['items']:
            r = kinds.get(it['item'], ('',))[0]
            if GROUP.get(r) == 'face' and r not in ('eyecaps', 'teeth'):
                face.append([it['item'], it.get('state') or BASE])
            elif GROUP.get(r) == 'hair':
                hair.append([it['item'], it.get('state') or BASE])
        n = number.get(v['id'])
        out.append({'id': 'story_%s' % v['id'], 'model': 'player_story000_00' if who == 'lucia' else 'player_story000_01',
                    'who': who, 'fit': 'fr1' if who == 'lucia' else 'mr1',
                    'name': ('Face from story look %d' % n) if n else 'Story face %s' % v['id'],
                    'about': '', 'src': 'story', 'outfits': 1, 'face': face, 'hair': hair, 'body': [], 'outfit': [],
                    'roles': {it['item']: kinds[it['item']][0] for it in own_head + v['items'] if it['item'] in kinds}})
    return out


def display(model, p):
    """The character's display name: the set's own, else its model name without the cast prefix (as npcgarments)."""
    if p.get('display'):
        return p['display']
    return ' '.join(w.capitalize() for w in re.sub(r'^(cs|hc|u|sc)_', '', model).split('_'))


def _sets(vs, kinds):
    """The unlisted variations that make a look: [(variation, [(item, role, state)])], in the data's order."""
    out = []
    for v in vs:
        if v.get('listed'):
            continue
        rows = [(it['item'], kinds[it['item']][0], it.get('state') or BASE) for it in v['items'] if it['item'] in kinds]
        if rows:
            out.append((v, rows))
    return out


def head_name(it):
    return it.get('drawable') or ((it.get('tags') or {}).get('1c114e61') or [''])[0]


def _one_face(vs, kinds):
    """The variations without the other head sets of a character whose head sets are all its own faces (the same
    `<name>_head_` prefix: cs_raul_head_mr1_lat_000 and _002): the first face is kept. Head sets of different people
    (several prefixes) stay, and the look is 'one_head'."""
    heads = [(v['id'], head_name(it)) for v in vs if not v.get('listed') for it in v['items']
             if kinds.get(it['item'], ('',))[0] == 'head']
    pre = {re.sub(r'_head_.*', '', h) for _, h in heads}
    if len(heads) < 2 or len(pre) != 1 or not all('_head_' in h for _, h in heads):
        return vs
    keep = min(heads, key=lambda x: x[1])[0]
    drop = {vid for vid, _ in heads if vid != keep}
    return [v for v in vs if v['id'] not in drop]


def _look(vs, kinds):
    look = {'face': [], 'hair': [], 'body': []}
    seen = set()
    vs = _one_face(vs, kinds)

    def add(i, r, s):
        if i not in seen:
            seen.add(i)
            look[GROUP[r]].append([i, s])
    for _v, rows in _sets(vs, kinds):
        for i, r, s in rows:
            if r == 'build' and any(kinds[j][0] == 'build' for j, _ in look['body']):
                continue                                 # one build preset: the first set's
            add(i, r, s)
    listed = [v for v in vs if v.get('listed')]
    hairs = collections.Counter(it['item'] for v in listed for it in v['items'] if kinds.get(it['item'], ('',))[0] == 'hair')
    if hairs:
        h = hairs.most_common(1)[0][0]
        first = next(v for v in listed if any(it['item'] == h for it in v['items']))
        for it in first['items']:
            if it['item'] == h or kinds.get(it['item'], ('',))[0] in ('haircolour',):
                add(it['item'], kinds[it['item']][0], it.get('state') or BASE)
        for it in first['items']:                        # brows and lashes the outfit wears, when the sets have none
            r = kinds.get(it['item'], ('',))[0]
            if r in ('brows', 'lashes') and not any(kinds.get(j, ('',))[0] == r for j, _ in look['face']):
                add(it['item'], r, it.get('state') or BASE)
    return look


def outfit(vs, kinds, names):
    """The first listed outfit's pieces with no look role: [[item, state]] (garments, jewellery, nails, piercings)."""
    listed = [v for v in vs if v.get('listed')]
    if not listed:
        return [], None
    v = listed[0]
    return [[it['item'], it.get('state') or BASE] for it in v['items']
            if it['item'] not in kinds and (it.get('drawable') or names.get(it['item']))], v['id']


def complete(look, kinds, who):
    roles = collections.Counter(kinds[i][0] for g in look.values() for i, _ in g)
    if roles['head'] > 1:
        return ['one_head']                         # several head sets: a group of people, not one face
    need = ['head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair', 'hands', 'feet']
    if who == 'lucia':
        need.append('lashes')
    missing = [r for r in need if not roles[r]]
    if not roles['haircolour']:
        missing.append('haircolour')
    return missing


def pick(path):
    return [(h.lower(), s.lower()) for h, s in re.findall(r'hash="0x([0-9A-Fa-f]{8})" variant="0x([0-9A-Fa-f]{8})"',
                                                           Path(path).read_text())]


FIT = re.compile(r'_head_([a-z]{2}\d)_')


def fit_of(vs):
    """The body fit of a character with no ped-parts output, from its head drawables (cs_nicole_head_fr1_asi_000_m_full,
    or the head tag's value): 'fr1', 'mr1', ..., or None when its heads name no fit or more than one."""
    fits = set()
    for v in vs:
        for it in v['items']:
            t = it.get('tags') or {}
            for d in [it.get('drawable') or ''] + list(t.get('1c114e61') or []):
                m = FIT.search(d)
                if m and ('1c114e61' in t or re.search(r'_head_[a-z]{2}\d_[a-z]{3}_\d{3}_[a-z](_full)?$', d)):
                    fits.add(m.group(1))
    return fits.pop() if len(fits) == 1 else None


def labels(path, text):
    """model -> (display name, 'table:label') from the game's own text: each row of --labels names the text table and
    the label hash (joaat of the label) whose string is that character's name; --text is the folder of the game's
    American text tables (SixNG `text` output, <table>.json: label hash -> string). The string is read from the game's
    data at run time, never typed here."""
    out = {}
    if not path:
        return out
    tables = {}
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        model, table, label = line.split()
        if table not in tables:
            tables[table] = json.loads((Path(text) / ('%s.json' % table)).read_text(encoding='utf-8'))
        s = (tables[table].get('0x%08X' % int(label, 16)) or '').strip()
        if s.endswith('?') and ' ' not in s:             # a name called out in a scene ('Raymond?'): the name itself
            s = s[:-1]
        if not s or re.search(r'[~?!.:]', s) or len(s) > 24 or len(s.split()) > 3:
            raise SystemExit('%s: label %s:%s is not a plain name' % (model, table, label))
        out[model] = (s, '%s:%08x' % (table, int(label, 16)))
    return out


def build(a):
    parts = load_parts(a.parts)
    names_of = labels(a.labels, a.text)
    own_groups, stories = {}, []
    sys.path.insert(0, str(ROOT / 'engine'))
    import outfitdata                                                       # the story looks' numbers, as the page shows them
    number = {o['gameOutfit']: o['number'] for o in outfitdata.OUTFITS if o.get('gameOutfit') and o.get('number')}
    for who, f, lk, model in (('lucia', a.lucia, a.lucia_look, 'player_story000_00'),
                              ('jason', a.jason, a.jason_look, 'player_story000_01')):
        names = drawables(parts.get(model))
        own_groups[who] = own(load_vars(f), names, lk)
        stories += story_faces(who, load_vars(f), names, number)
    picks = dict(x.split('=', 1) for x in a.pick or [])
    presets, roles, skipped = [], {}, []
    files = {}
    for d in a.vars:                                   # the first folder that has a character's variations wins
        for f in sorted(Path(d).glob('*.json')):
            files.setdefault(f.stem, f)
    for model in sorted(files):
        f, p = files[model], parts.get(model)
        if not p and model in names_of:                 # no ped-parts output: the fit from its heads, no drawable names
            vs = load_vars(f)
            p = {'model': model, 'display': None, 'fit': fit_of(vs), 'parts': []}
        if p and model in names_of and p.get('fit') not in FITS:
            skipped.append((model, ['body %s' % (p.get('fit') or 'unknown')]))
        if not p or p.get('fit') not in FITS:
            continue
        if not p.get('display') and model in names_of:
            p = dict(p, display=names_of[model][0], label=names_of[model][1])
        who, names, vs = FITS[p['fit']], drawables(p), load_vars(f)
        kinds = classify(vs, names)
        if model in picks:
            items = [(h, s) for h, s in pick(picks[model]) if not h.startswith('f0f1')]
            allv = {it['item']: it for v in vs for it in v['items']}
            unknown = [h for h, _ in items if h not in allv]
            if unknown:
                raise SystemExit('%s: %s not in its ped data' % (model, ', '.join(unknown)))
            look = {'face': [], 'hair': [], 'body': []}
            out = []
            for h, s in items:
                (look[GROUP[kinds[h][0]]] if h in kinds else out).append([h, s])
            src = 'pick'
        else:
            look = _look(vs, kinds)
            out, _ = outfit(vs, kinds, names)
            src = 'game'
        missing = complete(look, kinds, who)
        if not missing and src == 'game' and not p.get('display') and model not in NAMED:
            missing = ['unnamed']                       # a character the game's data gives no name: not offered
        if missing:
            skipped.append((model, missing))
            continue
        for g in look.values():
            for i, _ in g:
                roles[i] = kinds[i][0]
        presets.append({'id': model[3:] if model.startswith('cs_') else model, 'model': model, 'who': who, 'fit': p['fit'],
                        'name': NAMED.get(model) or display(model, p), 'about': ABOUT.get(model, ''), 'src': src,
                        'label': p.get('label', ''),
                        'outfits': sum(1 for v in vs if v.get('listed')),
                        'face': look['face'], 'hair': look['hair'], 'body': look['body'], 'outfit': out})
    for p in stories:
        for g in ('face', 'hair'):
            for i, _ in p[g]:
                roles[i] = p['roles'][i]
        presets.append({k: v for k, v in p.items() if k != 'roles'})
    order = {'pick': 0, 'story': 1, 'game': 2}
    presets.sort(key=lambda x: (x['who'] != 'lucia', order[x['src']], x['name'].lower()))
    return own_groups, presets, roles, skipped


def render(own_groups, presets, roles, skipped):
    def kits(lst):
        return '[' + ', '.join('["%s", "%s"]' % (i, s) for i, s in lst) + ']'
    lines = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
             '"""Character looks data (1.57.0). Generated by tools/gen_charlooks.py from the game\'s ped data; do not edit.',
             'engine/charlooks.py has the research and the write.',
             '',
             'OWN: each player\'s own look kits (their ped data: player_story000_00 Lucia, _01 Jason) -> their role (as ROLES).',
             'PRESETS: the characters offered, each a whole look in the game\'s kit form [item, StateName]: face, hair, body',
             '  (written into the player\'s look records) and outfit (put in a free saved-outfit slot by the Outfit editor).',
             'ROLES: every preset look kit -> its role (head, eyes, eyecaps, teeth, brows, lashes, overlay, complexion, decal,',
             '  hair, haircolour, hands, feet, build, shape, tattoo).',
             'SKIPPED: characters on the players\' bodies left out, with the parts their data lacks.',
             '"""']
    lines.append('OWN = {')
    for who in ('lucia', 'jason'):
        lines.append('    %r: {' % who)
        for i in sorted(own_groups[who]):
            lines.append('        "%s": "%s",' % (i, own_groups[who][i]))
        lines.append('    },')
    lines.append('}')
    lines.append('PRESETS = [')
    for p in presets:
        lines.append('    {"id": %s, "model": %s, "who": %s, "fit": %s, "name": %s, "about": %s, "src": %s, "outfits": %d,' % (
            json.dumps(p['id']), json.dumps(p['model']), json.dumps(p['who']), json.dumps(p['fit']),
            json.dumps(p['name']), json.dumps(p['about']), json.dumps(p['src']), p['outfits']))
        if p.get('label'):
            lines.append('     "label": %s,' % json.dumps(p['label']))
        for g in ('face', 'hair', 'body', 'outfit'):
            lines.append('     "%s": %s%s' % (g, kits(p[g]), ',' if g != 'outfit' else '},'))
    lines.append(']')
    lines.append('ROLES = {')
    for i in sorted(roles):
        lines.append('    "%s": "%s",' % (i, roles[i]))
    lines.append('}')
    lines.append('SKIPPED = {')
    for m, miss in sorted(skipped):
        lines.append('    %s: %s,' % (json.dumps(m), json.dumps(miss)))
    lines.append('}')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vars', action='append', required=True)
    ap.add_argument('--labels', help='model, text table and label hash per line: the names of characters whose set has none')
    ap.add_argument('--text', help="the folder of the game's American text tables (<table>.json), for --labels")
    ap.add_argument('--parts', action='append', required=True)
    ap.add_argument('--lucia', required=True)
    ap.add_argument('--jason', required=True)
    ap.add_argument('--lucia-look', required=True)
    ap.add_argument('--jason-look', required=True)
    ap.add_argument('--pick', action='append')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    text = render(*build(a))
    if a.check:
        same = OUT.read_text() == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text)
    print('wrote', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
