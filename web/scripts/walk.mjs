// Walk a route in the built viewer, in a headless browser, and say how far each leg got and at what height
// the walker stood: the check that a bridge's steps and deck are really crossed on foot.
// Usage: npm run build && node scripts/walk.mjs <area> x:y x:y [x:y ...]     (local metres; the first is the start)
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [area, ...pts] = process.argv.slice(2);
const route = pts.map((p) => p.split(':').map(Number));
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: 4183, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const legs = [];
try {
  const page = await (await browser.newContext({ viewport: { width: 640, height: 360 } })).newPage();
  await page.goto(`http://localhost:4183/?area=${area}&x=${route[0][0]}&y=${route[0][1]}`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 60000 });
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, z: window.__state.z }));
  for (const [tx, ty] of route.slice(1)) {
    let s = await state();
    const from = s, far = Math.hypot(tx - s.x, ty - s.y);
    let lo = s.z, hi = s.z, left = far;
    await page.keyboard.down('KeyW');
    for (let i = 0; i < (far / 1.3 + 4) * 10 && left > 0.5; i++) {
      await page.evaluate((deg) => window.__turn(deg), (Math.atan2(-(tx - s.x), ty - s.y) * 180) / Math.PI);
      await page.waitForTimeout(100);
      s = await state();
      left = Math.hypot(tx - s.x, ty - s.y);
      lo = Math.min(lo, s.z); hi = Math.max(hi, s.z);
    }
    await page.keyboard.up('KeyW');
    legs.push({ to: [tx, ty], reached: left <= 0.5, left_m: +left.toFixed(1), from_z: +from.z.toFixed(2), end_z: +s.z.toFixed(2), z_range: [+lo.toFixed(2), +hi.toFixed(2)], end: [+s.x.toFixed(1), +s.y.toFixed(1)] });
  }
} finally {
  await browser.close();
  await server.httpServer.close();
}
for (const l of legs) console.log(JSON.stringify(l));
process.exit(legs.every((l) => l.reached) ? 0 : 1);
