// Viewer pictures for the README: the exported cells seen from above and from the street, without
// and with the look pass, the landmarks and bridges, and the build report's page. Usage: npm run build && node scripts/stages.mjs   (the maps: python -m pipeline.figures)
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
  // Canal Saint-Martin: water at its level, the bridges by hand, the town hall of the 10th
  { file: '35_water_lock.png', area: 'canal', x: 159, y: 162, yaw: 27, pitch: -16, eye: 9, look: 1, sky: 'day' },               // the Récollets locks: two chambers, each at its own level
  { file: '44_canal_above.png', area: 'canal', x: 195, y: 105, yaw: 24, pitch: -32, eye: 28, look: 1, sky: 'day' },             // a basin, a swing bridge, a footbridge, the locks beyond
  { file: '36_bridge_footbridge.png', area: 'canal', x: 284, y: -134, yaw: -18, pitch: 3, look: 1, sky: 'day' },               // Passerelle Maria Schneider
  { file: '37_bridge_steps.png', area: 'canal', x: 214.6, y: 2.4, yaw: -124, pitch: 4, look: 1, sky: 'day' },                  // Passerelle Emmanuelle Riva: the landing and its steps along the quay
  { file: '38_bridge_deck.png', area: 'canal', x: 240, y: 1, yaw: 25, pitch: -8, look: 1, sky: 'day' },                        // on the Riva footbridge, looking up the canal
  { file: '39_bridge_swing.png', area: 'canal', x: 152, y: 131, yaw: -48, pitch: 2, look: 1, sky: 'day' },                     // Pont Hélène Duc, level with the quays
  { file: '40_town_hall_10e.png', area: 'canal', x: -380, y: 60, yaw: -110, pitch: -18, eye: 40, look: 1, sky: 'day' },        // Mairie du 10e, by hand
  { file: '41_town_hall_10e_front.png', area: 'canal', x: -324.6, y: 27.6, yaw: -110, pitch: 17, eye: 7, fov: 95, look: 1, sky: 'day' },   // its front on the rue du Faubourg-Saint-Martin
  // the open-air markets of the 11th, with their stalls up whatever the hour
  { file: '48_market_aisle.png', area: 'paris11', x: -688.6, y: -256.2, yaw: -17, pitch: -4, look: 1, sky: 'day', markets: 'always' },                 // Marché Bastille, in an aisle
  { file: '49_market_above.png', area: 'paris11', x: -664, y: 668, yaw: 22, pitch: -33, eye: 30, look: 1, sky: 'day-bare', markets: 'always' },       // Marché Popincourt under bare trees
  { file: '50_market_square.png', area: 'paris11', x: -46.4, y: -147.5, yaw: 23, pitch: -4, look: 1, sky: 'day', markets: 'always' },                 // the organic market, place du Père-Chaillet
  // opening hours: one street and one terrace at hours of the week (?when stops the map's clock)
  { file: '54_hours_tuesday.png', area: 'paris11', x: -109.4, y: -136.7, yaw: 125, pitch: 4, look: 1, sky: 'day', when: 'tue-1100' },   // a Tuesday morning: the shops open
  { file: '55_hours_sunday.png', area: 'paris11', x: -109.4, y: -136.7, yaw: 125, pitch: 4, look: 1, sky: 'day', when: 'sun-1100' },    // Sunday morning: shutters down
  { file: '56_hours_evening.png', area: 'paris11', x: -109.4, y: -136.7, yaw: 125, pitch: 4, look: 1, sky: 'day', when: 'tue-1830' },   // a winter evening: every open front lit
  { file: '57_hours_late.png', area: 'paris11', x: -109.4, y: -136.7, yaw: 125, pitch: 4, look: 1, sky: 'day', when: 'tue-2230' },      // later: the street shut, fewer windows lit
  { file: '58_terrace_out.png', area: 'paris11', x: 483.4, y: 132.6, yaw: -33, pitch: -6, look: 1, sky: 'day', when: 'tue-1100' },      // a bar open: its tables out
  { file: '59_terrace_in.png', area: 'paris11', x: 483.4, y: 132.6, yaw: -33, pitch: -6, look: 1, sky: 'day', when: 'sun-1100' },       // the same bar on its closing day
  // fronts by the period of the building (pipeline/eras.py), one street and one front of each period
  { file: '61_eras_street.png', area: 'paris11', x: -162.4, y: 127.6, yaw: -43, pitch: 20, fov: 75, look: 1, sky: 'day' },         // brick of 1900, a faubourg house, cut stone: three periods side by side
  { file: '62_era_faubourg.png', area: 'paris11', x: -823.4, y: -306.3, yaw: -81, pitch: 20, fov: 75, look: 1, sky: 'day' },      // before 1850
  { file: '63_era_haussmann.png', area: 'paris11', x: -115.9, y: 84.9, yaw: -43, pitch: 16, fov: 80, look: 1, sky: 'day' },       // 1851 to 1870
  { file: '64_era_fin_de_siecle.png', area: 'paris11', x: -102.5, y: 265.9, yaw: 123, pitch: 16, fov: 80, look: 1, sky: 'day' },  // 1871 to 1894
  { file: '65_era_1900.png', area: 'paris11', x: 552.2, y: -72.8, yaw: 21, pitch: 16, fov: 80, look: 1, sky: 'day' },            // 1895 to 1914, in brick (one front in three)
  { file: '66_era_interwar.png', area: 'paris11', x: 161.5, y: 627.6, yaw: -17, pitch: 16, fov: 80, look: 1, sky: 'day' },        // 1915 to 1939
  { file: '67_era_modern.png', area: 'paris11', x: 490.7, y: -472.8, yaw: -43, pitch: 16, fov: 80, look: 1, sky: 'day' },         // 1940 to 1974
  { file: '68_era_late.png', area: 'paris11', x: 1029.6, y: -449.3, yaw: -76, pitch: 16, fov: 80, look: 1, sky: 'day' },           // 1975 to 1999
  { file: '69_era_contemporary.png', area: 'paris11', x: 446.2, y: 545.9, yaw: -17, pitch: 16, fov: 80, look: 1, sky: 'day' },    // since 2000
  { file: '70_eras_evening.png', area: 'paris11', x: -162.4, y: 127.6, yaw: -43, pitch: 20, fov: 75, look: 1, sky: 'day', when: 'tue-2030' },   // the same three fronts at half past eight
];
const REPORT = [{ file: '42_report.png', area: 'canal' }, { file: '43_report_walk.png', area: 'canal', part: 'figure' }];
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: 4181, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
try {
  const context = await browser.newContext({ viewport: { width: 1100, height: 700 }, deviceScaleFactor: 1 });
  for (const { file, frozen, ...v } of VIEWS.filter((q) => (process.env.ONLY ? process.env.ONLY.split(',').some((p) => q.file.startsWith(p)) : !q.frozen))) {
    const page = await context.newPage();
    await page.goto(`http://localhost:4181/?${new URLSearchParams({ area: 'popincourt', ...v, shot: 1 })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(4000);
    await page.screenshot({ path: resolve(out, file) });
    console.log(file);
    await page.close();
  }
  // the report page the pipeline writes after a build (data/areas/<area>/report.html): its head, and its map of the walk
  for (const { file, area, part } of REPORT.filter((q) => !process.env.ONLY || process.env.ONLY.split(',').some((p) => q.file.startsWith(p)))) {
    const page = await context.newPage();
    await page.goto('file://' + resolve(root, `../data/areas/${area}/report.html`));
    if (part) await page.locator(part).screenshot({ path: resolve(out, file) });
    else await page.screenshot({ path: resolve(out, file) });
    console.log(file);
    await page.close();
  }
} finally {
  await browser.close();
  await server.close();
}
