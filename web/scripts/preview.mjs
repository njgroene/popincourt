// The picture a link to the site shows when it is shared (Open Graph / Twitter card): web/dist/preview.jpg,
// 1200 x 630. It is a view from the viewer itself with the name set over it, nothing else. It is drawn into
// the build, after it, and is not kept in the repository (`npm run deploy` runs this between build and publish). Usage: node scripts/preview.mjs [name:x:y:yaw:pitch[:eye[:fov]]]
// AREA picks the area (default paris3-10-11), SKY the sky (default day), OUT another file to write.
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const area = process.env.AREA || 'paris3-10-11';
const [, x, y, yaw, pitch, eye, fov] = (process.argv[2] || 'church:749:216:191:-6:30:60').split(':');   // Saint-Joseph des Nations over the roofs
const out = resolve(root, process.env.OUT || 'dist/preview.jpg');
const TITLE = process.env.TITLE || 'Popincourt';
const LINE = process.env.LINE || 'Walk the 10th and 11th arrondissements of Paris, drawn in ink and watercolour from open data';
mkdirSync(dirname(out), { recursive: true });

const server = await preview({ root, preview: { port: 4183, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const context = await browser.newContext({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  const q = new URLSearchParams({ area, x, y, yaw, pitch, shot: 1, sky: process.env.SKY || 'day' });
  if (eye) q.set('eye', eye);
  if (fov) q.set('fov', fov);
  const page = await context.newPage();
  await page.goto(`http://localhost:4183/?${q}`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
  await page.waitForTimeout(Number(process.env.WAIT || 4000));
  const view = (await page.screenshot()).toString('base64');
  await page.close();
  // the name over the view: the viewer's own lettering (Georgia italic, ink blue on paper)
  const card = await context.newPage();
  await card.setContent(`<!doctype html><style>
    html, body { margin: 0; width: 1200px; height: 630px; overflow: hidden; background: #f4efe4; }
    img { position: absolute; inset: 0; width: 1200px; height: 630px; }
    div { position: absolute; left: 40px; bottom: 36px; max-width: 520px; padding: 14px 22px 16px; border-radius: 8px;
      background: rgba(244, 239, 228, 0.9); border: 1.5px solid rgba(60, 69, 93, 0.55); color: #3c455d; font-family: Georgia, serif; }
    h1 { margin: 0; font: italic 54px/1.05 Georgia, serif; }
    p { margin: 8px 0 0; font: 21px/1.3 Georgia, serif; }
  </style><img src="data:image/png;base64,${view}"><div><h1></h1><p></p></div>`);
  await card.evaluate(([t, l]) => { document.querySelector('h1').textContent = t; document.querySelector('p').textContent = l; }, [TITLE, LINE]);
  await card.screenshot({ path: out, type: 'jpeg', quality: 88 });   // JPEG: some apps drop a link picture over about 300 kB
  console.log('wrote', out, readFileSync(out).length, 'bytes');
} finally {
  await browser.close();
  await server.close();
}
