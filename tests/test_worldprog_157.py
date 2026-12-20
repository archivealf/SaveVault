"""1.57.0 world-progress edits: news articles marked read (engine/newsapp.py) and The Vault Radio unlocked
(engine/radio.py), both on the World tab, and mod shop intros recorded as seen (engine/shopintros.py), behind the
Completion tab's Experimental switch. All three experimental, none tested on a PS5 yet.

Each write is the game's own shape, byte for byte: a news article's postFlags 0 -> 1 in place (the one-way change the
game makes), the station list's empty row -> the row with The Vault Radio (both game-written), and a mod shop intro row
{ShopId, TutorialSeenCount 1} as the game writes one. Nothing is ever removed, a second run changes nothing, a list in
a shape the game doesn't write is refused, the shop intros need {'experimental': True}, and every other byte of the
section and every other section stay as they were.

Synthetic saves always; on copies (read only) of the decrypted saves on this computer too, skipped when they aren't
here. Nothing from a save is kept in the repository."""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import newsapp as NA  # noqa: E402
import radio as RA  # noqa: E402
import savedit  # noqa: E402
import shopintros as SI  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
GTA = '/home/helm/projects/gta-6-save'
BK = GTA + '/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
FIRST, LATE = BK % (0, 0), BK % (5, 5)          # the owner's playthrough, early and late: no Vault, no shop intro
VAULT_SAVE = GTA + '/saves/SARC0001'             # a game-written save with The Vault Radio and five shop intros
SHOPS_SAVE = GTA + '/saves/SARC0000 (2)'         # seven shop intros, the ones VAULT_SAVE lacks among them
SAVES = [FIRST, LATE, VAULT_SAVE, SHOPS_SAVE, GTA + '/saves/SARC0002', GTA + '/saves/SARC0005', GTA + '/saves/SARC0000 (3)']
HERE = all(os.path.exists(p) for p in SAVES)


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                          # a copy in memory: the file is never written


def _sec_diff(a, b):
    """The section hashes whose bytes differ between two files."""
    x, y = fl.Save(a), fl.Save(b)
    return {e[0] for e, s, t in zip(x.ents, x.secs, y.secs) if s != t}


def _stats():
    return (fl.STATS, synth.stats_section([('int32', 'numworkoutscompleted', 0, 'story000', 3)]))


# ---------------------------------------------------------------- synthetic sections, written as the game writes them
ART = b'{"$0x4e58752b":{"$data":"0x%08x"},"$0x6fe7bcc4":%d}'


def news_section(flags=(0, 1, 0, 0), first=0x33e13583):
    rows = b','.join(ART % ((first + i) & fl.M32, f) for i, f in enumerate(flags))
    return (b'{"$0x24d043f2":{"$0x94038a79":{"$0x45a134ec":{"$0xfd98f03c":[%s],'
            b'"$0x0acab837":{"$0x4e58752b":{"$data":"0x00000000"},"$0x6fe7bcc4":0}}}}}' % rows)


TRACK = b'{"$0x3a1b32bb":{"$data":"0x%08x"},"$0x30712217":{"$data":"0x%08x"},"$0xfc48fc80":%s}'


def radio_section(stations=RA.NO_STATION, tracks=((0x89290e4e, 0xc2faf71c, b'false'), (RA.VCRR, 0x11112222, b'false'),
                                                 (0xf7aa5da0, 0xd3413af0, b'true'))):
    rows = b','.join(TRACK % t for t in tracks)
    return b'{"$0x24d043f2":{"$0x1ed95b5e":{"$0x45a134ec":{"$0x9628c93b":%s,"$0xbc15b440":[%s]}}}}' % (stations, rows)


def shops_section(intros=b'[' + SI.EMPTY_ROW + b']'):
    return (b'{"$0x24d043f2":{"$0x7459c1a4":{"$0x45a134ec":{"$0x94a43d30":[{"$0x94c33bd6":{"$data":"0x00000000"},'
            b'"$0xfbb300dc":{"$data":"0x00000000"}}],"$0x322ce802":{"$0x22bd28d7":false},"$0x1f2ee471":[{"$0x94c33bd6":'
            b'{"$data":"0x89308092"},"$0xc2e5dc0d":{"$data":"0x559c8951"}}],"$0x30b2b9d2":[{"$0xe30a73b2":{"$data":'
            b'"0x9864a5fc"}}],"$0x87ffdb7d":[{"$0xe30a73b2":{"$data":"0x903454c4"}}],"$0x0328bf05":%s}}}}' % intros)


def save(sec, text):
    return synth.container([_stats(), (sec, text)])


def text(b, sec):
    return fl.Save(b).text(sec)


class News(unittest.TestCase):
    def test_marks_every_unread_article_read_in_place(self):
        b = save(NA.SEC, news_section((0, 1, 0, 0)))
        self.assertEqual({k: NA.read(b)[k] for k in ('articles', 'unread', 'canMarkRead')},
                         {'articles': 4, 'unread': 3, 'canMarkRead': True})
        out, log = NA.apply(b, {'read': 'all'})
        # byte for byte the section the game writes once all four are read: same rows, same order, the sibling kept
        self.assertEqual(text(out, NA.SEC), news_section((1, 1, 1, 1)))
        self.assertEqual(len(text(out, NA.SEC)), len(text(b, NA.SEC)))
        self.assertEqual(_sec_diff(b, out), {NA.SEC})
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['read']), (3, 0, 3))
        self.assertEqual(NA.read(out)['unread'], 0)

    def test_idempotent_and_never_removes(self):
        b = save(NA.SEC, news_section((0, 0, 1)))
        out, _ = NA.apply(b, {'read': 'all'})
        self.assertEqual(NA.apply(out, {'read': 'all'}), (out, []))
        self.assertEqual([a for a, _, _ in NA._rows(text(out, NA.SEC))], [a for a, _, _ in NA._rows(text(b, NA.SEC))])
        b2 = save(NA.SEC, news_section((1, 1)))
        self.assertEqual(NA.apply(b2, {'read': 'all'}), (b2, []))
        self.assertFalse(NA.read(b2)['canMarkRead'])

    def test_refusals(self):
        b = save(NA.SEC, news_section((0, 2)))         # a value the game never writes
        self.assertEqual(NA.read(b)['problem'], 'layout_changed')
        with self.assertRaises(fl.FeatureError) as e:
            NA.apply(b, {'read': 'all'})
        self.assertEqual(str(e.exception), 'layout_changed')
        ok = save(NA.SEC, news_section())
        for bad in ({'read': 'some'}, {'read': 'all', 'add': True}, 'all', None):
            with self.subTest(bad=bad), self.assertRaises(fl.FeatureError) as e:
                NA.apply(ok, bad)
            self.assertEqual(str(e.exception), 'bad_request')
        self.assertEqual(NA.apply(ok, {}), (ok, []))


class Vault(unittest.TestCase):
    def test_the_empty_row_becomes_the_game_written_vault_row(self):
        b = save(RA.SEC, radio_section())
        v = RA.read(b)['vault']
        self.assertEqual((v['unlocked'], v['canUnlock'], v['name'], v['id']), (False, True, 'The Vault Radio', '914c61b6'))
        out, log = RA.apply(b, {'vault': True})
        self.assertEqual(text(out, RA.SEC), radio_section(stations=b'[{"$0x3a1b32bb":{"$data":"0x914c61b6"}}]'))
        self.assertEqual(_sec_diff(b, out), {RA.SEC})
        self.assertEqual([x['what'] for x in log], ['radio_station'])
        r = RA.read(out)
        self.assertTrue(r['vault']['unlocked'])
        self.assertEqual((r['lockedMusic'], r['lockedTalk']), (1, 1))      # the tracks left as they were
        self.assertEqual(RA.apply(out, {'vault': True}), (out, []))

    def test_with_the_tracks(self):
        b = save(RA.SEC, radio_section())
        out, log = RA.apply(b, {'vault': True, 'unlock': 'all'})
        self.assertEqual(text(out, RA.SEC), radio_section(
            stations=RA.VAULT_ON, tracks=((0x89290e4e, 0xc2faf71c, b'true'), (RA.VCRR, 0x11112222, b'true'),
                                          (0xf7aa5da0, 0xd3413af0, b'true'))))
        self.assertEqual([x['what'] for x in log], ['radio', 'radio_station'])
        # the tracks alone leave the station list as it is (1.55.0's write unchanged)
        out2, _ = RA.apply(b, {'unlock': 'music'})
        self.assertIn(RA.NO_STATION, text(out2, RA.SEC))

    def test_other_shapes_left_alone(self):
        for st in (b'[{"$0x3a1b32bb":{"$data":"0x00000000"}},{"$0x3a1b32bb":{"$data":"0x00000000"}}]',
                   b'[{"$0x3a1b32bb":{"$data":"0x89290e4e"}}]', b'[]'):
            with self.subTest(st=st):
                b = save(RA.SEC, radio_section(stations=st))
                v = RA.read(b)['vault']
                self.assertEqual((v['canUnlock'], v['problem']), (False, 'layout_changed'))
                with self.assertRaises(fl.FeatureError) as e:
                    RA.apply(b, {'vault': True})
                self.assertEqual(str(e.exception), 'layout_changed')
        b = save(RA.SEC, radio_section())
        for bad in ({'vault': 'yes'}, {'station': True}):
            with self.assertRaises(fl.FeatureError):
                RA.apply(b, bad)


class ShopIntros(unittest.TestCase):
    def test_from_the_empty_row(self):
        b = save(SI.SEC, shops_section())
        r = SI.read(b)
        self.assertEqual((r['seen'], r['missing'], len(r['shops'])), (0, 13, 13))
        self.assertIn('Rideout Customs', [x['name'] for x in r['shops']])
        out, log = SI.apply(b, {'experimental': True, 'mark': 'all'})
        rows = b','.join(SI.ROW % h for h in SI.SHOPS)
        self.assertEqual(text(out, SI.SEC), shops_section(b'[' + rows + b']'))
        self.assertEqual(SI.ROW % 0x7ccf6b5b, b'{"$0x94c33bd6":{"$data":"0x7ccf6b5b"},"$0x36671760":1}')
        self.assertEqual(_sec_diff(b, out), {SI.SEC})
        self.assertEqual((log[0]['from'], log[0]['to'], len(log[0]['shops'])), (0, 13, 13))
        self.assertEqual(SI.read(out)['missing'], 0)
        self.assertEqual(SI.apply(out, {'experimental': True, 'mark': 'all'}), (out, []))

    def test_rows_already_there_are_kept_first_and_byte_for_byte(self):
        have = [0x7ccf6b5b, 0xfab575e7]
        b = save(SI.SEC, shops_section(b'[' + b','.join(SI.ROW % h for h in have) + b']'))
        out, log = SI.apply(b, {'experimental': True, 'mark': 'all'})
        add = [h for h in SI.SHOPS if h not in have]
        self.assertEqual(text(out, SI.SEC), shops_section(b'[' + b','.join(SI.ROW % h for h in have + add) + b']'))
        self.assertEqual(log[0]['from'], 2)

    def test_gated_behind_experimental(self):
        b = save(SI.SEC, shops_section())
        for ch in ({'mark': 'all'}, {'mark': 'all', 'experimental': False}, {'mark': 'all', 'experimental': 1}):
            with self.subTest(ch=ch), self.assertRaises(fl.FeatureError) as e:
                SI.apply(b, ch)
            self.assertEqual(str(e.exception), 'experimental_off')
        with self.assertRaises(fl.FeatureError) as e:
            SI.apply(b, {'experimental': True, 'mark': 'some'})
        self.assertEqual(str(e.exception), 'bad_request')
        self.assertEqual(SI.apply(b, {'experimental': True}), (b, []))

    def test_other_shapes_left_alone(self):
        bad = [b'[' + SI.EMPTY_ROW + b',' + SI.ROW % 0x7ccf6b5b + b']',                  # the empty row beside a real one
               b'[{"$0x94c33bd6":{"$data":"0x7ccf6b5b"},"$0x36671760":2}]',             # a count the game never writes
               b'[' + SI.ROW % 0x7ccf6b5b + b',' + SI.ROW % 0x7ccf6b5b + b']',           # a shop twice
               b'[{"$0x36671760":1,"$0x94c33bd6":{"$data":"0x7ccf6b5b"}}]',             # the keys the other way round
               b'[]']
        for x in bad:
            with self.subTest(x=x):
                b = save(SI.SEC, shops_section(x))
                self.assertEqual(SI.read(b)['problem'], 'layout_changed')
                with self.assertRaises(fl.FeatureError) as e:
                    SI.apply(b, {'experimental': True, 'mark': 'all'})
                self.assertEqual(str(e.exception), 'layout_changed')

    def test_the_shop_list_is_the_game_files(self):
        for h, k in SI.SHOPS.items():
            self.assertEqual(fl.joaat(k), h, k)
            self.assertTrue(k.startswith(('modshop_', 'bikemodshop_')), k)
            self.assertNotEqual(SI.name(h), fl.hexid(h), k)               # named from the game text


@unittest.skipUnless(HERE, 'the decrypted saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_every_save_once_and_only_once(self):
        for p in SAVES:
            with self.subTest(p=p):
                b = _load(p)
                for mod, ch in ((NA, {'read': 'all'}), (RA, {'vault': True}), (SI, {'experimental': True, 'mark': 'all'})):
                    out, log = mod.apply(b, ch)
                    self.assertEqual(_sec_diff(b, out), {mod.SEC} if log else set())
                    self.assertEqual(mod.apply(out, ch), (out, []))
                    self.assertEqual(len(fl.Save(out).secs), len(fl.Save(b).secs))

    def test_news_rows_match_what_the_game_writes_later(self):
        # the playthrough's first save, marked read, holds each article exactly as the game wrote it once read
        out, _ = NA.apply(_load(FIRST), {'read': 'all'})
        late = NA._rows(text(_load(LATE), NA.SEC))
        rows = NA._rows(text(out, NA.SEC))
        self.assertEqual([a for a, _, _ in rows], [a for a, _, _ in late[:len(rows)]])   # the game only appends
        t, tl = text(out, NA.SEC), text(_load(LATE), NA.SEC)
        read_late = [(a, s) for a, f, s in late if f == 1]
        self.assertTrue(read_late)
        for a, (vs, ve) in read_late:
            mine = next(s for x, _, s in rows if x == a) if a in {x for x, _, _ in rows} else None
            if mine:
                self.assertEqual(t[mine[0]:mine[1]], tl[vs:ve])

    def test_vault_list_matches_a_game_written_one(self):
        out, _ = RA.apply(_load(LATE), {'vault': True})
        (s, e), state = RA._stations(text(out, RA.SEC))
        (gs, ge), gstate = RA._stations(text(_load(VAULT_SAVE), RA.SEC))
        self.assertEqual((state, gstate), ('on', 'on'))
        self.assertEqual(text(out, RA.SEC)[s:e], text(_load(VAULT_SAVE), RA.SEC)[gs:ge])
        self.assertEqual(RA._rows(text(out, RA.SEC))[1], RA._rows(text(_load(LATE), RA.SEC))[1])

    def test_shop_rows_match_game_written_ones(self):
        out, _ = SI.apply(_load(VAULT_SAVE), {'experimental': True, 'mark': 'all'})
        t, g = text(out, SI.SEC), text(_load(SHOPS_SAVE), SI.SEC)
        _, els, ids, _ = SI._list(t)
        _, gels, gids, _ = SI._list(g)
        _, _, before, _ = SI._list(text(_load(VAULT_SAVE), SI.SEC))
        self.assertEqual(ids[:len(before)], before)                       # the rows already there, first and in order
        both = [h for h in gids if h not in before]
        self.assertTrue(both)
        for h in both:
            self.assertEqual(t[slice(*els[ids.index(h)])], g[slice(*gels[gids.index(h)])])

    def test_through_savedit(self):
        b = _load(LATE)
        out, _ = savedit.apply(b, {'world': {'news': {'read': 'all'}, 'radio': {'vault': True}}})
        self.assertEqual(NA.read(out)['unread'], 0)
        self.assertTrue(RA.read(out)['vault']['unlocked'])
        out, _ = savedit.apply(b, {'completion': {'shopIntros': {'experimental': True, 'mark': 'all'}}})
        self.assertEqual(SI.read(out)['missing'], 0)
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'completion': {'shopIntros': {'mark': 'all'}}})
        with self.assertRaises(savedit.SaveError):
            savedit.apply(b, {'world': {'news': {'read': 'some'}}})


class Page(unittest.TestCase):
    def test_wired_in_and_translated(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for s in ('${radio}${vault}${news}${phone}', 'data-what="vault"', 'data-what="news"', 'data-act="si-mark"',
                  "cp3Fold('compShopIntros'", "d.shopIntros = {experimental: true, mark: 'all'}",
                  "if (!b.checked && draftOf(S.slot).completion.shopIntros)"):
            self.assertIn(s, js)
        app = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("'radio', 'contacts', 'news')", app)
        self.assertIn("('shopIntros', lambda: shopintros.read(b))", app)
        self.assertIn("('news', newsapp)", app)
        self.assertIn('shopIntros', savedit.COMPLETION_KEYS)
        self.assertNotIn('shopIntros', savedit.COMPLETION_PARTS)          # no 100% line
        en = ['Unlock The Vault Radio', 'News articles', 'Mod shop intros', 'Mark all unread articles read ({0})',
              'Record the {0} missing intros as seen', 'Intros seen: {0} of {1}', 'Articles in this save: {0}. Unread: {1}.',
              'The Vault Radio is a station the game unlocks when you find its playlist poster.',
              'This unlocks the station the way the game records it, without the poster: the poster still counts for {0} on its own.',
              'News articles appear on the phone as the story goes on.',
              'This marks every article this save already has as read, the way the game marks one when you open it.',
              'Articles the story hasn’t published yet aren’t added.',
              'The first time you visit a mod shop, the game shows its intro and records it.',
              'This records the intro of every mod shop as already seen, the way the game records one, so it doesn’t come up again.',
              'Only adds records; none is taken away.', 'The game may show an intro again anyway.',
              'Experimental: not tested on a PS5 yet.', 'Keep a copy of your save.']
        for s in en:                                                      # the page says each text the way it is keyed
            if '{' not in s:
                self.assertIn(s, js)
        langs = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(langs), 15)
        for f in langs:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in en:
                self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s], (f.name, s))

    def test_no_em_dash_in_the_new_texts(self):
        for p in ('engine/newsapp.py', 'engine/shopintros.py'):
            self.assertNotIn('—', (ROOT / p).read_text(encoding='utf-8'), p)


if __name__ == '__main__':
    unittest.main()
