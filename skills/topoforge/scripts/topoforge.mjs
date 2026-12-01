#!/usr/bin/env node
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { bundle, layout, projectPaths, runUv } from './runtime.mjs';

function main(args) {
  if (!args.length || ['-h', '--help', '--help-zh'].includes(args[0])) {
    console.log(args[0] === '--help-zh'
      ? '运行 topoforge.mjs setup 准备共享环境。在用户项目运行 inspect DEM、render DEM、from-blend SCENE 或 qgis-script。成果默认在 topoforge/outputs/。'
      : 'Use topoforge.mjs setup for shared dependencies. From a user project run inspect DEM, render DEM, from-blend SCENE or qgis-script. Maps default to topoforge/outputs/.');
    return 0;
  }
  if (args[0] === 'setup') {
    if (args.length !== 1) throw new Error('Usage: topoforge.mjs setup');
    const result = runUv('sync', []);
    if (!result.status) console.log(JSON.stringify({ project: process.cwd(), environment: result.environment }));
    return result.status;
  }
  if (!['inspect', 'render', 'from-blend', 'qgis-script'].includes(args[0])) throw new Error(`Unknown command: ${args[0]}`);
  const project = projectPaths();
  if (args[0] === 'qgis-script') {
    if (args.length !== 1) throw new Error('Usage: topoforge.mjs qgis-script');
    const dest = project.checked(layout.adapter);
    const contents = readFileSync(path.join(bundle, 'integrations/qgis/dem_white_model.py'));
    mkdirSync(path.dirname(dest), { recursive: true });
    if (!existsSync(dest)) writeFileSync(dest, contents, { flag: 'wx' });
    else if (!readFileSync(dest).equals(contents)) throw new Error(`An existing adapter differs. Move it before regenerating: ${dest}`);
    console.log(JSON.stringify({ project: project.root, adapter: dest }));
    return 0;
  }
  if (args[0] !== 'inspect') {
    let destination = layout.output;
    for (let i = 1; i < args.length && args[i] !== '--'; i++) {
      if (args[i] === '--out') destination = args[++i] ?? '';
      else if (args[i].startsWith('--out=')) destination = args[i].slice(6);
    }
    project.output(destination);
  }
  return runUv('run', ['python', '-B', path.join(bundle, 'scripts/render.py'), ...args], project).status;
}

try { process.exitCode = main(process.argv.slice(2)); }
catch (error) { console.error(error.message); process.exitCode = 1; }
