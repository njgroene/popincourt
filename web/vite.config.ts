import { execFileSync } from 'node:child_process';
import { cpSync, createReadStream, existsSync, mkdirSync, statSync, writeFileSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { defineConfig, type Plugin } from 'vite';
import { AREA, areas } from './scripts/area.mjs';

// The pipeline writes each area's cell data under ../data (never committed). In dev it is served at
// /data/<area>; on build it is copied to dist/data/<area> so the static bundle is self-contained. A
// build holds its own area and no other, unless AREAS names more (scripts/area.mjs); data/areas.json lists
// them, the active area (AREA=<name>) first, and the viewer opens that one unless the address says ?area=<name>.
const FILES = ['cells', 'art', 'collision.json', 'lit.json', 'viewpoints.json', 'minimap.json', 'lettering.json', 'flyover.json', 'quarters.json', 'doors.json', 'metro.json', 'markets.json', 'markets', 'life', 'parks.json', 'parks', 'hours.json', 'lamps.json', 'shade.json', 'shade.png'];
const AREAS = areas();
// Every build has its own number. The viewer asks for version.json past the browser's cache on each start
// and loads everything else with that number in the address, so a new build shows on the next reload.
const BUILD = Date.now().toString(36);
const LIST = JSON.stringify(AREAS.map(({ name, title }) => ({ name, title })));
console.log(`default area ${AREA}; in the build: ${AREAS.map((a) => a.name).join(', ')}`);
const MIME: Record<string, string> = { '.json': 'application/json', '.glb': 'model/gltf-binary', '.bin': 'application/octet-stream', '.png': 'image/png' };

function cellData(): Plugin {
  let outDir = resolve(import.meta.dirname, 'dist');
  let building = false;
  return {
    name: 'cell-data',
    configResolved(c) { outDir = resolve(c.root, c.build.outDir); building = c.command === 'build'; },
    configureServer(server) {
      // Design sheets in a clean checkout can read the stroke alphabet without building an area.
      let alphabet: string | undefined;
      if (!AREAS.length) server.middlewares.use('/sheet-lettering.json', (_req, res) => {
        res.setHeader('Content-Type', 'application/json');
        alphabet ??= execFileSync('python3', ['-B', '-c', 'import json, lettering; print(json.dumps(lettering.alphabet()))'],
          { cwd: resolve(import.meta.dirname, '../pipeline'), encoding: 'utf8' });
        res.end(alphabet);
      });
      server.middlewares.use('/data', (req, res, next) => {
        const url = decodeURIComponent((req.url ?? '').split('?')[0]);
        if (url === '/areas.json') { res.setHeader('Content-Type', 'application/json'); return res.end(LIST); }
        const [, name, ...rest] = url.split('/');
        const dir = AREAS.find((a) => a.name === name)?.dir;
        if (!dir) return next();
        const file = join(dir, ...rest);
        if (!file.startsWith(dir) || !existsSync(file) || !statSync(file).isFile()) return next();
        res.setHeader('Content-Type', MIME[extname(file)] ?? 'application/octet-stream');
        createReadStream(file).pipe(res);
      });
    },
    closeBundle() {
      if (!building) return;   // a dev server that closes (the review sheet's) must not write into the build that is being served
      mkdirSync(resolve(outDir, 'data'), { recursive: true });
      writeFileSync(resolve(outDir, 'data/areas.json'), LIST);
      writeFileSync(resolve(outDir, 'version.json'), JSON.stringify({ v: BUILD }));
      for (const a of AREAS) for (const f of FILES) {
        if (existsSync(join(a.dir, f))) cpSync(join(a.dir, f), resolve(outDir, 'data', a.name, f), { recursive: true });
      }
    },
  };
}

// A shared link's picture has to be a full address: sites that draw link previews do not resolve a relative one.
// SITE_URL is where the build will be served (a fork sets its own).
const SITE = (process.env.SITE_URL || 'https://njgroene.github.io/popincourt/').replace(/\/*$/, '/');
const siteAddress = (): Plugin => ({ name: 'site-address', transformIndexHtml: (html) => html.replaceAll('%SITE%', SITE) });

export default defineConfig(({ command }) => ({
  base: './',
  define: { __BUILD__: JSON.stringify(command === 'build' ? BUILD : '') },
  plugins: [cellData(), siteAddress()],
  build: { target: 'es2022', chunkSizeWarningLimit: 3000 },
}));
