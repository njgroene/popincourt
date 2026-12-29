// Opening hours in the built viewer, in a headless browser: the places open and shut by the one clock, an open
// shop is lit at night and a shut one is dark, the tables of a terrace are out and in the walker's way only
// while its café is open, and a script's picture with no hour shows every place open. Pictures go to <outdir>.
// Usage: npm run build && node scripts/hours.mjs <outdir> [area]        PHONE=1: a phone-sized touch screen
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'hours-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const data = (f) => JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, f), 'utf8'));
const hours = data('hours.json'), collision = data('collision.json');
const kind = process.env.PHONE ?? '', phone = kind !== '';
const screen = { 1: [390, 844] }[kind] ?? [1280, 720];
const SHORT = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
const pad = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}${String(m % 60).padStart(2, '0')}`;
const openAt = (week, day, m) => week[day].some(([a, b]) => a <= m && m < b) || week[(day + 6) % 7].some(([, b]) => m + 1440 < b);
const isOpen = (row, day, m) => { const p = hours.places[row - 1]; return !p || openAt(hours.tables[p[0]], day, m); };
const countOpen = (day, m) => hours.places.filter((p) => p && openAt(hours.tables[p[0]], day, m)).length;
const kept = hours.places.filter(Boolean).length;
const inRing = (ring, x, y) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const built = (x, y) => collision.buildings.some((b) => inRing(b.rings[0], x, y));
const yawTo = (dx, dy) => (Math.atan2(-dx, dy) * 180) / Math.PI;   // the viewer's yaw: 0 north, positive towards the west

// a shop with a front that is open on a winter Tuesday after dark, shut later that night and shut on Sunday morning
const TUE = 1, SUN = 6, EVENING = 18 * 60 + 30, LATE = 22 * 60 + 30, MORNING = 11 * 60;
const fronts = hours.places.map((p, i) => ({ p, row: i + 1 })).filter(({ p, row }) => p && (p[2] === 2 || p[2] === 3) && !p[1] && (p[5] || p[6])
  && isOpen(row, TUE, EVENING) && isOpen(row, TUE, MORNING) && !isOpen(row, TUE, LATE) && !isOpen(row, SUN, MORNING))
  .map(({ p, row }) => ({ row, x: p[3] + p[5] * 6.5, y: p[4] + p[6] * 6.5, yaw: yawTo(-p[5], -p[6]) }))
  .filter((f) => !built(f.x, f.y) && !built(f.x - 1, f.y) && !built(f.x + 1, f.y) && !built(f.x, f.y - 1) && !built(f.x, f.y + 1));
// terraces against a wall, open at lunch on Tuesday and shut before dawn: the way in from the pavement side
const LUNCH = 13 * 60, DAWN = 4 * 60 + 30;
const terraces = [];
for (const [k, row] of collision.timed ?? []) {
  const ring = collision.solids[k];
  if (ring.length !== 4 || !isOpen(row, TUE, LUNCH) || isOpen(row, TUE, DAWN)) continue;
  const c = [0, 1].map((j) => ring.reduce((s, q) => s + q[j], 0) / 4);
  const e0 = [ring[1][0] - ring[0][0], ring[1][1] - ring[0][1]], e1 = [ring[2][0] - ring[1][0], ring[2][1] - ring[1][1]];
  const short = Math.hypot(...e0) < Math.hypot(...e1) ? e0 : e1, n = Math.hypot(...short);
  for (const sgn of [1, -1]) {
    const s = [(short[0] / n) * sgn, (short[1] / n) * sgn];
    const from = [c[0] + s[0] * 2.4, c[1] + s[1] * 2.4];
    if (!built(...from) && built(c[0] - s[0] * 1.3, c[1] - s[1] * 1.3)) terraces.push({ row, c, from, yaw: yawTo(-s[0], -s[1]) });
  }
}

const port = Number(process.env.PORT || 4188);
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone
    ? { viewport: { width: screen[0], height: screen[1] }, deviceScaleFactor: 2, hasTouch: true, isMobile: true }
    : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage(), probe = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const name = (n) => resolve(out, `${phone ? 'phone_' : ''}${n}.png`);
  const open = async (q) => {
    await page.bringToFront();
    await page.goto(`http://localhost:${port}/?${new URLSearchParams({ area, ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForTimeout(1500);
  };
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, h: window.__state.hours, clock: window.__state.clock, sky: window.__state.sky }));
  // the middle of the picture, where the front stands: its pixels, to compare two hours
  const middle = async (file) => {
    const b64 = (await page.screenshot({ path: name(file) })).toString('base64');
    return probe.evaluate(async (src) => {
      const img = new Image();
      img.src = `data:image/png;base64,${src}`;
      await img.decode();
      const w = Math.round(img.width * 0.4), h = Math.round(img.height * 0.3);
      const c = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d');
      c.drawImage(img, Math.round(img.width * 0.3), Math.round(img.height * 0.3), w, h, 0, 0, w, h);
      return [...c.getImageData(0, 0, w, h).data];
    }, b64);
  };
  const light = (px) => { let s = 0; for (let i = 0; i < px.length; i += 4) s += 0.3 * px[i] + 0.59 * px[i + 1] + 0.11 * px[i + 2]; return s / (px.length / 4); };
  const differ = (a, b) => { let s = 0; for (let i = 0; i < a.length; i += 4) s += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); return s / (a.length / 4) / 3; };
  console.log(`${area}: ${kept} places keep hours (${hours.places.filter((p) => p && !p[1]).length} their own), ${hours.counts.fronts} fronts, ${(collision.timed ?? []).length} terrace tables; `
    + `${fronts.length} shop fronts and ${terraces.length} terraces to try`);

  // ---- the places go by the clock
  for (const [day, m] of [[TUE, MORNING], [TUE, LATE], [SUN, MORNING]]) {
    await open({ when: `${SHORT[day]}-${pad(m)}`, sky: 'day' });
    const s = await state(), want = countOpen(day, m);
    check(`${SHORT[day]} ${pad(m)}: ${want} of ${kept} places open`, s.h && s.h.rows === hours.places.length && s.h.open === want && s.h.shut === kept - want && !s.h.all, JSON.stringify(s.h));
  }

  // ---- one shop front through a day: lit after dark while it is open, dark once it is shut; shut on Sunday
  if (fronts.length) {
    let seen = null;
    for (const f of fronts.slice(0, 5)) {
      const at = { x: f.x.toFixed(2), y: f.y.toFixed(2), yaw: f.yaw.toFixed(0), pitch: '4' };
      const shots = {};
      for (const [key, day, m] of [['evening', TUE, EVENING], ['late', TUE, LATE], ['day', TUE, MORNING], ['sunday', SUN, MORNING]]) {
        await open({ ...at, when: `${SHORT[day]}-${pad(m)}`, sky: 'day' });
        shots[key] = await middle(`front_${key}`);
      }
      seen = { row: f.row, lit: light(shots.evening), dark: light(shots.late), sunday: differ(shots.day, shots.sunday) };
      if (seen.lit - seen.dark > 10 && seen.sunday > 1.5) break;       // a tree or a van may stand in front of one: try the next
    }
    check('an open shop is lit after dark, and dark once it is shut', seen.lit - seen.dark > 10, `place ${seen.row}: the middle of the picture ${seen.lit.toFixed(0)} at 18:30, ${seen.dark.toFixed(0)} at 22:30`);
    check('on Sunday morning the same front is shut', seen.sunday > 1.5, `the picture differs from Tuesday's by ${seen.sunday.toFixed(1)} in 255`);
  } else check('a shop front to try', false, 'none found in hours.json');

  // ---- a terrace: out and in the way at lunch, taken in before dawn
  const walk = async (ms) => {
    if (phone) {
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
  let tried = null;
  for (const t of terraces.slice(0, 10)) {
    const at = { x: t.from[0].toFixed(2), y: t.from[1].toFixed(2), yaw: t.yaw.toFixed(0), pitch: '-12' };
    const reach = async (when, file) => {
      await open({ ...at, when, sky: 'day' });
      await page.screenshot({ path: name(file) });
      await walk(2600);
      const s = await state();
      return { d: Math.hypot(s.x - t.c[0], s.y - t.c[1]), out: s.h.terraces };
    };
    const shut = await reach(`tue-${pad(DAWN)}`, 'terrace_in');
    if (shut.d > 0.5) continue;                                          // something else stands in the way here: try the next
    const openNow = await reach(`tue-${pad(LUNCH)}`, 'terrace_out');
    tried = { row: t.row, shut, openNow };
    break;
  }
  if (tried) {
    check('before dawn the walker crosses where the tables stand by day', tried.shut.d <= 0.5, `place ${tried.row}: ${tried.shut.d.toFixed(2)} m from the middle of a table`);
    check('at lunch the tables are out and in the way', tried.openNow.d > 0.6, `${tried.openNow.d.toFixed(2)} m from the middle of the table`);
    check('more terraces are out at lunch than before dawn', tried.openNow.out > tried.shut.out, `${tried.openNow.out} against ${tried.shut.out}`);
  } else check('a terrace to try', (collision.timed ?? []).length === 0, `${terraces.length} candidates, none could be walked up to`);

  // ---- the menu's hours set the same clock; a script's picture with no hour shows every place open
  await open({});
  if (!phone) {
    await page.click('#sky > button');
    await page.click('#sky .row[data-name="hour"] a[data-key="night"]');
    await page.waitForTimeout(1500);
    const s = await state(), day = SHORT.indexOf(s.clock.split(' ')[0].toLowerCase());
    check('"Night" in the menu: the places as at 23:00 today', s.clock.endsWith('23:00') && s.h.open === countOpen(day, 23 * 60), `${s.clock}: ${s.h.open} open, ${countOpen(day, 23 * 60)} by the tables`);
  }
  await open({ sky: 'night', shot: '1' });
  const s = await state();
  check('a script\'s picture with no hour: every place open', s.h.all && s.h.open === kept && s.h.shut === 0 && s.sky.fixed, JSON.stringify(s.h));
  check('no page errors', errors.length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
}
console.log(checks.every(Boolean) ? 'all checks passed' : `${checks.filter((c) => !c).length} check(s) FAILED`);
process.exit(checks.every(Boolean) ? 0 : 1);
