"""Windowed DEM preparation, illumination and mosaicking."""

import hashlib
import math
import os
import tempfile
from pathlib import Path
from concurrent.futures import CancelledError
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
import rasterio as rio
from pyproj import CRS, Geod, Transformer
from rasterio.enums import ColorInterp, Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import reproject
from rasterio.windows import Window, transform as window_transform

from .options import RESAMPLING

def file_hash(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def atomic_file(path):
    """All writers of a given path are serialized by the job lock."""
    fd, name = tempfile.mkstemp(dir=path.parent, prefix="." + path.stem + "-", suffix=path.suffix)
    os.close(fd)
    partial = Path(name)
    try:
        yield partial
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


def cache_hit(path):
    receipt = path.with_suffix(".sha256")
    return (path.is_file() and receipt.is_file()
            and receipt.read_bytes().strip() == file_hash(path).encode())


def seal_cache(path):
    with atomic_file(path.with_suffix(".sha256")) as partial:
        partial.write_text(file_hash(path) + "\n", encoding="ascii")


UNIT_METRES = {"m": 1.0, "ft": 0.3048, "us-ft": 1200 / 3937}
ELEVATION_RESAMPLING = {name: Resampling[name] for name in RESAMPLING}
UNIT_ALIASES = {
    "m": "m", "meter": "m", "meters": "m", "metre": "m", "metres": "m",
    "ft": "ft", "foot": "ft", "feet": "ft", "international foot": "ft",
    "us-ft": "us-ft", "ftus": "us-ft", "us survey foot": "us-ft",
    "us survey feet": "us-ft", "foot_us": "us-ft",
}


def inspect_dem(src, band=None):
    if src.driver != "GTiff":
        raise ValueError("输入需要是含高程波段的 GeoTIFF。")
    if not src.crs:
        raise ValueError("DEM 缺少坐标系。请用数据提供方的 CRS 为输入副本补全地理参考。")
    if not np.isfinite(tuple(src.transform)).all() or src.transform.determinant == 0:
        raise ValueError("输入栅格的仿射变换无效。")
    if band is None:
        candidates = [i for i, color in zip(src.indexes, src.colorinterp)
                      if color != ColorInterp.alpha]
        if len(candidates) != 1:
            raise ValueError("该文件有多个波段，请用 --band 指定包含高程的波段编号。")
        band = candidates[0]
    if band not in src.indexes or np.dtype(src.dtypes[band - 1]).kind not in "uif":
        raise ValueError("请选择文件中存在的实数高程波段。")
    nodata = src.nodatavals[band - 1]
    x1, y1, x2, y2 = src.bounds
    return {
        "crs": src.crs.to_string(), "width": src.width, "height": src.height,
        "bounds": [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)],
        "transform": list(src.transform)[:6],
        "pixel_size": list(src.res), "band": band, "band_count": src.count,
        "dtype": src.dtypes[band - 1], "unit": src.units[band - 1],
        "scale": src.scales[band - 1], "offset": src.offsets[band - 1],
        "nodata": str(nodata) if nodata is not None and not math.isfinite(nodata) else nodata,
        "mask": [flag.name for flag in src.mask_flag_enums[band - 1]],
    }


def elevation_unit(info, requested):
    if requested != "auto":
        return requested, "配置指定"
    tag = (info["unit"] or "").strip().lower()
    if not tag:
        return "m", "波段未标注，按米处理"
    if tag not in UNIT_ALIASES:
        raise ValueError(f"无法识别高程单位 {tag!r}，请核实后指定 --z-unit m、ft 或 us-ft。")
    return UNIT_ALIASES[tag], "读取自高程波段"


@dataclass(frozen=True)
class Grid:
    crs: rio.crs.CRS
    transform: rio.Affine
    width: int
    height: int

    @classmethod
    def from_dataset(cls, src):
        return cls(src.crs, src.transform, src.width, src.height)

    def profile(self, dtype, count, nodata):
        return dict(driver="GTiff", crs=self.crs, transform=self.transform,
                    width=self.width, height=self.height, count=count, dtype=dtype,
                    nodata=nodata, tiled=True, blockxsize=256, blockysize=256,
                    compress="deflate", predictor=3 if dtype == "float32" else 2,
                    BIGTIFF="IF_SAFER")


def output_grid(src, target, resolution):
    crs = src.crs if target == "source" else rio.CRS.from_user_input(target)
    projected = CRS.from_wkt(crs.to_wkt())
    axes = projected.axis_info[:2]
    if not projected.is_projected or len(axes) != 2 or any(
        not math.isclose(axis.unit_conversion_factor, 1) for axis in axes
    ):
        raise ValueError("输出坐标系需要使用米制投影。例如 EPSG:3857 或当地 UTM 分区。")
    t = src.transform
    same_resolution = resolution is None or all(math.isclose(v, resolution) for v in src.res)
    if src.crs == crs and t.b == t.d == 0 and t.a > 0 > t.e and same_resolution:
        return Grid.from_dataset(src)
    # Ask GDAL to transform the actual footprint, including rotated or south-up grids.
    with WarpedVRT(src, crs=crs) as suggested:
        t = suggested.transform
        if resolution is None:
            return Grid(crs, t, suggested.width, suggested.height)
        width = math.ceil(suggested.width * t.a / resolution)
        height = math.ceil(suggested.height * -t.e / resolution)
        return Grid(crs, rio.Affine(resolution, 0, t.c, 0, -resolution, t.f), width, height)


def windows(region, size=512):
    """Absolute, bounded windows even for striped or untiled nationwide inputs."""
    x, y, w, h = map(int, region.flatten())
    for top in range(y, y + h, size):
        for left in range(x, x + w, size):
            yield Window(left, top, min(size, x + w - left), min(size, y + h - top))


def prepare_dem(src, info, unit, grid, target, resampling, scratch):
    native = Grid.from_dataset(src)
    factor = UNIT_METRES[unit]
    minimum, maximum = math.inf, -math.inf
    with tempfile.TemporaryDirectory(dir=scratch, prefix="dem-") as temp:
        converted = Path(temp) / "source.tif"
        with atomic_file(target) as partial:
            normalized = partial if native == grid else converted
            with rio.open(normalized, "w", **native.profile("float32", 1, np.nan)) as dst:
                for win in windows(Window(0, 0, native.width, native.height), 1024):
                    samples = src.read(info["band"], window=win, masked=True)
                    missing = np.ma.getmaskarray(samples)
                    # An explicit GDAL mask can take precedence over numeric NoData.
                    # Test the original samples before applying scale, offset or unit conversion.
                    nodata = src.nodatavals[info["band"] - 1]
                    if nodata is not None:
                        missing |= samples.data == nodata
                    values = samples.data.astype("float64")
                    values[missing] = np.nan
                    z = ((values * info["scale"] + info["offset"]) * factor).astype("float32")
                    valid = np.isfinite(z)
                    z[~valid] = np.nan
                    if valid.any():
                        minimum = min(minimum, float(np.nanmin(z)))
                        maximum = max(maximum, float(np.nanmax(z)))
                    dst.write(z, 1, window=win)
            if not math.isfinite(minimum):
                raise ValueError("所选高程波段没有有效像元。")
            if native != grid:
                with rio.open(converted) as source, rio.open(
                    partial, "w", **grid.profile("float32", 1, np.nan)
                ) as dst:
                    reproject(rio.band(source, 1), rio.band(dst, 1),
                              src_nodata=np.nan, dst_nodata=np.nan,
                              resampling=resampling, warp_mem_limit=128)
            with rio.open(partial, "r+") as dst:
                dst.update_tags(source_min_m=minimum, source_max_m=maximum,
                                elevation_resampling="native" if native == grid else resampling.name)
                dst.set_band_unit(1, "m")
    seal_cache(target)


def tile_windows(grid, count):
    rows, cols = min(grid.height, count), min(grid.width, count)
    for i in range(rows):
        y, bottom = i * grid.height // rows, (i + 1) * grid.height // rows
        for j in range(cols):
            x, right = j * grid.width // cols, (j + 1) * grid.width // cols
            yield f"r{i + 1}-c{j + 1}", Window(x, y, right - x, bottom - y)


def ground_spacing(grid):
    """Ground metres per pixel on the central column, evaluated for each row."""
    transform = grid.transform
    x = transform.c + grid.width * transform.a / 2
    y = transform.f + (np.arange(grid.height, dtype="float64") + 0.5) * transform.e
    x = np.full_like(y, x)
    to_wgs = Transformer.from_crs(grid.crs.to_wkt(), 4326, always_xy=True)
    geod = Geod(ellps="WGS84")

    def distance(x1, y1, x2, y2):
        lon1, lat1 = to_wgs.transform(x1, y1)
        lon2, lat2 = to_wgs.transform(x2, y2)
        return np.asarray(geod.inv(lon1, lat1, lon2, lat2)[2])

    dx = distance(x - transform.a / 2, y, x + transform.a / 2, y)
    dy = distance(x, y - transform.e / 2, x, y + transform.e / 2)
    if not (np.isfinite(dx).all() and np.isfinite(dy).all()
            and (dx > 0).all() and (dy > 0).all()):
        raise ValueError("无法求出栅格中心列的地面距离，请选用适合该范围的投影。")
    return dx, dy


def difference(low, center, high):
    both = np.isfinite(low) & np.isfinite(high)
    return np.where(both, (high - low) / 2,
                    np.where(np.isfinite(high), high - center,
                             np.where(np.isfinite(low), center - low, 0)))


def illuminate(dem, win, spacing, cfg):
    x, y, w, h = map(int, win.flatten())
    at_edge = x == 0 or y == 0 or x + w == dem.width or y + h == dem.height
    halo = dem.read(1, window=Window(x - 1, y - 1, w + 2, h + 2),
                    boundless=at_edge, fill_value=np.nan)
    z = halo[1:-1, 1:-1]
    dx = difference(halo[1:-1, :-2], z, halo[1:-1, 2:])
    dy = difference(halo[2:, 1:-1], z, halo[:-2, 1:-1])
    east = dx * (cfg["z_factor"] / spacing[0][y:y + h, None])
    north = dy * (cfg["z_factor"] / spacing[1][y:y + h, None])
    azimuth, altitude = np.deg2rad([cfg["azimuth"], cfg["altitude"]])
    dot = np.sin(altitude) - np.cos(altitude) * (east * np.sin(azimuth) + north * np.cos(azimuth))
    light = np.clip(dot / np.sqrt(1 + east * east + north * north), 0, 1)
    return tone_map(np.where(np.isfinite(z), light, np.nan), cfg)


def tone_map(light, cfg):
    tone = cfg["shadow"] + (cfg["highlight"] - cfg["shadow"]) * light ** cfg["gamma"]
    return np.where(np.isfinite(light), np.rint(tone), 0).astype("uint8")


def render_tile(dem_path, grid, region, spacing, cfg, target, stopped, traced_surface=None):
    if cache_hit(target):
        return True
    tile = Grid(grid.crs, window_transform(region, grid.transform),
                int(region.width), int(region.height))
    with atomic_file(target) as partial, rio.open(traced_surface or dem_path, sharing=False) as dem:
        with rio.open(partial, "w", **tile.profile("uint8", 1, 0)) as dst:
            for win in windows(region):
                if stopped.is_set():
                    raise CancelledError()
                local = Window(win.col_off - region.col_off, win.row_off - region.row_off,
                               win.width, win.height)
                if traced_surface:
                    gray = tone_map(dem.read(2, window=win), cfg)
                else:
                    gray = illuminate(dem, win, spacing, cfg)
                dst.write(gray, 1, window=local)
    seal_cache(target)
    return False


def mosaic(grid, tiles, output, credit):
    valid = 0
    darkest, brightest = 255, 0
    with rio.open(output, "w", **grid.profile("uint8", 3, 0), photometric="RGB") as dst:
        dst.colorinterp = (ColorInterp.red, ColorInterp.green, ColorInterp.blue)
        dst.update_tags(TIFFTAG_IMAGEDESCRIPTION="Grayscale shaded relief. Pixel values encode brightness.",
                        TIFFTAG_COPYRIGHT=credit)
        for region, path in tiles:
            with rio.open(path) as tile:
                for _, win in tile.block_windows(1):
                    gray = tile.read(1, window=win)
                    location = Window(region.col_off + win.col_off, region.row_off + win.row_off,
                                      win.width, win.height)
                    dst.write(np.broadcast_to(gray, (3, *gray.shape)), window=location)
                    lit = gray[gray != 0]
                    if lit.size:
                        valid += lit.size
                        darkest = min(darkest, int(lit.min()))
                        brightest = max(brightest, int(lit.max()))
        if not valid:
            raise ValueError("投影后没有有效像元，请核对输入范围与输出坐标系。")
        levels = []
        factor = 2
        while min(grid.width, grid.height) // factor >= 256:
            levels.append(factor)
            factor *= 2
        if levels:
            dst.build_overviews(levels, Resampling.average)
    return {"valid_pixels": valid, "gray_range": [darkest, brightest]}
