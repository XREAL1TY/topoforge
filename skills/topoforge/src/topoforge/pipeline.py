"""Render, verify and publish a complete map edition from resolved inputs and settings."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import fontTools
import matplotlib as mpl
import numpy as np
import PIL
import pyproj
import rasterio as rio
from filelock import FileLock
from rasterio.warp import transform_bounds

from . import blender_export
from . import blender_map
from . import color_relief
from . import plate
from . import terrain
from . import water_plains
from .options import FONT_OPTIONS, LIGHT, read_config
from .workspace import BUNDLE


ASSETS = BUNDLE / "assets"
STYLE = ASSETS / "white-model.qml"
EN_REPORT, ZH_REPORT = "report.md", "report.zh-CN.md"
BASE_FILES = ("white-model.tif", "white-model.qml", "config.json", EN_REPORT, ZH_REPORT)
DISPLAY_DEM = "display-dem.tif"
UNIT_NOTES_EN = {
    "配置指定": "set in the configuration",
    "波段未标注，按米处理": "band unit unspecified, meters assumed",
    "读取自高程波段": "from the elevation band",
}
RESAMPLING_NOTES = {
    "native": ("The elevation grid retains its original pixel positions.",
               "高程沿用源网格的像元位置。"),
    "bilinear": ("The renderer resamples elevations with bilinear interpolation before shading.",
                 "在计算坡面明暗前，使用双线性插值将高程转换到目标网格。"),
    "average": ("Before shading, each output cell averages the valid source elevations weighted by their "
                "overlap. Cells without valid contributions remain NoData. The resulting heights are in "
                f"[`{DISPLAY_DEM}`]({DISPLAY_DEM}).",
                "先按覆盖面积对有效高程求加权平均，再计算坡面明暗。没有有效贡献的像元保持缺测。"
                f"平均后的数值高程见 [`{DISPLAY_DEM}`]({DISPLAY_DEM})。"),
}


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def key(*items):
    data = json.dumps(items, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def log(message):
    print(message, file=sys.stderr, flush=True)


def write_reports(directory, templates, cfg, info, target, stats, unit, reason, count, images, scale,
                  model, traced, style, view, fonts):
    def numbers(values, separator=", "):
        return separator.join(f"{v:.6f}".rstrip("0").rstrip(".") if v else "0" for v in values)

    image_files = ", ".join(f"`terrain.{fmt}` / `preview.{fmt}`" for fmt in cfg["formats"])
    fields = dict(cfg=cfg, info=info, target=target, stats=stats, unit=unit, count=count,
                  images=images, image_files=image_files, scale=scale,
                  source_bounds=numbers(info["bounds"]), source_pixels=numbers(info["pixel_size"], " × "),
                  target_bounds=numbers(target["bounds"]), target_pixels=numbers(target["pixel_size"], " × "),
                  wgs84_bounds=numbers(target["bounds_wgs84"]),
                  coverage=100 * stats["valid_pixels"] / (target["width"] * target["height"]))
    en_note, zh_note = RESAMPLING_NOTES[target["elevation_resampling"]]
    for name, unit_note, source_label in ((EN_REPORT, UNIT_NOTES_EN[reason], "Elevation data source"),
                                          (ZH_REPORT, reason, "高程数据来源")):
        zh = name == ZH_REPORT
        if traced:
            source_note = (f"从已保存的 `{info['name']}` 读取地形网格 `{traced['object']}`。"
                           if zh else f"The map samples mesh `{traced['object']}` in the saved scene `{info['name']}`. ")
            method = ("在每个像元中心垂直向下取模型表面，再向太阳发射射线检验山体遮挡。"
                      "地形面朝向决定受光强度，遮挡处使用阴影端点。网格之外及孔洞保持透明。"
                      if zh else "An orthographic ray samples the evaluated mesh at each pixel center. A second ray "
                      "checks the path from the surface to the sun. Surface normals control direct light, terrain "
                      "occlusion sets it to zero, and missing faces stay transparent. ")
        else:
            source_note = (f"源高程来自 `{info['name']}` 的第 {info['band']} 波段。"
                           if zh else f"The source DEM is `{info['name']}`, band {info['band']}. ")
            method = (f"按源掩膜和 NoData 过滤无效高程。{zh_note}逐行换算地面距离，用相邻像元估算坡度。"
                      if zh else f"The renderer applies the source mask and NoData. {en_note} "
                      "Neighboring heights and the ground spacing of each row determine the slope. ")
        parts = [templates[name].format(**fields, unit_note=unit_note, source_note=source_note,
                                        method=method).rstrip()]
        if any(cfg[k] for k in FONT_OPTIONS):
            names = {role: data["file"] for role, data in fonts.items()}
            line = ("地名标题使用 `{title}`，标签与坐标使用 `{label}`，粗体数值和比例尺使用 `{bold}`，"
                    "签名使用 `{signature}`。" if zh else
                    "The title uses `{title}`, labels and coordinates use `{label}`, bold values and the ruler "
                    "use `{bold}`, and the signature uses `{signature}`.")
            parts.append(line.format(**names))
        if traced:
            parts.append("地形投影存放在 [cast-shadow.tif](cast-shadow.tif)。0 表示通向太阳的射线畅通，1 表示被地形挡住，255 表示没有地形面。"
                         if zh else "The [cast-shadow.tif](cast-shadow.tif) layer stores 0 for a clear path to the "
                         "sun, 1 for a terrain intersection and 255 for no surface.")
        if style:
            if style["method"] == "imagery":
                detail = (f"底色取自地理配准影像 `{style['source']}`。" if zh else
                          f"Base colors come from the registered image `{style['source']}`. ")
                detail += style["credit"]
            elif style["method"] == "elevation":
                low, high = style["range_m"]
                colors = (", ".join(f"{z:g} m {rgb}" for z, rgb in style["stops_m"]) if "stops_m" in style else
                          ", ".join(rgb for _, rgb in style["stops"]))
                detail = (f"按未夸张高程 {low:g}–{high:g} 米设色，从低到高使用 {colors}。"
                          if zh else f"The elevation tint uses unexaggerated heights from {low:g} to {high:g} m. "
                          f"The low-to-high colors are {colors}.")
                if style.get("mode") == "bands":
                    detail += (" 每个分带包含其下限。" if zh else " Each color band includes its lower bound.")
            else:
                detail = "基础地形采用白模晕渲。" if zh else "The underlying terrain uses white relief."
            detail += (f" 叠加光影强度为 {style['shade_strength']:g}。" if zh else
                       f" Relief mixing strength is {style['shade_strength']:g}.")
            parts.append(("彩色地图见 [color-relief.tif](color-relief.tif)。" if zh else
                          "The map editions use [color-relief.tif](color-relief.tif). ") + detail)
            if "water_plains" in style:
                wp = style["water_plains"]
                note = (f"水体取自 {wp['source']}，以 {cfg['water_color']} 显示。平坦陆地使用 {cfg['plain_color']}。"
                        f"依据原始坡度和约 {cfg['plain_radius']:g} 米范围内的起伏，到 {cfg['plain_slope']:g}° 时淡出。"
                        f"共着色 {wp['water_pixels']:,} 个水体像元。"
                        if zh else f"Mapped water from {wp['source']} is tinted {cfg['water_color']}. Plains use "
                        f"{cfg['plain_color']}, fading out at {cfg['plain_slope']:g}° using local slopes and terrain "
                        f"about {cfg['plain_radius']:g} m away. The map colors {wp['water_pixels']:,} water pixels.")
                if wp["unknown_pixels"]:
                    note += (f" 有 {wp['unknown_pixels']:,} 个有效地图像元缺少分类，沿用底色。" if zh else
                             f" {wp['unknown_pixels']:,} valid map pixels lack a classification and keep their base color.")
                parts.append(note + " [water-mask.tif](water-mask.tif)")
                if wp["credit"]:
                    parts.append(wp["credit"])
                if wp["url"]:
                    parts.append(f"[{'水体数据来源' if zh else 'Water data source'}]({wp['url']})")
        if model:
            parts.append(blender_export.report(model, chinese=name == ZH_REPORT))
        if view:
            angles = f"{view['azimuth']:g}°/{view['elevation']:g}°"
            caption = (f"正交展示图的相机方位与俯角为 {angles}。" if zh else
                       f"The orthographic camera is at bearing/elevation {angles}. ")
            links = [f"[{pair[k]}]({pair[k]})" for pair in view["exports"].values() for k in ("clean", "annotated")]
            parts.append(caption + " · ".join(links))
        if cfg["credit"]:
            parts.append(cfg["credit"])
        if cfg["source_url"]:
            parts.append(f"[{source_label}]({cfg['source_url']})")
        (directory / name).write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def publication_stamp(product_key, manifest_bytes):
    return [product_key.encode("ascii"), hashlib.sha256(manifest_bytes).hexdigest().encode("ascii")]


def seal_edition(marker, stamp):
    with terrain.atomic_file(marker) as partial:
        partial.write_bytes(b"\n".join(stamp) + b"\n")


def already_published(folder, product_key, marker, deliverables, exports):
    if not folder.exists():
        return False
    receipt = folder / "manifest.json"
    stamp = marker.read_bytes().splitlines() if marker.is_file() else []
    owned = bool(stamp) and stamp[0] == product_key.encode("ascii")
    try:
        contents = receipt.read_bytes()
        manifest = json.loads(contents.decode("utf-8"))
    except (FileNotFoundError, UnicodeError, json.JSONDecodeError):
        if owned:
            return False
        raise ValueError(f"目录 {folder} 缺少成果标识，请另选输出目录或移动该目录。")
    if not isinstance(manifest, dict) or manifest.get("id") != product_key:
        raise ValueError(f"目录 {folder} 中已有其他成果。")
    expected = publication_stamp(product_key, contents)
    if (owned and len(stamp) > 1 and stamp != expected) or manifest.get("exports") != exports:
        return False
    digests = manifest.get("sha256")
    intact = isinstance(digests, dict) and all(
        (folder / f).is_file() and terrain.file_hash(folder / f) == digests.get(f)
        for f in deliverables)
    if intact and stamp != expected:
        # A relocated edition or an earlier one-line marker can be sealed after verification.
        seal_edition(marker, expected)
    return intact


def run(args, src, cfg, workspace, traced=None):
    exports = {fmt: {"clean": f"terrain.{fmt}", "annotated": f"preview.{fmt}"} for fmt in cfg["formats"]}
    deliverables = (*BASE_FILES, *(name for pair in exports.values() for name in pair.values()))
    products = {"exports": exports}
    texture = color_relief.inspect_texture(cfg["texture"]) if cfg["texture"] else None
    if texture or cfg["palette"] != "white" or cfg["color_stops"] or cfg["water_plains"]:
        products["color"] = color_relief.FILENAME
        deliverables += (color_relief.FILENAME,)
    if traced:
        products["cast_shadow"] = blender_map.SHADOW
        deliverables += (blender_map.SHADOW,)
    blender = None
    model_signature = None
    if cfg["blender"] or cfg["view"] is not None:
        blender = blender_export.runtime(args.blender_exe)
        model_signature = (blender[1], terrain.file_hash(blender_export.__file__),
                           terrain.file_hash(blender_export.SCENE_SCRIPT), terrain.file_hash(blender_export.CAMERA_SCRIPT))
    if cfg["blender"]:
        deliverables += (blender_export.FILENAME,)
        products["model"] = blender_export.FILENAME
    if cfg["view"] is not None:
        view_exports = {fmt: {"clean": f"view.{fmt}", "annotated": f"view-preview.{fmt}"} for fmt in exports}
        products["view_exports"] = view_exports
        deliverables += tuple(name for pair in view_exports.values() for name in pair.values())
    build_mesh = blender is not None and traced is None
    info = terrain.inspect_dem(src, cfg["band"])
    info["name"] = args.scene.name if traced else args.dem.name
    unit, reason = terrain.elevation_unit(info, cfg["z_unit"])
    grid = terrain.output_grid(src, cfg["target_crs"], cfg["resolution"])
    hydro = None
    if cfg["water_plains"]:
        hydro = water_plains.source(cfg["water_mask"], grid)
        products["water_mask"] = water_plains.FILENAME
        deliverables += (water_plains.FILENAME,)
    actual_resampling = "native" if grid == terrain.Grid.from_dataset(src) else cfg["resampling"]
    if actual_resampling == "average":
        deliverables += (DISPLAY_DEM,)
        products["elevation"] = DISPLAY_DEM
    cfg["title"] = cfg["title"] or (traced["title"] if traced else "") or Path(info["name"]).stem
    tags = src.tags()
    cfg["credit"] = cfg["credit"] or tags.get("TIFFTAG_COPYRIGHT", "")
    cfg["source_url"] = cfg["source_url"] or tags.get("SOURCE_URL", "")
    title_en = plate.english_title(cfg["title_en"], cfg["title"])
    faces = plate.choose_fonts(cfg, title_en)
    font_data = {}
    for path in set(faces):
        family, face_style = plate.font(path, 24).getname()
        font_data[path] = dict(file=path.name, family=family, style=face_style, sha256=terrain.file_hash(path))
    lettering = {role: font_data[path] for role, path in faces._asdict().items()}
    files = [Path(p) for p in src.files]
    hashes = {p.name: terrain.file_hash(p) for p in files}
    versions = {"rasterio": rio.__version__, "gdal": rio.__gdal_version__,
                "numpy": np.__version__, "pyproj": pyproj.__version__, "proj": pyproj.proj_version_str}
    grid_key = key(hashes, info["band"], unit, actual_resampling, grid.crs.to_wkt(), list(grid.transform),
                   grid.width, grid.height, versions, terrain.file_hash(terrain.__file__))
    tile_key = key(grid_key, {k: cfg[k] for k in LIGHT}, cfg["tile_grid"])
    templates = {name: (ASSETS / name).read_text(encoding="utf-8") for name in (EN_REPORT, ZH_REPORT)}
    water_key = key(hydro, grid.crs.to_wkt(), list(grid.transform), grid.width, grid.height, versions,
                    terrain.file_hash(water_plains.__file__)) if hydro else None
    product_key = key(tile_key, workspace.relative_config(cfg, workspace.root), info, templates, model_signature, traced, texture, water_key,
                      terrain.file_hash(color_relief.__file__), PIL.__version__, mpl.__version__, fontTools.__version__,
                      terrain.file_hash(__file__),
                      terrain.file_hash(plate.__file__), terrain.file_hash(STYLE), lettering)
    root, cache = workspace.output(args.out), workspace.cache
    root.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    stamps = workspace.checked(cache / "publications" / key(root.relative_to(workspace.root).as_posix())[:24])
    stamps.mkdir(parents=True, exist_ok=True)
    base_name = f"white-model-z{cfg['z_factor']:g}-az{cfg['azimuth']:g}-{product_key[:16]}"
    with FileLock(str(cache / "render.lock")):
        revision = 1
        while True:
            suffix = "" if revision == 1 else f"-v{revision}"
            final = workspace.output(root / (base_name + suffix))
            workspace.check_tree(final)
            marker = stamps / (product_key[:24] + suffix + ".published")
            if already_published(final, product_key, marker, deliverables, exports):
                return {"directory": str(final), "status": "existing", **products}
            if not cfg["blender"] or not final.exists():
                break
            # A user may have edited the native scene. Publish a sibling edition.
            revision += 1
        dem_dir = cache / grid_key[:24]
        tile_dir = dem_dir / tile_key[:24]
        tile_dir.mkdir(parents=True, exist_ok=True)
        dem = dem_dir / "elevation.tif"
        dem_reused = terrain.cache_hit(dem)
        if not dem_reused:
            log("正在准备米制高程栅格…")
            terrain.prepare_dem(src, info, unit, grid, dem, terrain.ELEVATION_RESAMPLING[cfg["resampling"]], workspace.scratch)
        spacing = terrain.ground_spacing(grid)
        tiles = [(win, tile_dir / (name + ".tif")) for name, win in terrain.tile_windows(grid, cfg["tile_grid"])]
        reused = 0
        stopped = threading.Event()
        with ThreadPoolExecutor(max_workers=min(args.workers, len(tiles))) as pool:
            futures = {pool.submit(terrain.render_tile, dem, grid, win, spacing, cfg, path, stopped,
                                   src.name if traced else None): path
                       for win, path in tiles}
            try:
                for i, future in enumerate(as_completed(futures), 1):
                    hit = future.result()
                    reused += int(hit)
                    log(f"[{i}/{len(tiles)}] {futures[future].stem} " + ("已复用" if hit else "已渲染"))
            except BaseException:
                stopped.set()
                for future in futures:
                    future.cancel()
                raise
        with rio.open(dem) as normalized:
            tags = normalized.tags()
            target = dict(crs=grid.crs.to_string(), width=grid.width, height=grid.height,
                          elevation_resampling=tags["elevation_resampling"],
                          transform=list(grid.transform)[:6], bounds=list(normalized.bounds),
                          bounds_wgs84=list(transform_bounds(grid.crs, 4326, *normalized.bounds)),
                          pixel_size=list(normalized.res),
                          ground_pixel_m=[float(s[grid.height // 2]) for s in spacing],
                          source_range_m=[float(tags[k]) for k in ("source_min_m", "source_max_m")])
        # A complete new edition becomes visible in a single rename. A damaged edition
        # gets only its own known files repaired, with its manifest replaced last.
        # Stage on the destination volume so publication also works across mounts in a project.
        with tempfile.TemporaryDirectory(dir=root, prefix=".topoforge-publish-") as temp:
            stage = Path(temp) / "result"
            stage.mkdir()
            if "elevation" in products:
                shutil.copyfile(dem, stage / DISPLAY_DEM)
                with rio.open(stage / DISPLAY_DEM, "r+") as averaged:
                    averaged.set_band_description(1, "Area-weighted mean elevation in meters")
                    averaged.update_tags(SOURCE_DEM=info["name"], SOURCE_URL=cfg["source_url"],
                                         TIFFTAG_COPYRIGHT=cfg["credit"])
            stats = terrain.mosaic(grid, tiles, stage / "white-model.tif", cfg["credit"])
            shutil.copyfile(STYLE, stage / "white-model.qml")
            raster = stage / "white-model.tif"
            style = color_relief.style(cfg, dem, texture)
            unlit = Path(temp) / "unlit.tif" if build_mesh and texture else None
            material_mask = Path(temp) / "landform-weights.tif" if build_mesh and hydro else None
            water_path = None
            if hydro:
                log("正在对齐水体掩膜…")
                cached = cache / ("water-" + water_key[:24] + ".tif")
                water_plains.prepare(cached, cache, hydro, cfg["water_mask"], grid)
                water_path = stage / water_plains.FILENAME
                shutil.copyfile(cached, water_path)
                style["water_plains"] = dict(hydro, file=water_plains.FILENAME, water_color=cfg["water_color"],
                                             plain_color=cfg["plain_color"], slope_deg=cfg["plain_slope"],
                                             radius_m=cfg["plain_radius"])
            if style:
                colored = stage / color_relief.FILENAME
                color_relief.write_map(raster, dem, colored, grid, cfg, style, unlit, water_path=water_path,
                                       spacing=spacing, material_mask=material_mask)
                raster = colored
            if traced:
                shadow_count = blender_map.write_shadow(src.name, stage / blender_map.SHADOW, grid, cfg["credit"])
            image_cfg = cfg
            if texture or hydro:
                image_cfg = dict(cfg, credit="\n".join(filter(None, (cfg["credit"], style.get("credit"),
                                                                      (hydro or {}).get("credit")))))
            images, scale = plate.export_images(raster, stage, image_cfg, title_en,
                                                grid, spacing, faces, info["name"], exports)
            model = view = None
            view_image = Path(temp) / "camera.png" if cfg["view"] is not None else None
            if build_mesh:
                log("正在从高程栅格构建 Blender 地形网格…")
                source_hash = hashes.get(info["name"]) or terrain.file_hash(args.dem.expanduser())
                destination = stage / blender_export.FILENAME if cfg["blender"] else None
                native = blender_export.export(dem, destination, blender, cfg, info, source_hash,
                                               style, unlit, material_mask, view_image)
                view = native.pop("view", None)
                if destination:
                    model = native
            elif view_image:
                log("正在从已保存的地形场景渲染自定义视角…")
                view = blender_export.saved_view(args.scene, view_image, blender, cfg, traced["scene_sha256"])
            if view:
                credits = dict.fromkeys([cfg["credit"], *view["material_credits"]])
                view_cfg = dict(cfg, credit="\n".join(filter(None, credits)))
                view["exports"] = view_exports
                view["images"], _ = plate.export_images(view_image, stage, view_cfg, title_en, grid, spacing,
                                                        faces, info["name"], view_exports, camera=view)
            custom_files = {Path(cfg[k]) for k in FONT_OPTIONS if cfg[k] and Path(cfg[k]).is_absolute()}
            if any(terrain.file_hash(p) != font_data[p]["sha256"] for p in custom_files.intersection(font_data)):
                raise ValueError("制图期间字体文件已更改，请重新运行。")
            replay = workspace.relative_config(cfg, final)
            (stage / "config.json").write_text(json_text(replay), encoding="utf-8")
            write_reports(stage, templates, cfg, info, target, stats, unit, reason, len(tiles), images, scale,
                          model, traced, style, view, lettering)
            manifest = dict(id=product_key, input=info, input_sha256=hashes, output=target,
                            z_unit=unit, unit_source=reason, tile_count=len(tiles),
                            images=images, exports=exports, scale_bar=scale, fonts=lettering, **stats,
                            software=dict(versions, pillow=PIL.__version__, matplotlib=mpl.__version__,
                                          fonttools=fontTools.__version__),
                            sha256={f: terrain.file_hash(stage / f) for f in deliverables})
            if "png" in exports:
                manifest["png"] = images
            if "elevation" in products:
                manifest["elevation"] = DISPLAY_DEM
            if style:
                manifest["color"] = dict(style, file=color_relief.FILENAME)
            if traced:
                manifest["input_sha256"] = {args.scene.name: traced["scene_sha256"]}
                manifest["model_render"] = dict(traced, scene=args.scene.name, cast_shadow=blender_map.SHADOW,
                                                shadow_pixels=shadow_count)
                manifest["software"]["blender"] = traced["blender_version"]
            if model:
                manifest["model"] = model
            if view:
                manifest["view"] = view
            if blender:
                manifest["software"]["blender"] = blender[1]
            contents = json_text(manifest).encode("utf-8")
            (stage / "manifest.json").write_bytes(contents)
            if not cfg["blender"] and final.exists():
                for f in (*deliverables, "manifest.json"):
                    os.replace(stage / f, final / f)
            else:
                stage.rename(final)
            seal_edition(marker, publication_stamp(product_key, contents))
    return {"directory": str(final), "status": "rendered", **products, "tiles_rendered": len(tiles) - reused,
            "tiles_reused": reused, "elevation_reused": dem_reused}


def render(args, workspace):
    cfg = read_config(args)
    workspace.check_tree(workspace.cache)
    traced = None
    if args.action == "from-blend":
        log("正在从 Blender 模型读取地形并计算太阳可见性…")
        options = {k: cfg[k] for k in ("object", "azimuth", "altitude", "z_factor")}
        options["reference"] = cfg["grid"]
        source, traced = blender_map.bake(args.scene, workspace, options, args.blender_exe)
        cfg.update({k: traced[k] for k in ("azimuth", "altitude", "z_factor")})
    else:
        source = args.dem.expanduser()
    with rio.open(source) as src:
        return run(args, src, cfg, workspace, traced)
