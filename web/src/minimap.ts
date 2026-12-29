// Mini map: a small heading-up disc in the corner, zoomed by a pinch or the wheel; tap it (or press M) for a
// north-up overview with street names that zooms and pans. Drawn in the same paper, wash and ink as the scene.
// Only the part in view is painted, from a grid index, so the size of the area does not matter.

import { LINE_INKS, lineDisc } from './disc';

type Ring = [number, number][];
export interface MapData {
  roadway: Ring[][];
  water?: Ring[][];
  rail?: { land: Ring[][]; tracks: Ring[] };   // railway land and the tracks on it
  streets: { name: string; pts: Ring }[];
  stations: { name: string; x: number; y: number }[];
}
interface Shapes { bounds: Ring[][]; buildings: { rings: Ring[] }[]; trees?: [number, number, number, number][]; solids?: Ring[]; water?: Ring[][]; closed?: Ring[][]; metro?: [number, number, string][] }

const RADIUS_M = 85;        // metres from the player to the rim of the disc, to begin with
const RADIUS_MIN = 40, RADIUS_MAX = 700;
const FAR_OUT = 0.5;        // a métro line may take the overview this much further out than the whole area needs
const HOLD_MS = 400;        // how long a press must last before the magnifier comes up
const REACH_PX = 2;          // pixels per metre of the reachability mask
const REACH_M = 120;        // the mask covers this far round the spot aimed at
const LOUPE = 150;          // CSS pixels across the magnifier
const LOUPE_M = 16;         // metres from its centre to its rim
const SIZE = 132;           // CSS pixels across the disc
const GRID = 100;           // metres: cell of the index that finds what is near a place
const LEAF = 'rgba(132,168,112,0.55)';
const WATER = '#a9c6d6', BALLAST = '#d6d0c6';
const PAPER = '#f4efe4', INK = '#3c455d', WASH = '#e6d9bd', ROAD = '#cfd4da', ACCENT = '#b5482f';

export interface Quarter { name: string; x: number; y: number; yaw: number; ring: Ring }

// Nothing is painted for the whole area at once: an arrondissement at a useful scale is a larger canvas
// than a phone allows. The disc keeps a north-up tile three discs wide round the walker and repaints it
// when the walker nears its edge; the overview and the reachability mask paint only what they show.
/** A box on the page, as getBoundingClientRect gives it. */
/** A market's ground: its outline, where its name goes, and its days and hours in a few words. */
export interface Pitch { name: string; rings: Ring[]; at: [number, number]; when?: string }
export interface Box { left: number; top: number; right: number; bottom: number }

export class MiniMap {
  private tile = document.createElement('canvas');
  private tileAt: [number, number, number] | null = null;    // centre x, y and the radius it was painted for
  private disc = document.createElement('canvas');
  private full = document.createElement('canvas');
  private sheet = document.createElement('canvas');           // the overview without the walker's arrow
  private sheetDirty = true;
  private loupe = document.createElement('canvas');
  private reach: { x0: number; y1: number; w: number; h: number; ok: Uint8Array; cx: number; cy: number } | null = null;
  private boxes: [number, number, number, number][] = [];
  private cellsB = new Map<number, number[]>();               // grid cell -> buildings
  private cellsT = new Map<number, number[]>();               // grid cell -> trees
  private label = document.createElement('div');
  private minX = Infinity; private minY = Infinity; private maxX = -Infinity; private maxY = -Infinity;
  private expanded = false;
  private tick = 0;
  private x = 0; private y = 0; private yaw = 0;
  private radius = RADIUS_M;
  private fx = 0; private fy = 0; private fk = 1;             // overview: the place at its middle, CSS pixels per metre
  private fkMin = 0.05;
  private quarters: Quarter[] = [];
  private markets: Pitch[] = [];
  private standing: (m: Pitch) => boolean = () => false;
  private lines: { ref: string; stations: string[] }[] = [];
  private pickStrip: Box | null = null;                       // what lies over the map meanwhile, on the page
  private picking: { refs: string[]; from: string; done: (name: string | null, ref?: string) => void } | null = null;   // the métro lines a stop is being chosen on
  private names: { name: string; len: number; mx: number; my: number; ang: number }[] = [];
  private dpr = Math.min(window.devicePixelRatio || 1, 3);
  private segs: { name: string; ax: number; ay: number; bx: number; by: number }[] = [];

  constructor(private map: MapData, private shapes: Shapes) {
    for (const poly of shapes.bounds) for (const [x, y] of poly[0]) {
      this.minX = Math.min(this.minX, x); this.maxX = Math.max(this.maxX, x);
      this.minY = Math.min(this.minY, y); this.maxY = Math.max(this.maxY, y);
    }
    const pad = 110; // the build margin beyond the test area
    this.minX -= pad; this.minY -= pad; this.maxX += pad; this.maxY += pad;
    for (const s of map.streets) for (let i = 0; i + 1 < s.pts.length; i++) {
      this.segs.push({ name: s.name, ax: s.pts[i][0], ay: s.pts[i][1], bx: s.pts[i + 1][0], by: s.pts[i + 1][1] });
    }
    // one name per street, set along its longest stretch
    const best = new Map<string, { len: number; mx: number; my: number; ang: number }>();
    for (const s of this.segs) {
      const len = Math.hypot(s.bx - s.ax, s.by - s.ay), cur = best.get(s.name);
      if (!cur || len > cur.len) {
        let ang = Math.atan2(-(s.by - s.ay), s.bx - s.ax);
        if (ang > Math.PI / 2) ang -= Math.PI; else if (ang < -Math.PI / 2) ang += Math.PI;
        best.set(s.name, { len, mx: (s.ax + s.bx) / 2, my: (s.ay + s.by) / 2, ang });
      }
    }
    this.names = [...best].map(([name, b]) => ({ name, ...b })).sort((p, q) => q.len - p.len);

    const d = this.disc;
    d.id = 'minimap'; this.full.id = 'overview';
    d.width = d.height = SIZE * this.dpr;
    this.tile.width = this.tile.height = SIZE * this.dpr * 3;
    d.style.cssText = `position:fixed;right:max(10px,env(safe-area-inset-right));top:max(10px,env(safe-area-inset-top));` +
      `width:${SIZE}px;height:${SIZE}px;border-radius:50%;box-shadow:0 0 0 1.5px ${INK}aa;touch-action:none;cursor:pointer;`;
    this.label.style.cssText = `position:fixed;right:max(10px,env(safe-area-inset-right));top:calc(max(10px,env(safe-area-inset-top)) + ${SIZE + 7}px);` +
      `width:${SIZE}px;text-align:center;font:italic 12px/1.2 Georgia,serif;color:${INK};pointer-events:none;` +
      `text-shadow:0 0 3px ${PAPER},0 0 3px ${PAPER};`;
    this.full.style.cssText = `position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);display:none;` +
      `box-shadow:0 0 0 1.5px ${INK}aa,0 6px 30px rgba(60,69,93,.25);border-radius:6px;touch-action:none;cursor:pointer;`;
    this.loupe.width = this.loupe.height = LOUPE * this.dpr;
    this.loupe.style.cssText = `position:fixed;display:none;width:${LOUPE}px;height:${LOUPE}px;border-radius:50%;pointer-events:none;` +
      `box-shadow:0 0 0 2px ${INK},0 6px 24px rgba(60,69,93,.35);z-index:5;`;
    this.boxes = shapes.buildings.map((b) => {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [x, y] of b.rings[0]) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
      return [x0, y0, x1, y1];
    });
    const put = (m: Map<number, number[]>, key: number, i: number) => { const l = m.get(key); if (l) l.push(i); else m.set(key, [i]); };
    this.boxes.forEach((b, i) => {
      for (let gx = Math.floor(b[0] / GRID); gx <= Math.floor(b[2] / GRID); gx++)
        for (let gy = Math.floor(b[1] / GRID); gy <= Math.floor(b[3] / GRID); gy++) put(this.cellsB, gx * 4096 + gy, i);
    });
    (shapes.trees ?? []).forEach((t, i) => put(this.cellsT, Math.floor(t[0] / GRID) * 4096 + Math.floor(t[1] / GRID), i));
    document.body.append(d, this.label, this.full, this.loupe);
    // A tap opens or closes the overview. Holding a spot for HOLD_MS brings up a magnifier over it;
    // drag to place the cross exactly, let go to move the player there. Two fingers (or the wheel) zoom
    // the disc or the overview; one finger dragged across the overview moves it.
    let timer = 0, aiming = false, panning = false, sx = 0, sy = 0, pinch = 0;
    const fingers = new Map<number, [number, number]>();
    const cancel = () => { clearTimeout(timer); timer = 0; aiming = false; this.loupe.style.display = 'none'; };
    const aim = (el: HTMLElement, cx: number, cy: number) => this.drawLoupe(this.locate(el, cx, cy), el === d ? this.yaw : 0, cx, cy);
    const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
    const middle = (): [number, number] => { const [a, b] = [...fingers.values()]; return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; };
    const down = (e: PointerEvent) => {
      e.preventDefault(); e.stopPropagation();
      const el = e.currentTarget as HTMLElement;
      el.setPointerCapture(e.pointerId); // keep following the finger when it slides off the map
      fingers.set(e.pointerId, [e.clientX, e.clientY]);
      cancel(); panning = false;
      if (fingers.size === 2) { pinch = spread(); return; }
      sx = e.clientX; sy = e.clientY;
      timer = window.setTimeout(() => { timer = 0; aiming = true; aim(el, sx, sy); }, HOLD_MS);
    };
    const move = (e: PointerEvent) => {
      const el = e.currentTarget as HTMLElement, was = fingers.get(e.pointerId);
      if (!was) return;
      fingers.set(e.pointerId, [e.clientX, e.clientY]);
      if (fingers.size === 2) {
        e.preventDefault();
        const now = spread();
        if (pinch > 0 && now > 0) this.zoom(el, now / pinch, ...middle());
        pinch = now;
      } else if (aiming) { e.preventDefault(); aim(el, e.clientX, e.clientY); }
      else if (panning) { this.fx -= (e.clientX - was[0]) / this.fk; this.fy += (e.clientY - was[1]) / this.fk; this.clampFull(); }
      else if (timer && Math.hypot(e.clientX - sx, e.clientY - sy) > 12) { cancel(); panning = el === this.full; }
    };
    const up = (e: PointerEvent) => {
      e.preventDefault(); e.stopPropagation();
      const two = fingers.size >= 2;
      fingers.delete(e.pointerId);
      if (two) { pinch = 0; panning = false; cancel(); return; }
      if (aiming) {
        const at = this.locate(e.currentTarget as HTMLElement, e.clientX, e.clientY), spot = this.free(at[0], at[1]);
        if (spot) { this.onTeleport(spot[0], spot[1]); if (this.expanded) this.toggle(); this.tick = 0; }
      } else if (timer) {
        const st = e.currentTarget === this.full ? this.stationAt(e.clientX, e.clientY) : null;
        if (this.picking && e.currentTarget === this.full) {         // lines are shown: a tap chooses one of their stops, and nothing else
          const p = this.picking;
          if (st && st !== p.from) { this.picking = null; this.sheetDirty = true; this.tick = 0; p.done(st, p.refs.find((r) => this.stops(r).some((q) => q.name === st))); }
        } else if (st) this.onStation(st); else this.toggle();
      }
      panning = false;
      cancel();
    };
    for (const el of [d, this.full]) {
      el.addEventListener('pointerdown', down);
      el.addEventListener('pointermove', move);
      el.addEventListener('pointerup', up);
      el.addEventListener('pointercancel', (e) => { fingers.delete(e.pointerId); pinch = 0; panning = false; cancel(); });
      el.addEventListener('wheel', (e) => { e.preventDefault(); e.stopPropagation(); this.zoom(el, Math.exp(-e.deltaY * 0.0022), e.clientX, e.clientY); }, { passive: false });
      el.addEventListener('contextmenu', (e) => e.preventDefault());
      el.style.setProperty('-webkit-touch-callout', 'none'); el.style.userSelect = 'none';
      // keep these taps away from the game's look, joystick and tap gestures
      for (const t of ['touchstart', 'touchmove', 'touchend', 'pointerdown', 'click']) el.addEventListener(t, (e) => e.stopPropagation());
    }
    window.addEventListener('keydown', (e) => { if (e.code === 'KeyM' && !e.repeat) this.toggle(); });
    window.addEventListener('resize', () => this.sizeFull());
    this.sizeFull();
  }

  /** Called with the place to move the player to (metres east, north). */
  onTeleport: (x: number, y: number) => void = () => {};

  /** Called with the name of a station tapped on the overview. */
  onStation: (name: string) => void = () => {};

  /** The métro's lines, as lists of station names in order: drawn on the overview from station to station. */
  setLines(lines: { ref: string; stations: string[] }[]) { this.lines = lines; this.sheetDirty = true; }

  get open() { return this.expanded; }

  /** The markets' pitches, and how to tell whether one has its stalls up now. */
  setMarkets(list: Pitch[], standing: (m: Pitch) => boolean) { this.markets = list; this.standing = standing; this.redraw(); }

  /** Something drawn on the map changed: both maps are painted again. */
  redraw() { this.tileAt = null; this.sheetDirty = true; }

  /** Where a place of the ground lies on the overview, in page pixels (the tests tap stations with it). */
  screenOf(x: number, y: number): [number, number] {
    const r = this.full.getBoundingClientRect();
    return [r.left + r.width / 2 + (x - this.fx) * this.fk, r.top + r.height / 2 - (y - this.fy) * this.fk];
  }

  private stationAt(cx: number, cy: number): string | null {
    const [x, y] = this.locate(this.full, cx, cy);
    const of = this.picking ? this.pickStops() : this.map.stations;
    let best: string | null = null, far = (this.picking ? 26 : 18) / this.fk;    // within a fingertip of its mark
    for (const s of of) { const d = Math.hypot(s.x - x, s.y - y); if (d < far) { far = d; best = s.name; } }
    return best;
  }

  /** The stations of a line that lie in this area, in the line's order. */
  private stops(ref: string): MapData['stations'] {
    const at = new Map(this.map.stations.map((s) => [s.name, s]));
    return (this.lines.find((l) => l.ref === ref)?.stations ?? []).map((n) => at.get(n)).filter((s): s is MapData['stations'][number] => !!s);
  }

  /** Every station of the lines being chosen from, once each. */
  private pickStops(): MapData['stations'] {
    return [...new Set(this.picking!.refs.flatMap((r) => this.stops(r)))];
  }

  /** Choose a stop of some métro lines on the overview. The map opens far enough out to show them whole, the
   *  streets go pale and each line is drawn across them in its ink with its stops; a tap on one calls `done` with
   *  its name and the line it lies on (the first of `refs`, if several). Shutting the map calls it with null.
   *  `from` is the station the rider is at: marked, and not to be chosen. */
  choose(refs: string[], from: string, done: (name: string | null, ref?: string) => void, strip: Box | null = null) {
    this.picking = { refs, from, done };
    if (!this.expanded) { this.expanded = true; this.shown(); }
    this.refit(strip);
  }

  /** Set the line being chosen from in the part of the sheet that is free. `strip` is the box, on the page, of
   *  what lies over the map (the métro's strip: across its foot on an upright screen, in a corner on a wide
   *  one). The line goes above it or beside it, whichever leaves it more room, and the map may go further
   *  out than it otherwise does to get the whole line in. */
  refit(strip: Box | null) {
    if (!this.picking) return;
    this.pickStrip = strip;
    const pts = this.pickStops(), r = this.full.getBoundingClientRect();
    let free = [r.left, r.top, r.right, r.bottom];
    if (strip) {
      const area = (f: number[]) => Math.max(0, f[2] - f[0]) * Math.max(0, f[3] - f[1]);
      free = [[r.left, r.top, r.right, Math.min(r.bottom, strip.top)], [Math.max(r.left, strip.right), r.top, r.right, r.bottom],
        [r.left, r.top, Math.min(r.right, strip.left), r.bottom]].sort((p, q) => area(q) - area(p))[0];
    }
    const fw = free[2] - free[0], fh = free[3] - free[1];
    const left = 30, right = Math.min(pts.length > 12 ? 90 : 170, fw * 0.42), top = 40, bottom = 40;      // room for the names beside the stops
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const s of pts) { x0 = Math.min(x0, s.x); x1 = Math.max(x1, s.x); y0 = Math.min(y0, s.y); y1 = Math.max(y1, s.y); }
    if (pts.length) {
      this.fk = Math.min(1.4, Math.max(this.fkMin * FAR_OUT, Math.min((fw - left - right) / Math.max(1, x1 - x0), (fh - top - bottom) / Math.max(1, y1 - y0))));
      // the middle of the line under the middle of the free part
      this.fx = (x0 + x1) / 2 - ((free[0] + left + free[2] - right) / 2 - (r.left + r.right) / 2) / this.fk;
      this.fy = (y0 + y1) / 2 + ((free[1] + top + free[3] - bottom) / 2 - (r.top + r.bottom) / 2) / this.fk;
    }
    this.clampFull();
  }

  /** Leave the choosing of a stop without a word to whoever asked, and shut the map. */
  endChoice() {
    if (!this.picking) return;
    this.picking = null;
    if (this.expanded) this.toggle(); else { this.sheetDirty = true; this.tick = 0; }
  }

  /** The quarters of the area: outlined and named on the overview. */
  setQuarters(q: Quarter[]) { this.quarters = q; this.sheetDirty = true; }

  /** Zoom the disc or the overview by `f` (more than 1: closer), keeping the place under (cx, cy) still. */
  private zoom(el: HTMLElement, f: number, cx: number, cy: number) {
    if (el === this.disc) {
      this.radius = Math.min(RADIUS_MAX, Math.max(RADIUS_MIN, this.radius / f));
      this.tick = 0;
      return;
    }
    const at = this.locate(el, cx, cy), r = el.getBoundingClientRect();
    this.fk = Math.min(6, Math.max(this.picking ? Math.min(this.fk, this.fkMin) : this.fkMin, this.fk * f));
    this.fx = at[0] - (cx - r.left - r.width / 2) / this.fk;
    this.fy = at[1] + (cy - r.top - r.height / 2) / this.fk;
    this.clampFull();
  }

  private clampFull() {
    if (this.picking) {      // a line is shown where the strip leaves room: only keep the area on the sheet
      this.fx = Math.min(this.maxX, Math.max(this.minX, this.fx)); this.fy = Math.min(this.maxY, Math.max(this.minY, this.fy));
      this.sheetDirty = true; this.tick = 0;
      return;
    }
    // the sheet never shows more than a third of itself beyond the area, and less the further out it is:
    // fully out, the area sits in the middle
    const one = (v: number, lo: number, hi: number, px: number) => {
      const half = px / this.dpr / this.fk / 2, slack = half * Math.min(0.66, this.fk / this.fkMin - 1);
      return hi - lo <= 2 * (half - slack) ? (lo + hi) / 2 : Math.min(hi - half + slack, Math.max(lo + half - slack, v));
    };
    this.fx = one(this.fx, this.minX, this.maxX, this.full.width);
    this.fy = one(this.fy, this.minY, this.maxY, this.full.height);
    this.sheetDirty = true; this.tick = 0;
  }

  /** The place on the ground under a point of the disc or of the overview (client coordinates). */
  private locate(el: HTMLElement, cx: number, cy: number): [number, number] {
    const r = el.getBoundingClientRect();
    const u = cx - r.left, v = cy - r.top;
    if (el === this.full) return [this.fx + (u - r.width / 2) / this.fk, this.fy - (v - r.height / 2) / this.fk];
    const m = (2 * this.radius) / r.width, a = u * m - this.radius, b = v * m - this.radius;
    const c = Math.cos(this.yaw), sn = Math.sin(this.yaw);
    return [this.x + a * c + b * sn, this.y - (-a * sn + b * c)];
  }

  /** What stands in a box of the ground, from the index. */
  private near(cells: Map<number, number[]>, x0: number, y0: number, x1: number, y1: number): number[] {
    const out = new Set<number>();
    for (let gx = Math.floor(x0 / GRID); gx <= Math.floor(x1 / GRID); gx++)
      for (let gy = Math.floor(y0 / GRID); gy <= Math.floor(y1 / GRID); gy++) for (const i of cells.get(gx * 4096 + gy) ?? []) out.add(i);
    return [...out];
  }

  /** Paint the map of the box (x0, y0)-(x1, y1) at k pixels per metre, north up, with the place (wx, wy) at
   *  the pixel (ox, oy). Fine things are left out when a pixel is more than a few metres. */
  /** Railway land as a grey wash, its tracks as thin ink lines (the canvas is in metres here). */
  private rails(c: CanvasRenderingContext2D, path: (rings: Ring[]) => void) {
    const r = this.map.rail;
    if (!r) return;
    c.fillStyle = BALLAST;
    for (const poly of r.land) { path(poly); c.fill('evenodd'); }
    c.save();
    c.strokeStyle = `${INK}88`; c.lineWidth = 0.7; c.lineJoin = 'round';
    c.beginPath();
    for (const t of r.tracks) t.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.stroke();
    c.restore();
  }

  private paint(c: CanvasRenderingContext2D, wx: number, wy: number, ox: number, oy: number, k: number, x0: number, y0: number, x1: number, y1: number, u: number) {
    c.save();
    c.translate(ox, oy); c.scale(k, -k); c.translate(-wx, -wy);
    const path = (rings: Ring[]) => {
      c.beginPath();
      for (const r of rings) { r.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath(); }
    };
    c.fillStyle = WATER;
    for (const poly of this.map.water ?? []) { path(poly); c.fill('evenodd'); }
    this.rails(c, path);
    c.fillStyle = ROAD;
    for (const poly of this.map.roadway) { path(poly); c.fill('evenodd'); }
    c.fillStyle = WASH; c.strokeStyle = INK; c.lineWidth = Math.min(0.6, (0.9 * u) / k); c.lineJoin = 'round';
    const outline = k > 0.25 * u;
    for (const i of this.near(this.cellsB, x0, y0, x1, y1)) { path(this.shapes.buildings[i].rings); c.fill('evenodd'); if (outline) c.stroke(); }
    // a market's pitch: a wash of the accent, fuller and with a firm edge while its stalls are up
    for (const m of this.markets) {
      const on = this.standing(m);
      path(m.rings);
      c.fillStyle = on ? `${ACCENT}66` : `${ACCENT}22`; c.fill();
      c.lineWidth = ((on ? 1.3 : 0.9) * u) / k; c.strokeStyle = on ? ACCENT : `${ACCENT}99`;
      c.setLineDash(on ? [] : [(3 * u) / k, (3 * u) / k]); c.stroke(); c.setLineDash([]);
    }
    if (k > 0.5 * u) {
      c.fillStyle = LEAF;
      const trees = this.shapes.trees ?? [];
      for (const i of this.near(this.cellsT, x0, y0, x1, y1)) { const [x, y, , r] = trees[i]; c.beginPath(); c.arc(x, y, Math.max(r * 0.8, 1.5), 0, 7); c.fill(); }
    }
    // the edge of the walkable area, as a dashed ink line
    c.setLineDash([(7 * u) / k, (6 * u) / k]); c.lineWidth = (1.6 * u) / k; c.strokeStyle = ACCENT;
    for (const poly of this.shapes.bounds) { path(poly); c.stroke(); }
    c.setLineDash([]);
    c.restore();
    const sx = (x: number) => ox + (x - wx) * k, sy = (y: number) => oy - (y - wy) * k;
    if (k > 0.6 * u) for (const [x, y] of this.shapes.metro ?? []) { // entrances: small accent squares
      if (x < x0 || x > x1 || y < y0 || y > y1) continue;
      c.fillStyle = ACCENT; c.fillRect(sx(x) - 2.2 * u, sy(y) - 2.2 * u, 4.4 * u, 4.4 * u);
      c.strokeStyle = PAPER; c.lineWidth = 0.8 * u; c.strokeRect(sx(x) - 2.2 * u, sy(y) - 2.2 * u, 4.4 * u, 4.4 * u);
    }
    const big = k > 0.3 * u ? 1 : 0.7;
    for (const s of this.map.stations) {
      if (s.x < x0 || s.x > x1 || s.y < y0 || s.y > y1) continue;
      c.beginPath(); c.arc(sx(s.x), sy(s.y), 5 * u * big, 0, 7); c.fillStyle = PAPER; c.fill();
      c.lineWidth = 2 * u * big; c.strokeStyle = ACCENT; c.stroke();
      c.fillStyle = ACCENT; c.font = `bold ${8 * u * big}px Georgia,serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
      c.fillText('M', sx(s.x), sy(s.y) + 0.5 * u);
    }
  }

  /** The magnifier: the map around `at`, redrawn from the outlines so it stays sharp, turned by `rot`
   *  like the map under the finger, and set clear of the finger at (cx, cy). */
  private drawLoupe(at: [number, number], rot: number, cx: number, cy: number) {
    const l = this.loupe, n = l.width, k = n / (2 * LOUPE_M), [wx, wy] = at;
    const top = cy - LOUPE - 34 > 4 ? cy - LOUPE - 34 : cy + 44; // above the finger, or below it at the top edge
    l.style.left = `${Math.min(window.innerWidth - LOUPE - 4, Math.max(4, cx - LOUPE / 2))}px`;
    l.style.top = `${top}px`; l.style.display = 'block';
    const c = l.getContext('2d')!;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = PAPER; c.fillRect(0, 0, n, n);
    c.save();
    c.translate(n / 2, n / 2); c.rotate(rot); c.scale(k, -k); c.translate(-wx, -wy);
    const path = (rings: Ring[]) => {
      c.beginPath();
      for (const r of rings) { r.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath(); }
    };
    c.fillStyle = WATER;
    for (const poly of this.map.water ?? []) { path(poly); c.fill('evenodd'); }
    this.rails(c, path);
    c.fillStyle = ROAD;
    for (const poly of this.map.roadway) { path(poly); c.fill('evenodd'); }
    c.fillStyle = WASH; c.strokeStyle = INK; c.lineWidth = 0.22; c.lineJoin = 'round';
    const reach = LOUPE_M * 1.5;
    this.boxes.forEach((b, i) => {
      if (b[0] > wx + reach || b[2] < wx - reach || b[1] > wy + reach || b[3] < wy - reach) return;
      path(this.shapes.buildings[i].rings); c.fill('evenodd'); c.stroke();
    });
    for (const [x, y, t, r] of this.shapes.trees ?? []) {
      if (Math.abs(x - wx) > reach || Math.abs(y - wy) > reach) continue;
      c.fillStyle = LEAF; c.beginPath(); c.arc(x, y, Math.max(r * 0.8, 1.5), 0, 7); c.fill();
      c.fillStyle = INK; c.beginPath(); c.arc(x, y, Math.max(t, 0.25), 0, 7); c.fill();
    }
    c.setLineDash([1.6, 1.4]); c.lineWidth = 0.35; c.strokeStyle = ACCENT;
    for (const poly of this.shapes.bounds) { path(poly); c.stroke(); }
    c.setLineDash([]);
    c.restore();
    const put = (x: number, y: number): [number, number] => {
      const a = (x - wx) * k, b = -(y - wy) * k, co = Math.cos(rot), si = Math.sin(rot);
      return [n / 2 + a * co - b * si, n / 2 + a * si + b * co];
    };
    c.save(); c.translate(...put(this.x, this.y)); c.rotate(rot - this.yaw); this.arrow(c, 7 * this.dpr); c.restore();
    // where the player will land: the spot itself, or the nearest walkable place when it is blocked
    const spot = this.free(wx, wy), u = this.dpr;
    c.lineWidth = 1.5 * u; c.strokeStyle = spot ? INK : `${INK}66`;
    c.beginPath();
    for (const [ax, ay] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { c.moveTo(n / 2 + ax * 5 * u, n / 2 + ay * 5 * u); c.lineTo(n / 2 + ax * 13 * u, n / 2 + ay * 13 * u); }
    c.stroke();
    if (spot) {
      const [qx, qy] = put(spot[0], spot[1]);
      c.beginPath(); c.arc(qx, qy, 3.2 * u, 0, 7); c.fillStyle = ACCENT; c.fill(); c.lineWidth = 1.2 * u; c.strokeStyle = PAPER; c.stroke();
    }
  }

  /** Which ground round (x, y) can be walked away from: the outlines painted at REACH_PX pixels per metre
   *  over REACH_M each way, then filled inwards from the edge of that window. A closed yard between
   *  buildings is open ground that the fill never reaches, and a jump into one would leave the player
   *  shut in. Kept while the spot aimed at stays near the middle of the window. */
  private reachable(x: number, y: number) {
    const r = this.reach;
    if (r && Math.abs(x - r.cx) < REACH_M - 50 && Math.abs(y - r.cy) < REACH_M - 50) return r;
    const w = 2 * REACH_M * REACH_PX, h = w, x0 = x - REACH_M, y1 = y + REACH_M;
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const c = cv.getContext('2d', { willReadFrequently: true })!;
    c.fillStyle = '#000'; c.fillRect(0, 0, w, h);
    c.scale(REACH_PX, -REACH_PX); c.translate(-x0, -y1);
    const path = (rings: Ring[]) => { c.beginPath(); for (const q of rings) { q.forEach(([px, py], i) => (i ? c.lineTo(px, py) : c.moveTo(px, py))); c.closePath(); } };
    c.fillStyle = '#fff';
    for (const poly of this.shapes.bounds) { path(poly); c.fill('evenodd'); }
    c.fillStyle = '#000'; c.strokeStyle = '#000'; c.lineWidth = 0.6; // the stroke stands in for the player's width
    for (const i of this.near(this.cellsB, x0, y - REACH_M, x + REACH_M, y1)) { path([this.shapes.buildings[i].rings[0]]); c.fill(); c.stroke(); }
    for (const q of this.shapes.solids ?? []) { path([q]); c.fill(); c.stroke(); } // railings can close a space off
    for (const poly of this.shapes.water ?? []) { path(poly); c.fill('evenodd'); c.stroke(); } // no jumping onto open water
    for (const poly of this.shapes.closed ?? []) { path(poly); c.fill('evenodd'); c.stroke(); } // nor onto the railway
    const px = c.getImageData(0, 0, w, h).data, ok = new Uint8Array(w * h);
    const open = (i: number) => px[i * 4] > 200;
    const stack: number[] = [];
    for (let i = 0; i < w; i++) for (const j of [i, i + (h - 1) * w, i * w, i * w + w - 1]) if (!ok[j] && open(j)) { ok[j] = 1; stack.push(j); }
    while (stack.length) {
      const i = stack.pop()!, cx = i % w;
      for (const j of [cx > 0 ? i - 1 : -1, cx < w - 1 ? i + 1 : -1, i - w, i + w]) {
        if (j >= 0 && j < ok.length && !ok[j] && open(j)) { ok[j] = 1; stack.push(j); }
      }
    }
    return (this.reach = { x0, y1, w, h, ok, cx: x, cy: y });
  }

  private walkable(x: number, y: number, m = this.reachable(x, y)): boolean {
    const i = Math.floor((x - m.x0) * REACH_PX), j = Math.floor((m.y1 - y) * REACH_PX);
    return i >= 0 && j >= 0 && i < m.w && j < m.h && m.ok[i + j * m.w] === 1;
  }

  /** The walkable place nearest to (x, y), searched outwards to 40 m; null if there is none. */
  private free(x: number, y: number): [number, number] | null {
    const m = this.reachable(x, y);
    if (this.walkable(x, y, m)) return [x, y];
    for (let r = 1; r <= 40; r++) {
      const n = Math.ceil(r * 6);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2, qx = x + Math.cos(a) * r, qy = y + Math.sin(a) * r;
        if (this.walkable(qx, qy, m)) return [qx, qy];
      }
    }
    return null;
  }

  hide() { this.disc.style.display = this.label.style.display = this.full.style.display = this.loupe.style.display = 'none'; this.expanded = false; document.body.classList.remove('map-open'); this.tick = -1e9; }

  toggle() {
    this.expanded = !this.expanded;
    const p = this.picking;
    if (p && !this.expanded) { this.picking = null; this.sheetDirty = true; p.done(null); }
    this.shown();
    if (this.expanded) { this.fx = this.x; this.fy = this.y; this.fk = Math.max(this.fkMin, Math.min(this.fk, 1.2)); if (this.fk === 1) this.fk = Math.max(this.fkMin, 0.45); this.clampFull(); }
    this.tick = 0;
  }

  /** The overview is up, or down again: while it is up the disc it grew from, and the menus over its corner
   *  (index.html, `map-open`), stand aside. */
  private shown() {
    this.full.style.display = this.expanded ? 'block' : 'none';
    this.disc.style.visibility = this.label.style.visibility = this.expanded ? 'hidden' : '';
    document.body.classList.toggle('map-open', this.expanded);
  }

  private sizeFull() {
    const w = Math.round(window.innerWidth * 0.92), h = Math.round(window.innerHeight * 0.86);
    this.full.style.width = `${w}px`; this.full.style.height = `${h}px`;
    this.full.width = this.sheet.width = Math.round(w * this.dpr); this.full.height = this.sheet.height = Math.round(h * this.dpr);
    // as far out as shows the whole area
    this.fkMin = Math.min(w / (this.maxX - this.minX), h / (this.maxY - this.minY));
    this.fk = Math.max(this.fk, this.fkMin);
    this.sheetDirty = true; this.tick = 0;
  }

  private arrow(c: CanvasRenderingContext2D, size: number) {
    c.beginPath(); c.moveTo(0, -size); c.lineTo(size * 0.72, size * 0.8); c.lineTo(0, size * 0.38); c.lineTo(-size * 0.72, size * 0.8); c.closePath();
    c.fillStyle = ACCENT; c.fill(); c.lineWidth = size * 0.22; c.strokeStyle = PAPER; c.stroke();
  }

  private nearestStreet(x: number, y: number): string {
    let best = 28 * 28, name = '';
    for (const s of this.segs) {
      const ex = s.bx - s.ax, ey = s.by - s.ay, l2 = ex * ex + ey * ey;
      const t = l2 > 0 ? Math.min(1, Math.max(0, ((x - s.ax) * ex + (y - s.ay) * ey) / l2)) : 0;
      const dx = x - s.ax - ex * t, dy = y - s.ay - ey * t, d2 = dx * dx + dy * dy;
      if (d2 < best) { best = d2; name = s.name; }
    }
    return name;
  }

  /** x, y in metres east/north of the origin; yaw in radians, 0 = north, positive towards west. */
  update(x: number, y: number, yaw: number) {
    this.tick++;
    this.x = x; this.y = y; this.yaw = yaw;
    if (this.tick < 0) return;
    if (this.tick % 15 === 1) this.label.textContent = this.nearestStreet(x, y);
    if (this.expanded && this.tick % 6 === 1) this.drawFull(x, y, yaw);
    if (this.tick % 2) return;
    const c = this.disc.getContext('2d')!, n = this.disc.width, R = this.radius, k = n / (2 * R);
    // the tile is three discs wide: good until the walker is two radii from its middle, or the zoom changes
    const t = this.tileAt;
    if (!t || t[2] !== R || Math.abs(x - t[0]) > 2 * R - 2 || Math.abs(y - t[1]) > 2 * R - 2) {
      const tc = this.tile.getContext('2d')!, tn = this.tile.width;
      tc.setTransform(1, 0, 0, 1, 0, 0);
      tc.fillStyle = PAPER; tc.fillRect(0, 0, tn, tn);
      this.paint(tc, x, y, tn / 2, tn / 2, k, x - 3 * R, y - 3 * R, x + 3 * R, y + 3 * R, this.dpr);
      this.tileAt = [x, y, R];
    }
    const [tx, ty] = this.tileAt!;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = PAPER; c.fillRect(0, 0, n, n);
    c.save();
    c.beginPath(); c.arc(n / 2, n / 2, n / 2, 0, 7); c.clip();
    c.translate(n / 2, n / 2); c.rotate(yaw);
    c.drawImage(this.tile, -this.tile.width / 2 - (x - tx) * k, -this.tile.height / 2 + (y - ty) * k);
    c.restore();
    // north mark on the rim, then the player, who always faces up
    c.save(); c.translate(n / 2, n / 2); c.rotate(yaw);
    c.fillStyle = INK; c.font = `bold ${11 * this.dpr}px Georgia,serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.translate(0, -n / 2 + 10 * this.dpr); c.rotate(-yaw);
    c.beginPath(); c.arc(0, 0, 8 * this.dpr, 0, 7); c.fillStyle = PAPER; c.fill();
    c.fillStyle = INK; c.fillText('N', 0, 0.5 * this.dpr);
    c.restore();
    c.save(); c.translate(n / 2, n / 2); this.arrow(c, 7 * this.dpr); c.restore();
  }

  /** The overview as it stands (middle and zoom), without the walker. */
  private drawSheet() {
    const c = this.sheet.getContext('2d')!, w = this.sheet.width, h = this.sheet.height, u = this.dpr, k = this.fk * u;
    const hx = w / 2 / k, hy = h / 2 / k, x0 = this.fx - hx, x1 = this.fx + hx, y0 = this.fy - hy, y1 = this.fy + hy;
    const sx = (x: number) => w / 2 + (x - this.fx) * k, sy = (y: number) => h / 2 - (y - this.fy) * k;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = PAPER; c.fillRect(0, 0, w, h);
    this.paint(c, this.fx, this.fy, w / 2, h / 2, k, x0, y0, x1, y1, u);
    c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round';
    if (this.picking) { this.drawLines(c, w, h, u, sx, sy); this.sheetDirty = false; return; }
    // the métro's lines, straight from station to station, with the line's number between two of its stops
    const at = new Map(this.map.stations.map((s) => [s.name, s]));
    for (const line of this.lines) {
      const pts = line.stations.map((n) => at.get(n)).filter((s): s is MapData['stations'][number] => !!s);
      if (pts.length < 2) continue;
      c.beginPath(); pts.forEach((s, i) => (i ? c.lineTo(sx(s.x), sy(s.y)) : c.moveTo(sx(s.x), sy(s.y))));
      c.lineWidth = 3.2 * u; c.lineCap = 'round'; c.strokeStyle = `${ACCENT}73`; c.stroke();
      for (let i = 1; i < pts.length; i++) {             // its number on each stretch long enough to carry it
        const ax = sx(pts[i - 1].x), ay = sy(pts[i - 1].y), bx = sx(pts[i].x), by = sy(pts[i].y);
        if (Math.hypot(bx - ax, by - ay) < 90 * u) continue;
        const mx = (ax + bx) / 2, my = (ay + by) / 2;
        lineDisc(c, line.ref, mx, my, 7.5 * u, INK, PAPER);
      }
    }
    // Labels that would run into one already set are left out; quarters and stations first, then the longest streets.
    const taken: [number, number][] = [], gap = 13 * u;
    const claim = (cx: number, cy: number, ang: number, width: number): boolean => {
      const pts: [number, number][] = [], n = Math.max(2, Math.ceil(width / (gap * 0.5)));
      for (let i = 0; i <= n; i++) {
        const t = (i / n - 0.5) * width;
        pts.push([cx + Math.cos(ang) * t, cy + Math.sin(ang) * t]);
      }
      for (const [px, py] of pts) for (const [qx, qy] of taken) if ((px - qx) ** 2 + (py - qy) ** 2 < gap * gap) return false;
      taken.push(...pts);
      return true;
    };
    for (const q of this.quarters) {     // the quarters: a thin outline, and the name while the map is far out
      c.beginPath(); q.ring.forEach(([x, y], i) => (i ? c.lineTo(sx(x), sy(y)) : c.moveTo(sx(x), sy(y)))); c.closePath();
      c.setLineDash([2 * u, 4 * u]); c.lineWidth = 1.4 * u; c.strokeStyle = `${INK}aa`; c.stroke(); c.setLineDash([]);
      if (this.fk > 0.45) continue;
      let mx = 0, my = 0; for (const [x, y] of q.ring) { mx += x; my += y; }
      const tx = sx(mx / q.ring.length), ty = sy(my / q.ring.length);
      c.font = `italic bold ${15 * u}px Georgia,serif`;
      claim(tx, ty, 0, c.measureText(q.name).width);
      c.lineWidth = 4 * u; c.strokeStyle = `${PAPER}ee`; c.strokeText(q.name, tx, ty);
      c.fillStyle = INK; c.fillText(q.name, tx, ty);
    }
    if (this.fk > 0.2) for (const m of this.markets) {     // the markets by name; their days and hours once the map is close
      const [mx, my] = m.at;
      if (mx < x0 || mx > x1 || my < y0 || my > y1) continue;
      c.font = `italic bold ${11.5 * u}px Georgia,serif`;
      const tx = sx(mx), ty = sy(my);
      if (!claim(tx, ty, 0, c.measureText(m.name).width)) continue;
      c.lineWidth = 3.5 * u; c.strokeStyle = `${PAPER}ee`; c.strokeText(m.name, tx, ty);
      c.fillStyle = ACCENT; c.fillText(m.name, tx, ty);
      if (this.fk < 0.55 || !m.when) continue;
      c.font = `italic ${10 * u}px Georgia,serif`;
      claim(tx, ty + 13 * u, 0, c.measureText(m.when).width);
      c.strokeText(m.when, tx, ty + 13 * u); c.fillText(m.when, tx, ty + 13 * u);
    }
    if (this.fk > 0.12) {
      c.font = `bold ${11 * u}px Georgia,serif`;
      for (const s of this.map.stations) {
        if (s.x < x0 || s.x > x1 || s.y < y0 || s.y > y1) continue;
        const tx = sx(s.x), ty = sy(s.y) - 12 * u, width = c.measureText(s.name).width;
        if (!claim(tx, ty, 0, width) && this.fk < 0.6) continue;
        c.lineWidth = 3 * u; c.strokeStyle = `${PAPER}ee`; c.strokeText(s.name, tx, ty);
        c.fillStyle = ACCENT; c.fillText(s.name, tx, ty);
      }
    }
    c.font = `italic ${10.5 * u}px Georgia,serif`;
    for (const b of this.names) {
      if (b.mx < x0 || b.mx > x1 || b.my < y0 || b.my > y1) continue;
      const text = b.name.replace(/^Rue /, 'rue ').replace(/^Boulevard /, 'bd ').replace(/^Avenue /, 'av. ').replace(/^Passage /, 'pass. ').replace(/^Impasse /, 'imp. ');
      const width = c.measureText(text).width, cx = sx(b.mx), cy = sy(b.my);
      if (width > b.len * k * 1.6) continue; // too long for its street at this size
      if (!claim(cx, cy, b.ang, width)) continue;
      c.save(); c.translate(cx, cy); c.rotate(b.ang);
      c.lineWidth = 3 * u; c.strokeStyle = `${PAPER}dd`; c.strokeText(text, 0, 0);
      c.fillStyle = INK; c.fillText(text, 0, 0);
      c.restore();
    }
    c.fillStyle = INK; c.font = `${11 * u}px Georgia,serif`; c.textAlign = 'right';
    c.fillText('N ↑', w - 12 * u, 16 * u);
    this.sheetDirty = false;
  }

  /** The overview as a métro map: the streets pale, the lines one can board across them, each in its ink with its
   *  number at both ends, their stops named and ready to tap. A name that finds no room clear of the others is
   *  left out (its stop is drawn smaller, and still taken by a tap): closer in, it has the room. */
  private drawLines(c: CanvasRenderingContext2D, w: number, h: number, u: number, sx: (x: number) => number, sy: (y: number) => number) {
    const { refs, from } = this.picking!, all = this.pickStops();
    c.fillStyle = `${PAPER}94`; c.fillRect(0, 0, w, h);
    c.lineJoin = 'round'; c.lineCap = 'round';
    const runs = refs.map((ref) => this.stops(ref).map((s) => [sx(s.x), sy(s.y)] as [number, number]));
    for (const pass of [0, 1]) runs.forEach((at, i) => {        // every casing first, then every line: a crossing shows no ink between two lines
      if (at.length < 2) return;
      c.beginPath(); at.forEach(([x, y], k) => (k ? c.lineTo(x, y) : c.moveTo(x, y)));
      if (pass) { c.lineWidth = 5.5 * u; c.strokeStyle = LINE_INKS[i % LINE_INKS.length]; } else { c.lineWidth = 9.5 * u; c.strokeStyle = INK; }
      c.stroke();
    });
    const r = this.full.getBoundingClientRect(), b = this.pickStrip;
    const strip = b ? [(b.left - r.left - 6) * u, (b.top - r.top - 6) * u, (b.right - r.left + 6) * u, (b.bottom - r.top + 6) * u] : null;      // on the sheet
    const at = all.map((s) => [sx(s.x), sy(s.y)]);
    const off = (px: number, py: number) => {              // how far a point lies from the lines
      let best = Infinity;
      for (const run of runs) for (let i = 1; i < run.length; i++) {
        const [ax, ay] = run[i - 1], ex = run[i][0] - ax, ey = run[i][1] - ay, l2 = ex * ex + ey * ey;
        const t = l2 > 0 ? Math.min(1, Math.max(0, ((px - ax) * ex + (py - ay) * ey) / l2)) : 0;
        best = Math.min(best, Math.hypot(px - ax - ex * t, py - ay - ey * t));
      }
      return best;
    };
    const set: [number, number, number, number][] = [];   // what is set so far (the lines' numbers, then the names), as boxes
    // the number of each line, on a disc of its ink, past its last stop at either end (not where the rider stands)
    const discs: [string, number, number, string][] = [];
    runs.forEach((run, i) => {
      const stops = this.stops(refs[i]);
      for (const [end, next] of [[0, 1], [run.length - 1, run.length - 2]]) {
        if (run.length < 2 || stops[end].name === from) continue;
        const [x, y] = run[end], dx = x - run[next][0], dy = y - run[next][1], l = Math.hypot(dx, dy) || 1;
        const cx = Math.min(w - 14 * u, Math.max(14 * u, x + (dx / l) * 21 * u)), cy = Math.min(h - 14 * u, Math.max(14 * u, y + (dy / l) * 21 * u));
        discs.push([refs[i], cx, cy, LINE_INKS[i % LINE_INKS.length]]);
        set.push([cx - 11 * u, cy - 11 * u, cx + 11 * u, cy + 11 * u]);
      }
    });
    // Each name goes where it is clearest of the lines and of what is already set: to the right of its stop,
    // above it, below it, to the left or at one of the four corners, whichever of those stays on the free part
    // of the sheet and lies furthest from the lines. The rider's own station first, then the ends of the lines.
    const ends = new Set(refs.flatMap((ref) => { const q = this.stops(ref); return q.length ? [q[0].name, q[q.length - 1].name] : []; }));
    const order = all.map((_, i) => i).sort((p, q) => Number(all[q].name === from) - Number(all[p].name === from) || Number(ends.has(all[q].name)) - Number(ends.has(all[p].name)));
    const named = new Set<number>();
    c.font = `bold ${13 * u}px Georgia,serif`; c.textAlign = 'left';
    for (const i of order) {
      const s = all[i], [x, y] = at[i], here = s.name === from, width = c.measureText(s.name).width, half = 8 * u;
      const mid = Math.min(w - width - 8 * u, Math.max(8 * u, x - width / 2));
      let best: [number, number] | null = null, score = -Infinity;
      const places = [[x + 15 * u, y], [mid, y - 21 * u], [mid, y + 22 * u], [x - 15 * u - width, y],
        [x + 11 * u, y - 17 * u], [x + 11 * u, y + 18 * u], [x - 11 * u - width, y - 17 * u], [x - 11 * u - width, y + 18 * u]];
      const n = Math.max(4, Math.ceil(width / (3 * u)));
      for (const [tx, ty] of places) {
        let clear = tx < 6 * u || tx + width > w - 6 * u || ty < 12 * u || ty + half > h - 4 * u
          || (strip && tx < strip[2] && tx + width > strip[0] && ty - half < strip[3] && ty + half > strip[1]) ? -1e6 : Infinity;      // off the sheet or under the strip: only if nothing else will do
        for (let k = 0; k <= n; k++) clear = Math.min(clear, off(tx + (width * k) / n, ty));
        clear = Math.min(clear, 26 * u);                   // far enough is far enough: then the earlier place wins
        for (const [x0, y0, x1, y1] of set) if (tx < x1 + 4 * u && tx + width > x0 - 4 * u && ty - half < y1 && ty + half > y0) clear -= 1e3;
        for (const [qx, qy] of at) if (qx > tx - 9 * u && qx < tx + width + 9 * u && Math.abs(qy - ty) < half + 9 * u) clear -= 1e3;   // on another stop's mark
        if (clear > score + 2 * u) { score = clear; best = [tx, ty]; }      // the earlier place wins unless a later one is clearly better
      }
      if (score < -500 && !here && all.length > 3) continue;      // no room for it at this scale
      const [tx, ty] = best!;
      named.add(i);
      set.push([tx, ty - half, tx + width, ty + half]);
      c.lineWidth = 4.5 * u; c.strokeStyle = PAPER; c.strokeText(s.name, tx, ty);
      c.fillStyle = here ? ACCENT : INK; c.fillText(s.name, tx, ty);
    }
    at.forEach(([x, y], i) => {                            // the stops themselves, over lines and names
      const here = all[i].name === from;
      c.beginPath(); c.arc(x, y, (here ? 9.5 : named.has(i) ? 8 : 6) * u, 0, 7); c.fillStyle = here ? ACCENT : PAPER; c.fill();
      c.lineWidth = 2.6 * u; c.strokeStyle = INK; c.stroke();
      if (here) { c.beginPath(); c.arc(x, y, 3.4 * u, 0, 7); c.fillStyle = PAPER; c.fill(); }
    });
    for (const [ref, cx, cy, ink] of discs) {
      c.beginPath(); c.arc(cx, cy, 11.4 * u, 0, 7); c.fillStyle = PAPER; c.fill();
      lineDisc(c, ref, cx, cy, 10 * u, ink, PAPER);
    }
    c.fillStyle = INK; c.textAlign = 'right'; c.font = `${11 * u}px Georgia,serif`; c.fillText('N ↑', w - 12 * u, 16 * u);
  }

  private drawFull(x: number, y: number, yaw: number) {
    if (this.sheetDirty) this.drawSheet();
    const c = this.full.getContext('2d')!, w = this.full.width, h = this.full.height, k = this.fk * this.dpr;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.drawImage(this.sheet, 0, 0);
    c.save(); c.translate(w / 2 + (x - this.fx) * k, h / 2 - (y - this.fy) * k); c.rotate(-yaw); this.arrow(c, 9 * this.dpr); c.restore();
  }
}
