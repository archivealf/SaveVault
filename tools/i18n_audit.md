# Translation audit tool (for the people who keep the translations)

`tools/i18n_audit.py` checks `ui/i18n/<code>.json` and compares two releases, so a translator can review only what
changed. It is a developer tool: the app never runs it, and nothing in Save Garage asks a player to run it. It only
reads. It never translates and never writes a locale file. Python's standard library only, no network (git is run
locally), no AI service.

## Commands

```
python3 -I tools/i18n_audit.py --language tr
python3 -I tools/i18n_audit.py --all --format markdown
python3 -I tools/i18n_audit.py --since v1.57.0 --until v1.58.0
python3 -I tools/i18n_audit.py --since v1.57.0 --until v1.58.0 --language tr --format markdown --output tr-review.md
python3 -I tools/i18n_audit.py --all --strict
```

| Option | What it does |
|---|---|
| `--language CODE` | Audit one language (repeat it, or `de,tr`). `--all`, or no option, is every file in `ui/i18n`. |
| `--rev REV` | Audit a git revision instead of the working tree (read with `git show`, no checkout). |
| `--since REV --until REV` | Also compare two revisions. `--until` defaults to `HEAD`. Revisions are read from git, never checked out, so the working tree can be in any state. |
| `--format text\|json\|markdown` | Terminal report (default), JSON (everything, nothing cut) or Markdown. |
| `--output FILE` | Write the report to a file instead of the terminal. |
| `--limit N` | At most N entries per list in text and Markdown (default 25 in text, none in Markdown and JSON). |
| `--strict` | Exit 1 when there is a definite error. Warnings never change the exit code. |
| `--ignore CODE` | Leave a finding code out of `--strict` (repeatable), for example while a known gap is open. |
| `--keep FILE` | Extra words or whole texts that are meant to stay in English (one per line, `#` comments). |
| `--timing` | Print the run time to stderr (never into the report, so reports stay identical from run to run). |

Exit codes: 0 fine, 1 `--strict` found errors, 2 the tool could not run (unknown revision, no locale files, unknown
language or code).

## What English is here

A locale file is `{"English text": "translation"}`: the English text is the key, and there is no English file. The page
collects its texts in the browser (`SGI18N.collect()` in `ui/i18n.js`), and the repository has no static extractor. So the
tool's English source is **every key that at least two locale files have, plus every text of `ui/index.html` (read the
way `i18n.js` reads them: `units()`, numbers become `{0}`, sentences are split) that any file has**. The page's HTML
demonstrably uses those texts, so every language must have them even if only one file does so far. Consequences:

- A text that exists only in the page's scripts and in no locale file is invisible to this tool. Only the browser's
  `SGI18N.untranslated()` can find it.
- "New English strings" in a release comparison are the keys that appeared in any language file between the two
  revisions. Dictionaries keep old keys, so a reworded English text shows up as a new key; the report lists the closest
  earlier text (a near copy, at least 85 % alike) with its translation, so it can be reused.
- A key that only one file has, and the HTML doesn't use, is ambiguous: an `extra-key` warning there, and nothing is
  missing in the others. It is still checked structurally like any other entry (type, empty, Unicode, placeholders,
  markup, identifiers); only coverage leaves it out. If the same text with its number as a placeholder exists (`port 1005` and `port {0}`),
  the warning says so. A key two or more files have, and another lacks, is a `missing-key` error. Whether a key is still
  used by the page is not checked (the scripts build their texts in too many ways to search reliably).

## Definite errors and advisory warnings

**Definite errors** are structural. `--strict` fails on them.

| Code | Meaning |
|---|---|
| `invalid-json` | The file doesn't parse as JSON the browser accepts (also NaN, a missing file). One error for the file; its keys are not checked. |
| `invalid-unicode` | Not valid UTF-8, a lone surrogate, U+FFFD or a control character. Reports show such a character as `\udXXX`. |
| `duplicate-key` | A key twice in one file (the page keeps the last one). Reports the lines. |
| `bad-value-type` | A value that is not text. |
| `empty-translation` | An empty or blank translation (the page shows English for it). |
| `missing-key` | A key at least two other files have and this one lacks. |
| `placeholder-missing`, `-duplicated`, `-modified` | `{0}`, `{1}`... lost, repeated or invented, or other braces changed. Reordering is fine: the page maps by number. |
| `broken-markup` | Tags, entities, `<` and `>` differ from the English, or a tag is not closed. |
| `technical-identifier-modified` | A URL, domain, file name (`ncpa.cpl`), hex id (`0x029bbf82`), error code (`CE-100028-1`), dotted or snake_case name, or a whole selector or attribute text, was changed or lost. |

**Advisory warnings** are judgement calls. They never fail anything.

| Code | Meaning |
|---|---|
| `untranslated-suspect` | Identical to the English, or no letter of the language's own script (ar, ru, ja, ko, zh-CN, zh-TW) in a text of three words or more. |
| `mixed-language` | Two or more English words (the, and, your, with, ...) left in a translation. Names written with capitals ("The Cartel Heist") are the game's and are ignored. |
| `terminology` | A single-word term that a language translates one way in 93 % or more of the 15+ texts that use it, with a few texts that don't use it: one finding per term, up to 20 per language, listing examples. Words with several meanings (Save, Back, Open) never reach 93 %, so they are quiet. |
| `extra-key` | A key no other file has: obsolete here, or not added to the others yet. |
| `edge-whitespace` | A space at the start or end of the English text that the translation doesn't have, or the other way round. |
| `bom` | The file starts with a byte order mark. |
| `html-source-uncollected` | A text in `ui/index.html` that no locale file has. |

**Meant to stay as it is** (no warning, counted as "kept as is" in the coverage table): texts with no words, codes and
selectors, names written with capitals ("Car Editor Studio", "Ammu-Nation"), the words in `KEEP` at the top of the tool
(PS5, Xbox, GTA, Lucia, Jason, `km`, ...), anything in a `--keep` file, and any single word (a term or cognate:
"Normal", "Turbo"). A text of two or more lowercase words that is identical to the English ("Hot rod") is still a
warning, for a person to judge. Add a word to `KEEP` if a warning should never appear again.

## Reading a release comparison

`--since v1.57.0 --until v1.58.0` adds:

- English strings **added** (with, for one language, the English next to its current translation and which findings
  apply to it) and **removed** (no language file has them any more);
- the closest **earlier text** when a new text looks like a rewording;
- translations that **changed** in a key both releases have (old and new, side by side);
- per language counts: added and translated, added and missing, added and empty, changed, removed.

With one language (`--language tr`) the Markdown report is a review list: each new English text and the translation
that ships. With several, the lists show which languages lack a translation, and `--format json` carries everything.

## Output is the same on every run

No dates, no timings and no hash-ordered data in a report: the same revisions give the same bytes in every format
(tested under different `PYTHONHASHSEED` values).

## Using it in CI (optional, not switched on)

Nothing in the repository runs the tool, and no workflow was added. Whoever wants a check can run it in a job. For
example, a workflow that fails a pull request only on a definite error:

```yaml
name: translations
on: [pull_request]
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: {fetch-depth: 0}
      - run: python3 -I tools/i18n_audit.py --all --strict
```

At 1.58.0 this passes: there are no definite errors, only warnings, and warnings, including every
`untranslated-suspect`, can't fail the job. `--ignore CODE` (repeatable) leaves a code out if one ever needs to wait.

## Tests

`python3 -m pytest tests/test_i18n_audit.py -q`. Every case builds its own small repository in a temporary folder
(malformed JSON and UTF-8 including a lone surrogate (reports show it escaped, never crash), duplicate keys, placeholders, markup, identifiers, intentional English, a two-release git
history, exit codes, identical output under different hash seeds), so a translation slip in a release can't fail the
suite.
