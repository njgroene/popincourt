// Mini map: a small heading-up disc in the corner; tap it (or press M) for a north-up overview of the
// whole test area with street names. Drawn in the same paper, wash and ink as the scene.
// The map itself is painted once into an offscreen canvas; each frame only transforms that image.

type Ring = [number, number][];
export interface MapData {
  roadway: Ring[][];
  streets: { name: string; pts: Ring }[];
  stations: { name: string; x: number; y: number }[];
}
interface Shapes { bounds: Ring[][]; buildings: { rings: Ring[] }[]; trees?: [number, number, number, number][]; solids?: Ring[]; metro?: [number, number, string][] }

const SCALE = 1.5;          // pixels per metre in the prerendered map
const RADIUS_M = 85;        // metres from the player to the rim of the disc
const HOLD_MS = 400;        // how long a press must last before the magnifier comes up
const REACH_PX = 2;          // pixels per metre of the reachability mask
const LOUPE = 150;          // CSS pixels across the magnifier
const LOUPE_M = 16;         // metres from its centre to its rim
const SIZE = 132;           // CSS pixels across the disc
const LEAF = 'rgba(132,168,112,0.55)';
const PAPER = '#f4efe4', INK = '#3c455d', WASH = '#e6d9bd', ROAD = '#cfd4da', ACCENT = '#b5482f';

export class MiniMap {
  private base = document.createElement('canvas');
  private disc = document.createElement('canvas');
  private full = document.createElement('canvas');
  private loupe = document.createElement('canvas');
  private reach: { w: number; h: number; ok: Uint8Array } | null = null;
  private boxes: [number, number, number, number][] = [];
  private label = document.createElement('div');
  private minX = Infinity; private minY = Infinity; private maxX = -Infinity; private maxY = -Infinity;
  private expanded = false;
  private tick = 0;
  private x = 0; private y = 0; private yaw = 0;
  private dpr = Math.min(window.devicePixelRatio || 1, 3);
  private segs: { name: string; ax: number; ay: number; bx: number; by: number }[] = [];

  constructor(private map: MapData, private shapes: Shapes) {
    for (const poly of shapes.bounds) for (const [x, y] of poly[0]) {
      this.minX = Math.min(this.minX, x); this.maxX = Math.max(this.maxX, x);
      this.minY = Math.min(this.minY, y); this.maxY = Math.max(this.maxY, y);
    }
    const pad = 110; // the build margin beyond the test area
    this.minX -= pad; this.minY -= pad; this.maxX += pad; this.maxY += pad;
    this.paintBase(shapes);
    for (const s of map.streets) for (let i = 0; i + 1 < s.pts.length; i++) {
      this.segs.push({ name: s.name, ax: s.pts[i][0], ay: s.pts[i][1], bx: s.pts[i + 1][0], by: s.pts[i + 1][1] });
    }

    const d = this.disc;
    d.width = d.height = SIZE * this.dpr;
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
    document.body.append(d, this.label, this.full, this.loupe);
    // A tap opens or closes the overview. Holding a spot for HOLD_MS brings up a magnifier over it;
    // drag to place the cross exactly, let go to move the player there.
    let timer = 0, aiming = false, sx = 0, sy = 0;
    const cancel = () => { clearTimeout(timer); timer = 0; aiming = false; this.loupe.style.display = 'none'; };
    const aim = (el: HTMLElement, cx: number, cy: number) => this.drawLoupe(this.locate(el, cx, cy), el === d ? this.yaw : 0, cx, cy);
    const down = (e: PointerEvent) => {
      e.preventDefault(); e.stopPropagation();
      cancel(); sx = e.clientX; sy = e.clientY;
      const el = e.currentTarget as HTMLElement;
      el.setPointerCapture(e.pointerId); // keep following the finger when it slides off the map
      timer = window.setTimeout(() => { timer = 0; aiming = true; aim(el, sx, sy); }, HOLD_MS);
    };
    const move = (e: PointerEvent) => {
      if (aiming) { e.preventDefault(); aim(e.currentTarget as HTMLElement, e.clientX, e.clientY); }
      else if (timer && Math.hypot(e.clientX - sx, e.clientY - sy) > 12) cancel();
    };
    const up = (e: PointerEvent) => {
      e.preventDefault(); e.stopPropagation();
      if (aiming) {
        const at = this.locate(e.currentTarget as HTMLElement, e.clientX, e.clientY), spot = this.free(at[0], at[1]);
        if (spot) { this.onTeleport(spot[0], spot[1]); this.tick = 0; }
      } else if (timer) this.toggle();
      cancel();
    };
    for (const el of [d, this.full]) {
      el.addEventListener('pointerdown', down);
      el.addEventListener('pointermove', move);
      el.addEventListener('pointerup', up);
      el.addEventListener('pointercancel', cancel);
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

  /** The place on the ground under a point of the disc or of the overview (client coordinates). */
  private locate(el: HTMLElement, cx: number, cy: number): [number, number] {
    const r = el.getBoundingClientRect();
    const u = cx - r.left, v = cy - r.top;
    if (el === this.full) {
      return [this.minX + (u / r.width) * (this.maxX - this.minX), this.maxY - (v / r.height) * (this.maxY - this.minY)];
    }
    const m = (2 * RADIUS_M) / r.width, a = u * m - RADIUS_M, b = v * m - RADIUS_M;
    const c = Math.cos(this.yaw), sn = Math.sin(this.yaw);
    return [this.x + a * c + b * sn, this.y - (-a * sn + b * c)];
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

  /** Which ground can be walked to from the start: the outlines painted at REACH_PX pixels per metre, then
   *  filled outwards from the origin. Closed yards between buildings are open ground but not reachable,
   *  and a jump into one would leave the player shut in. Built once, on first use. */
  private reachable(): { w: number; h: number; ok: Uint8Array } {
    if (this.reach) return this.reach;
    const w = Math.ceil((this.maxX - this.minX) * REACH_PX), h = Math.ceil((this.maxY - this.minY) * REACH_PX);
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const c = cv.getContext('2d', { willReadFrequently: true })!;
    c.setTransform(REACH_PX / SCALE, 0, 0, REACH_PX / SCALE, 0, 0); // trace() works in base-map pixels
    c.fillStyle = '#000'; c.fillRect(0, 0, w * SCALE, h * SCALE);
    c.fillStyle = '#fff';
    for (const poly of this.shapes.bounds) { c.beginPath(); this.trace(c, poly); c.fill('evenodd'); }
    c.fillStyle = '#000'; c.strokeStyle = '#000'; c.lineWidth = 0.6 * SCALE; // the stroke stands in for the player's width
    for (const b of this.shapes.buildings) { c.beginPath(); this.trace(c, [b.rings[0]]); c.fill(); c.stroke(); }
    for (const r of this.shapes.solids ?? []) { c.beginPath(); this.trace(c, [r]); c.fill(); c.stroke(); } // railings can close a space off
    const px = c.getImageData(0, 0, w, h).data, ok = new Uint8Array(w * h);
    const open = (i: number) => px[i * 4] > 200;
    let seed = Math.round(-this.minX * REACH_PX) + Math.round(this.maxY * REACH_PX) * w;
    for (let r = 1; !open(seed) && r < 60; r++) { // the origin is a station node; step off anything it stands on
      for (const [dx, dy] of [[r, 0], [-r, 0], [0, r], [0, -r]]) if (open(seed + dx + dy * w)) { seed += dx + dy * w; break; }
    }
    const stack = [seed]; ok[seed] = 1;
    while (stack.length) {
      const i = stack.pop()!, x = i % w;
      for (const j of [x > 0 ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) {
        if (j >= 0 && j < ok.length && !ok[j] && open(j)) { ok[j] = 1; stack.push(j); }
      }
    }
    return (this.reach = { w, h, ok });
  }

  private walkable(x: number, y: number): boolean {
    const { w, h, ok } = this.reachable();
    const i = Math.floor((x - this.minX) * REACH_PX), j = Math.floor((this.maxY - y) * REACH_PX);
    return i >= 0 && j >= 0 && i < w && j < h && ok[i + j * w] === 1;
  }

  /** The walkable place nearest to (x, y), searched outwards to 40 m; null if there is none. */
  private free(x: number, y: number): [number, number] | null {
    if (this.walkable(x, y)) return [x, y];
    for (let r = 1; r <= 40; r++) {
      const n = Math.ceil(r * 6);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2, qx = x + Math.cos(a) * r, qy = y + Math.sin(a) * r;
        if (this.walkable(qx, qy)) return [qx, qy];
      }
    }
    return null;
  }

  hide() { this.disc.style.display = this.label.style.display = this.full.style.display = this.loupe.style.display = 'none'; this.expanded = false; this.tick = -1e9; }

  toggle() {
    this.expanded = !this.expanded;
    this.full.style.display = this.expanded ? 'block' : 'none';
    this.tick = 0;
  }

  private px(x: number) { return (x - this.minX) * SCALE; }
  private py(y: number) { return (this.maxY - y) * SCALE; }

  private trace(c: CanvasRenderingContext2D, rings: Ring[]) {
    for (const r of rings) {
      r.forEach(([x, y], i) => (i ? c.lineTo(this.px(x), this.py(y)) : c.moveTo(this.px(x), this.py(y))));
      c.closePath();
    }
  }

  private paintBase(shapes: Shapes) {
    const b = this.base;
    b.width = Math.ceil((this.maxX - this.minX) * SCALE); b.height = Math.ceil((this.maxY - this.minY) * SCALE);
    const c = b.getContext('2d')!;
    c.fillStyle = PAPER; c.fillRect(0, 0, b.width, b.height);
    c.fillStyle = ROAD;
    for (const poly of this.map.roadway) { c.beginPath(); this.trace(c, poly); c.fill('evenodd'); }
    c.fillStyle = WASH; c.strokeStyle = INK; c.lineWidth = 0.9; c.lineJoin = 'round';
    for (const bd of shapes.buildings) { c.beginPath(); this.trace(c, bd.rings); c.fill('evenodd'); c.stroke(); }
    c.fillStyle = LEAF;
    for (const [x, y, , r] of shapes.trees ?? []) { c.beginPath(); c.arc(this.px(x), this.py(y), Math.max(r * 0.8, 1.5) * SCALE, 0, 7); c.fill(); }
    // the edge of the walkable area, as a dashed ink line
    c.setLineDash([7, 6]); c.lineWidth = 1.6; c.strokeStyle = ACCENT;
    for (const poly of shapes.bounds) { c.beginPath(); this.trace(c, poly); c.stroke(); }
    c.setLineDash([]);
    for (const [x, y] of shapes.metro ?? []) { // entrances: small accent squares
      c.fillStyle = ACCENT; c.fillRect(this.px(x) - 2.2, this.py(y) - 2.2, 4.4, 4.4);
      c.strokeStyle = PAPER; c.lineWidth = 0.8; c.strokeRect(this.px(x) - 2.2, this.py(y) - 2.2, 4.4, 4.4);
    }
    for (const s of this.map.stations) {
      c.beginPath(); c.arc(this.px(s.x), this.py(s.y), 5, 0, 7); c.fillStyle = PAPER; c.fill();
      c.lineWidth = 2; c.strokeStyle = ACCENT; c.stroke();
      c.fillStyle = ACCENT; c.font = 'bold 8px Georgia,serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
      c.fillText('M', this.px(s.x), this.py(s.y) + 0.5);
    }
  }

  private sizeFull() {
    const aspect = this.base.width / this.base.height;
    const h = Math.min(window.innerHeight * 0.9, (window.innerWidth * 0.92) / aspect), w = h * aspect;
    this.full.style.width = `${w}px`; this.full.style.height = `${h}px`;
    this.full.width = Math.round(w * this.dpr); this.full.height = Math.round(h * this.dpr);
    this.tick = 0;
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
    const c = this.disc.getContext('2d')!, n = this.disc.width, k = n / (2 * RADIUS_M * SCALE);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = PAPER; c.fillRect(0, 0, n, n);
    c.save();
    c.beginPath(); c.arc(n / 2, n / 2, n / 2, 0, 7); c.clip();
    c.translate(n / 2, n / 2); c.rotate(yaw); c.scale(k, k);
    c.drawImage(this.base, -this.px(x), -this.py(y));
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

  private drawFull(x: number, y: number, yaw: number) {
    const c = this.full.getContext('2d')!, w = this.full.width, h = this.full.height, k = w / this.base.width;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.drawImage(this.base, 0, 0, w, h);
    // one name per street, set along its longest stretch
    c.font = `italic ${10.5 * this.dpr}px Georgia,serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.lineJoin = 'round';
    const best = new Map<string, { len: number; mx: number; my: number; ang: number }>();
    for (const s of this.segs) {
      const len = Math.hypot(s.bx - s.ax, s.by - s.ay), cur = best.get(s.name);
      if (!cur || len > cur.len) {
        let ang = Math.atan2(-(s.by - s.ay), s.bx - s.ax);
        if (ang > Math.PI / 2) ang -= Math.PI; else if (ang < -Math.PI / 2) ang += Math.PI;
        best.set(s.name, { len, mx: (s.ax + s.bx) / 2, my: (s.ay + s.by) / 2, ang });
      }
    }
    // Labels that would run into one already set are left out; stations first, then the longest streets.
    const taken: [number, number][] = [], gap = 13 * this.dpr;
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
    c.font = `bold ${11 * this.dpr}px Georgia,serif`;
    for (const s of this.map.stations) {
      const tx = this.px(s.x) * k, ty = this.py(s.y) * k - 12 * this.dpr;
      claim(tx, ty, 0, c.measureText(s.name).width);
      c.lineWidth = 3 * this.dpr; c.strokeStyle = `${PAPER}ee`; c.strokeText(s.name, tx, ty);
      c.fillStyle = ACCENT; c.fillText(s.name, tx, ty);
    }
    c.font = `italic ${10.5 * this.dpr}px Georgia,serif`;
    for (const [name, b] of [...best].sort((p, q) => q[1].len - p[1].len)) {
      const text = name.replace(/^Rue /, 'rue ').replace(/^Boulevard /, 'bd ').replace(/^Passage /, 'pass. ').replace(/^Impasse /, 'imp. ');
      const width = c.measureText(text).width, cx = this.px(b.mx) * k, cy = this.py(b.my) * k;
      if (width > b.len * SCALE * k * 1.6) continue; // too long for its street at this size
      if (!claim(cx, cy, b.ang, width)) continue;
      c.save(); c.translate(cx, cy); c.rotate(b.ang);
      c.lineWidth = 3 * this.dpr; c.strokeStyle = `${PAPER}dd`; c.strokeText(text, 0, 0);
      c.fillStyle = INK; c.fillText(text, 0, 0);
      c.restore();
    }
    c.save(); c.translate(this.px(x) * k, this.py(y) * k); c.rotate(-yaw); this.arrow(c, 9 * this.dpr); c.restore();
    c.fillStyle = INK; c.font = `${11 * this.dpr}px Georgia,serif`; c.textAlign = 'right';
    c.fillText('N ↑', w - 12 * this.dpr, 16 * this.dpr);
  }
}
