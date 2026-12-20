"""The skin of a look nobody has confirmed (1.60.0, npcskin). Discord thread 1581189988060762162 (_kitq): Bailey,
Cellerica Cassie and Kat on Lucia show a darker or plain wrong skin; Mandy, Sexyy Red, Valentina and Vicki don't.

On the game's data these looks write no fewer skin pieces than the confirmed ones and none of the player's in place of
theirs: Kat and Bailey wear the very hands and feet of the working Mandy save (with its cache bytes), Kat and Cassie
Mandy's complexion. What no save can hold is the character's own skin detail: overlays on its grooming set itself (the
variation's tags, no kit). So such a look (charlooks.skin_unsure) says "Skin may not match this character in game (not
confirmed on a PS5)" and can keep the player's own skin ('ownSkin'): its hands, feet, complexion and skin overlays stay
out, the player's stay or come back. Not tested on a console. Synthetic saves (test_mandysave_157's), and the extracted
game data when it is on this machine (read only)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import charlooksworn as CW
import featurelib as fl
import test_mandysave_157 as MS
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
WDX = (ROOT / 'ui' / 'wardrobe' / 'index.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
NOTE = 'Skin may not match this character in game (not confirmed on a PS5).'
BOX = {'lucia': 'Keep Lucia’s own skin', 'jason': 'Keep Jason’s own skin'}
HINT = {'lucia': 'For a look not confirmed on a PS5: Lucia keeps her own skin tone, arms and legs. The face, hair and body shape still change.',
        'jason': 'For a look not confirmed on a PS5: Jason keeps his own skin tone, arms and legs. The face, hair and body shape still change.'}
# 1.61.0 (ownskin; Discord, 1.60.1: "Keep Lucia's own skin" greyed out): with a look picked that the box isn't for, the
# note under it says why, in place of HINT. 1.63.0 (lucskintoggle): a confirmed look now takes the box (an opt-in); the
# note under it is the experimental caveat, and the box is NOT greyed
WHY_SAVE = 'Experimental: this changes a look confirmed on a console and has not been tested that way. The skin tone, arms and legs stay yours; the face, hair and body shape still change.'
WHY_NONE = {'lucia': 'Not needed for this look: it brings no other character’s skin tone, arms or legs, so Lucia keeps her own.',
            'jason': 'Not needed for this look: it brings no other character’s skin tone, arms or legs, so Jason keeps his own.'}
REPORTED = ('bailey', 'kat', 'cellerica_cassie')                 # the three looks of the report, on Lucia
CONFIRMED = ('mandy', 'tal_sr', 'valentina', 'vicki')
HER_SKIN = ('492eee75', '07d27af3', '5ba5864b')                  # her own hands and feet (OWN_LOOK)
HER_KEPT = ('c4a50ff5', '9df06b83', '446b58a5', '20b0fcc8', 'c59b1098')   # her upper-body skin and overlays: every look keeps them
WORK = '/home/helm/sandbox/gamefiles/work/'
VARS = [WORK + 'npcreskin157_vars/', WORK + 'npcplay157/vars/']
INDEX = WORK + 'index/'


def go(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


def look(b, who='lucia'):
    return MS.kits(b, MS.LOOK, who)


def worn(b):
    return MS.kits(b, MS.WORN)


def skin_of(p):
    """The look's own skin kits (SKIN_ROLES, not the player's)."""
    return {k for g in L.GROUPS for k, _ in p[g] if L.ROLES.get(k) in L.SKIN_ROLES and k not in C.OWN[p['who']]}


def vars_of(model):
    for d in VARS:
        f = d + model + '.json'
        if os.path.exists(f):
            with open(f, encoding='utf-8') as fh:
                return list(json.load(fh).values())[0]
    return None


class Data(unittest.TestCase):
    """What the generated looks of the report write for skin, against the confirmed Mandy look (Save Garage's tables)."""

    def test_reported_looks_offered(self):
        for pid in REPORTED:
            p = L.PRESETS[('lucia', pid)]
            self.assertFalse(p.get('cw'), pid)
            self.assertFalse(L.proven(p), pid)
            self.assertTrue(skin_of(p), pid)

    def test_same_hands_and_feet_as_the_working_mandy_save(self):
        """Kat and Bailey write the hands and feet of the working Mandy save, and wear them with that save's own cache
        bytes: their arms and legs are a piece that shows right on a PS5. Cassie's are other kits."""
        mandy = CW.LOOKS['mandy']
        for pid in ('kat', 'bailey'):
            p = L.PRESETS[('lucia', pid)]
            hf = sorted(k for k, _ in p['body'] if L.ROLES.get(k) in ('hands', 'feet'))
            self.assertEqual(hf, ['2d338191', '806b7d17'], pid)
            for k in hf:
                self.assertIn([k, L.BASE], p['worn'], pid)
                self.assertEqual(L.ALL_CACHE[k], mandy['cache'][k].encode(), pid)
        cassie = L.PRESETS[('lucia', 'cellerica_cassie')]
        self.assertEqual(sorted(k for k, _ in cassie['body'] if L.ROLES.get(k) in ('hands', 'feet')), ['098bb855', 'cd13a1a6'])

    def test_complexion(self):
        """Kat and Cassie write Mandy's complexion 14e0819e, as the confirmed Mandy (and Sexyy Red) look does, with no
        cache entry in either; Bailey writes 55a08b23 (one of Jason's own kits)."""
        cx = lambda pid: [k for k, _ in L.PRESETS[('lucia', pid)]['face'] if L.ROLES.get(k) == 'complexion']   # noqa: E731
        self.assertEqual(cx('mandy'), ['14e0819e'])
        self.assertEqual(cx('kat'), ['14e0819e'])
        self.assertEqual(cx('cellerica_cassie'), ['14e0819e'])
        self.assertEqual(cx('bailey'), ['55a08b23'])
        self.assertEqual(C.OWN['jason'].get('55a08b23'), 'complexion')
        self.assertNotIn('14e0819e', CW.LOOKS['mandy']['cache'])
        for pid in REPORTED:
            self.assertFalse([k for k in cx(pid) if k in {x for x, _ in L.PRESETS[('lucia', pid)]['worn']}], pid)

    def test_her_own_skin_kept_by_every_look(self):
        """Her upper-body skin and overlays stay with every look, the confirmed ones too (as the working saves keep
        them): the same for the looks of the report."""
        b = MS.save()
        for pid in REPORTED + ('mandy',):
            out, _ = go(b, preset=pid)
            for k in HER_KEPT:
                self.assertIn(k, look(out), (pid, k))


@unittest.skipUnless(all(os.path.exists(d) for d in VARS) and os.path.exists(INDEX + 'ped_decorations.json'),
                     'the extracted game data is not on this machine')
class GameData(unittest.TestCase):
    """The game's own data (read only): why the skin can't be built for these looks."""

    @classmethod
    def setUpClass(cls):
        with open(INDEX + 'ped_decorations.json', encoding='utf-8') as fh:
            cls.tones = {h: rgb for h, rgb in json.load(fh)['skin_tones']}
        with open(INDEX + 'head_skins.json', encoding='utf-8') as fh:
            hs = json.load(fh)
        cls.lib = {d['albedo']: k for k, v in hs['library'].items() for _, d in v}

    def items(self, model):
        return [(v, it) for v in vars_of(model) for it in v.get('items') or []]

    def test_complexion_is_a_skin_tone(self):
        """A complexion kit's tag 0d6de047 names a skin tone of the game's table (an RGB): Mandy's (and Kat's and
        Cassie's) c9575610, Bailey's 93a4f0ef, Vicki's efa5445e, Valentina's 35076946."""
        for model, kit, tone in (('cs_mandy', '14e0819e', 'c9575610'), ('cs_kat', '14e0819e', 'c9575610'),
                                 ('cs_cellerica_cassie', '14e0819e', 'c9575610'), ('cs_bailey', '55a08b23', '93a4f0ef'),
                                 ('cs_vicki', '3f39c350', 'efa5445e'), ('cs_valentina', '69967828', '35076946')):
            tags = [it['tags']['0d6de047'] for _, it in self.items(model) if it['item'] == kit]
            self.assertTrue(tags, (model, kit))
            self.assertEqual(tags[0], [tone], model)
            self.assertIn(int(tone, 16), self.tones, model)

    def test_heads_are_the_same_library(self):
        """The heads of the reported looks are fr1 'cau' textures, as Mandy's, Valentina's and Vicki's are."""
        for pid in REPORTED + ('mandy', 'valentina', 'vicki'):
            p = L.PRESETS[('lucia', pid)]
            head = next(k for k, _ in p['face'] if L.ROLES.get(k) == 'head')
            e = json.loads(L.ALL_CACHE[head])
            albedo = int(e['$0xebacf18c'][0]['$0xe7cb9e1b']['$0xead733fc']['$data'], 16)
            self.assertEqual(self.lib.get(albedo), 'fr1_cau', pid)

    def test_skin_detail_is_no_kit(self):
        """Each character's grooming set (the unlisted set with its complexion) carries skin overlays of its own as tags
        of the set itself, at their opacities: no kit, so no save can hold them. Kat 3, Bailey 6, Cassie 9, Mandy 9."""
        for model, n in (('cs_kat', 3), ('cs_bailey', 6), ('cs_cellerica_cassie', 9), ('cs_mandy', 9)):
            sets = [v for v in vars_of(model) if not v.get('listed')
                    and any('0d6de047' in (it.get('tags') or {}) for it in v.get('items') or [])]
            self.assertTrue(sets, model)
            t = sets[0]['tags']
            self.assertEqual(len(t['37192355']), n, model)
            self.assertEqual(len(t['ae947435']), n, model)
            kits = {it['item'] for it in sets[0]['items']}
            self.assertFalse(kits & set(t['37192355']), model)

    def test_her_upper_skin_is_her_texture(self):
        """Her upper-body skin c4a50ff5, kept by every look, is the croptop arms drawable with her own texture."""
        lucia = '/home/helm/sandbox/gamefiles/work/npcall158/batches/b11.json'
        if not os.path.exists(lucia):
            self.skipTest('her ped data is not on this machine')
        with open(lucia, encoding='utf-8') as fh:
            j = json.load(fh)
        it = next(it for k, vs in j.items() if k.endswith('@63b7010') for v in vs for it in v.get('items') or []
                  if it['item'] == 'c4a50ff5')
        self.assertEqual(it['drawable'], 'hand_fr1_000_croptop_a00')
        self.assertEqual(it['skins'][0][0], 'cb95198f8a74cb70')


class Unsure(unittest.TestCase):
    def test_which_looks(self):
        """skin_unsure: a look of another character made from the game's data with skin kits of its own; never a
        confirmed or community save's look, the own look, a story disguise, or a look with no skin of its own (the
        game's other people: face and hair only)."""
        P = L.PRESETS
        for pid in REPORTED + ('andy',):
            self.assertTrue(L.skin_unsure(P[('lucia', pid)]), pid)
        self.assertTrue(L.skin_unsure(P[('jason', 'tal_kb')]))
        for pid in CONFIRMED + ('own', 'nicole'):
            self.assertFalse(L.skin_unsure(P[('lucia', pid)]), pid)
        self.assertFalse(L.skin_unsure(P[('jason', 'hitman')]))
        for (w, pid), p in P.items():
            if p.get('src') == 'story' or p.get('kind') == 'people' or p.get('cw'):
                self.assertFalse(L.skin_unsure(p), (w, pid))
            if L.skin_unsure(p):
                self.assertTrue(skin_of(p), (w, pid))

    def test_read(self):
        """read() and generated() say so ('skinUnsure'), and only for those looks."""
        r = L.read(MS.save())
        e = {x['id']: x for x in r['presets']['lucia']}
        self.assertTrue(e['bailey']['skinUnsure'])
        for pid in CONFIRMED + ('own',):
            self.assertNotIn('skinUnsure', e[pid], pid)
        g = {x['id']: x for x in L.generated()['lucia']}
        self.assertTrue(g['kat']['skinUnsure'])
        self.assertTrue(g['cellerica_cassie']['skinUnsure'])
        for x in g.values():
            self.assertEqual(bool(x.get('skinUnsure')), L.skin_unsure(L.PRESETS[('lucia', x['id'])]), x['id'])


class OwnSkin(unittest.TestCase):
    def setUp(self):
        self.b = MS.save()

    def test_kat(self):
        """Kat with Lucia's own skin: Kat's head, eyes, make-up, hair and build; none of Kat's hands, feet, complexion
        or overlays in the look records, the worn record or the cache; Lucia's own hands, feet, overlays and upper-body
        skin stay."""
        p = L.PRESETS[('lucia', 'kat')]
        out, log = go(self.b, preset='kat', ownSkin=True)
        lk, wn, ca = look(out), worn(out), MS.cache_ids(out)
        for k in skin_of(p):
            self.assertNotIn(k, lk, k)
            self.assertNotIn(k, wn, k)
            self.assertNotIn(k, ca, k)
        for k in HER_SKIN + HER_KEPT:
            self.assertIn(k, lk, k)
            self.assertEqual(lk.count(k), 1, k)
        for k in ('e1a725e3', 'c1fe4f6c', '46b94881', 'a03949f3', 'c91ce06d'):     # head, eyes, make-up, hair, build
            self.assertIn(k, lk, k)
        for k in ('e1a725e3', 'c1fe4f6c', 'a03949f3'):
            self.assertIn(k, wn, k)
            self.assertIn(k, ca, k)
        self.assertTrue(log[0]['ownSkin'])
        self.assertEqual(log[0]['look'], 'kat')
        self.assertEqual(go(out, preset='kat', ownSkin=True), (out, []))     # the same edit again changes nothing
        self.assertEqual(L.read(out)['characters']['lucia']['now'], 'kat')

    def test_without_it_unchanged(self):
        """Without 'ownSkin' (or with it false) the look is written as before: its skin kits in, hers out."""
        a, log = go(self.b, preset='kat')
        self.assertEqual(go(self.b, preset='kat', ownSkin=False)[0], a)
        self.assertNotIn('ownSkin', log[0])
        p = L.PRESETS[('lucia', 'kat')]
        for k in skin_of(p):
            self.assertIn(k, look(a), k)
        for k in HER_SKIN:
            self.assertNotIn(k, look(a), k)

    def test_after_the_whole_look(self):
        """Written over the whole look (that took her hands and feet out), her own come back from the look the game
        gives her; and the whole look again over that is the same as written on her own look."""
        for pid in REPORTED:
            whole, _ = go(self.b, preset=pid)
            mine, _ = go(whole, preset=pid, ownSkin=True)
            direct, _ = go(self.b, preset=pid, ownSkin=True)
            self.assertEqual(sorted(look(mine)), sorted(look(direct)), pid)
            self.assertEqual(worn(mine), worn(direct), pid)
            self.assertEqual(MS.cache_ids(mine), MS.cache_ids(direct), pid)
            self.assertEqual(go(mine, preset=pid, ownSkin=True), (mine, []), pid)
            again, _ = go(mine, preset=pid)
            self.assertEqual(look(again), look(whole), pid)
            self.assertEqual(worn(again), worn(whole), pid)

    def test_every_record(self):
        """Every record with her face gets it, the short second record too, and her skin kits once each."""
        out, _ = go(self.b, preset='bailey', ownSkin=True)
        two = MS.kits(out, MS.LOOK2)
        self.assertIn('dbe215df', two)
        for k in ('492eee75', '07d27af3'):
            self.assertEqual(two.count(k), 1, k)
        self.assertNotIn('55a08b23', look(out))                         # Bailey's complexion (Jason's kit) stays out
        self.assertNotIn('806b7d17', two)

    def test_put_back(self):
        """The kept copy puts her own look back byte for byte, and 'own' puts back the game's look."""
        own = L.read(self.b)['characters']['lucia']['own']
        out, _ = go(self.b, preset='cellerica_cassie', ownSkin=True)
        back, _ = go(out, restore=own)
        self.assertEqual(back, self.b)
        game, _ = go(out, preset='own')
        self.assertEqual(look(game)[:4], L.OWN_LOOK['lucia']['face'][:4])

    def test_jason(self):
        """On Jason (Kodak): his own complexion 55a08b23, hands and feet stay; Kodak's skin kits stay out."""
        p = L.PRESETS[('jason', 'tal_kb')]
        out, log = go(self.b, 'jason', preset='tal_kb', ownSkin=True)
        lk = look(out, 'jason')
        for k in ('55a08b23', 'b9bab173', '25789079'):
            self.assertIn(k, lk, k)
        for k in skin_of(p):
            self.assertNotIn(k, lk, k)
        self.assertTrue(log[0]['ownSkin'])
        self.assertEqual(go(out, 'jason', preset='tal_kb', ownSkin=True), (out, []))

    def test_refused(self):
        """Only with a look that brings another character's skin (own_skin_strips), and only true or false. 1.63.0
        (lucskintoggle): the own look, a look that brings no other skin (Alicia, face and hair), a restore and a
        non-bool stay refused; a confirmed look is no longer refused (test_confirmed_looks_take_it)."""
        own = L.read(self.b)['characters']['lucia']['own']
        for c in ({'preset': 'own', 'ownSkin': True}, {'preset': 'alicia', 'ownSkin': True},
                  {'preset': 'kat', 'ownSkin': 1}, {'preset': 'kat', 'ownSkin': 'yes'},
                  {'restore': own, 'ownSkin': True}, {'ownSkin': True}):
            with self.assertRaises(fl.FeatureError) as e:
                L.apply(self.b, {'experimental': True, 'lucia': c})
            self.assertEqual(str(e.exception), 'bad_request', c)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = js.slice(js.indexOf('  // ---- Character looks'), js.indexOf('  // ---- Experimental options'));
const store = {};
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {}, slot: 'f'}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, sign: r => `<sign:${r}>`, EXP: true,
  WD_EXP_GO: 'Turn on Experimental options', wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`,
  ERR: {}, D: {}, draftOf: f => ctx.D, mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => ({file: 'f'}), toast: (m) => { ctx.last = m; },
  oeChar: () => ({slots: []}), oeLoad: async () => {}, oeErr: {}, OE: {sel: {}}, oeSet: () => {},
  wdRender() {}, $: () => null, CSS: {escape: s => s}, localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
  JSON, Object, Array, Number, console,
};
ctx.wdExp = () => ctx.EXP;
vm.runInNewContext(src + '\nthis.api = {wdCharLooksStage, onCharLooks, onCharLooksOwnSkin, clEdit};', ctx);
const A = ctx.api, out = {};
const box = html => (html.match(/<label class="check cl-ownskin">[\s\S]*?<\/label>\s*<p class="note cl-ownskin-note[\s\S]*?<\/p>/) || [''])[0];
const row = (html, id) => { const i = html.indexOf(`data-clid="${id}"`); return i < 0 ? '' : html.slice(i, html.indexOf('</span></li>', i) + 12); };
(async () => {
  // Kat picked, then the box ticked: the pick carries ownSkin; unticked: it doesn't
  ctx.D = {}; ctx.S.wd = {};
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'kat'}});
  out.plain = ctx.D.charLooks.lucia;
  A.onCharLooksOwnSkin({dataset: {who: 'lucia'}, checked: true});
  out.ticked = ctx.D.charLooks.lucia;
  out.sent = A.clEdit(ctx.D.charLooks).lucia;
  let html = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.box = box(html); out.katRow = row(html, 'kat'); out.mandyRow = row(html, 'mandy');
  A.onCharLooksOwnSkin({dataset: {who: 'lucia'}, checked: false});
  out.unticked = ctx.D.charLooks.lucia;
  // ticked first, then a look picked: it goes with the pick of a look whose skin is unsure, not with Mandy
  ctx.D = {}; ctx.S.wd = {};
  A.onCharLooksOwnSkin({dataset: {who: 'lucia'}, checked: true});
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'bailey'}});
  out.bailey = ctx.D.charLooks.lucia;
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'mandy'}});
  out.mandy = ctx.D.charLooks.lucia;
  html = A.wdCharLooksStage({file: 'f'}, 'lucia');
  out.mandyBox = box(html);
  // a look that brings no other character's skin (Alicia, face and hair): off, and the note says so
  await A.onCharLooks('cl-use', {dataset: {who: 'lucia', id: 'alicia'}});
  out.alicia = ctx.D.charLooks.lucia;
  out.aliciaBox = box(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  // nothing picked: the box's own hint, on with Experimental options
  ctx.D = {}; ctx.S.wd = {};
  out.noneBox = box(A.wdCharLooksStage({file: 'f'}, 'lucia'));
  // a made-up ownSkin that isn't true never goes out
  out.bad = A.clEdit({lucia: {preset: 'kat', parts: ['face'], ownSkin: 'yes'}}).lucia;
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageRun(unittest.TestCase):
    def test_box_and_pick(self):
        r = L.read(MS.save(), lazy=True)
        g = {e['id']: e for e in L.generated()['lucia']}
        r['presets']['lucia'] = [g['kat'], g['alicia']] + r['presets']['lucia']
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True,
                                  timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        o = json.loads(proc.stdout)
        self.assertNotIn('ownSkin', o['plain'])
        self.assertTrue(o['ticked']['ownSkin'])
        self.assertEqual(o['sent'], {'preset': 'kat', 'parts': ['face', 'hair', 'body'], 'ownSkin': True})
        self.assertIn(BOX['lucia'], o['box'])
        self.assertIn('checked', o['box'])
        self.assertNotIn('disabled', o['box'])
        self.assertIn(NOTE, o['katRow'])
        self.assertNotIn(NOTE, o['mandyRow'])
        self.assertNotIn('ownSkin', o['unticked'])
        self.assertTrue(o['bailey']['ownSkin'])
        # 1.63.0 (lucskintoggle): with the box ticked, picking Mandy (a confirmed look) now keeps the tick; the box
        # stays on, not greyed, and its note is the experimental caveat (not the plain hint, not a greyed reason)
        self.assertTrue(o['mandy']['ownSkin'])
        self.assertNotIn('disabled', o['mandyBox'])
        self.assertIn('checked', o['mandyBox'])
        self.assertIn(HINT['lucia'], o['box'])                         # Kat: the box's own hint, no reason
        self.assertNotIn('cl-ownskin-why', o['box'])
        self.assertIn(WHY_SAVE, o['mandyBox'])
        self.assertNotIn('cl-ownskin-why', o['mandyBox'])
        self.assertNotIn(HINT['lucia'], o['mandyBox'])
        self.assertNotIn('ownSkin', o['alicia'])
        self.assertIn('disabled', o['aliciaBox'])
        self.assertNotIn('checked', o['aliciaBox'])
        self.assertIn(WHY_NONE['lucia'], o['aliciaBox'])
        self.assertNotIn(WHY_SAVE, o['aliciaBox'])
        self.assertNotIn('disabled', o['noneBox'])
        self.assertIn(HINT['lucia'], o['noneBox'])
        self.assertNotIn('Not needed', o['noneBox'])
        self.assertNotIn('ownSkin', o['bad'])


class Page(unittest.TestCase):
    def test_source(self):
        """The note in Character looks' rows, NPC swap's cards and the new Wardrobe's sheet; the box under What to
        change; the pick's 'ownSkin' goes with Save edits."""
        self.assertIn(f"const CL_SKIN = '{NOTE}';", APP)
        self.assertIn('notes.push(`<li class="cl-skin">${esc(CL_SKIN)}</li>`)', APP)
        self.assertIn('<span class="ns-card-skin">${esc(CL_SKIN)}</span>', APP)
        self.assertIn('${clOwnSkinHtml(who, list, pick, on)}${clRedrawHtml(who, list, pick, on)}</fieldset>', APP)
        self.assertIn("if (el.dataset.clOwnskin !== undefined && el.type === 'checkbox') onCharLooksOwnSkin(el);", APP)
        self.assertIn('skinUnsure: clSkinU(p)', APP)
        self.assertIn(NOTE, WDX)
        self.assertIn('p.skinUnsure ?', WDX)
        for w in ('lucia', 'jason'):
            self.assertIn(BOX[w], APP)
            self.assertIn(HINT[w], APP)
            self.assertIn(WHY_NONE[w], APP)
        self.assertIn(f"const CL_OWNSKIN_SAVE = '{WHY_SAVE}';", APP)
        self.assertEqual(L.SKIN_NOTE, NOTE)

    def test_i18n(self):
        """The note, the two boxes and their hints in all 14 languages, without an em or en dash, PS5 kept."""
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            for k in (NOTE, *BOX.values(), *HINT.values(), WHY_SAVE, *WHY_NONE.values()):
                v = d.get(k)
                self.assertTrue(v, (code, k[:30]))
                self.assertNotEqual(v, k, (code, k[:30]))
                self.assertNotIn(chr(0x2014), v, code)
                self.assertNotIn(chr(0x2013), v, code)
            for k in (NOTE, *HINT.values()):
                self.assertIn('PS5', d[k], code)

    def test_no_dashes(self):
        for s in (NOTE, *BOX.values(), *HINT.values(), WHY_SAVE, *WHY_NONE.values(), L.__doc__):
            self.assertNotIn(chr(0x2014), s)


if __name__ == '__main__':
    unittest.main()
