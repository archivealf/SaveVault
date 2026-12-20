# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Developer tool: audits the page's translations (ui/i18n/<code>.json) and compares two releases. It only READS: it
never translates anything and never writes a locale file. Standard library only, no network (git is run locally).

    python3 -I tools/i18n_audit.py --language tr
    python3 -I tools/i18n_audit.py --all --format markdown
    python3 -I tools/i18n_audit.py --since v1.57.0 --until v1.58.0 --language tr --format markdown
    python3 -I tools/i18n_audit.py --all --strict          # exit 1 when a definite structural error is found

--language CODE   audit this language (repeatable, or CODE,CODE); --all or no option: every ui/i18n file
--rev REV         audit that git revision instead of the working tree
--since REV --until REV
                  also compare the two revisions: strings added, removed, reworded (a near copy of an earlier
                  string), and translations that changed. --until defaults to HEAD. Read with `git show`, no checkout.
--format F        text (default), json or markdown;  --output FILE writes the report there instead of stdout
--limit N         at most N findings per kind and language in text/markdown (default 25 in text, none otherwise)
--strict          exit 1 if there is a definite error (warnings never fail);  --ignore CODE leaves a code out of that
--keep FILE       extra words or whole texts (one per line) that are meant to stay in English
--root DIR        the repository to read (default: the one this file is in);  --timing prints the run time to stderr
Exit codes: 0 fine, 1 --strict found errors, 2 the tool could not run (bad revision, no locale files, ...).

THE SOURCE. English is not a file: a locale file is {"English text": "translation"}, and the English text is the key.
The repository has no static extractor (the page collects its texts in the browser, ui/i18n.js SGI18N.collect()), so the
source set here is every key that at least two locale files have, plus every text of ui/index.html (read the way
i18n.js would) that any file has. A key only one file has, and that the page's HTML doesn't use, is ambiguous: an
extra-key warning there, nothing missing in the others. Every entry of every file is checked structurally, extra keys
included. A text that appears only in the page's scripts and in no file is not seen by this tool.

DEFINITE ERRORS (structural; --strict fails on these): invalid-json, invalid-unicode, duplicate-key, bad-value-type,
empty-translation, missing-key, placeholder-missing, placeholder-duplicated, placeholder-modified, broken-markup,
technical-identifier-modified.
ADVISORY WARNINGS (judgement; never fail): extra-key, untranslated-suspect, mixed-language, terminology,
edge-whitespace, bom, html-source-uncollected.
Texts that are meant to stay as they are (game names, PS5, file names, codes, words in --keep) are not warnings."""
import argparse
import collections
import difflib
import html.parser
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

VERSION = 1
LOCALE_DIR = 'ui/i18n'
HTML_FILE = 'ui/index.html'
ERRORS = ('invalid-json', 'invalid-unicode', 'duplicate-key', 'bad-value-type', 'empty-translation', 'missing-key',
          'placeholder-missing', 'placeholder-duplicated', 'placeholder-modified', 'broken-markup',
          'technical-identifier-modified')
WARNINGS = ('extra-key', 'untranslated-suspect', 'mixed-language', 'terminology', 'edge-whitespace', 'bom',
            'html-source-uncollected')
SEVERITY = {**{c: 'error' for c in ERRORS}, **{c: 'warning' for c in WARNINGS}}

# Words and names the game, the platforms and Save Garage itself use as they are. Lower case; a text made only of these,
# of names written with capitals, or of codes needs no translation. --keep FILE adds more.
KEEP = {'ps5', 'ps4', 'xbox', 'playstation', 'windows', 'macos', 'mac', 'linux', 'android', 'ios', 'gta', 'vi', 'gta+',
        'discord', 'github', 'savegarage', 'save garage', 'wifi', 'usb', 'url', 'json', 'zip', 'html', 'css', 'hd', 'hd+',
        '3d', '2d', 'ok', 'id', 'ids', 'ipv4', 'ipv6', 'tcp', 'ip', 'dns', 'vpn', 'sfo', 'xml', 'png', 'gif', 'lucia',
        'jason', 'kenton', 'mandy', 'vicki', 'leonida', 'ammu-nation', 'buckme', 'waink', 'sdimg', 'vicerpf', 'three.js',
        'mit', 'gpl', 'hex', 'km', 'mb', 'gb', 'kb', 'kg', 'mph', 'fps'}
# Words that make a capitalised text a sentence or a label to translate, not a name.
COMMON = {'the', 'a', 'an', 'and', 'or', 'to', 'of', 'in', 'on', 'for', 'with', 'your', 'this', 'that', 'is', 'are',
          'add', 'remove', 'all', 'show', 'hide', 'save', 'delete', 'no', 'not', 'it', 'you', 'be', 'by', 'from', 'as',
          'at', 'new', 'edit', 'open', 'close', 'copy', 'reset', 'clear', 'send', 'download', 'back', 'next', 'more'}
# English words that, twice in one translation, show a sentence left in English.
ENGLISH = {'the', 'and', 'your', 'with', 'this', 'that', 'you', 'are', 'not', 'from', 'will', 'have', 'when', 'they',
           'their', 'but'}
SCRIPT = {'ar': ((0x0600, 0x06FF),), 'ru': ((0x0400, 0x04FF),), 'ko': ((0xAC00, 0xD7AF),),
          'ja': ((0x3040, 0x30FF), (0x4E00, 0x9FFF)), 'zh-CN': ((0x4E00, 0x9FFF),),
          'zh-TW': ((0x4E00, 0x9FFF),)}
NO_STEM = {'ar', 'ja', 'ko', 'zh-CN', 'zh-TW'}  # languages whose words are not cut to a stem for terminology checks

PH = re.compile(r'\{(\d+)\}')
BRACES = re.compile(r'\{[^{}]*\}')
TITLE = re.compile(r"[A-Z][\w'’-]*(?:\s+(?:(?:of|the|and|in|on|a)\s+)?[A-Z][\w'’-]*)*")
TAG = re.compile(r'<\s*(/?)\s*([A-Za-z][\w:-]*)([^<>]*?)(/?)\s*>')
ENTITY = re.compile(r'&(?:#\d+|#x[0-9A-Fa-f]+|[A-Za-z]\w*);')
VOID = {'br', 'hr', 'img', 'input', 'wbr', 'meta', 'link'}
TECH = [re.compile(p) for p in (
    r'https?://[^\s<>"“”]+', r'\b[a-z0-9-]+\.(?:dev|com|org|net|io|gg)\b',
    r'[\w./-]+\.(?:cpl|exe|dll|json|py|zip|txt|js|bat|sh|rpf|sav|bin|dat|html|md|ps1|msi|dmg|pkg|log|csv|ini|sfo)\b',
    r'\b0x[0-9A-Fa-f]{4,}\b', r'\b[A-Z]{1,3}-\d{4,}(?:-\d+)?\b', r'\b[a-z][a-z0-9]*(?:\.[a-z0-9_]+){2,}\b',
    r'\b[A-Za-z]+_[A-Za-z0-9_]+\b', r'\bdata-[\w-]+')]
CODE_LIKE = re.compile(r'^[&.\[]|=$|\]$')              # one word that starts or ends like a selector or a query piece


def is_code(key):                  # a selector, an attribute or a query piece: code, not a sentence
    k = key.strip()
    if re.search(r'[\w-]+="', k) and len(k.split()) <= 3:
        return True
    return ' ' not in k and bool(CODE_LIKE.search(k))


class ToolError(Exception):
    pass


# ------------------------------------------------------------------ reading: the working tree or a git revision
class Repo:
    def __init__(self, root, rev=None):
        self.root, self.rev, self.commit, self.modified = root, rev, None, None
        if rev is None:                                        # the working tree: say which commit it sits on, if it is a checkout
            try:
                r = subprocess.run(['git', '-C', root, 'rev-parse', '--verify', '--quiet', 'HEAD^{commit}'], capture_output=True)
                if r.returncode == 0:
                    self.commit = r.stdout.decode().strip()
                    st = subprocess.run(['git', '-C', root, 'status', '--porcelain', '--', LOCALE_DIR, HTML_FILE], capture_output=True)
                    self.modified = bool(st.stdout.strip())
            except OSError:
                pass
        else:
            self.commit = self.git('rev-parse', '--verify', '--quiet', rev + '^{commit}').decode().strip()
            if not self.commit:
                raise ToolError(f'unknown revision {rev!r}')

    def git(self, *args):
        try:
            r = subprocess.run(['git', '-C', self.root, *args], capture_output=True)
        except OSError as e:
            raise ToolError(f'git could not run: {e}')
        if r.returncode != 0 and args[0] != 'rev-parse':
            raise ToolError(f'git {" ".join(args)} failed: {r.stderr.decode("utf-8", "replace").strip()}')
        return r.stdout

    def locales(self):
        if self.rev is None:
            d = os.path.join(self.root, LOCALE_DIR)
            names = sorted(os.listdir(d)) if os.path.isdir(d) else []
        else:
            out = self.git('ls-tree', '--name-only', self.commit, LOCALE_DIR + '/').decode()
            names = sorted(os.path.basename(p) for p in out.splitlines())
        return [n[:-5] for n in names if n.endswith('.json')]

    def read(self, path):
        if self.rev is None:
            try:
                with open(os.path.join(self.root, path), 'rb') as f:
                    return f.read()
            except OSError:
                return None
        r = subprocess.run(['git', '-C', self.root, 'show', f'{self.commit}:{path}'], capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def label(self):
        return {'rev': self.rev or 'working tree', 'commit': self.commit,
                **({'locale_files_modified': self.modified} if self.rev is None and self.commit else {})}


class Locale:
    """One locale file: its entries and the structural problems found while reading it."""

    def __init__(self, code, raw):
        self.code, self.path, self.entries, self.problems, self.lines, self.ok = code, f'{LOCALE_DIR}/{code}.json', {}, [], {}, False
        if raw is None:
            self.problems.append(('invalid-json', None, 'the file is missing'))
            return
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError as e:
            line = raw[:e.start].count(b'\n') + 1
            self.problems.append(('invalid-unicode', None, f'not valid UTF-8 at byte {e.start} (line {line})'))
            return
        if text.startswith('\ufeff'):
            self.problems.append(('bom', None, 'the file starts with a byte order mark'))
            text = text[1:]
        for n, ln in enumerate(text.split('\n'), 1):               # one entry per line is how the files are written
            m = re.match(r'\s*("(?:[^"\\]|\\.)*")\s*:', ln)
            if m:
                try:
                    self.lines.setdefault(json.loads(m.group(1)), []).append(n)
                except ValueError:
                    pass
        dups = []

        def hook(pairs):
            seen = collections.Counter(k for k, _ in pairs)
            dups.extend(k for k, n in seen.items() if n > 1)
            return dict(pairs)
        def constant(name):                                        # JSON.parse in the browser refuses NaN and Infinity
            raise ValueError(f'{name} is not valid JSON')
        try:
            data = json.loads(text, object_pairs_hook=hook, parse_constant=constant)
        except ValueError as e:
            self.problems.append(('invalid-json', None, str(e)))
            return
        if not isinstance(data, dict):
            self.problems.append(('invalid-json', None, 'the top level is not an object'))
            return
        self.ok = True
        for k in sorted(set(dups)):
            at = self.lines.get(k, [])
            self.problems.append(('duplicate-key', k, 'the key appears more than once' + (f' (lines {", ".join(map(str, at))})' if at else '') + '; the page keeps the last'))
        self.entries = data


# ------------------------------------------------------------------ checks on one text
def bad_chars(s):
    out = []
    for i, ch in enumerate(s):
        if ch == '\ufffd' or 0xD800 <= ord(ch) <= 0xDFFF or (unicodedata.category(ch) == 'Cc' and ch not in '\t\n'):
            out.append(f'U+{ord(ch):04X} at {i}')
    return out


def tags_of(s):
    return [(c, n.lower(), tuple(sorted(re.findall(r'([\w:-]+)\s*=', a)))) for c, n, a, _ in TAG.findall(s)]


def markup_problem(key, val):
    kt, vt = tags_of(key), tags_of(val)
    if collections.Counter(kt) != collections.Counter(vt):
        return f'tags differ: English has {[("/" if c else "") + n for c, n, _ in kt]}, translation has {[("/" if c else "") + n for c, n, _ in vt]}'
    stack = []
    for m in TAG.finditer(val):
        close, name, _, selfc = m.group(1), m.group(2).lower(), m.group(3), m.group(4)
        if close:
            if not stack or stack.pop() != name:
                return f'closing </{name}> does not match'
        elif not selfc and name not in VOID:
            stack.append(name)
    if stack:
        return f'<{stack[-1]}> is never closed'
    if key.count('<') != val.count('<') or key.count('>') != val.count('>'):
        return 'a < or > was added or lost'
    if collections.Counter(ENTITY.findall(key)) != collections.Counter(ENTITY.findall(val)):
        return 'the character entities differ'
    return None


def placeholder_problems(key, val):
    out = []
    kc, vc = collections.Counter(PH.findall(key)), collections.Counter(PH.findall(val))
    for i in sorted(set(kc) | set(vc), key=int):
        if kc[i] and vc[i] == 0:
            out.append(('placeholder-missing', f'{{{i}}} is missing'))
        elif kc[i] and vc[i] < kc[i]:
            out.append(('placeholder-missing', f'{{{i}}} appears {vc[i]} of {kc[i]} times'))
        elif vc[i] > kc[i] > 0:
            out.append(('placeholder-duplicated', f'{{{i}}} appears {vc[i]} times, English has it {kc[i]}'))
        elif vc[i] and not kc[i]:
            out.append(('placeholder-modified', f'{{{i}}} is not in the English text'))
    other = lambda s: collections.Counter(b for b in BRACES.findall(s) if not PH.fullmatch(b))
    if other(key) != other(val) or key.count('{') != val.count('{') or key.count('}') != val.count('}'):
        if not any(c == 'placeholder-modified' for c, _ in out) and not out:
            out.append(('placeholder-modified', 'the braces differ from the English text'))
    return out


def tech_tokens(key):
    found = set()
    for rx in TECH:
        for m in rx.finditer(key):
            found.add(m.group(0).rstrip('.,;:)”’'))
    return sorted(t for t in found if len(t) >= 4)


def tech_problem(key, val):
    if is_code(key):
        return None if val.strip() == key.strip() else 'technical text was changed; it must stay as written'
    missing = [t for t in tech_tokens(key) if t not in val]
    return f'technical identifier(s) changed or lost: {", ".join(missing)}' if missing else None


def words(s):
    return re.findall(r"[^\W\d_][\w'’+.-]*", PH.sub(' ', s))


def name_like(key, keep):
    """True for a text that is meant to stay as it is: nothing to translate, a code, names, or words in KEEP."""
    if key.strip().lower() in keep or key.strip().lower() in KEEP:
        return True
    ws = [w.strip('.-') for w in words(key)]
    ws = [w for w in ws if len(w) >= 2]
    if not ws or is_code(key):
        return True
    low = [w.lower() for w in ws]
    if all(w in keep or w in KEEP for w in low) or all(any(ch.isdigit() for ch in w) or '_' in w or '.' in w for w in ws):
        return True
    if len(ws) <= 5 and not any(w in COMMON for w in low) and all(w[0].isupper() or any(c.isdigit() for c in w) or w in keep or w in KEEP for w in ws):
        return True
    return len(ws) < 2                                 # one word: a term or a cognate, left to the glossary check


def untranslated_problem(code, key, val, keep):
    """A warning text, or None. Identical to the English, no letter of the language's own script, or English words left."""
    k, v = key.strip(), val.strip()
    if name_like(key, keep):
        return None
    if k == v:
        return 'the translation is identical to the English text'
    ranges = SCRIPT.get(code)
    if ranges and len(words(key)) >= 3 and not any(lo <= ord(c) <= hi for c in v for lo, hi in ranges):
        return f'no {code} script in the translation'
    plain = TITLE.sub(' ', v)                          # names such as "The Cartel Heist" are the game's, in English
    eng = [w for w in re.findall(r'[a-z]+', plain) if w in ENGLISH]
    if len(eng) >= 2:
        return f'English words left in the translation: {", ".join(sorted(set(eng)))}'
    return None


# ------------------------------------------------------------------ the English source of the page's static HTML
class _Texts(html.parser.HTMLParser):
    """The texts i18n.js would translate: text nodes and the placeholder, aria-label, title and alt attributes, outside
    script, style, form fields' values and the parts i18n.js skips (SKIP in ui/i18n.js: data-no-i18n, .weapons, ...)."""
    SKIP_TAGS = {'script', 'style', 'textarea', 'select', 'option'}
    SKIP_CLASS = {'weapons', 'crumbs', 'review', 'means'}
    VOID = VOID | {'path', 'use'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        skip = tag in self.SKIP_TAGS or 'data-no-i18n' in a or a.get('id') in ('allrows', 'version') \
            or bool(self.SKIP_CLASS & set((a.get('class') or '').split()))
        if not self.skip and not skip:
            self.out += [a[n] for n in ('placeholder', 'aria-label', 'title', 'alt') if a.get(n)]
        if tag not in self.VOID:
            self.stack.append((tag, skip))
            self.skip += skip

    def handle_endtag(self, tag):
        while self.stack:
            t, skip = self.stack.pop()
            self.skip -= skip
            if t == tag:
                break

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.out.append(data)


NUM = re.compile(r'[-+]?\$?\d(?:[\d,]*\d)?(?:\.\d+)?%?(?![A-Za-z0-9])')
SPLIT = re.compile(r'\s+(?=[A-Z0-9"“\'‘$(¡¿])')


def js_norm(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def numbers_out(t):
    out, at, pos = '', 0, 0
    while True:
        m = NUM.search(t, pos)
        if not m:
            break
        if m.start() > 0 and re.match(r'[A-Za-z0-9.]', t[m.start() - 1]):
            pos = m.start() + 1
            continue
        out += t[at:m.start()] + '\0'
        at = pos = m.end()
    return out + t[at:]


def template_of(s):                                  # i18n.js templateOf + renumber
    parts = re.split(r'(\{\d+\})', js_norm(s))
    t = ''.join('\0' if re.fullmatch(r'\{\d+\}', p) else numbers_out(p) for p in parts)
    k = iter(range(10 ** 6))
    return renumber(re.sub('\0', lambda m: '{%d}' % next(k), t))


def renumber(t):
    m, k = {}, [0]

    def sub(x):
        d = x.group(1)
        if d not in m:
            m[d] = k[0]
            k[0] += 1
        return '{%d}' % m[d]
    return re.sub(r'\{(\d+)\}', sub, t)


def sentences(t):
    out, at = [], 0
    for m in SPLIT.finditer(t):
        if m.start() > 0 and t[m.start() - 1] in '.!?…:':
            out.append(t[at:m.start()])
            at = m.end()
    out.append(t[at:])
    return out


def units(s):                                        # i18n.js units
    t = js_norm(s)
    if not re.search(r'[A-Za-z]{2}', t):
        return []
    parts = [p for p in sentences(t) if re.search(r'[A-Za-z]{2}', p)]
    out = {renumber(template_of(t))}
    if len(parts) > 1:
        out.update(renumber(template_of(p)) for p in parts)
    return sorted(out)


def html_units(raw):
    p = _Texts()
    p.feed(raw.decode('utf-8', 'replace'))
    return sorted({u for s in p.out for u in units(s)})


# ------------------------------------------------------------------ the audit of one revision
def load(repo, only=None):
    codes = repo.locales()
    if not codes:
        raise ToolError(f'no locale files in {LOCALE_DIR} ({repo.rev or "working tree"})')
    return {c: Locale(c, repo.read(f'{LOCALE_DIR}/{c}.json')) for c in codes}


def terminology(code, loc, source_keys):
    """Terms a language mostly translates one way and sometimes another. One advisory per term."""
    if not loc.ok:
        return []
    cut = (lambda w: w.lower()) if code in NO_STEM else (lambda w: w.lower()[:max(4, len(w) - 3)])
    index = collections.defaultdict(list)
    for k in sorted(source_keys):
        for w in set(x.lower().rstrip('s') for x in re.findall(r'[A-Za-z]{4,}', PH.sub(' ', k))):
            index[w].append(k)
    out = []
    for term in sorted(k for k in loc.entries if re.fullmatch(r'[A-Z][a-z]{3,}', k)):
        tv = loc.entries[term]
        if not isinstance(tv, str) or not tv.strip() or tv.strip() == term or term.lower() in KEEP:
            continue
        stem = cut(re.sub(r'[\s.:!?]+$', '', tv.strip()))
        users = [k for k in index.get(term.lower().rstrip('s'), []) if k != term and isinstance(loc.entries.get(k), str)
                 and loc.entries[k].strip() and len(k) < 120 and re.search(r'\b' + term + r's?\b', k.replace('Save Garage', ''), re.I)]
        if len(users) < 15:
            continue
        has = [k for k in users if stem in loc.entries[k].lower()]
        lack = [k for k in users if k not in has]
        if len(has) >= 0.93 * len(users) and len(lack) >= 2:
            out.append((len(lack), term, f'"{term}" is "{tv.strip()}" in {len(has)} of {len(users)} texts that use it; {len(lack)} do not: {"; ".join(repr(x) for x in lack[:3])}', lack))
    return [(t, m, lack) for _, t, m, lack in sorted(out, key=lambda x: (-x[0], x[1]))[:20]]


def page_texts(repo):
    raw = repo.read(HTML_FILE)
    return set(html_units(raw)) if raw is not None else set()


def source_keys(locs, page=frozenset()):
    """(who holds each key, the source set). The source set is every key at least two files hold, and every key a file
    holds that the page's HTML uses (the page demonstrably needs it). A key one file alone has, and the HTML doesn't
    use, can't be told from a leftover: an extra-key warning there, nothing missing in the others."""
    holders = collections.defaultdict(set)
    for c in sorted(locs):
        for k in locs[c].entries:
            holders[k].add(c)
    need = min(2, len(locs))
    return holders, {k for k, h in holders.items() if len(h) >= need or k in page}


def audit(repo, keep, only):
    locs = load(repo)
    codes = sorted(locs)
    for c in only:
        if c not in locs:
            raise ToolError(f'no locale file for {c!r}' + (' (English is the source, not a file)' if c == 'en' else '') + f'; found: {", ".join(codes)}')
    page = page_texts(repo)
    holders, source = source_keys(locs, page)
    findings, stats = [], {}
    add = lambda sev, code, lang, path, line, key, msg, en=None, tr=None, detail=None: findings.append(
        {'severity': sev, 'code': code, 'lang': lang, 'file': path, 'line': line, 'key': key, 'message': msg,
         'english': en, 'translation': tr, **({'detail': detail} if detail else {})})
    for c in codes:
        loc = locs[c]
        for code, key, msg in loc.problems:
            add(SEVERITY[code], code, c, loc.path, (loc.lines.get(key) or [None])[0] if key else None, key, msg)
    for c in only or codes:
        loc = locs[c]
        st = stats[c] = {'file': loc.path, 'readable': loc.ok, 'entries': len(loc.entries), 'translated': 0, 'missing': 0,
                         'empty': 0, 'kept_as_is': 0, 'errors': 0, 'warnings': 0}
        if not loc.ok:
            continue
        for key in sorted(source | set(loc.entries)):                  # every entry is checked, extra keys too
            line = (loc.lines.get(key) or [None])[0]
            counted = key in source
            if key not in loc.entries:
                st['missing'] += 1
                add('error', 'missing-key', c, loc.path, None, key, 'the key is not in this file', key)
                continue
            val = loc.entries[key]
            if not isinstance(val, str):
                add('error', 'bad-value-type', c, loc.path, line, key, f'the value is {type(val).__name__}, not text', key)
                st['empty'] += counted
                continue
            bad = [f'key {x}' for x in bad_chars(key)[:2]] + [f'translation {x}' for x in bad_chars(val)[:2]]
            problems = [('error', 'invalid-unicode', 'bad character (replacement, lone surrogate or control): ' + ', '.join(bad))] if bad else []
            if not val.strip():
                st['empty'] += counted
                add('error', 'empty-translation', c, loc.path, line, key, 'the translation is empty', key, val)
                continue
            st['translated'] += counted
            problems += [('error', code, m) for code, m in placeholder_problems(key, val)]
            mp = markup_problem(key, val)
            if mp:
                problems.append(('error', 'broken-markup', mp))
            tp = tech_problem(key, val)
            if tp:
                problems.append(('error', 'technical-identifier-modified', tp))
            if key.strip() == val.strip() and name_like(key, keep):
                st['kept_as_is'] += counted
            elif not tp and not problems:
                up = untranslated_problem(c, key, val, keep)
                if up:
                    problems.append(('warning', 'mixed-language' if 'English words' in up else 'untranslated-suspect', up))
            if (key[:1].isspace(), key[-1:].isspace()) != (val[:1].isspace(), val[-1:].isspace()):
                problems.append(('warning', 'edge-whitespace', 'leading or trailing space differs from the English text'))
            for sev, code, msg in problems:
                add(sev, code, c, loc.path, line, key, msg, key, val)
        for key in sorted(k for k in loc.entries if k not in source):
            twin = template_of(key)
            note = (f'; the same text with the number as a placeholder, {twin!r}, is in {len(holders[twin])} files' if twin != key and twin in source else
                    '; obsolete here, or not added to the others yet')
            add('warning', 'extra-key', c, loc.path, (loc.lines.get(key) or [None])[0], key, 'no other file has this key' + note, key,
                loc.entries[key] if isinstance(loc.entries[key], str) else None)
        for term, msg, lack in terminology(c, loc, source):
            add('warning', 'terminology', c, loc.path, (loc.lines.get(term) or [None])[0], term, msg, term, loc.entries[term], {'inconsistent': sorted(lack)[:20]})
    if repo.read(HTML_FILE) is not None:
        for u in sorted(page):
            if u not in holders:
                add('warning', 'html-source-uncollected', None, HTML_FILE, None, u, 'text of the page in no locale file', u)
    findings.sort(key=lambda f: (f['lang'] or '', f['severity'] != 'error', f['code'], f['key'] or '', f['message']))
    for f in findings:
        if f['lang'] in stats:
            stats[f['lang']]['errors' if f['severity'] == 'error' else 'warnings'] += 1
    return {'locales': locs, 'source': source, 'findings': findings, 'stats': stats}


# ------------------------------------------------------------------ the comparison of two revisions
def closest(key, olds, index):
    toks = sorted(set(re.findall(r'[a-z]{3,}', key.lower())))
    cand = collections.Counter(o for t in toks for o in index.get(t, ()))
    best = (0.0, None)
    for o, n in cand.most_common(12):
        if n * 2 < len(toks) or abs(len(o) - len(key)) > 0.4 * max(len(o), len(key)):
            continue
        sm = difflib.SequenceMatcher(None, template_of(key).lower(), template_of(o).lower(), autojunk=False)
        if sm.quick_ratio() < 0.85:
            continue
        r = sm.ratio()
        if r > best[0] or (r == best[0] and best[1] is not None and o < best[1]):
            best = (r, o)
    return best if best[0] >= 0.85 else (0.0, None)


def compare(a, b, langs, since, until, audit_b):
    la, lb = load(a), load(b)
    sa, sb = source_keys(la, page_texts(a))[1], source_keys(lb, page_texts(b))[1]
    added, removed = sorted(sb - sa), sorted(sa - sb)
    index = collections.defaultdict(list)
    for o in sorted(sa):                                       # lists in a fixed order: the same report on every run
        for t in sorted(set(re.findall(r'[a-z]{3,}', o.lower()))):
            index[t].append(o)
    by_key = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in audit_b['findings']:
        if f['key'] is not None and f['lang']:
            by_key[(f['lang'], f['key'])]['codes'].append(f['code'])
    rows = []
    for k in added:
        ratio, old = closest(k, sa, index)
        row = {'key': k, 'similar': None, 'languages': {}}
        if old:
            row['similar'] = {'key': old, 'ratio': round(ratio, 3),
                              'translations': {c: la[c].entries.get(old) for c in langs if c in la}}
        for c in langs:
            v = lb[c].entries.get(k) if c in lb else None
            status = 'missing' if v is None else 'empty' if not (isinstance(v, str) and v.strip()) else 'translated'
            row['languages'][c] = {'status': status, 'translation': v if isinstance(v, str) else None,
                                   'findings': sorted(set(by_key[(c, k)]['codes']))}
        rows.append(row)
    changed, gone, per = [], [], {}
    for c in langs:
        ea, eb = la[c].entries if c in la else {}, lb[c].entries if c in lb else {}
        ch = [k for k in sorted(set(ea) & set(eb)) if ea[k] != eb[k]]
        rm = sorted(set(ea) - set(eb))
        changed += [{'lang': c, 'key': k, 'old': ea[k], 'new': eb[k], 'findings': sorted(set(by_key[(c, k)]['codes']))} for k in ch]
        gone += [{'lang': c, 'key': k, 'translation': ea[k]} for k in rm]
        st = collections.Counter(r['languages'][c]['status'] for r in rows)
        per[c] = {'added_translated': st['translated'], 'added_missing': st['missing'], 'added_empty': st['empty'],
                  'translations_changed': len(ch), 'keys_removed': len(rm)}
    htmls = lambda r: set(html_units(r.read(HTML_FILE) or b''))
    ha, hb = htmls(a), htmls(b)
    return {'since': a.label() | {'name': since}, 'until': b.label() | {'name': until}, 'strings_added': len(added),
            'strings_removed': len(removed), 'added': rows, 'removed': [{'key': k} for k in removed],
            'translations_changed': changed, 'translation_keys_removed': gone, 'per_language': per,
            'html_texts_added': sorted(hb - ha), 'html_texts_removed': sorted(ha - hb),
            'similar_note': 'similar = the closest earlier text (a possible rewording); dictionaries keep old keys, so the old one is rarely removed'}


# ------------------------------------------------------------------ reports
def pct(n, d):
    return f'{100 * n / d:.2f}' if d else '0.00'


def build(args, repo_main, result, cmp):
    langs = sorted(result['stats'])
    n = len(result['source'])
    summary = {}
    for c in langs:
        st = dict(result['stats'][c])
        st['coverage_percent'] = pct(st['translated'], n)
        st['codes'] = dict(sorted(collections.Counter(f['code'] for f in result['findings'] if f['lang'] == c and (f['severity'] == 'error' or f['code'] not in ERRORS)).items()))
        st['suspected_english'] = st['codes'].get('untranslated-suspect', 0)
        summary[c] = st
    fs = [f for f in result['findings'] if f['lang'] is None or f['lang'] in langs]
    errs = sum(1 for f in fs if f['severity'] == 'error' and f['code'] not in args.ignore)
    rep = {'tool': 'tools/i18n_audit.py', 'format_version': VERSION, 'revision': repo_main.label(),
           'english': {'note': 'English is the source: the keys of the locale files and the page\'s static HTML', 'source_strings': n},
           'languages': langs, 'summary': {'errors': sum(1 for f in fs if f['severity'] == 'error'), 'warnings': sum(1 for f in fs if f['severity'] == 'warning'),
                                          'blocking_errors': errs, 'per_language': summary}, 'findings': fs}
    if cmp:
        rep['comparison'] = cmp
    return rep


def one_line(s, n=0):
    s = ' '.join(str(s).split())
    return s if not n or len(s) <= n else s[:n - 1] + '…'


def render(rep, fmt, limit, single):
    if fmt == 'json':
        return json.dumps(rep, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
    md_ = fmt == 'markdown'
    o = []
    h = (lambda t, n=2: o.append('\n' + '#' * n + ' ' + t + '\n')) if md_ else (lambda t, n=2: o.append(f'\n{t}\n' + ('=' if n == 1 else '-') * len(t)))
    rev = rep['revision']
    h('Save Garage translation audit', 1)
    where = f"({'HEAD ' if rev['rev'] == 'working tree' else ''}{rev['commit']}" + (', locale files modified)' if rev.get('locale_files_modified') else ')') if rev['commit'] else ''
    o.append(f"Revision: {rev['rev']} {where}".rstrip() + f"  |  source strings: {rep['english']['source_strings']}  |  languages: {len(rep['languages'])}")
    s = rep['summary']
    o.append(f"Definite errors: {s['errors']}  |  advisory warnings: {s['warnings']}  |  errors that fail --strict: {s['blocking_errors']}")
    o.append('English is the source language (the keys). Coverage = source strings with a non-empty translation; "suspected English" = of those, texts left identical to the English (a warning, see untranslated-suspect).')
    h('Coverage by language')
    rows = [(c, v['entries'], v['translated'], v['missing'], v['empty'], v['coverage_percent'], v['kept_as_is'], v['suspected_english'], v['errors'], v['warnings']) for c, v in sorted(s['per_language'].items())]
    head = ('language', 'entries', 'translated', 'missing', 'empty', 'coverage %', 'kept as is', 'suspected English', 'errors', 'warnings')
    if md_:
        o.append('| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head))
        o += ['| ' + ' | '.join(map(str, r)) + ' |' for r in rows]
    else:
        o.append('  '.join(f'{x:>10}' for x in head))
        o += ['  '.join(f'{x:>10}' for x in r) for r in rows]
    cmp = rep.get('comparison')
    if cmp:
        render_compare(o, h, md_, cmp, limit, single)
    h('Findings')
    by = collections.OrderedDict()
    for f in rep['findings']:
        by.setdefault((f['lang'] or '-', f['severity'], f['code']), []).append(f)
    if not by:
        o.append('None.')
    for (lang, sev, code), fl in sorted(by.items(), key=lambda kv: (kv[0][0], kv[0][1] != 'error', kv[0][2])):
        title = f"{lang}: {code} ({'definite error' if sev == 'error' else 'advisory warning'}), {len(fl)}"
        h(title, 3) if md_ else o.append(f'\n[{sev.upper()}] {title}')
        for f in (fl if not limit else fl[:limit]):
            where = f['file'] + (f":{f['line']}" if f['line'] else '')
            body = f"{where}  key: {one_line(f['key']) if f['key'] is not None else '-'}  ({f['message']})"
            if f['translation'] is not None and f['code'] != 'duplicate-key':
                body += f"  translation: {one_line(f['translation'], 0 if md_ else 200)}"
            o.append(('- ' + body) if md_ else '  ' + body)
        if limit and len(fl) > limit:
            o.append(f'  ... and {len(fl) - limit} more (use --format json for all)' if not md_ else f'- ... and {len(fl) - limit} more (use --format json for all)')
    return '\n'.join(o) + '\n'


def render_compare(o, h, md_, cmp, limit, single):
    a, b = cmp['since'], cmp['until']
    h(f"Release comparison: {a['name']} to {b['name']}")
    o.append(f"{a['name']} = {a['commit']}  |  {b['name']} = {b['commit']}")
    o.append(f"English strings added: {cmp['strings_added']}  |  removed: {cmp['strings_removed']}  |  page HTML texts added: {len(cmp['html_texts_added'])}, removed: {len(cmp['html_texts_removed'])}")
    h('Per language', 3)
    head = ('language', 'added, translated', 'added, missing', 'added, empty', 'translations changed', 'keys removed')
    rows = [(c, *[v[k] for k in ('added_translated', 'added_missing', 'added_empty', 'translations_changed', 'keys_removed')]) for c, v in sorted(cmp['per_language'].items())]
    if md_:
        o.append('| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head))
        o += ['| ' + ' | '.join(map(str, r)) + ' |' for r in rows]
    else:
        o += ['  '.join(f'{x:>20}' for x in r) for r in [head] + rows]
    h('New English strings to translate or review', 3)
    if single:
        c = next(iter(cmp['per_language']))
        pl = cmp['per_language'][c]
        flagged = sum(1 for r in cmp['added'] if r['languages'][c]['findings'])
        o.append(f"{c}: {cmp['strings_added']} new, {pl['added_translated']} translated, {pl['added_missing'] + pl['added_empty']} missing or empty, "
                 f"{flagged} flagged by the audit (codes in brackets). The translation shown is what the release ships; this tool does not judge its quality.\n")
    rows = cmp['added'] if not limit else cmp['added'][:limit]
    for i, r in enumerate(rows, 1):
        if single:
            c = next(iter(r['languages']))
            lv = r['languages'][c]
            note = (' [' + ', '.join(lv['findings']) + ']') if lv['findings'] else ''
            line = f"{i}. EN: {r['key']}\n   {c.upper()} ({lv['status']}){note}: {lv['translation']}"
            if r['similar']:
                sim = r['similar']
                line += f"\n   similar earlier text ({sim['ratio']}): {sim['key']} -> {sim['translations'].get(c)}"
        else:
            lacking = [c for c, v in r['languages'].items() if v['status'] != 'translated']
            line = f"{i}. {r['key']}" + (f"   [not translated: {', '.join(lacking)}]" if lacking else '')
        o.append(line)
    if limit and len(cmp['added']) > limit:
        o.append(f"... and {len(cmp['added']) - limit} more (use --format json for all)")
    h('Translations that changed', 3)
    ch = cmp['translations_changed'] if not limit else cmp['translations_changed'][:limit]
    o += [f"- {x['lang']}: {x['key']}\n    was: {x['old']}\n    now: {x['new']}" for x in ch] or ['None.']
    if cmp['removed']:
        h('English strings removed', 3)
        o += [f"- {x['key']}" for x in cmp['removed']]


def main(argv=None):
    ap = argparse.ArgumentParser(prog='i18n_audit.py', description='Audit Save Garage translations (read only).')
    ap.add_argument('--language', '-l', action='append', default=[])
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--rev')
    ap.add_argument('--since')
    ap.add_argument('--until')
    ap.add_argument('--format', choices=('text', 'json', 'markdown'), default='text')
    ap.add_argument('--output', '-o')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--ignore', action='append', default=[])
    ap.add_argument('--keep')
    ap.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument('--timing', action='store_true')
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    try:
        if args.until and not args.since:
            raise ToolError('--until needs --since')
        if args.rev and args.since:
            raise ToolError('use --rev for one revision, or --since/--until to compare two')
        for c in args.ignore:
            if c not in SEVERITY:
                raise ToolError(f'unknown code {c!r}; codes: {", ".join(sorted(SEVERITY))}')
        keep = set()
        if args.keep:
            with open(args.keep, encoding='utf-8') as f:
                keep = {ln.strip().lower() for ln in f if ln.strip() and not ln.startswith('#')}
        only = sorted({c for x in args.language for c in x.split(',') if c}) if not args.all else []
        until = args.until or ('HEAD' if args.since else None)
        main_repo = Repo(args.root, args.rev or until)
        result = audit(main_repo, keep, only)
        cmp = None
        if args.since:
            cmp = compare(Repo(args.root, args.since), main_repo, sorted(result['stats']), args.since, until, result)
        rep = build(args, main_repo, result, cmp)
    except ToolError as e:
        print(f'i18n_audit: {e}', file=sys.stderr)
        return 2
    limit = args.limit if args.limit is not None else (25 if args.format == 'text' else 0)
    out = render(rep, args.format, limit, len(result['stats']) == 1)
    data = out.encode('utf-8', 'backslashreplace')       # a lone surrogate in a file is reported as \udXXX, not a crash
    if args.output:
        with open(args.output, 'wb') as f:
            f.write(data)
    else:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    if args.timing:
        print(f'i18n_audit: {time.perf_counter() - t0:.2f} s', file=sys.stderr)
    return 1 if args.strict and rep['summary']['blocking_errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
