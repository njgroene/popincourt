// Open-air markets. Each stands on its pitch on some days of the week, for some hours; its stalls are a
// model of their own (markets/<id>.glb), added to the street while the market is held and taken away after.
// "Held" follows the clock in Paris. The menu has the other choice: the markets always there.
import * as pc from 'playcanvas';
import type { Collision } from './collision';

type Ring = [number, number][];
export interface Market {
  id: number; name: string; what: string; where: string;
  hours: ([number, number] | null)[];             // Monday first: [start, end] in minutes after midnight, or null
  at: [number, number]; box: [number, number, number, number]; rings: Ring[];
  file: string; triangles: number; solids: Ring[];
}
export type Mode = 'hours' | 'always' | 'never';

const KEY = 'popincourt-markets';
const LOAD = 340, UNLOAD = 480;                   // metres from the walker to a market's pitch
const NEAR = 14;                                  // the note comes up this close to the pitch
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const SHORT = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

const hm = (m: number) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
const list = (words: string[]) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);

/** "Tuesday and Friday 7:00 to 13:30"; days with other hours follow after a semicolon. */
export function when(m: Market, short = false): string {
  const groups = new Map<string, number[]>();
  m.hours.forEach((h, d) => { if (h) groups.set(`${hm(h[0])}${short ? '–' : ' to '}${hm(h[1])}`, [...(groups.get(`${hm(h[0])}${short ? '–' : ' to '}${hm(h[1])}`) ?? []), d]); });
  return [...groups].map(([h, days]) => `${short ? days.map((d) => DAYS[d].slice(0, 3)).join(', ') : list(days.map((d) => DAYS[d]))} ${h}`).join('; ');
}

function inRing(ring: Ring, x: number, y: number): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

type State = { market: Market; status: 'idle' | 'loading' | 'ready' | 'failed'; asset?: pc.Asset; entity?: pc.Entity; instances?: pc.MeshInstance[] };

export class Markets {
  mode: Mode = 'hours';
  /** Called when a market came or went, or the choice changed: the map draws them differently. */
  onChange: () => void = () => {};
  private states: State[];
  private fixed: { day: number; minutes: number } | null = null;   // ?when=thu-0930: a clock that stands still, for a picture or a test
  private clock = { day: 0, minutes: 0, read: 0 };
  private note: HTMLElement | null = null;
  private noted = '';
  private row: HTMLElement | null = null;

  /** `ask`: ?markets=always | hours | never. `at`: ?when=thu-0930. `ui`: whether the page has its menus. */
  constructor(private app: pc.AppBase, private base: string, private ver: string, private material: pc.Material,
    private collision: Collision, list: Market[], ask: string | null, at: string | null, ui: boolean) {
    this.states = list.map((market) => ({ market, status: 'idle' as const }));
    // a picture taken by a script shows the street without its markets unless it asks for them
    let mode: Mode = ui ? 'hours' : 'never';
    try { if (ui && localStorage.getItem(KEY) === 'always') mode = 'always'; } catch { /* storage is closed */ }
    if (ask === 'always' || ask === 'hours' || ask === 'never') mode = ask;
    const t = at?.toLowerCase().match(/^(mon|tue|wed|thu|fri|sat|sun)\D?(\d{1,2})\D?(\d{2})$/);
    if (t) { this.fixed = { day: SHORT.indexOf(t[1]), minutes: Number(t[2]) * 60 + Number(t[3]) }; if (!ask && mode === 'never') mode = 'hours'; }   // a picture that names an hour wants the markets of that hour
    this.mode = mode;
    if (ui && list.length) { this.menu(); this.dock(); }
  }

  get list(): Market[] { return this.states.map((s) => s.market); }

  /** The day (Monday = 0) and the minute in Paris. */
  now(): { day: number; minutes: number } {
    if (this.fixed) return this.fixed;
    if (Date.now() - this.clock.read > 20000) {
      const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false })
        .formatToParts(new Date()).map((x) => [x.type, x.value]));
      this.clock = { day: Math.max(0, SHORT.indexOf(String(p.weekday).toLowerCase().slice(0, 3))), minutes: (Number(p.hour) % 24) * 60 + Number(p.minute), read: Date.now() };
    }
    return this.clock;
  }

  /** Whether the market is being held at this hour in Paris. */
  held(m: Market): boolean {
    const { day, minutes } = this.now(), h = m.hours[day];
    return !!h && minutes >= h[0] && minutes < h[1];
  }

  /** Whether its stalls stand in the street as the choice is now. */
  stands(m: Market): boolean { return this.mode === 'always' || (this.mode === 'hours' && this.held(m)); }

  /** Triangles of the markets that were drawn in the frame just rendered. */
  visibleTriangles(): number {
    let n = 0;
    for (const s of this.states) if (s.status === 'ready' && s.instances!.some((m) => m.visibleThisFrame)) n += s.market.triangles;
    return n;
  }

  /** True when no stall is still on its way. */
  get settled(): boolean { return this.states.every((s) => s.status !== 'loading'); }

  get state() {
    const { day, minutes } = this.now();
    return { mode: this.mode, day: SHORT[day], minutes, standing: this.states.filter((s) => this.stands(s.market)).map((s) => s.market.id),
      ready: this.states.filter((s) => s.status === 'ready').map((s) => s.market.id), note: this.noted };
  }

  set(mode: Mode) {
    if (mode === this.mode) return;
    this.mode = mode;
    try { localStorage.setItem(KEY, mode); } catch { /* storage is closed */ }
    this.paint();
    this.noted = '?';
    this.onChange();
  }

  private distance(m: Market, x: number, y: number): number {
    return Math.hypot(Math.max(m.box[0] - x, 0, x - m.box[2]), Math.max(m.box[1] - y, 0, y - m.box[3]));
  }

  /** Metres from (x, y) to the market's pitch; 0 on it. */
  private toPitch(m: Market, x: number, y: number): number {
    let best = Infinity;
    for (const ring of m.rings) {
      if (inRing(ring, x, y)) return 0;
      for (let i = 0; i < ring.length; i++) {
        const [ax, ay] = ring[i], [bx, by] = ring[(i + 1) % ring.length];
        const ex = bx - ax, ey = by - ay, t = Math.min(1, Math.max(0, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey || 1)));
        best = Math.min(best, Math.hypot(x - ax - ex * t, y - ay - ey * t));
      }
    }
    return best;
  }

  /** Now and then: bring the stalls of the markets that stand near the walker, take away the others. Returns
   *  where the walker must step to when a stall has come to stand on them, else null. */
  update(x: number, y: number): [number, number] | null {
    let out: [number, number] | null = null;
    let near: Market | null = null, nearD = NEAR;
    for (const s of this.states) {
      const d = this.distance(s.market, x, y), on = this.stands(s.market);
      if (s.status === 'idle' && on && d < LOAD) this.load(s);
      else if (s.status === 'ready' && (!on || d > UNLOAD)) this.unload(s);
      if (s.status === 'ready' && d < 1) out = this.clear(s.market, x, y) ?? out;
      if (d < nearD) { const e = this.toPitch(s.market, x, y); if (e < nearD) { near = s.market; nearD = e; } }
    }
    this.say(near);
    return out;
  }

  /** A walker inside a stall's outline is set down just outside its nearest side. */
  private clear(m: Market, x: number, y: number): [number, number] | null {
    for (const ring of m.solids) {
      if (!inRing(ring, x, y)) continue;
      let best = Infinity, to: [number, number] | null = null;
      for (let i = 0; i < ring.length; i++) {
        const [ax, ay] = ring[i], [bx, by] = ring[(i + 1) % ring.length];
        const ex = bx - ax, ey = by - ay, t = Math.min(1, Math.max(0, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey || 1)));
        const cx = ax + ex * t, cy = ay + ey * t, d = Math.hypot(x - cx, y - cy);
        if (d < best) { best = d; const k = (d + 0.45) / Math.max(d, 1e-3); to = d > 1e-3 ? [x + (cx - x) * k, y + (cy - y) * k] : [cx, cy]; }
      }
      return to;
    }
    return null;
  }

  private load(s: State) {
    s.status = 'loading';
    const asset = new pc.Asset(`market-${s.market.id}`, 'container', { url: `${this.base}${s.market.file}${this.ver}` });
    asset.once('load', () => {
      if (!this.stands(s.market)) { this.app.assets.remove(asset); asset.unload(); s.status = 'idle'; return; }   // the choice changed meanwhile
      const entity = (asset.resource as pc.ContainerResource).instantiateRenderEntity({ castShadows: false, receiveShadows: false });
      s.instances = [];
      for (const r of entity.findComponents('render') as pc.RenderComponent[]) for (const mi of r.meshInstances) { mi.material = this.material; s.instances.push(mi); }
      this.app.root.addChild(entity);
      this.collision.add(`market-${s.market.id}`, s.market.solids);
      s.asset = asset; s.entity = entity; s.status = 'ready';
      this.onChange();
    });
    asset.once('error', (err: unknown) => { s.status = 'failed'; console.error('market failed to load', s.market.name, err); });
    this.app.assets.add(asset);
    this.app.assets.load(asset);
  }

  private unload(s: State) {
    s.entity?.destroy();
    if (s.asset) { this.app.assets.remove(s.asset); s.asset.unload(); }
    this.collision.remove(`market-${s.market.id}`);
    s.entity = undefined; s.asset = undefined; s.status = 'idle';
    this.onChange();
  }

  // ---- the choice, as a row at the foot of the sky's sheet
  private menu() {
    const sheet = document.querySelector('#sky .sheet');
    if (!sheet) return;
    const row = this.row = document.createElement('div');
    row.className = 'row markets';
    for (const [mode, words] of [['hours', 'Markets at their hours'], ['always', 'Markets always']] as [Mode, string][]) {
      const a = document.createElement('a'); a.href = '#'; a.dataset.mode = mode; a.textContent = words;
      a.addEventListener('click', (e) => { e.preventDefault(); this.set(mode); });
      row.appendChild(a);
    }
    sheet.appendChild(row);
    this.paint();
  }

  private paint() {
    for (const a of Array.from(this.row?.querySelectorAll('a') ?? []) as HTMLElement[]) a.classList.toggle('on', a.dataset.mode === this.mode);
  }

  // ---- a card at the foot of the screen while the walker is on a market's pitch: its name, its days and
  // hours, whether it is open, and an eye that shows the markets outside their hours or hides them again
  private dock() {
    const note = this.note = document.createElement('div');
    note.id = 'market-note';
    note.innerHTML = '<div class="words"><b></b><small></small></div><button type="button" class="eye">'
      + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
      + '<path d="M2.5 12C5.2 7.2 8.5 5 12 5s6.8 2.2 9.5 7c-2.7 4.8-6 7-9.5 7s-6.8-2.2-9.5-7z"/><circle cx="12" cy="12" r="3" fill="currentColor" stroke="none"/>'
      + '<path class="slash" d="M4.5 20.5l15-17"/></svg><kbd>K</kbd></button>';
    const eye = note.querySelector('.eye') as HTMLElement;
    // on the press itself: a tap made while a thumb rests on the screen to walk never becomes a click
    eye.addEventListener('pointerdown', (e) => { e.preventDefault(); e.stopPropagation(); this.toggle(); });
    eye.addEventListener('click', (e) => { if (e.detail === 0) this.toggle(); });   // from the keyboard
    window.addEventListener('keydown', (e) => { if (e.code === 'KeyK' && !e.repeat && !e.ctrlKey && !e.metaKey) this.toggle(); });
    document.getElementById('dock')?.prepend(note);
  }

  /** Outside their hours: shown, or not. */
  toggle() { this.set(this.mode === 'always' ? 'hours' : 'always'); }

  private say(m: Market | null) {
    if (!this.note) return;
    const held = m ? this.held(m) : false, coming = !!m && this.stands(m) && this.states.some((s) => s.market === m && s.status === 'loading');
    const key = m ? `${m.id}${held}${this.mode}${coming}` : '';
    if (key === this.noted) return;
    this.noted = key;
    this.note.classList.toggle('open', !!m);
    if (!m) return;
    const { day } = this.now(), h = m.hours[day], always = this.mode === 'always';
    const state = coming ? 'setting up…' : held && h ? `open until ${hm(h[1])}` : always ? 'closed, shown anyway' : 'closed now';
    this.note.querySelector('b')!.textContent = m.name;
    const small = this.note.querySelector('small')!, word = document.createElement('i');
    word.textContent = state;
    word.className = held ? 'open' : '';
    small.textContent = `${m.what === 'food' ? '' : `${m.what} · `}${when(m, true)} · `;
    small.appendChild(word);
    const eye = this.note.querySelector('.eye') as HTMLElement, label = always ? 'Markets are shown outside their hours too. Show them at their hours only' : 'Show the markets outside their hours too';
    eye.classList.toggle('on', always);
    eye.setAttribute('aria-pressed', String(always));
    eye.setAttribute('aria-label', label);
    eye.title = label;
  }
}
