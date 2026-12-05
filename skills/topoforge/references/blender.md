# Blender terrain and cast shadows

English · [Simplified Chinese](blender.zh-CN.md) · [TopoForge](../SKILL.md)

## Create an editable model

Run the installed launcher from the user's project directory. A local Blender executable is required for these two workflows. Set `--blender-exe` or `TOPOFORGE_BLENDER` for a nonstandard installation. Ordinary DEM maps can run independently of Blender.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --out "outputs/models" --blender --mesh-long-edge 512
```

Return `model` from the result directory. With the custom output above, the model lives in `topoforge/outputs/models/<edition>/`. The `Terrain` mesh uses pixel centers, keeping at most 512 samples on its longest axis by default. Faces crossing any missing working-grid cell stay open, including holes between retained vertices. Increase `--mesh-long-edge` or crop small valid islands when too few complete quads remain. Model X/Y are meters relative to `origin_m` and Z is height above the local elevation origin. The point attribute `elevation_m` stores unexaggerated sampled elevations. The object Z scale carries the exaggeration. An edited model edition is preserved when rerunning the same export.

New models share the same terrain, sun and material across the oblique scene and **TopoForge Map**. Switch to the latter and press **F12** for a top-down render of the material currently in Blender. Elevation tints use a color ramp, image textures are packed, and enabled water styling exposes **Plains** and **Water** mix nodes. For a local ground-scale scene, choose an appropriate metric projection.

## Make a georeferenced map from a saved scene

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" from-blend "topoforge/outputs/models/previous-edition/terrain.blend" --out "outputs/maps" --palette natural --title-en "Hukou Gorge"
```

Save edits first. The input is a self-contained TopoForge terrain mesh carrying `origin_m` and `crs_wkt`. If it has been renamed, pass `--object`. New models store their grid. Older ones can use a neighboring `white-model.tif` or a north-up GeoTIFF supplied with `--grid` in the model CRS. An explicit grid sets the output frame.

The command traces a vertical ray to the evaluated surface at each pixel, then tests the path to the sun. The saved sun angles and terrain Z scale are used unless `--azimuth`, `--altitude` or `--z-factor` override them. The CLI or config selects the map colors. Deliver the separate `cast-shadow.tif` with the maps. Its values are 0 for a clear path, 1 for terrain occlusion and 255 for no surface. The model and its data source are recorded in the manifest. [Color, water and map outputs](map-settings.md)

## Choose a camera view

`--view AZIMUTH ELEVATION` places an orthographic camera around the terrain centre. The first angle gives the camera's position clockwise from grid north (0–360°). The second gives its elevation above the horizon (0–90°). For example, `225 35` looks from the southwest and `45 35` from the northeast. At 90° elevation the image is north-up and the saved bearing is 0°. Blender frames the exaggerated terrain with a margin. A flat surface seen exactly edge-on can disappear.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --view 225 35 --blender
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" from-blend "topoforge/outputs/previous-edition/terrain.blend" --view 45 35 --formats png svg pdf
```

Both commands add a clean `view` and an English-annotated `view-preview` for each selected format. Use the north-up map for its scale bar and geographic registration. The camera footer gives `Relief`, `Light` and `View` on separate rows. From a DEM, `--view` uses local Blender and `--blender` also saves the framed model. From a saved scene, the camera renders the edited mesh and its existing materials. Map palette options style the north-up raster. The sun and Z scale come from the scene unless overridden.

Use `"view": [225, 35]` in a JSON preset or pass `--view` to override it. The command returns filenames in `view_exports`. The manifest’s `view` records the camera angles, target, framing and files. Changing the camera can reuse the elevation, lighting and saved-mesh shadow caches.
