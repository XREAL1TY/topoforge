# Yosemite Valley DEMs at three resolutions

English · [Simplified Chinese](SOURCE.zh-CN.md)

The three rasters cover eastern Yosemite Valley near Half Dome, California. Their centers are near 37.752° N, 119.565° W. Each was cropped from a public GeoTIFF on 2026-11-30 using a whole-pixel window. The crops retain their source elevations, coordinate systems, grid spacing and pixel registration. All elevations are in meters. [Local SHA-256 checksums](SHA256SUMS)

| File | Native grid and CRS | Crop window (column, row, width, height, zero-based) | Source tile |
| --- | --- | --- | --- |
| [yosemite-10m.tif](yosemite-10m.tif) | USGS 3DEP, 1/3 arc-second, NAD83 (EPSG:4269) | 4160, 2360, 1080, 648 | [USGS_13_n38w120_20250514](https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/historical/n38w120/USGS_13_n38w120_20250514.tif) |
| [yosemite-30m.tif](yosemite-30m.tif) | Copernicus GLO-30, 1 arc-second, WGS 84 (EPSG:4326) | 1385, 785, 360, 216 | [Copernicus_DSM_COG_10_N37_00_W120_00_DEM](https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_10_N37_00_W120_00_DEM/Copernicus_DSM_COG_10_N37_00_W120_00_DEM.tif) |
| [yosemite-90m.tif](yosemite-90m.tif) | Copernicus GLO-90, 3 arc-seconds, WGS 84 (EPSG:4326) | 462, 262, 120, 72 | [Copernicus_DSM_COG_30_N37_00_W120_00_DEM](https://copernicus-dem-90m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_30_N37_00_W120_00_DEM/Copernicus_DSM_COG_30_N37_00_W120_00_DEM.tif) |

The Copernicus bounds are approximately −119.615417°, 37.722083°, −119.515417°, 37.782083° in west, south, east, north order. The USGS crop is offset by about 0.000046° to the east and south on its native grid. The 10, 30 and 90 m labels refer to nominal horizontal sampling. The USGS product measures bare-earth elevation. The Copernicus products represent the surface. [USGS product description](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [Copernicus product description](https://copernicus-dem-30m.s3.amazonaws.com/readme.html)

## Comparison from one high-resolution source

The comparison uses only `yosemite-10m.tif` (USGS 3DEP). It averages that DEM onto 10, 30 and 90 m grids in EPSG:32611, then shades all three with 2× relief and light at 315°/45°. Each panel shows the projected rectangle from (273813.16, 4179273.86) to (277593.16, 4181973.86), in meters. To render another grid size from this source, change `--resolution` in the command below. [Same-source comparison](display-comparison.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/yosemite/yosemite-10m.tif --target-crs EPSG:32611 --resolution 30 --resampling average --z-factor 2 --long-edge 1600 --title-en "Yosemite Valley"
```

## Data licenses

The 10 m data are from the U.S. Geological Survey 3D Elevation Program (3DEP) and are in the public domain. [USGS catalog record](https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3)

The 30 m and 90 m crops and their derivatives use the Copernicus DEM license. Each product has its own attribution. [License and attribution requirements](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)

produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30 or the Copernicus WorldDEM-90.
