// Test-only dependencies are added by uv as an overlay on the shared locked runtime.
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { projectPaths, runUv } from '../skills/topoforge/scripts/runtime.mjs';

const checkout = fileURLToPath(new URL('../', import.meta.url));
const args = ['--with', 'pypdf>=5,<8', 'python', '-B', path.join(checkout, 'tools/check.py'),
  '--prepared', ...process.argv.slice(2)];
try { process.exitCode = runUv('run', args, projectPaths()).status; }
catch (error) { console.error(error.message); process.exitCode = 1; }
