"""Mapped surface water and a two-scale, unexaggerated slope tint for plains."""

import json
import math
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.transform import array_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from . import terrain
FILENAME = "water-mask.tif"
BUCKET = "https://esa-worldcover.s3.eu-central-1.amazonaws.com"
GRID_URL = BUCKET + "/esa_worldcover_grid.geojson"
RECORD = "https://doi.org/10.5281/zenodo.7254221"
CREDIT = "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"


def source(path, grid):
    if path:
        with rio.open(path) as src:
            if not src.crs or src.count != 1 or np.dtype(src.dtypes[0]).kind not in "ui":
                raise ValueError("水体掩膜需要带坐标系的单波段整数栅格，0 为陆地，1 为水体，255 为未知。")
            return dict(provider="local", source=Path(path).name, credit=src.tags().get("TIFFTAG_COPYRIGHT", ""),
                        url=src.tags().get("SOURCE_URL", ""), sha256={Path(f).name: terrain.file_hash(f) for f in src.files})
    bounds = array_bounds(grid.height, grid.width, grid.transform)
    west, south, east, north = transform_bounds(grid.crs, 4326, *bounds, densify_pts=41)
    if not all(map(math.isfinite, (west, south, east, north))):
        raise ValueError("无法确定水体查询范围，请检查输出网格或使用同投影的本地掩膜。")
    spans = [(west, east)] if west <= east else [(west, 180), (-180, east)]
    ids = []
    for left, right in spans:
        for lat in range(3 * math.floor(max(-90, south) / 3), min(90, math.ceil(north)), 3):
            for lon in range(3 * math.floor(max(-180, left) / 3), min(180, math.ceil(right)), 3):
                ids.append(f"{'N' if lat >= 0 else 'S'}{abs(lat):02}{'E' if lon >= 0 else 'W'}{abs(lon):03}")
    return dict(provider="worldcover", source="ESA WorldCover 2021 v200, class 80", credit=CREDIT, url=RECORD,
                tiles=sorted(set(ids)))


def catalog_tiles(cache):
    path = cache / "worldcover-2021-grid.json"
    if not terrain.cache_hit(path):
        with urlopen(GRID_URL, timeout=45) as response:
            features = json.load(response)["features"]
        tiles = sorted({item["properties"]["ll_tile"] for item in features})
        with terrain.atomic_file(path) as part:
            part.write_text(json.dumps(tiles), encoding="utf-8")
        terrain.seal_cache(path)
    return set(json.loads(path.read_text(encoding="utf-8")))


def copy_classes(dst, src, worldcover):
    bounds = transform_bounds(src.crs, dst.crs, *src.bounds, densify_pts=41)
    if all(map(math.isfinite, bounds)) and bounds[0] < bounds[2] and bounds[1] < bounds[3]:
        window = from_bounds(*bounds, dst.transform)
    else:
        window = Window(0, 0, dst.width, dst.height)
    left, top = max(0, math.floor(window.col_off)), max(0, math.floor(window.row_off))
    right = min(dst.width, math.ceil(window.col_off + window.width))
    bottom = min(dst.height, math.ceil(window.row_off + window.height))
    if left >= right or top >= bottom:
        return
    # Let GDAL use the dataset validity mask for alpha. Test raw NoData separately
    # because GDAL otherwise prefers a declared NoData value over an internal mask.
    with WarpedVRT(src, crs=dst.crs, transform=dst.transform, width=dst.width, height=dst.height,
                   resampling=Resampling.nearest, src_nodata=None, add_alpha=True) as aligned:
        for win in terrain.windows(Window(left, top, right-left, bottom-top), size=1024):
            labels, alpha = aligned.read([1, aligned.count], window=win)
            recognized = np.isin(labels, (10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100)) if worldcover else labels != 255
            valid = (alpha != 0) & recognized
            if src.nodata is not None:
                valid &= labels != src.nodata
            if not worldcover and np.any(valid & (labels != 0) & (labels != 1)):
                raise ValueError("水体掩膜只接受 0（陆地）、1（水体）、255 或 NoData（未知）。")
            if valid.any():
                pixels = dst.read(1, window=win)
                pixels[valid] = labels[valid] == (80 if worldcover else 1)
                dst.write(pixels, 1, window=win)


def prepare(target, cache, spec, path, grid):
    """The render lock protects this grid-specific mask and the shared tile index."""
    if not terrain.cache_hit(target):
        used = []
        with terrain.atomic_file(target) as part, rio.open(part, "w+", **grid.profile("uint8", 1, 255)) as dst:
            if path:
                with rio.open(path) as src:
                    copy_classes(dst, src, False)
            else:
                try:
                    available = catalog_tiles(cache)
                    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="60", GDAL_HTTP_MAX_RETRY="2"):
                        for tile in spec["tiles"]:
                            if tile in available:
                                url = f"{BUCKET}/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
                                with rio.open(url) as src:
                                    copy_classes(dst, src, True)
                                used.append(tile)
                except (OSError, rio.errors.RasterioError) as exc:
                    raise ValueError(f"无法读取 ESA WorldCover。也可以用 --water-mask 提供本地水体掩膜。{exc}") from exc
            dst.set_band_description(1, "0 land, 1 water, 255 unknown")
            dst.update_tags(TIFFTAG_COPYRIGHT=spec["credit"], SOURCE_URL=spec["url"], SOURCE=spec["source"],
                            WORLDCOVER_TILES=" ".join(used))
        terrain.seal_cache(target)
    with rio.open(target) as mask:
        if spec["provider"] == "worldcover":
            spec["tiles"] = mask.tags().get("WORLDCOVER_TILES", "").split()
    return target


def plain_weight(dem, win, spacing, offsets, slope_limit):
    """Estimate local slope and the steepest rise or drop toward eight nearby samples."""
    x, y, w, h = map(int, win.flatten())
    dx, dy = (s[y:y+h, None].astype("float32") for s in spacing)
    rx, ry = offsets
    # Read only the needed windows for very fine DEMs, where the radius can span thousands of cells.
    block = None
    if rx <= w and ry <= h:
        at_edge = x < rx or y < ry or x + w + rx > dem.width or y + h + ry > dem.height
        block = dem.read(1, window=Window(x-rx, y-ry, w+2*rx, h+2*ry), boundless=at_edge, fill_value=np.nan)

    def shifted(i, j):
        if block is not None:
            return block[ry+j:ry+j+h, rx+i:rx+i+w]
        return dem.read(1, window=Window(x+i, y+j, w, h), boundless=True, fill_value=np.nan)

    z = shifted(0, 0)
    left, right, up, down = (shifted(i, j) for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1)))
    local_support = (np.isfinite(left) | np.isfinite(right)) & (np.isfinite(up) | np.isfinite(down))
    grade = np.hypot(terrain.difference(left, z, right) / dx, terrain.difference(up, z, down) / dy)
    broad_support = np.zeros(z.shape, dtype=bool)
    qx, qy = max(1, round(rx / math.sqrt(2))), max(1, round(ry / math.sqrt(2)))
    for i, j in ((-rx, 0), (rx, 0), (0, -ry), (0, ry), (-qx, -qy), (qx, -qy), (-qx, qy), (qx, qy)):
        neighbor = shifted(i, j)
        broad_support |= np.isfinite(neighbor)
        grade = np.fmax(grade, np.abs(neighbor - z) / np.hypot(i * dx, j * dy))
    angle = np.rad2deg(np.arctan(grade))
    fade = np.clip((slope_limit - angle) / (.5 * slope_limit), 0, 1)
    return np.where(local_support & broad_support & np.isfinite(z), fade * fade * (3 - 2 * fade), 0)
