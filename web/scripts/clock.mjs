// The map's one clock in the built viewer, in a headless browser: it shows the real time in Paris; the light,
// the sun and the markets go by it; Day, Dusk and Night set it and "Paris now" lets it run again; ?when= stops
// it from the address; and a script's picture keeps its fixed light. Pictures go to <outdir>.
// Usage: npm run build && node scripts/clock.mjs <outdir> [area]        PHONE=1 | small: a phone-sized touch screen
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'clock-shots'), area = process.argv[3] ?? 'paris11';
mkdirSync(out, { recursive: true });
const markets = JSON.parse(readFileSync(resolve(root, `${process.env.DIST || 'dist'}/data`, area, 'markets.json'), 'utf8')).markets;
const kind = process.env.PHONE ?? '', phone = kind !== '';
const screen = { 1: [390, 844], small: [320, 568] }[kind] ?? [1280, 720];
const SHORT = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
const paris = () => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(new Date()).map((x) => [x.type, x.value]));
  return { day: SHORT.indexOf(p.weekday.toLowerCase()), minutes: (Number(p.hour) % 24) * 60 + Number(p.minute) };
};
const minutesOf = (text) => { const [h, m] = text.split(' ')[1].split(':').map(Number); return h * 60 + m; };
const heldAt = (day, minutes) => markets.filter((m) => m.hours[day] && minutes >= m.hours[day][0] && minutes < m.hours[day][1]).map((m) => m.id).join();
const PORT = Number(process.env.PORT || 4187);   // another port when another run holds this one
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
  const shot = (name) => page.screenshot({ path: resolve(out, `${phone ? `phone${kind === '1' ? '' : kind}_` : ''}${name}.png`) });
  const open = async (q) => {
    await page.goto(`http://localhost:${PORT}/?${new URLSearchParams({ area, ...q })}`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 90000 });
    await page.waitForTimeout(2500);
  };
  const state = () => page.evaluate(() => ({ clock: window.__state.clock, live: window.__state.live, sky: window.__state.sky, sun: window.__state.sun, m: window.__state.markets }));
  const fits = () => page.evaluate(() => {
    const a = document.querySelector('#sky > button').getBoundingClientRect(), b = document.querySelector('#minimap').getBoundingClientRect();
    return !(a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) && a.right <= innerWidth;
  });
  const pick = async (sel) => { if (!(await page.evaluate(() => document.querySelector('#sky').classList.contains('open')))) await press('#sky > button'); await press(sel); await page.waitForTimeout(1800); };

  // ---- a first visit: the real time in Paris, on the button, and everything by it
  await open({});
  let s = await state(), real = paris();
  check('a first visit runs with the real time in Paris', s.live && s.sky.live && Math.abs(minutesOf(s.clock) - real.minutes) <= 1 && s.clock.toLowerCase().startsWith(SHORT[real.day]), `${s.clock} (Paris: ${SHORT[real.day]} ${real.minutes})`);
  const shown = s.sky.button.match(/(\d+):(\d\d)/);      // painted every half minute: it may be a minute behind
  check('the button shows the clock', !!shown && Math.abs(Number(shown[1]) * 60 + Number(shown[2]) - minutesOf(s.clock)) <= 1 && s.sky.button.includes(s.clock.split(' ')[0]), s.sky.button);
  check('the markets go by it', s.m.day === SHORT[real.day] && Math.abs(s.m.minutes - real.minutes) <= 1 && s.m.standing.join() === heldAt(real.day, s.m.minutes), `standing ${s.m.standing.join() || 'none'}`);
  check('the clock on the button stands clear of the mini map', await fits());
  await shot('1_now');

  // ---- Night, Day and Dusk set the clock; light and markets follow; "Paris now" lets it run again
  await pick('#sky .row[data-name="hour"] a[data-key="night"]');
  s = await state();
  check('Night: the clock stands at 23:00, it is night, no market', !s.live && s.clock.endsWith('23:00') && s.sky.night === 1 && s.m.minutes === 23 * 60 && s.m.standing.length === 0, `${s.clock}, night ${s.sky.night}, ${s.sky.button}`);
  check('the set hour on the button stands clear of the mini map', await fits(), s.sky.button);
  await page.waitForTimeout(5000);                      // their projectors come on over a few seconds
  check('Night: the monuments are floodlit', (await state()).sky.floods > 0.9, `floods ${(await state()).sky.floods}`);
  await shot('2_night');
  await page.evaluate(() => { const i = document.querySelector('#sky .time input'); i.value = '150'; i.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForTimeout(6000);
  s = await state();
  check('half past two in the morning: their projectors are off', s.sky.night === 1 && s.sky.floods < 0.1, `${s.clock}, floods ${s.sky.floods}`);
  await press('#sky .quick button[data-key="clear"]'); await page.waitForTimeout(1800);   // whatever the weather is in Paris today: shadows need a clear sky
  await pick('#sky .row[data-name="hour"] a[data-key="day"]');
  await page.waitForFunction(() => window.__state.sun.shown > 0.5, null, { timeout: 20000 }).catch(() => {});
  s = await state();
  check('Day: 11:00 today, daylight, and the markets held at eleven today', s.clock.endsWith('11:00') && s.sky.night === 0 && !s.sky.fixed && s.m.standing.join() === heldAt(real.day, 660), `${s.clock}, night ${s.sky.night}, standing ${s.m.standing.join() || 'none'}`);
  check('the sun stands where it does at eleven: in the south-east', s.sun.az > 95 && s.sun.az < 180 && s.sun.el > 0, `az ${s.sun.az}, el ${s.sun.el}, shown ${s.sun.shown}`);
  await shot('3_day');
  await pick('#sky .row[data-name="hour"] a[data-key="dusk"]');
  s = await state();
  check('Dusk: a quarter of an hour before sunset', s.sky.night > 0.15 && s.sky.night < 0.5 && minutesOf(s.clock) > 15 * 60 && minutesOf(s.clock) < 22 * 60, `${s.clock}, night ${s.sky.night}`);
  await press('#sky #live'); await page.waitForTimeout(1800);
  s = await state(); real = paris();
  check('"Now": the real time again', s.live && s.sky.live && Math.abs(minutesOf(s.clock) - real.minutes) <= 1, s.clock);
  // the weather chosen, the clock left alone
  await press('#sky .quick button[data-key="rain"]'); await page.waitForTimeout(1800);
  s = await state();
  check('choosing rain leaves the clock running', s.live && !s.sky.live && s.sky.hour === 'now' && /Rain/.test(s.sky.button), s.sky.button);
  check('the button still stands clear of the mini map', await fits());
  // the season chosen, the clock left alone; "Now" is the one way back, and it takes hour, weather and season together
  const lit = () => page.evaluate(() => [...document.querySelectorAll('#sky .quick button.on')].map((b) => b.id || b.dataset.key || b.dataset.season).join());
  const month = Number(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', month: 'numeric' }).format(new Date()));
  const due = month >= 4 && month <= 9 ? 'green' : month >= 10 && month <= 11 ? 'autumn' : 'bare', other = due === 'autumn' ? 'green' : 'autumn';
  await press(`#sky .seasons button[data-season="${other}"]`); await page.waitForTimeout(1800);
  s = await state();
  check('a season from its button: the trees change, the clock runs on, "Now" is no longer lit', s.live && !s.sky.live && s.sky.trees === other && (await lit()) === `rain,${other}`, `${s.sky.trees}; lit: ${await lit()}`);
  await press('#sky #live'); await page.waitForTimeout(1800);
  s = await state();
  check('"Now" puts back the hour, the weather and the season of Paris', s.live && s.sky.live && s.sky.trees === due && (await lit()).startsWith('live,') && (await lit()).endsWith(`,${due}`), `${s.sky.trees}; lit: ${await lit()}`);
  check('the sheet keeps one row for the hour and none for weather, season or "now"', await page.evaluate(() => [...document.querySelectorAll('#sky .sheet .row[data-name] a')].map((a) => a.dataset.key).join() === 'day,dusk,night' && !document.querySelector('#sky a.now')));
  check('no menu of quarters or areas', await page.evaluate(() => !document.querySelector('#areas')));
  const clear = await page.evaluate(() => [...document.querySelectorAll('#sky .quick button')].map((e) => { const b = e.getBoundingClientRect(), m = document.querySelector('#minimap').getBoundingClientRect(); return b.width > 0 && b.right <= innerWidth && !(b.left < m.right - 1 && m.left < b.right - 1 && b.top < m.bottom - 1 && m.top < b.bottom - 1); }));
  check('every button of the two rows stands clear of the mini map', clear.length === 8 && clear.every(Boolean), JSON.stringify(clear));

  // ---- from the address
  // an area with no market is set to a Thursday at 11:00: the hour is checked, and that nothing stands
  const bastille = markets.find((m) => m.hours[3] && m.hours[6]) ?? markets[0] ?? null, d = bastille ? bastille.hours.findIndex((h) => h) : 3, h0 = bastille ? bastille.hours[d][0] + 240 : 660;   // late morning: day at any time of year
  const stamp = `${SHORT[d]}-${String(Math.floor(h0 / 60)).padStart(2, '0')}${String(h0 % 60).padStart(2, '0')}`;
  await open({ when: stamp });
  s = await state();
  check('an hour set from the address: "Now" is not lit', await page.evaluate(() => !document.querySelector('#sky #live').classList.contains('on')));
  check(`?when=${stamp}: the whole map at that hour`, !s.live && s.clock.toLowerCase().startsWith(SHORT[d]) && minutesOf(s.clock) === h0 && s.sky.night === 0 && (bastille ? s.m.standing.includes(bastille.id) : s.m.standing.length === 0), `${s.clock}, night ${s.sky.night}, standing ${s.m.standing.join()}`);
  await open({ when: `${SHORT[d]}-2330` });
  s = await state();
  check('the same day at 23:30: night, and no market', s.sky.night === 1 && s.m.standing.length === 0, `${s.clock}, night ${s.sky.night}`);
  await open({ shot: '1', sky: 'day' });
  s = await state();
  check('a script\'s picture keeps its fixed light, whatever the date', s.sky.fixed && s.sky.night === 0 && Math.abs(s.sun.az - 222) < 0.5 && Math.abs(s.sun.el - 40) < 0.5, `az ${s.sun.az}, el ${s.sun.el}`);
  check('no page errors', errors.length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await server.httpServer.close();
}
console.log(checks.every(Boolean) ? 'all checks passed' : `${checks.filter((c) => !c).length} check(s) FAILED`);
process.exit(checks.every(Boolean) ? 0 : 1);
