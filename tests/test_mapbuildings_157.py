"""1.57.0, the Teleport map's 3D and Game-map buildings now come from the game's REAL static-building geometry (its
world-space occlusion geometry, rasterised triangle by triangle into an 8 m roof-height grid, derived/map/
buildings_roof_8m.png) instead of the old roof-minus-ground height-map guess, and the road grid is cut back out so
streets stay open. This checks the generator's new reader (tools/gen_teleportmap.py buildings_raster) crops the real
roof grid to LAND's grid and turns it into the right mask + heights, that road_clear_mask buffers roads by their width,
and that the shipped ui/map artifacts still parse and carry buildings. The on-disk SGWD/SGGM format is unchanged, so the
app readers (ui/teleport-map.js, ui/teleport-gamemap.js) and the site need no format change."""
import gzip
import importlib.util
import json
import pathlib
import struct
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
GEN = ROOT / 'tools' / 'gen_teleportmap.py'
MAP = ROOT / 'ui' / 'map'


def load_gen():
    spec = importlib.util.spec_from_file_location('gen_teleportmap', GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_roof_grid(mapdir, roof_z, x_min, y_max, zoff=-150.0, zstep=0.02):
    """roof_z: HxW float world roof z, NaN where no building. Writes buildings_roof_8m.png + buildings.json."""
    H, W = roof_z.shape
    v = np.zeros((H, W), np.uint16)
    m = ~np.isnan(roof_z)
    v[m] = np.clip(np.round((roof_z[m] - zoff) / zstep), 1, 65535).astype(np.uint16)
    Image.fromarray(v, mode='I;16').save(mapdir / 'buildings_roof_8m.png')
    json.dump({'grid': {'x_min': x_min, 'y_max': y_max, 'width': W, 'height': H, 'cell': 8},
               'z': {'offset': zoff, 'step': zstep}}, open(mapdir / 'buildings.json', 'w'))


class Raster(unittest.TestCase):
    """buildings_raster: read the real roof grid, crop to LAND's grid, roof minus ground = height."""

    @classmethod
    def setUpClass(cls):
        cls.gen = load_gen()

    def test_mask_and_heights(self):
        H = W = 6
        roof = np.full((H, W), np.nan)
        roof[1, 1] = roof[1, 2] = 30.0            # a tall building on two cells
        roof[4, 4] = 8.0                          # a short one
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'map'
            p.mkdir()
            write_roof_grid(p, roof, 0, H * 8)
            low = np.zeros((H, W), np.float64)
            mask, bh, n = self.gen.buildings_raster(pathlib.Path(d), 0, H * 8, H, W, low)
        self.assertEqual(n, 3)
        self.assertTrue(mask[1, 1] and mask[1, 2] and mask[4, 4])
        self.assertFalse(mask[0, 0])
        self.assertAlmostEqual(bh[1, 1], 30.0, delta=0.05)
        self.assertAlmostEqual(bh[4, 4], 8.0, delta=0.05)
        self.assertEqual(bh[~mask].max(), 0.0)

    def test_height_is_roof_above_ground(self):
        H = W = 4
        roof = np.full((H, W), np.nan)
        roof[1, 1] = 65.0
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'map'
            p.mkdir()
            write_roof_grid(p, roof, 0, H * 8)
            low = np.full((H, W), 50.0)           # ground at 50 m -> a 15 m building, not a 65 m one
            mask, bh, n = self.gen.buildings_raster(pathlib.Path(d), 0, H * 8, H, W, low)
        self.assertAlmostEqual(bh[mask].max(), 15.0, delta=0.05)

    def test_crop_offset(self):
        # the roof grid is bigger than LAND's grid; the reader must crop to LAND's x_min/y_max, not mis-align
        gh, gw = 10, 10
        roof = np.full((gh, gw), np.nan)
        roof[6, 3] = 20.0                         # at grid cell (row 6, col 3) -> world x 3*8+4=28, y 10*8-(6*8+4)=36
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'map'
            p.mkdir()
            write_roof_grid(p, roof, 0, gh * 8)
            # LAND grid starts 2 cells east and 1 cell south of the roof grid origin
            x_min, y_max, H, W = 16, gh * 8 - 8, 6, 6
            low = np.zeros((H, W), np.float64)
            mask, bh, n = self.gen.buildings_raster(pathlib.Path(d), x_min, y_max, H, W, low)
        # roof cell (6,3) in the big grid -> land cell (row 6-1=5, col 3-2=1)
        self.assertEqual(n, 1)
        self.assertTrue(mask[5, 1])
        self.assertAlmostEqual(bh[5, 1], 20.0, delta=0.05)


class Roads(unittest.TestCase):
    def setUp(self):
        self.gen = load_gen()

    def test_road_clear_buffers_by_width(self):
        H = W = 12
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'map'
            p.mkdir()
            geo = {'type': 'FeatureCollection', 'features': [
                {'properties': {'c': 'Expressway'}, 'geometry': {'type': 'LineString',   # half 16 m -> 2 cells
                 'coordinates': [[0, 72, 0], [96, 72, 0]]}},
                {'properties': {'c': 'C'}, 'geometry': {'type': 'LineString',            # minor, half 6 m -> 1 cell
                 'coordinates': [[0, 8, 0], [96, 8, 0]]}}]}
            json.dump(geo, open(p / 'roads_z.geojson', 'w'))
            clear = self.gen.road_clear_mask(pathlib.Path(d), 0, H * 8, H, W)
        hw = (H * 8 - 72) // 8                       # the expressway's row (3)
        self.assertTrue(clear[hw, 5])               # on the centreline
        self.assertTrue(clear[hw - 2, 5] and clear[hw + 2, 5])     # a motorway clears 2 cells each side
        self.assertFalse(clear[hw + 4, 5])          # well clear of it
        lw = (H * 8 - 8) // 8                        # the minor road's row (11)
        self.assertTrue(clear[lw, 5] and clear[lw - 1, 5])         # a minor road clears 1 cell
        self.assertFalse(clear[lw - 3, 5])


class Artifacts(unittest.TestCase):
    """The shipped binaries still parse and carry real buildings (format unchanged: SGWD v2, SGGM v1)."""

    def test_world_bin_buildings(self):
        buf = gzip.decompress((MAP / 'world.bin.gz').read_bytes())
        self.assertEqual(buf[:4], b'SGWD')
        self.assertEqual(struct.unpack('<H', buf[4:6])[0], 2)
        meta = json.loads((MAP / 'leonida.json').read_text('utf-8'))
        self.assertGreater(meta['land']['buildings'], 500)
        self.assertEqual(meta['land'].get('buildingSource'), 'map-occluders')
        self.assertGreater(meta['land'].get('buildingCells', 0), 500)

    def test_gamemap_has_building_layers(self):
        buf = gzip.decompress((MAP / 'gamemap.bin.gz').read_bytes())
        self.assertEqual(buf[:4], b'SGGM')
        self.assertEqual(struct.unpack('<H', buf[4:6])[0], 1)
        minfo = json.loads((MAP / 'leonida.json').read_text('utf-8'))['gamemap']
        building = [L for L in minfo['layers'] if L['kind'] >= 20]
        self.assertEqual(len(building), len(minfo['levels']))
        self.assertGreater(sum(L['shapes'] for L in building), 0)


if __name__ == '__main__':
    unittest.main()
