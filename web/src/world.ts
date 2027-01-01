// Cell index, ground heightfield and distance-based streaming of GLB cells.
import * as pc from 'playcanvas';

export interface CellEntry {
  name: string; file: string; bytes: number; triangles: number;
  bounds: [number, number, number, number]; // local minx, miny, maxx, maxy (x east, y north)
  rows?: number;                            // a place is numbered inside its cell: what is added to find its row in hours.json
}
interface Index {
  title?: string;
  cells: CellEntry[];
  start: { x: number; y: number; yaw?: number };
  ground: { file: string; x0: number; y0: number; res: number; nx: number; ny: number; low?: string; low_grid?: { x0: number; y0: number; res: number; nx: number; ny: number } };
  /** Walked surfaces that are not the ground (a bridge): inside `ring` the height is `profile` read at the
   *  distance along `u` from `o`. Heights like the ground's, metres above the origin's ground. */
  decks?: Deck[];
}
interface Deck { ring: [number, number][]; o: [number, number]; u: [number, number]; profile: [number, number][]; box?: [number, number, number, number] }

export const LOAD_RADIUS = 300;
export const UNLOAD_RADIUS = 450;
const DECK_TOL = 0.04;   // m past a deck's outline that is still the deck (decksAt)
const MAX_CONCURRENT = 3;

type State = { entry: CellEntry; status: 'idle' | 'loading' | 'ready'; asset?: pc.Asset; entity?: pc.Entity; instances?: pc.MeshInstance[];
  art?: pc.Asset; artEntity?: pc.Entity };

/** The strength graffiti is shown at when the address says nothing: each work at 0.6 of its own opacity
 *  (config/graffiti.yaml). Chosen by the person on a phone, 1 January 2027: paint soaked into the wall. */
export const GRAFFITI_DEFAULT = 0.6;

/** How strongly the layer of what is painted on the walls shows (?graffiti=, GRAFFITI_DEFAULT when absent, 1: each
 *  work at its own opacity, 0: the layer is not loaded). */
export function graffitiOpacity(): number {
  const g = new URLSearchParams(location.search).get('graffiti');
  return g === null || isNaN(parseFloat(g)) ? GRAFFITI_DEFAULT : Math.max(0, Math.min(1.5, parseFloat(g)));
}

export class World {
  index!: Index;
  loadedTriangles = 0;
  private cells: State[] = [];
  private ground!: Int16Array;
  private low: Int16Array | null = null;             // a river's lower quays: their level, at the corners of the squares they are drawn on
  private quays: { box: [number, number, number, number]; rings: [number, number][][] }[] = [];
  private loading = 0;
  /** The layer of what is painted on the walls (graffiti_rule.py: art/<cell>.glb), by cell name: loaded and dropped
   *  with its cell, drawn by the cells' material with its own opacity (uGraffiti on its mesh instances). */
  private art: Record<string, { file: string; triangles: number }> = {};
  private artOpacity = graffitiOpacity();
  artTriangles = 0;

  constructor(private app: pc.AppBase, private base: string, private material: pc.Material, private ver = '') {}

  async init() {
    this.index = await (await fetch(`${this.base}cells/index.json${this.ver}`)).json();
    const g = await (await fetch(`${this.base}cells/${this.index.ground.file}${this.ver}`)).arrayBuffer();
    this.ground = new Int16Array(g);
    if (this.index.ground.low && this.index.ground.low_grid) this.low = new Int16Array(await (await fetch(`${this.base}cells/${this.index.ground.low}${this.ver}`)).arrayBuffer());
    for (const d of this.index.decks ?? []) {
      const xs = d.ring.map((p) => p[0]), ys = d.ring.map((p) => p[1]);
      d.box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    }
    this.cells = this.index.cells.map((entry) => ({ entry, status: 'idle' as const }));
    if (this.artOpacity > 0) {
      try {
        const r = await fetch(`${this.base}art/index.json${this.ver}`);
        if (r.ok) this.art = (await r.json()).cells ?? {};
      } catch { this.art = {}; }
    }
  }

  /** A cell's layer, once the cell is in: it goes with the cell (unload), and is left alone if the cell went first. */
  private loadArt(c: State) {
    const a = this.art[c.entry.name];
    if (!a) return;
    const asset = new pc.Asset(`${c.entry.name}.art`, 'container', { url: `${this.base}art/${a.file}${this.ver}` });
    c.art = asset;
    asset.once('load', () => {
      if (c.art !== asset || c.status !== 'ready') { this.app.assets.remove(asset); asset.unload(); return; }
      const entity = (asset.resource as pc.ContainerResource).instantiateRenderEntity({ castShadows: false, receiveShadows: false });
      for (const r of entity.findComponents('render') as pc.RenderComponent[]) {
        for (const mi of r.meshInstances) { mi.material = this.material; mi.setParameter('uRow0', 0); mi.setParameter('uGraffiti', this.artOpacity); }
      }
      this.app.root.addChild(entity);
      c.artEntity = entity;
      this.artTriangles += a.triangles;
    });
    asset.once('error', (err: unknown) => console.error('layer failed to load', c.entry.name, err));
    this.app.assets.add(asset);
    this.app.assets.load(asset);
  }

  private static inRing(ring: [number, number][], x: number, y: number): boolean {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  /** Within `tol` of a ring's edge. */
  private static nearRing(ring: [number, number][], x: number, y: number, tol: number): boolean {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [ax, ay] = ring[j], [bx, by] = ring[i], ex = bx - ax, ey = by - ay, l2 = ex * ex + ey * ey;
      const t = l2 > 0 ? Math.min(1, Math.max(0, ((x - ax) * ex + (y - ay) * ey) / l2)) : 0;
      if (Math.hypot(x - ax - ex * t, y - ay - ey * t) < tol) return true;
    }
    return false;
  }

  /** Heights of the decks under (x, y): a bridge's, a stairway's; none where no deck is. A deck is taken a few
   *  centimetres past its outline: two pieces of one bridge meet edge to edge, each outline rounded to the centimetre
   *  by itself, and in the crack between them the walker stood on nothing and dropped to the quay or the river. */
  private decksAt(x: number, y: number, first = false): number[] {
    const out: number[] = [];
    for (const d of this.index.decks ?? []) {
      const b = d.box!;
      if (x < b[0] - DECK_TOL || x > b[2] + DECK_TOL || y < b[1] - DECK_TOL || y > b[3] + DECK_TOL) continue;
      if (!World.inRing(d.ring, x, y) && !World.nearRing(d.ring, x, y, DECK_TOL)) continue;
      const s = (x - d.o[0]) * d.u[0] + (y - d.o[1]) * d.u[1], p = d.profile;
      let h = p[p.length - 1][1];
      if (s <= p[0][0]) h = p[0][1];
      else for (let k = 1; k < p.length; k++) {
        if (s <= p[k][0]) { h = p[k - 1][1] + ((p[k][1] - p[k - 1][1]) * (s - p[k - 1][0])) / Math.max(p[k][0] - p[k - 1][0], 1e-6); break; }
      }
      out.push(h);
      if (first) break;
    }
    return out;
  }

  private sample(g: Int16Array, x: number, y: number): number {
    const { x0, y0, res, nx, ny } = this.index.ground;
    const fx = Math.min(Math.max((x - x0) / res, 0), nx - 1.001), fy = Math.min(Math.max((y - y0) / res, 0), ny - 1.001);
    const ix = Math.floor(fx), iy = Math.floor(fy), tx = fx - ix, ty = fy - iy;
    const a = g[iy * nx + ix], b = g[iy * nx + ix + 1], c = g[(iy + 1) * nx + ix], d = g[(iy + 1) * nx + ix + 1];
    return ((a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty) / 100;
  }

  /** The lower quays' level at (x, y): read on the two flat triangles of the square it is drawn on (the export's
   *  `_facets`), so that one stands on the drawn quay to the centimetre, however rough its sheet is beside a wall. */
  private facet(g: Int16Array, x: number, y: number): number {
    const { x0, y0, res, nx, ny } = this.index.ground.low_grid!;
    const u = Math.min(Math.max((x - x0) / res, 0), nx - 1.001), v = Math.min(Math.max((y - y0) / res, 0), ny - 1.001);
    const i = Math.floor(u), j = Math.floor(v), fx = u - i, fy = v - j;
    const z00 = g[j * nx + i], z10 = g[j * nx + i + 1], z01 = g[(j + 1) * nx + i], z11 = g[(j + 1) * nx + i + 1];
    return (fx + fy <= 1 ? z00 + fx * (z10 - z00) + fy * (z01 - z00) : z11 + (1 - fx) * (z01 - z11) + (1 - fy) * (z10 - z11)) / 100;
  }

  /** Height of the street's level (metres above the origin's ground) at local x, y: a bridge's deck where there is
   *  one, else the ground, bilinear. What drives and walks by itself goes by this: it stays up on the streets. */
  groundAt(x: number, y: number): number {
    const deck = this.decksAt(x, y, true);
    return deck.length ? deck[0] : this.sample(this.ground, x, y);
  }

  /** The level of what keeps to a way of its own (a walker, a car, a gate's leaf): on a way of a river's lower quays
   *  (`low`) the quay, whatever passes overhead, and the street's level only where the way leaves the quay (a ramp);
   *  elsewhere as groundAt. Left to groundAt, all of them walked a storey up in the air over the quays. */
  levelAt(x: number, y: number, low = false): number {
    if (!low) return this.groundAt(x, y);
    return this.lowAt(x, y) ?? this.sample(this.ground, x, y);
  }

  /** The drawn ground at (x, y), as the export draws it: the lower quay inside its outline, else the street's level. For
   *  what stands on the ground and is placed in the viewer (a gate's leaves). */
  drawnAt(x: number, y: number): number {
    return this.lowAt(x, y) ?? this.groundAt(x, y);
  }

  /** Where the ground has a second level under the streets': a river's lower quays (collision.json, `low`). */
  setLow(polys: [number, number][][][]) {
    this.quays = polys.map((rings) => {
      const xs = rings[0].map((p) => p[0]), ys = rings[0].map((p) => p[1]);
      return { box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] as [number, number, number, number], rings };
    });
  }

  /** The level of the lower quay at (x, y), or null where there is none. */
  lowAt(x: number, y: number): number | null {
    if (!this.low) return null;
    for (const q of this.quays) {
      if (x < q.box[0] || x > q.box[2] || y < q.box[1] || y > q.box[3]) continue;
      if (World.inRing(q.rings[0], x, y) && !q.rings.slice(1).some((h) => World.inRing(h, x, y))) return this.facet(this.low, x, y);
    }
    return null;
  }

  /** Height of what the walker stands on, who stood at the height `from` a moment ago (null: has just been set down
   *  there). On a lower quay it is the quay, and a deck only when it is at hand: a bridge that passes a storey
   *  overhead is not stood on, a stairway's treads are. Elsewhere as groundAt. */
  standAt(x: number, y: number, from: number | null): number {
    const low = this.lowAt(x, y), decks = this.decksAt(x, y);
    const base = low ?? this.sample(this.ground, x, y);
    if (!decks.length) return base;
    if (from === null) return low === null ? decks[0] : Math.max(...decks);
    const near = decks.reduce((a, b) => (Math.abs(b - from) < Math.abs(a - from) ? b : a));
    return low !== null && near > from + 2.2 ? low : near;
  }

  get counts() {
    let ready = 0, loading = 0;
    for (const c of this.cells) { if (c.status === 'ready') ready++; else if (c.status === 'loading') loading++; }
    return { ready, loading, total: this.cells.length };
  }

  /** Triangles in cells that were drawn in the frame just rendered. */
  visibleTriangles(): number {
    let n = 0;
    for (const c of this.cells) if (c.status === 'ready' && c.instances!.some((m) => m.visibleThisFrame)) n += c.entry.triangles;
    return n;
  }

  /** True when every cell within the load radius of (x, y) is on screen-ready. */
  settled(x: number, y: number): boolean {
    return this.cells.every((c) => this.distance(c.entry, x, y) >= LOAD_RADIUS || c.status === 'ready');
  }

  private distance(e: CellEntry, x: number, y: number): number {
    const dx = Math.max(e.bounds[0] - x, 0, x - e.bounds[2]), dy = Math.max(e.bounds[1] - y, 0, y - e.bounds[3]);
    return Math.hypot(dx, dy);
  }

  /** Load cells within LOAD_RADIUS of the camera (nearest first), unload those beyond UNLOAD_RADIUS. */
  update(x: number, y: number) {
    const wanted: [number, State][] = [];
    for (const c of this.cells) {
      const d = this.distance(c.entry, x, y);
      if (c.status === 'idle' && d < LOAD_RADIUS) wanted.push([d, c]);
      else if (c.status === 'ready' && d > UNLOAD_RADIUS) this.unload(c);
    }
    wanted.sort((a, b) => a[0] - b[0]);
    for (const [, c] of wanted) {
      if (this.loading >= MAX_CONCURRENT) break;
      this.load(c);
    }
  }

  private load(c: State) {
    c.status = 'loading';
    this.loading++;
    const asset = new pc.Asset(c.entry.name, 'container', { url: `${this.base}cells/${c.entry.file}${this.ver}` });
    asset.once('load', () => {
      this.loading--;
      const entity = (asset.resource as pc.ContainerResource).instantiateRenderEntity({ castShadows: false, receiveShadows: false });
      c.instances = [];
      for (const r of entity.findComponents('render') as pc.RenderComponent[]) {
        for (const mi of r.meshInstances) { mi.material = this.material; mi.setParameter('uRow0', c.entry.rows ?? 0); c.instances.push(mi); }
      }
      this.app.root.addChild(entity);
      c.asset = asset; c.entity = entity; c.status = 'ready';
      this.loadedTriangles += c.entry.triangles;
      this.loadArt(c);
    });
    asset.once('error', (err: unknown) => {
      this.loading--;
      c.status = 'idle';
      console.error('cell failed to load', c.entry.name, err);
    });
    this.app.assets.add(asset);
    this.app.assets.load(asset);
  }

  private unload(c: State) {
    c.entity?.destroy();
    if (c.asset) { this.app.assets.remove(c.asset); c.asset.unload(); }
    c.entity = undefined; c.asset = undefined; c.status = 'idle';
    this.loadedTriangles -= c.entry.triangles;
    if (c.artEntity) { c.artEntity.destroy(); this.artTriangles -= this.art[c.entry.name]?.triangles ?? 0; }
    if (c.art) { this.app.assets.remove(c.art); c.art.unload(); }
    c.artEntity = undefined; c.art = undefined;
  }
}
