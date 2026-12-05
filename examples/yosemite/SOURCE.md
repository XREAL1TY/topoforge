# Yosemite Valley DEMs at three resolutions

English · [Simplified Chinese](SOURCE.zh-CN.md)

The three rasters cover eastern Yosemite Valley near Half Dome, California. Their centers are near 37.752° N, 119.565° W. Each was cropped from a public GeoTIFF on 2026-11-30 using a whole-pixel window. The crops retain their source elevations, coordinate systems, grid spacing and pixel registration. All elevations are in meters. [Local SHA-256 checksums](SHA256SUMS)

| File | Native grid and CRS | Crop window (column, row, width, height, zero-based) | Source tile |
| --- | --- | --- | --- |
| [yosemite-10m.tif](yosemite-10m.tif) | USGS 3DEP, 1/3 arc-second, NAD83 (EPSG:4269) | 4160, 2360, 1080, 648 | [USGS_13_n38w120_20250514](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/historical/n38w120/USGS_13_n38w120_20250514.tif) |
| [yosemite-30m.tif](yosemite-30m.tif) | Copernicus GLO-30, 1 arc-second, WGS 84 (EPSG:4326) | 1385, 785, 360, 216 | [Copernicus_DSM_COG_10_N37_00_W120_00_DEM](https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_10_N37_00_W120_00_DEM/Copernicus_DSM_COG_10_N37_00_W120_00_DEM.tif) |
| [yosemite-90m.tif](yosemite-90m.tif) | Copernicus GLO-90, 3 arc-seconds, WGS 84 (EPSG:4326) | 462, 262, 120, 72 | [Copernicus_DSM_COG_30_N37_00_W120_00_DEM](https://copernicus-dem-90m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_30_N37_00_W120_00_DEM/Copernicus_DSM_COG_30_N37_00_W120_00_DEM.tif) |

The Copernicus bounds are approximately −119.615417°, 37.722083°, −119.515417°, 37.782083° in west, south, east, north order. The USGS crop is offset by about 0.000046° to the east and south on its native grid. The 10, 30 and 90 m labels refer to nominal horizontal sampling. The USGS product measures bare-earth elevation. The Copernicus products represent the surface. [USGS product description](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [Copernicus product description](https://copernicus-dem-30m.s3.amazonaws.com/readme.html)

## Water along the Merced River

![Pale blue marks sections of the Merced River on the 10 m terrain map](../../docs/images/yosemite-water.png)

Blue marks pixels classified as permanent water by ESA WorldCover 2021 v200. Narrow reaches appear in segments at this scale. The local mask is a native WGS 84 crop of tile `N36W120`, starting at column 4615 and row 14615, with 1201 columns and 721 rows. Class 80 becomes `1`, other valid classes become `0`, and `255` is reserved for unknown coverage. [Offline mask](yosemite-water-2021.tif) · [Source tile](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36W120_Map.tif) · [WorldCover data and license](https://doi.org/10.5281/zenodo.7254221)

![The same river reach with water tint at 10, 30 and 90 m](../../docs/images/yosemite-water-grids.png)

All three panels show the same 2.88 × 1.92 km reach in EPSG:32611, from (270900, 4179200) to (273780, 4181120) metres. Each uses its corresponding DEM and the same 2021 mask, sampled by nearest neighbour. Fewer pixels pick up the narrow river at 90 m. Run from the checkout root to reproduce the full maps with the bundled data. [Render settings](water.json)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-30m.tif --config examples/yosemite/water.json --resolution 30
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-90m.tif --config examples/yosemite/water.json --resolution 90
```

## Comparison from one high-resolution source

The comparison uses only `yosemite-10m.tif` (USGS 3DEP). It averages that DEM onto 10, 30 and 90 m grids in EPSG:32611, then shades all three with 2× relief and light at 315°/45°. Each panel shows the projected rectangle from (273813.16, 4179273.86) to (277593.16, 4181973.86), in meters. To render another grid size from this source, change `--resolution` in the command below. [Same-source comparison](display-comparison.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --target-crs EPSG:32611 --resolution 30 --resampling average --z-factor 2 --long-edge 1600 --title-en "Yosemite Valley"
```

## Camera comparison

Both cameras look down at 35° with the same sun (315°/45°), 2× relief and 2021 water mask. The left panel looks from the southwest, the right from the northeast. The two clean images share the same crop and display scale in the gallery. [Camera comparison](../../docs/images/yosemite-views.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json --out outputs/yosemite-views --view 225 35 --blender
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/water.json --out outputs/yosemite-views --view 45 35
```

## Custom elevation style

The preset colors the 10 m USGS grid at 1,200, 1,550, 1,950, 2,200 and 2,400 m. The gallery compares the annotated PNGs with the same northwest sun and 2× relief. It uses the included serif and mono font families and the Allura signature. Change a height, HEX color or font in the preset and rerun either edition. [Preset](elevation-style.json) · [Comparison](../../docs/images/yosemite-elevation-styles.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/elevation-style.json --color-mode linear --out outputs/yosemite-styles
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --config examples/yosemite/elevation-style.json --color-mode bands --out outputs/yosemite-styles
```

## Data licenses

The 10 m data are from the U.S. Geological Survey 3D Elevation Program (3DEP) and are in the public domain. [USGS catalog record](https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3)

The cropped, reclassified water mask uses CC BY 4.0. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. [License](https://creativecommons.org/licenses/by/4.0/)

The 30 m and 90 m crops and their derivatives use the Copernicus DEM license. Each product has its own attribution. [License and attribution requirements](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30 or the Copernicus WorldDEM-90.
