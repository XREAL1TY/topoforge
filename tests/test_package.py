"""Check the distributable skill and public examples without relying on a personal install."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/topoforge"


def node_for_account(base, account):
    """Isolate Node's personal skill lookup without writing to the real user's library."""
    shim = base / "account.cjs"
    shim.write_text("require('node:os').homedir = () => " + json.dumps(str(account)) +
                    "; require('node:module').syncBuiltinESMExports();", encoding="utf-8")
    return ["node", "--require", str(shim)]


class PackageTests(unittest.TestCase):
    def test_copied_skill_runs_from_an_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            install = Path(temp) / "Test account" / ".agents" / "skills" / "topoforge"
            project = Path(temp) / "Survey project"
            project.mkdir()
            shutil.copytree(SKILL, install)
            def snapshot():
                return {p.relative_to(install): (p.stat().st_size, p.stat().st_mtime_ns) for p in install.rglob("*")}
            original = snapshot()
            env = dict(os.environ)
            env.pop("PYTHONDONTWRITEBYTECODE", None)
            runner = str(install / "scripts/render.py")
            for flag in ("--help", "--help-zh"):
                help_text = subprocess.check_output([sys.executable, "-S", runner, "render", flag], cwd=project, text=True, env=env)
                self.assertIn("--water-plains", help_text)
            shutil.copyfile(ROOT / "examples/yosemite/yosemite-90m.tif", project / "sample.tif")
            shutil.copyfile(install / "assets/fonts/Allura-Regular.ttf", project / "Map Lettering.ttf")
            cmd = [sys.executable, runner, "render", "sample.tif", "--font", "Map Lettering.ttf", "--title-en", "Test Valley",
                   "--long-edge", "640"]
            proc = subprocess.run(cmd, cwd=project, check=True, capture_output=True, text=True, env=env)
            result = json.loads(proc.stdout)
            folder = Path(result["directory"])
            self.assertEqual(folder.parent, (project / "topoforge/outputs").resolve())
            self.assertTrue((project / "topoforge/cache/render/render.lock").is_file())
            for name in result["exports"]["png"].values():
                self.assertTrue((folder / name).is_file())
            self.assertTrue((folder / "report.zh-CN.md").is_file())
            reused = subprocess.run(cmd + ["--config", str(folder / "config.json")], cwd=project, check=True,
                                    capture_output=True, text=True)
            self.assertEqual(json.loads(reused.stdout)["status"], "existing")
            custom = subprocess.run(cmd + ["--out", "figures"], cwd=project, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(custom.stdout)["tiles_reused"], 9)
            self.assertEqual(Path(json.loads(custom.stdout)["directory"]).parent, (project / "topoforge/figures").resolve())
            explicit = subprocess.run(cmd + ["--out", "topoforge/figures"], cwd=project, check=True,
                                      capture_output=True, text=True)
            self.assertEqual(json.loads(explicit.stdout)["directory"], json.loads(custom.stdout)["directory"])
            self.assertEqual(json.loads(explicit.stdout)["status"], "existing")
            self.assertEqual({p.name for p in project.iterdir()}, {"sample.tif", "Map Lettering.ttf", "topoforge"})
            saved = (folder / "config.json").relative_to(project.resolve())
            self.assertFalse(Path(json.loads((project / saved).read_text())["font"]).is_absolute())
            renamed = project.with_name("Moved survey")
            project.rename(renamed)
            replay = subprocess.run([sys.executable, runner, "render", "sample.tif", "--config", str(saved)],
                                    cwd=renamed, check=True, capture_output=True, text=True, env=env)
            self.assertEqual(json.loads(replay.stdout)["status"], "existing")
            self.assertEqual(snapshot(), original)

    def test_bilingual_guides_and_local_links_are_portable(self):
        package_docs = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]
        repo_docs = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "docs/image-sources.md",
                     *sorted((ROOT / "examples").glob("*/SOURCE.md"))]
        for original in package_docs + repo_docs:
            if original.name.endswith(".zh-CN.md"):
                continue
            chinese = original.with_suffix(".zh-CN.md")
            en, zh = original.read_text(encoding="utf-8"), chinese.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"```bash\n(.*?)```", en, re.S),
                             re.findall(r"```bash\n(.*?)```", zh, re.S), original)
            base = SKILL if original in package_docs else ROOT
            for file, contents in ((original, en), (chinese, zh)):
                for link in re.findall(r"\]\(([^)]+)\)", contents):
                    target = urlsplit(link.strip("<>"))
                    if target.scheme or not target.path:
                        continue
                    path = (file.parent / unquote(target.path)).resolve()
                    self.assertTrue(path.is_relative_to(base) and path.exists(), (file, link))

    def test_two_projects_share_only_locked_dependencies(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            account = base / "Test account"
            install = account / ".agents/skills/topoforge"
            shutil.copytree(SKILL, install)
            layout = json.loads((install / "project-layout.json").read_text())
            node = node_for_account(base, account)
            launcher = [*node, str(install / "scripts/topoforge.mjs")]
            keys = [*layout["dependencies"]["environment"], *layout["projectEnvironment"]]
            # The stub records the exact uv environment and cwd without downloading anything.
            stub = ("import json, os, sys\nfrom pathlib import Path\n"
                    f"Path('probe.json').write_text(json.dumps([sys.argv[1:], {{k:os.getenv(k) for k in {keys!r}}}]))\n")
            env = dict(os.environ, TOPOFORGE_UV=sys.executable, UV_CACHE_DIR=str(base), MPLCONFIGDIR=str(base))
            locations = []
            for name in ("First project", "Second project"):
                project = base / name
                project.mkdir()
                for cmd in ("sync", "run"):
                    (project / cmd).write_text(stub)
                setup = subprocess.run([*launcher, "setup"], cwd=project, check=True, capture_output=True, text=True, env=env)
                self.assertFalse((project / "topoforge").exists())
                args, sync = json.loads((project / "probe.json").read_text())
                self.assertIn("--locked", args)
                self.assertEqual(Path(args[args.index("--project") + 1]), install)
                venv = Path(json.loads(setup.stdout)["environment"])
                self.assertTrue(venv.is_relative_to(install / ".runtime/venvs"))
                locations.append(venv)
                self.assertTrue(Path(sync["TMPDIR"]).is_relative_to(install / ".runtime"))
                subprocess.run([*launcher, "render", "input.tif"], cwd=project, check=True, capture_output=True, env=env)
                args, active = json.loads((project / "probe.json").read_text())
                for key in layout["dependencies"]["environment"]:
                    self.assertEqual(active[key], sync[key])
                    self.assertTrue(Path(active[key]).is_relative_to(install / ".runtime"))
                # uv's own temporary locks must be the same in both cold-starting projects.
                self.assertEqual(active["TMPDIR"], sync["TMPDIR"])
                probe = ("import json, os, sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); "
                         "from topoforge.workspace import Workspace; Workspace().configure(); "
                         f"print(json.dumps({{k:os.environ[k] for k in {list(layout['projectEnvironment'])!r}}}))")
                mapped = json.loads(subprocess.check_output([sys.executable, "-B", "-c", probe, str(install / "src")],
                                                           cwd=project, env=dict(env, **active), text=True))
                for key, leaf in layout["projectEnvironment"].items():
                    self.assertEqual(Path(mapped[key]), project / "topoforge" / leaf)
                layer = subprocess.run([*launcher, "qgis-script"], cwd=project, check=True, capture_output=True, text=True)
                dest = Path(json.loads(layer.stdout)["adapter"])
                self.assertEqual(dest, project / "topoforge/qgis/dem_white_model.py")
                self.assertEqual(dest.read_bytes(), (install / "integrations/qgis/dem_white_model.py").read_bytes())
                dest.write_text("# a local edit")
                conflict = subprocess.run([*launcher, "qgis-script"], cwd=project, capture_output=True, text=True)
                self.assertNotEqual(conflict.returncode, 0)
                self.assertEqual(dest.read_text(), "# a local edit")
            self.assertEqual(locations[0], locations[1])
            # A repository-specific installation must still use the one personal environment.
            scoped = project / ".agents/skills/topoforge"
            shutil.copytree(SKILL, scoped)
            checkout = subprocess.check_output([*node, str(scoped / "scripts/topoforge.mjs"), "setup"],
                                               cwd=project, env=env, text=True)
            self.assertEqual(Path(json.loads(checkout)["environment"]), venv)
            self.assertFalse((scoped / ".runtime").exists())
            with (install / "uv.lock").open("a", encoding="utf-8") as lock:
                lock.write("\n# changed lock for the recording stub\n")
            changed = subprocess.check_output([*launcher, "setup"], cwd=project, env=env, text=True)
            self.assertNotEqual(Path(json.loads(changed)["environment"]), venv)
            self.assertFalse((project / ".topoforge").exists())

    def test_shared_runtime_refuses_links_outside_its_dependency_store(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            account, project = base / "User", base / "Project"
            project.mkdir()
            install = account / ".agents/skills/topoforge"
            shutil.copytree(SKILL, install)
            shared = install / ".runtime"
            node = node_for_account(base, account)
            def rejected():
                proc = subprocess.run([*node, str(install / "scripts/topoforge.mjs"), "setup"], cwd=project,
                                      env=dict(os.environ, TOPOFORGE_UV="missing-uv"), capture_output=True, text=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("Cannot start uv", proc.stderr)
                self.assertEqual(list(project.iterdir()), [])
            try:
                shared.symlink_to(project, target_is_directory=True)
            except OSError:
                self.skipTest("Directory symlinks are not available for this user.")
            rejected()
            shared.unlink()
            shared.mkdir()
            (shared / "uv-cache").symlink_to(project, target_is_directory=True)
            rejected()

    def test_project_boundary_covers_python_and_node_entry_points(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "Other project"
            project.mkdir()
            install = root / "Test home/.agents/skills/topoforge"
            shutil.copytree(SKILL, install)
            (project / "data.tif").write_bytes(b"the boundary is checked before input")
            for command in ([sys.executable, str(install / "scripts/render.py")],
                            ["node", str(install / "scripts/topoforge.mjs")]):
                for cwd, out in ((project, "../elsewhere"), (project, str(install / "maps")),
                                 (project, "cache/owned"), (project, "tmp/maps"), (project, str(project / "outside")),
                                 (project, "topoforge/../outside"), (install, "maps")):
                    p = subprocess.run([*command, "render", "data.tif", "--out", out], cwd=cwd,
                                       capture_output=True, text=True, env=dict(os.environ, TOPOFORGE_UV="missing-uv"))
                    self.assertNotEqual(p.returncode, 0)
                    self.assertNotIn("Cannot start uv", p.stderr)
            self.assertFalse((root / "elsewhere").exists())
            self.assertFalse((project / "elsewhere").exists())
            self.assertFalse((install / "topoforge").exists())
            self.assertFalse((install / "maps").exists())
            try:
                (project / "topoforge").symlink_to(install, target_is_directory=True)
            except OSError:
                return  # Some Windows accounts cannot create directory symlinks.
            for command in ([sys.executable, str(install / "scripts/render.py")],
                            ["node", str(install / "scripts/topoforge.mjs")]):
                p = subprocess.run([*command, "inspect", "data.tif"], cwd=project, capture_output=True, text=True)
                self.assertNotEqual(p.returncode, 0)
            self.assertFalse((install / "cache").exists())

    def test_sample_preparation_rejects_an_unrelated_cached_grid(self):
        with tempfile.TemporaryDirectory() as temp:
            sample = Path(temp)
            (sample / "topoforge/data").mkdir(parents=True)
            script = ROOT / "tools/datasets/prepare_salzkammergut.py"
            target = sample / "topoforge/data/salzkammergut-5m.tif"
            shutil.copyfile(ROOT / "examples/yosemite/yosemite-90m.tif", target)
            before = target.read_bytes()
            proc = subprocess.run([sys.executable, str(script)], cwd=sample, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("Unexpected elevation grid", proc.stderr)
            self.assertEqual(target.read_bytes(), before)
