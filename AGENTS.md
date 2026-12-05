# TopoForge project guidelines

English · [Simplified Chinese](AGENTS.zh-CN.md)

The GitHub source for this skill is `XREAL1TY/topoforge`. Vercel Skills discovers `skills/topoforge/SKILL.md` and installs its directory in `~/.agents/skills/topoforge/` for global Codex use. To check discovery after publishing, run `npx skills add XREAL1TY/topoforge --list`. Online updates follow changes inside the skill directory. The `.claude-plugin/marketplace.json` format is for publishing a Claude Code plugin marketplace. [Vercel skill discovery](https://github.com/vercel-labs/skills/blob/main/docs/creating-skills.md#skill-discovery)

Keep skill code and assets read-only. The personal installation’s `.runtime/` directory holds the shared dependencies. The agent works from the user project. Offline examples live in `examples/yosemite/` and `examples/ravenna-roman/`. Each has a local water mask and a `water.json` preset. Keep gallery previews in `docs/images/` and developer tools and tests outside the package.

## Documentation languages

Write each document in English at its standard filename and provide a Simplified Chinese sibling named `*.zh-CN.md`. Link the editions to each other and point readers to related documents in their chosen language. Update both editions together, including commands, render report templates and data notices. Keep the original English MIT text in both `LICENSE` files. Ship a `LICENSE.zh-CN.md` reference translation beside each copy.

## Code entry points

- The public entry point is `scripts/topoforge.mjs`. It applies `project-layout.json` before starting uv. The skill-root `pyproject.toml` and `uv.lock` own all runtime Python dependencies. The `scripts/render.py` backend disables bytecode writes before importing the engine from `src/topoforge/`. Run commands from the user project using the absolute installed entry point.
- `terrain.py` handles projections, units, masks and tiled shading. `plate.py` exports each clean/annotated pair from the same terrain pixels and footer geometry. Report templates and the licensed signature font are under `skills/topoforge/assets/`.
- `blender_export.py` samples the normalized elevation grid and launches `integrations/blender/scene.py` in a separate Blender process. Keep Blender optional. A mesh face must cover only finite projected pixels, including those between sampled vertices. Keep true heights in `elevation_m` and put exaggeration on the object Z scale.
- QGIS uses the same renderer. Keep the algorithm ID `dem_white_model` and the `RELIEF` output. For PNG, preserve `PREVIEW` and `CLEAN_PNG`. The optional SVG and PDF pairs use `PREVIEW_SVG`, `CLEAN_SVG`, `PREVIEW_PDF` and `CLEAN_PDF`. Return paths only for selected formats.

## Project paths

Only dependency state belongs under `~/.agents/skills/topoforge/.runtime/`. The Node runtime helper directs uv to a virtual environment keyed by the Python version and lockfile, plus a shared interpreter and download cache. Both the installed launcher and a development checkout use that personal store. Standalone `setup` needs no project directory. Package sources and sibling skills stay read-only.

Put all project writes under the calling project's `topoforge/`. The default publication directory is `topoforge/outputs/<edition>/`. Resolve relative input paths from the project root and relative output paths from the TopoForge work directory. Accept an explicit project-relative `topoforge/…` and absolute paths inside the work directory. Validate links before writing. Keep external inputs read-only.

| Writer | Writable location |
| --- | --- |
| uv | Shared `.runtime/venvs/py312-<lock-id>/`, `.runtime/python/` and `.runtime/uv-cache/` in the personal installation |
| Raster engine, fonts and native tool preferences | Project `topoforge/cache/`, with elevation, water, ray data and receipts in `cache/render/` |
| Scratch and publication | Project `topoforge/tmp/`, with atomic staging on the cache or output volume |
| QGIS | Project `topoforge/qgis/` for the emitted adapter. A saved project uses its directory as the root or an explicit PROJECT_DIR |
| Developer tools | Optional BEV crop in the caller’s `topoforge/data/`. Development checks reuse the shared runtime with a test-only PDF reader |

## Output contract

Publish `white-model.tif`, `white-model.qml`, `report.md`, `report.zh-CN.md`, `config.json`, `manifest.json`, and a `terrain`/`preview` pair for each selected format. The default is PNG. Preserve older configs without a `formats` field. Normalize the selection before cache-key generation, and checksum every selected output. Stage the complete edition before publication. Generate both reports from the same values.

Apply elevation resampling to the masked heights in meters before shading or meshing. Use bilinear interpolation for older configurations and skip resampling on an identical grid. Include the effective method in the elevation cache key and in `output.elevation_resampling`. When averaging onto a new grid, publish the working elevations as `display-dem.tif`, with its checksum and the CLI/manifest `elevation` key. Return it from QGIS as `DISPLAY_DEM`. The page size and mesh sample limit are separate settings.

When `blender` is enabled, also publish `terrain.blend`, its checksum and the manifest's `model` metadata. Return it in CLI `model` and QGIS `BLEND`. Preserve an altered native edition by publishing a numbered sibling. Keep projected origins in double precision and mesh vertices in local coordinates.

`from-blend` traces the saved terrain on a north-up projected grid. Preserve the input scene and keep the labeled `cast-shadow.tif` independent of the map colors. Align RGB imagery by its CRS, transform and mask. Preserve valid black pixels. `color-relief.tif` supplies the color pixels to every clean/annotated pair, with `white-model.tif` available as a grayscale layer. A changed palette can reuse terrain light. Keep both native camera scenes linked to the same terrain object and sun.

With `water_plains`, align the categorical water source by nearest neighbor. Preserve both source validity and NoData. Publish `water-mask.tif` and its checksum, with water 1, land 0 and unknown 255. Keep unknown areas at their base color and clip paint to the valid map. Use unexaggerated heights and ground distances to tint plains across block boundaries. Save data credits and colors in the manifest and reports. Water styling shares the original grayscale illumination cache.

All north-up map formats share the map extent and missing-data transparency. Keep the title and every parameter to the left of the vertical rule. Put the latitude/longitude pair directly beneath the place title, with degree symbols and hemisphere letters only. Use two label-first rows for the render settings, e.g. `Relief 3X` and `Light 315°/45°`. Use uppercase X, a degree symbol on each light angle, azimuth first, and a slash without surrounding spaces. Render both values in bold black. Center the calibrated scale vertically in its own column between the render settings and the signature divider and keep its ruler and distance label together in the SVG group `map-scale`. Reserve the right side for `TopaForge`. Its default face is Allura. Preserve explicit title, label, bold-value and signature fonts in all annotated formats. Calculate the scale using the displayed map width. Record the map bounds and footer geometry under `images` in the manifest. Retain the `png` geometry entry whenever PNG is selected. SVG and PDF keep the terrain raster and annotations vector.

Custom color stops use unexaggerated working heights in metres. Keep them strictly increasing, clamp endpoint colors and treat each band threshold as inclusive. Use the same thresholds in editable Blender materials. Color and font changes can reuse elevation and lighting tiles.

For `--view AZIMUTH ELEVATION`, keep camera angles independent of the sun, terrain grid and shadow cache. DEM renders can produce a camera image directly or also save the framed model with `--blender`. Saved-model views render the evaluated terrain and its material in a separate Blender process. Publish clean `view` and annotated `view-preview` pairs beside the map. The camera footer uses a third `View` row. The calibrated scale belongs to the north-up map. [Camera workflow](skills/topoforge/references/blender.md#choose-a-camera-view)

## Verification

Run the checks from the checkout root. The developer launcher uses the skill lock and shared runtime, adding the PDF reader for tests. Use `-k` to filter tests. Cover project boundaries, offline fixtures, tile seams, cache reuse and bilingual delivery.

The model tests cover subsampling across NoData, defaults without Blender and native reopening when a Blender executable is available. For a scene change, open the saved example in background Blender and render its camera to verify the actual file.

```bash
python3 -B tools/check.py
```

After a layout change, render the Yosemite example in PNG, SVG and PDF and inspect the results. When replacing a DEM, update both source notes, SHA256SUMS and licensing. Large downloads and full render editions belong in project outputs. Keep the original Allura font license beside its font. [Quick start](README.md)

When changing runtime dependencies, regenerate the script lock with `uv lock --project skills/topoforge` and run the checks. Keep the common workflow in `SKILL.md`, link optional guides under `references/`, and try changed workflows from a copy outside the repository. [Agent Skills specification](https://agentskills.io/specification) · [Authoring practices](https://agentskills.io/skill-creation/best-practices) · [OpenAI skill evaluation guide](https://developers.openai.com/blog/eval-skills)

These requests exercise the three main workflows when evaluating changes to the instructions.

| Request | Observable result |
| --- | --- |
| “What grid and height units does this DEM use?” | `inspect` reports the source CRS, spacing and units |
| “Smooth this 10 m DEM to 30 m and give me both PDF editions.” | The output grid is 30 m, `display-dem.tif` stores averaged heights, and both PDFs open |
| “I edited a saved terrain model. Map the shadows.” | `from-blend` reads the saved mesh, preserves it, and returns a registered shadow layer with 0/1/255 values |
