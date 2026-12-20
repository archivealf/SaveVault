# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Restore Jason's Key Lento house as a functional owned safehouse after Chapter 1 (Save Garage feature module, engine
only; GitHub #499, heavily requested on Discord). EXPERIMENTAL, not tested on a console here.

WHAT THE STORY DOES
  Jason's first home is the Key Lento house. After Chapter 1 the story burns it down and it stops being a safehouse: the
  save no longer owns the property and its estate entry is switched off, so there is no map icon, no bed, no wardrobe and
  no shower there, and the game's real-estate systems treat it as gone.

WHAT THIS RESTORES (and how it was worked out)
  The technique (confirmed from a third-party GPL tool that credits Save Garage, and from Save Garage's own decrypted
  saves on the development machine) makes the save look like a Chapter 1 save FOR THAT HOUSE. Comparing the owner's
  clean game-written Chapter 1 saves (house owned, estate on) with post-Chapter-1 / burnt saves, exactly two things
  differ for this house, and only those two are changed here:

  1. OWNERSHIP. A Chapter 1 save owns property 0x85e736e9 "Jason's safehouse" (garagedata.PROPERTIES) with its parking
     container 0x29a5f3a0 (slot 0xbbaa729f) and garage 0xb614395b, exactly as that row describes. This is added with
     Save Garage's existing property-give machinery (garage.apply, properties.give with giveStory, the per-item confirm
     for a story safehouse out of order, under "experimental"): the property, its ambient-parking container and its
     garage_0N at the GUID offsets every save that has the property shows, no propertiesowned bump and no Vice City Real
     Estate ledger entry (a story safehouse is counted and sold by neither), which is what a Chapter 1 save holds. The
     give verifies and reads itself back and refuses cleanly on any mismatch, and it is a no-op when the property is
     already owned.

  2. ESTATE ON. Section e576e2f2 (the contact-and-place list, CodeSaveBlock, key 0xb75e2e50) holds one row per place:
     {"$key":"0x........","$0x67d26872":flag,"$0x8c060170":owner}. The row for 0x4fdf20e8 ("Jason's Keys House",
     textlabels.py; owner 1) has flag 0x67d26872 = 1 in every clean game-written Chapter 1 owner save and 0 in every
     post-Chapter-1 / burnt save (and in every save where the property was only given out of order without this fix).
     The row always exists, even in a burnt save, so the estate is switched on by flipping that one flag 0 -> 1 in
     place; the owner field is left as it is. The byte length does not change.

  Section 940e954d (Discovery) also names 0x4fdf20e8, as a per-location FlagState entry (value 128) that a Chapter 1
  save instead carries in its Discovered list. That is map-discovery / fog-of-war state, separate from ownership and
  the estate (discovery.py: "Map blips and per-location FlagState entries are separate"), it is not one of the two
  things the technique changes, and it is left alone.

HONESTY (what a save edit can and cannot do)
  This restores the safehouse FUNCTIONALLY from the save: the map icon, the bed, the wardrobe, the shower and the
  game's real-estate systems come back because the save now owns the property and the estate is on. It does NOT repair
  the burnt EXTERIOR: that is a runtime visual the game draws from story state and only an in-game mod can repair it, so
  the house may still LOOK burnt from the outside without that mod. A save edit cannot change that. The feature is
  Experimental and has not been verified on a PS5 or Xbox here.

EDIT SHAPE (savedit 'restoreSafehouse'): {'experimental': True}. -> (new bytes, log).
  Refused, nothing written: experimental_only (without "experimental": true), bad_request (a malformed choice),
  safehouse_not_restorable (the save has no property_storage, or no "Jason's Keys House" estate row - a wrong-shaped or
  not-a-story save), and whatever garage.apply refuses the give with. Nothing is written and no error is raised when the
  house is already owned AND the estate is already on (the same edit twice does nothing).
"""
import featurelib as fl
import money

FEATURE = 'safehouse'

# The Key Lento house (garagedata.PROPERTIES row 0x85e736e9: 'safehouse', 'property_jason_safehouse', "Jason's safehouse"
# with container 0x29a5f3a0 / slot 0xbbaa729f and garage 0xb614395b).
PROPERTY = 0x85e736e9

SEC_INV = 0xd3f59a5e                              # the inventory section (property_storage lives here)
PROPERTY_STORAGE = money.joaat('property_storage')   # 0xbad2e902

SEC_ESTATE = 0xe576e2f2                            # the contact-and-place list (phonecontacts.py SEC_E)
K_ELIST = '$0xb75e2e50'                            # the list of place rows
K_EKEY, K_EFLAG, K_EOWNER = '$key', '$0x67d26872', '$0x8c060170'
ESTATE = 0x4fdf20e8                                # "Jason's Keys House" (textlabels.py)


def _owns_property(b):
    """True when the save owns property 0x85e736e9. The property's ItemId appears in the inventory section only as its
    own property-storage item (checked across 251 decrypted saves: present in every owner, absent in every non-owner);
    it is read as a signed or an unsigned 32-bit int depending on the writer, so both forms are looked for."""
    try:
        inv = fl.Save(b).text(SEC_INV)
    except Exception:
        return False
    return any(form in inv for form in (b'%d' % PROPERTY, b'%d' % (PROPERTY - (1 << 32))))


def _has_property_storage(b):
    """True when the inventory section has a property_storage container row. Its ItemId (0xbad2e902) is written as a
    row value, read as a signed or an unsigned 32-bit int (as the property ItemId is), so both forms are looked for."""
    try:
        inv = fl.Save(b).text(SEC_INV)
    except Exception:
        return False
    return any(form in inv for form in (b'%d' % PROPERTY_STORAGE, b'%d' % (PROPERTY_STORAGE - (1 << 32))))


def _estate_row(t):
    """(flag value, (flag value start, end)) of the "Jason's Keys House" row in the estate section text, or
    (None, None) when there is no such row. Raises layout_changed on an unexpected row shape."""
    try:
        lst, _ = fl.walk(t, fl.CODE, fl.key(SEC_ESTATE), K_ELIST)
    except Exception:
        return None, None
    want = b'"0x%08x"' % ESTATE
    for es, _ee in fl.elements(t, lst):
        members = {k: (vs, ve) for k, vs, ve in fl.members(t, es)}
        if K_EKEY not in members:
            continue
        ks, ke = members[K_EKEY]
        if t[ks:ke] != want:
            continue
        if K_EFLAG not in members:
            raise fl.FeatureError('layout_changed')
        vs, ve = members[K_EFLAG]
        tok = t[vs:ve]
        if tok not in (b'0', b'1'):
            raise fl.FeatureError('layout_changed')
        return int(tok), (vs, ve)
    return None, None


def estate_on(b):
    """True when the "Jason's Keys House" estate row flag is 1 (the estate is on)."""
    try:
        flag, _ = _estate_row(fl.Save(b).text(SEC_ESTATE))
    except Exception:
        return False
    return flag == 1


def read(b):
    """{'owned': bool, 'estateOn': bool, 'restorable': bool, 'alreadyRestored': bool}. restorable is False for a save
    that is the wrong shape to restore (no property_storage, or no estate row for the house: not a story save)."""
    owned = _owns_property(b)
    on = estate_on(b)
    try:
        has_row = _estate_row(fl.Save(b).text(SEC_ESTATE))[1] is not None
    except Exception:
        has_row = False
    restorable = _has_property_storage(b) and has_row
    return {'owned': owned, 'estateOn': on, 'restorable': restorable,
            'alreadyRestored': owned and on}


def _switch_estate_on(b):
    """Flip the "Jason's Keys House" estate flag 0 -> 1 in section e576e2f2, in place (the byte length is unchanged).
    Returns (new bytes, changed). Verifies the read-back: the flag is 1, no other byte of any section moved, and the
    same edit again changes nothing. Raises safehouse_not_restorable when the row is absent, verify_failed on any
    mismatch."""
    s = fl.Save(b)
    try:
        t0 = s.text(SEC_ESTATE)
    except Exception as e:
        raise fl.FeatureError('safehouse_not_restorable') from e
    flag, span = _estate_row(t0)
    if span is None:
        raise fl.FeatureError('safehouse_not_restorable')
    if flag == 1:
        return b, False
    vs, ve = span
    t = t0[:vs] + b'1' + t0[ve:]
    # read-back: the flag is now 1, and nothing else in the section changed (every other place row is untouched)
    flag2, span2 = _estate_row(t)
    if flag2 != 1 or span2 != span:
        raise fl.FeatureError('verify_failed')
    d0, d1 = fl.payload(t0, SEC_ESTATE), fl.payload(t, SEC_ESTATE)
    rows0, rows1 = d0.get(K_ELIST), d1.get(K_ELIST)
    if not isinstance(rows0, list) or len(rows0) != len(rows1):
        raise fl.FeatureError('verify_failed')
    changed_rows = [i for i, (a, c) in enumerate(zip(rows0, rows1)) if a != c]
    if len(changed_rows) != 1:
        raise fl.FeatureError('verify_failed')
    r0, r1 = rows0[changed_rows[0]], rows1[changed_rows[0]]
    if r0.get(K_EKEY) != '0x%08x' % ESTATE or r0.get(K_EFLAG) != 0 or r1.get(K_EFLAG) != 1 \
            or r0.get(K_EOWNER) != r1.get(K_EOWNER):
        raise fl.FeatureError('verify_failed')
    d0.pop(K_ELIST), d1.pop(K_ELIST)
    if d0 != d1:
        raise fl.FeatureError('verify_failed')
    s.set_text(SEC_ESTATE, t)
    out = s.build()
    # round-trip: re-parse and compare every section byte for byte; only the estate section's text differs
    s0, s2 = fl.Save(b), fl.Save(out)
    if [e[0] for e in s2.ents] != [e[0] for e in s0.ents]:
        raise fl.FeatureError('verify_failed')
    ei = s0.index(SEC_ESTATE)
    for i, (x, y) in enumerate(zip(s0.secs, s2.secs)):
        if (y != t) if i == ei else (x != y):
            raise fl.FeatureError('verify_failed')
    if _estate_row(fl.Save(out).text(SEC_ESTATE))[0] != 1:   # the same edit again changes nothing
        raise fl.FeatureError('verify_failed')
    return out, True


def apply(b, choice):
    """-> (bytes, log). Restore Jason's Key Lento house (module docstring). Nothing is written and no error is raised
    when the house is already owned and the estate is already on (the same edit twice does nothing)."""
    if not isinstance(choice, dict) or set(choice) - {'experimental'}:
        raise fl.FeatureError('bad_request')
    if choice.get('experimental') is not True:
        raise fl.FeatureError('experimental_only')
    # refuse cleanly on a save that cannot hold this: no property_storage, or no estate row for the house (not a story save)
    if not _has_property_storage(b):
        raise fl.FeatureError('safehouse_not_restorable')
    try:
        has_row = _estate_row(fl.Save(b).text(SEC_ESTATE))[1] is not None
    except Exception:
        has_row = False
    if not has_row:
        raise fl.FeatureError('safehouse_not_restorable')

    log = []
    out = b
    # 1) own the property (idempotent): reuse the property-give machinery, with its verify / read-back / round-trip.
    if not _owns_property(out):
        import garage
        out, glog = garage.apply(out, {'properties': {'give': [PROPERTY], 'giveStory': [PROPERTY], 'ledger': False},
                                       'experimental': True})
        log += glog
    # 2) switch the estate on.
    out, changed = _switch_estate_on(out)
    if changed:
        log.append({'what': FEATURE, 'feature': FEATURE, 'step': 'estate', 'experimental': True,
                    'label': "Jason's Key Lento house: the estate switched on, so the game's real-estate systems treat "
                             'it as a home again.', 'property': fl.hexid(PROPERTY), 'from': 0, 'to': 1})
    if log:
        log.append({'what': FEATURE, 'feature': FEATURE, 'step': 'note', 'experimental': True,
                    'label': "Jason's Key Lento house restored as a safehouse (map icon, bed, wardrobe, shower, "
                             'real-estate systems). Experimental, not tested on a console yet. The burnt exterior is a '
                             'runtime visual a save edit cannot repair, so the outside may still look burnt without an '
                             'in-game mod that fixes it.'})
    return out, log
