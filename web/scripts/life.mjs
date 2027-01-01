// The street life in the built viewer, in a headless browser: cars, cyclists, buses and walkers are there at midday and
// move; none stands in a building or on another; a car stops for the walker; the small hours and the rain are quieter;
// seated guests leave when the café or the park shuts, and ?life=off leaves the streets empty. Pictures go to <outdir>.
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
const data = (file) => JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, file), 'utf8'));
const { bounds, buildings: footprints } = data('collision.json');
const buildings = footprints.map((b) => {
  const r = b.rings[0];
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const [x, y] of r) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return { rings: b.rings, x0, y0, x1, y1 };
});
const inRing = (r, x, y) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < ((r[j][0] - r[i][0]) * (y - r[i][1])) / (r[j][1] - r[i][1]) + r[i][0]) c = !c; return c; };
const indoors = (p) => buildings.some((b) => p.x > b.x0 && p.x < b.x1 && p.y > b.y0 && p.y < b.y1 && inRing(b.rings[0], p.x, p.y) && !b.rings.slice(1).some((h) => inRing(h, p.x, p.y)));
// the check stands beside the busiest long lane of the area: a quiet start would show nothing
const net = data('life/net.json');
const busy = net.lanes.map((l) => { const p = l[8], n = p.length; return { q: l[3], x0: p[0] / 10, y0: p[1] / 10, x1: p[n - 2] / 10, y1: p[n - 1] / 10 }; })
  .map((l) => ({ ...l, len: Math.hypot(l.x1 - l.x0, l.y1 - l.y0) })).filter((l) => l.len > 80).sort((a, b) => b.q - a.q)[0];
const hx = (busy.x1 - busy.x0) / busy.len, hy = (busy.y1 - busy.y0) / busy.len;
const here = { x: (busy.x0 + hx * 30 + hy * 7).toFixed(1), y: (busy.y0 + hy * 30 - hx * 7).toFixed(1), yaw: ((Math.atan2(-hx, hy) * 180) / Math.PI + 12).toFixed(1), pitch: -4 };
const PORT = Number(process.env.PORT || 4192);   // another port when another run holds this one
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true } : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const open = async (q, wait = 7000) => {
    await page.goto(`http://localhost:${PORT}/?${new URLSearchParams({ area, ...here, ...q })}`);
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
  check('nothing goes faster than the town allows', Math.max(...speeds) <= 8.3 * 1.5 * 1.15);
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

  // ---- nothing stays jammed: half a minute's watch, and no vehicle stands through a quarter of one (a bus at its stop apart)
  const still = new Map();
  let longest = 0, jammed = new Set();
  for (let k = 0; k < 16; k++) {
    const s = await all();
    for (const v of s.vehicles) {
      const n = v.v < 0.2 && v.halt <= 0 ? (still.get(v.id) ?? 0) + 1 : 0;
      still.set(v.id, n); longest = Math.max(longest, n);
      if (n >= 8) jammed.add(`${v.kind}${v.turn ? ' in a turn' : ''}, ${v.left.toFixed(0)} m from the end of its lane${v.next < 0 ? ' (a dead end)' : ''}, waited ${v.wait.toFixed(0)} s at the crossing`);
    }
    await page.waitForTimeout(2000);
  }
  check('no jam', jammed.size === 0, `${jammed.size} vehicle(s) stood more than 15 s; the longest stand ${longest * 2} s${jammed.size ? `: ${[...jammed].slice(0, 6).join(' | ')}` : ''}`);
  await shot('2b_after_the_watch');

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

  // ---- the weather and the hour, changed on the page: the walkers follow, the clock follows
  await open({ when: 'tue-1230' });
  const press = (sel) => (phone ? page.tap(sel) : page.click(sel));
  const umbrellas = async () => (await all()).walkers.filter((w) => w.name.startsWith('umbrella')).length;
  await press('#sky .quick button[data-key="clear"]');
  await page.waitForTimeout(6000);
  const dry = await umbrellas();
  await press('#sky .quick button[data-key="rain"]');
  await page.waitForTimeout(6500);
  const up = await umbrellas(), abroad = (await all()).walkers.length;
  check('rain from the button: umbrellas go up', dry === 0 && up > 0, `${up} of ${abroad} under an umbrella, ${dry} before`);
  await shot('6_rain_from_the_button');
  await press('#sky .quick button[data-key="clear"]');
  await page.waitForTimeout(6500);
  check('and are put away when it clears', (await umbrellas()) === 0, `${await umbrellas()} left`);
  const lit = await page.evaluate(() => [...document.querySelectorAll('#sky .quick button[data-key].on')].map((b) => b.dataset.key).join());
  check('the button of the weather shown is marked', lit === 'clear', lit);
  await press('#sky > button');
  await page.evaluate(() => { const i = document.querySelector('#sky .time input'); i.value = '1290'; i.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForTimeout(5000);
  const late = await page.evaluate(() => ({ clock: window.__state.clock, night: window.__state.sky.night, shown: document.querySelector('#sky .time output').textContent }));
  check('the slider sets the hour', late.clock.endsWith('21:30') && late.shown === '21:30' && late.night > 0.5, `${late.clock}, night ${late.night}`);
  await shot('7_slider');
  const box = await page.evaluate(() => { const r = document.querySelector('#sky .sheet').getBoundingClientRect(); return r.right <= innerWidth && r.width > 0; });
  check('the sheet with the slider fits the screen', box);

  // ---- the seats of a café with a known closing time and a garden with benches
  const seats = data('life/seats.json'), gardens = data('parks.json').parks.filter((p) => !p.always);
  const groups = new Map();
  for (const seat of seats) if (seat[4] > 0) {
    if (!groups.has(seat[4])) groups.set(seat[4], []);
    groups.get(seat[4]).push(seat);
  }
  if (groups.size) {
    const { places, tables } = data('hours.json');
    const terrace = [...groups.values()].sort((a, b) => b.length - a.length).find(([[x, y, , , row]]) => {
      if (!bounds.some((r) => inRing(r[0], x, y))) return false;
      const week = tables[places[row - 1][0]];
      return week[1].some(([a, b]) => a <= 1140 && 1140 < b) && !week[1].some(([, b]) => b > 1620) && !week[2].some(([a]) => a <= 180);
    });
    if (terrace) {
      const [x, y, , , row] = terrace[0];
      const guests = async () => (await all()).seated.filter((s) => s.row === row).length;
      const angle = terrace[0][3] * Math.PI / 180;
      const at = { x: x + 5 * Math.cos(angle), y: y + 5 * Math.sin(angle), yaw: terrace[0][3] + 90 };
      await open({ ...at, when: 'tue-1900', sky: 'day' }, 2500);
      const full = await guests();
      check('an open terrace has guests', full > 0 && full <= terrace.length && (await state()).seated <= 48, `${full} of ${terrace.length} chairs, ${(await state()).seated} seated nearby`);
      await shot('8_terrace');
      if (full >= 8) {
        await open({ ...at, when: 'tue-1900', sky: 'day-rain' }, 2000);
        const wet = await guests();
        check('rain thins the same terrace', wet < full, `${wet} guests in the rain, ${full} when dry`);
      }
      await open({ ...at, when: 'wed-0300', sky: 'night' }, 2000);
      check('no guests after closing', await guests() === 0);
    }
  }
  const benches = seats.filter((s) => s[4] < 0);
  const gates = gardens.flatMap((p) => p.gates.map((g) => {
    const x = g.a[0] - 2 * g.in[0], y = g.a[1] - 2 * g.in[1];
    const n = benches.filter(([a, b]) => Math.hypot(a - x, b - y) < 35 && inRing(p.ring, a, b)).length;
    return { x, y, p, n };
  })).filter((g) => g.n && bounds.some((r) => inRing(r[0], g.x, g.y)) && !inRing(g.p.ring, g.x, g.y)).sort((a, b) => b.n - a.n);
  if (gates.length) {
    const { x, y, p } = gates[0];
    const sitting = async () => (await all()).seated.filter((s) => s.row < 0 && inRing(p.ring, s.x, s.y)).length;
    await open({ x, y, when: 'tue-1300', sky: 'day' }, 2500);
    const count = await sitting();
    check('people on the benches of an open garden', count > 0, `${p.name}, ${count} seated`);
    await page.evaluate(() => { const i = document.querySelector('#sky .time input'); i.value = '1380'; i.dispatchEvent(new Event('input')); });
    await page.waitForTimeout(2400);
    check('nobody seated in a shut garden', (await sitting()) === 0 && (await page.evaluate(() => window.__state.parks.shut)) > 0);
  }

  // ---- switched off
  await open({ when: 'tue-1230', life: 'off' }, 3000);
  const off = await state();
  check('?life=off leaves the streets empty', off.seated + off.cars + off.walkers + off.bikes + off.buses === 0);
  check('no error on the page', errors.length === 0, errors.slice(0, 3).join(' | '));
  check('the frame keeps up', noon.ms < 40, `${noon.ms.toFixed(1)} ms at midday`);
} finally {
  await browser.close();
  await server.close();
}
const bad = checks.filter((c) => !c).length;
console.log(bad ? `${bad} FAIL` : `all ${checks.length} checks passed`);
process.exit(bad ? 1 : 0);
