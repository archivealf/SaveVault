"""Remove owned clothing (1.52.0, issue #129, removeclothes.py, edit 'removeClothing'): on the small synthetic save,
picked garments or all of them come out of the wardrobe; story garments, worn ones and ones a saved outfit holds are
never offered and a pick of one is refused with nothing written; a second run changes nothing; the edit goes through
savedit like the other inventory edits. 1.53.0 (issue #129, TempleKa's three findings): the Mud Club merch stall's 44
story garments (catalogue "shop") are offered and removed, every other story garment is still kept with a plain reason;
the page's rc- actions have their own branch of the click handler (inside the wd- one they were never reached), and the
Review panel lists the removals. Synthetic saves only."""
import json
import pathlib
import shutil
import subprocess
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import removeclothes as R
import savedit
import test_outfits as T
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)


def lucia_garments(n, story=False):
    return [e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and 'L' in e['c'] and ('story' in e['tg']) == story
            and int(e['id'], 16) not in items.VEST_GARMENTS][:n]


def stall(who, n=None):
    """The Mud Club stall's garments the catalogue offers this character (tools/gen_storyitems.py, mudstall)."""
    code = items.WHO_CODE[who]
    out = [e['id'] for e in itemcatalog.ITEMS if e.get('shop') == 'mudstall' and code in e['c']]
    return out if n is None else out[:n]


def given_story(who, n):
    """Story garments the story gives (not sold), for this character."""
    code = items.WHO_CODE[who]
    return [e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and code in e['c'] and 'story' in e['tg'] and not e.get('shop')
            and int(e['id'], 16) not in items.VEST_GARMENTS][:n]


def wear(b, who, item):
    """b with the character's wardrobe row of item worn (its EquippedFlags entry true)."""
    s = fl.Save(b)
    t = s.text(M.SEC_INV)
    _, invs = guns._inventories(t)
    nth = items.NTH[who]
    v = guns._view(invs[nth], who)
    row = next(r for r in v['rows'] if r['list'] == 4 and '%08x' % r['item'] == item)
    flags = [False] * len(items._column(invs[nth][items.K_WARDROBE][items.F]))
    flags[row['pos']] = True
    old = ('"%s":[%s]' % (items.F, ','.join(['false'] * len(flags)))).encode()
    new = ('"%s":[%s]' % (items.F, ','.join('true' if f else 'false' for f in flags))).encode()
    start = 0
    for _ in range(nth + 1):                    # the nth character's wardrobe list
        start = t.index(items.K_WARDROBE.encode(), start) + 1
    i = t.index(old, start - 1)
    s.set_text(M.SEC_INV, t[:i] + new + t[i + len(old):])
    return s.build()


def owned(b, who):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    v = guns._view(invs[items.NTH[who]], who)
    return {'%08x' % r['item'] for r in v['rows'] if r['list'] == 4}


def err(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class RemoveClothing(unittest.TestCase):
    def setUp(self):
        self.plain = lucia_garments(4)
        self.story = lucia_garments(1, story=True)
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + self.plain + self.story)

    def test_status_offers_only_plain_garments(self):
        st = R.status(self.b)['lucia']
        self.assertEqual(set(st['items']), set(self.plain))
        self.assertEqual(st['kept']['story'], 1)
        self.assertEqual(st['kept']['outfit'], 2)              # T.OWN: in Lucia's own saved outfit
        self.assertEqual(R.status(self.b)['jason']['count'], 0)

    def test_remove_some(self):
        b2, log = R.apply(self.b, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}, {'owner': 'lucia', 'item': self.plain[1]}]})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.plain[2:] + self.story))
        self.assertEqual(log[0]['to'], 2)
        self.assertEqual(R.apply(b2, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}]}), (b2, []))   # gone already

    def test_remove_all_keeps_story_and_outfit_garments(self):
        b2, log = R.apply(self.b, {'all': ['lucia']})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.story))
        self.assertEqual(R.status(b2)['lucia']['count'], 0)
        self.assertEqual(R.apply(b2, {'all': ['lucia']}), (b2, []))              # a second run changes nothing

    def test_refusals_write_nothing(self):
        for item in self.story + T.OWN:
            self.assertEqual(err(lambda: R.apply(self.b, {'remove': [{'owner': 'lucia', 'item': item}]})), 'not_offered')
        for bad in ({}, {'remove': 'x'}, {'all': ['bob']}, {'remove': [{'owner': 'lucia'}]}, {'other': 1},
                    {'remove': [{'owner': 'lucia', 'item': 'zz'}]}):
            self.assertEqual(err(lambda: R.apply(self.b, bad)), 'bad_request', bad)

    def test_a_worn_garment_is_kept(self):
        b = wear(self.b, 'lucia', self.plain[0])     # put the first plain garment on
        st = R.status(b)['lucia']
        self.assertNotIn(self.plain[0], st['items'])
        self.assertEqual(st['kept']['worn'], 1)
        self.assertEqual(err(lambda: R.apply(b, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}]})), 'not_offered')
        b2, _ = R.apply(b, {'all': ['lucia']})
        self.assertIn(self.plain[0], owned(b2, 'lucia'))

    def test_through_savedit(self):
        b2, log = savedit.apply(self.b, {'removeClothing': {'all': ['lucia']}})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.story))
        self.assertTrue(any(e.get('label') == 'Clothing removed (Lucia)' for e in log))
        # and back again with the Wardrobe's add: the removed garments can be added again
        b3, _ = items.apply(b2, {'add': [{'owner': 'lucia', 'item': i} for i in self.plain]})
        self.assertEqual(owned(b3, 'lucia'), set(T.OWN + self.plain + self.story))


class MudStall(unittest.TestCase):
    """1.53.0, issue #129: in 1.52.0 _plan kept every garment tagged story, the Mud Club stall's 44 among them, so the
    feature couldn't free the stall (TempleKa). They are story garments the story only sells: removable now."""

    def test_the_catalogue_marks_the_stall_and_only_it(self):
        shop = [e for e in itemcatalog.ITEMS if e.get('shop')]
        self.assertEqual(len(shop), 44)
        self.assertEqual((len(stall('lucia')), len(stall('jason'))), (23, 21))     # TempleKa: Lucia 23, Jason 21
        for e in shop:
            self.assertEqual(e['shop'], 'mudstall')
            self.assertIn('story', e['tg'])
            self.assertIn('Mud Club merch stall', e['sn'])
            self.assertFalse(R.story_kept(int(e['id'], 16)))
        given = [e for e in itemcatalog.ITEMS if 'sn' in e and not e.get('shop')]
        self.assertEqual(len(given), 191 - 44)
        self.assertTrue(all(R.story_kept(int(e['id'], 16)) for e in given))
        self.assertTrue(R.story_kept(int(given_story('lucia', 1)[0], 16)))
        self.assertFalse(R.story_kept(int(lucia_garments(1)[0], 16)))           # not story at all

    def setUp(self):
        self.mud = {'lucia': stall('lucia'), 'jason': stall('jason')}
        self.given = {'lucia': given_story('lucia', 2), 'jason': given_story('jason', 2)}
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + self.mud['lucia'] + self.given['lucia'],
                        jason_owned=self.mud['jason'] + self.given['jason'])

    def test_status_offers_the_stall_and_keeps_given_story(self):
        st = R.status(self.b)
        for who in ('lucia', 'jason'):
            self.assertEqual(set(st[who]['items']), set(self.mud[who]), who)
            self.assertEqual(st[who]['shop'], {'mudstall': sorted(self.mud[who])}, who)
            self.assertEqual(st[who]['kept']['story'], 2, who)
        self.assertEqual(st['lucia']['kept']['outfit'], 2)

    def test_remove_the_stall_both_characters(self):
        picks = [{'owner': w, 'item': i} for w in ('lucia', 'jason') for i in self.mud[w]]
        b2, log = R.apply(self.b, {'remove': picks})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.given['lucia']))
        self.assertEqual(owned(b2, 'jason'), set(self.given['jason']))
        self.assertEqual({e['character']: e['to'] for e in log}, {'lucia': 23, 'jason': 21})
        self.assertEqual(R.status(b2)['lucia']['shop'], {})
        self.assertEqual(R.apply(b2, {'remove': picks}), (b2, []))              # gone already: nothing to do

    def test_remove_all_takes_the_stall_not_given_story(self):
        b2, _ = R.apply(self.b, {'all': ['lucia', 'jason']})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.given['lucia']))
        self.assertEqual(owned(b2, 'jason'), set(self.given['jason']))

    def test_given_story_is_refused_with_the_reason(self):
        for who in ('lucia', 'jason'):
            try:
                R.apply(self.b, {'remove': [{'owner': who, 'item': self.given[who][0]}]})
            except fl.FeatureError as e:
                self.assertEqual(str(e), 'not_offered')
                self.assertIn('the story gives it', e.detail)
            else:
                self.fail('a story garment the story gives was removed')
        # one refused pick in a list writes nothing, the stall's picks with it
        self.assertEqual(err(lambda: R.apply(self.b, {'remove': [{'owner': 'lucia', 'item': self.mud['lucia'][0]},
                                                                  {'owner': 'lucia', 'item': self.given['lucia'][0]}]})), 'not_offered')

    def test_a_worn_stall_garment_is_still_kept(self):
        b = wear(self.b, 'jason', self.mud['jason'][0])
        st = R.status(b)['jason']
        self.assertNotIn(self.mud['jason'][0], st['items'])
        self.assertNotIn(self.mud['jason'][0], st['shop']['mudstall'])
        self.assertEqual(st['kept']['worn'], 1)
        self.assertEqual(err(lambda: R.apply(b, {'remove': [{'owner': 'jason', 'item': self.mud['jason'][0]}]})), 'not_offered')

    def test_through_savedit_and_back(self):
        b2, log = savedit.apply(self.b, {'removeClothing': {'remove': [{'owner': 'lucia', 'item': i} for i in self.mud['lucia']]}})
        self.assertTrue(any(e.get('label') == 'Clothing removed (Lucia)' for e in log))
        self.assertEqual(owned(b2, 'lucia') & set(self.mud['lucia']), set())
        b3, _ = items.apply(b2, {'add': [{'owner': 'lucia', 'item': i} for i in self.mud['lucia']]})
        self.assertEqual(owned(b3, 'lucia'), owned(self.b, 'lucia'))


class Wiring(unittest.TestCase):
    def test_the_api_takes_the_edit(self):
        import app
        edits = app.patch_edits({'removeClothing': {'all': ['lucia']}})
        self.assertEqual(edits.get('removeClothing'), {'all': ['lucia']})
        with self.assertRaises(ValueError):
            app.patch_edits({'removeClothing': ['lucia']})

    def test_the_page_stages_and_sends_it(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('removeClothing: rcEdit(d.removeClothes)', js)
        self.assertIn('wdRemoveClothes(s, who)', js)
        panel = js[js.index('function wdRemoveClothes'):js.index('function wdFixVariants')]
        self.assertIn("riskTag('experimental')", panel)
        self.assertIn('removableClothing', panel)

    def js(self):
        return (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')

    def test_the_rc_actions_are_reached(self):
        """1.52.0 handled rc-all, rc-pick and rc-more inside `if (a.startsWith('wd-'))`, which an rc- action never
        enters (TempleKa, #129). They have their own branch now, before the wd- one, and none is left inside it."""
        js = self.js()
        click = js[js.index("document.addEventListener('click', e => {"):]
        branch = click.index("if (a.startsWith('rc-')) { onRemoveClothes(a, b); return; }")
        wd = click.index("if (a.startsWith('wd-')) {")
        self.assertLess(branch, wd)
        wd_block = click[wd:click.index("if (a.startsWith('ge-'))", wd)]
        self.assertNotIn("'rc-", wd_block)
        handler = js[js.index('function onRemoveClothes'):]
        handler = handler[:handler.index('\n  }\n')]
        for act in ('rc-all', 'rc-pick', 'rc-more', 'rc-mudstall'):
            self.assertIn("'%s'" % act, handler, act)
        panel = js[js.index('function wdRemoveClothes'):js.index('function wdFixVariants')]
        for act in ('rc-all', 'rc-pick', 'rc-more', 'rc-mudstall'):
            self.assertIn('data-act="%s"' % act, panel, act)
        self.assertIn('rc.shop?.mudstall', panel)

    def test_the_review_lists_removals(self):
        js = self.js()
        pend = js[js.index('function renderPending'):]
        pend = pend[:pend.index('const list = [')]
        self.assertIn('rcReview(d.removeClothes, s.file)', pend)
        self.assertIn('rmReview(d.removeItems)', pend)
        self.assertIn('label: `Clothing removed (${whoName(k)})`', js)    # as the engine's log names it
        self.assertIn('label: `Items removed (${whoName(k)})`', js)


    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_actions_and_review_run(self):
        """The page's own code, run in Node: the rc- handler stages and unstages, the Mud Club button ticks just the
        stall's garments, and the Review lines count them as the edit sends them."""
        js = self.js()
        h = js[js.index('  function onRemoveClothes'):]
        h = h[:h.index('\n  }\n') + 4]
        rv = js[js.index('  const rmReview = '):js.index('  const fiCount = ')]
        rc = js[js.index('  const rcCount = '):js.index('  const fiCount = ')]
        rc = rc[:rc.index('  const rmReview = ')]
        script = r"""
const whoName = w => w === 'jason' ? 'Jason' : 'Lucia', RC_PAGE = 120, WDX = {}, drafts = {};
const S = {slot: 'F', wd: {}, items: {F: {removableClothing: {lucia: {count: 5, items: ['a', 'b', 'm1', 'm2', 'c'], shop: {mudstall: ['m1', 'm2']}}, jason: {count: 2}}}}};
const slotOf = f => ({file: f}), draftOf = f => (drafts[f] ||= {}), wdRender = () => {};
""" + rc + rv + h + r"""
const btn = (act, who, item) => ({dataset: {act, who, item}});
const d = draftOf('F'), out = {};
onRemoveClothes('rc-mudstall', btn('rc-mudstall', 'lucia'));
out.mud = rcEdit(d.removeClothes);
onRemoveClothes('rc-pick', btn('rc-pick', 'lucia', 'a'));
out.review = rcReview(d.removeClothes, 'F');
onRemoveClothes('rc-mudstall', btn('rc-mudstall', 'lucia'));
out.mudOff = rcEdit(d.removeClothes);
onRemoveClothes('rc-all', btn('rc-all', 'jason'));
out.all = rcEdit(d.removeClothes);
out.reviewAll = rcReview(d.removeClothes, 'F');
onRemoveClothes('rc-all', btn('rc-all', 'jason'));
onRemoveClothes('rc-pick', btn('rc-pick', 'lucia', 'a'));
out.empty = d.removeClothes === undefined;
onRemoveClothes('rc-more', btn('rc-more'));
out.limit = S.wd.rcLimit;
out.items = rmReview({'lucia:x': {owner: 'lucia', item: 'x'}, 'jason:y': {owner: 'jason', item: 'y'}, 'jason:z': {owner: 'jason', item: 'z'}});
console.log(JSON.stringify(out));
"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out['mud'], {'remove': [{'owner': 'lucia', 'item': 'm1'}, {'owner': 'lucia', 'item': 'm2'}]})
        self.assertEqual(out['review'], [{'label': 'Clothing removed (Lucia)', 'value': '', 'newValue': 3}])
        self.assertEqual(out['mudOff'], {'remove': [{'owner': 'lucia', 'item': 'a'}]})
        self.assertEqual(out['all'], {'all': ['jason'], 'remove': [{'owner': 'lucia', 'item': 'a'}]})
        self.assertEqual(out['reviewAll'], [{'label': 'Clothing removed (Lucia)', 'value': '', 'newValue': 1},
                                            {'label': 'Clothing removed (Jason)', 'value': '', 'newValue': 2}])
        self.assertTrue(out['empty'])
        self.assertEqual(out['limit'], 240)
        self.assertEqual(out['items'], [{'label': 'Items removed (Lucia)', 'value': '', 'newValue': 1},
                                        {'label': 'Items removed (Jason)', 'value': '', 'newValue': 2}])


if __name__ == '__main__':
    unittest.main()
