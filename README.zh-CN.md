# TopoForge

[English](README.md) · 简体中文

TopoForge 是一个 Agent Skill，可将本地 DEM 或保存的 Blender 地形转为带坐标的地图。默认生成纯图和带英文标注的 PNG，也支持 SVG、PDF、可编辑的 Blender 网格，以及独立的水体或阴影图层。

[安装](#用-vercel-skills-安装) · [在用户项目中运行](#在用户项目中运行) · [水体设色样例](#水体设色样例) · [自定义视角](#自定义视角) · [制图参数](skills/topoforge/references/map-settings.zh-CN.md) · [Blender](skills/topoforge/references/blender.zh-CN.md) · [DEM 下载资源](#dem-下载资源)

![带英文底栏的黄河壶口地形白模](docs/images/hukou.png)

## 用 Vercel Skills 安装

在任意目录运行以下命令，即可为 Codex 安装 TopoForge。

```bash
npx skills add XREAL1TY/topoforge --global --agent codex --skill topoforge
```

CLI 会记录 GitHub 来源，并将技能安装到 `~/.agents/skills/topoforge/`。以后运行下面的命令，即可从仓库默认分支单独更新 TopoForge。

```bash
npx skills update topoforge --global
```

示例、图库和开发工具保存在仓库中。如果 CLI 将旧的全局安装列为 `Local path`，可用 `npx skills remove topoforge --global` 卸载该副本，再运行上面的 GitHub 安装命令。[Vercel Skills 命令](https://github.com/vercel-labs/skills/blob/main/docs/commands.md) · [各 Agent 的安装位置](https://github.com/vercel-labs/skills/blob/main/docs/agents.md)

## 在用户项目中运行

从项目根目录启动 Agent。可以把 DEM 放入 `topoforge/data/`，也可以直接读取已有输入文件。然后向 Agent 描述所需地图。

> 用 `$topoforge` 把 `topoforge/data/dem.tif` 做成西北光照的地形白模，导出两版 PNG 和 QGIS 栅格。

同一份锁文件只需准备一次环境，也可以让首次渲染自动准备。`setup` 可从任意目录运行，制图时的工作目录是用户项目。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" setup
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --title-en "Yosemite Valley"
```

Windows PowerShell 可用 `node "$env:USERPROFILE/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif"`。最终 JSON 的 `directory` 给出成果版本的绝对路径，各交付件使用相对文件名。

```text
~/.agents/skills/topoforge/
├── pyproject.toml、uv.lock        技能依赖声明与锁文件
└── .runtime/                     同一用户的所有项目共享
    ├── venvs/py312-<锁标识>/       锁定的 Python 虚拟环境
    ├── python/                   按需下载的 Python
    └── uv-cache/                 下载的依赖包和 wheel

用户项目/
└── topoforge/
    ├── outputs/<版本>/            地图、模型、配置、双语报告和清单
    ├── data/                     可选的 DEM 和影像
    ├── cache/                    渲染分块、射线、校验记录和工具缓存
    ├── tmp/                      项目临时工作文件
    └── qgis/                     按需生成的项目适配器
```

相对**输入**从项目根目录解析，相对**输出**从 `topoforge/` 解析。`--out figures` 和 `--out topoforge/figures` 都指向 `用户项目/topoforge/figures/`，绝对输出路径也须在这个工作树内。缓存、临时文件和 QGIS 适配器各有专用目录。水体瓦片等与区域有关的数据归各自项目。

复现时可继续使用已有版本的配置。配置中引用项目内输入时，路径相对于该成果版本。旧布局中的配置也可以按原路径读取。将下方的 `previous-edition` 替换为首次返回的版本目录。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --config "topoforge/outputs/previous-edition/config.json"
```

### 依赖

| 工具 | 安装或使用方式 |
| --- | --- |
| Node.js 和 npx | 用于 Vercel 安装器和项目启动器 |
| uv | 以锁定模式读取已安装技能的 `pyproject.toml` 和 `uv.lock`，由启动器将依赖状态定向到 `~/.agents/skills/topoforge/.runtime/` |
| Python 和制图库 | uv 可按需下载 Python 3.12，安装 NumPy、Rasterio、PyProj、Pillow、Matplotlib、fontTools 和 filelock。相同技能锁文件的所有项目复用同一份环境，准备好后可离线制图 |
| Blender | `--view`、`--blender` 和 `from-blend` 使用本机可执行程序，特殊位置可用 `--blender-exe` 或 `TOPOFORGE_BLENDER` 指定 |
| QGIS | 可选桌面应用，用于查看地图或运行项目适配器 |

制图时，技能代码和资源只读，共享依赖目录可写。锁文件变化时会选择独立环境，依赖下载缓存可继续复用。如果 Vercel 更新时替换了整个技能目录，下一次 `setup` 或渲染会重新准备一次共享环境。各项目的地图和渲染缓存位于自己的目录中。[安装 uv](https://docs.astral.sh/uv/getting-started/installation/) · [uv 项目环境](https://docs.astral.sh/uv/concepts/projects/config/#project-environment-path)

## 制图参数与成果

| 需求 | 参数或成果 |
| --- | --- |
| 灰度白模 | 默认 3 倍夸张和西北光。用 `--z-factor`、`--azimuth`、`--altitude`、`--shadow`、`--highlight`、`--gamma` 调整 |
| 平滑展示 | 用 `--resolution 30 --resampling average` 等较粗的米制网格先对高程取平均，`display-dem.tif` 保存平均后的米制海拔 |
| 自然色、橄榄赭黄、紫灰或自选色 | `--palette natural`、`atlas`、`lavender`，也可用带引号的单色或逗号分隔的渐变。`--color-range` 固定海拔范围 |
| 按海拔指定颜色 | 重复 `--color-stop 米数 '#RRGGBB'`，用 `--color-mode linear` 连续渐变或 `bands` 分带。海拔采用夸张前的米数 |
| 自定义底栏字体 | 用 `--title-font`、`--label-font`、`--bold-font`、`--signature-font` 选择内置字族或本地字体文件，签名默认使用 Allura |
| 实景色 | `--texture topoforge/data/true-color.tif` 对齐配准好的 8 位 RGB/RGBA 影像，`--shade-strength` 调整起伏明暗 |
| 浅蓝水体和柔白平原 | `--palette natural --water-plains`。首次获取对应区域 ESA WorldCover 2021 永久水体。离线或历史制图可传 `--water-mask topoforge/data/water.tif`，0 为陆地、1 为水体、255 或 NoData 为未知 |
| 格式和标注 | `--formats png svg pdf`。每种所选格式都有纯图 `terrain` 与英文标注版 `preview`。底栏保留手写 TopaForge 字标、分割线和比例尺 |
| QGIS 与 Blender | QGIS 可打开 `white-model.tif` 或 `color-relief.tif`。用 `--blender` 导出可编辑的 `terrain.blend`，用 `from-blend` 获得北向地图和独立的 `cast-shadow.tif` |

![壶口地形的四种配色](docs/images/colors.png)

## 自定义海拔配色与字体

两幅优胜美地地图使用同样的五个海拔色标、地形和光照。左图在色标之间渐变，右图每达到一个分界海拔就换色。地名用衬线字体，坐标与数值用等宽字体，签名使用 Allura。[可编辑配置](examples/yosemite/elevation-style.json) · [复现对比图](examples/yosemite/SOURCE.zh-CN.md#自定义海拔样式)

![优胜美地连续渐变与海拔分带对比，下方标有五个海拔色标](docs/images/yosemite-elevation-styles.png)

## 水体设色样例

| [罗马时期的拉文纳，约公元 100 年](examples/ravenna-roman/SOURCE.zh-CN.md) | [现代优胜美地谷](examples/yosemite/SOURCE.zh-CN.md) |
| --- | --- |
| ![罗马时期重建的河道与潟湖分布在拉文纳平原上](docs/images/ravenna-roman-water.png) | ![默塞德河的部分河段在谷底呈浅蓝色](docs/images/yosemite-water.png) |
| 50 米考古重建地形上，蓝色勾勒出罗马时期的河道和潟湖。 | USGS 10 米地形上，蓝色表示 ESA WorldCover 在 2021 年识别的永久水体。[对比 10、30、90 米效果](docs/images/yosemite-water-grids.png) |

两组样例都随附本地水体掩膜。准备好共享环境后，在仓库根目录任选一条命令即可离线出图。

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json
```

<details>
<summary>查看中国和奥地利的水体设色图</summary>

| [黄河壶口](docs/images/hukou-water.png) | [大别山东部与长江平原](docs/images/dabie.png) | [萨尔茨卡默古特湖区](docs/images/water-plains.png) |
| --- | --- | --- |
| <img src="docs/images/hukou-water.png" height="160" alt="黄河河道以浅蓝色穿过壶口峡谷"> | <img src="docs/images/dabie.png" height="160" alt="长江平原上的河流与湖泊"> | <img src="docs/images/water-plains.png" height="160" alt="阿尔卑斯山麓湖区水体设色前后对照"> |

</details>

## 自定义视角

加 `--view 225 35` 可从西南侧俯看 35°，改为 `--view 45 35` 可从东北侧观察。DEM 和已保存的 TopoForge 模型都能通过本机 Blender 出图。新增的 `view.png` 和 `view-preview.png` 分别是视角纯图和英文标注图。从 DEM 出图时加 `--blender` 可同时保存已摆好相机的模型。[视角参数与输出格式](skills/topoforge/references/blender.zh-CN.md#选择观察角度)

**优胜美地谷。** 两图共用 10 米地形、2 倍夸张和 315°/45° 的光照。相机换到山谷对面后，谷壁遮住的谷底区域随之改变。[输入数据与复现命令](examples/yosemite/SOURCE.zh-CN.md#视角对比)

![优胜美地谷在西南与东北两个方向的正交斜视对比](docs/images/yosemite-views.png)

**拉文纳，约公元 100 年。** 从西南看，罗马时期的潟湖在远端。换到东北侧，潟湖转到近处。两图使用同一份重建水系、50 米高程网格和 3 倍夸张。[输入数据与复现命令](examples/ravenna-roman/SOURCE.zh-CN.md#视角对比)

![从拉文纳平原的两侧观察罗马时期的河道和潟湖](docs/images/ravenna-roman-views.png)

## 渲染原理

Agent 根据需求选择参数。程序读取真实高程，应用掩膜、比例、偏移与高程单位，再投影到米制网格。相邻高程和地面距离决定坡向与坡度，太阳方向决定亮度。分块计算时每块边缘多读一圈像元，随后拼接为带坐标的栅格。水体使用独立的水体分类，平原按未夸张的局部坡度和周围起伏混色。

Blender 导出从工作网格采样高程并连成可编辑的四边形。对已保存的 TopoForge 模型重新出图时，先从像元正上方寻找表面，再朝太阳检测山脊遮挡。在新模型里切换到 **TopoForge Map** 场景，按 **F12** 即可从正上方渲染材质。[Blender 工作流](skills/topoforge/references/blender.zh-CN.md)

QGIS 处理工具箱可从项目加载适配器。在用户项目中运行以下命令，把返回的适配器**所在目录**加入 QGIS Processing 的 Scripts 文件夹。适配器位于 `topoforge/qgis/`。已保存工程使用其所在目录作为项目根目录，未保存工程可在对话框选择 PROJECT_DIR。输出和缓存沿用 Agent 路径规则。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" qgis-script
```

## 开发仓库目录

| 位置 | 用途 |
| --- | --- |
| `skills/topoforge/` | 唯一安装包。`scripts/` 存放启动入口，`src/topoforge/` 存放引擎，`integrations/` 存放 Blender 和 QGIS 适配器，另含只读资源、指南和 uv 依赖声明 |
| `examples/yosemite/` | 标称 10、30、90 米的三份现代 DEM、2021 年水体掩膜、渲染配置和校验值 |
| `examples/ravenna-roman/` | 约公元 100 年的地形重建、水体掩膜、渲染配置和校验值 |
| `docs/images/` | 轻量预览图，署名见资料说明 |
| `tools/`、`tests/` | 开发检查、可选大数据准备脚本和回归测试 |

在开发仓库根目录可用同一启动器跑小样例，也可运行开发检查。可选的 BEV 5 米数据脚本在 `tools/datasets/`，使用 `setup` 返回的共享环境中的 Python 运行，会将经过校验的 64 公里裁片写入调用项目的 `topoforge/data/`。

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --target-crs EPSG:32611 --resolution 30 --resampling average --title-en "Yosemite Valley"
python3 -B tools/check.py
```

[预览图署名](docs/image-sources.zh-CN.md) · [项目维护说明](AGENTS.zh-CN.md)

## DEM 下载资源

选数据时先确定**地点和年代**。关注裸地起伏，可以选数字地形模型（DTM）。数字表面模型（DSM）可能包含树冠和建筑物。表中的网格间距指水平方向相邻采样点的距离，高程误差要看产品的精度评估。获取方式核对日期为 2026-11-30。

### 现代地形与海底地形

| 产品 | 覆盖与细节 | 下载或订购 |
| --- | --- | --- |
| Copernicus DEM GLO-30 / GLO-90 | 全球陆地 DSM，标称 30 米或 90 米，主要依据 2011 至 2015 年的观测。壶口样例使用 GLO-30。 | **免费。** AWS 公开瓦片为 GeoTIFF，可匿名下载。[瓦片下载指南](https://copernicus-dem-30m.s3.amazonaws.com/readme.html) · [壶口所在的 30 米原始瓦片](https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E110_00_DEM/Copernicus_DSM_COG_10_N36_00_E110_00_DEM.tif) |
| NASA SRTMGL1 v3 | 2000 年 2 月的雷达高程观测，覆盖约南纬 56° 至北纬 60°，间距为 1 角秒（约 30 米）。 | **免费，需要 Earthdata 账号。** 选取瓦片，下载并解压 HGT 高程文件，再导出为 GeoTIFF。[Earthdata 瓦片检索](https://search.earthdata.nasa.gov/search/granules?p=C2763266360-LPCLOUD) |
| JAXA AW3D30 | 全球陆地光学立体测量 DSM，约 30 米，主要影像采于 2006 至 2011 年。选择 DSM 高程栅格。 | **免费。** 从 JAXA 下载需要注册，OpenTopography 也提供 v3.2 的批量下载入口。[JAXA 产品与条款](https://eolp.jaxa.jp/research/ALOS_Global_DSM_dataset.html) · [OpenTopography 下载](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.112016.4326.2) |
| USGS 3DEP | 美国及其领地的裸地高程。1/3 角秒产品约为 10 米，部分地区另有 1 米产品。 | **免费，公有领域。** 框选区域，选择 **Elevation Products (3DEP)**，下载 DEM GeoTIFF。[美国国家地图下载器](https://apps.nationalmap.gov/downloader/) |
| GEBCO | 现代全球陆地与海底高程，网格间距 15 角秒，适合需要同时显示海岸两侧地形的地图。 | **免费。** 选定区域后，选 **Data GeoTIFF** 下载数值高程。[按范围下载](https://download.gebco.net/) · [全球网格与使用条款](https://www.gebco.net/data-products/gridded-bathymetry-data) |
| Airbus 3D World DSM 5 / DTM 5（WorldDEM Neo） | 5 米地表或裸地模型。需要可见地表选 DSM，需要裸地选 DTM。 | **收费，按区域订购。** 分销平台列有两类产品的样例和订购入口。[Airbus 订购指南](https://space-solutions.airbus.com/resources/news/various/elevation-portal/) · [样例与订购](https://docs.up42.com/data/worlddem-neo) |
| Vantor Vivid Terrain | 高分辨率 DSM 和 DTM，有覆盖的地区可选 0.5 米产品，适合局部场地制图。 | **收费，按区域订购。** 选择高程产品后以 GeoTIFF 交付。[DSM 样例下载](https://console.up42.com/sample-data?sample=vivid-terrain-dsm) · [产品选项与订购](https://docs.up42.com/data/vivid-terrain) |

### 历史时期与地质时期的地形重建

画古城时，优先选有当地考古年代依据的地表重建。画冰期海岸线或远古大陆时，要选模型中与目标年代相符的时间切片。如果历史地图采用今天的高程作为背景，可在图注写明“现代地形底图”。

| 产品 | 年代与覆盖 | 下载或获取 |
| --- | --- | --- |
| 拉文纳腹地古地形（Michele Abballe） | 意大利拉文纳地区的考古地表重建。约公元前 1000 年、公元 100 年、1200 年、1400 年各有一份高程栅格。 | **免费，CC BY 4.0。** 重建公元 100 年前后的地表时，选罗马时期的高程 TIFF。[罗马时期 GeoTIFF，约 348 MB](https://zenodo.org/records/14534157/files/Ravenna_hinterland_PalaeoDEM_Roman.tif?download=1) · [全部时期与不确定性文件](https://zenodo.org/records/14534157) |
| PaleoMIST 1.0（Evan Gowan） | 过去 8 万年的全球古地形，每 2,500 年一个时间切片，提供 1° 和 0.25° 的 NetCDF 网格。 | **免费，CC BY 4.0。** 选择古地形变量和目标年代。压缩包里另有冰厚、海平面变化等变量。[PANGAEA 数据记录](https://doi.pangaea.de/10.1594/PANGAEA.905800) · [数据 ZIP，约 3.7 GB](https://hs.pangaea.de/Maps/Global_Ice_Sheets/Gowan_ice_reconstruction.zip) |
| PALEOMAP PaleoDEMs（Scotese 与 Wright） | 重建过去 5.4 亿年的全球陆地高程与海洋深度，通常每 500 万年一幅。1° 网格适合大陆尺度制图。 | **免费，CC BY 4.0。** NetCDF 压缩包按年代提供数值高程。[1° 数据 ZIP，约 9 MB](https://www.earthbyte.org/webdav/ftp/Data_Collections/Scotese_Wright_2018_PaleoDEM/Scotese_Wright_2018_Maps_1-88_1degX1deg_PaleoDEMS_nc.zip) · [数据说明、引用与 0.1° 版本](https://zenodo.org/records/5460860) |
| Getech Globe | 商业古地理资料，覆盖过去 4 亿年，包含定量古陆地高程与古水深。 | **付费订阅。** 询价时说明所需地质时期和区域，确认数值网格、采样间距及许可允许的导出格式。已有订阅可登录。[产品与授权咨询](https://getech.com/getech-products/globe/) · [订阅用户登录](https://experience.arcgis.com/experience/86e7d55d49bc49e1b883aafc63b5088a) |

**下载后如何使用。** TopoForge 读取带已知坐标系的本地 GeoTIFF。对于 HGT 或 NetCDF，在 QGIS 打开数值高程图层，有时间维度时先选目标年代，再用“原始数据（Raw data）”模式导出 GeoTIFF。保留源坐标系、NoData、高程单位，以及低于海平面的有效负高程。渲染前可用 `inspect` 核对导出的网格。

例如，1° PALEOMAP 包中的 `Map23_PALEOMAP_1deg_Early_Cretaceous_100Ma.nc` 以 `z` 保存高程，给出了以度为单位的经纬度，但未声明完整坐标系。给导出文件指定源坐标系前，应先确认模型的坐标约定。使用古地形时，可在 `--title-en` 写入所代表的年代，例如 `Ravenna, c. 100 CE`，用 `--credit` 和 `--source-url` 保留署名与数据链接。

## 许可

TopoForge 的代码和项目文档采用 MIT 许可。示例 DEM 与衍生地图沿用各自的数据条款。USGS 3DEP 属于公有领域，Copernicus 数据保留原授权和署名。[MIT 中文参考译本](LICENSE.zh-CN.md) · [英文原文](LICENSE) · [USGS 数据说明](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [Copernicus 数据许可](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

Michele Abballe 的罗马时期地形与水系重建、奥地利高程样本和 ESA WorldCover 水体掩膜均采用 CC BY 4.0。[拉文纳数据来源与加工说明](examples/ravenna-roman/SOURCE.zh-CN.md) · [奥地利高程](https://doi.org/10.48677/2f9fe78a-eefb-43c2-8688-b5acfa0d132f) · [WorldCover](https://doi.org/10.5281/zenodo.7254221)

默认字标使用 Robert Leuschke 设计的 Allura 手写字体，随技能按 SIL 开放字体许可证 1.1 分发。[Allura 源文件](https://github.com/googlefonts/allura/tree/38a78b41510a10b1129c50fa5177b642bd2b4a19) · [字体许可中文参考译本](skills/topoforge/assets/fonts/OFL.zh-CN.md)
