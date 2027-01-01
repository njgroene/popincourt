// The sound in the built viewer, in a headless browser: silent before the first click, sounding after it; the vehicles near have a voice; rain is heard in the rain and birds under trees; the button and N turn it off and
// on, and the choice is kept. The nearest bells strike the clock hour and fall silent at night.
// Usage: npm run build && node scripts/sound.mjs <outdir> [area]        PHONE=1: a phone-sized touch screen
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'sound-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const phone = !!process.env.PHONE;
// the square of 30 m with the most trees: where the birds should sing
const grove = new Map();
for (const [x, y] of JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'collision.json'), 'utf8')).trees ?? []) { const k = `${Math.floor(x / 30)},${Math.floor(y / 30)}`; grove.set(k, [...(grove.get(k) ?? []), [x, y]]); }
const most = [...grove.values()].sort((a, b) => b.length - a.length)[0];
const trees = most ? [(most[0][0] + 1.2).toFixed(1), (most[0][1] + 1.2).toFixed(1)] : null;
// the check stands beside the busiest long lane of the area: a quiet start would show nothing
const net = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'life/net.json'), 'utf8'));
const busy = net.lanes.map((l) => { const p = l[8], n = p.length; return { q: l[3], x0: p[0] / 10, y0: p[1] / 10, x1: p[n - 2] / 10, y1: p[n - 1] / 10 }; })
  .map((l) => ({ ...l, len: Math.hypot(l.x1 - l.x0, l.y1 - l.y0) })).filter((l) => l.len > 80).sort((a, b) => b.q - a.q)[0];
const hx = (busy.x1 - busy.x0) / busy.len, hy = (busy.y1 - busy.y0) / busy.len;
const here = { x: (busy.x0 + hx * 30 + hy * 7).toFixed(1), y: (busy.y0 + hy * 30 - hx * 7).toFixed(1), yaw: ((Math.atan2(-hx, hy) * 180) / Math.PI + 12).toFixed(1), pitch: -4 };
const PORT = Number(process.env.PORT || 4191);   // another port when another run holds this one
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--autoplay-policy=user-gesture-required', '--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const context = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true } : { viewport: { width: 1280, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => { if (!String(e).includes('pointer lock')) errors.push(String(e)); });   // the click that wakes the sound also asks for the mouse, and the page is left before it is given
  const open = async (q, wait = 7000) => {
    await page.goto(`http://localhost:${PORT}/?${new URLSearchParams({ area, ...here, ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(wait);
  };

  const sound = () => page.evaluate(() => window.__state.sound);
  const loudest = async (ms) => { let m = 0; for (let t = 0; t < ms; t += 150) { m = Math.max(m, (await sound()).level); await page.waitForTimeout(150); } return m; };
  const wake = () => (phone ? page.touchscreen.tap(195, 420) : page.mouse.click(640, 360));

  await context.addInitScript(() => { if (!sessionStorage.getItem('seen')) { localStorage.removeItem('sound'); sessionStorage.setItem('seen', '1'); } });
  await open({ when: 'tue-1230', sky: 'day' }, 4000);
  let s = await sound();
  check('silent before the first tap', s.context === 'none' && !s.muted, `${s.context}, button "${s.button}"`);
  await wake();
  await page.waitForTimeout(2500);
  s = await sound();
  check('sounding after it', s.context === 'running' && s.hum > 0.02, `context ${s.context}, hum ${s.hum.toFixed(3)}`);
  const level = await loudest(2500);
  check('something is heard', level > 0.002, `level ${level.toFixed(4)}`);
  check('the vehicles near have a voice', (await sound()).voices > 0, `${(await sound()).voices} voice(s)`);
  // off and on again
  await (phone ? page.tap('#sound') : page.click('#sound'));
  await page.waitForTimeout(1200);
  s = await sound();
  check('the button turns it off', s.muted && s.button === 'Sound off' && (await loudest(900)) < 0.0005, `level ${s.level.toFixed(5)}`);
  await page.screenshot({ path: resolve(out, `${phone ? 'phone_' : ''}sound_off.png`) });
  const clear = await page.evaluate(() => {
    const a = document.querySelector('#sound').getBoundingClientRect();
    return ['#sky > button', '#minimap'].every((q) => { const e = document.querySelector(q); if (!e) return true; const b = e.getBoundingClientRect(); return !(a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1); });
  });
  check('the button stands clear of the others', clear);
  await open({ when: 'tue-1230', sky: 'day' }, 2500);
  await wake();
  await page.waitForTimeout(800);
  s = await sound();
  check('the choice is kept', s.muted && s.context === 'none', `${s.context}`);
  if (!phone) { await page.keyboard.press('KeyN'); await page.waitForTimeout(1500); s = await sound(); check('N turns it on again', !s.muted && s.context === 'running' && s.button === 'Sound on'); }
  else { await page.tap('#sound'); await page.waitForTimeout(1500); s = await sound(); check('the button turns it on again', !s.muted && s.context === 'running'); }

  // rain, and birds
  await open({ when: 'tue-1230', sky: 'day-rain' }, 2500);
  await wake();
  await page.waitForTimeout(5000);
  s = await sound();
  check('rain is heard in the rain, and no bird', s.rain > 0.05 && s.chirps === 0, `rain ${s.rain.toFixed(3)}, ${s.chirps} chirps`);
  if (trees) {
    await open({ when: 'tue-1230', sky: 'day', x: trees[0], y: trees[1] }, 2500);
    await wake();
    await page.waitForTimeout(14000);
    s = await sound();
    check('birds under the trees by day', s.chirps > 0 && s.rain < 0.01, `${s.chirps} phrases, ${s.green} trees round`);
    await open({ when: 'wed-0330', sky: 'night', x: trees[0], y: trees[1] }, 2500);
    await wake();
    await page.waitForTimeout(9000);
    const dark = await sound();
    check('none at night, and the town quieter', dark.chirps === 0 && dark.hum < s.hum, `hum ${dark.hum.toFixed(3)} against ${s.hum.toFixed(3)}`);
  }
  // ---- ring once per hour even with a stopped clock. Test actual strokes, not the intended count.
  const bells = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'life/bells.json'), 'utf8'));
  if (bells.length) {
    const { x, y } = bells[0];
    const set = async (m) => {
      await page.evaluate((v) => { const i = document.querySelector('#sky .time input'); i.value = String(v); i.dispatchEvent(new Event('input')); }, m);
      await page.waitForTimeout(800);
    };
    await open({ x, y, when: 'tue-1400', sky: 'day' }, 1500);
    await wake();
    await page.waitForTimeout(5400);
    const strikes = (await sound()).bells;
    const near = bells.filter((b) => Math.hypot(b.x - x, b.y - y) < 800).length;
    check('two strokes at 14:00 from the nearest towers', strikes.length === Math.min(3, near) && strikes.every((n) => n === 2), strikes.join(', '));
    await set(14 * 60 + 30);
    await page.waitForTimeout(3000);
    check('one at the half hour', (await sound()).bells[0] === 1);
    await set(22 * 60);
    check('bells silent at 22:00', !(await sound()).bells.length);
    await set(7 * 60);
    check('bells silent before 08:00', !(await sound()).bells.length);
    await (phone ? page.tap('#sound') : page.click('#sound'));
    await set(8 * 60);
    check('no strokes with sound off', (await sound()).muted && !(await sound()).bells.length && (await loudest(600)) < .0005);
  }
  await open({ when: 'tue-1230', sound: 'off' }, 2000);
  check('?sound=off: no button, no sound', (await page.$('#sound')) === null && (await sound()).context === 'none');
  check('no error on the page', errors.length === 0, errors.slice(0, 3).join(' | '));
} finally {
  await browser.close();
  await server.close();
}
const bad = checks.filter((c) => !c).length;
console.log(bad ? `${bad} FAIL` : `all ${checks.length} checks passed`);
process.exit(bad ? 1 : 0);
