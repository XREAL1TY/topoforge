"""Numeric and recovery regressions. Run in the renderer's Python environment."""

import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import rasterio as rio
from PIL import Image
from pypdf import PdfReader
from rasterio.transform import from_origin


PROJECT = Path(__file__).resolve().parents[1]
RUNNER = PROJECT / "skills/topoforge/scripts/render.py"


class ReliefTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "input.tif"
        self.out = self.root / "topoforge" / "results"

    def write_dem(self, values, **kwargs):
        with rio.open(self.source, "w", driver="GTiff", crs="EPSG:32649", count=1,
                      width=values.shape[1], height=values.shape[0], dtype=values.dtype,
                      transform=from_origin(500000, 4000000, 30, 30), **kwargs) as dst:
            dst.write(values, 1)

    def render(self, *options):
        cmd = [sys.executable, str(RUNNER), "render", str(self.source),
               "--out", str(self.out), "--target-crs", "source", "--png-long-edge", "900", *options]
        run = subprocess.run(cmd, capture_output=True, text=True, cwd=self.root)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_elevation_stops_use_metres_and_include_band_lower_bounds(self):
        row = [-20, -10, -5, -1, 0, 20, 39, 40, 50, -9999]
        self.write_dem(np.tile(np.array(row, dtype="float32"), (6, 1)), nodata=-9999)
        bands = Path(self.render("--color-stop", "-10", "#000000", "--color-stop", "0", "#c86432",
                                 "--color-stop", "40", "#1040D2", "--color-mode", "bands",
                                 "--shade-strength", "0", "--z-factor", "6")["directory"])
        lo, mid, hi = [0, 0, 0], [200, 100, 50], [16, 64, 210]
        with rio.open(bands / "color-relief.tif") as raster:
            np.testing.assert_array_equal(raster.read()[:, 2, :-1].T, [lo]*4 + [mid]*3 + [hi]*2)
            np.testing.assert_array_equal(raster.dataset_mask()[2], [255]*9 + [0])
        config = bands / "config.json"
        linear = self.render("--config", str(config), "--color-mode", "linear")
        self.assertEqual(linear["tiles_rendered"], 0)
        folder = Path(linear["directory"])
        with rio.open(folder / "color-relief.tif") as raster:
            np.testing.assert_array_equal(raster.read()[:, 2, [2, 4, 5, 7]].T, [[100, 50, 25], mid, [108, 82, 130], hi])
        self.assertEqual((bands / "white-model.tif").read_bytes(), (folder / "white-model.tif").read_bytes())
        named = Path(self.render("--config", str(config), "--palette", "atlas")["directory"])
        color = json.loads((named / "manifest.json").read_text())["color"]
        self.assertEqual(color["palette"], "atlas")
        self.assertNotIn("stops_m", color)

    def test_footer_font_roles_embed_and_replay_from_a_relative_path(self):
        import matplotlib

        self.write_dem(np.arange(60, dtype="float32").reshape(6, 10))
        fonts = Path(matplotlib.get_data_path()) / "fonts/ttf"
        style = self.root / "style"
        style.mkdir()
        heading = style / "Local Heading.ttf"
        heading.write_bytes((fonts / "DejaVuSerif-Bold.ttf").read_bytes())
        preset = style / "edition.json"
        preset.write_text(json.dumps(dict(title_font=heading.name, label_font="mono", bold_font="mono",
                                          signature_font="serif", formats=["png", "svg", "pdf"])))
        first = Path(self.render("--config", str(preset))["directory"])
        config = first / "config.json"
        self.assertEqual((first / json.loads(config.read_text())["title_font"]).resolve(), heading)
        self.assertEqual(self.render("--config", str(config))["status"], "existing")
        svg = ET.parse(first / "preview.svg")
        href = "{http://www.w3.org/1999/xlink}href"
        for group, face in (("place-title", "DejaVuSerif-Bold"), ("map-center", "DejaVuSansMono"),
                            ("light-value", "DejaVuSansMono-Bold"), ("wordmark", "DejaVuSerif")):
            glyphs = [e.get(href) for e in svg.find(f".//*[@id='{group}']").iter() if e.get(href)]
            self.assertTrue(glyphs and all(g.startswith("#" + face + "-") for g in glyphs), (group, glyphs))
        self.assertIn("TopaForge", PdfReader(first / "preview.pdf").pages[0].extract_text())
        heading.write_bytes((fonts / "DejaVuSans-Bold.ttf").read_bytes())
        changed = self.render("--config", str(config))
        other = Path(changed["directory"])
        self.assertNotEqual(other, first)
        self.assertEqual(changed["tiles_rendered"], 0)
        self.assertEqual((other / "terrain.png").read_bytes(), (first / "terrain.png").read_bytes())
        self.assertNotEqual((other / "preview.png").read_bytes(), (first / "preview.png").read_bytes())
        meta = json.loads((other / "manifest.json").read_text())["fonts"]
        self.assertEqual(meta["title"]["sha256"], hashlib.sha256(heading.read_bytes()).hexdigest())

    def test_invalid_elevation_styles_fail_before_publishing(self):
        self.write_dem(np.ones((6, 8), dtype="float32"))
        for options, expected in (
            (["--color-stop", "10", "#111111", "--color-stop", "10", "#222222"], "color_stops"),
            (["--color-stop", "nan", "#111111"], "color_stops"),
            (["--color-stop", "-2", "#12XX34"], "color_stops"),
            (["--palette", "natural", "--color-stop", "2", "#112233"], "--color-stop"),
            (["--bold-font", "allura"], "--bold-font"),
            (["--bold-font", str(self.source)], "无法读取粗体字体"),
        ):
            with self.subTest(options=options):
                result = subprocess.run([sys.executable, str(RUNNER), "render", str(self.source), *options],
                                        cwd=self.root, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(list((self.root / "topoforge/outputs").glob("white-model-*")))

    def test_tiling_and_holes_match_single_window(self):
        # Both 3x3 boundaries and the renderer's 512-pixel read boundaries cut hills.
        rows, cols = np.mgrid[:727, :1589]
        z = (np.sin(cols / 9) * 200 + np.cos(rows / 12) * 140).astype("float32")
        z[215:259, 503:552] = -9999
        self.write_dem(z, nodata=-9999)
        one = Path(self.render("--tile-grid", "1")["directory"])
        nine = Path(self.render("--tile-grid", "3")["directory"])
        with rio.open(one / "white-model.tif") as a, rio.open(nine / "white-model.tif") as b:
            np.testing.assert_array_equal(a.read(1), b.read(1))
            np.testing.assert_array_equal(b.dataset_mask() != 0, z != -9999)
            np.testing.assert_array_equal(b.read(1), b.read(3))
            self.assertEqual(b.transform, from_origin(500000, 4000000, 30, 30))

    def test_numeric_nodata_and_dataset_mask_precede_height_conversion(self):
        raw = np.full((9, 12), 100, dtype="int16")
        raw[3, 4], raw[5, 8] = -9999, -25
        self.write_dem(raw, nodata=-9999)
        with rio.open(self.source, "r+") as source:
            mask = np.full(raw.shape, 255, dtype="uint8")
            mask[6, 2] = 0
            source.write_mask(mask)
            source.scales, source.offsets = (2.0,), (10.0,)
            source.set_band_unit(1, "ft")
        result = Path(self.render("--palette", "natural")["directory"])
        manifest = json.loads((result / "manifest.json").read_text())
        expected = np.array([-40.0, 210.0]) * .3048
        np.testing.assert_allclose(manifest["output"]["source_range_m"], expected)
        np.testing.assert_allclose(manifest["color"]["range_m"], expected)
        with rio.open(result / "white-model.tif") as shade:
            np.testing.assert_array_equal(shade.dataset_mask() > 0, (raw != -9999) & (mask != 0))

    def test_opposite_lights_and_foot_scaling(self):
        # Elevation rises east and north. The west and south faces must be brighter.
        rows, cols = np.mgrid[:24, :38]
        self.write_dem((cols * 5 - rows * 3).astype("int16"))
        with rio.open(self.source, "r+") as source:
            source.scales, source.offsets = (2.0,), (17.0,)
            source.set_band_unit(1, "ft")
        tones = {}
        for angle in (0, 90, 180, 270):
            folder = Path(self.render("--azimuth", str(angle))["directory"])
            with rio.open(folder / "white-model.tif") as rendered:
                tones[angle] = int(rendered.read(1)[12, 19])
        self.assertGreater(tones[270], tones[90])
        self.assertGreater(tones[180], tones[0])
        info = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(info["z_unit"], "ft")
        self.assertAlmostEqual(info["output"]["source_range_m"][1], (37 * 5 * 2 + 17) * 0.3048, places=4)

    def test_display_grid_averages_valid_heights_before_shading(self):
        rows, cols = np.mgrid[:6, :6]
        raw = (rows * 5 - cols * 3).astype("int16")
        raw[3, 3] += 120
        raw[:2, :2] = -9999
        self.write_dem(raw, nodata=-9999)
        with rio.open(self.source, "r+") as source:
            source.scales, source.offsets = (2.0,), (-7.0,)
            source.set_band_unit(1, "ft")
        source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        cfg = self.root / "display.json"
        cfg.write_text('{"resolution": 45, "resampling": "average"}')
        average = self.render("--config", str(cfg))
        out = Path(average["directory"])
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(manifest["output"]["elevation_resampling"], "average")
        self.assertEqual(manifest["elevation"], average["elevation"])
        with rio.open(out / average["elevation"]) as dem:
            actual = dem.read(1)
            self.assertEqual(dem.shape, (4, 4))
            self.assertEqual(dem.res, (45, 45))
            self.assertEqual(dem.units, ("m",))
            self.assertEqual(dem.tags()["elevation_resampling"], "average")
        # A 45 m output footprint overlaps 30 m source cells by unequal areas.
        expected = np.full((4, 4), np.nan)
        for y, x in np.ndindex(expected.shape):
            wy = np.maximum(0, np.minimum(rows + 1, (y + 1) * 1.5) - np.maximum(rows, y * 1.5))
            wx = np.maximum(0, np.minimum(cols + 1, (x + 1) * 1.5) - np.maximum(cols, x * 1.5))
            weights = wx * wy * (raw != -9999)
            if weights.any():
                expected[y, x] = np.average((raw * 2.0 - 7) * 0.3048, weights=weights)
        np.testing.assert_allclose(actual, expected, equal_nan=True, atol=1e-5)
        with rio.open(out / "white-model.tif") as shaded:
            avg_shade = shaded.read(1)
            np.testing.assert_array_equal(shaded.dataset_mask() != 0, np.isfinite(expected))
        bilinear = self.render("--config", str(cfg), "--resampling", "bilinear")
        self.assertNotIn("elevation", bilinear)
        self.assertFalse(bilinear["elevation_reused"])
        self.assertEqual(bilinear["tiles_reused"], 0)
        with rio.open(Path(bilinear["directory"]) / "white-model.tif") as other:
            valid = (avg_shade != 0) & (other.dataset_mask() != 0)
            self.assertTrue(np.any(avg_shade[valid] != other.read(1)[valid]))
        self.assertEqual(self.render("--config", str(cfg))["status"], "existing")
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), source_hash)

    def test_corrupt_tile_and_missing_preview_recover(self):
        self.write_dem(np.full((59, 61), 25, dtype="int16"))
        original = self.render()
        self.assertEqual(original["tiles_rendered"], 9)
        folder = Path(original["directory"])
        (folder / "preview.png").unlink()
        tile = next((self.root / "topoforge/cache/render").rglob("r2-c2.tif"))
        tile.write_bytes(b"incomplete tile")
        resumed = self.render()
        self.assertEqual((resumed["tiles_reused"], resumed["tiles_rendered"]), (8, 1))
        self.assertTrue(resumed["elevation_reused"])
        self.assertTrue((folder / "preview.png").is_file())
        self.assertEqual(self.render()["status"], "existing")
        (folder / "terrain.png").unlink()
        self.assertEqual(self.render()["tiles_reused"], 9)
        self.assertTrue((folder / "terrain.png").is_file())
        (folder / "manifest.json").unlink()
        self.assertEqual(self.render()["tiles_reused"], 9)
        new_style = self.render("--shadow", "180")
        self.assertNotEqual(new_style["directory"], resumed["directory"])
        self.assertTrue(new_style["elevation_reused"])
        self.assertEqual(new_style["tiles_rendered"], 9)

    def test_changed_manifest_is_repaired_after_migrating_an_old_marker(self):
        self.write_dem(np.full((12, 16), 400, dtype="float32"))
        directory = Path(self.render()["directory"])
        manifest = directory / "manifest.json"
        original = manifest.read_bytes()
        data = json.loads(original)
        marker = next((self.root / "topoforge/cache/render").rglob("*.published"))
        marker.write_text(data["id"], encoding="ascii")
        self.assertEqual(self.render()["status"], "existing")
        self.assertEqual(marker.read_text().splitlines()[1], hashlib.sha256(original).hexdigest())
        data["images"]["footer_top"] = -1
        manifest.write_text(json.dumps(data))
        recovered = self.render()
        self.assertEqual((recovered["status"], recovered["tiles_reused"]), ("rendered", 9))
        self.assertEqual(manifest.read_bytes(), original)

    def test_bilingual_reports_share_values_and_recover_together(self):
        z = np.full((8, 12), 37.5, dtype="float32")
        z[0, :3] = -9999
        self.write_dem(z, nodata=-9999)
        options = ("--title", "峡谷调查", "--title-en", "Canyon Survey")
        folder = Path(self.render(*options)["directory"])
        manifest = json.loads((folder / "manifest.json").read_text())
        reports = {"report.md": ("Canyon Survey", "report.zh-CN.md"),
                   "report.zh-CN.md": ("峡谷调查", "report.md")}
        for name, (title, companion) in reports.items():
            data = (folder / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), manifest["sha256"][name])
            text = data.decode("utf-8")
            self.assertEqual(text.splitlines()[0], f"# {title}")
            self.assertIn(f"]({companion})", text)
            self.assertIn("96.88%", text)  # 93 valid pixels out of 96
            self.assertIn("37.50", text)
        self.assertIn("meters assumed", (folder / "report.md").read_text())
        self.assertIn("按米处理", (folder / "report.zh-CN.md").read_text())
        (folder / "report.zh-CN.md").unlink()
        self.assertEqual(self.render(*options)["tiles_reused"], 9)
        for name in reports:
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), manifest["sha256"][name])

    def test_png_pair_has_same_map_and_transparency_with_english_footer(self):
        rows, cols = np.mgrid[:140, :65]
        z = (rows + cols * 2).astype("float32")
        z[60:80, 25:40] = -9999
        self.write_dem(z, nodata=-9999)
        fallback = Path(self.render("--title", "峡谷测试")["directory"])
        with Image.open(fallback / "preview.png") as image:
            self.assertEqual(image.info["Title"], "Terrain Relief")
        # An existing localized config remains usable with a new English display name.
        job = self.render("--config", str(fallback / "config.json"), "--title-en", "São Tomé – Valley")
        self.assertEqual(job["tiles_reused"], 9)
        folder = Path(job["directory"])
        info = json.loads((folder / "manifest.json").read_text())
        png = info["png"]
        with Image.open(folder / "terrain.png") as clean, Image.open(folder / "preview.png") as marked:
            self.assertEqual(list(clean.size), png["clean_size"])
            self.assertEqual(max(clean.size), 900)
            self.assertEqual(clean.height, png["footer_top"])
            self.assertGreater(marked.height, clean.height)
            self.assertEqual(marked.info["Title"], "São Tomé – Valley")
            plain = np.array(clean.convert("RGBA"))
            self.assertEqual(plain[clean.height // 2, clean.width // 2, 3], 0)
            np.testing.assert_array_equal(plain, np.array(marked.convert("RGBA").crop(png["map_box"])))
            footer = np.asarray(marked.crop((0, clean.height, marked.width, marked.height)).convert("RGB"))
            self.assertTrue((footer < 80).any())
        scale = info["scale_bar"]
        mpp = info["output"]["ground_pixel_m"][0] * info["output"]["width"] / png["clean_size"][0]
        self.assertAlmostEqual(scale["ground_m_per_display_px"], mpp)
        self.assertLessEqual(abs(scale["bar_px"] * mpp - scale["length_m"]), 0.5 * mpp)
        bad = subprocess.run([sys.executable, str(RUNNER), "render", str(self.source), "--out",
                              str(self.out), "--title-en", "地形测试"], capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("--title-en", bad.stderr)

    def test_optional_formats_keep_the_map_and_signature_separate(self):
        rows, cols = np.mgrid[:79, :110]
        z = (rows**2 / 20 + cols).astype("float32")
        z[17:29, 30:49] = -9999
        self.write_dem(z, nodata=-9999)
        default = self.render("--title-en", "Canyon Study")
        self.assertEqual(set(default["exports"]), {"png"})
        png_dir = Path(default["directory"])
        self.assertFalse(list(png_dir.glob("*.pdf")) + list(png_dir.glob("*.svg")))
        with Image.open(png_dir / "terrain.png") as clean:
            expected = np.asarray(clean.convert("RGBA"))

        options = ("--config", str(png_dir / "config.json"), "--formats", "svg,pdf")
        job = self.render(*options)
        self.assertEqual(job["tiles_reused"], 9)
        folder = Path(job["directory"])
        self.assertFalse(list(folder.glob("*.png")))
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(set(manifest["exports"]), {"pdf", "svg"})
        self.assertNotIn("png", manifest)
        namespace = {"s": "http://www.w3.org/2000/svg"}
        for name in ("terrain", "preview"):
            svg = ET.parse(folder / f"{name}.svg").getroot()
            layers = svg.findall(".//s:image", namespace)
            self.assertEqual(len(layers), 1)
            href = layers[0].get("{http://www.w3.org/1999/xlink}href")
            self.assertTrue(href.startswith("data:image/png;base64,"))
            with Image.open(io.BytesIO(base64.b64decode(href.split(",", 1)[1]))) as embedded:
                actual = np.asarray(embedded.convert("RGBA"))
            np.testing.assert_array_equal(actual, expected)
            mark = svg.find(".//s:g[@id='wordmark']", namespace)
            doc = PdfReader(folder / f"{name}.pdf")
            self.assertEqual(len(doc.pages), 1)
            page = doc.pages[0]
            text = page.extract_text()
            self.assertEqual(len(page.images), 1)
            if name == "terrain":
                self.assertIsNone(mark)
                self.assertFalse(text.strip())
            else:
                self.assertIsNotNone(mark)
                self.assertTrue(any("Allura" in node.get("{http://www.w3.org/1999/xlink}href", "")
                                    for node in mark.iter()))
                self.assertIn("TopaForge", text)
                self.assertIn("Canyon Study", text)
                for phrase in ("Relief 3X", "Light 315°/45°"):
                    self.assertIn(phrase, text.splitlines())
                self.assertRegex(text, r"\d+\.\d{3}° N\s+\d+\.\d{3}° E")
                for obsolete in ("Latitude", "Longitude", "Light azimuth", "Light altitude"):
                    self.assertNotIn(obsolete, text)
                self.assertIsNotNone(svg.find(".//s:g[@id='footer-divider']", namespace))
                scale_group = svg.find(".//s:g[@id='map-scale']", namespace)
                self.assertIsNotNone(scale_group)
                for part in ("scale-bar", "scale-start", "scale-end", "scale-distance"):
                    self.assertIsNotNone(scale_group.find(f".//s:g[@id='{part}']", namespace))
                image_area = manifest["images"]
                units_per_px = float(svg.get("viewBox").split()[2]) / image_area["annotated_size"][0]

                def text_run(element_id):
                    group = svg.find(f".//s:g[@id='{element_id}']/s:g[@transform]", namespace)
                    self.assertIsNotNone(group)
                    pos = re.search(r"translate\(([^ ,]+)[ ,]+([^)]+)\)", group.get("transform"))
                    self.assertIsNotNone(pos)
                    return group, float(pos[1]), float(pos[2])

                _, title_x, title_y = text_run("place-title")
                _, center_x, center_y = text_run("map-center")
                self.assertAlmostEqual(center_x, title_x, places=2)
                self.assertGreater(center_y, title_y)
                scale_x1, scale_y1, scale_x2, scale_y2 = image_area["scale_box"]
                self.assertLess(scale_x2, image_area["divider_x"])
                scale_mid_y = (scale_y1 + scale_y2) / 2 * units_per_px
                last_y = image_area["footer_top"] * units_per_px
                for field in ("relief", "light"):
                    group, x, y = text_run(field + "-value")
                    self.assertGreater(x, center_x)
                    self.assertLess(x, scale_x1 * units_per_px)
                    self.assertGreater(y, last_y)
                    last_y = y
                    glyphs = group.findall(".//s:use", namespace)
                    self.assertTrue(glyphs)
                    self.assertTrue(all("Bold" in g.get("{http://www.w3.org/1999/xlink}href") for g in glyphs))
                    self.assertIn(group.get("style"), (None, "fill: #000000"))
                self.assertLess(text_run("relief-value")[2], scale_mid_y)
                self.assertLess(scale_mid_y, last_y)
            for ext in ("svg", "pdf"):
                f = f"{name}.{ext}"
                self.assertEqual(hashlib.sha256((folder / f).read_bytes()).hexdigest(), manifest["sha256"][f])
        (folder / "preview.svg").unlink()
        resumed = self.render("--config", str(folder / "config.json"), "--formats", "PDF", "svg", "svg")
        self.assertEqual(resumed["directory"], str(folder))
        self.assertEqual(resumed["tiles_reused"], 9)
        for f, digest in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((folder / f).read_bytes()).hexdigest(), digest)
        before_dem = [sys.executable, str(RUNNER), "render", "--format", "pdf", "svg", str(self.source),
                      "--out", str(self.out), "--config", str(folder / "config.json")]
        self.assertEqual(json.loads(subprocess.check_output(before_dem, text=True, cwd=self.root))["status"], "existing")
        invalid = subprocess.run([*before_dem, "--formats", "gif"], capture_output=True, text=True, cwd=self.root)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(len(list(self.out.glob("white-model-*"))), 2)

    def test_roman_example_keeps_period_water_and_marsh_distinct(self):
        data = PROJECT / "examples/ravenna-roman"
        self.source = data / "ravenna-roman-50m.tif"
        preset = data / "water.json"
        self.assertTrue((data / json.loads(preset.read_text())["water_mask"]).is_file())
        result = self.render("--config", preset)
        edition = Path(result["directory"])
        spec = json.loads((edition / "manifest.json").read_text())["color"]["water_plains"]
        self.assertEqual(spec["provider"], "local")
        # Abballe's layers place these sites on a river, in a lagoon, in a marsh, and on unmarked low ground.
        sites = [(733975, 4912275), (749575, 4921675), (741925, 4923825), (746925, 4924375)]
        with rio.open(self.source) as dem, rio.open(edition / result["water_mask"]) as water:
            self.assertEqual(dem.crs.to_epsg(), 25832)
            self.assertEqual((water.crs, water.transform, water.shape), (dem.crs, dem.transform, dem.shape))
            self.assertEqual(water.nodata, 255)
            self.assertEqual([int(sample[0]) for sample in water.sample(sites)], [1, 1, 255, 0])
            self.assertLess(next(dem.sample([sites[-1]]))[0], 0)

    def test_native_resolution_fixtures_render_offline(self):
        data = PROJECT / "examples/yosemite"
        hashes = {}
        for line in (data / "SHA256SUMS").read_text().splitlines():
            checksum, name = line.split()
            hashes[name] = checksum
        widths = []
        for metres, arcseconds, epsg in ((10, 1 / 3, 4269), (30, 1, 4326), (90, 3, 4326)):
            with self.subTest(metres=metres):
                self.source = data / f"yosemite-{metres}m.tif"
                self.assertEqual(hashes[self.source.name], hashlib.sha256(self.source.read_bytes()).hexdigest())
                with rio.open(self.source) as dem:
                    np.testing.assert_allclose(dem.res, [arcseconds / 3600] * 2, rtol=1e-7)
                    np.testing.assert_allclose(dem.bounds,
                        [-119.615417, 37.722083, -119.515417, 37.782083], rtol=0, atol=0.00005)
                    self.assertEqual(dem.crs.to_epsg(), epsg)
                    self.assertEqual(dem.units, ("m",))
                folder = Path(self.render("--target-crs", "EPSG:3857", "--title-en", "Yosemite Valley")["directory"])
                with rio.open(folder / "white-model.tif") as shaded:
                    widths.append(shaded.width)
                    self.assertEqual(shaded.crs.to_epsg(), 3857)
                    self.assertGreater(np.ptp(shaded.read(1)), 20)
                with Image.open(folder / "terrain.png") as clean, Image.open(folder / "preview.png") as marked:
                    self.assertEqual(clean.width, marked.width)
                    self.assertTrue(clean.info["Source"].startswith("https://"))
                    self.assertEqual(clean.info["Credit"], marked.info["Credit"])
                    np.testing.assert_array_equal(np.asarray(clean.convert("RGB")),
                        np.asarray(marked.crop((0, 0, clean.width, clean.height)).convert("RGB")))
        self.assertGreater(widths[0], widths[1])
        self.assertGreater(widths[1], widths[2])


if __name__ == "__main__":
    unittest.main()
