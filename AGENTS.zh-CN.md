# TopoForge 项目约定

[English](AGENTS.md) · 简体中文

本技能的 GitHub 来源为 `XREAL1TY/topoforge`。Vercel Skills 会识别 `skills/topoforge/SKILL.md`，为 Codex 全局安装时，将该目录放入 `~/.agents/skills/topoforge/`。发布后可运行 `npx skills add XREAL1TY/topoforge --list` 检查能否发现技能。在线更新跟踪技能目录中的改动。`.claude-plugin/marketplace.json` 用于发布 Claude Code 插件市场。[Vercel 技能发现规则](https://github.com/vercel-labs/skills/blob/main/docs/creating-skills.md#skill-discovery)

技能代码和资源只读，个人安装目录的 `.runtime/` 存放可共享的依赖。Agent 从用户项目启动。离线样例分别放在 `examples/yosemite/` 和 `examples/ravenna-roman/`，各自带本地水体掩膜和 `water.json` 配置。图库预览放在 `docs/images/`，开发脚本和测试独立存放。

## 文档语言

默认文件名存放英文文档，简体中文版使用同目录的 `*.zh-CN.md`。两版互相链接，正文链接优先指向同语言的相关文档。修改命令、报告模板和数据声明时同步更新两种语言。项目和技能目录中的 `LICENSE` 均保留 MIT 英文原文，各自附 `LICENSE.zh-CN.md` 中文参考译本。

## 修改入口

- 用户入口为 `scripts/topoforge.mjs`。它在启动 uv 前依据 `project-layout.json` 设置项目内路径。技能根目录的 `pyproject.toml` 和 `uv.lock` 声明并锁定全部运行时 Python 依赖。`scripts/render.py` 在导入代码前关闭字节码写入，纯 Python 引擎位于 `src/topoforge/`。从用户项目运行命令，使用技能入口的绝对路径。
- `terrain.py` 负责投影、单位、掩膜和分块晕渲。`plate.py` 从共用的地形像素和底栏布局导出每种格式的纯图与标注图。报告模板和带许可的手写字体在 `skills/topoforge/assets/`。
- `blender_export.py` 从归一化高程网格采样，在独立 Blender 进程中运行 `integrations/blender/scene.py`。Blender 为可选依赖。每个面所覆盖的投影像元均须有效，包括采样顶点之间的像元。用 `elevation_m` 保存原高程，夸张倍数放在物体的 Z 缩放上。
- QGIS 使用同一渲染器，保留算法 ID `dem_white_model` 和 `RELIEF` 输出。选用 PNG 时保留 `PREVIEW` 和 `CLEAN_PNG`，SVG 与 PDF 分别使用 `PREVIEW_SVG`、`CLEAN_SVG`、`PREVIEW_PDF` 和 `CLEAN_PDF`。只返回已选格式的实际路径。

## 项目路径

个人技能安装的 `~/.agents/skills/topoforge/.runtime/` 专门存放环境依赖。Node 运行环境助手按 Python 版本和锁文件选择共享虚拟环境，并复用解释器和下载缓存。已安装技能与开发仓库调用同一个个人依赖库。`setup` 可独立运行。技能代码、资源和其他技能保持只读。

所有项目写入都在调用项目的 `topoforge/` 中。默认发布到 `topoforge/outputs/<版本>/`。相对输入从项目根目录解析，相对输出从 TopoForge 工作目录解析。也接受显式的 `topoforge/…` 和工作目录内的绝对路径。写入前验证链接，外部输入只读。

| 写入方 | 位置 |
| --- | --- |
| uv | 个人安装下的 `.runtime/venvs/py312-<锁标识>/`、`.runtime/python/` 和 `.runtime/uv-cache/` |
| 栅格引擎、字体和原生工具配置 | 项目的 `topoforge/cache/`，其中 `cache/render/` 存放高程、水体、投影和校验记录 |
| 临时工作与发布 | 项目的 `topoforge/tmp/`，原子写入在缓存或成果所在的目标卷暂存 |
| QGIS | 项目的 `topoforge/qgis/` 存放适配器，工程根目录取自已保存工程的父目录或显式 PROJECT_DIR |
| 开发工具 | 可选 BEV 裁片写入调用项目的 `topoforge/data/`。开发检查以共享环境为基础，补充测试用 PDF 阅读库 |

## 成果约定

每次发布 `white-model.tif`、`white-model.qml`、`report.md`、`report.zh-CN.md`、`config.json`、`manifest.json`，以及每种所选格式的一对 `terrain` 和 `preview`。默认 PNG，兼容没有 `formats` 的旧配置。在计算缓存键之前统一格式顺序，对每份选定成果计算校验值。先在临时目录写完整，再整套发布。两份报告共用渲染数值。

对有效高程换算成米并重采样，再计算晕渲和模型。旧配置沿用双线性插值，网格一致时沿用原采样。高程缓存键和 `output.elevation_resampling` 均记录实际方法。在新网格上按面积平均时，发布数值高程 `display-dem.tif` 和校验值，通过 CLI 及清单中的 `elevation` 返回，在 QGIS 中通过 `DISPLAY_DEM` 返回。图片尺寸和模型采样上限分别控制。

启用 `blender` 时，同时发布 `terrain.blend`、文件校验和清单中的 `model` 元数据。CLI 通过 `model`、QGIS 通过 `BLEND` 返回模型。已有原生模型版本发生变化时，生成带编号的同级版本。投影原点使用双精度，网格顶点使用局部坐标。

`from-blend` 从已保存的模型在北向投影网格上追踪射线。保留输入场景，单独交付带数值说明的 `cast-shadow.tif`。RGB 影像按坐标系、仿射变换及有效掩膜对齐，保留有效黑色像元。各格式的纯图和标注版使用 `color-relief.tif` 的彩色像素，同时交付灰度层 `white-model.tif`。改色可复用地形光照。原生模型的两种相机场景共用地形物体和太阳。

启用 `water_plains` 时，水体分类按最近邻对齐，同时遵循源有效性掩膜和 NoData。交付 `water-mask.tif` 及校验值，1 为水体、0 为陆地、255 为未知。未知区沿用底色，只在地图有效区着色。平原混色使用未经夸张的高程和地面距离，跨块计算保持连续。清单和双语报告记录数据署名、颜色和处理方法，灰度光照缓存可复用。

各格式的北向地图共用地理范围和缺测透明度。地名及所有参数放在竖线左侧。图心经纬度并排放在地名正下方，只写坐标值、度数符号和方位字母。渲染参数单独排两行，例如 `Relief 3X` 和 `Light 315°/45°`。倍数用大写 X，光照先写方位角再写高度角，两个角度都带度数符号，斜杠前后没有空格。两行的数值都用黑色粗体。比例尺在两行参数右侧与签名竖线之间独立成列，垂直居中，尺线和距离文字在 SVG 中同属 `map-scale` 组。右侧仅放 `TopaForge` 字标，默认字体为 Allura。各格式的标注版都应使用所选的标题、标签、粗体数值和签名字体。按地图实际显示宽度计算比例尺，在清单的 `images` 中记录地图和底栏几何。选用 PNG 时同时保留原有的 `png` 几何字段。SVG 和 PDF 保留栅格地形及矢量标注。

自定义色标按夸张前的工作高程（米）严格递增。超出范围沿用端点色，分带下限包含在新一档内。可编辑 Blender 材质使用相同的海拔分界。更改颜色和字体时可复用高程与光照缓存。

使用 `--view AZIMUTH ELEVATION` 时，相机角度与太阳、地形网格及投影缓存分别处理。从 DEM 可直接输出视角图。已有模型在独立 Blender 进程中按修改器生效后的地形和场景材质渲染。随地图发布纯图 `view` 和标注图 `view-preview`，视角图底栏第三行写 `View`。可量距的比例尺用于北向地图。[自定义视角](skills/topoforge/references/blender.zh-CN.md#选择观察角度)

## 验证

从仓库根目录运行检查。开发启动器使用同一份 uv 锁和共享运行环境，额外提供测试所需的 PDF 阅读库。可用 `-k` 选择测试。需覆盖项目隔离、离线样例、分块接缝、续跑和双语交付。

模型测试覆盖降采样后的缺测区、无 Blender 环境的默认行为，以及发现 Blender 可执行文件时的原生文件回读。改动场景后，用后台 Blender 打开保存的样例并渲染相机视图，检查实际文件。

```bash
python3 -B tools/check.py
```

改动布局后，从优胜美地样例实际生成 PNG、SVG 和 PDF 并对照查看。更新 DEM 时同步修改两种来源说明、SHA256SUMS 和许可。大数据和完整渲染版本属于项目输出，文档只保留精简预览。Allura 字体随附上游许可原文。[快速开始](README.zh-CN.md)

修改运行依赖后，用 `uv lock --project skills/topoforge` 重建锁文件并运行检查。常规流程保留在 `SKILL.md`，专门用法通过链接放在 `references/` 中，改过的流程要从仓库外的技能副本实际运行。[Agent Skills 规范](https://agentskills.io/specification) · [技能编写实践](https://agentskills.io/skill-creation/best-practices) · [OpenAI 技能评测指南](https://developers.openai.com/blog/eval-skills)

修改技能说明时，可以用以下真实需求检验使用效果。

| 需求 | 可核对的结果 |
| --- | --- |
| “这张 DEM 用什么网格和海拔单位？” | `inspect` 返回源坐标系、像元间距和单位 |
| “把 10 米 DEM 平滑到 30 米，给我两版 PDF。” | 输出网格为 30 米，`display-dem.tif` 存储平均高程，两份 PDF 均可打开 |
| “我改过已保存的地形模型，想看山体投影。” | `from-blend` 读取并保留已保存的网格，返回带坐标的 0/1/255 阴影层 |
