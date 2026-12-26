// Which area the viewer is built for, and where the pipeline wrote its data. Mirrors pipeline/area.py:
// the AREA environment variable, else config/active_area, else "popincourt".
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const active = resolve(repo, 'config/active_area');
export const AREA = process.env.AREA || (existsSync(active) && readFileSync(active, 'utf8').trim()) || 'popincourt';
const cfg = resolve(repo, `config/areas/${AREA}.yaml`);
if (!existsSync(cfg)) throw new Error(`no area config ${cfg}`);
const legacy = /^layout:\s*legacy\b/m.test(readFileSync(cfg, 'utf8'));
export const DATA = legacy ? resolve(repo, 'data/out') : resolve(repo, `data/areas/${AREA}/out`);

// Every area the pipeline has exported, for the viewer's menu: the build's own area first.
// AREAS=paris11,charonne keeps the build to those (the published demo holds one).
export function areas() {
  const only = process.env.AREAS ? process.env.AREAS.split(',') : null;
  const out = [];
  for (const f of readdirSync(resolve(repo, 'config/areas')).sort()) {
    if (!f.endsWith('.yaml')) continue;
    const name = f.slice(0, -5);
    if (only && !only.includes(name)) continue;
    const text = readFileSync(resolve(repo, 'config/areas', f), 'utf8');
    const dir = /^layout:\s*legacy\b/m.test(text) ? resolve(repo, 'data/out') : resolve(repo, `data/areas/${name}/out`);
    if (!existsSync(resolve(dir, 'cells/index.json'))) continue;
    const title = (/^title:\s*["']?(.+?)["']?\s*$/m.exec(text) ?? [])[1] ?? name;
    out.push({ name, title, dir });
  }
  return out.sort((a, b) => (b.name === AREA) - (a.name === AREA));
}
