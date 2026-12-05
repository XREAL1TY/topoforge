# 拉文纳腹地，约公元 100 年

[English](SOURCE.md) · 简体中文

这个离线样例覆盖意大利拉文纳内陆 36 × 27 公里的平原。浅蓝色勾出罗马时期重建的河道和东北侧的潟湖。河线宽一个像元，只表示河道走向。地面高程与水系均取自 Michele Abballe 的地质考古重建。[研究与方法](https://doi.org/10.5334/joad.148)

![罗马时期的河流穿过拉文纳平原，东北侧为重建的潟湖](../../docs/images/ravenna-roman-water.png)

从仓库根目录运行下面的命令。配置会读取同目录的水体掩膜，安装共享环境后即可离线复现。

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json
```

## 视角对比

两台相机的方位相差 180°，俯角均为 35°。同一份罗马时期河道和潟湖掩膜贴在 3 倍夸张的地形上，太阳固定在 315°/45°。图库中两幅图使用同一画框和缩放比例。[视角对比图](../../docs/images/ravenna-roman-views.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json --out outputs/ravenna-roman-views --view 225 35 --blender
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json --out outputs/ravenna-roman-views --view 45 35
```

## 数据与范围

| 文件 | 制作方法 |
| --- | --- |
| [罗马时期 DEM](ravenna-roman-50m.tif) | 裁切 `Ravenna_hinterland_PalaeoDEM_Roman.tif`，将原始约 10 米网格的有效高程按面积平均到 50 米网格。高程单位为米，保留负值。[原始 DEM](https://doi.org/10.5281/zenodo.14534157) |
| [罗马时期水体掩膜](ravenna-roman-water.tif) | 从两份 GeoPackage 中选取 `Cronologia = 'Roman period'`。将当时仍在行水的河道线（`historical_rivers` 的 `Tipologia = 0`）与潟湖面（`historicalwetlands` 的 `Tipologia = 5`）栅格化到 DEM 网格。[河道重建](https://doi.org/10.5281/zenodo.8043244) · [湿地重建](https://doi.org/10.5281/zenodo.8043222) |

两份文件均为 ETRS89 / UTM 32N（EPSG:25832），720 列、540 行。西、南、东、北四界的投影坐标依次为 718000、4900000、754000、4927000 米。面要素按像元中心归类，重叠处优先保留河道中心线。[渲染配置](water.json) · [文件校验值](SHA256SUMS)

掩膜用 `1` 表示重建的河道与潟湖，`0` 表示其余背景。沼泽（`Tipologia = 4`）中没有河道或潟湖记录的位置记为未知值 `255`。地面高程由考古观测点插值得到。水系按历史时期重建，图中的河道位置为近似值。

Michele Abballe 以 CC BY 4.0 发布三份源数据。TopoForge 裁切并平均了高程，筛选并栅格化了该时期的水系，生成了这张设色图。[许可](https://creativecommons.org/licenses/by/4.0/)
