// The walks config/quays.yaml names, seen as the walker sees them: each walked on foot (so that the walker stands on the
// lower quay and not on the street's sheet over it, as scripts/shot.mjs would put the camera), and every STEP metres a
// picture looking ahead along the route, in a phone's upright view; the same on the way back. Then a contact sheet of
// each walk, so that a whole route is judged at a glance.
// Usage: npm run build && node scripts/walkshots.mjs <outdir> [area]
//   WALK=<part of a walk's name>: those walks only;  ROUTE='name=x:y x:y ...': a route of one's own instead (viewer metres)
//   STEP=9 (m between pictures);  VIEW=390x844x2;  PITCH=-6 (degrees, negative looks down);  WHEN=tue-1300
// Pictures: <outdir>/<walk>/NNN_there.png, NNN_back.png; <outdir>/<walk>.sheet.png
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'walk-shots'), area = process.argv[3] ?? 'paris4';
const dist = process.env.DIST || 'dist';
const index = JSON.parse(readFileSync(resolve(root, dist, 'data', area, 'cells/index.json'), 'utf8'));
const STEP = Number(process.env.STEP || 9), PITCH = Number(process.env.PITCH ?? -6);
const [vw, vh, dpr] = (process.env.VIEW || '390x844x2').split('x').map(Number);
const yawTo = (dx, dy) => (Math.atan2(-dx, dy) * 180) / Math.PI;
const slug = (s) => s.replace(/\W+/g, '_').replace(/^_|_$/g, '');

// the walks, as the pipeline last read them (interim/quays.json), in the viewer's metres
let walks = [];
if (process.env.ROUTE) {
  for (const r of process.env.ROUTE.split(';')) {
    const [name, pts] = r.split('=');
    walks.push([name.trim(), pts.trim().split(/\s+/).map((p) => p.split(':').map(Number))]);
  }
} else {
  const interim = (a) => resolve(root, '..', 'data', 'areas', a, 'interim');
  const composed = resolve(interim(area), 'compose.json');
  const parts = existsSync(composed) ? Object.keys(JSON.parse(readFileSync(composed, 'utf8')).parts ?? {}) : [];
  walks = [...new Map([area, ...parts].map((a) => resolve(interim(a), 'quays.json')).filter((f) => existsSync(f))
    .flatMap((f) => Object.values(JSON.parse(readFileSync(f, 'utf8'))).flatMap((e) => Object.entries(e.walks ?? {}))))]
    .map(([name, pts]) => [name, pts.map(([x, y]) => [x - index.origin.x, y - index.origin.y])]);
  if (process.env.WALK) {                     // a walk's whole name, or a part of the names of those to take
    const w = process.env.WALK.toLowerCase();
    walks = walks.some(([n]) => n.toLowerCase() === w) ? walks.filter(([n]) => n.toLowerCase() === w) : walks.filter(([n]) => n.toLowerCase().includes(w));
  }
}

/** The route's points every `step` metres along it (its corners kept), each with the way it looks: towards the
 *  point 6 m further on along the route. */
const stations = (pts, step) => {
  const seg = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push([pts[i - 1], pts[i], total, l]); total += l; }
  const at = (d) => {
    d = Math.max(0, Math.min(total, d));
    for (const [a, b, s, l] of seg) if (d <= s + l + 1e-9) { const t = l ? (d - s) / l : 0; return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]; }
    return pts[pts.length - 1];
  };
  const out = [];
  for (let d = 0; d <= total + 1e-6; d += step) out.push(d);
  if (total - out[out.length - 1] > step / 3) out.push(total);
  return out.map((d) => { const p = at(d), q = at(d + 6), r = d + 6 > total ? at(total) : q; const back = at(d - 6);
    const look = Math.hypot(r[0] - p[0], r[1] - p[1]) > 0.5 ? r : [p[0] + (p[0] - back[0]), p[1] + (p[1] - back[1])];
    return { d, p, yaw: yawTo(look[0] - p[0], look[1] - p[1]) }; });
};

const PORT = Number(process.env.PORT || 4321);
const server = await preview({ root, build: { outDir: dist }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const log = [];
try {
  const context = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: dpr || 1 });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const state = () => page.evaluate(() => ({ x: window.__state.x, y: window.__state.y, z: window.__state.z, settled: window.__state.settled }));
  const go = async (tx, ty) => {
    let s = await state(), left = Math.hypot(tx - s.x, ty - s.y);
    const far = left;
    if (left <= 0.4) return { ...s, left };
    await page.keyboard.down('ShiftLeft'); await page.keyboard.down('KeyW');
    let best = left, since = 0, side = 'KeyD';
    for (let i = 0; i < (far / 3 + 3) * 10 && left > 0.4; i++) {
      await page.evaluate((deg) => window.__turn(deg), yawTo(tx - s.x, ty - s.y));
      await page.waitForTimeout(100);
      s = await state();
      left = Math.hypot(tx - s.x, ty - s.y);
      if (left < best - 0.3) { best = left; since = 0; } else if (++since >= 8) {
        // held up (a tree, a post, a bench in the way): a step aside, one way and then the other, and on
        await page.keyboard.down(side); await page.waitForTimeout(450); await page.keyboard.up(side);
        side = side === 'KeyD' ? 'KeyA' : 'KeyD'; since = 0;
      }
    }
    await page.keyboard.up('KeyW'); await page.keyboard.up('ShiftLeft');
    await page.waitForTimeout(300);
    return { ...(await state()), left };
  };
  const shoot = async (yaw, path) => {
    await page.evaluate((deg) => window.__turn(deg), yaw);
    for (let i = 0; i < 40; i++) { await page.waitForTimeout(150); if ((await state()).settled > 15) break; }
    await page.waitForTimeout(400);
    await page.screenshot({ path });
  };
  for (const [name, pts] of walks) {
    const dir = resolve(out, slug(name));
    mkdirSync(dir, { recursive: true });
    const lines = [];
    for (const [k, way] of [['there', pts], ['back', [...pts].reverse()]]) {
      const st = stations(way, STEP);
      await page.goto(`http://localhost:${PORT}/?area=${area}&x=${way[0][0]}&y=${way[0][1]}&yaw=${st[0].yaw}&pitch=${PITCH}&shot=1&when=${process.env.WHEN || 'tue-1300'}&sky=clear&sound=off&life=0`);
      await page.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 });
      // walk the route's own points, and stop at each station between them
      let n = 0, s = await state();
      const corners = way.map((p, i) => ({ p, d: way.slice(1, i + 1).reduce((a, q, j) => a + Math.hypot(q[0] - way[j][0], q[1] - way[j][1]), 0) }));
      let ci = 1;
      for (const sn of st) {
        while (ci < corners.length && corners[ci].d < sn.d - 0.3) { s = await go(...corners[ci].p); ci++; }
        const g = await go(...sn.p);
        const file = `${String(n).padStart(3, '0')}_${k}.png`;
        await shoot(sn.yaw, resolve(dir, file));
        s = await state();
        lines.push(`${file} at ${s.x.toFixed(1)},${s.y.toFixed(1)} z ${s.z.toFixed(2)} yaw ${sn.yaw.toFixed(0)}${g.left > 1 ? ` (${g.left.toFixed(1)} m short of ${sn.p.map((v) => v.toFixed(1))})` : ''}`);
        n++;
      }
    }
    writeFileSync(resolve(dir, 'where.txt'), lines.join('\n') + '\n');
    log.push(`${name}: ${lines.length} pictures`);
    console.log(`${name}: ${lines.length} pictures in ${dir}`);

    // the contact sheet: the way there on the upper rows, the way back below, each picture labelled with its place
    const files = lines.map((l) => l.split(' ')[0]);
    const cols = 8, w = 195, h = 422;
    const html = `<html><body style="margin:0;background:#222;font:11px sans-serif;color:#eee"><div style="padding:6px;font-size:16px">${name}</div>`
      + ['there', 'back'].map((k) => `<div style="padding:4px 6px">${k}</div><div style="display:grid;grid-template-columns:repeat(${cols},${w}px);gap:3px;padding:0 6px 6px">`
        + lines.filter((l) => l.includes(`_${k}.png`)).map((l) => { const f = l.split(' ')[0]; return `<div><img src="file://${resolve(dir, f)}" style="width:${w}px;height:${h}px;display:block"><div>${l.replace(/^\S+ at /, '').replace(/ yaw.*/, '')}</div></div>`; }).join('')
        + '</div>').join('') + '</body></html>';
    const sheetFile = resolve(dir, 'sheet.html');
    writeFileSync(sheetFile, html);
    const sp = await (await browser.newContext({ viewport: { width: cols * (w + 3) + 12, height: 400 } })).newPage();
    await sp.goto(`file://${sheetFile}`);
    await sp.waitForTimeout(300 + files.length * 20);
    await sp.screenshot({ path: resolve(out, `${slug(name)}.sheet.png`), fullPage: true });
    await sp.close();
  }
  if (errors.length) console.log(`page errors: ${errors.join(' | ')}`);
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
}
