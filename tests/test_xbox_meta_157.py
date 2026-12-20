"""xbox_game_missing on the account that plays GTA VI, 1.57.0 (fxtment, 1gorixxx, Discord, 10 Dec 2026; 1.56.0, Windows
and the Xbox app, an Xbox Series S): "No GTA VI cloud storage metadata was found for this account." when confirming the
account they play GTA VI on, while another account worked; "the name is the same, everything matches, but it doesn't
search for it".

GTA VI was offered only when the account's Title Hub play history listed it with both its SCID and PFN. Nothing on the PC
was read for it (GTA VI isn't on PC): what Title Hub gave for one account and not another decided. Now (discovery.py)
the history is read, GTA VI's own Title Hub entry is asked for when the history doesn't list it with both ids, and
what's still missing comes from GTA VI's own ids; Xbox cloud storage then says whether the account has GTA VI saves, and
when it has none the card says why (xbox_cloud_not_found: played but nothing in the cloud; xbox_game_not_played: not in
the history either, most often another account in the Xbox app), names the account checked, and says downloads already
made stay on the PC.

Fakes only: never contacts Xbox, starts PowerShell or uses player data."""
import base64
import copy
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_xbox_cloud as TX                              # noqa: E402  (puts engine/ on the path)
import test_problem_cards as PC                           # noqa: E402
import app                                                # noqa: E402
from xbox_cloud import controller as controller_mod, discovery, errors, workspaces   # noqa: E402
from xbox_cloud.common import GTA6_PFN, GTA6_SCID, GTA6_TITLE_ID, ToolError, require_gta6   # noqa: E402
from xbox_cloud.controller import Controller              # noqa: E402
from xbox_cloud.storage import Storage                    # noqa: E402
from xbox_cloud.transport import ServiceError             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCID = '00000000-0000-0000-0000-00007952987a'
GTA = {'titleId': GTA6_TITLE_ID, 'name': 'Grand Theft Auto VI', 'serviceConfigId': SCID, 'pfn': GTA6_PFN,
       'devices': ['XboxSeries'], 'titleHistory': {'lastTimePlayed': '2026-12-09T20:00:00Z'}}


def others(n, start=1):
    return [{'titleId': str(5000 + i), 'name': 'Other game %d' % i, 'serviceConfigId': '00000000-0000-0000-0000-0000%08x' % (5000 + i),
             'pfn': 'Other.Game%d_abc' % i} for i in range(start, start + n)]


class TitleHub:
    """A broker that answers Title Hub as scripted: history pages (lists of titles, or a status), the direct lookup (a
    list of titles, or a status). Keeps every request; anything else is refused like the real broker."""
    def __init__(self, pages=((),), lookup=(), xuid='1000', gamertag='Tester'):
        self.pages, self.lookup = list(pages), lookup
        self.state = {'xuid': xuid, 'gamertag': gamertag, 'server_profile_verified': True}
        self.target = {'xuid': xuid}
        self.stream = object()
        self.sent = []

    @staticmethod
    def reply(body, status=200):
        return {'status': status, 'headers': {}, 'body_base64': base64.b64encode(json.dumps(body).encode()).decode()}

    def exchange(self, payload):
        self.sent.append(payload)
        url = payload['url']
        assert payload['method'] == 'GET', payload
        if url.startswith(discovery.history_url(self.state['xuid'])):
            i = sum(1 for p in self.sent if 'titlehistory' in p['url']) - 1
            page = self.pages[i]
            if isinstance(page, int):
                return self.reply({}, page)
            body = {'titles': list(page)}
            if i + 1 < len(self.pages):
                body['pagingInfo'] = {'continuationToken': 'page%d' % (i + 1)}
            return self.reply(body)
        if url == discovery.lookup_url(self.state['xuid']):
            if isinstance(self.lookup, int):
                return self.reply({}, self.lookup)
            return self.reply({'xuid': self.state['xuid'], 'titles': list(self.lookup)})
        raise ToolError('Native request failed: 0x80131500 / Refused / x / Broker target outside confirmed account/title')

    def close(self):
        self.stream = None

    def lookups(self):
        return [p for p in self.sent if 'titleid(' in p['url']]


class Discovery(unittest.TestCase):
    def test_listed_with_both_ids_reads_the_history_only(self):
        report = {}
        hub = TitleHub([others(3) + [GTA]])
        games = discovery.discover(hub, report)
        self.assertEqual(len(games), 1)
        g = games[0]
        self.assertEqual((g['id'], g['ready'], g['source'], g['inHistory']), (GTA6_TITLE_ID, True, 'history', True))
        self.assertEqual((g['target']['scid'], g['target']['pfn'], g['target']['xuid']), (SCID, GTA6_PFN, '1000'))
        self.assertEqual(hub.lookups(), [])
        self.assertEqual((report['titles'], report['pages'], report['filled']), (4, 1, []))

    def test_not_in_a_long_history_asks_for_gta6_directly(self):
        # 100 titles, no next page: Title Hub may have stopped there (the account plays a lot of games)
        report = {}
        hub = TitleHub([others(100)], lookup=[GTA])
        g = discovery.discover(hub, report)[0]
        self.assertEqual(g['source'], 'lookup')
        self.assertTrue(g['inHistory'])                      # the entry itself says it was played
        self.assertTrue(report['truncated'])
        self.assertEqual(len(hub.lookups()), 1)
        self.assertIn('/titles/titleid(%s)/decoration/' % GTA6_TITLE_ID, hub.lookups()[0]['url'])
        self.assertEqual(report['lookup'], 'ok')

    def test_the_history_and_the_lookup_without_ids_use_gta6s_own(self):
        bare = {'titleId': int(GTA6_TITLE_ID), 'name': 'Grand Theft Auto VI'}        # an int title ID, no SCID, no PFN
        report = {}
        g = discovery.discover(TitleHub([others(2) + [bare]], lookup=[bare]), report)[0]
        self.assertEqual((g['target']['scid'], g['target']['pfn']), (GTA6_SCID, GTA6_PFN))
        self.assertEqual(report['filled'], ['scid', 'pfn'])
        self.assertEqual(report['lookup'], 'without scid+pfn')
        self.assertTrue(g['inHistory'])
        self.assertIs(require_gta6(g['target']), g['target'])

    def test_an_scid_that_isnt_gta6s_is_replaced(self):
        odd = dict(GTA, serviceConfigId='12345678-0000-0000-0000-000000000001')
        report = {}
        g = discovery.discover(TitleHub([[odd]], lookup=[odd]), report)[0]
        self.assertEqual(g['target']['scid'], GTA6_SCID)
        self.assertEqual(report['filled'], ['scid'])

    def test_not_listed_anywhere_still_offers_gta6_and_says_so(self):
        report = {}
        g = discovery.discover(TitleHub([others(5)], lookup=404), report)[0]
        self.assertEqual((g['source'], g['inHistory'], g['name']), ('known', False, 'Grand Theft Auto VI'))
        self.assertEqual((g['target']['scid'], g['target']['pfn'], g['target']['title_id']), (GTA6_SCID, GTA6_PFN, GTA6_TITLE_ID))
        self.assertEqual(report['lookup'], 'HTTP 404')
        self.assertFalse(report['truncated'])
        # a lookup entry with no play history: offered, but not played on this account
        g = discovery.discover(TitleHub([others(5)], lookup=[dict(GTA, titleHistory=None)]), {})[0]
        self.assertEqual((g['source'], g['inHistory']), ('lookup', False))

    def test_a_refused_history_isnt_the_end(self):
        report = {}
        g = discovery.discover(TitleHub([403], lookup=[GTA]), report)[0]
        self.assertEqual(report['history'], 'HTTP 403')
        self.assertEqual(g['source'], 'lookup')

    def test_a_lookup_the_broker_refuses_isnt_the_end(self):
        class Refusing(TitleHub):
            def exchange(self, payload):
                if 'titleid(' in payload['url']:
                    self.sent.append(payload)
                    raise ToolError('Native request failed: 0x80131501 / Validate / System.Management.Automation.RuntimeException / '
                                    'Broker target outside confirmed account/title')
                return super().exchange(payload)
        report = {}
        g = discovery.discover(Refusing([others(2)]), report)[0]
        self.assertEqual((g['source'], report['lookup']), ('known', 'failed (Validate 0x80131501)'))
        self.assertIn('direct lookup: failed (Validate 0x80131501)', discovery.summary(report))

    def test_pages_are_followed(self):
        report = {}
        hub = TitleHub([others(100), others(100, 101), [GTA]])
        g = discovery.discover(hub, report)[0]
        self.assertEqual((report['pages'], report['titles'], g['source']), (3, 201, 'history'))
        self.assertIn('continuationToken=page2', hub.sent[2]['url'])

    def test_the_broker_failing_still_fails(self):
        class Dead(TitleHub):
            def exchange(self, payload):
                raise ToolError('Native request failed: 0x80072EE2 / HttpSend / System.Net.WebException / timed out')
        with self.assertRaisesRegex(ToolError, 'HttpSend'):
            discovery.discover(Dead())

    def test_only_gta6_is_asked_for_and_kept(self):
        named = {'titleId': '1234', 'name': 'GTA VI', 'serviceConfigId': str(SCID).replace('7952987a', '000004d2'), 'pfn': 'X.Y_z'}
        report = {}
        hub = TitleHub([others(4) + [named]], lookup=[dict(GTA, titleHistory=None), named])
        games = discovery.discover(hub, report)
        self.assertEqual([g['id'] for g in games], [GTA6_TITLE_ID])
        self.assertEqual(report['named'], ['1234'])
        for p in hub.sent:
            self.assertTrue(p['url'].startswith(discovery.history_url('1000') + '?') or p['url'] == discovery.lookup_url('1000'), p['url'])
        line = discovery.summary(report, 'Tester')
        self.assertIn('account Tester', line)
        self.assertIn('5 titles in 1 page(s), GTA VI not listed', line)
        self.assertIn('named GTA VI under title ID 1234', line)
        self.assertNotIn('Other game', line)


class Broker(unittest.TestCase):
    PS = (ROOT / 'engine/xbox_cloud/windows/native_storage_broker.ps1').read_text('utf-8')

    def test_the_lookup_is_gta6s_only_and_a_get(self):
        self.assertIn("$titleLookup = 'https://titlehub.xboxlive.com/users/xuid(' + $target.xuid + ')/titles/titleid(2035456122)/'", self.PS)
        line = next(l for l in self.PS.splitlines() if '$isDiscovery =' in l)
        self.assertIn("$method -eq 'GET' -and (", line)
        self.assertIn('$url.StartsWith($titleLookup, [StringComparison]::Ordinal)', line)
        self.assertEqual(int(GTA6_TITLE_ID), 0x7952987A)
        self.assertTrue(discovery.lookup_url('1000').startswith('https://titlehub.xboxlive.com/users/xuid(1000)/titles/titleid(2035456122)/'))


class Account(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.old_state, self.old_job = copy.deepcopy(app.STATE), copy.deepcopy(app.JOB)
        self.patches = [patch.object(app, 'DATA', self.data), patch.object(app, 'xbox_keys', lambda: TX.KEYS)]
        for p in self.patches:
            p.start()
        app.STATE.update(localEdit=False, session=None, slots=[], user=None, xboxCloudSession=None)
        app.JOB.update(status='idle', log=[])
        self.c = Controller(app)

    def tearDown(self):
        self.c.close()
        app.STATE.clear(); app.STATE.update(self.old_state)
        app.JOB.clear(); app.JOB.update(self.old_job)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def sign_in(self, hub):
        with patch.object(self.c, 'broker_for', lambda target=None: hub):
            self.c.sign_in()

    def confirm(self, listing):
        """confirm() with a broker that's a TitleHub and a cloud whose container list is `listing`: (containers, pages),
        or an exception."""
        def listed(storage):
            if isinstance(listing, Exception):
                raise listing
            return listing
        hub = TitleHub()
        hub.state['gamertag'] = self.c.identity['gamertag']
        with patch.object(self.c, 'broker_for', lambda target=None: hub), patch.object(Storage, 'list_containers', listed):
            self.c.confirm(GTA6_TITLE_ID)
        return hub

    def test_sign_in_offers_gta6_and_logs_what_it_found(self):
        self.sign_in(TitleHub([others(100)], lookup=404, gamertag='Igor'))
        pub = self.c.public()
        self.assertEqual(pub['games'], [{'id': GTA6_TITLE_ID, 'name': 'Grand Theft Auto VI', 'inHistory': False}])
        self.assertEqual(pub['identity'], {'gamertag': 'Igor', 'xuid': '1000'})
        log = ' '.join(l['m'] for l in app.JOB['log'])
        self.assertIn('Xbox sign-in: account Igor; game history: 100 titles in 1 page(s), GTA VI not listed', log)
        self.assertIn('history may be cut short', log)

    def test_no_saves_and_not_played_is_xbox_game_not_played(self):
        self.sign_in(TitleHub([others(3)], lookup=404, gamertag='Igor'))
        for listing in (([], []), ServiceError('ListContainers', 404, None, None)):
            with self.assertRaises(errors.CodedError) as e:
                self.confirm(listing)
            self.assertEqual(e.exception.code, 'xbox_game_not_played')
            self.assertIn('reason not_in_history', e.exception.detail)
            self.assertIn('account Igor', e.exception.detail)
            self.assertIn('HTTP 404' if isinstance(listing, Exception) else 'no saves (HTTP 200)', e.exception.detail)
            self.assertIsNone(self.c.storage)
            self.assertEqual(errors.classify(e.exception)[0], 'xbox_game_not_played')

    def test_played_but_no_saves_is_xbox_cloud_not_found(self):
        self.sign_in(TitleHub([[GTA]], gamertag='fx'))
        with self.assertRaises(errors.CodedError) as e:
            self.confirm(([], []))
        self.assertEqual(e.exception.code, 'xbox_cloud_not_found')
        self.assertIn('reason cloud_empty', e.exception.detail)
        self.assertIn('account fx; game history: 1 titles in 1 page(s), GTA VI listed', e.exception.detail)

    def test_other_refusals_stay_what_they_are(self):
        self.sign_in(TitleHub([[GTA]]))
        with self.assertRaises(ServiceError) as e:
            self.confirm(ServiceError('ListContainers', 403, None, None))
        self.assertEqual(errors.classify(e.exception)[0], 'xbox_cloud_denied')

    def test_saves_in_the_cloud_connect_with_gta6s_own_ids(self):
        self.sign_in(TitleHub([others(3)], lookup=404))
        self.confirm(([{'fileName': 'SARC0001,savedGame'}], []))
        self.assertIsNotNone(self.c.storage)
        self.assertEqual((self.c.target['scid'], self.c.target['pfn']), (GTA6_SCID, GTA6_PFN))
        self.assertTrue(self.c.public()['connected'])

    def test_confirm_with_no_account_checked_says_so(self):
        with self.assertRaises(errors.CodedError) as e:
            self.c.confirm(GTA6_TITLE_ID)
        self.assertEqual((e.exception.code, e.exception.detail.split(':')[0]), ('xbox_game_missing', 'reason not_checked'))

    def test_other_accounts_downloads_are_kept_and_said(self):
        # a download of account 2000 on disk; account 1000 signs in: none of its own, and the page says the other stays
        self.c.storage = TX.MemoryStorage()
        self.c.storage.identity.xuid = '2000'
        self.c.download()
        folder = self.c.batch
        self.c.storage = None
        self.sign_in(TitleHub([[GTA]]))
        self.assertIsNone(self.c.batch)
        self.assertTrue(folder.is_dir())
        self.assertEqual(self.c.public()['otherDownloads'], 1)
        # its own account gets it back
        self.sign_in(TitleHub([[GTA]], xuid='2000'))
        self.assertEqual(self.c.batch, folder)
        self.assertEqual(self.c.public()['otherDownloads'], 0)


class Page(unittest.TestCase):
    XB = (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
    JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    TEXTS = ('Save Garage didn’t find GTA VI in this account’s Xbox game history. If your Xbox privacy settings hide your game history or achievements, it can’t be seen there. When you choose Use this account, Save Garage looks for its GTA VI cloud saves anyway.',
             'No download of this account yet. Downloads of your other Xbox accounts stay on this PC: sign in with that account to see its last one.',
             'Xbox account checked:')

    def test_the_page_names_the_account_and_says_downloads_stay(self):
        self.assertIn("const ACCOUNT_CODES = ['xbox_game_not_played', 'xbox_cloud_not_found', 'xbox_cloud_denied', 'xbox_game_missing'];", self.XB)
        self.assertIn('e={...e,account:cloud().identity.gamertag}', self.XB)
        self.assertIn("c.games[0].inHistory===false?", self.XB)
        self.assertIn('c.otherDownloads?', self.XB)
        self.assertNotIn('No GTA VI cloud storage metadata was found', self.XB)
        for t in self.TEXTS[:2]:
            self.assertIn(t, self.XB)
        self.assertNotIn('PowerShell', between(self.JS, 'xbox_cloud_not_found: {', 'xbox_app_missing: {'))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards(self):
        out = PC.node("""const ctx = {kind: 'xbox', errText: () => ''};
          console.log(JSON.stringify({gone: problemOf({code: 'xbox_game_not_played', detail: 'reason not_in_history', account: 'Igor<1>'}, ctx),
            empty: problemOf({code: 'xbox_cloud_not_found'}, ctx), missing: problemOf({code: 'xbox_game_missing'}, ctx),
            card: problemCard({code: 'xbox_game_not_played', detail: 'reason not_in_history', account: 'Igor<1>'}, {ctx})}));""")
        gone, empty, card = out['gone'], out['empty'], out['card']
        self.assertEqual(gone['title'], 'GTA VI isn’t on this Xbox account')
        self.assertEqual(gone['tone'], 'warn')
        self.assertEqual(gone['fix'], {'xboxAct': 'app', 'label': 'Open Xbox app'})
        self.assertIn('Error code: xbox_game_not_played\nreason not_in_history', gone['raw'])
        steps = json.dumps(gone['steps']) + json.dumps(empty['steps'])
        self.assertIn('Downloads you already made stay on this PC.', steps)
        self.assertIn('sign in with the account you play GTA VI on', steps)
        self.assertNotIn('PowerShell', steps)
        self.assertLessEqual(len(gone['steps']), 5)
        self.assertEqual(empty['fix'], {'xbox': 'signin', 'label': 'Go to Sign in'})
        self.assertEqual(out['missing']['title'], 'Check your Xbox account first')
        self.assertIn('<span>Xbox account checked:</span> <code dir="ltr" data-no-i18n>Igor&lt;1&gt;</code>', card)
        self.assertIn('data-xbox-action="app"', card)

    def test_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for k in self.TEXTS:
                self.assertTrue(d.get(k), (f.stem, k))
                self.assertNotIn('\u2014', d[k])


class Privacy(unittest.TestCase):
    """1.57.0, fxtment (Discord, 10 Dec 2026), who had "No GTA VI cloud storage metadata was found for this account" on
    1.56.0: "if you have the achievements hidden on your profile, it won't connect". Xbox privacy settings that hide the
    game and app history keep GTA VI out of Title Hub. A hidden history must not stop the download: GTA VI's own ids
    reach Xbox cloud storage, which decides. The details and the cards name the privacy setting."""
    PRIVATE = (([()], ()), ([403], 403), ([()], 403), ([others(4)], [dict(GTA, titleHistory=None, serviceConfigId=None, pfn=None)]))

    class Cloud(TitleHub):
        """Title Hub as scripted, and GTA VI's Connected Storage container list: `blobs` (or a status). Keeps the storage
        requests, so the test sees which SCID and PFN reached the cloud."""
        def __init__(self, *a, blobs=(), **k):
            super().__init__(*a, **k)
            self.blobs, self.storage = blobs, []

        def exchange(self, payload):
            if '/connectedstorage/' in payload['url']:
                self.storage.append(payload)
                if isinstance(self.blobs, int):
                    return self.reply({}, self.blobs)
                return self.reply({'blobs': list(self.blobs)})
            return super().exchange(payload)

    setUp, tearDown, sign_in = Account.setUp, Account.tearDown, Account.sign_in

    def connect(self, pages, lookup, blobs):
        self.sign_in(self.Cloud(pages, lookup=lookup, gamertag='fxtment'))
        hub = self.Cloud(pages, lookup=lookup, blobs=blobs, gamertag='fxtment')    # a new broker, as confirm starts one
        with patch.object(self.c, 'broker_for', lambda target=None: hub):
            self.c.confirm(GTA6_TITLE_ID)
        return hub

    def test_a_hidden_history_reads_as_hidden(self):
        for (pages, lookup), hidden in zip(self.PRIVATE, ('empty', 'refused', 'empty', '')):
            report = {}
            g = discovery.discover(TitleHub(pages, lookup=lookup), report)[0]
            self.assertEqual((g['ready'], g['inHistory'], report['hidden'], g['historyHidden']), (True, False, hidden, bool(hidden)))
            self.assertEqual((g['target']['scid'], g['target']['pfn']), (GTA6_SCID, GTA6_PFN))
            line = discovery.summary(report, 'fxtment')
            self.assertEqual('history looks hidden' in line, bool(hidden), line)
        self.assertIn('game history: 0 titles in 1 page(s), GTA VI not listed; history looks hidden or empty (Xbox privacy settings can hide it)',
                      discovery.summary(discovery.discover(TitleHub([()], lookup=()), r := {}) and r))
        # a refused history: the sign-in carries on and says Title Hub refused it
        r = {}
        discovery.discover(TitleHub([403], lookup=403), r)
        self.assertIn('game history: 0 titles in 0 page(s) (HTTP 403), GTA VI not listed; history looks hidden (Title Hub refused it', discovery.summary(r))
        # listed: never called hidden, whatever else
        r = {}
        discovery.discover(TitleHub([403], lookup=[GTA]), r)
        self.assertNotIn('history looks hidden', discovery.summary(r))

    def test_a_hidden_history_with_saves_in_the_cloud_connects(self):
        for pages, lookup in self.PRIVATE:
            hub = self.connect(pages, lookup, [{'fileName': 'SARC0001,savedGame'}])
            self.assertTrue(self.c.public()['connected'], (pages, lookup))
            self.assertEqual((self.c.target['scid'], self.c.target['pfn'], self.c.target['xuid']), (GTA6_SCID, GTA6_PFN, '1000'))
            # what reached Xbox cloud storage: GTA VI's own SCID in the URL, its PFN in the headers
            self.assertEqual(len(hub.storage), 1)
            self.assertIn('/connectedstorage/users/xuid(1000)/scids/%s' % GTA6_SCID, hub.storage[0]['url'])
            self.assertEqual(hub.storage[0]['headers'].get('x-xbl-pfn'), GTA6_PFN)
            self.assertEqual(self.c.public()['games'][0]['inHistory'], False)
            self.c.close()

    def test_a_hidden_history_and_an_empty_cloud_names_the_privacy_setting(self):
        for (pages, lookup), hidden in zip(self.PRIVATE, (True, True, True, False)):
            for blobs, cloud in (((), 'no saves (HTTP 200)'), (404, 'HTTP 404')):
                with self.assertRaises(errors.CodedError) as e:
                    self.connect(pages, lookup, blobs)
                self.assertEqual(e.exception.code, 'xbox_game_not_played')
                self.assertIn('reason not_in_history; cloud: %s; account fxtment' % cloud, e.exception.detail)
                self.assertEqual('history looks hidden' in e.exception.detail, hidden, e.exception.detail)
                self.assertIsNone(self.c.storage)
                self.assertEqual(errors.classify(e.exception)[0], 'xbox_game_not_played')

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_the_cards_name_the_privacy_setting(self):
        out = PC.node("""const ctx = {kind: 'xbox', errText: () => ''};
          const d = 'reason not_in_history; cloud: HTTP 404; account fx; game history: ';
          console.log(JSON.stringify({
            plain: problemOf({code: 'xbox_game_not_played', detail: d + '12 titles in 1 page(s), GTA VI not listed'}, ctx),
            hidden: problemOf({code: 'xbox_game_not_played', detail: d + '0 titles in 1 page(s), GTA VI not listed; history looks hidden or empty (Xbox privacy settings can hide it)'}, ctx),
            denied: problemOf({code: 'xbox_cloud_denied', detail: 'ListContainers HTTP 403', log: [{m: 'Xbox sign-in: account fx; game history: 0 titles in 0 page(s) (HTTP 403), GTA VI not listed'}]}, ctx),
            deniedListed: problemOf({code: 'xbox_cloud_denied', detail: 'ListContainers HTTP 403', log: ['Xbox sign-in: account fx; game history: 3 titles in 1 page(s), GTA VI listed']}, ctx),
            empty: problemOf({code: 'xbox_cloud_not_found'}, ctx)}));""")
        privacy = 'If your Xbox privacy settings hide your game history or achievements, Save Garage may not find GTA VI. Let others see your game and app history, then choose Check Xbox account again.'
        first = lambda s: s[0] if isinstance(s, str) else s[0]
        steps = lambda p: [first(s) for s in p['steps']]
        self.assertEqual(steps(out['plain']).index(privacy), 1)          # high: right after checking the account
        self.assertEqual(steps(out['hidden']).index(privacy), 0)         # first when the history looked hidden
        self.assertEqual(steps(out['hidden']).count(privacy), 1)
        self.assertEqual(len(out['plain']['steps']), 5)
        self.assertEqual(out['plain']['steps'][1][1], 'On your Xbox: Settings, Account, Privacy & online safety, Xbox privacy.')
        self.assertIn('Xbox privacy settings hide this account’s game history', out['plain']['why'])
        self.assertEqual(steps(out['denied'])[0], privacy)
        self.assertNotIn(privacy, steps(out['deniedListed']))
        self.assertNotIn(privacy, steps(out['empty']))                   # GTA VI was in the history: not this
        for p in out.values():
            text = json.dumps(p['steps'])
            self.assertNotIn('PowerShell', text)
            self.assertNotIn('http', text.replace('xboxAct', ''))

    def test_every_language(self):
        texts = ('If your Xbox privacy settings hide your game history or achievements, Save Garage may not find GTA VI. Let others see your game and app history, then choose Check Xbox account again.',
                 'On your Xbox: Settings, Account, Privacy & online safety, Xbox privacy.',
                 'Save Garage checked the account signed in to the Xbox app on this PC. It didn’t find GTA VI in the account’s Xbox game history, and Xbox cloud storage has no GTA VI saves for it. Either the Xbox app is signed in to a different account from the one you play GTA VI on, or Xbox privacy settings hide this account’s game history.',
                 'If it is the right account, start GTA VI on your Xbox while online, save once, go to Home and wait a minute, then choose Check Xbox account again.',
                 Page.TEXTS[0])
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8') + (ROOT / 'ui' / 'xbox-download.js').read_text('utf-8')
        for t in texts:
            self.assertIn(t, js)
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in texts:
                self.assertTrue(d.get(t), (f.stem, t[:40]))
                self.assertNotIn('\u2014', d[t])


def between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


if __name__ == '__main__':
    unittest.main()
