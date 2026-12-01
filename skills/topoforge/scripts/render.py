"""Python backend of the project-local launcher. Also accepts a pre-provisioned interpreter."""

import sys
sys.dont_write_bytecode = True  # Protect a read-only skill even when called directly with python.

import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from topoforge.options import parse_cli
from topoforge.workspace import Workspace


def main():
    args = parse_cli()
    start = time.monotonic()
    try:
        workspace = Workspace()
        if args.action != "inspect":
            args.out = workspace.output(args.out)
        workspace.configure()
    except (OSError, RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    try:
        import rasterio as rio
        from pyproj.exceptions import ProjError
        if args.action == "inspect":
            from topoforge.terrain import inspect_dem
        else:
            from topoforge.pipeline import render
    except ModuleNotFoundError as exc:
        print(f"Cannot load {exc.name!r}. From your project run node <skill>/scripts/topoforge.mjs setup.", file=sys.stderr)
        return 1
    try:
        with rio.Env(GDAL_CACHEMAX=192 * 1024 ** 2):
            if args.action == "inspect":
                with rio.open(args.dem.expanduser()) as source:
                    result = inspect_dem(source, args.band)
            else:
                result = render(args, workspace)
                result["elapsed_seconds"] = round(time.monotonic() - start, 2)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, rio.errors.RasterioError, ProjError) as exc:
        print(f"地形白模处理失败。{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("已中断。使用同一输出目录再次运行可复用已完成的分块。", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
