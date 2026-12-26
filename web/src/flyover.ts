// A scripted camera flight over the area (?fly=1), through keyframes [seconds, x, y, z, look-at x, y, z]
// in the local frame (x east, y north, z above the ground at the origin, metres).

type Key = [t: number, x: number, y: number, z: number, tx: number, ty: number, tz: number];

let KEYS: Key[] = [];
export let FLY_DURATION = 0;

/** The flight is part of the area's data (flyover.json, from `flyover` in its config). False if it has none. */
export function setFlyKeys(keys: Key[]): boolean {
  if (!Array.isArray(keys) || keys.length < 2) return false;
  KEYS = keys;
  FLY_DURATION = KEYS[KEYS.length - 1][0];
  return true;
}

export type Pose = { x: number; y: number; z: number; yaw: number; pitch: number; roll: number; ax: number; ay: number };

function sample(t: number): number[] {
  t = Math.max(0, Math.min(FLY_DURATION, t));
  let i = 0;
  while (i < KEYS.length - 2 && KEYS[i + 1][0] <= t) i++;
  const k0 = KEYS[Math.max(i - 1, 0)], k1 = KEYS[i], k2 = KEYS[i + 1], k3 = KEYS[Math.min(i + 2, KEYS.length - 1)];
  const h = k2[0] - k1[0], s = (t - k1[0]) / h;
  const s2 = s * s, s3 = s2 * s;
  const out: number[] = [];
  for (let c = 1; c < 7; c++) {
    // cubic Hermite through the keys, tangents from the neighbours (zero at the two ends: the flight eases in and out)
    const m1 = i === 0 ? 0 : (k2[c] - k0[c]) / (k2[0] - k0[0]);
    const m2 = i + 2 > KEYS.length - 1 ? 0 : (k3[c] - k1[c]) / (k3[0] - k1[0]);
    out.push((2 * s3 - 3 * s2 + 1) * k1[c] + (s3 - 2 * s2 + s) * h * m1 + (-2 * s3 + 3 * s2) * k2[c] + (s3 - s2) * h * m2);
  }
  return out;
}

function heading(p: number[]): number {
  return Math.atan2(-(p[3] - p[0]), p[4] - p[1]);   // 0 = north, positive towards west
}

export function flyPose(t: number): Pose {
  const p = sample(t);
  const dx = p[3] - p[0], dy = p[4] - p[1], dz = p[5] - p[2];
  const yaw = heading(p);
  // lean into the turn a little
  let rate = heading(sample(t + 0.25)) - heading(sample(t - 0.25));
  rate = Math.atan2(Math.sin(rate), Math.cos(rate)) / 0.5;
  const roll = Math.max(-0.16, Math.min(0.16, rate * 0.35));
  const n = Math.hypot(dx, dy) || 1;
  // cells are streamed around a point ahead of the camera, where it is looking
  const ahead = Math.min(n, 110);
  return { x: p[0], y: p[1], z: p[2], yaw, pitch: Math.atan2(dz, n), roll, ax: p[0] + (dx / n) * ahead, ay: p[1] + (dy / n) * ahead };
}
