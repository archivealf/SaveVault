# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Wear an NPC garment now (Save Garage 1.66.0, npcrender, EXPERIMENTAL, NOT TESTED ON A CONSOLE YET).

THE GAP THIS FILLS
  A worn NPC-only garment (npcpiecedata, not a wardrobe item) draws on a retail PS5/Xbox only if the save carries that
  garment's 0xcabbe057 render-cache entry (charlooks.py, the research; vickifit-166). The Outfit editor / Saved-outfit
  path writes the worn-record kit but no render cache, so an NPC garment put there has nothing to draw. This is why a
  player who adds the Chrome Hearts pants gets nothing in game.

WHAT THIS DOES
  For a short, curated list of NPC pieces whose render-cache entry Save Garage can build offline from the game's own
  wardrobe records (charlooks.NPC_WEAR_KITS -> tools/gen_charlookscache.py -> charlookscache.py -> charlooks.ALL_CACHE),
  this writes the piece into the outfit the character HAS ON (the active worn record 0x9d26590d) and places that piece's
  render-cache entry into the save's render cache, so the game has both the worn kit and its drawing data. Only pieces in
  PIECES are ever written, and only on the character whose body the piece is made for (the render-cache entry is
  body-specific: mr1 is Jason, fr1 is Lucia).

THE HARD SAFETY LINE (it can never corrupt a save or write a bad state)
  * The render-cache entry is only ever placed into an EMPTY second-zone slot (indices CACHE_A..CACHE_A+CACHE_B of the
    23-entry cache, where a working save holds its look and clothing entries). A save's own entries are NEVER moved or
    overwritten (asserted); the game-owned first zone (0..CACHE_A-1) and the separator entry are never touched. If there
    is no empty slot, the write refuses cleanly ('no_cache_room'). This is why it does not run charlooks.cache_for, which
    would relocate a save's own entries into the zone front - correct for a full look swap, but an unproven change to the
    player's own look here.
  * The write goes through a read-back and a round-trip guard: after writing, the worn record and the cache are re-read
    and must equal exactly what was planned, every pre-existing cache entry must still be present, the look pieces
    (charlooks.WORN_KITS) and the outfit pointers must be unchanged, only the Character looks section may differ, and the
    same edit applied again must change nothing. Any mismatch raises FeatureError('verify_failed') and nothing is saved.

WHAT IS STILL EXPERIMENTAL (why it is flagged and off by default)
  Whether the game actually DRAWS a worn NPC garment from a cache entry Save Garage placed is not proven here: no save on
  hand holds these pieces to match byte for byte (unlike the confirmed Vicki look, which the NPC-swap preset already
  renders), and the second-zone-hole placement for a lone added garment is not console verified. The remaining gate is
  one console A/B per piece (write it, load on a PS5/Xbox, see if it shows). Until then this is Experimental, like the
  Alien / Mangrove raw-worn looks and the SWAT / Vicki modded looks.

EDIT SHAPE (savedit 'npcWear'): {'experimental': True, 'lucia': {'kits': [[hash, state], ...]}, 'jason': {...}}.
  Refused (FeatureError, nothing written): experimental_off, bad_request, looks_layout, no_active_outfit (the character
  is wearing a saved outfit, not the one in the worn record), not_allowed (a hash not in the curated list),
  not_compatible (the piece is for the other character's body), hides_outfit, garment_dropped, bad_state, slot_clash,
  no_cache_room, verify_failed.
"""
import json
import re

import charlooks as L
import equip
import featurelib as fl
import garmentdrops
import npcpiecedata
import player as P

FEATURE = 'npcwear'
WHO = L.WHO
WORN = L.WORN
BASE = '44e21c90'
HEX8 = re.compile(r'[0-9a-f]{8}')

# The curated NPC pieces this feature can wear, with the render-cache entry built offline (charlooks.NPC_WEAR_KITS).
# who is fixed by the piece's body fit in npcpiecedata (mr1 Jason, fr1 Lucia). label is the English name the page shows.
PIECES = {
    'c3eec7e4': {'who': 'jason', 'label': 'Chrome Hearts pants'},
    '10591fb9': {'who': 'lucia', 'label': 'Roxy Gold chain'},
    'd59862c3': {'who': 'lucia', 'label': 'Bae-Luxe chain'},
    # 1.66.0 (chainrender): the reported NPC chains/necklaces/bracelets whose render-cache entry the generator builds and
    # whose body fit is a player's (mr1 Jason, fr1 Lucia). See charlooks.NPC_WEAR_KITS for the ones left out and why.
    'f3b237ff': {'who': 'jason', 'label': 'Kodak’s bracelet'},
    '9a02f875': {'who': 'jason', 'label': 'S4S chain'},
    '9f6df893': {'who': 'jason', 'label': 'Boobie Ike’s chain'},
    '63bdda43': {'who': 'jason', 'label': 'Gold chain'},
    'feaf853e': {'who': 'lucia', 'label': 'Sexyy Red’s chain'},
    'a1f5ca2e': {'who': 'lucia', 'label': 'Roxy Silver chain'},
    'cb5ba5db': {'who': 'lucia', 'label': 'Lucia’s pendant chain'},
    '4d64dcd4': {'who': 'lucia', 'label': 'Police officer badge'},
}

assert set(PIECES) == set(L.NPC_WEAR_KITS), 'npcwear PIECES must match charlooks.NPC_WEAR_KITS'


def _slotkey(h):
    """The wardrobe place a piece takes, as its model name (npcpiecedata): two pieces that share it (both chains) clash."""
    e = npcpiecedata.PIECES.get(h)
    return e[0] if e else h


def _kid(e):
    try:
        return L._kitid(e)
    except fl.FeatureError:
        return None


def _active(st):
    """Whether this is the outfit the character has on (both pointers on the worn record), with a full render cache."""
    return (st['kits'] and st['kits'][1] is not None and st['cache'] and len(st['cache'][1]) >= L.CACHE_N
            and len(st['ptr']) == 2 and all(v == '%08x' % WORN for _, v in st['ptr'].values()))


def read(b):
    """{who: {'on': bool (the active outfit is worn, so a piece can go on), 'worn': [kit], 'offer': [{hash, label}]}}."""
    out = {}
    try:
        t = fl.Save(b).text(L.LOOKS)
    except Exception:
        t = None
    for who in WHO:
        on, worn = False, []
        if t is not None:
            try:
                st = L.worn_state(t, who)
            except fl.FeatureError:
                st = None
            if st and _active(st):
                on, worn = True, [k for k, _ in st['kits'][1]]
        out[who] = {'on': on, 'worn': worn,
                    'offer': [{'hash': h, 'label': d['label']} for h, d in PIECES.items() if d['who'] == who]}
    return out


def _place_cache(cache, entries):
    """`cache` (the 23 entry byte strings) with each of `entries` (ordered entry bytes) whose kit is not already in the
    cache copied into the next EMPTY second-zone slot. Holes only: a non-empty slot is never written (asserted). Raises
    FeatureError('no_cache_room') when the second zone has no empty slot left."""
    out = list(cache)
    present = {_kid(e) for e in out}
    for e in entries:
        k = _kid(e)
        if k is None:
            raise fl.FeatureError('looks_layout', 'cache')
        if k in present:
            continue
        hole = next((i for i in range(L.CACHE_A, L.CACHE_A + L.CACHE_B) if out[i] == L.EMPTY_ENTRY), None)
        if hole is None:
            raise fl.FeatureError('no_cache_room')
        assert out[hole] == L.EMPTY_ENTRY                     # holes only: never overwrite a save's own cache entry
        out[hole] = e
        present.add(k)
    return out


def _norm(edit):
    if not isinstance(edit, dict):
        raise fl.FeatureError('bad_request')
    if edit.get('experimental') is not True:
        raise fl.FeatureError('experimental_off')
    if set(edit) - ({'experimental'} | set(WHO)):
        raise fl.FeatureError('bad_request')
    want = {}
    for who in WHO:
        c = edit.get(who)
        if c is None:
            continue
        if not isinstance(c, dict) or set(c) - {'kits'} or not isinstance(c.get('kits'), list) or not c['kits']:
            raise fl.FeatureError('bad_request', who)
        norm = []
        for it in c['kits']:
            if not (isinstance(it, list) and len(it) == 2 and all(isinstance(x, str) for x in it)):
                raise fl.FeatureError('bad_request', who)
            h, s = it[0].lower(), it[1].lower()
            if not HEX8.fullmatch(h) or not HEX8.fullmatch(s):
                raise fl.FeatureError('bad_request', who)
            norm.append([h, s])
        want[who] = norm
    if not want:
        raise fl.FeatureError('bad_request')
    return want


def plan(t, who, want):
    """(kits_span, old_kits, new_kits, cache_span, old_cache, new_cache, [(hash, state) put]) for one character, or
    raises a FeatureError (module docstring). want: [[hash, state]]."""
    try:
        st = L.worn_state(t, who)
    except fl.FeatureError as e:
        raise fl.FeatureError('looks_layout', '%08x' % WORN) from e
    if st['kits'] is None or st['kits'][1] is None or not st['cache'] or len(st['cache'][1]) < L.CACHE_N:
        raise fl.FeatureError('looks_layout', '%08x' % WORN)
    if not _active(st):
        raise fl.FeatureError('no_active_outfit', who)
    old_kits = st['kits'][1]
    old_cache = st['cache'][1]
    now = {k for k, _ in old_kits}
    put, seen = [], set()
    for k, s in want:
        d = PIECES.get(k)
        if not d:
            raise fl.FeatureError('not_allowed', k)
        if d['who'] != who or k not in L.NPC_WEAR_KITS:
            raise fl.FeatureError('not_compatible', k)
        if k not in L.ALL_CACHE:
            raise fl.FeatureError('looks_layout', 'cache')
        h = int(k, 16)
        if h in equip.HIDES.get(who, {}):
            raise fl.FeatureError('hides_outfit', k)
        if h in garmentdrops.DROPPED:
            raise fl.FeatureError('garment_dropped', k)
        if int(s, 16) not in equip.STATES:
            raise fl.FeatureError('bad_state', k)
        sk = _slotkey(k)
        if sk in seen:
            raise fl.FeatureError('slot_clash', k)
        seen.add(sk)
        put.append((k, s))
    new_kits = old_kits + [(k, s) for k, s in put if k not in now]
    new_cache = _place_cache(old_cache, [L.ALL_CACHE[k] for k, _ in put])
    return st['kits'][0], old_kits, new_kits, st['cache'][0], old_cache, new_cache, put


def apply(b, edit):
    """-> (bytes, log). Wear an NPC garment now (module docstring). Nothing is written and no error is raised when every
    requested piece is already worn with its cache entry (the same edit twice does nothing)."""
    want = _norm(edit)
    s = fl.Save(b)
    try:
        t = s.text(L.LOOKS)
    except Exception as e:
        raise fl.FeatureError('looks_layout', 'section') from e
    plans = {who: plan(t, who, kits) for who, kits in want.items()}
    cuts, done = [], {}
    for who, (kspan, old, new, cspan, oldc, newc, put) in plans.items():
        if new != old or newc != oldc:
            cuts.append((kspan[0], kspan[1], L._text(new)))
            cuts.append((cspan[0], cspan[1], b'[' + b','.join(newc) + b']'))
            done[who] = (old, new, oldc, newc, put)
    if not done:
        return b, []
    for x, y, nb in sorted(cuts, key=lambda c: -c[0]):
        t = t[:x] + nb + t[y:]
    # the read-back: the worn record and the cache are exactly the planned ones, the save's own entries are all kept,
    # the look pieces and the pointers are unchanged
    try:
        json.loads(t)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    for who, (old, new, oldc, newc, put) in done.items():
        st = L.worn_state(t, who)
        if st['kits'] is None or st['kits'][1] != new or st['cache'] is None or st['cache'][1] != newc:
            raise fl.FeatureError('verify_failed')
        if not _active(st):
            raise fl.FeatureError('verify_failed')
        if {k for k, _ in old if k in L.WORN_KITS} != {k for k, _ in new if k in L.WORN_KITS}:
            raise fl.FeatureError('verify_failed')
        for e in oldc:
            if e != L.EMPTY_ENTRY and e not in newc:        # every pre-existing cache entry is still there (holes only)
                raise fl.FeatureError('verify_failed')
    s.set_text(L.LOOKS, t)
    out = s.build()
    s0, s2 = fl.Save(b), fl.Save(out)
    ei = s0.index(L.LOOKS)
    if len(s0.secs) != len(s2.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i != ei):
        raise fl.FeatureError('verify_failed')
    again = fl.Save(out).text(L.LOOKS)                      # the same edit again changes nothing
    for who, kits in want.items():
        p = plan(again, who, kits)
        if p[2] != p[1] or p[5] != p[4]:
            raise fl.FeatureError('verify_failed')
    log = []
    for who, (old, new, oldc, newc, put) in done.items():
        log.append({'what': FEATURE, 'feature': FEATURE, 'step': 'wear', 'character': who, 'experimental': True,
                    'label': 'NPC garment worn now with its drawing data (%s): %d added. Experimental, not tested on a '
                             'console yet - it may not show in game.' % (P.NAME[who], len(put)),
                    'pieces': [k for k, _ in put], 'from': len(old), 'to': len(new)})
    return out, log
