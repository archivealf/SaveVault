# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0, three asks from the Discord scan of 10 to 13 Dec 2026 (dev_scratch/qol_161.md):

  * the Autosave picked by mistake (about 8 players): where a save is chosen the manual saves come first and the
    Autosave last with the badge "Autosave: loaded with Continue"; the first edit of an Autosave shows a one-time tip
    that a manual save is safer, with Copy these edits to a manual save (the edits only: the engine has no path that
    copies the Autosave into a manual slot). The save the page opens after a download stays as it was (page_order);
  * "inventory full" after adding every gun or part (hvll): the refusal names what takes the slots (clothing, guns with
    their kits and parts; app.py item_limit_groups from invslots.status) and points to Weapon parts as well as Tools &
    hair; Add guns has the Wardrobe's Inventory slots tile (used of the most Save Garage writes);
  * "Can I close Save Garage?" (about 6 players): the decrypt, encrypt and queue cards say that it can be closed, the
    PS5 save untouched and the download kept, only where that is so (never a send-back, a pairing or a download still
    copying). All in 14 languages."""
import json
import pathlib
import re
import shutil
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript
import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import invslots
import items
import money as M
import test_outfits as T
from test_invcap_1571 import fill

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402

JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CLOSE = 'You can close Save Garage. Your PS5 save is untouched, and your download stays on this PC.'
CLOSE_WAIT = ('You can close Save Garage safely, nothing is lost: your PS5 save is untouched and your download stays on '
              'this PC. But you’ll lose your place in the wait and have to start it again.')   # ps5changed-162
SHE = ('To make room, remove owned clothing she doesn’t use (Wardrobe and gear, Tools & hair), take items out from under '
       'her guns (Weapon parts, What this gun has in this save), or pick fewer items.')
HE = ('To make room, remove owned clothing he doesn’t use (Wardrobe and gear, Tools & hair), take items out from under '
      'his guns (Weapon parts, What this gun has in this save), or pick fewer items.')
GROUPS = 'Clothing takes {0} of them, and guns with their kits and parts take {1}.'
KEYS = ('Autosave: loaded with Continue', 'Tip: a manual save is safer to edit and load.',
        'The game writes over the Autosave as soon as it saves again, so edits to it are easy to lose. In the game, make a '
        'manual save (pause menu, Game, Save), then open that save here and make your edits. Load it from Load Game.',
        'Adding all of these items would take this character past Save Garage’s safe limit. That limit isn’t the free slots '
        'the game shows. It’s the most items the game is known to save safely, plus a little room, so your save still loads. '
        'To stay under it, remove owned clothing the character doesn’t use (Wardrobe and gear, Tools & hair), take items out '
        'from under their guns (Weapon parts, What this gun has in this save), or pick fewer items.',
        'Remove owned clothing or gun parts the character doesn’t use, or pick fewer items.', 'Open Weapon parts',
        GROUPS, SHE, HE, CLOSE)


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


def line(a):
    i = JS.index(a)
    return JS[i:JS.index('\n', i) + 1]


def node(script):
    if not shutil.which('node'):
        raise unittest.SkipTest('node not installed')
    out = nodescript.run(['node', '-e', script], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


STUBS = r"""
const nf = new Intl.NumberFormat('en-US');
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => `<i data-i="${id}"></i>`;
"""


class Engine(unittest.TestCase):
    """item_limit's detail with what takes the character's slots, from the save as it was."""

    @classmethod
    def setUpClass(cls):
        cls.b = fill(T.save(lucia=T.own_outfit(), lucia_owned=T.OWN))

    def test_groups_in_the_detail(self):
        try:
            items.add_pocket_rows(self.b, 'lucia', [0x20000001])
            self.fail('no refusal')
        except fl.FeatureError as e:
            self.assertEqual(str(e), 'item_limit')
            detail = e.detail
        g = invslots.status(self.b)['lucia']['groups']
        out = app.item_limit_groups(self.b, detail)
        self.assertEqual(out, '%s; clothing %d, weapons %d' % (detail, g['clothing'], g['weapons']))
        self.assertTrue(out.startswith('lucia: 5891 in use, 1 to add, at most 5891'))

    def test_left_as_it_was(self):
        d = 'lucia: 10 in use, 1 to add, at most 5792'
        self.assertEqual(app.item_limit_groups(b'not a save', d), d)            # an inventory that can't be read
        self.assertEqual(app.item_limit_groups(self.b, 'inventory 3: 1 in use'), 'inventory 3: 1 in use')
        self.assertEqual(app.item_limit_groups(self.b, ''), '')

    def test_wired(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("        if str(e) == 'item_limit':\n            detail = item_limit_groups(orig, detail)\n"
                      "        raise Fail('save_' + str(e), detail,", src)                       # Save edits
        self.assertIn("more = item_limit_groups(b, more)", src)                                   # the preview

    def test_the_open_save_after_a_download_is_unchanged(self):
        """Only the lists are ordered manual first: the page still opens (and decrypts first) what it did."""
        self.assertEqual(app.page_order(['sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0004']),
                         ['sdimg_sce_sdmemory', 'sdimg_SAVEDATASARC0004', 'sdimg_SAVEDATASARC0001'])
        self.assertIn("return [...(st.slots || [])].sort((a, b) => (b.file === 'sdimg_sce_sdmemory') - (a.file === 'sdimg_sce_sdmemory') || b.file.localeCompare(a.file));", JS)


class InventoryFull(unittest.TestCase):
    def test_problem_card_names_clothing_and_guns(self):
        import test_problem_cards as PC
        out = PC.node("const f = d => { const p = problemOf({code: 'save_item_limit', detail: d}); return {why: p.why, fix: p.fix, fix2: p.fix2, steps: p.steps}; };"
                      "console.log(JSON.stringify([f(%s), f(%s), f('jason: 4000 in use, 2000 to add, at most 5792; clothing 10, weapons 3200')]));"
                      % (json.dumps(M.item_detail('lucia', 5492, 400) + '; clothing 3200, weapons 950'), json.dumps(M.item_detail('lucia', 5492, 400))))
        self.assertEqual(out[0]['why'], 'Lucia has 5,492 items. This edit adds 400, and Save Garage writes at most 5,792 for her. '
                                        'Clothing takes 3,200 of them, and guns with their kits and parts take 950. ' + SHE)
        self.assertEqual(out[1]['why'], 'Lucia has 5,492 items. This edit adds 400, and Save Garage writes at most 5,792 for her. ' + SHE)
        self.assertTrue(out[2]['why'].endswith('guns with their kits and parts take 3,200. ' + HE))
        self.assertEqual(out[0]['fix']['go'], {'tab': 'wardrobe', 'wd': 'tools'})
        self.assertEqual(out[0]['fix2'], {'go': {'tab': 'wardrobe', 'wd': 'gear'}, 'label': 'Open Weapon parts'})
        self.assertIn('Remove owned clothing or gun parts the character doesn’t use, or pick fewer items.', out[0]['steps'])

    def test_other_places_pass_the_groups(self):
        self.assertIn('const why = il ? itemFullText(il.who, il.have, il.add, il.cap, true, il.cars, il.groups)', JS)   # the preview
        self.assertIn("who === 'lucia' && gaEstimate(s.file).rows > 0, slotGroups(s.file, who)))", JS)                # the Wardrobe's HUD
        self.assertIn("gaEstimate(s.file).rows > 0, slotGroups(s.file, 'lucia')))", JS)                               # the Garage's
        self.assertIn("const slotGroups = (file, who) => S.items[file]?.slots?.[who]?.groups || null;", JS)
        self.assertIn("take items out from under their guns (Weapon parts, What this gun has in this save)", JS)    # ERR

    def test_gun_meter(self):
        src = (STUBS + line('  const ITEM_SEEN') + line('  const itemTested') + line('  const itemCap')
               + between('  const hudBar =', '  // what takes a character') + between('  const gunModeList =', '  const gunSum =')
               + between('  function gunSlots(', '  function gunsSection(') + r"""
let LS = null;
const luciaSlots = () => LS, jasonSlots = () => null;
const c = {key: 'lucia', items: 5400, offered: [{id: 'a', rows: 4}, {id: 'b', rows: 6}], experimental: [], copyable: [], legendary: []};
const G = {itemMax: 5492, itemHeadroom: 300, itemLimit: 4095};
const out = {none: gunSlots('f', c, {}, G), two: gunSlots('f', c, {lucia: ['a', 'b']}, G)};
LS = 5790; out.withWardrobe = gunSlots('f', c, {lucia: ['a']}, G);
out.problem = gunSlots('f', {key: 'jason', problem: 'guns_layout'}, {}, G);
out.meter = gunMeter('f', c, {}, G);
console.log(JSON.stringify(out));""")
        out = node(src)
        self.assertIn('Inventory slots', out['none'])
        self.assertIn('5,400 of 5,792', out['none'])
        self.assertIn('392 free', out['none'])
        self.assertIn('5,410 of 5,792', out['two'])
        self.assertIn('5,794 of 5,792', out['withWardrobe'])               # the Wardrobe's picks count too: over
        self.assertIn('is-over', out['withWardrobe'])
        self.assertEqual(out['problem'], '')
        self.assertIn('data-gun-meter="lucia"', out['meter'])
        self.assertIn('${gunMeter(s.file, c, picks, G)}${pb}${ctl}', JS)
        self.assertIn('if (meter) meter.innerHTML = gunSlots(s.file, c, d.guns, S.detail[s.file]?.guns);', JS)
        self.assertIn('      slotsTile(slots, cap, X.limit, Math.min(X.limit, tested)),', JS)          # the Wardrobe's, the same tile
        self.assertIn('.ga-hud.gun-slots {', CSS)


class Autosave(unittest.TestCase):
    def test_lists_put_the_autosave_last(self):
        src = (STUBS + "const isAuto = s => s.file === 'sdimg_sce_sdmemory';\n" + line('  const label = s => isAuto(s)')
               + line('  const slotTag =') + between('  const AUTO_TAG =', '  // 1.60.0 (staff, kidsonyerks') + r"""
const list = [{file: 'sdimg_sce_sdmemory', inner: 'memory.dat'}, {file: 'sdimg_SAVEDATASARC0004', inner: 'SARC0004'}, {file: 'sdimg_SAVEDATASARC0001', inner: 'SARC0001'}];
console.log(JSON.stringify({order: manualFirst(list).map(x => x.file), auto: pickTag(list[0]), manual: pickTag(list[1])}));""")
        out = node(src)
        self.assertEqual(out['order'], ['sdimg_SAVEDATASARC0004', 'sdimg_SAVEDATASARC0001', 'sdimg_sce_sdmemory'])
        self.assertEqual(out['auto'], '<span class="slot-tag is-auto">Autosave: loaded with Continue</span>')
        self.assertEqual(out['manual'], '<span class="slot-tag">Manual save 5</span>')
        self.assertIn('${manualFirst(sortedSlots(st)).map(x => `', JS)                                  # the Edit step's row
        # a download's list (retrydec-161 moved it into autoLast, used for its decrypted and waiting saves alike)
        self.assertIn("const autoLast = list => [...list.filter(n => n !== 'memory.dat'), ...list.filter(n => n === 'memory.dat')];", JS)
        self.assertIn("const names = autoLast(Object.keys(slots || {}))", JS)

    def test_one_time_tip(self):
        src = (STUBS + "const isAuto = s => s.file === 'sdimg_sce_sdmemory';\nconst S = {};\nconst store = {};\n"
               "globalThis.localStorage = {getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }};\n"
               + between('  const AUTO_HINT_KEY', '  // the whole save after the Wardrobe and Garage picks') + r"""
const out = {first: autoHintOn(), again: autoHintOn(), stored: store['save-garage-autosave-hint']};
S.autoHint = null; out.nextPage = autoHintOn();                // the page opened again: seen already
out.withManual = autoHint({slots: [{file: 'sdimg_sce_sdmemory'}, {file: 'sdimg_SAVEDATASARC0001'}]});
out.alone = autoHint({slots: [{file: 'sdimg_sce_sdmemory'}]});
console.log(JSON.stringify(out));""")
        out = node(src)
        self.assertEqual((out['first'], out['again'], out['stored'], out['nextPage']), (True, True, '1', False))
        self.assertIn('Tip: a manual save is safer to edit and load.', out['withManual'])
        self.assertIn('data-act="copy-open-manual"', out['withManual'])
        self.assertIn('data-act="auto-hint-ok"', out['withManual'])
        self.assertNotIn('copy-open-manual', out['alone'])
        self.assertIn("    const auto = st.localEdit || big ? '' : isDirty && isAuto(s) && autoHintOn() ? autoHint(st)", JS)
        self.assertIn("    if (a === 'auto-hint-ok') { S.autoHint = false; renderPending(); return; }", JS)


class CloseOk(unittest.TestCase):
    def run_cases(self):
        src = (STUBS + r"""
let S = {state: null}, XBOX = false, HERE = true;
const xboxUI = () => XBOX, onThisComputer = () => HERE;
""" + between('  const CLOSE_OK =', '\n  // Save edits under way, in the bar') + r"""
const st = (more) => ({hasSession: true, localEdit: false, ...more});
const say = (job, failed, state) => { S.state = state || st(); return !!closeOk(job, failed); };
const out = {
  decrypting: say({kind: 'download', stage: 'decrypting'}),
  decryptLine: say({kind: 'download', stage: 'line_wait', line: {lane: 'crypto'}}),
  transferLine: say({kind: 'download', stage: 'line_wait', line: {lane: 'transfer'}}),
  keyQueue: say({kind: 'download', stage: 'key_queue_wait', queue: {}}),
  downloading: say({kind: 'download', stage: 'downloading'}),
  decryptFailed: say({kind: 'download', error: {code: 'decrypt_failed'}}, true),
  downloadFailed: say({kind: 'download', error: {code: 'console_timeout'}}, true),
  saveWaiting: say({kind: 'patch', crypto: {f: {status: 'queued'}}}),
  saveQuick: say({kind: 'patch', stage: 'patching'}),
  saveFailed: say({kind: 'patch', error: {code: 'garlic_unavailable'}}, true),
  saveRefused: say({kind: 'patch', error: {code: 'save_item_limit'}}, true),
  prepLine: say({kind: 'send-prep', line: {lane: 'crypto'}}),
  sendBack: say({kind: 'upload', crypto: {f: {}}, line: {lane: 'transfer'}}),
  sendFailed: say({kind: 'upload', error: {code: 'garlic_unavailable'}}, true),
  pairing: say({kind: 'pair', queue: {}}),
  fileOnItsOwn: say({kind: 'patch', crypto: {f: {}}}, false, st({localEdit: true})),
  xboxCloud: say({kind: 'patch', crypto: {f: {}}}, false, st({xboxCloudSession: true})),
};
XBOX = true; out.xbox = say({kind: 'patch', crypto: {f: {}}}); XBOX = false;
HERE = false; out.phone = say({kind: 'patch', crypto: {f: {}}}); HERE = true;
S.state = st(); out.line = closeOk({kind: 'download', stage: 'decrypting'});
out.slot = closeOkSlot({file: 'sdimg_SAVEDATASARC0001'}); out.xboxSlot = closeOkSlot({file: 'x', xboxContainer: 'c'});
console.log(JSON.stringify(out));""")
        return node(src)

    def test_said_only_where_it_is_so(self):
        out = self.run_cases()
        yes = ('decrypting', 'decryptLine', 'decryptFailed', 'saveWaiting', 'saveFailed', 'prepLine')
        no = ('transferLine', 'keyQueue', 'downloading', 'downloadFailed', 'saveQuick', 'saveRefused', 'sendBack', 'sendFailed',
              'pairing', 'fileOnItsOwn', 'xboxCloud', 'xbox', 'phone')
        self.assertEqual({k: out[k] for k in yes + no}, {**dict.fromkeys(yes, True), **dict.fromkeys(no, False)})
        # ps5changed-162 (#445): a waiting card says closing gives up the place in the wait; CLOSE stays on failure cards
        self.assertEqual(out['line'], '<p class="note close-ok">%s</p>' % CLOSE_WAIT)
        self.assertEqual(out['slot'], out['line'])
        self.assertEqual(out['xboxSlot'], '')

    def test_wired(self):
        for s in ('            ${cryptoLines(job)}\n            ${closeOk(job)}\n',
                  "|' + (job.error?.code || ''))\n            + closeOk(job, true);",
                  '${cryptoLines(job)}${closeOk(job)}<div class="detail">${stageList(job)}</div>',      # Save edits, in the bar
                  "      + closeOk({kind: 'patch', error: err}, true);",
                  "fixHtml: `<button class=\"btn small primary\" type=\"button\" data-act=\"decrypt-slot\" data-file=\"${esc(s.file)}\">${ic('refresh')}Try again</button>`}) + closeOkSlot(s);",
                  "    return loading('Decrypting this save…') + closeOkSlot(s) + noPlaySlot(s);"):     # ps5changed-162
            self.assertIn(s, JS)
        # the line's own card keeps saying how long it holds a place (saveline.RESUME_FOR): 5 minutes
        self.assertIn('Your place is kept, even if you restart Save Garage within 5 minutes.', JS)
        import saveline
        self.assertEqual(saveline.RESUME_FOR, 300)


class Words(unittest.TestCase):
    def test_every_language(self):
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertEqual(sorted(re.findall(r'\{\d\}', k)), sorted(re.findall(r'\{\d\}', d[k])), (code, k))
        page = JS.replace('${itemNum(groups.clothing || 0)}', '{0}').replace('${itemNum(groups.weapons || 0)}', '{1}')
        for k in KEYS:
            self.assertIn(k, page)                                       # the page's own words, as the files have them

    def test_no_em_dash_in_the_new_code(self):
        for a, b in (('  const AUTO_TAG =', '  // 1.60.0 (staff, kidsonyerks'), ('  const AUTO_HINT_KEY', '  // the whole save after'),
                     ('  const CLOSE_OK =', '  // Save edits under way'), ('  function gunSlots(', '  function gunsSection(')):
            self.assertNotIn('—', between(a, b))


if __name__ == '__main__':
    unittest.main()
