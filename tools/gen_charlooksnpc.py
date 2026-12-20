# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character looks for every ped model of a PS5 mod menu's ped list (1.58.0, experimental): the story cast, cameos and
the game's ambient people whose body is Lucia's (fr1) or Jason's (mr1), from the game's own ped data. Writes
engine/charlooksnpc.py (compact; engine/charlooks.py loads it with the hand-made looks of charlooksdata.py, which this
never changes). engine/charlooks.py has the research and the write; dev_scratch/research/npcall-158/README.md the counts.

    python3 -I tools/gen_charlooksnpc.py --menu <ped_models.json> --index <work/index> --vars <dir> [--vars <dir> ...]
                                         --lucia <file> --jason <file> --lucia-look <file> --jason-look <file>
                                         [--names <clean_names.tsv>] [--labels <file> --text <dir>] [--report <file>]
                                         [--check]

--menu    the menu's decoded ped list: [{index, key64, model, name}], key64 the low 64 bits of MurmurHash3 x64 of the
          model name, model its joaat (hex), name the menu's display name. Only these models are looked at; the
          display name is the name offered (tidied: name()).
--index   SixNG's index folder: ped_models.json (joaat -> the ped's wardrobe resource) and ped_model_names.json (the
          model names SixNG knows).
--vars    folders of SixNG `ped-variations` outputs: *.json files of {"packs.rpf@<resource>": [variations]} (one or many
          resources per file).
--names   gamefiles/names/clean_names.tsv: archive names by their 64-bit hash, for model names the index lacks (a
          menu entry's key64 is that hash). Model names the index and this lack are guessed from the display name and
          kept only when their joaat and MurmurHash3 both match the menu's; else the joaat stands for the name.
--lucia, --jason, --lucia-look, --jason-look, --labels, --text: as tools/gen_charlooks.py.
--report  a JSON file with every menu model, what it resolved to and why it is or isn't offered (the research note's
          counts come from it).

WHO IS OFFERED (classify())
  The model's head sets (unlisted variations with a head) name its body fit: head_fr1_..., cs_<name>_head_mr1_... .
  fr1 is Lucia's body, mr1 Jason's; every other fit (fb1/mb1 bigger bodies, fo1/mo1 older bodies, children's fits)
  is a different skeleton or mesh, and a model with no human head (animals, fish, birds) is no person at all.
  A person on the player's body is offered when its data has a whole look: a head set (head, eyes, eye caps, teeth),
  brows, lashes (Lucia's side), a hairstyle with a colour and an outfit with garments; one face per model.
  * One face (the story cast and cameos, cs_*, hc_*, u_*): the look of tools/gen_charlooks.py (_look: head set, grooming
    set, the hairstyle most of its outfits wear, the skin and build sets), the first listed outfit as the outfit.
  * Many faces (the game's ambient people: a_*, s_*, g_*, ...; one model draws many people): one of its head sets that
    no other look uses (so the page can tell which look is on; the ambient models share their faces, so they are
    shared out by a matching, share_faces(), and as many models as can get a face of their own), the hairstyle most of
    its outfits wear with the brows and lashes of the first outfit that wears it; face and hair only: a model of many
    people has several skin sets and nothing in the data says which skin goes with which face, so the player's own
    body and skin stay.
  A story character with no hairstyle in its data (bald) is left out, but for those of BALD (1.61.0: Bones, Freddie,
  Big Mike, Dardan, Jermaine Dukes), whose look keeps the player's own hair and takes the brows and body decals
  (Bones' tattoos) of its outfit.
  Left out: models charlooksdata.py already offers (the hand-made looks stay as they are), the players themselves.
  1.62.0 (gangpeds): EXTRA models the menu lacks (the PTT Youngin$ gang) come after the menu's and take a face no look
  has, else another 'people' look's (SHARED: no look players may have on changes); HAIR_VARIANTS models also offer
  each other hair model their outfits wear, on the same face. A look sharing a head is offered only when apart().
  --vars must then hold their ped data too (gamefiles/work/gangpeds162/vars: ped-variations of their resources).
  A look kit that the shops sell (items.ITEMS: a tattoo or a hair item a player may own) is kept out of a generated
  look's groups unless the hand-made looks already treat it as a look kit, so a generated look never takes a bought
  piece off.
"""
import argparse
import collections
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'engine' / 'charlooksnpc.py'
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'engine'))
import barber as BB  # noqa: E402
import gen_charlooks as G  # noqa: E402

BASE = G.BASE
FITS = G.FITS
PLAYERS = {'player_story000_00', 'player_story000_01'}
HEADFIT = re.compile(r'(?:^|_)head_([a-z]{2}\d)_')
ANIMAL = re.compile(r'^(cr[a-z]|cri)_')
ONE_FACE = re.compile(r'^(cs|hc|u|ie|css)_')
# Brows or lashes a character's data lacks (cs_ali, cs_arnica and most of the game's ambient women have no lashes kit):
# the player's own (their own ped data, charlooks.OWN_LOOK), so a face write never leaves the player without them.
# Jason's are his brows only: never his facial hair (1.58.0, beardfix; GitHub #312: his 'Short stubble' 1f9f4954, a
# 'brows' kit of his own look, went onto three looks whose characters have no beard, stubble on top of the face)
FILL = {'lucia': {'brows': ['2e50b2e8'], 'lashes': ['5305781b']}, 'jason': {'brows': ['025f155a']}}
# 1.61.0 (bones; Discord: "I wanna add bones tats", "Get Bones save"): story characters players asked for whose data
# has no hairstyle at all (a bald head). bald() makes their look whole: the player's own hair from the look the game
# gives them (charlooks.OWN_LOOK; Jason's own is a shaved buzz cut, cce8414e, with his colours), the brows their outfit
# wears, and the body decals their outfit wears. Bones' tattoos are those decals (his outfit's five decals on the skin
# layer c31870ed, two of them his alone): his hands and feet are a skin set 160 models share, so they aren't drawn into
# his skin. 207b8e64, his outfit's other decorated kit, is his sneakers (npcpiecedata), not a tattoo, and stays out.
# 1.62.0 (bonestats-162, GitHub #312: face and neck bare in game): his face and neck tattoos are among those decals,
# the head records (category 378ad10c, SixNG ped_decorations) of 7981f253, e7a05f8b and cd07ec63. His outfit's nine
# skin overlays (tag 37192355) are skin-overlay presets of data.rpf's appearance library: a scar on the face
# (162a12f0), blemishes (9553b6b7), a scar on the body (84a77b5c) and shared tints and shading, no tattoo; they stay
# out (tests/test_bonestats_162.py).
# 1.61.0 (baldnpcs; Discord thread 1581335730398036019 asks for Freddie): the same for Freddie (cs_freddie: his outfit's
# two body decals), Big Mike (cs_big_mike: one decal; no brows in his data, so Jason's, FILL) and the two other skipped
# story characters whose data has the same shape as Bones': one head set, no hairstyle item at all, no hat or helmet in
# any outfit, and a head no other look has (adding them changes no other look), Dardan (cs_dardan) and Jermaine Dukes
# (cs_jermaine_dukes). Left out: Kai and Ricky Billysgang aren't bald (their hairstyle, hairbob_mr1_000 and
# cs_loz_billysgang_hairafro, carries the lashes tag 2cd31b46 too, so gen_charlooks.role() reads it as lashes; that rule
# reads the data of 7 offered looks too, cs_raul's among them, so it is a change of its own); Chuck's head is an ambient
# people look's (adding him moves the ambient looks' faces and three of them go); Club VIP Guest and Valentinabodyguard
# have two head sets (read as models of many people, where bald() doesn't apply: face and hair only); Dirtycop 01, Kent
# Andrews, Mangrove Hunter, the Hitman and the Papa assistants wear a hat or helmet in their outfits (their hair is
# hidden, not missing); Jasir and Papa Assistant 01 have a hairstyle.
BALD = frozenset({'cs_bones', 'cs_big_mike', 'cs_freddie', 'cs_dardan', 'cs_jermaine_dukes'})
# 1.62.0 (gangpeds; Discord: "can you add more ptt youngins and sanfo variants (i need them for they hair)").
# EXTRA: ped models of the game the menu's list lacks, offered like its models. The PTT Youngin$ gang (gangs.py 'ptty')
# has four in the game's ped index (SixNG work/index/ped_models.json), found by their names' joaat:
# g_f_y_pttyoungins_00 140e3a05 (40 outfits), _01 2293570f (10), g_m_y_pttyoungins_00 9afc7788 (60), _01 a40289a0
# (15). Their ped data is SixNG ped-variations of their four resources (44ee010, 450e010, 4a62010, 4a92010). Every
# head set they have is already another look's face (the game's ambient models share one pool of faces), so each takes
# one of those (SHARED below) instead of moving a face from a look players may already have on.
EXTRA = (('g_f_y_pttyoungins_00', 'PTT Youngin$ (F)'), ('g_f_y_pttyoungins_01', 'PTT Youngin$ (F) #2'),
         ('g_m_y_pttyoungins_00', 'PTT Youngin$ (M)'), ('g_m_y_pttyoungins_01', 'PTT Youngin$ (M) #2'))
# HAIR_VARIANTS (joaat of the model): a 'people' look offers one face and the hairstyle most of the model's outfits
# wear, so the other hairstyles those people wear in the game were out of reach (San4San (F) wears 13 hair models over
# its 40 outfits, San4San (M) 16 over 61). For these models every other hair model their outfits wear is a look too:
# the same face, that hairstyle with the colour, brows and lashes of the first outfit wearing it, and that outfit.
# Two hair kits of one hair model (they differ only in a length tag) are one hairstyle: the one more outfits wear.
# San4San (F), (M), boss, guard, Cooks (M) and the four PTT Youngin$ models.
HAIR_VARIANTS = frozenset({'0cc5bc74', '107e164b', 'aca5cb57', '01e08696', 'eb7fb689',
                           '140e3a05', '2293570f', '9afc7788', 'a40289a0'})
# Hairstyle names for a variant look, from the hair model's name (hairafropuff_fr1_000_curly_l07_...): its texture
# word and its type.
HAIR_TYPES = {'afro': 'afro', 'afropuff': 'afro puffs', 'bob': 'bob', 'boxbraid': 'box braids', 'bun': 'bun',
              'buzzcut': 'buzz cut', 'cornrows': 'cornrows', 'dreadlocks': 'locs', 'fingerwave': 'finger waves',
              'fohawk': 'faux hawk', 'halfbun': 'half bun', 'knot': 'knot', 'lob': 'lob', 'mullet': 'mullet',
              'ponytail': 'ponytail', 'quiff': 'quiff'}
HAIR_MODEL = re.compile(r'hair([a-z]+)_[a-z]{2}\d_\d{3}_([a-z]+)_')
# 1.63.0 (s4shair): hair_name() reads a hairstyle's name off the game's internal hair-model name (its type and texture
# word), which for the San4San (gang 's4s') and PTT Youngin$ gangs is misleading, so a community member (Sanfos) went
# through those gang members' hairstyles and gave the real salon names. Keyed by the hairstyle's hair kit (the hair
# item hash, h in the HAIR_VARIANTS loop), so the one name lands on every gang member who wears that exact hairstyle
# (San4San (M), its boss and guard; PTT Youngin$ (M) and #2) and never on another model that shares only a generic
# auto-name. A label-only override: it changes the name shown, never a kit, hash, look id or outfit.
# Left as their auto names (not in Sanfos's list, or Sanfos was unsure and the ped data did not confirm): the box
# braids / quiff / mullet San4San (M) wears, San4San (M) 'Curly afro 2' d77d1ddb (Sanfos "same as curly locs??", but
# the data shows a different hair model from the curly locs), PTT 'Curly afro 2' 5e5ba844 ("same as s4", the same
# unsure one), PTT 'Twisted locs' ba178a12 (Sanfos "Messy Bun locs", which would read the same as the confirmed
# 2e3c75eb "messy bun locs" beside it), and the PTT Youngin$ base-look hairstyles (PTTY$ / PTTY$2; a base look shows no
# hairstyle name and this never adds one).
HAIR_NAMES = {
    '8f9848fa': 'Plaits',                '7cb47be2': 'Long Wicks',           '75ed5138': 'Thick Wicks',
    '2349f3ac': 'Tied Locs',             '1081af08': 'medium wicks',         '5b420f3e': '2 strands',
    '8dd3af92': '2 barrels',             '2e3c75eb': 'messy bun locs',       '4e975100': 'TempFade FreeForms',
    'fdfe4fb1': 'hightop freeforms',     '7348fd6e': '3 Barrels',            '72b5a434': 'Asap Rocky Braids',
    'e2db323d': 'cash city',             '79d66bb2': 'Bantu Knots',          '46f9a75f': 'shoulder length locs',
    '0fdc1235': 'finger coils',          '9d5af8a6': 'front taper Plaits',   '0c6e6288': 'barrel Twist bun',
    '6d0cd71a': 'pop smoke braids',      '05e5ce95': 'odell mohawk',         'ee257325': 'Kill monger dreads',
}
OWN_HAIR = {'lucia': ['c3705dc9', 'b9691420', '776b20b8', '72c83830'],
            'jason': ['cce8414e', '1aa4451f', '38c92bd2', 'bb795106', 'bdbfef4d', 'ca00e972']}
# 1.62.0 (npcwants; Discord channel 1580962722991054939 and the owner's list): more NPC-swap looks were asked for. Each
# was checked against the game ped data on this machine (the SixNG ped_models index, clean_names, the ped-variations in
# --vars, and the community "swap" saves in research/swapsaves-159). None of these is newly offerable, and the reasons
# stand so the same ground is not walked again. ALREADY OFFERED by this generator or charlooksdata.py: Shirley
# (cs_shirley_baker "Shirley Baker"); Meghan from nine1nine is a nine1nine club dancer, already offered as the ambient
# dancer models that carry the hc_stripper_nine1nine heads (s_f_y_aa_dancernine1nine_00, _cuban_00) and is a DIFFERENT
# person from Cellerica Megan (cs_cellerica_megan, also offered); the S4S boss is San4San's boss (the game gang's
# internal name is s4s), ped_aca5cb57 "San4San - boss (M)", and the Suede-4-Speed store artists are cs_s4s_artist_01..04;
# the Port Gellhorn tattoo parlour artist is the parlour staff "Tattoo Par Lour Casual PG" (ped_0036febb (F), 2d087147
# (M)), there is no separate s_*_tattooartist model; Manny Muscles (cs_manny_muscles) is the one muscular male offered.
# NEEDS DATA (not fabricated): the Jack of Hearts dancers Bella and Chasity are JOH club strippers (hc_stripper_joh, 6
# heads in brute_garment_forms) whose model is NOT in the ped_models index and whose heads are in no --vars resource, so
# there are no ped-variations to build from; neither name appears anywhere in the corpus (the JOH dancer-card roster is
# Blue, Campbell, Christel, Jemila, Kadisha, Kelly, Luckett, Malena, Monalisa, Pace, Vanessa, Watts). A specifically
# named club dancer (Meghan, Kelly, ...) cannot be built either: the data has no name->head mapping, only a card prop
# per name. To offer the JOH dancers later, dump the JOH dancer resource's ped-variations into --vars for Bella/Chasity.
# 1.64.0 (npcadds; the owner lifted the PS5-test gate and asked for the chapter-4 body builders by name): the body
# builders Nate Bozer (cs_nate_bozer), Francisco Delgado (cs_francisco_delgado) and Kordell Grant (cs_kordell_grant), on
# Jason, and Raina Koleva (cs_raina_koleva, GitHub #447), on Lucia, are fit mb1 and fb1 (the game's bigger male and
# female bodies), not the player's mr1/fr1: every head set they have is a head_mb1_/head_fb1_ mesh and their outfits are
# authored for that body (gen_charlooks FITS is fr1->lucia, mr1->jason by design), so only a FACE-AND-HAIR-ONLY look
# (BIGBODY below), which keeps the player's own body and skin, can be offered; the bigger-body outfit still goes to the
# opt-in saved-outfit slot like every look's. The swap saves in research/swapsaves-159 only ever put an mr1/fr1
# character on the player (cs_andy, cs_tal_sr, cs_tal_kb, cs_nicole), so none proves a bigger-body head renders on the
# player body; that is why these are face-and-hair-only and marked generated-never-console-tested (the page's note), and
# a PS5 A/B of one of them (apply the look, confirm the face and hair render and the own body stays) is still wanted.
# 1.62.0 (npcwants; Discord: Cleo at the Delights club, Meghan at nine1nine, and "other dancers"): FACE_VARIANTS (joaat
# of the model) are the strip-club dancer models of many people (fr1, Lucia's body) whose data carries a set of named
# club dancers as its own head sets: the Delights dancers s_f_x_pg_stripclubdancers_00 (Vicki's club; the hc_stripper_
# delights heads), the nine1nine dancers s_f_y_aa_dancernine1nine_00 and the nine1nine Cuban dancers _cuban_00 (the
# hc_stripper_nine1nine heads). A 'people' look offers one face of such a model; for these three, every OTHER dancer
# head set (a head whose drawable is hc_stripper_*, so a real club stripper and not a reused ambient face) is a look of
# its own too, the same face-and-hair-only shape (the player's own body stays), named from the model with a number.
# The game's data has no name->head map, so the looks are not named Cleo or Meghan; every dancer face is there to pick.
FACE_VARIANTS = frozenset({'77958696', '778938c0', '9c3db918'})
STRIPPER = 'hc_stripper_'
# 1.64.0 (npcadds): BIGBODY are the bigger-body (mb1/fb1) story characters offered as a face-and-hair-only look on the
# matching player body (FITS_BIG: mb1->jason, fb1->lucia), built by bigbody() from the ped's own head set and the
# hairstyle its outfits wear, or the player's own hair when its data has none (Francisco Delgado is shaved: no hairstyle
# in any of his outfits and no hat hiding one, so his look takes the player's own hair, as bald() does). The player's
# own body and skin stay (the mb1/fb1 body mesh is never written); the ped's outfit still fills the opt-in slot. See the
# npcwants/npcadds note above for why this is the only offerable shape and why it is experimental.
BIGBODY = frozenset({'cs_kordell_grant', 'cs_nate_bozer', 'cs_francisco_delgado', 'cs_raina_koleva'})
FITS_BIG = {'mb1': 'jason', 'fb1': 'lucia'}


def joaat(s):
    h = 0
    for c in s.lower().encode():
        h = (h + c) & 0xffffffff
        h = (h + (h << 10)) & 0xffffffff
        h ^= h >> 6
    h = (h + (h << 3)) & 0xffffffff
    h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


def murmur64(name):
    """The low 64 bits of MurmurHash3 x64_128 (seed 0) of a lower-case name: the menu's model key."""
    data, m = name.lower().encode(), (1 << 64) - 1
    c1, c2 = 0x87c37b91114253d5, 0x4cf5ad432745937f

    def rotl(x, r):
        return ((x << r) | (x >> (64 - r))) & m

    def fmix(k):
        k ^= k >> 33
        k = (k * 0xff51afd7ed558ccd) & m
        k ^= k >> 33
        k = (k * 0xc4ceb9fe1a85ec53) & m
        return k ^ (k >> 33)
    h1 = h2 = 0
    n = len(data) // 16
    for i in range(n):
        k1, k2 = struct.unpack_from('<QQ', data, i * 16)
        k1 = rotl((k1 * c1) & m, 31) * c2 & m
        h1 = ((rotl(h1 ^ k1, 27) + h2) * 5 + 0x52dce729) & m
        k2 = rotl((k2 * c2) & m, 33) * c1 & m
        h2 = ((rotl(h2 ^ k2, 31) + h1) * 5 + 0x38495ab5) & m
    tail = data[n * 16:]
    k1 = k2 = 0
    for i in range(len(tail) - 1, -1, -1):
        if i >= 8:
            k2 ^= tail[i] << ((i - 8) * 8)
        else:
            k1 ^= tail[i] << (i * 8)
    if len(tail) > 8:
        h2 ^= rotl((k2 * c2) & m, 33) * c1 & m
    if tail:
        h1 ^= rotl((k1 * c1) & m, 31) * c2 & m
    h1 ^= len(data)
    h2 ^= len(data)
    h1 = (h1 + h2) & m
    h2 = (h2 + h1) & m
    h1, h2 = fmix(h1), fmix(h2)
    return (h1 + h2) & m


# ---------------------------------------------------------------- model names
def guesses(display):
    """Model names a display name may stand for: cs_abe_gonzales for "Abe Gonzales", s_f_x_wb_policeambient_00 for
    "Police Ambient WB (F)" (every one is checked against both of the menu's hashes before it is used)."""
    m = re.match(r'^(.*?)\s*\(([FM])(?:, (young|old))?\)\s*(?:#\d+)?$', display)
    base, g, age = (m.group(1), m.group(2), m.group(3)) if m else (display, None, None)
    toks = [t for t in re.split(r'[^a-z0-9]+', base.lower().replace(' - ', ' ')) if t]
    if not toks or len(toks) > 7:
        return
    w = '_'.join(toks)
    for pre in ('cs_', 'hc_', 'u_m_m_', 'u_f_m_', 'u_m_y_', 'u_f_y_', '', 'css_', 'ie_'):
        for x in (w, w.replace('_', ''), w.replace('the_', '')):
            yield pre + x
            for s in ('_00', '_01', '_02', '_m', '_f'):
                yield pre + x + s
    variants = [toks] + [[c] + [t for t in toks if t != c] for c in toks if len(c) == 2]
    joins = set()
    for v in variants:
        for mask in range(1 << (len(v) - 1)):
            joins.add(v[0] + ''.join(('_' if mask >> i & 1 else '') + t for i, t in enumerate(v[1:])))
    gs = [g.lower()] if g else ['m', 'f']
    ages = ['y'] if age == 'young' else ['o'] if age == 'old' else ['x', 'm', 'y', 'o']
    for s in sorted(joins):
        for cls in 'sagu':
            for gg in gs:
                for a in ages:
                    for mid in ('aa_', ''):
                        for suf in ['_%02d' % i for i in range(6)] + ['']:
                            yield '%s_%s_%s_%s%s%s' % (cls, gg, a, mid, s, suf)


def model_names(menu, index, names_tsv):
    """menu index -> model name, or None (then the joaat stands for it)."""
    known = {int(h): n for h, n in json.loads((Path(index) / 'ped_model_names.json').read_text())['names'].items()}
    by_key = {e['key64']: e for e in menu}
    if names_tsv:
        with open(names_tsv, encoding='utf-8') as f:
            for line in f:
                p = line.split('\t')
                if len(p) > 1 and p[0] in by_key:
                    known.setdefault(int(by_key[p[0]]['model'], 16), p[1])
    out = {}
    for e in menu:
        h, n = int(e['model'], 16), None
        if h in known and joaat(known[h]) == h:
            n = known[h]
        else:
            n = next((c for c in guesses(e['name']) if joaat(c) == h and '%016x' % murmur64(c) == e['key64']), None)
        out[e['index']] = n
    return out


def tidy(display):
    """The menu's display name for the page: "Bar Aviator1" -> "Bar Aviator 1", "the Hitman" -> "The Hitman"."""
    s = re.sub(r'(?<=[a-z]{3})(\d+)\b', r' \1', display.strip())
    s = re.sub(r'\s+', ' ', s)
    return s[:1].upper() + s[1:]


# ---------------------------------------------------------------- the ped data
def load_vars(dirs):
    """'<resource hex>' -> [variations], from every --vars folder (the first one that has a resource wins)."""
    out = {}
    for d in dirs:
        for f in sorted(Path(d).glob('*.json')):
            try:
                j = json.loads(f.read_text())
            except ValueError:
                continue
            for k, v in j.items():
                if isinstance(v, list):
                    out.setdefault(k.split('@')[-1].lower(), v)
    return out


def heads(vs, kinds):
    """[(variation, head item, head name, fit)] of the head sets, in the data's order."""
    out = []
    for v in vs:
        if v.get('listed'):
            continue
        for it in v['items']:
            if kinds.get(it['item'], ('',))[0] == 'head':
                n = G.head_name(it)
                m = HEADFIT.search(n)
                out.append((v, it['item'], n, m.group(1) if m else None))
    return out


def many_faces(model, hs):
    """A model of many people (the game's ambient peds): several head sets of different heads."""
    if ONE_FACE.match(model or '') and len({h[1] for h in hs}) > 1:
        pre = {re.sub(r'_head_.*', '', h[2]) for h in hs}
        return len(pre) > 1 or not all('_head_' in h[2] for h in hs)
    return len({h[1] for h in hs}) > 1


def face_look(vs, kinds, head_var, hair=None):
    """The look of one face of a model of many people: that head set, and the hair, hair colour, brows and lashes of the
    first listed outfit (with the hairstyle most of its outfits wear, or `hair`: HAIR_VARIANTS). Face and hair only
    (module docstring)."""
    look = {'face': [], 'hair': [], 'body': []}
    seen = set()

    def add(i, s):
        if i not in seen:
            seen.add(i)
            look[G.GROUP[kinds[i][0]]].append([i, s])
    for it in head_var['items']:
        if it['item'] in kinds and G.GROUP[kinds[it['item']][0]] == 'face':
            add(it['item'], it.get('state') or BASE)
    listed = [v for v in vs if v.get('listed')]
    hairs = collections.Counter(it['item'] for v in listed for it in v['items'] if kinds.get(it['item'], ('',))[0] == 'hair')
    if hairs:
        h = hair or hairs.most_common(1)[0][0]
        first = next(v for v in listed if any(it['item'] == h for it in v['items']))
        for it in first['items']:
            r = kinds.get(it['item'], ('',))[0]
            if it['item'] == h or r == 'haircolour' or r in ('brows', 'lashes'):
                add(it['item'], it.get('state') or BASE)
    return look


def complete(look, kinds, who, body, one_set=False):
    roles = collections.Counter(kinds[i][0] for g in look.values() for i, _ in g)
    need = ['head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair'] + (['hands', 'feet'] if body else [])
    if who == 'lucia':
        need.append('lashes')
    missing = [r for r in need if not roles[r]]
    if not roles['haircolour']:
        missing.append('haircolour')
    if roles['head'] > 1 and not one_set:              # one head set of the game's may hold two head items of one mesh
        missing.append('one_head')
    return missing


def _finish(vs, kinds, who, look, many, shop):
    """A look made whole: bought pieces out, the player's own brows or lashes where the data has none; (look, outfit,
    kinds) or (None, 'incomplete', what is missing)."""
    for g in look:                                       # bought pieces stay hers (module docstring)
        look[g] = [k for k in look[g] if k[0] not in shop]
    # one hair colour: an outfit of a few models wears two of the Barber's colours (Bank Teller Mid (F), Yoga Sport (F),
    # Gym Staff High YH (F)); a look writes its hair group into every look record, and two colours there make the
    # Barber's colour refuse the record (save_barber_layout two_colours). The first stays.
    cols = [k for k, _ in look['hair'] if BB._kind(who, int(k, 16)) == 'colour']
    look['hair'] = [k for k in look['hair'] if k[0] not in cols[1:]]
    have = {kinds[i][0] for i, _ in look['face']}
    for r, ks in FILL[who].items():
        if r not in have:
            look['face'] += [[k, BASE] for k in ks]
            kinds = {**kinds, **{k: (r, BASE) for k in ks}}
    missing = complete(look, kinds, who, not many, one_set=many)
    out, _ = G.outfit(vs, kinds, {})
    if not missing and not out:
        missing = ['outfit']
    if missing:
        return None, 'incomplete', ' '.join(missing)
    return look, out, kinds


def bald(vs, kinds, who, look):
    """(look, kinds) of a BALD story character made whole (BALD above): the player's own hair, and the brows (when the
    sets have none) and body decals of its first listed outfit. A model whose data has a hairstyle is left as it is."""
    import charlooksdata as C
    listed = [v for v in vs if v.get('listed')]
    if not listed or any(kinds.get(it['item'], ('',))[0] == 'hair' for v in vs for it in v['items']):
        return look, kinds
    look = {g: list(x) for g, x in look.items()}
    seen = {i for x in look.values() for i, _ in x}
    has_brows = any(kinds[i][0] == 'brows' for i, _ in look['face'])
    for it in listed[0]['items']:
        r = kinds.get(it['item'], ('',))[0]
        if (r == 'decal' or (r == 'brows' and not has_brows)) and it['item'] not in seen:
            seen.add(it['item'])
            look[G.GROUP[r]].append([it['item'], it.get('state') or BASE])
    look['hair'] = [[k, BASE] for k in OWN_HAIR[who]]
    return look, {**kinds, **{k: (C.OWN[who][k], BASE) for k in OWN_HAIR[who]}}


def bigbody(vs, kinds, who, shop):
    """(look, outfit, kinds) of a bigger-body story character (BIGBODY) as a face-and-hair-only look on the player's
    body, or an _finish reason. Its one head set and the hairstyle its outfits wear (face_look), or the player's own
    hair when its data has none (a shaved head, as bald()); the player's own body and skin stay (no body kit is
    written). The mb1/fb1 body mesh and outfit are never a look record; the outfit goes to the opt-in slot (_finish's
    out). Experimental: the bigger-body head mesh on the player body is not console-tested."""
    import charlooksdata as C
    head_var = heads(vs, kinds)[0][0]
    look = face_look(vs, kinds, head_var)
    if not any(kinds.get(k, ('',))[0] == 'hair' for g in look.values() for k, _ in g):
        look['hair'] = [[k, BASE] for k in OWN_HAIR[who]]
        kinds = {**kinds, **{k: (C.OWN[who][k], BASE) for k in OWN_HAIR[who]}}
    return _finish(vs, kinds, who, look, True, shop)


def head_items(v, kinds):
    return sorted(it['item'] for it in v['items'] if kinds.get(it['item'], ('',))[0] == 'head')


def classify(e, model, vs, own_heads, used_heads, shop, pick=None):
    """(who, look, outfit, kinds, kind) for an offered model, or (None, reason, detail) (module docstring). A model of
    many people without `pick` (the variation id of the head set to use): ('choose', who, [(variation id, head items)])
    of its head sets that make a whole look and are no other look's, for build() to share out."""
    kinds = G.classify(vs, {})
    hs = heads(vs, kinds)
    if not hs:
        if ANIMAL.match(model or '') or not any(it.get('drawable') for v in vs for it in v['items']):
            return None, 'animal', 'no human head (an animal or a creature)'
        return None, 'no_head', 'no head set in its wardrobe data'
    fits = [h[3] for h in hs]
    fit = collections.Counter(f for f in fits if f).most_common(1)[0][0] if any(fits) else None
    if fit not in FITS:
        return None, 'body', fit or 'unknown'
    who = FITS[fit]
    mine = [h for h in hs if h[3] == fit]
    if many_faces(model, mine):
        sets = {}
        for v, _, _, _ in mine:
            sets.setdefault(v['id'], v)
        if pick is None:
            free, why = [], None
            for vid, v in sets.items():
                hi = head_items(v, kinds)
                if any(i in used_heads or i in own_heads for i in hi):
                    continue
                got = _finish(vs, kinds, who, face_look(vs, kinds, v), True, shop)
                if got[0] is None:
                    why = why or got
                    continue
                free.append((vid, hi))
            if free:
                return 'choose', who, free
            if why:
                return why
            return None, 'same_face', 'every face is another look\'s'
        got = _finish(vs, kinds, who, face_look(vs, kinds, sets[pick]), True, shop)
        return (who,) + got + ('people',) if got[0] is not None else got
    if mine[0][1] in own_heads:
        return None, 'player', 'the player\'s own head'
    others = {v['id'] for v, _, _, f in hs if f != fit}
    look = G._look([v for v in vs if v['id'] not in others], kinds)
    if model in BALD:
        look, kinds = bald(vs, kinds, who, look)
    got = _finish(vs, kinds, who, look, False, shop)
    if got[0] is None:
        return got
    look, out, kinds = got
    head = next((i for i, _ in look['face'] if kinds[i][0] == 'head' and i in used_heads), None)
    if head:
        return None, 'same_face', 'the face of %s' % used_heads[head]
    return who, look, out, kinds, 'cast'


def share_faces(wants):
    """{model key: variation id}: one head set each for as many models of many people as can have one, no head twice
    (a bipartite matching by augmenting paths over [(model key, [(variation id, head items)])]; the first models try
    their first faces first). A head set's head items are one key; a key sharing an item with another chosen one
    (two head items of one set, rare) loses its model afterwards."""
    by, owner, got = dict(wants), {}, {}
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10 * len(wants) + 100))

    def place(m, seen):
        for vid, hi in by[m]:
            key = tuple(hi)
            if key in seen:
                continue
            seen.add(key)
            if key not in owner or place(owner[key], seen):
                owner[key] = m
                got[m] = (vid, key)
                return True
        return False
    for m, _ in wants:
        place(m, set())
    out, items = {}, set()
    for m, _ in wants:
        if m in got and not items & set(got[m][1]):
            items |= set(got[m][1])
            out[m] = got[m][0]
    return out


def hair_styles(vs, kinds):
    """[(hair kit, hair model)] of the hairstyles a model's outfits wear, one per hair model, the most worn first (the
    first is the one a 'people' look wears; a tie keeps the data's order)."""
    listed = [v for v in vs if v.get('listed')]
    worn = collections.Counter(it['item'] for v in listed for it in v['items'] if kinds.get(it['item'], ('',))[0] == 'hair')
    model = {}
    for v in listed:
        for it in v['items']:
            if it['item'] in worn:
                model.setdefault(it['item'], it.get('drawable') or it['item'])
    out, seen = [], set()
    for h, _ in worn.most_common():
        if model[h] not in seen:
            seen.add(model[h])
            out.append((h, model[h]))
    return out


def hair_name(drawable):
    """'Curly afro puffs' for hairafropuff_fr1_000_curly_l07_non_sb_m_full (HAIR_TYPES), 'Braided cornrows', 'Box
    braids' (no texture word the type already says)."""
    m = HAIR_MODEL.search(drawable)
    if not m:
        return 'Hairstyle'
    kind, tex = HAIR_TYPES.get(m.group(1), m.group(1)), m.group(2)
    s = kind if tex[:5] in kind.replace(' ', '') else '%s %s' % (tex, kind)
    return s[:1].upper() + s[1:]


def outfit_with(vs, kinds, hair):
    """The garments of the first listed outfit wearing `hair` (as gen_charlooks.outfit gives the first's)."""
    v = next(v for v in vs if v.get('listed') and any(it['item'] == hair for it in v['items']))
    return [[it['item'], it.get('state') or BASE] for it in v['items'] if it['item'] not in kinds and it.get('drawable')]


def stripper_heads(vs, kinds):
    """[(variation, head item)] of the model's head sets whose head drawable is a club stripper's (STRIPPER), one per
    head item, in drawable order: the named club dancers (FACE_VARIANTS)."""
    out, seen = [], set()
    for v in vs:
        if v.get('listed'):
            continue
        for it in v['items']:
            if kinds.get(it['item'], ('',))[0] == 'head' and STRIPPER in str(it.get('drawable') or ''):
                if it['item'] not in seen:
                    seen.add(it['item'])
                    out.append((v, it['item'], str(it.get('drawable') or '')))
    out.sort(key=lambda x: x[2])
    return [(v, i) for v, i, _ in out]


def look_kits(p, own):
    """The look kits charlooks.now() tells looks apart by: every kit of face, hair and body but the player's own."""
    return {k for g in ('face', 'hair', 'body') for k, _ in p[g] if k not in own}


def apart(p, presets, own):
    """True when charlooks.now() can tell look p from every look of its body that has one of its heads: neither look's
    kits hold all of the other's (now() takes the look of which the records hold the largest share)."""
    mine = look_kits(p, own)
    hs = {k for k, _ in p['face'] if k in p['_heads']}
    for q in presets:
        if q is p or q['who'] != p['who'] or not hs & {k for k, _ in q['face'] if k in q['_heads']}:
            continue
        theirs = look_kits(q, own)
        if mine <= theirs or theirs <= mine:
            return False
    return True


# ---------------------------------------------------------------- build and write
def build(a):
    import charlooksdata as C
    import items
    menu = json.loads(Path(a.menu).read_text())
    by_model = json.loads((Path(a.index) / 'ped_models.json').read_text())['by_model']
    names = model_names(menu, a.index, a.names)
    top = max(e['index'] for e in menu) + 1
    for i, (m, n) in enumerate(EXTRA):                   # after the menu's models, in the menu's form; the name is the
        e = {'index': top + i, 'key64': '%016x' % murmur64(m), 'model': '%08x' % joaat(m), 'name': n}
        if str(joaat(m)) in by_model:                    # model's own (its joaat is a ped model of the game's index)
            menu.append(e)
            names[e['index']] = m
    label_names = {}
    if a.labels:                                         # the game's own name for a character (every row, even commented)
        import tempfile
        rows = [r for r in (line.lstrip('#').split('#', 1)[0].strip() for line in Path(a.labels).read_text(encoding='utf-8').splitlines())
                if len(r.split()) == 3 and re.fullmatch(r'[0-9a-f]{8}', r.split()[2])]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'labels.tsv'
            f.write_text('\n'.join(rows) + '\n', encoding='utf-8')
            label_names = {m: v[0] for m, v in G.labels(f, a.text).items()}
    data = load_vars(a.vars)
    own_heads = set()
    for f in (a.lucia, a.jason):
        vs = G.load_vars(f)
        own_heads |= {i for i, (r, _) in G.classify(vs, {}).items() if r == 'head'}
    hand = {p['model'] for p in C.PRESETS}
    used = {}                                            # head -> the look that has it (hand-made looks first)
    for p in C.PRESETS:
        for k, _ in p['face']:
            if C.ROLES.get(k) == 'head' or C.OWN[p['who']].get(k) == 'head':
                used.setdefault(k, p['name'])
    hand_kits = set(C.ROLES) | {k for w in C.OWN for k in C.OWN[w]}
    shop = {'%08x' % h for h in items.ITEMS} - hand_kits
    report, presets, roles, seen_res, ids = [], [], {}, {}, set()
    # one-face models first (the cast keep their own faces), then the people: their head sets shared out so that as
    # many as can get a face of their own (share_faces), each in the menu's order
    order = sorted(menu, key=lambda e: (not ONE_FACE.match(names[e['index']] or ''), e['index']))
    rows, wants, extras, bases, fbases = {}, [], [], [], []
    hand_heads = set(used)
    extra_models = {m for m, _ in EXTRA}

    def offer(e, row, vs, got, pick=None, pid=None, name=None, out=None, extra=None):
        who, look, out0, kinds, kind = got
        out = out0 if out is None else out
        model = row['model']
        if pid is None:
            pid = re.sub(r'^cs_', '', model) if model else 'ped_%s' % e['model']
            if pid in ids or any(p['id'] == pid for p in C.PRESETS):
                pid = 'ped_%s' % e['model']
        ids.add(pid)
        name = name or label_names.get(model) or tidy(e['name'])
        heads = {i for i, _ in look['face'] if kinds[i][0] == 'head'}
        for i in heads:
            if i not in used:                            # a SHARED look's head stays its first look's
                used[i] = name
        filled = {k for ks in FILL[who].values() for k in ks} | (set(OWN_HAIR[who]) if model in BALD else set())
        for g in look.values():
            for i, _ in g:
                if i not in filled:
                    roles[i] = kinds[i][0]
        if extra is None:
            row.update(status='offered', who=who, kind=kind, id=pid, name=name, kits={g: len(look[g]) for g in look},
                       outfit=len(out), filled=[r for r, ks in FILL[who].items() if any(k == ks[0] for k, _ in look['face'])]
                       + (['hair'] if model in BALD else []))
        else:
            row.setdefault('variants', []).append(pid)
        p = {'id': pid, 'model': model or '0x' + e['model'], 'who': who, 'name': name, 'kind': kind,
             'outfits': sum(1 for v in vs if v.get('listed')), **look, 'outfit': out, '_heads': heads, **(extra or {})}
        presets.append(p)
        if e['model'] in HAIR_VARIANTS and pick is not None and extra is None:
            bases.append((e, row, vs, pick, p))
        if e['model'] in FACE_VARIANTS and pick is not None and extra is None:
            fbases.append((e, row, vs, pick, p))
        return p
    for e in order:
        h = str(int(e['model'], 16))
        model = names[e['index']]
        row = {'index': e['index'], 'menu': e['name'], 'joaat': e['model'], 'model': model}
        report.append(row)
        res = by_model.get(h, {}).get('resource')
        if res is None:
            row.update(status='skip', reason='no_data', detail='not a ped model of the game (no wardrobe resource)')
            continue
        row['resource'] = '%x' % res
        if model in PLAYERS:
            row.update(status='skip', reason='player', detail='Lucia or Jason')
            continue
        if model in hand:
            row.update(status='skip', reason='hand_made', detail='already a look (charlooksdata.py)')
            continue
        if row['resource'] in seen_res:
            row.update(status='skip', reason='duplicate', detail='the same ped data as %s' % seen_res[row['resource']])
            continue
        vs = data.get(row['resource'])
        if not vs:
            row.update(status='skip', reason='no_data', detail='no ped-variations output')
            continue
        seen_res[row['resource']] = e['name']
        if model in extra_models:                        # after the menu's people have their faces (EXTRA)
            extras.append((e, row, vs))
            continue
        got = classify(e, model, vs, own_heads, used, shop)
        if got[0] is None:
            if got[1] == 'body' and model in BIGBODY and got[2] in FITS_BIG:   # 1.64.0 (npcadds): face-and-hair-only
                who = FITS_BIG[got[2]]
                bb = bigbody(vs, G.classify(vs, {}), who, shop)
                if bb[0] is not None:
                    offer(e, row, vs, (who, bb[0], bb[1], bb[2], 'people'))
                    continue
            row.update(status='skip', reason=got[1], detail=got[2])
        elif got[0] == 'choose':
            rows[e['index']] = (e, row, vs)
            wants.append((e['index'], got[2]))
        else:
            offer(e, row, vs, got)
    # the people's faces: the hand-made and cast looks' heads are taken already (used), so the choice lists hold none
    picks = share_faces(wants)
    for m, _ in wants:
        e, row, vs = rows[m]
        if m not in picks:
            row.update(status='skip', reason='same_face', detail='every face is another look\'s')
            continue
        offer(e, row, vs, classify(e, row['model'], vs, own_heads, used, shop, pick=picks[m]), pick=picks[m])
    own = {w: set(C.OWN[w]) for w in C.OWN}
    taken = set()                                        # the heads EXTRA and HAIR_VARIANTS looks took
    # EXTRA (1.62.0): a face no look has if there is one, else another 'people' look's (never a hand-made look's or a
    # story character's, never one an earlier EXTRA look took), the first head set in the data's order that makes a
    # whole look charlooks.now() can tell from the looks with that head (apart())
    for e, row, vs in extras:
        got = classify(e, row['model'], vs, own_heads, {}, shop)
        if got[0] != 'choose':
            row.update(status='skip', reason=got[1] if got[0] is None else 'one_face', detail=got[2] if got[0] is None else '')
            continue
        cast = {i for p in presets if p['kind'] == 'cast' for i in p['_heads']}
        free = sorted((x for x in got[2] if not set(x[1]) & (hand_heads | cast | taken)),
                      key=lambda x: any(i in used for i in x[1]))
        for vid, hi in free:
            look = classify(e, row['model'], vs, own_heads, {}, shop, pick=vid)
            if look[0] is None:
                continue
            trial = {'who': look[0], **look[1], '_heads': set(hi)}
            if not apart(trial, presets, own[look[0]]):
                continue
            shared = any(i in used for i in hi)
            taken |= set(hi)
            p = offer(e, row, vs, look, pick=vid)
            if shared:
                p['shared'] = True
            break
        else:
            row.update(status='skip', reason='same_face', detail='no face of it that the page can tell apart')
    # HAIR_VARIANTS (1.62.0): every other hairstyle of the model's outfits on the same face
    for e, row, vs, pick, base in bases:
        kinds = G.classify(vs, {})
        head_var = next(v for v in vs if v['id'] == pick)
        said, n = set(), 1
        for h, drawable in hair_styles(vs, kinds)[1:]:
            got = _finish(vs, kinds, base['who'], face_look(vs, kinds, head_var, hair=h), True, shop)
            if got[0] is None or h not in {k for k, _ in got[0]['hair']}:
                continue
            look, _, kinds2 = got
            trial = {'who': base['who'], **look, '_heads': base['_heads']}
            if not apart(trial, presets, own[base['who']]):
                continue
            base_label = HAIR_NAMES.get(h) or hair_name(drawable)  # Sanfos's real name for s4s/ptt hairstyles, else auto
            label = base_label
            k = 2
            while label.lower() in said:
                label = '%s %d' % (base_label, k)
                k += 1
            said.add(label.lower())
            n += 1
            offer(e, row, vs, (base['who'], look, None, kinds2, 'people'), pid='%s_hair%d' % (base['id'], n),
                  name='%s, %s' % (base['name'], label), out=outfit_with(vs, kinds, h),
                  extra={'hairOf': base['id'], 'shared': True})
    # FACE_VARIANTS (1.62.0): every other club dancer face of the model (STRIPPER heads), the same face-and-hair-only
    # shape as the base people look, named from the base with a number. The base already shows one face of the model
    # (its pick); each stripper head set that isn't that one, and that the page can tell apart (apart()), is a look too.
    for e, row, vs, pick, base in fbases:
        kinds = G.classify(vs, {})
        n = 1
        for v, head in stripper_heads(vs, kinds):
            if v['id'] == pick:
                continue
            got = _finish(vs, kinds, base['who'], face_look(vs, kinds, v), True, shop)
            if got[0] is None:
                continue
            look, out, kinds2 = got
            heads = {i for i, _ in look['face'] if kinds2[i][0] == 'head'}
            trial = {'who': base['who'], **look, '_heads': heads}
            if not apart(trial, presets, own[base['who']]):
                continue
            n += 1
            offer(e, row, vs, (base['who'], look, out, kinds2, 'people'), pid='%s_face%d' % (base['id'], n),
                  name='%s #%d' % (base['name'], n), extra={'faceOf': base['id']})
    report.sort(key=lambda r: r['index'])
    # names offered twice for one body (two menu entries with one display name): the model tells them apart
    count = collections.Counter((p['who'], p['name'].lower()) for p in presets)
    for p in presets:
        if count[(p['who'], p['name'].lower())] > 1:
            p['name'] += ' (%s)' % (p['model'] if not p['model'].startswith('0x') else p['model'][2:])
    # a hairstyle look (HAIR_VARIANTS) or another dancer face (FACE_VARIANTS) right after the look it is a variant of
    first = {p['id']: p['name'].lower() for p in presets}
    presets.sort(key=lambda p: (p['who'] != 'lucia', p['kind'] != 'cast', first[p.get('hairOf') or p.get('faceOf') or p['id']],
                                (p.get('hairOf') or p.get('faceOf')) is not None, p['name'].lower()))
    return presets, roles, report


def _kits(lst):
    return ' '.join(k if s == BASE else '%s.%s' % (k, s) for k, s in lst)


def render(presets, roles):
    by_role = collections.defaultdict(list)
    for k, r in sorted(roles.items()):
        by_role[r].append(k)
    lines = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
             '"""Character looks of the game\'s other people (1.58.0). Generated by tools/gen_charlooksnpc.py from the game\'s',
             'ped data; do not edit. engine/charlooks.py has the research and the write, tools/gen_charlooksnpc.py the rules.',
             '',
             'LOOKS: (id, model, who, kind, name, outfits, face, hair, body, outfit); kind \'cast\' (one face: the story cast and',
             '  cameos) or \'people\' (a model of many people: one face of it, face and hair only). Kit lists are space-separated',
             '  item ids, ".state" after one whose StateName isn\'t 44e21c90 (base).',
             'ROLES: role -> the look kits of that role (as charlooksdata.ROLES).',
             'HAIR (1.62.0): look id -> the look it is a hairstyle of (the same face, another hairstyle of that model\'s outfits;',
             '  tools/gen_charlooksnpc.py HAIR_VARIANTS).',
             'FACE (1.62.0): look id -> the look it is another face of (another club dancer of that model, face and hair only;',
             '  tools/gen_charlooksnpc.py FACE_VARIANTS). Each has its own head, so charlooks.now() tells them apart by it.',
             'SHARED (1.62.0): the looks whose head another look has too (HAIR, and models the menu lacks whose every face is',
             '  another look\'s: EXTRA); charlooks.now() tells them apart by the share of their kits the records hold.',
             'Generated, never tested on a console: the page says so.',
             '"""',
             'LOOKS = (']
    for p in presets:
        lines.append('    (%s),' % ', '.join(json.dumps(x, ensure_ascii=False) for x in (
            p['id'], p['model'], p['who'], p['kind'], p['name'], p['outfits'],
            _kits(p['face']), _kits(p['hair']), _kits(p['body']), _kits(p['outfit']))))
    lines.append(')')
    lines.append('ROLES = {')
    for r in sorted(by_role):
        lines.append('    %s: %s,' % (json.dumps(r), json.dumps(' '.join(by_role[r]))))
    lines.append('}')
    lines.append('HAIR = {')
    for p in presets:
        if p.get('hairOf'):
            lines.append('    %s: %s,' % (json.dumps(p['id']), json.dumps(p['hairOf'])))
    lines.append('}')
    lines.append('FACE = {')
    for p in presets:
        if p.get('faceOf'):
            lines.append('    %s: %s,' % (json.dumps(p['id']), json.dumps(p['faceOf'])))
    lines.append('}')
    lines.append('SHARED = frozenset({')
    for p in presets:
        if p.get('shared'):
            lines.append('    %s,' % json.dumps(p['id']))
    lines.append('})')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--menu', required=True)
    ap.add_argument('--index', required=True)
    ap.add_argument('--vars', action='append', required=True)
    ap.add_argument('--names')
    ap.add_argument('--lucia', required=True)
    ap.add_argument('--jason', required=True)
    ap.add_argument('--lucia-look')
    ap.add_argument('--jason-look')
    ap.add_argument('--labels')
    ap.add_argument('--text')
    ap.add_argument('--report')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    presets, roles, report = build(a)
    text = render(presets, roles)
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=1, ensure_ascii=False))
    if a.check:
        same = OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print('wrote', OUT, len(text), 'bytes,', len(presets), 'looks')
    return 0


if __name__ == '__main__':
    sys.exit(main())
