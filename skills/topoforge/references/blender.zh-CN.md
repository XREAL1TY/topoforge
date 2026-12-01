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
