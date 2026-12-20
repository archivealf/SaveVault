"""1.52.0: the Completion tab's shooting ranges line says how the range rewards unlock (the exclusive guns like the
Pocketblast DSG and the silver and gold finishes come once a challenge is started at each range, even a failed one) and
that a range never opened gets no medals until it is opened and the line applied again; .88888 is credited for the map
medal icons on a PS5 next to sauronshotdogs (#117). Static checks on ui/app.js, the 14 translations, the README and
engine/activities2.py."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
NOTE = ('Then in the game, start a challenge at each range and quit it or fail it. Don’t finish it: a finished run '
        'below gold sets the medal back down. Each range’s rewards (the '
        'exclusive guns like the Pocketblast DSG, the silver and gold finishes and the Hillinger M306 TMR) unlock after '
        'that, one range at a time. A range you’ve never opened gets no medals: '
        'open it once, then Apply again.')
HEAD = ('{0} of {1}. Wins gold on every course, with the medal and unlock counters a completed save has. Scores aren’t '
        'written. With every course picked, it also writes each course’s own medals the way a completed save holds them, '
        'for the ranges the game has opened in this save. Tested on a PS5 by NexusRisen, sauronshotdogs and .88888: the '
        'game keeps them, and the map shows gold. ' + NOTE)
KEYS = [HEAD, HEAD + ' Save Garage {2} wrote these medals as gold; the game reads them as silver.']


class RangeRewards(unittest.TestCase):
    def test_ranges_help(self):
        line = next(x for x in JS.splitlines() if "l.key === 'shootingranges' ? 'Wins gold" in x)
        self.assertIn('Tested on a PS5 by NexusRisen, sauronshotdogs and .88888: the game keeps them, and the map shows gold. '
                      + NOTE + "'", line)
        self.assertNotIn('The reward gun came once he completed', JS)

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for k in KEYS:
                self.assertTrue(d.get(k), (f.name, k[-40:]))
                self.assertIn('.88888', d[k])
                self.assertIn('Pocketblast DSG', d[k])
                self.assertNotIn('—', d[k])
            self.assertIn('{2}', d[KEYS[1]])
            self.assertFalse([k for k in d if k.startswith('{0} of {1}. Wins gold') and k not in KEYS], f.name)

    def test_readme_credits(self):
        row = next(x for x in (ROOT / 'README.md').read_text('utf-8').splitlines() if x.startswith('| **Completion** |'))
        self.assertIn('tested on a PS5 by sauronshotdogs and .88888: the map shows gold', row)
        self.assertIn(".88888 saw gold medal icons on every course on the map on a PS5", row)
        self.assertIn("start a challenge at each range and quit it or fail it, but don't finish it (a finished run below gold "
                      "sets the medal back down): each range", row)
        self.assertIn('unlock after that, one range at a time', row)
        self.assertNotIn('even if you fail it', row)
        self.assertNotIn("the reward gun didn't unlock in that test", row)

    def test_quit_or_fail_not_finish(self):
        # GitHub #390: a finished run below gold sets the medal back down (#278), so the advice is quit or fail, never
        # "or finish it", in the app, the README and every language's keys
        new = 'quit it or fail it. Don’t finish it: a finished run below gold sets the medal back down.'
        self.assertNotIn('or finish it', JS)
        self.assertEqual(JS.count(new), 3)
        self.assertNotIn('or finish it', (ROOT / 'README.md').read_text('utf-8'))
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            self.assertFalse([k for k in d if 'or finish it' in k], f.name)
            keys = [k for k in d if new in k]
            self.assertEqual(len(keys), 4, f.name)
            for k in keys:
                self.assertTrue(d[k] and d[k] != k, (f.name, k[:40]))
                self.assertNotIn('—', d[k])

    def test_engine_docstring(self):
        doc = (ROOT / 'engine' / 'activities2.py').read_text('utf-8').split('"""')[1]
        self.assertIn('.88888 (PS5, Discord, 6 Dec 2026) confirms the map icons', doc)
        self.assertIn('Pocketblast DSG', doc)
        risk = doc[doc.index('RISK:'):]
        self.assertIn('tested on a PS5 by sauronshotdogs and .88888', ' '.join(risk.split()))


if __name__ == '__main__':
    unittest.main()
