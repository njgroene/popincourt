import { cpSync, createReadStream, existsSync, statSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { defineConfig, type Plugin } from 'vite';

// The pipeline writes cell data to ../data/out (never committed). In dev it is served at /data;
// on build it is copied to dist/data so the static bundle is self-contained.
const DATA = resolve(__dirname, '../data/out');
const FILES = ['cells', 'collision.json', 'viewpoints.json', 'minimap.json', 'lettering.json'];
const MIME: Record<string, string> = { '.json': 'application/json', '.glb': 'model/gltf-binary', '.bin': 'application/octet-stream' };

function cellData(): Plugin {
  return {
    name: 'cell-data',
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
        if (existsSync(join(DATA, f))) cpSync(join(DATA, f), resolve(__dirname, 'dist/data', f), { recursive: true });
      }
    },
  };
}

export default defineConfig({
  base: './',
  plugins: [cellData()],
  build: { target: 'es2022', chunkSizeWarningLimit: 3000 },
});
