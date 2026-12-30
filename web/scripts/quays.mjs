// A river's lower quays in the built viewer, in a headless browser: every stairway walked down from the street to
// the quay and up again, the quay wall in the walker's way from above, the walker under a bridge standing on the
// quay and the walker on it on its deck; each walk config/quays.yaml names (`walks`) taken there and back; nobody of the
// street life walks in the air over a quay. Pictures go to <outdir>.
// Usage: npm run build && node scripts/quays.mjs <outdir> [area]        ONLY=<way id>,<way id>: those stairways only; WALKS=1: the walks only; TRACE=1: where each walk went
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'quays-shots'), area = process.argv[3] ?? 'paris4';
mkdirSync(out, { recursive: true });
const file = (f) => resolve(root, `${process.env.DIST || 'dist'}/data`, area, f);
const data = (f) => JSON.parse(readFileSync(file(f), 'utf8'));
const index = data('cells/index.json'), collision = data('collision.json');
if (!(collision.quays ?? []).length) { console.log(`ok   ${area} has no lower quay: nothing to test`); process.exit(0); }
const only = (process.env.ONLY ?? '').split(',').filter(Boolean);
const inRing = (ring, x, y) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const inPoly = (rings, x, y) => inRing(rings[0], x, y) && !rings.slice(1).some((h) => inRing(h, x, y));
const within = (x, y) => (collision.bounds ?? []).some((r) => inPoly(r, x, y));
const wet = (x, y) => (collision.water ?? []).some((r) => inPoly(r, x, y));
const yawTo = (dx, dy) => (Math.atan2(-dx, dy) * 180) / Math.PI;   // the viewer's yaw: 0 north, positive towards the west

// the stairways: the pieces of each, from its top to its foot
const flights = new Map();
for (const d of index.decks ?? []) if (String(d.name).startsWith('stairs ')) { if (!flights.has(d.name)) flights.set(d.name, []); flights.get(d.name).push(d); }
const stairs = [...flights].map(([name, pieces]) => {
  const at = (pc, a) => [pc.o[0] + pc.u[0] * a, pc.o[1] + pc.u[1] * a];
  const first = pieces[0], last = pieces[pieces.length - 1];
  const top = at(first, first.profile[0][0]), foot = at(last, last.profile[last.profile.length - 1][0]);
  return { id: name.split(' ')[1], top, foot, before: first.from ? [top[0] + (first.from[0] - top[0]) * 2.2, top[1] + (first.from[1] - top[1]) * 2.2] : [top[0] - first.u[0] * 2.5, top[1] - first.u[1] * 2.5], after: [foot[0] + last.u[0] * 2.0, foot[1] + last.u[1] * 2.0], u: last.u,
    corners: pieces.slice(1).map((pc) => pc.o), ztop: first.profile[0][1], zfoot: last.profile[last.profile.length - 1][1] };
}).filter((s) => within(...s.before) && within(...s.foot) && (!only.length || only.includes(s.id)) && process.env.WALKS !== '1');

const PORT = Number(process.env.PORT || 4189);
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const checks = [];
const check = (what, ok, detail = '') => { checks.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`); };
try {
  const page = await (await browser.newContext({ viewport: { width: 800, height: 500 } })).newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const s0 = stairs[0] ?? { before: [index.start.x, index.start.y] };
  await page.goto(`http://localhost:${PORT}/?area=${area}&x=${s0.before[0]}&y=${s0.before[1]}&when=tue-1300&sky=clear&sound=off&life=0`);
  await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, z: window.__state.z }));
  const place = async (x, y) => { await page.evaluate(([a, b]) => window.__place(a, b), [x, y]); await page.waitForTimeout(350); };
  /** Walk towards a point at a run; how near one got. */
  const go = async (tx, ty) => {
    let s = await state(), left = Math.hypot(tx - s.x, ty - s.y);
    const far = left;
    await page.keyboard.down('ShiftLeft'); await page.keyboard.down('KeyW');
    for (let i = 0; i < (far / 4 + 3) * 10 && left > 0.6; i++) {
      await page.evaluate((deg) => window.__turn(deg), yawTo(tx - s.x, ty - s.y));
      await page.waitForTimeout(100);
      s = await state();
      left = Math.hypot(tx - s.x, ty - s.y);
      if (process.env.TRACE === '2') console.log(`   ${s.x.toFixed(2)} ${s.y.toFixed(2)} ${s.z.toFixed(2)}`);
    }
    await page.keyboard.up('KeyW'); await page.keyboard.up('ShiftLeft');
    await page.waitForTimeout(250);
    return { ...(await state()), left };
  };

  // ---- every stairway, down and up
  const bad = [];
  let shots = 0;
  for (const st of stairs) {
    await place(...st.before);
    const a = await state();
    const trace = [a];
    let s = await go(...st.top); trace.push(s);
    for (const c of st.corners) { s = await go(...c); trace.push(s); }
    s = await go(...st.foot); trace.push(s);
    const down = await go(...st.after); trace.push(down);
    if (process.env.TRACE) console.log(`way ${st.id}: top ${st.top.map((v) => v.toFixed(1))} at ${st.ztop.toFixed(1)}, foot ${st.foot.map((v) => v.toFixed(1))} at ${st.zfoot.toFixed(1)}; walked ${trace.map((q) => `(${q.x.toFixed(1)}, ${q.y.toFixed(1)}, ${q.z.toFixed(1)})`).join(' -> ')}`);
    // landing steps go down into the river: the water stops the walker a step or two above their foot
    const landing = wet(...st.after) || wet(st.foot[0] + st.u[0] * 0.5, st.foot[1] + st.u[1] * 0.5);
    const gotDown = Math.hypot(down.x - st.foot[0], down.y - st.foot[1]) < 3.2 && down.z < st.zfoot + (landing ? 1.2 : 0.6);
    if (shots < 4 && gotDown) { await page.evaluate((deg) => window.__turn(deg), yawTo(st.top[0] - down.x, st.top[1] - down.y)); await page.waitForTimeout(700); await page.screenshot({ path: resolve(out, `stairs_${st.id}_from_the_quay.png`) }); shots++; }
    for (const c of [...st.corners].reverse()) await go(...c);
    await go(...st.top);
    const up = await go(...st.before);
    const gotUp = Math.hypot(up.x - st.before[0], up.y - st.before[1]) < 1.2 && Math.abs(up.z - a.z) < 0.5;
    if (!gotDown || !gotUp) bad.push(`way ${st.id} (${!gotDown ? `down: stopped ${Math.hypot(down.x - st.foot[0], down.y - st.foot[1]).toFixed(1)} m from the foot at ${down.z.toFixed(1)} m, the foot is at ${st.zfoot.toFixed(1)}` : `up: stopped ${Math.hypot(up.x - st.before[0], up.y - st.before[1]).toFixed(1)} m short`})`);
  }
  check('every stairway of the lower quays is walked down and up again', bad.length === 0, `${stairs.length - bad.length} of ${stairs.length}${bad.length ? `; not: ${bad.join('; ')}` : ''}`);

  // ---- the quay wall stops who walks at it from the street: beside each stairway's top, towards the drop
  let through = 0, tried = 0;
  const fell = [];
  for (const st of stairs.slice(0, 12)) {
    const u = [st.top[0] - st.before[0], st.top[1] - st.before[1]], n = Math.hypot(...u), v = [-u[1] / n, u[0] / n];
    for (const sgn of [1, -1]) {
      const from = [st.before[0] + v[0] * sgn * 3.5, st.before[1] + v[1] * sgn * 3.5];
      if ((collision.low ?? collision.quays).some((q) => inPoly(q, ...from)) || !within(...from) || wet(...from)) continue;   // over the quay or over the river: nobody stands there
      await place(...from);
      const a = await state();
      const b = await go(from[0] + u[0] / n * 9, from[1] + u[1] / n * 9);
      tried++;
      if (b.z < a.z - 1.5) { through++; fell.push(`beside way ${st.id}, from ${from.map((q) => q.toFixed(0)).join(',')} to ${b.x.toFixed(0)},${b.y.toFixed(0)} (${(a.z - b.z).toFixed(1)} m down)`); }
    }
  }
  check('nobody walks off the street down a quay wall', through === 0, `${through} of ${tried} walks beside a stairway ended on the quay${fell.length ? `: ${fell.join('; ')}` : ''}`);

  // ---- under a bridge one stands on the quay, on it on its deck
  const spans = (index.decks ?? []).filter((d) => !String(d.name).startsWith('stairs '));
  let under = 0, wrong = [];
  for (const q of collision.quays) for (const d of spans) {
    if (under >= 6) break;
    const cx = d.ring.reduce((a, p) => a + p[0], 0) / d.ring.length, cy = d.ring.reduce((a, p) => a + p[1], 0) / d.ring.length;
    // a point of the deck's outline pulled a little towards its middle, that lies on the quay
    const p = d.ring.map((r) => [r[0] + (cx - r[0]) * 0.15, r[1] + (cy - r[1]) * 0.15]).find((r) => inPoly(q, ...r) && inRing(d.ring, ...r));
    if (!p) continue;
    const deckZ = Math.max(...d.profile.map((k) => k[1]));
    // come from the quay beside the bridge: the nearest point of the quay outside the deck, 6 m off
    const off = [p[0] - cx, p[1] - cy], n = Math.hypot(...off);
    const beside = [3, 5, 7, 9].map((k) => [p[0] + (-off[1] / n) * k, p[1] + (off[0] / n) * k]).concat([3, 5, 7, 9].map((k) => [p[0] - (-off[1] / n) * k, p[1] - (off[0] / n) * k]))
      .find((r) => inPoly(q, ...r) && !inRing(d.ring, ...r));
    if (!beside) continue;
    await place(...beside);
    const a = await state();
    if (a.z > deckZ - 2.2) continue;                     // no storey between them here
    const b = await go(...p);
    under++;
    if (b.z > a.z + 1.5) wrong.push(`${d.name}: walked in under it and stood at ${b.z.toFixed(1)} m (the quay ${a.z.toFixed(1)}, the deck ${deckZ.toFixed(1)})`);
    if (under === 1) { await page.waitForTimeout(500); await page.screenshot({ path: resolve(out, 'under_a_bridge.png') }); }
  }
  check('under a bridge the walker stays on the quay', wrong.length === 0, `${under - wrong.length} of ${under} passages${wrong.length ? `; ${wrong.join('; ')}` : ''}`);

  // ---- the walks config/quays.yaml names (as the pipeline last read it, interim/quays.json), there and back
  // (a map put together from parts has none of its own: its parts' are read, as interim/compose.json names them)
  const interim = (a) => resolve(root, '..', 'data', 'areas', a, 'interim');
  const composed = resolve(interim(area), 'compose.json');
  const parts = existsSync(composed) ? Object.keys(JSON.parse(readFileSync(composed, 'utf8')).parts ?? {}) : [];
  const walks = [...new Map([area, ...parts].map((a) => resolve(interim(a), 'quays.json')).filter((f) => existsSync(f))
    .flatMap((f) => Object.values(JSON.parse(readFileSync(f, 'utf8'))).flatMap((e) => Object.entries(e.walks ?? {}))))];
  for (const [name, pts] of walks) {
    if (only.length) break;
    const local = pts.map(([x, y]) => [x - index.origin.x, y - index.origin.y]);
    const failed = [];
    for (const [k, way] of [['there', local], ['back', [...local].reverse()]]) {
      await place(...way[0]);
      let s = await state(), low = s.z, fall = 0;
      for (const p of way.slice(1)) {
        const before = s;
        s = await go(...p);
        fall = Math.max(fall, before.z - s.z);
        low = Math.min(low, s.z);
        if (s.left > 1.0) { failed.push(`${k}: stopped ${s.left.toFixed(1)} m short of ${(p[0] + index.origin.x).toFixed(1)}, ${(p[1] + index.origin.y).toFixed(1)} at ${s.x.toFixed(1)}, ${s.y.toFixed(1)}`); break; }
      }
      if (fall > 1.0) failed.push(`${k}: dropped ${fall.toFixed(1)} m on the way`);
      if (name && k === 'there' && !failed.length) { await page.waitForTimeout(400); await page.screenshot({ path: resolve(out, `walk_${name.replace(/\W+/g, '_')}.png`) }); }
    }
    check(`the walk "${name}" is taken there and back`, failed.length === 0, failed.join('; ') || `${local.length} points`);
  }

  // ---- the street life on the quays: who walks or drives a way of the quays stands on the quay (or on the deck of the
  // bridge it crosses), never on the street's level carried over it
  const net = existsSync(file('life/net.json')) ? data('life/net.json') : { paths: [] };
  const ways = net.paths.filter((p) => p[2] & 2).map((p) => { const q = p[4]; return { x: q[Math.floor(q.length / 4) * 2] / 10, y: q[Math.floor(q.length / 4) * 2 + 1] / 10, n: q.length }; })
    .sort((a, b) => b.n - a.n);
  const spots = [];
  for (const w of ways) if (process.env.WALKS !== '1' && spots.length < 3 && spots.every((o) => Math.hypot(o.x - w.x, o.y - w.y) > 250)) spots.push(w);
  let seen = 0;
  const aloft = [];
  for (const sp of spots) {
    await page.goto(`http://localhost:${PORT}/?area=${area}&x=${sp.x}&y=${sp.y}&when=wed-1500&sky=clear&sound=off`);
    await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
    await page.waitForTimeout(18000);
    const got = await page.evaluate(() => {
      const all = window.__life(), out = [];
      for (const m of [...all.walkers, ...all.vehicles]) {
        if (!Number.isFinite(m.z)) continue;
        const v = window.__levels(m.x, m.y, m.z);
        if (v.low === null) continue;                    // not over a quay
        // nor at its very edge: the quays' outline is drawn 0.2 m wide of the wall, and a walker along the street's
        // parapet brushes it
        if ([[0.5, 0], [-0.5, 0], [0, 0.5], [0, -0.5]].some(([dx, dy]) => window.__levels(m.x + dx, m.y + dy, m.z).low === null)) continue;
        out.push({ x: m.x, y: m.y, z: m.z, off: Math.abs(m.z - v.stand) });
      }
      return out;
    });
    seen += got.length;
    for (const g of got) if (g.off > 0.3) aloft.push(`at ${g.x.toFixed(0)},${g.y.toFixed(0)} ${g.off.toFixed(1)} m off the quay`);
  }
  check('nobody of the street life walks in the air over a quay', aloft.length === 0, `${seen} seen over the quays near ${spots.length} of their ways${aloft.length ? `; ${aloft.slice(0, 8).join('; ')}` : ''}`);
  check('no page errors', errors.filter((e) => !/pointer ?lock/i.test(e)).length === 0, errors.join(' | '));
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
}
const bad = checks.filter((c) => !c).length;
console.log(`${checks.length - bad} of ${checks.length} checks passed`);
process.exit(bad ? 1 : 0);
