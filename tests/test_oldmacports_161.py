"""oldmacports-161 (GitHub #374, macOS 10.12.6, 1.60.1): sending back ended with send_permission, "[Errno 13] Permission
denied" binding TCP 1004, and only a start with sudo got the save across, which then left config.json owned by root.
macOS before 10.14 lets only root bind a port below 1024. Now:
- engine/privports.py tells such a Mac (old_mac_ports, from platform.mac_ver) and the page's card says why and the way
  through, in words: start with administrator rights only for pairing or sending back, then the usual way again;
- a run with sudo (root, SUDO_UID and SUDO_GID) gives what it makes in the data folder back to the user who started it,
  never through a symbolic link, never outside the data folder, never another user's file;
- the macOS launcher offers that start on such a Mac only.
Temporary folders only; nothing is really given to another user (os.chown is a stand-in)."""
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(Path(__file__).resolve().parent)]
import privports as P                     # noqa: E402
import test_problem_cards as cards        # noqa: E402
import test_mac_launcher_157 as ml        # noqa: E402

DARWIN = 'darwin'


def ver(text):
    return lambda: (text, ('', '', ''), 'x86_64')


class MacVersion(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(P.mac_version(ver('10.12.6')), (10, 12, 6))
        self.assertEqual(P.mac_version(ver('14.5')), (14, 5))
        for bad in ('', '10.x', None):
            self.assertIsNone(P.mac_version(ver(bad)), bad)
        self.assertIsNone(P.mac_version(lambda: 1 / 0))

    def test_older_than_mojave_needs_admin_rights(self):
        for text in ('10.12.6', '10.13.6', '10.9', '10.11.6'):
            self.assertTrue(P.old_mac_ports(DARWIN, ver(text), lambda: 501), text)

    def test_mojave_and_later_dont(self):
        for text in ('10.14', '10.14.6', '10.15.7', '11.0', '12.7.4', '14.5', '26.1'):
            self.assertFalse(P.old_mac_ports(DARWIN, ver(text), lambda: 501), text)

    def test_root_unknown_and_other_systems_dont(self):
        self.assertFalse(P.old_mac_ports(DARWIN, ver('10.12.6'), lambda: 0))      # started with sudo: it can bind them
        self.assertFalse(P.old_mac_ports(DARWIN, ver(''), lambda: 501))            # version not known: no claim
        for plat in ('linux', 'win32'):
            self.assertFalse(P.old_mac_ports(plat, ver('10.12.6'), lambda: 501), plat)

    def test_state_says_it(self):
        import app
        with patch.object(app, 'OLD_MAC_PORTS', True):
            self.assertIs(app.public_state()['oldMacPorts'], True)


class SudoOwner(unittest.TestCase):
    def test_who_started_it(self):
        root = lambda: 0                                                          # noqa: E731
        self.assertEqual(P.sudo_owner({'SUDO_UID': '501', 'SUDO_GID': '20'}, root, DARWIN), (501, 20))
        self.assertEqual(P.sudo_owner({'SUDO_UID': '1000', 'SUDO_GID': '1000'}, root, 'linux'), (1000, 1000))
        self.assertEqual(P.sudo_owner({'SUDO_UID': '1000', 'SUDO_GID': '0'}, root, 'linux'), (1000, -1))
        self.assertEqual(P.sudo_owner({'SUDO_UID': '1000'}, root, 'linux'), (1000, -1))

    def test_nothing_without_sudo(self):
        root = lambda: 0                                                          # noqa: E731
        self.assertIsNone(P.sudo_owner({'SUDO_UID': '501', 'SUDO_GID': '20'}, lambda: 501, DARWIN))   # not root
        for env in ({}, {'SUDO_UID': ''}, {'SUDO_UID': '0', 'SUDO_GID': '0'}, {'SUDO_UID': 'x', 'SUDO_GID': '20'},
                    {'SUDO_UID': '-3'}):
            self.assertIsNone(P.sudo_owner(env, root, DARWIN), env)
        self.assertIsNone(P.sudo_owner({'SUDO_UID': '501'}, root, 'win32'))


class GiveBack(unittest.TestCase):
    """A data folder with a sudo run's files, links into a folder outside it, and a file of another user."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='sg_oldmac_'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.data = self.tmp / 'SaveGarage'
        self.outside = self.tmp / 'outside'
        self.outside.mkdir()
        (self.outside / 'secret').write_text('x')
        for rel in ('config.json', 'downloads/PS5-1/SARC0000', 'backups/b1.zip', 'logs/dt-source.log', 'consoles/x.json',
                    'other-user.txt'):
            p = self.data / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('x')
        os.symlink(str(self.outside / 'secret'), str(self.data / 'link-to-file'))
        os.symlink(str(self.outside), str(self.data / 'downloads' / 'link-to-dir'))
        self.calls = []
        real = os.lstat

        def lstat(p):           # everything reads as root's, except the other user's file
            st = real(p)
            fields = list(st)
            fields[stat.ST_UID] = 1234 if str(p).endswith('other-user.txt') else 0
            return os.stat_result(fields)
        p = patch.object(P.os, 'lstat', lstat)
        p.start()
        self.addCleanup(p.stop)

    def chown(self, path, uid, gid, follow_symlinks=True):
        self.assertFalse(follow_symlinks)
        self.calls.append((os.path.relpath(path, str(self.data)), uid, gid))

    def changed(self):
        return sorted(c[0] for c in self.calls)

    def test_the_whole_folder(self):
        n = P.give_back(self.data, owner=(501, 20), chown=self.chown)
        self.assertEqual(self.changed(), sorted(['.', 'backups', 'backups/b1.zip', 'config.json', 'consoles', 'consoles/x.json',
                                                 'downloads', 'downloads/PS5-1', 'downloads/PS5-1/SARC0000', 'logs',
                                                 'logs/dt-source.log']))
        self.assertEqual(n, len(self.calls))
        self.assertTrue(all(c[1:] == (501, 20) for c in self.calls))
        for path, _, _ in self.calls:                       # no link, nothing outside, not the other user's file
            self.assertNotIn('link', path)
            self.assertFalse(path.startswith('..'))
            self.assertNotEqual(path, 'other-user.txt')

    def test_only_with_sudo(self):
        with patch.object(P.os, 'geteuid', lambda: 501), patch.dict(P.os.environ, {'SUDO_UID': '501', 'SUDO_GID': '20'}):
            self.assertEqual(P.give_back(self.data, chown=self.chown), 0)
        with patch.object(P.os, 'geteuid', lambda: 0), patch.dict(P.os.environ, {'SUDO_UID': '0'}):
            self.assertEqual(P.give_back(self.data, chown=self.chown), 0)
        self.assertEqual(self.calls, [])
        with patch.object(P.os, 'geteuid', lambda: 0), patch.object(P.sys, 'platform', 'linux'), \
                patch.dict(P.os.environ, {'SUDO_UID': '1000', 'SUDO_GID': '1000'}):
            self.assertGreater(P.give_back(self.data, chown=self.chown), 0)
        self.assertTrue(all(c[1:] == (1000, 1000) for c in self.calls))

    def test_named_paths_inside_only(self):
        cfg = self.data / 'config.json'
        P.give_back(self.data, paths=[self.data, cfg, self.outside / 'secret', self.data / 'link-to-file',
                                      self.data / 'downloads' / 'link-to-dir' / 'secret', self.tmp],
                    recurse=False, owner=(501, 20), chown=self.chown)
        self.assertEqual(self.changed(), ['.', 'config.json'])

    def test_a_data_folder_that_is_a_link_is_left_alone(self):
        alias = self.tmp / 'alias'
        os.symlink(str(self.data), str(alias))
        self.assertEqual(P.give_back(alias, owner=(501, 20), chown=self.chown), 0)
        self.assertEqual(self.calls, [])

    def test_save_config_gives_config_json_back(self):
        import app
        got = []
        fresh = self.tmp / 'fresh'
        with patch.object(app, 'DATA', fresh), patch.dict(app.CFG, clear=True), \
                patch.object(app.privports, 'give_back', lambda *a, **k: got.append((a, k)) or 0):
            app.save_config(oldmacTest=True)
        self.assertEqual(got, [((fresh,), {'paths': [fresh, fresh / 'config.json'], 'recurse': False})])


SEND_ERR = {'code': 'send_permission', 'detail': 'bind refused on port TCP 1004 (the command port): [Errno 13] PermissionError',
            'refused': {'kind': 'port', 'port': 1004, 'op': 'bind', 'errno': 13}}
PAIR_ERR = {'code': 'pair_failed', 'detail': 'Pairing stopped (PermissionError: [Errno 13] Permission denied). Check the PS5, your network, and this computer\'s firewall.'}


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    def cards(self):
        return cards.node("""const S = %s, P = %s, out = {};
          out.send = problemOf(S, {kind: 'upload', os: 'mac', perm: true, oldMac: true});
          out.pair = problemOf(P, {kind: 'pair', os: 'mac', oldMac: true});
          out.sendNew = problemOf(S, {kind: 'upload', os: 'mac', perm: true, oldMac: false});
          out.sendFile = problemOf({...S, refused: {kind: 'file', path: '<data>/x'}}, {kind: 'upload', os: 'mac', oldMac: true});
          out.sendHigh = problemOf({...S, refused: {kind: 'port', port: 41004}}, {kind: 'upload', os: 'mac', oldMac: true});
          out.sendLinux = problemOf(S, {kind: 'upload', os: 'linux', oldMac: true});
          console.log(JSON.stringify(out));""" % (json.dumps(SEND_ERR), json.dumps(PAIR_ERR)))

    def test_the_old_mac_card(self):
        out = self.cards()
        send, pair = out['send'], out['pair']
        for p in (send, pair):
            self.assertEqual(p['title'], 'This Mac needs administrator rights to reach the PS5')
            self.assertIn('older than 10.14 (Mojave)', p['why'])
            self.assertIn('ports below 1024 only with administrator rights', p['why'])
            self.assertIn('ports 1004 to 1006', p['why'])
            steps = json.dumps(p['steps'])
            for words in ('Quit Save Garage.', 'Start it again with administrator rights, only for this.',
                          'Start Save Garage.command', 'type your Mac password', 'Afterwards, quit and start Save Garage the usual way.',
                          'gives the files it made back to you', 'update macOS to 10.14 or later'):
                self.assertIn(words, steps)
            # no command, no terminal, never the Linux steps (#345)
            self.assertNotRegex(steps + p['why'], r'(?i)\bsudo\b|sysctl|chown|open (a |the )?terminal|run this command')
            self.assertFalse(p.get('cmd'))
        self.assertEqual(send['key'], 'send_permission')
        self.assertTrue(send['why'].startswith('Nothing was sent, and your save is safe on this computer.'))
        self.assertEqual(send['steps'][2], 'Send again.')
        self.assertEqual(send['fix'], {'act': 'upload', 'label': 'Send again'})
        self.assertEqual(pair['steps'][2], 'Start pairing again.')
        self.assertNotIn('Linux', pair['why'])
        self.assertNotIn('permission', pair.get('help') or [])          # not the Linux answer in Help

    def test_only_for_an_old_mac_and_a_low_port(self):
        out = self.cards()
        for name in ('sendNew', 'sendFile', 'sendHigh', 'sendLinux'):
            self.assertNotEqual(out[name]['title'], 'This Mac needs administrator rights to reach the PS5', name)
        self.assertIn('Files and Folders', json.dumps(out['sendFile']['steps']))
        self.assertIn('sudo sysctl', json.dumps(out['sendLinux']['steps']))

    def test_every_text_in_every_language(self):
        out = self.cards()
        texts = set()
        for p in (out['send'], out['pair']):
            texts.update([p['title'], p['why']] + [x for s in p['steps'] for x in (s if isinstance(s, list) else [s])])
        tpl = (cards.between(cards.I18N, '  const NUM =', '  const SPLIT') + cards.between(cards.I18N, '  const SPLIT', '  const norm =')
               + cards.between(cards.I18N, '  const norm =', '  // the units a text') + cards.between(cards.I18N, '  // the units a text', '  // placeholders numbered')
               + cards.between(cards.I18N, '  // placeholders numbered', '\n  let lang'))
        units = cards.node(tpl + 'console.log(JSON.stringify(%s.map(units)));' % json.dumps(sorted(texts)))
        self.assertEqual(len(cards.LANGS), 15)
        for text, keys in zip(sorted(texts), units):
            for code, d in cards.LANGS.items():
                ok = bool(d.get(keys[0])) or all(d.get(k) for k in keys[1:]) and len(keys) > 1
                self.assertTrue(ok, (code, text))
                for k in keys:
                    self.assertNotIn('—', d.get(k) or '', (code, k))


class Launcher(unittest.TestCase):
    """The macOS launcher on macOS 10.12.6 (sw_vers, sudo and id stubbed), and on a newer one."""
    setUp = ml.MacLauncherTests.setUp
    installed_venv = ml.MacLauncherTests.installed_venv

    def stub(self, name, body):
        (self.bin / name).write_text('#!/bin/bash\n' + body, encoding='utf-8')
        (self.bin / name).chmod(0o755)

    def run_old(self, version, answer, sudo_ok=True):
        import pty
        import subprocess
        self.installed_venv(psutil=True)
        self.stub('sw_vers', 'echo %s\n' % version)
        self.stub('id', 'echo 501\n')
        self.stub('sudo', 'echo "sudo $*" >> "$STUB_LOG"\n[ "$1" = -v ] && exit %d\nexit 0\n' % (0 if sudo_ok else 1))
        env = {'HOME': str(self.home), 'PATH': str(self.bin), 'STUB_LOG': str(self.log), 'STUB_DIR': str(self.stubs),
               'STUB_PIP': 'ok', 'STUB_READ': '', 'STUB_VENV': '', 'STUB_APP': str(self.app)}
        master, slave = pty.openpty()
        try:
            os.write(master, answer.encode() + b'\n')
            r = subprocess.run(['/bin/bash', str(self.launcher)], cwd=str(self.td), env=env, stdin=slave,
                               capture_output=True, text=True, timeout=60)
        finally:
            os.close(slave)
            os.close(master)
        calls = self.log.read_text('utf-8').splitlines() if self.log.exists() else []
        return r.stdout + r.stderr, calls

    def test_admin_start_on_an_old_mac(self):
        out, calls = self.run_old('10.12.6', 'a')
        self.assertIn('This Mac runs macOS 10.12.6. Before macOS 10.14, pairing with the PS5 and sending a save back need administrator rights.', out)
        self.assertIn('sudo -v', calls)
        main = str(self.app / 'engine' / 'main.py')
        self.assertIn('sudo /usr/bin/env HOME=%s SAVEGARAGE_DESKTOP=1 %s %s --open' % (self.home, self.venv / 'bin' / 'python', main), calls)
        self.assertFalse([c for c in calls if c.startswith('app ')])        # not also started without

    def test_plain_return_starts_as_before(self):
        out, calls = self.run_old('10.13.6', '')
        self.assertIn('administrator rights', out)
        self.assertFalse([c for c in calls if c.startswith('sudo')])
        self.assertEqual(len([c for c in calls if c.startswith('app ')]), 1)

    def test_a_refused_password_starts_without(self):
        out, calls = self.run_old('10.12.6', 'a', sudo_ok=False)
        self.assertIn('Starting without administrator rights.', out)
        self.assertEqual([c for c in calls if c.startswith('sudo')], ['sudo -v'])
        self.assertEqual(len([c for c in calls if c.startswith('app ')]), 1)

    def test_a_newer_mac_is_never_asked(self):
        for version in ('10.14.6', '11.7', '14.5'):
            self.log.unlink() if self.log.exists() else None
            shutil.rmtree(str(self.venv), True)
            out, calls = self.run_old(version, 'a')
            self.assertNotIn('administrator rights', out, version)
            self.assertFalse([c for c in calls if c.startswith('sudo')], version)


if __name__ == '__main__':
    unittest.main()
