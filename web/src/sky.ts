// The hour, the weather and the season. "Paris now", the default, takes the hour from the clock and the
// weather from Open-Meteo; or a choice of three times of day, three kinds of weather and three states of
// the trees. Everything is a handful of numbers handed to the two shaders in look.ts. By day it also keeps
// the sun (sun.ts): where it stands, and the shadows drawn for that position.
import * as pc from 'playcanvas';
import { Shade, sunAt, sunDir } from './sun';

export type Hour = 'day' | 'dusk' | 'night';
export type Weather = 'clear' | 'rain' | 'snow';
export type Trees = 'green' | 'autumn' | 'bare';
interface Choice { live: boolean; hour: Hour; weather: Weather; trees: Trees }

const HOURS: Hour[] = ['day', 'dusk', 'night'], WEATHERS: Weather[] = ['clear', 'rain', 'snow'], TREES: Trees[] = ['green', 'autumn', 'bare'];
const WORDS: Record<string, string> = { day: 'Day', dusk: 'Dusk', night: 'Night', clear: 'Clear', rain: 'Rain', snow: 'Snow', green: 'Green', autumn: 'Autumn', bare: 'Bare' };
const KEY = 'popincourt-sky';
// Paris, to two decimals: the same for every visitor and every area
const FORECAST = 'https://api.open-meteo.com/v1/forecast?latitude=48.86&longitude=2.35&current=weather_code,temperature_2m,snow_depth,cloud_cover&daily=sunrise,sunset&timezone=Europe%2FParis&forecast_days=1';
const LIGHT_RES = 2;   // metres per pixel of the lamp-light map
// The moon stands in the south-south-west, a third of the way up (X east, Y up, Z south). Its place is not
// worked out from the date; its phase is, for "Paris now". A chosen night has a young crescent.
const MOON = [-0.36, 0.56, 0.75], CRESCENT = 0.13;

/** The moon's phase now: 0 new, 0.25 first quarter, 0.5 full. From the new moon of 6 January 2000. */
function moonPhase(): number {
  const days = (Date.now() - Date.UTC(2000, 0, 6, 18, 14)) / 86400000;
  return ((days % 29.530588853) + 29.530588853) % 29.530588853 / 29.530588853;
}

// Where the sun stands for a chosen day and a chosen dusk (azimuth from north through east, elevation):
// a mid-afternoon in the south-west, and a low sun in the west-north-west. "Paris now" works it out.
const RAD = Math.PI / 180;
const SUNS = { day: { az: 222 * RAD, el: 40 * RAD }, dusk: { az: 292 * RAD, el: 7 * RAD } };
const FAIR = 0.3;          // the clouds of a chosen clear sky
const BLUE = [0.74, 0.86, 0.98];   // the wash of a fair day's sky overhead; under a lid of cloud, rain or snow it stays paper
const TURN = 3 * RAD;      // a sun that jumps further than this fades its shadows out and in again
const FOLLOW = 0.8 * RAD;  // and one that creeps has them redrawn each time it has moved this far

// ambient r g b, low sky r g b, high sky r g b, glow, stars and moon, sun, the wash of sunlight r g b:
// at day, dusk and night
const KEYS = [
  [1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 0.0, 0.0, 1.00, 1.00, 0.985, 0.945],
  [0.84, 0.72, 0.74, 1.00, 0.80, 0.60, 0.66, 0.66, 0.86, 0.7, 0.0, 0.85, 1.00, 0.870, 0.680],
  [0.36, 0.42, 0.62, 0.33, 0.38, 0.58, 0.17, 0.21, 0.40, 1.0, 1.0, 0.00, 1.00, 1.000, 1.000],
];
// the numbers the shaders take: 0-2 ambient, 3-5 low sky, 6-8 high sky, 9 glow, 10 stars and moon,
// 11 autumn, 12 bare, 13 snow lying, 14 wet, 15 rain falling, 16 snow falling, 17 sun (how strong its
// shadows are), 18-20 the wash of sunlight, 21 drifting clouds
const N = 22;

/** `night` runs 0 (day) through 0.5 (dusk) to 1; `cloud` is how much of the sky is covered: single clouds up to
 *  about half, an even grey lid from there to 1. */
function numbers(night: number, weather: Weather, cloud: number, trees: Trees, lying: boolean): Float32Array {
  const out = new Float32Array(N), k = Math.min(1.999, Math.max(0, night) * 2), i = Math.floor(k), t = k - i;
  for (let j = 0; j < 15; j++) out[j < 11 ? j : j + 6] = KEYS[i][j] + (KEYS[i + 1][j] - KEYS[i][j]) * t;
  const dim = (a: number, b: number, tint: number[]) => { for (let j = 0; j < 3; j++) { out[j] *= tint[j] * a; out[3 + j] *= tint[j] * b; out[6 + j] *= tint[j] * b * 0.94; } };
  const lid = Math.min(1, Math.max(0, (cloud - 0.55) / 0.4));
  const fair = weather === 'clear' && i === 0 ? (1 - lid) * (1 - t) : 0;
  for (let j = 0; j < 3; j++) out[6 + j] *= 1 - (1 - BLUE[j]) * fair;
  if (weather === 'rain') { dim(0.90, 0.86, [0.95, 0.97, 1.0]); out[14] = out[15] = 1; out[10] = out[17] = 0; }
  else if (weather === 'snow') { dim(0.97, 0.90, [0.97, 0.98, 1.0]); out[16] = 1; out[10] = out[17] = 0; }
  else { dim(1 - 0.06 * lid, 1 - 0.12 * lid, [1 - 0.03 * lid, 1 - 0.02 * lid, 1.0]); out[10] *= 1 - cloud; out[17] *= 1 - lid; out[21] = cloud * (1 - lid); }
  if (weather === 'snow' || lying) out[13] = 1;
  out[11] = trees === 'autumn' ? 1 : 0;
  out[12] = trees === 'bare' ? 1 : 0;
  return out;
}

interface Live { night: number; weather: Weather; cloud: number; trees: Trees; lying: boolean; text: string }

function parisClock(): { minutes: number; month: number; text: string } {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', hour: '2-digit', minute: '2-digit', month: 'numeric', hour12: false })
    .formatToParts(new Date()).map((x) => [x.type, x.value]));
  return { minutes: (Number(p.hour) % 24) * 60 + Number(p.minute), month: Number(p.month), text: `${p.hour}:${p.minute}` };
}

/** 0 by day, 0.5 as the sun crosses the horizon, 1 from fifty minutes after sunset to fifty before sunrise. */
function nightAt(m: number, rise: number, set: number): number {
  const ramp = (after: number) => (after < -40 ? 0 : after < 0 ? 0.5 * (after + 40) / 40 : after < 50 ? 0.5 + 0.5 * after / 50 : 1);
  return m < (rise + set) / 2 ? ramp(rise - m) : ramp(m - set);
}

async function paris(): Promise<Live> {
  const c = parisClock();
  const trees: Trees = c.month >= 4 && c.month <= 9 ? 'green' : c.month >= 10 && c.month <= 11 ? 'autumn' : 'bare';
  const hm = (s: string) => Number(s.slice(11, 13)) * 60 + Number(s.slice(14, 16));
  try {
    const r = await fetch(FORECAST).then((x) => (x.ok ? x.json() : Promise.reject(new Error(String(x.status)))));
    const code: number = r.current.weather_code, temp = Math.round(r.current.temperature_2m);
    const snow = (code >= 71 && code <= 77) || code === 85 || code === 86;
    const rain = (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95;
    const word = code === 0 ? 'clear' : code <= 2 ? 'some cloud' : code === 3 ? 'overcast' : code <= 48 ? 'fog' : snow ? 'snow' : code >= 95 ? 'thunderstorm' : code <= 57 ? 'drizzle' : 'rain';
    return {
      night: nightAt(c.minutes, hm(r.daily.sunrise[0]), hm(r.daily.sunset[0])), weather: snow ? 'snow' : rain ? 'rain' : 'clear',
      cloud: code === 45 || code === 48 ? 1 : typeof r.current.cloud_cover === 'number' ? r.current.cloud_cover / 100 : code === 2 ? 0.5 : code === 3 ? 1 : 0, trees, lying: (r.current.snow_depth ?? 0) > 0.01,
      text: `${c.text} in Paris · ${word} · ${temp}°`,
    };
  } catch {
    // no answer: the hour still follows the clock, with the sun up from eight to six
    return { night: nightAt(c.minutes, 8 * 60, 18 * 60), weather: 'clear', cloud: 0, trees, lying: false, text: `${c.text} in Paris · weather not available` };
  }
}

export class Sky {
  private choice: Choice = { live: false, hour: 'day', weather: 'clear', trees: 'green' };
  private live: Live | null = null;
  private now: Float32Array = numbers(0, 'clear', FAIR, 'green', false);
  private drift = Math.random();
  private goal: Float32Array = this.now.slice();
  private time = 0;
  private rot = new Float32Array(9);
  private shade: Shade;
  private sun = { ...SUNS.day };   // where the shadows now drawn have the sun
  private sunShown = 0;            // how strong they are on screen
  private sunClock = 0;
  private liveSun = { ...SUNS.day };
  private leaves = 1;
  private lights: Promise<void> | null = null;
  private box: HTMLElement | null = null;
  private scope: pc.GraphicsDevice['scope'];
  /** Called with the text to add to the attribution line, or '' */
  onCredit: (text: string) => void = () => {};

  /** `lampsUrl`: where the lights are listed, each [x, y, height] in decimetres. `ask`: ?sky=night-rain-autumn or ?sky=now */
  constructor(private device: pc.GraphicsDevice, private camera: pc.Entity, private lampsUrl: string, shadeUrl: string, ask: string | null, ui: boolean) {
    this.scope = device.scope;
    this.shade = new Shade(device, shadeUrl.replace('*', 'json'), shadeUrl.replace('*', 'png'));
    const dark = new pc.Texture(device, { name: 'no-lights', width: 1, height: 1, format: pc.PIXELFORMAT_R8, mipmaps: false, levels: [new Uint8Array(1)] });
    this.scope.resolve('uLights').setValue(dark);
    this.scope.resolve('uLightBox').setValue([0, 0, 0, 0]);
    // a first visit sees Paris as it is now; a picture taken by a script (no menu) is a clear day unless it says otherwise
    let saved: Partial<Choice> = { live: ui };
    try { if (ui) saved = { ...saved, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') }; } catch { /* storage is closed */ }
    if (ask !== null) {
      saved = { live: false };
      for (const w of ask.toLowerCase().split(/[^a-z]+/)) {
        if (w === 'now') saved.live = true;
        if ((HOURS as string[]).includes(w)) saved.hour = w as Hour;
        if ((WEATHERS as string[]).includes(w)) saved.weather = w as Weather;
        if ((TREES as string[]).includes(w)) saved.trees = w as Trees;
      }
      if (saved.weather === 'snow' && !saved.trees) saved.trees = 'bare';
    }
    this.choice = {
      live: saved.live === true, hour: HOURS.includes(saved.hour as Hour) ? saved.hour as Hour : 'day',
      weather: WEATHERS.includes(saved.weather as Weather) ? saved.weather as Weather : 'clear', trees: TREES.includes(saved.trees as Trees) ? saved.trees as Trees : 'green',
    };
    if (ui) this.menu();
    this.apply(false);
    this.now.set(this.goal);   // the first frame is already the chosen sky
    setInterval(() => { if (this.choice.live) this.refresh(); }, 10 * 60 * 1000);
  }

  private apply(save = true) {
    const c = this.choice;
    if (save) { try { localStorage.setItem(KEY, JSON.stringify(c)); } catch { /* storage is closed */ } }
    if (c.live && !this.live) { this.refresh(); }
    const l = c.live ? this.live : null;
    this.goal = l ? numbers(l.night, l.weather, l.cloud, l.trees, l.lying)
      : numbers(c.live ? 0 : HOURS.indexOf(c.hour) / 2, c.live ? 'clear' : c.weather, FAIR, c.live ? 'green' : c.trees, false);
    if (this.goal[9] > 0 && !this.lights) this.lights = this.lightMap().catch(() => {});
    if (this.goal[17] > 0) this.shade.load().catch(() => {});
    this.onCredit(c.live ? ' · Weather: Open-Meteo' : '');
    this.paint();
  }

  private refresh() {
    paris().then((l) => { this.live = l; if (this.choice.live) this.apply(false); });
  }

  /** Lamp light seen from above: a soft disc under every light, wider under a taller mast. */
  private async lightMap() {
    const lamps: number[][] = await fetch(this.lampsUrl).then((r) => (r.ok ? r.json() : []));
    if (!lamps.length) return;
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const [x, y] of lamps) { x0 = Math.min(x0, x / 10); x1 = Math.max(x1, x / 10); z0 = Math.min(z0, -y / 10); z1 = Math.max(z1, -y / 10); }
    x0 -= 30; z0 -= 30; x1 += 30; z1 += 30;
    const w = Math.ceil((x1 - x0) / LIGHT_RES), h = Math.ceil((z1 - z0) / LIGHT_RES);
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const c = cv.getContext('2d', { willReadFrequently: true })!;
    c.fillStyle = '#000'; c.fillRect(0, 0, w, h);
    c.globalCompositeOperation = 'lighter';
    for (const [x, y, hd] of lamps) {
      const px = (x / 10 - x0) / LIGHT_RES, pz = (-y / 10 - z0) / LIGHT_RES, r = Math.min(17, Math.max(8, hd / 10 * 1.9)) / LIGHT_RES;
      const g = c.createRadialGradient(px, pz, 0, px, pz, r);
      g.addColorStop(0, 'rgba(255,255,255,0.92)'); g.addColorStop(0.35, 'rgba(255,255,255,0.55)'); g.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = g; c.fillRect(px - r, pz - r, 2 * r, 2 * r);
    }
    const rgba = c.getImageData(0, 0, w, h).data, red = new Uint8Array(w * h);
    for (let i = 0; i < red.length; i++) red[i] = rgba[i * 4];
    const tex = new pc.Texture(this.device, {
      name: 'lamp-light', width: w, height: h, format: pc.PIXELFORMAT_R8, mipmaps: false, levels: [red],
      minFilter: pc.FILTER_LINEAR, magFilter: pc.FILTER_LINEAR, addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE,
    });
    this.scope.resolve('uLights').setValue(tex);
    this.scope.resolve('uLightBox').setValue([x0, z0, 1 / (w * LIGHT_RES), 1 / (h * LIGHT_RES)]);
  }

  /** For the readout and the tests: where the shadows have the sun (degrees), how strong they are, how long they took to draw. */
  get sunState() {
    return { az: Math.round(this.sun.az / RAD * 10) / 10, el: Math.round(this.sun.el / RAD * 10) / 10, shown: Math.round(this.sunShown * 100) / 100, ms: Math.round(this.shade.ms) };
  }

  /** Once a frame: ease towards the chosen sky and hand the numbers to the shaders. */
  update(dt: number) {
    this.time = (this.time + dt) % 600;
    const k = 1 - Math.exp(-dt * 1.6), n = this.now, g = this.goal;
    for (let i = 0; i < N; i++) n[i] += (g[i] - n[i]) * k;
    const s = this.scope;
    s.resolve('uAmbient').setValue([n[0], n[1], n[2]]);
    s.resolve('uSkyLow').setValue([n[3], n[4], n[5]]);
    s.resolve('uSkyHigh').setValue([n[6], n[7], n[8]]);
    s.resolve('uSkyRef').setValue([0, 1, 2].map((j) => Math.min(1, (n[3 + j] + n[6 + j]) / 2 / Math.max(0.05, n[j]))));
    s.resolve('uGlow').setValue(n[9] < 0.003 ? 0 : n[9]);
    s.resolve('uSeason').setValue([n[11], g[12], n[13], n[14]]);   // twigs are cut out, not faded: they switch at once
    s.resolve('uFx').setValue([n[15], n[16], n[10] < 0.003 ? 0 : n[10], this.time]);
    const w = this.camera.getWorldTransform().data;
    this.rot.set([w[0], w[1], w[2], w[4], w[5], w[6], w[8], w[9], w[10]]);
    s.resolve('uCamRot').setValue(this.rot);
    s.resolve('uMoon').setValue([...MOON, this.choice.live ? moonPhase() : CRESCENT]);
    this.drift = (this.drift + dt * 0.0035) % 1;
    s.resolve('uCloud').setValue([n[21] < 0.003 ? 0 : n[21], 2 * this.drift, this.drift]);
    this.daylight(dt, k);
  }

  /** The sun and its shadows. They are drawn for one position of the sun; when it has moved, they are drawn again. */
  private daylight(dt: number, k: number) {
    const c = this.choice, n = this.now, g = this.goal;
    let want = c.live ? this.sun : SUNS[c.hour === 'dusk' ? 'dusk' : 'day'], up = 1;
    if (c.live) {
      this.sunClock -= dt;
      if (this.sunClock <= 0) { this.sunClock = 20; this.liveSun = sunAt(new Date()); }
      want = this.liveSun;
      up = Math.min(1, Math.max(0, (want.el / RAD - 0.5) / 6));   // a sun on the horizon throws no shadow worth drawing
    }
    let goal = this.shade.ready ? g[17] * up : 0;
    if (goal > 0) {
      const off = this.shade.off(want.az, want.el), leaves = g[12] > 0.5 ? 0.3 : 1;
      if (off > TURN && this.sunShown > 0.02) goal = 0;                    // first let the old shadows go
      else if (off > FOLLOW || leaves !== this.leaves) { this.shade.cast(want.az, want.el, this.leaves = leaves); this.sun = { ...want }; }
    }
    this.sunShown += (goal - this.sunShown) * k;
    const dir = sunDir(this.sun.az, Math.max(this.sun.el, 2 * RAD));
    this.scope.resolve('uSun').setValue([...dir, this.sunShown < 0.003 ? 0 : this.sunShown]);
    this.scope.resolve('uSunTint').setValue([n[18], n[19], n[20]]);
  }

  // ---- the menu: a button under the quarter menu, and a sheet with "Paris now" and three rows of choices
  private menu() {
    const box = this.box = document.createElement('div');
    box.id = 'sky';
    box.innerHTML = '<button type="button"></button><div class="sheet"><a class="now" href="#">Paris now<small></small></a></div>';
    const sheet = box.querySelector('.sheet') as HTMLElement;
    const row = (name: string, keys: string[], pick: (k: string) => void) => {
      const r = document.createElement('div'); r.className = 'row'; r.dataset.name = name;
      for (const k of keys) {
        const a = document.createElement('a'); a.href = '#'; a.dataset.key = k; a.textContent = WORDS[k];
        a.addEventListener('click', (e) => { e.preventDefault(); if (this.choice.live) this.leaveLive(); pick(k); this.choice.live = false; this.apply(); });
        r.appendChild(a);
      }
      sheet.appendChild(r);
    };
    row('hour', HOURS, (k) => { this.choice.hour = k as Hour; });
    row('weather', WEATHERS, (k) => { this.choice.weather = k as Weather; if (k === 'snow' && this.choice.trees === 'green') this.choice.trees = 'bare'; });
    row('trees', TREES, (k) => { this.choice.trees = k as Trees; });
    box.querySelector('.now')!.addEventListener('click', (e) => { e.preventDefault(); this.choice.live = !this.choice.live; if (!this.choice.live) this.leaveLive(); this.apply(); });
    box.querySelector('button')!.addEventListener('click', () => box.classList.toggle('open'));
    window.addEventListener('pointerdown', (e) => { if (!box.contains(e.target as Node)) box.classList.remove('open'); });
    document.body.appendChild(box);
  }

  /** Leaving "Paris now" keeps what it was showing, as the nearest of the fixed choices. */
  private leaveLive() {
    const l = this.live;
    if (l) this.choice = { live: false, hour: l.night < 0.25 ? 'day' : l.night < 0.75 ? 'dusk' : 'night', weather: l.weather, trees: l.trees };
  }

  private paint() {
    if (!this.box) return;
    const c = this.choice;
    this.box.querySelector('button')!.textContent = `${c.live ? 'Paris now' : c.hour === 'day' && c.weather === 'clear' ? 'Clear day'
      : c.weather === 'clear' ? WORDS[c.hour] : c.hour === 'day' ? WORDS[c.weather] : `${WORDS[c.hour]} · ${WORDS[c.weather]}`} ▾`;
    this.box.querySelector('.now')!.classList.toggle('on', c.live);
    this.box.querySelector('small')!.textContent = c.live ? (this.live?.text ?? 'asking…') : 'the hour and the weather as they are';
    for (const a of Array.from(this.box.querySelectorAll('.row[data-name] a')) as HTMLElement[]) {
      const name = a.parentElement!.dataset.name as 'hour' | 'weather' | 'trees';
      a.classList.toggle('on', !c.live && c[name] === a.dataset.key);
    }
  }
}
