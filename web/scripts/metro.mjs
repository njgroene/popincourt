// Ride the métro in the built viewer, in a headless browser: the button at a station's stairs, the line, the stop
// tapped on the map, the train leaving, and where the walker comes up. Pictures of each moment go to <outdir>.
// Usage: npm run build && node scripts/metro.mjs <outdir> [area]        (PHONE=1 for a phone-sized touch screen)
import { existsSync, mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'metro-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const net = JSON.parse(readFileSync(resolve(root, 'dist/data', area, 'metro.json'), 'utf8'));
const slug = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const phone = process.env.PHONE === '1';
// a station on two lines to leave from, and the far end of one of its lines to ride to
const from = net.stations.find((s) => s.lines.length > 1) ?? net.stations[0];
const line = net.lines.find((l) => from.lines.includes(l.ref) && l.stations.length > 2) ?? net.lines.find((l) => from.lines.includes(l.ref));
const to = net.stations.find((s) => s.name === line.stations.filter((n) => n !== from.name).at(-1));
const server = await preview({ root, preview: { port: 4184, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone
    ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true }
    : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const press = (sel) => (phone ? page.tap(sel) : page.click(sel));
  const shot = (name) => page.screenshot({ path: resolve(out, `${phone ? 'phone_' : ''}${name}.png`) });
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, map: window.__state.map }));
  const near = (s, st) => Math.hypot(s.x - st.at[0], s.y - st.at[1]) < 3;
  const where = (s, st) => `(${s.x.toFixed(1)}, ${s.y.toFixed(1)}) for (${st.at[0]}, ${st.at[1]})`;
  const riding = async () => (await page.$$('body > canvas[style*="z-index: 8"]')).length > 0;
  const tap = async (st) => {                              // a station's mark on the overview
    const [mx, my] = await page.evaluate(([x, y]) => window.__mapAt(x, y), [st.x, st.y]);
    if (phone) await page.touchscreen.tap(mx, my); else await page.mouse.click(mx, my);
  };
  await page.goto(`http://localhost:4184/?area=${area}&station=${slug(from.name)}&sky=day`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
  let s = await state();
  check(`?station=${slug(from.name)} starts at its stairs`, near(s, from), where(s, from));
  await page.waitForSelector('#metro-go', { state: 'visible', timeout: 5000 });
  check('the button names the station', (await page.textContent('#metro-go')).includes(from.name), await page.textContent('#metro-go'));
  await shot('1_button');
  await press('#metro-go');
  await page.waitForSelector('#metro.open');
  const picks = await page.$$eval('#metro .pick .disc', (els) => els.map((e) => e.textContent));
  check('it asks for the line first', from.lines.length < 2 || picks.join() === from.lines.join(), picks.join(', '));
  await shot('2_lines');
  if (from.lines.length > 1) await press(`#metro .pick:has(.disc:text-is("${line.ref}"))`);
  // the stop is chosen on the map: the line lies across it, all of it in view and clear of the strip below
  await page.waitForFunction(() => window.__state.map === true);
  await page.waitForTimeout(700);
  const size = page.viewportSize();
  const strip = await page.$eval('#metro', (e) => e.getBoundingClientRect().top);
  const marks = await page.evaluate((pts) => pts.map(([x, y]) => window.__mapAt(x, y)), net.stations.filter((x) => line.stations.includes(x.name)).map((x) => [x.x, x.y]));
  check(`the map opens with line ${line.ref} in view`, marks.every(([x, y]) => x > 12 && x < size.width - 12 && y > 50 && y < strip - 12), marks.map(([x, y]) => `${Math.round(x)},${Math.round(y)}`).join(' '));
  check('the sheet is a strip under it', (await page.textContent('#metro h2 span')) === `Line ${line.ref} from ${from.name}`, await page.textContent('#metro h2 span'));
  await shot('3_line_on_map');
  await tap(from);
  await page.waitForTimeout(300);
  check('a tap on the station one is at does nothing', !(await riding()) && (await state()).map === true);
  await tap(to);
  const t0 = Date.now();
  for (const at of [350, 800, 1300, 1800, 2300, 2700]) {                       // the train standing, leaving, gone
    await page.waitForTimeout(Math.max(0, at - (Date.now() - t0)));
    await shot(`4_ride_${at}`);
  }
  await page.waitForTimeout(1600);
  s = await state();
  check(`the walker comes up at ${to.name}`, near(s, to), where(s, to));
  check('the drawing is gone and the map is shut', !(await riding()) && s.map === false);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
  await shot('5_arrived');
  check('the button now names the new station', (await page.textContent('#metro-go')).includes(to.name), await page.textContent('#metro-go'));
  // a station on one line goes straight to the map; Escape shuts the strip and the map
  if (to.lines.length === 1 && !phone) {
    await page.keyboard.press('KeyE');
    await page.waitForFunction(() => window.__state.map === true);
    check('E opens the map at once where there is one line', (await page.$$('#metro .pick')).length === 0 && (await page.$$('#metro.open')).length === 1);
    await page.waitForTimeout(500);
    await shot('5b_one_line');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
    check('Escape shuts the strip and the map', (await page.$$('#metro.open')).length === 0 && (await state()).map === false);
  }
  // the plain overview: a tap on a station of the same line rides there
  const back = net.stations.filter((x) => x.name !== to.name && x.lines.some((l) => to.lines.includes(l)))
    .sort((a, b) => Math.hypot(a.x - to.x, a.y - to.y) - Math.hypot(b.x - to.x, b.y - to.y))[0];     // the nearest: it is on the sheet as it opens
  await page.keyboard.press('KeyM');
  await page.waitForTimeout(900);
  await shot('6_map');
  if (back) {
    await tap(back);
    await page.waitForTimeout(4600);
    s = await state();
    check(`a tap on ${back.name} on the plain map rides there`, near(s, back), where(s, back));
    await shot('7_after_map');
  }
  // a stop the line has in another area of the build: listed under the map, and the page opens there
  const mine = new Set(net.stations.map((x) => slug(x.name)));
  let far = null;
  for (const other of readdirSync(resolve(root, 'dist/data'))) {
    if (other === area || !existsSync(resolve(root, 'dist/data', other, 'metro.json'))) continue;
    for (const st of JSON.parse(readFileSync(resolve(root, 'dist/data', other, 'metro.json'), 'utf8')).stations) {
      const start = net.stations.find((x) => x.lines.some((l) => st.lines.includes(l)));
      if (start && !mine.has(slug(st.name)) && !far) far = { other, st, start, ref: start.lines.find((l) => st.lines.includes(l)) };
    }
  }
  if (far) {
    await page.goto(`http://localhost:4184/?area=${area}&station=${slug(far.start.name)}&sky=day`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForSelector('#metro-go', { state: 'visible', timeout: 5000 });
    await press('#metro-go');
    await page.waitForSelector('#metro.open');
    if (far.start.lines.length > 1) await press(`#metro .pick:has(.disc:text-is("${far.ref}"))`);
    await page.waitForSelector(`#metro .stop:text-is("${far.st.name}")`);
    await page.waitForTimeout(600);
    await shot('8_other_area');
    await press(`#metro .stop:text-is("${far.st.name}")`);
    await page.waitForURL((u) => u.searchParams.get('area') === far.other && u.searchParams.get('station') === slug(far.st.name), { timeout: 15000 });
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    s = await state();
    check(`line ${far.ref} from ${far.start.name} to ${far.st.name}, in the area ${far.other}`, near(s, far.st), where(s, far.st));
    await shot('9_arrived_other_area');
  }
  check('no page errors', errors.length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await server.httpServer.close();
}
process.exit(checks.every(Boolean) ? 0 : 1);
