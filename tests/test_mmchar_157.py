# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character glitches (1.57.0, engine/mmchar.py). The feature, from expcodes' fork (github.com/expcodes/save-garage),
was ported in with permission of the GPL-3.0 licence, like Merge Cars and the Car
Editor Studio before it.

It puts any look kit into every one of a character's look records (never a saved-outfit slot), takes kits off, and
swaps the one PlayerPed number that says which model the save loads in as. It is EXPERIMENTAL: the engine refuses it
without 'experimental': True, and the page offers it only with the Wardrobe's Experimental options on. Checked here:

- read() and apply() on small synthetic saves shaped as the game writes them (always) and on players' game-written
  saves on the development machine (skipped where they aren't): an add then a drop gives the save's own bytes back,
  nothing outside the look section changes, Jason's looks stay as they are when only Lucia is edited;
- the model swap changes only that one number, written unsigned as the game writes it;
- the refusals: no experimental flag, malformed shapes, unknown keys; patch_edits and savedit take 'mmChar';
- catalogue() is sane; summarize() lists the log lines;
- the page's block (Node.js, on the page's own code with the rest stubbed): Experimental off shows one line and no
  controls but keeps staged picks visible and removable, and refuses new picks; on, the controls, the warning and the
  credit show, picks land in the draft and the edit carries experimental: true;
- the wiring into the draft machinery, the credit to expcodes (CREDITS.md, the engine header, the stylesheet, the
  page) and the new strings in all 14 languages."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import mmchar as M
import player as P
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
SAVES = '/home/helm/projects/gta-6-save/saves/'
JASON_SAVE = SAVES + 'SARC0000 (2)'      # loads in as Jason; Lucia 20 look records, Jason 20
LUCIA_SAVE = SAVES + 'SARC0002'          # loads in as Lucia

BASE = P.KIT_BASE
SHIRT, STYLE, COLOUR = 0x11111111, 0xae3555cf, 0x42a9a6b5
J_STYLE, J_COLOUR = 0xcce8414e, 0xca00e972
GAME_RECORDS = (0x3db5f65a, 0x13cbed55, 0x2750d0b2, 0xa714bf1a)
OUTFIT_SLOT = 0x9dc7a0b3                                 # a saved-outfit slot: never read or written
NEW_A, NEW_B = 0x2d1479a3, 0x125e4a37                    # kits to put on (Significant Other, one per character)
JASON_MODEL, LUCIA_MODEL = fl.joaat('player_jason'), fl.joaat('player_lucia')
PED_REST = {'$0x0c928991': {'$x': -913.2, '$y': 1376.1, '$z': 2.9}, '$0x2b1468f0': True, '$0x1b02caf4': []}


def record(slot, kits):
    return {'$key': '0x%08x' % slot, P.K_KITS: [{P.K_KIT: {'$data': '0x%08x' % k}, P.K_KIT_STATE: {'$data': '0x%08x' % BASE}} for k in kits],
            '$0x890aca98': [], '$0xce95106e': {'$data': '0x00000000'}, '$0xd690d968': 0}


def synthetic(model=JASON_MODEL):
    lucia = [record(s, [SHIRT, COLOUR, STYLE]) for s in GAME_RECORDS] + [record(OUTFIT_SLOT, [SHIRT])]
    jason = [record(s, [J_COLOUR, J_STYLE]) for s in GAME_RECORDS[:3]]
    looks = synth.code_section(P.LOOKS, {P.K_OUTFITS: [{'$key': '0x%08x' % P.OUTFIT_KEY['jason'], P.K_SAVED: jason},
                                                       {'$key': '0x%08x' % P.OUTFIT_KEY['lucia'], P.K_SAVED: lucia}]})
    ped = synth.code_section(M.PED, dict({M.K_MODEL: model}, **PED_REST))
    other = synth.code_section(P.CHAR, {'$0x12345678': [1, 2, 3]})
    return synth.container([(P.CHAR, other), (P.LOOKS, looks), (M.PED, ped)])


def code(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)


def kits(b, who):
    """{record slot: [(KitName, StateName)]} of the character's looks."""
    pl = fl.payload(fl.Save(b).text(P.LOOKS), P.LOOKS)
    kh = lambda x: int(x['$data'] if isinstance(x, dict) else x, 16)
    e = next(x for x in pl[P.K_OUTFITS] if kh(x['$key']) == P.OUTFIT_KEY[who])
    return {kh(r['$key']): [(kh(k[P.K_KIT]), kh(k[P.K_KIT_STATE])) for k in r[P.K_KITS]] for r in e[P.K_SAVED]}


def changed_sections(b0, b1):
    """The sections that differ (the file keeps its size when a section shrinks back, so the bytes are compared by
    section, as in test_tattoos)."""
    s0, s1 = fl.Save(b0), fl.Save(b1)
    assert len(s0.secs) == len(s1.secs)
    return sorted(e[0] & fl.M32 for e, a, z in zip(s0.ents, s0.secs, s1.secs) if a != z)


class Engine(unittest.TestCase):
    def setUp(self):
        self.b = synthetic()

    def test_read(self):
        r = M.read(self.b)
        self.assertEqual(r['risk'], 'experimental')
        lu = r['characters']['lucia']
        self.assertEqual(lu['records'], 4)                              # the saved-outfit slot is left out
        self.assertEqual([k['id'] for k in lu['kits']], ['%08x' % SHIRT, '%08x' % COLOUR, '%08x' % STYLE])
        self.assertEqual(r['characters']['jason']['records'], 3)
        self.assertEqual((r['model'], r['modelName']), ('%08x' % JASON_MODEL, 'Jason'))
        self.assertIn({'id': '%08x' % LUCIA_MODEL, 'name': 'Lucia', 'model': 'player_lucia', 'working': None}, r['models'])
        self.assertEqual(len(r['models']), len(M.MODELS))

    def test_add_goes_into_every_look_record_only(self):
        out, log = M.apply(self.b, {'experimental': True, 'lucia': {'add': ['%08x' % NEW_A, '0x%08x' % J_STYLE]}})
        self.assertEqual(changed_sections(self.b, out), [P.LOOKS])
        k0, k1 = kits(self.b, 'lucia'), kits(out, 'lucia')
        for slot in GAME_RECORDS:           # at the end, at BASE, in order; (1.61.0) a hairstyle in place of hers
            self.assertEqual(k1[slot], [x for x in k0[slot] if x[0] != STYLE] + [(NEW_A, BASE), (J_STYLE, BASE)])
        self.assertEqual(k1[OUTFIT_SLOT], k0[OUTFIT_SLOT])
        self.assertEqual(kits(out, 'jason'), kits(self.b, 'jason'))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['what'], log[0]['character'], log[0]['added'], log[0]['dropped'], log[0]['replaced']),
                         ('mmchar', 'lucia', 8, 4, 4))
        self.assertEqual(log[0]['label'], 'Character glitch (Lucia)')
        self.assertTrue(log[0]['experimental'])
        # again: nothing to do, the same bytes
        self.assertEqual(M.apply(out, {'experimental': True, 'lucia': {'add': ['%08x' % NEW_A]}}), (out, []))

    def test_add_then_drop_gives_the_save_back(self):
        e = {'experimental': True, 'lucia': {'add': ['%08x' % NEW_A]}, 'jason': {'add': ['%08x' % NEW_B, '%08x' % SHIRT]}}
        out, _ = M.apply(self.b, e)
        back, log = M.apply(out, {'experimental': True, 'lucia': {'drop': ['%08x' % NEW_A]}, 'jason': {'drop': ['%08x' % NEW_B, '%08x' % SHIRT]}})
        self.assertEqual(changed_sections(self.b, back), [])            # the save's own sections, byte for byte
        self.assertEqual([(x['character'], x['dropped']) for x in log], [('lucia', 4), ('jason', 6)])

    def test_drop_takes_the_kit_out_of_every_record(self):
        out, log = M.apply(self.b, {'experimental': True, 'lucia': {'drop': ['%08x' % STYLE]}})
        k = kits(out, 'lucia')
        for slot in GAME_RECORDS:
            self.assertEqual(k[slot], [(SHIRT, BASE), (COLOUR, BASE)])
        self.assertEqual(log[0]['from'], '4 kits taken off')

    def test_model_swap_changes_only_that_number(self):
        out, log = M.apply(self.b, {'experimental': True, 'model': '%08x' % LUCIA_MODEL})
        self.assertEqual(changed_sections(self.b, out), [M.PED])
        t0, t1 = fl.Save(self.b).text(M.PED), fl.Save(out).text(M.PED)
        self.assertEqual(t1, t0.replace(b'%d' % JASON_MODEL, b'%d' % LUCIA_MODEL, 1))
        self.assertIn(b'"$0x4e97df33":3495461279,', t1)                 # unsigned, as the game writes Lucia's
        self.assertEqual(log, [{'what': 'mmchar', 'feature': 'mmchar', 'label': 'Player model swap', 'from': 'Jason', 'to': 'Lucia', 'experimental': True}])
        self.assertEqual(M.read(out)['modelName'], 'Lucia')
        # the model it has already: nothing changes; back again: the save's own bytes
        self.assertEqual(M.apply(self.b, {'experimental': True, 'model': '%08x' % JASON_MODEL}), (self.b, []))
        self.assertEqual(changed_sections(self.b, M.apply(out, {'experimental': True, 'model': '%08x' % JASON_MODEL})[0]), [])
        any_hash, _ = M.apply(self.b, {'experimental': True, 'model': 'deadbeef'})
        self.assertEqual(M.read(any_hash)['model'], 'deadbeef')

    def test_experimental_is_required(self):
        for e in ({'lucia': {'add': ['%08x' % NEW_A]}}, {'experimental': False, 'model': '%08x' % LUCIA_MODEL},
                  {'jason': {'drop': ['%08x' % J_STYLE]}}):
            self.assertEqual(code(lambda: M.apply(self.b, e)), 'wardrobe_experimental_off', e)
        # an edit that changes nothing is passed over either way
        for e in ({}, {'experimental': False}, {'lucia': {'add': [], 'drop': []}}, {'model': ''}):
            self.assertEqual(M.apply(self.b, e), (self.b, []), e)

    def test_bad_requests(self):
        ok = '%08x' % NEW_A
        for e in ([], 'x', {'experimental': 'yes', 'lucia': {'add': [ok]}}, {'experimental': True, 'lucia': [ok]},
                  {'experimental': True, 'lucia': {'add': ok}}, {'experimental': True, 'lucia': {'add': ['zz']}},
                  {'experimental': True, 'lucia': {'add': [123]}}, {'experimental': True, 'lucia': {'add': ['00000000']}},
                  {'experimental': True, 'lucia': {'wear': [ok]}}, {'experimental': True, 'model': 'player_lucia'},
                  {'experimental': True, 'lucia': {'add': [ok] * (M.MAX_KITS + 1)}}):
            self.assertEqual(code(lambda: M.apply(self.b, e)), 'bad_request', e)
        self.assertEqual(code(lambda: M.apply(self.b, {'experimental': True, 'tattoos': {}})), 'not_offered')
        self.assertEqual(code(lambda: M.apply(self.b, {'experimental': True, 'nobody': {'add': [ok]}})), 'not_offered')

    def test_a_save_without_the_character(self):
        looks = synth.code_section(P.LOOKS, {P.K_OUTFITS: []})
        b = synth.container([(P.LOOKS, looks), (M.PED, synth.code_section(M.PED, {M.K_MODEL: JASON_MODEL}))])
        r = M.read(b)
        self.assertEqual(r['characters']['lucia'], {'error': 'glitch_no_looks'})
        self.assertEqual(code(lambda: M.apply(b, {'experimental': True, 'lucia': {'add': ['%08x' % NEW_A]}})), 'glitch_no_looks')

    def test_catalogue(self):
        cat = M.catalogue()
        self.assertGreater(len(cat), 1000)
        ids = [x['id'] for x in cat]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(re.fullmatch(r'[0-9a-f]{8}', i) for i in ids))
        self.assertTrue(all(isinstance(x['n'], str) and x['n'] for x in cat))
        self.assertLessEqual({x['k'] for x in cat}, {'tattoo', 'hair', 'piercing', 'clothing', 'colour'})
        npc = [x for x in cat if x['c'] == 'npc']
        self.assertTrue(any(x['k'] == 'tattoo' for x in npc) and any(x['k'] == 'hair' for x in npc))
        self.assertTrue(any(x['k'] == 'tattoo' and x['c'] == 'J' for x in cat))
        self.assertEqual(cat, sorted(cat, key=lambda x: (x['k'], x['n'].lower())))
        cat[0]['n'] = 'changed'                                          # a copy each time: the cache stays as it was
        self.assertNotEqual(M.catalogue()[0]['n'], 'changed')

    def test_patch_edits_and_summary(self):
        import app
        body = {'mmChar': {'experimental': True, 'lucia': {'add': ['%08x' % NEW_A], 'drop': []}, 'model': '%08x' % LUCIA_MODEL}}
        self.assertEqual(app.patch_edits(body)['mmChar'], body['mmChar'])
        self.assertNotIn('mmChar', app.patch_edits({'money': []}))       # every other edit: no new key
        for bad in ({'mmChar': ['x']}, {'mmChar': 'x'}, {'mmChar': 1}):
            with self.assertRaises(ValueError):
                app.patch_edits(bad)
        _, log = M.apply(self.b, dict(body['mmChar']))
        lines = app.summarize(log)
        self.assertEqual([x['label'] for x in lines], ['Character glitch (Lucia)', 'Player model swap'])


@unittest.skipUnless(os.path.exists(JASON_SAVE) and os.path.exists(LUCIA_SAVE), "the players' saves aren't on this machine")
class GameSaves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jason = open(JASON_SAVE, 'rb').read()
        cls.lucia = open(LUCIA_SAVE, 'rb').read()

    def test_read(self):
        r = M.read(self.jason)
        self.assertEqual((r['model'], r['modelName']), ('%08x' % JASON_MODEL, 'Jason'))
        self.assertEqual(M.read(self.lucia)['modelName'], 'Lucia')
        for who in M.WHO:
            c = r['characters'][who]
            self.assertGreater(c['records'], 0)
            self.assertGreater(len(c['kits']), 0)

    def test_round_trip(self):
        cat = M.catalogue()
        j_tats = [x['id'] for x in cat if x['k'] == 'tattoo' and x['c'] == 'J'][:2]
        npc = [x['id'] for x in cat if x['c'] == 'npc' and x['k'] == 'tattoo'][:2]
        have = {k for recs in kits(self.jason, 'lucia').values() for k, _ in recs}
        add = [h for h in j_tats + npc if int(h, 16) not in have]
        out, log = M.apply(self.jason, {'experimental': True, 'lucia': {'add': add}})
        self.assertEqual(changed_sections(self.jason, out), [P.LOOKS])
        self.assertEqual(kits(out, 'jason'), kits(self.jason, 'jason'))
        recs = M._records(fl.Save(out).text(P.LOOKS), 'lucia')
        for _, _, _, names, _ in recs:
            self.assertEqual(names[-len(add):], [int(h, 16) for h in add])
        back, _ = M.apply(out, {'experimental': True, 'lucia': {'drop': add}})
        self.assertEqual(changed_sections(self.jason, back), [])

    def test_model_swap(self):
        out, _ = M.apply(self.lucia, {'experimental': True, 'model': '%08x' % JASON_MODEL})
        self.assertEqual(changed_sections(self.lucia, out), [M.PED])
        t0, t1 = fl.Save(self.lucia).text(M.PED), fl.Save(out).text(M.PED)
        self.assertEqual(t1, t0.replace(b'%d' % LUCIA_MODEL, b'%d' % JASON_MODEL, 1))
        self.assertEqual(changed_sections(self.lucia, M.apply(out, {'experimental': True, 'model': '%08x' % LUCIA_MODEL})[0]), [])

    def test_savedit_takes_it_and_refuses_it_without_experimental(self):
        import savedit
        e = {'experimental': True, 'jason': {'add': [[x['id'] for x in M.catalogue() if x['c'] == 'L' and x['k'] == 'tattoo'][0]]}}
        out, log = savedit.apply(self.jason, {'mmChar': e})
        self.assertTrue(any(x.get('what') == 'mmchar' for x in log))
        self.assertEqual(changed_sections(self.jason, out), [P.LOOKS])
        with self.assertRaises(savedit.SaveError) as c:
            savedit.apply(self.jason, {'mmChar': {'jason': e['jason']}})
        self.assertEqual(str(c.exception), 'wardrobe_experimental_off')


SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const loading = t => `<div class="loading">${t}</div>`;
const listeners = {};
const document = {addEventListener(k, f) { (listeners[k] ||= []).push(f); }};
let EXP = false, renders = 0;
const WD_EXP_GO = 'Turn on Experimental options at the top of Wardrobe and gear to use it.';
const wdExp = () => EXP;
const S = {slot: 'f', tab: 'wardrobe', wd: {who: 'lucia'}, models3d: null};
const drafts = {f: {}};
const draftOf = f => drafts[f];
const slot = {file: 'f', applied: null};
const slotOf = () => slot;
const wdRender = () => { renders++; }, renderPending = () => {}, renderCounts = () => {};
const api = async () => { throw new Error('no request in this test'); };
let typed = '';
const main = {querySelector: q => q === '[data-mc-q]' || q === '[data-mc-modeltxt]' ? {value: typed} : null};
const mmJoaat = t => 'j0' + String(t).length.toString(16).padStart(6, '0');
eval(take("  // ---- EXPCODES' FORK: CHARACTER GLITCHES", "  // ---- Experimental options: one switch") + `
  const s = slot, d = drafts.f;
  const btn = (act, ds = {}) => ({dataset: {act, who: 'lucia', ...ds}});
  // Experimental off, nothing staged: one line, no controls, nothing asked of the engine
  let h = mcBlock(s, 'lucia');
  assert.ok(h.includes(MC_OFF + ' ' + WD_EXP_GO));
  assert.ok(!h.includes('data-mc-q') && !h.includes('mc-rand') && !h.includes('data-mc-model'));
  assert.equal(MC.busy.f, undefined);
  // and a pick is refused
  mcAct(btn('mc-add', {id: 'aaaaaaaa', n: 'Rose'}));
  assert.equal(d.mmChar, undefined);
  // Experimental on, the save read: the controls, the warning, the credit, the NPC looks, the model swap
  EXP = true;
  MC.data.f = {characters: {lucia: {records: 4, kits: [{id: '11111111', name: 'Shirt'}, {id: 'bbbbbbbb', name: 'Old hair'}]}, jason: {records: 3, kits: []}},
    models: [{id: '072b3ff4', name: 'Jason', model: 'player_jason'}, {id: 'd058819f', name: 'Lucia', model: 'player_lucia'}], model: 'd058819f', modelName: 'Lucia',
    catalogue: [{id: 'aaaaaaaa', n: 'Rose', k: 'tattoo', c: 'J'}, {id: 'bbbbbbbb', n: 'Old hair', k: 'hair', c: 'L'}, {id: 'cccccccc', n: 'Rainbow Buzz Cut', k: 'hair', c: 'npc'},
      {id: 'dddddddd', n: 'Copper', k: 'colour', c: 'npc'}, {id: 'eeeeeeee', n: 'Skull', k: 'tattoo', c: 'npc'}]};
  MC.ref.f = s.applied;
  h = mcBlock(s, 'lucia');
  for (const x of ['data-mc-q', 'data-act="mc-rand"', 'data-mc-model', 'data-mc-modeltxt', 'data-act="mc-nhair"', 'data-act="mc-ncol"', 'data-act="mc-drop" data-id="11111111"', MC_WARN, MC_MINE])
    assert.ok(h.includes(x), x);
  assert.ok(!h.includes('expcodes') && !h.includes('My Mods'));
  assert.ok(h.includes('<option value="072b3ff4">Jason (player_jason)</option>') && !h.includes('<option value="d058819f"'));
  // picks: a kit added, a kit taken off, an NPC hairstyle in place of the one worn, the model
  mcAct(btn('mc-add', {id: 'aaaaaaaa', n: 'Rose'}));
  mcAct(btn('mc-drop', {id: '11111111'}));
  mcAct(btn('mc-nhair', {id: 'cccccccc', n: 'Rainbow Buzz Cut'}));
  assert.deepEqual(d.mmChar.lucia, {add: {aaaaaaaa: 'Rose', cccccccc: 'Rainbow Buzz Cut'}, drop: {'11111111': 'Shirt', bbbbbbbb: 'Old hair'}});
  listeners.change[0]({target: {matches: q => q === '[data-mc-model]', value: '072b3ff4'}});
  assert.deepEqual(d.mmChar.model, {id: '072b3ff4', name: 'Jason'});
  assert.equal(mcCount(d.mmChar), 5);
  const e = mcEdit(d.mmChar);
  assert.deepEqual(e, {experimental: true, lucia: {add: ['aaaaaaaa', 'cccccccc'], drop: ['11111111', 'bbbbbbbb']}, model: '072b3ff4'});
  assert.equal(mcCount(mcFromApplied(e)), 5);
  assert.deepEqual(mcEdit(mcFromApplied(e)), e);
  const rv = mcReview(d.mmChar, 'f');
  assert.deepEqual(rv.map(x => x.label), ['Character glitch, put on (Lucia)', 'Character glitch, put on (Lucia)', 'Character glitch, taken off (Lucia)', 'Character glitch, taken off (Lucia)', 'Player model swap']);
  assert.deepEqual(rv.at(-1), {label: 'Player model swap', value: 'Lucia', newValue: 'Jason'});
  // typed: a hash as it is, a name through joaat; the typed model
  typed = '0xABCDEF01'; mcAct(btn('mc-hash'));
  assert.equal(d.mmChar.lucia.add.abcdef01, '0xABCDEF01');
  typed = 'cs_andy'; mcAct(btn('mc-model'));
  assert.equal(d.mmChar.model.id, mmJoaat('cs_andy'));
  // Experimental off again: the staged picks stay listed and can be taken back, nothing new can be picked
  EXP = false;
  h = mcBlock(s, 'lucia');
  assert.ok(h.includes('data-act="mc-unadd" data-id="aaaaaaaa"') && h.includes('data-act="mc-undrop" data-id="11111111"') && h.includes('data-act="mc-unmodel"'));
  assert.ok(h.includes(MC_WARN) && !h.includes('data-mc-q'));
  assert.ok(mcBlock(s, 'jason').includes('Picks for Lucia are staged too'));
  mcAct(btn('mc-add', {id: 'eeeeeeee', n: 'Skull'}));
  assert.equal(d.mmChar.lucia.add.eeeeeeee, undefined);
  listeners.change[0]({target: {matches: q => q === '[data-mc-model]', value: ''}});
  assert.ok(d.mmChar.model);
  mcAct(btn('mc-unadd', {id: 'aaaaaaaa'}));
  mcAct(btn('mc-undrop', {id: '11111111'}));
  mcAct(btn('mc-unmodel'));
  assert.deepEqual(Object.keys(d.mmChar.lucia.add).sort(), ['abcdef01', 'cccccccc']);
  assert.equal(d.mmChar.model, undefined);
  mcAct(btn('mc-clear')); mcAct(btn('mc-undrop', {id: 'bbbbbbbb'}));
  assert.equal(d.mmChar, undefined);                     // the last pick gone: no mmChar left in the draft
  assert.equal(mcCount(undefined), 0); assert.equal(mcCount({lucia: 'x', jason: {add: []}}), 0);
  assert.deepEqual(mcEdit({}), {experimental: true});
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PageBlock(unittest.TestCase):
    def test_block_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('ok', r.stdout)

    def test_syntax(self):
        r = subprocess.run(['node', '--check', str(UI)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(r.returncode, 0, r.stderr)


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')
        cls.block = cls.app[cls.app.index("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"):cls.app.index('  // ---- Experimental options: one switch')]

    def _fn_body(self, name):
        i = self.app.index('function %s(' % name)
        return self.app[i:self.app.index('\n  function ', i + 1)]

    def test_every_button_has_a_handler(self):
        handled = set(re.findall(r"'(mc-[a-z]+)'", self.block))
        rendered = set(re.findall(r'data-act="(mc-[a-z]+)"', self.block))
        self.assertIn('mc-add', rendered)
        self.assertEqual(sorted(rendered - handled), [])
        self.assertIn("if (a.startsWith('mc-')) { mcAct(b); return; }", self.app)

    def test_draft_machinery(self):
        a = self.app
        self.assertIn("if (a.mmChar && typeof a.mmChar === 'object') { const m = mcFromApplied(a.mmChar); if (m) d.mmChar = m; }", a)
        self.assertIn('...(mcCount(d.mmChar) ? {mmChar: mcEdit(d.mmChar)} : {}),', a)
        self.assertIn('+ fiCount(d.fixInventory) + mcCount(d.mmChar)', a)
        self.assertIn("+ (e?.mmChar ? '|mc' + stable(e.mmChar) : '')", a)      # an edit without it keeps its old key
        self.assertIn("'removeClothes', 'gunGear', 'mmChar']", a)
        self.assertIn('+ bbCount(d.barber) + mcCount(d.mmChar)', a)
        self.assertIn('.concat(mcReview(d.mmChar, s.file))', a)
        self.assertIn("mmChar: 'Wardrobe and gear'", a)
        self.assertIn('!bbCount(d.barber) && !d.mmChar\n      && !d.charLooks', a)   # (1.58.0: the look, nails and bank cleanup follow)
        self.assertIn('${mcBlock(s, who)}', self._fn_body('wdToolsStage'))
        self.assertIn('d.mmChar?.model', self._fn_body('wdToolsCount'))
        self.assertIn("save_wardrobe_experimental_off: 'Character glitches are experimental", a)
        self.assertIn('|wardrobe_experimental_off|', a)
        self.assertIn('save_glitch_no_looks:', a)
        self.assertIn('|look_layout|glitch_no_looks)$', a)
        self.assertIn("${go('tools', 'Tools & hair')} <span>(Character glitches)</span>", self._fn_body('wdExpPanel'))

    def test_gated(self):
        self.assertIn("if (!MC_UNDO.has(a) && !wdExp()) return;", self.block)
        self.assertIn("if (!s || !wdExp()) return;", self.block)
        self.assertIn("const o = {experimental: true};", self.block)
        self.assertNotIn('mm-hq', self.block)              # nothing from the fork's high-quality pack
        self.assertNotIn('—', self.block)

    def test_credit(self):
        self.assertIn("['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',", self.app)   # 11 Dec: the in-app Credits entry is the one place
        self.assertNotIn('expcodes', self.block[self.block.index('const MC_BADGE'):self.block.index('const MC_WARN')])
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertEqual(credits.count('Character glitches'), 2)
        self.assertEqual(credits.count('`engine/mmchar.py`'), 2)
        head = (ROOT / 'engine' / 'mmchar.py').read_text('utf-8').split('"""')[0]
        self.assertTrue(head.startswith('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.\n'))
        self.assertIn('expcodes', head)
        self.assertIn('GPL-3.0', head)
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        i = css.index("/* EXPCODES' FORK: Character glitches")
        self.assertIn('expcodes', css[i:css.index('*/', i)])
        self.assertIn('.mc-ntile', css)
        self.assertNotIn('mm-refresh', css)

    def test_strings_in_all_thirteen_languages(self):
        consts = dict(re.findall(r"const (MC_MINE|MC_WARN|MC_OFF) = '((?:[^'\\]|\\.)*)'", self.block))
        new = [consts['MC_MINE'], consts['MC_WARN'], consts['MC_OFF'], 'Character glitches', 'Player model swap', 'Player model swap:',
               'Undo the model swap', 'Random glitch', 'More random', 'Nothing added yet', 'Add as typed', 'Use typed', 'Hairstyles',
               'Hair colours', 'Keep it', 'Both', 'Not in the story', 'The save loads in as:',
               'The game may spawn that model, ignore it, refuse the save or crash. Only this one number changes.',
               'Search: tattoo, hair, jacket, a name, or type a hash', 'or any model name / hash', 'NPC hair and colour', '3 unique tattoos',
               'Character glitch, put on (Lucia)', 'Character glitch, taken off (Jason)',
               'Character glitches are experimental: turn on Experimental options at the top of Wardrobe and gear first.',
               'Character glitches found no look of this character in this save that it can change, so nothing was put on. Play past the start of the Prologue, save in the game and download the save again.',
               'Put any look piece on a character, or swap the player model:', '(Character glitches)',
               'Puts any look piece on Lucia: Jason’s tattoos and clothes, hair other characters wear. It goes into every one of her looks. A hairstyle added replaces her hair (not tested in the game yet).',
               'Puts any look piece on Jason: Lucia’s tattoos and clothes, hair other characters wear. It goes into every one of his looks. A hairstyle added replaces his hair (not tested in the game yet).',
               'A hairstyle or colour picked here takes the place of the one worn now. Pictures are Save Garage’s own 3D shots of the hair where it has one. Colours are close guesses from their names.']
        templ = ['What Lucia wears now ({0})', 'What Jason wears now ({0})', 'Put on all unique tattoos ({0})', 'Put on all tattoos ({0})',
                 'Remove all added ({0})', 'Unique tattoos ({0}): click one to put it on',
                 'NPC looks: {0} hairstyles, {1} hair colours, {2} tattoos the story doesn’t sell']
        for s in new:
            self.assertIn(s, self.app)
            self.assertNotIn('—', s)
        for s in templ:                                     # in the page with a number where {n} is
            self.assertTrue(re.search(re.escape(s).replace(r'\{0\}', '.+').replace(r'\{1\}', '.+').replace(r'\{2\}', '.+'), self.app.replace('${', '')), s)
        engine = (ROOT / 'engine' / 'mmchar.py').read_text('utf-8')
        for s in ('Character glitch (%s)', "'Player model swap'", '%d kits taken off'):
            self.assertIn(s, engine)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new + templ + ['Character glitch (Lucia)', 'Character glitch (Jason)', '{0} kits taken off']:
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotEqual(d[s], s, (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[s])), sorted(re.findall(r'\{\d\}', s)), (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
