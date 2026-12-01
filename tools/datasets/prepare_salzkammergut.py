"""Download the 64 km Salzkammergut window of BEV's native 5 m elevation grid."""

import sys
sys.dont_write_bytecode = True

import hashlib
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/topoforge/src"))
from topoforge.workspace import LAYOUT, Workspace


SOURCE = "https://data.bev.gv.at/download/DGM/Hoehenraster/DGM_R5.tif"
RECORD = "https://doi.org/10.48677/2f9fe78a-eefb-43c2-8688-b5acfa0d132f"
PIXEL_SHA256 = "d294f9d3a6418914b5e5e59e52f7c5c79ac69651af51307812073a891c4eff43"


def check_pixels(src, region, dst=None):
    """Hash native sample values in row order, independent of TIFF compression."""
    from rasterio.windows import Window

    digest = hashlib.sha256()
    for row in range(0, region.height, 256):
        height = min(256, region.height - row)
        window = Window(region.col_off, region.row_off + row, region.width, height)
        values = src.read(1, window=window)
        digest.update(values.astype("<f4", copy=False).tobytes())
        if dst is not None:
            dst.write(values, 1, window=Window(0, row, region.width, height))
            if (row // 256 + 1) % 10 == 0:
                print(f"{row + height:,} / {region.height:,} rows", flush=True)
    if digest.hexdigest() != PIXEL_SHA256:
        raise ValueError(f"Elevation values differ from the documented BEV crop in {src.name}.")


def main():
    workspace = Workspace()
    workspace.configure()
    dest = workspace.checked(Path(LAYOUT["data"]) / "salzkammergut-5m.tif")
    import rasterio as rio
    from rasterio.windows import Window

    region = Window(58112, 26880, 12800, 12800)
    source_grid = rio.Affine(5, 0, 99997.5, 0, -5, 600002.5)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        with rio.open(dest) as src:
            expected = rio.windows.transform(region, source_grid)
            if (src.crs is None or src.crs.to_epsg() != 31287 or not src.transform.almost_equals(expected)
                    or src.shape != (region.height, region.width) or src.dtypes != ("float32",)
                    or src.units != ("m",) or src.nodata != 0):
                raise ValueError(f"Unexpected elevation grid in {dest}. Move the file to download a fresh sample.")
            check_pixels(src, Window(0, 0, src.width, src.height))
        print(dest)
        return
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp, rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_TIMEOUT="90",
        GDAL_CACHEMAX=128 * 1024**2
    ), rio.open(SOURCE) as src:
        if src.crs.to_epsg() != 31287 or not src.transform.almost_equals(source_grid):
            raise ValueError("The published BEV grid has changed. Check the crop window before continuing.")
        out = Path(temp) / dest.name
        profile = dict(driver="GTiff", count=1, dtype=src.dtypes[0], nodata=src.nodata, crs=src.crs,
                       width=region.width, height=region.height, transform=src.window_transform(region),
                       tiled=True, blockxsize=256, blockysize=256, compress="deflate", predictor=3)
        with rio.open(out, "w", **profile) as dst:
            check_pixels(src, region, dst)
            dst.set_band_unit(1, "m")
            dst.update_tags(AREA_OR_POINT=src.tags().get("AREA_OR_POINT", "Point"), SOURCE_URL=RECORD,
                            TIFFTAG_COPYRIGHT="Elevation: BEV, Digitales Geländehöhenmodell, 2022 edition. CC BY 4.0.")
        out.rename(dest)
    print(dest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
