// Who is open now. hours.json (pipeline/hours.py, written by the export) holds a weekly table for each shop,
// café and restaurant, and for each terrace that belongs to none. By the one clock (clock.ts) this keeps a
// small texture with a texel per place, which the look reads: an open place is lit at night and has its
// terrace out; a shut one has its shutter down or its window dark, and its tables are taken in. The tables
// of a terrace close the way to the walker only while they stand there.
// A script's picture that names no hour (?sky=day and no ?when) shows every place open, as before.
import * as pc from 'playcanvas';
import { clock } from './clock';
import type { Collision } from './collision';
import { stepOut } from './markets';

type Week = [number, number][][];   // seven lists of [start, end] in minutes, Monday first; an end over 1440 runs past midnight
/** places[i] is row i + 1: [table, 1 if assumed, kind, x, y, and the way its front faces: 0, 0 when none is drawn, optional trade ID, then 1 if its shutter is tagged] */
export interface HoursFile { kinds: string[]; tables: Week[]; places: ([number, number, number, number, number, number, number, number?, number?] | null)[]; counts: Record<string, number> }

export function openAt(week: Week, day: number, minutes: number): boolean {
  for (const [a, b] of week[day]) if (a <= minutes && minutes < b) return true;
  for (const [, b] of week[(day + 6) % 7]) if (minutes + 1440 < b) return true;   // still open from the evening before
  return false;
}

export class Hours {
  private tex: pc.Texture;
  private lines: number;
  private shown = '';                 // the day and minute the texture was last made for
  private out = '';                   // which terraces stand out, as last given to the collision
  private open = new Uint8Array(0);   // by row
  private count = { open: 0, shut: 0, terraces: 0 };

  constructor(device: pc.GraphicsDevice, private material: pc.ShaderMaterial, private collision: Collision, private file: HoursFile, private everyOpen: () => boolean) {
    const n = file.places.length + 1;
    this.lines = Math.ceil(n / 256);
    this.open = new Uint8Array(n);
    this.tex = new pc.Texture(device, {
      name: 'hours', width: 256, height: this.lines, format: pc.PIXELFORMAT_RGBA8, mipmaps: false,
      addressU: pc.ADDRESS_CLAMP_TO_EDGE, addressV: pc.ADDRESS_CLAMP_TO_EDGE, minFilter: pc.FILTER_NEAREST, magFilter: pc.FILTER_NEAREST,
    });
    material.setParameter('uHours', this.tex);
    clock.onChange(() => { this.shown = ''; });
    this.update(NaN, NaN);
  }

  /** Is the place of this row open at the clock's hour? Row 0, and a row with no table, always. */
  isOpen(row: number): boolean { return row <= 0 || row >= this.open.length || this.open[row] === 1; }

  /** Now and then: when the minute has turned, open and shut every place by it. Returns where the walker must
   *  step to when the tables of a terrace have come to stand on them, else null. */
  update(x: number, y: number): [number, number] | null {
    const t = clock.now(), all = this.everyOpen();
    const key = all ? 'all' : `${t.day}-${t.minutes}`;
    if (key === this.shown) return null;
    this.shown = key;
    const { places, tables } = this.file;
    const px = this.tex.lock() as Uint8Array;
    this.count.open = this.count.shut = 0;
    this.open[0] = 1; px[0] = 255;
    for (let i = 0; i < places.length; i++) {
      const p = places[i], on = !p || all || openAt(tables[p[0]], t.day, t.minutes);
      this.open[i + 1] = on ? 1 : 0;
      px[(i + 1) * 4] = on ? 255 : 0;
      px[(i + 1) * 4 + 1] = p?.[7] ?? 0;
      px[(i + 1) * 4 + 2] = p?.[8] ? 255 : 0;     // its shutter, when down, carries a tag (wallspans.shutter_tags)
      if (p) this.count[on ? 'open' : 'shut']++;
    }
    this.tex.unlock();
    this.material.setParameter('uHoursRows', all ? -this.lines : this.lines);   // scripted pictures keep the trade even when every door is open
    // the tables that stand out now are in the walker's way; the others are not
    const timed = this.collision.timed.filter((s) => this.isOpen(s.row));
    const out = timed.map((s) => s.row).join();
    this.count.terraces = new Set(timed.map((s) => s.row)).size;
    if (out === this.out) return null;
    this.out = out;
    const rings = timed.map((s) => s.ring);
    this.collision.add('terraces', rings);
    return Number.isFinite(x) ? stepOut(rings, x, y) : null;
  }

  /** For the tests and the readout. */
  get state() { return { rows: this.file.places.length, ...this.count, all: this.everyOpen(), at: this.shown }; }
}
