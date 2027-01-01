// The viewer's side of the fronts review (pipeline/review.py): one picture per view, taken from where a reference
// photograph was taken and looking the same way. It serves the source and the area's data as they are on disk
// (no build needed), so the pictures show the rules and the cells of this moment.
// Usage: AREA=<name> node scripts/review.mjs <views.json> <out dir>      views: [{name, x, y, yaw, pitch, eye, fov, w, h}]
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { createServer } from 'vite';
import { AREA } from './area.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const views = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = resolve(process.argv[3]);
mkdirSync(out, { recursive: true });
const PORT = Number(process.env.PORT || 4189);   // another port when another run holds this one
const server = await createServer({ root, server: { port: PORT, strictPort: true }, logLevel: 'error' });
await server.listen();
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  for (const v of views) {
    const context = await browser.newContext({ viewport: { width: v.w, height: v.h }, deviceScaleFactor: 1 });
    const page = await context.newPage();
    page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text()); });
    const q = new URLSearchParams({ area: AREA, x: v.x, y: v.y, yaw: v.yaw, pitch: v.pitch, eye: v.eye, fov: v.fov, shot: 1, sky: 'day' });
    await page.goto(`http://localhost:${PORT}/?${q}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 180000 });
    await page.waitForTimeout(Number(process.env.WAIT || 4000));
    await page.screenshot({ path: resolve(out, `${v.name}.png`) });
    console.log(v.name);
    await context.close();
  }
} finally {
  await browser.close();
  await server.close();
}
