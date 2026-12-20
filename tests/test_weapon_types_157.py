"""1.57.0 WEAPON TYPES (Discord, "Can someone help me please": a player asked how to add Donnie's revolver and couldn't
find it). Save Garage offered it as Donnie's H&L .38, but only under Wardrobe and gear, Weapon parts, after picking the
H&L .38, and a search for "revolver" found nothing.

Checked here:
- engine/weapontypes.py (tools/gen_weapontypes.py, from the game's item database): every weapon Save Garage offers has
  a type, and a weapon variant has its gun's (the H&L .38 and Donnie's H&L .38 are revolvers); the catalogue the page
  gets carries it ('wt') with the game's own words ('ww');
- the Guns tab (guns.read): every weapon it lists has a type, and its new Character and edition weapons list offers
  Donnie's H&L .38 and the other variants to both characters, marked tested where Necrul tested them on a PS5; the pick
  the page makes there is the pick Weapon parts makes, and on a save holding the H&L .38 it writes the kit under the gun
  and its unlock state 0 -> 15 (items.apply and weaponunlocks, as before), after which it is no longer offered;
- the page: the same type table as the engine, a type tag beside every weapon's name, one search over the Guns tab's
  lists (ui/garmentsearch.js) that finds Donnie's H&L .38 by "revolver", "Donnie", "story" or the localized word for
  revolver in each of the 14 languages, with English always working; the Wardrobe's search through the same words;
- every new text translated in all 14 languages, with no em dash."""
import json
import pathlib
import re
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import guns
import itemcatalog
import items
import weapontypes as wt
import weaponunlocks as wu
from test_guns_copy_recipes import make_save
from test_guns_standout import REVOLVER, pickup_save, unlock_states

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
DONNIE, DWNPLY = 0xd6587a06, 0x520e3438
GAMEFILES = pathlib.Path('/home/helm/sandbox/gamefiles')
CATALOG = GAMEFILES / 'work/itemdb/catalog_sp.zmt'
TEXT = GAMEFILES / 'out/text/data.rpf/data/lang/american_final.rpf'
WT_MORE = ['Handgun', 'Rifle', 'Explosive', 'Grenade']
TEXTS = [lab for lab, _ in wt.TYPES.values()] + WT_MORE + [
    'Search weapons, like “revolver” or “Donnie”', 'Search weapons', 'No weapon matches. Clear the search.',
    'Character and edition weapons',
    'Editions, story characters’ guns and shop finishes, such as Donnie’s H&L .38 and DWNPLY’s K17. Each goes under its '
    'gun, already unlocked, so the weapon locker equips it. Tested on a PS5 by Necrul with Donnie’s H&L .38 and DWNPLY’s '
    'K17. It is the same as picking one under Wardrobe and gear, Weapon parts.',   # 1.57.0 (#271): the rewards are under Standout weapons
    'A weapon variant needs its gun: one the character has, or one picked above in this edit.',
    'Already has every weapon variant offered here.', '{0} weapon variants can be added.', '{0} weapon variant can be added.',
    '{0} picked.', 'add the gun first', 'Also found under other guns:']


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


def entries(G):
    """Every weapon entry guns.read gives the page, with where it came from."""
    for c in G['characters']:
        for k in ('offered', 'owned', 'left', 'experimental', 'experimentalOwned', 'experimentalLeft', 'copyable',
                  'legendary', 'legendaryOwned', 'finishOnly', 'variants'):
            for e in c.get(k) or []:
                yield k, e
    for who, lst in G['notOffered'].items():
        for e in lst:
            yield 'notOffered', e
    for e in (G['standout'] or {}).get('weapons') or []:
        yield 'standout', e
    for k in ('weapons', 'left'):
        for e in (G.get('standoutList') or {}).get(k) or []:
            yield 'standoutList', e


class Types(unittest.TestCase):
    def test_every_weapon_has_a_type(self):
        for e in itemcatalog.ITEMS:
            if e['k'] == 'weapon':
                self.assertIn(wt.WEAPONS[int(e['id'], 16)][0], wt.TYPES, e['id'])
            elif e['k'] == 'weapon_kit':
                self.assertIn(wt.type_of(int(e['id'], 16), [int(g, 16) for g in e['g']]), wt.TYPES, e['id'])

    def test_from_the_item_database(self):
        J = guns.J
        self.assertEqual(wt.WEAPONS[REVOLVER], ('revolver', 'Double Action Revolver', 'H&L .38 Revolver'))
        self.assertEqual(wt.type_of(DONNIE, [REVOLVER]), 'revolver')
        self.assertEqual(wt.KITS[DONNIE], "Donnie's H&L .38 Revolver")
        for spec, t in (('weaponspec_smg_micro_default', 'smg'), ('weaponspec_launched_rpg_default', 'launcher'),
                        ('weaponspec_heavy_gpmg_default', 'machine_gun'), ('weaponspec_sniper_heavy_default', 'sniper_rifle'),
                        ('weaponspec_autorifle_assault_default', 'assault_rifle'), ('weaponspec_shotgun_pumpaction_default', 'shotgun'),
                        ('weaponspec_pistol_service_default', 'pistol'), ('weaponspec_thrown_grenade_default', 'thrown'),
                        ('weaponspec_melee_knife_default', 'melee'), ('weaponspec_melee_bat_metal', 'melee'),
                        ('weaponspec_launched_speargun_default', 'special'), ('weaponspec_special_flaregun_default', 'special')):
            self.assertEqual(wt.type_of(J(spec)), t, spec)

    def test_the_catalogue_carries_them(self):
        shown = {e['id']: e for e in items.catalog()['items']}
        for e in itemcatalog.ITEMS:
            if e['k'] == 'weapon' or (e['k'] == 'weapon_kit' and not e.get('b')):
                self.assertIn(shown[e['id']].get('wt'), wt.TYPES, e['id'])
        self.assertEqual(shown['d6587a06']['wt'], 'revolver')
        self.assertIn('Revolver', shown['d6587a06']['ww'])
        self.assertNotIn('wt', shown[next(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'clothing')])

    @unittest.skipUnless(CATALOG.exists() and TEXT.exists(), 'the game files are not on this machine')
    def test_generated(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_weapontypes.py'), '--catalog', str(CATALOG),
                            '--text', str(TEXT), '--check'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class GunsTab(unittest.TestCase):
    def test_every_listed_weapon_has_a_type(self):
        for b in (make_save(), pickup_save(unlocks=((DONNIE, 0),))):
            seen = 0
            for where, e in entries(guns.read(b)):
                self.assertIn(e.get('type'), wt.TYPES, (where, e.get('label')))
                seen += 1
            self.assertGreater(seen, 100)

    def test_donnie_is_listed(self):
        G = guns.read(make_save())                     # nobody has the H&L .38: listed, waiting for its gun
        for c in G['characters']:
            v = next(x for x in c['variants'] if x['id'] == 'd6587a06')
            self.assertEqual((v['label'], v['gun'], v['type'], v['hasGun'], v['ps5Tested'], v['story']),
                             ("Donnie's H&L .38", 'b0942fb7', 'revolver', False, True, True))
            self.assertEqual(v['name'], 'weaponspec_revolver_civilian_default')
            # 1.57.0 (#271): all but the reward, ex-con and story weapons, which the one Standout weapons list has
            self.assertEqual(len(c['variants']), sum(1 for e in items.VARIANTS if int(e['id'], 16) not in guns.STANDOUT_KITS))
            self.assertEqual({x['id'] for x in c['variants'] if x['ps5Tested']}, {'%08x' % k for k in wu.PS5_CONFIRMED})
        self.assertEqual(wu.PS5_CONFIRMED, {DONNIE, DWNPLY})

    def test_the_pick_writes_it_as_weapon_parts_does(self):
        b = pickup_save(unlocks=((DONNIE, 0),))         # both have the H&L .38, Donnie's kit at state 0
        G = guns.read(b)
        lucia = next(c for c in G['characters'] if c['key'] == 'lucia')
        v = next(x for x in lucia['variants'] if x['id'] == 'd6587a06')
        self.assertTrue(v['hasGun'])
        # the page's pick: d.items[wdKey(who, id, gun)] = {owner, item, gun}, sent as {'items': {'add': [...]}}
        out, log = items.apply(b, {'add': [{'owner': 'lucia', 'item': v['id'], 'gun': v['gun']}]})
        self.assertEqual(unlock_states(b)[DONNIE], 0)
        self.assertEqual(unlock_states(out)[DONNIE], 15)
        G2 = guns.read(out)
        lucia2 = next(c for c in G2['characters'] if c['key'] == 'lucia')
        self.assertNotIn('d6587a06', [x['id'] for x in lucia2['variants']])
        self.assertEqual(lucia2['variantsOwned'], lucia['variantsOwned'] + 1)
        jason2 = next(c for c in G2['characters'] if c['key'] == 'jason')
        self.assertIn('d6587a06', [x['id'] for x in jason2['variants']])
        self.assertTrue(any(e.get('what') == 'items' and e.get('step') == wu.FEATURE for e in log))

    def test_the_page_writes_the_same_pick(self):
        body = cut(JS, 'function onGunVariant(el)', 'function gvPrune(file)')
        self.assertIn('key = wdKey(who, id, gun)', body)
        self.assertIn('if (el.checked) d.items[key] = {owner: who, item: id, gun};', body)
        self.assertIn('else delete d.items[key];', body)            # 1.60.0 (#364): a full gun's pick takes its Replace off first
        wd = cut(JS, 'function wdSet(file, who, e, gun, on)', 'const WD_ADD_ALL_SKIP')
        self.assertIn('d.items[key] = {owner: who, item: e.id, ...(gun ? {gun} : {})};', wd)
        self.assertIn("if (el.dataset.gvar && el.type === 'checkbox') onGunVariant(el);", JS)
        sec = cut(JS, 'function gunsSection(s, d)', '// ---- weapon variants (1.57.0')
        self.assertIn('${gunFind()}', sec)
        self.assertIn('${variantsSection(s, G)}', sec)
        self.assertIn('data-gun-scope', sec)
        # a gun picked off takes the variants waiting for it with it, wherever a gun pick changes
        self.assertEqual(JS.count('gvPrune(s.file);'), 3)


NODE = r"""
globalThis.window = {};
const SG = require(%s), SGSearch = SG;
const DICTS = %s, LIST = %s;
let DICT = {};
const T = s => DICT[s] ?? s;
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
%s
const find = (q, list) => { const m = SG.compile(q); return list.filter(g => m.test(SG.prep(gunHay(g))) > 0).map(g => g.id); };
const out = {wt: WT, more: WT_MORE, tag: wtTag('revolver'), none: wtTag('nope'), langs: {}};
out.en = {revolver: find('revolver', LIST), donnie: find('Donnie', LIST), donnieRev: find("Donnie's revolver", LIST),
          story: find('story revolver', LIST), shotgun: find('shotgun', LIST), handgun: find('handgun', LIST)};
for (const [code, d] of Object.entries(DICTS)) {
  DICT = d;
  out.langs[code] = {local: find(d['Revolver'], LIST), english: find('revolver', LIST), tag: wtTag('revolver'),
                     types: Object.fromEntries(Object.keys(WT).map(t => [t, find(d[WT[t][0]], LIST.filter(g => g.type === t)).length]))};
}
console.log(JSON.stringify(out));
"""


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        G = guns.read(make_save())
        lucia = next(c for c in G['characters'] if c['key'] == 'lucia')
        cls.list = [e for _, e in entries(G) if e.get('id')]
        want = TEXTS + ['Story item', 'Edition or bonus']
        dicts = {code: {k: v for k, v in json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text('utf-8')).items() if k in want}
                 for code in LANGS}
        code = cut(JS, '  const WT = {', '  const OWNER = {')
        node = NODE % (json.dumps(str(ROOT / 'ui' / 'garmentsearch.js')), json.dumps(dicts, ensure_ascii=False),
                       json.dumps(cls.list), code)
        cls.out = json.loads(subprocess.run(['node'], input=node, capture_output=True, text=True, encoding='utf-8', check=True).stdout)
        cls.lucia = lucia

    def test_the_page_has_the_engine_types(self):
        self.assertEqual({k: v for k, v in self.out['wt'].items()}, {k: list(v) for k, v in wt.TYPES.items()})
        self.assertEqual(sorted({w for ws in self.out['more'].values() for w in ws}), sorted(WT_MORE))

    def test_revolver_finds_donnie(self):
        en = self.out['en']
        for k in ('revolver', 'donnie', 'donnieRev', 'story'):
            self.assertIn('d6587a06', en[k], k)
        self.assertIn('b0942fb7', en['revolver'])                  # the H&L .38 itself
        self.assertIn('b0942fb7', en['handgun'])
        self.assertNotIn('d6587a06', en['shotgun'])
        self.assertLessEqual({e['id'] for e in self.list if e['type'] == 'shotgun'}, set(en['shotgun']))

    def test_localized_search(self):
        for code in LANGS:
            r = self.out['langs'][code]
            self.assertIn('d6587a06', r['local'], code)            # the word for revolver in that language
            self.assertIn('d6587a06', r['english'], code)          # and English, always
            for t, n in r['types'].items():                       # each type's word finds its weapons
                self.assertEqual(n, sum(1 for e in self.list if e.get('type') == t), (code, t))

    def test_the_tag(self):
        self.assertEqual(self.out['tag'], '<span class="wtag" data-wt="revolver" data-no-i18n>Revolver</span>')
        self.assertEqual(self.out['none'], '')
        de = json.loads((ROOT / 'ui' / 'i18n' / 'de.json').read_text('utf-8'))
        self.assertIn('>%s<' % de['Revolver'], self.out['langs']['de']['tag'])

    def test_a_tag_beside_every_weapon_name(self):
        for fn, end in (('const gunTile = g =>', 'const gunItem ='), ('const gunItem = (who, g, on', '// 1.55.0 (guns.py NEW IN 1.55.0)'),
                        ('const standoutItem = (g, way) =>', 'const standoutSum'),
                        ('const variantItem = (file, who, v) =>', 'function variantsSection')):
            body = cut(JS, fn, end)
            self.assertRegex(body, r'\$\{wtTag\((g|v)\.type\)\}', fn)
            self.assertIn('data-gq="${esc(gunHay(', body, fn)
        wd = cut(JS, 'function wdListBody(s, list)', '// Clothing & style as garment families')
        self.assertIn('${wtTag(e.wt)}${tagsOf(e)}', wd)                                      # Weapons, as cards
        self.assertIn("e.k === 'weapon' || (e.k === 'weapon_kit' && !e.b) ? wtTag(e.wt) : ''", wd)   # Weapons as a list, and variants
        self.assertIn('${wtTag(selE.wt)}', JS)                                               # Weapon parts' gun

    def test_the_wardrobe_searches_the_same_words(self):
        idx = cut(JS, 'function wdIndex()', 'function wdChar(')
        self.assertIn("if (e.wt || e.ww) e.text += ` ${e.ww || ''} ${e.b ? '' : wtWords(e.wt)}`.toLowerCase();", idx)
        self.assertIn('const also = wdGearElsewhere(s.file, who);', JS)
        self.assertIn("W.q = b.dataset.keepQ !== undefined ? W.q : '';", JS)
        # the language changing draws the Guns tab again, so its tags and search follow
        self.assertIn("['wardrobe', 'ammo'].includes(S.tab)", cut(JS, 'function gnlChanged()', 'new MutationObserver'))

    def test_the_search_box(self):
        self.assertIn("if (el.dataset.gunQ !== undefined) { S.gunQ = el.value; gunsFilter(); return; }", JS)
        f = cut(JS, 'function gunsFilter()', '// ---- weapon variants (1.57.0')
        self.assertIn('SGSearch.compile(q)', f)
        self.assertIn("if (S.gunQ && main.querySelector('[data-gun-scope]')) gunsFilter();", JS)


class Texts(unittest.TestCase):
    def test_translated_in_every_language(self):
        for t in TEXTS:
            self.assertTrue(t in JS or t.replace('&', '&amp;') in JS or t.replace('{0}', '${nf.format(list.length)}') in JS
                            or t.replace('{0}', '1') in JS
                            or t.replace('{0}', '${nf.format(n)}') in JS or t in wt.TYPES.__repr__() or t in WT_MORE, t)
            self.assertNotIn('\u2014', t)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            self.assertEqual([t for t in TEXTS if t not in d], [], code)
            for t in TEXTS:
                self.assertNotIn('\u2014', d[t], (code, t))
                self.assertEqual(sorted(re.findall(r'\{\d\}', d[t])), sorted(re.findall(r'\{\d\}', t)), (code, t))


if __name__ == '__main__':
    unittest.main()
