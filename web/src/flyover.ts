// A scripted camera flight over the test area (?fly=1): down the boulevard over the trees, across the roofs,
// low along the shopfronts of rue Popincourt, and up again. Positions are in the local frame (x east,
// y north, z above the ground at Richard-Lenoir, metres).

type Key = [t: number, x: number, y: number, z: number, tx: number, ty: number, tz: number];

const KEYS: Key[] = [
  [0, -300, -640, 95, -215, -520, 0],      // high over the south-west, the boulevard ahead
  [7, -190, -470, 70, -120, -360, 0],
  [13, -85, -270, 36, -45, -185, 0],       // down to the crowns of the boulevard's trees
  [19, 5, -40, 27, 25, 40, 0],             // past the Richard-Lenoir entrances
  [24, 45, 105, 36, 115, 142, 0],          // bank east
  [29, 150, 135, 58, 272, 104, 22],        // over the roofs, the church of Saint-Ambroise ahead
  [33, 232, 70, 26, 256, -10, 4],          // drop into rue Popincourt
  [37, 254, -5, 8, 276, -83, 4],           // low, at first-floor height, past the shopfronts
  [42, 276, -83, 7, 312, -158, 4],
  [46, 312, -158, 9, 340, -218, 6],
  [51, 300, -130, 40, 335, -205, 4],       // and back out the way it came, rising: the street falls away
  [57, 262, -45, 90, 325, -170, 0],
  [61, 240, 10, 110, 318, -150, 0],
];

export const FLY_DURATION = KEYS[KEYS.length - 1][0];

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
