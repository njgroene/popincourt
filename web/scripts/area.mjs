// Which area the viewer is built for, and where the pipeline wrote its data. Mirrors pipeline/area.py:
// the AREA environment variable, else config/active_area, else "popincourt".
import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const active = resolve(repo, 'config/active_area');
export const AREA = process.env.AREA || (existsSync(active) && readFileSync(active, 'utf8').trim()) || 'popincourt';
const cfg = resolve(repo, `config/areas/${AREA}.yaml`);
if (!existsSync(cfg)) throw new Error(`no area config ${cfg}`);
const legacy = /^layout:\s*legacy\b/m.test(readFileSync(cfg, 'utf8'));
export const DATA = legacy ? resolve(repo, 'data/out') : resolve(repo, `data/areas/${AREA}/out`);
