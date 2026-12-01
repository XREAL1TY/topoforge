"""Check land and water classification, mask registration, and relief across block boundaries."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.transform import from_origin
from rasterio.windows import Window


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/topoforge/scripts"
sys.path.insert(0, str(SCRIPTS.parent / "src"))
from topoforge import terrain
from topoforge import water_plains


class WaterPlainsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dem, self.mask = self.root / "heights.tif", self.root / "water.tif"
        _, cols = np.indices((48, 274))
        z = (1000 + 8 * np.maximum(cols - 130, 0)).astype("float32")
        z[:, 177:180] = z[:, 178, None]  # A short bench surrounded by steep ground.
        z[11, 12] = np.nan
        self.transform = from_origin(500000, 4000000, 10, 10)
        with rio.open(self.dem, "w", driver="GTiff", count=1, dtype="float32", width=274, height=48,
                      transform=self.transform, crs="EPSG:32649", nodata=np.nan) as dst:
            dst.write(z, 1)
            dst.set_band_unit(1, "m")
        labels = np.zeros((24, 135), dtype="uint8")
        labels[5, 5] = labels[6, 90] = 1
        labels[:, 39] = 255
        with rio.open(self.mask, "w", driver="GTiff", count=1, dtype="uint8", width=135, height=24,
                      transform=from_origin(500020, 4000000, 20, 20), crs="EPSG:32649", nodata=255) as dst:
            dst.write(labels, 1)
            valid = np.full(labels.shape, 255, dtype="uint8")
            valid[9, 36] = 0
            dst.write_mask(valid)

    def render(self, *options):
        cmd = [sys.executable, str(SCRIPTS / "render.py"), "render", str(self.dem),
               "--out", str(self.root / "topoforge" / "out"), "--target-crs", "source", "--long-edge", "640",
               "--palette", "#54896B", "--shade-strength", "0", "--plain-radius", "50", *map(str, options)]
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=self.root, timeout=90)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_water_overrides_slope_and_unknown_preserves_color(self):
        result = self.render("--water-mask", self.mask)
        directory = Path(result["directory"])
        with rio.open(directory / result["color"]) as rgb, rio.open(directory / result["water_mask"]) as water:
            np.testing.assert_equal(water.transform, self.transform)
            self.assertEqual(water.nodata, 255)
            np.testing.assert_array_equal(water.read(1)[10, 11:15], [0, 1, 1, 0])
            data = rgb.read()
            np.testing.assert_array_equal(data[:, 10, 12], [191, 222, 228])
            np.testing.assert_array_equal(data[:, 12, 182], [191, 222, 228])
            np.testing.assert_array_equal(data[:, 10, 24], [246, 243, 233])
            for col in (0, 80, 178, 260):
                np.testing.assert_array_equal(data[:, 10, col], [84, 137, 107])
            self.assertEqual(water.read(1)[18, 74], 255)
            np.testing.assert_array_equal(data[:, 18, 74], [84, 137, 107])
            self.assertEqual(rgb.dataset_mask()[11, 12], 0)
        spec = json.loads((directory / "manifest.json").read_text())["color"]["water_plains"]
        self.assertEqual(spec["water_pixels"], 7)  # The eighth mapped cell has no elevation.
        self.assertGreater(spec["unknown_pixels"], 0)
        off = self.render("--config", directory / "config.json", "--no-water-plains")
        self.assertNotIn("water_mask", off)
        self.assertEqual(off["tiles_rendered"], 0)
        saved = self.render("--no-water-plains", "--water-mask", self.mask.relative_to(self.root))
        restored = self.render("--config", Path(saved["directory"]) / "config.json", "--water-plains")
        self.assertEqual(restored["directory"], result["directory"])
        with rio.open(self.mask, "r+") as src:
            src.write(np.zeros((1, 1), dtype="uint8"), 1, window=Window(5, 5, 1, 1))
        changed = self.render("--water-mask", self.mask)
        self.assertNotEqual(changed["directory"], result["directory"])
        self.assertEqual(changed["tiles_rendered"], 0)
        with rio.open(Path(changed["directory"]) / changed["water_mask"]) as mask:
            self.assertEqual(mask.read(1)[10, 12], 0)

    def test_plain_weight_uses_ground_units_without_tile_seams(self):
        with rio.open(self.dem) as src:
            grid = terrain.Grid.from_dataset(src)
            spacing = terrain.ground_spacing(grid)
            full = water_plains.plain_weight(src, Window(0, 0, src.width, src.height), spacing, (5, 5), 6)
            for _, win in terrain.tile_windows(grid, 3):
                np.testing.assert_allclose(water_plains.plain_weight(src, win, spacing, (5, 5), 6),
                                           full[win.toslices()], atol=1e-6)
            self.assertEqual(full[11, 12], 0)
            self.assertEqual(full[10, 24], 1)
            self.assertEqual(full[10, 178], 0)

    def test_worldcover_water_class_is_distinct_from_wetlands_and_unknown(self):
        raw, remap = self.root / "labels.tif", self.root / "classified.tif"
        profile = dict(driver="GTiff", width=7, height=1, crs="EPSG:32649", transform=self.transform,
                       count=1, dtype="uint8")
        with rio.open(raw, "w", **profile, nodata=0) as dst:
            dst.write(np.array([[80, 90, 10, 0, 255, 95, 80]], dtype="uint8"), 1)
            dst.write_mask(np.array([[255, 255, 255, 255, 255, 255, 0]], dtype="uint8"))
        with rio.open(raw) as src, rio.open(remap, "w+", **profile, nodata=255) as dst:
            water_plains.copy_classes(dst, src, True)
            np.testing.assert_array_equal(dst.read(1)[0], [1, 0, 0, 255, 255, 0, 255])
