# Map settings and outputs

English · [Simplified Chinese](map-settings.zh-CN.md) · [TopoForge](../SKILL.md)

## Grid, light and output size

| Choice | Effect |
| --- | --- |
| `--target-crs EPSG:32649` | Select a metric projection appropriate to the area. This example is UTM zone 49N. The default is EPSG:3857. Use `source` for a north-up metric source grid |
| `--resolution 60 --resampling average` | Average valid elevations by overlap before calculating slope. Try 60 m for a 30 m source or 30 m for a 10 m source. The default on a changed grid is bilinear |
| `--z-factor 3 --azimuth 315 --altitude 45` | Exaggeration and the two light angles for a DEM. Azimuth is clockwise from grid north. For a saved scene these settings default to its Z scale and sun |
| `--shadow 156 --highlight 255 --gamma 0.8` | Grayscale endpoints and midtone response. Raising the shadow value softens dark slopes |
| `--long-edge 2400` | Long edge in display pixels across formats. `--png-long-edge` is an alias. Mesh sampling has its own limit |
| `--tile-grid 3 --workers 3` | The default 3 × 3 tile grid and up to three workers. A one-cell halo keeps neighboring slopes continuous |

The renderer excludes masked cells and declared NoData before applying scale, offset and conversion to meters. Use `--z-unit ft` or `us-ft` for feet. A coarse footprint averages its valid contributions. A footprint with none stays empty. Compare settings over the same frame, light and image dimensions. When averaging onto a new grid, the CLI returns `elevation` for the single-band `display-dem.tif` in meters.

## Color and water

Use `--palette natural` for cream lowlands and green slopes, `atlas` for olive and ochre, or `lavender` for blue-gray and violet. Use a quoted single hex color or a low-to-high ramp, for example `--palette '#D8DDE9,#AD8EBC,#F4EFDD'`. Elevation colors use unexaggerated working heights. `--color-range LOW_M HIGH_M` fixes the endpoints across maps.

For observed surface colors use `--texture /data/true-color.tif`, a registered display-ready 8-bit RGB/RGBA image. The colored map uses the overlap of valid imagery and terrain. Set attribution with `--texture-credit`. `--shade-strength` ranges from 0 to 1 and defaults to 1 for tints and 0.5 for photographs. Set `--credit` and `--source-url` for the elevation data.

An RGB NoData tuple, a separate validity mask and an alpha band can coexist. When an image with combined validity sources needs a grid change, the renderer prepares a temporary native-resolution RGBA image on the output volume before interpolation. An already aligned image is read in place.

Add `--water-plains` to color permanent water pale blue and broad flat land warm white. The automatic source is ESA WorldCover 2021 v200 class 80. To work offline or use another epoch, supply `--water-mask /data/water.tif`. A registered integer band uses 0 for land, 1 for water and 255 or NoData for unknown. Unknown areas keep their base color. `--no-water-plains` overrides a saved setting. [WorldCover dataset](https://doi.org/10.5281/zenodo.7254221)

Water defaults to `#BFDEE4` and plain land to `#F6F3E9`. Change them with `--water-color` and `--plain-color`. The plain tint uses local slope and the rise or drop toward eight nearby samples. Its default strength is greatest below 3° and fades to zero at 6°. Adjust the limit with `--plain-slope` and the surrounding distance with `--plain-radius` (default 250 m).

## Elevation stops

Custom stops anchor colors to unexaggerated working elevations in metres. Enter them in strictly increasing order. Heights below the first stop or above the last use the nearest endpoint color. `linear` interpolates in RGB between adjacent stops. In `bands` mode an exact boundary takes the new band's color. A stop at 1,550 m followed by one at 2,050 m therefore covers 1,550 m up to, but excluding, 2,050 m.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --color-stop 0 '#F2DEB7' --color-stop 450 '#ACC9AF' --color-stop 1800 '#568B87' --color-mode bands --title-font serif --label-font mono
```

A preset stores the same settings as `"color_stops": [[0, "#F2DEB7"], [450, "#ACC9AF"], [1800, "#568B87"]]` and `"color_mode": "bands"`. CLI stops replace the preset’s base palette, range or imagery. The stops define the range themselves. For exact HEX values in the valid cells of `color-relief.tif`, select `--shade-strength 0 --no-water-plains`. The map preserves NoData. New Blender terrains include an editable color ramp for the same elevations. On a saved model these options style the north-up map, while its camera uses the saved material.

## Footer fonts

| Option | Text it controls |
| --- | --- |
| `--font` | Base family for the title, labels and values. Individual roles can override it |
| `--title-font` | Place title |
| `--label-font` | Coordinates and the Relief, Light and View labels |
| `--bold-font` | Parameter values and ruler distance. Select a bold face or the sans, serif or mono family |
| `--signature-font` | The TopaForge wordmark. The default is Allura |

Use the portable family names `sans`, `serif`, `mono` or `allura`, or give a local TTF, OTF or TTC path (first face). A preset resolves font files relative to itself. For example, `"title_font": "fonts/Map Title.otf"` and `"signature_font": "allura"` can travel with the project. These settings apply to annotated north-up maps and camera views in PNG, SVG and PDF. The manifest records each selected font file and its SHA-256 in `fonts`.

## Deliverables and QGIS

Add `--view 225 35` or enter both camera angles in QGIS for additional camera images. The map files retain their geographic extent and scale bar. QGIS returns camera files as `VIEW_PNG` and `VIEW_PREVIEW_PNG`, with corresponding SVG and PDF keys for selected formats. [Camera settings](blender.md#choose-a-camera-view)

In QGIS Processing, enter one `METRES #RRGGBB` pair per line under elevation stops and select the color mode. The font fields accept the same local paths and family names as the CLI. Empty fields inherit the preset.

PNG is the default. Use `--formats png svg pdf` for all editions or select one extension. Every selected format has a clean `terrain` file and an annotated `preview` file. SVG and PDF embed terrain pixels with vector footer lettering and scale. Use `--title-en` for a short English or transliterated heading, `--title` for the local report and `--font` for an optional TTF, OTF or TTC. The built-in footer places coordinates below the title, bold relief and light values on separate rows, the scale beside them and the **TopaForge** signature beyond the divider (Allura by default). The SVG scale is the `map-scale` group. Its bounds are recorded in `images.scale_box` in pixels from the annotated page’s top-left corner. With no usable Latin-script heading, the default is `Terrain Relief`.

Open `white-model.tif` with the adjacent QGIS style. It stores RGB brightness. When color is enabled, `color-relief.tif` supplies the colored terrain pixels. The CLI returns the relative filenames for `color`, `water_mask`, `cast_shadow`, `model` or `elevation` when produced. `report.md` and `report.zh-CN.md` share the same render values. The manifest records bounds, valid-pixel counts, page geometry and product checksums.

Run `qgis-script` from the user project. Add the returned `topoforge/qgis/` adapter folder to the QGIS Processing Scripts folders. A saved QGIS project uses its containing directory. For an unsaved project, supply PROJECT_DIR. A blank OUT uses that project’s `topoforge/outputs/`. QGIS calls the same Node/uv launcher. Use `TOPOFORGE_SKILL_DIR`, `TOPOFORGE_NODE` and `TOPOFORGE_UV` for nonstandard installations. [Adapter source](../integrations/qgis/dem_white_model.py)

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" qgis-script
```

Projection, unit and mask handling draw on the GeoMaster workflow. [Scientific Agent Skills](https://doi.org/10.48550/arXiv.2609.00065)
