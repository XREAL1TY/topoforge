# {images[title_en]}

English · [Simplified Chinese](report.zh-CN.md)

{source_note}The input grid bounds are {source_bounds} in {info[crs]}. The grid has {info[width]} × {info[height]} pixels with a pixel size of {source_pixels} in source CRS units.

The elevation unit is {unit} ({unit_note}). The band scale is {info[scale]:g} and the offset is {info[offset]:g}. Valid source elevations range from {target[source_range_m][0]:.2f} to {target[source_range_m][1]:.2f} m.

The output uses {target[crs]} and covers {target_bounds}. Its grid has {target[width]} × {target[height]} pixels. The geographic bounds are {wgs84_bounds} in west, south, east, north order. The projected pixel size is {target_pixels} m. At the map center, one pixel covers a ground area approximately {target[ground_pixel_m][0]:.2f} m wide and {target[ground_pixel_m][1]:.2f} m high.

{method}The map uses {cfg[z_factor]:g}× vertical exaggeration, a sun azimuth of {cfg[azimuth]:g}° clockwise from grid north and a light altitude of {cfg[altitude]:g}°. All tiles use grayscale endpoints {cfg[shadow]}–{cfg[highlight]} and gamma {cfg[gamma]:g}.

The mosaic contains {count} tiles and {stats[valid_pixels]:,} valid pixels ({coverage:.2f}% of the output). Rendered brightness ranges from {stats[gray_range][0]} to {stats[gray_range][1]}.

## Using the outputs

Open `white-model.tif` in QGIS with the adjacent `white-model.qml` style. All three RGB channels store the same brightness, with 0 reserved for missing data. The source DEM supplies the original elevations.

The clean and annotated files are {image_files}.

The clean terrain image is {images[clean_size][0]} × {images[clean_size][1]} pixels. The annotated layout uses the same map and a {images[annotated_size][0]} × {images[annotated_size][1]} pixel canvas including the footer. The center coordinates appear directly below “{images[title_en]}”. The two settings read “Relief {cfg[z_factor]:g}X” and “Light {cfg[azimuth]:g}°/{cfg[altitude]:g}°” on separate rows with bold values. The light angles are azimuth and altitude, in that order. The scale bar to the right of these settings represents {scale[length_m]:g} m at the map center. The handwritten {images[wordmark]} signature occupies the right side of the divider. Reuse `config.json` to render with the same settings.
