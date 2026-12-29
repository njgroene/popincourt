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

// The areas a build holds. One by default: the build's own area, which is the map. AREAS=paris11,charonne
// holds those instead, each at ?area=<name> (the build's own first, if it is among them: the page opens on it);
// AREAS=all holds every area the pipeline has exported. That is for looking at test areas, not for publishing.
export function areas() {
  const asked = process.env.AREAS || AREA;
  const only = asked === 'all' ? null : asked.split(',');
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
