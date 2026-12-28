// One-off viewer pictures. Usage: node scripts/shot.mjs <out dir> <area> name:x:y:yaw:pitch[:eye[:fov]] ...
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [out, area, ...views] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const PORT = Number(process.env.PORT || 4182);
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const [vw, vh, dpr] = (process.env.VIEW || '1000x640x1').split('x').map(Number);   // VIEW=390x844x3: a phone held upright
  const context = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: dpr || 1 });
  for (const v of views) {
    const [name, x, y, yaw, pitch, eye, fov] = v.split(':');
    const q = new URLSearchParams({ area, x, y, yaw, pitch, shot: 1 });
    if (eye) q.set('eye', eye);
    if (fov) q.set('fov', fov);
    if (process.env.LOOK) q.set('look', process.env.LOOK);
    if (process.env.SKY) q.set('sky', process.env.SKY);   // e.g. SKY=night-rain-autumn
    if (process.env.MARKETS) q.set('markets', process.env.MARKETS);   // always: the open-air markets with their stalls up
    if (process.env.WHEN) q.set('when', process.env.WHEN);            // e.g. WHEN=thu-0930: the day and hour the markets go by
    for (const [k, v] of new URLSearchParams(process.env.QUERY || '')) q.set(k, v);   // anything else, e.g. QUERY='bakeries=1&design=7'
    const page = await context.newPage();
    page.on('console', (m) => { if (m.type() === 'error') console.error('[page]', m.text()); });
    await page.goto(`http://localhost:${PORT}/?${q}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(Number(process.env.WAIT || 4000));
    await page.screenshot({ path: resolve(out, `${name}.png`) });
    console.log(name, JSON.stringify(await page.evaluate(() => ({ tris: window.__state.tris, cells: window.__state.cells }))));
    await page.close();
  }
} finally {
  await browser.close();
  await server.close();
}
