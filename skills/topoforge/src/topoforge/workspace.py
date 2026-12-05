"""Resolve writable locations against the calling project before loading any GIS libraries."""

import json
import os
import tempfile
from pathlib import Path

from .options import RESOURCE_OPTIONS


BUNDLE = Path(__file__).resolve().parents[2]
LAYOUT = json.loads((BUNDLE / "project-layout.json").read_text(encoding="utf-8"))


def skill_library(path):
    return any(p.name.casefold() == "skills" and p.parent.name.casefold() in (".agents", ".codex")
               for p in (path, *path.parents))


class Workspace:
    def __init__(self, root=None):
        self.root = Path(root or Path.cwd()).resolve()
        self.protected = (BUNDLE.parent if BUNDLE.parent.name == "skills" else BUNDLE,
                          (Path.home() / ".agents/skills").resolve(), (Path.home() / ".codex/skills").resolve())
        self._user_project(self.root)
        self.work = self.root / LAYOUT["directory"]
        if self.work.is_symlink() or (self.work.exists() and not self.work.is_dir()):
            raise ValueError(f"Expected a project directory at {self.work}, found a file or link.")
        self.cache = self.checked(LAYOUT["cache"])
        self.scratch = self.checked(LAYOUT["scratch"])
        self.reserved = tuple(self.checked(p) for p in (Path(LAYOUT["cache"]).parts[0], LAYOUT["scratch"],
                                                        Path(LAYOUT["adapter"]).parent))

    def _user_project(self, path):
        if skill_library(path) or any(path.is_relative_to(p) for p in self.protected):
            raise ValueError(f"Choose a user project outside the skill library: {path}")

    def checked(self, path):
        original = Path(path).expanduser()
        if not original.is_absolute():
            original = self.work / original
        target = original.resolve()
        if not target.is_relative_to(self.work):
            raise ValueError(f"Output must stay inside {self.work}: {original}")
        self._user_project(original)
        self._user_project(target)
        return target

    def output(self, value=None):
        path = Path(value if value is not None else LAYOUT["output"]).expanduser()
        if not path.is_absolute() and path.parts and os.path.normcase(path.parts[0]) == LAYOUT["directory"]:
            path = self.root / path
        target = self.checked(path)
        if any(target.is_relative_to(p) for p in self.reserved):
            raise ValueError(f"Choose an output outside cache, tmp and qgis: {target}")
        return target

    def relative_config(self, settings, anchor):
        """Keep local resource identities stable when the whole project moves."""
        result = settings.copy()
        for name in RESOURCE_OPTIONS:
            if settings.get(name) and Path(settings[name]).is_relative_to(self.root):
                result[name] = Path(os.path.relpath(settings[name], anchor)).as_posix()
        return result

    def check_tree(self, folder):
        """Edition and render-cache children are our own files. Validate links before reuse or repair."""
        root = self.checked(folder)
        if not root.is_dir():
            return
        for directory, dirs, files in os.walk(root, followlinks=False):
            for name in dirs + files:
                item = Path(directory) / name
                if item.is_symlink():
                    raise ValueError(f"Unexpected symbolic link in managed render data: {item}")

    def configure(self):
        paths = {key: self.checked(leaf) for key, leaf in LAYOUT["projectEnvironment"].items()}
        for key, path in paths.items():
            path.mkdir(parents=True, exist_ok=True)
            os.environ[key] = str(path)
        os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", MPL_IGNORE_SYSTEM_FONTS="1")
        for key in ("PYTHONPYCACHEPREFIX", "CPL_LOG"):
            os.environ.pop(key, None)
        tempfile.tempdir = str(paths["TMPDIR"])
