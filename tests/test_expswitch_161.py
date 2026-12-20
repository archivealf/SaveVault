"""1.61.0 (GitHub #333): a switched-on Experimental switch showed as an empty yellow outline with no knob.

The rule gave the track two background layers that were both plain colours. Only the last layer of the background
shorthand may be a colour, so browsers dropped the whole declaration and the track was see-through. These checks keep
every background in styles.css to at most one colour layer, and the Experimental track yellow.
"""
import os
import re
import unittest

UI = os.path.join(os.path.dirname(__file__), '..', 'ui')
CSS = os.path.join(UI, 'styles.css')


def _image_vars():
    # custom properties that hold a gradient (an image layer, fine anywhere), e.g. --sg-sunset
    names = set()
    for fn in os.listdir(UI):
        if fn.endswith('.css'):
            with open(os.path.join(UI, fn), encoding='utf-8') as f:
                for m in re.finditer(r'(--[\w-]+)\s*:\s*([^;]+);', f.read()):
                    if 'gradient' in m.group(2):
                        names.add(m.group(1))
    return names


def _rules(text):
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    return re.findall(r'([^{}]+)\{([^{}]*)\}', text)


def _layers(value):
    out, depth, cur = [], 0, ''
    for ch in value:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    out.append(cur.strip())
    return out


COLOR_ONLY = re.compile(r'^(?:var\(--[\w-]+\)|#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|hsla?\([^)]*\)|[a-z]+)'
                        r'(?:\s+(?:padding-box|border-box|content-box))*$')


class ExperimentalSwitch(unittest.TestCase):
    def setUp(self):
        with open(CSS, encoding='utf-8') as f:
            self.rules = _rules(f.read())
        self.images = _image_vars()

    def test_no_background_has_a_colour_before_its_last_layer(self):
        bad = []
        for sel, body in self.rules:
            for m in re.finditer(r'(?<![\w-])background\s*:\s*([^;]+)', body):
                layers = _layers(m.group(1))
                for layer in layers[:-1]:
                    if 'gradient' in layer or 'url(' in layer:
                        continue
                    v = re.match(r'var\((--[\w-]+)\)', layer)
                    if v and v.group(1) in self.images:
                        continue
                    if COLOR_ONLY.match(layer):
                        bad.append((sel.strip(), m.group(1).strip()))
        self.assertEqual(bad, [])

    def test_the_switched_on_experimental_track_is_yellow(self):
        hits = [body for sel, body in self.rules if '.exp-switch input:checked + .track' in sel and '::after' not in sel]
        self.assertTrue(hits)
        self.assertTrue(any(re.search(r'(?<![\w-])background\s*:\s*var\(--sg-sign-yellow\)\s*;', b) for b in hits))


if __name__ == '__main__':
    unittest.main()
