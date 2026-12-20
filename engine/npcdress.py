# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Dress an NPC look (Save Garage 1.60.0, npcdress, experimental, NOT TESTED ON A PS5): the owner asked that a character
swapped to an NPC look in NPC swap (Mandy, Vicki, Valentina, Kodak, Niko...) can be dressed in the Wardrobe too, in the
Outfit editor and in the new Wardrobe preview.

WHERE A LOOK LIVES (charlooks.py has the research)
  A look is in the character's look records (3db5f65a, 2750d0b2, 13cbed55: face, hair, body) and, the way every working
  community "play as" save holds it, in the outfit the character wears, 9d26590d (both outfit pointers on it): the
  look's drawn pieces (head, eyes, hands, feet, lashes, hair, eye caps, teeth, overlays, make-up, tattoos; Jason's brows
  and beards) beside the clothes, each with a render-cache entry ($0xcabbe057). Those drawn pieces are the "look
  pieces" here (pieces()): every kit charlooks.WORN_KITS knows that isn't a look's clothes (a confirmed look's 'outfit',
  a look's own pieces such as Kodak's chain) and isn't the player's own.

DO TODAY'S WARDROBE WRITES DROP THEM? (checked 12 Dec 2026, tests/test_npcdress_160.py)
  No Save Garage write that the two wardrobes make takes a look piece out of the worn record, its cache entry or the
  pointers, whether the look was written in an earlier Save edits or goes in with the same one:
  * the Outfit editor and the new Wardrobe write saved-outfit slots (outfiteditor.py), never the worn record;
  * "Take off" (equip.py takeOffKept) writes a wardrobe row's worn mark only;
  * Equip item by hash, Remove owned clothing (all of it, or 41 pieces), the shop cosmetics' removal and Saved outfits
    leave every look piece, entry and pointer as they were (equip only takes catalogue clothing at the item's own slot
    off; the look pieces have no catalogue slot);
  * mandybatch-160 showed the same for a look and those edits in one Save edits (savedit applies the look last).
  What can lose the look is the game: a saved outfit picked at a wardrobe in the game is worn in place of 9d26590d, and
  a saved outfit can't hold the look's pieces (an NPC-only piece leaves the slot empty on a PS5, GitHub #312). So a
  player who dresses Mandy in a saved outfit and then wears it may see Lucia's face again, as in #337 ("Mandy's clothes
  and tattoo with Lucia's face" after Experimental saved outfits). That is why dressing an NPC look writes the clothes
  into the outfit she has on (below) instead.

THE GUARD (hold() and rekeep(), savedit runs them)
  Any part of Save edits that can write the worn record and isn't a look part (the inventory removals, the Wardrobe's
  items, nails, saved outfits, the Outfit editor, Equip item by hash) runs between hold() (the look pieces, their cache
  entries and the pointers as the save holds them) and rekeep(), which puts back whatever of them went missing: a piece
  at the end of the worn record (where a look puts its drawn pieces), the cache entry through charlooks.cache_for, and
  the two pointers on 9d26590d. None of today's parts drops anything, so the guard writes nothing today; a log line says
  so when it does. The look parts (Story hairstyles, the Barber, Tattoos, Character looks, Character glitches) change a
  look on purpose and come after it.

WEAR IT NOW ({'experimental': True, 'lucia': {'kits': [[garment, state], ...]}, 'jason': ..., 'force': False, 'wear': False})
  The clothes of the outfit the character has on (the worn record) become exactly these garments; everything else in
  it (the look pieces, the player's own kits that aren't clothes) stays where it is, byte for byte, and so do the render
  cache and the outfit pointers. 1.60.0 (kodakoutfit): so does a piece of the look's own outfit the worn record holds
  (charlooks.LOOK_PIECES: Kodak's chain, which no saved outfit can hold, so the Outfit editor never sends it), unless a
  garment put on is the character's own piece at the place it takes (a necklace of Jason's): then it comes off, as the
  look takes his necklace off for it (kept_pieces). Clothes are catalogue clothing (items.py, either character), the vests, the clothes of
  any look (charlooks presets' 'outfit', Kodak's chain) and the pieces of the game's bundled outfits. Only while an NPC
  look is on (pieces() finds look pieces and both pointers are on 9d26590d): 'no_npc_look' otherwise. The look itself
  goes in first in the same Save edits (savedit runs this after Character looks).
  Each garment must be:
  * a catalogue wardrobe item for this character that Save Garage can give (charlooks.slot_wearable), or a piece the
    worn record holds now (the look's own clothes, kept on: they came with the look's "clothes" option); anything else
    is 'npc_only' (GitHub #312: NPC-only pieces stay out; the NPC's own outfit is worn through the look's clothes
    option), a catalogue item for the other body 'not_compatible'. The top-level 'force' flag (default False,
    experimental, may not render) downgrades both 'npc_only' and 'not_compatible' to allowed: the piece is written only
    as a worn-record kit with its validated state, never added to the catalogue (it is not slot_wearable) and never
    given a worn flag. Every other refusal below still fires with force on. 1.64.0 (forceverify, GitHub #497): a forced
    piece that is a look piece of some NPC (charlooks.WORN_KITS: a drawn head, hair or overlay, the pieces of a full
    Roxy outfit), not its clothes, can't be written as a worn-record kit without pieces() counting it as a look piece
    and breaking the read-back guard, so it is not written; it is declined on its own and the rest of the outfit still
    goes on. (1.63.1 wrote it and then failed the read-back with a bare verify_failed.) 1.64.0 (forcewear, GitHub #500):
    when every requested piece is declined this way (a forced outfit that is only look pieces, or nothing wearable
    anywhere), apply() no longer raises a blocking error at save; it writes nothing for that character, surfaces the
    declined pieces in the log the UI shows, and lets the rest of the Save edits go through. (1.63.1 raised
    npc_look_piece here, which failed the whole save.);
  * not one a PS5 showed hiding an outfit (equip.HIDES, 'hides_outfit'), dropped after a load (garmentdrops,
    'garment_dropped') or never shown on a console (tryonpieces.NO_SHOW_IDS, 'not_shown');
  * worn in a StateName the game writes: a known word (equip.STATES) or one this garment has in the character's records
    ('bad_state');
  * alone at its wardrobe slot (outfiteditor.slot_clash, 'slot_clash').
  A catalogue garment the character doesn't own goes into the wardrobe first (items.apply, as Equip item by hash's
  "add if missing"). The worn marks follow, as equip.py writes them: the garments put on get EquippedFlags true on their
  wardrobe row at their own slot, any other row flagged at that slot loses it, and a catalogue garment taken off loses
  its own. The new clothes go where the first of the old ones was (at the start when there were none).
  WEAR IT ON (the top-level 'wear' flag, default False, experimental, opt-in, GitHub #500: dari.anis wanted the forced
  clothes to load on, not only sit in the record). A garment is "equipped" in two marks (equip.py): its kit in the worn
  outfit (every put piece already has this) and EquippedFlags true on its wardrobe row. With 'wear' on, EquippedFlags is
  written for a forced piece too, so the game loads it on - but ONLY when the character already owns a plain wardrobe row
  for it, at an ordinary (not a vest) slot, so the mark is the exact one equip.py writes and the usual read-back and
  round-trip guards hold. A genuinely NPC-only piece has no wardrobe row for this body (slot_wearable is False, nothing
  is added to the catalogue, GitHub #312): a row for it can't be verified offline and fabricating one risks a bad load,
  so the worn flag is NOT written (the piece still goes into the worn record, to equip in-game; the log calls it
  console-bound). A look piece is never given a worn flag; it is declined as above. 'wear' off: unchanged.
  Checked before writing: the section parses to the old one with exactly the planned worn record, the inventory's
  flags change only on the planned rows, every look piece is still there in the same order, and the same edit again
  changes nothing. Refused (FeatureError, nothing written): experimental_off, bad_request, no_npc_look, npc_only,
  not_compatible, hides_outfit, garment_dropped, not_shown, bad_state, slot_clash, looks_layout, equip_layout,
  verify_failed, and items.apply's refusals for a garment it adds. With force on and some pieces a look piece but others
  wearable, the wearable ones go on and the look pieces are left off (the log's 'declined'); a forced outfit that is
  only look pieces (or has nothing wearable) now writes nothing and surfaces 'declined' rather than failing the save.
  NOT TESTED ON A PS5: the game may swap clothes on another character's model, rebuild the worn outfit at a load, or
  leave a forced piece empty; even an EquippedFlags-marked forced piece drawing on the player is a console render limit.
"""
import json

import charlooks as L
import charlooksdata as C
import equip
import featurelib as fl
import garmentdrops
import items
import jsonedit as je
import money
import outfitdata as D
import player as P
import tryonpieces

FEATURE = 'npcdress'
WHO = L.WHO
WORN = L.WORN
MAX_KITS = 60
# the clothes of every look (a confirmed look's outfit, every generated and community look's, a look's own pieces) and
# of the game's bundled outfits: worn record kits that are clothes, not look pieces
LOOK_CLOTHES = frozenset(k for p in L.PRESETS.values() for k, _ in p.get('outfit') or []) | L.CW_OUTFIT | L.PIECE_KITS
BUNDLED = frozenset(g for o in D.OUTFITS for g, _ in o['kits'])
VESTS = frozenset('%08x' % v for v in P.VEST.values())
# the look pieces: what a look puts into the worn record that isn't clothes (charlooks.WORN_KITS less the looks' clothes;
# a confirmed look's look kits that are also in its outfit stay look pieces)
LOOK_PIECES = frozenset((L.WORN_KITS - LOOK_CLOTHES) | L.CW_LOOK)


def is_piece(who, kit):
    """Whether a worn record kit is a look piece of another character (never the player's own)."""
    return kit in LOOK_PIECES and kit not in C.OWN[who] and not L.grooming(who, kit)


def is_clothes(who, kit):
    """Whether a worn record kit is clothes (module docstring, WEAR IT NOW); a look piece never is."""
    if is_piece(who, kit):
        return False
    try:
        e = items.ITEMS.get(int(kit, 16))
    except (TypeError, ValueError):
        return False
    if (e and e.get('k') == 'clothing') or kit in LOOK_CLOTHES or kit in VESTS:
        return True
    # a bundled outfit's piece, unless it is one of the player's own look kits (the game's story looks hold hair too)
    return kit in BUNDLED and kit not in C.OWN[who] and L.group_of(who, kit) is None


def pieces(who, kits):
    """The look pieces of a worn record's [(kit, state)], in order."""
    return [(k, s) for k, s in kits if is_piece(who, k)]


def _state(t, who):
    """(worn_state, [(kit, state)] of the worn record) or (None, None) when it can't be read."""
    try:
        st = L.worn_state(t, who)
    except fl.FeatureError:
        return None, None
    if not st['kits'] or st['kits'][1] is None:
        return st, None
    return st, st['kits'][1]


def look_now(t, who):
    """The NPC look worn now, or None: {'pieces': [(kit, state)], 'entries': {kit: cache entry bytes}, 'ptr': both
    pointers on the worn record}. A look is on when the worn record holds look pieces and the character wears it."""
    st, kits = _state(t, who)
    if kits is None:
        return None
    mine = pieces(who, kits)
    on = len(st['ptr']) == 2 and all(v == '%08x' % WORN for _, v in st['ptr'].values())
    if not mine or not on:
        return None
    entries = {}
    if st['cache']:
        for e in st['cache'][1]:
            try:
                k = L._kitid(e)
            except fl.FeatureError:
                continue
            if k in {x for x, _ in mine}:
                entries.setdefault(k, e)
    return {'pieces': mine, 'entries': entries, 'ptr': on}


def read(b):
    """{who: {'on': bool, 'pieces': [kit], 'clothes': [[kit, state]]}} for the page (the save as given)."""
    out = {}
    try:
        t = fl.Save(b).text(L.LOOKS)
    except Exception:
        t = None
    for who in WHO:
        st, kits = _state(t, who) if t is not None else (None, None)
        on = look_now(t, who) if t is not None else None
        out[who] = {'on': bool(on), 'pieces': [k for k, _ in on['pieces']] if on else [],
                    'clothes': [[k, s] for k, s in kits or [] if is_clothes(who, k)] if on else []}
    return out


# ---------------------------------------------------------------- the guard
def hold(b):
    """{who: look_now()} of the characters wearing an NPC look in this save; {} when none does or it can't be read."""
    try:
        t = fl.Save(b).text(L.LOOKS)
    except Exception:
        return {}
    out = {}
    for who in WHO:
        x = look_now(t, who)
        if x:
            out[who] = x
    return out


def rekeep(b, held):
    """-> (bytes, log): the held look pieces, cache entries and pointers put back where an edit took them out (module
    docstring, THE GUARD). Nothing changes, and the log is empty, when every one of them is still there."""
    if not held:
        return b, []
    s = fl.Save(b)
    t = t0 = s.text(L.LOOKS)
    log = []
    for who, h in held.items():
        st, kits = _state(t, who)
        if kits is None:
            continue
        have = {k for k, _ in kits}
        lost = [x for x in h['pieces'] if x[0] not in have]
        new = kits + lost
        cuts = []
        if lost:
            cuts.append((st['kits'][0][0], st['kits'][0][1], L._text(new)))
        lost_entries = []
        if st['cache'] and h['entries']:
            try:
                ids = {L._kitid(e) for e in st['cache'][1]}
            except fl.FeatureError:
                ids = None
            if ids is not None:
                lost_entries = [k for k in h['entries'] if k not in ids]
                if lost_entries and len(st['cache'][1]) >= L.CACHE_N:
                    got = L.cache_for(st['cache'][1], [x for x in new if x[0] in L.ALL_CACHE and is_piece(who, x[0])], who)
                    if got != st['cache'][1]:
                        cs = st['cache'][0]
                        cuts.append((cs[0], cs[1], b'[' + b','.join(got) + b']'))
        ptr = [k for k, (_, v) in st['ptr'].items() if v != '%08x' % WORN]
        for k in ptr:
            sp = st['ptr'][k][0]
            cuts.append((sp[0], sp[1], b'{"$data":"0x%08x"}' % WORN))
        if not cuts:
            continue
        for x, y, nb in sorted(cuts, key=lambda c: -c[0]):
            t = t[:x] + nb + t[y:]
        log.append({'what': FEATURE, 'feature': FEATURE, 'step': 'kept', 'character': who, 'experimental': True,
                    'label': 'NPC look kept in the outfit %s has on (%s)' % (P.NAME[who], ', '.join(
                        x for x in ('%d look pieces' % len(lost) if lost else '', '%d drawing entries' % len(lost_entries)
                                    if lost_entries else '', 'outfit pointers' if ptr else '') if x)),
                    'pieces': [k for k, _ in lost], 'entries': lost_entries, 'pointers': len(ptr)})
    if t == t0:
        return b, []
    try:
        json.loads(t)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    s.set_text(L.LOOKS, t)
    return s.build(), log


# ---------------------------------------------------------------- wear it now
def _norm(edit):
    if not isinstance(edit, dict) or set(edit) - {'experimental', 'lucia', 'jason', 'force', 'wear', 'xbox'}:
        raise fl.FeatureError('bad_request')
    if edit.get('experimental') is not True:
        raise fl.FeatureError('experimental_off')
    force = edit.get('force', False)
    wear = edit.get('wear', False)              # 1.64.0 (forcewear, #500): load a forced piece on, not only hold it
    xbox = edit.get('xbox', False)              # 1.64.0 (noshow-164, #297): the save's platform, set by app.py
    if not isinstance(force, bool) or not isinstance(wear, bool) or not isinstance(xbox, bool):
        raise fl.FeatureError('bad_request')
    out = {}
    for who in WHO:
        c = edit.get(who)
        if c is None:
            continue
        if not isinstance(c, dict) or set(c) != {'kits'} or not isinstance(c['kits'], list) or len(c['kits']) > MAX_KITS:
            raise fl.FeatureError('bad_request', who)
        kits = []
        for x in c['kits']:
            if not (isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) and L.HEX.match(y) for y in x)):
                raise fl.FeatureError('bad_request', who)
            if x[0] in {k for k, _ in kits}:
                raise fl.FeatureError('bad_request', who)
            kits.append((x[0], x[1]))
        out[who] = kits
    if not out:
        raise fl.FeatureError('bad_request')
    return out, force, wear, xbox


def _slot(kit, rowmap):
    try:
        h = int(kit, 16)
    except ValueError:
        return None
    return equip._kit_slot(h, rowmap)


def plan(t, inv, who, want, force=False, wear=False, xbox=False):
    """(span of the worn record's kits, old kits, new kits, [catalogue garments to add], {garment: on}, [declined
    (kit, state)], [(kit, state) put on], [(kit, state) whose worn flag is console-bound]) for one character; the
    refusals of the module docstring. When nothing is put on (put empty: every piece was declined or already there),
    new is the old kits unchanged and the clothes stay.
    force True (experimental, may not render)
    lets an npc_only or not_compatible piece through: it is written only as a worn-record kit, never added to the
    catalogue or (with wear off) given a worn flag. A forced piece that is a look piece (is_piece: an NPC's own drawn
    piece, not its clothes) can't round-trip, so it is declined per piece into `declined` (1.64.0, forceverify, GitHub
    #497) rather than written; apply() surfaces it in the log. wear True (1.64.0, forcewear, GitHub #500) also writes
    EquippedFlags for a forced piece so the game loads it on, but only when the character already owns a plain (non-vest)
    wardrobe row for it; a forced piece with no such row can't be marked safely offline (GitHub #312) and is reported
    console-bound instead. xbox True (1.64.0, noshow-164, GitHub #297): the save's platform is Xbox, where a
    noshow='xbox' piece (tryonpieces) stays refused as 'not_shown'; on a non-Xbox target such a piece is let through (it
    still needs force, being npc-only), while any reason other than 'xbox' stays refused everywhere. Every other guard
    still runs."""
    st, kits = _state(t, who)
    if kits is None:
        raise fl.FeatureError('looks_layout', '%08x' % WORN)
    if not look_now(t, who):
        raise fl.FeatureError('no_npc_look', who)
    wds = equip._wardrobes(inv)
    if who not in wds:
        raise fl.FeatureError('equip_layout')
    rows = wds[who][1]
    rowmap = equip._row_slots(rows)
    owned = {i for i, _, _ in rows}
    now = {k: s for k, s in kits}
    recs = equip._records(t, who)
    other = next(w for w in WHO if w != who)
    put, add, declined = [], [], []
    for k, s in want:
        if k in now and not is_clothes(who, k):
            continue                                          # a look piece or a kept kit: it stays anyway
        h = int(k, 16)
        if h in equip.HIDES.get(who, {}):
            raise fl.FeatureError('hides_outfit', k)
        if not (k in now or L.slot_wearable(who, k)) and not force:
            raise fl.FeatureError('not_compatible' if L.slot_wearable(other, k) else 'npc_only', k)
        if force and k not in now and is_piece(who, k):
            # 1.64.0 (forceverify, GitHub #497): a forced piece that is a look piece of some NPC (charlooks.WORN_KITS,
            # not its clothes: a drawn head/hair/overlay, a full Roxy outfit's pieces) can't be written as a worn-record
            # kit. pieces() would then count it as a look piece, so the read-back guard (apply(): pieces(old) !=
            # pieces(new)) can't hold and the look-piece machinery (hold/rekeep) would treat it as the look's own. It is
            # declined cleanly here, per piece, with its own code (npc_look_piece): the rest of the outfit still applies.
            declined.append((k, s))
            continue
        if h in garmentdrops.DROPPED and k not in now:
            raise fl.FeatureError('garment_dropped', k)
        if k in tryonpieces.NO_SHOW_IDS.get(who, ()) and k not in now and (
                xbox or int(k, 16) not in tryonpieces.NO_SHOW_XBOX_INT):
            # 1.64.0 (noshow-164, GitHub #297): a noshow='xbox' piece stays refused on Xbox and any reason other than
            # 'xbox' (none today) stays refused everywhere; on a non-Xbox target it is let through (force already
            # downgraded npc_only/not_compatible) and written through the same guards as any other forced piece.
            raise fl.FeatureError('not_shown', k)
        sh = int(s, 16)
        if not (s == now.get(k) or sh in equip.STATES or any(g == h and x == sh for g, x in recs)):
            raise fl.FeatureError('bad_state', k)
        put.append((k, s))
        if L.slot_wearable(who, k) and h not in owned:
            add.append(k)
    if equip_slot_clash(put, rowmap):
        raise fl.FeatureError('slot_clash')
    if not put:                                           # nothing to put on (every piece asked for was declined or
        return st['kits'][0], kits, kits, add, {}, declined, put, []   # already there): leave the worn record as it is
    first = next((i for i, (k, _) in enumerate(kits) if is_clothes(who, k)), 0)
    stay = kept_pieces(who, kits, put)
    keep = [(i, x) for i, x in enumerate(kits) if not is_clothes(who, x[0]) or x[0] in stay]
    new = [x for i, x in keep if i < first] + put + [x for i, x in keep if i >= first]
    flags = {}
    for k, _ in put:
        if L.slot_wearable(who, k):
            flags[int(k, 16)] = True
    for k, _ in kits:
        if is_clothes(who, k) and k not in {x for x, _ in put} and L.slot_wearable(who, k):
            flags.setdefault(int(k, 16), False)
    # 1.64.0 (forcewear, GitHub #500): 'wear' asks the game to load a forced piece on, not only hold it in the worn
    # record. The second "equipped" mark (EquippedFlags, equip.py) lives on a wardrobe row. A forced piece is npc_only
    # BECAUSE it has no such row for this body (slot_wearable is False; nothing is added to the catalogue, GitHub #312):
    # a fabricated row is unverifiable offline and risks a bad load, so it is not written - the piece still goes into the
    # worn record and its worn flag is left to the console (wear_bound). Only when the character already owns a plain
    # (non-vest; a vest couples WearStatusHashes) row for the piece is the mark completed here, exactly as equip.py does.
    wear_bound = []
    if wear:
        rowslot = {}
        for ih, sl, _f in rows:
            rowslot.setdefault(ih, sl)
        for k, s in put:
            h = int(k, 16)
            if L.slot_wearable(who, k):
                continue                                  # an ordinary wearable piece already got its worn flag above
            if h in rowslot and rowslot[h] not in items.VEST_SLOTS:
                flags[h] = True                           # the character owns a plain row for it: complete the equip
            elif k not in now:                            # a forced piece newly put on, no safe row to mark it worn
                wear_bound.append((k, s))
    return st['kits'][0], kits, new, add, flags, declined, put, wear_bound


def kept_pieces(who, kits, put):
    """The pieces of a look's own outfit (charlooks.LOOK_PIECES: Kodak's chain) the worn record holds that stay on
    under the clothes put on (1.60.0, kodakoutfit): all of them, unless a garment put on is the player's catalogue piece
    at a place they take (Jason's necklaces, a94cdcc3), as the look itself takes those out for them. {kit}.
    1.62.0 (nikoraid): a recipe look's added pieces (charlooks.RECIPE_PIECES: Niko's chain, tank top and watch) one by
    one: each stays unless a garment put on is the player's catalogue piece at its own place."""
    code = items.WHO_CODE[who]
    taken = set()
    for k, _ in put:
        try:
            e = items.ITEMS.get(int(k, 16))
        except ValueError:
            e = None
        if e and code in e.get('c', ''):
            taken.add(e.get('s'))
    out = set()
    for (w, _), d in L.LOOK_PIECES.items():
        if w == who and not taken & set(d.get('slots', ())):
            out |= {k for k, _ in d['kits']}
    for (w, _), d in L.RECIPE_PIECES.items():          # 1.62.0 (nikoraid): Niko's raid pieces, each at its own place
        if w == who:
            out |= {k for k, _ in d['kits'] if d['slots'].get(k) not in taken}
    return {k for k, _ in kits if k in out} - {k for k, _ in put}


def equip_slot_clash(put, rowmap):
    import outfiteditor
    return outfiteditor.slot_clash([(int(k, 16), _slot(k, rowmap)) for k, _ in put])


def _flag_rows(inv, who, flags):
    """The inventory text with the worn marks of `flags` ({item: on}) written as equip.py writes them; [(row, new)]."""
    nth, rows = equip._wardrobes(inv)[who]
    changed = []
    for h, on in flags.items():
        e = items.ITEMS.get(h)
        if not e:
            continue
        slot = int(e['s'], 16)
        for i, (ih, sl, f) in enumerate(rows):
            new = None
            if ih == h and sl == slot:
                new = on
            elif on and sl == slot and f and ih != h and flags.get(ih) is not True:
                new = False
            if new is not None and f != new:
                inv = je.put(inv, equip._items_path(nth, i), b'true' if new else b'false')
                rows[i] = (ih, sl, new)
                changed.append((i, new))
    return inv, changed


def _declined_entry(who, dk):
    """The log line for look pieces left off (1.64.0, forceverify/forcewear, GitHub #497/#500): pieces only NPCs wear
    that are part of a look, not clothes, so they can't be worn even with the option; surfaced, never a save error."""
    return {'what': FEATURE, 'feature': FEATURE, 'step': 'declined', 'character': who, 'experimental': True,
            'label': "Left off %d of %s's pieces that only NPCs wear (part of a look, not clothes): they can't be worn "
                     'even with the option' % (len(dk), P.NAME[who]), 'declined': [k for k, _ in dk]}


def apply(b, edit):
    """-> (bytes, log). Wear it now (module docstring)."""
    want, force, wear, xbox = _norm(edit)
    s = fl.Save(b)
    try:
        t, inv = s.text(L.LOOKS), s.text(money.SEC_INV)
    except Exception as e:
        raise fl.FeatureError('looks_layout', 'section') from e
    plans = {who: plan(t, inv, who, kits, force, wear, xbox) for who, kits in want.items()}
    log = []
    add = [{'owner': who, 'item': k} for who, p in plans.items() for k in p[3]]
    if add:                                             # a catalogue garment not owned yet goes into the wardrobe first
        b, ilog = items.apply(b, {'add': add})
        log += ilog
        s = fl.Save(b)
        t, inv = s.text(L.LOOKS), s.text(money.SEC_INV)
        plans = {who: plan(t, inv, who, kits, force, wear, xbox) for who, kits in want.items()}
    t0, inv0 = t, inv
    declined = {who: p[5] for who, p in plans.items() if p[5]}   # 1.64.0 (forceverify, #497): look pieces left off
    bound = {who: p[7] for who, p in plans.items() if p[7]}      # 1.64.0 (forcewear, #500): worn flag is console-bound
    done = {}
    for who, (span, old, new, _add, flags, _declined, _put, _bound) in sorted(plans.items(), key=lambda x: -x[1][0][0]):
        if new != old:
            t = t[:span[0]] + L._text(new) + t[span[1]:]
        inv, rows = _flag_rows(inv, who, flags)
        if new != old or rows:
            done[who] = (old, new, rows)
    if not done:
        # 1.64.0 (forcewear, GitHub #497/#500): nothing is being written. If every requested piece was declined (a
        # forced outfit that is only look pieces, or nothing wearable anywhere), surface that gracefully - the save
        # still goes through for everything else - instead of raising a blocking error that failed the whole save.
        # Already-worn only (no declined): return quiet.
        for who, dk in declined.items():
            log.append(_declined_entry(who, dk))
        return b, log
    # the read-back: the section is the old one with exactly the planned worn records, the look pieces untouched
    try:
        exp, got = json.loads(t0), json.loads(t)
        json.loads(inv)
    except ValueError as e:
        raise fl.FeatureError('verify_failed') from e
    for who, (old, new, _rows) in done.items():
        e = next(x for x in exp[fl.CODE][fl.key(L.LOOKS)][L.K_OUTFITS] if x.get('$key') == '0x%08x' % P.OUTFIT_KEY[who])
        r = next(r for r in e[L.K_SAVED] if isinstance(r, dict) and r.get('$key') == '0x%08x' % WORN)
        r[L.K_KITS] = [{L.K_KIT: {'$data': '0x' + k}, L.K_STATE: {'$data': '0x' + st}} for k, st in new]
        if pieces(who, old) != pieces(who, new):
            raise fl.FeatureError('verify_failed')
    if exp != got:
        raise fl.FeatureError('verify_failed')
    s.set_text(L.LOOKS, t)
    s.set_text(money.SEC_INV, inv)
    out = s.build()
    s0, s2 = fl.Save(b), fl.Save(out)
    edited = {s0.index(L.LOOKS), s0.index(money.SEC_INV)}
    if len(s0.secs) != len(s2.secs) or any(x != y for i, (x, y) in enumerate(zip(s0.secs, s2.secs)) if i not in edited):
        raise fl.FeatureError('verify_failed')
    again = fl.Save(out)
    t2, inv2 = again.text(L.LOOKS), again.text(money.SEC_INV)
    for who, kits in want.items():                     # the same edit again changes nothing
        p = plan(t2, inv2, who, kits, force, wear)
        if p[3] or p[2] != p[1] or _flag_rows(inv2, who, p[4])[1]:
            raise fl.FeatureError('verify_failed')
    for who, (old, new, rows) in done.items():
        on = [k for k, _ in new if is_clothes(who, k)]
        off = [k for k, _ in old if is_clothes(who, k) and k not in on]
        flags = plans[who][4]                          # the pieces forced on with a worn flag completed on an owned row
        wear_on = [k for k, _ in plans[who][6] if not L.slot_wearable(who, k) and flags.get(int(k, 16)) is True]
        bnd = [k for k, _ in bound.get(who, [])]       # 1.64.0 (forcewear, #500): worn flag left to the console
        log.append({'what': FEATURE, 'feature': FEATURE, 'step': 'wear', 'character': who, 'experimental': True,
                    'label': 'Clothes worn now over the NPC look (%s): %d on, %d taken off%s%s' % (
                        P.NAME[who], len([k for k in on if k not in {x for x, _ in old}]), len(off),
                        ', left off %d that only NPCs wear' % len(declined[who]) if declined.get(who) else '',
                        ', %d marked to load on, %d left to equip on a console' % (len(wear_on), len(bnd))
                        if wear and (wear_on or bnd) else ''),
                    'from': len(old), 'to': len(new), 'on': on, 'off': off, 'flags': len(rows),
                    'declined': [k for k, _ in declined.get(who, [])], 'wearOn': wear_on, 'wearBound': bnd,
                    'pieces': [k for k, _ in pieces(who, new)]})
    # 1.64.0 (forceverify, #497): pieces only NPCs wear that are part of a look and can't be worn as clothes, so left off
    for who, dk in declined.items():
        if who in done:
            continue                                    # already noted on this character's wear entry above
        log.append(_declined_entry(who, dk))
    return out, log
