"""1.52.0 (Discord, 1.51.0): a refused save showed "Something went wrong. Open the details below." and just 05040263,
because save_unowned_garment had no words on the page. Every code the save path can refuse with (savedit.apply and the
engine modules it reaches, as app.patch_prepare's Fail('save_' + code)) must have an entry in the page's ERR map, so no
refusal reaches the page as a bare code.

The codes are read from the source: each FeatureError / SaveError / BrowseError / WorldError raised with a literal code,
each code a _hexid check refuses with, the codes the Outfit editor raises from its tuples (HARD_CODES, ACK_CODES), the
codes built from a prefix (discovery's blocked_<kind>, sidemissions' task_<state>), Collectibles' per-category refusals,
and the save_ codes app.py's save path raises itself."""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'engine'
sys.path.insert(0, str(ENGINE))

ERRORS = r"\b(?:FeatureError|SaveError|BrowseError|WorldError)\(\s*'([a-z][a-z0-9_]*)'"


def save_path_modules():
    """savedit and every engine module it imports, directly or not."""
    mods = {p.stem for p in ENGINE.glob('*.py')}
    seen, todo = set(), ['savedit']
    while todo:
        m = todo.pop()
        if m in seen:
            continue
        seen.add(m)
        for n in ast.walk(ast.parse((ENGINE / (m + '.py')).read_text('utf-8'))):
            if isinstance(n, ast.Import):
                todo += [a.name for a in n.names if a.name in mods]
            elif isinstance(n, ast.ImportFrom) and n.module in mods:
                todo.append(n.module)
    return seen


def engine_codes():
    codes = {}
    for m in sorted(save_path_modules()):
        src = (ENGINE / (m + '.py')).read_text('utf-8')
        for c in re.findall(ERRORS, src) + re.findall(r"_hexid\([^()]*?,\s*'([a-z][a-z0-9_]*)'\)", src):
            if not c.endswith('_'):                             # a prefix ('blocked_' + kind): its codes are listed below
                codes.setdefault(c, set()).add(m)
    import collectibles2
    import discovery
    import outfiteditor
    import savedit
    for c in outfiteditor.HARD_CODES + outfiteditor.ACK_CODES:
        codes.setdefault(c, set()).add('outfiteditor')
    codes.setdefault(savedit.BAD, set()).add('savedit')
    for c in collectibles2.CATEGORIES:
        if c[3]:
            codes.setdefault(c[3], set()).add('collectibles2')
    # codes built from a prefix: the prefix is in the source, each value it can take is listed
    built = {('discovery', "'blocked_' + kind"): ['blocked_' + k for k in discovery.BLOCKED],
             ('sidemissions', "'task_' + state"): ['task_not_offered', 'task_withdrawn']}
    for (m, expr), cs in built.items():
        assert expr in (ENGINE / (m + '.py')).read_text('utf-8'), (m, expr)
        for c in cs:
            codes.setdefault(c, set()).add(m)
    out = {'save_' + c: ms for c, ms in codes.items()}
    app = (ENGINE / 'app.py').read_text('utf-8')
    prep = app[app.index('def patch_prepare('):app.index('def patch_finish(')]
    for c in re.findall(r"Fail\('(save_[a-z0-9_]+)'", prep):
        out.setdefault(c, set()).add('app')
    return out


def err_keys():
    js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
    a = js.index('const ERR = {')
    z = js.index('\n  };\n', a)
    return set(re.findall(r"(?:^|[{,]\s*|\n\s*)(save_[a-z0-9_]+):\s*['`A-Z]", js[a:z]))     # a text, or a text kept in a constant


class EveryCodeHasWords(unittest.TestCase):
    def test_the_scan_finds_the_outfit_editor_codes(self):
        codes = engine_codes()
        for c in ('save_unowned_garment', 'save_unverified_garment', 'save_hides_outfit', 'save_unknown_state', 'save_bad_request',
                  'save_outfit_slot_twice', 'save_ps5_only', 'save_blocked_stunt', 'save_task_withdrawn'):
            self.assertIn(c, codes)
        self.assertGreater(len(codes), 120)

    def test_every_save_code_has_an_err_entry(self):
        keys = err_keys()
        missing = {c: sorted(m) for c, m in engine_codes().items() if c not in keys}
        self.assertEqual(missing, {}, 'codes the save path can refuse with that the page has no words for')

    def test_unowned_garment_says_what_to_do(self):
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        m = re.search(r"save_unowned_garment: '([^']+)'", js)
        self.assertIn('Outfit editor', m.group(1))
        self.assertIn('take the piece off', m.group(1))
        self.assertNotIn('—', m.group(1))


if __name__ == '__main__':
    unittest.main()
