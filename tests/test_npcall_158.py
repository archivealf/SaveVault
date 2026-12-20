"""Character looks of the game's other people (1.58.0, npcall): every ped model of a PS5 mod menu's ped list resolved to
the game's ped data, and those on Lucia's (fr1) or Jason's (mr1) body with a whole look offered as generated looks
(engine/charlooksnpc.py, tools/gen_charlooksnpc.py; engine/charlooks.py writes them). Data integrity (ids, roles, faces,
fits, no bought piece, the hand-made looks untouched), the write and the put-back on test_charlooks_157's synthetic save
and on game-written saves when they are on this machine, GET /api/items' short form and the one-off list, the page's
picker (groups, search, pages, a picked look) in the classic page and the new Wardrobe's sheet, and every new word in
all 14 languages. Where the game data is on this machine: every kit is in that model's own ped data, the fits match,
and the generated module is what the generator makes."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import collections
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksnpc as NPC
import items
import player as P
import test_charlooks_157 as CL
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
HEX = re.compile(r'^[0-9a-f]{8}$')
GEN = [p for p in L.PRESETS.values() if p.get('gen')]
# 1.64.0 (redneck17b-164): hand-added experimental looks carry 'gen' (served in the NPC list, marked never
# console-tested) but are deliberate exceptions to the generated-catalogue whole-look invariants below.
GEN_BUILT = [p for p in GEN if (p['who'], p['id']) not in L.EXPERIMENTAL_IDS]
# the hand-made looks of 1.57.0 (charlooksdata.PRESETS): never regenerated, renamed or replaced by a generated one
HAND = ['cs_mandy', 'cs_vicki', 'player_story000_00', 'cs_andrea', 'cs_andy', 'cs_annabelle', 'cs_bailey', 'cs_briana',
        'cs_hotel_widow', 'cs_jaylah', 'cs_tal_sr', 'cs_valentina', 'player_story000_01', 'cs_andres_deleon', 'cs_billy',
        'cs_bledar', 'cs_bush', 'cs_cal', 'cs_castro', 'cs_chester', 'cs_cesar_navarro', 'cs_danny', 'cs_dj_tipdollaz',
        'cs_donnie', 'cs_dook', 'cs_doug', 'cs_drequan', 'cs_dwnply', 'cs_elonzo', 'cs_erjon', 'cs_gustavo_herrera',
        'cs_benedict_halifax', 'cs_jason_old']
GAME = pathlib.Path('/home/helm/sandbox/gamefiles')
MENU = sorted(glob.glob('/home/helm/projects/gta-6-save/research_scratch/*/decoded/ped_models.json'))
GEN_ARGS = (['--menu', MENU[0]] if MENU else []) + [
    '--index', str(GAME / 'work/index'), '--vars', str(GAME / 'work/npcall158/batches'),
    '--vars', str(GAME / 'work/npcplay157/vars'), '--vars', str(GAME / 'work/npcreskin157_vars'),
    '--vars', str(GAME / 'work/npcplay2_157/vars'), '--vars', str(GAME / 'work/gangpeds162/vars'),
    '--names', str(GAME / 'names/clean_names.tsv'),
    '--lucia', str(GAME / 'out/peds/lucia_variations.json'), '--jason', str(GAME / 'out/peds/jason_variations.json'),
    '--labels', str(ROOT / 'tools' / 'charlooks_labels.tsv'), '--text', str(GAME / 'out/text/data.rpf/data/lang/american_final.rpf')]
HAVE_GAME = (bool(MENU) and (GAME / 'work/npcall158/batches').is_dir() and (GAME / 'work/gangpeds162/vars').is_dir()
             and (GAME / 'out/peds/lucia_variations.json').exists())


def role(who, k):
    return C.OWN[who].get(k) or L.ROLES.get(k)


def sample():
    """A few looks of each kind and body: the first and last of each (the order of charlooksnpc), and Nicole, Kodak.
    1.65.0 (forcelooks-165): the raw-worn experimental looks (Alien, Mangrove) are left out of the generated round-trip
    sample. They carry no head of their own and resolve to no look by now() (the worn record and render cache carry
    them, not the look records), so they are a deliberate exception to the whole-generated-look round-trip below;
    their own safety is proved in test_forcelooks_165.py."""
    by = collections.defaultdict(list)
    for p in GEN:
        if (p['who'], p['id']) in L.RAWWORN_IDS:
            continue
        by[(p['who'], p['kind'])].append(p)
    out = [x for v in by.values() for x in (v[0], v[len(v) // 2], v[-1])]
    return out + [p for p in GEN if p['id'] in ('nicole', 'tal_kb', 'raul', 'hitman')]


class Data(unittest.TestCase):
    def test_no_fill_in_of_his_facial_hair(self):
        """The player's own kits put in where a character's data has none are brows and lashes, never Jason's facial
        hair (1.58.0, beardfix; GitHub #312: his 'Short stubble' 1f9f4954 went onto three looks whose characters have
        no beard). A generated look holds a beard or stubble of his only when its own data does (GameData)."""
        sys.path.insert(0, str(ROOT / 'tools'))
        import gen_charlooksnpc as N
        fill = [k for w in N.FILL.values() for ks in w.values() for k in ks]
        self.assertEqual([k for k in fill if int(k, 16) in L._BEARD], [])
        self.assertEqual(N.FILL['jason'], {'brows': ['025f155a']})
        for pid in ('ped_e084e771', 's_m_x_ws_policedispatch_00', 'tal_sk'):
            p = L.PRESETS[('jason', pid)]
            self.assertEqual([k for k, _ in p['face'] if int(k, 16) in L._BEARD], [], pid)
            self.assertEqual([k for k, _ in p['face'] if L.ROLES.get(k) == 'brows' or C.OWN['jason'].get(k) == 'brows'][-1:],
                             ['025f155a'], pid)

    def test_counts_and_ids(self):
        """Hundreds of looks on each body; ids unique and never a hand-made look's; one look per model."""
        n = collections.Counter(p['who'] for p in GEN)
        self.assertGreater(n['lucia'], 300)
        self.assertGreater(n['jason'], 500)
        ids = [(p['who'], p['id']) for p in GEN]
        self.assertEqual(len(ids), len(set(ids)))
        hand = {(p['who'], p['id']) for p in C.PRESETS}
        self.assertFalse(hand & set(ids))
        self.assertFalse({p['id'] for p in GEN} & {p['id'] for p in C.PRESETS})
        # 1.65.0 (forcelooks-165): the raw-worn experimental looks (Alien, Mangrove) have no model of their own (they
        # come from a community NPC-cache dump with no model, and the raw-worn apply path needs none), so they are
        # exempt from the one-look-per-model rule, which is about generated looks resolved to a ped model.
        models = [p['model'] for p in GEN if p['id'] not in NPC.HAIR and p['id'] not in NPC.FACE
                  and (p['who'], p['id']) not in L.RAWWORN_IDS]
        self.assertEqual(len(models), len(set(models)))   # 1.62.0: a model's other hairstyles (gangpeds), dancer faces (npcwants)
        self.assertFalse(set(models) & set(HAND))
        for p in GEN:
            self.assertIn(p['kind'], ('cast', 'people'))
            self.assertTrue(p['name'] and p['name'] == p['name'].strip(), p['id'])
            self.assertNotIn('—', p['name'])
            self.assertTrue(re.fullmatch(r'[a-z0-9_]+', p['id']), p['id'])

    def test_hand_made_unchanged(self):
        """The 33 hand-made looks are as 1.57.0 made them, and none is replaced by a generated one."""
        self.assertEqual([p['model'] for p in C.PRESETS], HAND)
        for p in C.PRESETS:
            q = L.PRESETS[(p['who'], p['id'])]
            self.assertFalse(q.get('gen'), p['id'])
            self.assertEqual(q['name'], p['name'])
            if not q.get('confirmed'):
                for g in ('face', 'hair', 'body', 'outfit'):
                    self.assertEqual(q[g], p[g], (p['id'], g))
        self.assertEqual(len(C.PRESETS), 33)

    def test_whole_looks(self):
        """Every look has a head set, brows, a hairstyle with a colour (lashes on Lucia's side), and an outfit; a 'cast'
        look has hands and feet, a 'people' look no body (the player's own stays); one head per look (two head items of
        one head set at most), every kit in the game's form."""
        for p in GEN_BUILT:                              # 1.64.0: not the hand-added experimental looks (no outfit)
            who = p['who']
            for g in ('face', 'hair', 'body', 'outfit'):
                for k, s in p[g]:
                    self.assertTrue(HEX.match(k) and HEX.match(s), (p['id'], g, k, s))
            for g in ('face', 'hair', 'body'):
                for k, _ in p[g]:
                    self.assertEqual(L.GROUP[role(who, k)], g, (p['id'], k, role(who, k)))
            roles = collections.Counter(role(who, k) for g in ('face', 'hair', 'body') for k, _ in p[g])
            need = ['head', 'eyes', 'eyecaps', 'teeth', 'brows', 'hair', 'haircolour'] + (['lashes'] if who == 'lucia' else [])
            if p.get('save'):            # 1.59.0: as its working save holds it (charlooks.SAVE_LOOKS): the player's own colours
                need.remove('haircolour')
            self.assertFalse([r for r in need if not roles[r]], p['id'])
            self.assertLessEqual(roles['head'], 2, p['id'])
            self.assertTrue(p['outfit'], p['id'])
            if p['kind'] == 'cast':
                self.assertTrue(roles['hands'] and roles['feet'], p['id'])
                self.assertEqual(roles['head'], 1, p['id'])
            else:
                self.assertEqual(p['body'], [], p['id'])

    def test_one_face_per_look(self):
        """No two looks of one body share a head, and none is the player's own: the page can tell which look is on.
        (1.59.1: a community save's look can hold another look's head kit, Niko Bellic's save Kodak's; read() tells
        them apart by the share of each look's kits the records hold, test_nikonicole_1591.)"""
        for who in L.WHO:
            seen = {}
            for (w, pid), p in L.PRESETS.items():
                if (w != who or pid == 'own' or p.get('src') == 'story' or p.get('community') or pid in NPC.SHARED
                        or (w, pid) in L.EXPERIMENTAL_IDS):
                    continue                     # 1.62.0: SHARED, told apart by their kits (test_gangpeds_162); 1.64.0:
                    # the hand-added experimental looks (redneck17b-164) may share a head, told apart the same way
                for k, _ in p['face']:
                    if role(who, k) == 'head' and k not in C.OWN[who]:
                        self.assertNotIn(k, seen, (pid, seen.get(k)))
                        seen[k] = pid
            for p in GEN:
                if p['who'] == who:
                    self.assertFalse([k for k, _ in p['face'] if C.OWN[who].get(k) == 'head'], p['id'])

    def test_roles_agree(self):
        """The generated roles never disagree with the hand-made ones or the players' own data, and no generated
        look kit is a piece the shops sell (a bought tattoo or hair item stays the player's)."""
        gen = {k: r for r, ks in NPC.ROLES.items() for k in ks.split()}
        for k, r in gen.items():
            self.assertTrue(HEX.match(k), k)
            if k in C.ROLES:
                self.assertEqual(C.ROLES[k], r, k)
            for w in L.WHO:                              # a kit of a player's own data has that role there too
                self.assertEqual(C.OWN[w].get(k, r), r, (w, k))
        shop = {'%08x' % h for h in items.ITEMS}
        hand = set(C.ROLES) | set(C.OWN['lucia']) | set(C.OWN['jason'])
        for p in GEN:
            for g in ('face', 'hair', 'body'):
                self.assertFalse([k for k, _ in p[g] if k in shop and k not in hand], (p['id'], g))

    def test_size(self):
        """A compact module (the size the research note gives), loaded only with Character looks."""
        size = (ROOT / 'engine' / 'charlooksnpc.py').stat().st_size
        self.assertLess(size, 460_000)              # 1.62.0 (npcwants): the 21 club dancer face looks (FACE_VARIANTS)
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertNotIn('import charlooksnpc', app)
        self.assertFalse(re.search(r'^import charlooks\b', app, re.M))

    def test_no_menu_name(self):
        """The product doesn't name the mod menu or its author."""
        for f in ('engine/charlooksnpc.py', 'tools/gen_charlooksnpc.py', 'engine/charlooks.py'):
            t = (ROOT / f).read_text(encoding='utf-8').lower()
            self.assertFalse('leonida' in t or 'rezz' in t, f)
            self.assertNotIn('—', t, f)


class Write(unittest.TestCase):
    def test_round_trip(self):
        """A generated look goes in (the page then says which look is on) and the kept copy puts the save back byte for
        byte; a 'people' look changes face and hair only, her own body stays."""
        b = CL.save()
        r = L.read(b)
        for p in sample():
            who = p['who']
            out, log = L.apply(b, {'experimental': True, who: {'preset': p['id']}})
            self.assertNotEqual(out, b, p['id'])
            self.assertEqual(L.read(out)['characters'][who]['now'], p['id'], p['id'])
            self.assertEqual(log[0]['look'], p['id'])
            self.assertFalse(log[0]['confirmed'])
            # 1.58.0 (playaswrite): as the working saves hold a look, the drawn pieces are worn too, each with its
            # render-cache entry built from the game's data, both outfit pointers on the worn record
            self.assertTrue(log[0]['worn'] and log[0]['cache'], p['id'])
            worn = [k for k, _ in p['worn']]
            self.assertTrue(worn, p['id'])
            self.assertEqual(MS.kits(out, MS.WORN, who)[-len(worn):], worn, p['id'])
            ents = {x[P.K_KIT]['$data'][2:]: x for x in MS.ent(out, who)[L.K_CACHE]}
            for k in worn:
                self.assertEqual(ents[k], json.loads(L.ALL_CACHE[k]), (p['id'], k))
            e = MS.ent(out, who)
            self.assertEqual((e[L.K_ACTIVE]['$data'], e[L.K_LAST]['$data']), ('0x9d26590d', '0x9d26590d'))
            self.assertEqual(log[0]['parts'], [g for g in ('face', 'hair', 'body') if p[g]])
            back, _ = L.apply(out, {'experimental': True, who: {'restore': r['characters'][who]['own']}})
            self.assertEqual(back, b, p['id'])
            if p['kind'] == 'people' and who == 'lucia':
                body = [k for k, _ in CL.kits(out, who, CL.LOOK) if L.GROUP.get(role(who, k)) == 'body']
                self.assertEqual(body, [k for k, _ in CL.kits(b, who, CL.LOOK) if L.GROUP.get(role(who, k)) == 'body'])

    def test_own_back_and_over_another(self):
        """A generated look over a hand-made one, then the game's own look ('own') without a copy: hers again."""
        b = CL.save()
        ali = next(p for p in GEN if p['id'] == 'ali')           # (Nicole until 1.59.1, now a community save's look)
        out, _ = L.apply(b, {'experimental': True, 'lucia': {'preset': 'vicki'}})
        out, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'ali'}})
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'ali')
        new = {k for k, _ in CL.kits(out, 'lucia', CL.LOOK)}
        self.assertTrue({k for k, _ in ali['face']} <= new)
        back, _ = L.apply(out, {'experimental': True, 'lucia': {'preset': 'own'}})
        self.assertEqual(L.read(back)['characters']['lucia']['now'], 'own')

    def test_gate_and_body(self):
        """Behind Experimental like every look; a Jason look refused for Lucia."""
        b = CL.save()
        kodak = next(p for p in GEN if p['id'] == 'tal_kb')
        with self.assertRaises(L.fl.FeatureError) as e:
            L.apply(b, {'lucia': {'preset': 'nicole'}})
        self.assertEqual(str(e.exception), 'experimental_off')
        with self.assertRaises(L.fl.FeatureError) as e:
            L.apply(b, {'experimental': True, 'lucia': {'preset': kodak['id']}})
        self.assertEqual(str(e.exception), 'not_offered')


@unittest.skipUnless(any(os.path.exists(p) for p in CL.REAL), 'game-written saves not on this machine')
class RealSaves(unittest.TestCase):
    def test_round_trip(self):
        """On game-written saves: a generated look of each kind goes in and the kept copy gives the save back."""
        for path in [p for p in CL.REAL if os.path.exists(p)]:
            b = open(path, 'rb').read()
            for p in sample()[::3]:
                r = L.read(b)['characters'][p['who']]
                if r['problem'] or r['now'] != 'own':
                    continue
                out, log = L.apply(b, {'experimental': True, p['who']: {'preset': p['id']}})
                self.assertEqual(log[0]['records'], sorted(r['records']), (path, p['id']))
                back, _ = L.apply(out, {'experimental': True, p['who']: {'restore': r['own']}})
                self.assertEqual(back, b, (path, p['id']))


class Api(unittest.TestCase):
    def test_items_short_and_list_once(self):
        """GET /api/items carries the hand-made looks and how many generated ones there are; the generated list
        (GET /api/charlooks/presets) is the same short form read() gives, and small enough."""
        b = CL.save()
        lazy, full = L.read(b, lazy=True), L.read(b)
        n = collections.Counter(p['who'] for p in GEN)
        self.assertEqual(lazy['more'], {'lucia': n['lucia'], 'jason': n['jason']})
        self.assertFalse(any(p.get('gen') for w in L.WHO for p in lazy['presets'][w]))
        # 1.60.0 (nikolook): + Jason's kept copy's 'whole' (what Niko Bellic's recipe changes, for Put back byte for
        # byte: about 1 KB here, an empty cache entry as null; a game-written save's own cache entries, 15 to 30 KB)
        # 1.63.0 (lucskintoggle): the 'ownSkin' flag is now carried on every look that brings another character's skin
        # (the confirmed looks too, so the opt-in box is offered), a few hundred bytes more; budget raised to match.
        # 1.65.0 (cachecover): every look now carries a compact 'coverage' summary ({'full', 'parts'}, coverage_brief),
        # a few KB over the hand-made looks here; budget raised to match.
        self.assertLess(len(json.dumps(lazy)), 47_000)
        g = L.generated()
        for w in L.WHO:
            self.assertEqual([p for p in full['presets'][w] if p.get('gen')], g[w])
        x = next(p for p in g['lucia'] if p['id'] == 'ali')     # (Nicole until 1.59.1, now a community save's look)
        self.assertEqual(set(x), {'id', 'name', 'model', 'src', 'gen', 'kind', 'faceOnly', 'tested', 'kits', 'parts', 'outfit', 'left',
                                  'npcOnly',                     # 1.60.0 (npcslot): pieces only NPCs can wear, a count
                                  'skinUnsure',                  # 1.60.0 (npcskin): its skin may not match (Ali's has skin kits)
                                  'ownSkin',                     # 1.63.0 (lucskintoggle): the Keep own skin box is offered
                                  'coverage'})                   # 1.65.0 (cachecover): the cache-coverage summary ({'full', 'parts'})
        ali = L.PRESETS[('lucia', 'ali')]
        kits = [k if s == L.BASE else '%s.%s' % (k, s) for k, s in ali['outfit'] if s in L.OUTFIT_STATES]
        self.assertEqual(x['outfit']['kits'], ' '.join(kits))
        # 1.60.0 (npcskin): 'skinUnsure' on 281 looks, 5 KB. 1.62.0 (gangpeds): 90 more looks (PTT Youngin$, San4San
        # hairstyles), about 40 KB. 1.65.0: the catalogue kept growing, about 713 KB; plus (cachecover) a compact
        # 'coverage' summary on every look, about 125 KB. The cap is a bloat guard (lazy-loaded, not on the first page).
        self.assertLess(len(json.dumps(g)), 900_000)
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("charlooks.read(b, lazy=True)", app)
        self.assertIn("path == '/api/charlooks/presets'", app)
        self.assertIn("CL_MORE ||= api('/api/charlooks/presets')", APP)


PICK_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: m => { ctx.last = m; },
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  oeChar: () => ({slots: [{slot: '9dc7a0b3'}]}), oeLoad: async () => {}, oeSet: (f, w, sl, t) => { ctx.oe = t; }, OE: {sel: {}},
  JSON, Object, Array, Number, String, console, Promise,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks, clSort, clShown, clOutfit};', ctx);
const A = ctx.api, out = {};
const ids = h => [...h.matchAll(/data-act="cl-use" data-who="(?:lucia|jason)" data-id="([^"]+)"/g)].map(m => m[1]);
(async () => {
  const first = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.first = ids(first);
  out.heads = [...first.matchAll(/<h4>([^<]+)<\/h4>/g)].map(m => m[1]);
  out.pills = [...first.matchAll(/data-act="cl-src" data-src="([a-z]+)"/g)].map(m => m[1]);
  out.search = /data-cl-q/.test(first);
  out.more = (first.match(/Show more \(([\d,]+) left\)/) || [])[1] || null;
  out.untested = (first.match(/<risk:caution>/g) || []).length;
  ctx.S.wd.clQ = 'nicole';
  out.nicole = ids(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  ctx.S.wd.clQ = 'zzzz no such';
  out.none = /No character matches that search\./.test(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  ctx.S.wd.clQ = '';
  await A.onCharLooks('cl-src', {dataset: {who: 'lucia', src: 'people'}});
  out.people = ids(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  out.peopleNote = /face and hair only: Lucia’s own body and skin stay\./.test(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  await A.onCharLooks('cl-more', {dataset: {who: 'lucia'}});
  out.people2 = ids(A.wdCharLooksStage({file: 'f'}, 'lucia')).length;
  await A.onCharLooks('cl-src', {dataset: {who: 'lucia', src: 'all'}});
  // a picked look far down the list shows at the top
  const last = A.clSort(R.presets.lucia.filter(p => p.id !== 'own')).at(-1);
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: last.id}});
  out.picked = JSON.stringify(ctx.D.charLooks);
  out.pickedShown = ids(A.wdCharLooksStage({file: 'f'}, 'lucia')).includes(last.id) || /data-act="cl-unpick" data-who="lucia"/.test(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  out.lastId = last.id;
  // the outfit of a generated look, as the Outfit editor takes it
  const nic = R.presets.lucia.find(p => p.id === 'nicole');
  await A.onCharLooks('cl-outfit', {dataset: {who: 'lucia', id: 'nicole'}});
  out.npcRefused = ctx.oe === undefined ? ctx.last : null;   // 1.60.0 (npcslot, GitHub #312): her pieces are NPC-only
  nic.npcOnly = [];                                          // as if the player could wear them: added as before
  await A.onCharLooks('cl-outfit', {dataset: {who: 'lucia', id: 'nicole'}});
  out.outfit = ctx.oe;
  out.nicoleOutfit = nic.outfit;
  // put Lucia's own look back, after a generated look
  ctx.D = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'nicole'}});
  await A.onCharLooks('cl-own', {dataset: {who: 'lucia'}});
  out.own = JSON.stringify(ctx.D.charLooks);
  console.log(JSON.stringify(out));
})();
"""

SHEET_JS = r"""
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const a = js.indexOf('const CHARS_PAGE'), b = js.indexOf('let charsTimer');
const f = new Function(js.slice(a, b) + '\nreturn {charsFind, CHARS_PAGE};');
const {charsFind, CHARS_PAGE} = f();
const list = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
console.log(JSON.stringify({page: CHARS_PAGE, all: charsFind(list, '').length, police: charsFind(list, 'police').map(p => p.id),
  andres: charsFind(list, 'andres').map(p => p.id), two: charsFind(list, 'police ambient').length}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Picker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(L.read(CL.save()), fh)                  # with the generated looks, as the page has them
            proc = nodescript.run(['node', '-e', PICK_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_groups_and_pages(self):
        """Confirmed looks first, then the story characters, then the other people, a page at a time."""
        r = self.r
        self.assertEqual(len(r['first']), 30)
        self.assertEqual(r['heads'][:2], ['Confirmed by working saves', 'Story characters'])
        confirmed = [p['id'] for p in L.PRESETS.values() if p.get('confirmed')]
        self.assertEqual(set(r['first'][:len(confirmed)]), set(confirmed))
        self.assertEqual(r['pills'], ['all', 'story', 'people'])
        self.assertTrue(r['search'])
        n = len([p for p in L.PRESETS.values() if p['who'] == 'lucia' and p['id'] != 'own'])
        self.assertEqual(int(r['more'].replace(',', '')), n - 30)
        self.assertGreater(r['untested'], 0)
        people = {p['id'] for p in GEN if p['who'] == 'lucia' and p['kind'] == 'people'}
        self.assertTrue(r['people'] and set(r['people']) <= people)
        self.assertTrue(r['peopleNote'])
        self.assertEqual(r['people2'], 60)

    def test_search(self):
        self.assertIn('nicole', self.r['nicole'])
        self.assertTrue(all('nicole' in L.PRESETS[('lucia', i)]['name'].lower() + L.PRESETS[('lucia', i)]['model'] for i in self.r['nicole']))
        self.assertTrue(self.r['none'])

    def test_pick_outfit_and_own(self):
        r = self.r
        self.assertEqual(json.loads(r['picked']), {'lucia': {'preset': r['lastId'], 'parts': ['face', 'hair', 'body']}})
        self.assertTrue(r['pickedShown'])
        nicole = L.PRESETS[('lucia', 'nicole')]
        # 1.60.0 (npcslot, GitHub #312): her outfit is all pieces only NPCs can wear, so the free slot isn't offered
        self.assertEqual(r['npcRefused'], 'This outfit uses pieces only NPCs can wear, so the game leaves a saved outfit slot empty. Use the NPC look instead.')
        self.assertEqual(r['outfit']['kits'], [list(k) for k in nicole['outfit'] if k[1] in L.OUTFIT_STATES])
        self.assertEqual((r['outfit']['label'], r['outfit']['flag'], r['outfit']['allowUnwritten']), ('cbe62f7c', 0, True))
        self.assertEqual(json.loads(r['own']), {'lucia': {'preset': 'own', 'parts': ['face', 'hair', 'body']}})

    def test_wardrobe_sheet_search(self):
        """The new Wardrobe's sheet: the same search (name or model name, every word, accents ignored), 24 at a time."""
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'list.json')
            lst = [{'id': p['id'], 'name': p['name'], 'model': p['model']} for p in L.PRESETS.values() if p['who'] == 'jason']
            with open(f, 'w') as fh:
                json.dump(lst, fh)
            proc = nodescript.run(['node', '-e', SHEET_JS, str(ROOT / 'ui' / 'wardrobe' / 'index.js'), f], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        r = json.loads(proc.stdout)
        self.assertEqual(r['page'], 24)
        self.assertEqual(r['all'], len(lst))
        self.assertGreater(len(r['police']), 5)
        self.assertIn('andres_deleon', r['andres'])                      # "Andrés" found as "andres"
        self.assertLessEqual(r['two'], len(r['police']))

    def test_sheet_wiring(self):
        self.assertIn('data-wdx-chars-q', INDEX)
        self.assertIn('data-wdx-chars-more', INDEX)
        self.assertIn("root.addEventListener('input', onInput)", INDEX)
        self.assertIn('presets: clSort(list).map(p => ({', APP)
        # each field the sheet reads, in the presets map's object (later fields, playersLabel and whole in 1.60.0, may
        # sit between them: their order is not what this protects)
        a = APP.index('presets: clSort(list).map(p => ({')
        m = APP[a:APP.index('}))', a)]
        for f in ("gen: !!p.gen", "kind: p.kind || 'cast'", "faceOnly: !!p.faceOnly", "skinUnsure: clSkinU(p)",
                  "model: p.model || ''"):
            self.assertIn(f, m)


class Words(unittest.TestCase):
    EN = ['Made from the game’s data for this character. Nobody has tried this look in the game yet.',
          'One face of this kind of person, face and hair only: Jason’s own body and skin stay.',
          'One face of this kind of person, face and hair only: Lucia’s own body and skin stay.',
          'Which characters', 'Search characters, like “Nicole” or “police”', 'Search characters', 'Story characters',
          'Other people', 'Confirmed by working saves', 'No character matches that search.',
          'Face and hair only: Jason’s own body stays.', 'Face and hair only: Lucia’s own body stays.',
          'Not tested yet', 'Show more ({0} left)', 'All']

    def test_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s) and '—' not in d[s], (code, s))
                self.assertEqual(s.count('{0}'), d[s].count('{0}'), (code, s))

    def test_same_keys_everywhere(self):
        """Every language file has the same keys (zh-CN's three Windows network lines are its own)."""
        have = {c: set(json.loads((ROOT / 'ui' / 'i18n' / (c + '.json')).read_text(encoding='utf-8'))) for c in LANGS}
        own = have['zh-CN'] - have['de']
        self.assertLessEqual(len(own), 3)
        for c in LANGS:
            self.assertEqual(have[c] - own, have['de'], c)

    def test_in_the_page(self):
        for s in self.EN[:12]:
            self.assertTrue(s in APP or s in INDEX, s)
        self.assertNotIn('—', ''.join(self.EN))


@unittest.skipUnless(HAVE_GAME, 'the game data is not on this machine')
class GameData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'tools'))
        import gen_charlooksnpc as N
        import gen_charlooks as G
        cls.N, cls.G = N, G
        cls.report = None

    def test_kits_in_their_own_ped_data(self):
        """Every kit of a generated look (but the player's own brows or lashes put in where the data has none) is in
        that model's own ped data, and its head names the player's body fit."""
        N, G = self.N, self.G
        menu = json.loads(pathlib.Path(MENU[0]).read_text())
        by_model = json.loads((GAME / 'work/index/ped_models.json').read_text())['by_model']
        data = N.load_vars([GAME / 'work/npcall158/batches', GAME / 'work/npcplay157/vars', GAME / 'work/npcreskin157_vars',
                            GAME / 'work/npcplay2_157/vars', GAME / 'work/gangpeds162/vars'])
        res = {}
        for e in menu:
            h = by_model.get(str(int(e['model'], 16)))
            if h:
                res[e['model']] = '%x' % h['resource']
        names = N.model_names(menu, GAME / 'work/index', str(GAME / 'names/clean_names.tsv'))
        by_name = {names[e['index']]: e['model'] for e in menu if names[e['index']]}
        for m, _ in N.EXTRA:                             # 1.62.0: models the menu lacks (PTT Youngin$)
            by_name[m] = '%08x' % N.joaat(m)
            res[by_name[m]] = '%x' % by_model[str(N.joaat(m))]['resource']
        fill = {k for w in N.FILL.values() for ks in w.values() for k in ks}
        for p in GEN_BUILT:                              # 1.64.0: the hand-added experimental looks are not from ped data
            jo = p['model'][2:] if p['model'].startswith('0x') else by_name[p['model']]
            vs = data[res[jo]]
            have = {it['item'] for v in vs for it in v['items']}
            # 1.61.0 (bones): a bald character's look keeps the player's own hair (gen_charlooksnpc BALD, OWN_HAIR);
            # 1.64.0 (npcadds): a BIGBODY face-only look does the same when its data has no hairstyle (Francisco Delgado)
            own = set(N.OWN_HAIR[p['who']]) if p['model'] in N.BALD | N.BIGBODY else set()
            for g in ('face', 'hair', 'body', 'outfit'):
                self.assertFalse([k for k, _ in p[g] if k not in have and k not in fill | own], (p['id'], g))
            # no beard or stubble of Jason's that isn't the character's own (GitHub #312)
            self.assertFalse([k for k, _ in p['face'] if int(k, 16) in L._BEARD and k not in have], p['id'])
            kinds = G.classify(vs, {})
            fits = {f for _, i, _, f in N.heads(vs, kinds) if i in {k for k, _ in p['face']}}
            # 1.64.0 (npcadds): a BIGBODY look is a bigger-body (mb1/fb1) head on the player's body, face and hair only
            expect = ({'mb1'} if p['who'] == 'jason' else {'fb1'}) if p['model'] in N.BIGBODY else \
                {'fr1' if p['who'] == 'lucia' else 'mr1'}
            self.assertEqual(fits, expect, p['id'])

    def test_generated_up_to_date(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_charlooksnpc.py')] + GEN_ARGS + ['--check'],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
