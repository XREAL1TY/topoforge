"""Combine an elevation tint or registered RGB imagery with an independent light raster."""

import math
import re
import tempfile
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.enums import ColorInterp, MaskFlags, Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window

from . import terrain
from . import water_plains
FILENAME = "color-relief.tif"
RGB = (ColorInterp.red, ColorInterp.green, ColorInterp.blue)
# Positions run from the low to the high end of the chosen elevation range.
RAMPS = {
    "natural": [(0, "#F2EBD8"), (.18, "#E2E8CC"), (.38, "#AACEA5"),
                (.57, "#669C78"), (.72, "#477B61"), (.86, "#B2B9A5"), (1, "#F5F1E7")],
    "atlas": [(0, "#BDC7A2"), (.25, "#A6AF7B"), (.47, "#CCBE92"),
              (.68, "#AB9575"), (.84, "#89847E"), (1, "#F4F0E9")],
    "lavender": [(0, "#DFE3EC"), (.22, "#B9C3DC"), (.44, "#ABABD1"),
                 (.65, "#BA92C4"), (.81, "#CDABD1"), (1, "#F4EFE5")],
}


def stops(palette):
    if not isinstance(palette, str):
        raise ValueError("palette 需要是配色名称或逗号分隔的 #RRGGBB。")
    if palette == "white":
        return []
    if palette in RAMPS:
        return RAMPS[palette]
    colors = [color.strip().upper() for color in palette.split(",")]
    if not all(re.fullmatch(r"#[0-9A-F]{6}", color) for color in colors):
        raise ValueError("palette 可选 white、natural、atlas、lavender，或逗号分隔的 #RRGGBB。")
    return list(zip(np.linspace(0, 1, len(colors)).tolist(), colors))


def elevation_stops(values):
    if not isinstance(values, list) or not values:
        raise ValueError("color_stops 至少需要一组 [海拔米数, #RRGGBB]。")
    result = []
    for entry in values:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise ValueError("每个 color_stops 色标需要 [海拔米数, #RRGGBB]。")
        height, color = entry
        try:
            if isinstance(height, bool):
                raise ValueError()
            height = float(height)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("color_stops 的海拔必须是有限数值（米）。") from None
        if not math.isfinite(height) or (result and height <= result[-1][0]):
            raise ValueError("color_stops 的海拔必须是有限数值，且严格递增。")
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("color_stops 的颜色必须采用 #RRGGBB 格式。")
        result.append([height, color.upper()])
    if not math.isfinite(result[-1][0] - result[0][0]):
        raise ValueError("color_stops 的海拔跨度超出数值范围。")
    return result


def inspect_texture(path):
    with rio.open(path) as src:
        bands = [src.colorinterp.index(c) + 1 for c in RGB
                 if c in src.colorinterp]
        if (src.crs is None or len(bands) != 3 or
                any(src.dtypes[b-1] != "uint8" for b in bands)):
            raise ValueError("贴图需要带坐标系、标记红绿蓝波段的 8 位 RGB/RGBA 栅格。")
        return {"source": Path(path).name, "bands": bands, "credit": src.tags().get("TIFFTAG_COPYRIGHT", ""),
                "sha256": {Path(p).name: terrain.file_hash(p) for p in src.files}}


def style(cfg, heights, texture):
    strength = cfg["shade_strength"]
    if texture:
        return {"method": "imagery", **texture, "credit": cfg["texture_credit"] or texture["credit"],
                "shade_strength": .5 if strength is None else strength}
    anchors = cfg["color_stops"]
    if anchors is not None:
        low, high = anchors[0][0], anchors[-1][0]
        fractions = [((z - low) / (high - low) if high > low else 0., color) for z, color in anchors]
        return {"method": "elevation", "palette": "custom", "mode": cfg["color_mode"], "range_m": [low, high],
                "stops_m": anchors, "stops": fractions, "shade_strength": 1 if strength is None else strength}
    ramp = stops(cfg["palette"])
    if not ramp:
        if cfg["water_plains"]:
            return {"method": "white", "shade_strength": 1 if strength is None else strength}
        return None
    bounds = cfg["color_range"]
    if bounds is None:
        with rio.open(heights) as src:
            tags = src.tags()
            if tags.get("elevation_resampling") == "native":
                low, high = (float(tags[k]) for k in ("source_min_m", "source_max_m"))
            else:
                # Averaging and interpolation can change the extrema of the working grid.
                low, high = math.inf, -math.inf
                for _, window in src.block_windows(1):
                    z = src.read(1, window=window, masked=True)
                    if z.count():
                        low, high = min(low, float(z.min())), max(high, float(z.max()))
        bounds = [low, high]
    return {"method": "elevation", "palette": cfg["palette"], "mode": cfg["color_mode"], "range_m": bounds, "stops": ramp,
            "shade_strength": 1 if strength is None else strength}


def tint(z, spec):
    if "stops_m" in spec:
        levels, hex_colors = zip(*spec["stops_m"])
        position = z
    else:
        low, high = spec["range_m"]
        levels, hex_colors = zip(*spec["stops"])
        if high > low and spec.get("mode") == "bands":
            # Compare in metres so float32 normalization cannot push an exact cutoff into the lower band.
            levels = [low + (high - low) * fraction for fraction in levels]
            position = z
        else:
            position = np.clip((z - low) / (high - low), 0, 1) if high > low else np.full_like(z, .5)
    channels = np.array([list(bytes.fromhex(rgb[1:])) for rgb in hex_colors])
    if spec.get("mode") == "bands":
        band = np.clip(np.searchsorted(levels, position, side="right") - 1, 0, len(levels) - 1)
        return np.moveaxis(channels[band], -1, 0)
    return np.stack([np.interp(position, levels, channel) for channel in channels.T])


def validity_sources(src, bands):
    alpha = src.colorinterp.index(ColorInterp.alpha) + 1 if ColorInterp.alpha in src.colorinterp else None
    flags = src.mask_flag_enums[bands[0] - 1]
    dataset_mask = MaskFlags.per_dataset in flags and MaskFlags.alpha not in flags
    nodata = [src.nodatavals[b - 1] for b in bands]
    return alpha, dataset_mask, np.asarray(nodata)[:, None, None] if all(v is not None for v in nodata) else None


def read_image(src, bands, validity, window):
    rgb = src.read(bands, window=window)
    alpha, dataset_mask, nodata = validity
    coverage = src.read(alpha, window=window) if alpha else np.full(rgb.shape[1:], 255, dtype="uint8")
    if dataset_mask:
        np.minimum(coverage, src.read_masks(bands[0], window=window), out=coverage)
    if nodata is not None:
        coverage[np.all(rgb == nodata, axis=0)] = 0
    return rgb, coverage


def aligned_image(stack, path, grid, bands, scratch):
    src = stack.enter_context(rio.open(path))
    native = terrain.Grid.from_dataset(src)
    validity = validity_sources(src, bands)
    if native == grid:
        return src, bands, validity
    alpha, dataset_mask, nodata = validity
    if sum((dataset_mask, alpha is not None, nodata is not None)) > 1:
        # GDAL may prioritize one validity source over the others. Apply all of them
        # in native pixels before bilinear sampling, so hidden colors cannot bleed across holes.
        folder = stack.enter_context(tempfile.TemporaryDirectory(prefix=".rgba-", dir=scratch))
        normalized = Path(folder) / "texture.tif"
        with rio.open(normalized, "w", **native.profile("uint8", 4, None), photometric="RGB") as dst:
            dst.colorinterp = (*RGB, ColorInterp.alpha)
            for win in terrain.windows(Window(0, 0, src.width, src.height)):
                rgb, coverage = read_image(src, bands, validity, win)
                dst.write(rgb, indexes=(1, 2, 3), window=win)
                dst.write(coverage, 4, window=win)
        src = stack.enter_context(rio.open(normalized))
        bands = (1, 2, 3)
    vrt = stack.enter_context(WarpedVRT(src, crs=grid.crs, transform=grid.transform,
                                        width=grid.width, height=grid.height, resampling=Resampling.bilinear,
                                        add_alpha=ColorInterp.alpha not in src.colorinterp))
    return vrt, bands, validity_sources(vrt, bands)


def write_map(gray_path, heights, destination, grid, cfg, spec, unlit_path=None, *, water_path=None,
              spacing=None, material_mask=None):
    profile = grid.profile("uint8", 3, None)
    flat = cfg["shadow"] + (cfg["highlight"] - cfg["shadow"]) * math.sin(math.radians(cfg["altitude"])) ** cfg["gamma"]
    with ExitStack() as stack:
        stack.enter_context(rio.Env(GDAL_TIFF_INTERNAL_MASK=True))
        gray = stack.enter_context(rio.open(gray_path))
        dem = stack.enter_context(rio.open(heights))
        texture, bands, validity = (aligned_image(stack, cfg["texture"], grid, spec["bands"], destination.parent)
                                    if spec["method"] == "imagery" else (None, None, None))
        overlay = spec.get("water_plains")
        if overlay:
            water = stack.enter_context(rio.open(water_path))
            offsets = tuple(max(1, min(n - 1, round(cfg["plain_radius"] / float(s[grid.height // 2]))))
                            for n, s in zip((grid.width, grid.height), spacing))
            water_rgb, plain_rgb = (np.array(list(bytes.fromhex(cfg[k][1:])), dtype="float32")[:, None, None]
                                    for k in ("water_color", "plain_color"))
            water_pixels = plain_pixels = unknown_pixels = 0
        if material_mask:
            weights = stack.enter_context(rio.open(material_mask, "w", **profile, photometric="RGB"))
            weights.update_tags(TOPOFORGE_COLOR="water and plain weights")
        dst = stack.enter_context(rio.open(destination, "w", **profile, photometric="RGB"))
        dst.update_tags(TOPOFORGE_COLOR=spec["method"], TIFFTAG_COPYRIGHT="\n".join(
            s for s in (cfg["credit"], spec.get("credit"), (overlay or {}).get("credit")) if s))
        if unlit_path:
            unlit = stack.enter_context(rio.open(unlit_path, "w", **profile, photometric="RGB"))
            unlit.update_tags(TOPOFORGE_COLOR="imagery")
        valid_pixels = 0
        for _, win in dst.block_windows(1):
            shade = gray.read(1, window=win).astype("float32")
            valid = shade != 0
            if texture is not None:
                base, coverage = read_image(texture, bands, validity, win)
                valid &= coverage > 0
            elif spec["method"] == "elevation":
                z = dem.read(1, window=win)
                valid &= np.isfinite(z)
                base = tint(np.where(valid, z, 0), spec)
            mask = valid.astype("uint8") * 255
            if unlit_path:
                unlit.write(base, window=win)
                unlit.write_mask(mask, window=win)
            strength = spec["shade_strength"]
            if texture is not None:
                # A photographed slope already has shadows. Scale channels together to retain hue.
                rgb = np.clip(base * (1 + strength * (shade / flat - 1)), 0, 255)
            elif spec["method"] == "elevation":
                dark = np.minimum(1, shade / flat)
                lift = .38 * np.clip((shade - flat) / max(1, cfg["highlight"] - flat), 0, 1)
                rgb = base + strength * (base * dark + (255 - base) * lift - base)
            else:
                rgb = np.broadcast_to(255 + strength * (shade - 255), (3, *shade.shape))
            if overlay:
                labels = water.read(1, window=win)
                wet = valid & (labels == 1)
                weight = water_plains.plain_weight(dem, win, spacing, offsets, cfg["plain_slope"])
                weight *= valid & (labels == 0)
                # Keep subtle relief on level land and a uniform, legible shoreline.
                paper = np.clip(plain_rgb * (1 + .3 * strength * (shade / flat - 1)), 0, 255)
                rgb = np.where(wet, water_rgb, rgb + weight * (paper - rgb))
                water_pixels += int(np.count_nonzero(wet))
                plain_pixels += int(np.count_nonzero(weight >= .5))
                unknown_pixels += int(np.count_nonzero(valid & (labels == 255)))
                if material_mask:
                    weights.write(np.stack((wet * 255, np.rint(weight * 255), np.zeros_like(wet))).astype("uint8"),
                                  window=win)
                    weights.write_mask(mask, window=win)
            dst.write(np.where(valid, np.rint(rgb), 0).astype("uint8"), window=win)
            dst.write_mask(mask, window=win)
            valid_pixels += int(np.count_nonzero(valid))
        if not valid_pixels:
            raise ValueError("彩色图没有有效覆盖，请检查 RGB 影像与地形的位置及掩膜。")
    spec["valid_pixels"] = valid_pixels
    if overlay:
        overlay.update(water_pixels=water_pixels, plain_majority_pixels=plain_pixels, unknown_pixels=unknown_pixels)
