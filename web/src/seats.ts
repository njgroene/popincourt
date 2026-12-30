// Seats come from the very chairs the export drew. z is the chair top, facing is degrees from east.
// A negative hours row is a bench, zero a terrace always out. Side points towards the other person
// on a bench, or towards the little table (+1 left, -1 right, 0 straight ahead).
import type * as pc from 'playcanvas';
import { clock } from './clock';

type Seat = [x: number, y: number, z: number, facing: number, row: number, covered: number, side: number];
type Guest = { entity: pc.Entity; name: string; cold: boolean; facing: number; phase: number };
const LIMIT = 48, REACH = 55;
const TERRACE = [.32,.16,.09,.04,.02,.02,.05,.11,.21,.24,.25,.37,.79,.93,.68,.39,.42,.55,.78,.96,.91,.84,.69,.52];

function lot(x: number, y: number, seed: number) {
  let n = Math.imul(Math.round(x * 100), 73856093) ^ Math.imul(Math.round(y * 100), 19349663) ^ Math.imul(seed, 83492791);
  n = Math.imul(n ^ (n >>> 16), 0x45d9f3b);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

export class Seats {
  private cells = new Map<number, Seat[]>();
  private guests = new Map<Seat, Guest>();
  private tick = 0;
  private time = 0;
  private key(x: number, y: number) { return Math.floor(x / REACH) * 100003 + Math.floor(y / REACH); }

  constructor(private make: (name: string) => pc.Entity | null) {}

  load(rows: Seat[]) {
    for (const seat of rows) {
      const k = this.key(seat[0], seat[1]);
      if (!this.cells.has(k)) this.cells.set(k, []);
      this.cells.get(k)!.push(seat);
    }
  }

  update(dt: number, px: number, py: number, yaw: number, fresh: boolean, room: number, traffic: number,
         weather: string, winter: boolean, open: (row: number) => boolean, closed: (x: number, y: number) => boolean) {
    if (!this.cells.size) return;
    this.time += dt;
    // A small turn on the seat, then a long pause. No skeleton or extra mesh for a movement.
    for (const [[x, y], g] of this.guests) {
      if ((x - px) ** 2 + (y - py) ** 2 > 15 ** 2) continue;
      const t = (this.time + g.phase) % 13;
      g.entity.setEulerAngles(0, g.facing + (t < 4 ? 3 * (1 - Math.cos(t * Math.PI / 2)) : 0), 0);
    }
    // A chair goes in with its café, even if the walker is looking straight at it.
    for (const [seat, g] of this.guests) {
      if (!open(seat[4]) || closed(seat[0], seat[1])) { g.entity.destroy(); this.guests.delete(seat); }
    }
    if ((this.tick -= dt) > 0) return;
    this.tick = .35;
    const { minutes, day } = clock.now(), h = Math.floor(minutes / 60), part = minutes % 60 / 60;
    const cafe = TERRACE[h] * (1 - part) + TERRACE[(h + 1) % 24] * part;
    const bench = h < 7 || h >= 22 ? .035 : h < 10 || h >= 19 ? .22 : .54;
    const wet = weather !== 'clear', scale = (winter ? .62 : 1) * (.84 + .16 * traffic);
    const candidates: { seat: Seat; d: number; locked: boolean }[] = [];
    const east = -Math.sin(yaw), north = Math.cos(yaw);
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const cell = this.cells.get(this.key(px + i * REACH, py + j * REACH));
      if (!cell) continue;
      for (const seat of cell) {
        const [x, y, , , row, cover] = seat, dx = x - px, dy = y - py, d = Math.hypot(dx, dy);
        if (d > REACH || !open(row) || closed(x, y)) continue;
        // Hold both an occupied chair and an empty one while they are close and in view.
        const locked = !fresh && d < 28 && (d < 1 || dx * east + dy * north > .25 * d);
        const chance = (row < 0 ? bench : cafe) * scale * (wet ? cover ? .46 : .055 : 1);
        if (locked ? this.guests.has(seat) : lot(x, y, day * 12 + Math.floor(h / 2)) < chance)
          candidates.push({ seat, d, locked });
      }
    }
    candidates.sort((a, b) => Number(b.locked) - Number(a.locked) || a.d - b.d);
    const budget = Math.round(LIMIT * room);
    const keep = new Map(candidates.filter((c, i) => c.locked || i < budget).map((c) => [c.seat, c.locked]));
    const cold = winter || wet;
    for (const [seat, g] of this.guests) {
      if (!keep.has(seat) || (!keep.get(seat) && g.cold !== cold)) { g.entity.destroy(); this.guests.delete(seat); }
    }
    for (const seat of keep.keys()) {
      if (this.guests.has(seat)) continue;
      const [x, y, z, face, row, , side] = seat, style = lot(x, y, day + 53);
      let pose = row >= 0 && side && style > .74 ? (side > 0 ? 6 : 7) : Math.floor(lot(x, y, 81) * (row < 0 ? 5 : 6));
      // Avoid identical neighbours, especially two cups held at exactly the same angle.
      const offset = cold ? 8 : 0;
      const nearby = new Set<string>();
      for (const [[a, b], other] of this.guests) if (Math.hypot(a - x, b - y) < 2.2) nearby.add(other.name);
      for (let k = 0; k < 5 && nearby.has('seated' + (pose + offset)); k++) pose = (pose + 1) % (row < 0 ? 5 : 6);
      const name = 'seated' + (pose + offset), entity = this.make(name);
      if (!entity) continue;
      const facing = face + (row < 0 ? side * (9 + style * 14) : (style - .5) * 9);
      entity.setPosition(x, z, -y);
      entity.setEulerAngles(0, facing, 0);
      this.guests.set(seat, { entity, name, cold, facing, phase: style * 13 });
    }
  }

  get count() { return this.guests.size; }
  get all() { return Array.from(this.guests, ([[x, y, z, , row], g]) => ({ x, y, z, row, name: g.name })); }
}
