"""Georeference Blender's orthographic surface, direct-light and visibility samples."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import rasterio as rio
from filelock import FileLock
from pyproj import CRS

from . import blender_export
from . import terrain
from .workspace import BUNDLE
SCRIPT = BUNDLE / "integrations/blender/rays.py"
SHADOW = "cast-shadow.tif"
SCENE_LIGHT = ("azimuth", "altitude", "z_factor")


def light_cache(folder, settings):
    # Blender stores object scale in single precision. Use the effective value on config replay.
    angles = (float(settings["azimuth"]), float(settings["altitude"]), float(np.float32(settings["z_factor"])))
    variant = hashlib.sha256(json.dumps(angles).encode()).hexdigest()[:24]
    return folder / variant / "surface.tif", folder / variant / "scene.json"


def checked_grid(spec):
    crs = rio.CRS.from_user_input(spec["crs"])
    axes = CRS.from_wkt(crs.to_wkt()).axis_info
    t = rio.Affine(*spec["transform"])
    if (not crs.is_projected or len(axes) < 2 or any(not np.isclose(ax.unit_conversion_factor, 1)
            for ax in axes[:2]) or t.b != 0 or t.d != 0 or not t.a > 0 > t.e
            or min(spec["width"], spec["height"]) <= 0):
        raise ValueError("模型地图需要北向、以米为单位的投影网格。")
    return terrain.Grid(crs, t, spec["width"], spec["height"])


def bake(scene, workspace, options, binary_override):
    scene = scene.expanduser().resolve()
    if not scene.is_file() or scene.suffix.lower() != ".blend":
        raise ValueError("from-blend 需要本地 .blend 地形场景。")
    explicit = options.pop("reference")
    reference = Path(explicit) if explicit else scene.parent / "white-model.tif"
    if reference.is_file():
        with rio.open(reference) as ref:
            frame = dict(crs=ref.crs.to_wkt() if ref.crs else "", width=ref.width, height=ref.height,
                         transform=list(ref.transform)[:6])
        if explicit:
            checked_grid(frame)
        options["grid" if explicit else "fallback_grid"] = frame
    binary, version = blender_export.runtime(binary_override)
    digest = terrain.file_hash(scene)
    frame_options = {k: v for k, v in options.items() if k not in SCENE_LIGHT}
    signature = [digest, version, frame_options, terrain.file_hash(SCRIPT), terrain.file_hash(__file__)]
    key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    cache = workspace.cache / ("rays-" + key[:24])
    cache.mkdir(parents=True, exist_ok=True)
    defaults_file = cache / "scene-defaults.json"
    with FileLock(str(cache / "trace.lock")):
        if terrain.cache_hit(defaults_file):
            settings = json.loads(defaults_file.read_text())
            settings.update({k: options[k] for k in SCENE_LIGHT if options[k] is not None})
            surface, receipt = light_cache(cache, settings)
            if terrain.cache_hit(surface) and terrain.cache_hit(receipt):
                return surface, json.loads(receipt.read_text())
        with tempfile.TemporaryDirectory(dir=workspace.scratch, prefix="blender-rays-") as temp:
            work = Path(temp)
            (work / "request.json").write_text(json.dumps(options), encoding="utf-8")
            cmd = [binary, "-b", "--factory-startup", "--disable-autoexec", str(scene),
                   "--python-exit-code", "1", "--python", str(SCRIPT), "--", str(work)]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  encoding="utf-8", errors="replace")
            if proc.returncode or not (work / "scene.json").is_file():
                raise ValueError(f"Blender 模型阴影计算失败。\n{proc.stdout[-2000:]}")
            meta = json.loads((work / "scene.json").read_text())
            if terrain.file_hash(scene) != digest:
                raise ValueError("计算期间输入 .blend 已更改，请使用保存后的模型重试。")
            surface, receipt = light_cache(cache, meta)
            surface.parent.mkdir(exist_ok=True)
            grid = checked_grid(meta["grid"])
            if grid.crs != rio.CRS.from_wkt(meta["crs_wkt"]):
                raise ValueError("参考栅格的投影与模型不同。请选择模型原投影的栅格。")
            layers = np.load(work / "layers.npy", mmap_mode="r", allow_pickle=False)
            valid = 0
            try:
                with terrain.atomic_file(surface) as partial:
                    with rio.open(partial, "w", **grid.profile("float32", 3, np.nan)) as dst:
                        for _, win in dst.block_windows(1):
                            rows, cols = win.toslices()
                            data = layers[:, rows, cols].copy()
                            valid += int(np.isfinite(data[0]).sum())
                            dst.write(data, window=win)
                        dst.set_band_unit(1, "m")
                        dst.update_tags(TIFFTAG_COPYRIGHT=meta["credit"], SOURCE_URL=meta["source_url"])
                    if not valid:
                        raise ValueError("参考栅格内没有地形面，请核对模型位置及地图范围。")
            finally:
                del layers
            meta.update(scene_sha256=digest, blender_version=version, valid_pixels=valid)
            with terrain.atomic_file(receipt) as partial:
                partial.write_text(json.dumps(meta, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            terrain.seal_cache(surface)
            terrain.seal_cache(receipt)
            with terrain.atomic_file(defaults_file) as partial:
                partial.write_text(json.dumps(meta["scene_defaults"]), encoding="utf-8")
            terrain.seal_cache(defaults_file)
    return surface, meta


def write_shadow(surface, destination, grid, credit):
    count = 0
    with rio.open(surface) as src, rio.open(destination, "w", **grid.profile("uint8", 1, 255)) as dst:
        dst.set_band_description(1, "Sun visibility: 0 = clear, 1 = terrain blocks sun, 255 = no surface")
        dst.update_tags(TIFFTAG_COPYRIGHT=credit)
        for _, win in dst.block_windows(1):
            values = src.read(3, window=win)
            count += int(np.count_nonzero(values == 1))
            dst.write(np.where(np.isfinite(values), values, 255).astype("uint8"), 1, window=win)
    return count
