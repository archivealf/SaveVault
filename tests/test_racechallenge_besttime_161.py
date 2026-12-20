"""1.61.0 (GitHub #278): the race challenge gold edit writes no best time, since the gold target times are in no game
data here (activities2 RACE CHALLENGE GOLD MEDALS, 'best time'). A save's own best times stay as they are, and the
page tells players that a slower run they finish sets the medal back down, in all 14 languages."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import activities2 as A
import featurelib as fl

SAVES = Path('/home/helm/projects/gta-6-save/saves')
PICK = {'lines': ['racechallenges'], 'level': 'full', 'unverified_ok': True}
NOTE = ('Sets the checklist count. Where Save Garage writes a challenge’s gold medal, it can’t write a best time with it, '
        'since the gold target times aren’t known. So if you finish that challenge in the game slower than gold, the game '
        'sets its medal back down, on the map too. To keep gold, quit or fail the challenge instead of finishing it.')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')


class RaceBestTime(unittest.TestCase):
    def test_note_on_the_page_in_every_language(self):
        self.assertIn("l.key === 'racechallenges' ? '%s'" % NOTE, (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8'))
        for code in LANGS:
            v = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8')).get(NOTE)
            self.assertTrue(v, code)
            self.assertNotIn('—', v, code)

    @unittest.skipUnless((SAVES / 'SARC0001').is_file() and (SAVES / 'SARC0000 (2)').is_file(), 'game-written saves not here')
    def test_gold_keeps_the_saves_best_times(self):
        for name in ('SARC0001', 'SARC0000 (2)'):
            b = (SAVES / name).read_bytes()
            before = fl.Stats(fl.Save(b).text(fl.STATS))
            out, _ = A.apply(b, PICK)
            after = fl.Stats(fl.Save(out).text(fl.STATS))
            for c, _ in A.RACE_CHALLENGES:
                self.assertEqual(after.value('highestmedal', c), A.GOLD, (name, c))
                self.assertEqual(after.value('besttime', c), before.value('besttime', c), (name, c))
                self.assertEqual(after.value('bestscore', c), before.value('bestscore', c), (name, c))


if __name__ == '__main__':
    unittest.main()
