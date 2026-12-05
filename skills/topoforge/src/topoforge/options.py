"""Inspect a DEM, render a relief map or trace shadows from a saved TopoForge Blender scene."""
import argparse
import json
import math
import re
import sys
from pathlib import Path


FORMATS = ("png", "svg", "pdf")
RESAMPLING = ("bilinear", "average")
Z_UNITS = ("auto", "m", "ft", "us-ft")
FONT_OPTIONS = ("font", "title_font", "label_font", "bold_font", "signature_font")
FONT_FAMILIES = ("sans", "serif", "mono", "allura")
RESOURCE_OPTIONS = (*FONT_OPTIONS, "texture", "grid", "water_mask")
DEFAULTS = dict(band=None, target_crs="EPSG:3857", resolution=None, resampling="bilinear", z_unit="auto",
                z_factor=3.0, azimuth=315.0, altitude=45.0, shadow=156, highlight=255,
                gamma=0.8, tile_grid=3, title="", title_en="", png_long_edge=2400, formats=["png"],
                credit="", source_url="", font=None, title_font=None, label_font=None, bold_font=None,
                signature_font=None, blender=False, mesh_long_edge=512,
                palette="white", color_range=None, color_stops=None, color_mode="linear",
                texture=None, texture_credit="", shade_strength=None,
                water_plains=False, water_mask=None, water_color="#BFDEE4", plain_color="#F6F3E9",
                plain_slope=6.0, plain_radius=250.0, view=None)
LIGHT = ("z_factor", "azimuth", "altitude", "shadow", "highlight", "gamma")


class ChineseHelpFormatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, "用法：" if prefix is None else prefix)

    def start_section(self, heading):
        headings = {"positional arguments": "位置参数", "options": "选项", "optional arguments": "选项"}
        super().start_section(headings.get(heading, heading))


def group_format_options(argv):
    """Accept space-separated format names without consuming a following DEM path."""
    result = []
    for i, token in enumerate(argv):
        if token == "--":
            return result + argv[i:]
        if len(result) >= 2 and result[-2] in ("--formats", "--format") and not result[-1].startswith("-"):
            names = token.lower().replace(",", " ").split()
            if names and all(name in FORMATS for name in names):
                result[-1] += "," + token
                continue
        result.append(token)
    return result


def parse_cli(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    options = argv[:argv.index("--")] if "--" in argv else argv
    help_flag = next((word for word in options if word in ("-h", "--help", "--help-zh")), None)
    chinese = help_flag == "--help-zh"

    def msg(en, zh):
        return zh if chinese else en

    parser_options = dict(add_help=False, formatter_class=ChineseHelpFormatter if chinese else argparse.HelpFormatter)
    cli = argparse.ArgumentParser(description=msg(
        __doc__, "TopoForge 可查看高程数据，导出地形图和可选的 Blender 三维模型。"), **parser_options)
    actions = cli.add_subparsers(dest="action", required=True, title=msg("commands", "子命令"))
    inspect_help = msg("Inspect bands, pixel size, bounds and units.", "查看波段、像元大小、范围与单位。")
    render_help = msg("Export a relief GeoTIFF, map editions, bilingual reports and an optional Blender mesh.",
                      "导出地形 GeoTIFF、两版图片、双语报告和可选的 Blender 网格。")
    inspect = actions.add_parser("inspect", help=inspect_help, description=inspect_help, **parser_options)
    draw = argparse.ArgumentParser(**parser_options)
    common = argparse.ArgumentParser(**parser_options)
    for parser in (cli, inspect, common):
        parser.add_argument("-h", "--help", action="help", help=msg("Show English help and exit.", "显示英文帮助并退出。"))
        parser.add_argument("--help-zh", action="help", help=msg("Show Simplified Chinese help and exit.", "显示简体中文帮助并退出。"))
    for sub in (inspect, draw):
        sub.add_argument("dem", type=Path, help=msg("Local elevation GeoTIFF.", "本地高程 GeoTIFF。"))
        sub.add_argument("--band", type=int, help=msg("Elevation band number, starting at 1.", "高程波段编号，从 1 开始。"))
    common.add_argument("--out", type=Path, help=msg("Destination under the project's topoforge/ (default outputs).",
                                                    "成果目录位于项目的 topoforge/ 下，默认 outputs。"))
    common.add_argument("--config", type=Path, help=msg("Reusable JSON configuration.", "可复用的 JSON 配置。"))
    draw.add_argument("--target-crs", help=msg("Metric projection, e.g. EPSG:3857, or source to keep a metric CRS.",
                                              "米制投影，例如 EPSG:3857，或用 source 沿用源米制投影。"))
    draw.add_argument("--resolution", type=float, help=msg("Output pixel size in projected meters.", "输出像元边长，单位为投影米。"))
    draw.add_argument("--resampling", choices=RESAMPLING,
                      help=msg("Elevation resampling (default bilinear). Use average with a coarser --resolution for smoother relief.",
                               "高程重采样默认 bilinear。需要更平滑的展示图时，选 average 并用 --resolution 指定更粗的网格。"))
    draw.add_argument("--z-unit", choices=Z_UNITS, help=msg("Source elevation unit.", "源高程单位。"))
    light_descriptions = {
        "z_factor": msg("Vertical exaggeration", "垂直夸张系数"),
        "azimuth": msg("Light azimuth clockwise from grid north, in degrees", "光源方位角，从格网北顺时针量，单位为度"),
        "altitude": msg("Light altitude above the horizon, in degrees", "光源高度角，单位为度"),
        "shadow": msg("Shadow grayscale endpoint", "阴影灰度端点"),
        "highlight": msg("Highlight grayscale endpoint", "高光灰度端点"),
        "gamma": msg("Midtone exponent", "中间调指数"),
    }
    for name in LIGHT:
        default = f"{msg('default', '默认')} {DEFAULTS[name]:g}"
        if argv[:1] == ["from-blend"] and name in ("z_factor", "azimuth", "altitude"):
            default = msg("defaults to the saved scene", "默认取自已保存的场景")
        common.add_argument("--" + name.replace("_", "-"), type=int if name in ("shadow", "highlight") else float,
                            help=f"{light_descriptions[name]} ({default})")
    common.add_argument("--tile-grid", type=int, help=msg("Tiles per axis (default 3).", "每轴的分块数，默认 3。"))
    common.add_argument("--workers", default=3, type=int, help=msg("Concurrent tile workers (default 3).", "同时处理的分块数，默认 3。"))
    common.add_argument("--title", help=msg("Local title for the Chinese report. Defaults to the input filename stem.",
                                         "中文报告标题，默认使用输入文件主名。"))
    common.add_argument("--title-en", help=msg("English title for the report and watermark.", "英文报告标题和水印地名。"))
    common.add_argument("--formats", "--format", action="append", metavar="FORMAT",
                      help=msg("Select png, svg or pdf, separated by spaces or commas. Default is png.",
                               "选择 png、svg、pdf，可用空格或逗号分隔，默认 png。"))
    common.add_argument("--png-long-edge", "--long-edge", type=int,
                      help=msg("Long edge of the terrain image in pixels for all formats (default 2400).",
                               "所有格式共用的地形长边像素数，默认 2400。"))
    common.add_argument("--credit", help=msg("Data attribution. Defaults to the GeoTIFF copyright tag.",
                                          "数据署名，默认读取 GeoTIFF 版权字段。"))
    common.add_argument("--source-url", help=msg("Data source URL for the reports and map metadata.", "写入双语报告和地图元数据的来源链接。"))
    font_roles = (("font", "Base footer family", "底栏基础字体"),
                  ("title_font", "Place title", "地名标题"), ("label_font", "Labels and coordinates", "参数名和经纬度"),
                  ("bold_font", "Bold parameter values and scale", "参数值与比例尺的粗体"),
                  ("signature_font", "TopaForge signature (default Allura)", "TopaForge 签名字体（默认 Allura）"))
    for field, en, zh in font_roles:
        families = ("sans", "serif", "mono") if field == "bold_font" else FONT_FAMILIES
        common.add_argument("--" + field.replace("_", "-"), metavar="FONT", help=msg(
            f"{en}. Use a local TTF, OTF or TTC file or a bundled font family ({', '.join(families)}).",
            f"{zh}。可用本地 TTF、OTF、TTC 文件或内置字体 {'、'.join(families)}。"))
    draw.add_argument("--blender", action=argparse.BooleanOptionalAction, default=None,
                      help=msg("Also export terrain.blend with an editable elevation mesh (default off).",
                               "额外导出可编辑的 terrain.blend 高程网格，默认关闭。"))
    draw.add_argument("--mesh-long-edge", type=int, metavar="SAMPLES",
                      help=msg("Maximum samples along the longest raster axis of the mesh (default 512).",
                               "网格沿最长栅格轴的最大采样点数，默认 512。"))
    common.add_argument("--view", nargs=2, type=float, metavar=("AZIMUTH", "ELEVATION"),
                        help=msg("Also render an orthographic Blender view. Camera bearing clockwise from grid north "
                                 "(0–360), elevation above the horizon (0–90). A 90° view is north-up.",
                                 "额外用 Blender 输出正交视角图。相机方位从网格北顺时针量（0–360°），"
                                 "俯角从水平面量（0–90°）。90° 正俯视固定北朝上。"))
    common.add_argument("--blender-exe", metavar="PATH",
                      help=msg("Override the local Blender executable, also settable with TOPOFORGE_BLENDER.",
                               "指定本机 Blender 可执行文件，也可设置 TOPOFORGE_BLENDER 环境变量。"))
    common.add_argument("--palette", help=msg("white (default), natural, atlas, lavender, or comma-separated #RRGGBB colors from low to high.",
                                               "white（默认）、natural、atlas、lavender，或用逗号分隔从低到高的 #RRGGBB。"))
    common.add_argument("--color-range", type=float, nargs=2, metavar=("LOW_M", "HIGH_M"),
                        help=msg("Anchor the elevation palette to these heights in meters.", "固定配色对应的最低和最高海拔（米）。"))
    common.add_argument("--color-stop", dest="color_stops", nargs=2, action="append", metavar=("METRES", "HEX"),
                        help=msg("Repeat in ascending elevation order to set a color at each height in metres.",
                                 "按海拔递增顺序重复使用，为每个高度（米）指定 #RRGGBB 颜色。"))
    common.add_argument("--color-mode", choices=("linear", "bands"),
                        help=msg("Blend between elevation colors (linear, default) or use each as a band lower bound.",
                                 "linear 在色标间渐变（默认），bands 将每个色标作为一个分带的下限。"))
    common.add_argument("--texture", metavar="RGB_TIF", help=msg("Drape a registered 8-bit RGB/RGBA image.", "叠加带坐标的 8 位 RGB/RGBA 影像。"))
    common.add_argument("--texture-credit", help=msg("Imagery attribution; defaults to its copyright tag.", "影像署名，默认读取影像版权字段。"))
    common.add_argument("--shade-strength", type=float, help=msg(
        "Amount of relief mixed into color, 0–1 (tints 1, imagery 0.5).",
        "彩色图中晕渲的强度，0–1（高程色带默认 1，影像默认 0.5）。"))
    common.add_argument("--water-plains", action=argparse.BooleanOptionalAction, default=None, help=msg(
        "Tint mapped water pale blue and broad flat land off-white. Uses ESA WorldCover 2021 unless a local mask is supplied.",
        "水体设为浅蓝，平坦陆地设为柔白。默认读取 ESA WorldCover 2021，也可用本地掩膜。"))
    common.add_argument("--water-mask", metavar="TIF", help=msg(
        "Local water mask (0 land, 1 water, 255 or NoData unknown). Enables --water-plains.",
        "本地水体掩膜（0 陆地、1 水体、255 或 NoData 未知），指定后启用水体与平原设色。"))
    common.add_argument("--water-color", help=msg("Water color in #RRGGBB.", "水体色值，格式为 #RRGGBB。"))
    common.add_argument("--plain-color", help=msg("Plain color in #RRGGBB.", "平原色值，格式为 #RRGGBB。"))
    common.add_argument("--plain-slope", type=float, metavar="DEG", help=msg(
        "Fade the plain tint out by this slope in degrees (default 6).", "平原设色完全淡出的坡度，默认 6°。"))
    common.add_argument("--plain-radius", type=float, metavar="METERS", help=msg(
        "Distance for the surrounding relief check (default 250 m).", "检验周围地形起伏的距离，默认 250 米。"))
    actions.add_parser("render", parents=[draw, common], help=render_help, description=render_help, **parser_options)
    model_help = msg("Trace cast shadows on a saved Blender terrain and export a north-up map.",
                     "从已保存的 Blender 地形计算投影，导出北向二维地图。")
    model = actions.add_parser("from-blend", parents=[common], help=model_help, description=model_help, **parser_options)
    model.add_argument("scene", type=Path, help=msg("Saved TopoForge .blend scene.", "已保存的 TopoForge .blend 场景。"))
    model.add_argument("--grid", help=msg("Optional north-up GeoTIFF defining the frame in the model CRS.",
                                         "可选北向 GeoTIFF，定义模型投影下的出图范围和像元。"))
    model.add_argument("--object", help=msg("Terrain mesh name (default Terrain).", "地形网格物体名，默认 Terrain。"))
    return cli.parse_args(group_format_options(argv))


def selected_formats(value):
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
        raise ValueError("formats 需要是 png、svg、pdf 中的一项或多项。")
    requested = {ext.lower() for item in items for ext in item.replace(",", " ").split()}
    if not requested or requested.difference(FORMATS):
        raise ValueError("图片格式可选 png、svg 和 pdf，至少选择一种。三维模型使用 --blender。")
    return [ext for ext in FORMATS if ext in requested]


def read_config(args):
    from .color_relief import elevation_stops, stops

    cfg = DEFAULTS.copy()
    scene_mode = args.action == "from-blend"
    if scene_mode:
        cfg.update(grid=None, object="Terrain")
    values = {}
    if args.config:
        values = json.loads(args.config.read_text(encoding="utf-8"))
        if not isinstance(values, dict):
            raise ValueError("配置文件需要包含一个 JSON 对象。")
        unknown = set(values) - cfg.keys()
        if unknown:
            raise ValueError(f"未知配置项 {', '.join(sorted(unknown))}")
        for name in RESOURCE_OPTIONS:
            value = values.get(name)
            if isinstance(value, str) and value and not (name in FONT_OPTIONS and value in FONT_FAMILIES):
                values[name] = str((args.config.parent / Path(value).expanduser()).resolve())
        cfg.update(values)
    for field in cfg:
        override = getattr(args, field, None)
        if override is not None:
            cfg[field] = override
    if args.color_stops is not None:
        if args.palette is not None or args.texture is not None or args.color_range is not None:
            raise ValueError("--color-stop 已指定海拔与颜色，不能同时指定 --palette、--texture 或 --color-range。")
        cfg.update(palette="white", texture=None, color_range=None)
    elif args.palette is not None or args.texture is not None:
        cfg["color_stops"] = None
        if args.color_mode is None and (args.texture is not None or args.palette == "white"):
            cfg["color_mode"] = "linear"
    if args.palette is not None and args.texture is None:
        cfg["texture"] = None
    if args.texture is not None:
        if args.palette is None:
            cfg["palette"] = "white"
        if args.color_range is None:
            cfg["color_range"] = None
    cfg["formats"] = selected_formats(cfg["formats"])
    if cfg["view"] is not None:
        angles = cfg["view"]
        if (not isinstance(angles, list) or len(angles) != 2 or
                not all(type(v) in (int, float) and math.isfinite(v) for v in angles)):
            raise ValueError("view 需要两个有限数值 [方位角, 俯角]。")
        azimuth, elevation = map(float, angles)
        if not 0 <= azimuth <= 360 or not 0 <= elevation <= 90:
            raise ValueError("view 方位角范围为 0–360°，俯角范围为 0–90°。")
        cfg["view"] = [0.0 if elevation == 90 else azimuth % 360, elevation]
    if args.water_plains is None and (args.water_mask is not None or
                                      (cfg["water_mask"] is not None and "water_plains" not in values)):
        cfg["water_plains"] = True
    if type(cfg["water_plains"]) is not bool:
        raise ValueError("water_plains 需要是布尔值。")
    if cfg["water_mask"] is not None:
        if not isinstance(cfg["water_mask"], str) or not cfg["water_mask"]:
            raise ValueError("water_mask 需要是本地文件路径。")
        cfg["water_mask"] = str(Path(cfg["water_mask"]).expanduser().resolve())
        if cfg["water_plains"] and not Path(cfg["water_mask"]).is_file():
            raise ValueError("water_mask 需要指向可读取的水体掩膜。")
    for k in ("water_color", "plain_color"):
        if not isinstance(cfg[k], str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", cfg[k]):
            raise ValueError(f"{k} 需要采用 #RRGGBB 格式。")
        cfg[k] = cfg[k].upper()
    for k in ("plain_slope", "plain_radius"):
        if type(cfg[k]) not in (int, float) or not math.isfinite(cfg[k]) or cfg[k] <= 0:
            raise ValueError(f"{k} 需要是大于零的有限值。")
    if cfg["plain_slope"] > 90:
        raise ValueError("plain_slope 不能超过 90°。")
    for field in (*LIGHT, "resolution"):
        value = cfg[field]
        if field == "resolution" and value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{field} 需要是有限数值。")
        if field not in ("shadow", "highlight"):
            cfg[field] = float(value)
    if (cfg["z_factor"] < 0 or not 0 <= cfg["azimuth"] <= 360
            or not 0 <= cfg["altitude"] <= 90 or cfg["gamma"] <= 0):
        raise ValueError("请核对光照参数。z_factor ≥ 0，方位角 0–360°，高度角 0–90°，gamma > 0。")
    if (any(type(cfg[k]) != int for k in ("shadow", "highlight"))
            or not 1 <= cfg["shadow"] < cfg["highlight"] <= 255):
        raise ValueError("灰度端点需要是整数，满足 1 ≤ shadow < highlight ≤ 255。")
    if cfg["resolution"] is not None and cfg["resolution"] <= 0:
        raise ValueError("resolution 需要大于零。")
    if not isinstance(cfg["resampling"], str) or cfg["resampling"] not in RESAMPLING:
        raise ValueError("resampling 可选 bilinear、average。")
    if type(cfg["tile_grid"]) != int or cfg["tile_grid"] < 1 or args.workers < 1:
        raise ValueError("tile_grid 和 workers 需要是正整数。")
    if type(cfg["png_long_edge"]) != int or cfg["png_long_edge"] < 1:
        raise ValueError("png_long_edge 需要是正整数。")
    if type(cfg["blender"]) is not bool or type(cfg["mesh_long_edge"]) != int or cfg["mesh_long_edge"] < 2:
        raise ValueError("blender 需要是布尔值，mesh_long_edge 需要是至少为 2 的整数。")
    if cfg["band"] is not None and (type(cfg["band"]) != int or cfg["band"] < 1):
        raise ValueError("band 需要是从 1 开始的整数。")
    if cfg["z_unit"] not in Z_UNITS:
        raise ValueError("z_unit 可选 auto、m、ft、us-ft。")
    if any(not isinstance(cfg[k], str) for k in ("title", "title_en", "credit", "source_url", "target_crs")):
        raise ValueError("标题、署名、来源链接和目标坐标系需要使用字符串。")
    for name in FONT_OPTIONS:
        value = cfg[name]
        if value is None or value in FONT_FAMILIES:
            continue
        if not isinstance(value, str) or not Path(value).expanduser().is_file():
            raise ValueError(f"{name} 需要使用内置字体或指向可读取的本地字体文件。")
        cfg[name] = str(Path(value).expanduser().resolve())
    stops(cfg["palette"])
    if cfg["color_mode"] not in ("linear", "bands"):
        raise ValueError("color_mode 可选 linear 或 bands。")
    if cfg["color_stops"] is not None:
        if cfg["palette"] != "white" or cfg["texture"] is not None or cfg["color_range"] is not None:
            raise ValueError("color_stops 已定义配色和范围，请移除其他色带、color_range 或 texture。")
        cfg["color_stops"] = elevation_stops(cfg["color_stops"])
    elif cfg["color_mode"] == "bands" and cfg["palette"] == "white":
        raise ValueError("bands 分带需要高程色带或 color_stops。")
    strength = cfg["shade_strength"]
    if strength is not None and (type(strength) not in (int, float) or not 0 <= strength <= 1):
        raise ValueError("shade_strength 需要在 0 到 1 之间。")
    if cfg["color_range"] is not None:
        bounds = cfg["color_range"]
        if (not isinstance(bounds, list) or len(bounds) != 2 or
                not all(type(v) in (int, float) and math.isfinite(v) for v in bounds) or bounds[0] >= bounds[1]):
            raise ValueError("color_range 需要两个递增且有限的海拔值（米）。")
    if not isinstance(cfg["texture_credit"], str):
        raise ValueError("texture_credit 需要是文本。")
    if cfg["texture"] is not None:
        if not isinstance(cfg["texture"], str) or not Path(cfg["texture"]).expanduser().is_file():
            raise ValueError("texture 需要指向带坐标的 RGB 影像。")
        if cfg["palette"] != "white" or cfg["color_range"] is not None:
            raise ValueError("选择 RGB 贴图时请移除高程配色及色带范围。")
        cfg["texture"] = str(Path(cfg["texture"]).expanduser().resolve())
    if scene_mode:
        cfg.update(band=1, target_crs="source", resolution=None, resampling="bilinear", z_unit="m", blender=False)
        for name in ("z_factor", "azimuth", "altitude"):
            if getattr(args, name) is None and name not in values:
                cfg[name] = None  # Inherit the saved mesh scale and sun direction.
        if cfg["grid"] is not None:
            if not isinstance(cfg["grid"], str) or not Path(cfg["grid"]).expanduser().is_file():
                raise ValueError("grid 需要指向与模型同投影的北向栅格。")
            cfg["grid"] = str(Path(cfg["grid"]).expanduser().resolve())
        if not isinstance(cfg["object"], str) or not cfg["object"]:
            raise ValueError("object 需要是地形网格物体名。")
    return cfg
