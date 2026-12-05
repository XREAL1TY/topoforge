"""QGIS 3 Processing entry point. The renderer runs in its own Python environment."""

import json
import os
import shutil
import signal
import subprocess
from pathlib import Path

from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingContext, QgsProcessingException,
    QgsProcessingOutputFile, QgsProcessingOutputLayerDefinition, QgsProcessingOutputRasterLayer, QgsProcessingParameterFile,
    QgsProcessingParameterEnum, QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber,
    QgsProcessingParameterRasterLayer, QgsProcessingParameterString, QgsProperty,
)

FORMAT_OUTPUTS = {"png": ("CLEAN_PNG", "PREVIEW"), "svg": ("CLEAN_SVG", "PREVIEW_SVG"),
                  "pdf": ("CLEAN_PDF", "PREVIEW_PDF")}
PALETTES = ("white", "natural", "atlas", "lavender")
FONT_FIELDS = (("FONT", "基础字体"), ("TITLE_FONT", "地名标题"), ("LABEL_FONT", "标注与经纬度"),
               ("BOLD_FONT", "粗体数值与比例尺"), ("SIGNATURE_FONT", "TopaForge 签名"))


def launcher_path():
    here = Path(__file__).resolve().parents[2]
    personal = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    override = os.environ.get("TOPOFORGE_SKILL_DIR")
    roots = ((Path(override).expanduser(),) if override else
             (Path.home() / ".agents/skills/topoforge", here, personal / "skills/topoforge"))
    for root in roots:
        runner = root / "scripts/topoforge.mjs"
        if runner.is_file() and (root / "SKILL.md").is_file() and (root / "uv.lock").is_file():
            return runner.resolve()
    raise QgsProcessingException("找不到完整的 TopoForge。请安装到个人技能目录，或用 TOPOFORGE_SKILL_DIR 指向含 SKILL.md 的文件夹。")


def executable(name):
    override = os.environ.get("TOPOFORGE_" + name.upper())
    if override:
        return override
    binary = name + (".exe" if os.name == "nt" else "")
    found = shutil.which(binary)
    if found:
        return found
    for folder in (Path.home() / ".local/bin", Path.home() / ".cargo/bin", Path("/opt/homebrew/bin"),
                   Path("/usr/local/bin"), Path.home() / ".volta/bin",
                   Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "nodejs"):
        if (folder / binary).is_file():
            return str(folder / binary)
    raise QgsProcessingException(f"QGIS 找不到 {name}。请将它加入 PATH 或设置 TOPOFORGE_{name.upper()}。")


def execute(arguments, feedback, project):
    # QGIS ships a private Python/GDAL runtime. Its paths must not leak into uv's interpreter.
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "GDAL_DATA", "GDAL_DRIVER_PATH", "PROJ_LIB",
                 "PROJ_DATA", "VIRTUAL_ENV", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        env.pop(name, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["TOPOFORGE_UV"] = executable("uv")
    with subprocess.Popen(arguments, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=project,
                          start_new_session=os.name != "nt") as proc:
        while True:
            try:
                out, err = proc.communicate(timeout=0.4)
                break
            except subprocess.TimeoutExpired:
                if feedback.isCanceled():
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        try:
                            os.killpg(proc.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                    proc.communicate()
                    raise QgsProcessingException("已取消渲染。再次运行可复用已完成的分块。")
    details = err.decode("utf-8", errors="replace").strip()
    if proc.returncode:
        raise QgsProcessingException(details or f"渲染器退出码 {proc.returncode}")
    if details:
        feedback.pushInfo(details)
    return Path(json.loads(out.decode("utf-8"))["directory"])


class DemWhiteModel(QgsProcessingAlgorithm):
    def name(self):
        return "dem_white_model"

    def displayName(self):
        return "TopoForge"

    def group(self):
        return "地形制图"

    def groupId(self):
        return "terrain"

    def createInstance(self):
        return DemWhiteModel()

    def shortHelpString(self):
        return ("Select a local elevation GeoTIFF. The project stores maps in topoforge/outputs/ by default "
                "and reuses the personal TopoForge Python environment. The defaults are 3× vertical "
                "exaggeration and a 3 × 3 tile grid. An existing config.json can supply other settings. "
                "Each selected format produces clean and annotated maps. Leave formats empty to use "
                "the configuration or the PNG default. For smoother relief, set a coarser display pixel size "
                "in projected meters to average elevations before shading. Enable the Blender model to also export an editable "
                "terrain.blend using local Blender. For a saved scene, select its projected grid and .blend. "
                "Choose an elevation palette or a registered RGB image for a color map. Water and plains "
                "can use ESA WorldCover or a local 0/1 water mask.\n\n"
                "选择本地高程 GeoTIFF。默认将地图写入工程的 topoforge/outputs/，复用个人技能的 Python 环境。"
                "默认使用 3 倍垂直夸张和 3 × 3 分块。"
                "可用已有的 config.json 调整设置。每个所选格式都导出纯地形和标注两版。"
                "格式留空时沿用配置，默认 PNG。可填写较粗的展示像元边长，先平均高程再晕渲。"
                "启用 Blender 模型后使用本机 Blender 额外生成可编辑的 terrain.blend。"
                "从已有场景出图时，选择模型原投影的参考栅格和 .blend。彩色制图可选高程色带或配准 RGB 影像。"
                "浅蓝水体与柔白平原可使用 ESA WorldCover 或本地 0/1 水体掩膜。")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer("DEM", "高程 GeoTIFF / Blender 地图参考网格"))
        self.addParameter(QgsProcessingParameterFile("PROJECT_DIR", "项目目录（默认使用已保存的 QGIS 工程目录）",
                          behavior=QgsProcessingParameterFile.Folder, optional=True))
        self.addParameter(QgsProcessingParameterFolderDestination("OUT", "项目 topoforge/ 内的成果目录（默认 outputs）",
                          optional=True, createByDefault=False))
        self.addParameter(QgsProcessingParameterFile("CONFIG", "渲染配置", extension="json", optional=True))
        self.addParameter(QgsProcessingParameterFile("SCENE", "从已保存的 Blender 地形计算阴影", extension="blend", optional=True))
        self.addParameter(QgsProcessingParameterEnum("PALETTE", "地形配色", defaultValue=0,
                          options=["沿用配置", *PALETTES]))
        self.addParameter(QgsProcessingParameterString("COLOR_STOPS", "海拔色标（每行填写米数和 #RRGGBB，按海拔递增）",
                          multiLine=True, optional=True))
        self.addParameter(QgsProcessingParameterEnum("COLOR_MODE", "海拔颜色过渡", defaultValue=0,
                          options=["沿用配置", "连续渐变", "海拔分带"]))
        for key, name in FONT_FIELDS:
            self.addParameter(QgsProcessingParameterString(key, f"{name}（字体文件或内置字体名称）", optional=True))
        self.addParameter(QgsProcessingParameterRasterLayer("TEXTURE", "地表真彩色 RGB 影像", optional=True))
        self.addParameter(QgsProcessingParameterEnum("WATER_PLAINS", "浅蓝水体与柔白平原", defaultValue=0,
                          options=["沿用配置（默认关闭）", "启用", "关闭"]))
        self.addParameter(QgsProcessingParameterRasterLayer("WATER_MASK", "本地水体掩膜（0 陆地、1 水体）", optional=True))
        self.addParameter(QgsProcessingParameterNumber("DISPLAY_RESOLUTION", "展示降采样像元边长（投影米，留空沿用配置）",
                          type=QgsProcessingParameterNumber.Double, minValue=0, optional=True))
        self.addParameter(QgsProcessingParameterEnum("FORMATS", "图片格式（留空沿用配置，默认 PNG）",
                          options=[fmt.upper() for fmt in FORMAT_OUTPUTS], allowMultiple=True,
                          defaultValue=[], optional=True))
        self.addParameter(QgsProcessingParameterEnum("MODEL_MODE", "Blender 地形模型",
                          options=["沿用配置（默认关闭）", "导出 .blend", "关闭"], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber("MESH_LONG_EDGE", "网格长边采样点数（留空沿用配置）",
                          type=QgsProcessingParameterNumber.Integer, minValue=2, optional=True))
        self.addParameter(QgsProcessingParameterNumber("VIEW_AZIMUTH", "展示相机方位角（自网格北顺时针，与俯角一起填写）",
                          type=QgsProcessingParameterNumber.Double, minValue=0, maxValue=360, optional=True))
        self.addParameter(QgsProcessingParameterNumber("VIEW_ELEVATION", "展示相机俯角（水平 0°，北向正俯视 90°）",
                          type=QgsProcessingParameterNumber.Double, minValue=0, maxValue=90, optional=True))
        self.addOutput(QgsProcessingOutputRasterLayer("RELIEF", "地形白模"))
        self.addOutput(QgsProcessingOutputRasterLayer("COLOR_RELIEF", "彩色地形"))
        self.addOutput(QgsProcessingOutputRasterLayer("MAPPED_WATER", "已对齐的水体掩膜"))
        self.addOutput(QgsProcessingOutputRasterLayer("CAST_SHADOW", "山体投影掩膜"))
        self.addOutput(QgsProcessingOutputRasterLayer("DISPLAY_DEM", "面积平均后的高程"))
        self.addOutput(QgsProcessingOutputFile("BLEND", "Blender 地形模型"))
        for fmt, (clean, annotated) in FORMAT_OUTPUTS.items():
            self.addOutput(QgsProcessingOutputFile(annotated, f"英文标注 {fmt.upper()}"))
            self.addOutput(QgsProcessingOutputFile(clean, f"无标注 {fmt.upper()}"))
            self.addOutput(QgsProcessingOutputFile(f"VIEW_{fmt.upper()}", f"自定义视角 {fmt.upper()}"))
            self.addOutput(QgsProcessingOutputFile(f"VIEW_PREVIEW_{fmt.upper()}", f"标注视角 {fmt.upper()}"))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, "DEM", context)
        if layer is None or not Path(layer.source()).is_file():
            raise QgsProcessingException("请选择源文件在本机的高程 GeoTIFF 图层。")
        project = self.parameterAsFile(parameters, "PROJECT_DIR", context)
        if not project and context.project() is not None:
            saved = context.project().fileName()
            if saved and Path(saved).is_file():
                project = str(Path(saved).resolve().parent)
        if not project or not Path(project).is_dir():
            raise QgsProcessingException("请选择项目目录，或先保存 QGIS 工程。")
        raw_out = parameters.get("OUT")
        if isinstance(raw_out, QgsProcessingOutputLayerDefinition):
            raw_out = raw_out.sink
        if isinstance(raw_out, QgsProperty):
            raw_out, ok = raw_out.valueAsString(context.expressionContext())
            if not ok:
                raise QgsProcessingException("无法读取输出目录。")
        # Resolving TEMPORARY_OUTPUT through QGIS would create a folder outside the project.
        folder = str(raw_out) if raw_out not in (None, "", "TEMPORARY_OUTPUT") else None
        config = self.parameterAsFile(parameters, "CONFIG", context)
        scene = self.parameterAsFile(parameters, "SCENE", context)
        source = ["from-blend", scene, "--grid", layer.source()] if scene else ["render", layer.source()]
        args = [executable("node"), str(launcher_path()), *source]
        if folder:
            args.extend(["--out", folder])
        if config:
            args.extend(["--config", config])
        palette = self.parameterAsEnum(parameters, "PALETTE", context)
        if palette:
            args.extend(["--palette", PALETTES[palette - 1]])
        for line in self.parameterAsString(parameters, "COLOR_STOPS", context).splitlines():
            if line.strip():
                pair = line.split()
                if len(pair) != 2:
                    raise QgsProcessingException("每行海拔色标应为米数和颜色，例如 1500 #79A391。")
                args.extend(["--color-stop", *pair])
        color_mode = self.parameterAsEnum(parameters, "COLOR_MODE", context)
        if color_mode:
            args.extend(["--color-mode", ("linear", "bands")[color_mode - 1]])
        for key, _ in FONT_FIELDS:
            value = self.parameterAsString(parameters, key, context).strip()
            if value:
                args.extend(["--" + key.lower().replace("_", "-"), value])
        texture = self.parameterAsRasterLayer(parameters, "TEXTURE", context)
        if texture is not None:
            args.extend(["--texture", texture.source()])
        overlay = self.parameterAsEnum(parameters, "WATER_PLAINS", context)
        if overlay in (1, 2):
            args.append("--water-plains" if overlay == 1 else "--no-water-plains")
        water_mask = self.parameterAsRasterLayer(parameters, "WATER_MASK", context)
        if water_mask is not None and overlay != 2:
            args.extend(["--water-mask", water_mask.source()])
        if not scene and parameters.get("DISPLAY_RESOLUTION") not in (None, ""):
            resolution = self.parameterAsDouble(parameters, "DISPLAY_RESOLUTION", context)
            args.extend(["--resolution", str(resolution), "--resampling", "average"])
        model_mode = self.parameterAsEnum(parameters, "MODEL_MODE", context)
        if not scene and model_mode in (1, 2):
            args.append("--blender" if model_mode == 1 else "--no-blender")
        if not scene and parameters.get("MESH_LONG_EDGE") not in (None, ""):
            samples = self.parameterAsInt(parameters, "MESH_LONG_EDGE", context)
            args.extend(["--mesh-long-edge", str(samples)])
        angles = [self.parameterAsDouble(parameters, key, context) for key in ("VIEW_AZIMUTH", "VIEW_ELEVATION")
                  if parameters.get(key) not in (None, "")]
        if len(angles) == 1:
            raise QgsProcessingException("请同时填写展示相机的方位角和俯角。")
        if angles:
            args.extend(["--view", *map(str, angles)])
        # QGIS can resolve an absent optional multi-enum to index 0. Only an
        # explicit selection should override formats supplied by the saved config.
        if parameters.get("FORMATS") not in (None, "", []):
            selected = self.parameterAsEnums(parameters, "FORMATS", context)
            options = tuple(FORMAT_OUTPUTS)
            if selected:
                args.extend(["--formats", *(options[i] for i in selected)])
        feedback.pushInfo("正在渲染地形，完整成果将写入输出目录。")
        result = execute(args, feedback, project)
        raster = str(result / "white-model.tif")
        manifest = json.loads((result / "manifest.json").read_text(encoding="utf-8"))
        outputs = {"OUT": str(result.parent), "RELIEF": raster}
        if "color" in manifest:
            outputs["COLOR_RELIEF"] = str(result / manifest["color"]["file"])
            if "water_plains" in manifest["color"]:
                outputs["MAPPED_WATER"] = str(result / manifest["color"]["water_plains"]["file"])
        if "model_render" in manifest:
            outputs["CAST_SHADOW"] = str(result / manifest["model_render"]["cast_shadow"])
        if context.project() is not None:
            settings = json.loads((result / "config.json").read_text(encoding="utf-8"))
            label = f"{settings['title']} · {settings['z_factor']:g}× · 光向 {settings['azimuth']:g}°"
            key = "COLOR_RELIEF" if "COLOR_RELIEF" in outputs else "RELIEF"
            details = QgsProcessingContext.LayerDetails(label, context.project(), key)
            details.forceName = True
            context.addLayerToLoadOnCompletion(outputs[key], details)
        if "elevation" in manifest:
            outputs["DISPLAY_DEM"] = str(result / manifest["elevation"])
        if "model" in manifest:
            outputs["BLEND"] = str(result / manifest["model"]["file"])
        for fmt, pair in manifest["exports"].items():
            clean, annotated = FORMAT_OUTPUTS[fmt]
            outputs[clean] = str(result / pair["clean"])
            outputs[annotated] = str(result / pair["annotated"])
        for fmt, pair in manifest.get("view", {}).get("exports", {}).items():
            outputs[f"VIEW_{fmt.upper()}"] = str(result / pair["clean"])
            outputs[f"VIEW_PREVIEW_{fmt.upper()}"] = str(result / pair["annotated"])
        return outputs
