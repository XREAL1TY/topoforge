# Ravenna hinterland, c. 100 CE

English · [Simplified Chinese](SOURCE.zh-CN.md)

This offline example covers 36 × 27 km of the plain inland of Ravenna, Italy. Pale blue follows reconstructed Roman river courses and the lagoon in the northeast. Each river is drawn as a one-cell line. Its width on the map is symbolic. The ground surface and water features come from Michele Abballe’s geoarchaeological reconstructions. [Research and methods](https://doi.org/10.5334/joad.148)

![Reconstructed rivers crossing the Roman plain and a lagoon in the northeast](../../docs/images/ravenna-roman-water.png)

Run from the checkout root. The preset reads the water mask next to it, so the map can be rendered offline after the shared runtime is installed.

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json
```

## Camera comparison

The two camera positions are 180° apart, both at 35° elevation above the horizon. The same Roman river and lagoon mask sits on the 3× terrain under a fixed 315°/45° sun. The two panels share a crop and display scale. [Camera comparison](../../docs/images/ravenna-roman-views.png)

```bash
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json --out outputs/ravenna-roman-views --view 225 35 --blender
node skills/topoforge/scripts/topoforge.mjs render examples/ravenna-roman/ravenna-roman-50m.tif --config examples/ravenna-roman/water.json --out outputs/ravenna-roman-views --view 45 35
```

## Data and extent

| File | How it was prepared |
| --- | --- |
| [Roman DEM](ravenna-roman-50m.tif) | Cropped `Ravenna_hinterland_PalaeoDEM_Roman.tif` and averaged valid elevations from the approximately 10 m source onto a 50 m grid. Values are metres and retain negative elevations. [Source DEM](https://doi.org/10.5281/zenodo.14534157) |
| [Roman water mask](ravenna-roman-water.tif) | Selected `Cronologia = 'Roman period'` from both GeoPackages. Rasterized active river lines (`historical_rivers`, `Tipologia = 0`) and lagoon polygons (`historicalwetlands`, `Tipologia = 5`) onto the DEM grid. [River reconstruction](https://doi.org/10.5281/zenodo.8043244) · [Wetland reconstruction](https://doi.org/10.5281/zenodo.8043222) |

Both files use ETRS89 / UTM zone 32N (EPSG:25832), with 720 columns and 540 rows. The west, south, east and north edges in metres are 718000, 4900000, 754000 and 4927000. Polygon cells use their centres. River centre lines take priority where features overlap. [Render settings](water.json) · [File checksums](SHA256SUMS)

The mask stores `1` for mapped rivers and lagoons and `0` for the remaining background. Marsh/swamp polygons (`Tipologia = 4`) are `255`, the unknown class, wherever no river or lagoon is mapped. The model interpolates ground elevations between archaeological observations. The water features are dated by period, so an individual channel’s position is approximate.

Michele Abballe released all three datasets under CC BY 4.0. TopoForge cropped and averaged the elevations, selected and rasterized the period features, and colored the preview. [License](https://creativecommons.org/licenses/by/4.0/)
