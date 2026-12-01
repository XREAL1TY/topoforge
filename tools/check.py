"""Prepare the shared test runtime, then run unittest with the caller's project scratch."""
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]


def main():
    if sys.argv[1:2] != ["--prepared"]:
        return subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), *sys.argv[1:]]).returncode
    sys.path.insert(0, str(ROOT / "skills/topoforge/src"))
    from topoforge.workspace import Workspace

    Workspace().configure()
    import unittest
    args = ["unittest", "discover", "-s", str(ROOT / "tests"), "-v", *sys.argv[2:]]
    return 0 if unittest.main(module=None, argv=args, exit=False).result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
