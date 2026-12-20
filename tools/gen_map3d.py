# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds the Leonida 3D map's own data (ui/map/map3d.json) and, when asked, its higher-detail tiles for the Save Garage
assets site. Do not edit the output. Everything here is worked out from the map data already in ui/map/ (written by
tools/gen_teleportmap.py) and, for the tiles and the interiors, from map data derived from the game's files by the
owner's tools; nothing is copied out of the game files as it is.

    python3 tools/gen_map3d.py [--interiors CATALOG] [--derived DIR --tiles-out DIR]

ui/map/map3d.json (always written; format sg-map3d/1):
  grid      the tile grid the 3D map uses: 1024 m squares (128 cells of the 8 m ground grid) on whole multiples of
            1024 m from the world's origin (the game model tiles' cells), cols x rows of them from x0 (west), y1 (north)
  levels    per category of places.json and places-vehicles.json, one character per place (in the file's order):
            's' street, 'a' above (a roof, an upper floor, a bridge or a deck), 'b' below (a tunnel, an underpass, a
            basement, under water), 'f' on a floor of an interior with several floors, '-' off the ground grid
  inside    per category, {place index: [interior index, floor]} for the places inside an interior (any interior)
  interiors [x0, y0, x1, y1, zMin, zMax, floors, groundFloor, kind, place] per interior: its box on the map (world
            metres), its height span, its storeys (FLOOR_M bands: the interiors export has room names but no room heights),
            the storey at street level, a kind code (KINDS, from the interior's own name, '' when unclear) and the index of
            the nearest of leonida.json's place names
  sources   the sha256 of each input, so a test can tell when this file is out of date

How a place gets its level (worked out here once, so the page never guesses):
  1. Inside an interior's box (x, y within it, z within its span, 1 m of slack) with FLOORS_MIN storeys or more: 'f',
     the floor being (z - zMin) // FLOOR_M.
  2. Else against the 8 m ground grid's street-level surface in its cell, the terrain (world.bin's 39 m heights) and
     the building boxes (world.bin):
       * BELOW_M or more under street level and ABOVE_TERRAIN_M under the terrain (off the terrain mesh: on the
         cell's lower walkable surface); or in a water cell, more than WET_M under the surface: 'b';
       * ABOVE_M or more over street level and ABOVE_TERRAIN_M over the terrain (a hillside is street level), on a
         building box, a road deck or a walkable upper surface near that height: 'a';
       * else 's'. A place at exactly z 0 on land has no real height in the data: 's'.

The Map and Night looks' buildings and roads are the game's own map shapes (ui/map/minimap.bin.gz, tools/gen_minimap.py).

The tiles (--derived and --tiles-out; for savegarage.dev/assets3d/map/m3d/, never bundled in the app):
  manifest.json  {format: 'sg-map3d-tiles/1', grid, lod0: {n, cell, path}, tiles: {'<col>_<row>': hash}, bytes}
  l0/<col>_<row>.<hash>.bin.gz, one per square with land or buildings (TILE below)
TILE (gzip of: 'SGMT', u16 version 1, u8 lod (0), u8 flags (0), u16 col, u16 row, i32 x0, i32 y1 (the square's
  west and north edges), u16 size (1024), u16 n (129), then:
  * the ground, n x n u16 (rows north to south, as two byte planes): code = round((z + 100) * 20), at the 8 m cell
    centres from x0 + 4, y1 - 4 (the last row and column are the next square's first): the lower height plane (the
    ground under buildings and bridges, the seabed);
  * the water surface, the same way (0 where there is none);
  * u32 building count m, then m i16 x and m i16 y of each centre (0.25 m east of x0 and south of y1), m i16 base
    (0.1 m), m u16 height (0.1 m), m u16 length and m u16 width (0.1 m) and m u8 heading (0..255 for 0..pi, the
    length's direction from east, anticlockwise): oriented boxes from the building footprints (derived/map/
    buildings.jsonl), each in the square its centre is in.
The page builds the same squares from the bundled data when the tiles aren't there (offline): ui/map3d/data.js
localTile().
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / 'ui' / 'map'
TILE = 1024                  # metres a tile (128 cells of 8 m)
CELLS = TILE // 8
FLOOR_M = 4.0                # a storey, without room heights
FLOORS_MIN = 2               # an interior with this many storeys gets a floor picker
BELOW_M = 2.5
ABOVE_M = 2.5
ABOVE_TERRAIN_M = 4.0
NEAR_SURFACE_M = 4.0         # a lower or upper walkable surface this close to the place's height is the one it is on
WET_M = 1.5
INTERIOR_MIN = (4.0, 4.0, 2.2)   # an interior box smaller than this (x, y, z metres) is a prop, not a room
NONE, WATER, ROAD_BIT = 0, 1, 0x8000
KINDS = (('apt', 'apt'), ('off', 'off'), ('bnk', 'bank'), ('bank', 'bank'), ('gym', 'gym'), ('htl', 'hotel'),
         ('hotel', 'hotel'), ('bar', 'bar'), ('clb', 'club'), ('club', 'club'), ('garage', 'garage'),
         ('police', 'police'), ('hosp', 'hospital'), ('bridge', 'bridge'), ('tunnel', 'tunnel'), ('metro', 'metro'),
         ('subway', 'metro'), ('mall', 'mall'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_ground(p=MAP / 'ground.bin.gz'):
    raw = gzip.decompress(Path(p).read_bytes())
    assert raw[:4] == b'SGGR'
    ver, cell, w, h, x_min, y_max = struct.unpack_from('<HHHHii', raw, 4)
    assert ver == 2 and cell == 8
    n = w * h

    def plane(k):
        a = np.frombuffer(raw, np.uint8, n, 20 + 2 * n * k).astype(np.uint16)
        b = np.frombuffer(raw, np.uint8, n, 20 + 2 * n * k + n).astype(np.uint16)
        return (a | (b << 8)).reshape(h, w)
    return {'cell': cell, 'w': w, 'h': h, 'x_min': x_min, 'y_max': y_max, 'street': plane(0), 'down': plane(1), 'up': plane(2)}


def read_world(p=MAP / 'world.bin.gz'):
    b = gzip.decompress(Path(p).read_bytes())
    assert b[:4] == b'SGWD' and struct.unpack_from('<H', b, 4)[0] == 2
    tw, th, x0, y0, step = struct.unpack_from('<HHfff', b, 6)
    o = 22
    tv = np.frombuffer(b, '<u2', tw * th, o).reshape(th, tw)
    o += 2 * tw * th

    def lines(o, dims):
        n = struct.unpack_from('<I', b, o + 8)[0]
        counts = struct.unpack_from('<%dH' % n, b, o + 12)
        return o + 12 + 2 * n + sum(counts) * 2 * dims
    o = lines(o, 2)
    nl = b[o]; o += 1
    for _ in range(nl):
        o = lines(o + 1, 3)
    o = lines(o, 2)
    bx, by, bn = struct.unpack_from('<iiI', b, o)
    o += 12
    cols = {}
    for name, dt, size in (('r', '<u2', 2), ('c', '<u2', 2), ('rows', 'u1', 1), ('cols', 'u1', 1), ('height', 'u1', 1), ('base', '<i2', 2)):
        cols[name] = np.frombuffer(b, dt, bn, o).astype(np.int32)
        o += size * bn
    assert o == len(b)
    return {'terrain': {'w': tw, 'h': th, 'x0': x0, 'y0': y0, 'step': step, 'v': tv},
            'buildings': dict(cols, x_min=bx, y_max=by, n=bn)}


def terrain_z(T, x, y):
    """The terrain height at x, y (bilinear; None off the mesh): ui/teleport-map.js terrainZ()."""
    fx, fy = (x - T['x0']) / T['step'], (T['y0'] - y) / T['step']
    c, r = math.floor(fx), math.floor(fy)
    if c < 0 or r < 0 or c >= T['w'] - 1 or r >= T['h'] - 1:
        return None
    v = T['v']

    def at(cc, rr):
        q = int(v[rr, cc])
        return (q & 0x7fff) / 20 - 100 if q else None
    a, b, d, e = at(c, r), at(c + 1, r), at(c, r + 1), at(c + 1, r + 1)
    ok = [q for q in (a, b, d, e) if q is not None]
    if not ok:
        return None
    if len(ok) < 4:
        return max(ok)
    u, t = fx - c, fy - r
    return (a * (1 - u) + b * u) * (1 - t) + (d * (1 - u) + e * u) * t


def building_tops(Wb, G):
    """Per ground-grid cell, the highest building box top there (NaN where there is none)."""
    top = np.full((G['h'], G['w']), np.nan, np.float32)
    dc = (G['x_min'] - Wb['x_min']) // 8          # the building grid's column of the ground grid's column 0
    dr = (Wb['y_max'] - G['y_max']) // 8
    for i in range(Wb['n']):
        r0, c0 = Wb['r'][i] - dr, Wb['c'][i] - dc
        r1, c1 = r0 + Wb['rows'][i], c0 + Wb['cols'][i]
        rr0, cc0, rr1, cc1 = max(0, r0), max(0, c0), min(G['h'], r1), min(G['w'], c1)
        if rr0 >= rr1 or cc0 >= cc1:
            continue
        z = max(0.0, Wb['base'][i] / 10) + Wb['height'][i] * 2
        sub = top[rr0:rr1, cc0:cc1]
        np.fmax(sub, z, out=sub)
    return top


def zcode(v):
    return (int(v) - 4000) / 10.0


def classify(x, y, z, G, T, tops):
    """A place's level (see How a place gets its level, step 2)."""
    c, r = int((x - G['x_min']) // 8), int((G['y_max'] - y) // 8)
    if not (0 <= c < G['w'] and 0 <= r < G['h']):
        return '-'
    s, d, u = int(G['street'][r, c]), int(G['down'][r, c]), int(G['up'][r, c])
    deck = bool(u & ROAD_BIT)
    u &= ~ROAD_BIT
    tz = terrain_z(T, x, y)
    top = tops[r, c]
    if s == WATER:
        surface = 0.0
        if z < surface - WET_M:
            return 'b'
        if u and abs(zcode(u) - z) <= NEAR_SURFACE_M and z > 1.5:
            return 'a'
        return 's'
    if s == NONE:
        ground = tz if tz is not None else 0.0
        if z == 0:
            return 's'
        if z < ground - ABOVE_TERRAIN_M:
            return 'b'
        if z > ground + ABOVE_TERRAIN_M and not np.isnan(top) and z <= top + NEAR_SURFACE_M:
            return 'a'
        return 's'
    street = zcode(s)
    if z == 0:
        return 's'
    dz = z - street
    if dz <= -BELOW_M:
        low = street - d / 10.0 if d else None
        if tz is not None:                         # under the terrain too (a hillside's lowest path is street level)
            return 'b' if z < tz - ABOVE_TERRAIN_M else 's'
        return 'b' if low is not None and z <= low + NEAR_SURFACE_M else 's'
    if dz >= ABOVE_M and (tz is None or z > tz + ABOVE_TERRAIN_M):
        high = street + u / 10.0 if u else None
        on_building = not np.isnan(top) and z <= top + NEAR_SURFACE_M
        on_high = high is not None and abs(high - z) <= NEAR_SURFACE_M
        if on_building or (deck and on_high) or on_high:
            return 'a'
    return 's'


def kind_of(name):
    parts = name.lower().replace('-', '_').split('_')
    for token, kind in KINDS:
        if any(p == token or p.startswith(token) and p[len(token):].rstrip('0123456789abcdefgh') == '' for p in parts):
            return kind
    return ''


def read_interiors(catalog, G, places):
    """The interiors with a world box (see map3d.json interiors), sorted west to east."""
    cat = json.loads(Path(catalog).read_text('utf-8'))
    out, seen = [], set()
    for x in cat:
        name = x.get('display_name') or x.get('shell_name') or ''
        if name.startswith('prop_'):
            continue
        for w in x.get('world_instances') or []:
            (ax, ay, az), (bx, by, bz) = w['bbox_world']
            if bx - ax < INTERIOR_MIN[0] or by - ay < INTERIOR_MIN[1] or bz - az < INTERIOR_MIN[2]:
                continue
            box = (round(ax, 1), round(ay, 1), round(bx, 1), round(by, 1), round(az, 1), round(bz, 1))
            if box in seen:
                continue
            seen.add(box)
            floors = max(1, int(round((bz - az) / FLOOR_M)))
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            c, r = int((cx - G['x_min']) // 8), int((G['y_max'] - cy) // 8)
            street = None
            if 0 <= c < G['w'] and 0 <= r < G['h'] and int(G['street'][r, c]) > WATER:
                street = zcode(G['street'][r, c])
            gf = 0 if street is None else min(floors - 1, max(0, int((street - az + 1.0) // FLOOR_M)))
            near = min(range(len(places)), key=lambda k: (places[k]['x'] - cx) ** 2 + (places[k]['y'] - cy) ** 2) if places else -1
            out.append(list(box) + [floors, gf, kind_of(name), near])
    out.sort(key=lambda b: (b[0], b[1], b[4]))
    return out


def interior_of(x, y, z, interiors):
    """(index, floor) of the smallest interior holding x, y, z, or None."""
    best, area = None, None
    for k, b in enumerate(interiors):
        if b[0] > x:
            break
        if x <= b[2] and b[1] <= y <= b[3] and b[4] - 1.0 <= z <= b[5] + 1.0:
            a = (b[2] - b[0]) * (b[3] - b[1])
            if area is None or a < area:
                best, area = k, a
    if best is None:
        return None
    b = interiors[best]
    return best, min(b[6] - 1, max(0, int((z - b[4]) // FLOOR_M)))


def levels(places_files, G, T, tops, interiors):
    lv, ins = {}, {}
    for f in places_files:
        D = json.loads(Path(f).read_text('utf-8'))
        for cat, P in D['pts'].items():
            p, s, inside = P['p'], [], {}
            for i in range(len(P['id'])):
                x, y, z = p[3 * i], p[3 * i + 1], p[3 * i + 2]
                hit = interior_of(x, y, z, interiors) if cat[:2] != 'v-' else None
                if hit:
                    inside[str(i)] = list(hit)
                if hit and interiors[hit[0]][6] >= FLOORS_MIN:
                    s.append('f')
                else:
                    s.append(classify(x, y, z, G, T, tops))
            lv[cat] = ''.join(s)
            if inside:
                ins[cat] = inside
    return lv, ins


# ------------------------------------------------------------------------------------------------------------ tiles
def planes(a):
    a = np.ascontiguousarray(a, np.uint16).ravel()
    return (a & 0xff).astype(np.uint8).tobytes() + (a >> 8).astype(np.uint8).tobytes()


def hcode(z):
    return np.clip(np.round((np.asarray(z, np.float64) + 100) * 20), 1, 65535).astype(np.uint16)


def pack_tile(col, row, x0, y1, ground, water, bld):
    """One TILE (see the docstring), not yet gzipped. ground, water: n x n float arrays (water NaN where none);
    bld: a list of (cx, cy, base, height, length, width, heading radians)."""
    n = ground.shape[0]
    head = b'SGMT' + struct.pack('<HBBHHiiHH', 1, 0, 0, col, row, x0, y1, TILE, n)
    wcode = np.where(np.isnan(water), 0, hcode(np.nan_to_num(water))).astype(np.uint16)
    out = [head, planes(hcode(ground)), planes(wcode), struct.pack('<I', len(bld))]
    if bld:
        a = np.array(bld, np.float64)
        out += [np.clip(np.round((a[:, 0] - x0) * 4), -32768, 32767).astype('<i2').tobytes(),
                np.clip(np.round((y1 - a[:, 1]) * 4), -32768, 32767).astype('<i2').tobytes(),
                np.clip(np.round(a[:, 2] * 10), -32768, 32767).astype('<i2').tobytes(),
                np.clip(np.round(a[:, 3] * 10), 0, 65535).astype('<u2').tobytes(),
                np.clip(np.round(a[:, 4] * 10), 0, 65535).astype('<u2').tobytes(),
                np.clip(np.round(a[:, 5] * 10), 0, 65535).astype('<u2').tobytes(),
                (np.round(np.mod(a[:, 6], math.pi) / math.pi * 256) % 256).astype('u1').tobytes()]
    return b''.join(out)


def unpack_tile(b):
    """The inverse of pack_tile (tests)."""
    assert b[:4] == b'SGMT'
    ver, lod, flags, col, row, x0, y1, size, n = struct.unpack_from('<HBBHHiiHH', b, 4)
    o = 24
    nn = n * n

    def plane():
        nonlocal o
        lo = np.frombuffer(b, np.uint8, nn, o).astype(np.uint16)
        hi = np.frombuffer(b, np.uint8, nn, o + nn).astype(np.uint16)
        o += 2 * nn
        return (lo | (hi << 8)).reshape(n, n)
    g, w = plane(), plane()
    m = struct.unpack_from('<I', b, o)[0]
    o += 4
    cols = []
    for dt, sz in (('<i2', 2), ('<i2', 2), ('<i2', 2), ('<u2', 2), ('<u2', 2), ('<u2', 2), ('u1', 1)):
        cols.append(np.frombuffer(b, dt, m, o).astype(np.float64))
        o += sz * m
    assert o == len(b)
    return {'ver': ver, 'col': col, 'row': row, 'x0': x0, 'y1': y1, 'size': size, 'n': n, 'ground': g, 'water': w,
            'buildings': cols}


def grid_of(G):
    """The tile grid: 1024 m squares on whole multiples of 1024 from the world's origin (the same squares as the game
    model tiles' cells), covering the ground grid."""
    x0 = (G['x_min'] // TILE) * TILE
    y1 = -((-G['y_max']) // TILE) * TILE
    x1, y0 = G['x_min'] + G['w'] * 8, G['y_max'] - G['h'] * 8
    return {'x0': x0, 'y1': y1, 'size': TILE, 'cols': -(-(x1 - x0) // TILE), 'rows': -(-(y1 - y0) // TILE)}


def tiles(derived, out, G):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    env = json.loads((derived / 'map' / 'envelope.json').read_text())
    lo = np.array(Image.open(derived / 'map' / 'envelope_min_8m.png')).astype(np.float64)
    ground = -302 + lo / 65535 * 706
    wpng = np.array(Image.open(derived / 'map' / 'water_8m.png')).astype(np.float64)
    water = np.where(wpng > 0, wpng / 100 - 100, np.nan)
    grid = grid_of(G)
    ec, er = int((grid['x0'] - env['x_min']) // 8), int((env['y_max'] - grid['y1']) // 8)
    blds = {}
    for line in open(derived / 'map' / 'buildings.jsonl', encoding='utf-8'):
        d = json.loads(line)
        p = np.array(d['poly'], np.float64)
        if len(p) != 4:
            continue
        cx, cy = p[:, 0].mean(), p[:, 1].mean()
        e1, e2 = p[1] - p[0], p[3] - p[0]
        L, Wd = float(np.hypot(*e1)), float(np.hypot(*e2))
        hgt = float(d['roof']) - float(d['base'])
        if L < 1 or Wd < 1 or hgt < 1:
            continue
        col, row = int((cx - grid['x0']) // TILE), int((grid['y1'] - cy) // TILE)
        blds.setdefault((col, row), []).append((cx, cy, float(d['base']), hgt, L, Wd, math.atan2(e1[1], e1[0])))
    n = CELLS + 1
    (out / 'l0').mkdir(parents=True, exist_ok=True)
    index, total = {}, 0
    for row in range(grid['rows']):
        for col in range(grid['cols']):
            r0, c0 = er + row * CELLS, ec + col * CELLS
            gsub = np.full((n, n), -20.0)
            wsub = np.full((n, n), np.nan)
            rr0, cc0 = max(0, r0), max(0, c0)
            rr1, cc1 = min(ground.shape[0], r0 + n), min(ground.shape[1], c0 + n)
            if rr0 < rr1 and cc0 < cc1:
                gsub[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = ground[rr0:rr1, cc0:cc1]
                wsub[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = water[rr0:rr1, cc0:cc1]
            b = blds.get((col, row), [])
            land = np.isnan(wsub) | (gsub > wsub + 0.5)
            if not b and not land.any():
                continue                                   # open water: the page's coarse squares do
            x0, y1 = grid['x0'] + col * TILE, grid['y1'] - row * TILE
            raw = gzip.compress(pack_tile(col, row, x0, y1, gsub, wsub, b), 9, mtime=0)
            h = hashlib.sha256(raw).hexdigest()[:10]
            (out / 'l0' / ('%d_%d.%s.bin.gz' % (col, row, h))).write_bytes(raw)
            index['%d_%d' % (col, row)] = h
            total += len(raw)
    man = {'format': 'sg-map3d-tiles/1', 'note': 'Generated by tools/gen_map3d.py from map data derived from the game files. Do not edit.',
           'grid': grid, 'lod0': {'n': n, 'cell': 8, 'path': 'l0/{c}_{r}.{h}.bin.gz'}, 'tiles': index, 'bytes': total}
    (out / 'manifest.json').write_text(json.dumps(man, separators=(',', ':')), 'utf-8')
    return man


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--interiors', help='the interiors export catalog.json (default: keep the interiors already in map3d.json)')
    ap.add_argument('--derived', default=os.environ.get('SG_GAMEFILES_DERIVED'), help='the derived map data (for the tiles)')
    ap.add_argument('--tiles-out', help='write the higher-detail tiles here (needs --derived)')
    ap.add_argument('--out', default=str(MAP / 'map3d.json'))
    a = ap.parse_args()
    G, W = read_ground(), read_world()
    meta = json.loads((MAP / 'leonida.json').read_text('utf-8'))
    old = Path(a.out)
    if a.interiors:
        interiors = read_interiors(a.interiors, G, meta['places'])
    elif old.is_file():
        interiors = json.loads(old.read_text('utf-8'))['interiors']
    else:
        sys.exit('no interiors: pass --interiors <catalog.json>')
    tops = building_tops(W['buildings'], G)
    files = [MAP / 'places.json', MAP / 'places-vehicles.json']
    lv, ins = levels(files, G, W['terrain'], tops, interiors)
    counts = {}
    for s in lv.values():
        for ch in s:
            counts[ch] = counts.get(ch, 0) + 1
    out = {'format': 'sg-map3d/1',
           'note': 'Generated by tools/gen_map3d.py from ui/map (and the interiors export). Do not edit.',
           'grid': grid_of(G), 'floorM': FLOOR_M, 'floorsMin': FLOORS_MIN,
           'sources': {f: sha(MAP / f) for f in ('ground.bin.gz', 'world.bin.gz', 'places.json', 'places-vehicles.json', 'leonida.json')},
           'counts': dict(sorted(counts.items())), 'levels': lv, 'inside': ins, 'interiors': interiors}
    Path(a.out).write_text(json.dumps(out, separators=(',', ':'), ensure_ascii=False), 'utf-8')
    print('map3d.json: %d bytes, %d interiors, levels %s' % (Path(a.out).stat().st_size, len(interiors), out['counts']))
    if a.tiles_out:
        if not a.derived:
            sys.exit('--tiles-out needs --derived')
        man = tiles(Path(a.derived), Path(a.tiles_out), G)
        print('tiles: %d, %d bytes' % (len(man['tiles']), man['bytes']))


if __name__ == '__main__':
    main()
