# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character looks confirmed by working saves (1.57.0): reads Lucia's look from community "play as" story saves that
players report working on real consoles, and writes engine/charlooksworn.py. engine/charlooks.py has the research.

    python3 -I tools/gen_charlooksworn.py --save mandy=<decrypted JSAV> --save vicki=<decrypted JSAV>
                                          --save tal_sr=<decrypted JSAV> --save valentina=<decrypted JSAV> [--check]
(vicki: the full-body Vicki save; valentina: the Valentina save, head cs_valentina_head_fr1_cau_000)

Only game data comes out of a save: the kit ids (KitName, StateName) of the other character's look in Lucia's base
look record 3db5f65a and in the outfit she wears (9d26590d), and the render-cache entries ($0xcabbe057) the game
wrote for those kits. A cache entry is the game's resolved form of one kit (drawable and texture hashes, tags, layer,
masks): the same kit has the same entry, byte for byte, in saves of different players (checked on the caps and
sunglasses two unrelated saves share), so it carries nothing of the player. Nothing else of the save is kept: not the
player's own kits, names, ids, stats or times.

WHAT IS TAKEN (per save)
  look   the kits of 3db5f65a that are another character's (charlooksdata.ROLES, a hair item, or a kit with a cache entry)
         and not Lucia's own (charlooksdata.OWN), each in its group (face, hair, body) and in the record's order; a
         garment there (its cache entry's class tag 2d497cdb is 3aa5d196: the Valentina save has her dress in it) is
         the outfit's, not the look's
  worn   the kits of 9d26590d that are another character's, in the record's order: the look's drawn pieces (head, eyes,
         lashes, hair, hands, feet, body decals) and the outfit (the kits with a cache entry that aren't look kits)
  zone   the order of those kits in the cache's second zone (entries 12-21), and 'after' the rest in cache order
         (past entry 22; a save the game filled further has some in 0-11)
  looked (1.58.0) the look's kits the save has a cache entry for that aren't worn (the full-body Vicki save: Vicki's
         own body shape controls, complexion, hair colour and tattoo; Valentina's hair colours, complexion and a
         shape control), in cache order
  cache  {kit: the entry's text}
--check   build and compare with engine/charlooksworn.py; exit 1 when they differ

JASON (1.59.0, jasonlook)
    --jason kyle_monster=<save> [--xbox-keys <keys.json>]
  A working Jason save: the game-written Hulk & Vicki Xbox save (Farm Monster Man on Jason; an Xbox file is decoded
  in memory with xboxsave.decode and the keys given, or give the decrypted JSAV). Only the render-cache entries the game
  wrote in Jason's entry for the look's drawn pieces are taken: the kits charlooks.SAVE_LOOKS lists for that look that
  the save wears in 9d26590d and has an entry for. The look's kits themselves are charlooks.SAVE_LOOKS (hand-written
  from the same save, with the reasons); this only brings the game's bytes, which no rule of tools/gen_charlookscache.py
  gives for three of them (the head, built against Jason's body base; the brows' tints; the body decal's 9a289423).

COMMUNITY SAVES (1.59.1, nikonicole)
    --community lucia/nicole=<save> --community jason/hitman=<save>
  A community "play as" save nobody has confirmed in the game yet (charlooks.COMMUNITY has the names and the credit):
  the same things as WHAT IS TAKEN, for Lucia or Jason, from that character's entry, with the roles of every look
  (charlooks.ROLES: the generated looks' roles too). The 1.59.1 save ("Niko Bellic + Nicole", PS5, sha256 28a3d591...):
  Lucia's Nicole is byte for byte the Nicole of the same creator's earlier save, every look entry as the every-item
  rule builds it; Jason's Niko holds Kodak's (cs_tal_kb) head, eyes, hair and brows kits with Niko's (cs_hitman)
  drawing data in their render-cache entries (each the entry of Niko's own head 170f2941, eyes 8ef98587, hair 053530ba
  or brows 934d0ddf with the kit id changed), and Niko's hands, feet, brows and clothes. The entries are kept as the save
  has them; charlooks writes them for that look only (a look's own entries never replace another look's).
  Ids not given keep what engine/charlooksworn.py has (--save, --jason and --community alike), so one save can be
  added without the others on hand.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
OUT = ROOT / 'engine' / 'charlooksworn.py'

import charlooksdata as C  # noqa: E402
import featurelib as fl  # noqa: E402
import hairdata  # noqa: E402
import items  # noqa: E402
import barberdata as BD  # noqa: E402
import player as P  # noqa: E402
import storyhair as SH  # noqa: E402

BASE_LOOK, WORN = '3db5f65a', '9d26590d'
APPAREL = '{"$key":"0x2d497cdb","$0x063fa3f2":{"$data":"0x3aa5d196"}}'   # a cache entry's kit class tag: a garment
K_CACHE = '$0xcabbe057'
GROUP = {'head': 'face', 'eyes': 'face', 'eyecaps': 'face', 'teeth': 'face', 'brows': 'face', 'lashes': 'face',
         'overlay': 'face', 'complexion': 'face', 'decal': 'face', 'hair': 'hair', 'haircolour': 'hair',
         'hands': 'body', 'feet': 'body', 'build': 'body', 'shape': 'body', 'tattoo': 'body'}
NAMES = {'mandy': ('Mandy', 'cs_mandy'), 'vicki': ('Vicki', 'cs_vicki'),
         'tal_sr': ('Sexyy Red', 'cs_tal_sr'),        # the "Sexy Red as Lucia" save; the name is the game's label (global 7dd06f16)
         'valentina': ('Valentina', 'cs_valentina')}
COMMUNITY_IDS = ('lucia/nicole', 'jason/hitman')   # charlooks.COMMUNITY (1.59.1)
# what a look keeps of the player's own (charlooks KEEP_ROLES, OWN_ONE, OWN_KEEP): never a community look's kit
KEPT_ROLES = frozenset({'overlay', 'eyecaps', 'teeth', 'decal', 'tattoo', 'haircolour'})
KEPT_KITS = {'lucia': frozenset({'c4a50ff5', '776b20b8', '72c83830'}), 'jason': frozenset()}


def _hair(k):
    h = int(k, 16)
    e = items.ITEMS.get(h)
    return bool((e and e.get('k') == 'hair') or h in hairdata.STYLES or h in hairdata.COLOURS or h in SH.STORY_STYLE_IDS
                or k in BD.ALL_STYLES or k in BD.ALL_COLOURS)


def group(k, roles=None):
    r = (roles or C.ROLES).get(k)
    if r:
        return GROUP.get(r, 'body')
    return 'hair' if _hair(k) else 'body'          # the rest: body decals (decorations with no drawable)


def take(path, who='lucia', roles=None):
    """The look of `who` in a save (WHAT IS TAKEN); roles: the kit roles to go by (charlooksdata.ROLES, or for a
    community save charlooks.ROLES)."""
    roles = roles or C.ROLES
    b = Path(path).read_bytes()
    t = fl.Save(b).text(P.LOOKS)
    s, _ = fl.walk(t, fl.CODE, fl.key(P.LOOKS), P.K_OUTFITS)
    ent = None
    for a, _ in fl.elements(t, s):
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        if t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
            ent = m
    if ent is None:
        raise SystemExit('%s: no %s entry' % (path, P.NAME[who]))
    recs = {}
    for ra, _ in fl.elements(t, ent[P.K_SAVED][0]):
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        kits = json.loads(t[slice(*rm[P.K_KITS])])
        recs[json.loads(t[slice(*rm['$key'])])[2:]] = [(x[P.K_KIT]['$data'][2:], x[P.K_KIT_STATE]['$data'][2:]) for x in kits]
    cache = [bytes(t[x:y]) for x, y in fl.elements(t, ent[K_CACHE][0])]
    ck = [json.loads(e)[P.K_KIT]['$data'][2:] for e in cache]
    entries = {k: e.decode() for k, e in zip(ck, cache) if k != '00000000'}
    own = C.OWN[who]
    garment = {k for k, e in entries.items() if APPAREL in e}       # clothes the creator put in the base look: outfit
    # a community save (roles given): a kit of the player's own data that every look replaces (not the skin, eye caps,
    # teeth and colours a look keeps, charlooks.keeps_own) is the look's when the save holds it there (Nicole's brows
    # ed030e9a are one of Lucia's own brows); it is never worn or cached here (the player's own kits get no entry)
    mine = set() if roles is C.ROLES else {k for k, r in own.items() if r not in KEPT_ROLES and k not in KEPT_KITS[who]}
    look = [(k, st) for k, st in recs[BASE_LOOK] if (k not in own or k in mine) and k not in garment
            and (k in roles or own.get(k) or _hair(k) or k in entries)]
    lk = {k for k, _ in look}
    worn = [(k, st) for k, st in recs[WORN] if k not in own and (k in lk or k in entries)]
    outfit = [(k, st) for k, st in worn if k not in lk]
    ours = {k for k, _ in worn}
    zone = [k for k in ck[12:22] if k in ours]
    after = [k for k in ck[:12] + ck[23:] if k in ours]    # past 22; a save the game filled further has some in 0-11
    if set(zone) | set(after) != {k for k in ours if k in entries}:
        raise SystemExit('%s: a worn kit has no cache entry' % path)
    looked = [k for k in ck if k in lk and k not in ours and k not in own]
    return {'face': [list(x) for x in look if group(x[0], roles) == 'face'],
            'hair': [list(x) for x in look if group(x[0], roles) == 'hair'],
            'body': [list(x) for x in look if group(x[0], roles) == 'body'],
            'worn': [list(x) for x in worn], 'outfit': [list(x) for x in outfit],
            'zone': zone, 'after': after, 'looked': looked, 'cache': {k: entries[k] for k in zone + after + looked}}


def take_jason(path, pid, keys=None):
    """{'worn': [kit] in the worn record's order, 'zone': [kit] in the cache's order, 'cache': {kit: entry text}} of a
    working Jason save (JASON above)."""
    import charlooks as L
    b = Path(path).read_bytes()
    if b[:4] != b'JSAV':
        import xboxsave
        if not keys:
            raise SystemExit('%s: not a decrypted save; give --xbox-keys for an Xbox file' % path)
        b, _ = xboxsave.decode(b, xboxsave.parse_keys(Path(keys).read_bytes()))
    look = {k for g in ('face', 'hair', 'body') for k in L.SAVE_LOOKS[('jason', pid)][g]}
    t = fl.Save(b).text(P.LOOKS)
    st = L.worn_state(t, 'jason')
    if not st['kits'] or not st['cache']:
        raise SystemExit('%s: no worn record or render cache for Jason' % path)
    worn = [k for k, _ in st['kits'][1] if k in look and k not in C.OWN['jason']]
    entries = {L._kitid(e): e.decode() for e in st['cache'][1]}
    zone = [L._kitid(e) for e in st['cache'][1] if L._kitid(e) in worn]
    if set(zone) != set(worn):
        raise SystemExit('%s: a worn kit of the look has no cache entry' % path)
    return {'worn': worn, 'zone': zone, 'cache': {k: entries[k] for k in zone}}


def _looks(out, d, extra=()):
    """The lines of one look dict (LOOKS and COMMUNITY entries)."""
    for k, v in extra:
        out.append('        "%s": %s,' % (k, json.dumps(v)))
    for g in ('face', 'hair', 'body', 'worn', 'outfit'):
        out.append('        "%s": %s,' % (g, json.dumps(d[g])))
    out.append('        "zone": %s, "after": %s,' % (json.dumps(d['zone']), json.dumps(d['after'])))
    out.append('        "looked": %s,' % json.dumps(d['looked']))
    out.append('        "cache": {')
    for k in d['zone'] + d['after'] + d['looked']:
        out.append('            "%s": %s,' % (k, json.dumps(d['cache'][k])))
    out.append('        },')


def build(saves, jason=None, keys=None, community=None):
    """The module text: the looks of the saves given, and for every id not given what engine/charlooksworn.py has."""
    import charlooksworn as CW0
    import charlooks as L
    out = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
           '"""Character looks confirmed by working saves (1.57.0). Generated by tools/gen_charlooksworn.py from community',
           '"play as" story saves players report working on real consoles (game data only: kit ids and the render-cache',
           'entries the game wrote for them); do not edit. engine/charlooks.py has the research and the write.',
           '',
           'LOOKS: {id: {name, model, face, hair, body ([kit, state] in the base look record), worn ([kit, state] of the',
           '  outfit she wears, 9d26590d: the look\'s drawn pieces and the outfit, in the record\'s order), outfit (the worn',
           '  kits that are clothes), zone and after (the cache order of the worn kits: entries 12-21, then past 22), looked',
           '  (look kits the save has a cache entry for that aren\'t worn), cache ({kit: entry text})}}',
           '"""',
           'LOOKS = {']
    looks = {pid: take(path) for pid, path in saves.items()}
    for pid in sorted(set(looks) | set(CW0.LOOKS)):
        d = looks.get(pid) or CW0.LOOKS[pid]
        name, model = NAMES[pid]
        out.append('    %r: {' % pid)
        out.append('        "name": %s, "model": %s,' % (json.dumps(name), json.dumps(model)))
        _looks(out, d)
        out.append('    },')
    out.append('}')
    js = {pid: take_jason(path, pid, keys) for pid, path in (jason or {}).items()}
    js = {**{k: v for k, v in getattr(CW0, 'JASON', {}).items() if k not in js}, **js}
    if js:
        out += ['# Jason looks from a working save (1.59.0, jasonlook): the game\'s cache entries for the look\'s worn pieces',
                '# (charlooks.SAVE_LOOKS has the look\'s kits): worn and zone in the save\'s order, cache {kit: entry text}',
                'JASON = {']
        for pid in sorted(js):
            d = js[pid]
            out.append('    %r: {' % pid)
            out.append('        "worn": %s, "zone": %s,' % (json.dumps(d['worn']), json.dumps(d['zone'])))
            out.append('        "cache": {')
            for k in d['zone']:
                out.append('            "%s": %s,' % (k, json.dumps(d['cache'][k])))
            out.append('        },')
            out.append('    },')
        out.append('}')
    cs = {}
    for key, path in (community or {}).items():
        who, _, pid = key.partition('/')
        cs[key] = {'who': who, **take(path, who, L.ROLES)}
    cs = {**{k: v for k, v in getattr(CW0, 'COMMUNITY', {}).items() if k not in cs}, **cs}
    if cs:
        out += ['# Looks from community saves nobody has confirmed in the game yet (1.59.1, nikonicole; charlooks.COMMUNITY',
                '# has the names): {"who/id": {who, then as LOOKS}}, the character\'s own kits left out',
                'COMMUNITY = {']
        for key in sorted(cs):
            out.append('    %r: {' % key)
            _looks(out, cs[key], [('who', cs[key]['who'])])
            out.append('    },')
        out.append('}')
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--save', action='append', default=[], help='id=path of a decrypted story save (JSAV)')
    ap.add_argument('--jason', action='append', default=[], help='id=path of a working Jason save (JSAV or Xbox file)')
    ap.add_argument('--community', action='append', default=[], help='who/id=path of a community save (JSAV, 1.59.1)')
    ap.add_argument('--xbox-keys', help='the Xbox key values (keys.json) to decode an Xbox file given to --jason')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    saves = {}
    for x in a.save:
        pid, _, path = x.partition('=')
        if pid not in NAMES or not path:
            raise SystemExit('--save <%s>=<path>' % '|'.join(sorted(NAMES)))
        saves[pid] = path
    jason = {}
    for x in a.jason:
        pid, _, path = x.partition('=')
        if pid != 'kyle_monster' or not path:
            raise SystemExit('--jason kyle_monster=<path>')
        jason[pid] = path
    community = {}
    for x in a.community:
        key, _, path = x.partition('=')
        if key not in COMMUNITY_IDS or not path:
            raise SystemExit('--community <%s>=<path>' % '|'.join(COMMUNITY_IDS))
        community[key] = path
    text = build(saves, jason, a.xbox_keys, community)
    if a.check:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('same' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print('wrote', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
