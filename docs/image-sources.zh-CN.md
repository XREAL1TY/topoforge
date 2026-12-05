# 预览图来源

[English](image-sources.md) · 简体中文

两个离线样例都随附数值 DEM、本地水体掩膜、渲染配置和数据许可。[罗马时期的拉文纳](../examples/ravenna-roman/SOURCE.zh-CN.md) · [优胜美地谷](../examples/yosemite/SOURCE.zh-CN.md)

| 预览 | 输入 |
| --- | --- |
| [优胜美地海拔配色与字体](images/yosemite-elevation-styles.png) | USGS 3DEP 10 米裸地高程与五个固定色标，分别生成渐变和海拔分带，光照与字体相同。[数据与配置](../examples/yosemite/SOURCE.zh-CN.md#自定义海拔样式) |
| [优胜美地视角对比](images/yosemite-views.png) | 随附的 USGS 3DEP 10 米 DEM 与 ESA WorldCover 2021 水体。Blender 相机分别在 225° 和 45° 方位，均以 35° 俯角拍摄，光照和 2 倍垂直夸张相同。[参数与数据来源](../examples/yosemite/SOURCE.zh-CN.md#视角对比) |
| [罗马拉文纳视角对比](images/ravenna-roman-views.png) | Michele Abballe 重建的约公元 100 年地形与水系，50 米网格、3 倍夸张。两张相机渲染共用材质和取景比例。[参数、来源与 CC BY 4.0 署名](../examples/ravenna-roman/SOURCE.zh-CN.md#视角对比) |
| [罗马时期的河流与潟湖](images/ravenna-roman-water.png) | Michele Abballe 重建的约公元 100 年地表，平均到 50 米网格，叠加其罗马时期河道线和潟湖面。加工后的 GeoTIFF 与地图采用 CC BY 4.0。[数据来源与处理](../examples/ravenna-roman/SOURCE.zh-CN.md) |
| [优胜美地水体](images/yosemite-water.png) · [同一河段三档网格](images/yosemite-water-grids.png) | 10 米图使用 USGS 3DEP 地形，对照图另外使用 Copernicus GLO-30 和 GLO-90。水体都取自 ESA WorldCover 2021 瓦片 `N36W120` 的类别 80。[输入与地图范围](../examples/yosemite/SOURCE.zh-CN.md) |
| [壶口晕渲](images/hukou.png) | Copernicus GLO-30 地表高程，3 倍夸张 |
| [壶口配色](images/colors.png) | 同一模型使用高程色带，或使用 Sentinel-2A 于 2024 年 10 月 14 日拍摄的真彩色影像，瓦片为 49SDA 和 49SDV |
| [壶口黄河水体](images/hukou-water.png) | 取 GLO-30 瓦片 `N36_00_E110_00`，从第 1008 列、第 2610 行开始裁切 1296 × 864 个原生像元。30 米 UTM 49N 展示图使用 2 倍夸张和 WorldCover 2021 永久水体。[Copernicus DEM](https://registry.opendata.aws/copernicus-dem/) |
| [大别山东部与长江](images/dabie.png) | GLO-30 高程平均到 90 米网格，叠加 ESA WorldCover 2021 永久水体 |
| [萨尔茨卡默古特水体和平原](images/water-plains.png) | BEV 5 米地面高程，范围 64 × 64 公里，水体采用 ESA WorldCover 2021 |

GLO-30 衍生图署名为 produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. 优胜美地 90 米对照图的 PNG 元数据和样例说明另附 GLO-90 署名。[优胜美地数据许可](../examples/yosemite/SOURCE.zh-CN.md#数据许可) · [Copernicus 条款](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

实景色面板含经处理的 Copernicus Sentinel 2024 年数据，COG 影像由 Element 84 提供。现代水体署名为 © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium。奥地利高程来自 BEV 的 2022 年版。BEV 高程和 WorldCover 分类采用 CC BY 4.0。[Sentinel-2 影像](https://registry.opendata.aws/sentinel-2-l2a-cogs/) · [WorldCover](https://doi.org/10.5281/zenodo.7254221) · [BEV](https://doi.org/10.48677/2f9fe78a-eefb-43c2-8688-b5acfa0d132f)
