# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Add a character (Kerosene) (Save Garage 1.65.0, kerosene-165, EXPERIMENTAL, not tested on a PS5 yet). A panel in
Character looks (charlooks.py), in the NPC swap UI behind Experimental options. The community built this; it is
replicated here in our own code. A player pastes ONE ped-appearance JSON dump (the format a PS5 mod menu / SixNG
character dump saves, the same shape as the Vice Outfit JSON files) and it appears in the Character looks list as a
look they can apply this editing session, like any other look. Nothing is written to the generated catalogue or to
disk; the added look lives in the app session only (engine/app.py, cleared when a new save is opened).

THE PASTED TEXT (two formats; both reduce to a model and a list of (kit, state) pairs)
  FORMAT A, the Kerosene "Saved NPCs" line (the primary one, what the panel shows), one look per line:
      npc.<N>=<MODEL>|look:<K>,=<KIT>:<CATEGORY>,=<KIT>:<CATEGORY>,...
    for example (Vicki): npc.1=cs_vicki|look:2,=25f7f467:e42fa6f7,=d0145b07:d7c6badd,...
    The text before the first "|" is "npc.N=MODEL": the model is the text after "=" (a model NAME like cs_vicki, or a
    0x hash). After the "|" comes "look:K," and then the pairs. Each pair is "<KIT>:<CATEGORY>": the 2nd field is the
    kit's component CATEGORY (eyes / heads / teeth / piercings / a body-slider layer ...), NOT the StateName. The line
    carries no StateName, so each kit is taken at BASE (0x44e21c90): the restore_point triple
    =KIT:CATEGORY:44e21c90{KIT}:... makes BASE explicit, and the same ped's JSON "var" is BASE too. This is the one place
    FORMAT A differs from FORMAT B: the JSON "var" is a real StateName (often but not always BASE), kept as is; the
    line's 2nd field is a category and is dropped for BASE. A paste may hold several npc.N lines; each is one look.
  FORMAT B, a SixNG / Vice Outfit JSON dump:
    {"model_hash64": "0x..64-bit..", "items": [{"item": "0x<kit>", "var": "0x<state>"}, ...], "hair_color_primary",
     "hair_color_secondary", "name", ...}. Only "items" (the (kit, state) pairs) and the two hair_color_* keys are
    used; the body floats (body_fat, ...) have no kit of their own (the Body sliders hold the game's controls).
  Detection: text that starts with "{" is JSON (B); text with "npc." and "|" is the line (A). A line's model is a name
  (no MurmurHash needed); a JSON's model_hash64 is the 64-bit key (resolve_model names it when we know the model).

HOW IT IS CLASSIFIED (use OUR trusted role data, never the dump's own labels)
  Each kit is placed by role, the same way charlooks.group_of places a preset's kits, with charlookshash.known() as a
  fall-back for the catalogue and garments:
    head/eyes/eyecaps/teeth/brows/lashes/overlay/complexion/decal -> face
    hair/haircolour                                                -> hair
    hands/feet/build/shape/tattoo/skinset                          -> body
    a piece of clothing (piece)                                    -> outfit: COUNTED but NOT written (a look's clothes
                                                                      are a confirmed working save's part only)
  A skin overlay or make-up decal (role 'overlay'/'decal') is COUNTED but NOT written and reported ('skin'): the look
  records keep it beside the player's own, so the preset write path would append it (and a reapply would append it
  again, breaking a byte-exact round-trip); the player keeps their own make-up, and it is left for Custom hash.
  A kit whose group OUR data cannot determine is DROPPED and reported ('unknown'): a role is never guessed and a hash
  is never fabricated. It would be written without the game's drawing data, so it is left for Custom hash if wanted.
  The clothing a dump carries is never applied: only the face, hair and body are written (clothes are a confirmed
  working save's part only), so a garment the player expects (dari.anis's "Delights tank top") will not load from here.

WHAT IT BUILDS
  A charlooks preset dict {id 'import_<short>', who, name, model, src 'import', imported True, kind, gen True (so the
  page marks it never console-tested), face/hair/body groups, worn (charlooks.worn_candidates), faceOnly
  (charlooks.face_only)}, applied through the ordinary charlooks 'preset' path. Like every generated look it is not
  confirmed on a console: its skin may not match (skin_unsure), and a kit without a render-cache entry stays in the
  look records only. The write is the ordinary charlooks path; nothing else in the save changes.

SAFETY
  The pasted text is untrusted. Parse defensively: the input is length-capped (MAX_TEXT), the line count and item
  count are capped (MAX_LINES, MAX_ITEMS), the model must be a hash or model-name shape, and each kit and state must be
  exactly 8 hex digits (0 and any malformed / junk token dropped, never fixed or guessed). Text that is neither a JSON
  dump nor a Kerosene line, or that yields no usable look, is refused (FeatureError 'bad_request'). Nothing is executed,
  no hash is invented. Applying a built look writes save bytes like any generated (experimental) look, so it wants a
  PS5 A/B.

REFUSED (FeatureError): bad_request (bad who, unparseable text, no usable look), no_kits (nothing landed in
  face/hair/body), too_many (the session store is full)."""
import hashlib
import json
import re

import charlooks as L
import featurelib as fl

MAX = 16                                                   # custom looks kept in one session
MAX_ITEMS = 200                                            # items read from one look
MAX_LINES = 32                                             # npc.N lines read from one paste
MAX_TEXT = 4 * 1024 * 1024                                 # the pasted text, bytes
MAX_NAME = 80
HEX8 = re.compile(r'[0-9a-f]{8}')
MODEL_HASH = re.compile(r'0x[0-9a-fA-F]{1,16}')
MODEL_NAME = re.compile(r'[a-z][a-z0-9_]{2,63}')
# role -> group, the same split charlooks.GROUP uses, with 'piece' -> outfit (counted, not written)
ROLE_GROUP = {'head': 'face', 'eyes': 'face', 'eyecaps': 'face', 'teeth': 'face', 'brows': 'face', 'lashes': 'face',
              'overlay': 'face', 'complexion': 'face', 'decal': 'face',
              'hair': 'hair', 'haircolour': 'hair',
              'hands': 'body', 'feet': 'body', 'build': 'body', 'shape': 'body', 'tattoo': 'body', 'skinset': 'body',
              'piece': 'outfit'}
# A skin overlay or make-up decal (role 'overlay'/'decal') is a kit the look records "keep beside" the player's own,
# not one written in place of a kit: the normal preset write path appends it and a reapply would append it again, so it
# is NOT written here (it would also not round-trip byte for byte). It is counted and reported ('skin'), left for
# Custom hash if wanted; the player keeps their own make-up. Every other face kit (head, eyes, brows, lashes, the skin
# tone / complexion) and every body kit (including tattoos) is written as usual.
SKIN_NOT_WRITTEN = frozenset({'overlay', 'decal'})


def _hex8(v):
    t = str(v or '').strip().lower()
    if t.startswith('0x'):
        t = t[2:]
    return t if HEX8.fullmatch(t) else None


def _kit(v):
    h = _hex8(v)
    return h if h and h != '00000000' else None


def _clean_name(name, default='Imported character'):
    if isinstance(name, str):
        n = ''.join(c for c in name if c.isprintable()).strip()[:MAX_NAME]
        if n:
            return n
    return default


def _model(v):
    """A model as it should be stored, or None: a 0x 64-bit hash (non-zero) or a lower-case model name (cs_*/s_*/...)."""
    t = str(v or '').strip()
    if MODEL_HASH.fullmatch(t):
        return t if int(t, 16) else None
    lo = t.lower()
    return lo if MODEL_NAME.fullmatch(lo) else None


def _parse_json(text):
    """One entry from a SixNG / Vice Outfit JSON dump, or None when it is not such an object."""
    try:
        doc = json.loads(text or '{}')
    except ValueError:
        return None
    except RecursionError:                                 # deeply nested JSON: not a ValueError, treat as not-a-dump
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get('items'), list):
        return None
    items, seen = [], set()
    for it in doc['items']:
        if len(items) >= MAX_ITEMS:
            break
        if not isinstance(it, dict):
            continue
        kit = _kit(it.get('item') or it.get('kit'))
        if not kit or kit in seen:
            continue
        seen.add(kit)
        items.append([kit, _hex8(it.get('var') or it.get('state')) or L.BASE])
    for key in ('hair_color_primary', 'hair_color_secondary', 'hair_colour_primary', 'hair_colour_secondary'):
        kit = _kit(doc.get(key))
        if kit and kit not in seen:
            seen.add(kit)
            items.append([kit, L.BASE])
    if not items:
        return None
    return {'name': _clean_name(doc.get('name'), ''), 'model': str(doc.get('model_hash64') or doc.get('model') or '')[:64],
            'look': None, 'items': items}


def _parse_lines(text):
    """Entries from one or more Kerosene "Saved NPCs" lines (npc.N=MODEL|look:K,=KIT:STATE,...). Each line is one look;
    a token that is not KIT:STATE (both 8 hex) is dropped, never fixed."""
    out = []
    for line in text.splitlines():
        if len(out) >= MAX_LINES:
            break
        line = line.strip()
        if 'npc.' not in line or '|' not in line:
            continue
        left, _, right = line.partition('|')               # left: "npc.N=MODEL"; right: "look:K,=KIT:STATE,..."
        model = _model(left.split('=', 1)[1]) if '=' in left else None
        if not model:
            continue
        mk = re.search(r'look\s*:\s*(\d+)', right)
        look = int(mk.group(1)) if mk and len(mk.group(1)) <= 6 else None
        _, _, rest = right.partition(',')                   # drop the leading "look:K," ; the pairs follow
        items, seen = [], set()
        for tok in rest.split(','):
            if len(items) >= MAX_ITEMS:
                break
            tok = tok.strip().lstrip('=').strip()
            kit, _, cat = tok.partition(':')
            kit, cat = kit.strip().lower(), cat.strip().lower()
            # the line's 2nd field is the kit's component CATEGORY (eyes/heads/piercings/a body-slider layer...), NOT a
            # StateName: the line carries no StateName, so each kit is taken at BASE (the restore_point triple
            # =KIT:CATEGORY:44e21c90{KIT}:... makes BASE explicit, and the JSON "var" of the same ped is BASE too). The
            # category itself is not stored; OUR role data classifies the kit (group_of).
            if _kit(kit) and HEX8.fullmatch(cat) and kit not in seen:
                seen.add(kit)
                items.append([kit, L.BASE])
        if items:
            out.append({'name': '', 'model': model, 'look': look, 'items': items})
    return out


def parse(text):
    """A list of entries ({'name', 'model', 'look', 'items': [[kit, state]]}) from a pasted text: a SixNG / Vice Outfit
    JSON dump (one entry) or one or more Kerosene "Saved NPCs" lines (one entry each). Refuses (bad_request) text that
    is neither, or that yields no usable look."""
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise fl.FeatureError('bad_request')
    t = text.strip()
    entries = _parse_lines(t) if (t[:1] != '{' and 'npc.' in t and '|' in t) else ([_parse_json(t)] if t[:1] == '{' else [])
    entries = [e for e in entries if e]
    if not entries:
        raise fl.FeatureError('bad_request')
    return entries


def _role(who, kit):
    """OUR role for a kit: the player's own and the presets' / game's tables first (charlooks), then the catalogue and
    the garments charlookshash.known resolves. None when our data doesn't know it."""
    r = L._role(who, kit)
    if r:
        return r
    try:
        import charlookshash as AH
        k = AH.known(who, kit)
    except Exception:
        k = None
    if k:
        for part in k.get('parts') or []:
            if part in ROLE_GROUP:
                return part
        if k.get('what') in ROLE_GROUP:
            return k['what']
    return None


def group_of(who, kit):
    """'face' | 'hair' | 'body' | 'outfit' | None, by OUR role for one kit: charlooks.group_of first (the player's own
    and the presets' kits, the game's hair and facial-hair tables), then charlookshash.known for the catalogue and the
    garments the research knows."""
    if who not in L.WHO:
        raise fl.FeatureError('bad_request')
    kit = (kit or '').strip().lower()
    if not HEX8.fullmatch(kit):
        return None
    g = L.group_of(who, kit)
    if g:
        return g
    r = _role(who, kit)
    return ROLE_GROUP.get(r)


def classify(who, items):
    """({group: [[kit, state]]} for face/hair/body, unknown kits, outfit (clothing) kits, skin kits) for a list of
    [[kit, state]]. Clothing (outfit) and skin overlay/decal kits are counted but never written; unknown-group kits are
    dropped and reported."""
    if who not in L.WHO:
        raise fl.FeatureError('bad_request')
    groups = {g: [] for g in L.GROUPS}
    unknown, outfit, skin = [], [], []
    for kit, state in items:
        if _role(who, kit) in SKIN_NOT_WRITTEN:
            skin.append([kit, state])
            continue
        g = group_of(who, kit)
        if g == 'outfit':
            outfit.append([kit, state])
        elif g:
            groups[g].append([kit, state])
        else:
            unknown.append(kit)
    return groups, unknown, outfit, skin


def _default_name(entry):
    m = entry.get('model') or ''
    if m.startswith('0x'):                                  # a raw 64-bit model key is no name to show
        return 'Imported character'
    if entry.get('look') is not None:
        return '%s look %d' % (m, entry['look'])
    return m or 'Imported character'


def build_entry(who, entry, name=None):
    """(preset, dropped) for one parsed entry ({'model', 'look', 'items', 'name'}): a charlooks look dict ready for the
    'preset' path, and the kits left out ([{'kit', 'reason'}]: 'unknown' role, 'outfit' clothing, or 'skin' make-up).
    Refused: bad_request (who), no_kits (nothing landed in face/hair/body)."""
    if who not in L.WHO:
        raise fl.FeatureError('bad_request')
    groups, unknown, outfit, skin = classify(who, entry['items'])
    if not any(groups[g] for g in L.GROUPS):
        raise fl.FeatureError('no_kits')
    dropped = ([{'kit': k, 'reason': 'unknown'} for k in unknown]
               + [{'kit': k, 'reason': 'outfit'} for k, _ in outfit]
               + [{'kit': k, 'reason': 'skin'} for k, _ in skin])
    disp = _clean_name(name, '') if isinstance(name, str) and name.strip() else (entry.get('name') or _default_name(entry))
    canon = '%s|%s|%s' % (who, entry.get('model'), ','.join('%s:%s' % (k, s) for g in L.GROUPS for k, s in groups[g]))
    pid = 'import_' + hashlib.sha1(canon.encode()).hexdigest()[:10]
    p = {'id': pid, 'who': who, 'name': disp, 'model': entry.get('model') or '', 'about': '',
         'src': 'import', 'imported': True, 'gen': True, 'outfits': 0,
         'kind': 'cast' if groups['body'] else 'people',
         'face': groups['face'], 'hair': groups['hair'], 'body': groups['body'], 'outfit': []}
    # the way charlooks._presets finishes a generated look: the drawn pieces with a render-cache entry go into the
    # worn record (worn_of filters worn_candidates to those the repo has a cache entry for), and faceOnly says a swap
    # with no body of its own changes the head, face and hair only.
    p['worn'] = L.worn_of(p)
    p['faceOnly'] = L.face_only(p)
    return p, dropped


def build(who, text, name=None):
    """(preset, dropped) for the FIRST look in a pasted text (a single JSON dump, or the first Kerosene line). For the
    whole paste, several looks at once, use add()."""
    return build_entry(who, parse(text)[0], name)


def store_key(who, pid):
    return '%s:%s' % (who, pid)


def add(store, who, text, name=None):
    """Build every look in a pasted text (one JSON dump, or each Kerosene npc.N line) and put them in a session store
    ({'who:id': preset}), enforcing the session cap (MAX) across the whole paste. Returns [{'key', 'preset',
    'dropped'}]. A paste where no line parses is bad_request; a paste where every parsed look places no kit is no_kits.
    Refused: bad_request, no_kits, too_many (the paste would overflow the store)."""
    if who not in L.WHO:
        raise fl.FeatureError('bad_request')
    entries = parse(text)
    built, err = [], None
    for e in entries:
        try:
            p, dropped = build_entry(who, e, name if len(entries) == 1 else None)
        except fl.FeatureError as ex:
            err = ex
            continue
        built.append((p, dropped))
    if not built:
        raise err or fl.FeatureError('no_kits')
    keys = {store_key(who, p['id']) for p, _ in built}
    if len(set(store) | keys) > MAX:
        raise fl.FeatureError('too_many', str(MAX))
    out = []
    for p, dropped in built:
        key = store_key(who, p['id'])
        store[key] = p
        out.append({'key': key, 'preset': p, 'dropped': dropped})
    return out


def _hex64(v):
    t = str(v or '').strip().lower()
    if t.startswith('0x'):
        t = t[2:]
    return int(t, 16) if re.fullmatch(r'[0-9a-f]{1,16}', t) else None


def _fmix64(k):
    k ^= k >> 33
    k = (k * 0xff51afd7ed558ccd) & 0xffffffffffffffff
    k ^= k >> 33
    k = (k * 0xc4ceb9fe1a85ec53) & 0xffffffffffffffff
    k ^= k >> 33
    return k


def murmur3_64(name):
    """The menu's 64-bit model key: the first half of MurmurHash3_x64_128 of the model name (UTF-8, seed 0). Verified
    against cs_vicki 63073d1ee4a0783a and cs_mandy 95460bfdb3907738."""
    data = name.encode('utf-8') if isinstance(name, str) else bytes(name)
    h1 = h2 = 0
    c1, c2 = 0x87c37b91114253d5, 0x4cf5ad432745937f
    M = 0xffffffffffffffff
    nblocks = len(data) // 16
    for i in range(nblocks):
        k1 = int.from_bytes(data[i * 16:i * 16 + 8], 'little')
        k2 = int.from_bytes(data[i * 16 + 8:i * 16 + 16], 'little')
        k1 = (k1 * c1) & M
        k1 = ((k1 << 31) | (k1 >> 33)) & M
        k1 = (k1 * c2) & M
        h1 ^= k1
        h1 = ((h1 << 27) | (h1 >> 37)) & M
        h1 = ((h1 + h2) * 5 + 0x52dce729) & M
        k2 = (k2 * c2) & M
        k2 = ((k2 << 33) | (k2 >> 31)) & M
        k2 = (k2 * c1) & M
        h2 ^= k2
        h2 = ((h2 << 31) | (h2 >> 33)) & M
        h2 = ((h2 + h1) * 5 + 0x38495ab5) & M
    tail = data[nblocks * 16:]
    k1 = k2 = 0
    for j, ch in enumerate(tail):
        if j < 8:
            k1 |= ch << (8 * j)
        else:
            k2 |= ch << (8 * (j - 8))
    if tail:
        k1 = (k1 * c1) & M
        k1 = ((k1 << 31) | (k1 >> 33)) & M
        k1 = (k1 * c2) & M
        h1 ^= k1
        if len(tail) > 8:
            k2 = (k2 * c2) & M
            k2 = ((k2 << 33) | (k2 >> 31)) & M
            k2 = (k2 * c1) & M
            h2 ^= k2
    h1 ^= len(data)
    h2 ^= len(data)
    h1 = (h1 + h2) & M
    h2 = (h2 + h1) & M
    h1 = _fmix64(h1)
    h2 = _fmix64(h2)
    h1 = (h1 + h2) & M
    return h1


_MODEL = None


def _model_table():
    global _MODEL
    if _MODEL is None:
        names = {'player_lucia', 'player_jason', 'player_story000_00', 'player_story000_01'}
        try:
            import charlooksnpc as NPC
            names.update(r[1] for r in NPC.LOOKS if len(r) > 1 and isinstance(r[1], str) and r[1])
        except Exception:
            pass
        for (_w, _p), q in L.PRESETS.items():
            m = q.get('model')
            if isinstance(m, str) and not m.startswith('0x'):
                names.add(m)
        _MODEL = {murmur3_64(n): n for n in names}
    return _MODEL


def resolve_model(hash64):
    """The model name for a 64-bit model key, or None when the repo doesn't know it. Display only."""
    h = _hex64(hash64)
    return _model_table().get(h) if h is not None else None
