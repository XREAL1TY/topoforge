"""Export clean and annotated maps from one terrain image and one footer layout."""
import math
import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import matplotlib as mpl
import numpy as np
import rasterio as rio
from PIL import Image, ImageFont, PngImagePlugin
from pyproj import Transformer
from rasterio.enums import Resampling

from .options import FONT_OPTIONS, FORMATS as FORMATS
from .workspace import BUNDLE

INK, SECONDARY = "#20231f", "#51564f"
WORDMARK = "TopaForge"
SIGNATURE_FONT = BUNDLE / "assets/fonts/Allura-Regular.ttf"
MPL_FONTS = Path(mpl.get_data_path()) / "fonts/ttf"
VALUE_FONT = MPL_FONTS / "DejaVuSans-Bold.ttf"
FONT_PAIRS = (
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
     "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
    tuple(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / f) for f in ("segoeui.ttf", "segoeuib.ttf")),
)


class Faces(NamedTuple):
    title: Path
    label: Path
    bold: Path
    signature: Path


def font_files(value):
    stems = {"sans": "DejaVuSans", "serif": "DejaVuSerif", "mono": "DejaVuSansMono"}
    if value in stems:
        return MPL_FONTS / (stems[value] + ".ttf"), MPL_FONTS / (stems[value] + "-Bold.ttf")
    path = SIGNATURE_FONT if value == "allura" else Path(value)
    return path, path


def has_bold_weight(path):
    from fontTools.ttLib import TTFont, TTLibError

    try:
        with TTFont(path, fontNumber=0, lazy=True) as face:
            return ("OS/2" in face and face["OS/2"].usWeightClass >= 600) or bool(face["head"].macStyle & 1)
    except (TTLibError, KeyError) as exc:
        raise ValueError(f"无法读取粗体字体 {Path(path).name}。请选择 TTF、OTF 或 TTC 文件。") from exc


def choose_fonts(cfg, title):
    pairs = [font_files(cfg["font"])] if cfg["font"] else [font_files("sans")] + [
        pair for pair in FONT_PAIRS if all(Path(p).is_file() for p in pair)]
    for regular, heavy in pairs:
        title_face = font_files(cfg["title_font"])[1] if cfg["title_font"] else Path(heavy)
        heading = font(title_face, 30)
        missing = bytes(heading.getmask("\U0010ffff"))
        if all(ch.isspace() or bytes(heading.getmask(ch)) != missing for ch in set(title)):
            break
    else:
        raise ValueError("当前字体缺少标题中的字形，可用 --title-font 选择支持该地名的字体。")
    label = font_files(cfg["label_font"])[0] if cfg["label_font"] else Path(regular)
    bold = font_files(cfg["bold_font"])[1] if cfg["bold_font"] else Path(heavy)
    if not has_bold_weight(bold):
        if cfg["bold_font"]:
            raise ValueError("--bold-font 需要使用粗体字体文件或内置的 sans、serif、mono。")
        bold = VALUE_FONT
    signature = font_files(cfg["signature_font"] or "allura")[0]
    return Faces(title_face, label, bold, signature)


def font(path, size):
    try:
        return ImageFont.truetype(str(path), size)
    except OSError as exc:
        raise ValueError(f"无法读取字体 {Path(path).name}。请选择 TTF、OTF 或 TTC 文件。") from exc


def english_title(explicit, original):
    text = unicodedata.normalize("NFC", " ".join((explicit or original).split()))
    valid_text = all((ch.isascii() and ch.isprintable()) or ch in "’‘“”–—‑…·°"
                     or unicodedata.name(ch, "").startswith("LATIN ") for ch in text)
    if valid_text and any(ch.isalpha() for ch in text):
        return text
    if explicit:
        raise ValueError("--title-en 需要使用英文或地名的拉丁转写，例如 Hukou Gorge。")
    return "Terrain Relief"


def fit_title(text, face, size, width):
    face_size = font(face, size)
    length = face_size.getlength(text)
    if length <= width:
        return text, face_size
    face_size = font(face, max(round(size * 0.70), int(size * width / length)))
    if face_size.getlength(text) <= width:
        return text, face_size
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if face_size.getlength(text[:mid] + "…") <= width:
            low = mid
        else:
            high = mid - 1
    return text[:low].rstrip() + "…", face_size


def terrain_image(raster, grid, long_edge):
    aspect = (grid.width * grid.transform.a) / (-grid.height * grid.transform.e)
    size = (long_edge, max(1, round(long_edge / aspect))) if aspect >= 1 else (
        max(1, round(long_edge * aspect)), long_edge)
    with rio.open(raster) as src:
        shape = (min(size[1], src.height), min(size[0], src.width))
        if src.tags().get("TOPOFORGE_COLOR"):
            data = src.read([1, 2, 3], masked=True, out_shape=(3, *shape), resampling=Resampling.average)
            relief = Image.fromarray(np.moveaxis(data.filled(0), 0, -1))
            mask = np.ma.getmaskarray(data).any(axis=0)
        else:
            data = src.read(1, masked=True, out_shape=shape, resampling=Resampling.average)
            relief = Image.fromarray(data.filled(0))
            mask = np.ma.getmaskarray(data)
    if mask.any():
        relief.putalpha(Image.fromarray(np.where(mask, 0, 255).astype("uint8")))
    return relief if relief.size == size else relief.resize(size, Image.Resampling.BILINEAR)


@dataclass(frozen=True)
class Label:
    element_id: str
    text: str
    x: float
    y: float
    face: str | Path
    size: int
    color: str
    align: str = "left"


@dataclass(frozen=True)
class ScaleBar:
    box: tuple[int, int, int, int]
    length_m: float
    bar_px: int
    metres_per_px: float
    caption: str
    face: str | Path
    size: int


@dataclass(frozen=True)
class Footer:
    width: int
    height: int
    divider_x: int
    labels: tuple[Label, ...]
    scale: ScaleBar | None


def footer_layout(map_width, metres_per_px, lon, lat, title, cfg, faces):
    width = max(640, map_width)
    pad = round(width * 0.036)
    text_x, divider = round(width * 0.38), round(width * 0.755)
    scale_left = round(width * 0.555)
    scale_right = divider - round(width * 0.025)
    size = max(11, round(width * 0.0155))
    scale_size = size
    regular = font(faces.label, size)
    emphasis = faces.bold
    center = f"{abs(lat):.3f}° {'N' if lat >= 0 else 'S'}    {abs(lon):.3f}° {'E' if lon >= 0 else 'W'}"
    fields = (
        ("relief", "Relief", f"{cfg['z_factor']:g}X"),
        ("light", "Light", f"{cfg['azimuth']:g}°/{cfg['altitude']:g}°"),
    )
    if metres_per_px is None:
        azimuth, elevation = cfg["view"]
        fields += (("view", "View", f"{azimuth:g}°/{elevation:g}°"),)
    gap = round(width * 0.013)
    bold = font(emphasis, size)
    key_width = max(regular.getlength(key) for _, key, _ in fields)
    value_width = max(bold.getlength(value) for _, _, value in fields)
    right_edge = scale_left if metres_per_px is not None else divider
    available = right_edge - round(width * 0.022) - text_x - gap
    if key_width + value_width > available:
        size = max(1, math.floor(size * available / (key_width + value_width)))
        regular = font(faces.label, size)
        key_width = max(regular.getlength(key) for _, key, _ in fields)
    value_x = text_x + math.ceil(key_width) + gap
    place_width = text_x - 2 * pad
    heading, head = fit_title(title, faces.title, round(width * 0.026), place_width)
    center_size = max(1, min(size, math.floor(size * place_width / regular.getlength(center))))
    first_y = max(round(width * 0.025), math.ceil(head.size * 0.8))
    row_pitch = max(round(width * 0.026), math.ceil((head.size + center_size) / 2) + round(width * 0.004))
    title_y = first_y + (len(fields) - 2) * row_pitch / 2
    labels = [
        Label("place-title", heading, pad, title_y, faces.title, head.size, INK),
        Label("map-center", center, pad, title_y + row_pitch, faces.label, center_size, SECONDARY),
    ]
    for row, (field, key, value) in enumerate(fields):
        y = first_y + row * row_pitch
        labels.append(Label(field + "-label", key, text_x, y, faces.label, size, SECONDARY))
        labels.append(Label(field + "-value", value, value_x, y, emphasis, size, "#000000"))

    # Center the ruler beside the two settings, within its own column before the signature.
    height = 2 * first_y + (len(fields) - 1) * row_pitch
    scale_height = max(18, round(width * 0.023))
    scale_top = (height - scale_height) // 2
    signature = font(faces.signature, round(width * 0.055))
    available = width - divider - 1.5 * pad
    ink = signature.getbbox(WORDMARK)
    span = max(ink[2] - ink[0], signature.getlength(WORDMARK))
    if span > available:
        signature = font(faces.signature, max(1, math.floor(signature.size * available / span)))
    labels.append(Label("wordmark", WORDMARK, (divider + width) / 2, height * 0.49,
                        faces.signature, signature.size, INK, "center"))
    if metres_per_px is None:
        return Footer(width, height, divider, tuple(labels), None)

    # Calibrate against the map width even when the footer is wider than the map.
    scale_inset = round(width * 0.021)
    content_width = scale_right - scale_left - scale_inset
    limit = min(0.13 * width, max(2, 0.8 * map_width), 0.68 * content_width) * metres_per_px
    decade = 10 ** math.floor(math.log10(limit))
    metres = max(n * decade for n in (1, 2, 5) if n * decade <= limit)
    bar = max(1, round(metres / metres_per_px))
    distance = f"{metres / 1000:g} km" if metres >= 1000 else f"{metres:g} m"
    caption_width = font(emphasis, scale_size).getlength(distance)
    if caption_width > content_width - bar:
        scale_size = max(1, math.floor(scale_size * (content_width - bar) / caption_width))
    scale_width = bar + scale_inset + math.ceil(font(emphasis, scale_size).getlength(distance))
    x = (scale_left + scale_right - scale_width) // 2
    box = (x, scale_top, x + scale_width, scale_top + scale_height)
    return Footer(width, height, divider, tuple(labels),
                  ScaleBar(box, metres, bar, metres_per_px, distance, emphasis, scale_size))


def add_scale_bar(fig, footer, page_height, dpi):
    from matplotlib.font_manager import FontProperties

    scale = footer.scale
    left, top, right, bottom = scale.box
    width, height = right - left, bottom - top
    # A single SVG group holds the ruler, ticks and its distance label.
    axes = fig.add_axes((left / footer.width, (footer.height - bottom) / page_height,
                         width / footer.width, height / page_height), frameon=False, zorder=5)
    axes.set_gid("map-scale")
    axes.set_axis_off()
    axes.set_xlim(0, width)
    axes.set_ylim(height, 0)
    weight = max(1, footer.width * 0.0014)
    start = math.ceil(weight)
    end, y = start + scale.bar_px, height / 2
    tick = max(2, round(footer.width * 0.003))
    stroke = dict(color=INK, linewidth=weight * 72 / dpi, solid_capstyle="butt")
    axes.plot([start, end], [y, y], gid="scale-bar", **stroke)
    for name, x in (("scale-start", start), ("scale-end", end)):
        axes.plot([x, x], [y - tick, y + tick], gid=name, **stroke)
    face = FontProperties(fname=str(scale.face), size=scale.size * 72 / dpi)
    axes.text(end + round(footer.width * 0.011), y, scale.caption, fontproperties=face,
              va="center", color="#000000", gid="scale-distance", parse_math=False)


def add_footer(fig, footer, page_height, dpi):
    """Place artists in footer-local pixels. The same positions drive all three backends."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
    from matplotlib.transforms import Affine2D

    w, h = footer.width, footer.height
    coords = Affine2D().scale(1 / w, -1 / page_height).translate(0, h / page_height) + fig.transFigure
    fig.add_artist(Rectangle((0, 0), w, h, transform=coords, facecolor="white",
                             linewidth=0, edgecolor="none", zorder=2))
    for label in footer.labels:
        face = FontProperties(fname=str(label.face), size=label.size * 72 / dpi)
        fig.text(label.x, label.y, label.text, transform=coords, fontproperties=face,
                 ha=label.align, va="center", color=label.color, parse_math=False,
                 gid=label.element_id, zorder=6 if label.element_id == "wordmark" else 4)

    fig.add_artist(Line2D((footer.divider_x, footer.divider_x), (h * 0.18, h * 0.82),
                          transform=coords, color="#b7bcb6", linewidth=max(1, w / 1100) * 72 / dpi,
                          solid_capstyle="butt", gid="footer-divider", zorder=3))
    if footer.scale is not None:
        add_scale_bar(fig, footer, page_height, dpi)


def save_pngs(clean, preview, relief, footer, map_x, meta):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    info = PngImagePlugin.PngInfo()
    for field, value in meta.items():
        if value:
            info.add_itxt(field, value)
    relief.save(clean, pnginfo=info)
    # A power-of-two DPI maps the footer dimensions to exact integer pixels in Agg.
    dpi = 128
    fig = Figure(figsize=(footer.width / dpi, footer.height / dpi), dpi=dpi, layout="none")
    canvas = FigureCanvasAgg(fig)
    add_footer(fig, footer, footer.height, dpi)
    canvas.draw()
    band = Image.fromarray(np.asarray(canvas.buffer_rgba())).convert("RGB")
    mode = "RGBA" if "A" in relief.getbands() else "RGB"
    annotated = Image.new(mode, (footer.width, relief.height + footer.height), "white")
    annotated.paste(relief, (map_x, 0))
    annotated.paste(band, (0, relief.height))
    annotated.save(preview, pnginfo=info)
    fig.clear()


def save_vector(path, relief, meta, footer=None):
    """Keep the sampled map as an image and the footer as native vector artwork."""
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    pdf = path.suffix == ".pdf"
    dpi = 300 if pdf else 96
    width = footer.width if footer else relief.width
    height = relief.height + (footer.height if footer else 0)
    left = (width - relief.width) // 2
    bottom = (height - relief.height) / height
    fig = Figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor="none", layout="none")
    ax = fig.add_axes((left / width, bottom, relief.width / width, relief.height / height), frameon=False)
    ax.set_axis_off()
    ax.imshow(relief.convert("RGBA"), origin="upper", interpolation="none", aspect="auto")
    if footer:
        for edge, span in ((0, left), (left + relief.width, width - left - relief.width)):
            if span:
                fig.add_artist(Rectangle((edge / width, bottom), span / width, 1 - bottom,
                                         transform=fig.transFigure, facecolor="white", linewidth=0))
        add_footer(fig, footer, height, dpi)
    if pdf:
        metadata = {"Title": meta["Title"], "Creator": meta["Software"],
                    "Subject": "\n".join(filter(None, (meta["Source"], meta["Credit"]))),
                    "CreationDate": None, "ModDate": None}
    else:
        metadata = {"Title": meta["Title"], "Creator": meta["Software"], "Source": meta["Source"],
                    "Rights": meta["Credit"], "Date": None}
    fig.savefig(path, dpi=dpi, metadata=metadata, facecolor="none", edgecolor="none", pad_inches=0)
    fig.clear()


def pdf_font_type(faces):
    # Type 42 expects TrueType outlines. OpenType/CFF faces use vector Type 3
    # glyphs instead, which also works for CFF faces inside a collection.
    from fontTools.ttLib import TTFont

    for path in set(faces):
        with TTFont(path, fontNumber=0, lazy=True) as face:
            if "glyf" not in face:
                return 3
    return 42


def check_glyphs(footer):
    from fontTools.ttLib import TTFont

    text_by_font = {}
    for label in footer.labels:
        text_by_font.setdefault(label.face, set()).update(label.text)
    if footer.scale:
        text_by_font.setdefault(footer.scale.face, set()).update(footer.scale.caption)
    for path, chars in text_by_font.items():
        with TTFont(path, fontNumber=0, lazy=True) as face:
            cmap = face.getBestCmap() or {}
            missing = sorted(ch for ch in chars if not ch.isspace() and ord(ch) not in cmap)
        if missing:
            raise ValueError(f"字体 {Path(path).name} 缺少标注需要的字符 {''.join(missing)}。")


def export_images(raster, directory, cfg, title, grid, spacing, faces, source_name, exports, camera=None):
    meta = {"Title": title, "Software": "TopoForge", "Source": cfg["source_url"] or source_name,
            "Credit": cfg["credit"]}
    if camera is None:
        relief = terrain_image(raster, grid, cfg["png_long_edge"])
        cx, cy = grid.transform * (grid.width / 2, grid.height / 2)
        metres_per_px = float(spacing[0][grid.height // 2]) * grid.width / relief.width
    else:
        with Image.open(raster) as image:
            relief = image.convert("RGBA")
        if not relief.getchannel("A").getbbox():
            raise ValueError("当前视角看不到地形表面，请提高俯角或检查地形的渲染可见性。")
        edge = cfg["png_long_edge"]
        size = (edge, max(1, round(edge * .75)))
        if relief.size != size:  # Blender's minimum internal render dimension is four pixels.
            relief = relief.resize(size, Image.Resampling.LANCZOS)
        cx, cy = camera["target_xy_m"]
        metres_per_px = None
        meta["View"] = f"{camera['azimuth']:g}°/{camera['elevation']:g}°"
    lon, lat = Transformer.from_crs(grid.crs.to_wkt(), 4326, always_xy=True).transform(cx, cy)
    footer = footer_layout(relief.width, metres_per_px, lon, lat, title, cfg, faces)
    if any(cfg[key] for key in FONT_OPTIONS):
        check_glyphs(footer)
    map_x = (footer.width - relief.width) // 2
    pdf_type = pdf_font_type(faces) if "pdf" in cfg["formats"] else 42
    with mpl.rc_context({"svg.fonttype": "path", "svg.image_inline": True, "svg.hashsalt": "TopoForge",
                         "pdf.fonttype": pdf_type, "pdf.use14corefonts": False, "text.usetex": False,
                         "savefig.bbox": None, "image.composite_image": False}):
        for fmt, pair in exports.items():
            clean, preview = directory / pair["clean"], directory / pair["annotated"]
            if fmt == "png":
                save_pngs(clean, preview, relief, footer, map_x, meta)
            else:
                save_vector(clean, relief, meta)
                save_vector(preview, relief, meta, footer)
    geometry = {"title_en": title, "clean_size": list(relief.size),
                "annotated_size": [footer.width, relief.height + footer.height],
                "map_box": [map_x, 0, map_x + relief.width, relief.height],
                "footer_top": relief.height, "divider_x": footer.divider_x, "wordmark": WORDMARK}
    if footer.scale is None:
        return geometry, None
    x1, y1, x2, y2 = footer.scale.box
    geometry["scale_box"] = [x1, relief.height + y1, x2, relief.height + y2]
    return geometry, {"length_m": footer.scale.length_m, "bar_px": footer.scale.bar_px,
                      "ground_m_per_display_px": footer.scale.metres_per_px}
