# 制图参数与成果

[English](map-settings.md) · 简体中文 · [TopoForge](../SKILL.zh-CN.md)

## 网格、光照与图片尺寸

| 选项 | 作用 |
| --- | --- |
| `--target-crs EPSG:32649` | 选择适合当地的米制投影。示例为 UTM 北半球 49 带，默认是 EPSG:3857。米制北向栅格可用 `source` 沿用源网格 |
| `--resolution 60 --resampling average` | 计算坡度前，对有效海拔按覆盖面积取平均。30 米源可先试 60 米，10 米源可试 30 米。换网格时默认使用双线性插值 |
| `--z-factor 3 --azimuth 315 --altitude 45` | 设置 DEM 的夸张倍数及光照角度。方位角从格网北顺时针量。已有模型默认读取其 Z 缩放和太阳角度 |
| `--shadow 156 --highlight 255 --gamma 0.8` | 设置灰度端点和中间调，提高阴影值可使暗坡更柔和 |
| `--long-edge 2400` | 设置各图片格式的地图长边像素数，另可用 `--png-long-edge`。网格模型有独立采样上限 |
| `--tile-grid 3 --workers 3` | 默认分成 3 × 3 块，最多三个并行任务。每块多读一圈像元计算连续坡度 |

程序先排除有效性掩膜标记的无效像元和声明的 NoData，再应用波段比例和偏移并换算为米。英尺数据可选 `--z-unit ft` 或 `us-ft`。粗网格对覆盖范围内的有效高程取平均，整格没有有效高程时保持缺测。比较参数时固定图幅、光照和图片尺寸。在新网格上按面积平均时，CLI 的 `elevation` 指向单波段米制高程 `display-dem.tif`。

## 配色与水体

`--palette natural` 用米白低地和绿色山坡，`atlas` 用橄榄绿和赭黄，`lavender` 用蓝灰和淡紫。可指定带引号的单色或从低到高的渐变，例如 `--palette '#D8DDE9,#AD8EBC,#F4EFDD'`。色带依据工作网格的未夸张高程，用 `--color-range 最低米数 最高米数` 可统一多幅图的端点。

实景色使用 `--texture /data/true-color.tif`，输入为已配准、可直接显示的 8 位 RGB/RGBA 影像。只在影像和地形都有效的地方上色。用 `--texture-credit` 设置影像署名。`--shade-strength` 范围是 0 到 1，色带默认 1，影像默认 0.5。高程数据的署名与来源分别用 `--credit`、`--source-url`。

RGB 的 NoData 三通道值、独立有效性掩膜和透明通道可以并存。如果这类影像还需要换网格，渲染器会在输出磁盘临时生成原始分辨率的 RGBA 影像，再做插值。已经对齐的影像按块直接读取。

加 `--water-plains` 可将永久水体染成浅蓝，成片平缓陆地染成暖白。自动水体数据为 ESA WorldCover 2021 v200 类别 80。离线制图或需要其他年代时，可用 `--water-mask /data/water.tif`。已配准的整数波段以 0 表示陆地、1 表示水体、255 或 NoData 表示未知，未知区域沿用底色。`--no-water-plains` 可覆盖已保存的开关。[WorldCover 数据](https://doi.org/10.5281/zenodo.7254221)

默认水色为 `#BFDEE4`，平原为 `#F6F3E9`，分别用 `--water-color` 和 `--plain-color` 调整。平原混色取决于局部坡度和周围八个方向的升降。默认在 3° 以下最浓，到 6° 时完全淡出。用 `--plain-slope` 调整上限，用 `--plain-radius` 调整周围距离，默认 250 米。

## 海拔色标

色标使用工作网格上未经垂直夸张的真实海拔，单位为米，按严格递增顺序填写。低于首标或高于末标时使用最近的端点色。`linear` 在相邻色标之间按 RGB 连续渐变。`bands` 在达到分界值时切换到新颜色。例如，相邻色标在 1550 米和 2050 米时，前一档包含 1550 米，达到 2050 米即进入下一档。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --color-stop 0 '#F2DEB7' --color-stop 450 '#ACC9AF' --color-stop 1800 '#568B87' --color-mode bands --title-font serif --label-font mono
```

在配置中写作 `"color_stops": [[0, "#F2DEB7"], [450, "#ACC9AF"], [1800, "#568B87"]]` 和 `"color_mode": "bands"`。命令行给出的色标会替换配置里的基础色带、范围或影像，自定义色标自身决定范围。若希望 `color-relief.tif` 的有效像元精确使用指定色值，使用 `--shade-strength 0 --no-water-plains`。缺测区保持透明。新建 Blender 模型会携带相同海拔色标的可编辑色带。读取已有模型时，这些选项用于北向图，相机使用场景里保存的材质。

## 底栏字体

| 参数 | 控制的文字 |
| --- | --- |
| `--font` | 标题、标签和数值的基础字体，各栏目可单独覆盖 |
| `--title-font` | 地名标题 |
| `--label-font` | 经纬度以及 Relief、Light、View 标签 |
| `--bold-font` | 参数数值与比例尺上的距离。可选粗体文件，或 sans、serif、mono 字族 |
| `--signature-font` | TopaForge 字标，默认使用 Allura 手写体 |

可以选择内置的 `sans`、`serif`、`mono`、`allura`，也可填写本地 TTF、OTF、TTC 路径（TTC 使用集合中的第一款字体）。配置里的字体路径以配置文件所在目录为基准。例如，`"title_font": "fonts/Map Title.otf"` 和 `"signature_font": "allura"` 可随项目一起移动。字体用于北向图和视角图的 PNG、SVG、PDF 标注版。清单的 `fonts` 记录每个栏目的实际字体文件名及 SHA-256。

## 成果与 QGIS

使用 `--view 225 35` 或在 QGIS 中同时填写两个相机角度，可额外导出视角图。北向地图仍使用原有地理范围和比例尺。QGIS 返回 `VIEW_PNG` 和 `VIEW_PREVIEW_PNG`，选 SVG、PDF 时返回对应格式的键。[视角参数](blender.zh-CN.md#选择观察角度)

在 QGIS 处理工具的「海拔色标」中，每行填写一组 `米数 #RRGGBB`，再选择渐变或分带。字体栏可直接使用与命令行相同的路径或内置字体名，留空则沿用配置。

默认 PNG。用 `--formats png svg pdf` 导出全部格式，也可只选一种。每种均有纯图 `terrain` 和英文标注图 `preview`。SVG 和 PDF 内嵌地形像素，底栏和比例尺保留为矢量。`--title-en` 设置简短英文地名或拉丁转写，`--title` 设置中文报告地名，`--font` 可指定 TTF、OTF 或 TTC。底栏将图心经纬度放在地名正下方，倍数和光照分别用粗体显示，右边独立放比例尺，分割线外显示 **TopaForge** 签名，默认使用 Allura 手写体。SVG 比例尺组名为 `map-scale`，清单中的 `images.scale_box` 记录其边界，坐标以标注图左上角为原点、以像素为单位。没有可用的拉丁文字地名时，默认标题为 `Terrain Relief`。

在 QGIS 中打开 `white-model.tif` 和同目录的样式，RGB 波段存放亮度。启用彩色时，`color-relief.tif` 提供彩色地图像素。按启用的选项，CLI 返回 `color`、`water_mask`、`cast_shadow`、`model` 或 `elevation` 的相对文件名。`report.md` 和 `report.zh-CN.md` 使用同一组数值。清单记录范围、有效像元、版面几何和文件校验值。

从用户项目运行 `qgis-script`（见下方命令）。在 QGIS 处理设置的 Scripts 文件夹中加入返回的 `topoforge/qgis/` 适配器目录。默认使用已保存工程的父目录，未保存工程时用 PROJECT_DIR 指定用户项目。OUT 留空会写入该项目的 `topoforge/outputs/`。QGIS 调用同一套 Node/uv 启动器。可用 `TOPOFORGE_SKILL_DIR`、`TOPOFORGE_NODE` 和 `TOPOFORGE_UV` 指定自定义安装位置。[适配器源码](../integrations/qgis/dem_white_model.py)

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" qgis-script
```

投影、单位和掩膜处理参考 GeoMaster 工作流。[Scientific Agent Skills](https://doi.org/10.48550/arXiv.2609.00065)
