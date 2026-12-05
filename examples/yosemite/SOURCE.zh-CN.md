# 优胜美地谷多分辨率 DEM

[English](SOURCE.md) · 简体中文

三份栅格覆盖美国加州优胜美地谷东段与半穹顶附近，图心经纬度约为 37.752° N、119.565° W。2026-11-30 从下列公开 GeoTIFF 按整像元裁切，保留各产品的原始高程值、坐标系、采样间距和像元注册方式。高程单位均为米。[本地文件 SHA-256](SHA256SUMS)

| 文件 | 源网格 / 坐标系 | 裁切窗口（起始列、起始行、宽、高，从 0 起算） | 源瓦片 |
| --- | --- | --- | --- |
| [yosemite-10m.tif](yosemite-10m.tif) | USGS 3DEP 1/3 角秒，NAD83（EPSG:4269） | 4160, 2360, 1080, 648 | [USGS_13_n38w120_20250514](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/historical/n38w120/USGS_13_n38w120_20250514.tif) |
| [yosemite-30m.tif](yosemite-30m.tif) | Copernicus GLO-30，1 角秒，WGS 84（EPSG:4326） | 1385, 785, 360, 216 | [Copernicus_DSM_COG_10_N37_00_W120_00_DEM](https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_10_N37_00_W120_00_DEM/Copernicus_DSM_COG_10_N37_00_W120_00_DEM.tif) |
| [yosemite-90m.tif](yosemite-90m.tif) | Copernicus GLO-90，3 角秒，WGS 84（EPSG:4326） | 462, 262, 120, 72 | [Copernicus_DSM_COG_30_N37_00_W120_00_DEM](https://copernicus-dem-90m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_30_N37_00_W120_00_DEM/Copernicus_DSM_COG_30_N37_00_W120_00_DEM.tif) |

两份 Copernicus 文件的西、南、东、北界约为 −119.615417°、37.722083°、−119.515417°、37.782083°。USGS 窗口在自己的经纬网格上向东、向南各偏约 0.000046°。10、30、90 米指产品标称的水平采样尺度。USGS 产品描述裸地，Copernicus 产品描述地表。[USGS 产品说明](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [Copernicus 产品说明](https://copernicus-dem-30m.s3.amazonaws.com/readme.html)

## 默塞德河水体设色

![10 米地形图上用浅蓝色标出的默塞德河部分河段](../../docs/images/yosemite-water.png)

蓝色表示 ESA WorldCover 2021 v200 识别的永久水体。细窄河段在图上呈断续分布。本地掩膜从 `N36W120` 瓦片的 WGS 84 原生网格裁取，起始列、行是 4615、14615，大小为 1201 列 × 721 行。类别 80 记为 `1`，其他有效类别记为 `0`，未知值为 `255`。[离线掩膜](yosemite-water-2021.tif) · [源瓦片](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36W120_Map.tif) · [WorldCover 数据与许可](https://doi.org/10.5281/zenodo.7254221)

![同一段默塞德河在 10、30、90 米网格上的水体设色](../../docs/images/yosemite-water-grids.png)

三幅图截取相同的 2.88 × 1.92 公里河段。在 EPSG:32611 下，左下角为 (270900, 4179200)，右上角为 (273780, 4181120)，单位为米。各图使用对应的 DEM，同一份 2021 年水体掩膜按最近邻采样到各自网格。到了 90 米，能采到窄河道的像元明显减少。在仓库根目录运行以下命令可离线生成三幅完整地图。[渲染配置](water.json)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-30m.tif --config examples/yosemite/water.json --resolution 30
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-90m.tif --config examples/yosemite/water.json --resolution 90
```

## 同一份高精度数据的降采样对照

对照图只使用 USGS 3DEP 的 `yosemite-10m.tif`。先在 EPSG:32611 投影下分别对 10、30、90 米网格做面积平均，再以 2 倍夸张和 315°/45° 光照渲染。每幅图的左下角均为投影坐标 (273813.16, 4179273.86)，右上角为 (277593.16, 4181973.86)，单位为米。在下面命令中更改 `--resolution` 即可从同一高程源生成其他档位。[同源三档对照](display-comparison.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --target-crs EPSG:32611 --resolution 30 --resampling average --z-factor 2 --long-edge 1600 --title-en "Yosemite Valley"
```

## 视角对比

两台相机的俯角均为 35°，光照固定在 315°/45°，地形采用 2 倍夸张和 2021 年水体掩膜。左图从西南看，右图从东北看。图库按相同画框和缩放比例展示两张纯图。[视角对比图](../../docs/images/yosemite-views.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json --out outputs/yosemite-views --view 225 35 --blender
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json --out outputs/yosemite-views --view 45 35
```

## 自定义海拔样式

配置用 1200、1550、1950、2200、2400 米五个色标为 USGS 10 米地形设色。图库对比两张英文标注 PNG，均使用西北光照和 2 倍垂直夸张，字体选择内置衬线、等宽字族与 Allura 签名。可以直接在配置中修改海拔、HEX 色值或字体，再运行下面任一命令。[配置](elevation-style.json) · [对比图](../../docs/images/yosemite-elevation-styles.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/elevation-style.json --color-mode linear --out outputs/yosemite-styles
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/elevation-style.json --color-mode bands --out outputs/yosemite-styles
```

## 数据许可

10 米数据来自美国地质调查局 3D Elevation Program（3DEP），属于公有领域。[USGS 数据目录](https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3)

裁切并重新分类的水体掩膜采用 CC BY 4.0。© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium。[许可](https://creativecommons.org/licenses/by/4.0/)

30 米与 90 米裁切和衍生成果使用 Copernicus DEM 数据许可。以下是两种产品各自的署名。[许可及署名原文](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

依法或依授权负责 Copernicus 计划的组织对 Copernicus WorldDEM-30 或 Copernicus WorldDEM-90 的任何使用均不承担责任。
