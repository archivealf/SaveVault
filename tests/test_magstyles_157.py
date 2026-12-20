"""1.57.0 (collectibles2 MAGAZINE STYLES, magstyleunlocks.py; Discord, kzrentv, PS5, Save Garage 1.56.0: "discovered
styles at 70/70, but the magazine styles don't show up in the salon"): a real scan unlocks the style's item in the
unlock lists (0 -> 15), which 1.56.0's pick never wrote. Synthetic saves (the collectible tables of the Kenton tests plus
two unlock lists, nothing from a real save) for the rules and round trips; the owner's saves, read only, where they are
on this machine, for the evidence."""
import json
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import challenges
import checklist
import collectibles2 as K
import featurelib as fl
import magstyleunlocks as MU
import money
import weaponunlocks as W
import test_collectibles2_kenton as base

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr')
B0, B1 = 0x6df5d2cf, 0x7f587594
SWEEP = 1795833171                                      # one stamp on many entries: a bulk edit's
OWN = 1795700000                                        # a scan's own time
ALL_ITEMS = [k for _, ids in MU.GROUP_ITEMS.values() for k in ids]
UNLOCK = {'categories': [], 'repair': ['magazine_styles_unlock'], 'experimental': ['magstyleunlock']}
BACK = {'categories': [], 'repair': ['magazine_styles_back'], 'experimental': ['magstylesback']}
PICK = {'categories': ['magazinestyles'], 'experimental': ['magazinestyles']}
EM = chr(0x2014)
S = '/home/helm/projects/gta-6-save/saves/'
VIC = S + 'test vicos/sdimg_SAVEDATASARC0000/SARC0000'


def _list(block, pairs):
    col = lambda kind, vs: {'$content': kind, '$data': list(vs)}
    return {challenges.K_UNLOCK_IDS: col('int_array', [u for u, _ in pairs]),
            challenges.K_UNLOCK_STATES: col('char_array', [s for _, s in pairs]), '$0x56585b94': block}


def save(unique=None, states=None, styles=0, coll=0, drop=()):
    """The Kenton tests' save (tables, spawn, stats) with styles/collectibles counters, and two unlock lists holding the
    22 style items (at states.get(id, 0)) among other ids; drop: items left out of the lists."""
    b = base.save(unique=unique)
    st = synth.stats_of(b)
    s = fl.Save(b)
    out = [(e[0], t) for e, t in zip(s.ents, s.secs)]
    rows = [('int32', 'numcollected', q, base.ST, v) for q, v in (('collectiblesetscompleted', 0), (0x3207163f, 0),
                                                                  ('collectiblecards', 0), ('collectibles', coll))]
    rows += [('int32', 'lifetimemoneyearned', q, base.ST, 0) for q in ('soldsportscards', 'soldkentontreasures')]
    rows += [('float', 'totalprogressmade', ln['qual'], base.ST,
              fl.pct32(styles, 70) if ln['key'] == 'styles' else 0.0) for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, base.ST, 0.0)]
    out = [(h, synth.stats_section(rows) if h == fl.STATS else t) for h, t in out]
    assert st is not None
    pairs = [(0x11110010, 15), (0x22221000, 0), (0x33335000, 14), (0x9999fff0, 2)]
    pairs += [(k, (states or {}).get(k, 0)) for k in ALL_ITEMS if k not in drop]
    # the lists first: the container's padding follows its last section (as in a game save, they aren't last)
    out = [(B0, synth.code_section(B0, _list(0, pairs[::2]))), (B1, synth.code_section(B1, _list(1, pairs[1::2])))] + out
    return money.repad(synth.container(out))          # the game's padding after the JSON (money.jsav_padding)


def found(names, t=SWEEP):
    return {K.MAGSTYLES[n]: (t, K.DONE) for n in names}


def group(g):
    return [n for n in K.MAGSTYLES if n[:-3] == g]


def states(b, ids=ALL_ITEMS):
    f, _ = W._lists(fl.Save(b))
    return {k: f[k][2] for k in ids}


def entries(b, names):
    tabs = K._tables(fl.Save(b).text(K.SEC))
    return {n: K._entry(tabs, 'U', tabs['U']['pos'][K.MAGSTYLES[n]][0]) for n in names}


def store(b):
    return next(c for c in K.read(b)['categories'] if c['key'] == 'magazinestyles')['storeUnlocks']


class Groups(unittest.TestCase):
    def test_the_items_per_group(self):
        self.assertEqual({g: len(ids) for g, (_, ids) in MU.GROUP_ITEMS.items()},
                         {'hairstylemale': 7, 'hairstylefemale': 7, 'makeup': 8})
        self.assertEqual(len(set(ALL_ITEMS)), 22)
        for g, (_, ids) in MU.GROUP_ITEMS.items():
            self.assertEqual(len(ids), len(group(g)))        # one item per magazine of the group
        self.assertEqual(MU.GROUPS_NOT_WRITTEN, ('tattoo',))

    def test_hair_items_are_the_barbers_own(self):
        import barberdata as BD
        for who, g in (('jason', 'hairstylemale'), ('lucia', 'hairstylefemale')):
            pool = {int(i, 16) for i, _ in BD.STYLES[who]}
            self.assertTrue(set(MU.GROUP_ITEMS[g][1]) <= pool, g)
            self.assertEqual(MU.GROUP_ITEMS[g][0], who)

    def test_makeup_items_are_make_up(self):
        import itemcatalog
        mk = {int(e['id'], 16) for e in itemcatalog.ITEMS if e['k'] == 'makeup'}
        self.assertTrue(set(MU.GROUP_ITEMS['makeup'][1]) <= mk)


class Unlock(unittest.TestCase):
    def test_a_156_save_is_offered_and_unlocked(self):
        b = save(found(K.MAGSTYLES), styles=70, coll=39)       # what 1.56.0 left: all 39 found, nothing unlocked
        st = store(b)
        self.assertEqual(sorted(st['unlockable']), ['hairstylefemale', 'hairstylemale', 'makeup'])
        self.assertEqual(st['toUnlock'], 22)
        self.assertEqual(K.read(b)['repairs']['magazineStyles']['toUnlock'], 22)
        out, log = K.apply(b, UNLOCK)
        self.assertEqual(set(states(out).values()), {15})
        u = next(x for x in log if x['what'] == 'magazine_styles_unlocked')
        self.assertEqual(u['to'], 22)
        a, z = synth.sections(b), synth.sections(out)
        self.assertEqual({h for h in a if a[h] != z[h]} - {fl.STATS}, {B0, B1})     # the unlock lists (and the 100% figure)
        self.assertEqual(synth.stats_of(out).value('totalprogressmade', 'styles'), synth.stats_of(b).value('totalprogressmade', 'styles'))
        self.assertEqual(store(out)['toUnlock'], 0)
        self.assertEqual(K.apply(out, UNLOCK), (out, []))                     # applying it again changes nothing

    def test_only_complete_groups(self):
        b = save(found(group('makeup') + group('hairstylemale')[:6]))
        out, _ = K.apply(b, UNLOCK)
        got = states(out)
        self.assertTrue(all(got[k] == 15 for k in MU.GROUP_ITEMS['makeup'][1]))
        self.assertTrue(all(got[k] == 0 for g in ('hairstylemale', 'hairstylefemale') for k in MU.GROUP_ITEMS[g][1]))

    def test_tattoos_alone_unlock_nothing(self):
        b = save(found(group('tattoo')))
        self.assertEqual(K.apply(b, UNLOCK), (b, []))

    def test_unlocked_states_are_kept(self):
        jason = MU.GROUP_ITEMS['hairstylemale'][1]
        b = save(found(K.MAGSTYLES), states={jason[0]: 14, jason[1]: 2, jason[2]: 15, jason[3]: 1})
        out, log = K.apply(b, UNLOCK)
        got = states(out)
        self.assertEqual((got[jason[0]], got[jason[1]], got[jason[2]], got[jason[3]]), (14, 2, 15, 15))
        self.assertEqual(next(x for x in log if x['what'] == 'magazine_styles_unlocked')['to'], 19)

    def test_needs_the_opt_in(self):
        b = save(found(K.MAGSTYLES))
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(b, {'categories': [], 'repair': ['magazine_styles_unlock']})
        self.assertEqual(str(e.exception), 'unproven_format')

    def test_an_unlisted_item_is_refused(self):
        b = save(found(K.MAGSTYLES), drop=(MU.GROUP_ITEMS['makeup'][1][0],))
        self.assertEqual(store(b)['problem'], 'unlock_layout')
        with self.assertRaises(fl.FeatureError) as e:
            K.apply(b, UNLOCK)
        self.assertEqual(str(e.exception), 'unlock_layout')


class Pick(unittest.TestCase):
    def test_the_pick_now_unlocks_what_it_completes(self):
        b = save()
        out, log = K.apply(b, PICK)
        self.assertEqual(set(entries(out, K.MAGSTYLES).values()), {(base.SAVE_TIME, K.DONE)})
        self.assertEqual(set(states(out).values()), {15})
        whats = [x['what'] for x in log]
        self.assertIn('magazine_styles_unlocked', whats)
        self.assertIn('tattoo_unlocks_not_written', whats)
        self.assertNotIn('store_unlocks_not_verified', whats)
        self.assertAlmostEqual(synth.stats_of(out).value('totalprogressmade', 'styles'), fl.pct32(39, 70), places=4)

    def test_a_partial_pick_waits(self):
        b = save()
        out, log = K.apply(b, dict(PICK, magazinestyles=group('makeup')))
        self.assertEqual(next(x for x in log if x['what'] == 'magazine_styles_unlock_waiting')['groups'],
                         ['hairstylemale', 'hairstylefemale'])
        self.assertNotIn('tattoo_unlocks_not_written', [x['what'] for x in log])
        got = states(out)
        self.assertTrue(all(got[k] == 15 for k in MU.GROUP_ITEMS['makeup'][1]))
        self.assertTrue(all(got[k] == 0 for k in MU.GROUP_ITEMS['hairstylemale'][1]))

    def test_a_save_without_the_lists_keeps_the_pick(self):
        b = base.save()                                  # no unlock lists at all
        out, log = K.apply(b, PICK)
        self.assertEqual(set(entries(out, K.MAGSTYLES).values()), {(base.SAVE_TIME, K.DONE)})
        self.assertEqual(next(x for x in log if x['what'] == 'magazine_styles_unlock_skipped')['code'], 'unlock_layout')
        with self.assertRaises(fl.FeatureError):
            K.apply(out, UNLOCK)

    def test_the_pick_on_a_156_save_unlocks(self):
        b = save(found(K.MAGSTYLES), styles=70)
        out, log = K.apply(b, PICK)
        self.assertEqual(set(states(out).values()), {15})
        self.assertEqual(synth.stats_of(out).value('totalprogressmade', 'styles'), synth.stats_of(b).value('totalprogressmade', 'styles'))


class Back(unittest.TestCase):
    def test_default_is_the_tattoos(self):
        own = found(['tattoo003'], OWN)
        b = save({**found(K.MAGSTYLES), **own}, styles=70, coll=50)
        self.assertEqual(len(K.read(b)['repairs']['magazineStyles']['swept']['tattoo']), 16)
        out, log = K.apply(b, BACK)
        back = next(x for x in log if x['what'] == 'magazine_styles_back')
        self.assertEqual((back['groups'], len(back['reset']), back['kept']), (['tattoo'], 16, ['tattoo003']))
        e = entries(out, K.MAGSTYLES)
        self.assertEqual(e['tattoo003'], (OWN, K.DONE))                     # scanned in play: kept
        self.assertTrue(all(e[n] == (0, 0) for n in group('tattoo') if n != 'tattoo003'))
        self.assertTrue(all(e[n] == (SWEEP, K.DONE) for n in group('makeup')))
        st = synth.stats_of(out)
        self.assertAlmostEqual(st.value('totalprogressmade', 'styles'), fl.pct32(54, 70), places=4)
        self.assertEqual(st.value('numcollected', 'collectibles'), 34)
        a, z = synth.sections(b), synth.sections(out)
        self.assertEqual({h for h in a if a[h] != z[h]}, {K.SEC, fl.STATS})   # the unlock lists are left as they are
        self.assertEqual(K.apply(out, BACK), (out, []))

    def test_all_groups(self):
        b = save(found(K.MAGSTYLES), styles=70, coll=10)
        out, log = K.apply(b, dict(BACK, magstyle_groups='all'))
        self.assertEqual(len(next(x for x in log if x['what'] == 'magazine_styles_back')['reset']), 39)
        self.assertEqual(set(entries(out, K.MAGSTYLES).values()), {(0, 0)})
        self.assertEqual(synth.stats_of(out).value('numcollected', 'collectibles'), 0)       # never below 0
        self.assertAlmostEqual(synth.stats_of(out).value('totalprogressmade', 'styles'), fl.pct32(31, 70), places=4)

    def test_a_few_own_scans_are_not_swept(self):
        b = save(found(['tattoo001', 'tattoo002'], OWN))
        self.assertEqual(K.read(b)['repairs']['magazineStyles']['swept'], {})
        self.assertEqual(K.apply(b, BACK), (b, []))

    def test_refusals(self):
        b = save(found(K.MAGSTYLES))
        for choice, code in ((dict(BACK, categories=['magazinestyles'], experimental=['magstylesback', 'magazinestyles']), 'bad_request'),
                             (dict(BACK, repair=['magazine_styles_back', 'magazine_styles_unlock'],
                                   experimental=['magstylesback', 'magstyleunlock']), 'bad_request'),
                             (dict(BACK, magstyle_groups=['tattoos']), 'bad_request'),
                             (dict(BACK, magstyle_groups=[]), 'bad_request'),
                             (dict(BACK, magstyle_groups='tattoo'), 'bad_request'),
                             ({'categories': [], 'repair': ['magazine_styles_back']}, 'unproven_format')):
            with self.assertRaises(fl.FeatureError, msg=json.dumps(choice)) as e:
                K.apply(b, choice)
            self.assertEqual(str(e.exception), code, choice)


class Page(unittest.TestCase):
    def test_the_page_offers_both(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ("data-value=\"magazine_styles_unlock\"", "data-value=\"magazine_styles_back\"", "'magstyleunlock'",
                  "'magstylesback'", 'magstyle_groups: [...magBack(file)]', 'function magStyleExperiments(s)'):
            self.assertIn(s, js)
        self.assertNotIn('No save has one yet, and the store unlock they give may be stored elsewhere', js)

    def test_translated_in_every_language(self):
        spec_path = '/home/helm/projects/gta-6-save/dev_scratch/i18n/delta_157_magstyles.py'
        keys = ['Unlock magazine styles in the stores', 'Put magazine scans back', 'Magazine tattoos', '{0} magazines',
                'This unlocks Jason’s {0} magazine hairstyles, Lucia’s {1} and her {2} make-up looks, for each group whose magazines are all found. The magazine tattoos aren’t unlocked, because which tattoos each magazine gives isn’t known yet: put their scans back below and scan them in the game.']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (code + '.json')).read_text(encoding='utf-8'))
            for k in keys:
                self.assertIn(k, d, code)
                self.assertNotIn(EM, d[k], code)
                self.assertEqual([d[k].count('{%d}' % i) for i in range(3)], [k.count('{%d}' % i) for i in range(3)], code)
        self.assertTrue(spec_path)

    def test_no_em_dash(self):
        for p in ('engine/magstyleunlocks.py', 'engine/collectibles2.py', 'tests/test_magstyles_157.py'):
            self.assertNotIn(EM, (ROOT / p).read_text(encoding='utf-8'), p)


def real(name):
    return open(name if name.startswith('/') else S + name, 'rb').read()


@unittest.skipUnless(os.path.exists(S + 'SARC0001') and os.path.exists(S + 'SARC0002'), 'the owner\'s saves are not on this machine')
class Evidence(unittest.TestCase):
    """The game-written scans (read only; nothing of these saves is in the repository)."""

    def test_two_jason_scans_unlocked_two_of_his_seven(self):
        b = real('SARC0001')
        e = entries(b, group('hairstylemale'))
        self.assertEqual(sorted(n for n, v in e.items() if v[1] == K.DONE), ['hairstylemale003', 'hairstylemale005'])
        self.assertEqual(len({v[0] for v in e.values() if v[1]}), 2)              # each with its own time
        got = states(b, MU.GROUP_ITEMS['hairstylemale'][1])
        self.assertEqual(sorted(fl.hexid(k) for k, v in got.items() if v == 15), ['5ff9f58b', '8b49eecc'])
        self.assertEqual(sorted(v for v in got.values() if v != 15), [0] * 5)
        self.assertEqual(states(b, MU.GROUP_ITEMS['hairstylefemale'][1] + MU.GROUP_ITEMS['makeup'][1]),
                         {k: 0 for k in MU.GROUP_ITEMS['hairstylefemale'][1] + MU.GROUP_ITEMS['makeup'][1]})

    def test_a_tattoo_scan_unlocked_tattoos(self):
        b = real('SARC0002')
        self.assertEqual([n for n, v in entries(b, K.MAGSTYLES).items() if v[1]], ['tattoo002'])
        self.assertEqual(states(b, MU.TATTOOS_KNOWN['SARC0002'][1]), {0xd443bae2: 15, 0x44ad5a70: 14})
        self.assertEqual(set(states(b).values()), {0})

    def test_the_scans_give_no_item(self):
        import items
        self.assertEqual(items.held_items(real('SARC0001'), [0x5ff9f58b, 0x8b49eecc]), set())

    @unittest.skipUnless(os.path.exists(VIC), 'the VIC save is not on this machine')
    def test_a_bulk_edit_leaves_them_locked_and_is_offered(self):
        b = real(VIC)
        self.assertEqual(set(states(b).values()), {0})                        # all 39 found by a bulk edit
        self.assertEqual(store(b)['toUnlock'], 22)
        out, _ = K.apply(b, UNLOCK)
        self.assertEqual(set(states(out).values()), {15})
        self.assertEqual(K.apply(out, UNLOCK), (out, []))

    def test_played_saves_offer_nothing(self):
        for name in ('SARC0001', 'SARC0002', 'SARC0005'):
            b = real(name)
            r = K.read(b)['repairs']['magazineStyles']
            self.assertEqual((r['toUnlock'], r['swept']), (0, {}), name)
            self.assertEqual(K.apply(b, UNLOCK), (b, []), name)


if __name__ == '__main__':
    unittest.main()
