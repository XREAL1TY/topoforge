# TopoForge

English · [Simplified Chinese](README.zh-CN.md)

TopoForge is an agent skill for turning a local DEM or a saved Blender terrain into a georeferenced map. It produces a clean map and an English-annotated edition in PNG, SVG or PDF. It can also export an editable Blender mesh and separate water or shadow layers.

[Install](#install-with-vercel-skills) · [Run in a project](#run-in-a-project) · [Water maps](#water-maps) · [Camera views](#camera-views) · [Map settings](skills/topoforge/references/map-settings.md) · [Blender](skills/topoforge/references/blender.md) · [DEM downloads](#dem-downloads)

![Hukou Gorge shaded relief with an English map footer](docs/images/hukou.png)

## Install with Vercel Skills

Install TopoForge for Codex from any directory.

```bash
npx skills add XREAL1TY/topoforge --global --agent codex --skill topoforge
```

The CLI records the GitHub source and installs the bundle in `~/.agents/skills/topoforge/`. To update this skill from the repository’s default branch, run the following command.

```bash
npx skills update topoforge --global
```

The examples, gallery and developer tools stay in the repository. If the CLI lists an earlier global installation as `Local path`, remove that copy with `npx skills remove topoforge --global` and run the GitHub install command above. [Vercel Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/commands.md) · [Supported agent locations](https://github.com/vercel-labs/skills/blob/main/docs/agents.md)

## Run in a project

Start the agent in your project root. You can put a DEM in `topoforge/data/` or read an existing input by its path. For example, ask the agent to make the map.

> Use `$topoforge` to render `topoforge/data/dem.tif` with northwest light. Export both PNGs and the QGIS layer.

Prepare dependencies once per installed lockfile, or let the first render prepare them. `setup` can be run from any directory. For rendering, the working directory is the user's project.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" setup
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --title-en "Yosemite Valley"
```

In Windows PowerShell use `node "$env:USERPROFILE/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif"`. The final JSON contains the edition's absolute `directory` and relative deliverable names.

```text
~/.agents/skills/topoforge/
├── pyproject.toml, uv.lock       installed dependency definitions
└── .runtime/                    shared by all projects for this user
    ├── venvs/py312-<lock-id>/    locked Python environment
    ├── python/                  managed Python, when downloaded
    └── uv-cache/                downloaded distributions and wheels

your-project/
└── topoforge/
    ├── outputs/<edition>/       maps, model, config, reports and manifest
    ├── data/                    optional DEMs and imagery
    ├── cache/                   render tiles, rays, receipts and tool caches
    ├── tmp/                     temporary project work
    └── qgis/                    project adapter, when requested
```

Relative **inputs** resolve from the project root. Relative **outputs** resolve under `topoforge/`. Both `--out figures` and `--out topoforge/figures` select `your-project/topoforge/figures/`. An absolute output must also be inside that tree. Cache, temporary and QGIS folders have dedicated roles. Project-specific data, including remote water tiles, stays with its project.

Reuse a saved edition's config to reproduce the map. Project-local resource paths in the config are relative to that edition. Previous-layout configs can be read from their existing locations. Use the directory returned by the first run in place of `previous-edition`.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" render "topoforge/data/dem.tif" --config "topoforge/outputs/previous-edition/config.json"
```

### Dependencies

| Tool | How it is provided |
| --- | --- |
| Node.js and npx | Used by the Vercel installer and the project launcher |
| uv | Reads the installed skill's `pyproject.toml` and `uv.lock` in locked mode. The launcher directs dependency state to `~/.agents/skills/topoforge/.runtime/` |
| Python and mapping libraries | uv can download Python 3.12 and installs NumPy, Rasterio, PyProj, Pillow, Matplotlib, fontTools and filelock. Projects with the same skill lock reuse the exact same environment, including offline |
| Blender | Local executable used for `--view`, `--blender` and `from-blend`. Set `--blender-exe` or `TOPOFORGE_BLENDER` for a nonstandard installation |
| QGIS | Optional desktop application for viewing maps or running the project adapter |

Code and assets in the installed bundle are read-only during a render. The dependency directory is writable. A changed lock selects a separate environment while sharing the download cache. If the Vercel installer replaces the entire skill directory during an update, the next `setup` or render rebuilds the shared environment once. The map files and render caches live in the user projects. [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [uv project environments](https://docs.astral.sh/uv/concepts/projects/config/#project-environment-path)

## Map settings and outputs

| Request | Option or output |
| --- | --- |
| Grayscale relief | Default 3× relief and northwest light, adjustable with `--z-factor`, `--azimuth`, `--altitude`, `--shadow`, `--highlight` and `--gamma` |
| Smoother display | Set a coarser metric grid with `--resolution 30 --resampling average`. `display-dem.tif` stores the averaged elevations in meters |
| Natural, olive or lavender tints | `--palette natural`, `atlas`, `lavender`, a quoted hex color, or a comma-separated ramp. `--color-range` sets its height limits |
| Colors at specific elevations | Repeat `--color-stop METRES '#RRGGBB'` and choose `--color-mode linear` or `bands`. Heights are in metres before vertical exaggeration |
| Footer lettering | Set `--title-font`, `--label-font`, `--bold-font` and `--signature-font` to bundled families or local font files. The default signature is Allura |
| Observed colors | `--texture topoforge/data/true-color.tif` aligns a registered 8-bit RGB/RGBA image. Use `--shade-strength` to mix in relief |
| Blue water and warm white plains | `--palette natural --water-plains`. The first run fetches regional ESA WorldCover 2021 permanent water. For offline or historical maps supply `--water-mask topoforge/data/water.tif` (0 land, 1 water, 255 or NoData unknown) |
| Selected formats | `--formats png svg pdf`. Each selected format has clean `terrain` and annotated `preview` files. The handwritten TopaForge signature, divider and scale occupy the English footer |
| QGIS and Blender | Open `white-model.tif` or `color-relief.tif` in QGIS. Use `--blender` for an editable `terrain.blend`, or `from-blend` for a north-up map and `cast-shadow.tif` |

![Hukou terrain in four color treatments](docs/images/colors.png)

## Custom elevation colors and fonts

Both Yosemite maps use the same five elevation stops, terrain and lighting. On the left the colors blend between stops. On the right the next color starts exactly at each marked elevation. The titles use a serif face, coordinates and values use monospace, and the signature uses Allura. [Editable preset](examples/yosemite/elevation-style.json) · [Reproduce the comparison](examples/yosemite/SOURCE.md#custom-elevation-style)

![Yosemite with continuous elevation colors and discrete bands, with five elevation stops shown below](docs/images/yosemite-elevation-styles.png)

## Water maps

| [Roman Ravenna, c. 100 CE](examples/ravenna-roman/SOURCE.md) | [Yosemite Valley, modern](examples/yosemite/SOURCE.md) |
| --- | --- |
| ![Reconstructed rivers and a lagoon on the Roman coastal plain](docs/images/ravenna-roman-water.png) | ![Sections of the Merced River marked in blue on the valley floor](docs/images/yosemite-water.png) |
| Blue traces Roman-period river courses and lagoons on a 50 m archaeological terrain reconstruction. | Blue shows permanent water mapped by ESA WorldCover in 2021 over the USGS 10 m terrain. [Compare 10, 30 and 90 m](docs/images/yosemite-water-grids.png) |

Both examples include their water masks and render offline after setup. Run either command from the checkout root.

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json
```

<details>
<summary>More water maps from China and Austria</summary>

| [Hukou Gorge](docs/images/hukou-water.png) | [Eastern Dabie and the Yangtze](docs/images/dabie.png) | [Salzkammergut lakes](docs/images/water-plains.png) |
| --- | --- | --- |
| <img src="docs/images/hukou-water.png" height="160" alt="Yellow River in blue through Hukou Gorge"> | <img src="docs/images/dabie.png" height="160" alt="Rivers and lakes on the Yangtze plain"> | <img src="docs/images/water-plains.png" height="160" alt="Alpine lakes before and after water tinting"> |

</details>

## Camera views

Add `--view 225 35` to look from the southwest at 35° above the horizon, or `--view 45 35` for the opposite view. This uses local Blender with either a DEM or a saved TopoForge scene. The extra `view.png` and `view-preview.png` show the terrain from the chosen camera. Add `--blender` to a DEM render to save the framed model too. [Camera settings and formats](skills/topoforge/references/blender.md#choose-a-camera-view)

**Yosemite Valley.** At 2× relief the valley walls hide different parts of the valley floor as the camera moves. Both panels use the same 10 m terrain and sun at 315°/45°. [Inputs and commands](examples/yosemite/SOURCE.md#camera-comparison)

![Southwest and northeast orthographic views of Yosemite Valley](docs/images/yosemite-views.png)

**Ravenna, c. 100 CE.** The Roman lagoon appears at the far edge in the southwest view and at the near edge in the northeast view. Both use the reconstructed water courses, the 50 m elevation grid and 3× relief. [Inputs and commands](examples/ravenna-roman/SOURCE.md#camera-comparison)

![Roman-period rivers and lagoon seen from opposite sides of the Ravenna plain](docs/images/ravenna-roman-views.png)

## How the skill works

The agent selects settings from the request. The renderer reads actual elevation samples, applies masks, scale, offset and height units, and projects them onto a metric grid. Neighboring heights and ground distance give the direction and steepness of each slope. The chosen sun direction determines its brightness. Tiled rendering uses a one-pixel overlap for this calculation and then assembles the georeferenced raster. Water uses mapped water bodies, and the plain tint uses unexaggerated local and surrounding slopes.

Blender export samples the prepared heights into editable quads. A saved TopoForge scene can be mapped by tracing each pixel down to the mesh and then tracing toward the sun to check occlusion by other ridges. In a new model, select **TopoForge Map** and press **F12** to render its material from above. [Blender workflow](skills/topoforge/references/blender.md)

For QGIS Processing, run the following in the user project and add the returned adapter **folder** to the QGIS Processing Scripts folders. The adapter is created in `topoforge/qgis/`. A saved QGIS project uses its containing directory as the project root. Select PROJECT_DIR in the dialog for an unsaved project. Output and caches then follow the same project layout as the agent.

```bash
node "$HOME/.agents/skills/topoforge/scripts/topoforge.mjs" qgis-script
```

## Development checkout

| Directory | Purpose |
| --- | --- |
| `skills/topoforge/` | The only installable bundle. It contains the launcher in `scripts/`, engine in `src/topoforge/`, Blender and QGIS adapters in `integrations/`, and read-only assets, guides and uv metadata |
| `examples/yosemite/` | Three modern DEMs at nominal 10, 30 and 90 m, a 2021 water mask, render settings and checksums |
| `examples/ravenna-roman/` | Roman-period DEM and water mask for c. 100 CE, render settings and checksums |
| `docs/images/` | Lightweight previews and source credits |
| `tools/`, `tests/` | Developer checks, optional large-data preparation and regression tests |

From the checkout, try the miniature sample with the same launcher, or run the developer checks. The optional BEV 5 m preparation helper is under `tools/datasets/` and writes its verified 64 km crop to `topoforge/data/` in the caller project. Run it with the interpreter in the shared environment returned by `setup`.

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --target-crs EPSG:32611 --resolution 30 --resampling average --title-en "Yosemite Valley"
python3 -B tools/check.py
```

[Image credits](docs/image-sources.md) · [Maintainer guide](AGENTS.md)

## DEM downloads

Choose the **place and epoch** first. For bare ground, look for a digital terrain model (DTM). A digital surface model (DSM) can include trees and buildings. Grid spacing describes the horizontal distance between samples. Use the product's accuracy assessment for elevation uncertainty. Access information was checked on 2026-11-30.

### Modern terrain and bathymetry

| Product | Coverage and detail | Download or order |
| --- | --- | --- |
| Copernicus DEM GLO-30 / GLO-90 | Global land DSM, nominally 30 or 90 m, based mainly on 2011–2015 observations. The Hukou example uses GLO-30. | **Free.** Public AWS tiles are GeoTIFFs and allow anonymous access. [Tile guide](https://copernicus-dem-30m.s3.amazonaws.com/readme.html) · [Hukou source tile](https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_10_N36_00_E110_00_DEM/Copernicus_DSM_COG_10_N36_00_E110_00_DEM.tif) |
| NASA SRTMGL1 v3 | Radar elevations acquired in February 2000, about 56° S to 60° N. Sampling is 1 arc-second (about 30 m). | **Free, Earthdata Login.** Select a tile, download and unzip the HGT elevation file, then export it as GeoTIFF. [Earthdata tile search](https://search.earthdata.nasa.gov/search/granules?p=C2763266360-LPCLOUD) |
| JAXA AW3D30 | Global optical-stereo land DSM, about 30 m, based on 2006–2011 imagery. Select the DSM elevation raster. | **Free.** JAXA's download requires registration. OpenTopography also provides a bulk-download route for v3.2. [JAXA product and terms](https://eolp.jaxa.jp/research/ALOS_Global_DSM_dataset.html) · [OpenTopography downloads](https://portal.opentopography.org/datasetMetadata?otCollectionID=OT.112016.4326.2) |
| USGS 3DEP | Bare-earth elevation for the United States and its territories. About 10 m at 1/3 arc-second, with 1 m products in covered areas. | **Free, public domain.** Draw an area, select **Elevation Products (3DEP)** and download a DEM GeoTIFF. [The National Map Downloader](https://apps.nationalmap.gov/downloader/) |
| GEBCO | Modern global land and seafloor elevation on a 15 arc-second grid. Useful for maps that cross coastlines. | **Free.** Select a region and choose **Data GeoTIFF** for the elevation values. [Area download](https://download.gebco.net/) · [Global grids and terms](https://www.gebco.net/data-products/gridded-bathymetry-data) |
| Airbus 3D World DSM 5 / DTM 5 (WorldDEM Neo) | 5 m surface or terrain models. Choose DSM for the visible surface or DTM for bare ground. | **Paid, area order.** The distributor lists sample data and ordering options for both products. [Airbus ordering guide](https://space-solutions.airbus.com/resources/news/various/elevation-portal/) · [Samples and orders](https://docs.up42.com/data/worlddem-neo) |
| Vantor Vivid Terrain | High-resolution DSM and DTM. The 0.5 m products suit local sites where coverage is available. | **Paid, area order.** Select the elevation product for GeoTIFF delivery. [DSM sample download](https://console.up42.com/sample-data?sample=vivid-terrain-dsm) · [Product options and ordering](https://docs.up42.com/data/vivid-terrain) |

### Archaeological and geological reconstructions

For a historical city, choose a local surface reconstructed from dated evidence. For an ice-age coast or an ancient continent, choose the matching model time slice. When a historical map uses a present-day DEM for context, label it as a modern terrain basemap.

| Product | Time and coverage | Download or access |
| --- | --- | --- |
| Ravenna hinterland palaeoDEMs (Michele Abballe) | Local archaeological terrain in Italy at about 1000 BCE, 100 CE, 1200 CE and 1400 CE. Each period has its own elevation raster. | **Free, CC BY 4.0.** Choose the Roman-period elevation TIFF for the surface around 100 CE. [Roman GeoTIFF, about 348 MB](https://zenodo.org/records/14534157/files/Ravenna_hinterland_PalaeoDEM_Roman.tif?download=1) · [All periods and uncertainty files](https://zenodo.org/records/14534157) |
| PaleoMIST 1.0 (Evan Gowan) | Global palaeotopography for the past 80,000 years, at 2,500-year intervals. Includes 1° and 0.25° NetCDF grids. | **Free, CC BY 4.0.** Select the palaeotopography field and target time. The archive also contains ice thickness and sea-level change. [PANGAEA record](https://doi.pangaea.de/10.1594/PANGAEA.905800) · [Data ZIP, about 3.7 GB](https://hs.pangaea.de/Maps/Global_Ice_Sheets/Gowan_ice_reconstruction.zip) |
| PALEOMAP PaleoDEMs (Scotese & Wright) | Global land elevation and ocean depth from 540 million years ago to the present, typically at 5-million-year intervals. The 1° grids suit continental-scale maps. | **Free, CC BY 4.0.** The NetCDF ZIP contains numeric elevation grids by age. [1° data ZIP, about 9 MB](https://www.earthbyte.org/webdav/ftp/Data_Collections/Scotese_Wright_2018_PaleoDEM/Scotese_Wright_2018_Maps_1-88_1degX1deg_PaleoDEMS_nc.zip) · [Dataset, citation and 0.1° edition](https://zenodo.org/records/5460860) |
| Getech Globe | Commercial palaeogeography for the past 400 million years, including quantitative land elevation and bathymetry. | **Paid subscription.** Ask for the numerical grid for your stage and region, its spacing and the permitted export format. Existing subscribers can sign in. [Product and licensing enquiry](https://getech.com/getech-products/globe/) · [Subscriber sign-in](https://experience.arcgis.com/experience/86e7d55d49bc49e1b883aafc63b5088a) |

**Using a downloaded grid.** TopoForge reads a local GeoTIFF with a known CRS. For HGT or NetCDF, open the numeric elevation layer in QGIS, select the intended time slice if present, and export **Raw data** as GeoTIFF. Preserve the CRS, NoData and elevation units, including valid negative elevations offshore. Use `inspect` to check the exported grid before rendering.

For example, the 1° PALEOMAP file `Map23_PALEOMAP_1deg_Early_Cretaceous_100Ma.nc` stores elevations in `z`. It supplies longitude and latitude in degrees and omits an explicit CRS. Confirm the model’s coordinate convention before assigning a source CRS to the export. For a reconstruction, put the modeled epoch in `--title-en` (e.g. `Ravenna, c. 100 CE`) and carry the source attribution and dataset link into `--credit` and `--source-url`.

## License

The code and project documentation use the MIT License. The sample DEMs and their maps retain the terms of their data sources. USGS 3DEP data are in the public domain. Copernicus data retain their license and attribution. [MIT License](LICENSE) · [Chinese reference translation](LICENSE.zh-CN.md) · [USGS data](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [Copernicus data license](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

Michele Abballe’s Roman terrain and water reconstructions, the Austrian elevation sample and ESA WorldCover water masks use CC BY 4.0. [Ravenna sources and modifications](examples/ravenna-roman/SOURCE.md) · [Austrian elevation](https://doi.org/10.48677/2f9fe78a-eefb-43c2-8688-b5acfa0d132f) · [WorldCover](https://doi.org/10.5281/zenodo.7254221)

The default signature uses Allura by Robert Leuschke, bundled under the SIL Open Font License 1.1. [Allura source](https://github.com/googlefonts/allura/tree/38a78b41510a10b1129c50fa5177b642bd2b4a19) · [Font license](skills/topoforge/assets/fonts/OFL.txt)
