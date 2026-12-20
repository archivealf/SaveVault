"""The "Go to the Experimental switch" button renders as a button (1.55.0 follow-up).

cp3Problem(what, fix, cls, labels) draws a problem card; its third argument is a CSS class for the card. Clear gang
operations, Record optional tasks, the collectible experiments and the hideout watch reset passed the button's HTML
(compExpBtn()) as that class, so the button ended up inside the card's class attribute and showed as garbled text.
The button now follows the card. The card and the button are drawn here under Node exactly as the page draws them, and
every cp3Problem call in ui/app.js is checked to pass only a plain class name."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
CLASSES = {'', 'danger', 'info'}          # the card classes cp3Problem is meant to take


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


def call_args(js, i):
    """The top-level arguments of the call whose '(' is at js[i], as source text (strings and template literals,
    with their ${...} parts, are skipped over, so commas inside them don't split)."""
    args, cur, k = [], [], i + 1
    stack = ['(']                                   # brackets, plus '`' for a template literal and '${' for its parts
    while stack:
        c = js[k]
        top = stack[-1]
        if top == '`':
            cur.append(c)
            if c == '\\':
                cur.append(js[k + 1]); k += 1
            elif c == '`':
                stack.pop()
            elif c == '$' and js[k + 1] == '{':
                cur.append('{'); k += 1; stack.append('${')
            k += 1
            continue
        if c in '\'"':
            j = k + 1
            while js[j] != c:
                j += 2 if js[j] == '\\' else 1
            cur.append(js[k:j + 1]); k = j + 1
            continue
        if c == '`':
            stack.append('`')
        elif c in '([{':
            stack.append(c)
        elif c in ')]}':
            stack.pop()
            if not stack:
                break
        elif c == ',' and len(stack) == 1:
            args.append(''.join(cur).strip()); cur = []; k += 1
            continue
        cur.append(c); k += 1
    args.append(''.join(cur).strip())
    return [a for a in args if a]


NODE = r"""
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const ic = (id, flip) => `<svg class="icon${flip ? ' icon--flip' : ''}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
function sign(kind) { return `<svg aria-hidden="true"><use href="#i-sign-${kind}"/></svg>`; }
%s
%s
console.log(JSON.stringify(%s));
"""


class ProblemButton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def calls(self):
        out = []
        for m in re.finditer(r'\bcp3Problem\(', self.js):
            if self.js[m.start() - 6:m.start()] == 'const ':
                continue                            # the definition
            out.append((self.js.count('\n', 0, m.start()) + 1, call_args(self.js, m.end() - 1)))
        return out

    def test_every_call_passes_a_class_name(self):
        calls = self.calls()
        self.assertGreater(len(calls), 20)
        for line, args in calls:
            self.assertIn(len(args), (2, 3, 4), f'line {line}: {args}')
            if len(args) >= 3:
                self.assertRegex(args[2], r"^'[a-z-]*'$", f'line {line}: the third argument is the card class')
                self.assertIn(args[2].strip("'"), CLASSES, f'line {line}')
            for a in args:
                self.assertNotIn('compExpBtn', a, f'line {line}: the button goes after the card, not into it')

    def test_the_experimental_button_follows_its_card(self):
        js = self.js
        offs = re.findall(r"cp3Problem\(esc\('This is an experiment, and experiments are off\.'\), "
                          r"esc\('Turn on Experimental at the top of this tab\.'\)\)( \+ compExpBtn\(\))?", js)
        self.assertEqual(len(offs), 11)             # Hideout repair, gangs, optional tasks, collectibles, watches,
                                                    # Monty's intel (1.56.0), mod shop intros, range rewards, stunt
                                                    # challenges on the map (#231), magazine styles (1.57.0), street
                                                    # encounters (1.58.0, #193)
        self.assertTrue(all(offs), 'each "experiments are off" card is followed by the button')

    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_drawn_under_node(self):
        problem = cut(self.js, '  const cp3Problem = ', '\n  const CP3_EARLY')
        btn = cut(self.js, '  const compExpBtn = ', '\n')
        expr = re.search(r"cp3Problem\(esc\('This is an experiment, and experiments are off\.'\), "
                         r"esc\('Turn on Experimental at the top of this tab\.'\)\) \+ compExpBtn\(\)", self.js).group(0)
        html = json.loads(nodescript.run(['node', '-e', NODE % (problem, btn, expr)], capture_output=True, text=True,
                                         check=True).stdout)
        self.assertTrue(html.startswith('<div class="cp3-problem" data-problem>'), html[:80])
        self.assertTrue(html.endswith('<button type="button" class="btn small" data-act="comp-exp-goto">'
                                      '<svg class="icon icon--flip" aria-hidden="true"><use href="#i-arrow-right"/></svg>'
                                      'Go to the Experimental switch</button>'), html[-200:])
        self.assertEqual(html.count('<button'), 1)
        self.assertIn('<b>How to fix it:</b> Turn on Experimental at the top of this tab.</p></div></div><button', html)
        # the way it was: the button's HTML inside the card's class attribute
        bad = json.loads(nodescript.run(['node', '-e', NODE % (problem, btn, "cp3Problem('a', 'b', compExpBtn())")],
                                        capture_output=True, text=True, check=True).stdout)
        self.assertIn('class="cp3-problem <button', bad)


if __name__ == '__main__':
    unittest.main()
