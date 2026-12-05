# Blender 地形与山体投影

[English](blender.md) · 简体中文 · [TopoForge](../SKILL.zh-CN.md)

## 创建可编辑模型

从用户项目目录调用已安装的启动器。以下两种操作都需要本机 Blender。安装位置特殊时，可用 `--blender-exe` 或 `TOPOFORGE_BLENDER` 指定程序。普通 DEM 地图可以独立运行。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --out "outputs/models" --blender --mesh-long-edge 512
```

交付结果目录里 `model` 指向的文件。使用上面的自定义输出时，模型位于 `topoforge/outputs/models/<版本>/`。`Terrain` 在像元中心取样，默认长轴最多 512 个点。只要面覆盖的工作网格中有缺测像元就会留空，包括落在采样点之间的孔。小块有效地形无法连成完整四边形时，可提高 `--mesh-long-edge` 或裁切区域。模型 X/Y 以 `origin_m` 为原点，单位为米，Z 是相对起算高程。顶点属性 `elevation_m` 存储未夸张的采样海拔，物体的 Z 缩放承担夸张。以同一配置重跑会保留已编辑的模型版本。

新模型的斜视场景和 **TopoForge Map** 共用地形、材质和太阳。切换到后者，按 **F12** 即可渲染 Blender 中当前材质的俯视图。高程色带可在颜色渐变节点中编辑，影像贴图已打包，启用水体设色时会有 **Plains** 和 **Water** 混色节点。需要当地实际水平尺度时，选择合适的米制投影。

## 从已保存的场景导出带坐标的地图

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" from-blend "topoforge/outputs/models/previous-edition/terrain.blend" --out "outputs/maps" --palette natural --title-en "Hukou Gorge"
```

先保存地形编辑。输入为带 `origin_m` 和 `crs_wkt` 的独立 TopoForge 地形网格。物体改名后用 `--object` 指定。新模型内含网格，旧场景可用同目录的 `white-model.tif`，或通过 `--grid` 指定模型原投影下的北向 GeoTIFF。显式提供的网格可设置输出画框。

程序在每个像元中心垂直向下取修改器生效后的表面，再检验朝太阳的方向是否有山体阻挡。默认继承太阳的实际方向和地形的 Z 缩放，可用 `--azimuth`、`--altitude`、`--z-factor` 覆盖。命令行或配置决定成图配色。随地图交付独立的 `cast-shadow.tif`，0 表示无遮挡，1 表示山体遮挡，255 表示没有地形面。清单记录模型和数据来源。[配色、水体与地图成果](map-settings.zh-CN.md)

## 选择观察角度

`--view AZIMUTH ELEVATION` 将正交相机对准地形中心。第一个角度是相机所在的方位，从网格北顺时针量 0–360°。第二个角度从水平面量起，范围为 0–90°。`225 35` 表示从西南侧俯看 35°，`45 35` 表示从东北侧以相同俯角观察。正上方俯视（90°）时图像北朝上，记录的方位角为 0°。Blender 会按夸张后的地形范围取景并留出边距。从完全平坦地形的正侧面观察时，表面可能不可见。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --view 225 35 --blender
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" from-blend "topoforge/outputs/previous-edition/terrain.blend" --view 45 35 --formats png svg pdf
```

两个命令都会按选定格式额外输出纯图 `view` 和英文标注图 `view-preview`。量距与空间叠加使用带比例尺的北向地图。视角图底栏分行显示 `Relief`、`Light` 和 `View`。从 DEM 出图时，`--view` 调用本地 Blender，加 `--blender` 可保存已摆好相机的模型。从已保存的场景出图时，相机呈现编辑后的网格和场景材质。地图配色选项用于北向栅格。太阳方向和地形 Z 缩放默认沿用场景，也可单独指定。

JSON 配置用 `"view": [225, 35]` 保存视角，命令行的 `--view` 可以覆盖它。命令返回的 `view_exports` 给出文件名。清单里的 `view` 记录相机角度、目标位置、取景范围和成果文件。换角度时可复用已有高程、光照和模型投影缓存。
