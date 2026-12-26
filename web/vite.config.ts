import { cpSync, createReadStream, existsSync, statSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { defineConfig, type Plugin } from 'vite';
import { AREA, DATA } from './scripts/area.mjs';

// The pipeline writes the active area's cell data under ../data (never committed). In dev it is served
// at /data; on build it is copied to dist/data so the static bundle is self-contained. One build shows
// one area: AREA=<name> npm run build.
const FILES = ['cells', 'collision.json', 'viewpoints.json', 'minimap.json', 'lettering.json', 'flyover.json'];
console.log(`area ${AREA}: data from ${DATA}`);
const MIME: Record<string, string> = { '.json': 'application/json', '.glb': 'model/gltf-binary', '.bin': 'application/octet-stream' };

function cellData(): Plugin {
  let outDir = resolve(__dirname, 'dist');
  return {
    name: 'cell-data',
    configResolved(c) { outDir = resolve(c.root, c.build.outDir); },
    configureServer(server) {
      server.middlewares.use('/data', (req, res, next) => {
        const file = join(DATA, decodeURIComponent((req.url ?? '').split('?')[0]));
        if (!file.startsWith(DATA) || !existsSync(file) || !statSync(file).isFile()) return next();
        res.setHeader('Content-Type', MIME[extname(file)] ?? 'application/octet-stream');
        createReadStream(file).pipe(res);
      });
    },
    closeBundle() {
      for (const f of FILES) {
        if (existsSync(join(DATA, f))) cpSync(join(DATA, f), resolve(outDir, 'data', f), { recursive: true });
      }
    },
  };
}

export default defineConfig({
  base: './',
  plugins: [cellData()],
  build: { target: 'es2022', chunkSizeWarningLimit: 3000 },
});
