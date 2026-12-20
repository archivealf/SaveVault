# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
# Character glitches, ported in 1.57.0 from expcodes' fork
# (https://github.com/expcodes/save-garage, engine/mmchar.py, GPL-3.0) with permission of the licence; credited in
# CREDITS.md. Changed for Save Garage: the edit must say experimental (EXPERIMENTAL below), and the write is read back.
"""Character glitches (expcodes' fork, EXPERIMENTAL, not tested on a PS5): put any look kit on Lucia or Jason, take kits off,
and swap the model the player loads in as.

LOOK KITS
  Each character's look records (PlayerAppearance 9653b39d / PlayerSavedOutfits, the character's entry, SavedOutfits,
  every record that is not a saved-outfit slot) list IncludedKits {KitName, StateName}: hair style, hair colour,
  tattoos, piercings, garments. 'add' puts a kit at StateName BASE into every one of those records (the game keeps
  the same kits in each of them, see storyhair.py); 'drop' takes kits with that KitName out of them. Nothing checks
  that the kit is the character's own: Jason's tattoos on Lucia, other characters' hair models (two hairstyles only
  when both are added in one edit, ONE HAIRSTYLE below). The game may drop or swap a kit it doesn't like on load
  (npcgarments.SWAPPED_LOOKS), or the look may glitch.
  A hair colour is the exception (1.58.0): one added takes the place of the hair colour a look has (barber._kind
  'colour'), as the barber does, rather than going in beside it. Two hair colours in every look made the Barber's
  hair colour fail the whole save until 1.58.0 (Discord #support: "save_barber_layout / two_colours (record
  3db5f65a)"), and which of two colours the game wears isn't known. The log's 'replaced' counts the colours taken out.
  ONE BEARD (1.58.0, olireed on Discord, PS5: after adding a beard to Jason it couldn't be changed in the game): a beard
  of Jason's (barber._kind 'beard') added takes the place of the beard a look has, the same way. Added beside it, both
  stayed in every look: the game's barber changes one beard kit and the other stays on (likely, not tested on a PS5),
  and the Barber here skipped such a look (two_beard) until 1.58.0, when a beard picked there leaves one.
  ONE HAIRSTYLE (1.61.0, glitchhair; GitHub #408, ashk-a11y, Xbox, 1.60.1: a hairstyle added from the search or as
  a typed hash never showed in the game, with Lucia's ponytail taken off every time): a hairstyle (barber._kind
  'style': the barber's, the story's, the game's and a Character looks hair kit) added takes the place of the
  hairstyle a look has, as a colour and a beard do; until 1.61.0 it went in beside it. And the rest of what a look's
  hair is written with, as Character looks (charlooks.py) writes it, since its Hair-only swap is what showed for her:
  * the outfit she wears (charlooks.WORN 9d26590d, the record the working look saves wear): its kits are a look
    record's here, so the old hairstyle comes out of it and the new one goes in, as before. A hairstyle with a
    render-cache entry (charlooks.ALL_CACHE: the hair of the looks Character looks offers) gets that entry in the
    entry's render cache and both outfit pointers on the record, and an entry of hair no longer worn comes out
    (charlooks.worn_hair, extras()' own code). A hairstyle with no entry (every one the search offers today: the
    game's, the barber's and the NPC styles) has none written, as for any look: one save on hand (saves/SARC0000 (4),
    Lucia, the NPC style 1e21faa6 "like Vicki's" in place of a Vicki look's bun) wears such a hairstyle there with an
    entry for it that the game wrote itself. A render cache that can't be changed safely is left as the game wrote
    it, and the log says why ('cacheSkipped', charlooks.CACHE_SKIP).
  * her barber hairstyle row in the inventory comes out (barber.cut_style, items.py's Remove write and its checks),
    unless it names the hairstyle added: the game keeps no row beside other hair, and the row's style is the ponytail
    that came back (charlooks.py THE BARBER'S HAIRSTYLE ROW). Jason's too, as a look with hair of its own takes his.
    The log says 'styleRow' 'out' and which item, or 'kept' and why.
  Dropping a hairstyle writes the cache again (an entry of hair no longer worn comes out); the row stays. Not tested
  on a console yet: the fix of an Xbox report, not tried on a PS5 or an Xbox.
  Saved-outfit slots (storyhair.OUTFIT_SLOTS) are never read or written.

MODEL SWAP
  PlayerPed section e528fe31 holds the ped model the save was made as ($0x4e97df33, joaat 'player_lucia' or
  'player_jason', written unsigned as the game writes it). 'model' replaces that one number, nothing else
  (ScriptInitialSpawn's LastPlayerCharacter and every other table stay as they are). Whether the game spawns that
  model, ignores it or refuses the save is untested. The community "play as" Mandy and Vicki saves players report
  working (10 Dec 2026, dev_scratch/research/npcreskin/02-mandy-saves.md) do NOT do this: their PlayerPed stays
  player_lucia or player_jason. They change Lucia's looks, the outfit she wears and its render cache, which is what
  Character looks (charlooks.py) writes for its Mandy and Vicki looks; read() says so on the models those saves show
  ('working': the Character looks id).

EXPERIMENTAL
  No save the game wrote has these shapes, so the edit must carry 'experimental': True (the Wardrobe's Experimental
  options switch); without it any kit or model change is FeatureError('wardrobe_experimental_off'). An edit that changes
  nothing is passed over either way.

EDIT {'experimental': True, 'lucia': {'add': [hex], 'drop': [hex]}, 'jason': {...}, 'model': hex}
REFUSED (FeatureError): bad_request (not an object, a bad hash, a bad character part), not_offered (an unknown key),
  wardrobe_experimental_off, glitch_no_looks (the character has no look entry or no look record), verify_failed.
"""
import functools
import json
import re

import featurelib as fl
import money
import player as P
import storyhair as H

FEATURE = 'mmchar'
LOOKS, K_OUTFITS, K_SAVED, K_KITS = P.LOOKS, P.K_OUTFITS, P.K_SAVED, P.K_KITS
BASE = P.KIT_BASE
PED, K_MODEL = 0xe528fe31, '$0x4e97df33'
WHO = ('lucia', 'jason')
HEX = re.compile(r'(?:0x)?([0-9a-fA-F]{8})')
KIT_TXT = '{"$0x65121749":{"$data":"0x%08x"},"$0x3eaddcd7":{"$data":"0x%08x"}}'
REPLACES = ('colour', 'beard', 'style')           # kinds a kit added replaces in a look rather than going in beside (barber._kind)
MAX_KITS = 4000                                    # one edit's adds or drops per character: more than every kit offered
MODELS = (('player_lucia', 'Lucia'), ('player_jason', 'Jason'), ('player_story000_00', 'player_story000_00 (guess)'),
          ('player_story000_01', 'player_story000_01 (guess)'), ('cs_andy', 'Andy'), ('cs_valentina', 'Valentina'),
          ('cs_vicki', 'Vicki'), ('cs_bret_vogel', 'Bret Vogel'))


# The models a working community save shows without a model swap: the Character looks look that writes that save's
# records instead (charlooks CW). Display only.
WORKING = {'cs_vicki': 'vicki', 'cs_mandy': 'mandy', 'cs_valentina': 'valentina'}


def _hex(x):
    m = HEX.fullmatch(str(x or '').strip()) if isinstance(x, str) else None
    if not m or not int(m.group(1), 16):
        raise fl.FeatureError('bad_request', 'not a hash: %r' % (x,))
    return int(m.group(1), 16)


def name(h):
    """A kit's readable name for the page and the log, or None: display only."""
    try:
        import items
        e = items.ITEMS.get(h)
    except Exception:
        e = None
    n = H.name(h)
    if not n:
        try:
            import gamenames
            n = gamenames.text(h)
        except Exception:
            n = None
    if not n and e:
        n = e.get('t') or e.get('n')
    if not n:
        try:
            import gamewardrobeitems
            v = gamewardrobeitems.NOT_OFFERED.get('%08x' % h)
            n = v[0] if v and v[0] and v[0] != 'None' else None
        except Exception:
            n = None
    if not n:
        try:
            import garmentnames
            n = garmentnames.label(h)
        except Exception:
            n = None
    return n


def _entry(t, who):
    s, _ = fl.walk(t, fl.CODE, fl.key(LOOKS), K_OUTFITS)
    for a, _ in fl.elements(t, s):
        if t[a] != ord('{'):
            continue
        m = {k: (vs, ve) for k, vs, ve in fl.members(t, a)}
        if '$key' in m and t[slice(*m['$key'])] == b'"0x%08x"' % P.OUTFIT_KEY[who]:
            return m
    raise fl.FeatureError('glitch_no_looks', who)


def _records(t, who):
    """[(record slot, kits array start, kits array end, [KitName ints], [kit texts])] of the character's looks."""
    m = _entry(t, who)
    if K_SAVED not in m:
        raise fl.FeatureError('glitch_no_looks', who)
    out = []
    for ra, _ in fl.elements(t, m[K_SAVED][0]):
        if t[ra] != ord('{'):
            continue
        rm = {k: (vs, ve) for k, vs, ve in fl.members(t, ra)}
        key = re.fullmatch(rb'"0x([0-9a-f]{8})"', t[slice(*rm.get('$key', (0, 0)))])
        if not key or K_KITS not in rm or t[rm[K_KITS][0]] != ord('['):
            continue
        slot = int(key.group(1), 16)
        if slot in H.OUTFIT_SLOTS:
            continue
        a, z = rm[K_KITS]
        texts, names = [], []
        for ka, kz in fl.elements(t, a):
            texts.append(bytes(t[ka:kz]))
            n = H.KIT_NAME.search(t, ka, kz)
            names.append(int(n.group(1), 16) if n else None)
        out.append((slot, a, z, names, texts))
    return out


def _model(t):
    s, _ = fl.walk(t, fl.CODE, fl.key(PED))
    vs, ve = fl.member(t, s, K_MODEL)
    return vs, ve, int(t[vs:ve])


def _model_name(h):
    return next((lbl for n, lbl in MODELS if fl.joaat(n) == h), None)


def read(b):
    """{'characters': {who: {'records': n, 'kits': [{id, name}]} | {'error'}}, 'models': [{id, name, model}],
    'model': hex | None, 'modelName': str | None}. The kits are those of the character's base look."""
    sv = fl.Save(b)
    t = sv.text(LOOKS)
    out = {'feature': FEATURE, 'risk': 'experimental', 'characters': {},
           'models': [{'id': '%08x' % fl.joaat(n), 'name': lbl, 'model': n, 'working': WORKING.get(n)}
                      for n, lbl in MODELS]}
    for who in WHO:
        try:
            recs = _records(t, who)
        except (fl.FeatureError, ValueError, IndexError, KeyError) as e:
            out['characters'][who] = {'error': str(e) or 'layout'}
            continue
        base = next((r for r in recs if r[0] == H.BASE_RECORD), recs[0] if recs else None)
        kits = [{'id': '%08x' % h, 'name': name(h)} for h in (base[3] if base else []) if h is not None]
        out['characters'][who] = {'records': len(recs), 'kits': kits}
    try:
        _, _, mv = _model(sv.text(PED))
        out['model'] = '%08x' % (mv & 0xffffffff)
        out['modelName'] = _model_name(mv & 0xffffffff)
    except (fl.FeatureError, ValueError, IndexError, KeyError):
        out['model'] = out['modelName'] = None
    return out


@functools.lru_cache(maxsize=1)
def _catalogue():
    import items
    import hairdata
    seen, out = set(), []
    for h, e in items.ITEMS.items():
        if e.get('k') not in ('tattoo', 'hair', 'piercing', 'clothing') or e.get('l') == 3:
            continue
        hid = '%08x' % h
        seen.add(hid)
        out.append({'id': hid, 'n': name(h) or e.get('n') or hid, 'k': e['k'], 'c': e.get('c', '')})
    for h in hairdata.STYLES:
        hid = '%08x' % h
        if hid in seen:
            continue
        seen.add(hid)
        out.append({'id': hid, 'n': hairdata.NAMES.get(hid) or hid, 'k': 'hair', 'c': 'game'})
    # the game's hair colours, and the cosmetics the item database gives to no character (an extra barber and tattoo
    # set the story doesn't sell: rainbow buzz cuts, ombre faux hawks, ~600 tattoos), c 'npc'
    for h in hairdata.COLOURS:
        hid = '%08x' % h
        if hid in seen or not hairdata.NAMES.get(hid):
            continue
        seen.add(hid)
        out.append({'id': hid, 'n': hairdata.NAMES[hid], 'k': 'colour', 'c': 'game'})
    try:
        import gamewardrobeitems
        extra = gamewardrobeitems.NOT_OFFERED
    except Exception:
        extra = {}
    hairw = re.compile(r'Buzz Cut|Faux Hawk|Hawk|Cornrow|Buns?|Ponytail|Braid|Quiff|Mullet|Skullet|Slick|Pixie|Lob|Bob|Fade|Afro|Locs|Twist|Undercut|Spiky|Bangs|Crop|Tuck|Pompadour|Mohawk|Dread|Curl|Updo|Pigtail|Top Knot|Fringe|Headband|Clip|Shag|Flat Top|Side Part|Straight|Wavy', re.I)
    colw = re.compile(r'Blonde|Brown|Platinum|Copper|Auburn|Lilac|Taupe|Chestnut|Ombr|Balayage|Highlights|Pastel|Burgundy|Jet Black|Off Black|Denim Blue|Strawberry|Variegated', re.I)
    count = {}
    for hid, v in sorted(extra.items(), key=lambda kv: str(kv[1][0])):
        nm = v[0]
        if v[1] != 'cosmetic' or not nm or nm == 'None':
            continue
        if hid in seen:
            out = [x for x in out if x['id'] != hid]     # a hairdata style or colour: the game's own name instead
        h = int(hid, 16)
        k = 'hair' if h in hairdata.STYLES or hairw.search(nm) else 'colour' if h in hairdata.COLOURS or colw.search(nm) else 'tattoo'
        nm = nm.replace('�', 'e')
        count[(k, nm)] = count.get((k, nm), 0) + 1
        seen.add(hid)
        out.append({'id': hid, 'n': nm if count[(k, nm)] == 1 else '%s (%d)' % (nm, count[(k, nm)]), 'k': k, 'c': 'npc'})
    out.sort(key=lambda x: (x['k'], x['n'].lower()))
    return tuple(out)


def catalogue():
    """Every kit the page offers: catalogue tattoos, hair, piercings and garments of both characters, the game's hair
    styles and colours (hairdata), and the cosmetics no character is given (c 'npc'). [{id, n name, k kind, c whose}]."""
    return [dict(x) for x in _catalogue()]


def _kind(who, h):
    """What a kit is to the Barber ('style', 'colour', ...), or None (barber.py, imported when first needed)."""
    import barber
    return barber._kind(who, h)


def _norm(edit):
    """(plan {who: (add list, drop set)}, model or None) of an edit; refuses a malformed one, and any change without
    'experimental': True."""
    if not isinstance(edit, dict):
        raise fl.FeatureError('bad_request')
    plan, model = {}, None
    for k, v in edit.items():
        if k == 'experimental':
            if not isinstance(v, bool):
                raise fl.FeatureError('bad_request', 'experimental must be true or false')
        elif k == 'model':
            model = _hex(v) if v else None
        elif k in WHO:
            if not isinstance(v, dict) or set(v) - {'add', 'drop'}:
                raise fl.FeatureError('bad_request', k)
            lists = [v.get('add') or [], v.get('drop') or []]
            if not all(isinstance(x, list) and len(x) <= MAX_KITS for x in lists):
                raise fl.FeatureError('bad_request', k)
            add, drop = [_hex(x) for x in lists[0]], [_hex(x) for x in lists[1]]
            if add or drop:
                plan[k] = (add, set(drop))
        else:
            raise fl.FeatureError('not_offered', k)
    if (plan or model is not None) and edit.get('experimental') is not True:
        raise fl.FeatureError('wardrobe_experimental_off', 'character glitches are experimental')
    return plan, model


def apply(b, edit):
    """edit (see EDIT) applied to the save -> (new bytes, log). Only the look records' IncludedKits of the characters
    named, with a hairstyle the outfit she wears and the character's barber hairstyle row (ONE HAIRSTYLE), and with
    'model' the one PlayerPed number change; an edit that changes nothing returns b itself."""
    plan, model = _norm(edit)
    sv = fl.Save(b)
    log, want, inv0, inv = [], {}, None, None
    if plan:
        t0 = t = bytes(sv.text(LOOKS))
        for who, (add, drop) in plan.items():
            recs = _records(t, who)
            if not recs:
                raise fl.FeatureError('glitch_no_looks', who)
            added = dropped = replaced = 0
            # a hair colour added replaces the one there; (1.58.0) so does a beard of Jason's (ONE BEARD above) and
            # (1.61.0) a hairstyle (ONE HAIRSTYLE above)
            swap = {k: {h for h in add if _kind(who, h) == k} for k in REPLACES}
            hair = swap.get('style', set()) | {h for h in drop if _kind(who, h) == 'style'}
            for slot, a, z, names, texts in sorted(recs, key=lambda r: -r[1]):     # from the end: offsets stay right
                out = {n for n in names if n is not None and any(swap[k] and n not in swap[k] and _kind(who, n) == k
                                                                 for k in REPLACES)}
                keep = [x for n, x in zip(names, texts) if n not in drop and n not in out]
                have = {n for n in names if n is not None and n not in drop}
                new = [(KIT_TXT % (h, BASE)).encode() for h in dict.fromkeys(add) if h not in have]
                if len(keep) == len(texts) and not new:
                    continue                                   # this record has it already: its bytes stay
                dropped += len(texts) - len(keep)
                replaced += sum(1 for n in names if n in out)
                added += len(new)
                arr = b'[' + b','.join(keep + new) + b']'
                json.loads(arr)
                t = t[:a] + arr + t[z:]
            want[who] = (set(add) - drop, drop - set(add))
            entry = {'what': FEATURE, 'feature': FEATURE, 'character': who,
                     'label': 'Character glitch (%s)' % P.NAME[who],
                     'from': '%d kits taken off' % dropped if dropped else '-',
                     'to': '; '.join(name(h) or '%08x' % h for h in add) or '-', 'records': len(recs),
                     'added': added, 'dropped': dropped, 'replaced': replaced, 'experimental': True}
            if hair:                                       # ONE HAIRSTYLE: the outfit she wears and the barber row
                t, inv0, inv = _hair_extras(sv, t, who, hair, swap.get('style', set()), entry, inv0, inv)
            if added or dropped or 'cache' in entry or 'pointers' in entry or entry.get('styleRow') == 'out':
                log.append(entry)
        if t != t0:
            sv.set_text(LOOKS, t)
        if inv is not None and inv != inv0:
            sv.set_text(money.SEC_INV, inv)
    if model is not None:
        pt = bytes(sv.text(PED))
        vs, ve, old = _model(pt)
        if old & 0xffffffff != model:
            sv.set_text(PED, pt[:vs] + b'%d' % model + pt[ve:])
            log.append({'what': FEATURE, 'feature': FEATURE, 'label': 'Player model swap',
                        'from': _model_name(old & 0xffffffff) or '%08x' % (old & 0xffffffff),
                        'to': _model_name(model) or '%08x' % model, 'experimental': True})
        else:
            model = None
    if not log:
        return b, log
    out = sv.build()
    _verify(b, out, want, model, inv is not None and inv != inv0)
    return out, log


def _looks():
    """charlooks.py (imported when first needed: its look data is large)."""
    import charlooks
    return charlooks


def _hair_extras(sv, t, who, hair, styles, entry, inv0, inv):
    """ONE HAIRSTYLE: the render cache and the outfit pointers of the outfit she wears as charlooks.worn_hair gives
    them, and with a hairstyle added (styles) her barber hairstyle row out (barber.cut_style), unless it names one of
    them. -> (look text, inventory as read, inventory now); what changed goes into the log entry."""
    L = _looks()
    try:
        more, info = L.worn_hair(t, who, {'%08x' % h for h in hair})
    except fl.FeatureError:                            # an entry charlooks can't read: the look records are still written
        more, info = [], {'cacheSkipped': 'layout'}
    for x, y, nb in sorted(more, key=lambda c: -c[0]):
        t = t[:x] + nb + t[y:]
    if more and L.worn_hair(t, who, {'%08x' % h for h in hair})[0]:
        raise fl.FeatureError('verify_failed', 'worn')  # the same write again changes nothing
    if 'cache' in info:
        entry['cache'] = True
    if info.get('ptr'):
        entry['pointers'] = sorted(info['ptr'])
    if info.get('cacheSkipped'):
        entry['cacheSkipped'] = info['cacheSkipped']
        _note(entry, '%s: the hairstyle was written without its render-cache entry, because %s. The game may not draw '
                     'it until it adds it itself.' % (entry['label'], L.CACHE_SKIP[info['cacheSkipped']]))
    if not styles:
        return t, inv0, inv
    import barber as BB
    if inv is None:
        try:
            inv0 = inv = bytes(sv.text(money.SEC_INV))
        except Exception:                              # no inventory to read: the looks are still written
            entry['styleRow'] = 'kept'
            _note(entry, BB.ROW_KEPT % (entry['label'], P.NAME[who], BB.ROW_WHY['layout']))
            return t, inv0, inv
    keep = {'%08x' % h for h in styles}
    new, kept, why = BB.cut_style(inv, who, keep)
    if kept is not None:
        if BB.cut_style(new, who, keep)[1] is not None:  # the same edit again changes nothing
            raise fl.FeatureError('verify_failed', 'hairstyle row')
        inv = new
        entry['styleRow'], entry['styleItem'] = 'out', kept['item']
        if kept.get('several'):
            entry['styleItems'] = kept['items']
            _note(entry, BB.several_note(entry['label'], who, kept))
    elif why in BB.ROW_WHY:
        entry['styleRow'] = 'kept'
        _note(entry, BB.ROW_KEPT % (entry['label'], P.NAME[who], BB.ROW_WHY[why]))
    return t, inv0, inv


def _note(entry, text):
    entry['note'] = (entry['note'] + ' ' + text) if entry.get('note') else text


def _verify(b, out, want, model, inv=False):
    """The new save read back: the same sections, every one but the look section, the PlayerPed section and (with a
    hairstyle row taken out, inv) the inventory byte for byte, each changed character's look records holding every kit
    added and none taken off, the model as asked. verify_failed otherwise."""
    try:
        s1, s2 = fl.Save(b), fl.Save(out)
        if len(s2.secs) != len(s1.secs):
            raise ValueError('sections')
        edited = {s1.index(LOOKS)} if want else set()
        if model is not None:
            edited.add(s1.index(PED))
        if inv:
            edited.add(s1.index(money.SEC_INV))
        if any(x != y for i, (x, y) in enumerate(zip(s1.secs, s2.secs)) if i not in edited):
            raise ValueError('other sections')
        if want:
            t = s2.text(LOOKS)
            for who, (add, drop) in want.items():
                for _, _, _, names, _ in _records(t, who):
                    if not add <= set(names) or drop & set(names):
                        raise ValueError(who)
        if model is not None and _model(s2.text(PED))[2] != model:
            raise ValueError('model')
    except (fl.FeatureError, ValueError, IndexError, KeyError) as e:
        raise fl.FeatureError('verify_failed', str(e)) from e
