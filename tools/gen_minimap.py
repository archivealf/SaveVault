# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds ui/map/minimap.bin.gz, the Map and Night looks' picture of Leonida: the game's own pause-map shapes (land by
kind, the shallow sea, rivers and canals, runways, every road at its real width by class, rail, and every building's
outline with its roof height). Do not edit the output.

    python3 tools/gen_minimap.py [--derived DIR]

--derived (or SG_GAMEFILES_DERIVED) holds, from the owner's game-file tools (never committed here):
  map/minimap.json.gz  {"format": "sg-minimap-src/1", "tiles": {key: {"box": [x0, y0, x1, y1], "areas": {kind: [polygon]},
                       "buildings": [[polygon, roof z, base z]]}}}: the game's map tiles (levels.rpf
                       levels/americas/map/minimap.rpf, 504 squares of 1024 m, each a dictionary of the map's layers as
                       meshes in world metres) flattened to outlines (the union of each layer's triangles, simplified to
                       0.25 m); a polygon is [ring, hole, ...], a ring [x, y, x, y, ...] in world metres (x east, y north)
                       by the owner's scripts/build_minimap.py. Buildings are the faces that look up, a block per building
                       and a polygon per roof height (so a stepped tower keeps its steps).

The game draws its own map from these, so they line up with each other (no building on a road, every road at its own
width) and with the world (a save's positions, the satellite picture) exactly.

MINIMAP (gzip of: 'SGMM', u16 version 1, u32 square count, then per square: i16 col, i16 row (its west and south edges
over 1024 m, x0 = col * 1024, y0 = row * 1024), u16 layer count, then per layer: u8 kind (KINDS), u32 polygon count, then
per polygon: u8 ring count, per ring u16 point count and the points as i16 dx, dy in 0.25 m steps (the first from the
square's south-west corner, the others from the point before); for the building kind each polygon then has u16 its
height over its base (0.1 m) and i16 its base z (0.1 m)).
"""
import argparse
import gzip
import json
import os
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'ui' / 'map' / 'minimap.bin.gz'
# kind codes in the order the page draws them (the page keeps the same table: ui/map3d/data.js MM_KIND)
KINDS = {'shallow1': 1, 'shallow2': 2, 'water': 3, 'rural': 4, 'farm': 5, 'wetland': 6, 'town': 7, 'sand': 8, 'park': 9,
         'river': 10, 'runway': 11, 'minor': 20, 'street': 21, 'main': 22, 'motorway': 23, 'rail': 24, 'building': 30}
Q = 4          # points a metre (0.25 m)
MIN_RING_PTS = 3


def ring_bytes(ring, ox, oy):
    pts = []
    px, py = ox * Q, oy * Q
    for k in range(0, len(ring), 2):
        qx, qy = round(ring[k] * Q), round(ring[k + 1] * Q)
        if pts and qx == px and qy == py:
            continue
        pts.append((qx - px, qy - py))
        px, py = qx, qy
    if len(pts) < MIN_RING_PTS:
        return None
    for dx, dy in pts:
        if not (-32768 <= dx <= 32767 and -32768 <= dy <= 32767):
            raise ValueError('ring step too long')
    return struct.pack('<H', len(pts)) + b''.join(struct.pack('<hh', dx, dy) for dx, dy in pts)


def poly_bytes(rings, ox, oy):
    rs = [r for r in (ring_bytes(r, ox, oy) for r in rings[:255]) if r]
    if not rs:
        return None
    return struct.pack('<B', len(rs)) + b''.join(rs)


def build(src):
    tiles = src['tiles']
    out = [b'SGMM', struct.pack('<HI', 1, len(tiles))]
    stats = {}
    for key in sorted(tiles):
        t = tiles[key]
        x0, y0 = int(t['box'][0]), int(t['box'][1])
        col, row = x0 // 1024, y0 // 1024
        layers = []
        for kind, polys in sorted(t['areas'].items(), key=lambda kv: KINDS.get(kv[0], 99)):
            if kind not in KINDS:
                continue
            body = [b for b in (poly_bytes(p, x0, y0) for p in polys) if b]
            if body:
                layers.append(struct.pack('<BI', KINDS[kind], len(body)) + b''.join(body))
                stats[kind] = stats.get(kind, 0) + len(body)
        body = []
        for rings, roof, base in t['buildings']:
            b = poly_bytes(rings, x0, y0)
            if not b:
                continue
            h = max(0, min(65535, round((roof - base) * 10)))
            body.append(b + struct.pack('<Hh', h, max(-32768, min(32767, round(base * 10)))))
        if body:
            layers.append(struct.pack('<BI', KINDS['building'], len(body)) + b''.join(body))
            stats['building'] = stats.get('building', 0) + len(body)
        out.append(struct.pack('<hhH', col, row, len(layers)) + b''.join(layers))
    return b''.join(out), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--derived', default=os.environ.get('SG_GAMEFILES_DERIVED', '/home/helm/sandbox/gamefiles/derived'))
    a = ap.parse_args()
    src = json.load(gzip.open(Path(a.derived) / 'map' / 'minimap.json.gz', 'rt'))
    if src.get('format') != 'sg-minimap-src/1':
        raise SystemExit('minimap.json.gz: not sg-minimap-src/1')
    raw, stats = build(src)
    OUT.write_bytes(gzip.compress(raw, 9, mtime=0))
    print('minimap.bin.gz: %d bytes (%d raw), %s' % (OUT.stat().st_size, len(raw), json.dumps(stats)))


if __name__ == '__main__':
    main()
