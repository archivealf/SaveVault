# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagepolicekit.py: per police model, the game's own police liveries (by department), light pattern
sets and siren sound part, for the Garage's LIGHTS AND SIREN edit (garage.py; 1.54.0, EXPERIMENTAL).

    python3 -I tools/gen_policekit.py <vehicleinfo meta dir> <common meta dir> <vehicles.json> [--check]

The inputs are what SixNG (GPL-3.0) reads from the owner's copy of the game; they stay on the development machine and
only the values below come out of them:
  * <vehicleinfo meta dir>: `sixng meta packs --dump --instances` of each police model's
    packs.rpf/packs/base/data/vehicles/vehicle_metadata.rpf/<model>/vehicleinfo.zmt (the model's specs, struct
    78814510, and its variation records, struct fc1c7000);
  * <common meta dir>: the same of every file of vehicle_metadata.rpf/_common/ (the part definitions, struct 0caef606
    {name, slot, features}; the light sets of lights.zmt, struct da592d57 {lightAnimations}; the light patterns,
    struct 0f93517e {clock 1b953013, per lamp the steps [track 5b92fa4b]});
  * vehicles.json: SixNG's `vehicles` output (the configurations, as gen_policevariants reads them).
--check  build and compare with engine/garagepolicekit.py; exit 1 when they differ (nothing written)

WHAT THE GAME DATA SAYS (7 Dec 2026, Xbox build 1.0.2.1 files, what the 1.54.0 research found)
  * A SPEC is a set of slots and the parts the game may put in them (78814510: slots b6bdf2c1, parts 381baf1b, tags
    vehicleTags). Every <model>_police_spec has the tag POLICE and the siren sound slot (SIREN_SLOT 6bb95519, the parts
    of _common/siren_sfx.zmt, each with one audio feature); no base spec has either, except the Ambulance's. The
    police spec's parts are one per slot: the police scanner (bae6a806), the radio (4fd248b1), the siren sound part
    (e98f6ca0 on most cars), the police chassis, livery and light set. The two "police markers" Save Garage has named
    patrol cars by since 1.45.0 (garagepolice.POLICE_MARKERS) are the scanner and the siren sound part.
  * A police car's DEPARTMENT is a variation record (fc1c7000) of the police spec whose Required tags are 6e2b96df and
    the department's tag, with sub-variations (no Required tags) sharing its parent tag. Each one fills the Livery
    slot (LIVERY_SLOT 805d8f10) with that department's livery part and the light set slot (LIGHTS_SLOT 2964c66a) with
    a light set part. The livery part carries the department's stickers (liveries.json: the stickers of the brand
    are placed on that part), and a save holds it as one record word, like any part. The department tags are hashes;
    DEPARTMENTS names them from the text on their livery stickers (SixNG `stickers --id`, read by eye for this
    table: "VICE CITY POLICE" on 92b1ce13, "@VICEBEACHPD" and "VICE BEACH POLICE" on 05945925, "LEONIDA HIGHWAY
    PATROL" and "STATE TROOPER" on 99b774ca, and so on: EVIDENCE below).
  * A LIGHT SET (slot 2964c66a, _common/lights.zmt) is a list of light patterns (lightAnimations); each pattern
    flashes the lamps with tracks of the emergency waveform atlas 0268c00593b5fc21, whose rows are red, blue, amber
    and white (TRACK_COLOURS, read off the atlas texture: 12 px per track from the bottom). The Leonida Highway
    Patrol's set (870403ea) is the one whose siren patterns are blue (80 % of its red, blue and amber lamp steps, the
    main siren patterns 85 to 100 %); the other police sets are about half red, half blue, and two work sets are
    amber. So "blue only, as on LHP cars" is that light set part.
Only land models a garage holds and that have police looks or configurations in Save Garage are written (MODELS).
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import money  # noqa: E402

OUT = ROOT / 'engine' / 'garagepolicekit.py'
J = money.joaat
M32 = 0xffffffff
SIREN_SLOT, LIGHTS_SLOT, LIVERY_SLOT = 0x6bb95519, 0x2964c66a, 0x805d8f10
DEPT_BASE = 0x6e2b96df          # Required with every department's tag
NOOSE = (0x7d0e5ba6, 0xbb895db5)  # Required together (with POLICE) on the N.O.O.S.E. variations
POLICE_TAG = J('police')
NULL = J('null')
EMERGENCY_CLOCK = '0268c00593b5fc21'
MODELS = ('tempesta', 'buffalo6', 'lowline', 'bison1800', 'coquette4', 'stanierg2', 'blast', 'stockade', 'gauntlet4',
          'granger', 'montagne', 'riot', 'landstalker2', 'ambulance2', 'buffalo', 'ambulance')

# department tag -> name, from the text on its livery stickers (EVIDENCE: a livery part whose stickers say it)
DEPARTMENTS = (
    (0xe298a491, 'vcpd', 'Vice City Police'),               # stanierg2 92b1ce13, lowline 7d06b144: "VICE CITY POLICE"
    (0xb9a589a2, 'vbpd', 'Vice Beach Police'),              # buffalo6 05945925: "VICE BEACH POLICE", "@VICEBEACHPD"
    (0x83d1d892, 'vdpd', 'Vice-Dale Police'),               # buffalo6 2345c806: "VICE-DALE POLICE", VDPD badge
    (0xb9159714, 'belville', 'Belville Police'),            # buffalo6 e94e2194: "BELVILLE POLICE"
    (0xb59fd30e, 'capri', 'City of Capri Police'),          # buffalo6 7ebe88d0: "POLICE City of Capri"
    (0xa87ca51f, 'waning', 'Waning Sands Police'),          # buffalo6 cf9815d3: "WANING SANDS POLICE"
    (0x390d1fc2, 'ambrosia', 'Ambrosia Police'),            # bison1800 2cc247ed: "AMBROSIA POLICE"
    (0x48aa3d7a, 'watson', 'Watson Bay Police'),            # bison900 ab2794b9: "WATSON BAY POLICE", city badge
    (0x5d68b994, 'keylento', 'Key Lento Police'),           # lowline 4e51be6b, montagne 3d690294: "KEY LENTO POLICE"
    (0xf56a6022, 'gellhorn', 'Port Gellhorn Police'),       # stanierg2 5ea3a9cd: "PORT GELLHORN POLICE"
    (0xf6da2bf9, 'hamlet', 'Hamlet Police'),                # stanierg2 dec09781: "HAMLET POLICE"
    (0x3adc1c3a, 'lhp', 'Leonida Highway Patrol'),          # buffalo6 99b774ca: "LHP", "LEONIDA HIGHWAY PATROL" seal
    (0x472bc42b, 'leonard', 'Leonard County Sheriff'),      # stanierg2 0a172919: "LEONARD COUNTY SHERIFF"
    (0x515abe0b, 'lummox', 'Lummox County Sheriff'),        # stanierg2 86cffc62: "SHERIFF LUMMOX COUNTY"
    (0x9fd04582, 'mariana', 'Mariana County Sheriff'),      # bison1800 548e323b: "SHERIFF MARIANA COUNTY"
    (0xfe7a0a50, 'kelly', 'Kelly County Sheriff'),          # bison1800 4384a639: "KELLY COUNTY SHERIFF"
    (0x747ff63f, 'wildlife', 'Wildlife Conservation'),      # montagne e6d704fd: "WILDLIFE CONSERVATION DEPARTMENT"
    (0xf0e46aee, 'coastguard', 'National Coast Guard'),     # montagne 66413f71: "NATIONAL COAST GUARD"
)
DEPT_BY_TAG = {t: (k, n) for t, k, n in DEPARTMENTS}
DEPT_NOOSE = ('noose', 'N.O.O.S.E.')                        # buffalo6 e8b3eed0: "National Office of Security Enforcement"

# the emergency waveform atlas, per track (row) the colours its pixels show (0: off)
TRACK_COLOURS = {1: 'white', 2: 'red', 3: 'blue', 4: 'amber', 5: 'red', 6: 'blue', 7: 'amber', 8: 'white', 9: 'red',
                 10: 'blue', 11: 'amber', 12: 'blue red', 13: 'red white', 14: 'amber', 15: 'red', 16: 'white',
                 17: 'blue', 18: 'blue', 19: 'blue', 20: 'red', 21: 'red', 22: 'blue', 23: 'red', 24: 'white',
                 25: 'white', 26: 'white', 27: 'amber red', 28: 'blue white', 29: 'blue red'}


def _load(d):
    for f in sorted(pathlib.Path(d).glob('*.json')):
        if f.name != 'index.jsonl':
            yield json.loads(f.read_text(encoding='utf-8'))


def _common(d):
    parts, sets, pats = {}, {}, {}
    for doc in _load(d):
        inst = doc.get('instances') or {}
        for p in inst.get('0caef606', []):
            parts.setdefault(p['name'] & M32, p)
        for f in inst.get('da592d57', []):
            sets.setdefault(f['name'] & M32, f)
        for p in inst.get('0f93517e', []):
            pats.setdefault(p['name'] & M32, p)
    return parts, sets, pats


def _colours(set_part, parts, sets, pats):
    """'blue', 'red_blue' or 'amber': the colours of a light set's emergency patterns (the most-used colour or two of
    its lamp steps; white and amber steps of a red and blue set are its headlights and indicators)."""
    feat = [sets[f] for f in parts[set_part]['features'] if f in sets]
    steps = {'red': 0, 'blue': 0, 'amber': 0}
    for f in feat:
        for a in f['lightAnimations']:
            p = pats.get(a & M32)
            if not p or p['1b953013'] != EMERGENCY_CLOCK:
                continue
            for e in p['entityMap']:
                for st in e['a478703e']:
                    for c in TRACK_COLOURS.get(st['5b92fa4b'], '').split():
                        if c in steps:
                            steps[c] += 1
    total = sum(steps.values())
    if not total:
        return None, 0
    n = sum(1 for f in feat for a in f['lightAnimations'] if (pats.get(a & M32) or {}).get('1b953013') == EMERGENCY_CLOCK)
    if steps['blue'] >= 0.8 * total:
        return 'blue', n
    if steps['amber'] >= 0.8 * total:
        return 'amber', n
    return 'red_blue', n


def _dept(req):
    r = set(x & M32 for x in req)
    if set(NOOSE) <= r:
        return DEPT_NOOSE
    for t in req:
        if t & M32 in DEPT_BY_TAG:
            return DEPT_BY_TAG[t & M32]
    return None


def build(vi_dir, common_dir, vehicles_json):
    parts, sets, pats = _common(common_dir)
    by_spec = {}
    for m in MODELS:
        by_spec[J(m + '_base_spec')] = m
        by_spec[J(m + '_police_spec')] = m
    vinfo = {}
    for doc in _load(vi_dir):
        inst = doc.get('instances') or {}
        specs = inst.get('78814510', [])
        ms = {by_spec.get(s['name'] & M32) for s in specs} - {None}
        if len(ms) == 1:
            m = ms.pop()
            vinfo[m] = inst
            for p in inst.get('0caef606', []):
                parts.setdefault(p['name'] & M32, p)
    vj = {v['model']: v for v in json.loads(pathlib.Path(vehicles_json).read_text(encoding='utf-8'))['vehicles']}
    out = {}
    for m in MODELS:
        inst = vinfo.get(m)
        if inst is None or m not in vj:
            raise SystemExit('no vehicle data for %s' % m)
        specs = {s['name'] & M32: s for s in inst['78814510']}
        pspec = specs.get(J(m + '_police_spec')) or specs.get(J(m + '_base_spec'))
        sound = tuple(x & M32 for x in pspec.get('381baf1b', []) if parts.get(x & M32, {}).get('slot') == SIREN_SLOT)
        liveries, lights = {}, {}
        for x in inst.get('fc1c7000', []):
            if (x['vehicleSpec'] & M32) != J(m + '_police_spec') and m not in ('ambulance', 'ambulance2'):
                continue
            dept = _dept(x['b6b97572']['Required'])
            if dept is None:
                continue
            for s in x['slots']:
                for o in s['options']:
                    w = o['8e6612bf'] & M32
                    if w == NULL or o['probability'] <= 0:
                        continue
                    if s['slot'] & M32 == LIVERY_SLOT:
                        liveries.setdefault(w, set()).add(dept)
                    elif s['slot'] & M32 == LIGHTS_SLOT:
                        lights.setdefault(w, set()).add(dept)
        # the model's emergency configurations (the cars Save Garage's police variants are) add theirs
        for i, c in enumerate(vj[m]['configurations']):
            lp = c.get('light_patterns') or []
            pat = vj[m].get('lights', {}).get('patterns', {})
            if not any(pat.get(p, {}).get('clock') == EMERGENCY_CLOCK and pat[p].get('lamps') for p in lp):
                continue
            for name in c['parts']:
                w = int(name, 16) if len(name) == 8 and all(ch in '0123456789abcdef' for ch in name) else J(name)
                slot = parts.get(w, {}).get('slot')
                if slot == LIVERY_SLOT:
                    liveries.setdefault(w, set())
                elif slot == LIGHTS_SLOT:
                    lights.setdefault(w, set())
        light_rows = []
        for w in sorted(lights):
            col, n = _colours(w, parts, sets, pats)
            if col is None:
                continue
            light_rows.append((w, col, n, tuple(sorted(k for k, _ in lights[w]))))
        out[m] = {'sound': sound,
                  'liveries': tuple((w, tuple(sorted(k for k, _ in liveries[w]))) for w in sorted(liveries)),
                  'lights': tuple(light_rows)}
    out['_sounds'] = tuple(sorted(w for w, p in parts.items() if p.get('slot') == SIREN_SLOT))
    return out


def render(data):
    lines = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
             '# Generated by tools/gen_policekit.py from the game\'s own vehicle data; do not edit by hand.',
             '"""The game\'s police liveries (by department), light pattern sets and siren sound parts per police model, for',
             'garage.py LIGHTS AND SIREN (1.54.0; EXPERIMENTAL, not tested on a PS5). Data only: where each table comes from is',
             'in tools/gen_policekit.py.',
             '',
             'SIREN_SLOT, LIGHTS_SLOT, LIVERY_SLOT: the game\'s part slots of the siren sound, the light set and the livery.',
             'DEPARTMENTS: {key: English name}, the departments the game\'s police variations are (named from their stickers).',
             'MODELS: {model hash: {\'sound\': siren sound parts of its police spec, \'liveries\': ((part, (department keys)), ...),',
             '  \'lights\': ((part, colours, emergency patterns, (department keys)), ...)}}: a part with no department key is',
             '  a police configuration\'s own; colours is \'red_blue\', \'blue\' or \'amber\'.',
             'SIREN_SOUNDS: every siren sound part (the parts of that slot in the game data).',
             '"""',
             '',
             'SIREN_SLOT, LIGHTS_SLOT, LIVERY_SLOT = 0x%08x, 0x%08x, 0x%08x' % (SIREN_SLOT, LIGHTS_SLOT, LIVERY_SLOT),
             'SIREN_SOUNDS = frozenset((%s))' % ', '.join('0x%08x' % w for w in data['_sounds']),
             '',
             'DEPARTMENTS = {']
    for _, k, n in DEPARTMENTS:
        lines.append('    %r: %r,' % (k, n))
    lines.append('    %r: %r,' % DEPT_NOOSE)
    lines += ['}', '', 'MODELS = {']
    for m in MODELS:
        d = data[m]
        lines.append('    0x%08x: {   # %s' % (J(m), m))
        lines.append("        'sound': (%s)," % ''.join('0x%08x, ' % w for w in d['sound']).rstrip())
        lines.append("        'liveries': (")
        for w, ds in d['liveries']:
            lines.append('            (0x%08x, %r),' % (w, ds))
        lines.append('        ),')
        lines.append("        'lights': (")
        for w, col, n, ds in d['lights']:
            lines.append('            (0x%08x, %r, %d, %r),' % (w, col, n, ds))
        lines.append('        ),')
        lines.append('    },')
    lines += ['}', '',
              'ALL_LIVERIES = frozenset(w for d in MODELS.values() for w, _ in d[\'liveries\'])',
              'ALL_LIGHTS = frozenset(x[0] for d in MODELS.values() for x in d[\'lights\'])', '']
    return '\n'.join(lines)


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 3:
        raise SystemExit(__doc__)
    text = render(build(*args))
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
