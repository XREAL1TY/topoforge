"""Regressions for real terrain occlusion, geographic image registration and RGB exports."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio as rio
from PIL import Image
from rasterio.enums import ColorInterp
from rasterio.transform import from_origin


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/topoforge/scripts"
sys.path.insert(0, str(SCRIPTS.parent / "src"))
from topoforge import blender_export


class ModelMapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.grid = from_origin(500000, 4000000, 10, 10)
        self.dem = self.root / "ridge.tif"
        z = np.zeros((9, 21), dtype="float32")
        z[:, 10] = 32
        z[:2, :2] = np.nan
        with rio.open(self.dem, "w", driver="GTiff", width=21, height=9, count=1, dtype="float32",
                      crs="EPSG:32649", transform=self.grid, nodata=np.nan) as dst:
            dst.write(z, 1)
            dst.set_band_unit(1, "m")

    def render(self, action, source, *opts):
        result = subprocess.run([sys.executable, str(SCRIPTS / "render.py"), action, str(source),
                                 "--out", str(self.root / "topoforge" / "out"), "--long-edge", "210", *map(str, opts)],
                                capture_output=True, text=True, cwd=self.root, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return Path(json.loads(result.stdout)["directory"])

    def test_orthographic_views_keep_map_pixels_and_follow_saved_materials(self):
        try:
            binary, _ = blender_export.runtime()
        except (OSError, ValueError) as exc:
            self.skipTest(str(exc))
        settings = ("--target-crs", "source", "--formats", "png", "svg", "pdf")
        southwest = self.render("render", self.dem, *settings, "--view", 225, 35, "--blender")
        northeast = self.render("render", self.dem, "--config", southwest / "config.json",
                                "--view", 45, 35, "--no-blender")
        self.assertFalse((northeast / "terrain.blend").exists())
        for filename in ("white-model.tif", "terrain.png", "preview.png"):
            self.assertEqual((northeast / filename).read_bytes(), (southwest / filename).read_bytes())
        for folder, azimuth in ((southwest, 225), (northeast, 45)):
            manifest = json.loads((folder / "manifest.json").read_text())
            view = manifest["view"]
            self.assertEqual((view["azimuth"], view["elevation"]), (azimuth, 35))
            dx, dy, dz = np.subtract(view["camera_local_xyz"], view["target_local_xyz"])
            self.assertAlmostEqual(np.degrees(np.arctan2(dx, dy)) % 360, azimuth, places=3)
            self.assertAlmostEqual(np.degrees(np.arctan2(dz, np.hypot(dx, dy))), 35, places=3)
            for fmt, pair in view["exports"].items():
                self.assertEqual(pair, {"clean": f"view.{fmt}", "annotated": f"view-preview.{fmt}"})
                for name in pair.values():
                    self.assertEqual(manifest["sha256"][name], hashlib.sha256((folder / name).read_bytes()).hexdigest())
            svg = (folder / "view-preview.svg").read_text()
            self.assertIn('id="view-value"', svg)
            self.assertNotIn('id="map-scale"', svg)
            self.assertIn('id="map-scale"', (folder / "preview.svg").read_text())
            with Image.open(folder / "view.png") as raw, Image.open(folder / "view-preview.png") as plate:
                self.assertEqual(raw.text["View"], f"{azimuth}°/35°")
                np.testing.assert_array_equal(np.asarray(raw), np.asarray(plate.crop(view["images"]["map_box"])))
                left, top, right, bottom = raw.getchannel("A").getbbox()
                self.assertTrue(0 < left < right < raw.width and 0 < top < bottom < raw.height)

        # A user's material, modifier and object name must survive loading and changing the camera.
        saved = self.root / "changed.blend"
        shutil.copyfile(southwest / "terrain.blend", saved)
        edit = ("import bpy; o=bpy.data.objects['Terrain']; o.name='Edited'; "
                "o.location.x += 30; m=o.modifiers.new('Raise','DISPLACE'); m.direction='Z'; m.strength=8; m.mid_level=0; "
                "o.active_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(0.01,0.02,0.9,1); "
                "bpy.context.preferences.filepaths.save_version=0; bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)")
        subprocess.run([binary, "-b", "--factory-startup", "--disable-autoexec", str(saved),
                        "--python-exit-code", "1", "--python-expr", edit], check=True, capture_output=True)
        digest = hashlib.sha256(saved.read_bytes()).digest()
        overhead = self.render("from-blend", saved, "--object", "Edited", "--view", 275, 90)
        view = json.loads((overhead / "manifest.json").read_text())["view"]
        original = json.loads((southwest / "manifest.json").read_text())["view"]
        self.assertEqual((view["azimuth"], view["elevation"]), (0, 90))
        np.testing.assert_allclose(view["target_local_xyz"][:2], view["camera_local_xyz"][:2])
        delta = np.subtract(view["target_local_xyz"], original["target_local_xyz"])
        np.testing.assert_allclose(delta, [30, 0, 24], atol=1e-3)
        with Image.open(overhead / "view.png") as im:
            rgba = np.asarray(im)
            colors = rgba[rgba[:, :, 3] > 200].mean(axis=0)
            self.assertGreater(colors[2], colors[0] + 35)
        # Replaying the resolved sun/scale must hit the trace made with inherited settings.
        cache = self.root / "topoforge/cache/render"
        surfaces = {p: p.stat().st_mtime_ns for p in cache.rglob("surface.tif")}
        self.assertTrue(surfaces)
        replay = self.render("from-blend", saved, "--config", overhead / "config.json", "--view", 45, 35)
        self.assertEqual(surfaces, {p: p.stat().st_mtime_ns for p in cache.rglob("surface.tif")})
        self.assertEqual((overhead / "cast-shadow.tif").read_bytes(), (replay / "cast-shadow.tif").read_bytes())
        self.assertEqual(hashlib.sha256(saved.read_bytes()).digest(), digest)

    def test_ridge_shadows_reverse_and_follow_saved_mesh_edits(self):
        try:
            binary, _ = blender_export.runtime()
        except (OSError, ValueError) as exc:
            self.skipTest(str(exc))
        model_dir = self.render("render", self.dem, "--target-crs", "source", "--blender", "--palette", "lavender",
                                "--azimuth", 270, "--altitude", 20, "--z-factor", 1)
        model = self.root / "edited.blend"
        shutil.copyfile(model_dir / "terrain.blend", model)
        original = hashlib.sha256(model.read_bytes()).hexdigest()
        west = self.render("from-blend", model, "--palette", "#80629D")
        # A new model's own grid takes precedence over an unrelated neighboring map.
        with rio.open(self.root / "white-model.tif", "w", driver="GTiff", width=2, height=2, count=1,
                      dtype="uint8", transform=from_origin(0, 100, 5, 5), crs="EPSG:3857") as unrelated:
            unrelated.write(np.ones((2, 2), dtype="uint8"), 1)
        east = self.render("from-blend", model, "--azimuth", 90)
        for folder, blocked, lit in ((west, 13, 7), (east, 7, 13)):
            with rio.open(folder / "cast-shadow.tif") as shadow, rio.open(folder / "white-model.tif") as gray:
                self.assertEqual((shadow.transform, shadow.crs.to_epsg()), (self.grid, 32649))
                self.assertEqual(tuple(shadow.read(1)[4, [blocked, lit]]), (1, 0))
                self.assertEqual(shadow.read(1)[0, 0], 255)
                self.assertTrue(shadow.dataset_mask()[0, 3:].all())
                self.assertTrue(shadow.dataset_mask()[:, -1].all())
                self.assertLess(gray.read(1)[4, blocked], gray.read(1)[4, lit])
        with rio.open(west / "color-relief.tif") as rgb:
            self.assertFalse(np.array_equal(rgb.read(1), rgb.read(2)))
        meta = json.loads((west / "manifest.json").read_text())
        self.assertEqual(meta["model_render"]["z_factor"], 1)
        self.assertAlmostEqual(meta["model_render"]["altitude"], 20, places=4)
        self.assertEqual(meta["input_sha256"][model.name], original)
        self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(), original)
        edit = ("import bpy; m=bpy.data.objects['Terrain'].data; "
                "m.vertices.foreach_set('co', [v for p in m.vertices for v in (p.co.x,p.co.y,0.)]); "
                "m.update(); bpy.context.preferences.filepaths.save_version=0; "
                "bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)")
        subprocess.run([binary, "-b", "--factory-startup", "--disable-autoexec", str(model),
                        "--python-exit-code", "1", "--python-expr", edit], check=True, capture_output=True)
        flat = self.render("from-blend", model, "--palette", "natural")
        with rio.open(flat / "cast-shadow.tif") as shadow:
            self.assertFalse(np.any(shadow.read(1) == 1))
        self.assertEqual(json.loads((flat / "manifest.json").read_text())["color"]["range_m"], [0., 0.])

    def test_rgb_validity_is_combined_before_bilinear_interpolation(self):
        for count in (3, 4):
            with self.subTest(bands=count):
                path = self.root / f"RGB{count}.tif"
                pixels = np.empty((count, 3, 7), dtype="uint8")
                native = [30, 100, 150]
                pixels[:3] = np.array(native)[:, None, None]
                pixels[:3, :, 1] = np.array([255, 0, 255])[:, None]
                pixels[:3, :, 4] = 254
                pixels[:3, :, 5] = 0
                pixels[:3, :, 6] = np.array([254, 0, 0])[:, None]
                with rio.open(path, "w", driver="GTiff", count=count, width=7, height=3, dtype="uint8",
                              crs="EPSG:32649", transform=from_origin(500000, 4000000, 30, 30),
                              photometric="RGB", nodata=254) as src:
                    if count == 4:
                        src.colorinterp = (ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha)
                        pixels[3] = 255
                        pixels[3, :, 2] = 0
                    src.write(pixels)
                    mask = np.full((3, 7), 255, dtype="uint8")
                    mask[:, 1] = 0
                    src.write_mask(mask)
                folder = self.render("render", self.dem, "--target-crs", "source", "--texture", path, "--shade-strength", 0)
                with rio.open(folder / "color-relief.tif") as mapped:
                    valid, rgb = mapped.dataset_mask(), mapped.read()
                    self.assertEqual(valid[4, 4], 0)   # explicit validity mask
                    self.assertEqual(valid[4, 13], 0)  # RGB NoData tuple
                    self.assertEqual(valid[4, 7], 0 if count == 4 else 255)
                    self.assertEqual(valid[4, 16], 255)
                    np.testing.assert_array_equal(rgb[:, 4, 16], [0, 0, 0])
                    np.testing.assert_array_equal(rgb[:, 4, 19], [254, 0, 0])
                    np.testing.assert_array_equal(rgb[:, 4, 2], native)  # magenta hole cannot bleed into valid color

    def test_registered_image_keeps_colors_black_pixels_and_holes(self):
        image = self.root / "imagery.tif"
        rgb = np.zeros((3, 5, 7), dtype="uint8")
        rgb[:, :, 1:] = np.array([30, 110, 190])[:, None, None]
        mask = np.full((5, 7), 255, dtype="uint8")
        mask[2, 3] = 0
        with rio.Env(GDAL_TIFF_INTERNAL_MASK=True), rio.open(image, "w", driver="GTiff", crs="EPSG:32649",
                      width=7, height=5, count=3, photometric="RGB", dtype="uint8",
                      transform=from_origin(500020, 3999980, 10, 10)) as src:
            src.write(rgb)
            src.write_mask(mask)
            src.update_tags(TIFFTAG_COPYRIGHT="Test image")
        result = self.render("render", self.dem, "--target-crs", "source", "--texture", image, "--formats", "png,svg,pdf")
        with rio.open(result / "color-relief.tif") as dst:
            np.testing.assert_array_equal(dst.dataset_mask()[2:7, 2:9], mask)
            self.assertEqual(np.count_nonzero(dst.dataset_mask()), 34)
            np.testing.assert_array_equal(dst.read()[:, 3, 2], [0, 0, 0])
            np.testing.assert_allclose(dst.read()[:, 3, 4], [30, 110, 190], atol=1)
            self.assertIn("Test image", dst.tags()["TIFFTAG_COPYRIGHT"])
        with Image.open(result / "terrain.png") as clean, Image.open(result / "preview.png") as annotated:
            self.assertEqual(clean.mode, "RGBA")
            self.assertEqual(clean.getpixel((45, 35)), annotated.getpixel(((annotated.width-clean.width)//2+45, 35)))
            self.assertGreater(clean.getpixel((45, 35))[2], clean.getpixel((45, 35))[0])
        for filename in ("terrain.svg", "preview.pdf"):
            self.assertTrue((result / filename).is_file())
        alternate = self.render("render", self.dem, "--config", result / "config.json", "--palette", "atlas")
        self.assertEqual(json.loads((alternate / "manifest.json").read_text())["color"]["palette"], "atlas")
