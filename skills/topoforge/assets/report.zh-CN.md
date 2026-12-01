# {cfg[title]}

[English](report.md) · 简体中文

{source_note}输入网格范围为 {source_bounds}（{info[crs]}），栅格为 {info[width]} × {info[height]} 像元，原网格像元大小为 {source_pixels}（源坐标系单位）。

高程单位为 {unit}（{unit_note}），波段比例系数为 {info[scale]:g}，偏移量为 {info[offset]:g}。输入有效高程为 {target[source_range_m][0]:.2f} 至 {target[source_range_m][1]:.2f} 米。

输出采用 {target[crs]}，范围为 {target_bounds}，宽 {target[width]}、高 {target[height]} 像元。西、南、东、北四界换算为经纬度后为 {wgs84_bounds}。投影像元尺寸为 {target_pixels} 米。图心处每个像元的实际地面范围约为宽 {target[ground_pixel_m][0]:.2f} 米、高 {target[ground_pixel_m][1]:.2f} 米。

{method}制图采用 {cfg[z_factor]:g} 倍垂直夸张，光源方位 {cfg[azimuth]:g}°（自格网北顺时针），高度角 {cfg[altitude]:g}°。全图共用灰度端点 {cfg[shadow]}–{cfg[highlight]} 和 γ={cfg[gamma]:g}。

共拼接 {count} 块，覆盖 {stats[valid_pixels]:,} 个有效像元（{coverage:.2f}%）。实际灰度范围为 {stats[gray_range][0]}–{stats[gray_range][1]}。

## 使用成果

在 QGIS 中加载 `white-model.tif`，同目录的 `white-model.qml` 提供固定灰度样式。三个 RGB 波段存储相同的亮度，0 表示缺测。原始海拔可从源 DEM 查询。

本次导出的纯地形图和标注图为 {image_files}。

纯地形图的地图区域为 {images[clean_size][0]} × {images[clean_size][1]} 像素，标注版使用同一底图，连同底栏为 {images[annotated_size][0]} × {images[annotated_size][1]} 像素。图心经纬度并排放在英文地名 {images[title_en]} 正下方。渲染参数分两行显示为“Relief {cfg[z_factor]:g}X”和“Light {cfg[azimuth]:g}°/{cfg[altitude]:g}°”，数值用黑色粗体。光照的两个角依次为方位角和高度角。参数右侧的独立比例尺对应图心地面距离 {scale[length_m]:g} 米。分割线右侧为独立的手写体 {images[wordmark]} 字标。`config.json` 可直接作为下次运行的配置。
