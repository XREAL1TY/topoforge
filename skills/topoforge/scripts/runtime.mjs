// Path policy and uv entry shared by the user launcher and the repository checks.
import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, readFileSync, realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const bundle = realpathSync(fileURLToPath(new URL('../', import.meta.url)));
export const layout = JSON.parse(readFileSync(path.join(bundle, 'project-layout.json'), 'utf8'));

function within(root, value) {
  const relative = path.relative(root, value);
  return relative === '' || (relative !== '..' && !relative.startsWith('..' + path.sep) && !path.isAbsolute(relative));
}

function canonical(value) {
  if (existsSync(value)) return realpathSync(value);
  if (lstatSync(value, { throwIfNoEntry: false })?.isSymbolicLink()) throw new Error(`Broken directory link: ${value}`);
  return path.join(canonical(path.dirname(value)), path.basename(value));
}

function directoryAt(parent, name) {
  const root = path.join(canonical(parent), name);
  const info = lstatSync(root, { throwIfNoEntry: false });
  if (info && !info.isDirectory()) throw new Error(`Expected a directory at ${root}; found a file or link.`);
  return root;
}

function inside(root, value) {
  const target = canonical(path.resolve(root, value));
  if (!within(root, target)) throw new Error(`Writable path must stay inside ${root}: ${value}`);
  return target;
}

export function projectPaths(cwd = process.cwd()) {
  const root = realpathSync(cwd);
  const personal = ['.agents', '.codex'].map(name => canonical(path.join(homedir(), name, 'skills')));
  const installed = path.basename(path.dirname(bundle)) === 'skills' ? path.dirname(bundle) : bundle;
  function protect(target) {
    if ([installed, ...personal].some(dir => within(dir, target)) ||
        /(?:^|[\\/])\.(?:agents|codex)[\\/]skills(?:[\\/]|$)/i.test(target)) {
      throw new Error(`Choose a user project outside the skill library: ${target}`);
    }
    return target;
  }
  protect(root);
  const work = directoryAt(root, layout.directory);
  const checked = value => protect(inside(work, value));
  const reserved = [layout.cache.split('/')[0], layout.scratch, path.dirname(layout.adapter)].map(checked);
  function output(value = layout.output) {
    if (!value) throw new Error('Choose a project output directory.');
    const expanded = /^~(?:[\\/]|$)/.test(value) ? path.join(homedir(), value.slice(1)) : value;
    const first = expanded.split(process.platform === 'win32' ? /[\\/]+/ : '/').find(part => part && part !== '.');
    const qualified = process.platform === 'win32' ? first?.toLowerCase() === layout.directory : first === layout.directory;
    const target = checked(!path.isAbsolute(expanded) && qualified
      ? path.join(root, expanded) : expanded);
    if (reserved.some(dir => within(dir, target))) throw new Error(`Choose an output outside cache, tmp and qgis: ${value}`);
    return target;
  }
  const env = Object.fromEntries(Object.entries(layout.projectEnvironment).map(([key, leaf]) => [key, checked(leaf)]));
  return { root, work, checked, output, env };
}

function sharedDependencies() {
  // Even a development checkout or a project-scoped skill uses the personal dependency store.
  const install = path.join(homedir(), '.agents', 'skills', 'topoforge');
  const shared = directoryAt(install, layout.dependencies.directory);
  const lock = createHash('sha256').update(readFileSync(path.join(bundle, 'uv.lock'))).digest('hex').slice(0, 16);
  const python = layout.dependencies.python.replaceAll('.', '');
  const env = Object.fromEntries(Object.entries(layout.dependencies.environment)
    .map(([key, leaf]) => [key, inside(shared, leaf.replace('{python}', python).replace('{lock}', lock))]));
  return { shared, env };
}

export function runUv(action, args, project = null) {
  const deps = sharedDependencies();
  // uv coordinates environment creation with locks in its temporary directory. All
  // projects must give uv the same temporary directory, even during an implicit sync.
  // Python switches TMP/XDG to the map project before importing its GIS libraries.
  const installer = Object.fromEntries(Object.entries(layout.projectEnvironment)
    .filter(([key]) => ['TMPDIR', 'TEMP', 'TMP'].includes(key) || key.startsWith('XDG_'))
    .map(([key, leaf]) => [key, inside(deps.shared, path.join('setup', leaf))]));
  for (const [key, dir] of Object.entries({ ...deps.env, ...installer })) {
    if (key !== 'UV_PROJECT_ENVIRONMENT') mkdirSync(dir, { recursive: true });
  }
  const env = { ...process.env, ...project?.env, ...deps.env, ...installer, PYTHONDONTWRITEBYTECODE: '1', PYTHONNOUSERSITE: '1',
    UV_PYTHON_INSTALL_BIN: '0', UV_PYTHON_INSTALL_REGISTRY: '0', UV_COMPILE_BYTECODE: '0', MPL_IGNORE_SYSTEM_FONTS: '1' };
  for (const key of ['VIRTUAL_ENV', 'PYTHONHOME', 'PYTHONPATH', 'PYTHONPYCACHEPREFIX', 'UV_WORKING_DIR',
    'UV_PROJECT', 'UV_ACTIVE', 'UV_NO_SYNC', 'UV_NO_PROJECT', 'UV_NO_MANAGED_PYTHON', 'CPL_LOG']) delete env[key];
  const result = spawnSync(process.env.TOPOFORGE_UV || 'uv',
    [action, '--locked', '--project', bundle, '--python', layout.dependencies.python, '--no-dev', ...args],
    { cwd: project?.root ?? process.cwd(), env, stdio: 'inherit', windowsHide: true });
  if (result.error) throw new Error(`Cannot start uv. Install uv or set TOPOFORGE_UV. ${result.error.message}`);
  return { status: result.status ?? (result.signal === 'SIGINT' ? 130 : 1), environment: deps.env.UV_PROJECT_ENVIRONMENT };
}
