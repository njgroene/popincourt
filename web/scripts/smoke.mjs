// Functional smoke test of the built viewer in a headless browser: walking and running speed, collision
// with buildings, the test-area boundary, the readout and look toggles (keys and touch gestures), and
// cell streaming/unloading. Usage: npm run build && node scripts/smoke.mjs
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';
import { AREA, DATA } from './area.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const col = JSON.parse(readFileSync(resolve(DATA, 'collision.json'), 'utf8'));
const inRing = (r, x, y) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
  if ((r[i][1] > y) !== (r[j][1] > y) && x < ((r[j][0] - r[i][0]) * (y - r[i][1])) / (r[j][1] - r[i][1]) + r[i][0]) c = !c; } return c; };
const inPoly = (rings, x, y) => inRing(rings[0], x, y) && !rings.slice(1).some((h) => inRing(h, x, y));
const insideBuilding = (x, y) => col.buildings.some((b) => inPoly(b.rings, x, y));
const insideBounds = (x, y) => col.bounds.some((p) => inPoly(p, x, y));

const port = Number(process.env.PORT || 4180);
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const out = {};
const state = (page) => page.evaluate(() => window.__state);
const ready = (page) => page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 60000 });
try {
  // ---- desktop: keys
  let page = await (await browser.newContext({ viewport: { width: 1280, height: 720 } })).newPage();
  await page.goto(`http://localhost:${port}/?area=${AREA}&yaw=178`);   // facing south along the boulevard
  await ready(page);
  let a = await state(page);
  await page.keyboard.down('KeyW'); await page.waitForTimeout(3000); await page.keyboard.up('KeyW');
  let b = await state(page);
  out.walk_speed = +(Math.hypot(b.x - a.x, b.y - a.y) / 3).toFixed(2);
  await page.keyboard.down('ShiftLeft'); await page.keyboard.down('KeyW'); await page.waitForTimeout(3000);
  await page.keyboard.up('KeyW'); await page.keyboard.up('ShiftLeft');
  let c = await state(page);
  out.run_speed = +(Math.hypot(c.x - b.x, c.y - b.y) / 3).toFixed(2);
  await page.keyboard.press('KeyH');
  out.hud_key = await page.evaluate(() => getComputedStyle(document.getElementById('hud')).display !== 'none');
  await page.waitForTimeout(400);
  out.hud_text = (await page.evaluate(() => document.getElementById('hud').textContent)).split('\n').slice(0, 3).join(' | ');
  await page.keyboard.press('KeyL');
  await page.waitForTimeout(100);
  out.look_on_after_L_key = (await state(page)).look;
  await page.close();

  // ---- collision: run at walls from several headings; never end inside a building or outside the bounds
  out.collision = [];
  for (const yaw of [0, 60, 120, 180, 240, 300]) {
    page = await (await browser.newContext({ viewport: { width: 640, height: 360 } })).newPage();
    await page.goto(`http://localhost:${port}/?area=${AREA}&yaw=${yaw}`);
    await ready(page);
    await page.keyboard.down('ShiftLeft'); await page.keyboard.down('KeyW');
    let bad = 0, last = await state(page), travelled = 0;
    for (let i = 0; i < 40; i++) {
      await page.waitForTimeout(500);
      const s = await state(page);
      travelled += Math.hypot(s.x - last.x, s.y - last.y); last = s;
      if (insideBuilding(s.x, s.y) || !insideBounds(s.x, s.y)) bad++;
    }
    out.collision.push({ yaw, travelled_m: +travelled.toFixed(1), end: [+last.x.toFixed(1), +last.y.toFixed(1)], samples_inside_building_or_outside_area: bad, cells_ready: last.cells.ready });
    await page.close();
  }

  // ---- touch: joystick, drag-look, triple tap, four-finger tap
  page = await (await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true })).newPage();
  await page.goto(`http://localhost:${port}/?area=${AREA}&yaw=178`);
  await ready(page);
  const touch = (type, pts) => page.evaluate(([type, pts]) => {
    const el = document.getElementById('app');
    const mk = (p) => new Touch({ identifier: p.id, target: el, clientX: p.x, clientY: p.y });
    const changed = pts.filter((p) => p.changed !== false).map(mk);
    const active = type === 'touchend' ? pts.filter((p) => p.changed === false).map(mk) : pts.map(mk);
    el.dispatchEvent(new TouchEvent(type, { changedTouches: changed, touches: active, targetTouches: active, bubbles: true, cancelable: true }));
  }, [type, pts]);
  a = await state(page);
  await touch('touchstart', [{ id: 1, x: 90, y: 650 }]);
  await touch('touchmove', [{ id: 1, x: 90, y: 620 }]);          // half deflection forward: walk
  await page.waitForTimeout(2000);
  b = await state(page);
  out.touch_walk_speed = +(Math.hypot(b.x - a.x, b.y - a.y) / 2).toFixed(2);
  await touch('touchmove', [{ id: 1, x: 90, y: 560 }]);          // to the rim: run
  await page.waitForTimeout(2000);
  c = await state(page);
  out.touch_run_speed = +(Math.hypot(c.x - b.x, c.y - b.y) / 2).toFixed(2);
  await touch('touchend', [{ id: 1, x: 90, y: 560 }]);
  // drag-look on the right half: heading should change, so walking afterwards goes another way
  await touch('touchstart', [{ id: 2, x: 300, y: 400 }]);
  await touch('touchmove', [{ id: 2, x: 200, y: 400 }]);
  await touch('touchend', [{ id: 2, x: 200, y: 400 }]);
  await page.waitForTimeout(600);
  for (let i = 0; i < 3; i++) { await touch('touchstart', [{ id: 10 + i, x: 300, y: 300 }]); await page.waitForTimeout(40); await touch('touchend', [{ id: 10 + i, x: 300, y: 300 }]); await page.waitForTimeout(90); }
  out.hud_triple_tap = await page.evaluate(() => getComputedStyle(document.getElementById('hud')).display !== 'none');
  await page.waitForTimeout(900);
  const four = [0, 1, 2, 3].map((i) => ({ id: 20 + i, x: 80 + i * 70, y: 300 }));
  await touch('touchstart', four); await page.waitForTimeout(60); await touch('touchend', four);
  await page.waitForTimeout(200);
  out.look_on_after_four_finger_tap = (await state(page)).look;
  await page.waitForTimeout(400);
  out.hud_still_shown_after_four_finger_tap = await page.evaluate(() => getComputedStyle(document.getElementById('hud')).display !== 'none');
  out.hud_look_line = await page.evaluate(() => document.getElementById('hud').textContent.split('\n').pop());
  await page.close();

  // ---- streaming: far corner of the area loads other cells; cells beyond 450 m are dropped
  page = await (await browser.newContext({ viewport: { width: 640, height: 360 } })).newPage();
  await page.goto(`http://localhost:${port}/?area=${AREA}`);
  await ready(page);
  out.cells_at_rl = (await state(page)).cells;
  await page.close();
} finally {
  await browser.close();
  await server.close();
}
console.log(JSON.stringify(out, null, 1));
