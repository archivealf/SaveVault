#!/usr/bin/env python3
# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Build engine/sidemissionsdata.py (the optional tasks sidemissions.py can record) from game-written saves.

Usage:
    python tools/gen_sidemissions_manifest.py --save LABEL=PATH [--save LABEL=PATH ...] [--saves-file FILE]
                                             [--text TSV] [--out engine/sidemissionsdata.py]

Each --save is one decrypted, game-written JSAV save (never one an editor touched); LABEL names the player (saves of
the same playthrough share a label, so the evidence counts independent players, not files). --saves-file holds one
LABEL=PATH per line. --text is an optional game text dump (TSV with the columns hash and en) used for titles only.

The only inputs are the saves, the game's own text and Save Garage's engine tables. No name list from a hash
database is read: the ids are the saves' own record ids, and the titles come from the game text (textlabels.py,
gamelabels.py, tasks.py or the --text dump). An id without a title stays untitled.

WHAT IS KEPT. An id the game recorded as an optional task (ScriptGameCompletion CompletionType 2 or 3) in at least one
game-written save, with the shape the game wrote it in: its CompletionType, whether it has an ambient objective
(ScriptAmbientObjective State 3 when done) and whether it has a map entry (Discovery FlagState with the 0x80 done bit),
and the earliest chapter in progress of a save holding the record. Left out (REFUSED, with the reason):
  * choice groups: an objective the game withdrew (State 0) in the same second another one completed, where the
    withdrawn one was completed in another save (either-or options, as the heist crew choices), and the parents and
    options listed in the research (CHOICE_GROUPS). Marking every option done is a state the game never writes.
  * missables that Missed events (socialposts.py) or its research handles: Bad Driver!, the 1010 x Grotti Collab
    murals, and the detect-only objectives. Writing their record would contradict what Missed events reads.
  * an id that is a story record (CompletionType 1) in any save.
"""
import argparse
import collections
import json
import pprint
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))

import featurelib as fl          # noqa: E402
import socialposts               # noqa: E402
import tasks                     # noqa: E402

SEC_COMPLETION, SEC_DISCOVERY, SEC_AMBIENT = tasks.SEC_COMPLETION, tasks.SEC_DISCOVERY, tasks.SEC_AMBIENT
K_TIME = '$0xa7840733'
DONE_BIT = 0x80

# Choice groups found in the missable-events research (4 Dec 2026, round 2): parent (3 when the group resolves) and
# options (exactly one goes to 3, the others to 0 in the same second).
CHOICE_GROUPS = {
    0x9e67a8e8: (0xda9123e7, 0x98546b8f),
    0x5adb77ea: (0xc313872d, 0xc519b12d),
    0x40d5dcc2: (0x1a82f38d, 0x8138ce63),
    0xa9b30008: (0x07d1d866, 0x1f619513, 0xbe135588),
    0xa3806da0: (0x78221f81,),
    0x8d988d0c: (0xd929aeae,),
    0x1e92251a: (0xd929aeae,),
}
# Missables: Missed events (socialposts.MISSABLES / EVENTS) and the research's detect-only objectives.
MISSABLES = {
    0x0aabbf63: 'Bad Driver! (Missed events)',
    0x4e808b50: 'No Paws Clause (Missed events)',
    0x261dff95: 'detect-only missable objective (Chapter 3)',
    0x9ddb9029: 'detect-only missable objective (Chapter 2)',
    0x76e2c2e7: 'detect-only missable objective (Chapter 2)',
    0x7491d8e1: 'detect-only missable objective (Chapter 4)',
    0xbdac8450: 'detect-only missable objective (Chapter 4)',
}
# the 1010 x Grotti Collab murals and reward (research: the eight records only the player who played it has)
COLLAB_1010 = (0xda61120c, 0xa840adcc, 0x0a37f1b9, 0xbeee5b27, 0x7606c959, 0xb85c52a4, 0x67ea0c41, 0x4af76bca)


def _id(v):
    return int(v['$data'], 16) & fl.M32 if isinstance(v, dict) else v & fl.M32


def read_save(path):
    s = fl.Save(Path(path).read_bytes())
    recs = {_id(e[tasks.K_ID]): e[tasks.K_TYPE] for e in tasks.script_payload(s.text(SEC_COMPLETION), SEC_COMPLETION)[tasks.K_RECORDS]}
    disc = {_id(e[tasks.K_NAME]): e[tasks.K_STATEFLAGS]
            for e in fl.payload(s.text(SEC_DISCOVERY), SEC_DISCOVERY)[tasks.K_FLAGSTATE]}
    ao = {_id(e[tasks.K_AO_ID]): (e[tasks.K_AO_STATE], e[tasks.K_AO_FLAGS], e.get(K_TIME))
          for e in tasks.script_payload(s.text(SEC_AMBIENT), SEC_AMBIENT)[tasks.K_AO]}
    ch = socialposts.chapter(s)
    return {'recs': recs, 'disc': disc, 'ao': ao, 'chapter': (ch[0] or ch[1]) if ch else None}


def choice_ids(saves):
    """Ids in an either-or group: withdrawn (State 0) in the same second as another objective completed, where the
    withdrawn one is completed in some save; both ends are returned."""
    done_any = set()
    for v in saves:
        done_any |= {h for h, (st, _, _) in v['ao'].items() if st == 3} | set(v['recs'])
    out = set()
    for v in saves:
        by_time = collections.defaultdict(list)
        for h, (st, _, t) in v['ao'].items():
            if t:
                by_time[t].append((h, st))
        for xs in by_time.values():
            done = [h for h, st in xs if st == 3]
            for h, st in xs:
                if st == 0 and h in done_any and done:
                    out.add(h)
                    out.update(done)
    for parent, opts in CHOICE_GROUPS.items():
        out.add(parent)
        out.update(opts)
    return out


def titles(text_tsv=None):
    import gamelabels
    import textlabels
    out = {}
    if text_tsv:
        with open(text_tsv, encoding='utf-8') as f:
            head = f.readline().rstrip('\n').split('\t')
            hi, ei = head.index('hash'), head.index('en')
            for line in f:
                c = line.rstrip('\n').split('\t')
                if len(c) > max(hi, ei) and c[ei]:
                    try:
                        out.setdefault(int(c[hi], 16) & fl.M32, c[ei])
                    except ValueError:
                        pass
    out.update(textlabels.TEXT)
    out.update(gamelabels.OWNER_LABELS)
    out.update({h: t for h, (t, _) in tasks.KNOWN_OPTIONAL.items() if t})
    return out


def build(pairs, text_tsv=None):
    saves = []
    for label, path in pairs:
        v = read_save(path)
        v['player'] = label
        saves.append(v)
    story = {h for v in saves for h, t in v['recs'].items() if t == 1}
    choice = choice_ids(saves)
    names = titles(text_tsv)
    seen = collections.defaultdict(list)
    for v in saves:
        for h, t in v['recs'].items():
            if t in (2, 3):
                seen[h].append(v)
    tasks_out, refused = {}, {}
    for h in sorted(seen):
        vs = seen[h]
        if h in story:
            refused[h] = 'a story record in some save'
        elif h in MISSABLES:
            refused[h] = MISSABLES[h]
        elif h in COLLAB_1010:
            refused[h] = '1010 x Grotti Collab (Missed events)'
        elif h in choice:
            refused[h] = 'choice group: one option completes and the others are withdrawn'
        if h in refused:
            continue
        types = {v['recs'][h] for v in vs}
        if len(types) != 1:
            refused[h] = 'CompletionType differs between saves'
            continue
        objective = sum(1 for v in vs if v['ao'].get(h, (None,))[0] == 3)
        mapped = sum(1 for v in vs if v['disc'].get(h, 0) & DONE_BIT)
        chapters = [v['chapter'] for v in vs if v['chapter']]
        tasks_out[h] = {
            'title': names.get(h),
            'type': types.pop(),
            'objective': objective * 2 >= len(vs),       # done as an ambient objective in most saves that hold it
            'map': mapped * 2 >= len(vs),                # a map entry with the done bit in most of them
            'chapter': min(chapters) if chapters else None,
            'players': len({v['player'] for v in vs}),
        }
    for parent, opts in CHOICE_GROUPS.items():
        for h in (parent,) + opts:
            refused.setdefault(h, 'choice group: one option completes and the others are withdrawn')
    for h, why in MISSABLES.items():
        refused.setdefault(h, why)
    return tasks_out, refused, len(saves), len({v['player'] for v in saves})


def render(tasks_out, refused, n_saves, n_players):
    lines = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
             '"""Optional tasks sidemissions.py can record, as game-written saves hold them. Generated by',
             'tools/gen_sidemissions_manifest.py from %d game-written saves of %d players; do not edit by hand.' % (n_saves, n_players),
             '',
             "TASKS: content id -> {'title': game text or None, 'type': CompletionType (2 optional, 3 story and optional),",
             "'objective': done as an ambient objective (State 3), 'map': has a Discovery entry with the done bit,",
             "'chapter': earliest chapter in progress of a save holding it, 'players': independent players who recorded it}.",
             'REFUSED: content id -> why it is never written (choice groups, missables, story records)."""', '']
    lines.append('TASKS = {')
    for h, t in sorted(tasks_out.items()):
        lines.append('    0x%08x: %s,' % (h, pprint.pformat(t, width=200, sort_dicts=False)))
    lines.append('}')
    lines.append('')
    lines.append('REFUSED = {')
    for h, why in sorted(refused.items()):
        lines.append('    0x%08x: %r,' % (h, why))
    lines.append('}')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--save', action='append', default=[], help='LABEL=PATH of a decrypted game-written JSAV save')
    ap.add_argument('--saves-file', help='a file with one LABEL=PATH per line')
    ap.add_argument('--text', help='game text dump (TSV with hash and en columns), for titles')
    ap.add_argument('--out', default=str(ROOT / 'engine' / 'sidemissionsdata.py'))
    a = ap.parse_args(argv)
    specs = list(a.save)
    if a.saves_file:
        specs += [x.strip() for x in Path(a.saves_file).read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#')]
    pairs = []
    for spec in specs:
        label, sep, path = spec.partition('=')
        if not sep or not label or not path:
            ap.error('--save takes LABEL=PATH: %r' % spec)
        pairs.append((label, path))
    if not pairs:
        ap.error('no saves given')
    tasks_out, refused, n, p = build(pairs, a.text)
    Path(a.out).write_text(render(tasks_out, refused, n, p), encoding='utf-8')
    print('%d tasks, %d refused, from %d saves of %d players -> %s' % (len(tasks_out), len(refused), n, p, a.out))


if __name__ == '__main__':
    main()
