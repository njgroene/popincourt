// The métro as a way to travel. Near the stairs of a station a button offers a ride. It asks for the line, then
// the overview map opens as a métro map: the streets pale, that line across them, its stops to tap. Stops the
// line has in the other areas of the build are listed under the map. A train is seen leaving (ride.ts) and the
// walker comes up at the head of that station's stairs. On the plain overview a tap on a station rides there
// too, when a line joins it to the station the walker is at.
// The data is metro.json, written by pipeline/transit.py from OpenStreetMap.

export interface Station { name: string; x: number; y: number; lines: string[]; at: [number, number, number]; doors: [number, number][] }
export interface Net { lines: { ref: string; stations: string[] }[]; stations: Station[] }
import { lineDiscElement } from './disc';
import { departure } from './ride';

interface Area { name: string; title: string }

const DOOR_M = 28, NODE_M = 40;     // how near the stairs, or the station's point, counts as being at the station
export const slug = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

export class Metro {
  private button = document.createElement('button');
  private sheet = document.createElement('div');
  private note = document.createElement('div');
  private here: Station | null = null;
  private elsewhere: { area: Area; net: Net }[] | null = null;
  private noteTimer = 0;
  private riding = false;
  private choosing = false;

  /** Show a line on the map and ask for one of its stops (null: the map was shut); and take that back. */
  pick: (ref: string, from: string, done: (name: string | null) => void, strip: DOMRect) => void = () => {};
  unpick: () => void = () => {};
  /** The strip over the map has grown: `strip` is its box on the page now, and the line must clear it. */
  refit: (strip: DOMRect) => void = () => {};

  /** Called with the station to come up at. */
  onRide: (s: Station) => void = () => {};

  constructor(private net: Net, private area: Area, private areas: Area[], private url: (area: string) => string) {
    this.button.id = 'metro-go';
    this.sheet.id = 'metro';
    this.note.id = 'metro-note';
    (document.getElementById('dock') ?? document.body).prepend(this.note, this.button);     // above the hint, the note topmost
    document.body.append(this.sheet);
    this.button.addEventListener('click', () => this.open());
    // keep taps on these away from the game's look, joystick and tap gestures
    for (const el of [this.button, this.sheet]) for (const t of ['touchstart', 'touchmove', 'touchend', 'pointerdown', 'mousedown', 'click', 'wheel']) el.addEventListener(t, (e) => e.stopPropagation());
    window.addEventListener('keydown', (e) => {
      if (e.code === 'KeyE' && !e.repeat && this.here && !this.shown) { document.exitPointerLock?.(); this.open(); }
      else if (e.code === 'Escape' && this.shown) this.close();
    });
    window.addEventListener('pointerdown', (e) => { if (this.shown && !this.sheet.contains(e.target as Node) && e.target !== this.button) this.close(); });
  }

  get shown() { return this.sheet.classList.contains('open'); }

  station(name: string | null): Station | undefined { return this.net.stations.find((s) => slug(s.name) === name || s.name === name); }

  private nearest(x: number, y: number): [Station, number, boolean] {
    let best = this.net.stations[0], far = Infinity, at = false;
    for (const s of this.net.stations) {
      let d = Math.hypot(s.x - x, s.y - y), a = d < NODE_M;
      for (const [dx, dy] of s.doors) { const q = Math.hypot(dx - x, dy - y); if (q < d) d = q; if (q < DOOR_M) a = true; }
      if (d < far) { best = s; far = d; at = a; }
    }
    return [best, far, at];
  }

  /** Where the walker is: shows the button by a station's stairs, and takes it away again. */
  update(x: number, y: number) {
    const [s, , at] = this.nearest(x, y);
    const now = at ? s : null;
    if (now === this.here) return;
    this.here = now;
    this.button.style.display = now ? 'block' : 'none';
    if (now) this.button.textContent = `Métro · ${now.name}`;
    else if (this.shown) this.close();
  }

  /** A station tapped on the map: ride there on a line both stations share, or say how to get there. */
  fromMap(name: string, x: number, y: number) {
    const to = this.station(name), from = this.here;
    if (!to) return;
    if (!from) {
      const [s, far] = this.nearest(x, y);
      return this.say(`The métro is boarded at a station's stairs. The nearest is ${s.name}, ${Math.round(far / 10) * 10} m away.`);
    }
    if (to === from) return this.say(`You are at ${to.name}. Tap another station to ride there.`);
    const line = from.lines.find((l) => to.lines.includes(l));
    if (line) return this.ride(to, line);
    const via = this.net.stations.find((s) => s.lines.some((l) => from.lines.includes(l)) && s.lines.some((l) => to.lines.includes(l)));
    this.say(via ? `No line runs from ${from.name} to ${to.name}. Ride to ${via.name} and change there.` : `No line runs from ${from.name} to ${to.name} inside this area.`);
  }

  private say(text: string) {
    this.note.textContent = text;
    this.note.classList.add('open');
    clearTimeout(this.noteTimer);
    this.noteTimer = window.setTimeout(() => this.note.classList.remove('open'), 4200);
  }

  /** Ride `line` to a station here, or to one in another area of the build (the page opens there). */
  private ride(to: Station, line: string, elsewhere?: Area) {
    const from = this.here;
    if (this.riding || !from) return;
    this.riding = true;
    this.close();
    departure(from.name, line, to.name, () => {
      if (elsewhere) { location.href = `?area=${encodeURIComponent(elsewhere.name)}&station=${slug(to.name)}`; return; }
      this.onRide(to);
      this.say(`Line ${line} · ${to.name}`);
      this.riding = false;
    });
  }

  private chip(text: string, go: () => void): HTMLElement {
    const b = document.createElement('button');
    b.className = 'stop';
    b.textContent = text;
    b.addEventListener('click', go);
    return b;
  }

  private head(text: string, back: (() => void) | null) {
    this.sheet.textContent = '';
    const title = document.createElement('h2'), name = document.createElement('span'), shut = document.createElement('button');
    name.textContent = text;
    if (back) {
      const b = document.createElement('button');
      b.className = 'back'; b.textContent = '‹ Lines';
      b.addEventListener('click', back);
      title.appendChild(b);
    }
    shut.className = 'shut'; shut.textContent = '×'; shut.setAttribute('aria-label', 'Close');
    shut.addEventListener('click', () => this.close());
    title.append(name, shut);
    this.sheet.appendChild(title);
  }

  /** The stations of the other areas of the build, fetched once. */
  private others(): Promise<{ area: Area; net: Net }[]> {
    if (this.elsewhere) return Promise.resolve(this.elsewhere);
    return Promise.all(this.areas.filter((a) => a.name !== this.area.name).map((a) =>
      fetch(this.url(a.name)).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((net: Net | null) => ({ area: a, net: net ?? { lines: [], stations: [] } }))))
      .then((list) => (this.elsewhere = list));
  }

  /** First the line, then the stop. A station on one line goes straight to its stops. */
  open() {
    const from = this.here;
    if (!from) return;
    this.others();
    if (from.lines.length === 1) return this.stops(from, from.lines[0], false);
    this.head(`Métro · ${from.name}`, null);
    const ask = document.createElement('p');
    ask.textContent = 'Which line?';
    this.sheet.appendChild(ask);
    const row = document.createElement('div');
    row.className = 'lines';
    for (const ref of from.lines) {
      const line = this.net.lines.find((l) => l.ref === ref);
      const b = document.createElement('button'), disc = lineDiscElement(ref, 34, '#3c455d', '#f4efe4'), text = document.createElement('span');
      b.className = 'pick'; b.dataset.line = ref;
      const ends = line && line.stations.length > 1 ? [line.stations[0], line.stations[line.stations.length - 1]].filter((n) => n !== from.name) : [];
      text.textContent = ends.length ? `towards ${ends.join(' or ')}` : `line ${ref}`;
      b.append(disc, text);
      b.addEventListener('click', () => this.stops(from, ref, true));
      row.appendChild(b);
    }
    this.sheet.appendChild(row);
    this.sheet.classList.add('open');
  }

  /** The stops of one line are chosen on the map (`pick`), which draws the line across the overview. The sheet
   *  shrinks to a strip under it: the way back to the lines, and the stops the line has in other areas of the build. */
  private stops(from: Station, ref: string, back: boolean) {
    const by = new Map(this.net.stations.map((s) => [s.name, s]));
    const leave = () => { if (this.choosing) { this.choosing = false; this.unpick(); } };
    this.head(`Line ${ref} from ${from.name}`, back ? () => { leave(); this.open(); } : null);
    const what = document.createElement('p'), tail = document.createElement('div');
    const here = this.net.lines.find((l) => l.ref === ref)?.stations.filter((n) => by.has(n)).length ?? 0;
    what.textContent = here > 1 ? 'Tap your stop on the map.' : `No other stop of line ${ref} lies in this area.`;
    this.sheet.append(what, tail);
    this.sheet.classList.add('open');
    this.choosing = true;
    this.pick(ref, from.name, (name) => {                  // the stop tapped, or null when the map was shut
      this.choosing = false;
      const to = name ? by.get(name) : null;
      if (to) this.ride(to, ref); else this.close();
    }, this.sheet.getBoundingClientRect());
    this.others().then((list) => {
      if (this.here !== from || !this.choosing) return;
      // areas of a build may overlap: a station is offered once, in the area that has most of the métro,
      // and not at all when it is one of this area's own
      const seen = new Set(this.net.stations.map((s) => slug(s.name)));
      for (const { area, net } of [...list].sort((p, q) => q.net.stations.length - p.net.stations.length)) {
        const far = net.stations.filter((s) => s.lines.includes(ref) && !seen.has(slug(s.name)));
        for (const s of far) seen.add(slug(s.name));
        if (!far.length) continue;
        const label = document.createElement('p'), box = document.createElement('div');
        label.textContent = `Further along line ${ref}, in ${area.title}:`;
        box.className = 'stops';
        box.append(...far.map((s) => this.chip(s.name, () => { leave(); this.ride(s, ref, area); })));
        tail.append(label, box);
      }
      if (tail.childElementCount) this.refit(this.sheet.getBoundingClientRect());
    });
  }

  close() {
    this.sheet.classList.remove('open');
    if (this.choosing) { this.choosing = false; this.unpick(); }
  }

  hide() { this.button.remove(); this.sheet.remove(); this.note.remove(); }
}
