"""1.51.0: "Copy to other saves" shows each save's save time (Newest on the newest) and an Edited badge on a save that
already holds edits, as the save picker does; the Send back page's list of all saves shows the times too. Static checks
on ui/app.js and the translations the badge and the time use."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')


class CopyPanel(unittest.TestCase):
    def test_rows_have_the_time_and_the_badge(self):
        panel = JS[JS.index('function copyPanel(st, s)'):JS.index('// the copied edits join')]
        self.assertIn('newestOf(others)', panel)
        self.assertIn('saved(x.savedAt, newest)', panel)
        self.assertIn("x.modified ? ' <span class=\"m\">Edited</span>'", panel)

    def test_send_list_has_the_times(self):
        view = JS[JS.index('function viewSend()'):JS.index('const stallSlot')]
        all_list = view[view.index('const allList'):view.index('if (job.kind ===')]
        self.assertIn('saved(x.savedAt, newest)', all_list)       # 1.60.0: Newest on the newest too

    def test_words_are_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for text in ('Edited', 'Saved', 'Newest'):
                self.assertTrue(d.get(text), (f.name, text))

    def test_styles(self):
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        self.assertIn('.copy-to .m {', css)
        self.assertIn('.copy-name {', css)


if __name__ == '__main__':
    unittest.main()
