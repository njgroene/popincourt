// 2D collision against building footprints and the test-area boundary. No physics engine:
// the player is a circle pushed out of every nearby polygon edge.

type Ring = [number, number][];
/** trees: x, y, trunk radius, crown radius; posts: x, y, radius; solids: outlines of other street furniture (metres) */
interface CollisionFile {
  bounds: Ring[][]; buildings: { id: string; rings: Ring[] }[];
  trees?: [number, number, number, number][]; posts?: [number, number, number][]; solids?: Ring[]; metro?: [number, number, string][];
  water?: Ring[][];   // open water, closed to the walker: outer ring first, then islands and bridge decks
  closed?: Ring[][];  // railway land, closed the same way: a fence stands along its edge
  timed?: [number, number][];   // [which of solids, row in hours.json]: the tables of a terrace, there only while its place is open
  quays?: Ring[][];   // a river's lower quays, walked on (the mini map draws them)
  low?: Ring[][];     // where the walker stands on the lower quays' level, unless on a deck or a stairway (world.ts)
  over?: Ring[];      // walls only to who is up on a bridge: its sides where it passes over a lower quay
  under?: Ring[];     // walls only to who is down on a quay: the quay wall and the water's edge under a bridge
}

const GRID = 16; // metres per bucket

/** Outlines as segments, with a grid to find those near a place. */
class Layer {
  seg: Float32Array;                                // ax, ay, bx, by per segment
  buckets = new Map<number, number[]>();
  count = 0;

  constructor(rings: Ring[]) {
    let n = 0;
    for (const r of rings) n += r.length;
    this.seg = new Float32Array(n * 4);
    let k = 0;
    for (const r of rings) {
      for (let i = 0; i < r.length; i++) {
        const a = r[i], b = r[(i + 1) % r.length];
        this.seg.set([a[0], a[1], b[0], b[1]], k * 4);
        const x0 = Math.floor(Math.min(a[0], b[0]) / GRID), x1 = Math.floor(Math.max(a[0], b[0]) / GRID);
        const y0 = Math.floor(Math.min(a[1], b[1]) / GRID), y1 = Math.floor(Math.max(a[1], b[1]) / GRID);
        for (let gx = x0; gx <= x1; gx++) for (let gy = y0; gy <= y1; gy++) {
          const key = (gx + 4096) * 8192 + (gy + 4096);
          let list = this.buckets.get(key);
          if (!list) this.buckets.set(key, (list = []));
          list.push(k);
        }
        k++;
      }
    }
    this.count = k;
  }
}

export class Collision {
  private layers: Layer[] = [];
  private names: string[] = [];                      // of each layer: `over` and `under` close to one level only
  private extra = new Map<string, Layer>();          // what comes and goes: the stalls of a market
  segments = 0;
  shapes!: CollisionFile;
  timed: { row: number; ring: Ring }[] = [];        // the tables of the terraces, which hours.ts brings out and takes in

  static async load(url: string): Promise<Collision> {
    const data: CollisionFile = await (await fetch(url)).json();
    const c = new Collision();
    c.shapes = data;
    const rings: Ring[] = [];
    for (const poly of data.bounds) rings.push(...poly);       // the player cannot leave the test area
    for (const b of data.buildings) rings.push(...b.rings);
    const round = (x: number, y: number, r: number, sides: number) =>
      rings.push(Array.from({ length: sides }, (_, i) => [x + Math.cos(i * 2 * Math.PI / sides) * r, y + Math.sin(i * 2 * Math.PI / sides) * r] as [number, number]));
    for (const [x, y, r] of data.trees ?? []) round(x, y, Math.max(r, 0.15), 8);
    for (const [x, y, r] of data.posts ?? []) round(x, y, r, 6);
    const timed = new Map(data.timed ?? []);
    (data.solids ?? []).forEach((ring, k) => { if (timed.has(k)) c.timed.push({ row: timed.get(k)!, ring }); else rings.push(ring); });
    for (const poly of data.water ?? []) rings.push(...poly);
    for (const poly of data.closed ?? []) rings.push(...poly);
    const base = new Layer(rings);
    c.layers = [base];
    c.names = [''];
    c.segments = base.count;
    if (data.over?.length) c.add('over', data.over);
    if (data.under?.length) c.add('under', data.under);
    if (c.timed.length) c.add('terraces', c.timed.map((s) => s.ring));   // all out, until the hours say otherwise
    return c;
  }

  /** Outlines that close to the walker from now on, under a name they can be taken away by. */
  add(name: string, rings: Ring[]) {
    this.extra.set(name, new Layer(rings));
    this.relist();
  }

  remove(name: string) {
    if (this.extra.delete(name)) this.relist();
  }

  private relist() {
    this.layers = [this.layers[0], ...this.extra.values()];
    this.names = ['', ...this.extra.keys()];
  }

  /** Move a circle of the given radius from (x, y) by (dx, dy), sliding along walls. `down`: the walker stands on a
   *  river's lower quay, where the sides of the bridge overhead are no walls and the quay wall under it is one. */
  move(x: number, y: number, dx: number, dy: number, radius: number, down = false): [number, number] {
    const layers = this.layers.filter((_, i) => this.names[i] !== (down ? 'over' : 'under'));
    const steps = Math.max(1, Math.ceil(Math.hypot(dx, dy) / (radius * 0.5)));
    for (let s = 0; s < steps; s++) {
      x += dx / steps; y += dy / steps;
      for (let iter = 0; iter < 4; iter++) {
        let moved = false;
        const gx0 = Math.floor((x - radius) / GRID), gx1 = Math.floor((x + radius) / GRID);
        const gy0 = Math.floor((y - radius) / GRID), gy1 = Math.floor((y + radius) / GRID);
        for (const layer of layers) for (let gx = gx0; gx <= gx1; gx++) for (let gy = gy0; gy <= gy1; gy++) {
          const list = layer.buckets.get((gx + 4096) * 8192 + (gy + 4096));
          if (!list) continue;
          const seg = layer.seg;
          for (const k of list) {
            const ax = seg[k * 4], ay = seg[k * 4 + 1], bx = seg[k * 4 + 2], by = seg[k * 4 + 3];
            const ex = bx - ax, ey = by - ay, len2 = ex * ex + ey * ey;
            const t = len2 > 0 ? Math.min(1, Math.max(0, ((x - ax) * ex + (y - ay) * ey) / len2)) : 0;
            const cx = ax + ex * t, cy = ay + ey * t;
            const px = x - cx, py = y - cy, d2 = px * px + py * py;
            if (d2 < radius * radius && d2 > 1e-10) {
              const d = Math.sqrt(d2), push = radius - d + 1e-4;
              x += (px / d) * push; y += (py / d) * push;
              moved = true;
            }
          }
        }
        if (!moved) break;
      }
    }
    return [x, y];
  }
}
