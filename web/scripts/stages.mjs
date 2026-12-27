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
  // the Cirque d'Hiver as fitted, taken before config/landmarks/cirque_d_hiver.yaml added to it: only redone when asked for by ONLY
  { file: '17_landmark_fitted.png', frozen: true, x: -400, y: 290, yaw: -45, pitch: -30, eye: 60, look: 1 },
  { file: '18_landmark_hand.png', area: 'paris11', x: -850, y: -610, yaw: -45, pitch: 14, eye: 6, look: 1 },   // Colonne de Juillet
  { file: '19_landmark_placed.png', area: 'paris11', x: -1171.3, y: 1017, yaw: -12, pitch: 17, eye: 3, look: 1 },   // Monument à la République
  { file: '20_statue.png', area: 'paris11', x: -60.0, y: 422.6, yaw: -65.8, pitch: 6, look: 1, sky: 'day' },         // Le Botteleur
  { file: '21_statue_fountain.png', area: 'paris11', x: -149.9, y: 1066.5, yaw: 46.1, pitch: 6, look: 1, sky: 'day' },   // Répit du travailleur, a Wallace fountain
  { file: '22_landmark_group.png', area: 'paris11', x: 1168.6, y: -1116.8, yaw: -12.9, pitch: 13, look: 1, sky: 'day' }, // Le Triomphe de la République
  { file: '23_landmark_twin.png', area: 'paris11', x: 1316, y: -1127, yaw: -90, pitch: 16, look: 1, sky: 'day' },       // Colonnes du Trône
  { file: '24_landmark_added.png', area: 'paris11', x: -945, y: 560, yaw: -50, pitch: 18, look: 1, sky: 'day' },        // Cirque d'Hiver, with its hand file
  { file: '25_landmark_town_hall.png', area: 'paris11', x: -30.6, y: -2.0, yaw: -5.9, pitch: 14, look: 1, sky: 'day' },     // Mairie du 11e, by hand
  { file: '26_landmark_church.png', area: 'paris11', x: -425, y: 1275, yaw: 175.8, pitch: -8, eye: 30, fov: 60, look: 1, sky: 'day' },   // Saint-Joseph des Nations, by hand
  { file: '27_landmark_old_church.png', area: 'paris11', x: 76, y: -635.9, yaw: -35.6, pitch: -27, eye: 40, look: 1, sky: 'day' },      // Sainte-Marguerite, by hand
  { file: '28_landmark_theatre.png', area: 'paris11', x: -628, y: 573.7, yaw: 137.5, pitch: 14, eye: 8, look: 1, sky: 'day' },          // the Bataclan, by hand
  { file: '30_landmark_church_street.png', area: 'paris11', x: -411.6, y: 1237.5, yaw: 124, pitch: 32, fov: 85, look: 1, sky: 'day' },  // Saint-Joseph from the street
  { file: '31_landmark_old_church_front.png', area: 'paris11', x: 70, y: -604, yaw: -70, pitch: 10, eye: 9, fov: 75, look: 1, sky: 'day' },  // Sainte-Marguerite's front
  { file: '32_landmark_theatre_above.png', area: 'paris11', x: -617.9, y: 584.8, yaw: 137.5, pitch: -28, eye: 40, look: 1, sky: 'day' },   // the Bataclan and its hall
  { file: '33_roof_garden_before.png', frozen: true, area: 'paris11', x: 891, y: -213, yaw: 22, pitch: 8, look: 1, sky: 'day' },            // the Bon Pasteur as first fitted: kept as it was, not redrawn
  { file: '34_roof_garden_after.png', area: 'paris11', x: 891, y: -213, yaw: 22, pitch: 8, look: 1, sky: 'day' },                           // the same wall with the two rules and its door
  { file: '29_landmark_roof_garden.png', area: 'paris11', x: 900, y: -235, yaw: 22, pitch: -25, eye: 22, look: 1, sky: 'day' },         // the Bon Pasteur: a roof garden found by the fit
];
const server = await preview({ root, preview: { port: 4181, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const context = await browser.newContext({ viewport: { width: 1100, height: 700 }, deviceScaleFactor: 1 });
  for (const { file, frozen, ...v } of VIEWS.filter((q) => (process.env.ONLY ? q.file.startsWith(process.env.ONLY) : !q.frozen))) {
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
