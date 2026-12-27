// Viewer pictures for docs/PIPELINE.md: the exported cells seen from above and from the street, without
// and with the look pass. Usage: npm run build && node scripts/stages.mjs   (the maps: python -m pipeline.figures)
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(root, '../docs/stages');
mkdirSync(out, { recursive: true });
const VIEWS = [
  { file: '13_cells_above.png', x: 30, y: -190, yaw: 8, pitch: -32, eye: 95, fov: 55, look: 0 },
  { file: '14_look_above.png', x: 30, y: -190, yaw: 8, pitch: -32, eye: 95, fov: 55, look: 1 },
  { file: '15_street_grey.png', x: -2.5, y: 0.8, yaw: 163.5, pitch: 4, look: 0 },
  { file: '16_street_look.png', x: -2.5, y: 0.8, yaw: 163.5, pitch: 4, look: 1 },
  { file: '17_landmark_fitted.png', x: -400, y: 290, yaw: -45, pitch: -30, eye: 60, look: 1 },                       // Cirque d'Hiver
  { file: '18_landmark_hand.png', area: 'paris11', x: -850, y: -610, yaw: -45, pitch: 14, eye: 6, look: 1 },   // Colonne de Juillet
  { file: '19_landmark_placed.png', area: 'paris11', x: -1171.3, y: 1017, yaw: -12, pitch: 17, eye: 3, look: 1 },   // Monument à la République
];
const server = await preview({ root, preview: { port: 4181, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const context = await browser.newContext({ viewport: { width: 1100, height: 700 }, deviceScaleFactor: 1 });
  for (const { file, ...v } of VIEWS.filter((q) => !process.env.ONLY || q.file.startsWith(process.env.ONLY))) {
    const page = await context.newPage();
    await page.goto(`http://localhost:4181/?${new URLSearchParams({ area: 'popincourt', ...v, shot: 1 })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(4000);
    await page.screenshot({ path: resolve(out, file) });
    console.log(file);
    await page.close();
  }
} finally {
  await browser.close();
  await server.close();
}
