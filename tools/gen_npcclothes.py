# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate engine/npcclothes.json, the NPC clothes wardrobe catalog read by engine/npcclothes.py.

Offline and read-only. Mines the garment (clothing) hash lists worn by the game's other people from the engine's
own look data:
  - charlooksworn.LOOKS[id]['outfit']   clothes confirmed worn on a console (highest authority)
  - charlooksdata.PRESETS[*]['outfit']  hand-made / picked preset outfits
  - charlooksnpc.LOOKS[*][9]            the generated NPC looks: the last field is the outfit kit string
  - a short hand list of named character chains (tryonpieces.py) that no mined look wears (chains-165)
  - a hand list of male hairstyles (locs, twists, braids, cornrows) plus Kodak Black's and Raymond's chains that no
    mined look wears and that have no 3D model; listed by name only (hair165)

Each outfit token is a garment item code (8 hex) optionally worn at a non-base StateName (8 hex); base is 44e21c90.
In charlooksnpc a non-base state is written as 'hash.state'. The catalog is de-duplicated by (hash, state). slot and
the resolved model name come from npcpiecedata.PIECES (the authoritative component/slot catalog). body is aggregated
from the looks that wear the piece (lucia -> female, jason -> male, both -> both), falling back to the garment's own
body fit when no look resolves a wearer. No hashes or names are invented; slot is 'unknown' and name null when the
piece is not in npcpiecedata.

Run:  python3 tools/gen_npcclothes.py        (writes engine/npcclothes.json)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'engine')
sys.path.insert(0, ENGINE)

import charlooksdata
import charlooksnpc
import charlooksworn
import npcpiecedata as D

BASE_STATE = '44e21c90'
FIT_WHO = {'fr1': 'lucia', 'mr1': 'jason'}
WHO_BODY = {'lucia': 'female', 'jason': 'male'}
VALID_SLOTS = {'tops', 'bottoms', 'feet', 'acc', 'under', 'full', 'hair', 'other', 'unknown'}


def norm_hash(h):
    return str(h or '').strip().lower().removeprefix('0x').zfill(8)


def piece_fit(h):
    p = D.PIECES.get(h)
    if p and p[0] and '_' in p[0]:
        return p[0].split('_')[1]
    return None


# model (e.g. cs_vicki) -> who, learned from the sources that carry both; used for charlooksworn (no 'who' field).
MODEL_WHO = {}
for row in charlooksnpc.LOOKS:
    MODEL_WHO.setdefault(row[1], row[2])
for pr in charlooksdata.PRESETS:
    if pr.get('model') and pr.get('who') in WHO_BODY:
        MODEL_WHO.setdefault(pr['model'], pr['who'])


class Entry:
    __slots__ = ('hash', 'state', 'whos', 'source')

    def __init__(self, h, state):
        self.hash, self.state, self.whos, self.source = h, state, set(), None


entries = {}


def add(h, state, who, source):
    h = norm_hash(h)
    state = norm_hash(state) if state else BASE_STATE
    if len(h) != 8 or len(state) != 8:
        return
    e = entries.get((h, state))
    if e is None:
        e = entries[(h, state)] = Entry(h, state)
    if who in WHO_BODY:
        e.whos.add(who)
    if e.source is None and source:               # first (most authoritative) source wins, by call order
        e.source = source


# 1) charlooksworn: confirmed worn clothes.
for lid, look in charlooksworn.LOOKS.items():
    look_who = MODEL_WHO.get(look.get('model'))
    for pair in look.get('outfit', []):
        h, state = pair[0], (pair[1] if len(pair) > 1 else BASE_STATE)
        add(h, state, look_who or FIT_WHO.get(piece_fit(norm_hash(h))), 'charlooksworn:%s' % lid)

# 2) charlooksdata presets: hand-made / picked outfits.
for pr in charlooksdata.PRESETS:
    who = pr.get('who')
    pid = pr.get('id') or pr.get('model') or '?'
    for pair in pr.get('outfit', []):
        h, state = pair[0], (pair[1] if len(pair) > 1 else BASE_STATE)
        w = who if who in WHO_BODY else FIT_WHO.get(piece_fit(norm_hash(h)))
        add(h, state, w, 'charlooksdata:%s' % pid)

# 3) charlooksnpc: generated NPC looks (last field is the outfit kit string).
for row in charlooksnpc.LOOKS:
    lid, who, kit = row[0], row[2], row[9]
    for tok in (kit or '').split():
        h, state = tok.split('.', 1) if '.' in tok else (tok, BASE_STATE)
        w = who if who in WHO_BODY else FIT_WHO.get(piece_fit(norm_hash(h)))
        add(h, state, w, 'charlooksnpc:%s' % lid)

# 4) character chains (chains-165): named necklaces made for a player body that the community asked for (Discord
# thread 1583128788676378624), each defined as a try-on piece in tryonpieces.py. These are worn by no mined look, so
# the three below would never appear from the sources above; they are listed here so the catalog holds them by name.
# slot ('acc') and the model name come from npcpiecedata like every other entry, nothing invented. a1f5ca2e (Roxy's
# Chain, Silver) and feaf853e (Sexyy Red's Chain) are already present from mined looks, so they are not repeated.
CHARACTER_CHAINS = (
    ('10591fb9', 'lucia'),   # Roxy's Chain (Gold)
    ('d59862c3', 'lucia'),   # Bae-Luxe Chain
    ('9f6df893', 'jason'),   # Boobie Ike's Chain
)
for _h, _who in CHARACTER_CHAINS:
    add(_h, BASE_STATE, _who, 'tryonpieces:%s' % _h)

# 5) hairstyles and the last two named chains (hair165): a batch of locs, twists, braids and cornrow styles worn by
# male characters that the community asked to browse and wear, plus Kodak Black's and Raymond's chains. These are not
# clothing (garments), so they never come from the sources above; none is in the 3D asset manifest either, so none
# renders. They are listed here only so the catalogue holds them by name (the readable names live in garmentnames).
# Hair is not in npcpiecedata by design (a look's hair kits are never pieces there, gen_npcpieces), and none of these
# hair hashes resolves to a model there or on the asset host, so the model name stays null (nothing invented); their
# slot is 'hair' and their body is male (every one is an mr1 style worn only by male NPCs in charlooksnpc). Kodak's
# chain 958612ae is already in the catalogue from the Kodak look (charlooksnpc:tal_kb), so it is not repeated here;
# Raymond's chain a5431c7e is an mo1 ambient-body necklace (slot acc) worn by no mined look and not in npcpiecedata,
# so its model name stays null and its body is left unresolved ('both').
HAIR_STYLES = (
    '2349f3ac', '8f9848fa', '1359dc9b', 'd4acf877', '5e5ba844', '0fdc1235',           # locs
    '46f9a75f', '4e975100', '0e24e4bf', '82d92be1', '540491da',                       # full short twists
    '05e5ce95', '814e4530', '52b350d7',                                               # twists, shaved sides
    '5b420f3e', '12107937', '72b5a434', 'ecdd83ec', 'cf9daedc', '332bb5d4',           # braids
    '7348fd6e', '6d0cd71a', '1bafc1ee', 'ecdc7f12', 'c968174a', '2bf43e3f', '9890ac85',  # braids and cornrows
    'ee257325', 'a258122c', 'ba178a12', '2e3c75eb', '1081af08',                       # no 3D model: locs
    '8dd3af92', '9d5af8a6', '0c6e6288', 'c2ac4dc2',                                   # no 3D model: braids
)
# hash -> (slot, name) for the hand-added display rows whose slot/name do not come from npcpiecedata.
HAND_SLOT_NAME = {norm_hash(h): ('hair', None) for h in HAIR_STYLES}
HAND_SLOT_NAME['a5431c7e'] = ('acc', None)
for _h in HAIR_STYLES:
    add(_h, BASE_STATE, 'jason', 'hair165:%s' % _h)                 # male styles -> body male
add('a5431c7e', BASE_STATE, None, 'hair165:a5431c7e')              # mo1 body: no player body -> 'both'


def body_of(e):
    ws = e.whos
    if ws == {'lucia'}:
        return 'female'
    if ws == {'jason'}:
        return 'male'
    if 'lucia' in ws and 'jason' in ws:
        return 'both'
    w = FIT_WHO.get(piece_fit(e.hash))             # no look resolved a wearer: use the garment's own body fit
    return WHO_BODY[w] if w else 'both'


out = []
for (h, state), e in entries.items():
    if h in HAND_SLOT_NAME:                        # hand-added rows (hair, Raymond's chain): slot/name not from npcpiecedata
        slot, name = HAND_SLOT_NAME[h]
    else:
        p = D.PIECES.get(h)
        if p:
            slot = p[1] if p[1] in VALID_SLOTS else 'other'
            name = p[0] or None
        else:
            slot, name = 'unknown', None
    out.append({'hash': h, 'state': state, 'slot': slot, 'body': body_of(e), 'name': name, 'source': e.source})

out.sort(key=lambda r: (r['hash'], r['state']))

catalog = {
    'version': '1.65.0',
    'note': ("NPC clothes (garment) hashes mined from the game's other-people looks: charlooksworn (confirmed), "
             'charlooksdata presets, charlooksnpc (generated), plus named character chains (tryonpieces) and a batch '
             "of male hairstyles plus Raymond's chain (hair165) no look wears. De-duplicated by (hash, state). slot "
             'and name from npcpiecedata, except the hand-added hair and chain rows (slot hair/acc, model name null, '
             'no 3D model); body from the looks that wear the piece. Display data only; no save is read or written.'),
    'base_state': BASE_STATE,
    'slots': sorted(VALID_SLOTS),
    'count': len(out),
    'entries': out,
}

dest = os.path.join(ENGINE, 'npcclothes.json')
with open(dest, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, indent=1, sort_keys=False)
    f.write('\n')
print('wrote %s (%d entries)' % (dest, len(out)))
