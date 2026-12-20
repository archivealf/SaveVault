# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, NOSOUND (Discord thread 1581248617954414602, damehonorine): after a PS5 Data Transfer with Console Settings
ticked too, the game had no sound. The PS5's Output to Headphones was on Chat Audio (party chat only); setting it back
to All Audio fixed it. Checked here:
- Help has the answer under Sending back ('send', 'no-sound'), with the PS5 path, All Audio and the advice to leave
  Console Settings unticked, and the page's search finds it;
- the send-back's Done card says it in one line, with a Help link to that answer;
- the new texts in all 14 languages, with no em or en dash."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
TITLE = 'No game sound after sending the save back'
HINT = ('No sound in the game afterwards? On the PS5, open Settings, then Sound, then Audio Output, and set Output to '
        'Headphones to All Audio.')
NEW = [TITLE, HINT,
       'If Console Settings was ticked in Data Transfer, the PS5’s sound settings can change too. One player’s PS5 then '
       'played only party chat in the headset, and the game had no sound.',
       'On the PS5, open Settings, then Sound, then Audio Output.',
       'Set Output to Headphones to All Audio.',
       'With Chat Audio, the headset plays only party chat.',
       'Next time, tick User data only in Data Transfer and leave Console Settings unticked.']


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class NoSoundHelp(unittest.TestCase):
    def test_help_answer_under_sending_back(self):
        send = between(JS, "    ['send', 'Sending back',", "    ['updates', 'Updates',")
        entry = between(send, "['no-sound',", "      ['where',")
        self.assertIn(TITLE, entry)
        for s in NEW[2:]:
            self.assertIn(s, entry)

    def test_search_finds_it(self):
        row = between(JS, "    ['%s', ['Help']," % TITLE, '\n')
        self.assertIn("{help: ['send', 'no-sound']}", row)
        for word in ('no sound', 'audio', 'missing sounds', 'after transfer'):
            self.assertIn(word, row)

    def test_done_card_hint(self):
        done = between(JS, '<h1>Your save is back on the PS5</h1>', 'If the save won’t load</summary>')
        self.assertIn(HINT + " ${helpLink('send', 'no-sound')}", done)

    def test_all_languages(self):
        for code in LANGS:
            d = json.loads((I18N / f'{code}.json').read_text('utf-8'))
            for k in NEW:
                with self.subTest(lang=code, key=k[:40]):
                    v = d.get(k)
                    self.assertTrue(v and v != k)
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)
                    if 'PS5' in k:
                        self.assertIn('PS5', v)
        for k in NEW:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
