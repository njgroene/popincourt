// What moves in the street: cars, vans, cyclists and buses on the lanes, walkers on the pavements (pipeline/life.py draws
// the models and the network, out/life/net.json). They are kept round the walker only: set down out of sight, taken away
// when far, as many as the hour asks for (the City's counts for the cars and the bicycles, a rule for people on foot,
// fewer in rain). A car keeps behind the one ahead, stops for the walker and for anyone on a crossing, and takes a turn
// at each crossing by the traffic of the streets that leave it; a bus keeps to the streets of its line and halts at its
// stops. Nothing obeys a traffic light, and no two ever stand in one place: two whose ways over a crossing meet take it
// in turn, nobody goes on to it without room beyond, and one caught in a tangle out of sight is taken away rather than
// let through another. ?life=off leaves the streets empty.
//
// For a picture of the models alone: ?show=walker_a1,bus,... &sx= &sy= (where the row starts) &syaw= (the way it runs,
// degrees from east towards north) &sgap= (metres between two) &sface= (the way each faces, default along the row)
// &sz= (metres above the ground).
import * as pc from 'playcanvas';
import { Seats } from './seats';
import { clock } from './clock';

interface Model { file: string; triangles: number; length: number; height: number }
interface Line { p: Float32Array; cum: Float32Array; len: number }
interface Lane extends Line { a: number; b: number; twin: number; q: number; v: number; only: boolean; low: boolean; rank: number; lines: number[]; stops: [number, number[]][]; mx: number; my: number }
interface Path extends Line { a: number; b: number; crossing: boolean; low: boolean; room: number; mx: number; my: number; at: number[] }   // at: points along it, to ask whether it runs through a park that is shut
interface Turn { x0: number; y0: number; x1: number; y1: number; x2: number; y2: number; x3: number; y3: number; len: number; t: number }
interface Vehicle {
  kind: 'car' | 'bus' | 'bike'; e: pc.Entity; lane: number; next: number; s: number; v: number; turn: Turn | null; half: number; wide: number; side: number;
  x: number; y: number; hx: number; hy: number; line: number; halt: number; served: number; stuck: number; stood: number; queued: boolean; bold: number; pace: number; wait: number; from: number; gone: number; id: number;
  via: number[]; over: number[];   // the crossings its next turn goes over (more than one where the lane between is shorter than itself), and those it is on
}
interface Walker {
  name: string; dress: number; look: number; shut: number; poses: pc.Entity[]; stand: pc.Entity; path: number; dir: number; s: number; walked: number; speed: number; side: number; stride: number;
  x: number; y: number; hx: number; hy: number; held: number; crossing: boolean;
}

const CARS = ['car_a', 'car_b', 'car_c', 'car_d', 'car_e', 'car_f', 'car_g', 'car_a', 'car_c', 'car_e', 'van', 'van_b'];
const WALKERS = ['walker_a', 'walker_b', 'walker_c', 'walker_d', 'walker_e', 'walker_f', 'walker_g', 'walker_h', 'walker_i', 'walker_j'];
// people on foot through the day, against the busiest hour: no count of them is published, so this is a rule
const ON_FOOT = [0.12, 0.08, 0.05, 0.03, 0.03, 0.06, 0.15, 0.4, 0.75, 0.7, 0.65, 0.75, 1, 0.95, 0.75, 0.7, 0.8, 0.95, 1, 0.9, 0.7, 0.5, 0.35, 0.2];
const NEAR = 300, FAR = 360;          // m: vehicles are set down within NEAR of the walker and taken away beyond FAR
const NEAR_FOOT = 85, FAR_FOOT = 110;
const LIVELY = 6;
const STOOD = 10;                      // s: a vehicle that has stood this long out of sight is caught in a tangle, and taken away
const BRISK = 1.5;                     // the traffic against the pace the network gives (30 km/h on a boulevard): the walker can run, and a car must still pass them                    // the street a little busier than the counts make it: it is the life near one that is seen
const out4 = [0, 0, 0, 0];

function line(dm: number[]): Line {
  const p = new Float32Array(dm.length), cum = new Float32Array(dm.length / 2);
  for (let i = 0; i < dm.length; i++) p[i] = dm[i] / 10;
  for (let i = 1; i < cum.length; i++) cum[i] = cum[i - 1] + Math.hypot(p[2 * i] - p[2 * i - 2], p[2 * i + 1] - p[2 * i - 1]);
  return { p, cum, len: cum[cum.length - 1] };
}

/** The point `s` along a line and the way it runs there: [x, y, dx, dy] in out4. */
function along(l: Line, s: number): number[] {
  const { p, cum } = l, n = cum.length;
  let i = 0;
  while (i < n - 2 && cum[i + 1] < s) i++;
  const d = cum[i + 1] - cum[i] || 1, t = Math.min(Math.max((s - cum[i]) / d, 0), 1);
  out4[2] = (p[2 * i + 2] - p[2 * i]) / d; out4[3] = (p[2 * i + 3] - p[2 * i + 1]) / d;
  out4[0] = p[2 * i] + (p[2 * i + 2] - p[2 * i]) * t; out4[1] = p[2 * i + 1] + (p[2 * i + 3] - p[2 * i + 1]) * t;
  return out4;
}

const out2 = [0, 0];
/** The point `t` of the way across a crossing, in out2. */
function bez(b: Turn, t: number): number[] {
  const u = 1 - t;
  out2[0] = u * u * u * b.x0 + 3 * u * u * t * b.x1 + 3 * u * t * t * b.x2 + t * t * t * b.x3;
  out2[1] = u * u * u * b.y0 + 3 * u * u * t * b.y1 + 3 * u * t * t * b.y2 + t * t * t * b.y3;
  return out2;
}

function pick<T>(items: T[], weight: (t: T) => number): T | null {
  let sum = 0;
  for (const it of items) sum += weight(it);
  if (sum <= 0) return null;
  let r = Math.random() * sum;
  for (const it of items) { r -= weight(it); if (r <= 0) return it; }
  return items[items.length - 1];
}

export class Life {
  private models: Record<string, Model> = {};
  private assets = new Map<string, Promise<pc.Asset>>();
  private ready = new Map<string, pc.ContainerResource>();
  private seats = new Seats((name) => {
    const model = this.ready.get(name);
    return model ? this.set(model) : null;
  });
  open: (row: number) => boolean = () => true;
  winter: () => boolean = () => false;
  private lanes: Lane[] = [];
  private paths: Path[] = [];
  private leaving: number[][] = [];     // the lanes that leave each crossing
  private meeting: number[][] = [];     // the paths that meet at each point of the pavements
  private night: boolean[] = [];        // for each bus line: a night line
  private week = { cars: [] as number[], bikes: [] as number[] };
  private vehicles: Vehicle[] = [];
  private serial = 0;
  private taken = new Map<number, Vehicle[]>(); // who is on each crossing, made again each frame
  private walkers: Walker[] = [];
  private nearLanes: Lane[] = [];
  private nearPaths: Path[] = [];
  private room = 1; private frame = 0.017; private judge = 3;   // how much of `most` the device has shown it can carry
  private sky = ''; private tick = 0; private look = 0; private fresh = 2; private lx = 1e9; private ly = 1e9;
  private most = { cars: 80, bikes: 10, buses: 3, walkers: 80 };
  private wanted = { cars: 0, bikes: 0, buses: 0, walkers: 0 };
  /** Rain or snow: fewer people out, and umbrellas up. */
  weather: () => string = () => 'clear';
  /** A place nobody walks just now: a park that is shut. */
  closed: (x: number, y: number) => boolean = () => false;
  /** A path any part of which runs through a park that is shut: nobody sets out on it. */
  private shutPath(l: Path): boolean {
    for (let i = 0; i < l.at.length; i += 2) if (this.closed(l.at[i], l.at[i + 1])) return true;
    return false;
  }
  /** The hour's traffic against the week's busiest hour, for the hum of the town. */
  traffic = 0.5;
  get heard(): Vehicle[] { return this.vehicles; }
  on = true;

  constructor(private app: pc.AppBase, private base: string, private ver: string, private material: pc.Material, private levelAt: (x: number, y: number, low?: boolean) => number) {
  }

  async init(): Promise<boolean> {
    this.models = await fetch(`${this.base}life/models.json${this.ver}`).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
    return Object.keys(this.models).length > 0;
  }

  /** Read the network and fetch the models: after this the streets fill by themselves. */
  async start(): Promise<void> {
    const net = await fetch(`${this.base}life/net.json${this.ver}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!net || !this.on) return;
    this.week = net.week;
    const seats = fetch(`${this.base}life/seats.json${this.ver}`).then((r) => r.ok ? r.json() : []).catch(() => []);
    this.night = (net.lines as string[]).map((n) => n.startsWith('N'));
    for (const [a, b, twin, q, v, only, lines, stops, pts] of net.lanes as [number, number, number, number, number, number, number[], [number, number[]][], number[]][]) {
      const l = line(pts);
      this.lanes.push({ ...l, a, b, twin, q, v: (v / 10) * BRISK, only: !!(only & 1), low: !!(only & 4), rank: only & 2 ? 1e6 : q + 30, lines, stops: stops.map(([s, r]) => [s / 10, r]), mx: along(l, l.len / 2)[0], my: out4[1] });
      (this.leaving[a] ??= []).push(this.lanes.length - 1);
    }
    for (const [a, b, c, room, pts] of net.paths as [number, number, number, number, number[]][]) {
      const l = line(pts);
      const at: number[] = [];
      for (const f of [0.15, 0.32, 0.5, 0.68, 0.85]) { along(l, l.len * f); at.push(out4[0], out4[1]); }
      this.paths.push({ ...l, a, b, crossing: !!(c & 1), low: !!(c & 2), room: room / 10, mx: along(l, l.len / 2)[0], my: out4[1], at });
      (this.meeting[a] ??= []).push(this.paths.length - 1);
      (this.meeting[b] ??= []).push(this.paths.length - 1);
    }
    const names = [...new Set(CARS), 'bus', 'cyclist', 'cyclist_b'];
    for (const w of [...WALKERS, 'child', 'child_b', 'umbrella', 'umbrella_b']) for (const p of '1p2q0') names.push(w + p);
    const sitting = Object.keys(this.models).filter((name) => name.startsWith('seated'));
    names.push(...sitting);
    for (const n of names) if (this.models[n]) this.asset(n).then((a) => this.ready.set(n, a.resource as pc.ContainerResource)).catch(() => undefined);
    await Promise.allSettled(sitting.map((n) => this.asset(n)));
    this.seats.load(await seats);
    this.fresh = 2;
  }

  private asset(name: string): Promise<pc.Asset> {
    let p = this.assets.get(name);
    if (!p) {
      p = new Promise((done, fail) => {
        const asset = new pc.Asset(`life-${name}`, 'container', { url: `${this.base}${this.models[name].file}${this.ver}` });
        asset.once('load', () => done(asset));
        asset.once('error', fail);
        this.app.assets.add(asset);
        this.app.assets.load(asset);
      });
      this.assets.set(name, p);
    }
    return p;
  }

  /** One more of a model, in the scene. */
  async make(name: string): Promise<pc.Entity> {
    return this.set((await this.asset(name)).resource as pc.ContainerResource);
  }

  private set(model: pc.ContainerResource): pc.Entity {
    const entity = model.instantiateRenderEntity({ castShadows: false, receiveShadows: false });
    for (const r of entity.findComponents('render') as pc.RenderComponent[]) for (const mi of r.meshInstances) mi.material = this.material;
    this.app.root.addChild(entity);
    return entity;
  }

  /** Set a model down at local (x, y), `z` above the origin's ground, facing `deg` from east towards north. */
  static place(e: pc.Entity, x: number, y: number, z: number, deg: number) {
    e.setPosition(x, z, -y);
    e.setEulerAngles(0, deg, 0);
  }

  // ---- how many the hour asks for

  private demand(px: number, py: number) {
    const t = clock.now(), hour = Math.min(167, t.day * 24 + Math.floor(t.minutes / 60)), h = hour % 24;
    const part = (t.minutes % 60) / 60, nextHour = (hour + 1) % 168;
    const at = (w: number[], d: number) => (w.length === 168 ? w[hour] * (1 - part) + w[nextHour] * part : d);
    const wet = this.weather();
    this.traffic = at(this.week.cars, 0.5);
    this.nearLanes = this.lanes.filter((l) => Math.hypot(l.mx - px, l.my - py) < NEAR);
    this.nearPaths = this.paths.filter((l) => Math.hypot(l.mx - px, l.my - py) < NEAR_FOOT);
    let cars = 0, foot = 0, bus = 0;
    for (const l of this.nearLanes) { cars += ((l.q + 40) * l.len) / (3600 * l.v); if (l.lines.length) bus += l.len; }   // cars an hour, at their pace, is cars a metre
    for (const l of this.nearPaths) foot += l.len;
    const onFoot = (ON_FOOT[h] * (1 - part) + ON_FOOT[(h + 1) % 24] * part) * (wet === 'rain' ? 0.45 : wet === 'snow' ? 0.6 : 1);
    this.wanted = {
      cars: Math.min(Math.round(this.most.cars * this.room), Math.round(cars * LIVELY * at(this.week.cars, 0.8))),
      bikes: Math.min(this.most.bikes, Math.round((cars / 4) * LIVELY * at(this.week.bikes, 0.5) * (wet === 'clear' ? 1 : 0.4))),
      buses: h === 5 ? 0 : Math.min(this.most.buses, Math.round(bus / 350)),
      walkers: Math.min(Math.round(this.most.walkers * this.room), Math.round((foot / 14) * onFoot)),
    };
  }

  // ---- setting down and taking away

  /** Far enough from the walker not to be seen arriving: further ahead of them than behind. */
  private unseen(x: number, y: number, px: number, py: number, yaw: number, ahead: number, behind: number): boolean {
    const dx = x - px, dy = y - py, d = Math.hypot(dx, dy);
    if (this.fresh > 0) return d > behind / 3;
    return d > (dx * -Math.sin(yaw) + dy * Math.cos(yaw) > 0.3 * d ? ahead : behind);
  }

  private count(kind: string) { let n = 0; for (const v of this.vehicles) if (v.kind === kind) n++; return n; }

  private addVehicle(kind: Vehicle['kind'], px: number, py: number, yaw: number) {
    const h = Math.floor(clock.now().minutes / 60), late = h < 5;                 // the night lines run from half past midnight, the others stop then
    const runs = (l: Lane) => l.lines.filter((i) => this.night[i] === late);
    // rather near than far: the street one stands in first, then what is seen down it
    const by = (l: Lane) => (Math.hypot(l.mx - px, l.my - py) < 150 ? 1 : 0.3);
    const lane = pick(this.nearLanes, (l) => by(l) * (kind === 'bus' ? (runs(l).length ? l.len : 0) : l.only ? 0 : (l.q + 5) * l.len));
    if (!lane || lane.len < 8) return;
    const s = Math.random() * lane.len, [x, y, hx, hy] = along(lane, s);
    if (!this.unseen(x, y, px, py, yaw, 90, 40)) return;
    for (const v of this.vehicles) if (Math.hypot(v.x - x, v.y - y) < 11) return;
    const name = kind === 'bus' ? 'bus' : kind === 'bike' ? (Math.random() < 0.5 ? 'cyclist' : 'cyclist_b') : CARS[Math.floor(Math.random() * CARS.length)];
    const model = this.ready.get(name);
    if (!model) return;
    const v: Vehicle = {
      kind, e: this.set(model), lane: this.lanes.indexOf(lane), next: -1, s, v: kind === 'bike' ? 4 : lane.v * 0.8, turn: null,
      half: this.models[name].length / 2, wide: kind === 'bus' ? 1.3 : kind === 'bike' ? 0.3 : 0.9, side: kind === 'bike' ? 1.6 : 0,
      x, y, hx, hy, line: kind === 'bus' ? runs(lane)[Math.floor(Math.random() * runs(lane).length)] : -1, halt: 0, served: -1, stuck: 0, stood: 0, queued: false, bold: 0, wait: 0, from: -1, gone: 0, id: this.serial++, via: [], over: [],
      pace: kind === 'bike' ? 5.4 + Math.random() * 1.2 : kind === 'bus' ? 0.85 : 0.9 + Math.random() * 0.2,
    };
    v.next = this.onward(v);
    this.vehicles.push(v);
  }

  /** The lane a vehicle takes after the one it is on: by the traffic of each, straight on rather than round a corner; a bus by its line.
   *  A lane shorter than the vehicle is no place to stand: it is part of the crossing, and the turn goes over it to the lane
   *  after, holding both crossings (`via`). Where so short a lane leads nowhere, it is the lane taken. */
  private onward(v: Vehicle): number {
    v.via = [];
    let from = this.lanes[v.lane], to = this.choose(v, from);
    if (to < 0) return -1;
    v.via.push(from.b);
    while (this.lanes[to].len < 2 * v.half + 2 && v.via.length < 4) {
      const after = this.choose(v, this.lanes[to]);
      if (after < 0) break;
      from = this.lanes[to];
      v.via.push(from.b);
      to = after;
    }
    return to;
  }

  private choose(v: Vehicle, from: Lane): number {
    const [, , hx, hy] = along(from, from.len);
    let options = (this.leaving[from.b] ?? []).filter((i) => i !== from.twin && (v.kind === 'bus' || !this.lanes[i].only));
    if (v.kind === 'bus') { const mine = options.filter((i) => this.lanes[i].lines.includes(v.line)); if (mine.length) options = mine; }
    const to = pick(options, (i) => { const l = this.lanes[i], d = along(l, 0); return (l.q + 20) * (1.2 + d[2] * hx + d[3] * hy); });
    return to ?? -1;
  }

  private addWalker(px: number, py: number, yaw: number) {
    const path = pick(this.nearPaths, (l) => (l.crossing ? 0 : l.len));
    if (!path || this.shutPath(path)) return;
    const s = Math.random() * path.len, [x, y, hx, hy] = along(path, s);
    if (!this.unseen(x, y, px, py, yaw, 35, 14)) return;
    const name = this.who();
    const poses = this.figure(name);
    if (!poses) return;
    const dir = Math.random() < 0.5 ? 1 : -1, tall = this.models[name + '0'].height;
    this.walkers.push({
      name, dress: 0, look: Math.random() * 2, shut: 0, poses: poses.slice(0, 4), stand: poses[4], path: this.paths.indexOf(path), dir, s, walked: Math.random() * 3, speed: (1.05 + Math.random() * 0.4) * (tall < 1.3 ? 0.85 : 1),
      side: (Math.random() - 0.5) * 2, stride: 1.4 * Math.min(1, tall / 1.7), x, y, hx: hx * dir, hy: hy * dir, held: 0, crossing: false,
    });
  }

  /** Who comes along: in rain or snow most under an umbrella; by day now and then a child. */
  private who(): string {
    const wet = this.weather() !== 'clear', h = Math.floor(clock.now().minutes / 60), r = Math.random();
    return wet && r < 0.6 ? (r < 0.3 ? 'umbrella' : 'umbrella_b') : h >= 8 && h < 20 && r > 0.92 ? (r > 0.96 ? 'child' : 'child_b') : WALKERS[Math.floor(Math.random() * WALKERS.length)];
  }

  /** The four poses of a stride and the one standing, all put away until shown; null while the models are on their way. */
  private figure(name: string): pc.Entity[] | null {
    const models = [...'1p2q0'].map((p) => this.ready.get(name + p));
    if (models.some((m) => !m)) return null;
    const poses = models.map((m) => this.set(m!));
    for (const e of poses) e.enabled = false;
    return poses;
  }

  /** The weather turned: each walker, in their own time, puts up an umbrella or puts it away. */
  private redress(w: Walker) {
    const wet = this.weather() !== 'clear', has = w.name.startsWith('umbrella');
    const name = wet && !has && Math.random() < 0.6 ? (Math.random() < 0.5 ? 'umbrella' : 'umbrella_b') : !wet && has ? WALKERS[Math.floor(Math.random() * WALKERS.length)] : null;
    const poses = name ? this.figure(name) : null;
    if (!name || !poses) return;
    w.stand.destroy(); for (const e of w.poses) e.destroy();
    w.name = name; w.poses = poses.slice(0, 4); w.stand = poses[4];
  }

  private clear() {
    for (const v of this.vehicles) v.e.destroy();
    for (const w of this.walkers) { w.stand.destroy(); for (const e of w.poses) e.destroy(); }
    this.vehicles = []; this.walkers = []; this.taken.clear();
  }

  // ---- every frame

  /** `px, py`: where the walker stands; `yaw`: the way they look (0 north, turning west). */
  update(dt: number, px = 0, py = 0, yaw = 0) {
    this.parades(dt);
    // no fixed limit for a phone: the same streets for everyone, thinned only while this device shows it cannot keep up
    this.frame += (dt - this.frame) * 0.05;
    if ((this.judge -= dt) <= 0) {
      this.judge = 3;
      if (this.frame > 0.034) this.room = Math.max(0.3, this.room * 0.85); else if (this.frame < 0.024) this.room = Math.min(1, this.room + 0.05);
    }
    if (!this.lanes.length && !this.paths.length) return;
    if (Math.hypot(px - this.lx, py - this.ly) > 60) { this.clear(); this.fresh = 2; this.look = 0; }   // carried somewhere else: the street there fills at once
    this.lx = px; this.ly = py;
    if ((this.look -= dt) <= 0) { this.look = 2; this.demand(px, py); }
    const sky = this.weather();
    if (sky !== this.sky) {
      this.sky = sky; this.look = 0;
      for (const w of this.walkers) w.dress = 0.4 + Math.random() * 4;
    }
    this.seats.update(dt, px, py, yaw, this.fresh > 0, this.room, this.traffic, sky, this.winter(), this.open, this.closed);
    this.fresh -= dt;
    if ((this.tick -= dt) <= 0) {
      this.tick = this.fresh > 0 ? 0 : 0.12;
      for (let k = this.fresh > 0 ? 30 : 1; k > 0; k--) {
        if (this.count('car') < this.wanted.cars) this.addVehicle('car', px, py, yaw);
        if (this.count('bus') < this.wanted.buses) this.addVehicle('bus', px, py, yaw);
        if (this.count('bike') < this.wanted.bikes) this.addVehicle('bike', px, py, yaw);
        if (this.walkers.length < this.wanted.walkers) this.addWalker(px, py, yaw);
        if (this.walkers.length > this.wanted.walkers + 2) {          // more out than the hour and the weather ask for: one out of sight goes home
          const k = this.walkers.findIndex((w) => this.unseen(w.x, w.y, px, py, yaw, 45, 12));
          if (k >= 0) { const w = this.walkers[k]; w.stand.destroy(); for (const e of w.poses) e.destroy(); this.walkers.splice(k, 1); }
        }
      }
    }
    this.drive(dt, px, py, yaw);
    this.walk(dt, px, py);
  }

  /** How far ahead of a vehicle something stands in its way: the free road in front of it, in metres. */
  private clearAhead(v: Vehicle, reach: number, px: number, py: number): number {
    let gap = reach;
    const see = (x: number, y: number, half: number, wide: number) => {
      const dx = x - v.x, dy = y - v.y, ahead = dx * v.hx + dy * v.hy;
      if (ahead <= 0 || ahead > reach + half + v.half) return;
      if (Math.abs(dx * v.hy - dy * v.hx) < (v.kind === 'bike' ? 0.5 : 1.1) + wide) gap = Math.min(gap, ahead - half - v.half);
    };
    see(px, py, 0.3, 0.3);
    for (const w of this.walkers) if (w.crossing) see(w.x, w.y, 0.3, 0.3);
    for (const o of this.vehicles) {
      if (o === v) continue;
      const same = o.hx * v.hx + o.hy * v.hy;
      if (same <= (v.bold > 0 ? 0.7 : -0.5)) continue;               // one coming the other way is not in the way
      if (same < 0.7 && o.id > v.id) {                                // each in the other's way: the one longer on the road goes, the other waits
        const dx = v.x - o.x, dy = v.y - o.y, before = dx * o.hx + dy * o.hy;
        if (before > 0 && before < 14 && Math.abs(dx * o.hy - dy * o.hx) < 1.1 + v.wide) continue;
      }
      see(o.x, o.y, o.half, o.wide);
      // one ahead on the same way across a crossing is not always straight ahead: measure along the way
      const d = this.route(v, o);
      if (d !== null && d < reach + o.half + v.half) gap = Math.min(gap, d - o.half - v.half);
    }
    return gap;
  }

  /** How far along its way a vehicle has to go to where another one is, when the other is ahead on that way; else null. */
  private route(v: Vehicle, o: Vehicle): number | null {
    const left = this.lanes[v.lane].len - v.s;
    if (!v.turn) {
      if (o.turn && o.from === v.lane) return left + o.turn.t * o.turn.len;                 // gone on to the crossing before it
      if (!o.turn && o.lane === v.lane && o.s > v.s) return o.s - v.s;
      return null;
    }
    const done = v.turn.t * v.turn.len;
    if (o.turn && o.from === v.from && o.over[0] === v.over[0]) { const d = o.turn.t * o.turn.len - done; return d > 0 ? d : null; }
    if (!o.turn && o.lane === v.next) return v.turn.len - done + o.s;
    return null;
  }

  /** Room on the lane beyond a crossing for one more, behind whoever is on it and whoever is on the way to it: nobody stops
   *  on a crossing for want of room to leave it. A cyclist keeps to the side: it neither asks for room nor takes it. */
  private roomOn(v: Vehicle, to: number, coming = true): boolean {
    if (v.kind === 'bike') return true;
    let need = 2 * v.half + 1.5, free = 1e9;
    for (const o of this.vehicles) {
      if (o === v || o.kind === 'bike') continue;
      if (o.turn && o.next === to) { if (coming) need += 2 * o.half + 1.5; }
      else if (!o.turn && o.lane === to) free = Math.min(free, o.s - o.half + o.v * 1.5);
    }
    return free >= need;
  }

  /** The curve across a crossing from the end of one lane to the start of another, leaving and arriving straight. */
  private curve(from: Lane, to: Lane): Turn {
    const [x0, y0, ax, ay] = along(from, from.len), [x3, y3, bx, by] = along(to, 0), d = Math.hypot(x3 - x0, y3 - y0);
    return { x0, y0, x1: x0 + ax * d * 0.4, y1: y0 + ay * d * 0.4, x2: x3 - bx * d * 0.4, y2: y3 - by * d * 0.4, x3, y3, len: Math.max(d * 1.1, 0.5), t: 0 };
  }

  /** Two ways across one crossing that come near each other, the one from where the other now is: those two do not go at
   *  once. Two that keep apart (straight on from either side of a boulevard, two turns to the right) do. */
  private meet(b: Turn, o: Vehicle): boolean {
    const c = o.turn ?? this.curve(this.lanes[o.lane], this.lanes[o.next]), reach = 1.2 + o.wide + 0.9;   // on it, or about to be
    for (let i = 0; i <= 10; i++) {
      const [x, y] = bez(b, i / 10);
      for (let j = 0; j <= 8; j++) {
        const t = c.t + ((1 - c.t) * j) / 8, [ox, oy] = bez(c, t);
        if (Math.abs(x - ox) < reach && Math.abs(y - oy) < reach && Math.hypot(x - ox, y - oy) < reach) return true;
      }
    }
    return false;
  }

  /** Someone stands on the way across (one waiting at the end of another lane, the last of a queue): a car or a bus does not
   *  go on to the crossing to stop against them there. A cyclist keeps to the side and slips by. `still`: only those standing. */
  private blocked(v: Vehicle, b: Turn, still = false): boolean {
    if (v.kind === 'bike') return false;
    const mx = (b.x0 + b.x3) / 2, my = (b.y0 + b.y3) / 2, r = b.len / 2 + 8;
    for (const o of this.vehicles) {
      if (o === v || o.kind === 'bike' || Math.abs(o.x - mx) > r || Math.abs(o.y - my) > r) continue;
      if ((o.turn && o.from === v.lane) || (still && o.v > 1)) continue;             // one going on ahead out of the same lane
      // one waiting its turn at the end of another lane into the same crossing, short of it: the rules of the crossing say who goes
      if (!o.turn && o.lane !== v.lane && !o.over.length && o.via[0] === v.via[0] && this.lanes[o.lane].len - o.s > o.half - 2 && this.lanes[o.lane].len - o.s < o.half + 1.5) continue;
      for (let t = 0.1; t <= 1.001; t += 0.1) {
        const [x, y] = bez(b, t);
        const dx = x - o.x, dy = y - o.y;
        if (Math.abs(dx * o.hx + dy * o.hy) - o.half < 1 && Math.abs(dx * o.hy - dy * o.hx) - o.wide < 1) return true;
      }
    }
    return false;
  }

  private enter(v: Vehicle) {
    v.over = v.via; v.from = v.lane; v.wait = 0;
    if (v.kind !== 'bike') for (const n of v.over) { const on = this.taken.get(n); if (on) on.push(v); else this.taken.set(n, [v]); }
  }

  private drive(dt: number, px: number, py: number, yaw: number) {
    this.taken.clear();
    for (const v of this.vehicles) if (v.kind !== 'bike') for (const n of v.over) { const on = this.taken.get(n); if (on) on.push(v); else this.taken.set(n, [v]); }
    for (let k = this.vehicles.length - 1; k >= 0; k--) {
      const v = this.vehicles[k], lane = this.lanes[v.lane];
      // far off, at the end of the road, or caught in a tangle long enough out of the walker's sight: taken away
      v.stood = v.v < 0.2 && v.halt <= 0 ? v.stood + dt : 0;
      if (Math.hypot(v.x - px, v.y - py) > FAR || v.gone > 0.5 || (v.stood > STOOD && this.unseen(v.x, v.y, px, py, yaw, 90, 40))) { v.e.destroy(); this.vehicles.splice(k, 1); continue; }
      const top = v.kind === 'bike' ? v.pace : lane.v * v.pace * (v.turn ? 0.55 : 1);
      let gap = this.clearAhead(v, (v.v * v.v) / 5 + 7, px, py) - 1.5;
      // the rules of the crossing. Nobody goes on to it while another is over it on a way that comes near their own (one
      // following another out of the same lane may), nor without room to leave it on the lane beyond, nor while someone
      // stands on the way across. These are never waived: waived, they put two vehicles in one place. Whoever comes on the
      // roundabout or on the bigger road goes first, and that one is waived after a while, or a side street would wait for ever.
      let barred = false;
      v.queued = false;
      if (!v.turn && v.next >= 0 && !v.over.length && lane.len - v.s < Math.max(14, (v.v * v.v) / 5 + 5)) {
        const way = this.curve(lane, this.lanes[v.next]);
        const taken = v.via.some((n) => this.taken.get(n)?.some((o) => o !== v && o.over.length > 0 && o.next >= 0 && o.from !== v.lane && this.meet(way, o)));
        const room = this.roomOn(v, v.next), standing = this.blocked(v, way);
        barred = taken || !room || standing;
        // waiting at the end of the lane only for those on the crossing to be gone from it
        v.queued = barred && lane.len - v.s < v.half + 1 && (room || this.roomOn(v, v.next, false)) && (!standing || !this.blocked(v, way, true));
        // one who has long waited at the end of another lane for the crossing to come free goes next: those following each
        // other over it out of one lane do not keep it for ever
        if (!barred) for (const o of this.vehicles) if (o.queued && o.wait > 4 && o.wait > v.wait && o.lane !== v.lane && o.via[0] === v.via[0]) { barred = true; break; }
        if (!barred && v.wait < 4 && lane.len - v.s < 14) for (const o of this.vehicles) {
          if (o === v || o.turn) continue;
          const ol = this.lanes[o.lane];
          if (ol.b === lane.b && o.lane !== v.lane && ol.rank > lane.rank * 1.5 && o.v > 0.5 && ol.len - o.s < o.v * 2.5 + 5) { barred = true; break; }
        }
      }
      // its nose past the end of the lane and nothing in the way: it is on the crossing, and the others know it
      if (!barred && !v.turn && v.next >= 0 && !v.over.length && lane.len - v.s < v.half) this.enter(v);
      if (v.next < 0 && !v.turn) { gap = Math.min(gap, lane.len - v.s + 2.5); if (lane.len - v.s < 3) v.gone += dt; }   // the end of the road: draw up, and be gone
      if (barred) { gap = Math.min(gap, lane.len - v.s - v.half); if (v.v < 0.3) v.wait += dt; }    // short of the crossing, not with its nose in the way across
      if (v.kind === 'bus' && !v.turn) {
        if (v.halt > 0) { v.halt -= dt; gap = 0; }
        else lane.stops.forEach(([at, lines], i) => {
          const key = v.lane * 64 + i, d = at - v.s;
          if (key === v.served || !lines.includes(v.line) || d < -2) return;
          if (d < 1 && v.v < 0.3) { v.halt = 7; v.served = key; } else gap = Math.min(gap, d);
        });
      }
      // slow for a corner coming, stop for what is in the way; a moment's patience at a tangle, then on
      const want = Math.min(top, Math.sqrt(Math.max(0, 2 * 2.5 * gap)), v.turn ? top : Math.max(top * 0.55, Math.sqrt(2 * 2 * Math.max(0, lane.len - v.s)) + top * 0.5));
      v.v += Math.max(-7 * dt, Math.min(2.6 * dt, want - v.v));
      if (v.v < 0) v.v = 0;
      v.bold -= dt;
      if (v.v < 0.2 && v.halt <= 0) { if ((v.stuck += dt) > 7) { v.stuck = 0; v.bold = 2.5; } } else v.stuck = 0;
      let x: number, y: number, hx: number, hy: number;
      if (v.turn) {
        const b = v.turn;
        b.t = Math.min(1, b.t + (v.v * dt) / b.len);
        const t = b.t, u = 1 - t;
        [x, y] = bez(b, t);
        hx = 3 * u * u * (b.x1 - b.x0) + 6 * u * t * (b.x2 - b.x1) + 3 * t * t * (b.x3 - b.x2);
        hy = 3 * u * u * (b.y1 - b.y0) + 6 * u * t * (b.y2 - b.y1) + 3 * t * t * (b.y3 - b.y2);
        if (t >= 1) { v.turn = null; v.lane = v.next; v.s = 0; v.over = []; v.next = this.onward(v); }
      } else {
        v.s += v.v * dt;
        if (v.s >= lane.len && v.next >= 0 && barred) v.s = lane.len;
        else if (v.s >= lane.len && v.next >= 0) {
          if (!v.over.length) this.enter(v);
          v.turn = this.curve(lane, this.lanes[v.next]);      // across the crossing, and a lane too short to stand on
          v.s = lane.len;
        }
        [x, y, hx, hy] = along(lane, Math.min(v.s, lane.len));
      }
      const n = Math.hypot(hx, hy) || 1, ease = Math.min(1, dt * 6);
      v.hx += (hx / n - v.hx) * ease; v.hy += (hy / n - v.hy) * ease;
      const m = Math.hypot(v.hx, v.hy) || 1;
      v.hx /= m; v.hy /= m; v.x = x + v.hy * v.side; v.y = y - v.hx * v.side;
      Life.place(v.e, v.x, v.y, this.levelAt(v.x, v.y, lane.low), (Math.atan2(v.hy, v.hx) * 180) / Math.PI);
      if (v.gone > 0) { const k = Math.max(0.01, 1 - v.gone * 2); v.e.setLocalScale(k, k, k); }
    }
  }

  private walk(dt: number, px: number, py: number) {
    for (let k = this.walkers.length - 1; k >= 0; k--) {
      const w = this.walkers[k];
      if (Math.hypot(w.x - px, w.y - py) > FAR_FOOT || (w.shut > 0 && Math.hypot(w.x - px, w.y - py) > 25)) { w.stand.destroy(); for (const e of w.poses) e.destroy(); this.walkers.splice(k, 1); continue; }
      if (w.dress > 0 && (w.dress -= dt) <= 0) this.redress(w);
      if ((w.look -= dt) <= 0) { w.look = 2; w.shut = this.closed(w.x, w.y) ? 1 : 0; }       // caught in a park at closing time: gone, once out of sight
      let path = this.paths[w.path];
      // the walker in the way: stand a moment, then go back the way one came
      const dx = px - w.x, dy = py - w.y, blocked = dx * w.hx + dy * w.hy > 0 && Math.hypot(dx, dy) < 1.1;
      if (blocked) { if ((w.held += dt) > 1.6) { w.held = 0; w.dir = -w.dir; } } else w.held = 0;
      const step = blocked ? 0 : w.speed * dt;
      w.s += step * w.dir; w.walked += step;
      if (w.s > path.len || w.s < 0) {
        const node = w.s < 0 ? path.a : path.b, [, , ox, oy] = along(path, w.s < 0 ? 0 : path.len), sign = w.dir;
        const options = (this.meeting[node] ?? []).filter((i) => i !== w.path && !this.shutPath(this.paths[i]));
        const to = pick(options, (i) => {
          const l = this.paths[i], d = along(l, l.a === node ? 0 : l.len), f = l.a === node ? 1 : -1;
          return (l.crossing ? 0.3 : 1) * (1.15 + (d[2] * f * ox + d[3] * f * oy) * sign);      // rather on than back, rather along than across
        });
        if (to === null) { w.dir = -w.dir; w.s = Math.min(Math.max(w.s, 0), path.len); }
        else { w.path = to; path = this.paths[to]; w.dir = path.a === node ? 1 : -1; w.s = w.dir > 0 ? 0 : path.len; }
      }
      w.crossing = path.crossing;
      const [x, y, hx, hy] = along(path, w.s), ease = Math.min(1, dt * 5);
      const off = w.side * path.room * w.dir, tx = x + hy * off, ty = y - hx * off;
      w.x += (tx - w.x) * ease; w.y += (ty - w.y) * ease;                 // round a corner, not through it
      w.hx += (hx * w.dir - w.hx) * ease; w.hy += (hy * w.dir - w.hy) * ease;
      // a stride: left foot forward, the right leg passing, right foot forward, the left passing
      const shown = blocked ? w.stand : w.poses[Math.floor(((w.walked / w.stride) % 1) * 4)];
      const bob = blocked ? 0 : 0.025 * Math.abs(Math.sin((w.walked / w.stride) * 2 * Math.PI));
      for (const e of w.poses) e.enabled = e === shown;
      w.stand.enabled = w.stand === shown;
      Life.place(shown, w.x, w.y, this.levelAt(w.x, w.y, path.low) + bob, (Math.atan2(w.hy, w.hx) * 180) / Math.PI);
    }
  }

  /** A vehicle stands where the walker is: the place beside it they are moved to, or null. */
  push(px: number, py: number, pz: number | null = null): [number, number] | null {
    for (const v of this.vehicles) {
      if (v.kind === 'bike') continue;
      // a car on a bridge overhead, or on the street over a lower quay, is not in the way of who walks below
      if (pz !== null && Math.abs(this.levelAt(v.x, v.y, this.lanes[v.lane].low) - pz) > 2.5) continue;
      const dx = px - v.x, dy = py - v.y, fore = dx * v.hx + dy * v.hy, left = dy * v.hx - dx * v.hy;
      const inX = v.half + 0.3 - Math.abs(fore), inY = v.wide + 0.3 - Math.abs(left);
      if (inX <= 0 || inY <= 0) continue;
      const along_ = inX < inY ? Math.sign(fore || 1) * inX : 0, across = inX < inY ? 0 : Math.sign(left || 1) * inY;
      return [px + v.hx * along_ - v.hy * across, py + v.hy * along_ + v.hx * across];
    }
    return null;
  }

  get state() {
    return { seated: this.seats.count, room: Math.round(this.room * 100) / 100, cars: this.count('car'), buses: this.count('bus'), bikes: this.count('bike'), walkers: this.walkers.length, wanted: this.wanted, lanes: this.lanes.length, paths: this.paths.length };
  }

  /** For the check: where everything is, and how fast. */
  get all() {
    return { seated: this.seats.all, vehicles: this.vehicles.map((v) => ({ id: v.id, kind: v.kind, wait: v.wait, turn: !!v.turn, next: v.next, left: this.lanes[v.lane].len - v.s, x: v.x, y: v.y, z: this.levelAt(v.x, v.y, this.lanes[v.lane].low), v: v.v, hx: v.hx, hy: v.hy, lane: v.lane, halt: v.halt })), walkers: this.walkers.map((w) => ({ x: w.x, y: w.y, z: this.levelAt(w.x, w.y, this.paths[w.path].low), crossing: w.crossing, name: w.name })) };
  }

  // ---- a trial of movement: ?walk=walker_a,child,... go to and fro along the row's line; ?drive=car_a,bus,... pass along
  // a line of their own (&dx= &dy= &dyaw=), one behind the other, and come round again
  private movers: { poses: pc.Entity[]; x: number; y: number; ux: number; uy: number; span: number; speed: number; s: number; dir: number; dz: number; walker: boolean }[] = [];

  async parade(names: string[], x: number, y: number, deg: number, span: number, walkers: boolean, dz: number) {
    const ux = Math.cos((deg * Math.PI) / 180), uy = Math.sin((deg * Math.PI) / 180);
    let k = 0;
    for (const name of names) {
      const poses = walkers ? await Promise.all(['1', 'p', '2', 'q'].map((n) => this.make(name + n))) : [await this.make(name)];
      const side = walkers ? ((k % 4) - 1.5) * 0.9 : 0;                      // walkers four abreast, each on a line of their own
      this.movers.push({ poses, x: x - uy * side, y: y + ux * side, ux, uy, span, dz, walker: walkers,
        speed: walkers ? 1.15 + 0.12 * (k % 4) : name.startsWith('cyclist') ? 4.6 : 7.5,
        s: walkers ? (k * 0.37 % 1) * span : -k * 19, dir: walkers && k % 2 ? -1 : 1 });
      k++;
    }
  }

  private parades(dt: number) {
    for (const m of this.movers) {
      m.s += m.speed * dt * m.dir;
      if (m.walker) { if (m.s > m.span) { m.s = m.span; m.dir = -1; } else if (m.s < 0) { m.s = 0; m.dir = 1; } }
      else if (m.s > m.span) m.s -= m.span + 40;
      const px = m.x + m.ux * m.s, py = m.y + m.uy * m.s;
      const face = (Math.atan2(m.uy * m.dir, m.ux * m.dir) * 180) / Math.PI;
      // a step is 0.7 m: left foot forward, the right leg passing, right foot forward, the left passing
      const phase = m.walker ? Math.floor((((m.s / 1.4) % 1) + 1) % 1 * 4) : 0;
      const shown = m.walker ? phase : 0;
      const bob = m.walker ? 0.025 * Math.abs(Math.sin((m.s / 0.7) * Math.PI)) : 0;
      m.poses.forEach((e, i) => { e.enabled = i === shown; });
      Life.place(m.poses[shown], px, py, this.levelAt(px, py) + m.dz + bob, face);
    }
  }

  /** The models named, in a row. */
  async show(names: string[], x: number, y: number, deg: number, gap: number, face: number, dz: number) {
    const ux = Math.cos((deg * Math.PI) / 180), uy = Math.sin((deg * Math.PI) / 180);
    let s = 0;
    for (const name of names) {
      const m = this.models[name];
      if (!m) { console.error('no such model', name); continue; }
      const along = Math.abs(Math.cos(((face - deg) * Math.PI) / 180)) * m.length + gap;
      const px = x + ux * (s + along / 2), py = y + uy * (s + along / 2);
      Life.place(await this.make(name), px, py, this.levelAt(px, py) + dz, face);
      s += along;
    }
  }
}
