// The street life in the built viewer, in a headless browser: cars, cyclists, buses and walkers are there at midday and
// move; none stands in a building or on another; a car stops for the walker; the small hours and the rain are quieter;
// ?life=off leaves the streets empty. Pictures go to <outdir>.
// Usage: npm run build && node scripts/life.mjs <outdir> [area]        PHONE=1: a phone-sized touch screen
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'life-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const phone = !!process.env.PHONE;
const buildings = JSON.parse(readFileSync(resolve(root, 'dist/data', area, 'collision.json'), 'utf8')).buildings.map((b) => {
  const r = b.rings[0];
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const [x, y] of r) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return { rings: b.rings, x0, y0, x1, y1 };
});
const inRing = (r, x, y) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < ((r[j][0] - r[i][0]) * (y - r[i][1])) / (r[j][1] - r[i][1]) + r[i][0]) c = !c; return c; };
const indoors = (p) => buildings.some((b) => p.x > b.x0 && p.x < b.x1 && p.y > b.y0 && p.y < b.y1 && inRing(b.rings[0], p.x, p.y) && !b.rings.slice(1).some((h) => inRing(h, p.x, p.y)));
// the check stands beside the busiest long lane of the area: a quiet start would show nothing
const net = JSON.parse(readFileSync(resolve(root, 'dist/data', area, 'life/net.json'), 'utf8'));
const busy = net.lanes.map((l) => { const p = l[8], n = p.length; return { q: l[3], x0: p[0] / 10, y0: p[1] / 10, x1: p[n - 2] / 10, y1: p[n - 1] / 10 }; })
  .map((l) => ({ ...l, len: Math.hypot(l.x1 - l.x0, l.y1 - l.y0) })).filter((l) => l.len > 80).sort((a, b) => b.q - a.q)[0];
const hx = (busy.x1 - busy.x0) / busy.len, hy = (busy.y1 - busy.y0) / busy.len;
const here = { x: (busy.x0 + hx * 30 + hy * 7).toFixed(1), y: (busy.y0 + hy * 30 - hx * 7).toFixed(1), yaw: ((Math.atan2(-hx, hy) * 180) / Math.PI + 12).toFixed(1), pitch: -4 };
const server = await preview({ root, preview: { port: 4190, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true } : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const open = async (q, wait = 7000) => {
    await page.goto(`http://localhost:4190/?${new URLSearchParams({ area, ...here, ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(wait);
  };
  const state = () => page.evaluate(() => ({ ...window.__state.life, x: window.__state.x, y: window.__state.y, ms: window.__state.frameMs }));
  const all = () => page.evaluate(() => window.__life());
  const shot = (name) => page.screenshot({ path: resolve(out, `${phone ? 'phone_' : ''}${name}.png`) });

  // ---- a Tuesday at half past twelve
  await open({ when: 'tue-1230', sky: 'day' });
  const noon = await state();
  check('there is a network', noon.lanes > 0 && noon.paths > 0, `${noon.lanes} lanes, ${noon.paths} paths`);
  check('cars at midday', noon.cars >= 4, `${noon.cars} cars, ${noon.bikes} cyclists, ${noon.buses} bus(es); asked for ${JSON.stringify(noon.wanted)}`);
  check('walkers at midday', noon.walkers >= 8, `${noon.walkers}`);
  check('no more than was asked for', noon.cars <= noon.wanted.cars + 2 && noon.walkers <= noon.wanted.walkers + 2);
  await shot('1_midday');
  const a = await all();
  await page.waitForTimeout(3000);
  const b = await all();
  const speeds = b.vehicles.map((v) => v.v), going = speeds.filter((v) => v > 1).length;
  check('the traffic moves', going >= Math.max(2, b.vehicles.length / 3), `${going} of ${b.vehicles.length} under way, fastest ${Math.max(...speeds).toFixed(1)} m/s`);
  check('nothing goes faster than the town allows', Math.max(...speeds) <= 8.3 * 1.15);
  check('the walkers walk', a.walkers.length > 0 && a.walkers.some((w) => !b.walkers.some((o) => Math.hypot(o.x - w.x, o.y - w.y) < 0.5)), `${b.walkers.length} on foot`);
  let inside = 0, onTop = 0, looks = 0;
  for (let k = 0; k < 8; k++) {
    const s = await all();
    inside += [...s.vehicles, ...s.walkers].filter(indoors).length;
    const cars = s.vehicles.filter((v) => v.kind !== 'bike');
    for (let i = 0; i < cars.length; i++) for (let j = 0; j < i; j++) if (Math.hypot(cars[i].x - cars[j].x, cars[i].y - cars[j].y) < 1.6) onTop++;
    looks += s.vehicles.length + s.walkers.length;
    await page.waitForTimeout(1500);
  }
  check('nobody and nothing inside a building', inside === 0, `${inside} of ${looks} sightings`);
  check('no car on top of another', onTop === 0, `${onTop} times in 8 looks`);
  await shot('2_later');

  // ---- a car stops for the walker
  let tried = 0, stopped = 0, hit = 0;
  for (let k = 0; k < 4; k++) {
    const s = await all(), me = await state();
    const car = s.vehicles.filter((v) => v.kind === 'car' && v.v > 3 && Math.hypot(v.x - me.x, v.y - me.y) < 55).sort((p, q) => q.v - p.v)[0];
    if (!car) { await page.waitForTimeout(2500); continue; }
    const at = { x: car.x + car.hx * 14, y: car.y + car.hy * 14 };
    await page.evaluate(([x, y]) => window.__place(x, y), [at.x, at.y]);
    tried++;
    let nearest = 1e9, slow = 1e9;
    for (let i = 0; i < 12; i++) {
      await page.waitForTimeout(400);
      const now = await state(), t = await all();
      const c = t.vehicles.filter((v) => v.kind === 'car').sort((p, q) => Math.hypot(p.x - now.x, p.y - now.y) - Math.hypot(q.x - now.x, q.y - now.y))[0];
      if (c) { nearest = Math.min(nearest, Math.hypot(c.x - now.x, c.y - now.y)); slow = Math.min(slow, c.v); }
    }
    if (slow < 0.3 || nearest > 2.5) stopped++;        // stopped, or turned off before it came to them
    if (nearest < 1.2) hit++;
    if (k === 0) await shot('3_stopped_for_me');
  }
  check('a car stops for the walker in its way', tried > 0 && stopped > 0 && hit === 0, `${stopped} of ${tried} stopped or turned off, ${hit} came through`);

  // ---- the small hours, and rain
  await open({ when: 'wed-0330', sky: 'night' });
  const night = await state();
  check('the small hours are quiet', night.wanted.cars < noon.wanted.cars && night.wanted.walkers <= noon.wanted.walkers / 5, `asked for ${JSON.stringify(night.wanted)}`);
  await shot('4_small_hours');
  await open({ when: 'tue-1230', sky: 'day-rain' });
  const rain = await state();
  check('fewer out in the rain', rain.wanted.walkers < noon.wanted.walkers || noon.wanted.walkers < 3, `${rain.wanted.walkers} asked for, ${noon.wanted.walkers} when dry`);
  await shot('5_rain');

  // ---- switched off
  await open({ when: 'tue-1230', life: 'off' }, 3000);
  const off = await state();
  check('?life=off leaves the streets empty', off.cars + off.walkers + off.bikes + off.buses === 0);
  check('no error on the page', errors.length === 0, errors.slice(0, 3).join(' | '));
  check('the frame keeps up', noon.ms < 40, `${noon.ms.toFixed(1)} ms at midday`);
} finally {
  await browser.close();
  await server.close();
}
const bad = checks.filter((c) => !c).length;
console.log(bad ? `${bad} FAIL` : `all ${checks.length} checks passed`);
process.exit(bad ? 1 : 0);
