// The design sheets of a trade's shopfronts, drawn by the viewer's own shader (sheet.html, src/sheet.ts).
// Usage: node scripts/sheet.mjs <out dir> [name:query ...]      e.g.  boulangeries_day:mode=day  one:only=7&scale=110
// With no views: bakeries by day, by night and shut. Pass galleries or trades as the only view for those sets.
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { createServer } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const [out = resolve(root, '../docs/design'), ...asked] = process.argv.slice(2);
const galleries = asked.length === 1 && asked[0] === 'galleries';
const trades = asked.length === 1 && asked[0] === 'trades';
const views = asked.length && !galleries && !trades ? asked : ['day', 'night', 'shut'].map((mode) =>
  trades ? `metiers_${mode}:trades&mode=${mode}` : galleries ? `galeries_${mode}:galleries&mode=${mode}` : `boulangeries_${mode}:mode=${mode}`);
mkdirSync(out, { recursive: true });
const port = Number(process.env.PORT || 5291);
const server = await createServer({ root, server: { port, strictPort: true }, logLevel: 'error' });
await server.listen();
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
let bad = 0;
try {
  const context = await browser.newContext({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 1 });
  for (const v of views) {
    const [name, query = ''] = [v.slice(0, v.indexOf(':')), v.slice(v.indexOf(':') + 1)];
    const page = await context.newPage();
    page.on('console', (m) => { if (m.type() === 'error' || /shader|compile/i.test(m.text())) { bad++; console.error('FAIL [page]', m.text().slice(0, 3000)); } });
    page.on('pageerror', (e) => { bad++; console.error('FAIL [page]', e.message); });
    await page.goto(`http://localhost:${port}/sheet.html?${query}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 60000 });
    await page.waitForTimeout(600);
    await page.screenshot({ path: resolve(out, `${name}.png`), fullPage: true });
    console.log(name, resolve(out, `${name}.png`));
    await page.close();
  }
} finally {
  await browser.close();
  await server.close();
}
process.exit(bad ? 1 : 0);
