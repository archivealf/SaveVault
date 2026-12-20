# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Custom hash (Save Garage 1.62.0, anyhash-162, experimental; the owner: "please also add the option to put any hash on
a model aswell to use in-game and make sure they know it may not work etc"). Part of Character looks (charlooks.py),
offered in NPC swap behind Experimental options.

WHAT IT IS
  Players trade raw kit hashes on Discord (heads, hair, face and body kits, NPC pieces) and do things like "keep your
  NPC on Kodak but change the value underneath to Kodak's face". Every look part a preset writes only takes the kits
  that preset brings. A custom hash puts ONE kit the player types on one part of Lucia's or Jason's look, the way a
  preset's kit of that part is written:
    head        the head kit (role 'head'), in place of the head the look records hold
    hair        the hairstyle (charlooks.is_style_kit: the barber's, the story's, an NPC's), in place of the one there
    haircolour  the hair colour the Barber counts as one (barber._kind 'colour'), in place of the one there
    brows       the brows (Lucia's 'brows'; Jason's 'brows' kits that aren't one of his beards)
    beard       Jason only: his beard (barber._kind 'beard')
    overlay     a skin overlay or make-up decal, put in beside the ones there (a look has many)
    skin        the complexion (skin tone, role 'complexion'), in place of the one there
    tattoo      a tattoo or body decal, put in beside the ones there
    piece       a garment in the outfit the character wears (charlooks.WORN 9d26590d), in place of the player's
                catalogue piece on a slot (SLOTS), as Kodak's chain takes the place of Jason's necklace
  A look part (all but 'piece') goes into every look record of the character that holds a head (charlooks.records(),
  the saved-outfit slots never), at the place of the kit it replaces (beside the part's last kit for 'overlay' and
  'tattoo'; after the last kit of its group when the record holds none of that part; a record holding no kit of the
  group isn't given one, as for a preset). A part the game draws from the worn record (head, hair, brows and beard
  for Jason, overlay, tattoo: charlooks.worn_roles) also goes into the worn record, in place of what it replaces
  there, with its render-cache entry when the repo has one built from the game's data (charlooks.ALL_CACHE:
  charlookscache's built entries and the working saves' own) and both outfit pointers on the worn record, exactly as
  a preset's drawn piece. A hash without an entry is worn without one: the log and the page say it was written
  without the game's drawing data (as mmchar's hairstyles are, and the game wrote one for itself on a save on hand).
  The skin tone and the hair colour stay in the look records only, as every preset writes them, and so does a kit of
  the player's own (no preset and no game-written save wears one there): in the worn record it only takes out what
  it replaces. Nothing else is written: not the barber's hairstyle row (so a barber row the save holds stays, and
  the game may draw its style over a custom hairstyle: a look's Hair part takes the row out), not a saved outfit,
  not the inventory.

WHAT THE REPO KNOWS ABOUT A HASH (known())
  The player's own kits (charlooksdata.OWN), every preset's look kits (charlooks.ROLES, the generated looks among
  them) and outfit kits, the Barber's kinds (barber._kind), the item catalogue (items.ITEMS: hair, make-up, tattoos,
  clothes, piercings), the body-shape table, and the garments the wardrobe research found (garmentdata.FOUND). A hash
  known as another part (an eyes kit typed as a head, a T-shirt as a tattoo) is refused (hash_wrong_part, with what it
  is), and so is one known only for the other body (hash_other_body: an fr1 head on Jason). A hash the repo doesn't
  know is written only with 'anyway' (hash_unknown otherwise): the page's "Write it anyway" box, under Experimental.
  Names (name_of()) come from the same places and the hash database names already in the repo (hashnames).

THE WAY BACK
  The page keeps the own look's copy before the first custom hash is written (as for a look), and the hashes written
  (this browser). "Put back" sends them with the copy ('hashes' with the restore): an exact restore then ignores those
  kits when it checks the copy still matches the save (they aren't in the copy and may be kits the repo doesn't know,
  which charlooks.kept() would otherwise count as the player's own), takes them out of the worn record when the copy
  holds none, and writes the copy byte for byte. "Put back the look the game gives" and "Put it back anyway" take
  them out with 'hashes' too, and a later custom hash of the same part replaces an earlier one the repo doesn't know.
  Without the page's list (another browser), a hash the repo doesn't know stays where it is: Character glitches'
  "Take a kit off" (mmchar 'drop') takes it out of every record.

PLAYING AS ANOTHER SKELETON
  Not through the look records: they hold kits drawn on the player's own skeleton (fr1 or mr1). The only model number
  in a save is PlayerPed's (mmchar.py MODEL SWAP, experimental, untested: no working save changes it). Not done here.

EDIT {'experimental': True, who: {'custom': [{'part', 'hash', 'slot' (piece only), 'anyway' (unknown only)}],
      'hashes': [[hex, part] | [hex, 'piece', slot]]}}
  At most MAX entries, one per part ('overlay' and 'tattoo' as many as wanted, 'piece' one per slot). With a preset
  or body sliders in the same pick it is written after them (charlooks.apply runs it as a second pass).
REFUSED (FeatureError): bad_request, hash_bad (not a 32-bit hash, or 0), hash_wrong_part, hash_other_body,
  hash_unknown, hash_no_face (the write would leave a record with no head or eyes the repo knows: "Put back" needs
  one), looks_layout, no_look, verify_failed (charlooks.apply's read-back)."""
import re

import barber as BB
import charlooks as L
import charlooksdata as C
import featurelib as fl
import garmentdata
import items
import storyhair as SH

M32 = 0xffffffff
MAX = 32                                                   # custom hashes in one edit per character
PARTS = ('head', 'hair', 'haircolour', 'brows', 'beard', 'overlay', 'skin', 'tattoo', 'piece')
LOOK_PARTS = tuple(p for p in PARTS if p != 'piece')
ADD_PARTS = frozenset({'overlay', 'tattoo'})              # put in beside the part's kits, never in place of one
PART_GROUP = {'head': 'face', 'hair': 'hair', 'haircolour': 'hair', 'brows': 'face', 'beard': 'face', 'overlay': 'face',
              'skin': 'face', 'tattoo': 'body'}
WHO_PARTS = {'lucia': tuple(p for p in PARTS if p != 'beard'), 'jason': PARTS}
# the outfit slots a 'piece' can take (items.ITEMS 's' of the catalogue's clothes): {slot: the page's name}
SLOTS = {'025dd593': 'Top', 'f3c4b861': 'Shirt', '022bd537': 'Jacket', '106d71ba': 'Sweater or hoodie',
         '7b3af719': 'Trousers, shorts or skirt', '85fc2386': 'Shoes', '74b680fb': 'Socks', 'a037e99f': 'Hat',
         '31ef8d0c': 'Mask', '671df70d': 'Glasses', '01add2ee': 'Watch', '0c065c44': 'Bracelet', 'a94cdcc3': 'Necklace',
         '5f8d7725': 'Earrings', '3edc3c10': 'Bra or bikini top', '75eb6957': 'Underwear', '2d09b655': 'Swimsuit',
         'f5da1b9e': 'Bag'}
ROLE_PART = {'head': 'head', 'hair': 'hair', 'haircolour': 'haircolour', 'brows': 'brows', 'overlay': 'overlay',
             'decal': 'overlay', 'complexion': 'skin', 'tattoo': 'tattoo', 'bodydecal': 'tattoo'}
HEX8 = re.compile(r'^[0-9a-f]{8}$')
NAME = re.compile(r'^[a-z0-9_][a-z0-9_.\-/]{0,95}$')


def parse(text):
    """(hash, how) for what the player typed: '0xABCDEF12' or 'abcdef12' (hex; 1 to 8 digits after 0x, exactly 8
    without: kit ids are written that way), a whole number (decimal, -2^31 to 2^32-1: a signed one is its 32-bit
    value), or a name the game hashes (joaat of it in lower case, 'name'). None when it is none of these, or 0."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    if not t or len(t) > 96:
        return None
    lo = t.lower()
    m = re.fullmatch(r'0x([0-9a-f]{1,8})', lo)
    if m:
        h, how = int(m.group(1), 16), 'hex'
    elif lo.startswith('0x'):                      # 0x and not up to 8 hex digits: a typo, never a name
        return None
    elif HEX8.match(lo):
        h, how = int(lo, 16), 'hex'
    elif re.fullmatch(r'-?\d{1,10}', lo):
        v = int(lo)
        if not -(1 << 31) <= v <= M32:
            return None
        h, how = v & M32, 'decimal'
    elif NAME.match(lo):
        h, how = fl.joaat(lo), 'name'
    else:
        return None
    return (h, how) if h else None


def _who_codes(e):
    return {w for w, c in items.WHO_CODE.items() if c in (e.get('c') or '')}


_INDEX = None


def _index():
    """kit -> {'roles': {role}, 'who': {who}, 'name': the first look's name, 'role': its role there} for every preset's
    look kits, and kit -> the same with role 'piece' for every preset's outfit kits (a hand-made look's first)."""
    global _INDEX
    if _INDEX is None:
        d = {}
        looks = sorted(L.PRESETS.values(), key=lambda p: (bool(p.get('gen')), p.get('kind') == 'people'))
        for p in looks:
            if p.get('id') == 'own':
                continue
            for g in L.GROUPS + ('outfit',):
                for k, _ in p.get(g) or []:
                    role = 'piece' if g == 'outfit' else (L.ROLES.get(k) or C.OWN[p['who']].get(k))
                    e = d.setdefault(k, {'roles': set(), 'who': set(), 'name': p.get('name'), 'role': role})
                    if role:
                        e['roles'].add(role)
                    e['who'].add(p['who'])
        _INDEX = d
    return _INDEX


def known(who, kit):
    """What the repo knows of a kit (8 hex digits) for this character: {'parts': the PARTS it fits, 'what': what it
    is (a PARTS name or 'eyes', 'lashes', 'beardColour', 'hands', 'feet', 'body', 'teeth', 'item'), 'body': the
    characters whose body it is for (empty: either)}, or None when the repo doesn't know it."""
    if not HEX8.match(kit or ''):
        return None
    h = int(kit, 16)
    parts, what, body = set(), None, set()
    roles = set()
    for w in L.WHO:
        r = C.OWN[w].get(kit)
        if r:
            roles.add(r)
            body.add(w)
    ix = _index().get(kit)
    if ix:
        roles |= ix['roles'] - {'piece'}
        body |= ix['who']
        if 'piece' in ix['roles']:
            parts.add('piece')
    r = L.ROLES.get(kit)
    if r:
        roles.add(r)
    if kit in L.SHAPE_LAYER:
        roles.add('shape')
    bk = {w: BB._kind(w, h) for w in L.WHO}
    if any(bk.values()):
        for w, k in bk.items():
            if k in ('style',):
                roles.add('hair')
            elif k in ('colour', 'otherColour'):
                roles.add('haircolour')
            elif k == 'beard':
                roles.add('beard')
            elif k in ('beardColour', 'shade'):
                roles.add('beardColour')
            elif k == 'brows':
                roles.add('brows')
            elif k == 'lashes':
                roles.add('lashes')
    e = items.ITEMS.get(h)
    if e:
        body |= _who_codes(e)
        k = e.get('k')
        if k == 'tattoo':
            roles.add('tattoo')
        elif k == 'makeup':
            roles.add('overlay')
        elif k in ('clothing', 'piercing') and e.get('l') in (1, 4) and not (k == 'piercing' and e.get('l') == 1):
            parts.add('piece')
        elif k == 'piercing':                  # a shop face piercing: a look-record kit of its own kind
            what = 'item'
        elif k == 'hair' and not roles:
            roles.add('hair')
        elif not roles and 'piece' not in parts:
            what = 'item'
    if kit in garmentdata.FOUND or kit in L.PIECE_KITS:
        parts.add('piece')
        n = (garmentdata.FOUND.get(kit) or [''])[0] or ''
        if '_fr1_' in n:
            body.add('lucia')
        elif '_mr1_' in n:
            body.add('jason')
    if SH.is_style(h):
        roles.add('hair')
    for r in roles:
        if r == 'brows':
            if bk.get('jason') == 'beard' or h in BB.BEARD_KITS:
                parts.add('beard')                 # one of the Barber's beards
            elif kit in C.OWN['jason'] or 'jason' not in body or 'lucia' in body:
                parts.add('brows')                 # Jason's own brow, or a woman's brows
            else:
                parts |= {'brows', 'beard'}        # a man's 'brows' kit of another character: brows or facial hair
        elif r == 'beard':
            parts.add('beard')
        elif r in ROLE_PART:
            parts.add(ROLE_PART[r])
    if not parts and not roles and what is None:
        return None
    if not what:
        order = ('head', 'eyes', 'hair', 'haircolour', 'brows', 'beard', 'beardColour', 'lashes', 'overlay', 'decal',
                 'complexion', 'tattoo', 'bodydecal', 'hands', 'feet', 'build', 'shape', 'skinset', 'teeth', 'eyecaps')
        r = next((x for x in order if x in roles), None)
        words = {'decal': 'overlay', 'complexion': 'skin', 'bodydecal': 'tattoo', 'build': 'body', 'shape': 'body',
                 'skinset': 'body', 'eyecaps': 'teeth'}
        what = words.get(r, r) if r else ('piece' if 'piece' in parts else 'item')
        if what == 'brows' and parts == {'beard'}:
            what = 'beard'
    if who == 'lucia':
        parts.discard('beard')
    return {'parts': sorted(parts), 'what': what, 'body': sorted(body)}


def name_of(who, kit):
    """A readable name for a kit, or None: the game's and the catalogue's names (mmchar.name), a look's own kit ("Mandy:
    head"), the player's own kit, a garment the research named, or the hash database's name. Display only."""
    if not HEX8.match(kit or ''):
        return None
    h = int(kit, 16)
    try:
        import mmchar
        n = mmchar.name(h)
    except Exception:
        n = None
    if n:
        return n
    try:
        n = BB.name(kit)
    except Exception:
        n = None
    if n:
        return n
    for w in L.WHO:
        r = C.OWN[w].get(kit)
        if r:
            return '%s: %s' % ('Lucia' if w == 'lucia' else 'Jason', r)
    ix = _index().get(kit)
    if ix and ix.get('name'):
        return '%s: %s' % (ix['name'], ix.get('role') or 'piece')
    g = garmentdata.FOUND.get(kit)
    if g and g[0]:
        return g[0]
    try:
        import hashnames
        x = hashnames.lookup(h)
    except Exception:
        x = None
    return x['text'] if x else None


def verdict(who, part, kit):
    """'ok' (the repo knows it as this part, for this body), 'wrong_part', 'other_body' or 'unknown'; and known()."""
    k = known(who, kit)
    if k is None:
        return 'unknown', None
    if part not in k['parts']:
        return 'wrong_part', k
    other = 'jason' if who == 'lucia' else 'lucia'
    if k['body'] == [other]:
        return 'other_body', k
    return 'ok', k


def worn_parts(who):
    """The parts that also go into the worn record (charlooks.worn_roles)."""
    return ('head', 'hair', 'overlay', 'tattoo', 'piece') + (('brows', 'beard') if who == 'jason' else ())


def piece_slot(kit, slot):
    """The outfit slot a piece takes: a catalogue garment's own, else the one picked (SLOTS), else None (beside)."""
    e = items.ITEMS.get(int(kit, 16)) if HEX8.match(kit or '') else None
    if e and e.get('l') == 4 and e.get('s'):
        return e['s']
    return slot if slot in SLOTS else None


def check(who, part, text, slot=None):
    """What the page shows for a typed hash before it is added (GET /api/charlooks/hash): {'hash': 8 hex digits, 'how',
    'name' or None, 'verdict', 'what', 'parts', 'body', 'cache': the repo has its render-cache entry, 'worn': it goes
    into the outfit the character wears too, 'slot': the slot a piece takes}, or {'verdict': 'bad'}."""
    if who not in L.WHO or part not in WHO_PARTS[who]:
        raise fl.FeatureError('bad_request')
    got = parse(text)
    if not got:
        return {'verdict': 'bad'}
    kit, how = '%08x' % got[0], got[1]
    v, k = verdict(who, part, kit)
    out = {'hash': kit, 'how': how, 'name': name_of(who, kit), 'verdict': v, 'what': (k or {}).get('what'),
           'parts': (k or {}).get('parts', []), 'body': (k or {}).get('body', []), 'cache': kit in L.ALL_CACHE,
           'worn': part in worn_parts(who)}
    if part == 'piece':
        out['slot'] = piece_slot(kit, slot if isinstance(slot, str) else None)
    return out


def _hashes(who, xs):
    """The page's earlier custom hashes ([[hex, part]] or [[hex, 'piece', slot]]) as {kit: (part, slot)}."""
    if xs is None:
        return {}
    if not isinstance(xs, list) or len(xs) > 64:
        raise fl.FeatureError('bad_request', who)
    out = {}
    for x in xs:
        if (not isinstance(x, list) or len(x) not in (2, 3) or not all(isinstance(y, str) for y in x)
                or not HEX8.match(x[0]) or x[1] not in PARTS or (len(x) == 3 and (x[1] != 'piece' or not HEX8.match(x[2])))
                or x[0] == '00000000'):
            raise fl.FeatureError('bad_request', who)
        out[x[0]] = (x[1], x[2] if len(x) == 3 else None)
    return out


def entries(who, xs):
    """A request's 'custom' list, checked: [{'part', 'kit', 'slot', 'anyway', 'known'}]. Refused as the module says."""
    if not isinstance(xs, list) or not xs or len(xs) > MAX:
        raise fl.FeatureError('bad_request', who)
    out, once = [], set()
    for x in xs:
        if not isinstance(x, dict) or set(x) - {'part', 'hash', 'slot', 'anyway'} or x.get('part') not in WHO_PARTS[who]:
            raise fl.FeatureError('bad_request', who)
        if 'anyway' in x and not isinstance(x['anyway'], bool):
            raise fl.FeatureError('bad_request', who)
        if 'slot' in x and (x['part'] != 'piece' or not isinstance(x['slot'], str) or x['slot'] not in SLOTS):
            raise fl.FeatureError('bad_request', who)
        got = parse(x.get('hash'))
        if not got:
            raise fl.FeatureError('hash_bad', str(x.get('hash'))[:40])
        part, kit = x['part'], '%08x' % got[0]
        v, k = verdict(who, part, kit)
        if v == 'wrong_part':
            raise fl.FeatureError('hash_wrong_part', '%s:%s' % (kit, k['what']))
        if v == 'other_body':
            raise fl.FeatureError('hash_other_body', kit)
        if v == 'unknown' and x.get('anyway') is not True:
            raise fl.FeatureError('hash_unknown', kit)
        slot = piece_slot(kit, x.get('slot')) if part == 'piece' else None
        key = kit if part in ADD_PARTS or (part == 'piece' and slot is None) else (part, slot)
        if key in once or kit in {e['kit'] for e in out}:
            raise fl.FeatureError('bad_request', who)
        once.add(key)
        out.append({'part': part, 'kit': kit, 'slot': slot, 'anyway': v == 'unknown', 'known': v == 'ok'})
    return out


def fits(who, kit, part, hashes):
    """Whether a kit a record holds is the character's `part` (what a custom hash of that part replaces)."""
    if kit in hashes:
        return hashes[kit][0] == part
    r = L._role(who, kit)
    if part == 'head':
        return r == 'head'
    if part == 'hair':
        return L.is_style_kit(who, kit)
    if part == 'haircolour':
        return L._bkind(who, kit) == 'colour'
    if part == 'skin':
        return r == 'complexion'
    if part == 'beard':
        return who == 'jason' and L._bkind(who, kit) == 'beard'
    if part == 'brows':
        if who == 'jason':
            return r == 'brows' and L._bkind(who, kit) != 'beard' and int(kit, 16) not in BB.BEARD_KITS
        return r == 'brows' or L._bkind(who, kit) == 'brows'
    if part == 'overlay':
        return r in ('overlay', 'decal')
    if part == 'tattoo':
        return r in ('tattoo', 'bodydecal')
    return False


def _group(who, kit, hashes):
    if kit in hashes and hashes[kit][0] in PART_GROUP:
        return PART_GROUP[hashes[kit][0]]
    return L.group_of(who, kit)


def _put(who, kits, e, hashes, worn=False):
    """The kits with one custom entry put in (look record, or worn record with worn=True). A kit of the player's own
    isn't worn (as no preset wears one, and no game-written save does): in the worn record it only takes out what it
    replaces."""
    part, kit = e['part'], e['kit']
    have = [k for k, _ in kits]
    mine = worn and kit in C.OWN[who]
    if part in ADD_PARTS:
        if kit in have or mine:
            return kits
        mine = [i for i, (k, _) in enumerate(kits) if fits(who, k, part, hashes)]
        if not mine and not worn:
            mine = [i for i, (k, _) in enumerate(kits) if _group(who, k, hashes) == PART_GROUP[part]]
            if not mine:
                return kits                        # a record with nothing of the group gets none (as a preset)
        at = mine[-1] + 1 if mine else len(kits)
        return kits[:at] + [(kit, L.BASE)] + kits[at:]
    if part == 'piece':
        code = items.WHO_CODE[who]

        def taken(k):
            if k == kit:
                return False
            if k in hashes and hashes[k][0] == 'piece':
                return e['slot'] is not None and hashes[k][1] == e['slot']
            x = items.ITEMS.get(int(k, 16)) if HEX8.match(k or '') else None
            return bool(e['slot'] and x and x.get('s') == e['slot'] and code in (x.get('c') or ''))
        gone = [i for i, (k, _) in enumerate(kits) if taken(k)]
    else:
        gone = [i for i, (k, _) in enumerate(kits) if k != kit and fits(who, k, part, hashes)]
    rest = [x for i, x in enumerate(kits) if i not in gone]
    if kit in have or mine:
        return rest
    if gone:
        at = gone[0]
    elif worn:
        at = len(kits)
    else:
        grp = [i for i, (k, _) in enumerate(kits) if _group(who, k, hashes) == PART_GROUP[part]]
        if not grp:
            return kits
        at = grp[-1] + 1
    at -= sum(1 for i in gone if i < at)
    return rest[:at] + [(kit, L.BASE)] + rest[at:]


def record(who, kits, custom, hashes):
    """A look record's kits with the custom look parts put in, in the request's order."""
    out = list(kits)
    for e in custom:
        if e['part'] != 'piece':
            out = _put(who, out, e, hashes)
    return out


def worn(who, kits, custom, hashes):
    """The worn record's kits with the custom parts that are drawn from it put in."""
    out = list(kits)
    for e in custom:
        if e['part'] in worn_parts(who):
            out = _put(who, out, e, hashes, worn=True)
    return out


def face_ok(who, kits, custom):
    """A record still holds a head or eyes kit the repo knows (records() and "Put back" find a look by it)."""
    return any(L.is_head(who, k) for k, _ in kits)
