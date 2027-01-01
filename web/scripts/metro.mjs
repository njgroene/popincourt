// Ride the métro in the built viewer, in a headless browser: the button at a station's stairs, the map of the lines
// one can board there, the stop tapped on it, the train leaving, and where the walker comes up. Pictures of each moment go to <outdir>.
// Usage: npm run build && node scripts/metro.mjs <outdir> [area]
// PHONE=1: a phone-sized touch screen, upright; PHONE=land: the same on its side; PHONE=small: a small phone.
// LINES=1: a picture of the map at every station where lines meet as well, to look at how the names of the stops fall.
import { existsSync, mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'metro-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const net = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'metro.json'), 'utf8'));
const slug = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const kind = process.env.PHONE ?? '', phone = kind !== '';
const screen = { 1: [390, 844], land: [844, 390], small: [320, 568] }[kind] ?? [1280, 720];
// a station on two lines to leave from, and the far end of one of its lines to ride to
const from = net.stations.find((s) => s.lines.length > 1) ?? net.stations[0];
const line = net.lines.find((l) => from.lines.includes(l.ref) && l.stations.length > 2) ?? net.lines.find((l) => from.lines.includes(l.ref));
const to = net.stations.find((s) => s.name === line.stations.filter((n) => n !== from.name).at(-1));
const PORT = Number(process.env.PORT || 4184);   // another port when another run holds this one
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone
    ? { viewport: { width: screen[0], height: screen[1] }, deviceScaleFactor: 2, hasTouch: true, isMobile: true }
    : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const press = (sel) => (phone ? page.tap(sel) : page.click(sel));
  // a tap on a control while the walking thumb rests on the screen: on a touch screen no click comes of it
  const beside = async (sel) => {
    const b = await page.evaluate((q) => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, sel);
    const cdp = await page.context().newCDPSession(page);
    const thumb = { x: screen[0] * 0.15, y: screen[1] * 0.45, id: 1 };
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb] });
    await page.waitForTimeout(250);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb, { x: b[0], y: b[1], id: 2 }] });
    await page.waitForTimeout(80);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [thumb] });
    await page.waitForTimeout(250);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await cdp.detach();
  };
  const shot = (name) => page.screenshot({ path: resolve(out, `${phone ? `phone${kind === '1' ? '' : kind}_` : ''}${name}.png`) });
  // which of these lie on which: only what can be seen counts
  const overlaps = (sels) => page.evaluate((list) => {
    const boxes = list.map((q) => [q, document.querySelector(q)]).filter(([, e]) => e && getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).opacity !== '0' && e.getClientRects().length)
      .map(([q, e]) => [q, e.getBoundingClientRect()]);
    const hit = [];
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i][1], b = boxes[j][1];
      if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) hit.push(boxes[i][0] + ' on ' + boxes[j][0]);
    }
    return hit;
  }, sels);
  const clear = async (what, sels) => { const hit = await overlaps(sels); check(what, hit.length === 0, hit.join(', ')); };
  const parts = ['#metro-go', '#metro-note', '#hint', '#sky', '#minimap', '#metro', '#credit'];
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, map: window.__state.map }));
  const near = (s, st) => Math.hypot(s.x - st.at[0], s.y - st.at[1]) < 3;
  const where = (s, st) => `(${s.x.toFixed(1)}, ${s.y.toFixed(1)}) for (${st.at[0]}, ${st.at[1]})`;
  const riding = async () => (await page.$$('body > canvas[style*="z-index: 8"]')).length > 0;
  const tap = async (st) => {                              // a station's mark on the overview
    const [mx, my] = await page.evaluate(([x, y]) => window.__mapAt(x, y), [st.x, st.y]);
    if (phone) await page.touchscreen.tap(mx, my); else await page.mouse.click(mx, my);
  };
  await page.goto(`http://localhost:${PORT}/?area=${area}&station=${slug(from.name)}&sky=day`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
  let s = await state();
  check(`?station=${slug(from.name)} starts at its stairs`, near(s, from), where(s, from));
  await page.waitForSelector('#metro-go', { state: 'visible', timeout: 5000 });
  check('the button names the station', (await page.textContent('#metro-go')).includes(from.name), await page.textContent('#metro-go'));
  await clear('button, hint, menus and mini map lie clear of each other', parts);
  await shot('1_button');
  if (phone) {
    await beside('#metro-go');
    const opened = await page.waitForSelector('#metro.open', { timeout: 3000 }).then(() => true, () => false);
    check('a tap on the button while a thumb rests on the screen opens the sheet', opened);
    await page.waitForTimeout(800);
    check('and the tap goes no further than the button: the map is up and nobody rides', await page.evaluate(() => document.querySelector('#metro.open .legend') !== null && document.body.classList.contains('map-open')) && !(await riding()));
    await beside('#metro .shut');
    await page.waitForTimeout(300);
    check('the same on the cross: the strip and the map shut', await page.evaluate(() => !document.querySelector('#metro.open') && !document.body.classList.contains('map-open')));
    const b = await page.evaluate(() => { const e = document.querySelector('#metro-go'), r = e.getBoundingClientRect(), c = getComputedStyle(e);
      return { seen: c.visibility === 'visible' && c.display !== 'none', w: r.width, h: r.height, text: e.textContent, body: document.body.className }; });
    check('and the button stands whole again', b.seen && b.w > 120 && b.h >= 40 && b.text.includes(from.name) && !/metro-open|map-open/.test(b.body), JSON.stringify(b));
  }
  await press('#metro-go');
  await page.waitForSelector('#metro.open');
  const discs = await page.evaluate(() => [...document.querySelectorAll('#metro .legend .disc')].map((e) => e.getAttribute('aria-label')));
  check('the strip shows the disc of every line of the station', discs.join() === from.lines.map((l) => `line ${l}`).join(), discs.join(', '));
  check('and asks for no line first', (await page.$$('#metro .pick')).length === 0);
  // the stop is chosen on the map: every line of the station lies across it, all in view and clear of the strip below
  await page.waitForFunction(() => window.__state.map === true);
  await page.waitForTimeout(700);
  const size = page.viewportSize();
  const box = () => page.evaluate(() => { const r = document.querySelector('#metro').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
  // every mark on the screen, on the map, and not under the strip
  const free = (list, b) => list.every(([x, y]) => x > 12 && x < size.width - 12 && y > 30 && y < size.height - 12 && !(x > b[0] - 12 && x < b[2] + 12 && y > b[1] - 12 && y < b[3] + 12));
  const strip = await box();
  const marks = await page.evaluate((pts) => pts.map(([x, y]) => window.__mapAt(x, y)), net.stations.filter((x) => x.lines.some((l) => from.lines.includes(l))).map((x) => [x.x, x.y]));
  check(`the map opens with the lines ${from.lines.join(', ')} in view`, free(marks, strip), marks.map(([x, y]) => `${Math.round(x)},${Math.round(y)}`).join(' '));
  check('the sheet is a strip under it', (await page.textContent('#metro h2 span')) === `Métro · ${from.name}`, await page.textContent('#metro h2 span'));
  await clear('with the map up, the strip lies on nothing but the map', parts);
  await shot('3_lines_on_map');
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
  await clear('on arrival the note lies on nothing', parts);
  await shot('5_arrived');
  check('the button now names the new station', (await page.textContent('#metro-go')).includes(to.name), await page.textContent('#metro-go'));
  // a station on one line goes straight to the map; Escape shuts the strip and the map
  if (to.lines.length === 1 && !phone) {
    await page.keyboard.press('KeyE');
    await page.waitForFunction(() => window.__state.map === true);
    check('E opens the map at once', (await page.$$('#metro.open')).length === 1);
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
  await clear('with the plain map up, nothing lies on anything', parts);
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
  for (const other of readdirSync(resolve(root, `${process.env.DIST || 'dist'}/data`))) {
    if (other === area || !existsSync(resolve(root, `${process.env.DIST || 'dist'}/data`, other, 'metro.json'))) continue;
    for (const st of JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, other, 'metro.json'), 'utf8')).stations) {
      const start = net.stations.find((x) => x.lines.some((l) => st.lines.includes(l)));
      if (start && !mine.has(slug(st.name)) && !far) far = { other, st, start, ref: start.lines.find((l) => st.lines.includes(l)) };
    }
  }
  if (far) {
    await page.goto(`http://localhost:${PORT}/?area=${area}&station=${slug(far.start.name)}&sky=day`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForSelector('#metro-go', { state: 'visible', timeout: 5000 });
    await press('#metro-go');
    await page.waitForSelector('#metro.open');
    await page.waitForSelector(`#metro .stop:text-is("${far.st.name}")`);
    await page.waitForTimeout(600);
    const tall = await box();
    const own = await page.evaluate((pts) => pts.map(([x, y]) => window.__mapAt(x, y)), net.stations.filter((x) => x.lines.some((l) => far.start.lines.includes(l))).map((x) => [x.x, x.y]));
    check(`the lines of ${far.start.name} stay clear of the taller strip`, free(own, tall), own.map(([x, y]) => `${Math.round(x)},${Math.round(y)}`).join(' ') + ` clear of ${tall.map(Math.round).join(',')}`);
    await shot('8_other_area');
    await press(`#metro .stop:text-is("${far.st.name}")`);
    // areas of a build may overlap, and the viewer offers a station in the area that has most of the métro: the
    // page may open in another area than the first one found here, and the station is looked up where it opened
    await page.waitForURL((u) => u.searchParams.get('area') !== area && u.searchParams.get('station') === slug(far.st.name), { timeout: 15000, waitUntil: 'commit' });
    far.other = new URL(page.url()).searchParams.get('area');
    far.st = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, far.other, 'metro.json'), 'utf8')).stations.find((x) => slug(x.name) === slug(far.st.name)) ?? far.st;
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    s = await state();
    check(`line ${far.ref} from ${far.start.name} to ${far.st.name}, in the area ${far.other}`, near(s, far.st), where(s, far.st));
    await shot('9_arrived_other_area');
  }
  if (process.env.LINES === '1') for (const l of net.stations.filter((x) => x.lines.length > 1)) {         // the map at every station where lines meet, to look at
    await page.goto(`http://localhost:${PORT}/?area=${area}&station=${slug(l.name)}&sky=day`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForSelector('#metro-go', { state: 'visible', timeout: 5000 });
    await press('#metro-go');
    await page.waitForSelector('#metro.open');
    await page.waitForFunction(() => window.__state.map === true);
    await page.waitForTimeout(900);
    await shot(`lines_${slug(l.name)}`);
  }
  check('no page errors', errors.length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await server.httpServer.close();
}
process.exit(checks.every(Boolean) ? 0 : 1);
