# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds the Teleport tab's map data (ui/map/) from map data derived from the game's files. Do not edit the output.

    python3 tools/gen_teleportmap.py [--derived DIR] [--out DIR]

--derived (or SG_GAMEFILES_DERIVED) is a folder holding, from the owner's game-file tools (never committed here):
  heights/nav_lowest_8m.png, heights/nav_highest_8m.png, heights/heights.json
      the lowest and the highest walkable navmesh surface in each 8 m cell, 16-bit grey, row 0 north,
      z = (v - 4000) / 10, v = 0 where there is no navmesh; x_min -13312, y_max 11264 (world metres: x east, y north,
      z up, the same as a save's positions). Water surfaces are walkable navmesh too, at about z 0.
  map/terrain_40m.glb   the world height map as a 39 m height-field mesh (glTF: x = world x, y = height, z = -world y),
                        the open sea's triangles left out: its vertices (the grid), with the heights taken from the
                        lower height plane below
  map/shaded_2048.png   a shaded relief, 2048 x 2048 px over x -13000..7000, y -9000..11000, water painted (38, 70, 110)
  map/coastline.geojson the land / water edge, world metres
  map/roads_global.geojson the game's road graph, one link per feature, 'c' its road class
  map/roads_z.geojson   the same links with their nodes' heights ([x, y, z]) and lanes ('l')
  map/envelope_max_8m.png, map/envelope_min_8m.png, map/envelope.json
                        the game's dual-plane height map: the top surface (roofs, tree tops, bridges, the water) and the
                        bottom one (the ground, the seabed), 16-bit, z = -302 + v / 65535 * 706, 8 m, the navmesh grid's origin
  map/water_8m.png      per 8 m cell the surface height of the game's water there, v = round((z + 100) * 100) (0: none)
  map/regions.json      the game's map regions: the counties and the cities, towns and rural areas, each a name and an
                        outline
  map/buildings_roof_8m.png, map/buildings.json
                        the game's real static buildings as an 8 m roof-height grid (16-bit, 0 where there is no
                        building; buildings.json has the grid origin/size and the z encoding). The owner's
                        build_buildings.py rasterises the game's world-space occlusion geometry into it (SixNG
                        `occluders`: the authored box occluders with their orientation, and the occlude-model silhouette
                        MESHES rasterised triangle by triangle, not their bounding boxes, so a building keeps its real
                        shape). The 3D and Game-map buildings come from this, not the old roof-minus-ground height-map
                        guess; the generator cuts the road grid back out so streets stay open.

It writes (only numbers and pictures made here; nothing is copied out of the game files as it is):
  ui/map/ground.bin.gz  the 8 m ground grid both the page and engine/teleport.py read (see GROUND below)
  ui/map/world.bin.gz   the terrain heights, the coastline, the roads, the county borders and the buildings for the 3D map
                        (see WORLD below)
  ui/map/land.webp      the map's picture, seen from above, 8 m a pixel (see LAND below): the 3D map's ground and water,
                        and the 2D map shown when WebGL is unavailable
  ui/map/gamemap.bin.gz the "Game map" views' shapes, in the style of the game's pause-menu map (see GAMEMAP below)
  ui/map/leonida.json   the boxes, the areas, the place names and where to write them, and the file sizes

GROUND (gzip of: 'SGGR', u16 version 2, u16 cell metres (8), u16 width, u16 height, i32 x_min, i32 y_max, then three
width x height u16 arrays, each as two byte planes (all low bytes, then all high bytes); rows north to south):
  * STREET: 0 where no walkable navmesh, 1 for water, else the street-level surface's code (see streets());
  * DOWN: how far the cell's lowest walkable surface is under STREET, in 0.1 m (0: street level is the lowest);
  * UP: on land, how far the highest walkable surface is above STREET in 0.1 m, when that is UPPER_MIN or more (else
    0); on water, the code of a pier, a deck or a bridge over it (0 if none). Bit 15 (ROAD_BIT) is set when there is
    such a surface and a motorway or a main road runs through the cell: the upper surface is then probably that road
    on a bridge or an overpass (the owner's PS5 test, 5 Dec 2026: a marker on an elevated highway at x -1048,
    y -552, 29.4 m, loaded Jason in at the car park under it).
  A code v >= 2 is z = (v - 4000) / 10 metres. Water: a cell whose centre is water on the relief (the water mask) and
  whose lowest surface is at about sea level (z <= WATER_Z); its highest surface is kept only when it is
  HIGH_ABOVE_WATER m above that and above WATER_Z itself. engine/teleport.py puts the player LIFT (1.5 m) above the
  surface chosen: a save's z is the player's root, about 1 m above the floor, and a short drop is safer than a spawn in
  the ground.

WORLD (gzip of: 'SGWD', u16 version 2, then):
  * terrain: u16 width, u16 height, f32 x0, f32 y0 (north-west vertex), f32 step, then width x height u16: 0 where the
    mesh has no vertex (open sea), else bit 15 set when the vertex is water, and bits 0..14 = round((z + 100) * 20);
  * the coastline, a set of lines: i32 ox, oy, u32 line count, u16 points per line, then per point i16 dx, dy in
    metres from the previous point (the first from ox, oy);
  * u8 road layer count, then per layer u8 its kind (ROAD_LAYERS: 0 motorways, 1 main roads, 2 streets, 3 service
    roads and lanes, 4 railways, 5 tracks) and its lines as above but with a third i16 per point: the road's height
    in 0.1 m (absolute, not a difference), from the road graph's nodes, so a bridge is drawn at its deck;
  * the county borders, a set of lines (2D, as the coastline);
  * the buildings: i32 x_min, y_max of their 8 m grid (LAND's), u32 count n, then n u16 rows, n u16 columns, n u8 heights
    in cells, n u8 widths in cells, n u8 heights in 2 m and n i16 ground heights in 0.1 m: boxes made of the cells that
    the game's real building footprints cover (map/buildings_roof_8m.png), BUILDING_MIN m or more tall, off the roads. The
    cell's height is the building's real roof above the ground there, so a box has the building's true shape and height
    (the file format is unchanged: a building is still a few equal-height grid boxes, now from real geometry).
LAND: from the two height planes, the water and the road graph, per 8 m cell: water coloured by its depth (shallow
turquoise to deep blue; lakes, rivers and canals greener), sand along the sea, grass, wetland and dry ground by
height, tree tops (a rough top surface), roofs (a flat one) and paved ground where the streets are dense, then
shaded by the top surface (so buildings and slopes show), the roads drawn in thinly (ROAD_PAINT), and lossy WebP. Nothing in it is a game picture.
GAMEMAP: from the same cells as LAND: the water's depth (smoothed) in bands, the land, sand, the countryside's woods,
the town's parks and the building blocks (the game's real building footprints off the roads) at six heights, contoured
into shapes (marching squares) and simplified. See gamemap().
The areas are teleportdata's rough area names, each placed at the median of the ground cells area_of() gives it. The
places are the game's own map regions (regions.json), each written at its outline's pole of inaccessibility.
"""
import argparse
import gzip
import io
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WATER_Z = 1.5               # a water cell whose lowest surface is at most this high is the water itself
HIGH_ABOVE_WATER = 2.0      # a water cell's highest surface this far above its lowest is a pier, a deck or a bridge
MARGIN = 256                # metres of the grid kept around the land
MULTI_M = 3.0               # a cell whose walkable surfaces span more than this has several levels
NEAR_CELLS = 3              # the neighbourhood for street level: 7 x 7 cells of 8 m
STREET_M = 2.0              # a surface this close to the neighbourhood's typical ground is street level
UPPER_MIN = 2.0             # a highest surface less than this above street level isn't an upper floor (stored as none)
ROAD_BIT = 0x8000           # set in UP where a motorway or a main road runs through the cell (road_cells)
DECK_CLASSES = ('Expressway', 'Highway', 'A')
WATER_RGB = (38, 70, 110)   # the relief's water colour
SHADED_BOX = (-13000.0, 7000.0, -9000.0, 11000.0)
ROAD_LAYERS = (                             # (kind, the road graph's classes, Douglas-Peucker tolerance in metres)
    (0, ('Expressway', 'Highway'), 6.0), (1, ('A',), 5.0), (2, ('B', 'C'), 4.0),
    (3, ('Service', 'Alleyway', 'Private', 'Restricted'), 4.0), (4, ('TrainTrack',), 6.0), (5, ('Offroad',), 6.0))
COAST_TOL, BORDER_TOL = 6.0, 30.0          # Douglas-Peucker tolerances, metres
LAND_MARGIN = 1500         # metres of the height planes kept around the ground grid's box for LAND (the shallows show)
BUILDING_MIN = 3.5         # a flat top surface this far above the ground is a roof


def load_png(p):
    return np.array(Image.open(p)).astype(np.int32)


def water_mask(shaded, xs, ys):
    """True where the relief shows water at world x (columns) and y (rows); outside the picture counts as water."""
    x0, x1, y0, y1 = SHADED_BOX
    n = shaded.shape[0]
    mpp = (x1 - x0) / n
    wet = (shaded[..., 0] == WATER_RGB[0]) & (shaded[..., 1] == WATER_RGB[1]) & (shaded[..., 2] == WATER_RGB[2])
    pc = np.floor((xs - x0) / mpp).astype(int)
    pr = np.floor((y1 - ys) / mpp).astype(int)
    okc, okr = (pc >= 0) & (pc < n), (pr >= 0) & (pr < n)
    sub = wet[np.clip(pr, 0, n - 1)][:, np.clip(pc, 0, n - 1)]
    return np.where(okr[:, None] & okc[None, :], sub, True)


def planes(a):
    """u16 values as two byte planes (every low byte, then every high byte): they compress better than interleaved."""
    a = np.ascontiguousarray(a, np.uint16).ravel()
    return (a & 0xff).astype(np.uint8).tobytes() + (a >> 8).astype(np.uint8).tobytes()


def ground(derived, shaded):
    meta = json.load(open(derived / 'heights' / 'heights.json'))
    g8 = meta['grid_8m']
    assert g8['cell_m'] == 8
    lo = load_png(derived / 'heights' / 'nav_lowest_8m.png')
    hi = load_png(derived / 'heights' / 'nav_highest_8m.png')
    H, W = lo.shape
    assert (W, H) == (g8['width'], g8['height'])
    xs = g8['x_min'] + (np.arange(W) + 0.5) * 8
    ys = g8['y_max'] - (np.arange(H) + 0.5) * 8
    mask = water_mask(shaded, xs, ys)
    z = (lo - 4000) / 10.0
    water = (lo > 0) & mask & (z <= WATER_Z)
    land = (lo > 0) & ~water
    low = np.where(land, lo, 0)
    high = np.where(land, hi, np.where(water & (hi - lo >= HIGH_ABOVE_WATER * 10) & ((hi - 4000) / 10.0 > WATER_Z), hi, 0))
    # crop to the land (walkable ground that isn't water) and a margin, on the 16 m lines the earlier grid used
    r, c = np.nonzero(land)
    m = MARGIN // 8
    r0, r1 = max(0, (r.min() - m) // 2 * 2), min(H, r.max() + 1 + m)
    c0, c1 = max(0, (c.min() - m) // 2 * 2), min(W, c.max() + 1 + m)
    low, high, water, land = (a[r0:r1, c0:c1] for a in (low, high, water, land))
    street = streets(low, high, land)
    code = np.where(land, street, np.where(water, 1, 0))
    down = np.where(land, street - low, 0)
    up = np.where(land, np.where((high > 0) & (high - street >= UPPER_MIN * 10), high - street, 0), high)
    assert down.min() >= 0 and up.min() >= 0 and code.max() < 65536 and up.max() < ROAD_BIT
    x_min, y_max = int(g8['x_min'] + c0 * 8), int(g8['y_max'] - r0 * 8)
    roads_here = road_cells(derived, x_min, y_max, *code.shape)
    up = np.where((up > 0) & roads_here, up | ROAD_BIT, up)
    h, w = code.shape
    head = b'SGGR' + struct.pack('<HHHHii', 2, 8, w, h, x_min, y_max)
    body = head + planes(code) + planes(down) + planes(up)
    info = {'cell': 8, 'width': w, 'height': h, 'xMin': x_min, 'yMax': y_max, 'xMax': x_min + w * 8, 'yMin': y_max - h * 8,
            'ground': int(land.sum()), 'water': int((code == 1).sum()), 'streetNotLowest': int((land & (down > 0)).sum()),
            'upper': int((land & (up > 0)).sum()), 'piers': int(((code == 1) & (up > 0)).sum()),
            'upperOnRoad': int(((up & ROAD_BIT) > 0).sum())}
    return body, info, code


def road_cells(derived, x_min, y_max, h, w):
    """Cells a motorway or a main road (DECK_CLASSES) runs through, within one cell: where a cell's upper surface is
    most likely that road on a bridge or an overpass, not a roof. The road graph has no heights here, so a road at
    ground level marks its cells too; that only matters where the cell also has a surface well above street level."""
    g = json.load(open(derived / 'map' / 'roads_global.geojson'))
    mark = np.zeros((h, w), bool)
    for f in g['features']:
        if f['properties'].get('c') not in DECK_CLASSES:
            continue
        (ax, ay), (bx, by) = f['geometry']['coordinates'][:2]
        n = max(1, int(np.hypot(bx - ax, by - ay) / 2))
        t = np.linspace(0, 1, n + 1)
        c = np.floor((ax + (bx - ax) * t - x_min) / 8).astype(int)
        r = np.floor((y_max - (ay + (by - ay) * t)) / 8).astype(int)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                ok = (r + dr >= 0) & (r + dr < h) & (c + dc >= 0) & (c + dc < w)
                mark[r[ok] + dr, c[ok] + dc] = True
    return mark


def streets(low, high, land):
    """Each cell's street-level surface (a code like low's). A cell whose surfaces span MULTI_M or less is one level:
    its lowest. In a cell with several levels the lowest may be a canal path, an underpass or a basement, so the
    neighbourhood's typical ground decides: the median lowest surface of the cells within NEAR_CELLS (t). The cell's
    lowest stays when it is within STREET_M of t; else its highest when that is within STREET_M of t (a sunken cell
    whose top is the street); else t itself, kept between the two (a level the cell's extremes don't show)."""
    out = low.copy()
    rr, cc = np.nonzero(land & (high - low > MULTI_M * 10))
    R = NEAR_CELLS
    Zf = np.where(land, low, 0).astype(np.float32)
    Zf[~land] = np.nan
    P = np.pad(Zf, R, constant_values=np.nan)
    t = np.empty(len(rr), np.float32)
    with np.errstate(all='ignore'):
        for k in range(0, len(rr), 100000):
            r, c = rr[k:k + 100000], cc[k:k + 100000]
            t[k:k + 100000] = np.nanmedian(np.stack([P[r + dr, c + dc] for dr in range(2 * R + 1) for dc in range(2 * R + 1)], 1), 1)
    t = np.round(t)
    lo, hi = low[rr, cc].astype(np.float32), high[rr, cc].astype(np.float32)
    s = STREET_M * 10
    out[rr, cc] = np.where(lo >= t - s, lo, np.where(hi <= t + s, hi, np.clip(t, lo, hi))).astype(np.int32)
    return out


def read_glb(p):
    b = p.read_bytes()
    n = struct.unpack('<I', b[12:16])[0]
    g = json.loads(b[20:20 + n])
    binoff = 20 + n + 8
    acc, bv = g['accessors'][0], g['bufferViews'][g['accessors'][0]['bufferView']]
    pos = np.frombuffer(b, '<f4', acc['count'] * 3, binoff + bv.get('byteOffset', 0)).reshape(-1, 3)
    return pos


def terrain(derived, shaded):
    pos = read_glb(derived / 'map' / 'terrain_40m.glb')
    wx, wz, wy = pos[:, 0].astype(np.float64), pos[:, 1].astype(np.float64), -pos[:, 2].astype(np.float64)
    ux, uy = np.unique(np.round(wx, 3)), np.unique(np.round(wy, 3))
    step = float(np.median(np.diff(ux)))
    x0, y1 = ux.min(), uy.max()
    step = (ux.max() - x0) / round((ux.max() - x0) / step)          # the exact spacing (the floats are 32-bit)
    col = np.round((wx - x0) / step).astype(int)
    row = np.round((y1 - wy) / step).astype(int)
    assert np.allclose(x0 + col * step, wx, atol=0.05) and np.allclose(y1 - row * step, wy, atol=0.05)
    w, h = col.max() + 1, row.max() + 1
    grid = np.zeros((h, w), np.int32)
    # the heights: the ground under each vertex (the lower height plane's median over 40 m), not the world height map's
    # top surface, which has the roofs in it (towers would stand up as spikes of terrain)
    meta, _, low, _ = envelope(derived)
    lc = np.floor((wx - meta['x_min']) / 8).astype(int); lr = np.floor((meta['y_max'] - wy) / 8).astype(int)
    win = np.stack([low[np.clip(lr + dr, 0, low.shape[0] - 1), np.clip(lc + dc, 0, low.shape[1] - 1)]
                    for dr in range(-2, 3) for dc in range(-2, 3)], 1)
    wz = np.median(win, 1)
    q = np.clip(np.round((wz + 100) * 20), 1, 0x7fff).astype(np.int32)
    wet = water_mask(shaded, x0 + np.arange(w) * step, y1 - np.arange(h) * step)[row, col]
    grid[row, col] = q | np.where(wet, 0x8000, 0)
    head = struct.pack('<HHfff', w, h, x0, y1, step)
    info = {'width': int(w), 'height': int(h), 'x0': round(float(x0), 3), 'y0': round(float(y1), 3), 'step': round(step, 4),
            'vertices': int(len(pos))}
    return head + grid.astype('<u2').tobytes(), info


def simplify(pts, tol):
    """Douglas-Peucker, iterative."""
    if len(pts) < 3:
        return pts
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = pts[i], pts[j]
        ab = b - a
        n = np.hypot(*ab)
        seg = pts[i + 1:j]
        d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / n if n > 1e-9 else np.hypot(*(seg - a).T)
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return pts[keep]


def chains(segs):
    """Two-point segments joined into polylines through the points where exactly two meet."""
    adj = {}
    for a, b in segs:
        if a == b:
            continue
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    seen, out = set(), []

    def walk(a, b):
        line = [a, b]
        seen.add((min(a, b), max(a, b)))
        while len(adj[b]) == 2:
            nxt = next(iter(adj[b] - {a})) if len(adj[b] - {a}) == 1 else None
            if nxt is None or (min(b, nxt), max(b, nxt)) in seen:
                break
            seen.add((min(b, nxt), max(b, nxt)))
            a, b = b, nxt
            line.append(b)
        return line
    for a in sorted(adj):
        if len(adj[a]) != 2:
            for b in sorted(adj[a]):
                if (min(a, b), max(a, b)) not in seen:
                    out.append(walk(a, b))
    for a in sorted(adj):                               # loops with no end
        for b in sorted(adj[a]):
            if (min(a, b), max(a, b)) not in seen:
                out.append(walk(a, b))
    return out


def pack_lines(lines, ox, oy):
    lines = [l for l in lines if len(l) >= 2]
    out = io.BytesIO()
    out.write(struct.pack('<iiI', ox, oy, len(lines)))
    out.write(np.array([len(l) for l in lines], '<u2').tobytes())
    pts = 0
    for l in lines:
        p = np.round(np.asarray(l, np.float64)).astype(np.int64)
        d = np.diff(np.vstack([[ox, oy], p]), axis=0)
        # a jump too long for i16 is split by repeating a point: not needed for this map (checked)
        assert np.abs(d).max() < 32767
        out.write(d.astype('<i2').tobytes())
        pts += len(l)
    return out.getvalue(), len(lines), pts


def coast(derived, ox, oy):
    g = json.load(open(derived / 'map' / 'coastline.geojson'))
    lines = [simplify(np.asarray(f['geometry']['coordinates'], np.float64), COAST_TOL) for f in g['features']]
    return pack_lines(lines, ox, oy)


def roads(derived, ox, oy, classes):
    g = json.load(open(derived / 'map' / 'roads_global.geojson'))
    segs = []
    for f in g['features']:
        if f['properties'].get('c') in classes:
            (ax, ay), (bx, by) = f['geometry']['coordinates'][:2]
            segs.append(((int(ax), int(ay)), (int(bx), int(by))))
    lines = [simplify(np.asarray(l, np.float64), ROAD_TOL) for l in chains(segs)]
    return pack_lines(lines, ox, oy)


# ------------------------------------------------------------------------------------------------ LAND, buildings
def box_mean(a, k):
    """Mean over a k x k window (k odd), edges padded by repetition."""
    r = k // 2
    p = np.pad(a.astype(np.float64), r, mode='edge')
    c = np.cumsum(np.cumsum(p, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def blur(a, k, n=3):
    """A smooth blur: n box means (close to a Gaussian)."""
    for _ in range(n):
        a = box_mean(a, k)
    return a


def grow(m, n):
    """The cells within n cells (a square) of a True one."""
    return box_mean(m, 2 * n + 1) > 1e-9


def near(m, n):
    """Distance in cells (a square ring) from each cell to the nearest True one, up to n (n + 1 beyond)."""
    d = np.full(m.shape, n + 1, np.int32)
    for k in range(n, -1, -1):
        d[grow(m, k)] = k
    return d


def envelope(derived):
    """The two height planes, the water and the roads on LAND's grid: the height planes' 8 m grid, cut to the ground
    grid's box and LAND_MARGIN."""
    meta = json.load(open(derived / 'map' / 'envelope.json'))
    assert meta['cell_m'] == 8
    top = load_png(derived / 'map' / 'envelope_max_8m.png') * 706 / 65535 - 302
    low = load_png(derived / 'map' / 'envelope_min_8m.png') * 706 / 65535 - 302
    wq = load_png(derived / 'map' / 'water_8m.png')
    return meta, top, low, wq


def land_grid(meta, gbox):
    """(r0, r1, c0, c1) of the height planes' grid kept for LAND, and its x_min, y_max."""
    x0, y1 = meta['x_min'], meta['y_max']
    c0 = max(0, int((gbox['xMin'] - LAND_MARGIN - x0) // 8)); c1 = min(meta['width'], int((gbox['xMax'] + LAND_MARGIN - x0) // 8))
    r0 = max(0, int((y1 - gbox['yMax'] - LAND_MARGIN) // 8)); r1 = min(meta['height'], int((y1 - gbox['yMin'] + LAND_MARGIN) // 8))
    return (r0, r1, c0, c1), int(x0 + c0 * 8), int(y1 - r0 * 8)


def road_raster(derived, x_min, y_max, h, w, skip=('Offroad', 'TrainTrack', 'BikeLane', None)):
    g = json.load(open(derived / 'map' / 'roads_z.geojson'))
    m = np.zeros((h, w), bool)
    for f in g['features']:
        if f['properties'].get('c') in skip:
            continue
        (ax, ay, _), (bx, by, _) = f['geometry']['coordinates'][:2]
        n = max(1, int(np.hypot(bx - ax, by - ay) / 4))
        t = np.linspace(0, 1, n + 1)
        c = np.floor((ax + (bx - ax) * t - x_min) / 8).astype(int)
        r = np.floor((y_max - (ay + (by - ay) * t)) / 8).astype(int)
        ok = (c >= 0) & (c < w) & (r >= 0) & (r < h)
        m[r[ok], c[ok]] = True
    return m


ROAD_HALF_M = {                             # half a road's carriageway width (metres), to keep streets open
    'Expressway': 16.0, 'Highway': 16.0, 'A': 10.0, 'B': 7.0, 'C': 6.0,
    'Service': 4.5, 'Alleyway': 4.0, 'Private': 4.0, 'Restricted': 4.0, 'TrainTrack': 5.0}


def road_clear_mask(derived, x_min, y_max, H, W):
    """Cells within half a road's width of a road centreline, so a street stays open even where building geometry
    overhangs it. Roads are grouped by their clearance in whole cells, each group rasterised and then grown."""
    from collections import defaultdict
    g = json.load(open(derived / 'map' / 'roads_z.geojson'))
    groups = defaultdict(list)
    for f in g['features']:
        half = ROAD_HALF_M.get(f['properties'].get('c'))
        if not half:
            continue
        groups[max(1, int(round(half / 8)))].append(f['geometry']['coordinates'][:2])
    clear = np.zeros((H, W), bool)
    for rad, segs in groups.items():
        cm = np.zeros((H, W), bool)
        for a, b in segs:
            ax, ay, bx, by = a[0], a[1], b[0], b[1]
            n = max(1, int(np.hypot(bx - ax, by - ay) / 4))
            t = np.linspace(0, 1, n + 1)
            c = np.floor((ax + (bx - ax) * t - x_min) / 8).astype(int)
            r = np.floor((y_max - (ay + (by - ay) * t)) / 8).astype(int)
            ok = (c >= 0) & (c < W) & (r >= 0) & (r < H)
            cm[r[ok], c[ok]] = True
        clear |= grow(cm, rad)
    return clear


def buildings_raster(derived, x_min, y_max, H, W, low):
    """The real buildings for the 3D and Game-map views: the owner's build_buildings.py rasterises the game's own
    world-space occlusion geometry (SixNG occluders: the authored box occluders with their orientation, and the
    occlude-model silhouette MESHES rasterised triangle by triangle, not their bounding boxes) into an 8 m roof-height
    grid (derived/map/buildings_roof_8m.png, aligned to the height-map's envelope grid; derived/map/buildings.json has
    the grid and the z encoding). This reads that grid, crops it to LAND's grid, and returns the building mask, the roof
    height above the ground plane in each cell (metres, 0 where there is no building) and the building-cell count. Real
    shapes and real heights, with the road grid kept clear by the caller (road_clear_mask)."""
    meta = json.load(open(derived / 'map' / 'buildings.json'))
    g = meta['grid']
    assert g['cell'] == 8
    zoff, zstep = meta['z']['offset'], meta['z']['step']
    full = load_png(derived / 'map' / 'buildings_roof_8m.png').astype(np.int64)     # 0 = none, else roof z code
    roofv = np.zeros((H, W), np.int64)
    col_off = int(round((x_min - g['x_min']) / 8))
    row_off = int(round((g['y_max'] - y_max) / 8))
    sr0, sc0 = max(0, row_off), max(0, col_off)
    dr0, dc0 = max(0, -row_off), max(0, -col_off)
    nh = min(full.shape[0] - sr0, H - dr0)
    nw = min(full.shape[1] - sc0, W - dc0)
    if nh > 0 and nw > 0:
        roofv[dr0:dr0 + nh, dc0:dc0 + nw] = full[sr0:sr0 + nh, sc0:sc0 + nw]
    mask = roofv > 0
    broofz = np.where(mask, zoff + roofv * zstep, -1e30)
    bheight = np.where(mask, np.clip(broofz - low.astype(np.float64), 0, None), 0.0)
    return mask, bheight, int(mask.sum())


def hexc(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float64)


def mix(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return a * (1 - t) + b * t


def land(derived, gbox, out):
    """LAND (the picture, out) and the building boxes; returns (info, buildings bytes, the masks GAMEMAP is made from)."""
    meta, top, low, wq = envelope(derived)
    (r0, r1, c0, c1), x_min, y_max = land_grid(meta, gbox)
    top, low, wq = top[r0:r1, c0:c1], low[r0:r1, c0:c1], wq[r0:r1, c0:c1]
    H, W = top.shape
    wz = np.where(wq > 0, wq / 100 - 100, -1e9)
    water = (wq > 0) & (low <= wz + 0.6)
    depth = np.where(water, wz - low, 0)
    sea = water & (wz < WATER_Z)
    h = np.where(water, 0, top - low)
    rough = np.sqrt(np.maximum(box_mean(top * top, 3) - box_mean(top, 3) ** 2, 0))
    streets = road_raster(derived, x_min, y_max, H, W, skip=('Offroad', 'TrainTrack', 'BikeLane', 'CarPark', 'Private', 'Restricted', None))
    urban = (box_mean(streets, 21) > 0.06) & ~water
    allroads = road_raster(derived, x_min, y_max, H, W)
    road_clear = road_clear_mask(derived, x_min, y_max, H, W)
    bmask, bheight, bcount = buildings_raster(derived, x_min, y_max, H, W, low)
    # a roof: in town, a flat top (or a tall one); out of town only a very flat one near a road (a farm, a house): a
    # forest's canopy can be smooth too, and has no road through it
    roof = ~water & (h >= BUILDING_MIN) & ((urban & ((rough < 3) | (h > 14))) | (grow(allroads, 6) & (rough < 1.2) & (h < 40)))
    tree = ~water & (h >= 2.5) & ~roof
    shore = near(sea, 5)
    beach = ~water & (shore <= 5) & (low < 2.8) & ~roof & ~(urban & (shore > 2))
    rng = np.random.default_rng(1)                       # fixed: the same picture every run
    noise = blur(rng.standard_normal((H, W)), 7); noise /= noise.std()
    fine = blur(rng.standard_normal((H, W)), 3, 1); fine /= fine.std()
    one = np.ones((H, W, 1))
    col = mix(hexc('#7da35a') * one, hexc('#a9a66d'), 0.5 + 0.25 * noise)              # grass, drier in places
    col = mix(col, hexc('#8c8f55'), (low < 1.6) * (0.55 + 0.2 * noise))                # wetland
    col = mix(col, hexc('#b9ae86'), (low - 60) / 150)                                  # high and dry
    col = mix(col, hexc('#3e6b35'), tree * np.where(urban, 0.7, 0.8))                  # tree tops
    col = mix(col, hexc('#a9a69f'), urban * (1 - tree) * 0.7)                          # paved
    rc = mix(hexc('#c8c3b8') * one, hexc('#e9e6df'), (h - 10) / 80) * (0.93 + 0.05 * fine[..., None])
    col = np.where(roof[..., None], rc, col)
    col = np.where(beach[..., None], mix(hexc('#efe2b6') * one, hexc('#e2cf98'), 0.5 + 0.3 * noise), col)
    gy, gx = np.gradient(top, 8.0)
    L = np.array([-0.6, 0.6, 1.0]); L /= np.linalg.norm(L)
    nrm = np.dstack([-gx * 1.4, gy * 1.4, np.ones_like(top)]); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    sh = np.clip(nrm @ L, 0, 1)
    sh = np.clip(0.55 + 0.45 * sh / np.median(sh[~water]), 0.45, 1.25)
    wc = mix(hexc('#7fe0dc') * one, hexc('#2fa6c2'), depth / 5)
    wc = mix(wc, hexc('#1c6fa0'), (depth - 5) / 15)
    wc = mix(wc, hexc('#174a7c'), (depth - 20) / 40)
    wc = np.where((water & ~sea)[..., None], mix(hexc('#3f8f94') * one, hexc('#2c6f86'), depth / 6), wc)
    col = np.where(water[..., None], wc, col * sh[..., None])
    foam = sea & (near(~water, 1) <= 1)
    col = np.where(foam[..., None], mix(col, hexc('#e8fbf8'), 0.45 * one[..., 0]), col)
    img = Image.fromarray(np.clip(np.round(col), 0, 255).astype(np.uint8))
    paint_roads(derived, img, x_min, y_max)
    img.save(out, 'WEBP', quality=74, method=6)
    info = {'width': W, 'height': H, 'xMin': x_min, 'yMax': y_max, 'xMax': x_min + W * 8, 'yMin': y_max - H * 8, 'cell': 8,
            'deep': '#174a7c'}
    # the buildings: real footprints from the game's own map geometry (bmask), with the road grid cut back out
    # (road_clear: half a road's width), a little opened (no lone cells), as boxes whose height is the building's real
    # roof above the ground (bheight). Adjacent cells of equal quantised height merge into rectangles.
    b = bmask & ~road_clear & (bheight >= BUILDING_MIN)
    b = b & (box_mean(b, 3) >= 4 / 9)
    q = np.where(b, np.clip(np.round(bheight / 2), 1, 255), 0).astype(np.int32)
    rects = boxes(q)
    rr = np.array([x[0] for x in rects], np.int64); cc = np.array([x[1] for x in rects], np.int64)
    hh = np.array([x[2] for x in rects]); ww = np.array([x[3] for x in rects]); vv = np.array([x[4] for x in rects])
    base = np.array([np.median(low[r:r + a, c:c + d]) for r, c, a, d, _ in rects]) if rects else np.zeros(0)
    body = struct.pack('<iiI', x_min, y_max, len(rects)) + rr.astype('<u2').tobytes() + cc.astype('<u2').tobytes() + \
        hh.astype(np.uint8).tobytes() + ww.astype(np.uint8).tobytes() + vv.astype(np.uint8).tobytes() + \
        np.clip(np.round(base * 10), -32000, 32000).astype('<i2').tobytes()
    info['buildings'] = len(rects)
    info['buildingCells'] = bcount
    info['buildingSource'] = 'map-occluders'
    masks = {'water': water, 'depth': depth, 'urban': urban, 'roof': roof, 'tree': tree, 'beach': beach, 'roads': allroads,
             'road_clear': road_clear, 'h': h, 'bmask': bmask, 'bheight': bheight, 'x_min': x_min, 'y_max': y_max}
    return info, body, masks


ROAD_PAINT = (                             # LAND's roads (the 2D map's, and the 3D map's from far): classes, width px, RGBA
    (('Service', 'Alleyway', 'Private', 'Restricted'), 1, (236, 232, 224, 110)), (('B', 'C'), 1, (246, 243, 236, 190)),
    (('TrainTrack',), 1, (77, 70, 64, 200)), (('A',), 2, (255, 251, 242, 235)), (('Expressway', 'Highway'), 2, (246, 199, 90, 255)))


def paint_roads(derived, img, x_min, y_max):
    """The roads drawn into the picture, the minor ones first (each class blended over what is under it)."""
    from PIL import ImageDraw
    g = json.load(open(derived / 'map' / 'roads_z.geojson'))
    for classes, width, rgba in ROAD_PAINT:
        layer = Image.new('L', img.size, 0)
        d = ImageDraw.Draw(layer)
        for f in g['features']:
            if f['properties'].get('c') in classes:
                (ax, ay, _), (bx, by, _) = f['geometry']['coordinates'][:2]
                d.line([((ax - x_min) / 8, (y_max - ay) / 8), ((bx - x_min) / 8, (y_max - by) / 8)], fill=rgba[3], width=width)
        img.paste(Image.new('RGB', img.size, rgba[:3]), (0, 0), layer)


def boxes(q):
    """Cells of equal non-zero value as rectangles (row, column, rows, columns, value), greedily: each run along a row,
    grown down while the rows below match. At most 255 cells a side."""
    H, W = q.shape
    used = np.zeros(q.shape, bool)
    out = []
    for r in range(H):
        row = q[r]
        for c in np.nonzero(row > 0)[0]:
            if used[r, c]:
                continue
            v = row[c]
            w = 1
            while c + w < W and w < 255 and row[c + w] == v and not used[r, c + w]:
                w += 1
            n = 1
            while r + n < H and n < 255 and np.all(q[r + n, c:c + w] == v) and not used[r + n, c:c + w].any():
                n += 1
            used[r:r + n, c:c + w] = True
            out.append((r, int(c), n, w, int(v)))
    return out


def pack_lines3(lines, ox, oy):
    """As pack_lines, with each point's height (i16, 0.1 m, absolute) after its dx, dy."""
    lines = [l for l in lines if len(l) >= 2]
    out = io.BytesIO()
    out.write(struct.pack('<iiI', ox, oy, len(lines)))
    out.write(np.array([len(l) for l in lines], '<u2').tobytes())
    pts = 0
    for l in lines:
        p = np.asarray(l, np.float64)
        xy = np.round(p[:, :2]).astype(np.int64)
        d = np.diff(np.vstack([[ox, oy], xy]), axis=0)
        assert np.abs(d).max() < 32767
        z = np.clip(np.round(p[:, 2] * 10), -32000, 32000).astype(np.int64)
        out.write(np.column_stack([d, z]).astype('<i2').tobytes())
        pts += len(l)
    return out.getvalue(), len(lines), pts


def road_layers(derived, ox, oy):
    g = json.load(open(derived / 'map' / 'roads_z.geojson'))
    out, info = [struct.pack('<B', len(ROAD_LAYERS))], []
    for kind, classes, tol in ROAD_LAYERS:
        segs, zs = [], {}
        for f in g['features']:
            if f['properties'].get('c') in classes:
                a, b = f['geometry']['coordinates'][:2]
                ka, kb = (int(round(a[0])), int(round(a[1]))), (int(round(b[0])), int(round(b[1])))
                zs.setdefault(ka, a[2]); zs.setdefault(kb, b[2])
                segs.append((ka, kb))
        lines = []
        for l in chains(segs):
            p = np.array([[x, y, zs[(x, y)]] for x, y in l], np.float64)
            keep = simplify_idx(p[:, :2], tol)
            lines.append(p[keep])
        b, n, pts = pack_lines3(lines, ox, oy)
        out.append(struct.pack('<B', kind) + b)
        info.append({'kind': kind, 'classes': list(classes), 'lines': n, 'points': pts})
    return b''.join(out), info


def simplify_idx(pts, tol):
    """Douglas-Peucker, iterative: the indices kept."""
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = pts[i], pts[j]
        ab = b - a
        n = np.hypot(*ab)
        seg = pts[i + 1:j]
        d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / n if n > 1e-9 else np.hypot(*(seg - a).T)
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return np.nonzero(keep)[0]


def label_point(ring):
    """A point well inside a polygon (its pole of inaccessibility, on a 24 x 24 grid then refined), world metres."""
    P = np.asarray(ring, np.float64)
    if len(P) < 3:
        return P.mean(0)
    from PIL import ImageDraw
    x0, y0 = P.min(0); x1, y1 = P.max(0)
    s = max(x1 - x0, y1 - y0) / 96 or 1
    w, h = int((x1 - x0) / s) + 3, int((y1 - y0) / s) + 3
    im = Image.new('L', (w, h), 0)
    ImageDraw.Draw(im).polygon([((x - x0) / s + 1, (y1 - y) / s + 1) for x, y in P], fill=1)
    m = np.array(im).astype(bool)
    d = near(~m, max(w, h))
    r, c = np.unravel_index(np.argmax(d), d.shape)
    return np.array([x0 + (c - 1 + 0.5) * s, y1 - (r - 1 + 0.5) * s])


def regions(derived, ox, oy):
    """The place names (counties; cities and towns; rural areas) and the county borders."""
    g = json.load(open(derived / 'map' / 'regions.json'))
    places = []
    for key, kind in (('counties', 'county'), ('places', None)):
        for r in g[key]:
            if not r.get('name') or len(r['ring']) < 3:
                continue
            k = kind or ('town' if r.get('kind') == 4 else 'area')
            x, y = label_point(r['ring'])
            A = np.asarray(r['ring'], np.float64)
            area = 0.5 * abs(np.dot(A[:, 0], np.roll(A[:, 1], 1)) - np.dot(A[:, 1], np.roll(A[:, 0], 1)))
            places.append({'name': r['name'], 'kind': k, 'x': int(round(x)), 'y': int(round(y)), 'km2': round(area / 1e6, 1)})
    order = {'county': 0, 'town': 1, 'area': 2}
    places.sort(key=lambda p: (order[p['kind']], -p['km2'], p['name']))
    return places, pack_lines(county_borders([r['ring'] for r in g['counties'] if len(r['ring']) >= 3]), ox, oy)


def county_borders(rings, gap=200.0):
    """The parts of the county outlines another county shares (within gap metres): the borders, not the coasts."""
    R = [np.asarray(r + r[:1], np.float64) for r in rings]
    out = []
    for i, A in enumerate(R):
        segs = np.vstack([np.hstack([B[:-1], B[1:]]) for j, B in enumerate(R) if j != i])
        a, b = segs[:, :2], segs[:, 2:]
        ab = b - a
        L2 = np.maximum((ab ** 2).sum(1), 1e-9)
        shared = []
        for p in A:
            t = np.clip(((p - a) * ab).sum(1) / L2, 0, 1)
            shared.append(np.hypot(*(a + ab * t[:, None] - p).T).min() < gap)
        run = []
        for p, ok in zip(A, shared):
            if ok:
                run.append(p)
            else:
                if len(run) >= 2:
                    out.append(np.array(run))
                run = []
        if len(run) >= 2:
            out.append(np.array(run))
    return [simplify(l, BORDER_TOL) for l in out]


# ------------------------------------------------------------------------------------------------ GAMEMAP
# The pause-menu style map (the Teleport tab's "Game map" views): flat shapes the page fills and extrudes itself. Each
# area layer is contoured (marching squares on a smoothed field) a CHUNK of cells at a time, with GM_PAD real cells
# around it and the outside counted as not in the layer: a chunk's shapes close a little way into its neighbours, which
# paint the same colour there, so filling chunk by chunk leaves no seam. The buildings are contoured over the whole
# grid, one shape per building block with its courtyards, filed under the chunk of their first point.
CHUNK = 128                 # cells of 8 m: 1024 m
GM_PAD = 2
GM_DEPTHS = (50.0, 30.0, 18.0, 11.0, 6.0, 3.0, 1.2)   # water shallower than these (metres; land counts as 0 deep), deep first
GM_TOWN = 0.09            # the share of road cells in 328 m around a cell that makes it town for the blocks
GM_RURAL_MAX = 30          # out of town, a roof is a building only in a block of at most this many cells, ...
GM_RURAL_SIDE = 9          # ... no longer than this many cells a side (long ones are tree lines and embankments)
GM_LEVELS = (BUILDING_MIN, 12.0, 25.0, 45.0, 80.0, 130.0)   # building blocks at least this tall (metres), one layer each
GM_KINDS = {'depth': 1, 'land': 10, 'sand': 11, 'wild': 12, 'park': 13, 'building': 20}   # + the level's index


def march(F):
    """Closed rings around F > 0 (the cells beyond F count as below): a list of float arrays of (x, y) in F's cells
    (cell (r, c)'s centre is x = c, y = r). Marching squares on the cell centres, crossings interpolated; every ring has
    the inside on the same side, so an outline's area has one sign and a hole's the other."""
    A = np.pad(F.astype(np.float64), 1, constant_values=-1.0)
    A = np.where(A == 0, -1e-6, A)                   # nothing exactly on the threshold
    Hp, Wp = A.shape
    ins = A > 0
    c = [ins[:-1, :-1], ins[:-1, 1:], ins[1:, 1:], ins[1:, :-1]]      # the corners, clockwise from the top left
    case = c[0] * 1 | c[1] * 2 | c[2] * 4 | c[3] * 8
    ii, jj = np.nonzero((case > 0) & (case < 15))
    k = case[ii, jj]
    # the edges of square (i, j), clockwise from the top: an id each (horizontal ones first, then vertical)
    eid = lambda e, i, j: np.select([e == 0, e == 1, e == 2], [i * Wp + j, Hp * Wp + i * Wp + j + 1, (i + 1) * Wp + j],
                                    Hp * Wp + i * Wp + j)
    C = np.stack([x[ii, jj] for x in c], 1)
    isA = C & ~np.roll(C, -1, 1)                     # edge e runs from an inside corner to an outside one
    isB = ~C & np.roll(C, -1, 1)
    sad = (k == 5) | (k == 10)
    one = ~sad
    a = np.argmax(isA[one], 1); b = np.argmax(isB[one], 1)
    src = [eid(a, ii[one], jj[one])]; dst = [eid(b, ii[one], jj[one])]
    if sad.any():
        si, sj, sk = ii[sad], jj[sad], k[sad]
        mid = (A[si, sj] + A[si, sj + 1] + A[si + 1, sj + 1] + A[si + 1, sj]) > 0
        # case 5 (top left and bottom right in): apart 0->3, 2->1, joined 0->1, 2->3; case 10: apart 1->0, 3->2,
        # joined 1->2, 3->0
        for (e1, e2), (e3, e4), kk, joined in (((0, 3), (2, 1), 5, False), ((0, 1), (2, 3), 5, True),
                                               ((1, 0), (3, 2), 10, False), ((1, 2), (3, 0), 10, True)):
            m = (sk == kk) & (mid == joined)
            for x, y in ((e1, e2), (e3, e4)):
                src.append(eid(np.full(m.sum(), x), si[m], sj[m])); dst.append(eid(np.full(m.sum(), y), si[m], sj[m]))
    src, dst = np.concatenate(src), np.concatenate(dst)
    # where each edge is crossed
    hor = src < Hp * Wp
    e = np.where(hor, src, src - Hp * Wp)
    i, j = e // Wp, e % Wp
    i2, j2 = np.where(hor, i, i + 1), np.where(hor, j + 1, j)
    v0, v1 = A[i, j], A[i2, j2]
    t = v0 / (v0 - v1)
    px = np.where(hor, j + t, j) - 1.0
    py = np.where(hor, i, i + t) - 1.0
    nxt = dict(zip(src.tolist(), dst.tolist()))
    at = dict(zip(src.tolist(), range(len(src))))
    rings, seen = [], set()
    for s0 in src.tolist():
        if s0 in seen:
            continue
        ring, s = [], s0
        while s not in seen:
            seen.add(s)
            ring.append(at[s])
            s = nxt[s]
        rings.append(np.column_stack([px[ring], py[ring]]))
    return rings


def ring_area(p):
    return 0.5 * float(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1)))


def gm_rings(F, x0, y0, tol, min_area):
    """march() in world metres (x0, y0: the world position of F's cell (0, 0) centre), each ring simplified within tol
    metres and the ones smaller than min_area square metres left out."""
    out = []
    for p in march(F):
        w = np.column_stack([x0 + p[:, 0] * 8, y0 - p[:, 1] * 8])
        if abs(ring_area(w)) < min_area:
            continue
        wc = np.vstack([w, w[:1]])
        q = wc[simplify_idx(wc, tol)][:-1] if len(w) > 3 else w
        if len(q) >= 3 and abs(ring_area(q)) >= min_area:
            out.append(q)
    return out


def gm_area_layer(F, x_min, y_max, tol, min_area):
    """An area layer: {(chunk row, chunk column): [[ring], ...]}, contoured chunk by chunk (see GAMEMAP)."""
    H, W = F.shape
    out = {}
    for cr in range((H + CHUNK - 1) // CHUNK):
        for cc in range((W + CHUNK - 1) // CHUNK):
            r0, c0 = max(0, cr * CHUNK - GM_PAD), max(0, cc * CHUNK - GM_PAD)
            r1, c1 = min(H, (cr + 1) * CHUNK + GM_PAD), min(W, (cc + 1) * CHUNK + GM_PAD)
            sub = F[r0:r1, c0:c1]
            if not (sub > 0).any():
                continue
            rings = gm_rings(sub, x_min + (c0 + 0.5) * 8, y_max - (r0 + 0.5) * 8, tol, min_area)
            if rings:
                out[(cr, cc)] = [[q] for q in rings]
    return out


def inside(pt, ring):
    x, y = pt
    X, Y = ring[:, 0], ring[:, 1]
    X2, Y2 = np.roll(X, -1), np.roll(Y, -1)
    cross = ((Y > y) != (Y2 > y)) & (x < (X2 - X) * (y - Y) / np.where(Y2 != Y, Y2 - Y, 1e-12) + X)
    return bool(cross.sum() % 2)


def gm_blocks(F, x_min, y_max, tol, min_area):
    """The building blocks over the whole grid: {(chunk row, chunk column): [[outline, courtyard...], ...]}."""
    rings = gm_rings(F, x_min + 4, y_max - 4, tol, min_area)
    outer = [q for q in rings if ring_area(q) > 0]
    holes = [q for q in rings if ring_area(q) < 0]
    if len(outer) < len(holes):                        # the sign march() gives an outline (it is the same every run)
        outer, holes = holes, outer
    polys = [[q] for q in outer]
    if holes:
        boxes = np.array([[q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()] for q in outer])
        for hq in holes:
            x, y = hq[0]
            for k in np.nonzero((boxes[:, 0] <= x) & (boxes[:, 2] >= x) & (boxes[:, 1] <= y) & (boxes[:, 3] >= y))[0]:
                if inside((x, y), outer[k]):
                    polys[k].append(hq)
                    break
    out = {}
    for p in polys:
        x, y = p[0][0]
        out.setdefault((int((y_max - y) // (CHUNK * 8)), int((x - x_min) // (CHUNK * 8))), []).append(p)
    return out


def small_blocks(m):
    """The cells of m in blocks (4-connected) of at most GM_RURAL_MAX cells and GM_RURAL_SIDE a side."""
    rr, cc = np.nonzero(m)
    idx = -np.ones(m.shape, np.int64)
    idx[rr, cc] = np.arange(len(rr))
    parent = np.arange(len(rr))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for dr, dc in ((0, 1), (1, 0)):
        a = idx[:m.shape[0] - dr, :m.shape[1] - dc]
        b = idx[dr:, dc:]
        for x, y in zip(a[(a >= 0) & (b >= 0)].tolist(), b[(a >= 0) & (b >= 0)].tolist()):
            fx, fy = find(x), find(y)
            if fx != fy:
                parent[max(fx, fy)] = min(fx, fy)
    root = np.array([find(a) for a in range(len(rr))], np.int64)
    n = np.bincount(root, minlength=len(rr))
    rmin = np.full(len(rr), 1 << 30); rmax = np.full(len(rr), -1); cmin = rmin.copy(); cmax = rmax.copy()
    np.minimum.at(rmin, root, rr); np.maximum.at(rmax, root, rr); np.minimum.at(cmin, root, cc); np.maximum.at(cmax, root, cc)
    ok = (n <= GM_RURAL_MAX) & (rmax - rmin < GM_RURAL_SIDE) & (cmax - cmin < GM_RURAL_SIDE)
    out = np.zeros(m.shape, bool)
    out[rr, cc] = ok[root]
    return out


def gm_pack(kind, chunks, x_min, y_max):
    """A layer: u8 kind, u32 chunk count, then per chunk u16 row, u16 column, u32 shape count, the shapes' ring
    counts (u16 each), every ring's point count (u16 each), then the points as i16 dx, dy in metres, each from the one
    before (the first of the chunk from the chunk's north-west corner)."""
    out = io.BytesIO()
    out.write(struct.pack('<BI', kind, len(chunks)))
    pts = 0
    for (cr, cc) in sorted(chunks):
        shapes = chunks[(cr, cc)]
        rings = [q for s in shapes for q in s]
        out.write(struct.pack('<HHI', cr, cc, len(shapes)))
        out.write(np.array([len(s) for s in shapes], '<u2').tobytes())
        out.write(np.array([len(q) for q in rings], '<u2').tobytes())
        p = np.round(np.vstack(rings)).astype(np.int64)
        d = np.diff(np.vstack([[x_min + cc * CHUNK * 8, y_max - cr * CHUNK * 8], p]), axis=0)
        assert np.abs(d).max() < 32767 and max(len(q) for q in rings) < 65536
        out.write(d.astype('<i2').tobytes())
        pts += len(p)
    return out.getvalue(), pts


def gamemap(M):
    """GAMEMAP (gzip of: 'SGGM', u16 version 1, i32 x_min, y_max of LAND's grid, u16 chunk metres, u8 layer count, then
    the layers in drawing order (gm_pack)). The layers: water shallower than each of GM_DEPTHS (land is 0 deep), the
    land, sand, the countryside's woods and scrub, the town's parks, then the building blocks at least each of GM_LEVELS
    tall (each layer inside the one before)."""
    water, depth, urban, tree, roof = M['water'], M['depth'], M['urban'], M['tree'], M['roof']
    bmask, bheight = M['bmask'], M['bheight']
    x_min, y_max = M['x_min'], M['y_max']
    H, W = water.shape
    # the depth, smoothed, and deeper toward the picture's edge (so the shallows fade out there, not stop at a line)
    rr, cc = np.arange(H)[:, None], np.arange(W)[None, :]
    edge = np.minimum(np.minimum(rr, H - 1 - rr), np.minimum(cc, W - 1 - cc))
    D = blur(np.where(water, depth, 0.0), 5, 2) + np.clip((60 - edge) / 60, 0, 1) * 60
    landf = box_mean(~water, 3) - 0.5
    veg = tree & ~roof
    vd, rd = box_mean(veg, 7), box_mean(roof, 9)
    park = (vd > 0.4) & (rd < 0.04) & ~water & urban
    wild = ~grow(urban, 40) & ~water & (box_mean(veg, 5) > 0.45)
    # the blocks: real building footprints (bmask) with the road grid cut back out (road_clear), without lone cells
    b = bmask & (bheight >= BUILDING_MIN) & ~M['road_clear']
    b = b & (box_mean(b, 3) >= 3 / 9)
    town = box_mean(M['roads'], 41) > GM_TOWN                # denser streets than urban's: not a road with trees along it
    b = b & (town | small_blocks(b & ~town))
    layers, info = [], []
    for k, t in enumerate(GM_DEPTHS):
        layers.append((GM_KINDS['depth'] + k, gm_area_layer(t - D, x_min, y_max, 8.0 if t > 10 else 4.0, 2000)))
    layers.append((GM_KINDS['land'], gm_area_layer(landf, x_min, y_max, 2.5, 120)))
    layers.append((GM_KINDS['sand'], gm_area_layer(box_mean(M['beach'], 3) - 0.5, x_min, y_max, 4.0, 400)))
    layers.append((GM_KINDS['wild'], gm_area_layer(box_mean(wild, 5) - 0.5, x_min, y_max, 7.0, 3000)))
    layers.append((GM_KINDS['park'], gm_area_layer(box_mean(park, 3) - 0.5, x_min, y_max, 3.5, 2500)))
    for k, t in enumerate(GM_LEVELS):
        layers.append((GM_KINDS['building'] + k, gm_blocks((b & (bheight >= t)).astype(np.float64) - 0.5, x_min, y_max, 2.5, 60)))
    body = [b'SGGM', struct.pack('<HiiHB', 1, x_min, y_max, CHUNK * 8, len(layers))]
    for kind, chunks in layers:
        data, pts = gm_pack(kind, chunks, x_min, y_max)
        body.append(data)
        info.append({'kind': kind, 'chunks': len(chunks), 'shapes': sum(len(v) for v in chunks.values()), 'points': pts})
    return b''.join(body), {'chunk': CHUNK * 8, 'depths': list(GM_DEPTHS), 'levels': list(GM_LEVELS), 'layers': info}


def relief(derived, box, out):
    """The shaded relief cropped to the ground grid's box, as WebP (the 2D map)."""
    im = Image.open(derived / 'map' / 'shaded_2048.png').convert('RGB')
    x0, x1, y0, y1 = SHADED_BOX
    mpp = (x1 - x0) / im.width
    l, t = (box['xMin'] - x0) / mpp, (y1 - box['yMax']) / mpp
    r, b = (box['xMax'] - x0) / mpp, (y1 - box['yMin']) / mpp
    crop = im.crop((round(l), round(t), round(r), round(b)))
    crop.save(out, 'WEBP', quality=78, method=6)
    return {'width': crop.width, 'height': crop.height, 'xMin': round(x0 + round(l) * mpp, 3), 'xMax': round(x0 + round(r) * mpp, 3),
            'yMax': round(y1 - round(t) * mpp, 3), 'yMin': round(y1 - round(b) * mpp, 3)}


def areas(code, info, teleportdata):
    r, c = np.nonzero(code > 1)
    cell = info['cell']
    xs, ys = info['xMin'] + (c[::29] + 0.5) * cell, info['yMax'] - (r[::29] + 0.5) * cell
    names = np.array([teleportdata.area_of(x, y) for x, y in zip(xs, ys)])
    out = []
    for a in teleportdata.AREA_ORDER:
        m = names == a
        if m.any():
            out.append({'name': a, 'x': int(np.median(xs[m])), 'y': int(np.median(ys[m]))})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--derived', default=os.environ.get('SG_GAMEFILES_DERIVED', '/home/helm/sandbox/gamefiles/derived'),
                    help='the folder with heights/ and map/ (default: $SG_GAMEFILES_DERIVED)')
    ap.add_argument('--out', default=str(ROOT / 'ui' / 'map'))
    a = ap.parse_args()
    derived, out = Path(a.derived), Path(a.out)
    for need in ('heights/heights.json', 'heights/nav_lowest_8m.png', 'heights/nav_highest_8m.png', 'map/terrain_40m.glb',
                 'map/shaded_2048.png', 'map/coastline.geojson', 'map/roads_global.geojson', 'map/roads_z.geojson',
                 'map/envelope.json', 'map/envelope_max_8m.png', 'map/envelope_min_8m.png', 'map/water_8m.png', 'map/regions.json',
                 'map/buildings_roof_8m.png', 'map/buildings.json'):
        if not (derived / need).is_file():
            sys.exit('missing %s' % (derived / need))
    out.mkdir(parents=True, exist_ok=True)
    shaded = np.array(Image.open(derived / 'map' / 'shaded_2048.png').convert('RGB'))
    gbin, ginfo, gcode = ground(derived, shaded)
    (out / 'ground.bin.gz').write_bytes(gzip.compress(gbin, 9, mtime=0))
    tbin, tinfo = terrain(derived, shaded)
    ox, oy = int(ginfo['xMin'] + ginfo['xMax']) // 2, int(ginfo['yMin'] + ginfo['yMax']) // 2
    cbin, cn, cp = coast(derived, ox, oy)
    rbin, rinfo = road_layers(derived, ox, oy)
    places, (bbin, bn, bp) = regions(derived, ox, oy)
    linfo, hbin, masks = land(derived, ginfo, out / 'land.webp')
    wbin = b'SGWD' + struct.pack('<H', 2) + tbin + cbin + rbin + bbin + hbin
    (out / 'world.bin.gz').write_bytes(gzip.compress(wbin, 9, mtime=0))
    mbin, minfo = gamemap(masks)
    (out / 'gamemap.bin.gz').write_bytes(gzip.compress(mbin, 9, mtime=0))
    old = out / 'relief.webp'
    if old.exists():
        old.unlink()                                   # 1.50.0's 2D picture: land.webp is both maps' picture now
    sys.path.insert(0, str(ROOT / 'engine'))
    import teleportdata
    files = {f: (out / f).stat().st_size for f in ('ground.bin.gz', 'world.bin.gz', 'land.webp', 'gamemap.bin.gz')}
    meta = {'note': 'Generated by tools/gen_teleportmap.py from map data derived from the game files (navmesh heights, the '
                    'world height maps, the water, the road graph and the map regions). Do not edit.',
            'version': 2, 'ground': ginfo, 'terrain': tinfo, 'land': linfo,
            'coast': {'lines': cn, 'points': cp}, 'roads': rinfo, 'borders': {'lines': bn, 'points': bp},
            'gamemap': minfo, 'lift': 1.5, 'waterZ': WATER_Z, 'files': files, 'areas': areas(gcode, ginfo, teleportdata), 'places': places}
    (out / 'leonida.json').write_text(json.dumps(meta, indent=1) + '\n', encoding='utf-8')
    total = sum(files.values()) + (out / 'leonida.json').stat().st_size
    print(json.dumps({k: v for k, v in meta.items() if k != 'places'}, indent=1))
    print('places', len(places), 'total bytes', total)


if __name__ == '__main__':
    main()
