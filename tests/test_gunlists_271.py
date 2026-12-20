"""One Standout weapons list (1.57.0, GitHub #271, LukaJanky). The Guns tab had the same reward and ex-con weapons in two
lists, Standout weapons (guns.py STANDOUT WEAPONS: the game's pickup, both characters) and Legendary weapons (LEGENDARY
WEAPONS EQUIPPED: one character, in use on its gun, the write vyriith tested on a PS5), and Character and edition
weapons (1.57.0) listed them a third time. Now:
- guns.read()['standoutList'] lists each of them once, with the ways it can be added: the PS5-tested write first
  (both / lucia / jason), the pickup only where that write can't give it (Gil's Kalinga .50, the Soldier's Combat
  Knife); what both characters have is counted, not listed;
- Character and edition weapons no longer lists them, and DWNPLY's K17 and Donnie's H&L .38 stay there;
- every way is a choice guns.apply already took, and the page sends exactly that choice: the bytes written are the
  same as before this change (digests made with the engine of main before it, 157ff8f3, and of v1.56.0, which
  agree);
- saves edited with 1.56.0 either way read as having the weapon, so it isn't offered again;
- the page: one section, the Who gets it menu, the strings in all 14 languages, no em dash."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import guns
import items
import money as M
import savedit
from test_guns_copy_recipes import col, make_save
from test_guns_keep_rewards import reward_save
from test_guns_standout import K_AW, K_CNT, K_IDS, LYLE, OTHER_AWARDS, RIDE_FREE, pickup_save, player
from test_variant_unlock_states import A, B, C, D, unlock_section
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
GIL, KALINGA, KALINGA_KS = 0x64572c77, 0x29eb8ae0, 0xe21f83c8
LITTLE_FRIEND, CURSED = 0x555e2464, 0xb8c92e0f
DONNIE, DWNPLY = 0xd6587a06, 0x520e3438


def kalinga_save():
    """pickup_save's shape, with both characters holding the Kalinga .50 (one kit in use) instead: Gil's Kalinga .50
    can then be added as a pickup."""
    kit = [(-1, fl.joaat('weaponkit_pistol_fiftycal_001'), KALINGA_KS, 1, True)]
    lw = [(KALINGA, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['lucia'], kit)]
    jw = [(KALINGA, guns.OWNED_SLOT, 'container', 0, guns.INVENTORY_ID['jason'], kit)]
    s = fl.Save(make_save(lucia_w=lw, jason_w=jw, comp_weapons=[fl.joaat('weaponspec_pistol_fiftycal_default')]))
    out = []
    for e, t in zip(s.ents, s.secs):
        if e[0] == M.SEC_INV:
            pl = json.loads(t)
            for inv in pl[fl.CODE][fl.key(M.SEC_INV)][guns.K_INVS][:2]:
                inv[K_AW] = {K_IDS: col('int_array', OTHER_AWARDS), K_CNT: col('int_array', [1] * len(OTHER_AWARDS))}
            t = json.dumps(pl, separators=(',', ':')).encode()
        out.append((e[0], t))
    out += [(A, unlock_section(A, 0, [(GIL, 0)])), (B, unlock_section(B, 1, [])), (C, unlock_section(C, 2, [])),
            (D, unlock_section(D, 3, []))]
    return synth.container(out + player(fl.joaat('player_jason')))


def way_choice(way, kid):
    """The guns choice the page's swSet makes for one weapon picked one way (ui/app.js)."""
    if way == 'pickup':
        return {'standout': [kid]}
    return {'legendary': {w: [kid] for w in ('lucia', 'jason') if way in (w, 'both')}}


SAVES = {'reward': reward_save, 'pickup': pickup_save, 'kalinga': kalinga_save}
# (save, the page's way, weapon) -> sha256 of savedit.apply(save, {'guns': way_choice(way, weapon)}), the saves built
# with PYTHONHASHSEED=0 (reward_save's compendium list follows the string hash order), made with the engine of main just
# before this change (157ff8f3) and with 1.56.0's (v1.56.0): both gave these same digests
SAME_BYTES = {
    ('reward', 'jason', '555e2464'): '368f2928a45df1a4eabad5489abda04496ccc53d71cd25351c8b97d054aca5c6',
    ('reward', 'both', 'b45b016e'): 'dde074b2ac045996c86f1ccc67757f111d8e8fbcd2e545d898e4496b2fed091d',
    ('reward', 'lucia', 'b8c92e0f'): None,                                   # she has the Cursed Knife: not offered
    ('pickup', 'both', 'b45b016e'): '71e1879505669af7bc797ddf9af3ac2dcbd7c0eb010a594790500cd6119935f7',
    ('pickup', 'lucia', 'dd6a1fb3'): '47f4f93f5646eca56628a83b17bc6d97edb265e576f0da30913e95d76929a1ae',
    ('pickup', 'pickup', 'b45b016e'): '70361aa806324001a7eacf6f472f346c225c7010a6180820debc14283eb58c70',
    ('kalinga', 'pickup', '64572c77'): '0d90501cbb24bcbf3963466f7b955e0db878e9ac2e4f9fab9a6b419feed40e0a',
}
# the pickup of a weapon the PS5-tested write can give isn't offered any more, but a draft holding it ({standout: [...]})
# still sends it and it still writes the same
NOT_OFFERED = {('pickup', 'pickup', 'b45b016e')}


class OneList(unittest.TestCase):
    def test_each_weapon_once_and_not_under_character_and_edition_weapons(self):
        for name, mk in SAVES.items():
            G = guns.read(mk())
            L = G['standoutList']
            ids = [w['id'] for w in L['weapons']] + [w['id'] for w in L['left']]
            self.assertEqual(len(ids), len(set(ids)), name)
            self.assertEqual(len(ids) + L['owned'] + L['other'], len(guns.STANDOUT_KITS), name)
            self.assertEqual(guns.STANDOUT_KITS, set(guns.STANDOUT) | set(guns.LEGENDARY))
            for c in G['characters']:
                self.assertFalse({int(v['id'], 16) for v in c['variants']} & guns.STANDOUT_KITS, (name, c['key']))
        lucia = guns.read(make_save())['characters'][0]
        vids = {int(v['id'], 16) for v in lucia['variants']}
        self.assertTrue({DONNIE, DWNPLY} <= vids)                         # DWNPLY's K17 stays where it is
        self.assertEqual(len(lucia['variants']), sum(1 for e in items.VARIANTS if int(e['id'], 16) not in guns.STANDOUT_KITS))

    def test_ps5_tested_way_first_pickup_only_where_it_adds(self):
        L = guns.read(pickup_save())['standoutList']
        for w in L['weapons']:
            self.assertIn(w['way'], guns.STANDOUT_WAYS)
            self.assertEqual(w['way'], w['ways'][0])
            if int(w['id'], 16) in guns.LEGENDARY:
                self.assertNotIn('pickup', w['ways'], w['label'])
        lyle = next(w for w in L['weapons'] if w['id'] == 'b45b016e')
        self.assertEqual((lyle['ways'], lyle['ps5Tested'], lyle['has']), (['both', 'lucia', 'jason'], True, []))
        self.assertEqual(lyle['rows'], {'lucia': 1, 'jason': 1, 'both': 2})
        self.assertIn('64572c77', {w['id'] for w in L['left'] if w['state'] == 'needs_gun'})   # no Kalinga .50 here
        K = guns.read(kalinga_save())['standoutList']
        gil = next(w for w in K['weapons'] if w['id'] == '64572c77')
        self.assertEqual((gil['ways'], gil['way'], gil['story'], gil['rows']), (['pickup'], 'pickup', True, {'pickup': 2}))

    def test_one_character_has_it(self):
        L = guns.read(reward_save())['standoutList']                       # Lucia has the Little Friend and Cursed Knife
        lf = next(w for w in L['weapons'] if w['id'] == '555e2464')
        self.assertEqual((lf['ways'], lf['has'], lf['withGun']), (['jason'], ['lucia'], ['jason']))
        self.assertTrue(lf['ps5Tested'])
        self.assertEqual(L['other'], len(guns.STANDOUT_KITS) - len(L['weapons']) - L['owned'])
        self.assertEqual(L['owned'], 0)


DIGESTS = r"""
import hashlib, json, sys
sys.path.insert(0, %r)
import test_gunlists_271 as T, guns, savedit
out = {}
for (name, way, kid), want in T.SAME_BYTES.items():
    b = T.SAVES[name]()
    row = next((w for w in guns.read(b)['standoutList']['weapons'] if w['id'] == kid), None)
    ways = row['ways'] if row else []
    got = hashlib.sha256(savedit.apply(b, {'guns': T.way_choice(way, kid)})[0]).hexdigest() if want else None
    out['%%s %%s %%s' %% (name, way, kid)] = [ways, got]
print(json.dumps(out))
"""


class SameBytes(unittest.TestCase):
    def test_every_way_writes_what_it_wrote_before(self):
        import os
        import subprocess
        here = str(pathlib.Path(__file__).resolve().parent)
        r = subprocess.run([sys.executable, '-c', DIGESTS % here], capture_output=True, text=True, timeout=600,
                           env=dict(os.environ, PYTHONHASHSEED='0'))
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for (name, way, kid), want in SAME_BYTES.items():
            ways, dg = got['%s %s %s' % (name, way, kid)]
            if want is None:                                                # not a way this save offers
                self.assertNotIn(way, ways, (name, kid))
                continue
            if (name, way, kid) in NOT_OFFERED:                             # a draft from before still writes it
                self.assertNotIn(way, ways, (name, kid))
            else:
                self.assertIn(way, ways, (name, kid))
            self.assertEqual(dg, want, (name, way, kid))

    def test_pick_all_is_each_first_way(self):
        b = pickup_save()
        L = guns.read(b)['standoutList']['weapons']
        choice = {}
        for w in L:                                                         # the page's Pick all (sw-all)
            for k, v in way_choice(w['way'], w['id']).items():
                if k == 'standout':
                    choice.setdefault('standout', []).extend(v)
                else:
                    for who, ids in v.items():
                        choice.setdefault('legendary', {}).setdefault(who, []).extend(ids)
        out, log = savedit.apply(b, {'guns': choice})
        left = {w['id'] for w in guns.read(out)['standoutList']['weapons']}
        self.assertFalse(left & {w['id'] for w in L}, left)                 # every one picked is there now
        self.assertTrue(left <= {'%08x' % k for k in guns.STANDOUT_KITS if k not in guns.LEGENDARY}, left)   # the Kalinga .50 came
                                                                           # along, so Gil's can be picked up next
        labels = {e.get('label') for e in log}
        self.assertIn('Standout weapons added (Lucia)', labels)
        self.assertNotIn('Legendary weapons added (Lucia)', labels)


class EditedWith156(unittest.TestCase):
    """A save 1.56.0 wrote either way reads as having the weapon: it isn't offered again for whoever has it."""
    def test_pickup_written(self):
        out, _ = guns.apply(pickup_save(), {'standout': ['b45b016e']})
        L = guns.read(out)['standoutList']
        self.assertNotIn('b45b016e', {w['id'] for w in L['weapons']})
        self.assertEqual(L['owned'], 1)

    def test_legendary_for_one(self):
        out, _ = guns.apply(pickup_save(), {'legendary': {'jason': ['b45b016e']}})
        lyle = next(w for w in guns.read(out)['standoutList']['weapons'] if w['id'] == 'b45b016e')
        self.assertEqual((lyle['ways'], lyle['has']), (['lucia'], ['jason']))
        again, _ = guns.apply(out, way_choice('lucia', 'b45b016e'))
        self.assertEqual(guns.read(again)['standoutList']['owned'], 1)


class Page(unittest.TestCase):
    EN = ['Standout weapons', 'Who gets it', 'Lucia and Jason', 'Lucia', 'Jason', 'Lucia and Jason, as picking it up does',
          'The reward, ex-con and story weapons the game hands out for jobs, secrets and collectibles, such as Lyle’s H&L .38 and the Little Friend W-{0}, each listed once. Tick one, then pick who gets it.',
          'For Lucia, Jason, or both: it goes under that character’s gun and is put in use in place of the finish they had on it. That is the way tested on a PS5. A character without the gun gets the gun too. The parts, camos and platings on the gun’s own kit stay, only not in use: to put that kit back in use, open Wardrobe and gear, Weapon parts, pick the gun, and use What this gun has in this save.',
          'As picking it up does: Lucia and Jason both get it, the way the game writes a pickup, in use only for the character this save was made as. Offered only for the weapons the first way can’t give, such as Gil’s Kalinga .50. Not tested on a PS5 yet.',
          'Finishes you already have are never removed. Character and edition weapons, such as DWNPLY’s K17 and Donnie’s H&L .38, are in their own list above.',
          'Thanks to vyriith, whose PS5 test showed that a standout weapon shows up when it is the finish in use, and whose saves from just before and just after picking up Lyle’s H&L .38 showed how the game writes a pickup.',
          'Editions, story characters’ guns and shop finishes, such as Donnie’s H&L .38 and DWNPLY’s K17. Each goes under its gun, already unlocked, so the weapon locker equips it. Tested on a PS5 by Necrul with Donnie’s H&L .38 and DWNPLY’s K17. It is the same as picking one under Wardrobe and gear, Weapon parts.',
          'Reward and ex-con weapons, such as the Little Friend W-{0}, are under Standout weapons, with Experimental on, each listed once.',
          'Standout weapons (Lucia)', 'Standout weapons (Jason)', 'Standout weapons added (Lucia)', 'Standout weapons added (Jason)',
          'Standout weapons added (Lucia and Jason)', '{0} standout weapons picked.', '{0} standout weapons can be added.',
          'tested on a PS5', 'with the gun', 'story weapon']

    def cut(self, start, end):
        i = JS.index(start)
        return JS[i:JS.index(end, i)]

    def test_one_section(self):
        self.assertNotIn('function legendarySection(', JS)
        self.assertNotIn('data-keep="legendary"', JS)
        self.assertNotIn('`Legendary weapons added (', JS)
        self.assertIn("${variantsSection(s, G)}${expOn ? standout : ''}${armory}", JS)
        sec = self.cut('  function standoutSection(G, picks)', '  function setStandout(')
        self.assertIn('G?.standoutList', sec)
        self.assertIn("riskTag('experimental')", sec)
        self.assertIn('data-act="sw-all"', sec)
        item = self.cut('  const standoutItem = (g, way) =>', '  const standoutSum')
        self.assertIn('data-sw-who="${esc(g.id)}"', item)
        self.assertIn("aria-label=\"${esc(T('Who gets it'))}\"", item)
        self.assertIn("esc(T(SW_WAYS[k]))", item)
        self.assertIn("if ((el.dataset.sw && el.type === 'checkbox') || el.dataset.swWho) onStandout(el);", JS)
        self.assertIn('.weapons.guns li:not(.on) .sw-who { display: none; }', (ROOT / 'ui' / 'styles.css').read_text('utf-8'))

    def test_the_page_sends_the_same_keys(self):
        """swWay / swSet in node: each way is exactly way_choice's keys, and they read back as that way."""
        import shutil
        import subprocess
        if not shutil.which('node'):
            self.skipTest('node not here')
        body = self.cut('  const standoutPicks = g =>', '  const standoutItem = (g, way) =>')
        body += self.cut('  function setStandout(d, ids)', '  // a weapon ticked or not')
        body += self.cut('  const gunModeList = (picks, mode, who) =>', '  const gunTotalSlots')
        body += self.cut('  function setGunPick(d, mode, who, ids)', '  function onGun(el)')
        js = body + r"""
const out = {};
for (const way of ['both', 'lucia', 'jason', 'pickup', '']) {
  const d = {guns: {legendary: {lucia: ['aaaaaaaa']}, standout: ['b45b016e']}};
  swSet(d, 'b45b016e', way);
  out[way] = [JSON.parse(JSON.stringify(d.guns)), swWay(d.guns, 'b45b016e')];
}
console.log(JSON.stringify(out));
"""
        r = nodescript.run(['node', '-e', js], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for way in ('both', 'lucia', 'jason', 'pickup'):
            want = way_choice(way, 'b45b016e')
            leg = dict(want.get('legendary', {}))
            leg['lucia'] = ['aaaaaaaa'] + leg.get('lucia', [])
            self.assertEqual(got[way][0], {'legendary': leg, **({'standout': want['standout']} if 'standout' in want else {})}, way)
            self.assertEqual(got[way][1], way)
        self.assertEqual(got[''], [{'legendary': {'lucia': ['aaaaaaaa']}}, ''])

    def test_translated(self):
        for s in self.EN:
            self.assertNotIn('—', s)
        for f in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{f}.json').read_text(encoding='utf-8'))
            for s in self.EN:
                self.assertTrue(d.get(s), (f, s))
                self.assertNotIn('—', d[s])
                self.assertEqual(re.findall(r'\{\d\}', s), re.findall(r'\{\d\}', d[s]), (f, s))
        self.assertEqual(len(list((ROOT / 'ui' / 'i18n').glob('*.json'))), 15)


if __name__ == '__main__':
    unittest.main()
