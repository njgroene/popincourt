// The parks and gardens: railed in, and shut at night (pipeline/parks.py). The railing, the hedge and the gate piers
// are in the cells; here are the gates. Each has two leaves, swung in while the park is open and shut across the
// opening when it closes, when they also stop the walker. Nobody is locked in: a park one stands in at closing time
// keeps its gates open until one has left. The hours are the City's usual ones, by the map's one clock.
import * as pc from 'playcanvas';
import { clock } from './clock';
import type { Collision } from './collision';

interface Gate { a: [number, number]; b: [number, number]; in: [number, number] }
interface Park { name: string; ring: [number, number][]; gates: Gate[]; always: boolean; open: [number, number]; close: number[]; low?: boolean;
  posted?: { from: string; to: string; week: ([number, number] | null)[] } }   // the hours the City posts, for the season it says
interface Held { park: Park; box: [number, number, number, number]; shut: boolean; swing: number; leaves: pc.Entity[] | null }

const LOW = 0.66;          // of a gate leaf's height: what the leaf of a low railing stands to (1.8 m to 1.2 m)
const NEAR = 220;          // m: the gates of a park this near are drawn

export class Parks {
  private parks: Held[] = [];
  private leaf: pc.ContainerResource | null = null;
  private tick = 0;

  constructor(private app: pc.AppBase, private base: string, private ver: string, private material: pc.Material, private collision: Collision, private groundAt: (x: number, y: number) => number) {}

  async init(): Promise<void> {
    const file = await fetch(`${this.base}parks.json${this.ver}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!file?.parks?.length) return;
    for (const park of file.parks as Park[]) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [x, y] of park.ring) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
      this.parks.push({ park, box: [x0, y0, x1, y1], shut: false, swing: 0, leaves: null });
    }
    const asset = new pc.Asset('park-gate-leaf', 'container', { url: `${this.base}${file.leaf.file}${this.ver}` });
    asset.once('load', () => { this.leaf = asset.resource as pc.ContainerResource; });
    this.app.assets.add(asset);
    this.app.assets.load(asset);
  }

  private within(h: Held, x: number, y: number): boolean {
    const [x0, y0, x1, y1] = h.box, r = h.park.ring;
    if (x < x0 || x > x1 || y < y0 || y > y1) return false;
    let c = false;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < ((r[j][0] - r[i][0]) * (y - r[i][1])) / (r[j][1] - r[i][1]) + r[i][0]) c = !c;
    return c;
  }

  /** Is the park open at the map's hour? From 8 on weekdays and 9 at the weekend, until the month's closing hour. */
  private open(p: Park): boolean {
    if (p.always) return true;
    const t = clock.now();
    if (p.posted) {
      const d = t.date, day = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      if (day >= p.posted.from && day <= p.posted.to) {
        const h = p.posted.week[t.day];
        return !!h && t.minutes >= h[0] && t.minutes < h[1];
      }
    }
    return t.minutes >= p.open[t.day >= 5 ? 1 : 0] && t.minutes < p.close[t.month - 1];
  }

  /** A place in a park that is shut: nobody walks there. */
  closedAt(x: number, y: number): boolean {
    for (const h of this.parks) if (h.shut && this.within(h, x, y)) return true;
    return false;
  }

  private make(h: Held) {
    if (!this.leaf) return;
    h.leaves = [];
    for (const g of h.park.gates) for (let k = 0; k < 2; k++) {
      const e = this.leaf.instantiateRenderEntity({ castShadows: false, receiveShadows: false });
      for (const r of e.findComponents('render') as pc.RenderComponent[]) for (const mi of r.meshInstances) mi.material = this.material;
      this.app.root.addChild(e);
      const [x, y] = k ? g.b : g.a;
      e.setPosition(x, this.groundAt(x, y), -y);
      if (h.park.low) e.setLocalScale(1, LOW, 1);            // the gate of a promenade's low railing: the same leaf, to the waist
      h.leaves.push(e);
    }
    this.pose(h);
  }

  /** The leaves of every gate of a park, `swing` of the way from open (0, swung in) to shut (1, across the opening). */
  private pose(h: Held) {
    if (!h.leaves) return;
    h.park.gates.forEach((g, i) => {
      const ux = g.b[0] - g.a[0], uy = g.b[1] - g.a[1];
      const inward = Math.atan2(g.in[1], g.in[0]);
      for (let k = 0; k < 2; k++) {
        const across = Math.atan2(k ? -uy : uy, k ? -ux : ux);
        let d = across - inward;
        d = Math.atan2(Math.sin(d), Math.cos(d));
        h.leaves![2 * i + k].setEulerAngles(0, ((inward + d * h.swing) * 180) / Math.PI, 0);
      }
    });
  }

  update(dt: number, px: number, py: number) {
    if (!this.parks.length) return;
    if ((this.tick -= dt) <= 0) {
      this.tick = 1;
      this.parks.forEach((h, k) => {
        const shut = !this.open(h.park) && !this.within(h, px, py);
        if (shut !== h.shut) {
          h.shut = shut;
          const name = `park-${k}`;
          if (shut) this.collision.add(name, h.park.gates.map((g) => {         // a thin bar across each opening
            const nx = g.in[0] * 0.08, ny = g.in[1] * 0.08;
            return [[g.a[0] - nx, g.a[1] - ny], [g.b[0] - nx, g.b[1] - ny], [g.b[0] + nx, g.b[1] + ny], [g.a[0] + nx, g.a[1] + ny]] as [number, number][];
          }));
          else this.collision.remove(name);
        }
        const [x0, y0, x1, y1] = h.box, near = px > x0 - NEAR && px < x1 + NEAR && py > y0 - NEAR && py < y1 + NEAR;
        if (near && !h.leaves) this.make(h);
        else if (!near && h.leaves) { for (const e of h.leaves) e.destroy(); h.leaves = null; }
      });
    }
    for (const h of this.parks) {
      const want = h.shut ? 1 : 0;
      if (h.swing === want) continue;
      h.swing = Math.max(0, Math.min(1, h.swing + (want > h.swing ? dt : -dt) / 1.6));
      this.pose(h);
    }
  }

  get state() {
    const t = clock.now();
    return { parks: this.parks.length, shut: this.parks.filter((h) => h.shut).length, open: this.parks.filter((h) => !h.shut).length, always: this.parks.filter((h) => h.park.always).length,
      gates: this.parks.reduce((n, h) => n + h.park.gates.length, 0), drawn: this.parks.filter((h) => h.leaves).length, ajar: this.parks.filter((h) => h.leaves && h.swing < 0.05).length,
      // of the parks that shut at night only (one open day and night keeps its gates open)
      drawnTimed: this.parks.filter((h) => h.leaves && !h.park.always).length, ajarTimed: this.parks.filter((h) => h.leaves && !h.park.always && h.swing < 0.05).length, closes: this.parks[0]?.park.close[t.month - 1] ?? 0 };
  }
}
