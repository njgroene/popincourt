// The parks in the built viewer, in a headless browser: every park behind its fence, its gates open by day and
// shut at night, the fence and a shut gate in the walker's way, the park one stands in left open until one has
// walked out, and nobody of the street life in a park that is shut. Pictures go to <outdir>.
// Usage: npm run build && node scripts/parks.mjs <outdir> [area]        PHONE=1: a phone-sized touch screen; PARKS=a|b: only those parks
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'parks-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const file = (f) => resolve(root, `${process.env.DIST || 'dist'}/data`, area, f);
if (!existsSync(file('parks.json'))) { console.log(`ok   ${area} has no parks.json: nothing to test`); process.exit(0); }
const data = (f) => JSON.parse(readFileSync(file(f), 'utf8'));
const parks = data('parks.json').parks, collision = data('collision.json');
// PARKS=<name>|<name>: only those parks (a check made local: the parks of the cells whose walkable content changed)
const only = process.env.PARKS ? process.env.PARKS.split('|') : null;
const timedAll = parks.filter((p) => !p.always);     // the viewer shuts them all; the walks below go to `timed`
const timed = timedAll.filter((p) => !only || only.includes(p.name));
if (!timed.length) { console.log(`ok   ${area} has no park that shuts: nothing to test`); process.exit(0); }
const phone = (process.env.PHONE ?? '') !== '';
const inRing = (ring, x, y) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const built = (x, y) => collision.buildings.some((b) => inRing(b.rings[0], x, y));
// ground the walker cannot stand on: beyond the area's outline, or on land that is closed (railway land, a river's lower quays)
const shut = (x, y) => !(collision.bounds ?? []).some((r) => inRing(r[0], x, y)) || (collision.closed ?? []).some((r) => inRing(r[0], x, y));
const clear = (x, y) => !shut(x, y) && ![[0, 0], [1.2, 0], [-1.2, 0], [0, 1.2], [0, -1.2]].some(([a, b]) => built(x + a, y + b));
const yawTo = (dx, dy) => (Math.atan2(-dx, dy) * 180) / Math.PI;   // the viewer's yaw: 0 north, positive towards the west

// gates to walk through: the way in from 2.6 m outside, straight along the gate's inward line; open ground on both sides
const gates = [];
for (const p of [...timed].sort((a, b) => b.gates.length - a.gates.length)) for (const g of p.gates) {
  const m = [(g.a[0] + g.b[0]) / 2, (g.a[1] + g.b[1]) / 2];
  const from = [m[0] - g.in[0] * 2.6, m[1] - g.in[1] * 2.6], to = [m[0] + g.in[0] * 3, m[1] + g.in[1] * 3];
  // (not a gate between two gardens side by side: who stands before it stands in the other, which stays open for them)
  if (clear(...from) && clear(...to) && inRing(p.ring, ...to) && !parks.some((o) => inRing(o.ring, ...from))) gates.push({ park: p, m, from, to, yaw: yawTo(g.in[0], g.in[1]) });
}
const trial = gates.filter((g, i) => gates.findIndex((o) => o.park === g.park) === i).slice(0, 6);   // one gate of each of six parks
// a stretch of fence away from every gate: the middle of a long side of the outline, open ground outside it
const fences = [];
for (const p of timed) for (let i = 0; i + 1 < p.ring.length && fences.length < 40; i++) {
  const [a, b] = [p.ring[i], p.ring[i + 1]], len = Math.hypot(b[0] - a[0], b[1] - a[1]);
  if (len < 9) continue;
  const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], n = [-(b[1] - a[1]) / len, (b[0] - a[0]) / len];
  const sgn = inRing(p.ring, m[0] + n[0] * 2, m[1] + n[1] * 2) ? 1 : -1, inn = [n[0] * sgn, n[1] * sgn];
  if (p.gates.some((g) => Math.hypot((g.a[0] + g.b[0]) / 2 - m[0], (g.a[1] + g.b[1]) / 2 - m[1]) < 8)) continue;
  const from = [m[0] - inn[0] * 2.6, m[1] - inn[1] * 2.6], to = [m[0] + inn[0] * 3, m[1] + inn[1] * 3];
  if (clear(...from) && clear(...to) && inRing(p.ring, ...to) && !inRing(p.ring, ...from)) fences.push({ park: p, from, yaw: yawTo(inn[0], inn[1]) });
}

const PORT = Number(process.env.PORT || 4187);   // PORT=: another, when that one is taken
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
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
  const name = (n) => resolve(out, `${phone ? 'phone_' : ''}${n}.png`);
  const open = async (q) => {
    await page.goto(`http://localhost:${PORT}/?${new URLSearchParams({ area, weather: 'clear', sound: 'off', ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForTimeout(2500);
  };
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, parks: window.__state.parks }));
  // stand at a place, face a way, walk for some seconds; where one ends
  const walk = async (from, yaw, seconds) => {
    await page.evaluate(([x, y, d]) => { window.__place(x, y); window.__turn(d); }, [...from, yaw]);
    await page.waitForTimeout(1300);                  // the parks look at the walker once a second
    if (phone) {
      const cdp = await page.context().newCDPSession(page);
      const pt = (y) => ({ x: 390 * 0.2, y, id: 1 });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [pt(844 * 0.55)] });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [pt(844 * 0.55 - 28)] });
      await page.waitForTimeout(seconds * 1000);
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    } else { await page.keyboard.down('KeyW'); await page.waitForTimeout(seconds * 1000); await page.keyboard.up('KeyW'); }
    await page.waitForTimeout(200);
    const s = await state();
    return [s.x, s.y];
  };

  // ---- by day
  const g0 = trial[0] ?? { from: [parks[0].ring[0][0], parks[0].ring[0][1]], yaw: 0 };
  await open({ when: 'tue-1230', x: g0.from[0], y: g0.from[1], yaw: g0.yaw });
  let s = await state();
  check('every park of the area is known to the viewer', s.parks.parks === parks.length, `${s.parks.parks} of ${parks.length}, ${s.parks.gates} gates`);
  // (but a garden the City posts as shut that day: the Hôtel de Ville's own opens on Fridays only)
  const today = await page.evaluate(() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; });
  const posted = parks.filter((p) => !p.always && p.posted && today >= p.posted.from && today <= p.posted.to && !(p.posted.week[1] && p.posted.week[1][0] <= 750 && p.posted.week[1][1] > 750));
  check('at half past twelve every park is open, but those the City posts as shut on a Tuesday', s.parks.shut === posted.length,
    `${s.parks.shut} shut${posted.length ? `; posted as shut: ${posted.map((p) => p.name).join(', ')}` : ''}`);
  check('the gates near the walker are drawn, and stand open', s.parks.drawn >= 1 && s.parks.ajar === s.parks.drawn, `${s.parks.drawn} park(s) drawn, ${s.parks.ajar} with open gates`);
  await page.screenshot({ path: name('gate_day') });
  check('there are gates to try', trial.length >= 1, `${trial.length} of ${gates.length} gates with open ground on both sides`);
  const through = [];
  for (const g of trial) {
    const end = await walk(g.from, g.yaw, 4);
    through.push(inRing(g.park.ring, ...end));
  }
  const passed = through.filter(Boolean).length;
  check('by day one walks in through a gate', trial.length > 0 && passed >= Math.ceil(trial.length * 0.75), `${passed} of ${trial.length} gates (${trial.filter((_, i) => !through[i]).map((g) => g.park.name || 'a garden').join(', ') || 'all'})`);
  const tries = fences.filter((f, i) => fences.findIndex((o) => o.park === f.park) === i).slice(0, 5);
  let over = 0;
  for (const f of tries) { const end = await walk(f.from, f.yaw, 4); if (inRing(f.park.ring, ...end)) over++; }
  check('the fence stops the walker', tries.length > 0 && over === 0, `${over} of ${tries.length} stretches of fence walked through`);
  const day = await page.evaluate(() => window.__life?.() ?? null);

  // ---- at night
  const good = trial.filter((_, i) => through[i]);
  const g1 = good[0] ?? g0;
  await open({ when: 'tue-2300', x: g1.from[0], y: g1.from[1], yaw: g1.yaw });
  s = await state();
  check('at eleven at night every park that shuts is shut', s.parks.shut === timedAll.length, `${s.parks.shut} of ${timedAll.length}`);
  await page.waitForTimeout(1500);
  s = await state();
  check('their gates are drawn across', s.parks.drawnTimed >= 1 && s.parks.ajarTimed === 0, `${s.parks.drawnTimed} park(s) that shut drawn, ${s.parks.ajarTimed} with open gates`);
  await page.screenshot({ path: name('gate_night') });
  let entered = 0;
  for (const g of good) { const end = await walk(g.from, g.yaw, 4); if (inRing(g.park.ring, ...end)) entered++; }
  check('a shut gate stops the walker', good.length > 0 && entered === 0, `${entered} of ${good.length} shut gates walked through`);
  // nobody of the street life inside a shut park, looked at a few times
  if (day) {
    let inside = 0, looks = 0;
    for (let i = 0; i < 6; i++) {
      await page.waitForTimeout(1500);
      const l = await page.evaluate(() => window.__life());
      looks += l.walkers.length;
      inside += l.walkers.filter((w) => timedAll.some((p) => inRing(p.ring, w.x, w.y))).length;
    }
    check('nobody walks in a park that is shut', inside === 0, `${inside} of ${looks} sightings`);
  }
  // shut in at closing time: the park one stands in stays open, and shuts behind one
  if (good.length) {
    const g = good[0];
    const end = await walk(g.to, g.yaw + 180, 5);
    await page.waitForTimeout(2200);
    s = await state();
    check('the park one stands in lets one out, then shuts', !inRing(g.park.ring, ...end) && s.parks.shut === timedAll.length, `out: ${!inRing(g.park.ring, ...end)}, ${s.parks.shut} of ${timedAll.length} shut`);
  }
  check('no page errors', errors.filter((e) => !/pointer ?lock/i.test(e)).length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
}
const bad = checks.filter((c) => !c).length;
console.log(`${checks.length - bad} of ${checks.length} checks passed`);
process.exit(bad ? 1 : 0);
