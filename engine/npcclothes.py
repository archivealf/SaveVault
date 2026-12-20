# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""NPC clothes wardrobe catalog (1.65.0). Read-only display data: a de-duplicated list of the garment (clothing)
hashes worn by the game's other people, so a player can browse and try them on. Nothing here reads or writes a save.

The data lives in engine/npcclothes.json, generated offline by tools/gen_npcclothes.py from the engine's own look
data: charlooksworn (clothes confirmed worn on a console), charlooksdata presets (hand-made / picked outfits) and
charlooksnpc (the generated NPC looks, whose last field is the outfit kit), plus a short hand list of named character
chains (tryonpieces.py) and a batch of male hairstyles plus Raymond's chain (hair165) that no mined look wears. Each
entry is one garment worn at one StateName (variation); the same hash can appear at several states, so the catalog is
de-duplicated by (hash, state).

Entry fields:
  hash   - the garment item code, 8 hex digits, lower case.
  state  - its StateName (variation), 8 hex digits; BASE is 44e21c90. Vicki's jean shorts 25a82663, for one, is
           worn at 3b8f741e, not base.
  slot   - best-effort category from npcpiecedata: tops, bottoms, feet, acc (accessories), under (underwear),
           full (full-body), other, or unknown when the piece is not in npcpiecedata; plus hair for the hand-added
           hairstyles (hair165), which are not in npcpiecedata.
  body   - 'female' (Lucia / fr1), 'male' (Jason / mr1) or 'both', from the looks that wear the piece.
  name   - the garment model name from npcpiecedata (e.g. tanktopcropped_fr1_004), or null when unresolved (always
           null for the hand-added hairstyles and Raymond's chain, which are not in npcpiecedata and have no 3D model).
  source - a look/file the piece was taken from (charlooksworn / charlooksdata / charlooksnpc + the look id, or
           tryonpieces + the hash for a named character chain no look wears, or hair165 + the hash for a hand-added
           hairstyle / chain); the most authoritative source wins (confirmed worn > preset > generated > hand list).
"""
import json
import os

BASE_STATE = '44e21c90'
BODIES = ('female', 'male', 'both')
SLOTS = ('tops', 'bottoms', 'feet', 'acc', 'under', 'full', 'hair', 'other', 'unknown')

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'npcclothes.json')

try:
    with open(_PATH, encoding='utf-8') as _f:
        _DATA = json.load(_f)
    ENTRIES = list(_DATA.get('entries', []))
except Exception:                                  # without the table the catalog is simply empty
    _DATA = {}
    ENTRIES = []

# (hash, state) -> entry, and hash -> [entries at each state], built once.
_BY_KEY = {(e['hash'], e['state']): e for e in ENTRIES}
_BY_HASH = {}
for _e in ENTRIES:
    _BY_HASH.setdefault(_e['hash'], []).append(_e)


def _hex(h):
    return str(h or '').strip().lower().removeprefix('0x').zfill(8) if h is not None else None


def version():
    """The catalog version string (e.g. '1.65.0'), or None if the data did not load."""
    return _DATA.get('version')


def count():
    """How many (hash, state) garments are in the catalog."""
    return len(ENTRIES)


def all_entries():
    """Every catalog entry (a fresh list; the entries themselves are shared, treat as read-only)."""
    return list(ENTRIES)


def slots():
    """The slot categories the catalog uses, as a tuple."""
    return SLOTS


def by_body(body):
    """Entries for one body: 'female', 'male' or 'both'."""
    return [e for e in ENTRIES if e['body'] == body]


def by_slot(slot):
    """Entries in one slot category (see SLOTS)."""
    return [e for e in ENTRIES if e['slot'] == slot]


def lookup(h, state=None):
    """Look up one garment. With a state, return that single (hash, state) entry or None. Without a state, return
    the list of entries for the hash (one per state it is worn at); [] if none."""
    h = _hex(h)
    if h is None:
        return None if state is not None else []
    if state is not None:
        return _BY_KEY.get((h, _hex(state)))
    return list(_BY_HASH.get(h, []))


def states_of(h):
    """The StateName values a garment hash is worn at, as a sorted list (BASE 44e21c90 included when present)."""
    return sorted(e['state'] for e in _BY_HASH.get(_hex(h), []))


def counts():
    """A summary: total, and breakdowns by body and by slot."""
    by_b = {b: 0 for b in BODIES}
    by_s = {s: 0 for s in SLOTS}
    for e in ENTRIES:
        by_b[e['body']] = by_b.get(e['body'], 0) + 1
        by_s[e['slot']] = by_s.get(e['slot'], 0) + 1
    return {'total': len(ENTRIES), 'by_body': by_b, 'by_slot': by_s}
