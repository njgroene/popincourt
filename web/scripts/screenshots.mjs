// Takes the six look-pass screenshots at 1170 x 2532 (390 x 844 CSS px at device pixel ratio 3) with a
// headless browser, from the viewpoints in data/out/viewpoints.json, and measures frame time and
// draw calls on this machine. Usage: npm run build && npm run screenshots
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';
import { DATA } from './area.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = process.env.OUT ? resolve(process.env.OUT) : resolve(root, '../reports/look');
mkdirSync(out, { recursive: true });
const views = JSON.parse(readFileSync(resolve(DATA, 'viewpoints.json'), 'utf8'));

const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: 4179, strictPort: true }, logLevel: 'error' });
const url = `http://localhost:4179/`;
// Headless Chromium needs a GPU-backed (ANGLE) or software (SwiftShader) GL for WebGL2.
const GPU = ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'];
// UNCAPPED=1 lifts the 60 Hz frame cap so the frame time measures rendering cost, not vsync.
const browser = await chromium.launch({ args: process.env.UNCAPPED ? [...GPU, '--disable-gpu-vsync', '--disable-frame-rate-limit'] : GPU });
const results = [];
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true });
  for (const mode of ['look', 'grey']) {
    for (const v of views) {
      if (mode === 'grey' && v.key !== '1_rl') continue;
      if (process.env.ONLY && !process.env.ONLY.split(',').includes(v.key)) continue;
      const page = await context.newPage();
      page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text()); });
      const q = new URLSearchParams({ x: v.x, y: v.y, yaw: v.yaw, pitch: v.pitch, dpr: 3, shot: 1, look: mode === 'look' ? 1 : 0 });
      if (process.env.DEBUG_UV) q.set('debug', '1');
      await page.goto(`${url}?${q}`);
      await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 60000 });
      await page.waitForTimeout(1500);
      // measure: average frame interval over 120 frames
      const m = await page.evaluate(() => new Promise((done) => {
        const t = []; let n = 0;
        const step = (now) => { t.push(now); if (++n < 121) requestAnimationFrame(step); else done({
          ms: (t[t.length - 1] - t[0]) / (t.length - 1), state: window.__state,
          renderer: (() => { const gl = document.createElement('canvas').getContext('webgl2'); const e = gl?.getExtension('WEBGL_debug_renderer_info'); return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown'; })(),
        }); };
        requestAnimationFrame(step);
      }));
      const file = mode === 'look' ? `${v.key}.png` : `${v.key}_greybox.png`;
      if (!process.env.UNCAPPED) await page.screenshot({ path: resolve(out, file) });
      results.push({ key: v.key, mode, file, title: v.title, frame_ms: +m.ms.toFixed(2), draws: m.state.draws, triangles: m.state.tris,
        cells: m.state.cells.ready, full_screen_passes: m.state.passes, device: m.state.device, renderer: m.renderer });
      console.log(file, `${m.ms.toFixed(1)} ms`, `${m.state.draws} draws`, `${m.state.tris} tris`, m.renderer);
      await page.close();
    }
  }
} finally {
  await browser.close();
  await server.close();
}
if (!process.env.ONLY) writeFileSync(resolve(out, process.env.UNCAPPED ? 'measurements_uncapped.json' : 'measurements.json'), JSON.stringify(results, null, 1));
