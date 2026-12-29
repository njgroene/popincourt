// The hour, the weather and the season. The hour is the map's one clock (clock.ts): the time in Paris, with
// the sun, the moon and the season that go with it. "Paris now", the default, lets that clock run with the
// real time and takes the weather from Open-Meteo; Day, Dusk and Night set the clock to an hour of today, and
// the weather and the trees can be chosen. Everything is a handful of numbers handed to the two shaders in
// look.ts. By day it also keeps the sun (sun.ts): where it stands, and the shadows drawn for that position.
// A picture taken by a script (?sky=day in the address, or no menu) gets a fixed light that does not depend
// on the date it is taken.
import * as pc from 'playcanvas';
import { clock } from './clock';
import { Shade, sunAt, sunDir } from './sun';

export type Hour = 'now' | 'day' | 'dusk' | 'night';
export type Weather = 'clear' | 'rain' | 'snow';
export type Trees = 'green' | 'autumn' | 'bare';
interface Choice { live: boolean; hour: Hour; weather: Weather; trees: Trees }

const HOURS: Hour[] = ['now', 'day', 'dusk', 'night'], WEATHERS: Weather[] = ['clear', 'rain', 'snow'], TREES: Trees[] = ['green', 'autumn', 'bare'];
const FIXED: Record<string, number> = { day: 0, dusk: 0.5, night: 1 };   // the light of a picture taken by a script
const GLYPHS: Record<string, string> = { clear: '\u2600\ufe0e', rain: '\u2602\ufe0e', snow: '\u2744\ufe0e' };
const WORDS: Record<string, string> = { now: 'Now', day: 'Day', dusk: 'Dusk', night: 'Night', clear: 'Clear', rain: 'Rain', snow: 'Snow', green: 'Summer', autumn: 'Autumn', bare: 'Winter' };
// the seasons' buttons: a tree in leaf, one turning with a leaf coming down, one bare. Drawn here, so that every phone shows the same
const TRUNK = '<path d="M9 17v-6"/>';
const CROWN = '<path d="M9 11.5c-2.6.9-5.2-.9-4.6-3.4C3 6.3 4.3 3.7 6.6 4c.8-2.3 4-2.3 4.800 0 2.3-.3 3.600 2.3 2.200 4.100.6 2.500-2 4.300-4.600 3.400z"';
const SEASONS: Record<Trees, string> = {
  green: `${TRUNK}${CROWN} fill="#a9c58c"/>`,
  autumn: `${TRUNK}${CROWN} fill="#dfa25c"/><path d="M14.500 13.500l1.300 1.600M3.200 14.200l1.200 1.500"/>`,
  bare: '<path d="M9 17V7.500M9 12.500L5.200 9M9 10.500l3.800-3.700M9 7.500L7 3.500M9 7.500l1.800-3.800M5.200 9L3 8.300M12.800 6.800l2.200-.3M6.600 10.300V7.200"/>',
};
const icon = (k: Trees) => `<svg viewBox="0 0 18 18" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${SEASONS[k]}</svg>`;
const KEY = 'popincourt-sky';
// Paris, to two decimals: the same for every visitor and every area
const FORECAST = 'https://api.open-meteo.com/v1/forecast?latitude=48.86&longitude=2.35&current=weather_code,temperature_2m,snow_depth,cloud_cover&timezone=Europe%2FParis';
const LIGHT_RES = 2;   // metres per pixel of the lamp-light map
// Monuments are floodlit from dusk. The City used to switch them off at one in the morning; since September 2022
// its own (town halls, churches, municipal monuments) go dark at ten in the evening to save energy. The map
// keeps the older hour, so that an evening walk and the Night button (eleven) still find them lit.
const FLOODS_OFF = 60;   // minutes after midnight
// The moon stands in the south-south-west, a third of the way up (X east, Y up, Z south). Its place is not
// worked out from the date; its phase is, for "Paris now". A chosen night has a young crescent.
const MOON = [-0.36, 0.56, 0.75], CRESCENT = 0.13;

/** The moon's phase at a moment: 0 new, 0.25 first quarter, 0.5 full. From the new moon of 6 January 2000. */
function moonPhase(at: Date): number {
  const days = (at.getTime() - Date.UTC(2000, 0, 6, 18, 14)) / 86400000;
  return ((days % 29.530588853) + 29.530588853) % 29.530588853 / 29.530588853;
}

// Where the sun stands for a chosen day and a chosen dusk (azimuth from north through east, elevation):
// a mid-afternoon in the south-west, and a low sun in the west-north-west. These are for pictures taken by a
// script; otherwise the sun stands where the clock puts it.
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

/** The weather as it is in Paris: asked of Open-Meteo, and only shown while the clock runs with the real time. */
interface Live { weather: Weather; cloud: number; lying: boolean; text: string }

/** 0 by day, 0.5 as the sun crosses the horizon, 1 from fifty minutes after sunset to fifty before sunrise. */
/** The share of a street's windows that are lit at night: most in the evening, hardly any in the small hours. */
const HOME: [number, number][] = [[0, 0.14], [90, 0.05], [300, 0.04], [420, 0.24], [540, 0.26], [1020, 0.3], [1200, 0.36], [1320, 0.3], [1440, 0.14]];
function homeAt(m: number): number {
  for (let i = 1; i < HOME.length; i++) if (m <= HOME[i][0]) { const [a, va] = HOME[i - 1], [b, vb] = HOME[i]; return va + ((vb - va) * (m - a)) / (b - a); }
  return HOME[0][1];
}

function nightAt(m: number, rise: number, set: number): number {
  const ramp = (after: number) => (after < -40 ? 0 : after < 0 ? 0.5 * (after + 40) / 40 : after < 50 ? 0.5 + 0.5 * after / 50 : 1);
  return m < (rise + set) / 2 ? ramp(rise - m) : ramp(m - set);
}

const seasonOf = (month: number): Trees => (month >= 4 && month <= 9 ? 'green' : month >= 10 && month <= 11 ? 'autumn' : 'bare');

async function paris(): Promise<Live> {
  try {
    const r = await fetch(FORECAST).then((x) => (x.ok ? x.json() : Promise.reject(new Error(String(x.status)))));
    const code: number = r.current.weather_code, temp = Math.round(r.current.temperature_2m);
    const snow = (code >= 71 && code <= 77) || code === 85 || code === 86;
    const rain = (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95;
    const word = code === 0 ? 'clear' : code <= 2 ? 'some cloud' : code === 3 ? 'overcast' : code <= 48 ? 'fog' : snow ? 'snow' : code >= 95 ? 'thunderstorm' : code <= 57 ? 'drizzle' : 'rain';
    return {
      weather: snow ? 'snow' : rain ? 'rain' : 'clear',
      cloud: code === 45 || code === 48 ? 1 : typeof r.current.cloud_cover === 'number' ? r.current.cloud_cover / 100 : code === 2 ? 0.5 : code === 3 ? 1 : 0, lying: (r.current.snow_depth ?? 0) > 0.01,
      text: `${word} · ${temp}°`,
    };
  } catch {
    return { weather: 'clear', cloud: 0, lying: false, text: 'weather not available' };   // no answer: the hour still follows the clock
  }
}

export class Sky {
  private choice: Choice = { live: false, hour: 'day', weather: 'clear', trees: 'green' };
  private fixed = false;           // a script's picture: the light of ?sky=day, dusk or night, whatever the date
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
    this.scope.resolve('uFloods').setValue(dark);
    this.scope.resolve('uFloodOn').setValue(0);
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
      live: saved.live === true, hour: HOURS.includes(saved.hour as Hour) ? saved.hour as Hour : ui && ask === null ? 'now' : 'day',
      weather: WEATHERS.includes(saved.weather as Weather) ? saved.weather as Weather : 'clear', trees: TREES.includes(saved.trees as Trees) ? saved.trees as Trees : 'green',
    };
    this.fixed = !clock.pinned && !this.choice.live && this.choice.hour !== 'now' && (ask !== null || !ui);
    if (ui) this.menu();
    this.apply(false);
    this.now.set(this.goal);   // the first frame is already the chosen sky
    clock.onChange(() => { this.sunClock = 0; this.relight(); });
    setInterval(() => this.relight(), 30 * 1000);                    // the clock moves on
    setInterval(() => { if (this.choice.live && clock.live) this.refresh(); }, 10 * 60 * 1000);
  }

  /** The hour of today the menu's Day, Dusk and Night stand for, in minutes: late morning, a quarter of an hour before sunset, late evening. */
  private minutesFor(hour: Hour): number {
    return hour === 'day' ? 11 * 60 : hour === 'night' ? 23 * 60 : clock.sunTimes().set - 15;
  }

  /** The choice changed: keep it, set the clock by it, and light the scene. */
  private apply(save = true) {
    const c = this.choice;
    if (save) { try { localStorage.setItem(KEY, JSON.stringify(c)); } catch { /* storage is closed */ } }
    if (!clock.pinned) {
      if (c.live || c.hour === 'now') clock.release();
      else clock.set(this.minutesFor(c.hour));
    }
    this.relight();
  }

  /** The numbers for the clock's moment and the chosen weather. */
  private relight() {
    const c = this.choice, t = clock.now();
    const actual = c.live && t.live;                                // the real weather belongs to the real time
    if (actual && !this.live) this.refresh();
    const l = actual ? this.live : null, { rise, set } = clock.sunTimes();
    const night = this.fixed ? FIXED[c.hour] ?? 0 : nightAt(t.minutes, rise, set);
    this.night = night;
    const trees = c.live ? seasonOf(t.month) : c.trees;
    this.goal = l ? numbers(night, l.weather, l.cloud, trees, l.lying) : numbers(night, c.live ? 'clear' : c.weather, FAIR, trees, false);
    if (this.goal[9] > 0 && !this.lights) this.lights = this.lightMap().catch(() => {});
    if (this.goal[17] > 0) this.shade.load().catch(() => {});
    this.onCredit(actual ? ' · Weather: Open-Meteo' : '');
    this.paint();
  }

  private asked = false;
  private refresh() {
    if (this.asked) return;
    this.asked = true;
    paris().then((l) => { this.live = l; this.asked = false; this.relight(); });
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
    // the floodlit monuments, in the same box: each one's own ground white, and a glow round its foot that fades over ten metres
    const lit: number[][][] = await fetch(this.lampsUrl.replace('lamps.json', 'lit.json')).then((r) => (r.ok ? r.json() : [])).catch(() => []);
    if (!lit.length) return;
    c.globalCompositeOperation = 'source-over';
    c.fillStyle = '#000'; c.fillRect(0, 0, w, h);
    c.lineJoin = 'round';
    const trace = (ring: number[][]) => { c.beginPath(); ring.forEach(([x, y], i) => { const px = (x - x0) / LIGHT_RES, pz = (-y - z0) / LIGHT_RES; if (i) c.lineTo(px, pz); else c.moveTo(px, pz); }); c.closePath(); };
    c.globalCompositeOperation = 'lighter';
    for (const [width, grey] of [[20, 38], [10, 38]]) {
      c.lineWidth = width / LIGHT_RES; c.strokeStyle = `rgb(${grey},${grey},${grey})`;
      for (const ring of lit) { trace(ring); c.stroke(); }
    }
    c.fillStyle = '#fff';
    for (const ring of lit) { trace(ring); c.fill(); }
    const px = c.getImageData(0, 0, w, h).data, grey = new Uint8Array(w * h);
    for (let i = 0; i < grey.length; i++) grey[i] = px[i * 4];
    this.scope.resolve('uFloods').setValue(new pc.Texture(this.device, {
      name: 'floodlit', width: w, height: h, format: pc.PIXELFORMAT_R8, mipmaps: false, levels: [grey],
      minFilter: pc.FILTER_LINEAR, magFilter: pc.FILTER_LINEAR, addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE,
    }));
  }

  /** A script's picture: its light is fixed, whatever the hour. */
  get scripted() { return this.fixed; }

  /** For the tests: how far into the night the light is (0 day, 0.5 the sun on the horizon, 1 night), and whether it is a script's fixed light. */
  /** The weather the map shows: the real one when the menu follows it, else the one chosen. */
  get weather(): Weather { return this.choice.live && this.live ? this.live.weather : this.choice.weather; }
  get state() { return { floods: Math.round(this.floods * 100) / 100, night: Math.round(this.night * 100) / 100, fixed: this.fixed, hour: this.choice.hour, live: this.choice.live, trees: this.choice.live ? seasonOf(clock.now().month) : this.choice.trees, button: this.box?.querySelector('button')?.textContent ?? '' }; }
  private night = 0;
  private floods = 1;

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
    // the monuments' projectors: on from dusk, off at one in the morning (FLOODS_OFF); a script's fixed night has them on
    const m = clock.now().minutes, on = this.fixed || m >= 720 || m < FLOODS_OFF ? 1 : 0;
    this.floods += (on - this.floods) * Math.min(1, dt / 1.5);
    s.resolve('uFloodOn').setValue(n[9] < 0.003 ? 0 : n[9] * this.floods);
    s.resolve('uHome').setValue(this.fixed ? 0.3 : homeAt(clock.now().minutes));
    s.resolve('uSeason').setValue([n[11], g[12], n[13], n[14]]);   // twigs are cut out, not faded: they switch at once
    s.resolve('uFx').setValue([n[15], n[16], n[10] < 0.003 ? 0 : n[10], this.time]);
    const w = this.camera.getWorldTransform().data;
    this.rot.set([w[0], w[1], w[2], w[4], w[5], w[6], w[8], w[9], w[10]]);
    s.resolve('uCamRot').setValue(this.rot);
    s.resolve('uMoon').setValue([...MOON, this.fixed ? CRESCENT : moonPhase(clock.now().date)]);
    this.drift = (this.drift + dt * 0.0035) % 1;
    s.resolve('uCloud').setValue([n[21] < 0.003 ? 0 : n[21], 2 * this.drift, this.drift]);
    this.daylight(dt, k);
  }

  /** The sun and its shadows. They are drawn for one position of the sun; when it has moved, they are drawn again. */
  private daylight(dt: number, k: number) {
    const c = this.choice, n = this.now, g = this.goal;
    let want = this.fixed ? SUNS[c.hour === 'dusk' ? 'dusk' : 'day'] : this.sun, up = 1;
    if (!this.fixed) {                                              // the sun stands where the clock puts it
      this.sunClock -= dt;
      if (this.sunClock <= 0) { this.sunClock = 20; this.liveSun = sunAt(clock.now().date); }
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

  // ---- the controls, top left: the clock, which opens a sheet for the hour; under it "Now", which puts the hour,
  // the weather and the season back to what they are in Paris; the weather; the sound; and the seasons
  private menu() {
    const box = this.box = document.createElement('div');
    box.id = 'sky';
    box.innerHTML = '<button type="button"></button><div class="quick"><button type="button" id="live" title="Paris as it is now: the hour, the weather and the season">Now</button></div>'
      + '<div class="quick seasons"></div><div class="sheet"><div class="now"><small></small></div>'
      + '<label class="time"><input type="range" min="0" max="1435" step="5" aria-label="The hour of the day"><output></output></label></div>';
    const sheet = box.querySelector('.sheet') as HTMLElement;
    // the hour, by hand: the slider stops the clock at an hour of today, as the address can
    const slider = box.querySelector('input') as HTMLInputElement;
    slider.addEventListener('input', () => {
      if (this.choice.live) this.leaveLive();
      this.choice.live = false; this.fixed = false;
      clock.pinned = true;
      clock.set(Number(slider.value));
      this.apply();
    });
    // the weather, one tap away under the clock
    const quick = box.querySelector('.quick') as HTMLElement;
    for (const k of WEATHERS) {
      const b = document.createElement('button'); b.type = 'button'; b.dataset.key = k; b.textContent = GLYPHS[k]; b.title = WORDS[k]; b.setAttribute('aria-label', WORDS[k]);
      b.addEventListener('click', () => {
        if (this.choice.live) this.leaveLive();
        this.choice.live = false; this.fixed = false;
        this.choice.weather = k;
        if (k === 'snow' && this.choice.trees === 'green') this.choice.trees = 'bare';
        this.apply();
      });
      quick.appendChild(b);
    }
    // the season, on a row of its own
    const seasons = box.querySelector('.seasons') as HTMLElement;
    for (const k of TREES) {
      const b = document.createElement('button'); b.type = 'button'; b.dataset.season = k; b.innerHTML = icon(k); b.title = WORDS[k]; b.setAttribute('aria-label', WORDS[k]);
      b.addEventListener('click', () => {
        if (this.choice.live) this.leaveLive();
        this.choice.live = false; this.fixed = false;
        this.choice.trees = k;
        this.apply();
      });
      seasons.appendChild(b);
    }
    const row = (name: string, keys: string[], pick: (k: string) => void) => {
      const r = document.createElement('div'); r.className = 'row'; r.dataset.name = name;
      for (const k of keys) {
        const a = document.createElement('a'); a.href = '#'; a.dataset.key = k; a.textContent = WORDS[k];
        a.addEventListener('click', (e) => {
          e.preventDefault();
          if (this.choice.live) this.leaveLive();
          pick(k); this.choice.live = false; this.fixed = false;
          if (name === 'hour') clock.pinned = false;                // the menu takes the clock back from the address
          this.apply();
        });
        r.appendChild(a);
      }
      sheet.appendChild(r);
    };
    row('hour', HOURS.filter((k) => k !== 'now'), (k) => { this.choice.hour = k as Hour; });
    // the one way back to Paris as it is: the real hour, the weather there now, the season of the month
    box.querySelector('#live')!.addEventListener('click', () => {
      this.choice.live = true; clock.pinned = false; this.fixed = false;
      this.apply();
    });
    box.querySelector('button')!.addEventListener('click', () => box.classList.toggle('open'));
    window.addEventListener('pointerdown', (e) => { if (!box.contains(e.target as Node)) box.classList.remove('open'); });
    document.body.appendChild(box);
  }

  /** Leaving "Paris now" keeps what it was showing: the clock still runs with the real time, and the weather
   *  and the trees stay as they were, now as choices. */
  private leaveLive() {
    const l = this.live;
    this.choice = { live: false, hour: 'now', weather: l?.weather ?? 'clear', trees: seasonOf(clock.now().month) };
  }

  private paint() {
    if (!this.box) return;
    const c = this.choice, t = clock.now(), time = t.text.split(' ')[1];
    // the button is the clock: the day and the time in Paris, or the hour it has been set to
    const weather = c.live || c.weather === 'clear' ? '' : ` · ${WORDS[c.weather]}`;
    const hour = t.live ? (weather ? t.text : `Paris · ${t.text}`) : clock.pinned ? t.text : `${WORDS[c.hour]} ${time}`;
    this.box.querySelector('button')!.textContent = `${hour}${weather} ▾`;
    this.box.querySelector('#live')!.classList.toggle('on', c.live && t.live);
    this.box.querySelector('small')!.textContent = c.live && t.live ? `Paris now · ${t.text} · ${this.live?.text ?? 'asking…'}` : 'Set by hand. “Now” goes back to Paris as it is.';
    const season = c.live ? seasonOf(t.month) : c.trees;
    for (const b of Array.from(this.box.querySelectorAll('.seasons button')) as HTMLElement[]) b.classList.toggle('on', b.dataset.season === season);
    const slider = this.box.querySelector('input') as HTMLInputElement;
    if (document.activeElement !== slider || Math.abs(Number(slider.value) - t.minutes) > 5) slider.value = String(t.minutes);
    this.box.querySelector('output')!.textContent = time;
    for (const b of Array.from(this.box.querySelectorAll('.quick button[data-key]')) as HTMLElement[]) b.classList.toggle('on', b.dataset.key === this.weather);
    for (const a of Array.from(this.box.querySelectorAll('.row[data-name] a')) as HTMLElement[]) {
      const name = a.parentElement!.dataset.name as 'hour';
      a.classList.toggle('on', !c.live && !(name === 'hour' && clock.pinned) && c[name] === a.dataset.key);
    }
  }
}
