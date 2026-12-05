"""Sample the prepared elevation grid and pass an editable surface to local Blender."""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio as rio
from .workspace import BUNDLE


FILENAME = "terrain.blend"
SCENE_SCRIPT = BUNDLE / "integrations/blender/scene.py"
CAMERA_SCRIPT = BUNDLE / "integrations/blender/camera_view.py"


def runtime(override=None):
    requested = override or os.environ.get("TOPOFORGE_BLENDER")
    if requested:
        path = Path(requested).expanduser()
        if path.suffix.lower() == ".app":
            path = path / "Contents/MacOS/Blender"
        binary = shutil.which(str(path)) if not path.is_file() else str(path.resolve())
    else:
        binary = shutil.which("blender")
        if not binary and sys.platform == "darwin":
            candidates = (Path("/Applications/Blender.app"), Path.home() / "Applications/Blender.app")
            binary = next((str(p / "Contents/MacOS/Blender") for p in candidates
                           if (p / "Contents/MacOS/Blender").is_file()), None)
        if not binary and os.name == "nt":
            foundation = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
            choices = sorted(foundation.glob("Blender */blender.exe"), reverse=True)
            binary = str(choices[0]) if choices else None
    if not binary:
        raise ValueError("找不到 Blender。请安装 Blender，或用 --blender-exe / TOPOFORGE_BLENDER 指定可执行文件。")
    process = subprocess.run([binary, "--version"], capture_output=True, encoding="utf-8", errors="replace")
    match = re.search(r"^Blender (\d+\.\d+(?:\.\d+)?[^\r\n]*)", process.stdout, re.MULTILINE)
    if process.returncode or not match:
        raise ValueError(f"无法从 {binary} 读取 Blender 版本，请检查 --blender-exe。")
    return binary, match[1].strip()


def face_intervals(nodes, start, stop):
    """Mesh faces touching this block; closed node intervals include shared edges."""
    first = max(0, int(nodes.searchsorted(start, side="left")) - 1)
    end = min(nodes.size - 1, int(nodes.searchsorted(stop - 1, side="right")))
    edges = nodes[first:end + 1] - start
    return slice(first, end), np.maximum(edges[:-1], 0), np.minimum(edges[1:] + 1, stop - start)


def exclude_missing(faces, rows, cols, top, left, missing):
    if not missing.any():
        return
    row_slice, y0, y1 = face_intervals(rows, top, top + missing.shape[0])
    col_slice, x0, x1 = face_intervals(cols, left, left + missing.shape[1])
    if missing.all():
        faces[row_slice, col_slice] = False
        return
    # A block-local summed-area table also catches holes between decimated vertices.
    sums = np.zeros((missing.shape[0] + 1, missing.shape[1] + 1), dtype="int32")
    sums[1:, 1:] = missing.cumsum(axis=0, dtype="int32").cumsum(axis=1, dtype="int32")
    counts = (sums[np.ix_(y1, x1)] - sums[np.ix_(y0, x1)]
              - sums[np.ix_(y1, x0)] + sums[np.ix_(y0, x0)])
    faces[row_slice, col_slice] &= counts == 0


def sample_mesh(dem_path, long_edge):
    with rio.open(dem_path) as dem:
        if min(dem.shape) < 2:
            raise ValueError("Blender 地形表面至少需要两行和两列高程像元。")
        longest = max(dem.shape)
        fraction = (min(long_edge, longest) - 1) / (longest - 1)
        nr, nc = (max(2, 1 + round((n - 1) * fraction)) for n in dem.shape)
        if (nr - 1) * (nc - 1) * 4 > np.iinfo(np.int32).max:
            raise ValueError("网格超过 Blender 面角索引范围，请减小 --mesh-long-edge。")
        rows = np.rint(np.linspace(0, dem.height - 1, nr)).astype("int64")
        cols = np.rint(np.linspace(0, dem.width - 1, nc)).astype("int64")
        z = np.full((nr, nc), np.nan, dtype="float32")
        faces = np.ones((nr - 1, nc - 1), dtype=bool)
        for _, window in dem.block_windows(1):
            left, top, w, h = map(int, window.flatten())
            a, b = rows.searchsorted([top, top + h])
            c, d = cols.searchsorted([left, left + w])
            block = dem.read(1, window=window)
            z[a:b, c:d] = block[np.ix_(rows[a:b] - top, cols[c:d] - left)]
            exclude_missing(faces, rows, cols, top, left, ~np.isfinite(block))
        if not faces.any():
            raise ValueError("采样后没有连续的有效地形面。请提高 --mesh-long-edge 或裁切到有效区域。")
        used = np.zeros(z.shape, dtype=bool)
        for corners in (used[:-1, :-1], used[1:, :-1], used[1:, 1:], used[:-1, 1:]):
            corners |= faces
        r, c = np.nonzero(used)
        ids = np.empty(z.shape, dtype="int32")
        ids[used] = np.arange(len(r), dtype="int32")
        # Northwest -> southwest -> southeast -> northeast gives upward normals.
        quads = np.column_stack([corner[faces] for corner in
                                 (ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:])])
        elevation = z[used]
        base = float(elevation.min())
        origin_x = dem.transform.c + dem.width * dem.transform.a / 2
        origin_y = dem.transform.f + dem.height * dem.transform.e / 2
        coords = np.empty((len(r), 3), dtype="float32")
        coords[:, 0] = (cols[c] + 0.5 - dem.width / 2) * dem.transform.a
        coords[:, 1] = (rows[r] + 0.5 - dem.height / 2) * dem.transform.e
        coords[:, 2] = elevation.astype("float64") - base
        geometry = dict(crs=dem.crs.to_string(), crs_wkt=dem.crs.to_wkt(),
                        origin_m=[origin_x, origin_y, base], source_shape=list(dem.shape),
                        grid_transform=list(dem.transform)[:6],
                        sample_shape=[nr, nc], vertices=len(coords), quads=len(quads),
                        elevation_range_m=[base, float(elevation.max())])
    return coords, quads, elevation, geometry


def run_job(binary, script, work, *, scene=None, destination=None):
    args = [binary, "--background", "--factory-startup", "--disable-autoexec"]
    if scene is not None:
        args.append(str(scene))
    args.extend(["--python-exit-code", "1", "--python", str(script), "--", str(work)])
    if destination is not None:
        args.append(str(destination))
    proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError(f"Blender 导出失败（退出码 {proc.returncode}）。\n{proc.stdout[-2200:]}")


def collect_view(work, image):
    camera = json.loads((work / "view.json").read_text(encoding="utf-8"))
    (work / "camera.png").replace(image)
    return camera


def saved_view(scene, image, blender, cfg, scene_hash):
    from .terrain import file_hash

    scene = scene.expanduser().resolve()
    with tempfile.TemporaryDirectory(dir=image.parent, prefix=".camera-") as temp:
        work = Path(temp)
        settings = {k: cfg[k] for k in ("view", "object", "azimuth", "altitude", "z_factor")}
        settings["long_edge"] = cfg["png_long_edge"]
        (work / "request.json").write_text(json.dumps(settings, allow_nan=False), encoding="utf-8")
        run_job(blender[0], CAMERA_SCRIPT, work, scene=scene)
        if file_hash(scene) != scene_hash:
            raise ValueError("渲染期间输入 .blend 已更改，请使用保存后的模型重试。")
        return collect_view(work, image)


def export(dem_path, destination, blender, cfg, info, source_hash, style=None, unlit=None,
           material_mask=None, view_image=None):
    binary, version = blender
    vertices, quads, elevation, meta = sample_mesh(dem_path, cfg["mesh_long_edge"])
    height = (meta["elevation_range_m"][1] - meta["origin_m"][2]) * cfg["z_factor"]
    if not math.isfinite(height) or max(cfg["z_factor"], height) > float(np.finfo(np.float32).max):
        raise ValueError("垂直夸张超出 Blender 浮点坐标范围。")
    meta.update(file=FILENAME, blender_version=version, source=info["name"], source_sha256=source_hash,
                title=cfg["title"],
                map_scene="TopoForge Map", map_long_edge=cfg["png_long_edge"],
                z_factor=cfg["z_factor"], azimuth=cfg["azimuth"], altitude=cfg["altitude"],
                credit=cfg["credit"], source_url=cfg["source_url"])
    with tempfile.TemporaryDirectory(dir=(destination or view_image).parent, prefix=".blender-") as temp:
        work = Path(temp)
        if style:
            meta["color"] = style
        if unlit or material_mask:
            from . import plate
            from . import terrain
            for raster, filename in ((unlit, "imagery.png"), (material_mask, "water-plains.png")):
                if raster:
                    with rio.open(raster) as source:
                        grid = terrain.Grid.from_dataset(source)
                    plate.terrain_image(raster, grid, cfg["png_long_edge"]).save(work / filename)
        np.savez(work / "mesh.npz", vertices=vertices, quads=quads, elevations=elevation)
        settings = dict(meta, view=cfg["view"])
        (work / "model.json").write_text(json.dumps(settings, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        run_job(binary, SCENE_SCRIPT, work, destination=destination)
        if destination and (not destination.is_file() or destination.stat().st_size == 0):
            raise ValueError("Blender 没有写出地形模型。")
        if view_image:
            meta["view"] = collect_view(work, view_image)
    return meta


def report(model, chinese):
    rows, cols = model["sample_shape"]
    origin = ", ".join(f"{v:.3f}" for v in model["origin_m"])
    if chinese:
        return (f"## Blender 地形模型\n\n[打开可编辑场景](terrain.blend)。"
                f"采样网格为 {cols} × {rows}，保留 {model['vertices']:,} 个顶点、{model['quads']:,} 个四边形。"
                f"XY 使用 {model['crs']} 的投影米，局部原点（东、北、高程，米）为 {origin}。"
                f"`Terrain` 的 Z 缩放为 {model['z_factor']:g}，顶点属性 `elevation_m` 保存未夸张的高程。"
                "跨越缺测像元的面已留空。场景包含地形材质、太阳光和正交相机。")
    return (f"## Blender terrain model\n\n[Open the editable scene](terrain.blend). "
            f"The {cols} × {rows} sample grid produced {model['vertices']:,} vertices and {model['quads']:,} quads. "
            f"XY uses projected meters in {model['crs']}. The local origin (easting, northing, elevation in meters) "
            f"is {origin}. The Z scale of `Terrain` is {model['z_factor']:g}. The point attribute `elevation_m` "
            "stores unexaggerated heights. Faces spanning missing elevations are omitted. "
            "The scene includes a terrain material, sun and orthographic camera.")
