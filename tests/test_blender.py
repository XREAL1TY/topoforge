"""Geometry, native scene and opt-in regressions for Blender export."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.transform import from_origin


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/topoforge/scripts"
sys.path.insert(0, str(SCRIPTS.parent / "src"))
from topoforge import blender_export


def write_grid(path, z, transform, nodata):
    with rio.open(path, "w", driver="GTiff", crs="EPSG:32649", width=z.shape[1], height=z.shape[0],
                  count=1, dtype=z.dtype, nodata=nodata, transform=transform,
                  tiled=True, blockxsize=128, blockysize=128) as dst:
        dst.write(z, 1)


class BlenderExportTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.dem = self.root / "elevation sample.tif"
        self.out = self.root / "topoforge" / "model editions"

    def run_cli(self, *args, env=None, success=True):
        cmd = [sys.executable, str(SCRIPTS / "render.py"), "render", str(self.dem), "--out", str(self.out),
               "--target-crs", "source", "--long-edge", "640", *args]
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=self.root, timeout=120)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_blockwise_decimation_matches_full_mask(self):
        y, x = np.mgrid[:311, :521]
        z = (10 + 0.5 * x - 1.25 * y).astype("float32")
        z[127:130, 255:259] = np.nan
        z[256:, :128] = np.nan
        z[0, -1] = np.nan
        transform = from_origin(500000, 4000000, 30, 45)
        write_grid(self.dem, z, transform, np.nan)
        points, quads, elevation, meta = blender_export.sample_mesh(self.dem, 10)
        nr, nc = meta["sample_shape"]
        rows = np.rint(np.linspace(0, z.shape[0] - 1, nr)).astype(int)
        cols = np.rint(np.linspace(0, z.shape[1] - 1, nc)).astype(int)
        self.assertEqual(nc, 10)
        expected = set()
        for i, j in np.ndindex(nr - 1, nc - 1):
            north, south = int(rows[i]), int(rows[i + 1])
            west, east = int(cols[j]), int(cols[j + 1])
            if np.isfinite(z[north:south + 1, west:east + 1]).all():
                expected.add(((north, west), (south, west), (south, east), (north, east)))
        ox, oy, oz = meta["origin_m"]
        jj = np.rint((ox + points[:, 0] - transform.c) / transform.a - 0.5).astype(int)
        ii = np.rint((oy + points[:, 1] - transform.f) / transform.e - 0.5).astype(int)
        np.testing.assert_array_equal(elevation, z[ii, jj])
        np.testing.assert_allclose(points[:, 2] + oz, elevation)
        actual = {tuple((int(ii[index]), int(jj[index])) for index in face) for face in quads}
        self.assertEqual(actual, expected)
        self.assertEqual(np.unique(quads).size, len(points))
        with self.assertRaisesRegex(ValueError, "有效地形面"):
            blender_export.sample_mesh(self.dem, 2)

    def test_default_and_explicit_disable_work_without_blender(self):
        write_grid(self.dem, np.ones((4, 5), dtype="float32"), from_origin(500000, 4000000, 30, 30), np.nan)
        env = dict(os.environ, TOPOFORGE_BLENDER=str(self.root / "missing executable"))
        default = self.run_cli(env=env)
        self.assertNotIn("model", default)
        self.assertNotIn("view_exports", default)
        folder = Path(default["directory"])
        self.assertFalse((folder / "terrain.blend").exists())
        self.assertNotIn("model", json.loads((folder / "manifest.json").read_text()))
        settings = self.root / "with-model.json"
        settings.write_text('{"blender": true}')
        disabled = self.run_cli("--config", str(settings), "--no-blender", env=env)
        self.assertEqual(disabled["status"], "existing")
        self.assertIn("Blender", self.run_cli("--config", str(settings), env=env, success=False))
        self.assertIn("mesh_long_edge", self.run_cli("--mesh-long-edge", "1", env=env, success=False))
        for angles in (("-1", "30"), ("45", "91"), ("nan", "35")):
            self.assertIn("view", self.run_cli("--view", *angles, env=env, success=False))
        self.assertIn("Blender", self.run_cli("--view", "225", "35", env=env, success=False))
        self.assertEqual(len(list(self.out.glob("white-model-*"))), 1)

    def test_native_scene_roundtrip_and_edit_preservation(self):
        try:
            binary, _ = blender_export.runtime()
        except (OSError, ValueError) as error:
            self.skipTest(str(error))
        y, x = np.mgrid[:7, :7]
        z = (5 * x + 3 * y - 100).astype("int16")
        z[1, 1] = -9999  # Inside one coarse cell, away from every sampled vertex.
        write_grid(self.dem, z, from_origin(500000, 4000000, 30, 45), -9999)
        with rio.open(self.dem, "r+") as source:
            source.scales, source.offsets = (2.0,), (10.0,)
            source.set_band_unit(1, "ft")
        opts = ("--blender", "--mesh-long-edge", "4", "--z-factor", "2.5", "--azimuth", "90", "--altitude", "30")
        job = self.run_cli(*opts)
        folder = Path(job["directory"])
        model = folder / job["model"]
        receipt = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(), receipt["sha256"]["terrain.blend"])
        self.assertEqual(self.run_cli("--config", str(folder / "config.json"))["status"], "existing")
        # Open the saved artifact in a fresh Blender process, inspect real datablocks,
        # then save an intentional edit where a user would normally make it.
        probe = self.root / "inspect_and_edit.py"
        probe.write_text("""import bpy,json
s=bpy.context.scene
o=next(ob for ob in s.objects if ob.type=='MESH')
m=o.data
v=[[list(p.co),a.value] for p,a in zip(m.vertices,m.attributes['elevation_m'].data)]
sun=s.objects['Terrain sun']
from mathutils import Vector
light=list(sun.rotation_euler.to_quaternion() @ Vector((0,0,1)))
print('CHECK '+json.dumps(dict(points=v,faces=[list(f.vertices) for f in m.polygons],
    upwards=all(f.normal.z>0 for f in m.polygons),origin=list(o['origin_m']),crs=o['crs'],
    scale=o.scale.z,units=s.unit_settings.system,camera=s.camera.data.type,light=light,
    material=m.materials[0].name,attribute=m.attributes['elevation_m'].domain)))
o['user_edit']='retain this'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True,check_existing=False)
""", encoding="utf-8")
        check = subprocess.run([binary, "--background", "--factory-startup", "--disable-autoexec", str(model),
                                "--python-exit-code", "1", "--python", str(probe)],
                               capture_output=True, text=True, cwd=self.root, timeout=90)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        data = json.loads(next(l[6:] for l in check.stdout.splitlines() if l.startswith("CHECK ")))
        self.assertTrue(data["upwards"])
        self.assertEqual((len(data["points"]), len(data["faces"])), (15, 8))
        self.assertTrue(all(len(f) == 4 for f in data["faces"]))
        self.assertEqual((data["scale"], data["crs"], data["units"]), (2.5, "EPSG:32649", "METRIC"))
        self.assertEqual((data["camera"], data["material"], data["attribute"]), ("ORTHO", "White clay", "POINT"))
        np.testing.assert_allclose(data["light"], [np.sqrt(0.75), 0, 0.5], atol=1e-5)
        ox, oy, oz = data["origin"]
        for (vx, vy, vz), height in data["points"]:
            col = round((ox + vx - 500000) / 30 - 0.5)
            row = round((4000000 - oy - vy) / 45 - 0.5)
            self.assertIn(col, (0, 2, 4, 6))
            self.assertIn(row, (0, 2, 4, 6))
            self.assertAlmostEqual(vz + oz, (float(z[row, col]) * 2 + 10) * 0.3048, places=4)
            self.assertAlmostEqual(height, vz + oz, places=4)
        edited_hash = hashlib.sha256(model.read_bytes()).hexdigest()
        self.assertNotEqual(edited_hash, receipt["sha256"]["terrain.blend"])
        fresh = self.run_cli(*opts)
        self.assertNotEqual(fresh["directory"], str(folder))
        self.assertEqual(fresh["tiles_reused"], receipt["tile_count"])
        self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(), edited_hash)
        self.assertEqual(self.run_cli(*opts)["directory"], fresh["directory"])

    def test_many_elevation_bands_remain_editable_in_blender(self):
        try:
            binary, _ = blender_export.runtime()
        except (OSError, ValueError) as exc:
            self.skipTest(str(exc))
        write_grid(self.dem, np.arange(40, dtype="float32").reshape(5, 8), from_origin(500000, 4000000, 30, 30), None)
        levels = [[i*i - 10, f"#{i*7:02X}8040"] for i in range(35)]
        preset = self.root / "bands.json"
        preset.write_text(json.dumps({"color_stops": levels, "color_mode": "bands"}))
        folder = Path(self.run_cli("--config", str(preset), "--blender")["directory"])
        probe = ("import bpy,json; nodes=bpy.data.objects['Terrain'].active_material.node_tree.nodes; "
                 "print('RAMPS '+json.dumps([(n.color_ramp.interpolation,len(n.color_ramp.elements),"
                 "n.inputs[0].links[0].from_node.inputs['From Min'].default_value,"
                 "n.inputs[0].links[0].from_node.inputs['From Max'].default_value) "
                 "for n in nodes if n.type=='VALTORGB']))")
        result = subprocess.run([binary, "-b", "--factory-startup", "--disable-autoexec", str(folder / "terrain.blend"),
                                 "--python-exit-code", "1", "--python-expr", probe], check=True,
                                capture_output=True, text=True)
        ramps = json.loads(next(s[6:] for s in result.stdout.splitlines() if s.startswith("RAMPS ")))
        self.assertEqual(ramps, [["CONSTANT", 32, levels[0][0], levels[31][0]],
                                 ["CONSTANT", 4, levels[31][0], levels[-1][0]]])


if __name__ == "__main__":
    unittest.main()
