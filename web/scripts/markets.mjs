// The open-air markets in the built viewer, in a headless browser: stalls that come with the hour in Paris and
// go after it, the choice to have them always, the word at the foot of the screen, the walker stopped by a
// stall, and the pitches on the map. Pictures of each moment go to <outdir>.
// Usage: npm run build && node scripts/markets.mjs <outdir> [area]
// PHONE=1: a phone-sized touch screen, upright; PHONE=land: the same on its side; PHONE=small: a small phone.
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'market-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const all = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'markets.json'), 'utf8')).markets;
if (!all.length) { console.log(`no market in ${area}: nothing to test`); process.exit(0); }
const kind = process.env.PHONE ?? '', phone = kind !== '';
const screen = { 1: [390, 844], land: [844, 390], small: [320, 568] }[kind] ?? [1280, 720];
const SHORT = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
const pad = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}${String(m % 60).padStart(2, '0')}`;
// the market with the most stalls, a day it is held and one it is not; a place in an aisle facing along its
// longest run of stalls, and the middle of that run (inside a stall)
const market = [...all].sort((a, b) => b.solids.length - a.solids.length)[0];
const dayOn = market.hours.findIndex((h) => h), dayOff = market.hours.findIndex((h) => !h);
const [t0, t1] = market.hours[dayOn];
// a moment it is shut: a day it is not held; a market held every day (a flower market) is shut two hours before it opens
const shut = dayOff >= 0 ? `${SHORT[dayOff]}-0900` : `${SHORT[dayOn]}-${pad((t0 + 1440 - 120) % 1440)}`;
const run = [...market.solids].sort((a, b) => Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]) - Math.hypot(a[1][0] - a[0][0], a[1][1] - a[0][1]))[0];
const len = Math.hypot(run[1][0] - run[0][0], run[1][1] - run[0][1]), dep = Math.hypot(run[3][0] - run[0][0], run[3][1] - run[0][1]);
const u = [(run[1][0] - run[0][0]) / len, (run[1][1] - run[0][1]) / len], n = [(run[3][0] - run[0][0]) / dep, (run[3][1] - run[0][1]) / dep];
const aisle = [run[3][0] + u[0] * len / 2 + n[0] * 1.3, run[3][1] + u[1] * len / 2 + n[1] * 1.3];
const inside = [run[0][0] + u[0] * len / 2 + n[0] * dep / 2, run[0][1] + u[1] * len / 2 + n[1] * dep / 2];
const yawAlong = (Math.atan2(-u[0], u[1]) * 180) / Math.PI, yawInto = (Math.atan2(n[0], -n[1]) * 180) / Math.PI;   // along the row; towards the stall
const inRing = (ring, x, y) => {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
};
const inStall = (x, y) => market.solids.some((r) => inRing(r, x, y));

const PORT = Number(process.env.PORT || 4185);   // another port when another run holds this one
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const fresh = async () => {
    const context = await browser.newContext(phone
      ? { viewport: { width: screen[0], height: screen[1] }, deviceScaleFactor: 2, hasTouch: true, isMobile: true }
      : { viewport: { width: 1280, height: 720 } });
    const page = await context.newPage();
    page.errors = [];
    page.on('pageerror', (e) => page.errors.push(String(e)));
    return page;
  };
  let page = await fresh();
  const press = (sel) => (phone ? page.tap(sel) : page.click(sel));
  const shot = (name) => page.screenshot({ path: resolve(out, `${phone ? `phone${kind === '1' ? '' : kind}_` : ''}${name}.png`) });
  const open = async (q) => {
    await page.goto(`http://localhost:${PORT}/?${new URLSearchParams({ area, sky: 'day', ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForTimeout(600);
  };
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, map: window.__state.map, m: window.__state.markets }));
  const note = () => page.evaluate(() => { const e = document.querySelector('#market-note'); return e && getComputedStyle(e).display !== 'none' ? e.querySelector('.words').textContent : ''; });   // the words, not the eye's key
  const overlaps = (sels) => page.evaluate((list) => {
    const boxes = list.map((q) => [q, document.querySelector(q)]).filter(([, e]) => e && getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).opacity !== '0' && e.getClientRects().length)
      .map(([q, e]) => [q, e.getBoundingClientRect()]);
    const hit = [];
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i][1], b = boxes[j][1];
      if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) hit.push(boxes[i][0] + ' on ' + boxes[j][0]);
    }
    for (const [q, b] of boxes) if (b.left < -1 || b.right > innerWidth + 1 || b.top < -1 || b.bottom > innerHeight + 1) hit.push(q + ' off the screen');
    return hit;
  }, sels);
  const parts = ['#market-note', '#metro-go', '#metro-note', '#hint', '#sky', '#minimap', '#credit'];
  const clear = async (what) => { const hit = await overlaps(parts); check(what, hit.length === 0, hit.join(', ')); };
  const at = { x: aisle[0].toFixed(2), y: aisle[1].toFixed(2), yaw: yawAlong.toFixed(0) };
  console.log(`${market.name}: ${market.solids.length} runs of stalls; held ${SHORT[dayOn]} ${pad(t0)}-${pad(t1)}, ${dayOff >= 0 ? `not on ${SHORT[dayOff]}` : 'every day'}; shut at ${shut}`);

  // ---- a day it is not held: no stalls, and the note says when it is, with the way to see it all the same
  await open({ ...at, when: shut });
  let s = await state();
  check('a moment the market is shut: no stalls', s.m.mode === 'hours' && !s.m.standing.includes(market.id) && s.m.ready.length === 0, JSON.stringify(s.m));
  let text = await note();
  check('the card names the market, its days and that it is closed', text.includes(market.name) && /Mon|Tue|Wed|Thu|Fri|Sat|Sun/.test(text) && /closed now$/.test(text), text);
  await clear('note, menus and mini map lie clear of each other');
  await shot('1_not_held');
  // walking where a stall would stand: nothing stops the walker
  await page.evaluate((deg) => window.__turn(deg), yawInto);
  const walk = async (ms) => {
    if (phone) {   // the left thumb pushes forward
      const [w, h] = screen;
      const cdp = await page.context().newCDPSession(page);
      const pt = (y) => ({ x: w * 0.2, y, id: 1 });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [pt(h * 0.55)] });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [pt(h * 0.55 - 28)] });
      await page.waitForTimeout(ms);
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    } else { await page.keyboard.down('KeyW'); await page.waitForTimeout(ms); await page.keyboard.up('KeyW'); }
    await page.waitForTimeout(200);
  };
  await walk(2200);
  s = await state();
  const through = (s.x - aisle[0]) * -n[0] + (s.y - aisle[1]) * -n[1];
  check('with no market the walker crosses the place of a stall', through > 1.8, `${through.toFixed(2)} m towards it`);

  // ---- the way to see it all the same
  await open({ ...at, when: shut });
  await press('#market-note button');
  await page.waitForFunction((id) => window.__state.markets.ready.includes(id), market.id, { timeout: 30000 });
  s = await state();
  check('the eye on the card: the stalls come', s.m.mode === 'always' && s.m.ready.includes(market.id), JSON.stringify(s.m));
  await page.waitForTimeout(1500);
  text = await note();
  check('the card says they are shown outside their hours', /closed, shown anyway$/.test(text), text);
  check('the eye is lit', await page.evaluate(() => document.querySelector('#market-note .eye').classList.contains('on')));
  await clear('with the stalls up nothing lies on anything else');
  await shot('2_always');
  await page.evaluate((deg) => window.__turn(deg), yawInto);
  await walk(2200);
  s = await state();
  const stopped = (s.x - aisle[0]) * -n[0] + (s.y - aisle[1]) * -n[1];
  check('a stall stops the walker', stopped < 1.3 && !inStall(s.x, s.y), `${stopped.toFixed(2)} m towards it`);
  // the eye again: gone; and with a thumb resting on the screen to walk, a tap on it still counts
  await press('#market-note .eye');
  await page.waitForFunction(() => window.__state.markets.ready.length === 0, null, { timeout: 10000 });
  s = await state();
  check('the eye again: the stalls go', s.m.mode === 'hours' && !(await page.evaluate(() => document.querySelector('#market-note .eye').classList.contains('on'))), JSON.stringify(s.m));
  if (phone) {
    const b = await page.evaluate(() => { const r = document.querySelector('#market-note .eye').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; });
    const cdp = await page.context().newCDPSession(page);
    const thumb = { x: screen[0] * 0.15, y: screen[1] * 0.5, id: 1 };
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb] });
    await page.waitForTimeout(250);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb, { x: b[0], y: b[1], id: 2 }] });
    await page.waitForTimeout(80);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [thumb] });
    await page.waitForTimeout(250);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  } else await page.keyboard.press('KeyK');
  await page.waitForFunction((id) => window.__state.markets.ready.includes(id), market.id, { timeout: 30000 }).catch(() => {});
  s = await state();
  check(phone ? 'a tap on the eye while a thumb rests on the screen' : 'the key K', s.m.mode === 'always' && s.m.ready.includes(market.id), JSON.stringify(s.m));
  // the menu holds the choice
  await press('#sky > button');
  await page.waitForSelector('#sky.open');
  const row = await page.evaluate(() => [...document.querySelectorAll('#sky .row.markets a')].map((a) => [a.textContent, a.classList.contains('on')]));
  check('the menu has the choice, "always" lit', row.length === 2 && row[1][1] && !row[0][1], JSON.stringify(row));
  const wide = await page.evaluate(() => { const b = document.querySelector('#sky .sheet').getBoundingClientRect(); return b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1; });
  check('the menu fits on the screen', wide);
  await shot('3_menu');
  await press('#sky .row.markets a[data-mode="hours"]');
  await page.waitForFunction(() => window.__state.markets.ready.length === 0, null, { timeout: 10000 });
  s = await state();
  check('"at their hours": the stalls go', s.m.mode === 'hours' && s.m.ready.length === 0, JSON.stringify(s.m));
  await press('#sky .row.markets a[data-mode="always"]');
  await page.waitForFunction((id) => window.__state.markets.ready.includes(id), market.id, { timeout: 30000 });
  // the choice is kept for the next visit
  await open({ ...at, when: shut });
  s = await state();
  check('the choice is kept for the next visit', s.m.mode === 'always' && s.m.ready.includes(market.id), JSON.stringify(s.m));
  // set down inside a stall: stepped out of it
  await open({ x: inside[0].toFixed(2), y: inside[1].toFixed(2), when: shut });
  await page.waitForTimeout(800);
  s = await state();
  check('a walker set down inside a stall is stepped out of it', !inStall(s.x, s.y), `(${s.x.toFixed(1)}, ${s.y.toFixed(1)})`);
  // the pitches on the map
  if (phone) await page.tap('#minimap'); else await page.keyboard.press('KeyM');
  await page.waitForFunction(() => window.__state.map === true);
  await page.waitForTimeout(900);
  check('the note stands aside for the map', (await note()) === '');
  await shot('4_map');
  check('no page errors', page.errors.length === 0, page.errors.join(' | '));
  await page.context().close();

  // ---- a fresh visitor, by the clock
  page = await fresh();
  await open({ ...at, when: `${SHORT[dayOn]}-${pad(t0 + 60)}` });
  s = await state();
  check('held at this hour: the stalls are up', s.m.mode === 'hours' && s.m.ready.includes(market.id), JSON.stringify(s.m));
  text = await note();
  check('the card says it is open and until when', /open until \d+:\d\d$/.test(text), text);
  await shot('5_open');
  await open({ ...at, when: `${SHORT[dayOn]}-${pad(t1 + 15)}` });
  s = await state();
  check('a quarter of an hour after it closes: gone', s.m.ready.length === 0 && !s.m.standing.includes(market.id), JSON.stringify(s.m));
  await open({ ...at, markets: 'always' });
  s = await state();
  check('?markets=always', s.m.mode === 'always' && s.m.ready.includes(market.id), JSON.stringify(s.m));
  await open({ ...at, shot: '1' });
  s = await state();
  check('a picture taken by a script has no markets unless it asks', s.m.mode === 'never' && s.m.ready.length === 0, JSON.stringify(s.m));
  await open({ ...at, sky: 'now' });
  s = await state();
  const real = all.filter((m) => { const h = m.hours[SHORT.indexOf(s.m.day)]; return h && s.m.minutes >= h[0] && s.m.minutes < h[1]; }).map((m) => m.id);
  check(`by the real clock (${s.m.day} ${pad(s.m.minutes)} in Paris) the markets held now stand`, s.m.mode === 'hours' && s.m.standing.join() === real.join(), `${s.m.standing.join() || 'none'}`);
  check('no page errors', page.errors.length === 0, page.errors.join(' | '));
} finally {
  await browser.close();
  await server.httpServer.close();
}
console.log(checks.every(Boolean) ? 'all checks passed' : `${checks.filter((c) => !c).length} check(s) FAILED`);
process.exit(checks.every(Boolean) ? 0 : 1);
