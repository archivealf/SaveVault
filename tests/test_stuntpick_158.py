"""Pick single stunts and challenges (1.58.0, GitHub #308, RiggySix): before, the Completion tab marked only whole stunt
types (130 stunt jumps, 25 base jumps, 242 under-the-bridge and knife flights) and whole challenge categories.

* savedit.stunt_edits takes single stunts by key ('picks'): each written as the whole-type edit writes it (found,
  completionstate 1, completed once), and its type's counters recounted: up by the stunts the picks newly mark, never
  below what the stunts' own rows say. Already done changes nothing (idempotent); nothing is ever unmarked.
* The flights are told apart one by one (completiondata.KNIFE_FLIGHTS): GTAVIMap's markers carry the very hash the
  save uses, 202 under the bridge and 40 knife flights, none shared, none left over. So their two counters are
  recounted exactly, not shared out in proportion.
* The stunt jumps get their names: a jump's marker key has no hash, but its challenge's key does (stunt_challenge_<the
  jump's hash>, 130 of 130), so tools/gen_places.py gives them a save key in ui/map/places.json. Base jumps have no
  link in the data, so the picker numbers them.
* challenges.apply takes whole categories and single challenges together.
* The page: a fold under each stunt type and challenge category with a box for each one (rendered here under Node),
  the request to /api/stunt-edits, and every new text in all 14 languages."""
import json
import pathlib
import re
import shutil
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import challenges
import completiondata as cd
import featurelib as fl
import nodescript
import savedit
import test_stunt_counties as tsc

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
PLACES = json.loads((ROOT / 'ui' / 'map' / 'places.json').read_text('utf-8'))
ST = 'story000'
JUMPS = ['%08x' % h for h in cd.STUNT_JUMPS]


def apply(sec, edits):
    return savedit._apply_stats(sec.encode(), edits)[0].decode() if edits else sec


def val(sec, base, qual):
    r = savedit._stunt_index(sec)(base, qual)
    return r['value'] if r else None


def with_counters(sec, **counts):
    """sec with uniquestuntscompleted, numfound and stuntscompleted of each qualifier set to counts[q]."""
    ref = savedit._stunt_index(sec)
    edits = []
    for q, n in counts.items():
        for b in ('uniquestuntscompleted', 'numfound', 'stuntscompleted'):
            r = ref(b, q)
            edits.append(dict({k: r[k] for k in ('group', 'row', 'base', 'qual', 'owner')}, value=r['value'], newValue=n, label='test'))
    return apply(sec, edits)


class FlightsSplit(unittest.TestCase):
    def test_knife_and_bridges_partition_the_flights(self):
        self.assertEqual((len(cd.KNIFE_FLIGHTS), len(cd.UNDER_BRIDGES)), (40, 202))
        self.assertFalse(set(cd.KNIFE_FLIGHTS) & set(cd.UNDER_BRIDGES))
        self.assertEqual(set(cd.KNIFE_FLIGHTS) | set(cd.UNDER_BRIDGES), set(cd.BRIDGES_AND_KNIFE_FLIGHTS))

    def test_the_split_is_gtavimaps(self):
        keys = lambda c: {int(k, 16) for k in PLACES['pts'][c]['k'].values()}
        self.assertEqual(keys('knife-flights'), set(cd.KNIFE_FLIGHTS))
        self.assertEqual(keys('under-bridges'), set(cd.UNDER_BRIDGES))

    def test_stunt_jumps_have_their_save_keys_and_names(self):
        P = PLACES['pts']['stunt-jumps']
        self.assertEqual(sorted(P['k'].values()), sorted(JUMPS))           # 130 of 130, each a different jump
        self.assertEqual(set(P['k']), set(P['t']))                          # each with a name
        self.assertEqual(next(c for c in PLACES['cats'] if c['id'] == 'stunt-jumps').get('track'), 'stunts')
        self.assertNotIn('k', PLACES['pts']['base-jumps'])                  # base jumps: no link in the data

    def test_gen_places_reads_a_jumps_challenge_key(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        import gen_places
        m = {'key': 'native_stuntjump_f989b000_171766542', 'checklist': [{'key': 'stunt_challenge_32417154', 'items': [{'key': 'stunt_challenge_32417154'}]}]}
        self.assertEqual(gen_places.track_of('stunt-jumps', m['key'], m), '32417154')
        self.assertIsNone(gen_places.track_of('stunt-jumps', m['key'], {'checklist': [{'items': [{'key': 'stunt_challenge_00000001'}]}]}))
        self.assertIsNone(gen_places.track_of('base-jumps', 'native_basejump_f86bb000_822715463', {}))

    def test_read_lists_each_stunt_and_each_kind(self):
        g = {x['id']: x for x in savedit.stunts(tsc.EMPTY)['groups']}
        self.assertEqual([len(g[k]['items']) for k in ('jumps', 'base', 'bridges')], [130, 25, 242])
        self.assertEqual(g['jumps']['items'][0], {'key': JUMPS[0], 'state': 0})
        self.assertEqual({it['kind'] for it in g['bridges']['items']}, {'underthebridge', 'knifeflights'})
        self.assertEqual([(k['id'], k['count'], k['done']) for k in g['bridges']['kinds']], [('underthebridge', 202, 0), ('knifeflights', 40, 0)])
        self.assertEqual(g['jumps']['kinds'], [{'id': 'stuntjumps', 'gameTotal': 130, 'count': 130, 'done': 0}])


class SingleStunts(unittest.TestCase):
    def test_three_jumps(self):
        picks = JUMPS[:3]
        e = savedit.stunt_edits(tsc.EMPTY, [], None, picks)
        out = apply(tsc.EMPTY, e)
        for k in picks:
            h = int(k, 16)
            self.assertEqual((val(out, 'found', h), val(out, 'completionstate', h), val(out, 'numtimescompleted', h)), (True, 1, 1))
        self.assertEqual(val(out, 'completionstate', int(JUMPS[3], 16)), 0)
        for b in ('uniquestuntscompleted', 'numfound', 'stuntscompleted'):
            self.assertEqual(val(out, b, 'stuntjumps'), 3, b)
        self.assertEqual(val(out, 'uniquestuntscompleted', 'totalstunts'), 3)
        self.assertEqual(val(out, 'stuntscompleted', 'totalstunts'), 3)
        self.assertEqual(val(out, 'totalprogressmade', 'totalstunts'), 1.0)
        self.assertEqual(val(out, 'uniquestuntscompleted', 'basejumps'), 0)
        self.assertEqual(val(out, 'uniquestuntscompleted', 'stuntjumpvicedalecountylocations'), 0)   # counties: only when all are done
        self.assertEqual(val(out, 'completionstate', int(JUMPS[0], 16)) & 2, 0)                     # no challenge tick on a pick
        g = {x['id']: x for x in savedit.stunts(out)['groups']}
        self.assertEqual((g['jumps']['done'], sorted(g['jumps']['doneKeys'])), (3, sorted(picks)))

    def test_flights_counted_by_their_kind(self):
        picks = ['%08x' % h for h in cd.KNIFE_FLIGHTS[:2] + cd.UNDER_BRIDGES[:1]]
        out = apply(tsc.EMPTY, savedit.stunt_edits(tsc.EMPTY, [], None, picks))
        self.assertEqual((val(out, 'uniquestuntscompleted', 'knifeflights'), val(out, 'uniquestuntscompleted', 'underthebridge')), (2, 1))
        self.assertEqual((val(out, 'numfound', 'knifeflights'), val(out, 'numfound', 'underthebridge')), (2, 1))
        self.assertEqual(val(out, 'uniquestuntscompleted', 'totalstunts'), 3)

    def test_idempotent(self):
        picks = JUMPS[:4] + ['%08x' % cd.BASE_JUMPS[0]]
        out = apply(tsc.EMPTY, savedit.stunt_edits(tsc.EMPTY, [], None, picks))
        self.assertEqual(savedit.stunt_edits(out, [], None, picks), [])
        self.assertEqual(savedit.stunt_edits(out, [], None, [k.upper() for k in picks[:2]] + ['0x' + picks[2]]), [])

    def test_picks_add_to_the_counters(self):
        one = apply(tsc.EMPTY, savedit.stunt_edits(tsc.EMPTY, [], None, JUMPS[:2]))
        two = apply(one, savedit.stunt_edits(one, [], None, JUMPS[1:5]))         # JUMPS[1] is done already
        self.assertEqual([val(two, b, 'stuntjumps') for b in ('uniquestuntscompleted', 'numfound', 'stuntscompleted')], [5, 5, 5])
        self.assertEqual(val(two, 'uniquestuntscompleted', 'totalstunts'), 5)

    def test_never_below_the_stunts_own_rows(self):
        # five jumps done in the stats with counters left at 0 (an earlier edit's): one pick counts all six
        sec = tsc.stats(jumps_done=5)
        out = apply(sec, savedit.stunt_edits(sec, [], None, [JUMPS[7]]))
        self.assertEqual(val(out, 'uniquestuntscompleted', 'stuntjumps'), 6)
        self.assertEqual(val(out, 'numfound', 'stuntjumps'), 6)

    def test_a_counter_above_its_rows_goes_up_by_the_picks(self):
        sec = with_counters(tsc.EMPTY, stuntjumps=10, totalstunts=10)       # set with no stunt behind it
        out = apply(sec, savedit.stunt_edits(sec, [], None, JUMPS[:2]))
        self.assertEqual(val(out, 'uniquestuntscompleted', 'stuntjumps'), 12)
        self.assertEqual(val(out, 'stuntscompleted', 'stuntjumps'), 12)
        self.assertEqual(val(out, 'uniquestuntscompleted', 'totalstunts'), 12)

    def test_a_done_pick_changes_nothing(self):
        sec = tsc.stats(jumps_done=3)
        sec = with_counters(sec, stuntjumps=3, totalstunts=3)
        self.assertEqual([e for e in savedit.stunt_edits(sec, [], None, JUMPS[:3]) if 'totalprogressmade' not in e['label'] and 'Stunts, part' not in e['label']], [])

    def test_picks_finishing_a_type_set_its_counties(self):
        sec = tsc.stats(jumps_done=128)
        sec = with_counters(sec, stuntjumps=128, totalstunts=128)
        out = apply(sec, savedit.stunt_edits(sec, [], None, JUMPS[128:]))
        self.assertEqual(val(out, 'uniquestuntscompleted', 'stuntjumps'), 130)
        self.assertEqual([val(out, 'uniquestuntscompleted', 'stuntjump%scountylocations' % c) for c in tsc.COUNTIES], [55, 17, 13, 16, 29])

    def test_a_whole_type_covers_its_picks(self):
        whole = savedit.stunt_edits(tsc.EMPTY, ['bridges'])
        self.assertEqual(savedit.stunt_edits(tsc.EMPTY, ['bridges'], None, ['%08x' % cd.KNIFE_FLIGHTS[0]]), whole)
        out = apply(tsc.EMPTY, whole)
        self.assertEqual((val(out, 'uniquestuntscompleted', 'underthebridge'), val(out, 'uniquestuntscompleted', 'knifeflights')), (202, 40))

    def test_whole_type_and_picks_of_another(self):
        out = apply(tsc.EMPTY, savedit.stunt_edits(tsc.EMPTY, ['base'], None, JUMPS[:2]))
        self.assertEqual((val(out, 'uniquestuntscompleted', 'basejumps'), val(out, 'uniquestuntscompleted', 'stuntjumps')), (25, 2))
        self.assertEqual(val(out, 'uniquestuntscompleted', 'totalstunts'), 27)

    def test_bad_picks(self):
        for bad in (['00000001'], ['zz'], [123], 'abc', {'a': 1}, [JUMPS[0] + '0']):
            with self.subTest(bad=bad), self.assertRaises(savedit.SaveError):
                savedit.stunt_edits(tsc.EMPTY, [], None, bad)

    def test_through_savedit_apply(self):
        b = synth.container([(fl.STATS, tsc.EMPTY.encode())])
        e = savedit.stunt_edits(tsc.EMPTY, [], None, JUMPS[:1])
        out = savedit.apply(b, {'stats': e})[0]
        self.assertEqual(savedit.stunts(savedit.section(out, fl.STATS))['groups'][0]['done'], 1)


def chal_save():
    """Two menu categories, combat (3 challenges, the first done) and criminal (3 none done), with their counters."""
    def rec(i, done):
        return {'$type': 1423554252, fl.key('pSaveParam'): {'$type': '0x209f39e2'}, fl.key('challengeId'): {'$data': '0x%08x' % (0x2000 + i)},
                fl.key('isComplete'): done}
    combat, criminal = challenges.CATEGORIES[0][0], challenges.CATEGORIES[1][0]
    sets = [{fl.key('challengeSetId'): {'$data': '0x%08x' % combat}, fl.key('savedChallenges'): [rec(i, i == 0) for i in range(3)]},
            {fl.key('challengeSetId'): {'$data': '0x%08x' % criminal}, fl.key('savedChallenges'): [rec(10 + i, False) for i in range(3)]}]
    rows = [('int32', 'challengescompleted', combat, ST, 1), ('int32', 'challengescompleted', criminal, ST, 0),
            ('int32', 'challengescompleted', 0, ST, 1), ('float', 'totalprogressmade', 'challengescompleted', ST, 1.0)]
    return synth.container([(fl.STATS, synth.stats_section(rows)), (challenges.SEC, synth.code_section(challenges.SEC, {fl.key('savedChallengeSets'): sets}))])


class SingleChallenges(unittest.TestCase):
    def done(self, b):
        return {i['id'] for c in challenges.read(b)['categories'] for i in c['challenges'] if i['done']}

    def test_single_challenges(self):
        out, _ = challenges.apply(chal_save(), {'challenges': ['00002001', '0000200b']})
        self.assertEqual(self.done(out), {'00002000', '00002001', '0000200b'})
        r = challenges.read(out)
        self.assertEqual([c['counter'] for c in r['categories']][:2], [2, 1])
        self.assertEqual(r['counter']['value'], 3)

    def test_categories_and_singles_together(self):
        out, _ = challenges.apply(chal_save(), {'categories': ['criminal'], 'challenges': ['00002002', '0000200a']})
        self.assertEqual(self.done(out), {'00002000', '00002002', '0000200a', '0000200b', '0000200c'})
        self.assertEqual(challenges.read(out)['counter']['value'], 5)        # each challenge once: 1 + 1 + 3

    def test_idempotent_and_done_only(self):
        out, _ = challenges.apply(chal_save(), {'challenges': ['00002001']})
        again, log = challenges.apply(out, {'challenges': ['00002000', '00002001']})
        self.assertEqual((again, log), (out, []))

    def test_unknown(self):
        with self.assertRaises(fl.FeatureError):
            challenges.apply(chal_save(), {'challenges': ['00009999']})


STUBS = r"""
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = id => `<svg data-i="${id}"></svg>`;
const nf = {format: n => String(n)};
let fetched = 0;
const fetch = () => { fetched++; return new Promise(() => {}); };
const renderMain = () => {};
const S = {keep: {}, stuntSel: {}, stuntPick: {}, comp: {}};
"""
BLOCK = JS[JS.index('  // ---- pick single stunts and challenges (1.58.0'):JS.index('  // ---- end of the stunt and challenge pickers (#308)')]


def node(body):
    out = nodescript.run(['node', '-e', STUBS + BLOCK + '\n' + body], capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = apply(tsc.stats(jumps_done=2), savedit.stunt_edits(tsc.stats(jumps_done=2), [], None, ['%08x' % cd.KNIFE_FLIGHTS[0]]))
        cls.G = {g['id']: g for g in savedit.stunts(out)['groups']}

    def test_jumps_named_from_the_map_data(self):
        names = {k: PLACES['pts']['stunt-jumps']['t'][i] for i, k in PLACES['pts']['stunt-jumps']['k'].items()}
        r = node("""S.keep['sp-jumps'] = true; S.stuntPick.f = new Set(['%s']);
          const names = %s; S.stuntNames = names;
          console.log(JSON.stringify({html: stuntPicker({file: 'f'}, %s), fetched}));""" % (JUMPS[5], json.dumps(names), json.dumps(self.G['jumps'])))
        html = r['html']
        self.assertEqual(html.count('data-act="stunt-pick"'), 130)
        self.assertIn('data-sp-fold', html)
        self.assertIn('<span class="sp-name" data-no-i18n>%s</span>' % names[JUMPS[0]].replace("'", '&#39;'), html)
        self.assertEqual(html.count('<small class="sp-done">Done</small>'), 2)
        self.assertEqual(html.count(' disabled>'), 2)                     # done: ticked and locked, never unticked
        self.assertIn('data-key="%s" checked >' % JUMPS[5], html)          # picked, can still be unticked
        self.assertIn('1 picked. Save edits to apply them.', html)
        self.assertIn('GTAVIMap by jeanropke', html)
        self.assertEqual(r['fetched'], 0)                                  # names already here

    def test_numbered_until_the_names_arrive_and_base_jumps_always(self):
        r = node("""S.keep['sp-jumps'] = true; const a = stuntPicker({file: 'f'}, %s), b = stuntPicker({file: 'f'}, %s);
          console.log(JSON.stringify({a, b, fetched}));""" % (json.dumps(self.G['jumps']), json.dumps(self.G['base'])))
        self.assertIn('<span class="sp-name">Stunt jump 1</span>', r['a'])
        self.assertIn('<span class="sp-name">Base jump 25</span>', r['b'])
        self.assertIn('The game’s data doesn’t link each base jump to its place on the map, so they’re numbered.', r['b'])
        self.assertEqual(r['fetched'], 1)                                  # asked for once, for the open jumps fold

    def test_flights_by_kind_and_a_whole_type(self):
        r = node("""const a = stuntPicker({file: 'f'}, %s); S.stuntSel.f = new Set(['bridges']); const b = stuntPicker({file: 'f'}, %s);
          console.log(JSON.stringify({a, b, fetched}));""" % (json.dumps(self.G['bridges']), json.dumps(self.G['bridges'])))
        a = r['a']
        self.assertLess(a.index('<h4 class="sp-kind">Under the bridge</h4>'), a.index('<h4 class="sp-kind">Knife flights</h4>'))
        self.assertIn('<span class="sp-name">Under the bridge 202</span>', a)
        self.assertIn('<span class="sp-name">Knife flight 40</span>', a)
        self.assertNotIn('Knife flight 41', a)
        self.assertEqual(a.count('sp-done'), 1)
        self.assertEqual(r['fetched'], 0)                                  # a closed fold loads nothing
        self.assertEqual(r['b'].count('disabled>'), 242)                   # all covered by the whole type
        self.assertIn('Marked done. Save edits to apply it.', r['b'])

    def test_challenge_boxes(self):
        C = challenges.read(chal_save())['categories']
        r = node("""const pick = new Set(['00002001']); console.log(JSON.stringify({a: chalPicker({file: 'f'}, %s, false, pick), b: chalPicker({file: 'f'}, %s, true, pick),
          put: (() => { const d = {}; chalPut(d, [], ['x', 'x']); const e = {}; chalPut(e, 'all', ['x']); const f = {challenges: {}}; chalPut(f, [], []); return [d, e, f]; })()}));"""
                 % (json.dumps(C[0]), json.dumps(C[1])))
        self.assertEqual(r['a'].count('data-act="chal-pick"'), 3)
        self.assertIn('<span class="sp-name">Challenge 3</span>', r['a'])
        self.assertIn('data-key="00002001" checked >', r['a'])
        self.assertIn('data-key="00002000" checked disabled>', r['a'])
        self.assertIn('Will be completed.', r['b'])
        self.assertEqual(r['put'], [{'challenges': {'challenges': ['x']}}, {'challenges': {'categories': 'all'}}, {}])

    def test_wiring(self):
        set_stunts = JS[JS.index('  async function setStunts(file, ids, ticks, picks) {'):][:3000]
        self.assertIn("...(pick.size ? {stunts: [...pick]} : {})", set_stunts)
        self.assertIn('${stuntPicker(s, g)}', JS)
        self.assertIn("${chalPicker(s, x, chosen.has(x.key), new Set(d.challenges?.challenges || []))}", JS)
        for act in ('stunt-pick', 'stunt-pick-none', 'chal-pick'):
            self.assertIn("a === '%s'" % act, JS)
        self.assertIn("el.hasAttribute('data-sp-q')", JS)
        self.assertIn("(C.stunts?.groups || []).flatMap(g => g.doneKeys || [])", JS)   # the Teleport map ticks the jumps too
        app = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("savedit.stunt_edits(savedit.section(slot_bytes(slot), money.SEC_STAT), ids, opts, picks)", app)

    def test_strings_in_all_13_languages(self):
        en = ['Pick one by one', 'Search these stunts', 'Stunt jump {0}', 'Base jump {0}', 'Under the bridge {0}', 'Knife flight {0}', 'Challenge {0}',
              'The game’s data doesn’t link each base jump to its place on the map, so they’re numbered.',
              'To mark single stunts done, open Pick one by one under a type. This only marks stunts done: a stunt the save has done stays done.',
              'To complete single challenges, open Pick one by one under a category. This only completes challenges: one the save has completed stays completed.']
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                with self.subTest(lang=f.stem, s=s[:40]):
                    self.assertTrue(d.get(s) and '\u2014' not in d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))
        for s in en:                                                     # each one is the page's own text
            self.assertIn(s.split('{0}')[0][:30], JS)

    def test_no_em_dash(self):
        # the files this change touches that had none before (app.js and gen_places.py hold older ones: the new block is checked)
        for p in ('engine/savedit.py', 'engine/challenges.py', 'engine/completiondata.py', 'ui/styles.css', 'CREDITS.md'):
            self.assertNotIn('\u2014', (ROOT / p).read_text('utf-8'), p)
        self.assertNotIn('\u2014', BLOCK)


if __name__ == '__main__':
    unittest.main()
