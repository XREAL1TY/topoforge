# TopoForge

[English](SKILL.md) · 简体中文

## 从用户项目启动

工具的工作目录应为用户启动 Agent 的项目。按本 SKILL.md 的位置找到 `scripts/topoforge.mjs`，通过绝对路径调用它。下面使用 Vercel 为 Codex 全局安装后的标准位置。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" inspect "topoforge/data/dem.tif"
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --title-en "Yosemite Valley"
```

前置工具为 Node 和 uv。首次调用时，启动器依据已安装技能的 `pyproject.toml` 和 `uv.lock`，在共享的 `~/.agents/skills/topoforge/.runtime/` 中准备 Python 3.12 及其依赖。也可以先运行同一启动器的 `setup`。首次准备依赖及自动获取 WorldCover 需要联网。

## 选择流程

- **查看数据。** 用 `inspect` 检查波段、坐标系、单位和像元间距。多波段 DEM 使用 `--band` 指定高程。缺少坐标系或高程单位特殊时，先核实再选渲染参数。
- **从 DEM 制图。** `render` 默认生成灰度地形和两版 PNG。30 米输入可加 `--resolution 60 --resampling average` 平滑地形，或用 `--palette natural --water-plains` 得到绿色山坡、浅蓝水体和柔白平原。[制图参数与 QGIS](references/map-settings.zh-CN.md)
- **海拔设色与字体。** 按海拔递增顺序重复 `--color-stop 米数 '#RRGGBB'`。用 `--color-mode bands` 输出分带，用 `linear` 输出渐变。标题、标签、粗体数值和签名可分别选择字体文件或内置字体。[海拔色标与字体](references/map-settings.zh-CN.md#海拔色标)
- **Blender。** 加 `--blender` 导出可编辑模型。用 `from-blend` 从已保存的模型生成北向地图和独立山体投影。两个入口均可加 `--view 225 35`，从西南侧以 35° 俯角观察地形，按 `view_exports` 交付纯图和英文标注图。[Blender 指南](references/blender.zh-CN.md)
- **只有参考图。** 先在用户指定的输入里找 DEM，缺少高程数据时再询问地区或文件。

## 交付与复现

从标准输出读取最终 JSON，以 `directory` 为基准解析文件名。交付所需的 `exports`、地图栅格以及读者所用语言的报告。默认目录为 `topoforge/outputs/<版本>/`。自定义 `--out figures` 写入 `topoforge/figures/`。所有生成文件都在当前项目的 `topoforge/` 之内。外部输入可用绝对路径读取。

所有项目按相同的锁标识复用同一个共享虚拟环境和 uv 下载缓存。地图、模型和报告在 `topoforge/outputs/`，渲染与工具缓存位于 `topoforge/cache/`，临时文件在 `topoforge/tmp/`。原子写入在目标卷上暂存。用 `qgis-script` 可将适配器写入 `topoforge/qgis/`。

复现时使用原输入，并把下面的版本目录替换为首次命令实际返回的目录。命令行参数覆盖已保存的设置。

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --config "topoforge/outputs/previous-edition/config.json"
```

[安装、更新和离线样例](https://github.com/XREAL1TY/topoforge/blob/main/README.zh-CN.md) · [MIT 许可](LICENSE.zh-CN.md)
