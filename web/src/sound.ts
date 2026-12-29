// The sound of the street, all of it made here from noise and a few tones: nothing is recorded, nothing is fetched.
// Each vehicle near the walker, to the left or the right as it passes; the hum of the town, by the
// traffic of the hour; rain; and birds where trees stand, by day and in fair weather. A browser gives no sound before
// the first tap or key, so it starts then. The note under the clock, or N, turns it off and on; the choice is kept.
import { clock } from './clock';

interface Bell { x: number; y: number; hz: number }
interface Ring { tower: Bell; half: boolean; struck: number; count: number; next: number }
type Tree = [number, number, number, number];
interface Heard { kind: string; x: number; y: number; v: number }
interface Voice { who: Heard | null; gain: GainNode; pan: StereoPannerNode; filter: BiquadFilterNode; engine: OscillatorNode }

const VOICES = 6, EARSHOT = 70, GREEN = 30;

export class Sound {
  private ctx: AudioContext | null = null;
  private master!: GainNode; private meter!: AnalyserNode; private white!: AudioBuffer; private brown!: AudioBuffer;
  private hum!: GainNode; private rain!: GainNode;
  private voices: Voice[] = [];
  private muted = localStorage.getItem('sound') === 'off';
  private button: HTMLButtonElement | null = null;
  private towers: Bell[] = [];
  private bells: GainNode | null = null;
  private minute = -1;
  private ringing: Ring[] = [];
  private chirps = 0;
  private green = 0; private greenClock = 0; private birdClock = 2;
  private cells = new Map<number, number>();           // trees in each 30 m square

  constructor(trees: Tree[], ui: boolean, bellsUrl: string) {
    for (const [x, y] of trees) { const k = this.key(x, y); this.cells.set(k, (this.cells.get(k) ?? 0) + 1); }
    if (!ui) return;
    fetch(bellsUrl).then((r) => r.ok ? r.json() : []).then((towers) => { this.towers = towers; }).catch(() => undefined);
    const b = this.button = document.createElement('button');
    b.id = 'sound'; b.type = 'button';
    (document.querySelector('#sky .quick') ?? document.body).appendChild(b);
    b.addEventListener('click', (e) => { e.stopPropagation(); this.toggle(); });
    window.addEventListener('keydown', (e) => { if (e.code === 'KeyN' && !e.repeat && !e.ctrlKey && !e.metaKey) this.toggle(); });
    const wake = () => { if (!this.muted) this.begin(); };
    for (const ev of ['pointerdown', 'keydown', 'touchend']) window.addEventListener(ev, wake, { passive: true });
    document.addEventListener('visibilitychange', () => { if (this.ctx) (document.hidden ? this.ctx.suspend() : this.ctx.resume()).catch(() => undefined); });
    this.label();
  }

  private key(x: number, y: number) { return Math.floor(x / GREEN) * 100003 + Math.floor(y / GREEN); }

  private label() {
    if (!this.button) return;
    this.button.textContent = '\u266a';
    this.button.title = this.muted ? 'Sound off' : 'Sound on';
    this.button.setAttribute('aria-label', this.button.title);
    this.button.classList.toggle('off', this.muted);
    this.button.setAttribute('aria-pressed', String(!this.muted));
  }

  toggle() {
    this.muted = !this.muted;
    localStorage.setItem('sound', this.muted ? 'off' : 'on');
    if (!this.muted) this.begin(); else this.hush();
    if (this.ctx) this.master.gain.setTargetAtTime(this.muted ? 0 : 0.6, this.ctx.currentTime, 0.05);
    this.label();
  }

  private noise(seconds: number, brown: boolean): AudioBuffer {
    const c = this.ctx!, buf = c.createBuffer(1, Math.floor(c.sampleRate * seconds), c.sampleRate), d = buf.getChannelData(0);
    let last = 0;
    for (let i = 0; i < d.length; i++) {
      const w = Math.random() * 2 - 1;
      if (brown) { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w;
    }
    return buf;
  }

  private loop(buf: AudioBuffer, to: AudioNode) {
    const s = this.ctx!.createBufferSource();
    s.buffer = buf; s.loop = true; s.loopStart = Math.random() * 0.5; s.connect(to); s.start(0, Math.random() * buf.duration);
  }

  private begin() {
    if (this.ctx) { if (this.ctx.state === 'suspended') this.ctx.resume().catch(() => undefined); return; }
    const C = window.AudioContext ?? (window as never as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!C) return;
    const c = this.ctx = new C();
    this.master = c.createGain(); this.master.gain.value = this.muted ? 0 : 0.6;
    this.meter = c.createAnalyser(); this.meter.fftSize = 1024;
    this.master.connect(this.meter); this.meter.connect(c.destination);
    this.white = this.noise(2, false); this.brown = this.noise(3, true);
    // the town's hum: low noise, always there, louder with the hour's traffic
    const low = c.createBiquadFilter(); low.type = 'lowpass'; low.frequency.value = 240;
    this.hum = c.createGain(); this.hum.gain.value = 0;
    this.loop(this.brown, low); low.connect(this.hum); this.hum.connect(this.master);
    // rain: the hiss of it on the paving
    const hi = c.createBiquadFilter(); hi.type = 'highpass'; hi.frequency.value = 1400;
    const top = c.createBiquadFilter(); top.type = 'lowpass'; top.frequency.value = 7500;
    this.rain = c.createGain(); this.rain.gain.value = 0;
    this.loop(this.white, hi); hi.connect(top); top.connect(this.rain); this.rain.connect(this.master);
    // a few voices for the vehicles nearest: tyres as noise, an engine as a low tone, both through one filter
    for (let i = 0; i < VOICES; i++) {
      const filter = c.createBiquadFilter(); filter.type = 'lowpass'; filter.frequency.value = 300;
      const gain = c.createGain(); gain.gain.value = 0;
      const pan = c.createStereoPanner();
      const engine = c.createOscillator(); engine.type = 'sawtooth'; engine.frequency.value = 50;
      const eg = c.createGain(); eg.gain.value = 0.16;
      engine.connect(eg); eg.connect(filter); engine.start();
      this.loop(this.brown, filter);
      filter.connect(gain); gain.connect(pan); pan.connect(this.master);
      this.voices.push({ who: null, gain, pan, filter, engine });
    }
  }

  /** A bird: a few quick notes, each a tone sliding up or down, somewhere to one side. */
  private chirp(loud: number) {
    const c = this.ctx!, p = c.createStereoPanner(), base = 2600 + Math.random() * 2200, notes = 2 + Math.floor(Math.random() * 4);
    p.pan.value = Math.random() * 1.6 - 0.8; p.connect(this.master);
    let t = c.currentTime + 0.02;
    for (let i = 0; i < notes; i++) {
      const o = c.createOscillator(), g = c.createGain(), long = 0.05 + Math.random() * 0.07, f = base * (0.9 + Math.random() * 0.25);
      o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(f * (Math.random() < 0.5 ? 1.3 : 0.78), t + long);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.05 * loud, t + 0.012); g.gain.exponentialRampToValueAtTime(0.0001, t + long);
      o.connect(g); g.connect(p); o.start(t); o.stop(t + long + 0.02);
      t += long + 0.03 + Math.random() * 0.05;
    }
    this.chirps++;
  }

  /** The hum, strike tone, tierce, quint and nominal die away at different rates. */
  private stroke(r: Ring, px: number, py: number, yaw: number) {
    const c = this.ctx!, t = c.currentTime, { x, y, hz } = r.tower;
    const dx = x - px, dy = y - py, d = Math.hypot(dx, dy);
    const pan = c.createStereoPanner();
    pan.pan.value = (dx * Math.cos(yaw) + dy * Math.sin(yaw)) / Math.max(30, d);
    pan.connect(this.bells!);
    const level = .115 / (1 + (d / 145) ** 1.65);
    for (const [ratio, power, seconds] of [[.5,.43,5.8], [1,1,4.7], [1.19,.54,3.8], [1.51,.3,2.1], [2.02,.52,1.8], [2.76,.18,.52], [4.1,.14,.18]]) {
      const o = c.createOscillator(), g = c.createGain(), end = t + seconds * (r.half ? .56 : 1);
      o.frequency.value = hz * ratio;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(level * power / (1 + d * ratio / 900), t + .009);
      g.gain.exponentialRampToValueAtTime(.00001, end);
      o.connect(g); g.connect(pan); o.start(t); o.stop(end);
    }
    r.struck++;
    r.next = t + 1.24 + 70 / hz;
  }

  private hush() {
    if (this.bells && this.ctx) this.bells.gain.setTargetAtTime(0, this.ctx.currentTime, .035);
    this.bells = null;
    this.ringing = [];
  }

  private chime(px: number, py: number, yaw: number) {
    const c = this.ctx!, { day, minutes } = clock.now(), minute = day * 1440 + minutes;
    if (minute !== this.minute) {
      this.minute = minute;
      this.hush();
      if (minutes % 30 || minutes < 480 || minutes >= 1320 || this.muted) return;
      const half = minutes % 60 !== 0;
      const distance = (b: Bell) => Math.hypot(b.x - px, b.y - py);
      this.bells = c.createGain();
      this.bells.connect(this.master);
      this.ringing = this.towers.filter((b) => distance(b) < 800).sort((a, b) => distance(a) - distance(b)).slice(0, 3)
        .map((tower) => ({ tower, half, struck: 0, count: half ? 1 : (minutes / 60) % 12 || 12,
          next: c.currentTime + .18 + distance(tower) / 343 }));
    }
    for (const r of this.ringing) if (r.struck < r.count && c.currentTime >= r.next) this.stroke(r, px, py, yaw);
  }

  /** Every frame. `yaw`: the way the walker looks (0 north, turning west); `night` 0 to 1; `traffic`: the hour's, 0 to 1. */
  update(dt: number, px: number, py: number, yaw: number, vehicles: Heard[], weather: string, night: number, traffic: number) {
    const c = this.ctx;
    if (!c || c.state !== 'running') return;
    if (this.towers.length) this.chime(px, py, yaw);
    if (this.muted) return;
    const t = c.currentTime, wet = weather === 'rain';
    this.hum.gain.setTargetAtTime((0.05 + 0.16 * traffic) * (weather === 'snow' ? 0.6 : 1), t, 1.5);
    this.rain.gain.setTargetAtTime(wet ? 0.11 : 0, t, 1.2);
    // the nearest vehicles each keep a voice while they are near
    const rx = Math.cos(yaw), ry = Math.sin(yaw);
    const near = vehicles.filter((v) => v.kind !== 'bike' && Math.hypot(v.x - px, v.y - py) < EARSHOT)
      .sort((a, b) => Math.hypot(a.x - px, a.y - py) - Math.hypot(b.x - px, b.y - py)).slice(0, VOICES);
    for (const voice of this.voices) if (voice.who && !near.includes(voice.who)) { voice.who = null; voice.gain.gain.setTargetAtTime(0, t, 0.2); }
    for (const v of near) if (!this.voices.some((o) => o.who === v)) { const free = this.voices.find((o) => !o.who); if (free) free.who = v; }
    for (const voice of this.voices) {
      const v = voice.who;
      if (!v) continue;
      const dx = v.x - px, dy = v.y - py, d = Math.hypot(dx, dy), bus = v.kind === 'bus';
      voice.gain.gain.setTargetAtTime((bus ? 0.75 : 0.5) * (0.22 + v.v / 9) / (1 + (d / 8) ** 2), t, 0.12);
      voice.pan.pan.setTargetAtTime(Math.max(-1, Math.min(1, (dx * rx + dy * ry) / Math.max(d, 4))), t, 0.1);
      voice.filter.frequency.setTargetAtTime(bus ? 170 + v.v * 45 : 260 + v.v * 95, t, 0.2);
      voice.engine.frequency.setTargetAtTime((bus ? 34 : 46) + v.v * (bus ? 4 : 7), t, 0.2);
    }
    // birds: where trees stand round the walker, by day, in the dry
    if ((this.greenClock -= dt) <= 0) {
      this.greenClock = 2; this.green = 0;
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) this.green += this.cells.get(this.key(px + i * GREEN, py + j * GREEN)) ?? 0;
    }
    const song = night < 0.3 && weather === 'clear' ? Math.min(1, this.green / 40) : 0;
    if ((this.birdClock -= dt) <= 0) {
      this.birdClock = song > 0.05 ? (1.2 + Math.random() * 5) / (0.3 + song) : 3;
      if (song > 0.05) this.chirp(0.4 + 0.6 * song);
    }
  }

  /** For the check: is it sounding, how loud, and what has been heard. */
  get state() {
    let level = 0;
    if (this.ctx && this.meter) {
      const d = new Float32Array(this.meter.fftSize);
      this.meter.getFloatTimeDomainData(d);
      for (const v of d) level += v * v;
      level = Math.sqrt(level / d.length);
    }
    return { bells: this.ringing.map((r) => r.struck), context: this.ctx?.state ?? 'none', muted: this.muted, level, chirps: this.chirps, voices: this.voices.filter((v) => v.who).length,
      rain: this.rain?.gain.value ?? 0, hum: this.hum?.gain.value ?? 0, green: this.green, button: this.button?.title ?? '' };
  }
}
