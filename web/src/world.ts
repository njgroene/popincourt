// Cell index, ground heightfield and distance-based streaming of GLB cells.
import * as pc from 'playcanvas';

export interface CellEntry {
  name: string; file: string; bytes: number; triangles: number;
  bounds: [number, number, number, number]; // local minx, miny, maxx, maxy (x east, y north)
}
interface Index {
  title?: string;
  cells: CellEntry[];
  start: { x: number; y: number; yaw?: number };
  ground: { file: string; x0: number; y0: number; res: number; nx: number; ny: number };
}

export const LOAD_RADIUS = 300;
export const UNLOAD_RADIUS = 450;
const MAX_CONCURRENT = 3;

type State = { entry: CellEntry; status: 'idle' | 'loading' | 'ready'; asset?: pc.Asset; entity?: pc.Entity; instances?: pc.MeshInstance[] };

export class World {
  index!: Index;
  loadedTriangles = 0;
  private cells: State[] = [];
  private ground!: Int16Array;
  private loading = 0;

  constructor(private app: pc.AppBase, private base: string, private material: pc.Material, private ver = '') {}

  async init() {
    this.index = await (await fetch(`${this.base}cells/index.json${this.ver}`)).json();
    const g = await (await fetch(`${this.base}cells/${this.index.ground.file}${this.ver}`)).arrayBuffer();
    this.ground = new Int16Array(g);
    this.cells = this.index.cells.map((entry) => ({ entry, status: 'idle' as const }));
  }

  /** Ground height (metres above the origin's ground) at local x, y; bilinear. */
  groundAt(x: number, y: number): number {
    const { x0, y0, res, nx, ny } = this.index.ground;
    const fx = Math.min(Math.max((x - x0) / res, 0), nx - 1.001), fy = Math.min(Math.max((y - y0) / res, 0), ny - 1.001);
    const ix = Math.floor(fx), iy = Math.floor(fy), tx = fx - ix, ty = fy - iy, g = this.ground;
    const a = g[iy * nx + ix], b = g[iy * nx + ix + 1], c = g[(iy + 1) * nx + ix], d = g[(iy + 1) * nx + ix + 1];
    return ((a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty) / 100;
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
        for (const mi of r.meshInstances) { mi.material = this.material; c.instances.push(mi); }
      }
      this.app.root.addChild(entity);
      c.asset = asset; c.entity = entity; c.status = 'ready';
      this.loadedTriangles += c.entry.triangles;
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
  }
}
