// The edges of every bridge and of the river's quay streets in the built viewer, in a headless browser: the walker is
// set down a metre inside each edge, every metre along it, and walks outwards (straight at the edge and at 35 degrees
// either way), moved by the viewer's own rules (`__probe`: the walls of the level they stand on, the level they stand
// on). A hole is where they get off: down more than a metre (to the water's lower quay, onto a lower deck, to the
// ground beside a ramp), or out over the water or the tracks with no deck under them. On a bridge every outer edge of
// its walked pieces is tried, and on the street every edge of the lower quays (the quay wall from above); a way down
// that is meant is no hole: a stairway (the walker went onto its treads) and a ramp (the street and the quay meet
// there, so nobody drops). Each hole is printed with its place, the bridge and the side, and pictured as from a phone
// held upright, from a few metres back, looking at it. Then the export's edge rule (out/edges.json): what stops the
// walker at those edges against what is drawn there, both ways.
// Usage: npm run build && node scripts/bridges.mjs <outdir> [area]      SHOTS=0: no pictures; ONLY=<name part>: those bridges
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { preview } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = resolve(process.argv[2] ?? 'bridges-shots'), area = process.argv[3] ?? 'paris';
mkdirSync(out, { recursive: true });
const file = (f) => resolve(root, `${process.env.DIST || 'dist'}/data`, area, f);
const data = (f) => JSON.parse(readFileSync(file(f), 'utf8'));
const index = data('cells/index.json'), collision = data('collision.json');
const only = process.env.ONLY ?? '';

const inRing = (ring, x, y) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const inPoly = (rings, x, y) => inRing(rings[0], x, y) && !rings.slice(1).some((h) => inRing(h, x, y));
const area2 = (r) => Math.abs(r.reduce((s, p, i) => { const q = r[(i + 1) % r.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
const box = (r) => { const xs = r.map((p) => p[0]), ys = r.map((p) => p[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const inBox = (b, x, y, m = 0) => x >= b[0] - m && x <= b[2] + m && y >= b[1] - m && y <= b[3] + m;
const yawTo = (dx, dy) => (Math.atan2(-dx, dy) * 180) / Math.PI;   // the viewer's yaw: 0 north, positive towards the west
const COMPASS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'];
const compass = (dx, dy) => COMPASS[Math.round(((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360 / 45) % 8];

const bounds = collision.bounds ?? [];
const within = (x, y) => bounds.some((r) => inPoly(r, x, y));
const water = (collision.water ?? []).map((rings) => ({ rings, b: box(rings[0]) }));
const closed = (collision.closed ?? []).map((rings) => ({ rings, b: box(rings[0]) }));
const lows = (collision.low ?? collision.quays ?? []).map((rings) => ({ rings, b: box(rings[0]) }));
const shut = (list, x, y) => list.some((p) => inBox(p.b, x, y) && inPoly(p.rings, x, y));
// the openings cut in the water and in the railway's land that are not islands nor a yard: a deck's, or a gap round one
const cuts = [...water, ...closed].flatMap((p) => p.rings.slice(1).filter((h) => area2(h) < 8000).map((h) => ({ ring: h, b: box(h), over: water.includes(p) ? 'the water' : 'the tracks' })));
const builtAt = (x, y) => collision.buildings.some((bd) => inRing(bd.rings[0], x, y));

// the bridges: their walked pieces, one bridge to a name and a frame
const decks = (index.decks ?? []).map((d) => ({ ...d, b: box(d.ring) }));
const stairs = decks.filter((d) => String(d.name).startsWith('stairs '));
const groups = new Map();
for (const d of decks) {
  if (String(d.name).startsWith('stairs ')) continue;
  const k = `${d.name}|${d.o.join(',')}`;
  if (!groups.has(k)) groups.set(k, []);
  groups.get(k).push(d);
}
const bridges = [...groups].map(([k, pieces]) => {
  const main = pieces.reduce((a, p) => (p.profile.at(-1)[0] - p.profile[0][0] > a.profile.at(-1)[0] - a.profile[0][0] ? p : a));
  const e = main.u, n = [-e[1], e[0]], o = main.o;
  const as = pieces.flatMap((p) => p.ring.map((q) => (q[0] - o[0]) * e[0] + (q[1] - o[1]) * e[1]));
  return { name: k.split('|')[0], pieces, e, n, o, a: [Math.min(...as), Math.max(...as)], b: box(pieces.flatMap((p) => p.ring)) };
}).filter((br) => !only || br.name.includes(only));
const onDeck = (list, x, y) => list.some((d) => inBox(d.b, x, y) && inRing(d.ring, x, y));
const allSpans = bridges.flatMap((br) => br.pieces);
const distRing = (ring, x, y) => {
  let best = Infinity;
  for (let i = 0; i < ring.length; i++) {
    const [ax, ay] = ring[i], [bx, by] = ring[(i + 1) % ring.length], ex = bx - ax, ey = by - ay, l2 = ex * ex + ey * ey;
    const t = l2 ? Math.max(0, Math.min(1, ((x - ax) * ex + (y - ay) * ey) / l2)) : 0;
    best = Math.min(best, Math.hypot(x - ax - ex * t, y - ay - ey * t));
  }
  return best;
};
const nearest = (x, y) => {
  let best = null, d = Infinity;
  for (const br of bridges) {
    if (!inBox(br.b, x, y, 40)) continue;
    for (const p of br.pieces) { const k = inRing(p.ring, x, y) ? 0 : distRing(p.ring, x, y); if (k < d) { d = k; best = br; } }
  }
  return { br: best, d };
};
/** Points every `step` metres along a ring's edges, each with the edge's normal pointing out of the ring. */
function along(ring, step = 1.0) {
  const cw = ring.reduce((s, p, i) => { const q = ring[(i + 1) % ring.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0) < 0;
  const pts = [];
  for (let i = 0; i < ring.length; i++) {
    const [ax, ay] = ring[i], [bx, by] = ring[(i + 1) % ring.length], len = Math.hypot(bx - ax, by - ay);
    if (len < 0.3) continue;
    const ux = (bx - ax) / len, uy = (by - ay) / len, nx = cw ? -uy : uy, ny = cw ? ux : -ux;   // out of the ring
    for (let s = Math.min(0.5, len / 2); s < len; s += step) pts.push({ x: ax + ux * s, y: ay + uy * s, nx, ny });
  }
  return pts;
}

// the probes: [start x, start y, heading x, heading y, what, side, edge point]
const probes = [];
const turn = (nx, ny, deg) => { const t = (deg * Math.PI) / 180; return [nx * Math.cos(t) - ny * Math.sin(t), nx * Math.sin(t) + ny * Math.cos(t)]; };
for (const br of bridges) for (const p of br.pieces) for (const q of along(p.ring)) {
  if (onDeck(br.pieces, q.x + q.nx * 0.3, q.y + q.ny * 0.3)) continue;            // an edge between two of its pieces
  const sx = q.x - q.nx * 1.0, sy = q.y - q.ny * 1.0;
  if (!onDeck(br.pieces, sx, sy) || !within(sx, sy)) continue;
  for (const deg of [0, 35, -35]) probes.push({ x: sx, y: sy, h: turn(q.nx, q.ny, deg), br, edge: q, on: 'deck' });
}
// the street's edge above a lower quay: the quay wall from above (and the bridgeheads, where it meets the decks)
for (const l of lows) for (const ring of [l.rings[0]]) for (const q of along(ring)) {
  const sx = q.x + q.nx * 1.2, sy = q.y + q.ny * 1.2;
  if (!within(sx, sy) || shut(water, sx, sy) || shut(closed, sx, sy) || shut(lows, sx, sy) || builtAt(sx, sy) || onDeck(stairs, sx, sy)) continue;
  for (const deg of [0, 35, -35]) probes.push({ x: sx, y: sy, h: turn(-q.nx, -q.ny, deg), edge: { ...q, nx: -q.nx, ny: -q.ny }, on: 'street' });
}
console.log(`${bridges.length} bridges, ${probes.length} probes (${probes.filter((p) => p.on === 'deck').length} from the decks, ${probes.filter((p) => p.on === 'street').length} from the quay streets)`);

const PORT = Number(process.env.PORT || 4334);
const server = await preview({ root, build: { outDir: process.env.DIST || 'dist' }, preview: { port: PORT, strictPort: true }, logLevel: 'error' });
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const holes = [];
let failed = false;
try {
  const page = await (await browser.newContext({ viewport: { width: 400, height: 300 } })).newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  const at = probes[0] ?? { x: index.start.x, y: index.start.y };
  await page.goto(`http://localhost:${PORT}/?area=${area}&x=${at.x}&y=${at.y}&sound=off&life=off&look=0`);
  await page.waitForFunction(() => typeof window.__probe === 'function' && window.__state, null, { timeout: 120000 });
  const tracks = [];
  for (let i = 0; i < probes.length; i += 400) {
    const chunk = probes.slice(i, i + 400).map((p) => [p.x, p.y, p.h[0], p.h[1]]);
    tracks.push(...await page.evaluate((c) => c.map(([x, y, ux, uy]) => window.__probe(x, y, ux, uy, 3.5)), chunk));
  }
  probes.forEach((p, k) => {
    const t = tracks[k], [x0, y0, z0] = t[0], [x1, y1, z1] = t.at(-1);
    if (Math.hypot(x0 - p.x, y0 - p.y) > 0.5) return;                          // set down somewhere else: nobody stands there
    if (t.some(([x, y]) => onDeck(stairs, x, y))) return;                     // onto a stairway's treads: a way down
    // a fall: the level under the walker gives way by more than half a metre from one step to the next, and they end
    // up more than a metre down (a slope, a ramp, the steps of a bridge are walked down, not fallen down)
    const drop = z0 - Math.min(...t.slice(1).map((s) => s[2]));
    const fell = t.slice(1).some((s, i) => t[i][3] - s[3] > 0.6) && drop > 1.0;
    const cut = !onDeck(allSpans, x1, y1) && cuts.find((c) => inBox(c.b, x1, y1) && inRing(c.ring, x1, y1));
    if (!fell && !cut) return;
    const near = p.br ? { br: p.br, d: 0 } : nearest(p.edge.x, p.edge.y);
    holes.push({ p, t, x: p.edge.x, y: p.edge.y, z0, z1, drop, to: [x1, y1], what: cut ? `out over ${cut.over}, with no deck under the walker` : `down ${drop.toFixed(1)} m${shut(lows, x1, y1) ? ' onto the lower quay' : onDeck(allSpans, x1, y1) ? ' onto a deck' : ''}`, br: near.d < 20 ? near.br : null, dist: near.d });
  });
  if (errors.filter((e) => !/pointer ?lock/i.test(e)).length) { failed = true; console.log(`FAIL page errors: ${errors.join(' | ')}`); }
  await page.close();

  // one place to a hole: the probes that got off within 4 m of each other along the same edge
  const groups_ = [];
  for (const h of holes) {
    const g = groups_.find((g) => g.br === h.br && g.on === h.p.on && g.list.some((o) => Math.hypot(o.x - h.x, o.y - h.y) < 4));
    if (g) g.list.push(h); else groups_.push({ br: h.br, on: h.p.on, list: [h] });
  }
  const O = index.origin ?? { x: 0, y: 0 };
  const rows = groups_.map((g, k) => {
    const mid = g.list[Math.floor(g.list.length / 2)], xs = g.list.map((h) => h.x), ys = g.list.map((h) => h.y);
    const len = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) + 1;
    const n = [mid.p.edge.nx, mid.p.edge.ny];
    let where;
    if (g.br) {
      const a = (mid.x - g.br.o[0]) * g.br.e[0] + (mid.y - g.br.o[1]) * g.br.e[1];
      const c = (mid.x - g.br.o[0]) * g.br.n[0] + (mid.y - g.br.o[1]) * g.br.n[1];
      const side = compass(...(c >= 0 ? g.br.n : g.br.n.map((v) => -v)));
      where = mid.p.on === 'deck' ? `${g.br.name}, ${side} side, ${(a - g.br.a[0]).toFixed(0)} m of ${(g.br.a[1] - g.br.a[0]).toFixed(0)} along the deck`
        : `${g.br.name}, the quay street ${mid.dist < 1 ? 'at its head' : `${mid.dist.toFixed(0)} m from it`}, on the ${side} side`;
    } else where = `a quay street, ${mid.dist < Infinity ? `${mid.dist.toFixed(0)} m from ${nearest(mid.x, mid.y).br?.name ?? 'no bridge'}` : 'no bridge near'}`;
    return { k: k + 1, where, x: +mid.x.toFixed(1), y: +mid.y.toFixed(1), lambert: [+(mid.x + O.x).toFixed(1), +(mid.y + O.y).toFixed(1)], length_m: +len.toFixed(0),
      faces: compass(...n), what: g.list.map((h) => h.what).sort((a, b) => b.length - a.length)[0], from_z: +mid.z0.toFixed(2), to_z: +mid.z1.toFixed(2), on: g.on,
      bridge: g.br?.name ?? null, track: mid.t.filter((_, i) => i % 5 === 0 || i === mid.t.length - 1).map((s) => s.map((v) => +v.toFixed(2))), view: [mid.p.x - n[0] * 3.5, mid.p.y - n[1] * 3.5, yawTo(...n)] };
  });
  for (const r of rows) console.log(`FAIL hole ${r.k}: ${r.where}: at ${r.x}, ${r.y} (Lambert-93 ${r.lambert.join(', ')}), ${r.length_m} m long, facing ${r.faces}: the walker gets ${r.what}`);
  writeFileSync(resolve(out, 'holes.json'), JSON.stringify(rows, null, 1));

  if (process.env.SHOTS !== '0' && rows.length) {
    const [vw, vh, dpr] = (process.env.VIEW || '390x844x2').split('x').map(Number);
    const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: dpr });
    for (const r of rows.slice(0, Number(process.env.MAX_SHOTS || 80))) {
      const shot = await ctx.newPage();
      const [vx, vy, yaw] = r.view;
      await shot.goto(`http://localhost:${PORT}/?area=${area}&x=${vx.toFixed(1)}&y=${vy.toFixed(1)}&yaw=${yaw.toFixed(0)}&pitch=-15&shot=1&when=tue-1300&sky=clear&sound=off&life=off`);
      await shot.waitForFunction(() => window.__state?.ready === true, null, { timeout: 120000 }).catch(() => {});
      await shot.waitForTimeout(1500);
      await shot.screenshot({ path: resolve(out, `hole_${String(r.k).padStart(2, '0')}.png`) });
      await shot.close();
    }
  }
  const bad = rows.length;
  console.log(`${bad ? 'FAIL' : 'ok  '} ${bad} holes in the edges of ${bridges.length} bridges and of the quay streets (${probes.length} probes)${bad ? `; listed in ${resolve(out, 'holes.json')}` : ''}`);
  failed ||= bad > 0;
  // the edge rule, as the export measured it (pipeline/edges.py, out/edges.json of each part): no wall with nothing
  // drawn on it, no parapet the walker goes through. A map put together from parts reads each part's file and keeps
  // what lies in the cells that part owns.
  const owner = new Map(index.cells.map((c) => [`${c.ix}_${c.iy}`, c.from ?? area]));
  const size = index.cell_size;
  const edgeRows = [], sums = {};
  for (const part of [...new Set(owner.values())].sort()) {
    const f = resolve(root, '..', 'data', 'areas', part, 'out', 'edges.json');
    if (!existsSync(f)) { console.log(`FAIL no edge audit for ${part} (${f}): run its export`); failed = true; continue; }
    const e = JSON.parse(readFileSync(f, 'utf8'));
    for (const [k, v] of Object.entries(e.figures)) sums[k] = (sums[k] ?? 0) + v;
    for (const r of e.found) if (owner.get(`${Math.floor(r.at[0] / size)}_${Math.floor(r.at[1] / size)}`) === part) edgeRows.push({ ...r, part });
  }
  for (const r of edgeRows) console.log(`FAIL edge ${r.bridge ?? 'a quay street'} (${r.on}): ${r.what}, ${r.length_m} m, at ${r.at.join(', ')} (${r.part})`);
  const m = (k) => (sums[k] ?? 0).toFixed(1);
  console.log(`${edgeRows.length ? 'FAIL' : 'ok  '} ${edgeRows.length} stretches where what stops the walker and what is drawn part: deck walls ${m('deck_walls_m')} m (${m('deck_walls_bare_m')} bare), quay walls ${m('quay_walls_m')} m (${m('quay_walls_bare_m')} bare), parapets ${m('parapets_m')} m (${m('parapets_open_m')} open), bridges' own sides ${m('hand_edge_m')} m (${m('hand_edge_open_m')} open), in stretches of under a metre each (counted for every part, its borders included)`);
  failed ||= edgeRows.length > 0;
} finally {
  await browser.close();
  await new Promise((r) => server.httpServer.close(r));
}
process.exit(failed ? 1 : 0);
