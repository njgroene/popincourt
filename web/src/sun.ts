// The sun: where it stands over Paris, and what it leaves in shadow.
//
// The pipeline ships one picture of the area from above, the height of the ground and of every roof on a
// 2 m grid (shade.png, pipeline/shade.py), and the trees. From it, for one position of the sun, two maps
// are made here, as cheap to read in the shader as the lamp light is at night:
//   - for every 2 m, the height below which one stands in a building's shadow: one sweep over the picture,
//     away from the sun, each pixel taking what the pixel before it on the same ray hands on, lowered by
//     the sun's slope
//   - the trees' shadows on the ground: a soft blot per tree, thrown as far as the crown is high
// Nothing is traced per pixel and no shadow map is rendered.
import * as pc from 'playcanvas';

const RAD = Math.PI / 180;

/** Where the sun stands: azimuth from north through east, and elevation, in radians. Good to a fraction of a degree. */
export function sunAt(date: Date, lat = 48.86, lon = 2.35): { az: number; el: number } {
  const d = (date.getTime() - Date.UTC(2000, 0, 1, 12)) / 86400000;          // days since noon on 1 January 2000
  const g = (357.529 + 0.98560028 * d) * RAD;                                 // the sun's mean anomaly
  const l = (280.459 + 0.98564736 * d + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * RAD;   // its place on the ecliptic
  const e = (23.439 - 0.00000036 * d) * RAD;
  const ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l)), dec = Math.asin(Math.sin(e) * Math.sin(l));
  const ha = ((18.697374558 + 24.06570982441908 * d) * 15 + lon) * RAD - ra;  // how far past the meridian
  const p = lat * RAD;
  const el = Math.asin(Math.sin(p) * Math.sin(dec) + Math.cos(p) * Math.cos(dec) * Math.cos(ha));
  const az = Math.atan2(-Math.sin(ha) * Math.cos(dec), Math.sin(dec) * Math.cos(p) - Math.cos(dec) * Math.sin(p) * Math.cos(ha));
  return { az: (az + 2 * Math.PI) % (2 * Math.PI), el };
}

/** The direction to the sun in the viewer's frame: X east, Y up, Z south. */
export function sunDir(az: number, el: number): [number, number, number] {
  return [Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)];
}

// 32-bit floats to the 16-bit ones the texture holds
const BASE = new Uint16Array(512), SHIFT = new Uint8Array(512);
for (let i = 0; i < 256; i++) {
  const e = i - 127;
  const [b, s] = e < -24 ? [0, 24] : e < -14 ? [0x0400 >> (-e - 14), -e - 1] : e <= 15 ? [(e + 15) << 10, 13] : e < 128 ? [0x7c00, 24] : [0x7c00, 13];
  BASE[i] = b; BASE[i | 256] = b | 0x8000; SHIFT[i] = SHIFT[i | 256] = s;
}

interface Facts { x0: number; y1: number; res: number; nx: number; ny: number; z0: number; step: number; trees: number[][] }

export class Shade {
  ready = false;
  ms = 0;   // how long the last redraw of the shadows took
  private facts: Facts | null = null;
  private top: Float32Array | null = null;     // height of the ground or the roof, per pixel, north first
  private under: Float32Array | null = null;   // the height below which a pixel is in shadow
  private carry: Float32Array | null = null;
  private tex: pc.Texture | null = null;
  private trees: pc.Texture | null = null;
  private canvas: HTMLCanvasElement | null = null;
  private at = { az: NaN, el: NaN, leaves: NaN };
  private loading: Promise<void> | null = null;

  constructor(private device: pc.GraphicsDevice, private factsUrl: string, private pictureUrl: string) {
    const none = new pc.Texture(device, { name: 'no-shade', width: 1, height: 1, format: pc.PIXELFORMAT_R8, mipmaps: false, levels: [new Uint8Array(1)] });
    device.scope.resolve('uShade').setValue(none);
    device.scope.resolve('uTreeShade').setValue(none);
    device.scope.resolve('uShadeBox').setValue([0, 0, 0, 0]);
    device.scope.resolve('uShear').setValue([0, 0, 0, 0]);
  }

  /** Fetch the picture, once. An area built before this step has none, and keeps its even light. */
  load(): Promise<void> {
    return this.loading ??= (async () => {
      const facts: Facts = await fetch(this.factsUrl).then((r) => (r.ok ? r.json() : Promise.reject(new Error('no shade'))));
      const img = new Image();
      img.src = this.pictureUrl;
      await img.decode();
      const { nx, ny } = facts;
      const cv = document.createElement('canvas'); cv.width = nx; cv.height = ny;
      const c = cv.getContext('2d', { willReadFrequently: true })!;
      c.drawImage(img, 0, 0);
      const px = c.getImageData(0, 0, nx, ny).data;
      const top = this.top = new Float32Array(nx * ny);
      for (let i = 0; i < top.length; i++) top[i] = facts.z0 + px[i * 4] * facts.step;
      this.under = new Float32Array(nx * ny);
      this.carry = new Float32Array(nx * ny);
      const opts = { width: nx, height: ny, mipmaps: false, minFilter: pc.FILTER_LINEAR, magFilter: pc.FILTER_LINEAR, addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE };
      this.tex = new pc.Texture(this.device, { name: 'shade', format: pc.PIXELFORMAT_R16F, ...opts, addressU: pc.ADDRESS_REPEAT, addressV: pc.ADDRESS_REPEAT });
      this.trees = new pc.Texture(this.device, { name: 'tree-shade', format: pc.PIXELFORMAT_RGBA8, ...opts });
      this.canvas = cv;
      this.facts = facts;
      this.ready = true;
    })();
  }

  /** How far the sun has moved from the position the maps were made for, in radians (Infinity before the first). */
  off(az: number, el: number): number {
    if (Number.isNaN(this.at.az)) return Infinity;
    const a = sunDir(az, el), b = sunDir(this.at.az, this.at.el);
    return Math.acos(Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]));
  }

  /** Make the two maps for this sun and hand them to the shaders. `leaves`: how much of a crown's shadow there is (bare trees: little). */
  cast(az: number, el: number, leaves: number) {
    const f = this.facts;
    if (!f || !this.top || !this.under || !this.carry || !this.tex || !this.trees || !this.canvas) return;
    if (this.off(az, el) < 1e-4 && leaves === this.at.leaves) return;
    this.at = { az, el, leaves };
    const began = performance.now();
    el = Math.max(el, 2 * RAD);
    const { nx, ny, res } = f, top = this.top, under = this.under, carry = this.carry;
    const sx = Math.sin(az), sz = -Math.cos(az), tan = Math.tan(el);   // towards the sun, in columns and rows
    // ---- buildings: walk away from the sun, a column (or a row) at a time. Each column is kept shifted by
    // as much as the sun's rays have moved sideways by then, so that a ray stays in one row of the map all
    // the way: nothing is blurred from step to step, and the shader reads between two columns along the ray.
    const wide = Math.abs(sx) >= Math.abs(sz);
    const n = wide ? nx : ny, m = wide ? ny : nx, sn = wide ? 1 : nx, sm = wide ? nx : 1;   // strides along and across the walk
    const dir = (wide ? sx : sz) > 0 ? 1 : -1, slope = (wide ? sz : sx) / Math.abs(wide ? sx : sz);
    const lean = slope * dir;                                    // rows a ray gains per column
    const drop = res * Math.sqrt(1 + slope * slope) * tan;
    for (let i = dir > 0 ? n - 1 : 0; i >= 0 && i < n; i -= dir) {
      const here = i * sn, up = (i + dir) * sn, edge = i + dir < 0 || i + dir >= n;
      const a = lean * i, b = lean * (i + dir), shift = Math.floor(a), t = a - shift;
      for (let q = 0; q < m; q++) {
        let j0 = (q + shift) % m; if (j0 < 0) j0 += m;
        const j1 = j0 + 1 < m ? j0 + 1 : j0, k = here + q * sm;
        const h = top[here + j0 * sm] * (1 - t) + top[here + j1 * sm] * t;
        // a ray that has only just come in over the side of the picture brings no shadow with it
        const v = edge || Math.floor((q + a) / m) !== Math.floor((q + b) / m) ? -500 : carry[up + q * sm] - drop;
        under[k] = v;
        carry[k] = v > h ? v : h;
      }
    }
    const bits = new Uint32Array(under.buffer), half = this.tex.lock() as Uint16Array;
    for (let i = 0; i < bits.length; i++) { const b = bits[i], e = (b >>> 23) & 0x1ff; half[i] = BASE[e] + ((b & 0x007fffff) >> SHIFT[e]); }
    this.tex.unlock();
    // ---- trees: a blot per crown, thrown away from the sun by the height of the crown's middle
    const c = this.canvas.getContext('2d')!;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = 'source-over';
    c.fillStyle = '#000'; c.fillRect(0, 0, nx, ny);
    c.globalCompositeOperation = 'lighten';
    const g = c.createRadialGradient(0, 0, 0, 0, 0, 1);
    const tone = Math.round(255 * leaves);
    g.addColorStop(0, `rgb(${tone},${tone},${tone})`); g.addColorStop(0.55, `rgb(${Math.round(tone * 0.85)},${Math.round(tone * 0.85)},${Math.round(tone * 0.85)})`); g.addColorStop(1, 'rgb(0,0,0)');
    c.fillStyle = g;
    for (const [x, y, r, mid, hh] of f.trees) {
      const reach = Math.min(mid / 10 / tan, 90), long = Math.min(Math.hypot(r / 10, hh / 10 / tan), r / 2), across = r / 10 / res;
      const cx = (x / 10 - f.x0 - sx * reach) / res, cy = (f.y1 - y / 10 - sz * reach) / res;
      c.setTransform(long / res * sx, long / res * sz, -across * sz, across * sx, cx, cy);
      c.beginPath(); c.arc(0, 0, 1, 0, 2 * Math.PI); c.fill();
    }
    this.trees.setSource(this.canvas);
    const s = this.device.scope;
    s.resolve('uShade').setValue(this.tex);
    s.resolve('uTreeShade').setValue(this.trees);
    s.resolve('uShadeBox').setValue([f.x0, -f.y1, 1 / (nx * res), 1 / (ny * res)]);
    this.ms = performance.now() - began;
    s.resolve('uShear').setValue(wide ? [0, lean * nx / ny, 0, 0.5 * lean / ny] : [lean * ny / nx, 0, 0.5 * lean / nx, 0]);
  }
}
