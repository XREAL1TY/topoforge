---
name: topoforge
description: Render a local elevation GeoTIFF (DEM) or saved TopoForge Blender terrain as a north-up relief map or a custom orthographic view. Use for terrain white models, cast shadows, camera angles, smoother grids, custom elevation colors and bands, map fonts, water and plains, RGB imagery or editable .blend terrain.
license: MIT
---

# TopoForge

English · [Simplified Chinese](SKILL.zh-CN.md)

## Start in the user's project

Keep the tool working directory at the project from which the user started the agent. Locate `scripts/topoforge.mjs` relative to this SKILL.md and call it by its absolute path. The examples use the standard Vercel global install for Codex.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" inspect "topoforge/data/dem.tif"
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --title-en "Yosemite Valley"
```

Node and uv are the prerequisites. The launcher uses the installed skill's `pyproject.toml` and `uv.lock` to provision Python 3.12 and its packages in the shared `~/.agents/skills/topoforge/.runtime/` on first use. To prepare them in advance, run the same launcher with `setup`. Initial provisioning and automatic WorldCover downloads use the network.

## Choose the workflow

- **DEM metadata.** Use `inspect` for band, CRS, units and pixel spacing. For a multiband DEM select the elevation band with `--band`. Confirm missing CRS or non-metric height units before choosing render settings.
- **DEM map.** `render` delivers grayscale relief and two PNGs by default. Use `--resolution 60 --resampling average` to smooth a 30 m DEM, or `--palette natural --water-plains` for green slopes, pale water and warm white flat land. [Map settings and QGIS](references/map-settings.md)
- **Elevation colors and fonts.** Repeat `--color-stop METRES '#RRGGBB'` in elevation order. Select `--color-mode bands` for distinct intervals or `linear` for a gradient. Title, labels, bold values and signature can use separate font files or bundled families. [Elevation stops and typography](references/map-settings.md#elevation-stops)
- **Blender.** Add `--blender` for an editable mesh. Use `from-blend` for a north-up map and a cast-shadow layer from a saved model. On either workflow add `--view 225 35` to look from the southwest at 35° elevation. Deliver the clean and annotated images listed in `view_exports`. [Blender guide](references/blender.md)
- **Style reference only.** Look for a DEM among the user's inputs. Ask for the region or elevation file if the inputs contain only a style image.

## Deliver and repeat

Read the final JSON from stdout. Resolve filenames under `directory`, and deliver the requested `exports`, map layers and report in the reader's language. The default location is `topoforge/outputs/<edition>/`. A custom `--out figures` selects `topoforge/figures/`. All generated project files are kept under the project’s `topoforge/`. External input files can be read by absolute path.

All projects using the same lock share one virtual environment and uv download cache. Maps, models and reports live in `topoforge/outputs/`, render and tool caches in `topoforge/cache/`, and scratch in `topoforge/tmp/`. Atomic writes stage on the destination volume. Use `qgis-script` to generate the project adapter in `topoforge/qgis/`.

Reuse the original input and the actual edition directory returned on the first run. CLI options override saved settings.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --config "topoforge/outputs/previous-edition/config.json"
```

[Installation, updates and offline examples](https://github.com/XREAL1TY/topoforge#install-with-vercel-skills) · [MIT License](LICENSE)
