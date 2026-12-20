#!/usr/bin/env python3
# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's standing poses (ui/wardrobe/viewer-stances.js): one still frame of Lucia's and Jason's own idle
clips, so the 3D view shows them standing as they do in the game instead of in the bind pose (arms out).

  python3 -I tools/gen_wardrobe_stances.py --clip lucia:idle=<clip.glb>[@frame] --clip lucia:heels=<clip.glb>[@frame]
          --clip jason:idle=<clip.glb>[@frame] --heels <garment results .jsonl> --manifest <assets manifest.json>
          [--out ui/wardrobe/viewer-stances.js]

A clip file is a SixNG `outfit <character> --anim-only --in-place --clip <dictionary>/<clip>` export (the skeleton
and one glTF animation, no meshes). From the chosen frame (by default the frame closest to the clip's mean pose, the
least "in motion" one) each animated deforming bone is written as its rotation relative to the clip's rest pose
(a quaternion d: posed = rest x d, in the bone's own frame), and SKEL_ROOT's move from rest (the hips' weight shift).
Helper bones the game uses for IK, props and attachments (IK_, PH_, OH_, WH_, CH_, XH_) are left out.

Heels: the feet garments whose game model name says mid or high heel (`_mh_`, `_hh_` in the drawable's name, read from
the web3d export's garment results) are listed by drawable GUID, so the viewer stands the character in the heels idle
when one of them is worn (the flat idle puts the foot through the shoe).

Nothing here is downloaded by the page: the output is a small JS module (a few KB a pose) next to viewer.js.
"""
import argparse
import json
import math
import re
import struct
from pathlib import Path

SKIP = re.compile(r'^(IK|PH|OH|WH|CH|XH)_')


def load_glb(path):
    b = Path(path).read_bytes()
    if b[:4] != b'glTF':
        raise SystemExit(f'{path}: not a GLB')
    n = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + n])
    off = 20 + n
    data = b''
    if off + 8 <= len(b):
        m = struct.unpack('<I', b[off:off + 4])[0]
        data = b[off + 8:off + 8 + m]
    return j, data


def accessor(j, data, i):
    a = j['accessors'][i]
    if a.get('componentType') != 5126:
        raise SystemExit('only float accessors are read')
    bv = j['bufferViews'][a['bufferView']]
    k = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4}[a['type']]
    o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    vals = struct.unpack_from('<%df' % (a['count'] * k), data, o)
    return [vals[x * k:(x + 1) * k] for x in range(a['count'])]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def qinv(q):
    x, y, z, w = q
    n = x * x + y * y + z * z + w * w or 1.0
    return (-x / n, -y / n, -z / n, w / n)


def qnorm(q):
    n = math.sqrt(sum(v * v for v in q)) or 1.0
    q = tuple(v / n for v in q)
    return q if q[3] >= 0 else tuple(-v for v in q)


def qrot(q, v):
    p = qmul(qmul(q, (v[0], v[1], v[2], 0.0)), qinv(q))
    return p[:3]


def qangle(a, b):
    d = abs(sum(x * y for x, y in zip(a, b)))
    return 2 * math.acos(min(1.0, d))


def read_clip(path):
    """{bone: {'rest': (t, r), 'r': [frames], 't': [frames]}}, frame count, clip name"""
    j, data = load_glb(path)
    if not j.get('animations'):
        raise SystemExit(f'{path}: no animation')
    an = j['animations'][0]
    nodes = j['nodes']
    out, frames = {}, 0
    for ch in an['channels']:
        node = nodes[ch['target']['node']]
        name, path_ = node.get('name', ''), ch['target']['path']
        if not name or SKIP.match(name) or path_ not in ('rotation', 'translation'):
            continue
        s = an['samplers'][ch['sampler']]
        vals = accessor(j, data, s['output'])
        frames = max(frames, len(vals))
        b = out.setdefault(name, {'rest': (tuple(node.get('translation', (0, 0, 0))), tuple(node.get('rotation', (0, 0, 0, 1))))})
        b['r' if path_ == 'rotation' else 't'] = vals
    return out, frames, an.get('name', '')


def typical_frame(bones, frames):
    """the frame whose rotations are closest to the clip's mean (summed angle over bones)"""
    best, at = None, 0
    means = {}
    for name, b in bones.items():
        if 'r' not in b:
            continue
        ref = b['r'][0]
        acc = [0.0, 0.0, 0.0, 0.0]
        for q in b['r']:
            s = 1 if sum(x * y for x, y in zip(q, ref)) >= 0 else -1
            for i in range(4):
                acc[i] += s * q[i]
        means[name] = qnorm(acc)
    for f in range(frames):
        cost = sum(qangle(b['r'][min(f, len(b['r']) - 1)], means[n]) for n, b in bones.items() if 'r' in b)
        if best is None or cost < best:
            best, at = cost, f
    return at


def stance(path, frame=None):
    bones, frames, clip = read_clip(path)
    f = typical_frame(bones, frames) if frame is None else max(0, min(frames - 1, frame))
    out = {}
    for name, b in sorted(bones.items()):
        t0, r0 = b['rest']
        e = {}
        # the clip's SKEL_ROOT faces the other way from the rest pose's (rest: 180 degrees about Y, the clip's near none)
        # and carries the idle's own turn away from the mover: the whole frame is turned about the vertical so the
        # character faces as at rest (the camera's presets then frame the front), its lean and weight shift kept
        turn = (0.0, 0.0, 0.0, 1.0)
        if name == 'SKEL_ROOT' and 'r' in b:
            q = qnorm(b['r'][min(f, len(b['r']) - 1)])
            twist = qnorm((0.0, q[1], 0.0, q[3]))
            turn = qmul(qnorm(r0), qinv(twist)) if abs(r0[1]) > 0.7 else qinv(twist)
        if 'r' in b:
            q = qmul(turn, qnorm(b['r'][min(f, len(b['r']) - 1)]))
            d = qnorm(qmul(qinv(qnorm(r0)), qnorm(q)))
            if qangle(d, (0, 0, 0, 1)) > 1e-4:
                e['r'] = [round(v, 5) for v in d]
        if 't' in b and name == 'SKEL_ROOT':
            t = qrot(turn, b['t'][min(f, len(b['t']) - 1)])
            e['t'] = [round(t[i] - t0[i], 5) for i in range(3)]
        if e:
            out[name] = e
    return {'clip': clip, 'frame': f, 'frames': frames, 'bones': out}


def heel_guids(results, manifest):
    names = {}
    for line in (x for f in results for x in Path(f).read_text().splitlines()):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get('guid') and r.get('drawable'):
            names[r['guid']] = r['drawable']
    m = json.loads(Path(manifest).read_text())
    out = {'mid': set(), 'high': set()}
    for g in m.get('garments', []):
        if g.get('slot') != 'feet':
            continue
        d = names.get(g.get('drawable_guid', ''), '')
        h = re.search(r'_(mh|hh)_', d)
        if h:
            out['mid' if h.group(1) == 'mh' else 'high'].add(g['drawable_guid'])
    return {k: sorted(v) for k, v in out.items()}


HEAD = '''// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The new Wardrobe's standing poses (lane A, private to viewer.js), made by tools/gen_wardrobe_stances.py from the
// game's own idle clips (one still frame each): per bone, d is the rotation from the clip's rest pose (posed = rest x d,
// glTF x, y, z, w), t SKEL_ROOT's move from rest in metres. HEELS: the feet models (drawable GUIDs) with a mid or a
// high heel, which stand the character in the heels idle. Generated: do not edit by hand.
export const NAME = 'viewer-stances';
export const LANE = 'A';
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--clip', action='append', default=[], help='who:key=<clip.glb>[@frame]')
    ap.add_argument('--heels', action='append', required=True, help='garment results .jsonl (repeat)')
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--out', default=str(Path(__file__).resolve().parents[1] / 'ui/wardrobe/viewer-stances.js'))
    a = ap.parse_args()
    S = {}
    for c in a.clip:
        m = re.fullmatch(r'(lucia|jason):([a-z]+)=(.+?)(?:@(\d+))?', c)
        if not m:
            raise SystemExit(f'bad --clip {c}')
        who, key, path, fr = m.groups()
        st = stance(path, int(fr) if fr else None)
        S.setdefault(who, {})[key] = {'clip': st['clip'], 'frame': st['frame'], 'bones': st['bones']}
        print(f'{who}:{key} {st["clip"]} frame {st["frame"]} of {st["frames"]}, {len(st["bones"])} bones')
    H = heel_guids(a.heels, a.manifest)
    print('heels', {k: len(v) for k, v in H.items()})
    js = HEAD + 'export const STANCES = ' + json.dumps(S, separators=(',', ':')) + ';\n'
    js += 'export const HEELS = ' + json.dumps(H, separators=(',', ':')) + ';\n'
    Path(a.out).write_text(js)
    print('wrote', a.out, len(js), 'bytes')


if __name__ == '__main__':
    main()
